"""La classifica di uno svizzero individuale con lo scontro diretto (issue 102).

Il regolamento e' il C.07 dell'Handbook FIDE, Play-Off and Tie-Break
Regulations, in vigore dal 1 marzo 2026. L'articolo 4.2 applica ogni criterio
ai soli giocatori ancora pari. Per i criteri che danno a ogni giocatore un
numero suo e' lo stesso che ordinare per tutti i criteri insieme, e la
classifica continua a farlo; lo scontro diretto invece dipende da chi c'e' nel
gruppo, e quando l'arbitro lo ha scelto la classifica si costruisce qui,
dividendo i gruppi. I gironi hanno la loro, in spareggi_gironi, e le squadre
in spareggi_squadre, che usa separa per i suoi svizzeri e i suoi gironi.
"""

import itertools

from spareggi_gironi import coi_ritirati_in_fondo
from stats import compute_tiebreak_value, giocata_sulla_scacchiera
from tiebreak_criteria import CRESCENTI


def divisi(gruppo, chiavi):
    """Il gruppo diviso in sottogruppi della stessa chiave, dalla piu' alta;
    dentro ognuno resta l'ordine di prima."""
    ordinato = sorted(gruppo, key=chiavi.get, reverse=True)
    return [list(pari) for _chiave, pari in itertools.groupby(ordinato, key=chiavi.get)]


def separa(gruppo, fra_loro, vittoria):
    """Una passata dello scontro diretto, articolo 6: i sottogruppi, dal
    primo. fra_loro ha, per ognuno del gruppo, gli avversari del gruppo che ha
    incontrato, coi punti fatti contro di loro.

    Se si sono incontrati tutti decide la loro classifica (6.2). Se manca un
    incontro, nello svizzero e' primo chi lo sarebbe da solo qualunque fosse
    l'esito degli incontri che mancano, e cosi' via per il secondo (6.3):
    vittoria sono i punti di un incontro vinto. In un girone, dove vittoria e'
    None, finche' manca un incontro non si separa nessuno."""
    punti = {chi: sum(fra_loro[chi].values()) for chi in gruppo}
    mancano = {chi: len(gruppo) - 1 - len(fra_loro[chi]) for chi in gruppo}
    if not any(mancano.values()):
        return divisi(gruppo, punti)
    primi, resto = [], list(gruppo)
    while vittoria is not None and len(resto) > 1:
        primo = max(resto, key=punti.get)
        if any(punti[chi] + mancano[chi] * vittoria >= punti[primo] for chi in resto if chi != primo):
            break
        primi.append([primo])
        resto.remove(primo)
    return [*primi, resto]


def _fra_loro(gruppo, storici):
    """Le partite giocate sulla scacchiera fra i giocatori del gruppo, coi
    punti. I forfait nello svizzero non contano (6.1.1); chi si e' incontrato
    due volte conta la media (6.1.2)."""
    fra_loro = {}
    for chi in gruppo:
        incontrati = {}
        for voce in storici[chi]:
            if voce.get("opponent_id") in gruppo:
                incontrati.setdefault(voce["opponent_id"], []).append(float(voce.get("score") or 0))
        fra_loro[chi] = {contro: sum(punti) / len(punti) for contro, punti in incontrati.items()}
    return fra_loro


def scontro_diretto(gruppo, storici):
    """Lo scontro diretto fra i giocatori di un gruppo ancora pari: i
    sottogruppi nell'ordine della classifica, e i punti di ognuno contro gli
    altri del gruppo, che sono quelli da mostrare. Si riapplica a chi resta
    pari, e solo fra loro (6.2 e 6.3)."""
    fra_loro = _fra_loro(gruppo, storici)
    parti = separa(gruppo, fra_loro, 1.0)
    if len(parti) > 1:
        parti = [sotto for parte in parti for sotto in (scontro_diretto(parte, storici)[0] if len(parte) > 1 else [parte])]
    return parti, {chi: sum(punti.values()) for chi, punti in fra_loro.items()}


def dipende_dai_pari(criteri):
    """Vero se fra i criteri c'e' lo scontro diretto, il solo che si calcola
    fra i giocatori ancora pari. I nomi del formato vecchio, a stringhe, qui
    non arrivano: criteri_di_spareggio di reports li ha gia' convertiti."""
    return all(isinstance(criterio, dict) for criterio in criteri) and any(criterio.get("key") == "DE" for criterio in criteri)


def classifica_dello_svizzero(torneo, criteri):
    """La classifica: i gruppi di giocatori ancora pari dopo tutti i criteri,
    dal primo posto, e per ogni giocatore, dal suo identificativo, il valore
    di ogni criterio, nell'ordine. Prima i punti; a pari punti i ritirati
    vengono dopo gli altri, ma soltanto alla fine, perche' uno scontro diretto
    fra i pari punti conta anche le partite con loro.

    Lo scontro diretto mostra i punti contro i giocatori con cui si era ancora
    pari quando lo si e' applicato, e zero per chi non era pari con nessuno."""
    giocatori = {giocatore.get("id"): giocatore for giocatore in torneo.get("players", [])}
    storici = {chi: [voce for voce in giocatore.get("results_history", []) if giocata_sulla_scacchiera(voce)] for chi, giocatore in giocatori.items()}
    gruppi = divisi(list(giocatori), {chi: float(giocatore.get("points") or 0) for chi, giocatore in giocatori.items()})
    valori = {chi: [] for chi in giocatori}
    for criterio in criteri:
        chiave, modificatori = criterio.get("key", ""), criterio.get("modifiers") or {}
        if chiave == "DE":
            del_criterio = dict.fromkeys(giocatori, 0.0)
            dopo = []
            for gruppo in gruppi:
                parti, punti = scontro_diretto(gruppo, storici) if len(gruppo) > 1 else ([gruppo], {})
                dopo += parti
                del_criterio.update(punti)
            gruppi = dopo
        else:
            del_criterio = {chi: float(compute_tiebreak_value(chi, torneo, chiave, modificatori) or 0) for chi in giocatori}
            verso = -1 if chiave in CRESCENTI else 1
            ordine = {chi: verso * valore for chi, valore in del_criterio.items()}
            gruppi = [sotto for gruppo in gruppi for sotto in divisi(gruppo, ordine)]
        for chi, valore in del_criterio.items():
            valori[chi].append(valore)
    return coi_ritirati_in_fondo([[giocatori[chi] for chi in gruppo] for gruppo in gruppi]), valori
