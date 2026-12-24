"""La larghezza dell'albero e l'altezza della barra di stato, a scelta e
ricordate, dalla 12.1.0. Issue 107.

L'albero va dal 15 all'85 per cento della finestra, la barra di stato dalle
sue tre righe al 30 per cento, col mouse o nella scheda Disposizione delle
impostazioni. Chi non sceglie niente ha le misure di prima, che non sono
percentuali. La finestra e' vera e si mostra sul desktop nascosto, come in
test_fuoco_alla_chiusura.py: il mouse arriva come messaggi di Windows ai
controlli, mai con SendInput, che andrebbe al desktop di chi lavora.
"""

import ctypes
import json
import math
import sys
import traceback
from ctypes import wintypes
from itertools import pairwise

import pytest
import test_fuoco_alla_chiusura as finestre_vere

from gui import misure

pytestmark = [
    pytest.mark.finestre_vere,
    pytest.mark.skipif(sys.platform != "win32", reason="il desktop nascosto esiste solo in Windows"),
]
principale = finestre_vere.principale


@pytest.fixture(autouse=True)
def nessun_errore_nei_gestori(app_grafica, monkeypatch):
    """Un errore dentro un gestore di wx non ferma la prova: finisce in
    sys.excepthook, e nel programma vero apre la finestra Errore Imprevisto.
    Qui la prova fallisce, anche se l'errore nasce costruendo la finestra.
    Prima si lasciano passare le chiamate rinviate dalle prove degli altri
    file, a finestre che non ci sono piu'."""
    errori = []
    monkeypatch.setattr(sys, "excepthook", lambda *errore: errori.append("".join(traceback.format_exception(*errore))))
    finestre_vere._attendi(lambda: False, 0.05)
    errori.clear()
    yield
    assert not errori, "\n".join(errori)


WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x200, 0x201, 0x202
MK_LBUTTON = 1
WS_TABSTOP, GWL_STYLE = 0x00010000, -16
ALBERO, BARRA = "tree_width_percent", "status_height_percent"


def _user32():
    user32 = ctypes.WinDLL("user32")
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetNextDlgTabItem.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.BOOL]
    user32.GetNextDlgTabItem.restype = wintypes.HWND
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    return user32


def _assesta():
    """Lascia passare gli eventi e le chiamate rinviate."""
    finestre_vere._attendi(lambda: False, 0.15)


def _mouse(controllo, messaggio, x, y, premuto=True):
    """Un messaggio del mouse a un punto dello schermo."""
    punto = controllo.ScreenToClient((x, y))
    _user32().SendMessageW(controllo.GetHandle(), messaggio, MK_LBUTTON if premuto else 0, (punto.y & 0xFFFF) << 16 | (punto.x & 0xFFFF))


def _trascina(controllo, da, a):
    _mouse(controllo, WM_LBUTTONDOWN, *da)
    meta = ((da[0] + a[0]) // 2, (da[1] + a[1]) // 2)
    for punto in (meta, a):
        _mouse(controllo, WM_MOUSEMOVE, *punto)
    _mouse(controllo, WM_LBUTTONUP, *a, premuto=False)
    _assesta()


def _trascina_la_barra(principale, albero):
    """La barra fra testo e albero, dove l'albero prende quella percentuale."""
    splitter = principale.splitter
    larghezza = splitter.GetClientSize().width
    origine = splitter.ClientToScreen((0, 0))
    y = origine.y + 60
    arrivo = larghezza - splitter.GetSashSize() - round(larghezza * albero / 100)
    _trascina(splitter, (origine.x + splitter.GetSashPosition() + 1, y), (origine.x + arrivo + 1, y))


def _trascina_il_bordo(principale, punti):
    """Il bordo sopra la barra di stato, in su di tanti punti."""
    bordo = principale.bordo_della_barra
    x, y = bordo.ClientToScreen((40, 2))
    _trascina(bordo, (x, y), (x, y - punti))


def _largo(principale):
    return 100 * principale.right_pane.GetSize().width / principale.splitter.GetClientSize().width


def _alto(principale):
    return 100 * principale.status_text.GetSize().height / principale.top_panel.GetClientSize().height


def _nel_file():
    from gui import settings

    with open(settings.SETTINGS_FILE, encoding="utf-8") as file:
        return json.load(file)


def _scegli(principale, **valori):
    principale.settings.update(valori)
    principale.apply_theme()
    principale._disponi_l_albero()
    _assesta()


# I valori.


@pytest.mark.parametrize(
    ("valore", "atteso"),
    [(None, None), (40, 40), (41.5, 41.5), (3, 15), (99, 85), ("40", None), (True, None), ([40], None), (math.nan, None), (math.inf, None)],
)
def test_la_percentuale_scritta_nel_file(valore, atteso):
    """Un file scritto a mano non ferma l'avvio."""
    assert misure.scelta({ALBERO: valore}, ALBERO, 15, 85) == atteso
    assert misure.scelta({}, ALBERO, 15, 85) is None


def test_di_fabbrica_non_ci_sono_percentuali():
    from gui.settings import DEFAULT_SETTINGS

    assert DEFAULT_SETTINGS[ALBERO] is None and DEFAULT_SETTINGS[BARRA] is None


# La finestra.


def test_chi_non_sceglie_ha_le_misure_di_prima(principale):
    """Settecento punti per il testo, finche' ci stanno, e tre righe per la
    barra; cambiando la misura della finestra il testo resta com'e'."""
    principale.SetClientSize((1200, 640))
    _assesta()
    principale._disponi_l_albero()
    assert principale.splitter.GetSashPosition() == principale.FromDIP(700)
    assert principale.status_text.GetSize().height == principale._tre_righe
    principale.SetClientSize((1100, 600))
    _assesta()
    assert principale.splitter.GetSashPosition() == principale.FromDIP(700)
    assert principale.status_text.GetSize().height == principale._tre_righe
    # Il bordo sta nei cinque punti che c'erano gia' fra le due parti.
    sotto = principale.splitter.GetRect().GetBottom() + 1
    assert principale.bordo_della_barra.GetRect().y == sotto and principale.bordo_della_barra.GetSize().height == 5
    assert principale.lbl_status.GetRect().y == sotto + 5


@pytest.mark.parametrize("albero", [15, 40, 63.5, 85])
def test_l_albero_tiene_la_sua_percentuale(principale, albero):
    _scegli(principale, **{ALBERO: albero})
    un_punto = 100 / principale.splitter.GetClientSize().width
    assert abs(_largo(principale) - albero) <= un_punto
    for misura in ((900, 560), (1150, 620), (500, 400)):
        principale.SetClientSize(misura)
        _assesta()
        assert abs(_largo(principale) - albero) <= 100 / principale.splitter.GetClientSize().width, misura


def test_la_barra_di_stato_tiene_la_sua_percentuale(principale):
    _scegli(principale, **{BARRA: 25})
    for misura in ((1000, 640), (900, 560)):
        principale.SetClientSize(misura)
        _assesta()
        assert abs(_alto(principale) - 25) <= 100 / principale.top_panel.GetClientSize().height


def test_le_tre_righe_vincono_sulla_percentuale(principale):
    """Il minimo e' in righe, e non in percentuale: se no gli indicatori
    sparirebbero col carattere grande o la finestra bassa."""
    _scegli(principale, **{BARRA: 1})
    assert principale.status_text.GetSize().height == principale._tre_righe
    _scegli(principale, dialog_font_size=48, **{BARRA: 30})
    principale.SetClientSize((900, 500))
    _assesta()
    assert principale._tre_righe > 150 and principale.status_text.GetSize().height == principale._tre_righe
    # Anche trascinando non si scende sotto, e non si sale.
    _trascina_il_bordo(principale, 60)
    assert principale.status_text.GetSize().height == principale._tre_righe


# Il mouse.


def test_la_barra_trascinata_si_ricorda(principale):
    import wx

    principale.main_text.SetFocus()
    _assesta()
    _trascina_la_barra(principale, 40)
    assert abs(_largo(principale) - 40) < 0.5
    ricordata = principale.settings[ALBERO]
    assert abs(ricordata - _largo(principale)) <= 0.1 and _nel_file()[ALBERO] == ricordata
    # Chi legge con NVDA non sente niente: il fuoco non si muove.
    assert wx.Window.FindFocus() is principale.main_text
    principale.SetClientSize((1000, 600))
    _assesta()
    assert abs(_largo(principale) - ricordata) < 0.2


@pytest.mark.parametrize(("voluta", "limite"), [(4, 15), (97, 85)])
def test_la_barra_si_ferma_ai_limiti(principale, voluta, limite):
    _trascina_la_barra(principale, 50)
    _trascina_la_barra(principale, voluta)
    assert abs(_largo(principale) - limite) < 0.2 and principale.settings[ALBERO] == pytest.approx(limite, abs=0.1)


def test_un_clic_sulla_barra_non_e_una_scelta(principale):
    """wx manda gli stessi eventi di uno spostamento."""
    _un_clic(principale)
    assert principale.settings[ALBERO] is None
    assert principale.splitter.GetMinimumPaneSize() == principale.FromDIP(misure.PANNELLO_MINIMO)
    _scegli(principale, **{ALBERO: 41.7})
    _un_clic(principale)
    assert principale.settings[ALBERO] == 41.7


def _un_clic(principale):
    splitter = principale.splitter
    x, y = splitter.ClientToScreen((splitter.GetSashPosition() + 1, 60))
    _mouse(splitter, WM_LBUTTONDOWN, x, y)
    _mouse(splitter, WM_LBUTTONUP, x, y, premuto=False)
    _assesta()


@pytest.mark.parametrize("scelta", [None, 40])
def test_il_mouse_tolto_a_meta_rimette_la_barra(principale, scelta):
    """Senza, il cambio di misura dopo sembrava una scelta, e l'albero restava
    al quindici per cento."""
    principale.SetClientSize((1100, 640))
    _scegli(principale, **{ALBERO: scelta})
    splitter = principale.splitter
    prima = splitter.GetSashPosition()
    x, y = splitter.ClientToScreen((prima + 1, 60))
    _mouse(splitter, WM_LBUTTONDOWN, x, y)
    _mouse(splitter, WM_MOUSEMOVE, x - 90, y)
    assert splitter.GetSashPosition() != prima
    ctypes.WinDLL("user32").ReleaseCapture()
    _assesta()
    assert splitter.GetSashPosition() == prima
    principale.SetClientSize((560, 420))
    _assesta()
    assert principale.settings[ALBERO] == scelta


def test_la_finestra_che_cambia_misura_non_e_una_scelta(principale):
    """wx sposta la barra anche da se', quando la finestra si stringe, e lo
    dice con lo stesso evento del mouse."""
    for misura in ((600, 420), (1100, 640), (480, 380), (1000, 600)):
        principale.SetClientSize(misura)
        _assesta()
    assert principale.settings[ALBERO] is None and principale.settings[BARRA] is None


def test_il_bordo_trascinato_si_ricorda(principale):
    import wx

    principale.tree_ctrl.SetFocus()
    _assesta()
    prima = principale.status_text.GetSize().height
    _trascina_il_bordo(principale, 40)
    assert principale.status_text.GetSize().height == prima + 40
    assert principale.settings[BARRA] == pytest.approx(_alto(principale), abs=0.06) and _nel_file()[BARRA] == principale.settings[BARRA]
    assert wx.Window.FindFocus() is principale.tree_ctrl
    # Al massimo il trenta per cento, e non meno delle tre righe.
    _trascina_il_bordo(principale, 5000)
    assert _alto(principale) == pytest.approx(30, abs=0.2) and principale.settings[BARRA] <= 30
    _trascina_il_bordo(principale, -5000)
    assert principale.status_text.GetSize().height == principale._tre_righe


def test_un_clic_sul_bordo_non_e_una_scelta(principale):
    bordo = principale.bordo_della_barra
    x, y = bordo.ClientToScreen((40, 2))
    _mouse(bordo, WM_LBUTTONDOWN, x, y)
    _mouse(bordo, WM_LBUTTONUP, x, y, premuto=False)
    _assesta()
    assert principale.settings[BARRA] is None and not bordo.HasCapture()


def test_il_mouse_tolto_a_meta_rimette_l_altezza(principale):
    import wx

    bordo, prima = principale.bordo_della_barra, principale.status_text.GetSize().height
    x, y = bordo.ClientToScreen((40, 2))
    _mouse(bordo, WM_LBUTTONDOWN, x, y)
    _mouse(bordo, WM_MOUSEMOVE, x, y - 30)
    assert principale.status_text.GetSize().height == prima + 30
    bordo.GetEventHandler().ProcessEvent(wx.MouseCaptureLostEvent(bordo.GetId()))
    if bordo.HasCapture():
        bordo.ReleaseMouse()
    _mouse(bordo, WM_LBUTTONUP, x, y - 30, premuto=False)
    _assesta()
    assert principale.status_text.GetSize().height == prima and principale.settings[BARRA] is None


# Il tabulatore e lo screen reader.


def test_il_tabulatore_non_si_ferma_sulle_barre(principale):
    """Dal testo all'albero, alla barra di stato e di nuovo al testo, come
    prima della 12.1.0."""
    user32 = _user32()
    giro = [principale.main_text, principale.tree_ctrl, principale.status_text, principale.main_text]
    for da, a in pairwise(giro):
        assert user32.GetNextDlgTabItem(principale.GetHandle(), da.GetHandle(), False) == a.GetHandle()
    bordo = principale.bordo_della_barra
    assert not user32.GetWindowLongW(bordo.GetHandle(), GWL_STYLE) & WS_TABSTOP
    assert not bordo.AcceptsFocus() and not bordo.AcceptsFocusFromKeyboard() and not bordo.CanAcceptFocus()
    assert bordo.GetLabel() == ""


# Le impostazioni.


@pytest.fixture
def impostazioni(principale):
    from gui.dialogs.visual_settings_dialog import VisualSettingsDialog

    aperte = []

    def apri(**valori):
        _scegli(principale, **valori)
        dialogo = VisualSettingsDialog(principale, principale.settings, principale.misure_della_finestra())
        aperte.append(dialogo)
        return dialogo

    yield apri
    for dialogo in aperte:
        dialogo.Destroy()


def _pulsante(dialogo, etichetta):
    import wx

    trovati = [c for c in _discendenti(dialogo) if isinstance(c, wx.Button) and c.GetLabel() == etichetta]
    assert len(trovati) == 1
    return trovati[0]


def _discendenti(finestra):
    for figlio in finestra.GetChildren():
        yield figlio
        yield from _discendenti(figlio)


def _premi(pulsante):
    import wx

    pulsante.GetEventHandler().ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, pulsante.GetId()))


def test_i_campi_dicono_le_misure_in_vigore(impostazioni, principale):
    import wx

    dialogo = impostazioni()
    assert dialogo.spin_albero.GetValue() == round(_largo(principale)) and dialogo.spin_barra.GetValue() == dialogo.misure.barra_minima
    assert (dialogo.spin_albero.GetMin(), dialogo.spin_albero.GetMax(), dialogo.spin_barra.GetMax()) == (15, 85, 30)
    assert dialogo.spin_barra.GetMin() == math.ceil(100 * principale._tre_righe / principale.top_panel.GetClientSize().height)
    # L'etichetta subito prima del campo, da cui NVDA prende il nome.
    for campo, parola in ((dialogo.spin_albero, "Centro comandi"), (dialogo.spin_barra, "barra di stato")):
        fratelli = [c for c in campo.GetParent().GetChildren() if not isinstance(c, wx.TextCtrl)]
        prima = fratelli[fratelli.index(campo) - 1]
        assert isinstance(prima, wx.StaticText) and parola in prima.GetLabel() and str(campo.GetMin()) in prima.GetLabel()


@pytest.mark.parametrize("valori", [{ALBERO: None, BARRA: None}, {ALBERO: 41.7, BARRA: 22.3}])
def test_ok_senza_toccare_niente_non_cambia_le_misure(impostazioni, valori):
    """Un decimale non si arrotonda, e le misure di fabbrica restano quelle di
    fabbrica, non la loro percentuale su questo schermo."""
    scelte = impostazioni(**valori).get_settings()
    assert {chiave: scelte[chiave] for chiave in valori} == valori


def test_un_valore_scritto_vale(impostazioni):
    dialogo = impostazioni()
    dialogo.spin_albero.SetValue(77)
    dialogo.spin_barra.SetValue(28)
    scelte = dialogo.get_settings()
    assert (scelte[ALBERO], scelte[BARRA]) == (77, 28)


def test_ripristina_le_due_misure(impostazioni, principale):
    """Torna a quelle di fabbrica, e solo quelle; il resto lo fa Reset
    Default, che le riporta anche lui."""
    dialogo = impostazioni(font_size=20, **{ALBERO: 30, BARRA: 28})
    spostato = []
    dialogo.spin_albero.SetFocus = lambda: spostato.append("albero")
    _premi(_pulsante(dialogo, "Ripristina le due misure"))
    scelte = dialogo.get_settings()
    assert (scelte[ALBERO], scelte[BARRA], scelte["font_size"]) == (None, None, 20)
    assert dialogo.spin_albero.GetValue() == dialogo.misure.albero_di_fabbrica and spostato == ["albero"]
    altra = impostazioni(**{ALBERO: 30, BARRA: 28})
    altra.on_volume_change = lambda _evento: None
    _premi(_pulsante(altra, "Reset Default"))
    scelte = altra.get_settings()
    assert (scelte[ALBERO], scelte[BARRA], scelte["font_size"]) == (None, None, 12)


def test_dalle_impostazioni_alla_finestra_e_ritorno(principale, monkeypatch):
    import wx

    from gui.dialogs.visual_settings_dialog import VisualSettingsDialog

    principale.SetClientSize((1200, 640))
    _assesta()

    def scrivi(dialogo):
        dialogo.spin_albero.SetValue(35)
        dialogo.spin_barra.SetValue(27)
        return wx.ID_OK

    monkeypatch.setattr(VisualSettingsDialog, "ShowModal", scrivi)
    principale.on_preferences(None)
    _assesta()
    assert abs(_largo(principale) - 35) < 0.2 and abs(_alto(principale) - 27) < 0.3
    assert (_nel_file()[ALBERO], _nel_file()[BARRA]) == (35, 27)

    def ripristina(dialogo):
        dialogo._ripristina_le_misure()
        return wx.ID_OK

    monkeypatch.setattr(VisualSettingsDialog, "ShowModal", ripristina)
    principale.on_preferences(None)
    _assesta()
    assert principale.splitter.GetSashPosition() == principale.FromDIP(700) and principale.status_text.GetSize().height == principale._tre_righe
    assert _nel_file()[ALBERO] is None


def test_ripristina_rimette_a_posto_un_albero_mai_scelto(principale, monkeypatch):
    """Stringendo la finestra wx sposta la barra, e allargandola non la
    riporta: un OK per altro la lascia li', Ripristina la rimette."""
    import wx

    from gui.dialogs.visual_settings_dialog import VisualSettingsDialog

    for largo in (1200, 700, 1200):
        principale.SetClientSize((largo, 640))
        _assesta()
    spostata = principale.splitter.GetSashPosition()
    assert spostata < principale.FromDIP(700)
    monkeypatch.setattr(VisualSettingsDialog, "ShowModal", lambda _dialogo: wx.ID_OK)
    principale.on_preferences(None)
    _assesta()
    assert principale.splitter.GetSashPosition() == spostata
    monkeypatch.setattr(VisualSettingsDialog, "ShowModal", lambda dialogo: dialogo._ripristina_le_misure() or wx.ID_OK)
    principale.on_preferences(None)
    _assesta()
    assert principale.splitter.GetSashPosition() == principale.FromDIP(700) and principale.settings[ALBERO] is None


def test_alla_riapertura_le_misure_ci_sono_ancora(principale, monkeypatch):
    """Tornello chiuso e riaperto, col file delle impostazioni."""
    import gui.main_frame as mf
    from gui.settings import load_settings

    _trascina_la_barra(principale, 40)
    _trascina_il_bordo(principale, 40)
    larga, alta = principale.settings[ALBERO], principale.settings[BARRA]
    riaperta = mf.MainFrame(None, "Tornello", load_settings())
    try:
        riaperta._timer_pie_di_pagina.Stop()
        riaperta.Show()
        riaperta.SetClientSize((1000, 600))
        _assesta()
        assert abs(_largo(riaperta) - larga) < 0.2 and abs(_alto(riaperta) - alta) < 0.3
    finally:
        riaperta.Destroy()
        _assesta()
