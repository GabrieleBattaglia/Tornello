"""L'abbinamento di uno svizzero a squadre (issue 92, tappa 14): dal torneo di
Tornello al motore, svizzero_squadre.py, e ritorno.

Il motore conosce soltanto numeri, punti e storia. Qui le squadre del torneo
diventano le sue, dai conti di squadre.py, e le coppie che risponde tornano
coppie di identificativi, quelle che vuole squadre.turno_a_squadre. Dalle
stesse squadre parte la composizione a mano, turno_manuale_squadre.py.
"""

import random

from gironi import numeri_completi
from squadre import conti, impostazioni, numeri_dalla_media, squadre, squadre_in_gioco
from svizzero_squadre import BIANCO, NERO, Squadra, abbina

BIANCO_ALLA_PRIMA, NERO_ALLA_PRIMA = "white1", "black1"


def numeri_delle_squadre(torneo):
    """I numeri delle squadre in gioco prima del turno 1: quelli della media
    Elo, o quelli che l'arbitro aveva cambiato prima di una Time Machine, se
    ci sono ancora tutti."""
    di_adesso = {s["id"]: s.get("draw_number") for s in squadre_in_gioco(torneo)}
    return di_adesso if numeri_completi(di_adesso) else numeri_dalla_media(torneo)


def sorteggia_il_colore(torneo):
    """Il colore iniziale e' quello scelto dall'arbitro, o a sorteggio prima
    del turno 1 (C.04.6, articolo 4.1): il colore sorteggiato si scrive nel
    torneo, e vale per tutti i turni. initial_board1_color_drawn ricorda che
    non l'ha scelto l'arbitro."""
    if torneo.get("initial_board1_color_setting") not in (BIANCO_ALLA_PRIMA, NERO_ALLA_PRIMA):
        torneo["initial_board1_color_setting"] = random.choice((BIANCO_ALLA_PRIMA, NERO_ALLA_PRIMA))
        torneo["initial_board1_color_drawn"] = True


def colore_iniziale(torneo):
    return NERO if torneo.get("initial_board1_color_setting") == NERO_ALLA_PRIMA else BIANCO


def squadre_per_il_motore(torneo):
    """Le squadre in gioco come le vuole il motore, per identificativo.

    Colori e avversarie sono quelli degli incontri giocati davvero: uno chiuso
    soltanto da forfait si puo' ripetere (C.04.2, articolo 3.5). Al bye non ha
    piu' diritto chi ha gia' riposato, o ha vinto un incontro senza giocarlo
    (C.04.6, articolo 2.1.2). Floater e' chi nell'ultimo turno ha giocato con
    una squadra di un altro punteggio: lo dice l'incontro, e in un file che
    non lo ha scritto si rifa' il conto."""
    conto = conti(torneo)
    ultimo = max((t.get("round") or 0 for t in torneo.get("rounds", [])), default=0)
    prima_dell_ultimo = conti(torneo, fino_al_turno=ultimo - 1)
    numeri = {s["id"]: s.get("draw_number") for s in squadre(torneo)}
    if not all(isinstance(n, int) for n in numeri.values()) or len(set(numeri.values())) < len(numeri):
        # Soltanto in un file scritto a mano: il programma li da' al turno 1.
        dalla_media = numeri_dalla_media(torneo)
        ritirate = [chi for chi in numeri if chi not in dalla_media]
        numeri = dalla_media | {chi: n for n, chi in enumerate(ritirate, len(dalla_media) + 1)}
    vittoria = impostazioni(torneo)["win_points"]
    pronte = {}
    for la_squadra in squadre_in_gioco(torneo):
        chi = la_squadra["id"]
        suoi = conto[chi]
        giocati = [v for v in suoi.storia if v.giocato]
        pronte[chi] = Squadra(
            numero=numeri[chi],
            primario=suoi.primario,
            secondario=suoi.secondario,
            colori=tuple(BIANCO if v.prima else NERO for v in giocati),
            avversarie=frozenset(numeri[v.avversario] for v in giocati),
            bye=not any(v.avversario is None or (not v.giocato and v.punti_squadra == vittoria) for v in suoi.storia),
            floater=any(v.turno == ultimo and v.incontro.get("floater", prima_dell_ultimo[chi].primario != prima_dell_ultimo[v.avversario].primario) for v in giocati),
        )
    return pronte


def abbina_il_turno(torneo, numero):
    """Le coppie del turno, come identificativi: il Bianco per primo,
    nell'ordine dei tavoli, e in fondo, con None accanto, la squadra del bye.
    None se nessun abbinamento rispetta le regole, e allora il turno si
    compone a mano (C.04.6, articolo 3.3.3)."""
    from tournament import _abbinamento_fallito

    pronte = squadre_per_il_motore(torneo)
    chi_ha = {s.numero: chi for chi, s in pronte.items()}
    trovato = abbina(pronte.values(), numero, int(torneo.get("total_rounds") or 0), colore_iniziale(torneo), impostazioni(torneo)["color_preference"])
    if trovato is None:
        return _abbinamento_fallito(torneo, _("Nessun abbinamento delle squadre rispetta le regole dello svizzero."), esaurito=True)
    coppie = [(chi_ha[bianca], chi_ha[nera]) for bianca, nera in trovato.coppie]
    return coppie + ([(chi_ha[trovato.bye], None)] if trovato.bye else [])
