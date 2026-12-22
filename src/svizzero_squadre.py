"""Il motore svizzero a squadre (issue 92, tappa 13).

E' il C.04.6 dell'Handbook FIDE, Swiss Team Pairing System, in vigore dal 1
febbraio 2026: i numeri fra parentesi sono i suoi articoli. bbpPairings, il
motore degli svizzeri individuali, segue il sistema olandese e non sa farlo.

Il motore non conosce i tornei di Tornello: riceve le squadre da abbinare, con
i punti e la storia che servono, e risponde con le coppie e il bye. Le stesse
regole dei colori le usa la composizione a mano.

L'abbinamento va dal gruppo di punteggio piu' alto al piu' basso. Ogni scelta,
quali squadre salgono da un gruppo di sotto e chi gioca con chi, e' un
accoppiamento perfetto di peso massimo, accoppiamento.py: i criteri del
regolamento, dal piu' importante, sono le cifre del peso, ognuna in una base
piu' grande di quanto possa valere. Anche l'ordine lessicografico degli
articoli 3.5 e 3.6 e' fatto di cifre, e quindi la scelta e' quella del
regolamento e non un'approssimazione.
"""

from dataclasses import dataclass, field

from accoppiamento import accoppia

BIANCO, NERO = "w", "b"
TIPO_A, TIPO_B, NESSUNA = "A", "B", "none"


@dataclass
class Squadra:
    """Una squadra da abbinare.

    numero e' il suo TPN; colori sono quelli in prima scacchiera degli
    incontri giocati davvero, dal primo, BIANCO o NERO; avversarie i numeri di quelle
    con cui ha giocato: un incontro finito a forfait si puo' ripetere. bye e'
    falso se ha gia' avuto il bye dell'abbinamento o ha vinto un incontro a
    forfait (C2). floater dice se nel turno prima ha giocato con una squadra
    di un altro punteggio (1.5)."""

    numero: int
    primario: float = 0
    secondario: float = 0
    colori: tuple = ()
    avversarie: frozenset = field(default_factory=frozenset)
    bye: bool = True
    floater: bool = False

    def __post_init__(self):
        self.colori = tuple(self.colori)
        if not set(self.colori) <= {BIANCO, NERO}:
            raise ValueError(f"colori che il motore non conosce: {self.colori}")


@dataclass
class Abbinamento:
    """Le coppie di un turno, il Bianco per primo, nell'ordine dei tavoli, e
    chi ha il bye, o None."""

    coppie: list
    bye: int | None = None


# ---------------------------------------------------------------------------
# I colori
# ---------------------------------------------------------------------------


def differenza(squadra):
    """La differenza di colore (1.6.2): i Bianchi meno i Neri."""
    return squadra.colori.count(BIANCO) - squadra.colori.count(NERO)


def preferenza(squadra, tipo=TIPO_A, ultimo_turno=False):
    """La preferenza di colore di una squadra (1.7): il colore, o None, e se
    e' forte. Quella del tipo A e' una sola, e qui e' forte."""
    if tipo == NESSUNA or not squadra.colori:
        return None, False
    scarto = differenza(squadra)
    ultimi_due = squadra.colori[-2:]
    if scarto < -1 or (scarto in (0, -1) and ultimi_due == (NERO, NERO)):
        return BIANCO, True
    if scarto > 1 or (scarto in (0, 1) and ultimi_due == (BIANCO, BIANCO)):
        return NERO, True
    if tipo == TIPO_B:
        if scarto:
            return (BIANCO if scarto < 0 else NERO), False
        if not ultimo_turno:
            return _opposto(squadra.colori[-1]), False
    return None, False


def _opposto(colore):
    return NERO if colore == BIANCO else BIANCO


def _rango(squadra):
    """L'ordine della prima squadra (4.2): primario, secondario, numero."""
    return -squadra.primario, -squadra.secondario, squadra.numero


def colori_della_coppia(una, altra, colore_iniziale=BIANCO, tipo=TIPO_A, ultimo_turno=False):
    """Chi ha il Bianco in prima scacchiera (4.3): la coppia, col Bianco per
    primo."""
    prima, seconda = sorted((una, altra), key=_rango)
    colore = _colore_della_prima(prima, seconda, colore_iniziale, tipo, ultimo_turno)
    return (prima, seconda) if colore == BIANCO else (seconda, prima)


def _colore_della_prima(prima, seconda, colore_iniziale, tipo, ultimo_turno):
    if not prima.colori and not seconda.colori:  # 4.3.1
        return colore_iniziale if prima.numero % 2 else _opposto(colore_iniziale)
    (sua, forte), (dell_altra, forte_l_altra) = (preferenza(s, tipo, ultimo_turno) for s in (prima, seconda))
    if sua != dell_altra:  # 4.3.2 e 4.3.3
        return sua or _opposto(dell_altra)
    if sua and forte != forte_l_altra:  # 4.3.4
        return sua if forte else _opposto(dell_altra)
    if differenza(prima) != differenza(seconda):  # 4.3.5
        return BIANCO if differenza(prima) < differenza(seconda) else NERO
    # 4.3.6: i turni non giocati si saltano, dall'ultimo all'indietro.
    for suo, altro in zip(reversed(prima.colori), reversed(seconda.colori), strict=False):
        if suo != altro:
            return altro
    if sua:  # 4.3.7
        return sua
    return _opposto(prima.colori[-1]) if prima.colori else seconda.colori[-1]  # 4.3.8 e 4.3.9


# ---------------------------------------------------------------------------
# L'abbinamento
# ---------------------------------------------------------------------------


class _Peso:
    """Il peso di una coppia, composto criterio dopo criterio, dal piu'
    importante. Ogni criterio conta al massimo quanto dice tetto in tutto
    l'accoppiamento, e il seguente sta nelle cifre sotto."""

    def __init__(self):
        self.criteri = []

    def meno(self, conta, tetto):
        """Il criterio vuole meno coppie, o squadre, per cui conta risponde
        un numero."""
        self.criteri.append((conta, tetto + 1, -1))

    def piu(self, conta, tetto):
        self.criteri.append((conta, tetto + 1, 1))

    def di(self, una, altra):
        peso = 0
        for conta, base, verso in self.criteri:
            peso = peso * base + verso * conta(una, altra)
        return peso


def _coppie_possibili(squadre):
    """Le coppie che non si sono gia' incontrate (C1), per posto."""
    return [(i, j) for i, una in enumerate(squadre) for j in range(i + 1, len(squadre)) if squadre[j].numero not in una.avversarie]


def _accoppia(squadre, peso):
    """Le coppie dell'accoppiamento migliore, o None."""
    compagni = accoppia(len(squadre), {(i, j): peso.di(squadre[i], squadre[j]) for i, j in _coppie_possibili(squadre)})
    return compagni and [(squadre[i], squadre[j]) for i, j in enumerate(compagni) if i < j]


def _si_abbinano(squadre):
    """Vero se tutte queste squadre si possono dividere in coppie (C1)."""
    return accoppia(len(squadre), dict.fromkeys(_coppie_possibili(squadre), 0)) is not None


def _chi_ha_il_bye(squadre):
    """La squadra del bye (3.4): fra quelle che possono averlo (C2) e che
    lasciano abbinabili tutte le altre, la piu' bassa di punteggio, poi quella
    con piu' incontri giocati, poi quella col numero piu' alto. None se non
    ce n'e' nessuna."""
    candidate = sorted((s for s in squadre if s.bye), key=lambda s: (s.primario, -len(s.colori), -s.numero))
    return next((s for s in candidate if _si_abbinano([altra for altra in squadre if altra is not s])), None)


def _chi_sale(gruppo, altre, conta_i_floater):
    """Le squadre che salgono nel gruppo di testa (3.5).

    Si accoppiano tutte le squadre che restano, e cosi' un abbinamento per
    quelle di sotto c'e' di sicuro (C3). Salgono quelle accoppiate con una del
    gruppo: poche (C4), e del punteggio piu' alto (C5); dal gruppo seguente
    devono restare meno coppie possibili con quelli piu' in basso, perche' sono
    quelle che dovranno salire dopo (C6); poi contano meno quelle che erano
    gia' floater (C7), e infine l'ordine degli articoli 3.5.3 e 3.5.4."""
    if len(gruppo) % 2 == 0 and _si_abbinano(gruppo) and _si_abbinano(altre):
        return []
    tutte = gruppo + altre
    quante = len(tutte)
    di_testa = gruppo[0].primario
    livelli = sorted({s.primario for s in altre})
    seguente = livelli[-1]
    ordine = {s.numero: posto for posto, s in enumerate(sorted(altre, key=lambda s: (-s.primario, s.numero)))}

    def sale(una, altra):
        """La squadra di sotto, se la coppia ne ha una del gruppo e una
        no."""
        if (una.primario == di_testa) == (altra.primario == di_testa):
            return None
        return altra if una.primario == di_testa else una

    peso = _Peso()
    peso.meno(lambda una, altra: sale(una, altra) is not None, quante)
    for livello in livelli:
        peso.meno(lambda una, altra, livello=livello: (s := sale(una, altra)) is not None and s.primario == livello, quante)
    peso.meno(lambda una, altra: seguente in (una.primario, altra.primario) and min(una.primario, altra.primario) < seguente, quante)
    if conta_i_floater:
        peso.meno(lambda una, altra: (s := sale(una, altra)) is not None and s.floater, quante)
    # Chi viene prima nell'ordine vale piu' di tutte quelle dopo insieme.
    peso.piu(lambda una, altra: 0 if (s := sale(una, altra)) is None else 1 << (len(altre) - 1 - ordine[s.numero]), 1 << len(altre))
    coppie = _accoppia(tutte, peso)
    return [s for coppia in coppie if (s := sale(*coppia)) is not None]


def _abbina_il_gruppo(gruppo, saliti, preferenze, conta_i_floater):
    """Le coppie di un gruppo con quelle salite (3.6): meno preferenze di
    colore non rispettate (C8), meno forti (C9), meno avversarie di chi e'
    salito che erano gia' floater (C10), e poi la prima nell'ordine degli
    articoli 3.6.2 e 3.6.3."""
    squadre = sorted(gruppo + saliti, key=lambda s: s.numero)
    quante = len(squadre)
    di_sotto = {s.numero for s in saliti}

    def scontente(una, altra):
        (colore, _forte), (dell_altra, _forte_l_altra) = preferenze[una.numero], preferenze[altra.numero]
        return colore is not None and colore == dell_altra

    def scontente_forti(una, altra):
        return scontente(una, altra) and preferenze[una.numero][1] and preferenze[altra.numero][1]

    def contro_un_floater(una, altra):
        return (una.numero in di_sotto and altra.floater) + (altra.numero in di_sotto and una.floater)

    def i_criteri():
        peso = _Peso()
        peso.meno(scontente, quante)
        peso.meno(scontente_forti, quante)
        if conta_i_floater:
            peso.meno(contro_un_floater, quante)
        return peso

    # L'identificativo di un abbinamento sono i numeri piu' piccoli di ogni
    # coppia, in ordine, e poi quelli delle loro avversarie nello stesso
    # ordine. Prima si trovano i piu' piccoli: il primo elenco possibile e'
    # quello che prende le squadre appena puo'.
    posto = {s.numero: n for n, s in enumerate(squadre)}
    peso = i_criteri()
    peso.piu(lambda una, altra: 1 << (quante - 1 - min(posto[una.numero], posto[altra.numero])), 1 << quante)
    prime = sorted(min(posto[una.numero], posto[altra.numero]) for una, altra in _accoppia(squadre, peso))
    # Poi le avversarie: quella della prima coppia pesa piu' di tutte le altre.
    cifra = {n: len(prime) - 1 - i for i, n in enumerate(prime)}
    peso = i_criteri()
    peso.meno(lambda una, altra: max(posto[una.numero], posto[altra.numero]) * quante ** cifra[min(posto[una.numero], posto[altra.numero])], quante ** len(prime))
    possibili = {}
    for i, j in _coppie_possibili(squadre):
        if i in cifra and j not in cifra:
            possibili[i, j] = peso.di(squadre[i], squadre[j])
    compagni = accoppia(quante, possibili)
    return [(squadre[i], squadre[compagni[i]]) for i in prime]


def abbina(squadre, turno, turni, colore_iniziale=BIANCO, tipo=TIPO_A):
    """L'abbinamento di un turno, o None se non ce n'e' uno completo: allora
    decide l'arbitro (3.3.3).

    turno e turni servono ai criteri che cambiano alla fine del torneo: negli
    ultimi due turni non contano i floater (C7 e C10), e all'ultimo la
    preferenza lieve del tipo B vuole una differenza di colore."""
    squadre = sorted(squadre, key=lambda s: s.numero)
    bye = None
    if len(squadre) % 2:
        bye = _chi_ha_il_bye(squadre)
        if bye is None:
            return None
        squadre.remove(bye)
    elif not _si_abbinano(squadre):
        return None
    ultimo, conta_i_floater = turno >= turni, turno <= turni - 2
    preferenze = {s.numero: preferenza(s, tipo, ultimo) for s in squadre}
    restano, coppie = squadre, []
    while restano:
        punti = max(s.primario for s in restano)
        gruppo, altre = [s for s in restano if s.primario == punti], [s for s in restano if s.primario != punti]
        saliti = _chi_sale(gruppo, altre, conta_i_floater)
        coppie += _abbina_il_gruppo(gruppo, saliti, preferenze, conta_i_floater)
        abbinate = {s.numero for s in gruppo + saliti}
        restano = [s for s in restano if s.numero not in abbinate]
    coppie.sort(key=lambda coppia: ordine_del_tavolo(*coppia))
    colorate = [colori_della_coppia(una, altra, colore_iniziale, tipo, ultimo) for una, altra in coppie]
    return Abbinamento([(bianca.numero, nera.numero) for bianca, nera in colorate], bye and bye.numero)


def ordine_del_tavolo(una, altra):
    """L'ordine dei tavoli (C.04.2, 3.6): il punteggio della migliore della
    coppia, la somma dei due, e il numero della migliore. Il punteggio
    secondario qui non conta."""
    prima, seconda = sorted((una, altra), key=lambda s: (-s.primario, s.numero))
    return -prima.primario, -(prima.primario + seconda.primario), prima.numero
