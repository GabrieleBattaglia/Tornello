"""Quello che la finalizzazione di un torneo a squadre fa in modo diverso da
quella di un torneo individuale (issue 92, tappa 11): le posizioni sono delle
squadre, e nel database ogni giocatore riceve il piazzamento della sua.

Elo, partite giocate, schede nuove e archivio non cambiano strada: li fa
ui.finalize_tournament, che chiama queste funzioni.

La posizione della squadra non sta in rank, che e' quella individuale: chi
toglie una voce dallo storico ne ricava la medaglia da togliere. La voce di un
torneo a squadre ha invece team, team_rank e total_teams, e team_medal
soltanto se il giocatore ha avuto la medaglia: chi la toglie non ha il torneo
davanti, e non puo' sapere se il giocatore ha giocato.
"""

from db_players import MEDAGLIE_DI_SQUADRA
from gironi import GIOCATE_SULLA_SCACCHIERA
from squadre import classifica_delle_squadre, performance_per_scacchiera, squadra_del_giocatore, squadre


def assegna_le_posizioni_finali(torneo):
    """Scrive in ogni squadra la posizione, i punti e gli spareggi della
    classifica, da cui la rilegge un torneo concluso, e il suo posto
    nell'elenco, che ordina le ritirate, senza una posizione. In ogni giocatore
    scrive la performance della classifica per scacchiera, che senza le
    partite con una squadra fuori classifica non e' la sua performance_rating.
    Si chiama prima di segnare il torneo come concluso, con le performance
    gia' calcolate. Prima si calcola tutto e poi si scrive: se il calcolo si
    ferma con un errore, nessuna squadra e nessun giocatore e' cambiato.
    L'ordine di teams, quello di iscrizione, resta."""
    righe = classifica_delle_squadre(torneo)
    performance = performance_per_scacchiera(torneo)
    for giocatore in torneo.get("players", []):
        giocatore["final_board_performance"] = performance[giocatore.get("id")]
    for posto, riga in enumerate(righe, 1):
        riga.squadra.update(
            final_rank=riga.posizione,
            final_order=posto,
            final_match_points=riga.punti_squadra,
            final_game_points=riga.punti_partita,
            final_tiebreaks=dict(riga.valori),
        )


def ha_giocato(giocatore):
    """Vero se nel torneo ha finito almeno una partita sulla scacchiera. Non
    basta contare games_this_tournament: nei rapid e nei blitz lascia fuori
    le partite della regola dei 600 punti, che si sono giocate."""
    return any(voce.get("result") in GIOCATE_SULLA_SCACCHIERA for voce in giocatore.get("results_history") or [])


def piazzamento_nello_storico(torneo, giocatore):
    """I campi della voce dello storico che dicono com'e' andata: la squadra,
    la sua posizione e quante erano. La medaglia delle prime quattro va
    soltanto a chi ha giocato (decisione di Gabriele del 22 dicembre 2026):
    una riserva mai scesa in campo ha la voce senza medaglia."""
    sua = squadra_del_giocatore(torneo, giocatore.get("id")) or {}
    posizione = sua.get("final_rank", "N/A")
    campi = {"team": sua.get("name", ""), "team_rank": posizione, "total_teams": len(squadre(torneo))}
    if posizione in MEDAGLIE_DI_SQUADRA and ha_giocato(giocatore):
        campi["team_medal"] = MEDAGLIE_DI_SQUADRA[posizione]
    return campi


def dai_la_medaglia_di_squadra(scheda, voce):
    """Conta nella scheda la medaglia di squadra scritta nella voce dello
    storico, se c'e'. Il contrario lo fa togli_torneo_dallo_storico di
    db_players."""
    medaglia = voce.get("team_medal")
    if not medaglia:
        return
    medaglie = scheda.setdefault("medals", {"gold": 0, "silver": 0, "bronze": 0, "wood": 0})
    medaglie[medaglia] = (medaglie.get(medaglia) or 0) + 1
