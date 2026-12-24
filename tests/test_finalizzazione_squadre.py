# Prove della finalizzazione dei tornei a squadre, tappa 11 della issue 92:
# posizioni, storico, medaglie di squadra, riapertura e database.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Un girone di quattro squadre, con due scacchiere e una riserva a testa,
giocato fino in fondo: Alfa le vince tutte, Beta e Gamma pattano fra loro e
sono pari in tutto, Delta perde sempre. Le riserve non giocano mai, e il primo
giocatore di Alfa nel database non c'e'.

Tutto lavora nella cartella temporanea della prova, e il cestino e' finto."""

import copy
import glob
import json
import os
import types

import pytest
import test_finalizzazione
import test_schede_del_database
from test_comandi_delle_finestre import telaio  # noqa: F401 - fixture
from test_elo_nel_database import _voci_dell_albero
from test_prompt_della_console import players_db  # noqa: F401 - fixture
from test_schede_del_database import ROSSI, _invio_sulla_voce, gestione  # noqa: F401 - fixture
from test_squadre import gioca, torneo_a_squadre

NUMERI = {"S1": 1, "S2": 2, "S3": 3, "S4": 4}
CHI_MANCA = "ALF01"
SENZA_MEDAGLIE = {"gold": 0, "silver": 0, "bronze": 0, "wood": 0}
ORO = {**SENZA_MEDAGLIE, "team_gold": 1}
ARGENTO = {**SENZA_MEDAGLIE, "team_silver": 1}


def _scrivi(percorso, dati):
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(dati, f, indent=1, ensure_ascii=False)


def _leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        return json.load(f)


def _byte(percorso):
    with open(percorso, "rb") as f:
        return f.read()


def _database():
    import config

    return {g["id"]: g for g in _leggi(config.PLAYER_DB_FILE)["players"]}


def _righe_del_txt():
    import config

    with open(config.PLAYER_DB_TXT_FILE, encoding="utf-8-sig") as f:
        return f.read().splitlines()


def _gioca_il_turno(torneo, turno):
    from squadre import e_il_riposo, incontri, partite_dell_incontro, squadre_ai_colori

    for incontro in incontri(turno):
        if e_il_riposo(incontro) or incontro.get("awarded"):
            continue
        esiti = []
        for partita in partite_dell_incontro(turno, incontro):
            bianca, nera = squadre_ai_colori(incontro, partita)
            esiti.append("1/2-1/2" if {bianca, nera} == {"S2", "S3"} else "1-0" if bianca < nera else "0-1")
        gioca(torneo, turno, incontro, esiti)


def girone_giocato(cadenza="standard", ritiro=None):
    """Il girone finito. ritiro e' il turno dopo il quale Alfa si ritira."""
    from squadre import ritira_la_squadra
    from tournament import aggiorna_dopo_le_squadre, registra_il_girone

    torneo = torneo_a_squadre(4, 2, 3, name="Campionato", tournament_id="CAMPIONATO", tournament_category=cadenza)
    registra_il_girone(torneo, NUMERI)
    for turno in torneo["rounds"]:
        _gioca_il_turno(torneo, turno)
        if turno["round"] == ritiro:
            ritira_la_squadra(torneo, "S1")
    aggiorna_dopo_le_squadre(torneo)
    return torneo


def _scheda(giocatore):
    return {
        "id": giocatore["id"],
        "first_name": giocatore["first_name"],
        "last_name": giocatore["last_name"],
        "current_elo": giocatore["initial_elo"],
        "games_played": 40,
        "medals": dict(SENZA_MEDAGLIE),
        "tournaments_played": [],
    }


@pytest.fixture
def banco(monkeypatch):
    """Una funzione che mette un girone e il suo database nella cartella
    della prova: BET01 ha gia' due ori suoi e un argento di squadra."""
    import config
    import ui
    from db_players import load_players_db, save_players_db
    from tournament import save_tournament

    monkeypatch.setattr(ui, "play_sound", lambda *a, **k: None)

    def prepara(torneo=None, **opzioni):
        torneo = torneo or girone_giocato(**opzioni)
        schede = {g["id"]: _scheda(g) for g in torneo["players"] if g["id"] != CHI_MANCA}
        schede["BET01"]["medals"].update(gold=2, team_silver=1)
        assert save_players_db(schede)
        # Coi campi che la lettura aggiunge, come un database del programma.
        assert save_players_db(load_players_db())
        percorso = config.user_data_path("Tornello - Campionato.json")
        assert save_tournament(torneo, filepath=percorso)
        return types.SimpleNamespace(percorso=percorso, schede=_database())

    return prepara


def _finalizza(percorso):
    """Finalizza come fa la finestra: torneo e database appena letti."""
    from db_players import load_players_db
    from tournament import load_tournament
    from ui import finalize_tournament

    torneo, avvisi = load_tournament(percorso), []
    return finalize_tournament(torneo, load_players_db(), percorso, avvisi), torneo, avvisi


def _archiviati():
    import config

    return glob.glob(os.path.join(config.ARCHIVED_TOURNAMENTS_DIR, "**", "Tornello - Campionato.json"), recursive=True)


def _copia_di_prima():
    import config

    return glob.glob(os.path.join(config.user_data_path("backup"), "**", "*Campionato_pre_finalize_torneo_*.json"), recursive=True)[0]


def _posizioni(torneo):
    return {s["id"]: s["final_rank"] for s in torneo["teams"]}


def _riapri(cestino):
    from copie_di_sicurezza import percorsi_del_programma, prepara_ripristino, ripristina

    piano = prepara_ripristino(_copia_di_prima(), percorsi_del_programma())
    assert piano.rifiuto is None
    esito = ripristina(_copia_di_prima(), percorsi_del_programma(), cestino=cestino)
    assert esito.riuscito, esito.righe
    return piano


class TestPosizioniStoricoEMedaglie:
    def test_il_girone_finalizzato(self, banco):
        """Due squadre pari in tutto hanno la stessa posizione e la stessa
        medaglia, e la terza non c'e'."""
        from squadre import classifica_delle_squadre

        messo = banco()
        prima = _leggi(messo.percorso)
        in_corso = [(r.squadra["id"], r.posizione, r.punti_squadra, r.punti_partita, dict(r.valori)) for r in classifica_delle_squadre(prima)]
        riuscita, _torneo, avvisi = _finalizza(messo.percorso)
        assert riuscita is True
        assert [a.split(":")[0] for a in avvisi] == ["Un giocatore non era nel database dei giocatori"]
        archiviato = _leggi(_archiviati()[0])
        assert archiviato["concluded"] is True and not os.path.exists(messo.percorso)
        assert _posizioni(archiviato) == {"S1": 1, "S2": 2, "S3": 2, "S4": 4}
        assert [(s["final_match_points"], s["final_game_points"]) for s in archiviato["teams"]] == [(6, 6), (3, 3), (3, 3), (0, 0)]
        # La classifica riletta dal torneo concluso e' quella dell'ultimo
        # turno, spareggi compresi.
        salvati = {s["id"]: s["final_tiebreaks"] for s in archiviato["teams"]}
        assert [(r.squadra["id"], r.posizione, r.punti_squadra, r.punti_partita, salvati[r.squadra["id"]]) for r in classifica_delle_squadre(archiviato)] == in_corso
        # Le squadre e i giocatori restano nel loro ordine, e i giocatori non
        # hanno una posizione.
        for chiave in ("teams", "players"):
            assert [v["id"] for v in archiviato[chiave]] == [v["id"] for v in prima[chiave]]
        assert {g["final_rank"] for g in archiviato["players"]} == {None}
        assert not any("final_tiebreaks" in g for g in archiviato["players"])

        schede = _database()
        medaglie = {chi: scheda["medals"] for chi, scheda in schede.items()}
        assert medaglie == {
            "ALF01": ORO,
            "ALF02": ORO,
            "ALF03": SENZA_MEDAGLIE,
            "BET01": {**SENZA_MEDAGLIE, "gold": 2, "team_silver": 2},
            "BET02": ARGENTO,
            "BET03": SENZA_MEDAGLIE,
            "GAM01": ARGENTO,
            "GAM02": ARGENTO,
            "GAM03": SENZA_MEDAGLIE,
            "DEL01": {**SENZA_MEDAGLIE, "team_wood": 1},
            "DEL02": {**SENZA_MEDAGLIE, "team_wood": 1},
            "DEL03": SENZA_MEDAGLIE,
        }
        voci = {chi: scheda["tournaments_played"] for chi, scheda in schede.items()}
        assert {len(sue) for sue in voci.values()} == {1}
        di_beta = {"tournament_name": "Campionato", "tournament_id": "CAMPIONATO", "team": "Beta", "team_rank": 2, "total_teams": 4, "date_started": "2026-12-01", "date_completed": "2026-12-31"}
        for chi, medaglia in (("BET01", {"team_medal": "team_silver"}), ("BET03", {})):
            elo = {"elo_field": "current_elo", "elo_before": messo.schede[chi]["current_elo"], "elo_after": schede[chi]["current_elo"]}
            assert voci[chi] == [{**di_beta, **medaglia, **elo}]
        assert voci["ALF01"][0]["created_by_finalization"] is True
        # Elo e partite sono quelli di sempre: la riserva non si muove.
        assert (schede["ALF02"]["games_played"], schede["ALF03"]["games_played"]) == (43, 40)
        assert schede["ALF02"]["current_elo"] > messo.schede["ALF02"]["current_elo"]
        assert schede["ALF03"]["current_elo"] == messo.schede["ALF03"]["current_elo"]

    @pytest.mark.parametrize(
        ("dopo_il_turno", "posizioni"),
        [
            # Due incontri su tre: resta in classifica, e il suo posto conta.
            (2, {"S1": "RIT", "S2": 3, "S3": 1, "S4": 4}),
            # Uno su tre: fuori classifica, e gli incontri con lei non valgono.
            (1, {"S1": "RIT", "S2": 1, "S3": 1, "S4": 3}),
        ],
    )
    def test_una_squadra_ritirata(self, banco, dopo_il_turno, posizioni):
        riuscita, torneo, _avvisi = _finalizza(banco(ritiro=dopo_il_turno).percorso)
        assert riuscita is True and _posizioni(torneo) == posizioni
        schede = _database()
        nomi = {1: "gold", 2: "silver", 3: "bronze", 4: "wood"}
        for chi, posizione in posizioni.items():
            for giocatore in next(s for s in torneo["teams"] if s["id"] == chi)["players"]:
                voce = schede[giocatore]["tournaments_played"][-1]
                assert (voce["team_rank"], voce["total_teams"]) == (posizione, 4)
                ha_la_medaglia = posizione != "RIT" and not giocatore.endswith("3")
                assert voce.get("team_medal") == (f"team_{nomi[posizione]}" if ha_la_medaglia else None)

    @pytest.mark.parametrize("ritiro", [None, 1, 2])
    def test_la_performance_per_scacchiera_si_rilegge(self, banco, monkeypatch, ritiro):
        """Anche con una squadra fuori classifica, quella ritirata dopo il
        primo turno: la performance senza le sue partite non e' quella di
        tutte, e a torneo concluso non si calcola piu' (issue 114)."""
        import stats
        from report_squadre import righe_per_scacchiera

        messo = banco(ritiro=ritiro)
        in_corso = _leggi(messo.percorso)
        prima = righe_per_scacchiera(in_corso)
        riuscita, _torneo, _avvisi = _finalizza(messo.percorso)
        assert riuscita is True
        archiviato = _leggi(_archiviati()[0])
        diverse = {g["id"] for g in archiviato["players"] if g["final_board_performance"] not in (None, g["performance_rating"])}
        # Alfa ha giocato soltanto con Delta: sono Delta 1 e 2 a cambiare.
        assert diverse == ({"DEL01", "DEL02"} if ritiro == 1 else set())
        # Le riserve non hanno giocato, e quelli di Alfa, fuori classifica,
        # non hanno partite che contano.
        senza = {g["id"] for g in archiviato["players"] if g["final_board_performance"] is None}
        assert senza == {f"{s}03" for s in ("ALF", "BET", "GAM", "DEL")} | ({"ALF01", "ALF02"} if ritiro == 1 else set())

        def altre_regole(*_argomenti):
            raise AssertionError("la performance di un torneo concluso si rilegge")

        monkeypatch.setattr(stats, "calculate_performance_rating", altre_regole)
        assert righe_per_scacchiera(archiviato) == prima

    def test_un_concluso_senza_la_performance_salvata(self, banco):
        """I tornei finalizzati fino alla 12.1.1: si calcola, come allora.
        Quella che c'e' si rilegge."""
        from report_squadre import righe_per_scacchiera

        assert _finalizza(banco(ritiro=1).percorso)[0] is True
        archiviato = _leggi(_archiviati()[0])
        giuste = righe_per_scacchiera(archiviato)
        for giocatore in archiviato["players"]:
            del giocatore["final_board_performance"]
        assert righe_per_scacchiera(archiviato) == giuste
        next(g for g in archiviato["players"] if g["id"] == "DEL01")["final_board_performance"] = 1234
        cambiate = [riga for riga, giusta in zip(righe_per_scacchiera(archiviato), giuste, strict=True) if riga != giusta]
        assert len(cambiate) == 1 and cambiate[0].split()[1] == "Delta1" and " 1234 " in cambiate[0]

    def test_in_corso_la_performance_salvata_non_conta(self, banco):
        """Resta nei giocatori se la finalizzazione si ferma dopo averla
        scritta, e poi un risultato puo' cambiare."""
        from report_squadre import righe_per_scacchiera

        torneo = _leggi(banco(ritiro=1).percorso)
        giuste = righe_per_scacchiera(torneo)
        for giocatore in torneo["players"]:
            giocatore["final_board_performance"] = 1234
        assert righe_per_scacchiera(torneo) == giuste and not any("1234" in riga for riga in giuste)

    def test_chi_ha_soltanto_vinto_a_forfait_non_ha_la_medaglia(self):
        from finalizzazione_squadre import ha_giocato, piazzamento_nello_storico

        torneo = {"teams": [{"id": "S1", "name": "Alfa", "players": ["A", "B"], "final_rank": 1}]}
        for risultati, medaglia in ((["1-F", "F-1", "0-0F"], None), (["1-F", "0-1"], "team_gold"), ([], None)):
            giocatore = {"id": "A", "results_history": [{"result": r} for r in risultati]}
            assert ha_giocato(giocatore) is (medaglia is not None)
            assert piazzamento_nello_storico(torneo, giocatore).get("team_medal") == medaglia


class TestSeQualcosaNonRiesce:
    @pytest.mark.parametrize("quale", ["classifica_delle_squadre", "performance_per_scacchiera"])
    def test_un_errore_nella_classifica_ferma_tutto(self, banco, monkeypatch, capsys, quale):
        """Un torneo individuale va avanti lo stesso; qui il database
        riceverebbe un piazzamento che non c'e'."""
        import config
        import finalizzazione_squadre

        messo = banco()
        prima = [_byte(p) for p in (messo.percorso, config.PLAYER_DB_FILE, config.PLAYER_DB_TXT_FILE)]

        def guasta(torneo):
            raise KeyError("S9")

        with monkeypatch.context() as guasto:
            guasto.setattr(finalizzazione_squadre, quale, guasta)
            riuscita, torneo, avvisi = _finalizza(messo.percorso)
        assert riuscita is False and torneo["concluded"] is False
        assert len(avvisi) == 1
        assert avvisi[0].startswith("La classifica finale delle squadre non si è potuta calcolare: 'S9'.")
        assert [_byte(p) for p in (messo.percorso, config.PLAYER_DB_FILE, config.PLAYER_DB_TXT_FILE)] == prima
        assert _archiviati() == [] and not any("final_rank" in s for s in torneo["teams"])
        assert not any("final_board_performance" in g for g in torneo["players"])
        # Passato il guasto, si finalizza.
        assert _finalizza(messo.percorso)[0] is True

    def test_il_database_che_non_si_salva(self, banco, monkeypatch):
        """Le schede in memoria tornano quelle di prima, medaglie comprese."""
        import ui
        from db_players import load_players_db
        from tournament import load_tournament

        messo = banco()
        monkeypatch.setattr(ui, "save_players_db", lambda giocatori: False)
        torneo, in_memoria = load_tournament(messo.percorso), load_players_db()
        assert ui.finalize_tournament(torneo, in_memoria, messo.percorso, []) is False
        assert in_memoria == messo.schede and torneo["concluded"] is False
        assert _leggi(messo.percorso)["concluded"] is False and _archiviati() == []


class TestRiapertura:
    @pytest.mark.parametrize("ritiro", [None, 2])
    @pytest.mark.parametrize("cadenza", ["standard", "rapid"])
    def test_ogni_scheda_torna_com_era(self, banco, cestino_finto, cadenza, ritiro):
        """Anche BET01, che un argento di squadra lo aveva gia', chi il
        database non aveva, e le riserve."""
        messo = banco(cadenza=cadenza, ritiro=ritiro)
        copia = _leggi(messo.percorso)
        assert _finalizza(messo.percorso)[0] is True
        finalizzate = _database()
        assert finalizzate != messo.schede
        _riapri(cestino_finto)
        assert _database() == messo.schede
        assert _leggi(messo.percorso) == copia
        assert _archiviati() == []
        # Finalizzando di nuovo si torna dov'era.
        assert _finalizza(messo.percorso)[0] is True
        assert _database() == finalizzate

    def test_la_conferma_nomina_la_medaglia_di_squadra(self, banco, cestino_finto):
        messo = banco()
        assert _finalizza(messo.percorso)[0] is True
        piano = _riapri(cestino_finto)
        coda = {riga.split(":")[0].strip(): riga.rsplit(", ", 1)[-1] for riga in piano.righe if riga.startswith("  ") and "partite" in riga}
        assert coda["Alfa2 Nome2"] == "un oro di squadra in meno"
        assert coda["Beta1 Nome1"] == "un argento di squadra in meno"
        assert coda["Delta1 Nome1"] == "un legno di squadra in meno"
        assert coda["Alfa3 Nome3"] == "partite 40 a 40"
        assert "  Alfa1 Nome1: non era nel database, e la finalizzazione lo aveva creato: la sua scheda ne esce." in piano.righe

    def test_un_torneo_dopo_ferma_chi_ha_giocato_e_non_la_riserva(self, banco):
        """La riserva non ha ricevuto niente dal torneo da riaprire: se ne
        toglie la voce, e quello che ha avuto dopo resta."""
        from copie_di_sicurezza import percorsi_del_programma, prepara_ripristino

        def dopo(*chi):
            schede = copy.deepcopy(finalizzate)
            for pid in chi:
                schede[pid]["current_elo"] += 12
                schede[pid]["games_played"] += 5
                schede[pid]["tournaments_played"].append({"tournament_name": "Coppa", "tournament_id": "COPPA", "rank": 1, "total_players": 8, "date_started": "2027-01-10", "date_completed": "2027-01-12"})
            _scrivi(percorsi_del_programma().database, {"schema_version": 2, "players": list(schede.values())})
            return schede, prepara_ripristino(_copia_di_prima(), percorsi_del_programma())

        messo = banco()
        assert _finalizza(messo.percorso)[0] is True
        finalizzate = _database()

        schede, piano = dopo("ALF03")
        assert piano.rifiuto is None
        riaperte = {g["id"]: g for g in piano.database_nuovo["players"]}
        assert riaperte["ALF03"] == {**schede["ALF03"], "tournaments_played": schede["ALF03"]["tournaments_played"][1:]}

        _schede, piano = dopo("ALF03", "ALF02")
        assert "Giocatori in comune: Alfa2 Nome2." in piano.rifiuto

    def test_in_un_torneo_individuale_la_regola_resta(self, banco):
        """Lo stesso giocatore senza variazione e senza partite, con la voce
        di un torneo individuale, ferma la riapertura come sempre."""
        from copie_di_sicurezza import storno_finalizzazione

        messo = banco()
        assert _finalizza(messo.percorso)[0] is True
        riserva = _database()["ALF03"]
        voce = riserva["tournaments_played"][0]
        riserva["tournaments_played"].append({"tournament_name": "Coppa", "date_started": "2027-01-10"})
        archiviato = _leggi(_archiviati()[0])
        assert storno_finalizzazione({"ALF03": riserva}, archiviato)["conflitti"] == []
        # Chi ha giocato e ha la variazione a zero ha comunque delle partite
        # da togliere.
        con_una_partita = copy.deepcopy(archiviato)
        next(g for g in con_una_partita["players"] if g["id"] == "ALF03")["games_this_tournament"] = 1
        assert [c[0] for c in storno_finalizzazione({"ALF03": riserva}, con_una_partita)["conflitti"]] == ["ALF03"]
        for chiave in ("team", "team_rank", "total_teams"):
            voce.pop(chiave)
        voce.update(rank=9, total_players=12)
        assert [c[0] for c in storno_finalizzazione({"ALF03": riserva}, archiviato)["conflitti"]] == ["ALF03"]


def test_un_torneo_individuale_non_riceve_chiavi_nuove(tmp_path, monkeypatch):
    banco = test_finalizzazione.prepara_il_banco(tmp_path, monkeypatch)
    assert test_finalizzazione._finalizza(banco) is True
    schede = _database()
    assert [schede[chi]["medals"] for chi in ("G1", "G2")] == [{**SENZA_MEDAGLIE, "gold": 1}, {**SENZA_MEDAGLIE, "wood": 1}]
    for scheda in schede.values():
        assert list(scheda["medals"]) == list(SENZA_MEDAGLIE)
        assert list(scheda["tournaments_played"][0])[:5] == ["tournament_name", "tournament_id", "rank", "total_players", "date_started"]
    assert "team" not in _byte(banco.db).decode("utf-8")
    assert not [riga for riga in _righe_del_txt() if "squadr" in riga]


VOCE = {"tournament_name": "Campionato", "tournament_id": "CAMPIONATO", "team": "Alfa", "team_rank": 1, "total_teams": 4, "team_medal": "team_gold", "date_started": "2026-12-01", "date_completed": "2026-12-05"}
INDIVIDUALE = {"tournament_name": "Coppa", "tournament_id": "COPPA", "rank": 3, "total_players": 12, "date_started": "2026-11-01", "date_completed": "2026-11-05"}


class TestDatabase:
    def test_il_file_txt(self, banco):
        messo = banco()
        assert _finalizza(messo.percorso)[0] is True
        righe = _righe_del_txt()

        def scheda(chi):
            inizio = next(i for i, riga in enumerate(righe) if riga.startswith(f"ID: {chi},"))
            fine = next((i for i, riga in enumerate(righe[inizio + 1 :], inizio + 1) if riga.startswith("ID: ")), len(righe))
            return righe[inizio:fine][-3:]

        torneo = "in Campionato - Martedì 1 dicembre 2026 - Giovedì 31 dicembre 2026"
        assert scheda("BET01") == [
            "\tMedagliere di squadra: Oro: 0, Argento: 2, Bronzo: 0, Legno: 0",
            "\tMedagliere: Oro: 2, Argento: 0, Bronzo: 0, Legno: 0 in (1) tornei:",
            f"\t2° su 4 squadre con Beta {torneo}",
        ]
        assert scheda("ALF03")[0].startswith("\tData Nascita: ")
        assert scheda("ALF03")[-1] == f"\t1° su 4 squadre con Alfa {torneo}"

    def test_players_db(self, monkeypatch, players_db, capsys):  # noqa: F811
        """Il programma a parte, nella modifica dello storico e nella
        scheda."""
        test_schede_del_database.TestPlayersDb._domande(monkeypatch, players_db)
        scheda = {**copy.deepcopy(ROSSI), "current_elo": 1500, "elo_club": 0, "fide_id_num_str": "0", "federation": "ITA", "tournaments_played": [VOCE, INDIVIDUALE]}
        players_db.edit_player_data("ROSMA001", {"ROSMA001": scheda})
        nella_modifica, nella_scheda = capsys.readouterr().out.split("Gestione completata.")
        for stampato in (nella_modifica, nella_scheda):
            righe = stampato.splitlines()
            assert "  1. 1° su 4 squadre con Alfa in 'Campionato'" in righe
            assert "  2. 3° su 12 in 'Coppa'" in righe

    def test_la_scheda_nella_gestione_database(self, gestione):  # noqa: F811
        """Il ramo delle medaglie di squadra c'e' soltanto con una medaglia."""
        ritirata = {**VOCE, "team": "Beta", "team_rank": "RIT"}
        dlg = gestione({**ROSSI, "tournaments_played": [VOCE, ritirata, INDIVIDUALE], "medals": {**SENZA_MEDAGLIE, "gold": 2, "team_bronze": 1}})
        voci = list(_voci_dell_albero(dlg))
        assert voci[-6:] == ["Legni (Medaglia di legno): 0", "Medagliere di squadra", "Ori di squadra: 0", "Argenti di squadra: 0", "Bronzi di squadra: 1", "Legni di squadra: 0"]
        for voce in ("Campionato: Alfa, Pos. 1/4 squadre (2026-12-05)", "Campionato: Beta, Pos. RIT/4 squadre (2026-12-05)", "Coppa: Pos. 3/12 (2026-11-05)"):
            assert voce in voci
        for medaglie in (SENZA_MEDAGLIE, {**SENZA_MEDAGLIE, "team_gold": 0}, {}):
            assert "Medagliere di squadra" not in _voci_dell_albero(gestione({**ROSSI, "medals": medaglie}))

    def test_scrivere_zero_toglie_la_chiave(self, gestione):  # noqa: F811
        dlg = gestione({**ROSSI, "medals": {**SENZA_MEDAGLIE, "team_gold": 2}})
        for scritto, chiave in (("3", {"team_gold": 3}), ("0", {}), ("1", {"team_gold": 1})):
            gestione.stato["scritto"] = scritto
            assert _invio_sulla_voce(dlg, "Ori di squadra: ")[1] == f"Ori di squadra: {scritto}"
            assert _database()["ROSMA001"]["medals"] == {**SENZA_MEDAGLIE, **chiave}
        assert gestione.stato["proposti"] == ["2", "3", "0"] and gestione.stato["messaggi"] == []

    @pytest.mark.parametrize(
        ("voce", "dopo"),
        [
            ("Campionato: Alfa, ", {"gold": 1, "silver": 0, "bronze": 1, "wood": 0, "team_gold": 1}),
            ("Coppa: ", {"gold": 1, "silver": 0, "bronze": 0, "wood": 0, "team_gold": 2}),
        ],
    )
    def test_canc_sulla_voce_dello_storico(self, gestione, monkeypatch, voce, dopo):  # noqa: F811
        """Se ne va la medaglia della voce, di squadra o individuale, e l'altra
        resta."""
        import wx

        from gui.dialogs import players_db_dialog as modulo

        class RispondeSi:
            def __init__(self, *a, **k):
                pass

            def ShowModal(self):
                return wx.ID_YES

            def Destroy(self):
                pass

        monkeypatch.setattr(modulo, "AccessibleMsgDialog", RispondeSi)
        dlg = gestione({**ROSSI, "tournaments_played": [VOCE, INDIVIDUALE], "medals": {"gold": 1, "silver": 0, "bronze": 1, "wood": 0, "team_gold": 2}})
        dlg.tree_ctrl.SelectItem(next(v for testo, v in _voci_dell_albero(dlg).items() if testo.startswith(voce)))
        dlg.on_tree_key_down(types.SimpleNamespace(GetKeyCode=lambda: wx.WXK_DELETE, Skip=lambda: None))
        scheda = _database()["ROSMA001"]
        assert scheda["medals"] == dopo and len(scheda["tournaments_played"]) == 1
        assert not [testo for testo in _voci_dell_albero(dlg) if testo.startswith(voce)]

    @pytest.mark.parametrize(("medaglie", "dopo"), [({"team_gold": 1}, {}), ({"team_gold": 0}, {}), ({"team_silver": 1}, {"team_silver": 1}), ({"team_gold": 3}, {"team_gold": 2})])
    def test_il_contatore_a_zero_se_ne_va(self, medaglie, dopo):
        from db_players import togli_torneo_dallo_storico

        scheda = {"medals": dict(medaglie), "tournaments_played": [dict(VOCE)]}
        assert togli_torneo_dallo_storico(scheda, 0) == VOCE
        assert scheda == {"medals": dopo, "tournaments_played": []}
