"""La finestra dei numeri delle squadre di uno svizzero (issue 92, tappa 14).

Si apre prima del turno 1. I numeri, i TPN del regolamento, vengono dalla media
Elo e decidono gli abbinamenti a pari punteggio, i colori del turno 1 e
l'ordine dei tavoli; dopo non cambiano piu' (C.04.6, articolo 1.1). L'arbitro
puo' spostare una squadra piu' su o piu' giu', e le altre scalano: ogni squadra
ha sempre il suo numero.

E' la finestra del sorteggio dei gironi, con altri pulsanti: alla conferma
lascia i numeri in numeri_confermati, e il turno 1 lo abbina la finestra
principale.
"""

import builtins

import wx

from abbinamento_squadre import numeri_delle_squadre
from gui.dialogs.sorteggio_dialog import SorteggioDialog
from squadre import media_intera, numeri_dalla_media, squadra, squadre
from utils import play_sound

_ = getattr(builtins, "_", lambda s: s)


class NumeriSquadreDialog(SorteggioDialog):
    """La finestra Numeri delle squadre.

    I controlli, nell'ordine del tasto TAB: la Situazione; la lista Squadre e
    numeri, in ordine di numero, dove INVIO scrive il numero della squadra
    scelta; i pulsanti Numero della squadra, Sposta su, Sposta giu', Numeri
    dalla media Elo, Conferma e Annulla, che risponde anche a ESC. I numeri
    cambiati a mano non si perdono senza una domanda.
    """

    def _titolo(self):
        return _("Numeri delle squadre")

    def _pulsanti_propri(self, panel):
        self.btn_numero = wx.Button(panel, label=_("&Numero della squadra"))
        self.btn_su = wx.Button(panel, label=_("Sposta s&u"))
        self.btn_giu = wx.Button(panel, label=_("Sposta &giù"))
        self.btn_media = wx.Button(panel, label=_("Numeri dalla &media Elo"))
        self.btn_numero.Bind(wx.EVT_BUTTON, self.on_numero)
        self.btn_su.Bind(wx.EVT_BUTTON, lambda _evento: self._sposta(-1))
        self.btn_giu.Bind(wx.EVT_BUTTON, lambda _evento: self._sposta(1))
        self.btn_media.Bind(wx.EVT_BUTTON, self.on_media)
        return self.btn_numero, self.btn_su, self.btn_giu, self.btn_media

    # Lo stato.

    def _sorteggia(self):
        """I numeri all'apertura: quelli che le squadre hanno gia', o quelli
        della media Elo."""
        self.all_apertura = numeri_delle_squadre(self.torneo)
        self._numera(self.all_apertura)
        if self.numeri != numeri_dalla_media(self.torneo):
            self.a_mano = set(self.numeri)
            self._aggiorna(0)

    def _numera(self, numeri):
        self.numeri = dict(numeri)
        self.a_mano.clear()
        self.righe = sorted(self.nomi, key=self.numeri.get)
        self._aggiorna(0)

    def _riga(self, chi):
        media = media_intera(self.torneo, squadra(self.torneo, chi))
        return _("{numero}. {nome}, media Elo {media}").format(numero=self.numeri[chi], nome=self.nomi[chi], media=media)

    def _righe_della_situazione(self):
        righe = [_("Squadre: {giocatori}, turni: {turni}").format(giocatori=len(self.nomi), turni=self.torneo.get("total_rounds"))]
        if len(self.nomi) % 2:
            righe.append(_("A ogni turno una squadra riposa."))
        ritirate = [s["name"] for s in squadre(self.torneo) if s.get("withdrawn")]
        if ritirate:
            righe.append(_("Ritirate, fuori dal torneo: {nomi}").format(nomi=", ".join(ritirate)))
        return [
            *righe,
            _("Numeri cambiati a mano.") if self.a_mano else _("Numeri dalla media Elo."),
            _("Dal turno 1 non cambiano più."),
            _("INVIO su una squadra scrive il suo numero."),
            _("Le altre squadre scalano."),
        ]

    def _metti_al_posto(self, chi, posto):
        """La squadra prende il numero posto, e quelle in mezzo scalano di
        uno."""
        self.righe.remove(chi)
        self.righe.insert(posto - 1, chi)
        self.numeri = {altra: n for n, altra in enumerate(self.righe, 1)}
        self.a_mano = set() if self.numeri == numeri_dalla_media(self.torneo) else set(self.numeri)
        play_sound("numero_del_sorteggio")
        self._aggiorna(posto - 1)

    def _domanda_dei_numeri(self):
        """Senza un conto: spostando una squadra cambiano anche i numeri di
        altre."""
        return _("Numeri cambiati a mano"), _("I numeri cambiati a mano si perdono. Vuoi continuare?")

    # Gli eventi.

    def on_annulla(self, event):
        """Annullando i numeri di prima restano: la domanda serve soltanto se
        in questa finestra e' cambiato qualcosa."""
        if self.numeri == self.all_apertura:
            self.a_mano.clear()
        super().on_annulla(event)

    def on_numero(self, event):
        """Chiede il numero nuovo della squadra scelta."""
        indice = self.lista.GetSelection()
        self.lista.SetFocus()
        if indice == wx.NOT_FOUND:
            play_sound("errore")
            return
        chi = self.righe[indice]
        dlg = wx.TextEntryDialog(
            self,
            _("Numero di {nome}, da 1 a {quanti}. Le altre squadre scalano:").format(nome=self.nomi[chi], quanti=len(self.nomi)),
            _("Numero della squadra"),
            str(self.numeri[chi]),
        )
        esito, testo = dlg.ShowModal(), dlg.GetValue().strip()
        dlg.Destroy()
        if esito != wx.ID_OK:
            return
        posto = int(testo) if testo.isdecimal() else 0
        if not 1 <= posto <= len(self.nomi):
            self._messaggio(_("Numero non valido"), _("Scrivi un numero intero da 1 a {quanti}.").format(quanti=len(self.nomi)))
        elif posto != self.numeri[chi]:
            self._metti_al_posto(chi, posto)

    def _sposta(self, passo):
        indice = self.lista.GetSelection()
        self.lista.SetFocus()
        if indice == wx.NOT_FOUND or not 0 <= indice + passo < len(self.righe):
            play_sound("errore")
            return
        self._metti_al_posto(self.righe[indice], indice + passo + 1)

    def on_media(self, event):
        """I numeri tornano quelli della media Elo."""
        if not self._si_possono_perdere():
            return
        play_sound("conferma")
        self._numera(numeri_dalla_media(self.torneo))
        self.lista.SetFocus()
