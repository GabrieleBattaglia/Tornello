# Prove dell'accoppiamento perfetto di peso massimo, tappa 13 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Il confronto e' con una ricerca che prova tutti gli accoppiamenti, scritta
qui in poche righe: su grafi a caso, anche radi e senza soluzione, con pesi
pari fra loro, negativi e di centinaia di cifre."""

import random

import pytest

from accoppiamento import accoppia


def tutti(elementi, pesi):
    """Ogni accoppiamento perfetto degli elementi, come lista di coppie."""
    if not elementi:
        yield []
        return
    primo, *altri = elementi
    for altro in altri:
        if (primo, altro) in pesi:
            for resto in tutti([x for x in altri if x != altro], pesi):
                yield [(primo, altro), *resto]


def il_peso(compagni, pesi):
    """La somma dei pesi, dopo aver controllato che le coppie siano vere."""
    assert all(compagni[altro] == uno for uno, altro in enumerate(compagni))
    return sum(pesi[uno, altro] for uno, altro in enumerate(compagni) if uno < altro)


@pytest.mark.parametrize("seme", range(8))
def test_come_la_ricerca_completa(seme):
    caso = random.Random(seme)
    senza = 0
    for _volta in range(150):
        quanti = caso.choice([2, 4, 6, 8])
        densita = caso.choice([0.3, 0.5, 0.8, 1.0])
        alto = caso.choice([1, 3, 20, 10**40])
        pesi = {(i, j): caso.randint(-alto, alto) for i in range(quanti) for j in range(i + 1, quanti) if caso.random() < densita}
        possibili = [sum(pesi[c] for c in coppie) for coppie in tutti(list(range(quanti)), pesi)]
        trovato = accoppia(quanti, pesi)
        if not possibili:
            senza += 1
            assert trovato is None
        else:
            assert il_peso(trovato, pesi) == max(possibili)
    assert senza > 5


def test_i_casi_piccoli():
    assert accoppia(0, {}) == []
    assert accoppia(3, {(0, 1): 1, (1, 2): 1}) is None
    assert accoppia(2, {}) is None
    assert accoppia(4, {(0, 1): 5, (1, 2): 9, (2, 3): 5}) == [1, 0, 3, 2]


@pytest.mark.parametrize("cicli", [(5,), (3, 3), (5, 5), (7, 3), (9, 9)])
def test_i_cicli_dispari(cicli):
    """Cicli di lunghezza dispari uniti da poche coppie, coi pesi alti dentro:
    sono i fiori dell'algoritmo, che nascono e si aprono."""
    caso = random.Random(sum(cicli))
    for _volta in range(60):
        pesi, inizio = {}, 0
        for lunghezza in cicli:
            for passo in range(lunghezza):
                uno, altro = inizio + passo, inizio + (passo + 1) % lunghezza
                pesi[min(uno, altro), max(uno, altro)] = caso.randint(50, 60)
            inizio += lunghezza
        if inizio % 2:
            pesi.update({(caso.randrange(inizio), inizio): 1 for _ in range(2)})
            inizio += 1
        else:
            pesi.update({(caso.randrange(cicli[0]), cicli[0] + caso.randrange(cicli[1])): caso.randint(1, 60) for _ in range(3)})
        possibili = [sum(pesi[c] for c in coppie) for coppie in tutti(list(range(inizio)), pesi)]
        trovato = accoppia(inizio, pesi)
        assert (trovato is None) if not possibili else il_peso(trovato, pesi) == max(possibili)
