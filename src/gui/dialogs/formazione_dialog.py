"""La finestra della formazione di una squadra in un incontro. Issue 92,
seconda parte.

Si apre dalla voce di un incontro, e decide chi gioca e su quale scacchiera.
La finestra non cambia il torneo: alla conferma lascia la formazione in
formazione_confermata, un identificativo per scacchiera, o None dove manca il
giocatore, e la mette in campo la finestra principale.
"""

import builtins
from collections import Counter

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog
from gui.settings import apply_visual_settings
from squadre import (
    TAVOLINO,
    bastano_per_giocare,
    formazione,
    formazione_di_partenza,
    giocatori_della_squadra,
    in_formazione,
    nome_del_giocatore,
    nome_della_squadra,
    ordine_libero,
    partite_dell_incontro,
    problema_della_formazione,
    risultato_dell_arbitro,
    scacchiere,
    scacchiere_gia_giocate,
    squadra,
    squadre_ai_colori,
)
from utils import play_sound

_ = getattr(builtins, "_", lambda s: s)

TASTI_DELLA_LISTA = (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_SPACE)


class FormazioneDialog(wx.Dialog):
    """La finestra Formazione.

    I controlli, nell'ordine del tasto TAB: la Situazione, in sola lettura e a
    righe corte per la barra braille; la lista Scacchiere e riserve, prima chi
    gioca, dalla prima scacchiera, poi le riserve, dove INVIO e la barra
    spaziatrice mettono in riserva chi gioca e in gioco una riserva; i
    pulsanti che fanno lo stesso, che con l'ordine libero spostano di una
    scacchiera, e che rimettono i primi della lista; Conferma e Annulla, che
    risponde anche a ESC.

    Con l'ordine fisso ognuno ha la scacchiera che gli da' la lista della
    squadra. I posti vuoti stanno sempre sulle ultime (C.05, articolo 7.2).
    """

    def __init__(self, parent, torneo, turno, incontro, team_id, settings):
        super().__init__(parent, title=_("Formazione di {squadra}").format(squadra=nome_della_squadra(torneo, team_id)), style=STILE_ADATTABILE)
        self.settings = settings
        self.torneo = torneo
        self.turno = turno
        self.incontro = incontro
        self.squadra = squadra(torneo, team_id)
        self.tavoli = scacchiere(torneo)
        self.libero = ordine_libero(torneo)
        self.nomi = {g["id"]: nome_del_giocatore(g) for g in giocatori_della_squadra(torneo, self.squadra)}
        # Due omonimi della stessa squadra si distinguono dall'ID.
        ripetuti = Counter(self.nomi.values())
        self.nomi = {chi: f"{nome} (ID: {chi})" if ripetuti[nome] > 1 else nome for chi, nome in self.nomi.items()}
        self.di_partenza = formazione(turno, incontro, team_id)
        # Chi gioca, dalla prima scacchiera.
        self.in_gioco = [chi for chi in self.di_partenza if chi is not None]
        # Gli identificativi delle righe della lista; None per un posto vuoto.
        self.righe = []
        self.formazione_confermata = None

        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, (600, 480))
        self._aggiorna()
        wx.CallAfter(lambda: self and self.lista.SetFocus())

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.lbl_situazione = wx.StaticText(panel, label=_("S&ituazione:"))
        vbox.Add(self.lbl_situazione, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        self.situazione = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        vbox.Add(self.situazione, 0, wx.EXPAND | wx.ALL, 10)

        self.lbl_lista = wx.StaticText(panel, label=_("Scacchiere e &riserve:"))
        vbox.Add(self.lbl_lista, 0, wx.LEFT | wx.RIGHT, 10)
        self.lista = wx.ListBox(panel, style=wx.LB_SINGLE | wx.HSCROLL)
        self.lista.Bind(wx.EVT_CHAR_HOOK, self.on_tasto_lista)
        vbox.Add(self.lista, 1, wx.EXPAND | wx.ALL, 10)

        self.btn_cambia = wx.Button(panel, label=_("&Gioca o riserva"))
        self.btn_su = wx.Button(panel, label=_("Sposta s&u"))
        self.btn_giu = wx.Button(panel, label=_("S&posta giù"))
        self.btn_primi = wx.Button(panel, label=_("Primi della &lista"))
        self.btn_conferma = wx.Button(panel, label=_("&Conferma"))
        self.btn_annulla = wx.Button(panel, wx.ID_CANCEL, label=_("Annulla"))
        self.btn_cambia.Bind(wx.EVT_BUTTON, self.on_cambia)
        self.btn_su.Bind(wx.EVT_BUTTON, lambda evento: self._sposta(-1))
        self.btn_giu.Bind(wx.EVT_BUTTON, lambda evento: self._sposta(1))
        self.btn_primi.Bind(wx.EVT_BUTTON, self.on_primi)
        self.btn_conferma.Bind(wx.EVT_BUTTON, self.on_conferma)
        self.btn_annulla.Bind(wx.EVT_BUTTON, self.on_annulla)
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        for pulsante in self._pulsanti():
            btn_sizer.Add(pulsante, 0, wx.RIGHT, 5)
        vbox.Add(btn_sizer, 0, wx.ALL, 10)
        self.btn_su.Show(self.libero)
        self.btn_giu.Show(self.libero)
        panel.SetSizer(vbox)

    def _pulsanti(self):
        return (self.btn_cambia, self.btn_su, self.btn_giu, self.btn_primi, self.btn_conferma, self.btn_annulla)

    def apply_theme(self):
        """Colori e caratteri del tema, poi le misure in righe e caratteri."""
        for controllo in (self, self.lbl_situazione, self.situazione, self.lbl_lista, self.lista, *self._pulsanti()):
            apply_visual_settings(controllo, self.settings)
        self.situazione.SetMinSize(wx.Size(self.situazione.GetCharWidth() * 42, self.situazione.GetCharHeight() * 6))
        self.lista.SetMinSize(wx.Size(self.lista.GetCharWidth() * 42, self.lista.GetCharHeight() * 10))

    # Lo stato: chi gioca, e quello che se ne scrive.

    def _formazione(self):
        """Un identificativo per scacchiera, i posti vuoti in fondo."""
        return self.in_gioco + [None] * (self.tavoli - len(self.in_gioco))

    def _aggiorna(self, chi=None, indice=0):
        """Riempie la lista e la situazione, con il cursore su chi, dovunque
        sia finito, o sulla riga indice."""
        self.righe = self._formazione() + [altro for altro in self.nomi if altro not in self.in_gioco]
        self.lista.Set([self._riga(posto, altro) for posto, altro in enumerate(self.righe, 1)])
        self.lista.SetSelection(self.righe.index(chi) if chi in self.nomi else min(indice, len(self.righe) - 1))
        self.situazione.SetValue("\n".join(self._righe_della_situazione()))
        self.situazione.SetInsertionPoint(0)

    def _riga(self, posto, chi):
        if posto > self.tavoli:
            return _("riserva: {nome}").format(nome=self.nomi[chi])
        partita = partite_dell_incontro(self.turno, self.incontro)[posto - 1]
        colore = _("Bianco") if squadre_ai_colori(self.incontro, partita)[0] == self.squadra["id"] else _("Nero")
        riga = _("{tavolo}, {colore}: {nome}").format(tavolo=posto, colore=colore, nome=self.nomi.get(chi) or _("posto vuoto"))
        if risultato_dell_arbitro(partita):
            riga += f" [{partita['result']}]"
        return riga

    def _righe_della_situazione(self):
        altra = next(chi for chi in (self.incontro["white_team_id"], self.incontro["black_team_id"]) if chi != self.squadra["id"])
        righe = [
            _("Turno {round}, incontro {numero}").format(round=self.turno.get("round"), numero=self.incontro["id"]),
            _("Contro {squadra}").format(squadra=nome_della_squadra(self.torneo, altra)),
            _("In gioco: {quanti} su {tavoli} scacchiere").format(quanti=len(self.in_gioco), tavoli=self.tavoli),
        ]
        if self.incontro.get("awarded"):
            vince = {TAVOLINO[0]: "white_team_id", TAVOLINO[1]: "black_team_id"}.get(self.incontro["awarded"])
            righe.append(_("A tavolino: vince {squadra}").format(squadra=nome_della_squadra(self.torneo, self.incontro[vince])) if vince else _("A tavolino: perdono tutte e due"))
        if not bastano_per_giocare(self.torneo, len(self.in_gioco)):
            righe.append(_("Pochi per un incontro valido: più di {meta}.").format(meta=self.tavoli // 2))
        righe.append(_("INVIO mette in riserva o in gioco."))
        righe.append(_("Ordine libero: la scacchiera si sceglie.") if self.libero else _("Ordine fisso: quello della lista."))
        return righe

    def _messaggio(self, titolo, testo):
        play_sound("errore")
        dlg = AccessibleMsgDialog(self, titolo, testo, settings=self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def _domanda(self, titolo, testo):
        dlg = AccessibleMsgDialog(self, titolo, testo + "\n\n" + _("Il pulsante predefinito è No."), style=wx.YES_NO, settings=self.settings, no_predefinito=True)
        risposta = dlg.ShowModal()
        dlg.Destroy()
        return risposta == wx.ID_YES

    # Gli eventi.

    def on_tasto_lista(self, event):
        """INVIO e la barra spaziatrice mettono in riserva o in gioco."""
        if event.GetKeyCode() in TASTI_DELLA_LISTA:
            self.on_cambia(None)
            return
        event.Skip()

    def on_cambia(self, event):
        """Chi gioca va in riserva, e quelli dopo salgono di una scacchiera;
        una riserva entra in gioco, al posto che le da' la lista o, con
        l'ordine libero, sulla prima scacchiera vuota. Il cursore segue il
        giocatore."""
        indice = self.lista.GetSelection()
        chi = self.righe[indice] if indice != wx.NOT_FOUND else None
        if chi is None:
            play_sound("errore")
            return
        if chi in self.in_gioco:
            self.in_gioco.remove(chi)
        elif len(self.in_gioco) == self.tavoli:
            self._messaggio(_("Scacchiere occupate"), _("Giocano già in {tavoli}, uno per scacchiera. Prima metti in riserva chi non gioca.").format(tavoli=self.tavoli))
            self.lista.SetFocus()
            return
        else:
            self.in_gioco.append(chi)
            if not self.libero:
                self.in_gioco = [altro for altro in in_formazione(self.torneo, self.squadra, self.in_gioco) if altro is not None]
        play_sound("conferma")
        self._aggiorna(chi)
        self.lista.SetFocus()

    def _sposta(self, di_quanto):
        """Con l'ordine libero, chi gioca cambia scacchiera con quello
        accanto."""
        indice = self.lista.GetSelection()
        nuovo = indice + di_quanto
        self.lista.SetFocus()
        if indice == wx.NOT_FOUND or max(indice, nuovo) >= len(self.in_gioco) or nuovo < 0:
            play_sound("errore")
            return
        self.in_gioco[indice], self.in_gioco[nuovo] = self.in_gioco[nuovo], self.in_gioco[indice]
        play_sound("conferma")
        self._aggiorna(self.in_gioco[nuovo])

    def on_primi(self, event):
        """La formazione con cui nasce il turno: i primi della lista."""
        self.in_gioco = [chi for chi in formazione_di_partenza(self.torneo, self.squadra) if chi is not None]
        play_sound("conferma")
        self._aggiorna()
        self.lista.SetFocus()

    def on_conferma(self, event):
        """Chiude e lascia la formazione in formazione_confermata. Un
        giocatore che ha gia' un risultato resta alla sua scacchiera; per un
        PGN che si perderebbe, o per un tavolino, c'e' una domanda."""
        nuova = self._formazione()
        problema = problema_della_formazione(self.torneo, self.squadra, nuova)
        giocate = scacchiere_gia_giocate(self.turno, self.incontro, self.squadra["id"], nuova)
        if giocate:
            problema = _("Su queste scacchiere c'è già un risultato, e il giocatore non si cambia: {scacchiere}. Per cambiarlo togli prima il risultato, con CANC sulla scacchiera.").format(scacchiere=", ".join(map(str, giocate)))
        if problema:
            self._messaggio(_("Formazione non valida"), problema)
            self.lista.SetFocus()
            return
        if self.incontro.get("awarded") and nuova != self.di_partenza and not self._domanda(_("Incontro a tavolino"), _("L'incontro è assegnato a tavolino, e con la formazione nuova torna da giocare. Vuoi continuare?")):
            self.lista.SetFocus()
            return
        senza_pgn = [
            str(partita["board"])
            for partita, prima, dopo in zip(partite_dell_incontro(self.turno, self.incontro), self.di_partenza, nuova, strict=True)
            if partita.get("pgn") and prima != dopo
        ]
        if senza_pgn and not self._domanda(_("PGN che si perdono"), _("Cambia chi gioca, e si perde il PGN di queste scacchiere: {scacchiere}. Vuoi continuare?").format(scacchiere=", ".join(senza_pgn))):
            self.lista.SetFocus()
            return
        self.formazione_confermata = nuova
        self.EndModal(wx.ID_OK)

    def on_annulla(self, event):
        play_sound("cancellato")
        self.EndModal(wx.ID_CANCEL)
