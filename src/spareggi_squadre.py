"""Gli spareggi e la classifica dei tornei a squadre, svizzeri e gironi (issue
92, seconda parte).

Il regolamento e' il C.07 dell'Handbook FIDE, Play-Off and Tie-Break
Regulations, in vigore dal 1 marzo 2026. Una squadra ha due punteggi, i punti
squadra e i punti partita: ogni criterio degli articoli da 6 a 10 si calcola
con uno dei due, il primario se l'arbitro non dice altro (articolo 13), e gli
articoli 12 e 13 ne aggiungono di soli per le squadre.

I conti partono da squadre.conti, dove un incontro e' quello che per un
giocatore e' una partita, e qui diventano un prospetto: per ogni squadra una
voce per turno, anche per quelli saltati. Le funzioni di stats.py non servono,
perche' li' la patta vale mezzo punto e la vittoria uno.

Come nei gironi individuali la classifica si costruisce dividendo i gruppi di
squadre ancora pari, criterio dopo criterio (articolo 4.2): lo scontro diretto
e i criteri delle scacchiere dipendono da chi e' ancora pari.

I testi dei criteri, i modificatori e le sigle sono in criteri_a_squadre.py.
"""

import copy
import itertools
import math
from types import SimpleNamespace

from gironi import ANDATA_E_RITORNO, e_un_girone, tipologia
from squadre import (
    PUNTI_DEL_RISULTATO,
    PUNTI_DELLA_PATTA,
    PUNTI_PARTITA,
    PUNTI_SQUADRA,
    conta_l_incontro,
    conti,
    e_il_riposo,
    impostazioni,
    incontri,
    partite_dell_incontro,
    rating_della_squadra,
    squadre,
    squadre_ai_colori,
    squadre_fuori_classifica,
    valore_del_bye,
)
from stats import DP_FIDE, centesimi_della_tabella

# Com'e' andato un turno di una squadra: per il 15.1 un incontro e' giocato se
# lo e' almeno una sua partita.
GIOCATO, VINTO_A_FORFAIT, PERSO_A_FORFAIT, BYE, ASSENTE = "giocato", "vinto a forfait", "perso a forfait", "bye", "assente"

# I turni non giocati per scelta della squadra (articolo 16.1.2).
VOLONTARI = frozenset({PERSO_A_FORFAIT, ASSENTE})

# Quanti contributi toglie ogni modificatore, dai meno e dai piu'
# significativi (articoli da 14.1 a 14.4).
TAGLI = {"cut1": (1, 0), "cut2": (2, 0), "median1": (1, 1), "median2": (2, 2)}

# Le quattro forme dello scontro diretto esteso con le eliminatorie (articolo
# 13.3.2): i criteri dell'articolo 12 per due squadre ancora pari in tutto.
ELIMINATORIE = {"EDE": (), "EDEBT": ("BC", "TBR"), "EDEBB": ("BC", "BBE"), "EDET": ("TBR",), "EDEB": ("BBE",)}

# I Sonneborn-Berger delle squadre (articolo 13.2): il punteggio finale
# dell'avversaria, e quello fatto contro di lei.
SONNEBORN_BERGER = {
    "EMMSB": (PUNTI_SQUADRA, PUNTI_SQUADRA),
    "EMGSB": (PUNTI_SQUADRA, PUNTI_PARTITA),
    "EGMSB": (PUNTI_PARTITA, PUNTI_SQUADRA),
    "EGGSB": (PUNTI_PARTITA, PUNTI_PARTITA),
}


# ---------------------------------------------------------------------------
# Il prospetto
# ---------------------------------------------------------------------------


def prospetto(torneo):
    """I turni di ogni squadra in classifica, per identificativo, e i totali
    nelle due unita', punti squadra e punti partita."""
    p = _prospetto_senza_aggiustare(torneo)
    aggiusta(p)
    return p


def _prospetto_senza_aggiustare(torneo):
    fuori = squadre_fuori_classifica(torneo)
    p = SimpleNamespace(
        torneo=torneo,
        girone=e_un_girone(torneo),
        **_valori_delle_regole(torneo),
        squadre={s["id"]: s for s in squadre(torneo) if s["id"] not in fuori},
        fuori=len(fuori),
        voci={},
        totale={},
    )
    conto = conti(torneo)
    # Un incontro in corso non e' ancora un turno della squadra, ma nemmeno
    # un turno saltato.
    in_corso = {
        (chi, turno.get("round"))
        for turno in torneo.get("rounds", [])
        for incontro in incontri(turno)
        if not conta_l_incontro(torneo, turno, incontro)
        for chi in (incontro.get("white_team_id"), incontro.get("black_team_id"))
    }
    contati = sorted({voce.turno for c in conto.values() for voce in c.storia})
    for chi in p.squadre:
        per_turno = {voce.turno: voce for voce in conto[chi].storia}
        p.voci[chi] = []
        for turno in contati:
            voce = per_turno.get(turno)
            if voce is not None:
                p.voci[chi].append(_voce(voce))
            elif (chi, turno) not in in_corso and not p.girone:
                p.voci[chi].append(_assenza(turno))
        p.totale[chi] = {PUNTI_SQUADRA: conto[chi].punti_squadra, PUNTI_PARTITA: conto[chi].punti_partita}
    return p


def _assenza(turno):
    """Nello svizzero un turno senza incontro e' un bye chiesto dalla squadra,
    come quelli dopo un ritiro (articolo 16.1.1)."""
    return SimpleNamespace(turno=turno, contro=None, stato=ASSENTE, punti={PUNTI_SQUADRA: 0.0, PUNTI_PARTITA: 0.0}, nera=False, incontro=None)


def _voce(voce):
    """Una voce di squadre.conti, con il suo stato."""
    if voce.avversario is None:
        stato = BYE
    elif voce.giocato:
        stato = GIOCATO
    else:
        stato = VINTO_A_FORFAIT if voce.punti_squadra > 0 else PERSO_A_FORFAIT
    punti = {PUNTI_SQUADRA: float(voce.punti_squadra), PUNTI_PARTITA: float(voce.punti_partita)}
    return SimpleNamespace(turno=voce.turno, contro=voce.avversario, stato=stato, punti=punti, nera=not voce.prima, incontro=voce.incontro)


def aggiusta(p):
    """Il punteggio di ogni squadra per gli spareggi delle avversarie
    (articolo 16.3): i bye chiesti seguiti soltanto da turni non giocati per
    scelta, o all'ultimo turno, valgono una patta. In un girone e' il
    totale."""
    p.aggiustato = {chi: dict(totale) for chi, totale in p.totale.items()}
    if p.girone:
        return
    for chi, voci in p.voci.items():
        for voce in voci:
            seguenti = [altra for altra in voci if altra.turno > voce.turno]
            if voce.stato == ASSENTE and (voce.turno >= p.turni or all(altra.stato in VOLONTARI for altra in seguenti)):
                for unita, patta in p.patta.items():
                    p.aggiustato[chi][unita] += patta - voce.punti[unita]


def con_l_ultimo_turno_pari(p):
    """Il prospetto del Fore Buchholz (articolo 8.3): tutti gli incontri
    dell'ultimo turno abbinato, anche quelli ancora da giocare, come se
    fossero finiti pari."""
    p = copy.copy(p)
    p.voci = {chi: list(voci) for chi, voci in p.voci.items()}
    p.totale = {chi: dict(totale) for chi, totale in p.totale.items()}
    ultimo = max(p.torneo.get("rounds", []), key=lambda turno: turno.get("round") or 0, default={})
    for incontro in incontri(ultimo):
        coppia = incontro.get("white_team_id"), incontro.get("black_team_id")
        if e_il_riposo(incontro) or not set(coppia) <= p.squadre.keys():
            continue
        for chi, contro in (coppia, coppia[::-1]):
            di_prima = [voce for voce in p.voci[chi] if voce.turno == ultimo.get("round")]
            p.voci[chi] = [voce for voce in p.voci[chi] if voce not in di_prima]
            p.voci[chi].append(SimpleNamespace(turno=ultimo.get("round"), contro=contro, stato=GIOCATO, punti=dict(p.patta), nera=chi != coppia[0], incontro=incontro))
            for unita, patta in p.patta.items():
                p.totale[chi][unita] += patta - sum(voce.punti[unita] for voce in di_prima)
    if incontri(ultimo) and not p.girone:
        # Chi non e' nell'ultimo turno lo salta anche prima che si giochi.
        for voci in p.voci.values():
            if all(voce.turno != ultimo.get("round") for voce in voci):
                voci.append(_assenza(ultimo.get("round")))
    aggiusta(p)
    return p


# ---------------------------------------------------------------------------
# I criteri che danno a ogni squadra un numero suo
# ---------------------------------------------------------------------------


def _punteggio_dell_avversaria(p, chi, voce, unita):
    """Il punteggio dell'avversaria di un turno. Nello svizzero un turno non
    giocato e' contro un'avversaria finta, che ha i punti della squadra
    stessa, ma non piu' di quelli dell'avversaria prevista, se e' un forfait,
    o di una patta per ogni turno del torneo (articolo 16.4)."""
    if voce.stato == GIOCATO or p.girone:
        return p.aggiustato[voce.contro][unita]
    tetto = p.aggiustato[voce.contro][unita] if voce.stato in (VINTO_A_FORFAIT, PERSO_A_FORFAIT) else p.patta[unita] * p.turni
    return min(p.totale[chi][unita], tetto)


def _contributi(p, chi, dell_avversaria, fatti=None):
    """I contributi di un Buchholz, o con fatti di un Sonneborn-Berger, uno per
    turno: il punteggio dell'avversaria, il contributo, e se viene da un turno
    non giocato per scelta. Nei gironi il riposo non e' un turno non giocato
    (articolo 15.2), e resta fuori."""
    contributi = []
    for voce in p.voci[chi]:
        if p.girone and voce.contro is None:
            continue
        lei = _punteggio_dell_avversaria(p, chi, voce, dell_avversaria)
        contributi.append((lei, lei if fatti is None else lei * voce.punti[fatti], voce.stato in VOLONTARI and not p.girone))
    return contributi


def _tagliati(contributi, modificatori):
    """I contributi che restano dopo i tagli. Il meno significativo e' quello
    dell'avversaria con meno punti, e fra piu' avversarie pari il piu' basso
    (14.1.1 e 14.1.2). Con dei turni non giocati per scelta si toglie il piu'
    alto fra quello e il piu' basso venuto da uno di quei turni; se gia'
    quello viene da uno di loro, sono lo stesso (16.5). Ne resta sempre almeno
    uno."""
    bassi, alti = _quanti_tagli(modificatori)
    restano = list(contributi)
    for _volta in range(bassi):
        if len(restano) < 2:
            break
        via = min(restano, key=lambda c: c[:2])
        volontari = [c for c in restano if c[2]]
        if volontari and not via[2]:
            via = max(min(volontari, key=lambda c: c[1]), via, key=lambda c: c[1])
        restano.remove(via)
    for _volta in range(alti):
        if len(restano) > 1:
            restano.remove(max(restano, key=lambda c: c[:2]))
    return restano


def _quanti_tagli(modificatori):
    return next((quanti for nome, quanti in TAGLI.items() if modificatori.get(nome)), (0, 0))


def _somma(contributi, modificatori):
    return sum(contributo for _lei, contributo, _volontario in _tagliati(contributi, modificatori))


def buchholz(p, chi, unita, modificatori=None):
    """BH, articolo 8.1: la somma dei punteggi delle avversarie."""
    return _somma(_contributi(p, chi, unita), modificatori or {})


def _giocati(p, chi):
    return [voce for voce in p.voci[chi] if voce.stato == GIOCATO]


def _del_rendimento(p, chi):
    """Gli incontri che contano nei criteri dell'articolo 7 sulla scacchiera:
    i giocati, e nei gironi anche le vittorie a forfait (articolo 15.2)."""
    return [voce for voce in p.voci[chi] if voce.stato == GIOCATO or (p.girone and voce.stato == VINTO_A_FORFAIT)]


def _vinto(p, voce):
    return voce.punti[PUNTI_SQUADRA] == p.vittoria[PUNTI_SQUADRA]


def _progressivo(p, chi, unita, modificatori):
    """PS, articolo 7.5: la somma dei punteggi alla fine di ogni turno, fino
    all'ultimo contato, con le penalita' dal turno di cui sono. Il taglio
    toglie i punteggi dopo il primo turno, o dopo i primi due (14.1.1)."""
    ultimo = max((voce.turno for voci in p.voci.values() for voce in voci), default=0)
    punti = dict.fromkeys(range(1, ultimo + 1), 0.0)
    for voce in p.voci[chi]:
        punti[voce.turno] += voce.punti[unita]
    # La differenza fra il totale e i turni sono le penalita'.
    for penalita in p.squadre[chi].get("penalties") or []:
        if ultimo and (penalita.get("score") == PUNTI_PARTITA) == (unita == PUNTI_PARTITA):
            punti[min(max(int(penalita.get("round") or 1), 1), ultimo)] -= float(penalita.get("points") or 0)
    parziali = list(itertools.accumulate(punti[turno] for turno in sorted(punti)))
    return sum(parziali[_quanti_tagli(modificatori)[0] :] or parziali[-1:])


def _koya(p, chi, unita, limite):
    """KS, articolo 9.2: i punti fatti contro le squadre arrivate almeno alla
    meta' dei punti possibili. limite sposta la soglia (articolo 14.5)."""
    quante = len(p.squadre)
    cicli = 2 if tipologia(p.torneo) == ANDATA_E_RITORNO else 1
    # I riposi sono quelli del calendario, nato anche con chi ora e' fuori.
    riposo = valore_del_bye(p.torneo)[0 if unita == PUNTI_SQUADRA else 1] if (quante + p.fuori) % 2 else 0
    soglia = cicli * ((quante - 1) * p.vittoria[unita] + riposo) / 2 + limite
    return sum(voce.punti[unita] for voce in p.voci[chi] if voce.contro is not None and p.totale[voce.contro][unita] >= soglia)


def punti_per_scacchiera(p, chi, contro=None):
    """I punti partita di una squadra su ogni scacchiera, dalla prima,
    chiunque ci giocasse (articolo 12): in tutto il torneo, oppure nei soli
    incontri con la squadra contro. Un forfait vale come una partita; di un
    incontro a tavolino valgono i punti dell'incontro, e col bye dello
    svizzero ogni scacchiera vale una vittoria."""
    turni = {turno.get("round"): turno for turno in p.torneo.get("rounds", [])}
    punti = [0.0] * p.tavoli
    for voce in p.voci[chi]:
        if contro is not None and (voce.contro != contro or (not p.girone and voce.stato != GIOCATO)):
            continue
        if voce.stato == BYE and not p.girone:
            punti = [x + 1 for x in punti]
        elif voce.contro is None:
            continue
        elif voce.incontro.get("awarded"):
            punti = [x + voce.punti[PUNTI_PARTITA] / p.tavoli for x in punti]
        else:
            for partita in partite_dell_incontro(turni[voce.turno], voce.incontro):
                col_nero = squadre_ai_colori(voce.incontro, partita).index(chi)
                punti[partita["board"] - 1] += PUNTI_DEL_RISULTATO.get(partita.get("result"), (0, 0))[col_nero]
    return punti


def _a_scacchiere(criterio, punti):
    """Il valore di un criterio dell'articolo 12 e la sua chiave, piu' alta per
    la squadra migliore. BC si legge al contrario, il piu' basso e' il
    migliore. TBR e BBE si riapplicano finche' separano: la chiave li ha tutti,
    e il valore e' il primo."""
    if criterio == "BC":
        conto = sum(tavolo * x for tavolo, x in enumerate(punti, 1))
        return conto, (-conto,)
    if criterio == "TBR":
        return punti[0], tuple(punti)
    chiave = tuple(sum(punti[:quante]) for quante in range(len(punti) - 1, 0, -1))
    return chiave[0], chiave


def _media(valori):
    """La media arrotondata all'intero, il mezzo in su (articoli 10.1, 10.4 e
    10.5)."""
    return math.floor(sum(valori) / len(valori) + 0.5) if valori else 0


def _media_delle_avversarie(p, chi, modificatori):
    """ARO, articolo 10.1, sui rating delle squadre incontrate davvero."""
    ratings = sorted(_rating(p, voce.contro) for voce in _giocati(p, chi))
    bassi, alti = _quanti_tagli(modificatori)
    for posto in [0] * bassi + [-1] * alti:
        if len(ratings) > 1:
            ratings.pop(posto)
    return _media(ratings)


def _rating(p, chi):
    return rating_della_squadra(p.torneo, p.squadre[chi])


def _performance(p, chi, unita):
    """TPR, articolo 10.2: l'ARO piu' la differenza della tabella per la
    frazione dei punti possibili, al centesimo, col mezzo in su. Senza
    incontri giocati e' il suo rating."""
    giocati = _giocati(p, chi)
    if not giocati:
        return _rating(p, chi)
    frazione = sum(voce.punti[unita] for voce in giocati) / (len(giocati) * p.vittoria[unita])
    return _media([_rating(p, voce.contro) for voce in giocati]) + DP_FIDE[math.floor(round(frazione * 100, 6) + 0.5) / 100]


def _performance_perfetta(p, chi, unita):
    """PTP, articolo 10.3: il rating piu' basso per cui il punteggio atteso
    contro le avversarie incontrate arriva a quello fatto. Con zero punti e'
    800 meno della piu' debole; con tutte le vittorie 736 piu' della piu'
    forte, come per i giocatori in stats.compute_ptp."""
    giocati = _giocati(p, chi)
    if not giocati:
        return _rating(p, chi)
    ratings = [_rating(p, voce.contro) for voce in giocati]
    fatti = sum(voce.punti[unita] for voce in giocati)
    if fatti <= 0:
        return min(ratings) - 800
    if fatti >= len(giocati) * p.vittoria[unita]:
        return max(ratings) + 736
    basso, alto = min(ratings) - 800, max(ratings) + 736
    while basso < alto:
        mezzo = (basso + alto) // 2
        if sum(centesimi_della_tabella(mezzo - rating) for rating in ratings) * p.vittoria[unita] >= fatti * 100:
            alto = mezzo
        else:
            basso = mezzo + 1
    return basso


def divisore_calcolato(torneo):
    """Il fattore dell'SSSC, articolo 13.4.2: il primario piu' alto possibile
    nel torneo diviso il secondario piu' alto di un incontro, senza decimali.
    Dove verrebbe zero, coi tornei brevi e molte scacchiere, vale uno."""
    regole = SimpleNamespace(**_valori_delle_regole(torneo))
    return max(1, int(regole.vittoria[regole.primario] * regole.turni / regole.vittoria[regole.secondario]))


def _valori_delle_regole(torneo):
    """Quello che un torneo stabilisce prima di cominciare: i turni, le
    scacchiere, quanto valgono una vittoria e una patta nelle due unita', e
    quale delle due e' la primaria."""
    valori = impostazioni(torneo)
    tavoli, primario = valori["boards"], valori["primary_score"]
    return {
        "turni": int(torneo.get("total_rounds") or 0),
        "tavoli": tavoli,
        "vittoria": {PUNTI_SQUADRA: float(valori["win_points"]), PUNTI_PARTITA: float(tavoli)},
        "patta": {PUNTI_SQUADRA: float(PUNTI_DELLA_PATTA), PUNTI_PARTITA: tavoli / 2},
        "primario": primario,
        "secondario": PUNTI_PARTITA if primario == PUNTI_SQUADRA else PUNTI_SQUADRA,
    }


def _forza_del_calendario(p, chi, prospetto_del_buchholz, divisore):
    """SSSC, articolo 13.4: il punteggio secondario piu' il Buchholz sul
    primario diviso un fattore, e la chiave senza la divisione, perche' due
    valori uguali restino uguali."""
    fattore = divisore or divisore_calcolato(p.torneo)
    calendario = buchholz(prospetto_del_buchholz, chi, p.primario)
    secondario = p.totale[chi][p.secondario]
    return secondario + calendario / fattore, (secondario * fattore + calendario,)


def _standard(p, chi):
    """STD, articolo 7.7: uno per ogni turno con piu' punti dell'avversaria, o
    piu' di una patta senza giocare, e mezzo per ogni turno pari."""
    patta = p.patta[PUNTI_SQUADRA]
    return sum(1.0 if voce.punti[PUNTI_SQUADRA] > patta else 0.5 if voce.punti[PUNTI_SQUADRA] == patta else 0.0 for voce in p.voci[chi])


class Criteri:
    """I valori dei criteri di un torneo, squadra per squadra. Tiene il
    prospetto, e quello del Fore Buchholz se serve, una volta sola per
    classifica."""

    def __init__(self, torneo):
        self.p = prospetto(torneo)
        self._pari = None

    @property
    def pari(self):
        if self._pari is None:
            self._pari = con_l_ultimo_turno_pari(self.p)
        return self._pari

    def di_tutte(self, chiave, modificatori=None):
        """Il valore di un criterio per ogni squadra, dal suo identificativo:
        quello da mostrare, e la chiave per l'ordine, piu' alta per la
        migliore. ValueError per un criterio che non c'e': uno zero per tutte
        darebbe una classifica sbagliata senza dirlo."""
        modificatori = modificatori or {}
        p = self.p
        unita = modificatori.get("score")
        if unita not in (PUNTI_SQUADRA, PUNTI_PARTITA):
            unita = p.primario
        if chiave in ("BC", "TBR", "BBE"):
            return {chi: _a_scacchiere(chiave, punti_per_scacchiera(p, chi)) for chi in p.squadre}
        if chiave == "SSSC":
            calendario = self.pari if modificatori.get("fore") else p
            return {chi: _forza_del_calendario(p, chi, calendario, modificatori.get("divisor")) for chi in p.squadre}
        if chiave == "AOB":
            calendario = self.pari if modificatori.get("fore") else p
            di_ognuna = {chi: buchholz(calendario, chi, unita) for chi in p.squadre}
            valori = {chi: [di_ognuna[voce.contro] for voce in _giocati(p, chi)] for chi in p.squadre}
            valori = {chi: sum(v) / len(v) if v else 0.0 for chi, v in valori.items()}
        elif chiave in ("APRO", "APPO"):
            performance = _performance if chiave == "APRO" else _performance_perfetta
            di_ognuna = {chi: performance(p, chi, unita) for chi in p.squadre}
            valori = {chi: _media([di_ognuna[voce.contro] for voce in _giocati(p, chi)]) for chi in p.squadre}
        else:
            valori = {chi: self._di_una(chiave, chi, unita, modificatori) for chi in p.squadre}
        # I soli criteri che vanno dal piu' basso: il numero della squadra, e
        # il rating se l'arbitro lo vuole al contrario (7.8 e 10.6).
        crescente = (chiave == "TPN") != bool(modificatori.get("reverse"))
        return {chi: (valore, (-valore if crescente else valore,)) for chi, valore in valori.items()}

    def _di_una(self, chiave, chi, unita, modificatori):
        p = self.p
        if chiave in SONNEBORN_BERGER:
            return _somma(_contributi(p, chi, *SONNEBORN_BERGER[chiave]), modificatori)
        if chiave == "MPvGP":
            return p.totale[chi][p.secondario]
        if chiave == "BH":
            return buchholz(p, chi, unita, modificatori)
        if chiave == "FB":
            return buchholz(self.pari, chi, unita, modificatori)
        if chiave == "WIN":
            return sum(_vinto(p, voce) for voce in p.voci[chi])
        if chiave == "WON":
            return sum(_vinto(p, voce) for voce in _del_rendimento(p, chi))
        if chiave == "BPG":
            return sum(voce.nera for voce in _del_rendimento(p, chi))
        if chiave == "BWG":
            return sum(voce.nera and _vinto(p, voce) for voce in _del_rendimento(p, chi))
        if chiave == "PS":
            return _progressivo(p, chi, unita, modificatori)
        if chiave == "REP":
            return p.turni - sum(voce.stato in VOLONTARI for voce in p.voci[chi])
        if chiave == "STD":
            return _standard(p, chi)
        if chiave == "TPN":
            return p.squadre[chi].get("draw_number") or len(p.squadre) + p.fuori + 1
        if chiave == "KS":
            return _koya(p, chi, unita, float(modificatori.get("limit") or 0))
        if chiave == "ARO":
            return _media_delle_avversarie(p, chi, modificatori)
        if chiave == "TPR":
            return _performance(p, chi, unita)
        if chiave == "PTP":
            return _performance_perfetta(p, chi, unita)
        if chiave == "RTNG":
            return _rating(p, chi)
        raise ValueError(f"criterio di spareggio a squadre sconosciuto: {chiave!r}")


# ---------------------------------------------------------------------------
# Lo scontro diretto
# ---------------------------------------------------------------------------


def _fra_loro(p, gruppo, unita):
    """Per ogni squadra del gruppo le avversarie del gruppo incontrate, coi
    punti fatti: la media, se si sono incontrate due volte (6.1.2). I forfait
    contano nei gironi (15.2) e non nello svizzero (6.1.1)."""
    fra_loro = {}
    for chi in gruppo:
        incontrate = {}
        for voce in p.voci[chi]:
            if voce.contro in gruppo and (p.girone or voce.stato == GIOCATO):
                incontrate.setdefault(voce.contro, []).append(voce.punti[unita])
        fra_loro[chi] = {contro: sum(punti) / len(punti) for contro, punti in incontrate.items()}
    return fra_loro


def _separa(p, gruppo, unita):
    """Una passata dello scontro diretto: i sottogruppi, dal primo.

    Se si sono incontrate tutte decide la loro classifica (6.2). Se manca un
    incontro, a girone in corso non si separa nessuna; nello svizzero e' prima
    chi lo sarebbe da sola qualunque fosse l'esito degli incontri che mancano,
    e cosi' via per la seconda (6.3)."""
    fra_loro = _fra_loro(p, gruppo, unita)
    punti = {chi: sum(fra_loro[chi].values()) for chi in gruppo}
    mancano = {chi: len(gruppo) - 1 - len(fra_loro[chi]) for chi in gruppo}
    if not any(mancano.values()):
        return _divisi(gruppo, punti)
    prime, resto = [], list(gruppo)
    while not p.girone and len(resto) > 1:
        prima = max(resto, key=punti.get)
        if any(punti[chi] + mancano[chi] * p.vittoria[unita] >= punti[prima] for chi in resto if chi != prima):
            break
        prime.append([prima])
        resto.remove(prima)
    return [*prime, resto]


def _divisi(gruppo, chiavi):
    """Il gruppo diviso in sottogruppi della stessa chiave, dalla piu' alta;
    dentro ognuno resta l'ordine di prima."""
    ordinato = sorted(gruppo, key=chiavi.get, reverse=True)
    return [list(pari) for _chiave, pari in itertools.groupby(ordinato, key=chiavi.get)]


def scontro_diretto(p, gruppo, unita):
    """DE, articolo 6, con un punteggio solo: si riapplica a chi resta pari."""
    parti = _separa(p, gruppo, unita)
    if len(parti) == 1:
        return parti
    return [sotto for parte in parti for sotto in scontro_diretto(p, parte, unita)]


def scontro_diretto_esteso(p, gruppo, variante="EDE"):
    """EDE, articolo 13.3: lo scontro diretto col punteggio primario, e se non
    separa nessuna col secondario; ogni sottogruppo riparte dal primario
    (13.3.3). Due squadre ancora pari nei due punteggi si confrontano, se la
    variante lo dice, sulle scacchiere del loro incontro diretto (13.3.2)."""
    for unita in (p.primario, p.secondario):
        parti = _separa(p, gruppo, unita)
        if len(parti) > 1:
            return [sotto for parte in parti for sotto in scontro_diretto_esteso(p, parte, variante)]
    if len(gruppo) == 2 and all(_fra_loro(p, gruppo, p.primario).values()):
        for criterio in ELIMINATORIE[variante]:
            parti = _divisi(gruppo, {chi: _a_scacchiere(criterio, punti_per_scacchiera(p, chi, contro))[1] for chi, contro in (gruppo, gruppo[::-1])})
            if len(parti) > 1:
                return parti
    return [list(gruppo)]


# ---------------------------------------------------------------------------
# La classifica
# ---------------------------------------------------------------------------


def classifica_a_squadre(torneo, criteri):
    """La classifica delle squadre: i gruppi ancora pari dopo tutti i criteri,
    dal primo posto, e per ogni squadra, dal suo identificativo, il valore di
    ogni criterio, nell'ordine dei criteri. Prima il punteggio primario.

    A pari punteggio primario le ritirate vengono dopo le altre, ma soltanto
    alla fine: i loro risultati valgono per tutte. Le squadre fuori classifica
    non ci sono.

    Lo scontro diretto mostra i punti contro le squadre con cui si era ancora
    pari quando lo si e' applicato, nel punteggio da cui parte, e zero per chi
    non era pari con nessuna."""
    conto = Criteri(torneo)
    p = conto.p
    valori = {chi: [] for chi in p.squadre}
    gruppi = _divisi(list(p.squadre), {chi: totale[p.primario] for chi, totale in p.totale.items()})
    for criterio in criteri:
        chiave, modificatori = criterio.get("key", ""), criterio.get("modifiers") or {}
        if chiave == "DE" or chiave in ELIMINATORIE:
            unita = modificatori.get("score") or p.primario
            del_criterio = dict.fromkeys(valori, 0.0)
            divisi = []
            for gruppo in gruppi:
                if len(gruppo) > 1:
                    del_criterio.update({chi: sum(punti.values()) for chi, punti in _fra_loro(p, gruppo, unita).items()})
                    divisi += scontro_diretto(p, gruppo, unita) if chiave == "DE" else scontro_diretto_esteso(p, gruppo, chiave)
                else:
                    divisi.append(gruppo)
            gruppi = divisi
        else:
            di_tutte = conto.di_tutte(chiave, modificatori)
            del_criterio = {chi: valore for chi, (valore, _ordine) in di_tutte.items()}
            ordine = {chi: chiave_dell_ordine for chi, (_valore, chiave_dell_ordine) in di_tutte.items()}
            gruppi = [
                sotto
                for gruppo in gruppi
                # Il Board Count vale soltanto a parita' di punti partita (12.1).
                for sotto in ([gruppo] if chiave == "BC" and len({p.totale[chi][PUNTI_PARTITA] for chi in gruppo}) > 1 else _divisi(gruppo, ordine))
            ]
        for chi, valore in del_criterio.items():
            valori[chi].append(valore)
    return _con_le_ritirate_in_fondo(p, gruppi), valori


def _con_le_ritirate_in_fondo(p, gruppi):
    """Gli stessi gruppi con le ritirate dopo tutte le altre che hanno il loro
    stesso punteggio primario."""
    ordinati = []
    for _punti, pari in itertools.groupby(gruppi, key=lambda gruppo: p.totale[gruppo[0]][p.primario]):
        pari = list(pari)
        for ritirate in (False, True):
            divisi = ([chi for chi in gruppo if bool(p.squadre[chi].get("withdrawn")) is ritirate] for gruppo in pari)
            ordinati += [gruppo for gruppo in divisi if gruppo]
    return ordinati
