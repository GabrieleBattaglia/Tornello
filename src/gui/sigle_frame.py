# Tornello, la finestra principale: le sigle del pie' di pagina si spiegano.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
# 27/12/2026: nasce con la 13.0.0, issue 118.

"""Entrando col cursore in una sigla del pie' di pagina, o nel suo valore, lo
screen reader ne dice il nome; fermi dieci secondi, la spiegazione lunga
(issue 118).

E' il meccanismo della barra di stato di MESS, gui/finestra.py, riportato con
le stesse regole. Parla soltanto il cursore che si muove: ne' l'arrivo sulla
barra ne' la riscrittura del testo. Con i tasti che cambiano riga si tace,
perche' si vuole leggere la riga. Il cursor routing del display braille non
manda ne' tasti ne' clic: si vede guardando il cursore finche' la barra ha il
fuoco."""

import wx

import annunci
import sigle

TASTI_DI_RIGA = frozenset({
    wx.WXK_UP, wx.WXK_DOWN, wx.WXK_NUMPAD_UP, wx.WXK_NUMPAD_DOWN, wx.WXK_PAGEUP, wx.WXK_PAGEDOWN, wx.WXK_NUMPAD_PAGEUP, wx.WXK_NUMPAD_PAGEDOWN,
})
# Questi cambiano riga soltanto con Ctrl.
TASTI_DI_INIZIO_E_FINE = frozenset({wx.WXK_HOME, wx.WXK_END, wx.WXK_NUMPAD_HOME, wx.WXK_NUMPAD_END})
MODIFICATORI = frozenset({wx.WXK_SHIFT, wx.WXK_CONTROL, wx.WXK_ALT, wx.WXK_WINDOWS_LEFT, wx.WXK_WINDOWS_RIGHT})
CONTROLLO_DEL_CURSORE_MS = 150
ATTESA_DELLA_SPIEGAZIONE_LUNGA_MS = 10_000


class SigleFrame:
    """Le spiegazioni delle sigle, nella finestra principale."""

    def _prepara_le_sigle(self):
        """Dal costruttore, quando la barra di stato c'e'."""
        self._spiegazioni_delle_sigle = {}
        self._sigla_sotto_il_cursore = None
        self._posizione_nota = None
        # Il tasto che sta muovendo il cursore, finche' non si lascia.
        self._tasto_della_mossa = None
        # La sigla di cui si e' detto il nome e che aspetta la spiegazione.
        self._sigla_detta = None
        self._controllo_del_cursore = None
        self._attesa_lunga = None
        self.status_text.Bind(wx.EVT_KEY_DOWN, self._tasto_giu_nella_barra)
        self.status_text.Bind(wx.EVT_KEY_UP, self._mossa_nella_barra)
        self.status_text.Bind(wx.EVT_LEFT_UP, self._clic_nella_barra)

    def _spiegazione_della_sigla(self, sigla):
        """Il nome e la spiegazione dal manuale, che si legge la prima volta;
        None senza una sigla o senza il manuale."""
        if sigla is None:
            return None
        if not self._spiegazioni_delle_sigle:
            self._spiegazioni_delle_sigle = sigle.dal_manuale(self._leggi_manuale())
        return self._spiegazioni_delle_sigle.get(sigla)

    def _sigla_al_cursore(self):
        _trovata, colonna, riga = self.status_text.PositionToXY(self.status_text.GetInsertionPoint())
        return sigle.sigla_alla_colonna(self.status_text.GetLineText(riga), colonna)

    def _posto_da_tenere(self):
        """Prima di riscrivere la barra: colonna, riga e righe che mancano
        alla fine, se chi legge c'e' gia' sopra. None se il fuoco e' altrove,
        o ci sta arrivando: allora si riparte dal messaggio di stato, che puo'
        essere nuovo (decisione di Gabriele del 28 dicembre 2026). In MESS il
        cursore resta sempre."""
        fuoco = self.FindFocus()
        if not self._pie_di_pagina_col_focus or not (fuoco is None or fuoco is self or fuoco is self.status_text):
            return None
        _trovata, colonna, riga = self.status_text.PositionToXY(self.status_text.GetInsertionPoint())
        return colonna, riga, self.status_text.GetNumberOfLines() - riga if sigle.di_sigle(self.status_text.GetLineText(riga)) else None

    def _rimetti_il_cursore(self, posto):
        """Dopo la riscrittura, il cursore alla riga e alla colonna di prima; a
        fine riga se la riga si e' accorciata. Le righe delle sigle si contano
        dal fondo: il messaggio di stato puo' averne piu' di una."""
        colonna, riga, dal_fondo = posto
        righe = self.status_text.GetNumberOfLines()
        riga = min(max(riga if dal_fondo is None else righe - dal_fondo, 0), max(righe - 1, 0))
        self.status_text.SetInsertionPoint(self.status_text.XYToPosition(min(colonna, max(self.status_text.GetLineLength(riga), 0)), riga))

    def _ricorda_il_cursore(self):
        """La sigla e la posizione del cursore si ricordano in silenzio; se la
        sigla e' un'altra, la spiegazione lunga non parte piu'."""
        sigla = self._sigla_al_cursore()
        if sigla != self._sigla_sotto_il_cursore:
            self._ferma_la_spiegazione_lunga()
            self._sigla_detta = None
        self._sigla_sotto_il_cursore = sigla
        self._posizione_nota = self.status_text.GetInsertionPoint()

    def _sigle_all_arrivo(self):
        """Il fuoco arriva sulla barra: non e' una mossa, e la sigla sotto il
        cursore si ricorda soltanto."""
        self._tasto_della_mossa = None
        self._ricorda_il_cursore()
        self._ferma_il_controllo()
        self._controllo_del_cursore = wx.CallLater(CONTROLLO_DEL_CURSORE_MS, self._controlla_il_cursore)

    def _sigle_all_uscita(self):
        self._ferma_il_controllo()
        self._ferma_la_spiegazione_lunga()
        self._sigla_detta = None

    def _tasto_giu_nella_barra(self, event):
        """Si ricorda il tasto che muove il cursore, anche ripetuto; i
        modificatori da soli non lo muovono."""
        if event.GetKeyCode() not in MODIFICATORI:
            self._tasto_della_mossa = (event.GetKeyCode(), event.ControlDown())
        event.Skip()

    def _mossa_nella_barra(self, event):
        """Il tasto si lascia: conta quello che ha mosso il cursore, perche'
        con Ctrl+Giu' si lascia spesso Ctrl prima della freccia. Un tasto
        tenuto giu' parla una volta sola; con NVDA, che a ogni ripetizione
        rimanda il tasto premuto e lasciato, a ogni sigla in cui si entra."""
        event.Skip()
        tasto = self._tasto_della_mossa or (event.GetKeyCode(), event.ControlDown())
        self._tasto_della_mossa = None
        self._segui_il_cursore(tasto)

    def _clic_nella_barra(self, event):
        event.Skip()
        self._segui_il_cursore(None)

    def _controlla_il_cursore(self):
        """Ogni CONTROLLO_DEL_CURSORE_MS, finche' la barra ha il fuoco: un
        cursore mosso senza tasti si segue come un clic. Mentre un tasto e'
        giu' lo segue il tasto, quando si lascia."""
        if not self or self.IsBeingDeleted():
            return
        if self._tasto_della_mossa is None:
            self._segui_il_cursore(None)
        self._controllo_del_cursore = wx.CallLater(CONTROLLO_DEL_CURSORE_MS, self._controlla_il_cursore)

    def _ferma_il_controllo(self):
        if self._controllo_del_cursore is not None:
            self._controllo_del_cursore.Stop()
            self._controllo_del_cursore = None

    def _segui_il_cursore(self, tasto):
        """Il cursore si e' forse mosso, col tasto dato, o senza tasti: se e'
        entrato in una sigla se ne dice il nome, dopo quello che lo screen
        reader sta leggendo, e comincia l'attesa della spiegazione lunga.
        Dentro la stessa sigla ogni mossa la fa ripartire; uscendo sullo spazio
        e rientrando il nome si ridice."""
        posizione = self.status_text.GetInsertionPoint()
        if posizione == self._posizione_nota:
            return
        self._posizione_nota = posizione
        sigla = self._sigla_al_cursore()
        if sigla == self._sigla_sotto_il_cursore:
            if sigla is not None and sigla == self._sigla_detta:
                self._aspetta_la_spiegazione_lunga()
            return
        self._sigla_sotto_il_cursore = sigla
        self._ferma_la_spiegazione_lunga()
        self._sigla_detta = None
        di_riga = tasto is not None and (tasto[0] in TASTI_DI_RIGA or (tasto[0] in TASTI_DI_INIZIO_E_FINE and tasto[1]))
        spiegazione = None if di_riga else self._spiegazione_della_sigla(sigla)
        if spiegazione is None:
            return
        self._sigla_detta = sigla
        annunci.breve(spiegazione.nome, self.settings)
        self._aspetta_la_spiegazione_lunga()

    def _aspetta_la_spiegazione_lunga(self):
        self._ferma_la_spiegazione_lunga()
        self._attesa_lunga = wx.CallLater(ATTESA_DELLA_SPIEGAZIONE_LUNGA_MS, self._spiega_a_lungo)

    def _ferma_la_spiegazione_lunga(self):
        if self._attesa_lunga is not None:
            self._attesa_lunga.Stop()
            self._attesa_lunga = None

    def _spiega_a_lungo(self):
        """Il cursore e' rimasto fermo nella sigla di cui si e' detto il nome:
        la spiegazione, una volta sola per ingresso."""
        self._attesa_lunga = None
        if not self or self.IsBeingDeleted():
            return
        sigla = self._sigla_al_cursore()
        if sigla is None or sigla != self._sigla_detta:
            return
        self._sigla_detta = None
        annunci.breve(self._spiegazione_della_sigla(sigla).spiegazione, self.settings)
