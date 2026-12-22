"""Il catalogo dei criteri di spareggio dei tornei a squadre (issue 92, seconda
parte): i nomi, le sigle, le spiegazioni e i modificatori di ognuno.

Sono quelli del C.07 dell'Handbook FIDE, in vigore dal 1 marzo 2026: gli
articoli 12 e 13, soltanto per le squadre, e quelli da 6 a 10, che le squadre
usano coi punti squadra o coi punti partita. I modificatori sono quelli
dell'elenco dei criteri che un programma approvato dalla FIDE deve avere,
Mandatory Tie-Breaks, che vengono dagli articoli 13.4 e 14.

Le funzioni hanno gli stessi nomi di quelle di tiebreak_criteria.py, che resta
il catalogo dei tornei individuali: la finestra della configurazione usa l'uno
o l'altro. I conti sono in spareggi_squadre.py.
"""

import builtins

from gironi import SVIZZERO
from squadre import PUNTI_PARTITA, PUNTI_SQUADRA
from tiebreak_criteria import LIMITE_MASSIMO, limite_del_koya
from tiebreak_criteria import MODIFIERS as MODIFICATORI_INDIVIDUALI

_ = getattr(builtins, "_", lambda s: s)

# I criteri che valgono in una sola tipologia: il Buchholz e quelli che lo
# contengono nello svizzero (nota dell'articolo 8), il Koya nei gironi (9.2).
SOLTANTO_NELLO_SVIZZERO = frozenset({"BH", "AOB", "FB", "SSSC"})
SOLTANTO_NEI_GIRONI = frozenset({"KS"})

# I tagli si escludono fra loro.
TAGLI = ("cut1", "cut2", "median1", "median2")

CRITERION_MODIFIERS = {
    "DE": ["score"],
    "PS": ["score", "cut1", "cut2"],
    "TPN": ["reverse"],
    "BH": ["score", *TAGLI],
    "AOB": ["score", "fore"],
    "FB": ["score", *TAGLI],
    "KS": ["score", "limit"],
    "ARO": list(TAGLI),
    "TPR": ["score"],
    "PTP": ["score"],
    "APRO": ["score"],
    "APPO": ["score"],
    "RTNG": ["reverse"],
    "EMMSB": ["cut1", "cut2"],
    "EMGSB": ["cut1", "cut2"],
    "EGMSB": ["cut1", "cut2"],
    "EGGSB": ["cut1", "cut2"],
    "SSSC": ["fore", "divisor"],
}

MODIFIERS = {
    "score": {
        "name": _("Punteggio"),
        "description": _("Il punteggio con cui si calcola il criterio: quello primario del torneo, che vale se non si sceglie niente, oppure sempre i punti squadra o sempre i punti partita (Articolo 13)."),
    },
    "cut1": {
        "name": "Cut-1",
        "description": _(
            "Toglie il contributo meno significativo, quello dell'avversaria con meno punti. Se la squadra ha saltato un turno per scelta sua, si toglie prima il contributo più basso di quei turni, purché non sia inferiore al meno significativo (Articoli 14.1 e 16.5)."
        ),
    },
    "cut2": {"name": "Cut-2", "description": _("Toglie i due contributi meno significativi, con le stesse regole del Cut-1 (Articolo 14.2).")},
    "median1": {"name": "Median-1", "description": _("Toglie il contributo meno significativo e il più significativo (Articolo 14.3).")},
    "median2": {"name": "Median-2", "description": _("Toglie i due contributi meno significativi e i due più significativi (Articolo 14.4).")},
    "limit": MODIFICATORI_INDIVIDUALI["limit"],
    "fore": {"name": "Fore Buchholz", "description": _("Usa il Fore Buchholz al posto del Buchholz: gli incontri dell'ultimo turno valgono come pari, e il valore si conosce prima di giocarli (Articolo 8.3).")},
    "divisor": {
        "name": _("Divisore"),
        "description": _("Il numero per cui si divide il Buchholz. Tornello lo calcola dai turni e dalle scacchiere; il regolamento del torneo ne può stabilire un altro (Articolo 13.4.2)."),
    },
    "reverse": {"name": _("Al contrario"), "description": _("Inverte l'ordine del criterio (Articoli 7.8 e 10.6).")},
}

# I tagli dei criteri che non sommano i punti delle avversarie.
_TAGLI_PROPRI = {
    "ARO": {
        "cut1": _("Toglie il rating più basso fra le avversarie (Articolo 14.1)."),
        "cut2": _("Toglie i due rating più bassi fra le avversarie (Articolo 14.2)."),
        "median1": _("Toglie il rating più basso e il più alto fra le avversarie (Articolo 14.3)."),
        "median2": _("Toglie i due rating più bassi e i due più alti fra le avversarie (Articolo 14.4)."),
    },
    "PS": {
        "cut1": _("Toglie il punteggio dopo il primo turno (Articolo 14.1)."),
        "cut2": _("Toglie i punteggi dopo i primi due turni (Articolo 14.2)."),
    },
}

_SOLO_SCACCHIERE = _("Conta le scacchiere, chiunque ci abbia giocato. I forfait valgono come le partite, e con il BYE dell'abbinamento ogni scacchiera vale una vittoria (Articolo 12).")
_ELIMINATORIA = _("Se alla fine restano pari esattamente due squadre, uguali nei punti squadra e nei punti partita, decidono le scacchiere del loro incontro diretto (Articolo 13.3.2).")

# Nell'ordine del regolamento.
CRITERIA = {
    "DE": {
        "name": _("Scontro diretto"),
        "col_header": "DE",
        "description": _(
            "Guarda soltanto gli incontri fra le squadre ancora pari, con un punteggio solo. Nello svizzero, se non si sono incontrate tutte, è prima quella che lo sarebbe qualunque fosse l'esito degli incontri che mancano, e così via per le altre (Articolo 6)."
        ),
        "formula": _("Somma dei punti fatti contro le altre squadre pari; se due squadre si sono incontrate più volte, la media di quegli incontri. Si riapplica a chi resta pari."),
    },
    "WIN": {
        "name": _("Incontri vinti"),
        "col_header": "WIN",
        "description": _("Conta i turni in cui la squadra ha avuto i punti squadra di una vittoria, anche senza giocare (Articolo 7.1)."),
        "formula": _("Numero dei turni con i punti squadra di una vittoria."),
    },
    "WON": {
        "name": _("Incontri vinti giocando"),
        "col_header": "WON",
        "description": _("Conta gli incontri vinti fra quelli giocati davvero (Articolo 7.2)."),
        "formula": _("Numero degli incontri giocati e vinti."),
    },
    "BPG": {
        "name": _("Incontri giocati col Nero"),
        "col_header": "BPG",
        "description": _("Conta gli incontri giocati col Nero in prima scacchiera, cioè quelli in cui la squadra è nominata per seconda (Articolo 7.3)."),
        "formula": _("Numero degli incontri giocati col Nero."),
    },
    "BWG": {
        "name": _("Incontri vinti col Nero"),
        "col_header": "BWG",
        "description": _("Conta gli incontri giocati e vinti col Nero in prima scacchiera (Articolo 7.4)."),
        "formula": _("Numero degli incontri vinti col Nero."),
    },
    "PS": {
        "name": _("Punteggi progressivi"),
        "col_header": "PS",
        "description": _("Premia chi fa punti presto: somma il punteggio che la squadra aveva alla fine di ogni turno (Articolo 7.5)."),
        "formula": _("Somma dei punteggi dopo ogni turno. Il Cut-1 toglie quello dopo il primo turno, il Cut-2 quelli dopo i primi due."),
    },
    "REP": {
        "name": _("Turni in cui la squadra era presente"),
        "col_header": "REP",
        "description": _("Toglie dai turni del torneo quelli che la squadra ha saltato e gli incontri persi a forfait. Il BYE dell'abbinamento non si toglie (Articolo 7.6)."),
        "formula": _("Turni del torneo meno i turni saltati e gli incontri persi a forfait."),
    },
    "STD": {
        "name": _("Punti standard"),
        "col_header": "STD",
        "description": _("Conta i turni in cui la squadra ha fatto meglio dell'avversaria, qualunque sia il valore di una vittoria (Articolo 7.7)."),
        "formula": _("Un punto per ogni turno vinto e mezzo per ogni turno pari, compresi quelli non giocati, secondo i punti ricevuti."),
    },
    "TPN": {
        "name": _("Numero della squadra"),
        "col_header": "TPN",
        "description": _("Ordina secondo il numero con cui le squadre sono state abbinate (Articolo 7.8)."),
        "formula": _("Viene prima la squadra col numero più basso."),
    },
    "BH": {
        "name": _("Buchholz"),
        "col_header": "BH",
        "description": _("Misura la forza delle avversarie incontrate, dai punti che hanno fatto nel torneo (Articolo 8.1). Un turno non giocato conta come un incontro con un'avversaria che ha gli stessi punti della squadra, entro certi limiti (Articolo 16)."),
        "formula": _("Somma dei punti finali delle avversarie."),
    },
    "AOB": {
        "name": _("Media Buchholz delle avversarie"),
        "col_header": "AOB",
        "description": _("Misura la forza delle avversarie dal loro Buchholz (Articolo 8.2)."),
        "formula": _("Media del Buchholz delle squadre con cui si è giocato."),
    },
    "FB": {
        "name": _("Fore Buchholz"),
        "col_header": "FB",
        "description": _("È il Buchholz calcolato come se tutti gli incontri dell'ultimo turno finissero pari: si conosce prima di giocarlo (Articolo 8.3)."),
        "formula": _("Somma dei punti delle avversarie, con l'ultimo turno tutto pari."),
    },
    "KS": {
        "name": _("Sistema Koya"),
        "col_header": "KS",
        "description": _("Conta i punti fatti contro le squadre migliori, quelle arrivate almeno alla metà dei punti possibili (Articolo 9.2)."),
        "formula": _("Somma dei punti fatti contro le squadre con almeno la metà dei punti possibili. Il limite si può spostare."),
    },
    "ARO": {
        "name": _("Rating medio delle avversarie"),
        "col_header": "ARO",
        "description": _("Misura la forza delle avversarie dal loro rating. Il rating di una squadra è la media Elo dei suoi giocatori più forti, tanti quante le scacchiere (Articolo 10.1)."),
        "formula": _("Media dei rating delle squadre con cui si è giocato, arrotondata all'intero."),
    },
    "TPR": {
        "name": _("Performance della squadra"),
        "col_header": "TPR",
        "description": _("È il rating che corrisponde ai risultati della squadra contro le avversarie incontrate (Articolo 10.2)."),
        "formula": _("Rating medio delle avversarie più la differenza che la tabella FIDE dà alla percentuale dei punti."),
    },
    "PTP": {
        "name": _("Performance perfetta della squadra"),
        "col_header": "PTP",
        "description": _("È il rating più basso con cui ci si aspetterebbe il punteggio fatto dalla squadra (Articolo 10.3)."),
        "formula": _("Il più basso rating per cui la somma delle probabilità della tabella FIDE arriva al punteggio fatto."),
    },
    "APRO": {
        "name": _("Performance media delle avversarie"),
        "col_header": "APRO",
        "description": _("Misura la forza delle avversarie dalla loro performance nel torneo (Articolo 10.4)."),
        "formula": _("Media delle performance delle squadre con cui si è giocato, arrotondata all'intero."),
    },
    "APPO": {
        "name": _("Performance perfetta media delle avversarie"),
        "col_header": "APPO",
        "description": _("Misura la forza delle avversarie dalla loro performance perfetta (Articolo 10.5)."),
        "formula": _("Media delle performance perfette delle squadre con cui si è giocato, arrotondata all'intero."),
    },
    "RTNG": {
        "name": _("Rating della squadra"),
        "col_header": "RTNG",
        "description": _("Ordina secondo il rating della squadra, cioè la media Elo dei suoi giocatori più forti, tanti quante le scacchiere (Articolo 10.6)."),
        "formula": _("Viene prima la squadra col rating più alto."),
    },
    "BC": {
        "name": _("Board Count"),
        "col_header": "BC",
        "description": _SOLO_SCACCHIERE + " " + _("Dà più valore ai punti delle prime scacchiere, e il numero più basso è il migliore. Vale soltanto se le squadre pari hanno gli stessi punti partita (Articolo 12.1)."),
        "formula": _("Somma, scacchiera per scacchiera, del numero della scacchiera per i punti fatti lì."),
    },
    "TBR": {
        "name": _("Risultati delle prime scacchiere"),
        "col_header": "TBR",
        "description": _SOLO_SCACCHIERE + " " + _("Confronta i punti della prima scacchiera; se sono uguali quelli della seconda, e così via (Articolo 12.2)."),
        "formula": _("Punti fatti in prima scacchiera. Due squadre con lo stesso numero possono stare in posizioni diverse, per le scacchiere seguenti."),
    },
    "BBE": {
        "name": _("Esclusione delle ultime scacchiere"),
        "col_header": "BBE",
        "description": _SOLO_SCACCHIERE + " " + _("Confronta i punti di tutte le scacchiere meno l'ultima; se sono uguali, di tutte meno le ultime due, e così via (Articolo 12.3)."),
        "formula": _("Punti fatti su tutte le scacchiere meno l'ultima. Due squadre con lo stesso numero possono stare in posizioni diverse, per le esclusioni seguenti."),
    },
    "MPvGP": {
        "name": _("Punteggio secondario"),
        "col_header": "MPvGP",
        "description": _("È l'altro punteggio: i punti partita, se la classifica è per punti squadra, e i punti squadra, se è per punti partita (Articolo 13.1)."),
        "formula": _("Totale dei punti partita, o dei punti squadra. Nella classifica ha già la sua colonna."),
    },
    "EMMSB": {
        "name": _("Sonneborn-Berger EMMSB: punti squadra per punti squadra"),
        "col_header": "EMMSB",
        "description": _("Pesa ogni risultato con la forza dell'avversaria, tutto in punti squadra (Articolo 13.2.1)."),
        "formula": _("Somma dei punti squadra finali di ogni avversaria per i punti squadra fatti contro di lei."),
    },
    "EMGSB": {
        "name": _("Sonneborn-Berger EMGSB: punti squadra per punti partita"),
        "col_header": "EMGSB",
        "description": _("Pesa ogni risultato con la forza dell'avversaria: i suoi punti squadra per i punti partita fatti contro di lei (Articolo 13.2.2)."),
        "formula": _("Somma dei punti squadra finali di ogni avversaria per i punti partita fatti contro di lei."),
    },
    "EGMSB": {
        "name": _("Sonneborn-Berger EGMSB: punti partita per punti squadra"),
        "col_header": "EGMSB",
        "description": _("Pesa ogni risultato con la forza dell'avversaria: i suoi punti partita per i punti squadra fatti contro di lei (Articolo 13.2.3)."),
        "formula": _("Somma dei punti partita finali di ogni avversaria per i punti squadra fatti contro di lei."),
    },
    "EGGSB": {
        "name": _("Sonneborn-Berger EGGSB: punti partita per punti partita"),
        "col_header": "EGGSB",
        "description": _("Pesa ogni risultato con la forza dell'avversaria, tutto in punti partita (Articolo 13.2.4)."),
        "formula": _("Somma dei punti partita finali di ogni avversaria per i punti partita fatti contro di lei."),
    },
    "EDE": {
        "name": _("Scontro diretto esteso"),
        "col_header": "EDE",
        "description": _(
            "Guarda gli incontri fra le squadre ancora pari, prima col punteggio primario e, se non separa nessuna, col secondario. A ogni gruppo più piccolo che resta pari ricomincia dal primario (Articolo 13.3)."
        ),
        "formula": _("Punti fatti contro le altre squadre pari, nel punteggio primario; poi, se serve, nel secondario."),
    },
    "EDEBT": {
        "name": _("Scontro diretto esteso EDEBT: poi Board Count e prime scacchiere"),
        "col_header": "EDEBT",
        "description": _("È lo scontro diretto esteso.") + " " + _ELIMINATORIA,
        "formula": _("Come lo scontro diretto esteso; poi il Board Count dell'incontro diretto, e poi le prime scacchiere."),
    },
    "EDEBB": {
        "name": _("Scontro diretto esteso EDEBB: poi Board Count e ultime scacchiere escluse"),
        "col_header": "EDEBB",
        "description": _("È lo scontro diretto esteso.") + " " + _ELIMINATORIA,
        "formula": _("Come lo scontro diretto esteso; poi il Board Count dell'incontro diretto, e poi l'esclusione delle ultime scacchiere."),
    },
    "EDET": {
        "name": _("Scontro diretto esteso EDET: poi prime scacchiere"),
        "col_header": "EDET",
        "description": _("È lo scontro diretto esteso.") + " " + _ELIMINATORIA,
        "formula": _("Come lo scontro diretto esteso; poi le prime scacchiere dell'incontro diretto."),
    },
    "EDEB": {
        "name": _("Scontro diretto esteso EDEB: poi ultime scacchiere escluse"),
        "col_header": "EDEB",
        "description": _("È lo scontro diretto esteso.") + " " + _ELIMINATORIA,
        "formula": _("Come lo scontro diretto esteso; poi l'esclusione delle ultime scacchiere dell'incontro diretto."),
    },
    "SSSC": {
        "name": _("Punteggio e forza del calendario"),
        "col_header": "SSSC",
        "description": _("Mette insieme il punteggio secondario della squadra e la forza delle avversarie incontrate (Articolo 13.4)."),
        "formula": _(
            "Punteggio secondario più il Buchholz sul punteggio primario diviso un numero: il primario più alto possibile nel torneo diviso il secondario più alto di un incontro, senza decimali. Se viene zero, Tornello usa uno."
        ),
    },
}


def descrizione_del_modificatore(criterion_key, modificatore, tipologia=SVIZZERO):
    """Che cosa fa un modificatore su un criterio. Nei gironi non ci sono
    turni saltati per scelta (articolo 15.2)."""
    sua = _TAGLI_PROPRI.get(criterion_key, {}).get(modificatore)
    if sua:
        return sua
    if modificatore == "cut1" and tipologia != SVIZZERO:
        return _("Toglie il contributo meno significativo, quello dell'avversaria con meno punti (Articolo 14.1).")
    return MODIFIERS[modificatore]["description"]


def _nota_dei_gironi(criterion_key):
    """Che cosa cambia nei gironi all'italiana per un criterio, o None."""
    if criterion_key == "DE" or criterion_key.startswith("EDE"):
        return _("I forfait contano come incontri. Finché fra le squadre pari manca un incontro, non ne separa nessuna (Articoli 6.2 e 15.2).")
    if criterion_key in ("WON", "BPG", "BWG"):
        return _("Una vittoria a forfait conta come un incontro giocato, una sconfitta a forfait no (Articolo 15.2).")
    if criterion_key.endswith("SB"):
        return _("I forfait contano come incontri, il riposo non conta, e un'avversaria incontrata due volte si conta due volte (Articoli 4.4 e 15.2).")
    if criterion_key in ("BC", "TBR", "BBE"):
        return _("Il turno di riposo non dà punti alle scacchiere.")
    if criterion_key == "TPN":
        return _("È il numero avuto al sorteggio.")
    return None


def vale_per(criterion_key, tipologia):
    """Vero se il criterio c'e', e si puo' usare in un torneo a squadre di
    questa tipologia. Una chiave sconosciuta, o soltanto degli individuali,
    non vale."""
    return criterion_key in CRITERIA and criterion_key not in (SOLTANTO_NEI_GIRONI if tipologia == SVIZZERO else SOLTANTO_NELLO_SVIZZERO)


def get_all_criteria_keys(tipologia=SVIZZERO):
    """Le chiavi dei criteri di una tipologia, nell'ordine del regolamento."""
    return [chiave for chiave in CRITERIA if vale_per(chiave, tipologia)]


def get_default_tiebreaks(tipologia=SVIZZERO):
    """La catena di partenza, uguale nelle due tipologie: come il Campionato
    italiano a squadre, punteggio secondario, scontro diretto esteso e
    Sonneborn-Berger EMGSB (decisione di Gabriele del 22 dicembre 2026)."""
    return [{"key": chiave, "modifiers": {}} for chiave in ("MPvGP", "EDE", "EMGSB")]


def get_supported_modifiers(criterion_key):
    return list(CRITERION_MODIFIERS.get(criterion_key, []))


def nome_del_riferimento(modifiers):
    """Il punteggio scelto per un criterio, a parole; None se e' il
    primario."""
    return {PUNTI_SQUADRA: _("punti squadra"), PUNTI_PARTITA: _("punti partita")}.get((modifiers or {}).get("score"))


def _attivi(criterion_key, modifiers):
    """I modificatori accesi di un criterio, fra quelli che ammette."""
    return [m for m in CRITERION_MODIFIERS.get(criterion_key, []) if (modifiers or {}).get(m)]


def get_criterion_display_name(criterion_key, active_modifiers=None):
    """Il nome di un criterio coi modificatori accesi: Buchholz in punti
    partita [Cut-1]. Nessun nome ha una virgola, che separa i criteri di un
    elenco."""
    info = CRITERIA.get(criterion_key)
    if not info:
        return criterion_key
    nome = info["name"]
    fra_parentesi = []
    for modificatore in _attivi(criterion_key, active_modifiers):
        if modificatore == "score":
            nome = _("{nome} in {punteggio}").format(nome=nome, punteggio=nome_del_riferimento(active_modifiers))
        elif modificatore == "limit":
            fra_parentesi.append(_("limite 50% {limite:+.1f}").format(limite=limite_del_koya(active_modifiers)))
        elif modificatore == "divisor":
            fra_parentesi.append(_("divisore {numero}").format(numero=active_modifiers["divisor"]))
        elif modificatore == "reverse":
            fra_parentesi.append(_("al contrario"))
        else:
            fra_parentesi.append(MODIFIERS[modificatore]["name"])
    return nome + (f" [{', '.join(fra_parentesi)}]" if fra_parentesi else "")


def get_column_header(criterion_key, active_modifiers=None):
    """La sigla di una colonna: BH, BH-C1, e col punteggio scelto BH:GP-C1,
    che la FIDE scrive MP e GP."""
    info = CRITERIA.get(criterion_key)
    if not info:
        return criterion_key
    sigle = {"cut1": "-C1", "cut2": "-C2", "median1": "-M1", "median2": "-M2", "fore": "-F", "reverse": "-R"}
    sigla = info["col_header"]
    for modificatore in _attivi(criterion_key, active_modifiers):
        if modificatore == "score":
            sigla += {PUNTI_SQUADRA: ":MP", PUNTI_PARTITA: ":GP"}.get(active_modifiers["score"], "")
        elif modificatore == "limit":
            sigla += f"{limite_del_koya(active_modifiers):+.1f}"
        elif modificatore == "divisor":
            sigla += f"-K{active_modifiers['divisor']}"
        else:
            sigla += sigle[modificatore]
    return sigla


def intestazioni_delle_colonne(criteri):
    """Le sigle di una catena, tutte diverse: un criterio che torna, come lo
    scontro diretto (articolo 4.3), prende il numero, EDE e poi EDE-2."""
    viste = {}
    intestazioni = []
    for criterio in criteri:
        sigla = get_column_header(criterio.get("key", ""), criterio.get("modifiers"))
        viste[sigla] = viste.get(sigla, 0) + 1
        intestazioni.append(sigla if viste[sigla] == 1 else f"{sigla}-{viste[sigla]}")
    return intestazioni


def get_criterion_explanation(criterion_key, active_modifiers=None, tipologia=SVIZZERO):
    """La spiegazione di un criterio, con la sigla della colonna, la formula e
    lo stato dei modificatori."""
    info = CRITERIA.get(criterion_key)
    if not info:
        return _("Criterio non riconosciuto.")
    if criterion_key == "MPvGP":
        # La sua colonna e' quella dell'altro punteggio.
        sigla = _("Colonna nella classifica: {partita}, o {squadra} se il punteggio primario sono i punti partita").format(partita=_("PPar"), squadra=_("PSq"))
    else:
        sigla = _("Sigla nella classifica: {sigla}").format(sigla=get_column_header(criterion_key, active_modifiers))
    righe = [
        info["name"],
        sigla,
        "",
        _("Descrizione:"),
        info["description"],
        "",
        _("Formula di calcolo:"),
        info["formula"],
    ]
    nota = None if tipologia == SVIZZERO else _nota_dei_gironi(criterion_key)
    if nota:
        righe += ["", _("Nei gironi all'italiana:"), nota]
    righe.append("")
    ammessi = get_supported_modifiers(criterion_key)
    if not ammessi:
        return "\n".join([*righe, _("Questo criterio non supporta modificatori.")])
    righe.append(_("Modificatori applicabili:"))
    accesi = _attivi(criterion_key, active_modifiers)
    for modificatore in ammessi:
        if modificatore == "score":
            stato = nome_del_riferimento(active_modifiers) or _("quello primario")
        elif modificatore == "limit":
            stato = f"50% {limite_del_koya(active_modifiers):+.1f}"
        elif modificatore == "divisor":
            stato = str(active_modifiers["divisor"]) if modificatore in accesi else _("quello calcolato")
        else:
            stato = _("ATTIVO") if modificatore in accesi else _("disattivo")
        righe.append(f"  • {MODIFIERS[modificatore]['name']} ({stato}): {descrizione_del_modificatore(criterion_key, modificatore, tipologia)}")
    return "\n".join(righe)


def catena_valida(criteri, tipologia):
    """Le voci di una catena che valgono in questa tipologia, coi soli
    modificatori che il criterio ammette: un file scritto a mano puo' averne
    altri. Se non ne resta nessuna, la catena di partenza; una catena che
    l'arbitro ha svuotato resta vuota, e valgono soltanto i punti."""
    if criteri == []:
        return []
    valide = []
    for voce in criteri or []:
        if not isinstance(voce, dict) or not vale_per(voce.get("key"), tipologia):
            continue
        modificatori = voce.get("modifiers") or {}
        valide.append({"key": voce["key"], "modifiers": {m: modificatori[m] for m in modificatori if m in CRITERION_MODIFIERS.get(voce["key"], []) and _valore_valido(m, modificatori[m])}})
    return valide or get_default_tiebreaks(tipologia)


def _valore_valido(modificatore, valore):
    if modificatore == "score":
        return valore in (PUNTI_SQUADRA, PUNTI_PARTITA)
    if modificatore == "divisor":
        return type(valore) is int and valore > 0
    if modificatore == "limit":
        return isinstance(valore, (int, float)) and 0 < abs(valore) <= LIMITE_MASSIMO
    return valore is True
