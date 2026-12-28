"""Le spiegazioni delle sigle del pie' di pagina (issue 118), come le prove
della barra di stato di MESS: la finestra e' quella vera, mai mostrata, e la
voce e' finta, voce_finta di conftest.py."""

import time
from types import SimpleNamespace

import pytest
import wx
from test_numeri_nel_file import _aperto, finestre, principale, suoni  # noqa: F401 - fixture

import annunci
import sigle

NOMI = {
    "GT": "giorno del torneo",
    "TT": "tempo del turno",
    "TC": "turni conclusi",
    "PG": "partite giocate",
    "RT": "risultati del turno",
    "PR": "partite programmate",
    "AR": "arbitri",
    "PN": "PGN",
    "VB": "vittorie del bianco",
    "PA": "patte",
    "VN": "vittorie del nero",
    "FB": "forfeit del bianco",
    "FN": "forfeit del nero",
    "PB": "punteggio del bianco",
    "BK": "backup",
    "FD": "database FIDE",
}


def _manuale():
    from gui.main_frame import MainFrame

    return MainFrame._leggi_manuale()


class TestDalManuale:
    def test_ogni_sigla_ha_nome_e_spiegazione(self):
        voci = sigle.dal_manuale(_manuale())
        assert {sigla: voce.nome for sigla, voce in voci.items()} == NOMI
        assert tuple(NOMI) == sigle.SIGLE
        assert all(v.spiegazione[0].isupper() and v.spiegazione.endswith(".") and len(v.spiegazione) > 30 for v in voci.values())
        assert voci["VB"].spiegazione == "Le vittorie del bianco sulle partite decise, bye esclusi."

    @pytest.mark.parametrize("testo", ["", "1. UN ALTRO MANUALE\n- GT, giorno del torneo: altrove."])
    def test_senza_la_sezione(self, testo):
        assert sigle.dal_manuale(testo) == {}


class TestAllaColonna:
    def test_ogni_colonna_della_riga_vera(self):
        from stats import RIGHE_DEL_PIE_DI_PAGINA, righe_pie_di_pagina

        for valore in ("--", "0.0%", "100.0%", "1000.0%"):
            for riga, chiavi in zip(righe_pie_di_pagina(dict.fromkeys([c for r in RIGHE_DEL_PIE_DI_PAGINA for c in r], valore)), RIGHE_DEL_PIE_DI_PAGINA, strict=True):
                attese = [None if posto == 9 else chiave.upper() for chiave in chiavi for posto in range(10)]
                assert [sigle.sigla_alla_colonna(riga, colonna) for colonna in range(len(riga))] == attese
                assert sigle.sigla_alla_colonna(riga, len(riga)) is None

    @pytest.mark.parametrize("riga", ["", "Pronto.", "GT", "Torneo GT  10.7% salvato.", "GT  10.7%", "XX  10.7% TT  65.6% "])
    def test_il_messaggio_di_stato_non_ha_sigle(self, riga):
        assert {sigle.sigla_alla_colonna(riga, colonna) for colonna in range(-1, len(riga) + 2)} == {None}


@pytest.fixture
def barra(principale):  # noqa: F811
    """La finestra con un torneo aperto e le tre righe della barra."""
    _aperto(principale)
    principale.set_status("Pronto.")
    assert [len(r) for r in principale.status_text.GetValue().splitlines()] == [7, 80, 80]
    yield principale
    principale._sigle_all_uscita()


def _evento(codice=0, ctrl=False):
    saltati = []
    return SimpleNamespace(GetKeyCode=lambda: codice, ControlDown=lambda: ctrl, Skip=lambda: saltati.append(True), saltati=saltati)


def _metti(barra, colonna, riga):
    campo = barra.status_text
    campo.SetInsertionPoint(campo.XYToPosition(colonna, riga))
    assert campo.PositionToXY(campo.GetInsertionPoint())[1:] == (colonna, riga)


def _tasto(barra, colonna, riga, codice=wx.WXK_RIGHT, ctrl=False):
    """Il tasto scende, il cursore va li', il tasto si lascia."""
    giu, su = _evento(codice, ctrl), _evento(codice, ctrl)
    barra._tasto_giu_nella_barra(giu)
    _metti(barra, colonna, riga)
    barra._mossa_nella_barra(su)
    assert giu.saltati and su.saltati


def _detti(voce_finta):
    assert voce_finta.detti == voce_finta.braille
    assert {uscita for uscita, _testo in voce_finta.detti} <= {"nvda"}
    return [testo for _uscita, testo in voce_finta.detti]


class TestIlCursore:
    def test_entrando_in_una_sigla_se_ne_sente_il_nome(self, barra, voce_finta):
        _tasto(barra, 0, 1)
        assert _detti(voce_finta) == ["giorno del torneo"]
        # Dentro la stessa sigla, valore compreso, non si ripete; sullo spazio
        # niente, e rientrando di nuovo.
        for colonna in (1, 2, 5, 8, 9, 8, 10, 11):
            _tasto(barra, colonna, 1)
        assert _detti(voce_finta) == ["giorno del torneo", "giorno del torneo", "tempo del turno"]
        # Sul messaggio di stato non c'e' niente da spiegare.
        _tasto(barra, 3, 0)
        assert len(_detti(voce_finta)) == 3

    def test_tutte_e_sedici(self, barra, voce_finta):
        for riga in (1, 2):
            for indicatore in range(8):
                _tasto(barra, indicatore * 10 + 3, riga)
        assert _detti(voce_finta) == list(NOMI.values())

    def test_i_tasti_che_cambiano_riga_tacciono(self, barra, voce_finta):
        _tasto(barra, 2, 1, wx.WXK_DOWN)
        # Nemmeno muovendosi dentro la sigla in cui si e' arrivati cosi'.
        _tasto(barra, 4, 1)
        assert _detti(voce_finta) == [] and barra._attesa_lunga is None
        for colonna, riga, codice, ctrl in ((12, 2, wx.WXK_PAGEDOWN, False), (0, 0, wx.WXK_HOME, True), (79, 2, wx.WXK_END, True), (75, 1, wx.WXK_NUMPAD_UP, False)):
            _tasto(barra, colonna, riga, codice, ctrl)
        assert _detti(voce_finta) == []
        # Inizio senza Ctrl si muove nella riga, e parla.
        _tasto(barra, 0, 1, wx.WXK_HOME)
        assert _detti(voce_finta) == ["giorno del torneo"]
        # Fine va dopo l'ultima sigla, dove non c'e' niente da dire.
        _tasto(barra, 80, 1, wx.WXK_END)
        assert _detti(voce_finta) == ["giorno del torneo"]

    def test_ctrl_lasciato_prima_della_freccia(self, barra, voce_finta):
        barra._tasto_giu_nella_barra(_evento(wx.WXK_CONTROL))
        barra._tasto_giu_nella_barra(_evento(wx.WXK_DOWN, True))
        _metti(barra, 0, 1)
        barra._mossa_nella_barra(_evento(wx.WXK_CONTROL))
        barra._mossa_nella_barra(_evento(wx.WXK_DOWN))
        assert _detti(voce_finta) == [] and barra._sigla_sotto_il_cursore == "GT"

    def test_il_clic_e_il_cursor_routing(self, barra, voce_finta):
        barra._sigle_all_arrivo()
        clic = _evento()
        _metti(barra, 12, 1)
        barra._clic_nella_barra(clic)
        assert clic.saltati and _detti(voce_finta) == ["tempo del turno"]
        _metti(barra, 60, 2)
        barra._controlla_il_cursore()
        assert _detti(voce_finta) == ["tempo del turno", "backup"]
        # Mentre un tasto e' giu' il controllo aspetta che lo si lasci.
        barra._tasto_giu_nella_barra(_evento(wx.WXK_LEFT))
        _metti(barra, 50, 2)
        barra._controlla_il_cursore()
        assert len(_detti(voce_finta)) == 2
        barra._mossa_nella_barra(_evento(wx.WXK_LEFT))
        assert _detti(voce_finta)[2:] == ["punteggio del bianco"]

    def test_ne_l_arrivo_ne_la_riscrittura_parlano(self, barra, voce_finta, monkeypatch):
        _metti(barra, 0, 1)
        barra._on_focus_pie_di_pagina(SimpleNamespace(Skip=lambda: None, GetWindow=lambda: barra.tree_ctrl))
        barra._mossa_nella_barra(_evento(wx.WXK_F7))
        barra._controlla_il_cursore()
        assert _detti(voce_finta) == []
        # Riscritta mentre il fuoco e' altrove: il cursore torna all'inizio, e
        # la spiegazione lunga non parte piu'.
        _tasto(barra, 12, 1)
        monkeypatch.setattr(barra, "FindFocus", lambda: barra.tree_ctrl)
        barra.set_status("Un altro messaggio.")
        barra._mossa_nella_barra(_evento(wx.WXK_SHIFT))
        barra._controlla_il_cursore()
        assert _detti(voce_finta) == ["tempo del turno"] and barra._attesa_lunga is None

    @pytest.mark.parametrize("messaggio", ["Un messaggio nuovo.", "Un messaggio.\nIn due righe."])
    def test_gia_sulla_barra_il_cursore_resta(self, barra, voce_finta, monkeypatch, messaggio):
        """F7 sulla barra rinfresca, e si resta su BK, con la spiegazione
        lunga che aspetta ancora; anche se il messaggio prende una riga in
        piu'."""
        monkeypatch.setattr(barra, "FindFocus", lambda: barra.status_text)
        barra._on_focus_pie_di_pagina(SimpleNamespace(Skip=lambda: None, GetWindow=lambda: barra.tree_ctrl))
        _tasto(barra, 63, 2)
        attesa = barra._attesa_lunga
        barra.set_status(messaggio)
        campo = barra.status_text
        assert campo.PositionToXY(campo.GetInsertionPoint())[1:] == (63, 2 + messaggio.count("\n")) and barra._sigla_al_cursore() == "BK"
        barra._controlla_il_cursore()
        assert _detti(voce_finta) == ["backup"] and barra._attesa_lunga is attesa and attesa.IsRunning()
        # Con Tornello in secondo piano, o col fuoco sulla cornice, la barra si
        # ritrova come la si era lasciata.
        for fuoco in (None, barra):
            monkeypatch.setattr(barra, "FindFocus", lambda fuoco=fuoco: fuoco)
            barra.set_status(f"Scritto intanto, {fuoco is None}.")
            assert barra._sigla_al_cursore() == "BK"
        # Dal messaggio di stato non ci si sposta, nemmeno se si accorcia.
        _metti(barra, 6, 0)
        barra._ricorda_il_cursore()
        barra.set_status("Fatto")
        assert campo.PositionToXY(campo.GetInsertionPoint())[1:] == (5, 0)

    def test_arrivando_si_riparte_dal_messaggio(self, barra, monkeypatch):
        """Il messaggio nuovo e' la prima cosa da leggere, anche quando la
        barra si riscrive all'arrivo del fuoco, con F7."""
        campo = barra.status_text
        eventi = SimpleNamespace(Skip=lambda: None, GetWindow=lambda: barra.tree_ctrl)
        for fuoco in (barra.tree_ctrl, campo):
            monkeypatch.setattr(barra, "FindFocus", lambda fuoco=fuoco: fuoco)
            _metti(barra, 63, 2)
            if fuoco is campo:
                barra.last_status_msg = "Scritto mentre si arriva."
                barra._on_focus_pie_di_pagina(eventi)
            else:
                barra.set_status("Scritto dall'albero.")
            assert campo.PositionToXY(campo.GetInsertionPoint())[1:] == (0, 0)
        # Un'uscita di cui non si e' saputo: il fuoco e' sull'albero.
        monkeypatch.setattr(barra, "FindFocus", lambda: barra.tree_ctrl)
        _metti(barra, 63, 2)
        barra.set_status("Scritto dall'albero, di nuovo.")
        assert campo.PositionToXY(campo.GetInsertionPoint())[1:] == (0, 0)

    def test_un_controllo_solo_per_volta(self, barra):
        """Andando e tornando in fretta i controlli non si sommano."""
        barra._sigle_all_arrivo()
        primo = barra._controllo_del_cursore
        barra._sigle_all_uscita()
        assert not primo.IsRunning() and barra._controllo_del_cursore is None
        barra._sigle_all_arrivo()
        secondo = barra._controllo_del_cursore
        barra._sigle_all_arrivo()
        assert not secondo.IsRunning() and barra._controllo_del_cursore.IsRunning()

    def test_coi_tasti_veri_di_windows(self, barra, voce_finta):
        """I messaggi di tastiera arrivano al campo: Giu' e' muto, Destra
        entra in TT e lo dice, e il controllo di ogni 150 ms, che gira da
        solo, trova il cursore spostato senza tasti."""
        import ctypes

        def batti(tasto):
            for messaggio, dati in ((0x0100, 0x00000001), (0x0101, 0xC0000001)):
                ctypes.windll.user32.SendMessageW(ctypes.c_void_p(barra.status_text.GetHandle()), messaggio, tasto, ctypes.c_void_p(dati))

        _metti(barra, 0, 0)
        barra._sigle_all_arrivo()
        batti(0x28)
        assert barra._sigla_sotto_il_cursore == "GT" and _detti(voce_finta) == []
        for _volta in range(10):
            batti(0x27)
        assert _detti(voce_finta) == ["tempo del turno"]
        _metti(barra, 60, 2)
        giro = wx.GUIEventLoop()
        with wx.EventLoopActivator(giro):
            fine = time.monotonic() + 3
            while len(voce_finta.detti) < 2 and time.monotonic() < fine:
                while giro.Pending():
                    giro.Dispatch()
                giro.ProcessIdle()
                time.sleep(0.01)
        assert _detti(voce_finta) == ["tempo del turno", "backup"]

    def test_senza_un_torneo_aperto(self, principale, voce_finta):  # noqa: F811
        principale.set_status("Pronto.")
        principale._sigle_all_arrivo()
        principale.status_text.SetInsertionPoint(3)
        principale._mossa_nella_barra(_evento(wx.WXK_RIGHT))
        principale._sigle_all_uscita()
        assert _detti(voce_finta) == []

    def test_senza_il_manuale(self, barra, voce_finta, monkeypatch):
        monkeypatch.setattr(barra, "_leggi_manuale", lambda: "")
        _tasto(barra, 0, 1)
        assert _detti(voce_finta) == [] and barra._attesa_lunga is None


class TestDieciSecondi:
    def test_la_spiegazione_lunga(self, barra, voce_finta):
        from gui.sigle_frame import ATTESA_DELLA_SPIEGAZIONE_LUNGA_MS

        _tasto(barra, 12, 1)
        attesa = barra._attesa_lunga
        assert attesa.IsRunning() and attesa.GetInterval() == ATTESA_DELLA_SPIEGAZIONE_LUNGA_MS == 10_000
        # Muovendosi dentro la sigla l'attesa riparte da capo.
        _tasto(barra, 14, 1)
        assert barra._attesa_lunga is not attesa and barra._attesa_lunga.IsRunning() and not attesa.IsRunning()
        barra._attesa_lunga.Stop()
        barra._spiega_a_lungo()
        lunga = sigle.dal_manuale(_manuale())["TT"].spiegazione
        assert _detti(voce_finta) == ["tempo del turno", lunga]
        # Una volta sola per ingresso.
        _tasto(barra, 15, 1)
        assert barra._attesa_lunga is None
        barra._spiega_a_lungo()
        assert len(_detti(voce_finta)) == 2
        _tasto(barra, 19, 1)
        _tasto(barra, 15, 1)
        barra._spiega_a_lungo()
        assert _detti(voce_finta)[2:] == ["tempo del turno", lunga]

    @pytest.mark.parametrize("come", ["un'altra riga", "lo spazio", "via dalla barra"])
    def test_uscendo_non_parla_piu(self, barra, voce_finta, come):
        _tasto(barra, 12, 1)
        attesa = barra._attesa_lunga
        if come == "un'altra riga":
            _tasto(barra, 12, 2, wx.WXK_DOWN)
        elif come == "lo spazio":
            _tasto(barra, 19, 1)
        else:
            barra._on_uscita_pie_di_pagina(SimpleNamespace(Skip=lambda: None, GetWindow=lambda: barra.tree_ctrl))
        assert not attesa.IsRunning() and barra._attesa_lunga is None
        barra._spiega_a_lungo()
        assert _detti(voce_finta) == ["tempo del turno"]


class TestDoveVanno:
    NVDA, WINDOWS = [("nvda", "ciao")], [("sapi5", "ciao")]

    @pytest.mark.parametrize(
        ("dove", "sintesi", "detti", "braille"),
        [
            ("entrambi", "automatica", NVDA, NVDA),
            ("sintesi", "automatica", NVDA, []),
            ("braille", "automatica", [], NVDA),
            ("spenti", "automatica", [], []),
            # Con la voce di Windows il braille arriva lo stesso da NVDA.
            ("entrambi", "sapi5", WINDOWS, NVDA),
            # JAWS scelto, e non acceso.
            ("entrambi", "jaws", [], []),
            # Un file scritto a mano.
            ("altrove", 3, NVDA, NVDA),
            (["entrambi"], None, NVDA, NVDA),
        ],
    )
    def test_le_scelte(self, voce_finta, dove, sintesi, detti, braille):
        annunci.breve("ciao", {"annunci_dove": dove, "annunci_sintesi": sintesi})
        assert (voce_finta.detti, voce_finta.braille) == (detti, braille)

    def test_senza_screen_reader_parla_windows(self, voce_finta):
        voce_finta.attive = {"sapi5"}
        annunci.breve("ciao", {})
        assert (voce_finta.detti, voce_finta.braille) == ([("sapi5", "ciao")], [])


class TestLaScheda:
    @pytest.fixture
    def impostazioni(self, principale):  # noqa: F811
        from gui.dialogs.visual_settings_dialog import VisualSettingsDialog

        aperte = []

        def apri(**valori):
            aperte.append(VisualSettingsDialog(principale, {**principale.settings, **valori}))
            return aperte[-1]

        yield apri
        for dialogo in aperte:
            dialogo.Destroy()

    def test_ogni_scelta_va_e_torna(self, impostazioni):
        for dove in annunci.DOVE:
            for sintesi in annunci.SINTESI:
                scelte = impostazioni(annunci_dove=dove, annunci_sintesi=sintesi).get_settings()
                assert (scelte["annunci_dove"], scelte["annunci_sintesi"]) == (dove, sintesi)

    def test_le_parole_e_le_etichette(self, impostazioni):
        """Ogni scelta ha la sua etichetta subito prima, che NVDA legge."""
        dialogo = impostazioni()
        assert dialogo.notebook.GetPageText(dialogo.notebook.GetPageCount() - 1) == "Annunci"
        assert dialogo.choice_dove.GetItems() == ["Alla sintesi e al braille", "Solo alla sintesi", "Solo al braille", "Da nessuna parte"]
        assert dialogo.choice_sintesi.GetItems() == ["Automatica, lo screen reader attivo o la voce di Windows", "NVDA", "JAWS", "La voce di Windows, SAPI5"]
        for scelta, etichetta in ((dialogo.choice_dove, "Dove vanno gli annunci:"), (dialogo.choice_sintesi, "Sintesi:")):
            figli = list(scelta.GetParent().GetChildren())
            prima = figli[figli.index(scelta) - 1]
            assert isinstance(prima, wx.StaticText) and prima.GetLabel() == etichetta

    def test_reset_default_e_un_valore_sconosciuto(self, impostazioni):
        dialogo = impostazioni(annunci_dove="spenti", annunci_sintesi="jaws")
        dialogo.on_reset(None)
        scelte = dialogo.get_settings()
        assert {chiave: scelte[chiave] for chiave in annunci.DI_PARTENZA} == annunci.DI_PARTENZA
        assert impostazioni(annunci_dove="altrove", annunci_sintesi=None).get_settings()["annunci_dove"] == "entrambi"

    def test_vale_subito(self, barra, voce_finta):
        _tasto(barra, 0, 1)
        barra.settings = {**barra.settings, "annunci_dove": "spenti"}
        _tasto(barra, 12, 1)
        assert _detti(voce_finta) == ["giorno del torneo"]
