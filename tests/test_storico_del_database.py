"""Lo storico dei tornei di un giocatore con una data che manca, dalla
correzione della issue 87.

Lo storico di un database di prima della 13.0.0 puo' avere la data di fine
null. Fino alla 10.19.73 il
file Tornello - Players_DB.txt, che Tornello riscrive a ogni salvataggio del
database, si fermava a quel giocatore, con un errore. Adesso lo storico si
ordina con storico_dal_piu_recente di db_players: dal torneo finito piu' di
recente, e un torneo con la data di fine null, vuota o che manca va in fondo.
Una data in un altro formato, o un numero, lascia lo storico nell'ordine in
cui e'. La finestra Gestione Database Giocatori Locale scrive N/D. Il file TXT
sta nella cartella temporanea della prova, e la finestra e' quella vera, sul
desktop nascosto."""

import re
import sys

import pytest
from test_elo_nel_database import _scrivi_il_database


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


# Senza una data di fine, null o vuota, non si fermano e non si scambiano.
DATE_DI_FINE_CHE_MANCANO = pytest.mark.parametrize("senza_fine", [None, ""], ids=["null", "vuota"])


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


class TestStoricoDalPiuRecente:
    @pytest.mark.parametrize("sbagliata", ["31/10/2026", 20261031], ids=["in un altro formato", "un numero"])
    def test_una_data_che_non_si_legge_lascia_l_ordine(self, sbagliata):
        """Una data di fine in un altro formato, o un numero, come in un
        database scritto a mano: lo storico resta nell'ordine in cui e', come
        faceva la scheda. Il numero, che fermava il file TXT, si prova anche
        in TestIlFileDelDatabase."""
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
