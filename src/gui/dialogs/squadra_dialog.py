"""La finestra di una squadra: nome, capitano e giocatori in ordine di
scacchiera. Issue 92, seconda parte.

La finestra non cambia il torneo: alla conferma lascia il nome, il capitano e
i giocatori in dati_confermati, e la squadra la scrive la finestra principale.
"""

import builtins

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog
from gui.settings import apply_visual_settings
from squadre import massimo_in_lista, media_elo, nome_del_giocatore, problema_del_nome, scacchiere, squadre
from utils import elo_intero_da_scrivere, elo_nei_conti, play_sound

_ = getattr(builtins, "_", lambda s: s)


class SquadraDialog(wx.Dialog):
    """La finestra Squadra.

    I controlli, nell'ordine del tasto TAB: il Nome, il Capitano, che e' un
    testo facoltativo e puo' non essere un giocatore; la Situazione, in sola
    lettura e a righe corte per la barra braille; la lista dei Giocatori in
    ordine di scacchiera, dove CANC toglie quello scelto; i pulsanti per
    aggiungere, spostare, togliere e ordinare; Conferma e Annulla, che
    risponde anche a ESC.

    A torneo iniziato, iniziato vero, l'ordine della lista non si tocca piu':
    un giocatore si aggiunge soltanto in fondo, e i pulsanti che spostano e
    tolgono non ci sono.
    """

    def __init__(self, parent, torneo, la_squadra, players_db, settings):
        super().__init__(parent, title=_("Squadra {nome}").format(nome=la_squadra["name"]) if la_squadra else _("Squadra nuova"), style=STILE_ADATTABILE)
        self.settings = settings
        self.torneo = torneo
        self.squadra = la_squadra or {}
        self.players_db = players_db
        self.iniziato = bool(torneo.get("rounds"))
        self.tavoli = scacchiere(torneo)
        self.massimo = massimo_in_lista(torneo)
        tutti = {p["id"]: p for p in torneo.get("players", [])}
        self.giocatori = [tutti[chi] for chi in self.squadra.get("players", []) if chi in tutti]
        self.di_partenza = [g["id"] for g in self.giocatori]
        self.dati_confermati = None

        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, (600, 520))
        self._aggiorna(0)
        wx.CallAfter(lambda: self and self.nome.SetFocus())

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.lbl_nome = wx.StaticText(panel, label=_("&Nome della squadra:"))
        self.nome = wx.TextCtrl(panel, value=self.squadra.get("name", ""))
        self.lbl_capitano = wx.StaticText(panel, label=_("Ca&pitano, facoltativo:"))
        self.capitano = wx.TextCtrl(panel, value=self.squadra.get("captain") or "")
        self.lbl_situazione = wx.StaticText(panel, label=_("S&ituazione:"))
        self.situazione = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        self.lbl_lista = wx.StaticText(panel, label=_("Giocato&ri in ordine di scacchiera:"))
        self.lista = wx.ListBox(panel, style=wx.LB_SINGLE | wx.HSCROLL)
        self.lista.Bind(wx.EVT_CHAR_HOOK, self.on_tasto_lista)
        for etichetta, controllo, peso in (
            (self.lbl_nome, self.nome, 0),
            (self.lbl_capitano, self.capitano, 0),
            (self.lbl_situazione, self.situazione, 0),
            (self.lbl_lista, self.lista, 1),
        ):
            vbox.Add(etichetta, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
            vbox.Add(controllo, peso, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        self.btn_aggiungi = wx.Button(panel, label=_("&Aggiungi giocatori"))
        self.btn_su = wx.Button(panel, label=_("Sposta s&u"))
        self.btn_giu = wx.Button(panel, label=_("Sposta &giù"))
        self.btn_togli = wx.Button(panel, label=_("&Togli dalla squadra"))
        self.btn_elo = wx.Button(panel, label=_("&Ordina per Elo"))
        self.btn_conferma = wx.Button(panel, label=_("&Conferma"))
        self.btn_annulla = wx.Button(panel, wx.ID_CANCEL, label=_("Annulla"))
        self.btn_aggiungi.Bind(wx.EVT_BUTTON, self.on_aggiungi)
        self.btn_su.Bind(wx.EVT_BUTTON, lambda evento: self._sposta(-1))
        self.btn_giu.Bind(wx.EVT_BUTTON, lambda evento: self._sposta(1))
        self.btn_togli.Bind(wx.EVT_BUTTON, self.on_togli)
        self.btn_elo.Bind(wx.EVT_BUTTON, self.on_ordina)
        self.btn_conferma.Bind(wx.EVT_BUTTON, self.on_conferma)
        self.btn_annulla.Bind(wx.EVT_BUTTON, self.on_annulla)
        self.btn_conferma.SetDefault()

        sulla_lista = wx.BoxSizer(wx.HORIZONTAL)
        in_fondo = wx.BoxSizer(wx.HORIZONTAL)
        for pulsante in self._pulsanti():
            (in_fondo if pulsante in (self.btn_conferma, self.btn_annulla) else sulla_lista).Add(pulsante, 0, wx.RIGHT, 5)
        vbox.Add(sulla_lista, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        vbox.Add(in_fondo, 0, wx.ALL, 10)
        if self.iniziato:
            for pulsante in (self.btn_su, self.btn_giu, self.btn_togli, self.btn_elo):
                pulsante.Hide()
        panel.SetSizer(vbox)

    def _pulsanti(self):
        return (self.btn_aggiungi, self.btn_su, self.btn_giu, self.btn_togli, self.btn_elo, self.btn_conferma, self.btn_annulla)

    def apply_theme(self):
        """Colori e caratteri del tema, poi le misure in righe e caratteri."""
        etichette = (self.lbl_nome, self.lbl_capitano, self.lbl_situazione, self.lbl_lista)
        for controllo in (self, *etichette, self.nome, self.capitano, self.situazione, self.lista, *self._pulsanti()):
            apply_visual_settings(controllo, self.settings)
        self.situazione.SetMinSize(wx.Size(self.situazione.GetCharWidth() * 42, self.situazione.GetCharHeight() * 5))
        self.lista.SetMinSize(wx.Size(self.lista.GetCharWidth() * 42, self.lista.GetCharHeight() * 8))

    # Lo stato: i giocatori in ordine, e quello che se ne scrive.

    def _aggiorna(self, indice):
        """Riempie la lista e la situazione, con il cursore sulla riga
        indice."""
        self.lista.Set([_("{numero}. {nome}, Elo {elo}").format(numero=posto, nome=nome_del_giocatore(g), elo=elo_intero_da_scrivere(g.get("initial_elo"))) for posto, g in enumerate(self.giocatori, 1)])
        if self.giocatori:
            self.lista.SetSelection(min(max(indice, 0), len(self.giocatori) - 1))
        self.situazione.SetValue("\n".join(self._righe_della_situazione()))
        self.situazione.SetInsertionPoint(0)

    def _righe_della_situazione(self):
        righe = [
            _("Scacchiere per incontro: {}").format(self.tavoli),
            _("Giocatori: {quanti}, da {minimo} a {massimo}").format(quanti=len(self.giocatori), minimo=self.tavoli, massimo=self.massimo),
        ]
        if self.giocatori:
            righe.append(_("Media Elo dei {quanti} più forti: {media}").format(quanti=min(self.tavoli, len(self.giocatori)), media=int(media_elo(self.giocatori, self.tavoli) + 0.5)))
        if self.iniziato:
            righe.append(_("Torneo iniziato: si aggiunge in fondo."))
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
        """CANC sulla lista toglie il giocatore scelto; a torneo iniziato
        suona l'errore, perche' dalla lista non si esce piu'."""
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
            if self.iniziato:
                play_sound("errore")
            else:
                self.on_togli(None)
            return
        event.Skip()

    def _nelle_altre_squadre(self):
        """I giocatori che questa finestra non puo' scegliere: chi e' gia' in
        un'altra squadra, e a torneo iniziato anche chi e' gia' in questa."""
        altri = {chi for s in squadre(self.torneo) if s.get("id") != self.squadra.get("id") for chi in s.get("players", [])}
        return [p for p in self.torneo.get("players", []) if p.get("id") in altri] + (self.giocatori if self.iniziato else [])

    def on_aggiungi(self, event):
        """Sceglie i giocatori con la finestra di iscrizione di sempre: quelli
        nuovi vanno in fondo alla lista, dal piu' forte, e chi e' tolto di li'
        esce."""
        from gui.dialogs.player_enrollment_dialog import PlayerEnrollmentDialog

        categoria = self.torneo.get("tournament_category", "standard")
        dlg = PlayerEnrollmentDialog(
            self,
            self.players_db,
            [] if self.iniziato else self.giocatori,
            self.settings,
            category=categoria,
            esclusi=self._nelle_altre_squadre(),
            nome_della_squadra=self.nome.GetValue().strip() or _("la squadra nuova"),
            squadra_di={chi: s["name"] for s in squadre(self.torneo) for chi in s.get("players", [])},
            da_aggiungere=self.iniziato,
        )
        esito = dlg.ShowModal()
        scelti = dlg.get_enrolled_players()
        dlg.Destroy()
        if esito == wx.ID_OK:
            self._prendi(scelti, categoria)
        self.lista.SetFocus()

    def _prendi(self, scelti, categoria):
        """I giocatori della finestra di iscrizione nella lista. Chi c'era
        gia' resta al suo posto, con i dati che ha nel torneo."""
        from models import Player
        from stats import get_initial_elo_for_tournament

        presenti = {g["id"] for g in self.giocatori}
        rimasti = self.giocatori if self.iniziato else [g for g in self.giocatori if g["id"] in {p["id"] for p in scelti}]
        nuovi = []
        for scelto in scelti:
            if scelto["id"] not in presenti:
                nuovo = {**scelto, "initial_elo": get_initial_elo_for_tournament(scelto, categoria)}
                nuovi.append(Player.from_dict(nuovo).to_dict())
        if len(rimasti) + len(nuovi) > self.massimo:
            self._messaggio(
                _("Troppi giocatori"),
                _("Con questi giocatori la squadra ne avrebbe {quanti}, e al massimo ne può avere {massimo}: il doppio delle scacchiere. La lista resta com'era.").format(
                    quanti=len(rimasti) + len(nuovi), massimo=self.massimo
                ),
            )
            return
        self.giocatori = rimasti + sorted(nuovi, key=self._per_elo)
        self._aggiorna(len(rimasti) if nuovi else self.lista.GetSelection())

    @staticmethod
    def _per_elo(giocatore):
        return (-elo_nei_conti(giocatore.get("initial_elo")), nome_del_giocatore(giocatore).lower())

    def _sposta(self, di_quanto):
        """Il giocatore scelto cambia posto con quello accanto."""
        indice = self.lista.GetSelection()
        nuovo = indice + di_quanto
        self.lista.SetFocus()
        if indice == wx.NOT_FOUND or not 0 <= nuovo < len(self.giocatori):
            play_sound("errore")
            return
        self.giocatori[indice], self.giocatori[nuovo] = self.giocatori[nuovo], self.giocatori[indice]
        play_sound("conferma")
        self._aggiorna(nuovo)

    def on_togli(self, event):
        indice = self.lista.GetSelection()
        if indice == wx.NOT_FOUND:
            play_sound("errore")
            return
        del self.giocatori[indice]
        play_sound("rimozione_giocatore")
        self._aggiorna(indice)
        self.lista.SetFocus()

    def on_ordina(self, event):
        self.giocatori.sort(key=self._per_elo)
        play_sound("conferma")
        self._aggiorna(0)
        self.lista.SetFocus()

    def on_conferma(self, event):
        """Chiude e lascia i dati in dati_confermati. Una lista ancora corta
        si accetta, a torneo in preparazione: lo dice l'avvio."""
        nome = self.nome.GetValue().strip()
        problema = problema_del_nome(self.torneo, nome, self.squadra.get("id"))
        if problema:
            self._messaggio(_("Nome non valido"), problema)
            self.nome.SetFocus()
            return
        nuovi = [g for g in self.giocatori if g["id"] not in self.di_partenza]
        if self.iniziato and nuovi and not self._domanda(
            _("Giocatori aggiunti a torneo iniziato"),
            _("Il torneo è già iniziato. Questi giocatori entrano in fondo alla lista di {squadra}, e da lì non si spostano e non si tolgono più:\n{nomi}\n\nVuoi aggiungerli?").format(
                squadra=nome, nomi="\n".join(nome_del_giocatore(g) for g in nuovi)
            ),
        ):
            self.lista.SetFocus()
            return
        self.dati_confermati = {"name": nome, "captain": self.capitano.GetValue().strip(), "players": list(self.giocatori)}
        self.EndModal(wx.ID_OK)

    def _cambiata(self):
        return (
            self.nome.GetValue().strip() != self.squadra.get("name", "")
            or self.capitano.GetValue().strip() != (self.squadra.get("captain") or "")
            or [g["id"] for g in self.giocatori] != self.di_partenza
        )

    def on_annulla(self, event):
        """Chiude e lascia tutto com'era; se si e' scritto qualcosa, dopo una
        domanda."""
        if self._cambiata() and not self._domanda(_("Squadra non salvata"), _("Le modifiche di questa squadra si perdono. Vuoi chiudere lo stesso?")):
            return
        play_sound("cancellato")
        self.EndModal(wx.ID_CANCEL)
