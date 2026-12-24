"""Le misure della finestra principale scelte da chi vede (issue 107).

Dalla 12.1.0 la larghezza dell'albero e l'altezza della barra di stato si
scelgono, trascinando i bordi col mouse o scrivendo una percentuale nelle
impostazioni, e Tornello le ricorda. Le chiavi sono tree_width_percent, la
parte dell'albero nella larghezza della finestra, e status_height_percent,
quella della barra di stato nell'altezza. None sono le misure di fabbrica, che
non sono percentuali: 700 punti per il testo, tre righe del suo carattere per
la barra.

Decisioni di Gabriele, 22 e 24 dicembre 2026: l'albero va dal 15 all'85 per
cento, la barra di stato fino al 30, e mai sotto le tre righe, che vincono
anche sul 30 se il carattere e' molto grande.
"""

import math
from dataclasses import dataclass

import wx

ALBERO_MINIMO, ALBERO_MASSIMO = 15, 85
BARRA_MASSIMA = 30
# In punti al 100 per cento, da passare a FromDIP: quanto e' largo il testo di
# fabbrica, il minimo dei due pannelli con quella misura, e quello che basta
# quando a decidere e' la percentuale.
TESTO_DI_FABBRICA = 700
PANNELLO_MINIMO = 150
PANNELLO_MINIMO_SCELTO = 40
# Lo spazio che c'era gia' fra i pannelli e la barra di stato.
SPESSORE_DEL_BORDO = 5


def entro(valore, minimo, massimo):
    return max(minimo, min(massimo, valore))


def percentuale(parte, tutto):
    """La parte in percentuale, con un decimale: un punto su mille."""
    return round(100 * parte / tutto, 1) if tutto > 0 else 0.0


def scelta(settings, chiave, minimo, massimo):
    """La percentuale scelta, nei suoi limiti, o None se vale la misura di
    fabbrica. Un valore che non e' un numero, in un file scritto a mano, vale
    come se non ci fosse."""
    valore = settings.get(chiave)
    if isinstance(valore, bool) or not isinstance(valore, (int, float)) or not math.isfinite(valore):
        return None
    return entro(valore, minimo, massimo)


@dataclass(frozen=True)
class Misure:
    """Le misure della finestra principale in percentuali intere, per le
    impostazioni: quelle in vigore, quelle di fabbrica su questa finestra, e
    la minima della barra di stato, le sue tre righe. I valori di partenza
    sono quelli di uno schermo da 1920 per 1080 col carattere 12."""

    albero: int = 63
    albero_di_fabbrica: int = 63
    barra: int = 9
    barra_di_fabbrica: int = 9
    barra_minima: int = 9


class BordoTrascinabile(wx.Window):
    """Il bordo sopra la barra di stato, da trascinare in su e in giu' col
    mouse, come quello fra testo e albero. Sta nello spazio che c'era gia'.
    Non prende mai il fuoco, ne' col tabulatore ne' con un clic, e non ha un
    nome: per lo screen reader non c'e'.
    altezza() dice quanto e' alta la barra quando si comincia, muovi(altezza)
    la cambia mentre si trascina, lascia() arriva quando si rilascia il
    pulsante. Se Windows toglie il mouse a meta', annulla(altezza) rimette
    quella di prima."""

    def __init__(self, genitore, altezza, muovi, lascia):
        # Senza name wx darebbe alla finestra di Windows il testo panel.
        super().__init__(genitore, size=wx.Size(-1, SPESSORE_DEL_BORDO), style=wx.BORDER_NONE, name="")
        self.SetMinSize(wx.Size(-1, SPESSORE_DEL_BORDO))
        self.SetCanFocus(False)
        self.SetCursor(wx.Cursor(wx.CURSOR_SIZENS))
        self._altezza, self._muovi, self._lascia = altezza, muovi, lascia
        # La y dello schermo e l'altezza da cui si e' partiti, mentre si
        # trascina: il bordo si muove con la barra, e le sue coordinate no.
        self._partenza = None
        self.Bind(wx.EVT_LEFT_DOWN, self._premuto)
        self.Bind(wx.EVT_MOTION, self._mosso)
        self.Bind(wx.EVT_LEFT_UP, self._rilasciato)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self._perso)

    def AcceptsFocus(self):
        return False

    def AcceptsFocusFromKeyboard(self):
        return False

    def _y(self, evento):
        return self.ClientToScreen(evento.GetPosition()).y

    def _premuto(self, evento):
        self._partenza = (self._y(evento), self._altezza())
        self.CaptureMouse()

    def _mosso(self, evento):
        if self._partenza is not None:
            y, altezza = self._partenza
            self._muovi(altezza + y - self._y(evento))

    def _rilasciato(self, evento):
        if self._partenza is None:
            return
        mossa = self._y(evento) != self._partenza[0]
        self._partenza = None
        if self.HasCapture():
            self.ReleaseMouse()
        # Un clic senza spostamento non e' una scelta.
        if mossa:
            self._lascia()

    def _perso(self, _evento):
        if self._partenza is not None:
            altezza, self._partenza = self._partenza[1], None
            self._muovi(altezza)
