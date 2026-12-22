"""Gli spareggi e la classifica dei gironi all'italiana (issue 92).

Il regolamento e' il C.07 dell'Handbook FIDE, Play-Off and Tie-Break
Regulations, in vigore dal 1 marzo 2026. Un girone ha gli abbinamenti
stabiliti prima, e per questo si separa dallo svizzero in tre punti:

L'articolo 15.2: una vittoria o una sconfitta a forfait vale come una partita
normale, tranne nei criteri basati sul rating, dove nessun forfait conta, e
nei criteri sul rendimento del giocatore, articolo 7, dove non conta la
sconfitta a forfait. L'articolo 16, con gli avversari fittizi, e' soltanto
dello svizzero.

L'articolo 6.2: lo scontro diretto, quando tutti i giocatori a pari punti si
sono incontrati, si applica di nuovo a chi resta pari, e solo fra loro. E
l'articolo 6.1.2: chi si e' incontrato due volte conta la media delle due
partite.

L'articolo 4.2: ogni criterio si applica ai soli giocatori ancora pari. Per
i criteri che danno a ogni giocatore un numero suo e' lo stesso che ordinare
per tutti i criteri insieme; lo scontro diretto invece dipende da chi c'e'
nel gruppo. Per questo la classifica di un girone si costruisce dividendo i
gruppi, e non con una chiave per giocatore come nello svizzero.

La nota dell'articolo 8 vieta nei gironi il Buchholz e i suoi derivati, che
qui non ci sono.

Un ritirato con meno della meta' delle partite giocate esce dalla classifica
con tutti i suoi risultati, C.05, articolo 6.6: qui si lavora su una copia del
torneo senza di lui, torneo_della_classifica.
"""

import itertools
import math

from gironi import ANDATA_E_RITORNO, fuori_classifica, tipologia
from stats import (
    BYE_ID,
    _giocata_sulla_scacchiera,
    compute_appo,
    compute_apro,
    compute_aro_generic,
    compute_ptp,
    compute_rating_tiebreak,
    compute_tpr,
    compute_wins_all,
    is_forfeit_result,
)
from utils import get_player_by_id

# Il solo criterio che si ordina dal piu' basso: il numero avuto al
# sorteggio, articolo 7.8, in ordine ascendente.
CRESCENTI = frozenset({"TPN"})


def _numero(valore):
    try:
        return float(valore)
    except (TypeError, ValueError):
        return 0.0


def torneo_della_classifica(torneo):
    """Il torneo com'e' per la classifica: senza i ritirati che ne sono fuori,
    e senza le partite degli altri con loro. Se non ce ne sono e' il torneo
    stesso; altrimenti e' una copia, che non si salva."""
    fuori = fuori_classifica(torneo)
    if not fuori:
        return torneo
    giocatori = [
        {**g, "results_history": [v for v in g.get("results_history", []) if v.get("opponent_id") not in fuori]}
        for g in torneo.get("players", [])
        if g.get("id") not in fuori
    ]
    return {**torneo, "players": giocatori, "players_dict": {g.get("id"): g for g in giocatori}, "tolti_dalla_classifica": len(fuori)}


def _partite(giocatore):
    """Le partite del giocatore con un avversario, forfait compresi: senza i
    riposi, che nel girone non sono partite."""
    return [voce for voce in giocatore.get("results_history", []) if voce.get("opponent_id") not in (None, "", BYE_ID)]


def _sconfitta_a_forfait(voce):
    return is_forfeit_result(voce.get("result")) and _numero(voce.get("score")) == 0


def _partite_del_rendimento(giocatore):
    """Le partite che contano nei criteri dell'articolo 7: quelle giocate e le
    vittorie a forfait, articolo 15.2."""
    return [voce for voce in _partite(giocatore) if not _sconfitta_a_forfait(voce)]


# ---------------------------------------------------------------------------
# I criteri che danno a ogni giocatore un numero suo
# ---------------------------------------------------------------------------


def _punti_standard(giocatore):
    """STD, articolo 7.7: uno per ogni turno in cui il giocatore fa piu' punti
    dell'avversario, o ne riceve senza giocare piu' di quelli di una patta;
    mezzo per ogni turno in cui ne fa altrettanti. Nel doppio forfait, due
    sconfitte a forfait, nessuno riceve niente."""
    totale = 0.0
    for voce in giocatore.get("results_history", []):
        # In una partita fra due giocatori fare piu' punti dell'avversario e'
        # farne piu' di mezzo; per un riposo e un forfait e' la stessa soglia.
        punti = _numero(voce.get("score"))
        totale += 1.0 if punti > 0.5 else 0.5 if punti == 0.5 else 0.0
    return totale


def _sonneborn_berger(giocatore, torneo, cut1):
    """SB, articolo 9.1: la somma dei punti finali di ogni avversario per i
    punti fatti contro di lui. Un avversario incontrato due volte si conta due
    volte, articolo 4.4. Cut-1, articolo 14.1.1, toglie il contributo
    dell'avversario con meno punti, e fra piu' avversari pari il contributo
    piu' basso."""
    contributi = []
    for voce in _partite(giocatore):
        avversario = get_player_by_id(torneo, voce["opponent_id"])
        if avversario:
            punti = _numero(avversario.get("points"))
            contributi.append((punti, punti * _numero(voce.get("score"))))
    if cut1 and len(contributi) > 1:
        contributi.remove(min(contributi))
    return sum(prodotto for _punti_avversario, prodotto in contributi)


def punti_possibili(torneo):
    """I punti di chi vincesse tutte le partite del girone, riposi compresi:
    il massimo di cui parla il Koya, articolo 9.2. Le partite con chi e' fuori
    classifica non contano, ma i riposi restano quelli del calendario, nato
    anche con lui."""
    iscritti = len(torneo.get("players", []))
    cicli = 2 if tipologia(torneo) == ANDATA_E_RITORNO else 1
    nel_calendario = iscritti + torneo.get("tolti_dalla_classifica", 0)
    riposo = _numero(torneo.get("bye_value")) if nel_calendario % 2 else 0.0
    return cicli * (max(iscritti - 1, 0) + riposo)


def _koya(giocatore, torneo, limite):
    """KS, articolo 9.2: i punti fatti contro chi ha raggiunto almeno la meta'
    dei punti possibili. limite sposta la soglia, a mezzo punto per volta,
    articolo 14.5."""
    soglia = punti_possibili(torneo) / 2 + limite
    totale = 0.0
    for voce in _partite(giocatore):
        avversario = get_player_by_id(torneo, voce["opponent_id"])
        if avversario and _numero(avversario.get("points")) >= soglia:
            totale += _numero(voce.get("score"))
    return totale


def _progressivo(giocatore, torneo, cut1):
    """PS, articolo 7.5: la somma dei punteggi alla fine di ogni turno, anche
    di quelli in cui la partita del giocatore e' ancora da giocare, fino
    all'ultimo turno con un risultato. Con Cut-1, articolo 14.1.1, esce il
    punteggio dopo il primo turno, e quello soltanto."""
    ultimo = max((v.get("round") or 0 for g in torneo.get("players", []) for v in g.get("results_history", [])), default=0)
    punti = {}
    for voce in giocatore.get("results_history", []):
        punti[voce.get("round")] = punti.get(voce.get("round"), 0.0) + _numero(voce.get("score"))
    parziali = list(itertools.accumulate(punti.get(turno, 0.0) for turno in range(1, ultimo + 1)))
    return sum(parziali[1:] if cut1 else parziali)


def _numero_del_sorteggio(giocatore, torneo):
    """TPN, articolo 7.8. Chi non ha un numero, in un file scritto a mano,
    viene dopo tutti quelli che ce l'hanno."""
    try:
        return int(giocatore.get("draw_number"))
    except (TypeError, ValueError):
        return len(torneo.get("players", [])) + 1


def _valore(giocatore, torneo, chiave, modificatori):
    """Il valore di un criterio che non dipende dal gruppo dei pari."""
    chi = giocatore.get("id")
    cut1 = bool(modificatori.get("cut1", False))
    if chiave == "WIN":
        return compute_wins_all(chi, torneo)
    if chiave == "WON":
        return sum(_numero(v.get("score")) == 1 for v in _partite_del_rendimento(giocatore))
    if chiave == "BPG":
        return sum(v.get("color") == "black" for v in _partite_del_rendimento(giocatore))
    if chiave == "BWG":
        return sum(v.get("color") == "black" and _numero(v.get("score")) == 1 for v in _partite_del_rendimento(giocatore))
    if chiave == "PS":
        return _progressivo(giocatore, torneo, cut1)
    if chiave == "REP":
        # Il riposo non si toglie: non e' un turno che il giocatore ha chiesto
        # di saltare (articolo 7.6).
        return int(torneo.get("total_rounds") or 0) - sum(_sconfitta_a_forfait(v) for v in _partite(giocatore))
    if chiave == "STD":
        return _punti_standard(giocatore)
    if chiave == "TPN":
        return _numero_del_sorteggio(giocatore, torneo)
    if chiave == "SB":
        return _sonneborn_berger(giocatore, torneo, cut1)
    if chiave == "KS":
        return _koya(giocatore, torneo, _numero(modificatori.get("limit")))
    if chiave == "ARO":
        return compute_aro_generic(chi, torneo, cut1=cut1)
    dal_rating = {"TPR": compute_tpr, "PTP": compute_ptp, "APRO": compute_apro, "APPO": compute_appo, "RTNG": compute_rating_tiebreak}
    if chiave in dal_rating:
        return dal_rating[chiave](chi, torneo)
    return 0.0


def _valori_di_tutti(torneo, chiave, modificatori):
    """Il valore di un criterio per ogni giocatore, dal suo identificativo.
    APRO e APPO, articoli 10.4 e 10.5, sono la media delle performance degli
    avversari incontrati sulla scacchiera: qui ogni performance si calcola una
    volta sola. compute_apro e compute_appo la rifanno a ogni incontro, e con
    cento giocatori la classifica durava venti secondi."""
    giocatori = torneo.get("players", [])
    performance = {"APRO": compute_tpr, "APPO": compute_ptp}.get(chiave)
    if performance is None:
        return {g.get("id"): _valore(g, torneo, chiave, modificatori) for g in giocatori}
    di_ognuno = {g.get("id"): performance(g.get("id"), torneo) for g in giocatori}
    medie = {}
    for giocatore in giocatori:
        avversari = [di_ognuno.get(v["opponent_id"], 0) for v in giocatore.get("results_history", []) if _giocata_sulla_scacchiera(v)]
        medie[giocatore.get("id")] = math.floor(sum(avversari) / len(avversari) + 0.5) if avversari else 0
    return medie


# ---------------------------------------------------------------------------
# Lo scontro diretto e la classifica
# ---------------------------------------------------------------------------


def _dividi(gruppo, valori):
    """Il gruppo diviso in sottogruppi dello stesso valore, dal piu' basso;
    dentro ogni sottogruppo resta l'ordine di prima."""

    def valore(giocatore):
        return valori[giocatore.get("id")]

    return [list(pari) for _comune, pari in itertools.groupby(sorted(gruppo, key=valore), key=valore)]


def scontro_diretto(gruppo):
    """Lo scontro diretto, articolo 6, fra i giocatori di un gruppo ancora
    pari: i sottogruppi nell'ordine della classifica, e i punti di ognuno
    contro gli altri del gruppo, che sono quelli da mostrare.

    Chi resta pari si confronta di nuovo soltanto con gli altri rimasti pari
    (6.2). Finche' nel gruppo manca un incontro, a girone in corso, il
    criterio non separa nessuno: la regola del 6.3, che guarda agli incontri
    mancanti, e' soltanto dello svizzero."""
    pari = {giocatore.get("id") for giocatore in gruppo}
    punti = {}
    tutti_si_sono_incontrati = True
    for giocatore in gruppo:
        incontri = {}
        for voce in _partite(giocatore):
            if voce["opponent_id"] in pari:
                incontri.setdefault(voce["opponent_id"], []).append(_numero(voce.get("score")))
        punti[giocatore.get("id")] = sum(sum(partite) / len(partite) for partite in incontri.values())
        if len(incontri) < len(pari) - 1:
            tutti_si_sono_incontrati = False
    if not tutti_si_sono_incontrati:
        return [gruppo], punti
    sottogruppi = _dividi(gruppo, {chi: -valore for chi, valore in punti.items()})
    if len(sottogruppi) == 1:
        return sottogruppi, punti
    divisi = []
    for sottogruppo in sottogruppi:
        divisi += scontro_diretto(sottogruppo)[0] if len(sottogruppo) > 1 else [sottogruppo]
    return divisi, punti


def _coi_ritirati_in_fondo(gruppi):
    """Gli stessi gruppi, gia' in ordine di classifica, con i ritirati dopo
    tutti gli altri che hanno i loro stessi punti."""
    ordinati = []
    for _punti, pari in itertools.groupby(gruppi, key=lambda gruppo: _numero(gruppo[0].get("points"))):
        pari = list(pari)
        for ritirati in (False, True):
            divisi = ([g for g in gruppo if bool(g.get("withdrawn", False)) is ritirati] for gruppo in pari)
            ordinati += [gruppo for gruppo in divisi if gruppo]
    return ordinati


def classifica_del_girone(torneo, criteri):
    """La classifica: i gruppi di giocatori ancora pari dopo tutti i criteri,
    dal primo posto, e per ogni giocatore, dal suo identificativo, il valore
    di ogni criterio, nell'ordine dei criteri. Prima i punti; a pari punti i
    ritirati vengono dopo gli altri, come nello svizzero, ma soltanto alla
    fine: i risultati di chi resta in classifica valgono per tutti (C.05,
    6.6), e uno scontro diretto fra i pari punti conta anche le partite con
    lui.

    Lo scontro diretto mostra i punti contro i giocatori con cui si era ancora
    pari quando lo si e' applicato, e zero per chi non era pari con nessuno.

    I ritirati fuori classifica sono l'ultimo gruppo, con zero in ogni
    criterio."""
    iscritti = torneo.get("players", [])
    torneo = torneo_della_classifica(torneo)
    giocatori = torneo.get("players", [])
    in_classifica = {giocatore.get("id") for giocatore in giocatori}
    fuori = [giocatore for giocatore in iscritti if giocatore.get("id") not in in_classifica]
    valori = {giocatore.get("id"): [] for giocatore in giocatori}
    gruppi = _dividi(giocatori, {g.get("id"): -_numero(g.get("points")) for g in giocatori})
    for criterio in criteri:
        chiave = criterio.get("key", "")
        if chiave == "DE":
            del_criterio = dict.fromkeys(valori, 0.0)
            divisi = []
            for gruppo in gruppi:
                if len(gruppo) == 1:
                    divisi.append(gruppo)
                    continue
                sottogruppi, punti = scontro_diretto(gruppo)
                divisi += sottogruppi
                del_criterio.update(punti)
            gruppi = divisi
        else:
            del_criterio = _valori_di_tutti(torneo, chiave, criterio.get("modifiers") or {})
            verso = 1 if chiave in CRESCENTI else -1
            da_ordinare = {chi: verso * valore for chi, valore in del_criterio.items()}
            gruppi = [sottogruppo for gruppo in gruppi for sottogruppo in _dividi(gruppo, da_ordinare)]
        for chi, valore in del_criterio.items():
            valori[chi].append(valore)
    gruppi = _coi_ritirati_in_fondo(gruppi)
    if fuori:
        gruppi.append(fuori)
        valori.update({giocatore.get("id"): [0.0] * len(criteri) for giocatore in fuori})
    return gruppi, valori


def valore_dello_spareggio(player_id, torneo, chiave, modificatori=None):
    """Il valore di un criterio per un giocatore solo, fuori dalla
    classifica. Lo scontro diretto e' quello fra i giocatori con i suoi stessi
    punti, come se fosse il primo criterio."""
    torneo = torneo_della_classifica(torneo)
    giocatore = get_player_by_id(torneo, player_id)
    if not giocatore:
        return 0.0
    if chiave != "DE":
        return _valore(giocatore, torneo, chiave, modificatori or {})
    punti = _numero(giocatore.get("points"))
    gruppo = [g for g in torneo.get("players", []) if _numero(g.get("points")) == punti]
    return scontro_diretto(gruppo)[1][player_id]
