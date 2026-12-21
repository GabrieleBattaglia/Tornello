"""Lo storico dei tornei di un giocatore con una data che manca, dalla
correzione della issue 87.

Players_DB.py, il programma a parte del database dei giocatori, che non e'
nel pacchetto, scrive null le date di un torneo aggiunto allo storico con
INVIO alla domanda della data. Fino alla 10.19.73 la modifica dello storico
lo ordinava con strptime sulla data di fine, che riceveva None: il programma
si fermava con TypeError subito dopo Torneo aggiunto allo storico., e usciva
senza il salvataggio finale. La sua scheda, che prende l'errore, mostrava
tutto lo storico nell'ordine in cui era, e il file Tornello - Players_DB.txt,
che Tornello riscrive a ogni salvataggio del database, si fermava a quel
giocatore, con un errore. Adesso tutti e tre ordinano lo storico con
storico_dal_piu_recente di db_players: dal torneo finito piu' di recente, e
un torneo con la data di fine null, vuota o che manca va in fondo, come uno
senza data. Una data in un altro formato lascia lo storico nell'ordine in
cui e', come prima; un numero, che fermava anche lui la modifica dello
storico e il file TXT, adesso lo lascia allo stesso modo. La finestra
Gestione Database Giocatori Locale di Tornello, che con la data null
scriveva (None), scrive N/D.
Il polipo di GBUtils e' finto, come in test_prompt_della_console, e le
risposte alle domande sono a copione; il salvataggio della modifica e'
finto, quello del file TXT scrive nella cartella temporanea della prova.
La finestra e' quella vera, sul desktop nascosto, come in
test_elo_nel_database."""

import copy
import re
import sys

import pytest
import test_prompt_della_console as prompt_della_console
from test_elo_nel_database import _scrivi_il_database

players_db = prompt_della_console.players_db


def _storico(senza_fine):
    """Lo storico di Mario Rossi: il primo torneo ha la data di fine
    senza_fine, il terzo non ha nessuna data, nemmeno la chiave, come le
    voci scritte a mano."""
    return [
        {"tournament_name": "Torneo Senza Fine", "tournament_id": "senza_fine", "rank": 2, "total_players": 10, "date_started": "2026-03-01", "date_completed": senza_fine},
        {"tournament_name": "Torneo di Primavera", "tournament_id": "primavera", "rank": 1, "total_players": 8, "date_started": "2025-04-01", "date_completed": "2025-04-03"},
        {"tournament_name": "Torneo Senza Date", "tournament_id": "senza_date", "rank": 3, "total_players": 6},
        {"tournament_name": "Torneo d'Autunno", "tournament_id": "autunno", "rank": 4, "total_players": 12, "date_started": "2026-10-01", "date_completed": "2026-10-31"},
    ]


# Le righe di ogni torneo, come le mostrano la scheda e la modifica dello
# storico, con il numero d'ordine a parte.
AUTUNNO = ("4° su 12 in 'Torneo d'Autunno'", "     Date: Giovedì 1 ottobre 2026 - Sabato 31 ottobre 2026 (ID Torneo: autunno)")
PRIMAVERA = ("1° su 8 in 'Torneo di Primavera'", "     Date: Martedì 1 aprile 2025 - Giovedì 3 aprile 2025 (ID Torneo: primavera)")
SENZA_FINE = ("2° su 10 in 'Torneo Senza Fine'", "     Date: Domenica 1 marzo 2026 - N/D (ID Torneo: senza_fine)")
SENZA_DATE = ("3° su 6 in 'Torneo Senza Date'", "     Date: N/D - N/D (ID Torneo: senza_date)")
# Senza una data di fine, null o vuota, non si fermano e non si scambiano.
DATE_DI_FINE_CHE_MANCANO = pytest.mark.parametrize("senza_fine", [None, ""], ids=["null", "vuota"])


def _righe(*tornei):
    """Le righe dei tornei, numerati dall'uno nell'ordine dato."""
    righe = []
    for numero, (torneo, date) in enumerate(tornei, 1):
        righe += [f"  {numero}. {torneo}", date]
    return righe


def _rossi(storico):
    return {
        "id": "ROSMA001",
        "first_name": "Mario",
        "last_name": "Rossi",
        "current_elo": 1500,
        "elo_club": 0,
        "fide_title": "",
        "sex": "m",
        "federation": "ITA",
        "fide_id_num_str": "0",
        "birth_date": None,
        "experienced": False,
        "tournaments_played": storico,
    }


def _storici_mostrati(stampato):
    """Gli storici che il programma ha mostrato, nell'ordine: per ciascuno
    da dove viene, la scheda o la modifica dello storico, e le righe dei
    suoi tornei."""
    storici = []
    for riga in stampato:
        if riga.startswith("Storico Tornei Giocati"):
            storici.append(("scheda", []))
        elif riga == "Storico Tornei Attuale:":
            storici.append(("modifica", []))
        elif storici and (re.match(r"  \d+\. ", riga) or riga.startswith("     Date: ")):
            storici[-1][1].append(riga)
    return storici


def _a_copione(monkeypatch, modulo, operazioni, scritte, altre=None):
    """Le risposte alle domande: operazioni alla domanda dello storico,
    scritte per le domande che le hanno, le liste di altre per le domande
    che cominciano con la loro chiave, INVIO alle altre. Gli Elo e le
    medaglie tengono il loro valore."""
    altre = altre or {}
    monkeypatch.setattr(modulo, "dgt", lambda *argomenti, **opzioni: opzioni.get("default"))

    def risposta(domanda=""):
        for inizio, risposte in altre.items():
            if domanda.startswith(inizio):
                return risposte.pop(0)
        if "(F)ine gestione storico" in domanda:
            return operazioni.pop(0)
        return scritte.get(domanda, "")

    monkeypatch.setattr("builtins.input", risposta)


class TestLaModificaDelloStorico:
    def test_un_torneo_aggiunto_con_invio_alle_date(self, monkeypatch, capsys, players_db):
        """Il caso della issue: si cerca rossi, M per modificarlo, INVIO a
        tutti i dati; nello storico A, Torneo del Circolo, INVIO
        all'identificativo e alla posizione, 12 partecipanti, INVIO alle due
        date, e poi F; S per scegliere un altro giocatore e S per salvare e
        uscire. Il torneo entra nello storico con le due date null e si
        mostra con N/D, la modifica si salva, e c'e' il salvataggio finale.
        Fino alla 10.19.73 il programma si fermava con TypeError, strptime()
        argument 1 must be str, not None, quando lo storico si mostrava di
        nuovo, e non salvava niente."""
        rossi = _rossi([])
        database = {"ROSMA001": rossi}
        salvati = []
        monkeypatch.setattr(players_db, "save_players_db", lambda db: salvati.append(copy.deepcopy(db)) or True)
        operazioni = ["a", "f"]
        altre = {"Cerca": ["rossi", "s"], "\nAzione:": ["m", "s"]}
        scritte = {"  Nome torneo: : ": "Torneo del Circolo", "  Numero totale partecipanti: : ": "12"}
        _a_copione(monkeypatch, players_db, operazioni, scritte, altre)

        players_db.main_interactive_db_tool_loop(database)
        stampato = capsys.readouterr().out.splitlines()

        assert operazioni == [] and altre == {"Cerca": [], "\nAzione:": []}
        torneo = rossi["tournaments_played"][0]
        assert torneo["tournament_id"].startswith("Torneo_del_Circolo_")
        aggiunto = {"tournament_name": "Torneo del Circolo", "tournament_id": torneo["tournament_id"], "rank": "", "total_players": 12, "date_started": None, "date_completed": None}
        assert rossi["tournaments_played"] == [aggiunto]
        mostrato = _righe(("? su 12 in 'Torneo del Circolo'", f"     Date: N/D - N/D (ID Torneo: {torneo['tournament_id']})"))
        assert _storici_mostrati(stampato) == [
            ("scheda", []),
            ("scheda", []),
            ("modifica", []),
            ("modifica", mostrato),
            ("scheda", mostrato),
            ("scheda", mostrato),
        ]
        assert "  Torneo aggiunto allo storico." in stampato
        # Due salvataggi, quello della modifica e quello finale, tutti e due
        # con il torneo nuovo.
        assert [s["ROSMA001"]["tournaments_played"] for s in salvati] == [[aggiunto], [aggiunto]]
        assert stampato[-2:] == ["Salvataggio finale del database prima di uscire...", "Uscita dal gestore database giocatori."]

    @DATE_DI_FINE_CHE_MANCANO
    def test_l_ordine_e_la_cancellazione(self, monkeypatch, capsys, players_db, senza_fine):
        """La modifica di Mario Rossi, INVIO a tutti i dati; nello storico C,
        3 al numero del torneo da cancellare, e poi F. La scheda e la
        modifica dello storico mostrano i tornei dal finito piu' di recente,
        con in fondo quello senza la data di fine e quello senza date, nel
        loro ordine; il 3 cancella quello mostrato col 3, il Torneo Senza
        Fine. Fino alla 10.19.73, con la data di fine null, la modifica dello
        storico fermava il programma con TypeError, e la scheda mostrava lo
        storico nell'ordine in cui era; con la data vuota lo mostravano cosi'
        tutte e due, e il 3 cancellava il Torneo Senza Date."""
        rossi = _rossi(_storico(senza_fine))
        database = {"ROSMA001": rossi}
        operazioni = ["c", "f"]
        _a_copione(monkeypatch, players_db, operazioni, {"  Numero torneo da cancellare: : ": "3"})

        assert players_db.edit_player_data("ROSMA001", database) == (True, "ROSMA001")
        stampato = capsys.readouterr().out.splitlines()

        assert operazioni == []
        prima = _righe(AUTUNNO, PRIMAVERA, SENZA_FINE, SENZA_DATE)
        dopo = _righe(AUTUNNO, PRIMAVERA, SENZA_DATE)
        assert _storici_mostrati(stampato) == [("scheda", prima), ("modifica", prima), ("modifica", dopo), ("scheda", dopo)]
        assert "  Torneo rimosso." in stampato
        # Lo storico resta nel suo ordine, senza il torneo cancellato.
        assert [t["tournament_name"] for t in rossi["tournaments_played"]] == ["Torneo di Primavera", "Torneo Senza Date", "Torneo d'Autunno"]

    def test_una_data_di_fine_scritta_come_numero(self, monkeypatch, capsys, players_db):
        """Il Torneo Senza Fine ha la data di fine scritta come un numero,
        20261031, come in un database scritto a mano. La modifica di Mario
        Rossi, INVIO a tutti i dati; nello storico C, 3 al numero del torneo
        da cancellare, e poi F. La scheda e la modifica dello storico mostrano
        i tornei nell'ordine in cui sono, con il numero al posto della data, e
        il 3 cancella il terzo, il Torneo Senza Date. Fino alla 10.19.73 la
        modifica dello storico fermava il programma con TypeError, strptime()
        argument 1 must be str, not int, senza il salvataggio finale."""
        rossi = _rossi(_storico(20261031))
        database = {"ROSMA001": rossi}
        operazioni = ["c", "f"]
        _a_copione(monkeypatch, players_db, operazioni, {"  Numero torneo da cancellare: : ": "3"})

        assert players_db.edit_player_data("ROSMA001", database) == (True, "ROSMA001")
        stampato = capsys.readouterr().out.splitlines()

        assert operazioni == []
        col_numero = (SENZA_FINE[0], "     Date: Domenica 1 marzo 2026 - 20261031 (ID Torneo: senza_fine)")
        prima = _righe(col_numero, PRIMAVERA, SENZA_DATE, AUTUNNO)
        dopo = _righe(col_numero, PRIMAVERA, AUTUNNO)
        assert _storici_mostrati(stampato) == [("scheda", prima), ("modifica", prima), ("modifica", dopo), ("scheda", dopo)]
        assert "  Torneo rimosso." in stampato
        assert [t["tournament_name"] for t in rossi["tournaments_played"]] == ["Torneo Senza Fine", "Torneo di Primavera", "Torneo d'Autunno"]
        assert rossi["tournaments_played"][0]["date_completed"] == 20261031


class TestLaScheda:
    @DATE_DI_FINE_CHE_MANCANO
    def test_i_tornei_senza_la_data_di_fine_vanno_in_fondo(self, capsys, players_db, senza_fine):
        """La scheda di Mario Rossi mostra i quattro tornei dal finito piu'
        di recente, e in fondo, nel loro ordine, quello senza la data di fine
        e quello senza date. Fino alla 10.19.73 li mostrava nell'ordine in
        cui erano nello storico."""
        rossi = _rossi(_storico(senza_fine))

        players_db.display_player_details(rossi)
        stampato = capsys.readouterr().out.splitlines()

        assert "Storico Tornei Giocati        : 4 registrati" in stampato
        assert _storici_mostrati(stampato) == [("scheda", _righe(AUTUNNO, PRIMAVERA, SENZA_FINE, SENZA_DATE))]
        assert rossi["tournaments_played"] == _storico(senza_fine)


class TestStoricoDalPiuRecente:
    @pytest.mark.parametrize("sbagliata", ["31/10/2026", 20261031], ids=["in un altro formato", "un numero"])
    def test_una_data_che_non_si_legge_lascia_l_ordine(self, sbagliata):
        """Una data di fine in un altro formato, o un numero, come in un
        database scritto a mano: lo storico resta nell'ordine in cui e', come
        faceva la scheda. E' una prova di non regressione: con 31/10/2026 i
        tre ordinamenti di prima davano gia' questo, e sulla base cade solo
        perche' la funzione non c'era. Il numero, che fermava la modifica
        dello storico e il file TXT, si prova dove fermava il programma, in
        TestLaModificaDelloStorico e in TestIlFileDelDatabase."""
        from db_players import storico_dal_piu_recente

        storico = [
            {"tournament_name": "Primo", "date_completed": "2025-04-03"},
            {"tournament_name": "Secondo", "date_completed": sbagliata},
            {"tournament_name": "Terzo", "date_completed": "2026-10-31"},
        ]

        assert [t["tournament_name"] for t in storico_dal_piu_recente(storico)] == ["Primo", "Secondo", "Terzo"]


class TestIlFileDelDatabase:
    @pytest.mark.parametrize(
        ("senza_fine", "attese"),
        [
            (None, [
                "\t4° su 12 in Torneo d'Autunno - Giovedì 1 ottobre 2026 - Sabato 31 ottobre 2026",
                "\t1° su 8 in Torneo di Primavera - Martedì 1 aprile 2025 - Giovedì 3 aprile 2025",
                "\t2° su 10 in Torneo Senza Fine - Domenica 1 marzo 2026 - N/D",
                "\t3° su 6 in Torneo Senza Date - N/D - N/D",
            ]),
            (20261031, [
                "\t2° su 10 in Torneo Senza Fine - Domenica 1 marzo 2026 - 20261031",
                "\t1° su 8 in Torneo di Primavera - Martedì 1 aprile 2025 - Giovedì 3 aprile 2025",
                "\t3° su 6 in Torneo Senza Date - N/D - N/D",
                "\t4° su 12 in Torneo d'Autunno - Giovedì 1 ottobre 2026 - Sabato 31 ottobre 2026",
            ]),
        ],
        ids=["null", "un numero"],
    )
    def test_il_file_txt_arriva_fino_in_fondo(self, capsys, senza_fine, attese):
        """Il salvataggio del database, con Mario Rossi che ha il torneo con
        la data di fine null: nel file Tornello - Players_DB.txt ci sono
        tutti e tre i giocatori, e lo storico di Rossi va dal torneo finito
        piu' di recente, con in fondo quello senza la data di fine e quello
        senza date; nessun errore. Con la data di fine scritta come un
        numero, come in un database scritto a mano, lo storico resta
        nell'ordine in cui e'. Fino alla 10.19.73 il file si fermava allo
        storico di Rossi, senza Luca Verdi, e il salvataggio diceva Errore
        imprevisto durante il salvataggio del TXT del DB: strptime() argument
        1 must be str, not None, o not int. Il database tiene la data com'e'."""
        import json

        import config
        from db_players import load_players_db, save_players_db

        _scrivi_il_database((
            {"id": "BIAAN001", "first_name": "Anna", "last_name": "Bianchi", "current_elo": 1600},
            _rossi(_storico(senza_fine)),
            {"id": "VERLU001", "first_name": "Luca", "last_name": "Verdi", "current_elo": 1450},
        ))

        assert save_players_db(load_players_db())
        assert "Errore" not in capsys.readouterr().out

        with open(config.PLAYER_DB_TXT_FILE, encoding="utf-8-sig") as f:
            righe = f.read().splitlines()
        assert [r for r in righe if r.startswith("ID: ")] == ["ID: BIAAN001, Anna Bianchi", "ID: ROSMA001, Mario Rossi", "ID: VERLU001, Luca Verdi"]
        assert [r for r in righe if re.match(r"\t\S+ su ", r)] == attese
        assert righe[-1] == "\tNessuno"
        with open(config.PLAYER_DB_FILE, encoding="utf-8") as f:
            salvato = {s["id"]: s for s in json.load(f)["players"]}
        assert salvato["ROSMA001"]["tournaments_played"][0]["date_completed"] == senza_fine


class TestLaFinestraGestioneDatabase:
    @pytest.mark.finestre_vere
    @pytest.mark.skipif(sys.platform != "win32", reason="il desktop nascosto esiste solo in Windows")
    @DATE_DI_FINE_CHE_MANCANO
    def test_lo_storico_nell_albero(self, app_grafica, monkeypatch, senza_fine):
        """Ctrl+D apre la finestra vera Gestione Database Giocatori Locale,
        sul desktop nascosto, con la scheda di Mario Rossi: nel ramo Storico
        Tornei dell'albero il torneo con la data di fine null, o vuota, dice
        N/D fra le parentesi, come quello senza date, nell'ordine in cui sono
        nello storico. Fino alla 10.19.73 scriveva (None), in inglese, o ()
        con la data vuota. Il database resta com'era."""
        from test_elo_nel_database import _nella_gestione

        import config

        prima = _scrivi_il_database((_rossi(_storico(senza_fine)),))
        visto = {}

        def durante(dlg):
            albero = dlg.tree_ctrl
            voci = {}

            def visita(voce):
                figlio, segno = albero.GetFirstChild(voce)
                while figlio.IsOk():
                    voci.setdefault(albero.GetItemText(figlio), figlio)
                    visita(figlio)
                    figlio, segno = albero.GetNextChild(voce, segno)

            visita(albero.GetRootItem())
            storico = []
            figlio, segno = albero.GetFirstChild(voci["Storico Tornei"])
            while figlio.IsOk():
                storico.append(albero.GetItemText(figlio))
                figlio, segno = albero.GetNextChild(voci["Storico Tornei"], segno)
            visto["storico"] = storico

        _nella_gestione(monkeypatch, durante)

        assert visto["storico"] == [
            "Torneo Senza Fine: Pos. 2/10 (N/D)",
            "Torneo di Primavera: Pos. 1/8 (2025-04-03)",
            "Torneo Senza Date: Pos. 3/6 (N/D)",
            "Torneo d'Autunno: Pos. 4/12 (2026-10-31)",
        ]
        with open(config.PLAYER_DB_FILE, "rb") as f:
            assert f.read() == prima
