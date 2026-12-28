# Prove delle schede del Database Locale: la finestra Gestione database, il
# file txt, la sincronizzazione con il FIDE.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Dalla 10.20.1 (issue 80, 81, 84, 85 e 98) il programma scrive i dati delle
schede nello stesso modo dappertutto: gli Elo interi, N/D per un dato che
manca o e' null, mai None, e nelle traduzioni le stesse frasi all'apertura
della scheda e dopo una modifica."""

import gettext
import os
import re
from types import SimpleNamespace

import pytest
from test_comandi_delle_finestre import _chiudi, telaio  # noqa: F401 - fixture
from test_elo_nel_database import _scrivi_il_database, _voci_dell_albero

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
        def __init__(self, genitore, messaggio, titolo, valore=""):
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


def _canc_sulla_voce(dlg, inizio):
    import wx

    voce = next(v for testo, v in _voci_dell_albero(dlg).items() if testo.startswith(inizio))
    dlg.tree_ctrl.SelectItem(voce)
    dlg.on_tree_key_down(SimpleNamespace(GetKeyCode=lambda: wx.WXK_DELETE, Skip=lambda: None))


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
        """Issue 98: con la posizione vuota la voce diceva Pos. /12."""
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


@pytest.mark.parametrize(
    ("filtro", "trovati"),
    [("rosma001", ["ROSMA001"]), ("8123", ["ROSMA001"]), ("fm", ["ROSMA001"]), ("Bianchi", ["BIALU001"]), ("bialu fm", []), ("rossi 812345", ["ROSMA001"]), ("", ["ROSMA001", "BIALU001"]), ("zzz", []), ("none", [])],
)
def test_il_filtro(gestione, monkeypatch, filtro, trovati):
    """Per nome e cognome, e dalla 13.0.0 anche per identificativo, ID FIDE e
    titolo, come faceva il programma a parte del database (issue 100)."""
    dlg = gestione({**ROSSI, "fide_title": "FM", "fide_id_num_str": "812345"})
    dlg.players_db["BIALU001"] = {**ROSSI, "id": "BIALU001", "first_name": "Luca", "last_name": "Bianchi", "current_elo": 1500, "fide_title": None, "fide_id_num_str": None}
    dlg.search_input.ChangeValue(filtro)
    dlg.on_search_changed(None)
    assert dlg.players_map == trovati


@pytest.fixture
def scelta(monkeypatch):
    """La domanda Giocatore esperto, finta."""
    import wx

    from gui.dialogs import players_db_dialog as modulo

    stato = {"proposta": None, "esito": wx.ID_OK, "risposta": 0}

    class Scelta:
        def __init__(self, genitore, messaggio, titolo, voci):
            assert voci == ["Sì", "No"]

        def SetSelection(self, indice):
            stato["proposta"] = indice

        def ShowModal(self):
            return stato["esito"]

        def GetSelection(self):
            return stato["risposta"]

        def Destroy(self):
            pass

    monkeypatch.setattr(modulo.wx, "SingleChoiceDialog", Scelta)
    return stato


@pytest.fixture
def disco_guasto(monkeypatch):
    """Il file del database che, con rotto vero, non si puo' scrivere, come
    quando lo tiene bloccato un altro programma. Dopo gestione, se ci sono
    tutte e due: i messaggi e i suoni li raccoglie questa."""
    import db_players
    from gui.dialogs import players_db_dialog as modulo

    stato = SimpleNamespace(rotto=False, detti=[], suoni=[])
    vero = db_players.scrivi_json_atomico

    def scrivi(percorso, dati, *a, **k):
        if stato.rotto:
            raise PermissionError(13, "in uso", percorso)
        return vero(percorso, dati, *a, **k)

    class Messaggio:
        def __init__(self, genitore, titolo, testo, *a, **k):
            stato.detti.append(testo)

        def ShowModal(self):
            import wx

            return wx.ID_YES

        def Destroy(self):
            pass

    monkeypatch.setattr(db_players, "scrivi_json_atomico", scrivi)
    monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
    monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: stato.suoni.append(nome))
    return stato


class TestSeIlDatabaseNonSiSalva:
    """Fino alla 12.3.0 lo diceva soltanto la finestra nera, e qui si sentiva
    il suono di quando va bene (issue 100)."""

    @pytest.mark.parametrize(
        ("voce", "campo", "scritto", "prima", "dopo"),
        [("Elo Club: ", "elo_club", "1550", 1500, 1550), ("Cognome: ", "last_name", "Russo", "Rossi", "Russo"), ("Bronzi (Bronzo): ", "bronze", "4", 1, 4), ("Giocatore esperto: ", "experienced", None, False, True)],
    )
    def test_si_riprova_sulla_stessa_voce(self, gestione, disco_guasto, scelta, voce, campo, scritto, prima, dopo):
        """La voce resta quella del disco, e rifare la stessa modifica la
        salva: se restava in memoria, il secondo OK trovava il campo gia'
        cambiato, e suonava senza salvare."""

        def sul_disco():
            return _nel_database("medals")["bronze"] if campo == "bronze" else _nel_database(campo)

        dlg = gestione({**ROSSI, "elo_club": 1500, "experienced": False})
        gestione.stato["scritto"] = scritto
        disco_guasto.rotto = True
        com_era, dopo_l_errore = _invio_sulla_voce(dlg, voce)
        assert dopo_l_errore == com_era and sul_disco() == prima
        assert disco_guasto.suoni == ["errore"] and "le ultime modifiche non sono state fatte" in disco_guasto.detti[0]
        disco_guasto.rotto = False
        assert _invio_sulla_voce(dlg, voce)[1] != com_era
        assert disco_guasto.suoni == ["errore", "timbratura"] and len(disco_guasto.detti) == 1
        assert sul_disco() == dopo

    def test_eliminare_un_giocatore(self, gestione, disco_guasto):
        dlg = gestione(ROSSI)
        disco_guasto.rotto = True
        dlg.delete_player("ROSMA001")
        assert disco_guasto.suoni == ["errore"] and len(disco_guasto.detti) == 2
        assert _nel_database("id") == "ROSMA001" and dlg.list_players.GetCount() == 1 and list(dlg.players_db) == ["ROSMA001"]

    def test_aggiungere_un_giocatore(self, gestione, disco_guasto):
        """Restando in memoria, al secondo tentativo ce n'erano due."""
        dlg = gestione(ROSSI)
        gestione.stato["scritto"] = "Verdi"
        disco_guasto.rotto = True
        dlg.on_add_player(None)
        assert disco_guasto.suoni == ["errore"] and list(dlg.players_db) == ["ROSMA001"]
        disco_guasto.rotto = False
        dlg.on_add_player(None)
        assert disco_guasto.suoni == ["errore", "aggiunta_giocatore"] and len(dlg.players_db) == 2

    def test_togliere_un_torneo_dallo_storico(self, gestione, disco_guasto):
        torneo = {"tournament_name": "Torneo del Circolo", "rank": 1, "total_players": 12, "date_completed": None}
        dlg = gestione({**ROSSI, "tournaments_played": [torneo]})
        voci = list(_voci_dell_albero(dlg))
        for rotto, tornei in ((True, 1), (False, 0)):
            disco_guasto.rotto = rotto
            _canc_sulla_voce(dlg, "Torneo del Circolo")
            assert len(_nel_database("tournaments_played")) == len(dlg.players_db["ROSMA001"]["tournaments_played"]) == tornei
            assert (list(_voci_dell_albero(dlg)) == voci) is rotto
        assert disco_guasto.suoni[0] == "errore"


class TestEloClubEdEsperienza:
    """Fino alla 12.3.0 li cambiava soltanto il programma a parte del database
    (issue 100)."""

    def test_l_elo_club(self, gestione):
        dlg = gestione({**ROSSI, "elo_club": 1500.0})
        gestione.stato["scritto"] = "1550"
        assert _invio_sulla_voce(dlg, "Elo Club: ") == ("Elo Club: 1500", "Elo Club: 1550")
        assert _nel_database("elo_club") == 1550

    @pytest.mark.parametrize(("prima", "dopo"), [(None, True), (False, True), (True, False)])
    def test_l_esperienza(self, gestione, scelta, prima, dopo):
        """Da qui dipende il fattore K di chi ha meno di trenta partite."""
        from stats import get_k_factor

        scheda = {**ROSSI, "birth_date": "1980-01-01"} if prima is None else {**ROSSI, "birth_date": "1980-01-01", "experienced": prima}
        dlg = gestione(scheda)
        scelta["risposta"] = 0 if dopo else 1
        parole = {True: "Sì", False: "No"}

        assert _invio_sulla_voce(dlg, "Giocatore esperto: ") == (f"Giocatore esperto: {parole[bool(prima)]}", f"Giocatore esperto: {parole[dopo]}")

        assert scelta["proposta"] == (0 if prima else 1)
        assert _nel_database("experienced") is dopo
        assert get_k_factor(dlg.players_db["ROSMA001"], "2026-12-27") == (20 if dopo else 40)

    def test_con_annulla_resta(self, gestione, scelta):
        import wx

        dlg = gestione({**ROSSI, "experienced": True})
        prima = _byte_del_database()
        scelta.update(esito=wx.ID_CANCEL, risposta=1)
        assert _invio_sulla_voce(dlg, "Giocatore esperto: ") == ("Giocatore esperto: Sì",) * 2
        assert _byte_del_database() == prima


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

    def test_i_cambi(self):
        """Dalla 13.0.0 tutti i dati del FIDE (issue 100); il titolo e la data
        di nascita soltanto se mancano, un Elo a zero mai."""
        from db_players import cambi_dal_fide

        assert cambi_dal_fide({**ROSSI, "fide_title": ""}, {**FIDE, "games": 9, "rapid_games": 0, "w_title": ""}) == {
            "current_elo": 1700,
            "elo_rapid": 1650,
            "elo_blitz": 1580,
            "fide_title": "FM",
            "fide_k_factor": 20,
            "fide_blitz_k": 20,
            "fide_standard_games": 9,
            "fide_rapid_games": 0,
            "birth_date": "1990-01-01",
        }
        scheda = {**ROSSI, "current_elo": 1700, "fide_title": "IM", "birth_date": "1990-05-12", "fide_k_factor": 20, "fide_blitz_k": 20}
        assert cambi_dal_fide(scheda, {**FIDE, "elo_rapid": 0, "elo_blitz": None}) == {}

    def test_un_k_a_zero_non_cancella_quello_della_scheda(self):
        """Il FIDE scrive zero a chi non ha Elo in quella cadenza: il K scritto
        dall'arbitro spariva, e i conti prendevano il 40."""
        from db_players import cambi_dal_fide
        from stats import get_k_factor

        scheda = {**ROSSI, "fide_k_factor": 20, "birth_date": "1980-01-01", "fide_title": "FM", "current_elo": 1700}
        cambi = cambi_dal_fide(scheda, {**FIDE, "elo_rapid": 0, "elo_blitz": 0, "k_factor": 0, "rapid_k": 0, "blitz_k": 0, "games": 0})
        assert cambi == {"fide_standard_games": 0}
        assert get_k_factor({**scheda, **cambi}, "2026-12-27") == 20

    @pytest.mark.parametrize(
        ("scheda", "fide", "cambio"),
        [("i", None, {"flag": ""}), ("i", "", {"flag": ""}), ("wi", "w", {"flag": "w"}), ("", "i", {"flag": "i"}), ("", None, {}), (None, None, {}), ("i", "i", {})],
    )
    def test_il_flag_segue_il_fide(self, scheda, fide, cambio):
        """Anche quando il FIDE lo toglie: fino alla 13.0.0 restava quello di
        prima, per esempio a un inattivo tornato attivo (issue 119)."""
        from db_players import cambi_dal_fide

        cambi = cambi_dal_fide({**ROSSI, "flag": scheda}, {**FIDE, "flag": fide})
        assert {campo: valore for campo, valore in cambi.items() if campo == "flag"} == cambio

    @pytest.mark.parametrize(("nascita", "anno", "dopo"), [("1990-01-01", 2012, "2012-01-01"), ("1990-01-01", 1990, None), ("1990-01-01", None, None), ("1990-01-02", 2012, None), (None, 2012, "2012-01-01")])
    def test_la_data_di_comodo_conta_come_mancante(self, nascita, anno, dopo):
        """1990-01-01 la scrivono le finestre a chi si aggiunge a mano."""
        from db_players import cambi_dal_fide

        assert cambi_dal_fide({**ROSSI, "birth_date": nascita}, {**FIDE, "birth_year": anno}).get("birth_date") == dopo

    @pytest.fixture
    def sincronizza(self, telaio, monkeypatch):  # noqa: F811
        """La finestra vera, con Rossi nel database locale e i record FIDE
        dati; ogni domanda ha Si\', e fra gli omonimi si sceglie il secondo."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        class Risposta:
            def __init__(self, *a, **k):
                pass

            def ShowModal(self):
                return self.esito

            def Destroy(self):
                pass

            def GetSelection(self):
                return 1

            def Update(self, *a):
                pass

        monkeypatch.setattr(modulo, "AccessibleMsgDialog", type("Si", (Risposta,), {"esito": wx.ID_YES}))
        monkeypatch.setattr(modulo.wx, "SingleChoiceDialog", type("Scelta", (Risposta,), {"esito": wx.ID_OK}))
        monkeypatch.setattr(modulo.wx, "ProgressDialog", Risposta)
        monkeypatch.setattr(modulo, "play_sound", lambda *a, **k: True)
        monkeypatch.setattr(modulo, "fide_db_exists", lambda: True)
        monkeypatch.setattr(modulo.SyncDatabaseDialog, "EndModal", lambda self, codice: None)
        aperti = []

        def apri(scheda, *record):
            _scrivi_il_database((scheda,))
            monkeypatch.setattr(modulo, "get_player_by_fide_id", lambda numero: dict(record[0]))
            monkeypatch.setattr(modulo, "search_players_by_name", lambda nome, cognome: [dict(r) for r in record])
            aperti.append(modulo.SyncDatabaseDialog(telaio, {}))
            return aperti[-1]

        yield apri
        for dialogo in aperti:
            _chiudi(dialogo)

    @pytest.mark.parametrize("modo", ["on_bulk_sync", "on_step_sync"])
    @pytest.mark.parametrize("omonimi", [False, True])
    def test_tutti_i_dati_del_fide_nel_database(self, sincronizza, modo, omonimi):
        """In blocco e uno per volta, con e senza omonimi. Fino alla 12.3.0
        Elo rapid e blitz, fattori K e partite arrivavano soltanto a chi aveva
        un omonimo, e soltanto uno per volta (issue 100)."""
        scheda = {**ROSSI, "fide_id_num_str": "0" if omonimi else "812345", "birth_date": "1990-05-12"}
        altro = {**FIDE, "id_fide": 1, "elo_rapid": 1111}
        dialogo = sincronizza(scheda, *((altro, FIDE) if omonimi else (FIDE,)))
        if not omonimi:
            assert " - 3 aggiornamenti di punteggio Elo\n - 2 aggiornamenti di fattori K e partite FIDE\n - 1 " in dialogo.txt_summary.GetValue()

        getattr(dialogo, modo)(None)

        attesi = {"fide_id_num_str": "812345", "current_elo": 1700, "elo_rapid": 1650, "elo_blitz": 1580, "fide_k_factor": 20, "fide_blitz_k": 20, "fide_title": "FM", "birth_date": "1990-05-12"}
        assert {campo: _nel_database(campo) for campo in attesi} == attesi

    @pytest.mark.parametrize("modo", ["on_bulk_sync", "on_step_sync"])
    @pytest.mark.parametrize("omonimi", [False, True])
    def test_se_il_database_non_si_salva(self, telaio, sincronizza, disco_guasto, monkeypatch, modo, omonimi):  # noqa: F811
        """Fino alla 12.3.0 si leggeva completata con successo. La finestra si
        chiude senza dirlo, e riaperta ritrova le stesse modifiche."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        scheda = {**ROSSI, "fide_id_num_str": "0" if omonimi else "812345"}
        dialogo = sincronizza(scheda, *(({**FIDE, "id_fide": 1}, FIDE) if omonimi else (FIDE,)))
        suoni, chiusure = [], []
        monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        monkeypatch.setattr(modulo.SyncDatabaseDialog, "EndModal", lambda self, codice: chiusure.append(codice))
        disco_guasto.rotto = True
        getattr(dialogo, modo)(None)
        assert len(disco_guasto.detti) == 1 and disco_guasto.suoni == ["errore"]
        assert "salvato" not in suoni and chiusure == [wx.ID_CANCEL] and _nel_database("current_elo") == 1650

        disco_guasto.rotto = False
        riaperta = modulo.SyncDatabaseDialog(telaio, {})
        try:
            assert len(riaperta.changes) == 1
            getattr(riaperta, modo)(None)
        finally:
            _chiudi(riaperta)
        assert suoni[-1] == "salvato" and chiusure[1:] == [wx.ID_OK] and _nel_database("current_elo") == 1700
        assert len(disco_guasto.detti) == 1

    def test_il_flag_tolto_nella_finestra(self, sincronizza, monkeypatch):
        """La domanda passo passo dice N/D, e la scheda resta senza flag."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        dialogo = sincronizza({**ROSSI, "fide_id_num_str": "812345", "flag": "i"}, FIDE)
        testi = []

        class Messaggio:
            def __init__(self, genitore, titolo, testo, *a, **k):
                testi.append(testo)

            def ShowModal(self):
                return wx.ID_YES

            def Destroy(self):
                pass

        monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
        dialogo.on_step_sync(None)
        assert "\n - Flag (Caratteristica): i -> N/D" in testi[0]
        assert _nel_database("flag") == ""

    def test_senza_il_database_fide(self, telaio, monkeypatch):  # noqa: F811
        """Fino alla 13.0.0 diceva gia' perfettamente sincronizzato (issue
        119)."""
        from gui.dialogs import sync_database_dialog as modulo

        _scrivi_il_database((ROSSI,))
        monkeypatch.setattr(modulo, "fide_db_exists", lambda: False)
        dialogo = modulo.SyncDatabaseDialog(telaio, {})
        try:
            testo = dialogo.txt_summary.GetValue()
            assert "database FIDE manca" in testo and "Verifica Aggiornamenti FIDE" in testo and "sincronizzato" not in testo
            assert not hasattr(dialogo, "btn_bulk")
        finally:
            _chiudi(dialogo)

    @pytest.mark.parametrize(
        ("scelte", "fine", "suono"),
        [
            ("ESC ESC", "Omonimi risolti: 0. Saltati: 2. Quelli saltati si ripropongono alla prossima sincronizzazione.", "salto"),
            ("OK ESC", "Omonimi risolti: 1. Saltati: 1. Quelli saltati si ripropongono alla prossima sincronizzazione.", "salvato"),
            ("OK OK", "Tutti gli omonimi sono stati risolti e salvati.", "salvato"),
        ],
    )
    def test_gli_omonimi_saltati_si_contano(self, telaio, sincronizza, monkeypatch, scelte, fine, suono):  # noqa: F811
        """Con Aggiorna Tutto, ESC a una scelta fra gli omonimi la salta: fino
        alla 13.0.0 il messaggio li diceva tutti risolti (issue 119). Quelli
        saltati tornano davvero alla volta dopo."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        sincronizza({**ROSSI, "fide_id_num_str": "0"}, {**FIDE, "id_fide": 1}, FIDE)
        _scrivi_il_database(({**ROSSI, "fide_id_num_str": "0"}, {**ROSSI, "id": "ROSMA002", "fide_id_num_str": "0"}))
        monkeypatch.setattr(modulo, "get_player_by_fide_id", lambda numero: None)
        testi, suoni = [], []

        class Messaggio:
            def __init__(self, genitore, titolo, testo, *a, **k):
                testi.append(testo)

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        risposte = [wx.ID_OK if scelta == "OK" else wx.ID_CANCEL for scelta in scelte.split()]
        monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
        monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        monkeypatch.setattr(modulo.wx.SingleChoiceDialog, "ShowModal", lambda self: risposte.pop(0))
        dialogo = modulo.SyncDatabaseDialog(telaio, {})
        dopo = None
        try:
            dialogo.on_bulk_sync(None)
            dopo = modulo.SyncDatabaseDialog(telaio, {})
            assert len(dopo.changes) == scelte.split().count("ESC")
        finally:
            _chiudi(dialogo)
            if dopo is not None:
                _chiudi(dopo)
        assert (testi[-1], suoni[-1]) == (fine, suono)

    def test_il_disco_si_guasta_mentre_si_scelgono_gli_omonimi(self, sincronizza, disco_guasto, monkeypatch):
        """In blocco i salvataggi sono due: il primo riesce, il secondo no."""
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        dialogo = sincronizza({**ROSSI, "fide_id_num_str": "0"}, {**FIDE, "id_fide": 1}, FIDE)
        suoni, chiusure = [], []
        monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        monkeypatch.setattr(modulo.SyncDatabaseDialog, "EndModal", lambda self, codice: chiusure.append(codice))
        monkeypatch.setattr(modulo.wx.SingleChoiceDialog, "ShowModal", lambda self: setattr(disco_guasto, "rotto", True) or wx.ID_OK)
        dialogo.on_bulk_sync(None)
        assert len(disco_guasto.detti) == 1 and disco_guasto.suoni == ["errore"]
        assert "omonimi_ambigui" in suoni and "salvato" not in suoni and chiusure == [wx.ID_CANCEL]
        assert _nel_database("current_elo") == 1650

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
            "- FIDE Standard K: N/D -> 20",
        ]


def test_nessun_none_nelle_ricerche_fide():
    """Il database del FIDE ha la chiave dell'anno di nascita anche quando e'
    null, in quasi trentaquattromila giocatori, e get con un ripiego lasciava
    passare None: nella consultazione, nell'iscrizione e fra
    gli omonimi. Si leggono i sorgenti, perche' i punti sono piu' d'uno."""
    radice = os.path.join(os.path.dirname(__file__), "..")
    for nome in ("src/gui/dialogs/fide_query_dialog.py", "src/gui/dialogs/player_enrollment_dialog.py", "src/gui/dialogs/sync_database_dialog.py", "src/db_players.py"):
        with open(os.path.join(radice, nome), encoding="utf-8") as file:
            testo = file.read()
        letti = re.findall(r'\.get\("birth_year"[^)]*\)( or)?', testo)
        assert letti, nome
        assert not re.search(r'\.get\("birth_year", ', testo), nome
