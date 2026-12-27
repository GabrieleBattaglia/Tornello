# Prove delle date e del numero dei turni di un torneo nella finestra, nella
# procedura guidata e nel ramo Dati (issue 77 e 96).
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Dalla 10.20.0 le regole sono queste: le date si scrivono AAAA-MM-GG o AAAAMMGG e si salvano sempre con gli zeri, la fine non
viene prima dell'inizio, i turni vanno da 1 a 99, e la fine proposta segue
l'inizio. Nel ramo Dati c'e' anche il numero dei turni, che si cambia finche'
il torneo e' in preparazione, e il calendario si rifa'. Ogni rifiuto ha il
suono dell'errore e una finestra accessibile."""

import json

import pytest
from test_comandi_delle_finestre import TestNomeEDataDiInizioDaDati as DaDati
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)

SBAGLIATA = "Formato data non valido. Usa AAAA-MM-GG o AAAAMMGG."
FINE_PRIMA = "La data di fine non può essere precedente alla data di inizio."
NON_INTERO = "Inserisci un numero intero valido."
MINIMO = "Il valore deve essere almeno 1."
MASSIMO = "Il numero dei turni non può superare 99."
TURNI_SBAGLIATI = {
    "0": MINIMO,
    "-3": MINIMO,
    "100": MASSIMO,
    "": NON_INTERO,
    "tre": NON_INTERO,
    "2,5": NON_INTERO,
    # isdigit li accettava, e int si fermava fuori dal try.
    "²": NON_INTERO,
    "9" * 4301: NON_INTERO,
}
# Le date di inizio e quelle di fine, con l'inizio al 2026-11-08: per ognuna la
# data che si salva, o il messaggio del rifiuto.
INIZI = {
    "": SBAGLIATA,
    "2026-11-08": "2026-11-08",
    "20261108": "2026-11-08",
    "2026-1-5": "2026-01-05",
    " 2026-11-08 ": "2026-11-08",
    "99991231": "9999-12-31",
    "2026-02-30": SBAGLIATA,
    "08/11/2026": SBAGLIATA,
    "8-11-2026": SBAGLIATA,
    "2026/11/08": SBAGLIATA,
    "261108": SBAGLIATA,
    "x": SBAGLIATA,
    "2026-11-08x": SBAGLIATA,
}
FINI = {
    "": SBAGLIATA,
    "2026-12-31": "2026-12-31",
    "2026-12-05": "2026-12-05",
    "2026-12-5": "2026-12-05",
    "2027-1-1": "2027-01-01",
    " 2026-12-31 ": "2026-12-31",
    "2026-11-08": "2026-11-08",
    "9999-12-31": "9999-12-31",
    "20261231": "2026-12-31",
    "20261205": "2026-12-05",
    "20261108": "2026-11-08",
    "99991231": "9999-12-31",
    "20261107": FINE_PRIMA,
    "2026-11-01": FINE_PRIMA,
    "20261301": SBAGLIATA,
    "261231": SBAGLIATA,
    "2026123": SBAGLIATA,
    "2026-02-30": SBAGLIATA,
    "31/12/2026": SBAGLIATA,
    "2026/12/31": SBAGLIATA,
    "2026.12.31": SBAGLIATA,
    "+2026-12-31": SBAGLIATA,
    "2026-12-31x": SBAGLIATA,
    "x": SBAGLIATA,
}


def _scritto(principale, monkeypatch, campo, testo):  # noqa: F811
    """Il testo scritto in un campo della procedura guidata, e OK."""
    import wx

    class CampoFinto:
        def __init__(self, *a, **k):
            pass

        def ShowModal(self):
            return wx.ID_OK

        def GetValue(self):
            return testo

        def Destroy(self):
            pass

    monkeypatch.setattr(wx, "TextEntryDialog", CampoFinto)
    voce = {"start_date": "tree_start", "end_date": "tree_end", "rounds": "tree_rounds"}[campo]
    principale.on_wizard_field_activated(getattr(principale, voce), campo)
    return principale.tree_ctrl.GetItemText(getattr(principale, voce))


@pytest.fixture
def procedura(principale, suoni, finestre):  # noqa: F811
    """La procedura guidata aperta, dall'8 al 20 novembre 2026."""
    principale.start_new_tournament_wizard()
    principale.creation_data.update(start_date="2026-11-08", end_date="2026-11-20")
    suoni.clear()
    return principale


class TestProceduraGuidata:
    @pytest.mark.parametrize("scritta", FINI)
    def test_le_date_di_fine(self, procedura, finestre, suoni, monkeypatch, scritta):  # noqa: F811
        _scritto(procedura, monkeypatch, "end_date", scritta)
        attesa = FINI[scritta]
        if attesa in (SBAGLIATA, FINE_PRIMA):
            assert procedura.creation_data["end_date"] == "2026-11-20"
            assert (finestre, suoni) == ([("Errore", attesa)], ["apertura", "errore"])
        else:
            assert procedura.creation_data["end_date"] == attesa
            assert (finestre, suoni) == ([], ["apertura", "conferma"])

    @pytest.mark.parametrize("scritta", INIZI)
    def test_le_date_di_inizio(self, procedura, finestre, suoni, monkeypatch, scritta):  # noqa: F811
        procedura.creation_data["end_date"] = "9999-12-31"
        _scritto(procedura, monkeypatch, "start_date", scritta)
        attesa = INIZI[scritta]
        if attesa == SBAGLIATA:
            assert procedura.creation_data["start_date"] == "2026-11-08"
            assert (finestre, suoni) == ([("Errore", SBAGLIATA)], ["apertura", "errore"])
        else:
            assert procedura.creation_data["start_date"] == attesa
            assert (finestre, suoni) == ([], ["apertura", "conferma"])

    def test_la_fine_proposta_segue_l_inizio(self, procedura, finestre, monkeypatch):  # noqa: F811
        """Sessanta giorni dopo l'inizio scelto. Fino alla
        10.19.79 restava a sessanta giorni da oggi, e con un inizio piu'
        lontano il torneo nasceva senza calendario."""
        procedura.start_new_tournament_wizard()
        _scritto(procedura, monkeypatch, "start_date", "20300220")
        assert procedura.creation_data["start_date"] == "2030-02-20"
        assert procedura.creation_data["end_date"] == "2030-04-21"
        assert "2030" in procedura.tree_ctrl.GetItemText(procedura.tree_end)
        _scritto(procedura, monkeypatch, "start_date", "99991231")
        assert procedura.creation_data["end_date"] == "9999-12-31"
        assert finestre == []

    def test_la_fine_scritta_a_mano_resta(self, procedura, finestre, monkeypatch):  # noqa: F811
        """E l'inizio non la puo' superare."""
        _scritto(procedura, monkeypatch, "start_date", "2026-11-10")
        assert procedura.creation_data["end_date"] == "2026-11-20"
        prima = procedura.tree_ctrl.GetItemText(procedura.tree_start)
        dopo = _scritto(procedura, monkeypatch, "start_date", "2026-11-21")
        assert procedura.creation_data["start_date"] == "2026-11-10"
        assert dopo == prima and finestre == [("Errore", FINE_PRIMA)]

    @pytest.mark.parametrize("scritti", TURNI_SBAGLIATI, ids=lambda testo: testo[:6] or "vuoto")
    def test_i_turni_sbagliati(self, procedura, finestre, suoni, monkeypatch, scritti):  # noqa: F811
        voce = _scritto(procedura, monkeypatch, "rounds", scritti)
        assert procedura.creation_data["rounds"] == 5 and voce == "Numero turni: 5"
        assert (finestre, suoni) == ([("Errore", TURNI_SBAGLIATI[scritti])], ["apertura", "errore"])

    def test_un_turno_solo(self, procedura, finestre, suoni, monkeypatch):  # noqa: F811
        assert _scritto(procedura, monkeypatch, "rounds", " 1 ") == "Numero turni: 1"
        assert (finestre, suoni) == ([], ["apertura", "conferma"])

    def test_senza_calendario_il_torneo_nasce_e_lo_dice(self, procedura, finestre, suoni, monkeypatch, tmp_path):  # noqa: F811
        """Coi campi controllati non dovrebbe succedere: e' un riparo."""
        import tournament
        from config import user_data_path

        monkeypatch.setattr(tournament, "calculate_dates", lambda *a: None)
        procedura.creation_data.update(name="Vuoto", save_path=str(tmp_path))
        procedura.create_tournament_from_wizard([
            {"id": "VER", "first_name": "Anna", "last_name": "Verdi", "current_elo": 1500},
            {"id": "BIA", "first_name": "Luca", "last_name": "Bianchi", "current_elo": 1700},
        ])
        with open(user_data_path("Tornello - Vuoto.json"), encoding="utf-8") as file:
            assert json.load(file)["round_dates"] == []
        assert finestre == [("Errore", "Il calendario dei turni non si è potuto calcolare: il torneo nasce senza le date dei turni.")]
        assert "errore" in suoni


class TestRamoDati:
    """Il torneo Alfa, aperto, dal 2 al 20 novembre 2026."""

    @pytest.mark.parametrize(
        ("campo", "scritta", "attesa"),
        [
            ("end_date", "20261231", "2026-12-31"),
            ("end_date", "2026-12-5", "2026-12-05"),
            ("end_date", " 2026-11-02 ", "2026-11-02"),
            ("start_date", "20261101", "2026-11-01"),
            ("start_date", "2026-11-3", "2026-11-03"),
        ],
    )
    def test_la_data_si_scrive_con_gli_zeri(self, principale, finestre, suoni, monkeypatch, campo, scritta, attesa):  # noqa: F811
        percorso = DaDati._apri(principale, "Alfa")
        suoni.clear()
        DaDati._campo(principale, monkeypatch, percorso, campo, scritta)
        assert DaDati._nel_file(percorso)[campo] == attesa
        assert (finestre, suoni) == ([], ["apertura", "conferma"])

    @pytest.mark.parametrize(
        ("campo", "scritta", "motivo"),
        [
            ("end_date", "2026-11-01", FINE_PRIMA),
            ("start_date", "2026-11-21", FINE_PRIMA),
            ("end_date", "31/12/2026", SBAGLIATA),
            ("start_date", "", SBAGLIATA),
            ("total_rounds", "0", MINIMO),
            ("total_rounds", "100", MASSIMO),
            ("total_rounds", "²", NON_INTERO),
        ],
    )
    def test_un_rifiuto_lascia_il_file_com_era(self, principale, finestre, suoni, monkeypatch, campo, scritta, motivo):  # noqa: F811
        percorso = DaDati._apri(principale, "Alfa", rounds=[])
        with open(percorso, "rb") as file:
            prima = file.read()
        suoni.clear()
        DaDati._campo(principale, monkeypatch, percorso, campo, scritta)
        with open(percorso, "rb") as file:
            assert file.read() == prima
        assert (finestre, suoni) == ([("Errore", motivo)], ["apertura", "errore"])

    def test_ok_senza_cambiare_niente_non_riscrive_la_data(self, principale, finestre, monkeypatch):  # noqa: F811
        """Un torneo nato con la data senza lo zero la tiene, perche' lo
        storico dei giocatori riconosce il torneo da quella."""
        percorso = DaDati._apri(principale, "Alfa", end_date="2026-12-5")
        DaDati._campo(principale, monkeypatch, percorso, "end_date", "2026-12-5")
        assert DaDati._nel_file(percorso)["end_date"] == "2026-12-5"
        assert finestre == []

    @pytest.mark.parametrize("altra", [None, "", "dopo"])
    def test_l_altra_data_che_non_si_legge_non_blocca(self, principale, finestre, monkeypatch, altra):  # noqa: F811
        percorso = DaDati._apri(principale, "Alfa")
        principale.current_tournament["start_date"] = altra
        DaDati._campo(principale, monkeypatch, percorso, "end_date", "2026-01-01")
        assert principale.current_tournament["end_date"] == "2026-01-01"
        assert finestre == []

    def test_in_preparazione_i_turni_si_cambiano_e_il_calendario_li_segue(self, principale, finestre, suoni, monkeypatch):  # noqa: F811
        """Il consiglio di Torneo non avviabile, ridurre i turni, adesso si
        puo' seguire: con pochi iscritti il torneo di 5 turni non parte, e con
        un turno meno degli iscritti si'."""
        from tournament import controlla_iscritti_e_turni

        percorso = DaDati._apri(principale, "Alfa", rounds=[], total_rounds=5)
        iscritti = len(principale.current_tournament["players"])
        assert 1 < iscritti < 6
        assert not controlla_iscritti_e_turni(principale.current_tournament)[0]
        suoni.clear()
        voce = DaDati._campo(principale, monkeypatch, percorso, "total_rounds", str(iscritti - 1))
        nel_file = DaDati._nel_file(percorso)
        assert nel_file["total_rounds"] == iscritti - 1 == len(nel_file["round_dates"])
        assert principale.tree_ctrl.GetItemText(voce) == f"Numero turni: {iscritti - 1}"
        assert (finestre, suoni) == ([], ["apertura", "conferma"])
        assert controlla_iscritti_e_turni(principale.current_tournament)[0]
        # Il calendario segue anche le date.
        DaDati._campo(principale, monkeypatch, percorso, "end_date", "2026-11-30")
        assert DaDati._nel_file(percorso)["round_dates"][-1]["end_date"] == "2026-11-30"

    def test_un_torneo_nato_con_zero_turni_si_ripara(self, principale, finestre, monkeypatch):  # noqa: F811
        percorso = DaDati._apri(principale, "Alfa", rounds=[], total_rounds=0, round_dates=[])
        DaDati._campo(principale, monkeypatch, percorso, "total_rounds", "3")
        nel_file = DaDati._nel_file(percorso)
        assert (nel_file["total_rounds"], len(nel_file["round_dates"])) == (3, 3)
        assert finestre == []

    def test_a_torneo_iniziato_turni_e_calendario_restano(self, principale, finestre, suoni, monkeypatch):  # noqa: F811
        percorso = DaDati._apri(principale, "Alfa")
        prima = DaDati._nel_file(percorso)
        assert prima["rounds"]
        suoni.clear()
        DaDati._campo(principale, monkeypatch, percorso, "total_rounds", "3")
        assert (finestre, suoni) == ([("Errore", "Non è possibile modificare questo parametro a torneo iniziato.")], ["errore"])
        DaDati._campo(principale, monkeypatch, percorso, "end_date", "2026-12-20")
        dopo = DaDati._nel_file(percorso)
        assert (dopo["total_rounds"], dopo.get("round_dates")) == (prima["total_rounds"], prima.get("round_dates"))
        assert dopo["end_date"] == "2026-12-20"


class TestEdizioneArchiviata:
    @pytest.mark.parametrize("scritta", ["2026-09-01", "2026-9-1", "20260901"])
    def test_la_data_senza_zeri_non_passa_la_guardia(self, principale, monkeypatch, scritta):  # noqa: F811
        """La guardia delle edizioni (issue 66) confronta le date come testo:
        fino alla 10.19.79, 2026-9-1 non era 2026-09-01, e passava."""
        percorso = DaDati._apri(principale, "Alfa")
        viste = []
        monkeypatch.setattr(principale, "_nome_e_inizio_accettati", lambda nome, inizio: viste.append((nome, inizio)) or False)
        DaDati._campo(principale, monkeypatch, percorso, "start_date", scritta)
        assert viste == [("Alfa", "2026-09-01")]
        assert DaDati._nel_file(percorso)["start_date"] == "2026-11-02"


def test_fine_proposta():
    from utils import fine_proposta

    assert fine_proposta("2026-11-08") == "2027-01-07"
    assert fine_proposta("9999-12-01") == fine_proposta("9999-12-31") == "9999-12-31"


@pytest.mark.parametrize("lingua", ["en", "es", "fr", "pt"])
def test_il_testo_tradotto_nomina_le_voci_tradotte(lingua):
    """Nelle quattro lingue il testo del torneo in preparazione dice le voci
    con lo stesso nome che hanno nel menu e nell'albero."""
    import gettext
    import os

    radice = os.path.join(os.path.dirname(__file__), "..", "locales")
    _ = gettext.translation("messages", radice, languages=[lingua]).gettext
    italiano = (
        "\nIl torneo è in fase di preparazione.\n"
        "Puoi iscrivere altri giocatori con Ctrl+I, o con Iscrizione Giocatori del menu Torneo.\n"
        "Quando gli iscritti sono al completo, premi INVIO sulla voce Avvio torneo: {name}, in fondo all'albero di destra (F6).\n"
    )
    tradotto = _(italiano)
    assert tradotto != italiano
    iscrizione = _("&Iscrizione Giocatori...\tCtrl+I").split("\t")[0].replace("&", "").rstrip(".")
    for voce in (iscrizione, _("&Torneo").replace("&", ""), _("Avvio torneo: {name}")):
        assert voce in tradotto


def test_il_testo_del_torneo_in_preparazione_nomina_le_voci_vere(principale):  # noqa: F811
    """Issue 90: il testo mandava a cercare Torneo -> Iscrizioni e 'Inizia
    torneo', che non ci sono. Le etichette si leggono dai controlli: se una
    voce cambia nome, la prova cade."""
    import wx

    DaDati._apri(principale, "Alfa", rounds=[])
    testo = principale._resoconto_del_turno_corrente(principale.current_tournament)
    iscrizione = principale.item_enroll.GetItemLabelText().rstrip(".…")
    barra = principale.GetMenuBar()
    menu = barra.GetMenuLabelText(barra.FindMenu("Torneo"))
    assert f"{iscrizione} del menu {menu}" in testo
    ultima = principale.tree_ctrl.GetLastChild(principale.tree_root)
    assert principale.tree_ctrl.GetItemText(ultima) == "Avvio torneo: Alfa"
    assert "voce Avvio torneo: Alfa, in fondo all'albero di destra" in testo
    # E l'albero e' davvero a destra.
    divisore = principale.tree_ctrl.GetParent().GetParent()
    assert isinstance(divisore, wx.SplitterWindow)
    assert divisore.GetSplitMode() == wx.SPLIT_VERTICAL
    assert divisore.GetWindow2() == principale.tree_ctrl.GetParent()
