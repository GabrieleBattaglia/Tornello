# Prove del motore svizzero a squadre, tappa 13 della issue 92: il C.04.6 sul
# torneo di Mario Held e contro una ricerca completa.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Due confronti con qualcosa che non e' il motore.

Il torneo e' quello svolto da Mario Held in Mastering the Team Pairing System
(FIDE, 2026): 16 squadre, 13 al primo turno, e 9 turni, con assenze, un
incontro a forfait e i bye. Il documento da' le coppie, i colori, l'ordine dei
tavoli e i risultati, e il motore deve rifarli tutti, con la sola differenza
spiegata accanto ai dati.

La ricerca completa applica gli articoli alla lettera: prova tutti gli insiemi
di squadre che possono salire e tutti gli abbinamenti di un gruppo, e tiene il
migliore. E' lenta, e va soltanto per tornei piccoli."""

import functools
import itertools
import random
import time

import pytest

import svizzero_squadre as modulo
from svizzero_squadre import BIANCO, NERO, Squadra, abbina, colori_della_coppia, preferenza

# ---------------------------------------------------------------------------
# Il torneo di Held
# ---------------------------------------------------------------------------

# Per ogni turno gli incontri nell'ordine dei tavoli, il Bianco per primo, coi
# suoi punti partita, su quattro; il bye; chi e' assente, coi punti squadra e
# partita che riceve. Al turno 4 la 8 non si presenta contro la 15. Il primo
# turno ha i numeri delle 13 squadre iscritte allora.
# Una differenza sola dal documento: al turno 8 la sua tabella mette 2-11 prima
# di 3-5, ma le prime della coppia hanno tutte e due 10 punti, e la somma e' 17
# contro 18. L'ordine del C.04.2, articolo 3.6, che il documento stesso
# riporta e segue negli altri turni, vuole 3-5 per prima.
TURNI = [
    ([(1, 7, 3), (8, 2, 1.5), (3, 9, 2), (10, 4, 1), (5, 11, 2.5), (12, 6, 0.5)], 13, {}),
    ([(4, 1, 1.5), (2, 5, 2), (6, 3, 1), (9, 14, 3), (10, 16, 4), (7, 12, 2.5), (13, 8, 2), (15, 11, 1.5)], None, {}),
    ([(1, 2, 2), (3, 9, 3), (5, 10, 1), (11, 6, 2), (8, 4, 1.5), (12, 14, 3.5), (16, 13, 1)], 15, {7: (1, 2)}),
    ([(1, 3, 2), (10, 2, 1), (4, 5, 2), (6, 12, 2.5), (7, 11, 2), (13, 9, 2), (8, 15, None), (14, 16, 2.5)], None, {}),
    ([(2, 3, 2), (6, 1, 1.5), (4, 10, 3), (9, 5, 2), (13, 7, 1), (14, 15, 2), (12, 16, 1.5)], 8, {11: (1, 2)}),
    ([(5, 1, 2), (2, 4, 2.5), (3, 7, 3), (10, 6, 2), (11, 9, 2.5), (14, 13, 3), (12, 15, 3), (16, 8, 0.5)], None, {}),
    ([(1, 11, 3.5), (4, 3, 2), (6, 2, 2), (5, 14, 3), (7, 10, 1.5), (9, 8, 2), (13, 12, 2), (15, 16, 2)], None, {}),
    ([(10, 1, 2), (3, 5, 2.5), (2, 11, 3), (6, 4, 2), (14, 7, 1), (8, 12, 2.5), (16, 9, 1), (15, 13, 2)], None, {}),
    ([(9, 1, 1.5), (7, 2, 1), (8, 3, 2), (11, 10, 2), (12, 4, 0.5), (5, 15, 3), (14, 6, 1.5)], 13, {16: (0, 0)}),
]
# Dal turno 2 le squadre sono 16, e queste sono le vecchie coi numeri nuovi.
NUMERI_NUOVI = {**{n: n for n in range(1, 9)}, 9: 10, 10: 11, 11: 13, 12: 15, 13: 16}
NUOVE = (9, 12, 14)
# I punti alla fine, squadra e partita, per numero.
FINALI = {1: (14, 22), 2: (14, 22), 3: (13, 21.5), 4: (11, 21), 5: (10, 19), 6: (10, 19), 7: (8, 17), 8: (8, 17), 9: (8, 18), 10: (10, 19.5), 11: (8, 15.5), 12: (6, 17), 13: (7, 16.5), 14: (6, 14.5), 15: (6, 16), 16: (4, 10.5)}


def _registra(squadre, incontri, bye, assenti):
    """I risultati di un turno: punti, colori, avversarie, floater."""
    prima = {n: s.primario for n, s in squadre.items()}
    for s in squadre.values():
        s.floater = False
    for bianca, nera, punti in incontri:
        due = squadre[bianca], squadre[nera]
        if punti is None:
            # Vince la seconda, a forfait: niente colori, e niente piu' bye.
            due[1].primario += 2
            due[1].secondario += 4
            due[1].bye = False
            continue
        for s, contro, colore, fatti in ((due[0], nera, BIANCO, punti), (due[1], bianca, NERO, 4 - punti)):
            s.primario += 2 if fatti > 2 else 1 if fatti == 2 else 0
            s.secondario += fatti
            s.colori += (colore,)
            s.avversarie |= {contro}
            s.floater = prima[s.numero] != prima[contro]
    if bye:
        assenti = {**assenti, bye: (1, 2)}
        squadre[bye].bye = False
    for n, (primario, secondario) in assenti.items():
        squadre[n].primario += primario
        squadre[n].secondario += secondario


def test_i_nove_turni_di_held():
    squadre = {n: Squadra(n) for n in range(1, 14)}
    for turno, (incontri, bye, assenti) in enumerate(TURNI, 1):
        if turno == 2:
            squadre = {NUMERI_NUOVI[n]: s for n, s in squadre.items()}
            for n, s in squadre.items():
                s.numero = n
                s.avversarie = frozenset(NUMERI_NUOVI[altra] for altra in s.avversarie)
            squadre.update({n: Squadra(n, 1, 2) for n in NUOVE})
        in_gara = [s for n, s in squadre.items() if n not in assenti]
        trovato = abbina(in_gara, turno, 9)
        assert (trovato.coppie, trovato.bye) == ([(bianca, nera) for bianca, nera, _punti in incontri], bye), f"turno {turno}"
        _registra(squadre, incontri, bye, assenti)
    assert {n: (s.primario, s.secondario) for n, s in squadre.items()} == FINALI


# ---------------------------------------------------------------------------
# La ricerca completa
# ---------------------------------------------------------------------------


def tutti_gli_abbinamenti(numeri, legale):
    """Ogni modo di dividere in coppie, il numero piu' piccolo per primo."""
    if not numeri:
        yield []
        return
    primo, *altri = numeri
    for altro in altri:
        if legale(primo, altro):
            for resto in tutti_gli_abbinamenti([n for n in altri if n != altro], legale):
                yield [(primo, altro), *resto]


def ricerca_completa(squadre, turno, turni, colore_iniziale, tipo):
    """L'abbinamento del C.04.6, provandoli tutti: le coppie senza ordine e
    senza colori, e il bye; None se non c'e'."""
    di = {s.numero: s for s in squadre}
    ultimi_due = turno > turni - 2

    def legale(a, b):
        return b not in di[a].avversarie

    @functools.cache
    def si_abbina(numeri):
        return next(tutti_gli_abbinamenti(sorted(numeri), legale), None) is not None

    def quelle_che_salgono(testa, altre):
        """3.5.2: gli insiemi che rispettano C4 e C5, con C1 e C3."""
        for quante in range(len(altre) + 1):
            buoni = [u for u in itertools.combinations(altre, quante) if si_abbina(frozenset(testa) | set(u)) and si_abbina(frozenset(altre) - set(u))]
            if buoni:
                migliori = max(sorted(di[n].primario for n in u) for u in buoni)
                return [u for u in buoni if sorted(di[n].primario for n in u) == migliori]
        raise AssertionError("un insieme c'e' sempre")

    def in_ordine(numeri):
        """3.5.3: dal punteggio piu' alto, e poi dal numero piu' basso."""
        return sorted(numeri, key=lambda n: (-di[n].primario, n))

    restano = set(di)
    bye = None
    if len(restano) % 2:
        possibili = [n for n in restano if di[n].bye and si_abbina(frozenset(restano) - {n})]
        if not possibili:
            return None
        bye = min(possibili, key=lambda n: (di[n].primario, -len(di[n].colori), -n))
        restano.remove(bye)
    elif not si_abbina(frozenset(restano)):
        return None
    coppie = []
    while restano:
        punti = max(di[n].primario for n in restano)
        testa = [n for n in restano if di[n].primario == punti]
        altre = [n for n in restano if di[n].primario < punti]

        def del_gruppo_seguente(u, altre=altre):
            """C6: quante ne servono al gruppo seguente, se non e' vuoto."""
            dopo = max((di[n].primario for n in altre), default=None)
            seguente = [n for n in altre if di[n].primario == dopo and n not in u]
            if not seguente:
                return 0
            return len(quelle_che_salgono(seguente, [n for n in altre if di[n].primario != dopo and n not in u])[0])

        saliti = min(quelle_che_salgono(testa, altre), key=lambda u: (del_gruppo_seguente(u), 0 if ultimi_due else sum(di[n].floater for n in u), in_ordine(u)))

        def giudizio(abbinamento, saliti=saliti):
            """C8, C9 e C10, coi colori assegnati davvero, e l'identificativo
            del 3.6.2."""
            scontente = forti = floater = 0
            for a, b in abbinamento:
                bianca, nera = colori_della_coppia(di[a], di[b], colore_iniziale, tipo, turno == turni)
                for s, avuto in ((bianca, BIANCO), (nera, NERO)):
                    voluto, forte = preferenza(s, tipo, turno == turni)
                    scontente += voluto not in (None, avuto)
                    forti += voluto not in (None, avuto) and forte
                floater += (a in saliti and di[b].floater) + (b in saliti and di[a].floater)
            coppie = sorted(abbinamento)
            return scontente, forti, 0 if ultimi_due else floater, [a for a, _b in coppie], [b for _a, b in coppie]

        coppie += min(tutti_gli_abbinamenti(sorted([*testa, *saliti]), legale), key=giudizio)
        restano -= {*testa, *saliti}
    return {frozenset(c) for c in coppie}, bye


def _gioca_a_caso(caso, squadre, trovato, forfait):
    prima = {s.numero: s.primario for s in squadre}
    di = {s.numero: s for s in squadre}
    for s in squadre:
        s.floater = False
    for bianca, nera in trovato.coppie:
        if caso.random() < forfait:
            di[bianca].primario += 2
            di[bianca].bye = False
            continue
        punti = caso.choice([0, 0.5, 1, 1.5, 2, 2, 2.5, 3, 3.5, 4])
        for n, contro, colore, fatti in ((bianca, nera, BIANCO, punti), (nera, bianca, NERO, 4 - punti)):
            s = di[n]
            s.primario += 2 if fatti > 2 else 1 if fatti == 2 else 0
            s.secondario += fatti
            s.colori += (colore,)
            s.avversarie |= {contro}
            s.floater = prima[n] != prima[contro]
    if trovato.bye:
        di[trovato.bye].primario += 1
        di[trovato.bye].bye = False


@pytest.mark.parametrize("tipo", ["A", "B", "none"])
@pytest.mark.parametrize("seme", range(8))
def test_come_la_ricerca_completa(seme, tipo):
    """Tornei piccoli, alcuni corti, dove gli ultimi due turni hanno i loro
    criteri, e altri lunghi fino a quando le coppie finiscono, coi gruppi che
    non si abbinano da soli."""
    caso = random.Random(f"{seme} {tipo}")
    esauriti = 0
    for _torneo in range(12):
        quante = caso.choice([4, 5, 6, 7, 8, 9])
        turni = caso.choice([3, 4, 5, quante - 1, quante + 1])
        colore = caso.choice([BIANCO, NERO])
        squadre = [Squadra(n) for n in range(1, quante + 1)]
        for turno in range(1, turni + 1):
            in_gara = [s for s in squadre if turno == 1 or caso.random() > 0.05]
            trovato = abbina(in_gara, turno, turni, colore, tipo)
            atteso = ricerca_completa(in_gara, turno, turni, colore, tipo)
            assert (trovato and ({frozenset(c) for c in trovato.coppie}, trovato.bye)) == atteso, f"turno {turno} di {quante}"
            if trovato is None:
                esauriti += 1
                break
            _gioca_a_caso(caso, squadre, trovato, forfait=0.08)
    assert esauriti


# ---------------------------------------------------------------------------
# I colori, articolo per articolo
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("colori", "tipo_a", "tipo_b", "all_ultimo"),
    [
        ("", None, None, None),
        ("w", None, "b lieve", "b lieve"),
        ("ww", "b", "b forte", "b forte"),
        ("wb", None, "w lieve", None),
        ("wbb", "w", "w forte", "w forte"),
        ("bbw", None, "w lieve", "w lieve"),
        ("wwb", None, "b lieve", "b lieve"),
        ("wwbb", "w", "w forte", "w forte"),
        ("bwbw", None, "b lieve", None),
        ("wwwbb", None, "b lieve", "b lieve"),
        ("bbbw", "w", "w forte", "w forte"),
    ],
)
def test_le_preferenze(colori, tipo_a, tipo_b, all_ultimo):
    """Articolo 1.7. WWWBB ha un Bianco in piu' e due Neri di fila: per il tipo
    A nessuna preferenza."""
    squadra = Squadra(1, colori=tuple(colori))

    def detta(tipo, ultimo=False):
        colore, forte = preferenza(squadra, tipo, ultimo)
        return colore and (colore if tipo == "A" else f"{colore} {'forte' if forte else 'lieve'}")

    assert (detta("A"), detta("B"), detta("B", True)) == (tipo_a, tipo_b, all_ultimo)
    assert preferenza(squadra, "none") == (None, False)


@pytest.mark.parametrize(
    ("prima", "seconda", "tipo", "bianca"),
    [
        # 4.3.1: nessuna delle due ha mai giocato; la prima e' la 1, dispari.
        ("", "", "A", 1),
        # 4.3.2 e 4.3.3: una preferenza sola, o due opposte.
        ("w", "bb", "A", 2),
        ("ww", "", "A", 2),
        ("ww", "bb", "A", 2),
        # 4.3.4: tipo B, tutte e due il Bianco, e una sola forte.
        ("b", "bb", "B", 2),
        ("wbb", "wb", "B", 1),
        # 4.3.5: la differenza piu' bassa.
        ("wbw", "wb", "none", 2),
        ("bb", "bbb", "A", 2),
        # 4.3.6: l'ultima volta coi colori diversi, contata dalla fine: li' la
        # prima aveva il Nero, e ora ha il Bianco.
        ("wbwb", "bwwb", "none", 1),
        ("bwwb", "wbwb", "none", 2),
        # 4.3.7: stessa storia, e la preferenza della prima.
        ("wwbb", "wwbb", "A", 1),
        # 4.3.8: stessa storia senza preferenze: il contrario dell'ultimo.
        ("wb", "wb", "A", 1),
        ("bw", "bw", "A", 2),
        # 4.3.9: la prima non ha ancora giocato.
        ("", "wb", "A", 2),
        ("", "bw", "none", 1),
    ],
)
def test_i_colori_di_una_coppia(prima, seconda, tipo, bianca):
    due = Squadra(1, 2, colori=tuple(prima)), Squadra(2, 1, colori=tuple(seconda))
    for coppia in (due, due[::-1]):
        assert colori_della_coppia(*coppia, BIANCO, tipo)[0].numero == bianca


def test_la_prima_squadra_e_il_colore_iniziale():
    """4.2: il primario, poi il secondario, poi il numero."""
    casi = [((1, 0, 0), (2, 1, 0), 1), ((1, 1, 2), (2, 1, 3), 1), ((3, 1, 2), (4, 1, 2), 3), ((3, 0, 9), (6, 1, 0), 3)]
    for una, altra, col_bianco in casi:
        due = Squadra(*una), Squadra(*altra)
        assert colori_della_coppia(*due, BIANCO)[0].numero == col_bianco
        assert colori_della_coppia(*due, NERO)[1].numero == col_bianco


# ---------------------------------------------------------------------------
# Il bye, le coppie finite, i tempi
# ---------------------------------------------------------------------------


def test_il_bye():
    """3.4: il punteggio piu' basso, gli incontri giocati, il numero piu'
    alto; mai a chi l'ha gia' avuto o ha vinto a forfait."""
    assert abbina([Squadra(n) for n in range(1, 6)], 1, 5).bye == 5
    squadre = [Squadra(1, 2, colori=("w",)), Squadra(2, 0), Squadra(3, 0, colori=("b",)), Squadra(4, 0, colori=("w",)), Squadra(5, 0)]
    assert abbina(squadre, 2, 5).bye == 4
    squadre[3].bye = False
    assert abbina(squadre, 2, 5).bye == 3
    for s in squadre:
        s.bye = False
    assert abbina(squadre, 2, 5) is None


def test_il_bye_lascia_abbinabili_le_altre():
    """3.4.1: la 5 ha i numeri per il bye, ma senza di lei la 4 non avrebbe
    con chi giocare."""
    squadre = [Squadra(n, primario=5 - n) for n in range(1, 6)]
    squadre[3].avversarie = frozenset({1, 2, 3})
    for s in squadre[:3]:
        s.avversarie = frozenset({4})
    assert abbina(squadre, 2, 5).bye == 4


def test_le_coppie_finite():
    squadre = [Squadra(n, avversarie=frozenset({1, 2, 3, 4} - {n})) for n in range(1, 5)]
    assert abbina(squadre, 4, 5) is None
    assert abbina([], 1, 5).coppie == []
    assert abbina(squadre[:1], 1, 5).bye == 1


def test_il_primo_turno():
    """Tutte pari e nessuna storia: la 1 contro la prima della seconda meta',
    il Bianco alle dispari."""
    trovato = abbina([Squadra(n) for n in range(1, 11)], 1, 5)
    assert trovato.coppie == [(1, 6), (7, 2), (3, 8), (9, 4), (5, 10)]


def test_cento_squadre():
    """Nove turni di un torneo grande, senza coppie ripetute; nessun turno
    deve far aspettare."""
    caso = random.Random(92)
    squadre = [Squadra(n) for n in range(1, 102)]
    incontrate = set()
    for turno in range(1, 10):
        inizio = time.perf_counter()
        trovato = abbina(squadre, turno, 9)
        durata = time.perf_counter() - inizio
        assert len(trovato.coppie) == 50 and trovato.bye and durata < 15, f"turno {turno}: {durata:.1f} secondi"
        nuove = {frozenset(c) for c in trovato.coppie}
        assert not nuove & incontrate
        incontrate |= nuove
        _gioca_a_caso(caso, squadre, trovato, forfait=0)


def test_i_colori_scritti_in_un_altro_modo():
    """Una lista va bene, un colore che il motore non conosce no: prima dava
    preferenze sbagliate senza dirlo."""
    assert preferenza(Squadra(1, colori=["w", "b", "b"])) == (BIANCO, True)
    with pytest.raises(ValueError, match="non conosce"):
        Squadra(1, colori=("white", "black"))


def test_i_nomi_delle_preferenze():
    """I tre modi sono quelli delle impostazioni del torneo."""
    import squadre

    assert (modulo.TIPO_A, modulo.TIPO_B, modulo.NESSUNA) == (squadre.COLORE_A, squadre.COLORE_B, squadre.COLORE_NESSUNO)
