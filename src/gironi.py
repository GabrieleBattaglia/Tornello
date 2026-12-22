"""I gironi all'italiana: la tipologia del torneo, le tabelle di Berger e il
calendario (issue 92).

In un girone ognuno incontra tutti gli altri, una volta nell'italiana di sola
andata e due, a colori invertiti, in quella di andata e ritorno. Il motore
degli abbinamenti non serve: il calendario di tutti i turni si compone in una
volta sola, prima che il torneo cominci, dai numeri che i giocatori hanno
avuto al sorteggio.

Il regolamento e' il C.05 dell'Handbook FIDE, General Regulations for
Competitions: l'articolo 5.1 vuole le tabelle di Berger, che stanno
nell'Annex 1, e gli articoli 6.1 e 6.2 vogliono i numeri sorteggiati.

Il calendario lavora sui numeri, e non sui giocatori: cosi' lo stesso modulo
servira' anche alle squadre.
"""

import random

# La tipologia, com'e' scritta nel json del torneo, nella chiave
# tournament_type. Uno svizzero non ha la chiave: i suoi file restano quelli
# di prima dei gironi.
SVIZZERO = "swiss"
ANDATA = "round_robin"
ANDATA_E_RITORNO = "double_round_robin"

# Nell'ordine in cui INVIO le fa girare sulla voce Tipologia.
TIPOLOGIE = (SVIZZERO, ANDATA, ANDATA_E_RITORNO)
GIRONI = (ANDATA, ANDATA_E_RITORNO)

# Con due giocatori un girone sarebbe una partita sola.
MINIMO_ISCRITTI = 3

# I punti di chi non ha avversario, prima che l'arbitro li cambi: mezzo punto
# nello svizzero, come sempre, e zero nei gironi, dove prima o poi riposano
# tutti e l'Handbook non dice niente (decisione di Gabriele del 22 dicembre
# 2026).
BYE_DELLO_SVIZZERO = 0.5
BYE_DEI_GIRONI = 0.0


def tipologia(torneo):
    """La tipologia di un torneo, dizionario del json o Tournament. Senza la
    chiave e' uno svizzero, come tutti i tornei nati prima dei gironi, e lo
    e' anche con un valore che questa versione non conosce."""
    valore = torneo.get("tournament_type") if isinstance(torneo, dict) else getattr(torneo, "tournament_type", None)
    return valore if valore in GIRONI else SVIZZERO


def e_un_girone(torneo):
    """Vero per le due italiane."""
    return torneo is not None and tipologia(torneo) in GIRONI


def bye_predefinito(valore):
    """Il Valore del BYE di partenza di una tipologia."""
    return BYE_DEI_GIRONI if valore in GIRONI else BYE_DELLO_SVIZZERO


def nome_della_tipologia(valore):
    """La tipologia come si legge nella finestra e nei report."""
    nomi = {
        SVIZZERO: _("svizzero"),
        ANDATA: _("italiana di andata"),
        ANDATA_E_RITORNO: _("italiana di andata e ritorno"),
    }
    return nomi.get(valore, valore)


def tipologia_seguente(valore):
    """La tipologia che viene dopo, con un giro completo."""
    if valore not in TIPOLOGIE:
        return SVIZZERO
    return TIPOLOGIE[(TIPOLOGIE.index(valore) + 1) % len(TIPOLOGIE)]


# ---------------------------------------------------------------------------
# Il calendario
# ---------------------------------------------------------------------------


def turni_del_ciclo(iscritti):
    """I turni di un girone di sola andata: uno in meno dei giocatori se sono
    pari, tanti quanti i giocatori se sono dispari, perche' a ogni turno uno
    riposa."""
    return iscritti - 1 if iscritti % 2 == 0 else iscritti


def turni_del_girone(iscritti, valore=ANDATA):
    """I turni che servono a questi iscritti; zero se sono troppo pochi."""
    if iscritti < MINIMO_ISCRITTI:
        return 0
    turni = turni_del_ciclo(iscritti)
    return turni * 2 if valore == ANDATA_E_RITORNO else turni


def massimo_iscritti(valore, tetto_dei_turni):
    """Quanti giocatori al massimo, perche' i turni non superino il tetto."""
    iscritti = MINIMO_ISCRITTI
    while turni_del_girone(iscritti + 1, valore) <= tetto_dei_turni:
        iscritti += 1
    return iscritti


def tabella_di_berger(iscritti):
    """I turni di un girone di sola andata con questi iscritti, come nelle
    tabelle dell'Annex 1 del C.05. Ogni turno e' una lista di coppie
    (bianco, nero), nell'ordine delle scacchiere della tabella; chi riposa e'
    una coppia con None al posto del nero, in fondo al turno.

    La regola che riproduce le tabelle: con m il numero pari di posti, a ogni
    turno il giocatore m incontra, col nero nei turni dispari e col bianco nei
    pari, il giocatore che avanza di mezzo giro alla volta; gli altri si
    accoppiano a distanze uguali da lui, girando nel cerchio dei primi m - 1.
    Con gli iscritti dispari il posto m e' vuoto, e chi lo incontra riposa.
    """
    posti = iscritti + iscritti % 2
    giro = posti - 1
    turni = []
    for turno in range(1, posti):
        if turno % 2:
            perno = (turno + 1) // 2
            coppie = [(perno, posti)]
        else:
            perno = turno // 2 + posti // 2
            coppie = [(posti, perno)]
        coppie += [
            ((perno - 1 + passo) % giro + 1, (perno - 1 - passo) % giro + 1)
            for passo in range(1, posti // 2)
        ]
        if iscritti % 2:
            coppie = [*coppie[1:], (perno, None)]
        turni.append(coppie)
    return turni


def calendario(iscritti, valore=ANDATA):
    """Tutti i turni del girone, nell'ordine in cui si giocano.

    Nell'andata e ritorno il secondo ciclo ripete il primo a colori invertiti,
    e gli ultimi due turni dell'andata si scambiano fra loro: lo raccomanda
    l'Annex 1, per evitare tre partite di fila con lo stesso colore. Lo
    scambio riguarda la sola andata: il ritorno segue la tabella.
    """
    andata = tabella_di_berger(iscritti)
    if valore != ANDATA_E_RITORNO:
        return andata
    ritorno = [
        [(nero, bianco) if nero is not None else (bianco, None) for bianco, nero in turno]
        for turno in tabella_di_berger(iscritti)
    ]
    andata[-2], andata[-1] = andata[-1], andata[-2]
    return andata + ritorno


# ---------------------------------------------------------------------------
# Il sorteggio
# ---------------------------------------------------------------------------


def sorteggia(identificativi):
    """Un numero a caso, da 1, per ogni identificativo (articolo 6.2)."""
    identificativi = list(identificativi)
    numeri = list(range(1, len(identificativi) + 1))
    random.SystemRandom().shuffle(numeri)
    return dict(zip(identificativi, numeri, strict=True))


def numeri_completi(numeri):
    """Vero se i numeri, un dizionario per identificativo, sono tutti quelli
    da 1 in su, ognuno una volta sola."""
    return sorted(n or 0 for n in numeri.values()) == list(range(1, len(numeri) + 1))


# ---------------------------------------------------------------------------
# Lo stato del girone
# ---------------------------------------------------------------------------


def turno_completo(turno):
    """Vero se tutte le partite del turno, un dizionario del json, hanno un
    risultato. Il riposo ha il suo, BYE, da subito."""
    return all(partita.get("result") is not None for partita in turno.get("matches", []))


def partite_senza_risultato(torneo):
    """Le partite ancora da fare, turno per turno: coppie con il turno e la
    partita. Il riposo non e' una partita da fare."""
    return [
        (turno, partita)
        for turno in torneo.get("rounds", [])
        for partita in turno.get("matches", [])
        if partita.get("result") is None and partita.get("black_player_id") is not None
    ]


def primo_turno_da_giocare(torneo):
    """Il turno corrente di un girone: il piu' basso in cui manca ancora un
    risultato (decisione di Gabriele del 22 dicembre 2026). Una partita
    rinviata lo tiene fermo finche' non si gioca, e intanto gli altri turni si
    lavorano lo stesso. A girone finito e' l'ultimo turno, e prima del
    calendario e' il primo."""
    turni = torneo.get("rounds") or []
    for turno in sorted(turni, key=lambda t: t.get("round", 0)):
        if not turno_completo(turno):
            return turno.get("round", 1)
    return max((t.get("round", 1) for t in turni), default=1)
