"""L'accoppiamento perfetto di peso massimo in un grafo qualunque (issue 92,
tappa 13): dato un gruppo di elementi, le coppie permesse e il peso di
ognuna, divide tutto il gruppo in coppie in modo che la somma dei pesi sia la
piu' alta possibile.

Serve al motore svizzero a squadre, svizzero_squadre.py, dove ogni criterio
del regolamento e' una cifra del peso: i pesi sono numeri interi anche di
centinaia di cifre, e la somma e' esatta.

E' l'algoritmo dei fiori di Edmonds, nella forma che cresce un albero di
cammini alternati da ogni elemento libero e aggiorna i valori duali: il tempo
cresce col cubo del numero degli elementi.
"""

LIBERO, PARI, DISPARI = -1, 0, 1


def accoppia(quanti, pesi):
    """Le coppie dell'accoppiamento perfetto di peso massimo, come lista dove
    il posto i ha il compagno di i; None se un accoppiamento perfetto non c'e'.
    Gli elementi sono i numeri da 0 a quanti - 1, e pesi un dizionario dalle
    coppie permesse, (i, j) con i minore di j, al peso, un intero che puo'
    essere negativo."""
    if quanti % 2:
        return None
    if not quanti:
        return []
    # L'algoritmo cerca il peso massimo fra tutti gli accoppiamenti, anche
    # incompleti. Con un'aggiunta uguale per ogni coppia, piu' grande di
    # quanto possano valere i pesi, una coppia in piu' vince sempre.
    minimo, massimo = min(pesi.values(), default=0), max(pesi.values(), default=0)
    aggiunta = (massimo - minimo + 1) * quanti - minimo
    grafo = _Grafo(quanti, {coppia: peso + aggiunta for coppia, peso in pesi.items()})
    while grafo.allunga():
        pass
    compagni = [grafo.compagno[i] - 1 for i in range(1, quanti + 1)]
    return None if -1 in compagni else compagni


class _Grafo:
    """Lo stato dell'algoritmo. Gli elementi vanno da 1 a n, lo zero vuol dire
    nessuno, e i numeri da n + 1 in su sono i fiori, i cicli dispari che
    l'algoritmo tratta come un elemento solo. Ogni elemento sta nel fiore piu'
    esterno che lo contiene, dentro.

    estremi[a][b] e' la coppia vera, di elementi, fra due nodi, che siano
    elementi o fiori; il suo peso e' in peso."""

    def __init__(self, n, pesi):
        self.n = n
        self.nodi = n
        grandezza = 2 * n + 1
        self.peso = [[0] * (n + 1) for _ in range(n + 1)]
        self.estremi = [[None] * grandezza for _ in range(grandezza)]
        self.vicini = [[] for _ in range(n + 1)]
        for (i, j), peso in pesi.items():
            a, b = i + 1, j + 1
            self.peso[a][b] = self.peso[b][a] = peso
            self.estremi[a][b], self.estremi[b][a] = (a, b), (b, a)
            self.vicini[a].append(b)
            self.vicini[b].append(a)
        alto = max(pesi.values(), default=0)
        self.duale = [0] + [alto] * n + [0] * n
        self.compagno = [0] * grandezza
        self.dentro = [*range(n + 1), *([0] * n)]
        self.padre = [0] * grandezza
        self.stato = [LIBERO] * grandezza
        self.vicino = [0] * grandezza
        self.petali = [[] for _ in range(grandezza)]
        # Da quale petalo di un fiore si arriva a un elemento.
        self.petalo_di = [[0] * (n + 1) for _ in range(grandezza)]
        for x in range(1, n + 1):
            self.petalo_di[x][x] = x
        self.visto = [0] * grandezza
        self.giro = 0
        self.coda = []

    # I valori.

    def _scarto(self, estremi):
        """Quanto manca a una coppia per essere usabile: zero lo e'."""
        a, b = estremi
        return self.duale[a] + self.duale[b] - 2 * self.peso[a][b]

    def _piu_vicino(self, a, nodo):
        """L'elemento a offre al nodo una coppia: resta quella che manca di
        meno."""
        di_prima = self.vicino[nodo]
        if not di_prima or self._scarto(self.estremi[a][nodo]) < self._scarto(self.estremi[di_prima][nodo]):
            self.vicino[nodo] = a

    def _cerca_il_vicino(self, nodo):
        self.vicino[nodo] = 0
        for a in range(1, self.n + 1):
            if self.estremi[a][nodo] and self.dentro[a] != nodo and self.stato[self.dentro[a]] == PARI:
                self._piu_vicino(a, nodo)

    # I fiori.

    def _in_coda(self, nodo):
        if nodo <= self.n:
            self.coda.append(nodo)
        else:
            for petalo in self.petali[nodo]:
                self._in_coda(petalo)

    def _metti_dentro(self, nodo, fiore):
        self.dentro[nodo] = fiore
        if nodo > self.n:
            for petalo in self.petali[nodo]:
                self._metti_dentro(petalo, fiore)

    def _posto_pari(self, fiore, petalo):
        """Il posto di un petalo, girando il fiore dal verso in cui e'
        pari."""
        petali = self.petali[fiore]
        posto = petali.index(petalo)
        if posto % 2:
            petali[1:] = petali[:0:-1]
            return len(petali) - posto
        return posto

    def _sposa(self, nodo, altro):
        """Il nodo si accoppia con altro; dentro un fiore si accoppiano di
        conseguenza anche i petali."""
        a, b = self.estremi[nodo][altro]
        self.compagno[nodo] = b
        if nodo <= self.n:
            return
        petalo = self.petalo_di[nodo][a]
        posto = self._posto_pari(nodo, petalo)
        petali = self.petali[nodo]
        for i in range(posto):
            self._sposa(petali[i], petali[i ^ 1])
        self._sposa(petalo, altro)
        petali[:] = petali[posto:] + petali[:posto]

    def _scambia(self, nodo, altro):
        """Lungo il cammino verso la radice, le coppie si scambiano."""
        while True:
            di_prima = self.dentro[self.compagno[nodo]]
            self._sposa(nodo, altro)
            if not di_prima:
                return
            nodo_di_sopra = self.dentro[self.padre[di_prima]]
            self._sposa(di_prima, nodo_di_sopra)
            nodo, altro = nodo_di_sopra, di_prima

    def _antenato(self, uno, altro):
        """Il primo nodo comune dei due cammini verso la radice, zero se le
        radici sono diverse."""
        self.giro += 1
        while uno or altro:
            if uno:
                if self.visto[uno] == self.giro:
                    return uno
                self.visto[uno] = self.giro
                uno = self.dentro[self.compagno[uno]]
                if uno:
                    uno = self.dentro[self.padre[uno]]
            uno, altro = altro, uno
        return 0

    def _nuovo_fiore(self, uno, base, altro):
        fiore = self.n + 1
        while fiore <= self.nodi and self.dentro[fiore]:
            fiore += 1
        self.nodi = max(self.nodi, fiore)
        self.duale[fiore] = 0
        self.stato[fiore] = PARI
        self.compagno[fiore] = self.compagno[base]
        petali = [base]
        for inizio in (uno, altro):
            nodo = inizio
            while nodo != base:
                sopra = self.dentro[self.compagno[nodo]]
                petali += [nodo, sopra]
                self._in_coda(sopra)
                nodo = self.dentro[self.padre[sopra]]
            if inizio is uno:
                petali[1:] = petali[:0:-1]
        self.petali[fiore] = petali
        self._metti_dentro(fiore, fiore)
        # La coppia migliore fra il fiore e ogni altro nodo.
        for x in range(1, self.nodi + 1):
            self.estremi[fiore][x] = self.estremi[x][fiore] = None
        self.petalo_di[fiore] = [0] * (self.n + 1)
        for petalo in petali:
            del_petalo, del_fiore = self.estremi[petalo], self.estremi[fiore]
            for x in range(1, self.nodi + 1):
                if del_petalo[x] and (del_fiore[x] is None or self._scarto(del_petalo[x]) < self._scarto(del_fiore[x])):
                    del_fiore[x], self.estremi[x][fiore] = del_petalo[x], self.estremi[x][petalo]
            for x in range(1, self.n + 1):
                if self.petalo_di[petalo][x]:
                    self.petalo_di[fiore][x] = petalo
        self._cerca_il_vicino(fiore)

    def _apri_il_fiore(self, fiore):
        petali = self.petali[fiore]
        for petalo in petali:
            self._metti_dentro(petalo, petalo)
        entrata = self.petalo_di[fiore][self.estremi[fiore][self.padre[fiore]][0]]
        posto = self._posto_pari(fiore, entrata)
        for i in range(0, posto, 2):
            dispari, pari = petali[i], petali[i + 1]
            self.padre[dispari] = self.estremi[pari][dispari][0]
            self.stato[dispari], self.stato[pari] = DISPARI, PARI
            self.vicino[dispari] = 0
            self._cerca_il_vicino(pari)
            self._in_coda(pari)
        self.stato[entrata], self.padre[entrata] = DISPARI, self.padre[fiore]
        for petalo in petali[posto + 1 :]:
            self.stato[petalo] = LIBERO
            self._cerca_il_vicino(petalo)
        self.dentro[fiore] = 0

    # La ricerca.

    def _usa(self, estremi):
        """Una coppia usabile: allunga un cammino, chiude un fiore, oppure
        unisce due alberi, e allora c'e' una coppia in piu'."""
        uno, altro = self.dentro[estremi[0]], self.dentro[estremi[1]]
        if self.stato[altro] == LIBERO:
            self.padre[altro], self.stato[altro] = estremi[0], DISPARI
            compagno = self.dentro[self.compagno[altro]]
            self.vicino[altro] = self.vicino[compagno] = 0
            self.stato[compagno] = PARI
            self._in_coda(compagno)
        elif self.stato[altro] == PARI:
            base = self._antenato(uno, altro)
            if not base:
                self._scambia(uno, altro)
                self._scambia(altro, uno)
                return True
            self._nuovo_fiore(uno, base, altro)
        return False

    def _esterni(self):
        return [x for x in range(1, self.nodi + 1) if self.dentro[x] == x]

    def allunga(self):
        """Una coppia in piu', o falso se non si puo'."""
        for x in range(1, self.nodi + 1):
            self.stato[x], self.vicino[x] = LIBERO, 0
        self.coda = []
        for x in self._esterni():
            if not self.compagno[x]:
                self.padre[x], self.stato[x] = 0, PARI
                self._in_coda(x)
        if not self.coda:
            return False
        while True:
            letti = 0
            while letti < len(self.coda):
                a = self.coda[letti]
                letti += 1
                if self.stato[self.dentro[a]] == DISPARI:
                    continue
                duale, pesi, qui = self.duale, self.peso[a], self.dentro
                for b in self.vicini[a]:
                    if qui[a] == qui[b]:
                        continue
                    if duale[a] + duale[b] == 2 * pesi[b]:
                        if self._usa((a, b)):
                            return True
                    else:
                        self._piu_vicino(a, qui[b])
            if not self._cambia_i_duali():
                return False
            self.coda = []
            for x in self._esterni():
                a = self.vicino[x]
                if a and self.dentro[a] != x and self._scarto(self.estremi[a][x]) == 0 and self._usa(self.estremi[a][x]):
                    return True
            for fiore in range(self.n + 1, self.nodi + 1):
                if self.dentro[fiore] == fiore and self.stato[fiore] == DISPARI and self.duale[fiore] == 0:
                    self._apri_il_fiore(fiore)

    def _cambia_i_duali(self):
        """Sposta i valori duali quanto basta perche' una coppia nuova diventi
        usabile; falso se non ce ne sono piu'."""
        esterni = self._esterni()
        passi = [self.duale[x] // 2 for x in esterni if x > self.n and self.stato[x] == DISPARI]
        for x in esterni:
            if self.vicino[x] and self.stato[x] != DISPARI:
                scarto = self._scarto(self.estremi[self.vicino[x]][x])
                passi.append(scarto if self.stato[x] == LIBERO else scarto // 2)
        liberi = [self.duale[x] for x in range(1, self.n + 1) if self.stato[self.dentro[x]] == PARI]
        passo = min([*passi, *liberi])
        if passo >= min(liberi):
            return False
        for x in range(1, self.n + 1):
            stato = self.stato[self.dentro[x]]
            if stato == PARI:
                self.duale[x] -= passo
            elif stato == DISPARI:
                self.duale[x] += passo
        for fiore in esterni:
            if fiore > self.n:
                if self.stato[fiore] == PARI:
                    self.duale[fiore] += 2 * passo
                elif self.stato[fiore] == DISPARI:
                    self.duale[fiore] -= 2 * passo
        return True
