"""I tornei a squadre: le squadre, le formazioni, gli incontri e i punti
(issue 92, seconda parte).

Un torneo a squadre e' un torneo di quelli di sempre, svizzero o girone, in
cui a incontrarsi sono le squadre. Le partite sulle scacchiere restano le
partite di oggi, in matches: ognuna dice in piu' di quale incontro e', e su
quale scacchiera. Il turno ha in piu' l'elenco dei suoi incontri. I giocatori
restano l'elenco di oggi, e ogni squadra ha i loro identificativi, in ordine
di scacchiera: cosi' Elo, fattore K, performance e database dei giocatori non
cambiano strada.

I punti delle squadre non si scrivono nel torneo: li ricalcola conti() dalle
partite ogni volta che servono, e nessuna correzione puo' lasciarli indietro.

I regolamenti sono il C.04.6 dell'Handbook FIDE per lo svizzero a squadre e il
C.05, articoli 6.6, 7.1 e 7.2, per i ritiri e le formazioni.
"""

from collections import Counter
from types import SimpleNamespace

from config import DEFAULT_ELO
from gironi import GIOCATE_SULLA_SCACCHIERA, e_un_girone, resta_in_classifica, turno_completo
from utils import elo_nei_conti

MINIMO_SCACCHIERE = 2
MASSIMO_SCACCHIERE = 10

ORDINE_FISSO = "fixed"
ORDINE_LIBERO = "free"
PUNTI_SQUADRA = "match"
PUNTI_PARTITA = "game"
COLORE_A = "A"
COLORE_B = "B"
COLORE_NESSUNO = "none"

# Le impostazioni di un torneo a squadre, nella chiave team_settings del json,
# coi valori di partenza decisi da Gabriele il 22 dicembre 2026. Un torneo che
# non e' a squadre non ha la chiave.
IMPOSTAZIONI_DI_PARTENZA = {
    # Le scacchiere di ogni incontro.
    "boards": 4,
    # Con l'ordine fisso i giocatori stanno sempre nell'ordine della lista;
    # con quello libero si sceglie anche la scacchiera.
    "board_order": ORDINE_FISSO,
    # I punti squadra della vittoria; la patta ne vale 1 e la sconfitta 0.
    "win_points": 2,
    # Il punteggio primario, che decide classifica e abbinamenti.
    "primary_score": PUNTI_SQUADRA,
    # Le preferenze di colore dello svizzero, C.04.6, articolo 1.7.
    "color_preference": COLORE_A,
}

# I valori ammessi delle impostazioni che si scelgono da un elenco,
# nell'ordine in cui INVIO le fa girare.
SCELTE = {
    "board_order": (ORDINE_FISSO, ORDINE_LIBERO),
    "win_points": (2, 3),
    "primary_score": (PUNTI_SQUADRA, PUNTI_PARTITA),
    "color_preference": (COLORE_A, COLORE_B, COLORE_NESSUNO),
}

PUNTI_DELLA_PATTA = 1

# I risultati di un incontro assegnato a tavolino, con gli stessi segni di
# quelli di una partita: vince la prima squadra, vince la seconda, perdono
# tutte e due.
TAVOLINO = ("1-F", "F-1", "0-0F")

PUNTI_DEL_RISULTATO = {
    "1-0": (1.0, 0.0),
    "0-1": (0.0, 1.0),
    "1/2-1/2": (0.5, 0.5),
    "1-F": (1.0, 0.0),
    "F-1": (0.0, 1.0),
    "0-0F": (0.0, 0.0),
}


# ---------------------------------------------------------------------------
# Le impostazioni
# ---------------------------------------------------------------------------


def e_a_squadre(torneo):
    """Vero per un torneo a squadre, dizionario del json o Tournament."""
    if isinstance(torneo, dict):
        return isinstance(torneo.get("team_settings"), dict)
    return isinstance(getattr(torneo, "team_settings", None), dict)


def impostazioni_di_partenza():
    """Una copia nuova delle impostazioni di partenza."""
    return dict(IMPOSTAZIONI_DI_PARTENZA)


def impostazioni(torneo):
    """Le impostazioni del torneo, complete: quello che manca, o che non e' un
    valore ammesso, ha il valore di partenza."""
    scritte = torneo.get("team_settings") or {}
    valori = dict(IMPOSTAZIONI_DI_PARTENZA)
    for chiave, ammessi in SCELTE.items():
        if scritte.get(chiave) in ammessi:
            valori[chiave] = scritte[chiave]
    tavoli = scritte.get("boards")
    if isinstance(tavoli, int) and MINIMO_SCACCHIERE <= tavoli <= MASSIMO_SCACCHIERE:
        valori["boards"] = tavoli
    return valori


def scacchiere(torneo):
    """Quante scacchiere ha ogni incontro."""
    return impostazioni(torneo)["boards"]


def massimo_in_lista(torneo):
    """Quanti giocatori al massimo in una squadra: il doppio delle
    scacchiere."""
    return 2 * scacchiere(torneo)


def ordine_libero(torneo):
    return impostazioni(torneo)["board_order"] == ORDINE_LIBERO


def primario_a_punti_partita(torneo):
    """Vero se classifica e abbinamenti li decidono i punti partita."""
    return impostazioni(torneo)["primary_score"] == PUNTI_PARTITA


def valore_seguente(chiave, valore):
    """Il valore che viene dopo, con un giro completo, per le impostazioni che
    si scelgono con INVIO."""
    ammessi = SCELTE[chiave]
    return ammessi[(ammessi.index(valore) + 1) % len(ammessi)] if valore in ammessi else ammessi[0]


def nome_del_valore(chiave, valore):
    """Un valore delle impostazioni come si legge nella finestra."""
    nomi = {
        ("board_order", ORDINE_FISSO): _("fisso"),
        ("board_order", ORDINE_LIBERO): _("libero"),
        ("win_points", 2): "2-1-0",
        ("win_points", 3): "3-1-0",
        ("primary_score", PUNTI_SQUADRA): _("punti squadra"),
        ("primary_score", PUNTI_PARTITA): _("punti partita"),
        ("color_preference", COLORE_A): _("tipo A"),
        ("color_preference", COLORE_B): _("tipo B"),
        ("color_preference", COLORE_NESSUNO): _("nessuna"),
    }
    return nomi.get((chiave, valore), str(valore))


def etichetta(chiave, valori):
    """La voce di un'impostazione nella procedura guidata, nel ramo Dati e nei
    report, per esempio Scacchiere per incontro: 4."""
    frasi = {
        "boards": _("Scacchiere per incontro: {}"),
        "board_order": _("Ordine delle scacchiere: {}"),
        "win_points": _("Punti squadra: {}"),
        "primary_score": _("Punteggio primario: {}"),
        "color_preference": _("Preferenze di colore: {}"),
    }
    return frasi[chiave].format(nome_del_valore(chiave, valori[chiave]))


def chiavi_delle_impostazioni(girone):
    """Le impostazioni che valgono per la tipologia: in un girone i colori li
    danno le tabelle di Berger, e le preferenze non servono."""
    return [chiave for chiave in IMPOSTAZIONI_DI_PARTENZA if not (girone and chiave == "color_preference")]


def valori_del_bye(girone):
    """I valori ammessi del BYE, dal primo, che e' quello di partenza: la
    patta o la vittoria nello svizzero, C.04.6, articolo 1.4, e nel girone
    anche niente (decisione di Gabriele del 22 dicembre 2026)."""
    return (0.0, 0.5, 1.0) if girone else (0.5, 1.0)


def valore_del_bye(torneo):
    """Quanto prende la squadra senza avversaria, come coppia punti squadra e
    punti partita: con il Valore del BYE a zero niente, a mezzo come una
    patta, a uno come una vittoria di tutte le scacchiere."""
    tavoli = scacchiere(torneo)
    vittoria = impostazioni(torneo)["win_points"]
    valore = float(torneo.get("bye_value", 0.5) or 0.0)
    if valore >= 1.0:
        return vittoria, float(tavoli)
    if valore > 0.0:
        return PUNTI_DELLA_PATTA, tavoli / 2
    return 0, 0.0


def testo_del_bye(torneo):
    """Il Valore del BYE di un torneo a squadre come si legge."""
    valore = float(torneo.get("bye_value", 0.5) or 0.0)
    if valore <= 0.0:
        return _("niente")
    squadra, partita = valore_del_bye(torneo)
    nome = _("vittoria") if valore >= 1.0 else _("patta")
    return _("{nome}, punti squadra {squadra}, punti partita {partita}").format(nome=nome, squadra=squadra, partita=numero(partita))


def numero(valore):
    """Un punteggio senza il decimale inutile: 2, 2.5."""
    valore = round(float(valore), 4)
    return str(int(valore)) if valore == int(valore) else f"{valore:g}"


def controlla_la_forma(torneo):
    """Legge le parti di un torneo a squadre che la finestra dara' per
    buone, e solleva l'eccezione di quella che manca o non ha la forma
    giusta: un file scritto a mano si rifiuta all'apertura, e non lascia a
    meta' l'albero. In un torneo individuale non fa niente."""
    if not e_a_squadre(torneo):
        return
    valore_del_bye(torneo)
    iscritti = {p["id"] for p in torneo["players"]}
    note = set()
    for la_squadra in torneo["teams"]:
        note.add(la_squadra["id"])
        la_squadra["name"].strip()
        if not set(la_squadra["players"]) <= iscritti:
            raise ValueError(_("nella lista di {squadra} c'è un giocatore che il torneo non ha").format(squadra=la_squadra["name"]))
        for penalita in la_squadra.get("penalties") or []:
            float(penalita["points"])
    tavoli = list(range(1, scacchiere(torneo) + 1))
    for turno in torneo.get("rounds", []):
        if not all(isinstance(numero, int) for numero in [turno["round"], *(p["id"] for p in turno["matches"])]):
            raise ValueError(_("un turno o una partita non ha il suo numero"))
        for incontro in turno["team_matches"]:
            if incontro["white_team_id"] not in note or incontro["black_team_id"] not in note | {None}:
                raise ValueError(_("un incontro ha una squadra che il torneo non ha"))
            if [p["board"] for p in partite_dell_incontro(turno, incontro)] != ([] if e_il_riposo(incontro) else tavoli):
                raise ValueError(_("un incontro non ha una partita per scacchiera"))
        posti = {incontro["id"] for incontro in turno["team_matches"]}
        for partita in turno["matches"]:
            if partita["team_match_id"] not in posti or not {partita["white_player_id"], partita["black_player_id"]} <= iscritti | {None}:
                raise ValueError(_("una partita ha un incontro, o un giocatore, che il torneo non ha"))
            if partita.get("result") is not None:
                PUNTI_DEL_RISULTATO[partita["result"]]
            if posto_vuoto(partita) and partita.get("result") not in (forfait_del_posto_vuoto(partita), "0-0F"):
                raise ValueError(_("a una scacchiera manca un giocatore, e il risultato non è il suo forfait"))


# ---------------------------------------------------------------------------
# Le squadre
# ---------------------------------------------------------------------------


def squadre(torneo):
    """Le squadre del torneo, nell'ordine in cui sono state iscritte."""
    return torneo.get("teams") or []


def squadra(torneo, identificativo):
    """La squadra con questo identificativo, o None."""
    return next((s for s in squadre(torneo) if s.get("id") == identificativo), None)


def nome_della_squadra(torneo, identificativo):
    trovata = squadra(torneo, identificativo)
    return (trovata or {}).get("name") or str(identificativo or "?")


def squadra_del_giocatore(torneo, player_id):
    """La squadra di un giocatore, o None: sta in una sola per torneo."""
    return next((s for s in squadre(torneo) if player_id in s.get("players", [])), None)


def _giocatori(torneo):
    return torneo.get("players_dict") or {p.get("id"): p for p in torneo.get("players", [])}


def giocatori_della_squadra(torneo, la_squadra):
    """I giocatori della lista di una squadra, in ordine di scacchiera."""
    tutti = _giocatori(torneo)
    return [tutti[chi] for chi in la_squadra.get("players", []) if chi in tutti]


def nome_del_giocatore(giocatore):
    giocatore = giocatore or {}
    return f"{giocatore.get('last_name', '')} {giocatore.get('first_name', '')}".strip() or str(giocatore.get("id", "?"))


def _elo(giocatore):
    elo = elo_nei_conti(giocatore.get("initial_elo", DEFAULT_ELO))
    return elo if elo > 0 else DEFAULT_ELO


def media_elo(giocatori, tavoli):
    """La media Elo dei giocatori piu' forti della lista, tanti quante le
    scacchiere: da' i numeri delle squadre nello svizzero (decisione di
    Gabriele del 22 dicembre 2026). Zero per una lista vuota."""
    migliori = sorted((_elo(g) for g in giocatori), reverse=True)[:tavoli]
    return sum(migliori) / len(migliori) if migliori else 0.0


def media_della_squadra(torneo, la_squadra):
    return media_elo(giocatori_della_squadra(torneo, la_squadra), scacchiere(torneo))


def media_intera(torneo, la_squadra):
    """La media Elo di adesso, all'intero, col mezzo punto in su."""
    return int(media_della_squadra(torneo, la_squadra) + 0.5)


def rating_della_squadra(torneo, la_squadra):
    """Il rating di una squadra: la sua media Elo, all'intero. A torneo
    iniziato e' quella di quando sono nati i numeri, perche' un giocatore
    aggiunto dopo non la cambi: l'articolo 10 del C.07 vuole il primo
    rating."""
    di_partenza = la_squadra.get("rating")
    return di_partenza if type(di_partenza) is int else media_intera(torneo, la_squadra)


def fissa_i_numeri(torneo, numeri):
    """Scrive in ogni squadra il suo numero, da un dizionario per
    identificativo, e il rating di adesso. In uno svizzero ricorda anche se
    i numeri li ha cambiati l'arbitro: tornando alla preparazione restano
    soltanto quelli."""
    a_mano = not e_un_girone(torneo) and numeri != numeri_dalla_media(torneo)
    for la_squadra in squadre(torneo):
        la_squadra.pop("number_by_hand", None)
        if a_mano:
            la_squadra["number_by_hand"] = True
        la_squadra["rating"] = media_intera(torneo, la_squadra)
        la_squadra["draw_number"] = numeri[la_squadra["id"]]


def numeri_dalla_media(torneo):
    """I numeri delle squadre dello svizzero, da 1, dalla media Elo piu' alta;
    a pari media in ordine alfabetico."""
    ordinate = sorted(squadre_in_gioco(torneo), key=lambda s: (-media_della_squadra(torneo, s), (s.get("name") or "").lower(), str(s.get("id"))))
    return {s["id"]: posto for posto, s in enumerate(ordinate, 1)}


def squadre_in_gioco(torneo):
    """Le squadre non ritirate."""
    return [s for s in squadre(torneo) if not s.get("withdrawn")]


def ritirate(torneo):
    """Gli identificativi delle squadre ritirate."""
    return {s["id"] for s in squadre(torneo) if s.get("withdrawn")}


def nuovo_identificativo(torneo):
    """Un identificativo che nessuna squadra del torneo ha: S1, S2..."""
    usati = {s.get("id") for s in squadre(torneo)}
    posto = 1
    while f"S{posto}" in usati:
        posto += 1
    return f"S{posto}"


def aggiungi_la_squadra(torneo, nome, capitano="", giocatori=()):
    """Iscrive una squadra nuova con i suoi giocatori, dizionari come quelli
    di players, in ordine di scacchiera. Restituisce la squadra."""
    nuova = {"id": nuovo_identificativo(torneo), "name": nome, "captain": capitano, "players": [], "withdrawn": False}
    torneo.setdefault("teams", []).append(nuova)
    cambia_i_giocatori(torneo, nuova, giocatori)
    return nuova


def cambia_i_giocatori(torneo, la_squadra, giocatori):
    """La lista nuova di una squadra, dizionari in ordine di scacchiera: chi
    ne esce esce dal torneo, e chi arriva ci entra."""
    nuovi = [g["id"] for g in giocatori]
    # Un file scritto a mano puo' avere un giocatore in due squadre: tolto da
    # una, resta con l'altra.
    altrove = {chi for s in squadre(torneo) if s is not la_squadra for chi in s.get("players", [])}
    usciti = set(la_squadra.get("players", [])) - set(nuovi) - altrove
    tutti = {p["id"]: p for p in torneo.get("players", []) if p.get("id") not in usciti}
    for giocatore in giocatori:
        tutti.setdefault(giocatore["id"], giocatore)
    la_squadra["players"] = nuovi
    _riordina_i_giocatori(torneo, tutti)


def togli_la_squadra(torneo, identificativo):
    """Toglie una squadra e i suoi giocatori dal torneo in preparazione."""
    tolta = squadra(torneo, identificativo)
    if tolta is None:
        return
    cambia_i_giocatori(torneo, tolta, [])
    torneo["teams"] = [s for s in squadre(torneo) if s is not tolta]


def _riordina_i_giocatori(torneo, tutti):
    """players nell'ordine delle squadre e delle loro liste; chi non ha una
    squadra, che nei file del programma non c'e', in fondo."""
    ordine = list(dict.fromkeys([chi for s in squadre(torneo) for chi in s.get("players", []) if chi in tutti] + list(tutti)))
    torneo["players"] = [tutti[chi] for chi in ordine]
    torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}


def problema_del_nome(torneo, nome, esclusa=None):
    """Perche' il nome di una squadra non va bene, o None."""
    if not nome.strip():
        return _("La squadra deve avere un nome.")
    if any((s.get("name") or "").strip().lower() == nome.strip().lower() for s in squadre(torneo) if s.get("id") != esclusa):
        return _("Nel torneo c'è già una squadra che si chiama {nome}.").format(nome=nome.strip())
    return None


def problemi_di_una_squadra(torneo, la_squadra):
    """Perche' una squadra non puo' giocare: una lista piu' corta delle
    scacchiere, o piu' lunga del doppio. Una frase, o nessuna."""
    tavoli, massimo = scacchiere(torneo), massimo_in_lista(torneo)
    quanti = len(giocatori_della_squadra(torneo, la_squadra))
    if quanti < tavoli:
        return [_("{squadra}: giocatori {quanti}, ne servono almeno {minimo}.").format(squadra=la_squadra.get("name"), quanti=quanti, minimo=tavoli)]
    if quanti > massimo:
        return [_("{squadra}: giocatori {quanti}, al massimo {massimo}.").format(squadra=la_squadra.get("name"), quanti=quanti, massimo=massimo)]
    return []


def problemi_delle_squadre(torneo):
    """Perche' le squadre non possono giocare, una frase per ogni problema: le
    liste fuori misura, e i giocatori scritti in due squadre, che un file
    scritto a mano puo' avere."""
    in_gioco = squadre_in_gioco(torneo)
    frasi = [frase for s in in_gioco for frase in problemi_di_una_squadra(torneo, s)]
    volte = Counter(chi for s in in_gioco for chi in s.get("players", []))
    tutti = _giocatori(torneo)
    frasi += [_("{giocatore} è scritto in più di una squadra.").format(giocatore=nome_del_giocatore(tutti.get(chi) or {"id": chi})) for chi, n in volte.items() if n > 1]
    return frasi


def chi_esce_con_le_squadre(torneo, da_parte):
    """Gli iscritti di un torneo individuale che passando alle squadre
    escono, perche' ci si iscrive con la squadra: tutti, tranne quelli delle
    squadre messe da parte da cambia_la_modalita."""
    con_una_squadra = {chi for s in da_parte.get("teams") or [] for chi in s["players"]}
    return [p for p in torneo.get("players", []) if p.get("id") not in con_una_squadra]


def cambia_la_modalita(torneo, da_parte):
    """Un torneo in preparazione passa da individuale a squadre, o torna
    individuale. da_parte, un dizionario che tiene chi chiama, ricorda quello
    che si lascia: le squadre con le loro impostazioni, e gli iscritti che non
    sono in nessuna.

    Tornando individuale restano iscritti i giocatori delle squadre, e si
    ritrovano quelli usciti prima; tornando alle squadre si ritrovano quelle
    lasciate, senza chi nel frattempo e' stato tolto. Gli spareggi sono altri:
    partono da quelli predefiniti, e tornando indietro si ritrovano quelli
    scelti, a meno che nel frattempo il torneo sia passato fra svizzero e
    girone; quelli che un cambio di tipologia aveva messo da parte escono, e
    i turni e il Valore del BYE restano. Gli iscritti che rientrano prendono
    l'Elo della cadenza di adesso. Un Valore del BYE che le squadre non
    ammettono torna con i giocatori, se nessuno ne ha scelto un altro."""
    from stats import get_initial_elo_for_tournament

    lasciati, ripresi = ("spareggi_squadre", "spareggi_giocatori") if e_a_squadre(torneo) else ("spareggi_giocatori", "spareggi_squadre")
    da_parte[lasciati] = e_un_girone(torneo), torneo.pop("tiebreaks", None)
    di_un_girone, criteri = da_parte.pop(ripresi, (None, None))
    if criteri is not None and di_un_girone == e_un_girone(torneo):
        torneo["tiebreaks"] = criteri
    if e_a_squadre(torneo):
        da_parte.update(team_settings=torneo.pop("team_settings"), teams=torneo.pop("teams", None) or [])
        iscritti = {p["id"] for p in torneo["players"]}
        rientrati = [p for p in da_parte.pop("iscritti", []) if p["id"] not in iscritti]
        cadenza = torneo.get("tournament_category", "standard")
        if da_parte.pop("cadenza", cadenza) != cadenza:
            for giocatore in rientrati:
                giocatore["initial_elo"] = get_initial_elo_for_tournament(giocatore, cadenza)
        torneo["players"] = torneo["players"] + rientrati
        _il_bye_dei_giocatori(torneo, da_parte)
    else:
        usciti = chi_esce_con_le_squadre(torneo, da_parte)
        rimasti = {p["id"]: p for p in torneo.get("players", []) if p not in usciti}
        da_parte["iscritti"] = usciti
        da_parte["cadenza"] = torneo.get("tournament_category", "standard")
        torneo["team_settings"] = da_parte.pop("team_settings", None) or impostazioni_di_partenza()
        torneo["teams"] = da_parte.pop("teams", [])
        for la_squadra in torneo["teams"]:
            la_squadra["players"] = [chi for chi in la_squadra["players"] if chi in rimasti]
        _riordina_i_giocatori(torneo, rimasti)
        ammetti_il_bye(torneo, da_parte)
    torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}
    for tipologie in (True, False):
        da_parte.get(tipologie, {}).pop("tiebreaks", None)


def ammetti_il_bye(torneo, da_parte):
    """Porta il Valore del BYE di un torneo a squadre fra quelli ammessi, e
    ricorda quello di prima, che vale per i giocatori."""
    ammessi = valori_del_bye(e_un_girone(torneo))
    if torneo.get("bye_value") not in ammessi:
        da_parte["bye_dei_giocatori"], torneo["bye_value"] = torneo.get("bye_value"), ammessi[0]


def _il_bye_dei_giocatori(torneo, da_parte):
    """Tornando ai giocatori rimette nello svizzero il Valore del BYE che le
    squadre non ammettevano, se nessuno ne ha scelto un altro. In un girone
    lo svizzero e' quello messo da parte."""
    if "bye_dei_giocatori" not in da_parte:
        return
    di_prima = da_parte.pop("bye_dei_giocatori")
    dello_svizzero = da_parte.get(False, {}) if e_un_girone(torneo) else torneo
    if dello_svizzero.get("bye_value") == valori_del_bye(False)[0]:
        dello_svizzero["bye_value"] = di_prima


# ---------------------------------------------------------------------------
# Le formazioni
# ---------------------------------------------------------------------------


def formazione_di_partenza(torneo, la_squadra):
    """Chi gioca alla nascita del turno: i primi della lista (C.05, articolo
    7.1), uno per scacchiera; None dove non c'e' nessuno."""
    return in_formazione(torneo, la_squadra, la_squadra.get("players", [])[: scacchiere(torneo)])


def in_formazione(torneo, la_squadra, presenti):
    """La formazione con questi giocatori nell'ordine della lista: se sono
    meno delle scacchiere occupano le piu' alte, e i posti vuoti sono gli
    ultimi (C.05, articolo 7.2)."""
    presenti = set(presenti)
    chi_gioca = [chi for chi in la_squadra.get("players", []) if chi in presenti][: scacchiere(torneo)]
    return chi_gioca + [None] * (scacchiere(torneo) - len(chi_gioca))


def problema_della_formazione(torneo, la_squadra, formazione):
    """Perche' una formazione non si puo' schierare, o None: i posti vuoti
    stanno soltanto in fondo, nessuno gioca due volte, e con l'ordine fisso
    si segue quello della lista."""
    presenti = [chi for chi in formazione if chi is not None]
    if len(formazione) != scacchiere(torneo) or len(set(presenti)) != len(presenti) or not set(presenti) <= set(la_squadra.get("players", [])):
        return _("La formazione di {squadra} non è valida.").format(squadra=la_squadra.get("name"))
    if formazione[: len(presenti)] != presenti:
        return _("I posti vuoti di {squadra} devono essere sulle ultime scacchiere.").format(squadra=la_squadra.get("name"))
    if not ordine_libero(torneo) and formazione != in_formazione(torneo, la_squadra, presenti):
        return _("I giocatori di {squadra} devono essere nell'ordine della lista.").format(squadra=la_squadra.get("name"))
    return None


def bastano_per_giocare(torneo, quanti):
    """Vero se con questi giocatori l'incontro e' valido: piu' della meta'
    delle scacchiere."""
    return 2 * quanti > scacchiere(torneo)


def _bianco_alla_prima(tavolo):
    """Il Bianco in prima scacchiera va alla squadra nominata per prima, il
    Nero in seconda, e cosi' via."""
    return tavolo % 2 == 1


def squadre_ai_colori(incontro, partita):
    """Le squadre che su questa scacchiera hanno il Bianco e il Nero, come
    identificativi."""
    prima, seconda = incontro.get("white_team_id"), incontro.get("black_team_id")
    return (prima, seconda) if _bianco_alla_prima(partita.get("board") or 1) else (seconda, prima)


def numero_della_scacchiera(partita):
    """Il numero di una scacchiera dove non si dice di che incontro e': 3.2
    e' la seconda del terzo incontro del turno."""
    return f"{partita.get('team_match_id')}.{partita.get('board')}"


def incontri(turno):
    """Gli incontri di un turno, nell'ordine dei tavoli."""
    return turno.get("team_matches") or []


def partite_dell_incontro(turno, incontro):
    """Le partite di un incontro, dalla prima scacchiera. Il riposo non ne
    ha."""
    return sorted((p for p in turno.get("matches", []) if p.get("team_match_id") == incontro.get("id")), key=lambda p: p.get("board") or 0)


def incontro_della_partita(turno, partita):
    """L'incontro di una partita, o None."""
    return next((i for i in incontri(turno) if i.get("id") == partita.get("team_match_id")), None)


def e_il_riposo(incontro):
    """Vero per la squadra senza avversario."""
    return incontro.get("black_team_id") is None


def posto_vuoto(partita):
    """Vero se su questa scacchiera a una delle due squadre manca il
    giocatore."""
    return partita.get("white_player_id") is None or partita.get("black_player_id") is None


def forfait_del_posto_vuoto(partita):
    """Il risultato di una scacchiera a cui manca qualcuno, o None se ci sono
    tutti e due."""
    bianco, nero = partita.get("white_player_id"), partita.get("black_player_id")
    return {(True, True): "0-0F", (True, False): "F-1", (False, True): "1-F"}.get((bianco is None, nero is None))


def formazione(turno, incontro, identificativo):
    """Chi gioca per una squadra in un incontro, scacchiera per scacchiera."""
    prima = incontro.get("white_team_id") == identificativo
    return [p.get("white_player_id" if prima == _bianco_alla_prima(p.get("board") or 1) else "black_player_id") for p in partite_dell_incontro(turno, incontro)]


def riserve(torneo, turno, incontro, identificativo):
    """I giocatori della lista che in questo incontro non giocano."""
    la_squadra = squadra(torneo, identificativo) or {}
    schierati = set(formazione(turno, incontro, identificativo))
    return [chi for chi in la_squadra.get("players", []) if chi not in schierati]


def nuovo_incontro(torneo, numero_turno, posto, prima, seconda):
    """Un incontro appena nato, il numero posto del turno, e le sue partite,
    con le formazioni di partenza. prima e seconda sono gli identificativi
    delle due squadre; con seconda None la prima riposa. Gli identificativi
    delle partite partono da next_match_id, che va avanti."""
    incontro = {"id": posto, "round": numero_turno, "white_team_id": prima, "black_team_id": seconda}
    if seconda is None:
        return incontro, []
    prossima = torneo.get("next_match_id") or 1
    partite = [
        {"id": prossima + tavolo - 1, "round": numero_turno, "white_player_id": None, "black_player_id": None, "result": None, "is_scheduled": False, "team_match_id": posto, "board": tavolo}
        for tavolo in range(1, scacchiere(torneo) + 1)
    ]
    torneo["next_match_id"] = prossima + len(partite)
    _mettili_alle_scacchiere(partite, formazione_di_partenza(torneo, squadra(torneo, prima)), formazione_di_partenza(torneo, squadra(torneo, seconda)))
    return incontro, partite


def _mettili_alle_scacchiere(partite, della_prima, della_seconda):
    for partita, uno, altro in zip(partite, della_prima, della_seconda, strict=True):
        if not _bianco_alla_prima(partita["board"]):
            uno, altro = altro, uno
        partita["white_player_id"], partita["black_player_id"] = uno, altro


def risultato_dell_arbitro(partita):
    """Vero se la scacchiera ha un risultato registrato, che non e' il
    forfait di un posto vuoto ne' quello dato a tavolino o da un ritiro."""
    return partita.get("result") is not None and not posto_vuoto(partita) and not partita.get("forfeit_by_award") and not partita.get("forfeit_by_withdrawal")


def risultati_dell_arbitro(turno, incontro):
    """Quante scacchiere di un incontro ne hanno uno."""
    return sum(map(risultato_dell_arbitro, partite_dell_incontro(turno, incontro)))


def scacchiere_gia_giocate(turno, incontro, identificativo, nuova):
    """Le scacchiere su cui la formazione nuova cambierebbe un giocatore che
    ha gia' un risultato dell'arbitro: prima quel risultato va tolto. Le
    partite di un incontro si possono giocare in giorni diversi, e le altre
    scacchiere si cambiano lo stesso."""
    di_adesso = formazione(turno, incontro, identificativo)
    return [p["board"] for p, prima, dopo in zip(partite_dell_incontro(turno, incontro), di_adesso, nuova, strict=True) if prima != dopo and risultato_dell_arbitro(p)]


def schiera(torneo, turno, incontro, identificativo, nuova):
    """Mette in campo una formazione nuova, cambiando le sole scacchiere
    dove cambia il giocatore: li' se ne vanno il forfait del posto vuoto e il
    PGN, che era di un'altra partita. Il turno di gioco resta programmato
    com'era, tranne dove ora manca un giocatore. Un incontro a tavolino torna
    da giocare. Un giocatore che ha gia' un risultato resta dov'e', e chi
    chiama lo ha controllato con scacchiere_gia_giocate; dopo si chiama
    tournament.aggiorna_dopo_le_squadre."""
    if scacchiere_gia_giocate(turno, incontro, identificativo, nuova):
        raise ValueError("la formazione cambia un giocatore che ha gia' un risultato")
    _senza_il_tavolino(torneo, turno, incontro)
    for partita, chi in zip(partite_dell_incontro(turno, incontro), nuova, strict=True):
        lato = "white_player_id" if squadre_ai_colori(incontro, partita)[0] == identificativo else "black_player_id"
        if partita[lato] == chi:
            continue
        togli_il_risultato(torneo, partita)
        partita[lato] = chi
        partita.pop("pgn", None)
        if posto_vuoto(partita):
            partita["is_scheduled"] = False
            partita.pop("schedule_info", None)
    partite = partite_dell_incontro(turno, incontro)
    assegna_i_posti_vuoti(torneo, partite)
    _incontri_dei_ritirati(torneo)


# ---------------------------------------------------------------------------
# I risultati delle scacchiere
# ---------------------------------------------------------------------------


def scrivi_il_risultato(torneo, partita, risultato, segno=None):
    """Il risultato di una scacchiera, nella partita e nello storico di chi
    c'e': la voce ha la forma di quelle di sempre, e contro un posto vuoto
    l'avversario e' None. segno e' la chiave che dice chi ha dato il forfait,
    se non e' stato l'arbitro; quello di prima se ne va."""
    giocatori = _giocatori(torneo)
    turno = partita.get("round")
    del_bianco_e_del_nero = PUNTI_DEL_RISULTATO[risultato]
    partita["result"] = risultato
    for vecchio in ("forfeit_by_award", "forfeit_by_withdrawal"):
        partita.pop(vecchio, None)
    if segno:
        partita[segno] = True
    if partita.get("is_scheduled"):
        partita["is_scheduled"] = False
    lati = (("white_player_id", "black_player_id", "white"), ("black_player_id", "white_player_id", "black"))
    for (chi, contro, colore), punti in zip(lati, del_bianco_e_del_nero, strict=True):
        giocatore = giocatori.get(partita.get(chi))
        if not giocatore:
            continue
        giocatore["results_history"] = [v for v in giocatore.get("results_history", []) if v.get("round") != turno]
        giocatore["results_history"].append({"round": turno, "opponent_id": partita.get(contro), "color": colore, "result": risultato, "score": punti})


def togli_il_risultato(torneo, partita):
    """La scacchiera torna da giocare, con la sua programmazione."""
    from tournament import _riporta_da_giocare

    _riporta_da_giocare(torneo, partita.get("round"), partita)
    partita.pop("forfeit_by_award", None)


def assegna_i_posti_vuoti(torneo, partite):
    """I forfait delle scacchiere a cui manca un giocatore, che nascono con la
    formazione."""
    for partita in partite:
        forfait = forfait_del_posto_vuoto(partita)
        if forfait and partita.get("result") != forfait:
            scrivi_il_risultato(torneo, partita, forfait)


def assegna_a_tavolino(torneo, turno, incontro, risultato, per_ritiro=False):
    """L'incontro intero assegnato a tavolino: la squadra che vince ha la
    vittoria piena, anche nei punti partita, e l'Elo non si muove. Le
    scacchiere senza un risultato diventano forfait, e cosi' quelle chiuse da
    un ritiro; quelle gia' giocate restano come sono, perche' per l'Elo
    valgono. In un incontro senza risultati, davanti a un posto vuoto un
    giocatore della squadra che perde non vince: sono due assenti (C.05,
    articolo 6.6). Dopo si chiama tournament.aggiorna_dopo_le_squadre."""
    _senza_il_tavolino(torneo, turno, incontro)
    cominciato = risultati_dell_arbitro(turno, incontro) > 0
    incontro["awarded"] = risultato
    if per_ritiro:
        incontro["awarded_by_withdrawal"] = True
    for partita in partite_dell_incontro(turno, incontro):
        if partita.get("forfeit_by_withdrawal"):
            togli_il_risultato(torneo, partita)
        della_prima = _bianco_alla_prima(partita["board"])
        forfait = {"1-F": "1-F" if della_prima else "F-1", "F-1": "F-1" if della_prima else "1-F"}.get(risultato, "0-0F")
        if posto_vuoto(partita) and not cominciato and partita.get("result") not in (forfait, "0-0F"):
            togli_il_risultato(torneo, partita)
            forfait = "0-0F"
        if partita.get("result") is not None:
            continue
        scrivi_il_risultato(torneo, partita, forfait, "forfeit_by_award")


def togli_il_tavolino(torneo, turno, incontro):
    """Il contrario di assegna_a_tavolino: i forfait che aveva dato tornano da
    giocare, a meno che in un girone una delle due si sia ritirata."""
    _senza_il_tavolino(torneo, turno, incontro)
    _incontri_dei_ritirati(torneo)


def _senza_il_tavolino(torneo, turno, incontro):
    incontro.pop("awarded", None)
    incontro.pop("awarded_by_withdrawal", None)
    for partita in partite_dell_incontro(turno, incontro):
        if partita.get("forfeit_by_award"):
            togli_il_risultato(torneo, partita)
            assegna_i_posti_vuoti(torneo, [partita])


def squadre_senza_giocatori(torneo, turno, incontro):
    """Le squadre di un incontro che, fra posti vuoti e forfait, non hanno
    piu' della meta' dei giocatori alla scacchiera: l'incontro non e' valido.
    Restituisce i loro identificativi. Di un incontro gia' assegnato a
    tavolino non si chiede piu'."""
    if e_il_riposo(incontro) or incontro.get("awarded"):
        return []
    assenti = Counter()
    for partita in partite_dell_incontro(turno, incontro):
        bianca, nera = squadre_ai_colori(incontro, partita)
        risultato = partita.get("result")
        assenti[bianca] += risultato in ("F-1", "0-0F") or partita.get("white_player_id") is None
        assenti[nera] += risultato in ("1-F", "0-0F") or partita.get("black_player_id") is None
    return [chi for chi in (incontro["white_team_id"], incontro["black_team_id"]) if not bastano_per_giocare(torneo, scacchiere(torneo) - assenti[chi])]


# ---------------------------------------------------------------------------
# I punti
# ---------------------------------------------------------------------------


def incontro_finito(turno, incontro):
    """Vero se ogni scacchiera ha un risultato. Il riposo lo e' da subito."""
    return all(p.get("result") is not None for p in partite_dell_incontro(turno, incontro))


def incontro_giocato(turno, incontro):
    """Vero se almeno una partita si e' giocata sulla scacchiera: un incontro
    chiuso soltanto da forfait non da' colore, e si puo' ripetere."""
    return any(p.get("result") in GIOCATE_SULLA_SCACCHIERA for p in partite_dell_incontro(turno, incontro))


def punti_partita(torneo, turno, incontro):
    """I punti partita delle due squadre, fin qui. A tavolino chi vince li ha
    tutti."""
    tavoli = float(scacchiere(torneo))
    if incontro.get("awarded"):
        return {"1-F": (tavoli, 0.0), "F-1": (0.0, tavoli)}.get(incontro["awarded"], (0.0, 0.0))
    if e_il_riposo(incontro):
        return valore_del_bye(torneo)[1], 0.0
    della_prima = della_seconda = 0.0
    for partita in partite_dell_incontro(turno, incontro):
        bianco, nero = PUNTI_DEL_RISULTATO.get(partita.get("result"), (0.0, 0.0))
        if not _bianco_alla_prima(partita["board"]):
            bianco, nero = nero, bianco
        della_prima += bianco
        della_seconda += nero
    return della_prima, della_seconda


def punti_squadra(torneo, turno, incontro):
    """I punti squadra delle due squadre, o None finche' l'incontro non e'
    finito. Se nessuna delle due ha fatto un punto non vince e non pareggia
    nessuno: erano assenti tutte e due."""
    if e_il_riposo(incontro):
        return valore_del_bye(torneo)[0], 0
    if not incontro_finito(turno, incontro):
        return None
    vittoria = impostazioni(torneo)["win_points"]
    uno, altro = punti_partita(torneo, turno, incontro)
    if uno == altro:
        return (PUNTI_DELLA_PATTA, PUNTI_DELLA_PATTA) if uno else (0, 0)
    return (vittoria, 0) if uno > altro else (0, vittoria)


def conta_l_incontro(torneo, turno, incontro):
    """Vero se l'incontro entra nei conti: quando e' finito. Il riposo di un
    girone entra col suo turno completo, come quello dei giocatori; il bye
    dello svizzero da subito."""
    if e_il_riposo(incontro):
        return not e_un_girone(torneo) or turno_completo(turno)
    return incontro_finito(turno, incontro)


def conti(torneo, fino_al_turno=None):
    """I conti di ogni squadra, per identificativo: la storia, turno per
    turno, i punti squadra, i punti partita e le penalita'.

    Ogni voce della storia ha turno, avversario (None per il riposo),
    prima (se era nominata per prima, cioe' col Bianco in prima scacchiera),
    punti squadra e punti partita, giocato (almeno una partita vera),
    tavolino, e l'incontro. Le squadre fuori classifica di un girone, e gli
    incontri contro di loro, restano fuori, C.05, articolo 6.6."""
    fuori = squadre_fuori_classifica(torneo)
    conto = {
        s["id"]: SimpleNamespace(id=s["id"], squadra=s, storia=[], punti_squadra=0.0, punti_partita=0.0, penalita_squadra=0.0, penalita_partita=0.0)
        for s in squadre(torneo)
    }
    for turno in torneo.get("rounds", []):
        if fino_al_turno is not None and (turno.get("round") or 0) > fino_al_turno:
            continue
        for incontro in incontri(turno):
            prima, seconda = incontro.get("white_team_id"), incontro.get("black_team_id")
            if fuori & {prima, seconda} or not conta_l_incontro(torneo, turno, incontro):
                continue
            della_squadra, della_partita = punti_squadra(torneo, turno, incontro), punti_partita(torneo, turno, incontro)
            giocato = incontro_giocato(turno, incontro)
            for posto, (chi, contro) in enumerate(((prima, seconda), (seconda, prima))):
                if chi not in conto:
                    continue
                conto[chi].storia.append(
                    SimpleNamespace(
                        turno=turno.get("round"),
                        avversario=contro,
                        prima=posto == 0,
                        punti_squadra=della_squadra[posto],
                        punti_partita=della_partita[posto],
                        giocato=giocato,
                        tavolino=bool(incontro.get("awarded")),
                        incontro=incontro,
                    )
                )
                conto[chi].punti_squadra += della_squadra[posto]
                conto[chi].punti_partita += della_partita[posto]
    for s in squadre(torneo):
        if s["id"] in fuori:
            continue
        for penalita in s.get("penalties") or []:
            if fino_al_turno is not None and (penalita.get("round") or 0) > fino_al_turno:
                continue
            quanti = float(penalita.get("points") or 0.0)
            if penalita.get("score") == PUNTI_PARTITA:
                conto[s["id"]].penalita_partita += quanti
            else:
                conto[s["id"]].penalita_squadra += quanti
    for voce in conto.values():
        voce.storia.sort(key=lambda v: v.turno or 0)
        voce.punti_squadra -= voce.penalita_squadra
        voce.punti_partita -= voce.penalita_partita
        voce.primario, voce.secondario = (
            (voce.punti_partita, voce.punti_squadra) if primario_a_punti_partita(torneo) else (voce.punti_squadra, voce.punti_partita)
        )
    return conto


def aggiungi_la_penalita(torneo, identificativo, punti, punteggio, motivo, turno=None):
    """Una penalita' data dall'arbitro, in punti squadra o in punti partita,
    col suo motivo e il turno di cui e': senza, quello in corso."""
    if turno is None:
        turno = torneo.get("current_round", 1) if torneo.get("rounds") else 0
    penalita = {"points": punti, "score": punteggio, "reason": motivo, "round": turno}
    squadra(torneo, identificativo).setdefault("penalties", []).append(penalita)
    return penalita


def testo_della_penalita(penalita):
    """Una penalita' come si legge nella finestra e nei report."""
    frase = _("{punti} in punti partita, turno {turno}: {motivo}") if penalita.get("score") == PUNTI_PARTITA else _("{punti} in punti squadra, turno {turno}: {motivo}")
    return frase.format(punti=f"-{numero(penalita.get('points') or 0)}", turno=penalita.get("round") or 0, motivo=penalita.get("reason") or _("senza motivo"))


def classifica_delle_squadre(torneo):
    """La classifica: una riga per squadra, dalla prima, con la posizione, i
    punti squadra, i punti partita e i valori degli spareggi, per sigla.
    Prima il punteggio primario, poi la catena degli spareggi; a pari
    punteggio primario le ritirate vengono dopo le altre, con RIT al posto
    della posizione, e le squadre fuori classifica sono in fondo. Chi e' pari
    in tutto ha la stessa posizione.

    Di un torneo concluso sono i valori salvati dalla finalizzazione, perche'
    una classifica pubblicata non cambia (decisione di Gabriele,
    10.13.19)."""
    if torneo.get("concluded") and all("final_rank" in s for s in squadre(torneo)):
        return _classifica_pubblicata(torneo)
    from criteri_a_squadre import intestazioni_delle_colonne
    from reports import criteri_di_spareggio, posizioni_con_i_pari_merito
    from spareggi_squadre import classifica_a_squadre

    criteri = criteri_di_spareggio(torneo)
    sigle = intestazioni_delle_colonne(criteri)
    gruppi, valori = classifica_a_squadre(torneo, criteri)
    fuori = [s["id"] for s in squadre(torneo) if s["id"] not in valori]
    conto = conti(torneo)
    per_numero = {s["id"]: s.get("draw_number") or 0 for s in squadre(torneo)}
    righe = []
    for posto, gruppo in enumerate([*gruppi, *([fuori] if fuori else [])]):
        for chi in sorted(gruppo, key=per_numero.get):
            suoi = conto[chi]
            righe.append(
                SimpleNamespace(
                    squadra=suoi.squadra,
                    gruppo=posto,
                    punti_squadra=suoi.punti_squadra,
                    punti_partita=suoi.punti_partita,
                    primario=suoi.primario,
                    secondario=suoi.secondario,
                    valori=dict(zip(sigle, valori.get(chi, [None] * len(sigle)), strict=True)),
                )
            )
    posizioni = posizioni_con_i_pari_merito(righe, lambda riga: riga.gruppo, lambda riga: bool(riga.squadra.get("withdrawn")))
    for riga, posizione in zip(righe, posizioni, strict=True):
        riga.posizione = "RIT" if posizione is None else posizione
    return righe


def _classifica_pubblicata(torneo):
    """La classifica di un torneo concluso, dai valori della finalizzazione. Le
    ritirate e le squadre fuori classifica, che non hanno una posizione, stanno
    dove le metterebbe la classifica in corso."""
    fuori = squadre_fuori_classifica(torneo)
    righe = []
    for s in squadre(torneo):
        punti = s.get("final_match_points") or 0, s.get("final_game_points") or 0
        primario, secondario = reversed(punti) if primario_a_punti_partita(torneo) else punti
        righe.append(
            SimpleNamespace(squadra=s, posizione=s["final_rank"], punti_squadra=punti[0], punti_partita=punti[1], primario=primario, secondario=secondario, valori=dict(s.get("final_tiebreaks") or {}))
        )

    def ordine(riga):
        posizione = riga.posizione if isinstance(riga.posizione, int) else 0
        return riga.squadra["id"] in fuori, -riga.primario, bool(riga.squadra.get("withdrawn")), posizione, riga.squadra.get("final_order") or 0, riga.squadra.get("draw_number") or 0

    return sorted(righe, key=ordine)


# ---------------------------------------------------------------------------
# I ritiri
# ---------------------------------------------------------------------------


def incontri_della_squadra(torneo, identificativo):
    """Gli incontri di una squadra in tutto il torneo, senza i riposi, come
    coppie di turno e incontro."""
    return [
        (turno, incontro)
        for turno in torneo.get("rounds", [])
        for incontro in incontri(turno)
        if not e_il_riposo(incontro) and identificativo in (incontro.get("white_team_id"), incontro.get("black_team_id"))
    ]


def giocati_e_previsti(torneo, identificativo):
    """Quanti incontri una squadra ha giocato, e quanti ne aveva in
    calendario: giocato vuol dire finito, e con almeno una partita vera. Un
    incontro a meta', che ha finito il ritiro, non lo e': la risposta e' la
    stessa prima e dopo il ritiro."""
    suoi = incontri_della_squadra(torneo, identificativo)
    giocati = 0
    for turno, incontro in suoi:
        dal_ritiro = any(p.get("forfeit_by_withdrawal") for p in partite_dell_incontro(turno, incontro))
        giocati += incontro_finito(turno, incontro) and incontro_giocato(turno, incontro) and not dal_ritiro
    return giocati, len(suoi)


def squadre_fuori_classifica(torneo):
    """Le squadre ritirate da un girone con meno della meta' degli incontri
    giocati, C.05, articolo 6.6: escono dalla classifica, e gli incontri con
    loro non danno punti a nessuno. Le partite giocate valgono per l'Elo."""
    if not e_un_girone(torneo):
        return frozenset()
    return frozenset(s["id"] for s in squadre(torneo) if s.get("withdrawn") and not resta_in_classifica(*giocati_e_previsti(torneo, s["id"])))


def partite_fuori_classifica(torneo):
    """Le partite che non danno punti, quelle degli incontri con una squadra
    fuori classifica, come coppie di giocatore e turno. Si guarda l'incontro e
    non l'avversario, che davanti a un posto vuoto non c'e'."""
    fuori = squadre_fuori_classifica(torneo)
    if not fuori:
        return frozenset()
    return frozenset(
        (chi, turno.get("round"))
        for turno in torneo.get("rounds", [])
        for incontro in incontri(turno)
        if fuori & {incontro.get("white_team_id"), incontro.get("black_team_id")}
        for partita in partite_dell_incontro(turno, incontro)
        for chi in (partita.get("white_player_id"), partita.get("black_player_id"))
        if chi is not None
    )


def nessun_risultato(torneo):
    """Vero se il torneo non ha ancora un risultato: i forfait dei posti
    vuoti, che nascono col calendario, non lo sono."""
    return not any(incontro.get("awarded") or risultati_dell_arbitro(turno, incontro) for turno in torneo.get("rounds", []) for incontro in incontri(turno))


def ritira_la_squadra(torneo, identificativo):
    """Il ritiro di una squadra. In un girone gli incontri che mancano li
    vincono a tavolino le avversarie, C.05, articolo 6.6; in uno svizzero non
    si abbina piu'. Restituisce quanti incontri sono cambiati. Dopo si chiama
    tournament.aggiorna_dopo_le_squadre, come per l'annullamento."""
    squadra(torneo, identificativo)["withdrawn"] = True
    return _incontri_dei_ritirati(torneo)


def annulla_il_ritiro_della_squadra(torneo, identificativo):
    """La squadra torna in gioco, e gli incontri che il ritiro aveva chiuso
    tornano da giocare, tranne quelli con un'altra ritirata."""
    la_squadra = squadra(torneo, identificativo)
    la_squadra["withdrawn"] = False
    return _incontri_dei_ritirati(torneo)


def _incontri_dei_ritirati(torneo):
    """Porta gli incontri di un girone allo stato che vogliono i ritiri di
    adesso, qualunque sia l'ordine in cui sono arrivati. Un incontro senza
    risultati dell'arbitro si assegna intero; in uno cominciato diventano
    forfait le sole scacchiere che mancano, e il punteggio lo danno le
    scacchiere. Non tocca gli incontri finiti e quelli assegnati
    dall'arbitro."""
    if not e_un_girone(torneo):
        return 0
    fuori_gara = ritirate(torneo)
    cambiati = 0
    for turno in torneo.get("rounds", []):
        for incontro in incontri(turno):
            if e_il_riposo(incontro) or (incontro.get("awarded") and not incontro.get("awarded_by_withdrawal")):
                continue
            partite = partite_dell_incontro(turno, incontro)
            dal_ritiro = incontro.get("awarded_by_withdrawal") or any(p.get("forfeit_by_withdrawal") for p in partite)
            if incontro_finito(turno, incontro) and not dal_ritiro:
                continue
            voluto = {(True, True): "0-0F", (True, False): "F-1", (False, True): "1-F"}.get((incontro["white_team_id"] in fuori_gara, incontro["black_team_id"] in fuori_gara))
            prima = (incontro.get("awarded"), [p.get("result") for p in partite])
            _senza_il_tavolino(torneo, turno, incontro)
            for partita in partite:
                if partita.get("forfeit_by_withdrawal"):
                    togli_il_risultato(torneo, partita)
            if voluto and risultati_dell_arbitro(turno, incontro):
                for partita in partite:
                    if partita.get("result") is None:
                        della_prima = _bianco_alla_prima(partita["board"])
                        rovescio = {"1-F": "F-1", "F-1": "1-F"}
                        scrivi_il_risultato(torneo, partita, voluto if della_prima else rovescio.get(voluto, voluto), "forfeit_by_withdrawal")
            elif voluto:
                assegna_a_tavolino(torneo, turno, incontro, voluto, per_ritiro=True)
            cambiati += prima != (incontro.get("awarded"), [p.get("result") for p in partite])
    return cambiati


# ---------------------------------------------------------------------------
# I turni
# ---------------------------------------------------------------------------


def turno_a_squadre(torneo, numero_turno, coppie):
    """Un turno nuovo, come dizionario del json, dalle coppie di squadre
    nell'ordine dei tavoli: la prima di ogni coppia ha il Bianco in prima
    scacchiera, e quella che riposa ha None accanto. I forfait dei posti vuoti
    ci sono da subito."""
    from models import Match, Round

    gli_incontri, partite = [], []
    for posto, (prima, seconda) in enumerate(coppie, 1):
        incontro, sue = nuovo_incontro(torneo, numero_turno, posto, prima, seconda)
        gli_incontri.append(incontro)
        partite += sue
    turno = Round(round=numero_turno, matches=[Match.from_dict(p) for p in partite], team_matches=gli_incontri).to_dict()
    assegna_i_posti_vuoti(torneo, turno["matches"])
    return turno


# ---------------------------------------------------------------------------
# La classifica per scacchiera
# ---------------------------------------------------------------------------


def classifica_per_scacchiera(torneo, performance=None):
    """La classifica individuale di ogni scacchiera, come dizionario dal
    numero della scacchiera alle righe, dalla migliore.

    Si ordina per percentuale di punti, poi per performance (decisione di
    Gabriele del 22 dicembre 2026). Un giocatore sta nella scacchiera su cui
    ha giocato di piu', e a pari numero nella piu' alta. Nella percentuale
    entrano anche i forfait, vinti e persi; per il minimo di partite, la meta'
    dei turni, valgono le partite giocate e le vittorie a forfait, come nel
    regolamento del Mondiale a squadre delle scuole. Gli incontri con una
    squadra fuori classifica non contano, come nella classifica delle
    squadre. performance e' una funzione che la da' per un giocatore. Chi e'
    pari in tutto ha la stessa posizione, che e' None per chi non arriva al
    minimo."""
    from reports import posizioni_con_i_pari_merito

    if performance is None:
        from stats import calculate_performance_rating

        tutti = _giocatori(torneo)

        def performance(giocatore):
            return calculate_performance_rating(giocatore, tutti)

    tavoli_di, punti_di, giocate_di, valide_di = {}, Counter(), Counter(), Counter()
    fuori = squadre_fuori_classifica(torneo)
    for turno in torneo.get("rounds", []):
        senza_valore = {i.get("id") for i in incontri(turno) if fuori & {i.get("white_team_id"), i.get("black_team_id")}}
        for partita in turno.get("matches", []):
            if partita.get("result") not in PUNTI_DEL_RISULTATO or partita.get("team_match_id") in senza_valore:
                continue
            vera = partita["result"] in GIOCATE_SULLA_SCACCHIERA
            for chi, punti in zip((partita.get("white_player_id"), partita.get("black_player_id")), PUNTI_DEL_RISULTATO[partita["result"]], strict=True):
                if chi is None:
                    continue
                tavoli_di.setdefault(chi, Counter())[partita.get("board") or 1] += 1
                punti_di[chi] += punti
                giocate_di[chi] += 1
                valide_di[chi] += vera or punti > 0
    minimo = (len(torneo.get("rounds", [])) if e_un_girone(torneo) else int(torneo.get("total_rounds") or 0)) / 2
    tutti = _giocatori(torneo)
    righe = {}
    for chi, tavoli in tavoli_di.items():
        giocatore = tutti.get(chi)
        if not giocatore:
            continue
        tavolo = min(tavoli, key=lambda t: (-tavoli[t], t))
        righe.setdefault(tavolo, []).append(
            SimpleNamespace(
                giocatore=giocatore,
                squadra=squadra_del_giocatore(torneo, chi) or {},
                punti=punti_di[chi],
                partite=giocate_di[chi],
                percentuale=100.0 * punti_di[chi] / giocate_di[chi],
                performance=performance(giocatore),
                in_classifica=valide_di[chi] >= minimo,
            )
        )
    for sue in righe.values():
        sue.sort(key=lambda r: (not r.in_classifica, -r.percentuale, -(r.performance or 0), nome_del_giocatore(r.giocatore).lower()))
        for riga, posizione in zip(sue, posizioni_con_i_pari_merito(sue, lambda r: (r.percentuale, r.performance), lambda r: not r.in_classifica), strict=True):
            riga.posizione = posizione
    return dict(sorted(righe.items()))


def performance_per_scacchiera(torneo):
    """La performance di ogni giocatore nella classifica per scacchiera, dal
    suo identificativo. Le partite con una squadra fuori classifica non
    contano nemmeno qui: per chi ne ha si calcola, e per gli altri e' la loro
    performance_rating, di tutte le partite. None per chi non ha finito
    sulla scacchiera nessuna partita che conta."""
    from stats import calculate_performance_rating

    senza_valore = partite_fuori_classifica(torneo)
    tutti = {p.get("id"): p for p in torneo.get("players", [])}

    def performance(giocatore):
        storia = giocatore.get("results_history") or []
        valide = [v for v in storia if (giocatore.get("id"), v.get("round")) not in senza_valore]
        if not any(v.get("result") in GIOCATE_SULLA_SCACCHIERA for v in valide):
            return None
        if len(valide) == len(storia):
            return giocatore.get("performance_rating")
        return calculate_performance_rating({**giocatore, "results_history": valide}, tutti)

    return {chi: performance(giocatore) for chi, giocatore in tutti.items()}
