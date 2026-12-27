"""Il torneo svizzero piccolo che piu' file di prove usano, e la lettura del
file di un torneo com'e' in memoria."""

import json

ELO = {"G1": 1800, "G2": 1700, "G3": 1600, "G4": 1500}


def leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        return json.load(f)


def leggi_il_torneo(percorso):
    """Il torneo dal suo file, con il dizionario dei giocatori che la finestra
    tiene in memoria."""
    torneo = leggi(percorso)
    torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}
    return torneo


def torneo_al_primo_turno():
    """Quattro giocatori, tre turni, il primo abbinato e senza risultati."""
    from models import Player, Tournament

    giocatori = [
        Player.from_dict({"id": pid, "first_name": "Nome" + pid, "last_name": "Cognome" + pid, "initial_elo": float(elo), "current_elo": float(elo)}).to_dict()
        for pid, elo in ELO.items()
    ]
    return Tournament.from_dict(
        {
            "name": "Quattro_Prova",
            "tournament_id": "QUATTRO_PROVA",
            "start_date": "2026-09-01",
            "end_date": "2026-09-30",
            "total_rounds": 3,
            "current_round": 1,
            "next_match_id": 3,
            "bye_value": 1.0,
            "players": giocatori,
            "rounds": [
                {
                    "round": 1,
                    "matches": [
                        {"id": 1, "round": 1, "white_player_id": "G1", "black_player_id": "G3", "result": None},
                        {"id": 2, "round": 1, "white_player_id": "G4", "black_player_id": "G2", "result": None},
                    ],
                }
            ],
        }
    )
