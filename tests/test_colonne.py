"""Le tabelle dei report e i testi che restavano in italiano, in tutte le
lingue (issue 99).

Fino alla 10.21.0 l'intestazione della classifica era piu' larga delle righe,
quelle corte degli spareggi, come BH, spostavano le altre, e nei dettagli del
turno Elo e punti stavano quattro colonne piu' a sinistra dei loro titoli: su
un display braille il dito trovava sotto un titolo il valore di un altro.
"""

import builtins
import os
import re

import pytest
from babel.messages.mofile import read_mo

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(params=("it", "en", "es", "fr", "pt"))
def lingua(request, monkeypatch):
    """La suite nella lingua data, coi cataloghi compilati veri."""
    import utils

    voci = {}
    if request.param != "it":
        with open(os.path.join(RADICE, "locales", request.param, "LC_MESSAGES", "messages.mo"), "rb") as file:
            voci = {voce.id: voce.string for voce in read_mo(file) if voce.id}
    for modulo in (builtins, utils):
        monkeypatch.setattr(modulo, "_", lambda testo: voci.get(testo) or testo)
    return request.param


def _torneo():
    giocatori = [
        {"id": "GAS", "first_name": "Claudio", "last_name": "Gasperoni", "initial_elo": 1844, "fide_title": "FM", "points": 1.0},
        {"id": "VIL", "first_name": "Gennaro", "last_name": "Vilone", "initial_elo": 1499, "points": 0.0, "withdrawn": True},
        {"id": "TOL", "first_name": "Filippa", "last_name": "Tolaro", "initial_elo": 915, "points": 0.5},
    ]
    storie = {
        "GAS": {"round": 1, "opponent_id": "VIL", "color": "white", "result": "1-0", "score": 1.0},
        "VIL": {"round": 1, "opponent_id": "GAS", "color": "black", "result": "1-0", "score": 0.0},
        "TOL": {"round": 1, "opponent_id": "BYE_PLAYER_ID", "color": None, "result": "BYE", "score": 0.5},
    }
    for giocatore in giocatori:
        giocatore["results_history"] = [storie[giocatore["id"]]]
    return {
        "name": "Prova",
        "start_date": "2026-12-01",
        "end_date": "2026-12-20",
        "time_control": {"minutes": 60, "increment": 30},
        "chief_arbiter": "N/D",
        "players": giocatori,
        "total_rounds": 3,
        "current_round": 1,
        "tiebreaks": [
            {"key": "BH", "modifiers": {}},
            {"key": "BH", "modifiers": {"cut1": True}},
            {"key": "ARO", "modifiers": {}},
            {"key": "WIN", "modifiers": {}},
            {"key": "RTNG", "modifiers": {}},
        ],
        "rounds": [
            {
                "round": 1,
                "matches": [
                    {
                        "id": 1,
                        "white_player_id": "GAS",
                        "black_player_id": "VIL",
                        "result": "1-0",
                        "is_scheduled": True,
                        "schedule_info": {"date": "2026-12-02", "time": "21:00"},
                    },
                    {"id": 2, "white_player_id": "TOL", "black_player_id": None, "result": "BYE"},
                ],
            }
        ],
    }


def _fine_dei_valori(riga):
    """La colonna in cui finisce ogni parola della riga, dai punti in poi."""
    return [51 + trovata.end() for trovata in re.finditer(r"\S+", riga[51:])]


def test_la_classifica_ha_le_righe_sotto_i_titoli(lingua):
    from reports import get_standings_text

    righe = get_standings_text(_torneo()).splitlines()
    intestazione, *giocatori = righe[next(i for i, riga in enumerate(righe) if riga.startswith("Pos.")) :][:4]
    assert len(giocatori) == 3
    assert intestazione[12:16].strip()
    assert (intestazione[11], intestazione[15], intestazione[43]) == (" ", " ", " ")
    for riga in giocatori:
        assert riga[16] != " "
        assert intestazione[16] != " "
        assert (riga.index("["), riga.index("]")) == (intestazione.index("["), intestazione.index("]"))
        # Punti, i cinque spareggi e Perf. Elo Var., in fondo, comincia dove
        # comincia il suo titolo, che e' di due parole.
        assert _fine_dei_valori(riga)[:7] == _fine_dei_valori(intestazione)[:7]
    assert giocatori[0][12:14] == "FM"


def test_i_dettagli_del_turno_hanno_le_righe_sotto_i_titoli(lingua):
    import reports

    torneo = _torneo()
    torneo["players_dict"] = {g["id"]: g for g in torneo["players"]}
    turno = torneo["rounds"][0]
    righe = list(reports._righe_dei_dettagli_del_turno(torneo, turno, 1, reports._partite_dei_dettagli(torneo, turno)))
    intestazione, partita, riposo = righe[-3:]

    def segni(riga, quali):
        return [i for i, carattere in enumerate(riga) if carattere in quali]

    assert segni(partita, "|[]()") == segni(intestazione, "|[]()")
    assert segni(riposo, "|") == segni(intestazione, "|")
    assert segni(riposo, "[]()") == segni(intestazione, "[]()")[:4]


def test_il_ritirato_e_l_ordinale(lingua):
    from utils import format_rank_ordinal

    ritirato = {"it": "RIT", "en": "WDN"}.get(lingua, "RET")
    assert format_rank_ordinal("RIT") == ritirato
    assert format_rank_ordinal(1) == {"it": "1°", "en": "#1", "es": "1.º", "fr": "1er", "pt": "1º"}[lingua]
    assert format_rank_ordinal(3) == {"it": "3°", "en": "#3", "es": "3.º", "fr": "3e", "pt": "3º"}[lingua]
    assert format_rank_ordinal(None) == "?"

    from reports import get_standings_text

    assert f"\n{ritirato} " in get_standings_text(_torneo())


def test_il_calendario(lingua):
    from reports import generate_ics_content

    calendario, saltate = generate_ics_content(_torneo())
    assert saltate == []
    attesi = {
        "it": ("Turno 1 - Scacchiera 1: ", "Torneo: Prova\\nTurno: 1\\nScacchiera: 1\\nArbitro: N/D"),
        "en": ("Round 1 - Board 1: ", "Tournament: Prova\\nRound: 1\\nBoard: 1\\nArbiter: N/A"),
        "es": ("Ronda 1 - Tablero 1: ", "Torneo: Prova\\nRonda: 1\\nTablero: 1\\nÁrbitro: N/D"),
        "fr": ("Ronde 1 - Échiquier 1 : ", "Tournoi : Prova\\nRonde : 1\\nÉchiquier : 1\\nArbitre : N/D"),
        "pt": ("Rodada 1 - Tabuleiro 1: ", "Torneio: Prova\\nRodada: 1\\nTabuleiro: 1\\nÁrbitro: N/D"),
    }[lingua]
    righe = calendario.split("\r\n")
    assert f"SUMMARY:{attesi[0]}Gasperoni Claudio vs Vilone Gennaro" in righe
    assert f"DESCRIPTION:{attesi[1]}" in righe


def test_un_nome_proprio_vuoto_resta_vuoto(tmp_path):
    """Succede con i nomi senza virgola del database FIDE."""
    from db_players import save_players_db_txt
    from reports import get_standings_text

    torneo = _torneo()
    torneo["players"][0].update(first_name="", last_name="Shridhar Mitesh")
    assert f"{'Shridhar Mitesh,':<27} [1844]" in get_standings_text(torneo)

    file = tmp_path / "giocatori.txt"
    save_players_db_txt({"A": {"id": "A", "first_name": "", "last_name": "Shridhar Mitesh"}}, str(file))
    assert "ID: A,  Shridhar Mitesh\n" in file.read_text(encoding="utf-8-sig")


def test_n_d_nella_lingua_in_uso(lingua):
    from utils import o_nd

    nd = "N/A" if lingua == "en" else "N/D"
    assert [o_nd(valore) for valore in (None, "", "N/D")] == [nd] * 3
    assert [o_nd(valore) for valore in (0, "Roma", "no")] == [0, "Roma", "no"]


@pytest.mark.parametrize(
    ("torneo", "scritto"),
    [
        ({"time_control": {"minutes": 60, "increment": 30}}, "60 min + 30 sec (Standard)"),
        ({"time_control": {"minutes": 15, "increment": 10}}, "15 min + 10 sec (Rapid)"),
        ({"time_control": {"minutes": 3, "increment": 2}, "tournament_category": "rapid"}, "3 min + 2 sec (Rapid)"),
        ({"time_control": "90/40", "tournament_category": "Blitz"}, "90/40 (Blitz)"),
        ({"time_control": "90/40"}, "90/40 (Standard)"),
        ({}, "N/D"),
        ({"time_control": None}, "N/D"),
    ],
)
def test_il_tempo_di_riflessione(torneo, scritto):
    from stats import tempo_da_mostrare

    assert tempo_da_mostrare(torneo) == scritto
