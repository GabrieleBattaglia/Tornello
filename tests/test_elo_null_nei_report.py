"""Un Elo null nel turno corrente, nella classifica e nei conti, dalla
correzione della issue 83.

Un file di torneo scritto a mano puo' avere l'Elo di partenza di un
iscritto null, "initial_elo": null; i file del programma non lo hanno.
Fino alla 10.19.73 il turno corrente e la classifica, Tornello - nome -
Turno corrente.txt e Tornello - nome - Classifica.txt, non si scrivevano:
restavano quelli di prima, o mancavano, e nel prompt dei comandi usciva
"Errore imprevisto in save_current_tournament_round_file: int() argument
must be ..." e "Errore inatteso durante save_standings_text: float()
argument must be ...". Succedeva dopo il ripristino di una copia di
sicurezza che la finestra non carica; la finestra un torneo cosi' non lo
apriva, fino alla correzione della issue 78, e aperto si sarebbero fermati
anche il salvataggio dei due file, la voce Classifica e la voce di un turno.
Lo stesso float() fermava lo start rank, e con lui l'abbinamento del turno,
e l'int() del file TRF per bbpPairings. Adesso l'Elo null si scrive ?, come nei
file dei dettagli dei turni dalla 10.19.65, con elo_intero_da_scrivere di
utils, e nei conti, l'ordine di partenza, la colonna Tab, lo start rank e il
TRF, vale DEFAULT_ELO, 1399, come un Elo che manca, con elo_nei_conti di
utils. Lo stesso nei conti di stats, a cui fino alla 10.19.73 un Elo null
non arrivava, e che non si sarebbero fermati ma lo avrebbero trattato a
modo loro: lo spareggio sull'Elo iniziale, RTNG, e il TPN gli davano 0, e la
variazione Elo, la performance, l'ARO, il TPR, il PTP e l'APRO degli
avversari lasciavano fuori la partita.
Il torneo e' Canc di test_canc_nell_albero, al turno 2: l'Elo di Neri e di
Bianchi, che riposa, null; quello di Verdi con il punto zero, come lo tiene
un torneo nato nella finestra; Ferrari ha 1300.5, con i decimali, che
Players_DB.py puo' dare e che si scrive 1300, troncato come faceva int(), e
gli altri 1500. Le prove
della finestra girano sulla finestra principale vera, mai mostrata, con i
messaggi finti e i suoni annotati. Tutto sta nella cartella temporanea
della prova."""

import io
import json
import os
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest
from conftest import senza_la_data_del_report
from test_canc_nell_albero import _domande, _torneo, principale, suoni  # noqa: F401

# Le righe del turno corrente con gli Elo del torneo della prova.
RIGHE_DEL_TURNO_CORRENTE = [
    "   18:00 IDG:5, Marco Russo (1500) vs Elena Ferrari (1300), Canale: , Arbitro: ",
    "  IDG:4 Anna Verdi (1500) - Paolo Neri (?)  0-1",
    " Luca Bianchi (?) ha il BYE",
]
# L'inizio delle righe della classifica, fino ai punti: la posizione, con la
# differenza dalla posizione di partenza, il nome e l'Elo iniziale. Bianchi
# e Neri partono terzo e quarto, con 1399, dopo i due 1500 e prima di
# Ferrari, 1300.
RIGHE_DELLA_CLASSIFICA = [
    "  1 (+2)        Bianchi, Luca               [   ?]   1.5",
    "  2 (+2)        Neri, Paolo                 [   ?]   1.5",
    "  3 (-2)        Russo, Marco                [1500]   0.5",
    "  4 (+1)        Ferrari, Elena              [1300]   0.5",
    "  5 (-3)        Verdi, Anna                 [1500]   0.0",
]
ORDINE_DI_PARTENZA = ["RUS", "VER", "BIA", "NER", "FER"]


@pytest.fixture(params=["null", "manca"], autouse=True)
def come(request, monkeypatch):
    """L'Elo di partenza null, oppure senza la chiave nel file del torneo:
    dalla correzione della issue 97 le due forme danno le stesse righe e gli
    stessi numeri. Fino alla 10.20.0 un Elo che mancava si scriveva 1399 o 0,
    e gli avversari lasciavano fuori la partita dai loro conti."""
    monkeypatch.setitem(COME, "manca", request.param == "manca")
    return request.param


COME = {"manca": False}


def _senza_elo(giocatore, chiave="initial_elo"):
    """Toglie l'Elo al giocatore, nella forma della prova."""
    giocatore[chiave] = None
    if COME["manca"]:
        del giocatore[chiave]


def _torneo_con_l_elo_null():
    torneo = _torneo()
    giocatori = torneo["players_dict"]
    _senza_elo(giocatori["NER"])
    _senza_elo(giocatori["BIA"])
    giocatori["VER"]["initial_elo"] = 1500.0
    giocatori["FER"]["initial_elo"] = 1300.5
    return torneo


def _scrivi(torneo):
    from config import user_data_path

    percorso = user_data_path("Tornello - Canc.json")
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in torneo.items() if k != "players_dict"}, f)
    return percorso


def _report():
    """Il turno corrente e la classifica del torneo Canc nella cartella del
    programma, deviata nella cartella della prova, riga per riga; None per
    un file che non c'e'."""
    from config import user_data_path

    uscita = {}
    for quale in ("Turno corrente", "Classifica"):
        percorso = user_data_path(f"Tornello - Canc - {quale}.txt")
        if not os.path.exists(percorso):
            uscita[quale] = None
            continue
        with open(percorso, encoding="utf-8-sig") as f:
            uscita[quale] = f.read().splitlines()
    return uscita


def _righe_dei_giocatori(righe):
    """Le righe della classifica dei cinque giocatori, fino ai punti."""
    nomi = ("Bianchi, Luca", "Neri, Paolo", "Russo, Marco", "Ferrari, Elena", "Verdi, Anna")
    return [r[: len(RIGHE_DELLA_CLASSIFICA[0])] for r in righe if any(n in r for n in nomi)]


def _senza_errori(uscita):
    return [r for r in uscita.splitlines() if "rrore" in r]


class TestITesti:
    def test_il_turno_corrente(self):
        from reports import get_current_round_report_text

        righe = get_current_round_report_text(_torneo_con_l_elo_null()).splitlines()

        assert righe[0] == "Nome Torneo: Canc - Turno: 2"
        assert [r for r in righe if "IDG:" in r or "BYE" in r] == RIGHE_DEL_TURNO_CORRENTE

    def test_la_classifica(self):
        from reports import get_standings_text

        with redirect_stdout(io.StringIO()):
            testo = get_standings_text(_torneo_con_l_elo_null())

        assert "Classifica Parziale - Durante Turno 2" in testo
        assert _righe_dei_giocatori(testo.splitlines()) == RIGHE_DELLA_CLASSIFICA

    def test_i_due_file(self, cestino_finto):
        """save_current_tournament_round_file e save_standings_text, come a
        ogni salvataggio: i due file si scrivono interi, senza errori nel
        prompt dei comandi."""
        from reports import save_current_tournament_round_file, save_standings_text

        torneo = _torneo_con_l_elo_null()
        with redirect_stdout(io.StringIO()) as uscita:
            save_current_tournament_round_file(torneo)
            save_standings_text(torneo)

        assert _senza_errori(uscita.getvalue()) == []
        report = _report()
        assert [r for r in report["Turno corrente"] if "IDG:" in r or "BYE" in r] == RIGHE_DEL_TURNO_CORRENTE
        assert _righe_dei_giocatori(report["Classifica"]) == RIGHE_DELLA_CLASSIFICA
        # Il torneo tiene l'Elo null com'era.
        assert torneo["players_dict"]["NER"].get("initial_elo") is None
        assert cestino_finto.tentativi == []


class TestIConti:
    def test_l_ordine_di_partenza_e_lo_start_rank(self):
        """L'Elo null vale 1399: fra i 1500 e il 1300, a pari Elo per
        cognome. L'ordine di partenza della classifica e lo start rank sono
        lo stesso ordine."""
        from reports import _ordine_di_partenza
        from tournament import mappa_start_rank, ordina_per_start_rank

        giocatori = _torneo_con_l_elo_null()["players"]

        assert [g["id"] for g in _ordine_di_partenza(giocatori)] == ORDINE_DI_PARTENZA
        assert [g["id"] for g in ordina_per_start_rank(giocatori)] == ORDINE_DI_PARTENZA
        assert mappa_start_rank(giocatori) == {pid: n for n, pid in enumerate(ORDINE_DI_PARTENZA, 1)}

    def test_lo_spareggio_sull_elo_iniziale(self):
        """Il criterio initial_elo del formato vecchio, che
        normalize_tiebreak_entry traduce in RTNG, e RTNG: per un Elo null
        1399, DEFAULT_ELO, dalla correzione della issue 83, e cosi' per un
        Elo che non e' un numero, NaN compreso; il codice fino alla 10.19.73
        dava 0. Dalla
        correzione della issue 97 anche un Elo che manca del tutto da' 1399;
        uno zero da' ancora 0. Il ramo initial_elo di get_criterion_value non
        si raggiunge."""
        from reports import get_criterion_value

        torneo = _torneo_con_l_elo_null()
        torneo["players"].append({"id": "X1", "first_name": "Ugo", "last_name": "Senza"})
        torneo["players"].append({"id": "X2", "first_name": "Ida", "last_name": "Zero", "initial_elo": 0})
        torneo["players"].append({"id": "X3", "first_name": "Eva", "last_name": "Nan", "initial_elo": float("nan")})
        torneo["players_dict"] = {g["id"]: g for g in torneo["players"]}
        giocatori = torneo["players_dict"]

        for criterio in ("initial_elo", {"key": "RTNG", "modifiers": {}}):
            valori = [get_criterion_value(giocatori[pid], criterio, torneo) for pid in ("NER", "FER", "VER", "X1", "X2", "X3")]
            assert valori == [1399, 1300, 1500, 1399, 0, 1399]

    def test_lo_spareggio_salvato_dei_tornei_finalizzati_prima(self):
        """La colonna RTNG di un torneo finalizzato prima della 10.13.19,
        senza i valori salvati, che la classifica rilegge dall'Elo di
        partenza: dalla correzione della issue 83 un Elo null da' 1399, come
        compute_rating_tiebreak; il codice fino alla 10.19.73 dava n.d., ma
        la classifica si fermava prima. Dalla correzione della issue 97 anche
        un Elo che manca da' 1399."""
        from reports import _valore_salvato

        criterio = {"key": "RTNG", "modifiers": {}}
        valori = [_valore_salvato(giocatore, criterio) for giocatore in ({"initial_elo": None}, {"initial_elo": 1612.5}, {})]

        assert valori == [(True, 1399), (True, 1612), (True, 1399)]

    def test_il_tpn_e_lo_start_rank(self):
        """Il TPN, il numero di sorteggio fra gli spareggi, da' a ogni
        giocatore il suo numero di partenza degli abbinamenti, mappa_start_rank:
        dalla correzione della issue 83 un Elo null vale 1399 anche qui. Con
        il codice fino alla 10.19.73 valeva 0, e Bianchi aveva TPN 4 e Neri
        5, dopo Ferrari, mentre negli abbinamenti erano terzo e quarto."""
        from stats import compute_tournament_pairing_number
        from tournament import mappa_start_rank

        torneo = _torneo_con_l_elo_null()

        assert {g["id"]: compute_tournament_pairing_number(g["id"], torneo) for g in torneo["players"]} == mappa_start_rank(torneo["players"])

    def test_i_conti_come_con_1399_scritto(self):
        """La variazione Elo, la performance, l'ARO con e senza Cut-1, il
        TPR, il PTP, l'APRO, l'APPO, RTNG e TPN di tutti i giocatori, con
        gli Elo null, danno gli stessi numeri del torneo con 1399 scritto per
        esteso al loro posto. Con il codice fino alla 10.19.73 gli avversari
        con l'Elo null restavano fuori: per esempio Verdi, che ha perso con
        Bianchi e con Neri, aveva l'ARO None, invece di 1399, e la
        variazione Elo 0, senza partite valide, invece di -26."""
        import stats

        con_il_null = _torneo_con_l_elo_null()
        con_1399 = _torneo_con_l_elo_null()
        for pid in ("NER", "BIA"):
            con_1399["players_dict"][pid]["initial_elo"] = 1399.0

        def conti(torneo):
            giocatori = torneo["players_dict"]
            esito = {}
            for pid in giocatori:
                esito[pid] = (
                    stats.calculate_elo_change(giocatori[pid], giocatori),
                    stats.partite_giocate_nel_torneo(giocatori[pid], giocatori),
                    stats.calculate_performance_rating(giocatori[pid], giocatori),
                    stats.compute_aro(pid, torneo),
                    stats.compute_aro_generic(pid, torneo, cut1=True),
                    stats.compute_tpr(pid, torneo),
                    stats.compute_ptp(pid, torneo),
                    stats.compute_apro(pid, torneo),
                    stats.compute_appo(pid, torneo),
                    stats.compute_rating_tiebreak(pid, torneo),
                    stats.compute_tournament_pairing_number(pid, torneo),
                )
            return esito

        with redirect_stdout(io.StringIO()) as uscita:
            attesi = conti(con_1399)
            ottenuti = conti(con_il_null)

        assert ottenuti == attesi
        assert (attesi["VER"][0], attesi["VER"][1], attesi["VER"][3]) == (-26, 2, 1399)
        # Nessun avviso per gli avversari con l'Elo null, e nemmeno, dalla
        # decisione di Gabriele del 21 dicembre 2026, per l'Elo del giocatore
        # stesso: fino ad allora calculate_elo_change scriveva "Warning: Elo
        # iniziale non valido (None) per giocatore NER. Usato 1399.0].", che
        # la console, che dalla stessa decisione tiene l'Elo null, avrebbe
        # mostrato a ogni salvataggio.
        assert [r for r in uscita.getvalue().splitlines() if "Warning" in r] == []

    def test_la_classifica_come_con_1399_scritto(self):
        """La classifica con tutti gli spareggi che usano gli Elo, RTNG e TPN
        compresi, e' quella del torneo con 1399 scritto per esteso al posto
        degli Elo null: cambia soltanto la colonna dell'Elo iniziale, [   ?]
        invece di [1399]."""
        from reports import get_standings_text

        criteri = [{"key": chiave, "modifiers": {}} for chiave in ("RTNG", "TPN", "ARO", "TPR", "PTP", "APRO", "APPO")]
        testi = []
        for null in (True, False):
            torneo = _torneo_con_l_elo_null()
            if not null:
                for pid in ("NER", "BIA"):
                    torneo["players_dict"][pid]["initial_elo"] = 1399.0
            torneo["tiebreaks"] = criteri
            with redirect_stdout(io.StringIO()):
                testi.append(get_standings_text(torneo))

        con_il_null, con_1399 = testi
        assert "[   ?]" in con_il_null and "[1399]" not in con_il_null
        assert senza_la_data_del_report(con_il_null.replace("[   ?]", "[1399]")) == senza_la_data_del_report(con_1399)

    def test_l_elenco_iniziale_prima_del_turno_1(self):
        """Il torneo in preparazione: i numeri della classifica che il
        salvataggio scrive nel file, con la posizione nell'ordine di
        partenza, si calcolano, e Neri e' quarto."""
        from reports import aggiorna_la_classifica_in_corso

        torneo = _torneo_con_l_elo_null()
        torneo["rounds"] = []
        torneo["current_round"] = 1
        for giocatore in torneo["players"]:
            giocatore["results_history"] = []
            giocatore["points"] = 0.0

        with redirect_stdout(io.StringIO()):
            assert aggiorna_la_classifica_in_corso(torneo, players_db={}) is True

        assert {g["id"]: g["display_rank"] for g in torneo["players"]} == {pid: n for n, pid in enumerate(ORDINE_DI_PARTENZA, 1)}

    def test_il_file_trf_e_l_abbinamento(self):
        """Il turno 1 di quattro giocatori, con l'Elo di Carli null: nel file
        TRF per bbpPairings ha 1399, alla colonna dell'Elo, ed e' il terzo
        dello start rank; il vero bbpPairings abbina il primo con il terzo e
        il secondo con il quarto."""
        from engine import genera_stringa_trf_per_bbpairings
        from tournament import generate_pairings_for_round, mappa_start_rank, ordina_per_start_rank

        giocatori = [
            {"id": codice, "first_name": nome, "last_name": cognome, "initial_elo": elo, "points": 0.0, "withdrawn": False, "results_history": [], "sex": "m", "federation": "ITA"}
            for codice, cognome, nome, elo in (
                ("ALF", "Alfieri", "Anna", 2000),
                ("BAR", "Barbieri", "Bruno", 1800),
                ("CAR", "Carli", "Carla", None),
                ("DEL", "Delfini", "Dario", 1300),
            )
        ]
        torneo = {
            "name": "Trf",
            "site": "Online",
            "federation_code": "ITA",
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
            "total_rounds": 3,
            "current_round": 1,
            "next_match_id": 1,
            "chief_arbiter": "Gabry",
            "time_control": {"minutes": 60, "increment": 0},
            "initial_board1_color_setting": "white1",
            "bye_value": 0.5,
            "players": giocatori,
            "rounds": [],
        }
        torneo["players_dict"] = {g["id"]: g for g in giocatori}
        _senza_elo(torneo["players_dict"]["CAR"])

        with redirect_stdout(io.StringIO()):
            trf = genera_stringa_trf_per_bbpairings(torneo, ordina_per_start_rank(giocatori), mappa_start_rank(giocatori))
        assert trf
        riga = next(r for r in trf.splitlines() if "Carli, Carla" in r)
        assert riga[:8] == "001    3"
        assert riga[48:52] == "1399"

        with redirect_stdout(io.StringIO()):
            partite = generate_pairings_for_round(torneo)

        assert partite is not None
        assert sorted(sorted((p["white_player_id"], p["black_player_id"])) for p in partite) == [["ALF", "CAR"], ["BAR", "DEL"]]
        assert torneo["players_dict"]["CAR"].get("initial_elo") is None


class TestNellaFinestra:
    def test_le_voci_dell_albero_e_il_salvataggio(self, principale, suoni, monkeypatch, cestino_finto):  # noqa: F811
        """Aperto il torneo, la voce Classifica e la voce del Turno 2
        mostrano nell'area centrale la classifica e il turno, con ? per gli
        Elo null; il salvataggio della finestra scrive i due file, senza
        errori nel prompt dei comandi."""
        percorso = _scrivi(_torneo_con_l_elo_null())
        domande = _domande(monkeypatch)
        principale.load_tournament(percorso)
        assert principale._e_il_torneo_aperto(percorso)

        principale.show_standings_verbose()
        assert _righe_dei_giocatori(principale.main_text.GetValue().splitlines()) == RIGHE_DELLA_CLASSIFICA
        principale.show_single_round_report_verbose(2)
        righe = principale.main_text.GetValue().splitlines()
        assert [r for r in righe if "IDG:" in r or "BYE" in r] == RIGHE_DEL_TURNO_CORRENTE

        with redirect_stdout(io.StringIO()) as uscita:
            principale._save_state()

        assert _senza_errori(uscita.getvalue()) == []
        report = _report()
        assert [r for r in report["Turno corrente"] if "IDG:" in r or "BYE" in r] == RIGHE_DEL_TURNO_CORRENTE
        assert _righe_dei_giocatori(report["Classifica"]) == RIGHE_DELLA_CLASSIFICA
        assert domande.aperte == []
        assert "errore" not in suoni

    def test_dopo_il_ripristino_che_la_finestra_non_carica(self, principale, suoni, monkeypatch, cestino_finto):  # noqa: F811
        """_report_del_torneo_ripristinato, come dopo il ripristino della
        copia del torneo con un altro torneo aperto, o dentro la procedura
        guidata: il turno corrente e la classifica del torneo ripristinato si
        scrivono interi, senza errori nel prompt dei comandi."""
        percorso = _scrivi(_torneo_con_l_elo_null())
        assert _report() == {"Turno corrente": None, "Classifica": None}
        domande = _domande(monkeypatch)

        with redirect_stdout(io.StringIO()) as uscita:
            principale._report_del_torneo_ripristinato(SimpleNamespace(destinazione=percorso))

        assert _senza_errori(uscita.getvalue()) == []
        report = _report()
        assert report["Turno corrente"][0] == "Nome Torneo: Canc - Turno: 2"
        assert [r for r in report["Turno corrente"] if "IDG:" in r or "BYE" in r] == RIGHE_DEL_TURNO_CORRENTE
        assert _righe_dei_giocatori(report["Classifica"]) == RIGHE_DELLA_CLASSIFICA
        assert domande.aperte == []
        assert principale.current_tournament is None
        with open(percorso, encoding="utf-8") as f:
            assert next(g for g in json.load(f)["players"] if g["id"] == "NER").get("initial_elo", "manca") == ("manca" if COME["manca"] else None)


def test_la_finalizzazione_della_finestra(tmp_path, monkeypatch):
    """La finalizzazione della finestra, ui.finalize_tournament, nel banco
    di test_finalizzazione: G1, 1800, batte G2, con l'Elo di partenza
    null, che nel database ha 1700; G3 e G4 pattano. Il database viene
    uguale a quello del torneo con 1399 scritto per esteso: G1 arriva a 1803
    con 11 partite, G2 a 1697. Dalla correzione della issue 83, che la
    correzione della issue 78 rende raggiungibile, perche' la finestra apre
    il torneo: con il codice fino alla 10.19.73 G1 restava a 1800 con 10
    partite, perche' la partita non entrava ne' nell'Elo ne' nelle partite
    giocate."""
    import shutil

    from test_finalizzazione import _cartella_archivio, _finalizza, _giocatori_del_db, _leggi_byte, _scrivi, prepara_il_banco

    banco = prepara_il_banco(tmp_path, monkeypatch)
    database_prima = _leggi_byte(banco.db)
    g2 = next(g for g in banco.torneo["players"] if g["id"] == "G2")
    database = {}
    for elo in (1399.0, None):
        with open(banco.db, "wb") as f:
            f.write(database_prima)
        if os.path.isdir(_cartella_archivio()):
            shutil.rmtree(_cartella_archivio())
        g2["initial_elo"] = elo
        if elo is None:
            _senza_elo(g2)
        _scrivi(banco.file_torneo, banco.torneo)
        with redirect_stdout(io.StringIO()):
            assert _finalizza(banco) is True
        database[elo] = _giocatori_del_db(banco.db)

    assert database[None] == database[1399.0]
    g1, g2_dopo = database[None]["G1"], database[None]["G2"]
    assert (g1["current_elo"], g1["games_played"]) == (1803, 11)
    assert (g2_dopo["current_elo"], g2_dopo["games_played"]) == (1697, 11)
