"""La finestra del sorteggio di un girone all'italiana. Issue 92.

Si apre all'avvio di un girone, e decide il numero di ogni giocatore, da cui
le tabelle di Berger danno avversari, colori e turni. Tornello propone gia' un
sorteggio; l'arbitro lo rifa', oppure scrive i numeri di un sorteggio fatto in
sala, giocatore per giocatore. La finestra non cambia il torneo: alla conferma
lascia i numeri in numeri_confermati, e il calendario lo crea la finestra
principale.
"""

import builtins

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from gironi import nome_della_tipologia, numeri_completi, sorteggia, tipologia, turni_del_girone
from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog
from gui.settings import apply_visual_settings
from tournament import iscritti_al_girone
from utils import play_sound

_ = getattr(builtins, "_", lambda s: s)

TASTI_INVIO = (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)


class SorteggioDialog(wx.Dialog):
    """La finestra Sorteggio del girone.

    I controlli, nell'ordine del tasto TAB: la Situazione, in sola lettura e
    a righe corte per la barra braille; la lista Giocatori e numeri, dove
    INVIO scrive il numero del giocatore scelto; i pulsanti Numero del
    giocatore, che fa lo stesso, Sorteggia di nuovo, Togli tutti i numeri,
    Conferma e Annulla, che risponde anche a ESC. Dopo un sorteggio di
    Tornello la lista e' in ordine di numero; quando i numeri si scrivono a
    mano e' in ordine alfabetico, e un numero scritto non sposta le righe.
    """

    def __init__(self, parent, torneo, settings):
        super().__init__(parent, title=_("Sorteggio del girone"), style=STILE_ADATTABILE)
        self.settings = settings
        self.torneo = torneo
        self.numeri_confermati = None
        self.nomi = {p["id"]: f"{p.get('last_name', '')} {p.get('first_name', '')}".strip() or str(p["id"]) for p in iscritti_al_girone(torneo)}
        self.numeri = {}
        # Gli identificativi nell'ordine delle righe della lista.
        self.righe = []

        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, (600, 480))
        self._sorteggia()
        wx.CallAfter(lambda: self and self.lista.SetFocus())

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.lbl_situazione = wx.StaticText(panel, label=_("S&ituazione:"))
        vbox.Add(self.lbl_situazione, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        self.situazione = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        vbox.Add(self.situazione, 0, wx.EXPAND | wx.ALL, 10)

        self.lbl_lista = wx.StaticText(panel, label=_("&Giocatori e numeri:"))
        vbox.Add(self.lbl_lista, 0, wx.LEFT | wx.RIGHT, 10)
        self.lista = wx.ListBox(panel, style=wx.LB_SINGLE | wx.HSCROLL)
        self.lista.Bind(wx.EVT_CHAR_HOOK, self.on_tasto_lista)
        vbox.Add(self.lista, 1, wx.EXPAND | wx.ALL, 10)

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_numero = wx.Button(panel, label=_("&Numero del giocatore"))
        self.btn_sorteggia = wx.Button(panel, label=_("&Sorteggia di nuovo"))
        self.btn_togli = wx.Button(panel, label=_("&Togli tutti i numeri"))
        self.btn_conferma = wx.Button(panel, label=_("&Conferma"))
        self.btn_annulla = wx.Button(panel, wx.ID_CANCEL, label=_("Annulla"))
        self.btn_numero.Bind(wx.EVT_BUTTON, self.on_numero)
        self.btn_sorteggia.Bind(wx.EVT_BUTTON, self.on_sorteggia)
        self.btn_togli.Bind(wx.EVT_BUTTON, self.on_togli)
        self.btn_conferma.Bind(wx.EVT_BUTTON, self.on_conferma)
        self.btn_annulla.Bind(wx.EVT_BUTTON, self.on_annulla)
        for pulsante in self._pulsanti():
            btn_sizer.Add(pulsante, 0, wx.RIGHT, 5)
        vbox.Add(btn_sizer, 0, wx.ALL, 10)
        panel.SetSizer(vbox)

    def _pulsanti(self):
        return (self.btn_numero, self.btn_sorteggia, self.btn_togli, self.btn_conferma, self.btn_annulla)

    def apply_theme(self):
        """Colori e caratteri del tema, poi le misure in righe e caratteri."""
        for controllo in (self, self.lbl_situazione, self.situazione, self.lbl_lista, self.lista, *self._pulsanti()):
            apply_visual_settings(controllo, self.settings)
        self.situazione.SetMinSize(wx.Size(self.situazione.GetCharWidth() * 42, self.situazione.GetCharHeight() * 6))
        self.lista.SetMinSize(wx.Size(self.lista.GetCharWidth() * 42, self.lista.GetCharHeight() * 10))

    # Lo stato: i numeri dati fin qui, e le righe che ne derivano.

    def _sorteggia(self):
        self.numeri = sorteggia(self.nomi)
        self.righe = sorted(self.nomi, key=self.numeri.get)
        self._aggiorna(0)

    def _aggiorna(self, indice):
        """Riempie la lista e la situazione, con il cursore sulla riga
        indice."""
        self.lista.Set([self._riga(chi) for chi in self.righe])
        if self.righe:
            self.lista.SetSelection(min(max(indice, 0), len(self.righe) - 1))
        self.situazione.SetValue("\n".join(self._righe_della_situazione()))
        self.situazione.SetInsertionPoint(0)

    def _riga(self, chi):
        numero = self.numeri.get(chi)
        if numero is None:
            return _("senza numero, {nome}").format(nome=self.nomi[chi])
        return _("{numero}. {nome}").format(numero=numero, nome=self.nomi[chi])

    def _righe_della_situazione(self):
        quanti = len(self.nomi)
        dati = sum(numero is not None for numero in self.numeri.values())
        righe = [
            _("Tipologia: {}").format(nome_della_tipologia(tipologia(self.torneo))),
            _("Giocatori: {giocatori}, turni: {turni}").format(giocatori=quanti, turni=turni_del_girone(quanti, tipologia(self.torneo))),
            _("Numeri dati: {dati} su {quanti}").format(dati=dati, quanti=quanti),
        ]
        if quanti % 2:
            righe.append(_("A ogni turno un giocatore riposa."))
        righe.append(_("INVIO su un giocatore scrive il suo numero."))
        return righe

    def _messaggio(self, titolo, testo):
        play_sound("errore")
        dlg = AccessibleMsgDialog(self, titolo, testo, settings=self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    # Gli eventi.

    def on_tasto_lista(self, event):
        """INVIO sulla lista scrive il numero del giocatore scelto."""
        if event.GetKeyCode() in TASTI_INVIO:
            self.on_numero(None)
            return
        event.Skip()

    def on_numero(self, event):
        """Chiede il numero del giocatore scelto. Accettato, il cursore passa
        al primo giocatore ancora senza numero, e quando li hanno tutti il
        fuoco va su Conferma. Un numero vuoto toglie quello che c'e'."""
        indice = self.lista.GetSelection()
        if indice == wx.NOT_FOUND:
            play_sound("errore")
            return
        chi = self.righe[indice]
        attuale = self.numeri.get(chi)
        dlg = wx.TextEntryDialog(
            self,
            _("Numero di {nome}, da 1 a {quanti}. Vuoto, lo toglie:").format(nome=self.nomi[chi], quanti=len(self.nomi)),
            _("Numero del sorteggio"),
            "" if attuale is None else str(attuale),
        )
        esito = dlg.ShowModal()
        testo = dlg.GetValue().strip()
        dlg.Destroy()
        if esito != wx.ID_OK:
            self.lista.SetFocus()
            return
        if not testo:
            self.numeri[chi] = None
            play_sound("conferma")
            self._aggiorna(indice)
            self.lista.SetFocus()
            return
        numero = self._numero_accettato(chi, testo)
        if numero is None:
            self.lista.SetFocus()
            return
        self.numeri[chi] = numero
        play_sound("numero_del_sorteggio")
        mancanti = [i for i, altro in enumerate(self.righe) if self.numeri.get(altro) is None]
        self._aggiorna(next((i for i in mancanti if i > indice), mancanti[0]) if mancanti else indice)
        if mancanti:
            self.lista.SetFocus()
        else:
            self.btn_conferma.SetFocus()

    def _numero_accettato(self, chi, testo):
        """Il numero scritto, o None dopo il messaggio: dev'essere un intero
        fra 1 e i giocatori, e di nessun altro."""
        try:
            numero = int(testo)
        except ValueError:
            numero = 0
        if not 1 <= numero <= len(self.nomi):
            self._messaggio(_("Numero non valido"), _("Scrivi un numero intero da 1 a {quanti}.").format(quanti=len(self.nomi)))
            return None
        altro = next((a for a, n in self.numeri.items() if n == numero and a != chi), None)
        if altro is not None:
            self._messaggio(
                _("Numero già dato"),
                _("Il numero {numero} è già di {nome}. Prima toglilo a lui, oppure usa Togli tutti i numeri per riscriverli da capo.").format(numero=numero, nome=self.nomi[altro]),
            )
            return None
        return numero

    def on_sorteggia(self, event):
        """Un sorteggio nuovo, al posto dei numeri che ci sono."""
        play_sound("sorteggio")
        self._sorteggia()
        self.lista.SetFocus()

    def on_togli(self, event):
        """Nessun giocatore ha piu' un numero: si scrivono a mano, con la
        lista in ordine alfabetico."""
        play_sound("numeri_tolti")
        self.numeri = dict.fromkeys(self.nomi)
        self.righe = sorted(self.nomi, key=lambda chi: self.nomi[chi].lower())
        self._aggiorna(0)
        self.lista.SetFocus()

    def on_conferma(self, event):
        """Con tutti i numeri al loro posto chiude la finestra e li lascia in
        numeri_confermati; altrimenti dice a chi mancano."""
        if not numeri_completi(self.numeri):
            senza = [self.nomi[chi] for chi in self.righe if self.numeri.get(chi) is None]
            self._messaggio(
                _("Sorteggio incompleto"),
                _("Manca ancora il numero di questi giocatori:\n{nomi}").format(nomi="\n".join(senza)),
            )
            self._aggiorna(next(i for i, chi in enumerate(self.righe) if self.numeri.get(chi) is None))
            self.lista.SetFocus()
            return
        self.numeri_confermati = dict(self.numeri)
        self.EndModal(wx.ID_OK)

    def on_annulla(self, event):
        """Chiude senza creare niente: il girone resta in preparazione."""
        play_sound("cancellato")
        self.EndModal(wx.ID_CANCEL)
