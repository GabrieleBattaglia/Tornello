"""La finestra delle penalita' di una squadra. Issue 92, seconda parte.

Le penalita' le da' l'arbitro, in punti squadra o in punti partita, con il
motivo e il turno. La finestra non cambia il torneo: alla conferma lascia
l'elenco intero in penalita_confermate, e lo scrive la finestra principale.
"""

import builtins

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog
from gui.settings import apply_visual_settings
from squadre import PUNTI_PARTITA, PUNTI_SQUADRA, conti, nome_del_valore, numero, squadre_fuori_classifica, testo_della_penalita
from utils import play_sound

_ = getattr(builtins, "_", lambda s: s)

PUNTEGGI = (PUNTI_SQUADRA, PUNTI_PARTITA)
MASSIMO_DI_PUNTI = 99


class PenalitaDialog(wx.Dialog):
    """La finestra Penalita'.

    I controlli, nell'ordine del tasto TAB: la Situazione, in sola lettura; la
    lista delle Penalita' date, dove CANC toglie quella scelta; i campi di una
    penalita' nuova, cioe' i Punti da togliere, il Punteggio, il Motivo e il
    Turno; i pulsanti Aggiungi penalita', Togli penalita', Conferma e Annulla,
    che risponde anche a ESC. Conferma aggiunge anche la penalita' scritta nei
    campi e non ancora aggiunta.
    """

    def __init__(self, parent, torneo, la_squadra, settings, turno=None):
        super().__init__(parent, title=_("Penalità di {squadra}").format(squadra=la_squadra["name"]), style=STILE_ADATTABILE)
        self.settings = settings
        self.torneo = torneo
        self.squadra = la_squadra
        self.turno_proposto = turno or torneo.get("current_round") or 1
        self.penalita = [dict(p) for p in la_squadra.get("penalties") or []]
        self.penalita_confermate = None

        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, (600, 480))
        self._aggiorna(0)
        wx.CallAfter(lambda: self and (self.lista if self.penalita else self.punti).SetFocus())

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.lbl_situazione = wx.StaticText(panel, label=_("S&ituazione:"))
        self.situazione = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        self.lbl_lista = wx.StaticText(panel, label=_("Penalità &date:"))
        self.lista = wx.ListBox(panel, style=wx.LB_SINGLE | wx.HSCROLL)
        self.lista.Bind(wx.EVT_CHAR_HOOK, self.on_tasto_lista)
        self.lbl_punti = wx.StaticText(panel, label=_("&Punti da togliere:"))
        self.punti = wx.TextCtrl(panel)
        self.lbl_punteggio = wx.StaticText(panel, label=_("Punte&ggio:"))
        self.punteggio = wx.Choice(panel, choices=[nome_del_valore("primary_score", p) for p in PUNTEGGI])
        self.punteggio.SetSelection(0)
        self.lbl_motivo = wx.StaticText(panel, label=_("&Motivo:"))
        self.motivo = wx.TextCtrl(panel)
        self.lbl_turno = wx.StaticText(panel, label=_("&Turno:"))
        self.turno = wx.TextCtrl(panel, value=str(self.turno_proposto))
        for etichetta, controllo in self._campi():
            vbox.Add(etichetta, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
            vbox.Add(controllo, 1 if controllo is self.lista else 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        self.btn_aggiungi = wx.Button(panel, label=_("&Aggiungi penalità"))
        self.btn_togli = wx.Button(panel, label=_("T&ogli penalità"))
        self.btn_conferma = wx.Button(panel, label=_("&Conferma"))
        self.btn_annulla = wx.Button(panel, wx.ID_CANCEL, label=_("Annulla"))
        self.btn_aggiungi.Bind(wx.EVT_BUTTON, self.on_aggiungi)
        self.btn_togli.Bind(wx.EVT_BUTTON, self.on_togli)
        self.btn_conferma.Bind(wx.EVT_BUTTON, self.on_conferma)
        self.btn_annulla.Bind(wx.EVT_BUTTON, self.on_annulla)
        self.btn_conferma.SetDefault()
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        for pulsante in self._pulsanti():
            btn_sizer.Add(pulsante, 0, wx.RIGHT, 5)
        vbox.Add(btn_sizer, 0, wx.ALL, 10)
        panel.SetSizer(vbox)

    def _campi(self):
        return (
            (self.lbl_situazione, self.situazione),
            (self.lbl_lista, self.lista),
            (self.lbl_punti, self.punti),
            (self.lbl_punteggio, self.punteggio),
            (self.lbl_motivo, self.motivo),
            (self.lbl_turno, self.turno),
        )

    def _pulsanti(self):
        return (self.btn_aggiungi, self.btn_togli, self.btn_conferma, self.btn_annulla)

    def apply_theme(self):
        """Colori e caratteri del tema, poi le misure in righe e caratteri."""
        for controllo in (self, *(c for coppia in self._campi() for c in coppia), *self._pulsanti()):
            apply_visual_settings(controllo, self.settings)
        self.situazione.SetMinSize(wx.Size(self.situazione.GetCharWidth() * 42, self.situazione.GetCharHeight() * 3))
        self.lista.SetMinSize(wx.Size(self.lista.GetCharWidth() * 42, self.lista.GetCharHeight() * 5))

    # Lo stato: l'elenco delle penalita', e quello che se ne scrive.

    def _aggiorna(self, indice):
        """Riempie la lista e la situazione, con il cursore sulla riga
        indice."""
        self.lista.Set([testo_della_penalita(p) for p in self.penalita] or [_("Nessuna penalità")])
        self.lista.SetSelection(min(max(indice, 0), max(len(self.penalita) - 1, 0)))
        conto = conti({**self.torneo, "teams": [{**s, "penalties": self.penalita} if s["id"] == self.squadra["id"] else s for s in self.torneo["teams"]]})[self.squadra["id"]]
        if self.squadra["id"] in squadre_fuori_classifica(self.torneo):
            self.situazione.SetValue(_("Fuori classifica: i suoi punti non contano.") + "\n" + _("Penalità date: {count}").format(count=len(self.penalita)))
            return
        self.situazione.SetValue(
            "\n".join(
                [
                    _("Punti squadra: {punti}, tolti {tolti}").format(punti=numero(conto.punti_squadra), tolti=numero(conto.penalita_squadra)),
                    _("Punti partita: {punti}, tolti {tolti}").format(punti=numero(conto.punti_partita), tolti=numero(conto.penalita_partita)),
                ]
            )
        )
        self.situazione.SetInsertionPoint(0)

    def _messaggio(self, titolo, testo):
        play_sound("errore")
        dlg = AccessibleMsgDialog(self, titolo, testo, settings=self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def _scritta(self):
        """La penalita' scritta nei campi, o None dopo il messaggio che dice
        quale non va bene, con il fuoco su quello."""
        try:
            punti = float(self.punti.GetValue().strip().replace(",", "."))
        except ValueError:
            punti = 0.0
        if not 0 < punti <= MASSIMO_DI_PUNTI or punti * 2 != int(punti * 2):
            return self._rifiuta(self.punti, _("Scrivi quanti punti si tolgono, interi o con il mezzo punto: per esempio 1, oppure 0.5."))
        motivo = self.motivo.GetValue().strip()
        if not motivo:
            return self._rifiuta(self.motivo, _("Scrivi il motivo: si legge nella classifica e nei report."))
        turni = len(self.torneo.get("rounds", []))
        try:
            turno = int(self.turno.GetValue().strip())
        except ValueError:
            turno = 0
        if not 1 <= turno <= turni:
            return self._rifiuta(self.turno, _("Scrivi il turno della penalità, da 1 a {turni}.").format(turni=turni))
        return {"points": int(punti) if punti == int(punti) else punti, "score": PUNTEGGI[self.punteggio.GetSelection()], "reason": motivo, "round": turno}

    def _rifiuta(self, campo, motivo):
        self._messaggio(_("Penalità non valida"), motivo)
        campo.SetFocus()

    # Gli eventi.

    def on_tasto_lista(self, event):
        """CANC sulla lista toglie la penalita' scelta."""
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
            self.on_togli(None)
            return
        event.Skip()

    def _aggiungi(self):
        """La penalita' scritta entra nell'elenco; falso se non va bene."""
        nuova = self._scritta()
        if nuova is None:
            return False
        self.penalita.append(nuova)
        self.punti.SetValue("")
        self.motivo.SetValue("")
        self._aggiorna(len(self.penalita) - 1)
        self.lista.SetFocus()
        return True

    def on_aggiungi(self, event):
        aggiunta = self._aggiungi()
        if aggiunta:
            play_sound("conferma")
        return aggiunta

    def on_togli(self, event):
        indice = self.lista.GetSelection()
        if not self.penalita or indice == wx.NOT_FOUND:
            play_sound("errore")
            return
        del self.penalita[indice]
        play_sound("cancellato")
        self._aggiorna(indice)
        self.lista.SetFocus()

    def on_conferma(self, event):
        """Chiude e lascia l'elenco in penalita_confermate, con la penalita'
        scritta nei campi e non ancora aggiunta."""
        scritta = self.punti.GetValue().strip() or self.motivo.GetValue().strip()
        # Il suono della conferma lo da' la finestra principale.
        if scritta and not self._aggiungi():
            return
        self.penalita_confermate = self.penalita
        self.EndModal(wx.ID_OK)

    def on_annulla(self, event):
        play_sound("cancellato")
        self.EndModal(wx.ID_CANCEL)
