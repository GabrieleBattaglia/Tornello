# Prove delle schede del Database Locale: la finestra Gestione database, il
# programma Players_DB.py, il file txt, la sincronizzazione con il FIDE.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Dalla 10.20.1 (issue 80, 81, 84, 85 e 98) il programma scrive i dati delle
schede nello stesso modo dappertutto: gli Elo interi, N/D per un dato che
manca o e' null, mai None, e nelle traduzioni le stesse frasi all'apertura
della scheda e dopo una modifica."""

import copy
import gettext
import os
import re

import pytest
from test_comandi_delle_finestre import _chiudi, telaio  # noqa: F401 - fixture
from test_elo_nel_database import _scrivi_il_database, _voci_dell_albero
from test_prompt_della_console import players_db  # noqa: F401 - fixture

CATALOGHI = os.path.join(os.path.dirname(__file__), "..", "locales")
ROSSI = {
    "id": "ROSMA001",
    "first_name": "Mario",
    "last_name": "Rossi",
    "current_elo": 1650.0,
    "elo_rapid": 0.0,
    "elo_blitz": 1612.5,
    "fide_k_factor": None,
    "fide_rapid_k": 20,
    "birth_date": None,
    "sex": "m",
    "medals": {"gold": 2, "silver": 0, "bronze": 1, "wood": 0},
}


@pytest.fixture
def gestione(telaio, monkeypatch):  # noqa: F811
    """Una funzione che apre la Gestione database sulla scheda data; il campo
    della modifica e' finto, e risponde con quello che si mette in scritto, o
    con quello che ha proposto se scritto e' None."""
    import wx

    from gui.dialogs import players_db_dialog as modulo

    stato = {"suoni": [], "messaggi": [], "proposti": [], "scritto": None}

    class CampoFinto:
        def __init__(self, genitore, messaggio, titolo, valore):
            stato["proposti"].append(valore)

        def ShowModal(self):
            return wx.ID_OK

        def GetValue(self):
            return stato["proposti"][-1] if stato["scritto"] is None else stato["scritto"]

        def Destroy(self):
            pass

    class Messaggio:
        def __init__(self, genitore, titolo, testo, *a, **k):
            stato["messaggi"].append(testo)

        def ShowModal(self):
            return wx.ID_OK

        def Destroy(self):
            pass

    monkeypatch.setattr(modulo.wx, "TextEntryDialog", CampoFinto)
    monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
    monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: stato["suoni"].append(nome) or True)
    aperte = []

    def apri(scheda):
        _scrivi_il_database((scheda,))
        dlg = modulo.PlayersDbDialog(telaio, telaio.settings)
        aperte.append(dlg)
        dlg.list_players.SetSelection(0)
        dlg.on_player_selected(None)
        return dlg

    apri.stato = stato
    yield apri
    for dlg in aperte:
        _chiudi(dlg)


def _invio_sulla_voce(dlg, inizio):
    """INVIO sulla voce dell'albero che comincia cosi': il testo prima e dopo."""
    voce = next(v for testo, v in _voci_dell_albero(dlg).items() if testo.startswith(inizio))
    prima = dlg.tree_ctrl.GetItemText(voce)
    dlg.on_tree_item_activated(type("Evento", (), {"GetItem": lambda self: voce})())
    return prima, dlg.tree_ctrl.GetItemText(voce)


def _byte_del_database():
    import config

    with open(config.PLAYER_DB_FILE, "rb") as file:
        return file.read()


def _nel_database(campo):
    from db_players import load_players_db

    return load_players_db()["ROSMA001"].get(campo)


class TestIlCampoDellaModifica:
    @pytest.mark.parametrize(
        ("voce", "proposto"),
        [
            ("ELO Standard: 1650", "1650"),
            ("ELO Rapid: 0", "0"),
            ("ELO Blitz: 1612", "1612.5"),
            ("FIDE Standard K: ", ""),
            ("FIDE Rapid K: 20", "20"),
            ("Partite Locali Rapid: 0", "0"),
            ("Ori (Oro): 2", "2"),
        ],
    )
    def test_ok_senza_cambiare_niente(self, gestione, voce, proposto):
        """Issue 81: il campo propone il numero senza il punto zero, e un OK
        senza cambiarlo si accetta e non riscrive il database. Fino alla
        10.20.0 proponeva 0.0 e 1650.0, e li rifiutava con Inserisci un valore
        numerico valido., come il campo vuoto di un fattore K null."""
        dlg = gestione(ROSSI)
        prima = _byte_del_database()
        elenco = dlg.list_players.GetString(0)
        assert _invio_sulla_voce(dlg, voce) == (voce, voce)
        assert gestione.stato["proposti"] == [proposto]
        assert (gestione.stato["messaggi"], gestione.stato["suoni"]) == ([], ["timbratura"])
        assert _byte_del_database() == prima
        assert dlg.list_players.GetString(0) == elenco

    def test_un_elo_null_confermato_vuoto_resta_null(self, gestione):
        dlg = gestione({**ROSSI, "current_elo": None})
        assert _invio_sulla_voce(dlg, "ELO Standard: ") == ("ELO Standard: ?", "ELO Standard: ?")
        assert gestione.stato["messaggi"] == [] and _nel_database("current_elo") is None

    def test_un_elo_nuovo(self, gestione):
        dlg = gestione(ROSSI)
        gestione.stato["scritto"] = " 1700 "
        assert _invio_sulla_voce(dlg, "ELO Rapid: ") == ("ELO Rapid: 0", "ELO Rapid: 1700")
        assert _nel_database("elo_rapid") == 1700
        assert dlg.list_players.GetString(0) == "Rossi Mario (Std: 1650, Rap: 1700 - ID: ROSMA001)"

    @pytest.mark.parametrize("scritto", ["abc", "²", "-5", "1700.5"])
    def test_un_testo_che_non_e_un_numero(self, gestione, scritto):
        dlg = gestione(ROSSI)
        gestione.stato["scritto"] = scritto
        prima = _byte_del_database()
        assert _invio_sulla_voce(dlg, "ELO Standard: ") == ("ELO Standard: 1650", "ELO Standard: 1650")
        assert gestione.stato["messaggi"] == ["Inserisci un valore numerico valido."]
        assert gestione.stato["suoni"] == ["errore"] and _byte_del_database() == prima

    def test_gli_altri_campi(self, gestione):
        """Il nome cambia anche in cima all'albero e nell'elenco; il sesso si
        dice W o M; una medaglia si salva fra le medaglie."""
        dlg = gestione(ROSSI)
        for voce, scritto, dopo in (
            ("Cognome: ", "Russo", "Cognome: Russo"),
            ("Sesso: ", "f", "Sesso: W"),
            ("Bronzi (Bronzo): ", "4", "Bronzi (Bronzo): 4"),
            ("FIDE Standard K: ", "40", "FIDE Standard K: 40"),
        ):
            gestione.stato["scritto"] = scritto
            assert _invio_sulla_voce(dlg, voce)[1] == dopo
        assert dlg.tree_ctrl.GetItemText(dlg.tree_ctrl.GetFirstChild(dlg.tree_ctrl.GetRootItem())[0]) == "Russo Mario"
        assert dlg.list_players.GetString(0).startswith("Russo Mario (")
        assert (_nel_database("sex"), _nel_database("fide_k_factor"), _nel_database("medals")["bronze"]) == ("w", 40, 4)


class TestLaScheda:
    @pytest.mark.parametrize(("data", "scritta"), [(None, "N/D"), ("", "N/D"), ("1990-05-01", "1990-05-01")])
    def test_l_anno_di_nascita(self, gestione, data, scritta):
        """Issue 98: una data null diceva Anno Nascita: None. Confermando il
        campo vuoto la voce resta N/D."""
        dlg = gestione({**ROSSI, "birth_date": data})
        assert _invio_sulla_voce(dlg, "Anno Nascita: ") == (f"Anno Nascita: {scritta}",) * 2

    @pytest.mark.parametrize(("posizione", "scritta"), [("", "N/D"), (None, "N/D"), ("RIT", "RIT"), (3, "3")])
    def test_la_posizione_nello_storico(self, gestione, posizione, scritta):
        """Issue 98: con la posizione vuota, che Players_DB.py salva premendo
        INVIO, la voce diceva Pos. /12."""
        torneo = {"tournament_name": "Torneo del Circolo", "rank": posizione, "total_players": 12, "date_completed": None}
        dlg = gestione({**ROSSI, "tournaments_played": [torneo]})
        assert f"Torneo del Circolo: Pos. {scritta}/12 (N/D)" in _voci_dell_albero(dlg)

    def test_nessun_none_nella_scheda(self, gestione):
        """Anche con ogni campo null."""
        campi = ("birth_date", "federation", "club", "games_played", "registration_date", "current_elo", "elo_rapid", "elo_blitz", "fide_title", "fide_id_num_str")
        campi += ("fide_k_factor", "fide_standard_games", "fide_rapid_games", "w_title", "o_title", "foa_title", "flag")
        dlg = gestione({**ROSSI, **dict.fromkeys(campi)})
        assert not [testo for testo in _voci_dell_albero(dlg) if "None" in testo]


@pytest.mark.parametrize("lingua", ["en", "es", "fr", "pt"])
def test_dopo_la_modifica_la_voce_ha_la_stessa_frase(gestione, monkeypatch, lingua):
    """Issue 85: in un'altra lingua la modifica di un campo riscriveva la voce
    con un'altra frase, in francese Normes ELO al posto di ELO Standard, e
    l'elenco restava in italiano."""
    from gui.dialogs import players_db_dialog as modulo

    tradotta = gettext.translation("messages", CATALOGHI, languages=[lingua]).gettext
    monkeypatch.setattr(modulo, "_", tradotta)
    dlg = gestione(ROSSI)
    gestione.stato["scritto"] = "1700"
    inizio = tradotta("ELO Standard: {}").format("")
    assert _invio_sulla_voce(dlg, inizio) == (f"{inizio}1650", f"{inizio}1700")
    atteso = tradotta("{name} (Std: {elo_std}, Rap: {elo_rap} - ID: {id})").format(name="Rossi Mario", elo_std=1700, elo_rap=0, id="ROSMA001")
    assert dlg.list_players.GetString(0) == atteso


class TestPlayersDb:
    """Players_DB.py, il programma a parte. Il dgt finto restituisce un float
    quando la domanda e' di quel tipo, come fa quello vero."""

    @staticmethod
    def _domande(monkeypatch, players_db, risposte=()):  # noqa: F811
        risposte = dict(risposte)

        def dgt_finto(domanda, kind="s", default=None, **opzioni):
            valore = risposte.get(domanda, default)
            return float(valore) if kind == "f" else valore

        monkeypatch.setattr(players_db, "dgt", dgt_finto)
        monkeypatch.setattr(players_db, "save_players_db", lambda giocatori: True)
        monkeypatch.setattr("builtins.input", lambda domanda="": risposte.get(domanda.strip(), ""))

    @pytest.mark.parametrize(("scritto", "salvato"), [(None, "1500"), (1612.5, "1612.5")])
    def test_la_modifica_salva_e_scrive_interi(self, monkeypatch, capsys, players_db, scritto, salvato):  # noqa: F811
        """Issue 98: INVIO a tutto trasformava 1500 in 1500.0, che la finestra
        poi non accettava. Un Elo con i decimali scritto a mano resta."""
        self._domande(monkeypatch, players_db, {} if scritto is None else {"Elo Corrente (range 0-3500)": scritto})
        scheda = {**copy.deepcopy(ROSSI), "current_elo": 1500, "elo_club": 0, "elo_blitz": 0.0, "fide_id_num_str": "0", "federation": "ITA", "fide_title": "", "experienced": False, "tournaments_played": []}
        database = {"ROSMA001": scheda}
        players_db.edit_player_data("ROSMA001", database)
        assert (repr(scheda["current_elo"]), repr(scheda["elo_club"])) == (salvato, "0")
        capsys.readouterr()
        players_db.display_player_details(scheda)
        righe = [riga for riga in capsys.readouterr().out.splitlines() if riga.startswith("Elo ")]
        assert righe and not [riga for riga in righe if re.search(r"\.0\b", riga)]
        assert f"{'Elo Standard (FIDE)':<30}: {salvato}" in righe


class TestIlFileTxt:
    @staticmethod
    def _scritto(scheda):
        import config
        from db_players import load_players_db, save_players_db

        _scrivi_il_database((scheda,))
        assert save_players_db(load_players_db())
        with open(config.PLAYER_DB_TXT_FILE, encoding="utf-8-sig") as file:
            return file.read()

    @pytest.mark.parametrize(("fattore", "scritto"), [(None, "N/D"), (20, "20"), (0, "0")])
    def test_il_fattore_k(self, fattore, scritto):
        """Issue 84: un K null, che hanno tutti quelli senza Elo rapid o blitz,
        usciva K: None."""
        testo = self._scritto({**ROSSI, "fide_rapid_k": fattore, "fide_blitz_k": fattore})
        assert f"\tElo Rapid: 0 (Partite FIDE: 0, K: {scritto})\n" in testo
        assert f"\tElo Blitz: 1612.5 (Partite FIDE: 0, K: {scritto})\n" in testo

    def test_nessun_none(self):
        campi = ("sex", "federation", "fide_id_num_str", "fide_title", "flag", "fide_standard_games", "fide_rapid_games", "fide_blitz_games", "fide_k_factor", "fide_rapid_k", "birth_date")
        testo = self._scritto({**ROSSI, **dict.fromkeys(campi)})
        assert "none" not in testo.lower()
        assert "ID: ROSMA001, Mario Rossi\n" in testo


FIDE = {"id_fide": 812345, "last_name": "Rossi", "first_name": "Mario", "federation": "ITA", "title": "FM", "sex": "M", "elo_standard": 1700, "elo_rapid": 1650, "elo_blitz": 1580, "k_factor": 20, "rapid_k": 20, "blitz_k": 20, "birth_year": 1990, "flag": None}


class TestLaSincronizzazione:
    def test_il_valore_di_prima(self):
        from db_players import valore_di_prima

        scheda = {"current_elo": 1500.0, "elo_rapid": 0.0, "elo_blitz": None, "fide_k_factor": None, "fide_title": "", "birth_date": "1990-01-01", "fide_rapid_games": 0}
        attesi = {"current_elo": 1500, "elo_rapid": 0, "elo_blitz": "?", "fide_k_factor": "N/D", "fide_title": "N/D", "birth_date": "1990-01-01", "fide_rapid_games": 0, "flag": "N/D"}
        assert {campo: valore_di_prima(scheda, campo) for campo in attesi} == attesi

    @pytest.mark.parametrize("applica", [False, True])
    def test_in_console(self, monkeypatch, capsys, applica):
        """Issue 80: uscivano da '0.0' a '1650', da 'None' a '20' e da '' a
        'FM'."""
        import db_players

        _scrivi_il_database(({**ROSSI, "fide_id_num_str": "812345", "fide_title": ""},))
        prima = _byte_del_database()
        risposte = [True, applica]
        monkeypatch.setattr(db_players, "fide_db_exists", lambda: True)
        monkeypatch.setattr(db_players, "get_player_count", lambda: 1)
        monkeypatch.setattr(db_players, "get_player_by_fide_id", lambda numero: dict(FIDE))
        monkeypatch.setattr(db_players, "enter_escape", lambda *a, **k: risposte.pop(0))
        db_players.sincronizza_db_personale()
        cambi = [riga.strip() for riga in capsys.readouterr().out.splitlines() if "-> Aggiorna" in riga]
        for atteso in ("da '1650' a '1700'", "da '0' a '1650'", "da '1612.5' a '1580'", "da 'N/D' a '20'", "da 'N/D' a 'FM'"):
            assert any(riga.endswith(atteso) for riga in cambi), (atteso, cambi)
        assert not [riga for riga in cambi if "None" in riga or ".0'" in riga or "''" in riga]
        assert (_byte_del_database() != prima) is applica
        assert _nel_database("elo_rapid") == (1650 if applica else 0.0)

    def test_nella_finestra(self, telaio, monkeypatch):  # noqa: F811
        """La domanda della sincronizzazione passo passo diceva None ->
        1990-01-01, 1650.0 -> 1700, e niente prima della freccia per un titolo
        vuoto."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        testi = []

        class Messaggio:
            def __init__(self, genitore, titolo, testo, *a, **k):
                testi.append(testo)

            def ShowModal(self):
                return wx.ID_NO

            def Destroy(self):
                pass

        monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
        monkeypatch.setattr(modulo, "play_sound", lambda *a, **k: True)
        dialogo = modulo.SyncDatabaseDialog(telaio, {})
        try:
            dialogo.players_db = {"ROSMA001": {**ROSSI, "fide_title": ""}}
            aggiornamenti = {"birth_date": "1990-01-01", "current_elo": 1700, "fide_title": "FM", "fide_k_factor": 20}
            dialogo.changes = [{"is_ambiguous": False, "player_id": "ROSMA001", "local_player": {**ROSSI, "fide_title": ""}, "new_fide_id": None, "updates": aggiornamenti}]
            dialogo.on_step_sync(None)
        finally:
            dialogo.Destroy()
        righe = testi[0].splitlines()
        assert [riga.strip() for riga in righe if "->" in riga] == [
            "- Data di nascita: N/D -> 1990-01-01",
            "- ELO Standard: 1650 -> 1700",
            "- Titolo FIDE: N/D -> FM",
            "- K-Factor: N/D -> 20",
        ]


def test_nessun_none_nelle_ricerche_fide():
    """Il database del FIDE ha la chiave dell'anno di nascita anche quando e'
    null, in quasi trentaquattromila giocatori, e get con un ripiego lasciava
    passare None: nella consultazione, nell'iscrizione, fra gli omonimi e in
    console. Si leggono i sorgenti, perche' i punti sono sei."""
    radice = os.path.join(os.path.dirname(__file__), "..")
    for nome in ("src/gui/dialogs/fide_query_dialog.py", "src/gui/dialogs/player_enrollment_dialog.py", "src/gui/dialogs/sync_database_dialog.py", "src/db_players.py", "consulta.py"):
        with open(os.path.join(radice, nome), encoding="utf-8") as file:
            testo = file.read()
        letti = re.findall(r'\.get\("birth_year"[^)]*\)( or)?', testo)
        assert letti, nome
        assert not re.search(r'\.get\("birth_year", ', testo), nome
