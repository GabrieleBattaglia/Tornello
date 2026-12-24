import math
import re
from collections import Counter
from datetime import datetime
from itertools import accumulate

from config import DATE_FORMAT_ISO, DEFAULT_ELO, DEFAULT_K_FACTOR
from gironi import e_un_girone
from squadre import e_a_squadre, scacchiere, squadre_in_gioco
from utils import elo_nei_conti, format_points, get_player_by_id


def is_forfeit_result(result_str):
    """
    Vero se il risultato indica una partita non giocata: 1-F, F-1 o 0-0F.
    I punti assegnati per forfait valgono in classifica ma non concorrono
    al calcolo della variazione Elo e della performance.
    """
    return "F" in str(result_str or "").upper()


# Tabella FIDE che converte la percentuale di punteggio nella differenza di
# performance. Esisteva in due copie, e la seconda, dentro _get_dp_map, si
# fermava a 0.89: il criterio di spareggio TPR, e di conseguenza APRO,
# ricadeva sul valore di ripiego piu' o meno 800 per quasi tutti i
# giocatori. Una copia sola, usata da entrambe le funzioni.
DP_FIDE = {
    1.0: 800,
    0.99: 677,
    0.98: 589,
    0.97: 538,
    0.96: 501,
    0.95: 470,
    0.94: 444,
    0.93: 422,
    0.92: 401,
    0.91: 383,
    0.90: 366,
    0.89: 351,
    0.88: 336,
    0.87: 322,
    0.86: 309,
    0.85: 296,
    0.84: 284,
    0.83: 273,
    0.82: 262,
    0.81: 251,
    0.80: 240,
    0.79: 230,
    0.78: 220,
    0.77: 211,
    0.76: 202,
    0.75: 193,
    0.74: 184,
    0.73: 175,
    0.72: 166,
    0.71: 158,
    0.70: 149,
    0.69: 141,
    0.68: 133,
    0.67: 125,
    0.66: 117,
    0.65: 110,
    0.64: 102,
    0.63: 95,
    0.62: 87,
    0.61: 80,
    0.60: 72,
    0.59: 65,
    0.58: 57,
    0.57: 50,
    0.56: 43,
    0.55: 36,
    0.54: 29,
    0.53: 21,
    0.52: 14,
    0.51: 7,
    0.50: 0,
    0.49: -7,
    0.48: -14,
    0.47: -21,
    0.46: -29,
    0.45: -36,
    0.44: -43,
    0.43: -50,
    0.42: -57,
    0.41: -65,
    0.40: -72,
    0.39: -80,
    0.38: -87,
    0.37: -95,
    0.36: -102,
    0.35: -110,
    0.34: -117,
    0.33: -125,
    0.32: -133,
    0.31: -141,
    0.30: -149,
    0.29: -158,
    0.28: -166,
    0.27: -175,
    0.26: -184,
    0.25: -193,
    0.24: -202,
    0.23: -211,
    0.22: -220,
    0.21: -230,
    0.20: -240,
    0.19: -251,
    0.18: -262,
    0.17: -273,
    0.16: -284,
    0.15: -296,
    0.14: -309,
    0.13: -322,
    0.12: -336,
    0.11: -351,
    0.10: -366,
    0.09: -383,
    0.08: -401,
    0.07: -422,
    0.06: -444,
    0.05: -470,
    0.04: -501,
    0.03: -538,
    0.02: -589,
    0.01: -677,
    0.0: -800,
}


# La tabella 8.1.2 del regolamento FIDE sul rating (B.02, in vigore dal 1
# marzo 2024), che converte la differenza di rating D nella probabilita' di
# punteggio PD, cioe' il punteggio atteso di una partita. Ogni riga ha la D
# piu' alta della riga e la PD del giocatore piu' forte, H, in centesimi; il
# piu' debole, L, ha 100 meno quella PD. Oltre 735 punti la PD e' 1,00 e
# 0,00. La tabella 7.1.2 del regolamento sul rating rapid e blitz (dal 1
# marzo 2024) ha gli stessi valori, riga per riga. I centesimi tengono esatto
# il calcolo della variazione, che con le frazioni del calcolatore, come
# 0,15, potrebbe cadere dall'altra parte di un arrotondamento. Dalla 10.19.5
# (issue 73) il punteggio atteso viene da qui, come vogliono l'articolo
# 8.3.2 a e il 7.3.2 a, e anche la performance perfetta, il PTP, come vuole
# l'articolo 10.3 del regolamento FIDE sugli spareggi (C.07): fino alla
# 10.19.0 veniva dalla formula logistica 1/(1+10^(D/400)), che se ne
# allontana di poco, per esempio 0,882 invece di 0,89 con D 350.
TABELLA_PD_FIDE = (
    (3, 50),
    (10, 51),
    (17, 52),
    (25, 53),
    (32, 54),
    (39, 55),
    (46, 56),
    (53, 57),
    (61, 58),
    (68, 59),
    (76, 60),
    (83, 61),
    (91, 62),
    (98, 63),
    (106, 64),
    (113, 65),
    (121, 66),
    (129, 67),
    (137, 68),
    (145, 69),
    (153, 70),
    (162, 71),
    (170, 72),
    (179, 73),
    (188, 74),
    (197, 75),
    (206, 76),
    (215, 77),
    (225, 78),
    (235, 79),
    (245, 80),
    (256, 81),
    (267, 82),
    (278, 83),
    (290, 84),
    (302, 85),
    (315, 86),
    (328, 87),
    (344, 88),
    (357, 89),
    (374, 90),
    (391, 91),
    (411, 92),
    (432, 93),
    (456, 94),
    (484, 95),
    (517, 96),
    (559, 97),
    (619, 98),
    (735, 99),
)
# Oltre l'ultima riga, D piu' di 735, la PD del piu' forte e' 1,00.
PD_OLTRE_LA_TABELLA = 100

# Articolo 8.3.1 del regolamento FIDE sul rating (B.02), in vigore dal 1
# ottobre 2025: una differenza di rating di piu' di 400 punti conta come una
# di 400 per i giocatori sotto 2650; da 2650 in su si usa la differenza vera.
# Nell'articolo 7.3.1 del regolamento rapid e blitz (dal 1 marzo 2024) la
# soglia dei 400 vale per tutti.
DIFFERENZA_MASSIMA = 400
ELO_SENZA_SOGLIA_STANDARD = 2650
# Articolo 7.3.1 del regolamento FIDE sul rating rapid e blitz, in vigore dal
# 1 dicembre 2024: una partita fra due giocatori con una differenza di rating
# di 600 punti o piu' non si valuta, se almeno uno dei due ha piu' di 2600
# nella lista della cadenza.
DIFFERENZA_NON_VALUTATA = 600
ELO_DELLA_PARTITA_NON_VALUTATA = 2600


# I campi della scheda del database da cui viene il fattore K di ogni
# cadenza, dalla 10.13.54 (issue 65): il K FIDE importato della cadenza,
# gli Elo della cadenza, il primo che vale, con l'Elo FIDE della cadenza che
# hanno le schede piu' vecchie, e il campo delle partite giocate della
# cadenza. Negli standard le partite sono quelle di games_played, che conta
# tutte le cadenze, meno quelle dei rapid e dei blitz.
CAMPI_DEL_FATTORE_K = {
    "standard": ("fide_k_factor", ("current_elo",), None),
    "rapid": ("fide_rapid_k", ("elo_rapid", "fide_elo_rapid"), "games_played_rapid"),
    "blitz": ("fide_blitz_k", ("elo_blitz", "fide_elo_blitz"), "games_played_blitz"),
}


def _cadenza_del_fattore_k(category):
    categoria = str(category or "standard").lower()
    return categoria if categoria in CAMPI_DEL_FATTORE_K else "standard"


def campo_partite_della_cadenza(category):
    """Il campo della scheda del database che conta le partite giocate nei
    tornei di quella cadenza: games_played_rapid nei rapid,
    games_played_blitz nei blitz, None negli standard, che non ne hanno uno
    loro. Alla finalizzazione di un rapid o di un blitz le partite del
    torneo si sommano a games_played, come in tutte le cadenze, e anche a
    questo campo, dalla 10.13.54 (issue 65): prima nessuno contava le
    partite di una cadenza, e le schede piu' vecchie non hanno il campo."""
    return CAMPI_DEL_FATTORE_K[_cadenza_del_fattore_k(category)][2]


def partite_della_cadenza(player_data_dict, category):
    """Le partite giocate della scheda nei tornei di quella cadenza, da cui
    il fattore K conta le trenta partite: nei rapid e nei blitz il campo di
    campo_partite_della_cadenza, zero se manca; negli standard games_played,
    che conta tutte le cadenze, meno le partite dei rapid e dei blitz. Un
    valore che non e' un numero vale zero."""

    def numero(chiave):
        try:
            return max(0, int(player_data_dict.get(chiave) or 0))
        except (ValueError, TypeError):
            return 0

    campo = campo_partite_della_cadenza(category)
    if campo:
        return numero(campo)
    return max(0, numero("games_played") - numero("games_played_rapid") - numero("games_played_blitz"))


def get_k_factor(player_data_dict, tournament_start_date_str, category="standard"):
    """
    Determina il K-Factor FIDE. Ora dà priorità al valore ufficiale FIDE se presente nel DB,
    altrimenti lo calcola basandosi sulle regole.
    Dalla 10.13.54 (issue 65, decisione di Gabriele come arbitro) il K e'
    quello della cadenza del torneo, category: i campi li dice
    CAMPI_DEL_FATTORE_K. Nei rapid e nei blitz vale il K FIDE della cadenza,
    fide_rapid_k o fide_blitz_k, se e' valido; altrimenti le regole
    dell'articolo 7.3.3 del regolamento FIDE sul rating rapid e blitz (dal
    1 marzo 2024), le stesse dell'articolo 8.3.3 di quello standard (B.02),
    sull'Elo e sulle partite della cadenza. Chi non ha l'Elo della cadenza
    e' nuovo in quella lista, e ha 40. Fino alla 10.13.53 il K di un rapid o
    di un blitz si calcolava dai dati standard: K FIDE standard, Elo
    principale e partite di tutte le cadenze. Negli standard le partite sono
    quelle dei soli tornei standard (partite_della_cadenza).
    """
    if not player_data_dict:
        return DEFAULT_K_FACTOR
    categoria = _cadenza_del_fattore_k(category)
    campo_k, campi_elo, _campo_partite = CAMPI_DEL_FATTORE_K[categoria]
    # --- NUOVA LOGICA DI PRIORITÀ ---
    # Se abbiamo un K-Factor ufficiale dalla FIDE, usiamo quello e basta.
    fide_k = player_data_dict.get(campo_k)
    if fide_k is not None and fide_k in [10, 20, 40]:  # I valori K validi
        return fide_k
    # --- FINE NUOVA LOGICA ---

    # Se non c'è un K-Factor FIDE, procedi con la logica di calcolo esistente...
    if categoria == "standard":
        try:
            elo = float(player_data_dict.get("current_elo", DEFAULT_ELO))
        except (ValueError, TypeError):
            elo = DEFAULT_ELO
    else:
        elo = 0.0
        for campo_elo in campi_elo:
            try:
                elo = float(player_data_dict.get(campo_elo) or 0)
            except (ValueError, TypeError):
                elo = 0.0
            if elo:
                break
        # Senza l'Elo della cadenza il giocatore e' nuovo in quella lista:
        # K 40, articolo 7.3.3, anche se e' segnato come esperto.
        if not elo:
            return 40

    games_played = partite_della_cadenza(player_data_dict, categoria)
    is_experienced = player_data_dict.get("experienced", False)
    birth_date_str = player_data_dict.get("birth_date")
    # K 40 per tutti fino alla fine dell'anno del diciottesimo compleanno,
    # finche' l'Elo resta sotto 2300: articolo 8.3.3 del regolamento FIDE sul
    # rating (B.02) e 7.3.3 di quello rapid e blitz. Conta l'anno, non l'eta':
    # nato nel 2008, un giocatore ha 40 per tutto il 2026, anche dopo il
    # compleanno. Fino alla 10.13.54 valeva solo fino al compleanno, con
    # l'eta' compiuta alla data di inizio del torneo (10.13.55, issue 65).
    giovane = False
    if birth_date_str and tournament_start_date_str:
        try:
            nascita = datetime.strptime(birth_date_str, DATE_FORMAT_ISO)
            inizio = datetime.strptime(tournament_start_date_str, DATE_FORMAT_ISO)
            giovane = inizio.year <= nascita.year + 18
        except (ValueError, TypeError):
            pass

    if games_played < 30 and not is_experienced:
        return 40
    if giovane and elo < 2300:
        return 40
    if elo < 2400 and not ha_raggiunto_2400(player_data_dict, categoria):
        return 20
    return 10


def ha_raggiunto_2400(player_data_dict, category="standard"):
    """Vero se l'Elo della cadenza del giocatore, nel database, e' gia'
    arrivato a 2400 in una finalizzazione: una voce dello storico con il
    campo di quella cadenza, elo_field, che valeva almeno 2400 prima del
    torneo, elo_before, o dopo, elo_after. Per l'articolo 8.3.3 del
    regolamento FIDE sul rating (B.02) e il 7.3.3 di quello rapid e blitz il
    K e' 10 una volta che il rating pubblicato e' arrivato a 2400, anche se
    poi scende (10.13.56, issue 65): fino alla 10.13.55 un giocatore sceso
    sotto 2400 tornava a 20. Le voci scritte prima della 10.13.4 non hanno
    l'Elo, e non contano."""
    campo = campo_elo_della_cadenza(_cadenza_del_fattore_k(category))
    for voce in player_data_dict.get("tournaments_played") or []:
        if not isinstance(voce, dict) or voce.get("elo_field") != campo:
            continue
        for chiave in ("elo_before", "elo_after"):
            try:
                if float(voce.get(chiave) or 0) >= 2400:
                    return True
            except (ValueError, TypeError):
                continue
    return False


def centesimi_della_tabella(differenza):
    """La probabilita' di punteggio PD della tabella 8.1.2 del regolamento
    FIDE sul rating (B.02), la stessa della 7.1.2 di quello rapid e blitz,
    in centesimi, per la differenza di rating differenza, cioe' il rating
    del giocatore meno quello dell'avversario: la PD del piu' forte se e'
    zero o positiva, 100 meno quella PD se e' negativa. La differenza si usa
    intera, senza la soglia dei 400 punti: chi la vuole la applica prima,
    come centesimi_attesi; il PTP la usa cosi', perche' l'articolo 10.3 del
    regolamento FIDE sugli spareggi (C.07) vuole tutta la scala."""
    distanza = abs(differenza)
    centesimi = PD_OLTRE_LA_TABELLA
    for massimo, valore in TABELLA_PD_FIDE:
        if distanza <= massimo:
            centesimi = valore
            break
    return centesimi if differenza >= 0 else 100 - centesimi


def differenza_con_la_soglia(differenza, player_elo, category="standard"):
    """La differenza di rating, il rating del giocatore meno quello
    dell'avversario, che conta per il punteggio atteso del giocatore, per
    l'articolo 8.3.1 del regolamento FIDE sul rating (B.02) negli standard
    e il 7.3.1 di quello rapid e blitz nei rapid e nei blitz: oltre 400
    punti, in piu' o in meno, conta come 400. Negli standard, dal 1 ottobre
    2025, la soglia vale soltanto per i giocatori sotto 2650: con player_elo
    da 2650 in su la differenza resta quella vera. Nei rapid e nei blitz
    vale per tutti. La soglia la decide il rating del giocatore di cui si
    calcola la variazione: in una partita fra un 2700 e un 2200 il primo
    conta 500 punti, il secondo 400. Fino alla 10.19.0 (issue 73) la soglia
    valeva per tutti anche negli standard."""
    if _cadenza_del_fattore_k(category) == "standard" and player_elo >= ELO_SENZA_SOGLIA_STANDARD:
        return differenza
    return max(-DIFFERENZA_MASSIMA, min(DIFFERENZA_MASSIMA, differenza))


def centesimi_attesi(player_elo, opponent_elo, category="standard"):
    """Il punteggio atteso del giocatore contro l'avversario, in centesimi,
    dalla tabella della cadenza del torneo, category: la 8.1.2 del
    regolamento FIDE sul rating (B.02) negli standard e la 7.1.2 di quello
    rapid e blitz, che ha gli stessi valori, come vogliono gli articoli
    8.3.2 a e 7.3.2 a; la differenza passa prima dalla soglia dei 400 punti
    di differenza_con_la_soglia. Per esempio con D da 345 a 357 il piu'
    forte ha 89 e il piu' debole 11. Gli Elo devono essere numeri."""
    giocatore = float(player_elo)
    differenza = differenza_con_la_soglia(giocatore - float(opponent_elo), giocatore, category)
    return centesimi_della_tabella(differenza)


def partita_non_valutata(player_elo, opponent_elo, category="standard"):
    """Vero se la partita, valida per il resto, non si valuta per la regola
    dei 600 punti dell'articolo 7.3.1 del regolamento FIDE sul rating rapid
    e blitz, in vigore dal 1 dicembre 2024: nei rapid e nei blitz, una
    partita fra due giocatori con una differenza di rating di 600 punti o
    piu' non si valuta se almeno uno dei due ha piu' di 2600 nella lista
    della cadenza. La differenza e' quella vera, senza la soglia dei 400; i
    rating sono gli Elo di partenza del torneo, quelli della cadenza. Negli
    standard la regola non c'e'. Nata con la 10.19.5 (issue 73)."""
    if _cadenza_del_fattore_k(category) == "standard":
        return False
    giocatore, avversario = float(player_elo), float(opponent_elo)
    return abs(giocatore - avversario) >= DIFFERENZA_NON_VALUTATA and max(giocatore, avversario) > ELO_DELLA_PARTITA_NON_VALUTATA


def calculate_expected_score(player_elo, opponent_elo, category="standard"):
    """Il punteggio atteso di un giocatore contro un avversario, come
    frazione, per esempio 0,89: centesimi_attesi diviso 100, con la tabella
    e la soglia della cadenza del torneo, category. Dalla 10.19.5 (issue
    73): fino alla 10.19.0 veniva dalla formula logistica, con la soglia dei
    400 punti per tutti. Con Elo non validi da' 0,5."""
    try:
        return centesimi_attesi(player_elo, opponent_elo, category) / 100
    except (ValueError, TypeError):
        print(
            _(
                "Warning: Elo non valido ({player_elo} o {opponent_elo}) nel calcolo atteso."
            ).format(player_elo=player_elo, opponent_elo=opponent_elo)
        )
        return 0.5  # Ritorna 0.5 in caso di Elo non validi


def _elo_di_partenza(player):
    """L'Elo di partenza del giocatore, initial_elo, come numero: DEFAULT_ELO
    se manca o non e' un numero, come un Elo null, come in
    calculate_elo_change. Dalla correzione della issue 83 il numero lo da'
    elo_nei_conti di utils, la funzione dei conti di tutto Tornello, con la
    stessa regola. Dalla correzione della issue 97 passano da qui tutti i
    conti di questo modulo, e una chiave che manca, come puo' averla un file
    scritto a mano, vale come un null: fino alla 10.20.0 gli avversari di chi
    non l'aveva lasciavano fuori la partita con lui, e l'RTNG e il TPN gli
    davano 0."""
    return elo_nei_conti(player.get("initial_elo"))


def partite_valide_per_elo(player, tournament_players_dict, avvisa=None, category="standard"):
    """Le partite del giocatore che concorrono alla variazione Elo, come
    coppie (Elo di partenza dell'avversario, punteggio). Restano fuori i bye,
    le voci senza avversario o senza punteggio, le partite non giocate, cioe'
    vinte o perse a forfait, e quelle con un avversario che non si trova o
    che ha un Elo o un punteggio non validi; per queste ultime avvisa, se
    c'e', riceve il motivo. calculate_elo_change calcola la variazione su
    queste partite, e dalla 10.13.7 la finalizzazione le guarda per decidere
    se l'Elo della cadenza di un rapid o di un blitz puo' nascere: una
    funzione sola, perche' le due scelte non si separino.
    Dalla 10.19.5 (issue 73) nei rapid e nei blitz, category, restano fuori
    anche le partite che la regola dei 600 punti dell'articolo 7.3.1 non
    valuta, partita_non_valutata: non entrano nella variazione e nemmeno
    nelle partite giocate del database. Contano anche le partite di un
    giocatore ritirato, giocate prima del ritiro."""
    partite = []
    elo_del_giocatore = _elo_di_partenza(player)
    for result_entry in player.get("results_history") or []:
        opponent_id = result_entry.get("opponent_id")
        score = result_entry.get("score")

        # Salta BYE e partite senza avversario o punteggio valido
        if opponent_id is None or opponent_id == "BYE_PLAYER_ID" or score is None:
            continue

        # Salta le partite non giocate (1-F, F-1, 0-0F): il punto assegnato per
        # forfait vale in classifica ma non concorre alla variazione Elo.
        if is_forfeit_result(result_entry.get("result")):
            continue

        opponent = tournament_players_dict.get(opponent_id)
        if not opponent:
            if avvisa:
                avvisa(
                    _(
                        "Warning: Avversario {opponent_id} non trovato o Elo mancante per calcolo Elo."
                    ).format(opponent_id=opponent_id)
                )
            continue

        try:
            # Dalla correzione della issue 83 l'Elo dell'avversario passa da
            # elo_nei_conti di utils: un Elo null, che un file del torneo
            # scritto a mano puo' avere, o uno che non e' un numero, vale
            # DEFAULT_ELO, come nello start rank e come l'Elo del giocatore
            # stesso. Con il codice fino alla 10.19.73 la partita sarebbe
            # rimasta fuori, con un Warning nel prompt dei comandi, dalla
            # variazione Elo e dalle partite giocate dell'avversario, ma un
            # Elo null qui non arrivava: la finestra non apriva il torneo, e
            # la console lo cambiava aprendolo, fino alla stessa versione
            # (models.Player.from_dict). Lo stesso vale per la performance,
            # l'ARO, il TPR, il PTP e l'APRO.
            opponent_elo = _elo_di_partenza(opponent)
            score = float(score)
        except (ValueError, TypeError):
            if avvisa:
                avvisa(
                    _(
                        "Warning: Elo avversario ({}) o score ({}) non validi per partita contro {}."
                    ).format(opponent.get("initial_elo"), score, opponent_id)
                )
            continue

        # La regola dei 600 punti dei rapid e dei blitz (articolo 7.3.1).
        if partita_non_valutata(elo_del_giocatore, opponent_elo, category):
            continue

        partite.append((opponent_elo, score))
    return partite


def partite_giocate_nel_torneo(player, tournament_players_dict, category="standard"):
    """Quante partite del torneo la finalizzazione somma alle partite
    giocate della scheda del database, games_this_tournament: le partite
    valide per l'Elo di partite_valide_per_elo, cioe' quelle su cui si
    calcola la variazione. Dalla 10.13.53 (issue 65) restano fuori, oltre ai
    bye, anche le partite non giocate, vinte o perse a forfait, in tutte le
    cadenze: le partite non giocate, per forfait o per qualunque altro
    motivo, non contano, dice l'articolo 5.1 del regolamento FIDE sul
    rating (B.02, dal 1 marzo 2024), e allo stesso modo l'articolo 4.1 di
    quello rapid e blitz. Fino alla 10.13.52 contavano, e un giocatore
    arrivava prima alle trenta partite dopo le quali il fattore K scende da
    40 a 20. La finestra e la console passano tutte e due da qui.
    category e' la cadenza del torneo: dalla 10.19.5 (issue 73) nei rapid e
    nei blitz una partita che la regola dei 600 punti non valuta non conta."""
    return len(partite_valide_per_elo(player, tournament_players_dict, category=category))


def calculate_elo_change(player, tournament_players_dict, category="standard"):
    """Calcola la variazione Elo per un giocatore basata sulle partite del torneo.
    Dalla 10.19.5 (issue 73) segue alla lettera l'articolo 8.3.2 del
    regolamento FIDE sul rating (B.02) negli standard e il 7.3.2 di quello
    rapid e blitz nei rapid e nei blitz, secondo la cadenza del torneo,
    category: per ogni partita valida il punteggio atteso PD dalla tabella,
    centesimi_attesi, con la soglia dei 400 punti della cadenza; Delta R e'
    il punteggio meno PD, la somma dei Delta R per K e' la variazione,
    arrotondata all'intero con lo 0,5 che si allontana dallo zero (articoli
    8.3.4 e 7.3.4). Il conto si fa in centesimi, esatto. Fino alla 10.19.0 il
    punteggio atteso veniva dalla formula logistica, con la soglia dei 400
    per tutti. La finestra e la console passano tutte e due da qui."""
    if not player or "results_history" not in player:
        print(
            _(
                "Warning: Dati giocatore incompleti per calcolo Elo ({player_id})."
            ).format(player_id=player.get("id", _("ID Mancante")))
        )
        return 0

    # --- USA IL K-FACTOR SPECIFICO DEL GIOCATORE ---
    # Questo K viene determinato in finalize_tournament e salvato in p['k_factor']
    # Usiamo DEFAULT_K_FACTOR come fallback se non trovato (non dovrebbe succedere)
    k = player.get("k_factor")
    if k is None:
        k = DEFAULT_K_FACTOR
    # --- FINE MODIFICA K-FACTOR ---
    # La somma dei Delta R, punteggio meno PD, in centesimi.
    scarto_in_centesimi = 0
    games_played_count = 0  # Rinomina variabile locale per chiarezza
    initial_elo = player.get("initial_elo")
    try:
        # Un Elo di partenza null vale DEFAULT_ELO senza l'avviso, come per
        # gli avversari: dalla correzione della issue 83 la console lo tiene
        # null, come la finestra, e l'avviso sarebbe uscito a ogni
        # salvataggio, che ricalcola la colonna Elo Var. Un valore che non e'
        # un numero ha l'avviso come prima.
        if initial_elo is None:
            initial_elo = DEFAULT_ELO
        initial_elo = float(initial_elo)
    except (ValueError, TypeError):
        print(
            _(
                "Warning: Elo iniziale non valido ({elo}) per giocatore {player_id}. Usato {default_elo}."
            ).format(
                elo=initial_elo,
                player_id=player.get("id", _("ID Mancante")),
                default_elo=DEFAULT_ELO,
            )
        )
        initial_elo = DEFAULT_ELO

    # Le partite valide per l'Elo le sceglie partite_valide_per_elo, la
    # stessa funzione che la finalizzazione usa per l'Elo della cadenza.
    for opponent_elo, score in partite_valide_per_elo(
        player, tournament_players_dict, avvisa=print, category=category
    ):
        scarto_in_centesimi += round(score * 100) - centesimi_attesi(initial_elo, opponent_elo, category)
        games_played_count += 1  # Conta solo partite valide per Elo

    if games_played_count == 0:
        return 0

    # Il tetto del fattore K: se K per il numero n delle partite supera
    # 700, K diventa il numero intero piu' grande per cui K per n non supera
    # 700, come dicono l'articolo 8.3.3 del regolamento FIDE sul rating
    # (B.02) e il 7.3.3 di quello rapid e blitz. Il regolamento conta le
    # partite di un periodo di rating; qui sono quelle valide del torneo.
    # Il K della scheda, in k_factor, resta quello delle regole. Fino alla
    # 10.13.56 il tetto non c'era (10.13.57, issue 65).
    if k * games_played_count > 700:
        k = 700 // games_played_count

    # La variazione, K per la somma dei Delta R (articoli 8.3.2 d e 7.3.2 d),
    # in centesimi, arrotondata all'intero con lo 0,5 che si allontana dallo
    # zero (articoli 8.3.4 e 7.3.4): 22,50 diventa 23, e -22,50 diventa -23.
    variazione_in_centesimi = k * scarto_in_centesimi
    interi, resto = divmod(abs(variazione_in_centesimi), 100)
    if resto >= 50:
        interi += 1
    return int(interi) if variazione_in_centesimi >= 0 else -int(interi)


def performance_dalla_media(media, differenza):
    """La performance di un torneo, articoli 10.1 e 10.2 del C.07: la media
    degli avversari arrotondata all'intero, col mezzo in su, cioe' l'ARO, piu'
    la differenza di rating della tabella. Fino alla 12.0.0 si arrotondava la
    somma, e con una media che finiva per ,5 a volte mancava un punto (issue
    105)."""
    return math.floor(media + 0.5) + differenza


def percentuale_per_la_tabella(frazione):
    """La frazione dei punti fatti, al centesimo, col mezzo in su, per cercare
    la differenza di rating in DP_FIDE. L'articolo 10.2 del C.07 rimanda alla
    tabella senza dire come si arrotonda; per la stessa tabella lo dice il
    regolamento dei titoli, B.01, articolo 1.4.9. Fino alla 12.1.0 i giocatori
    usavano round, che a meta' a volte scende e a volte sale: 5 punti su 8, il
    62,5%, valevano 62, e 7 su 8 valevano 88 (issue 112). Il primo arrotondamento
    toglie gli errori della virgola mobile."""
    return math.floor(round(frazione * 100, 6) + 0.5) / 100


def calculate_performance_rating(player, tournament_players_dict):
    """Calcola la Performance Rating di un giocatore."""
    if not player or "results_history" not in player:
        # Ritorna l'Elo iniziale se non ci sono dati sufficienti
        return round(_elo_di_partenza(player))
    opponent_elos = []
    total_score = 0.0
    games_played_for_perf = 0
    initial_elo = _elo_di_partenza(player)
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        score = result_entry.get("score")
        # Salta BYE e partite senza avversario o punteggio
        if opponent_id is None or opponent_id == "BYE_PLAYER_ID" or score is None:
            continue
        # Salta le partite non giocate (1-F, F-1, 0-0F): il punto assegnato per
        # forfait vale in classifica ma non concorre alla performance.
        if is_forfeit_result(result_entry.get("result")):
            continue
        opponent = tournament_players_dict.get(opponent_id)
        if not opponent:
            print(
                _(
                    "Warning: Avversario {opponent_id} non trovato o Elo mancante per calcolo Performance."
                ).format(opponent_id=opponent_id)
            )
            continue
        try:
            # Un Elo null vale DEFAULT_ELO, come in partite_valide_per_elo,
            # dalla correzione della issue 83.
            opponent_elo = _elo_di_partenza(opponent)
            total_score += float(score)
            opponent_elos.append(opponent_elo)
            games_played_for_perf += 1
        except (ValueError, TypeError):
            print(
                _(
                    "Warning: Dati non validi (Elo avversario {elo}) o score ({score}) per partita vs {opponent_id} nel calcolo performance."
                ).format(
                    elo=opponent.get("initial_elo"),
                    score=score,
                    opponent_id=opponent_id,
                )
            )
            continue
    if games_played_for_perf == 0:
        # Se non ci sono state partite valide, ritorna l'Elo iniziale
        return round(initial_elo)
    # Calcola media Elo avversari
    avg_opponent_elo = sum(opponent_elos) / games_played_for_perf
    # Calcola percentuale punteggio
    score_percentage = total_score / games_played_for_perf
    dp_map = DP_FIDE
    lookup_p = percentuale_per_la_tabella(score_percentage)
    # Gestisce casi limite
    lookup_p = max(lookup_p, 0.0)
    lookup_p = min(lookup_p, 1.0)
    # Ottieni dp dalla mappa, con fallback a +/- 800 per sicurezza
    dp = dp_map.get(lookup_p, 800 if lookup_p > 0.5 else -800)
    return performance_dalla_media(avg_opponent_elo, dp)


# Articolo 16 del regolamento FIDE sugli spareggi, in vigore dal 1 marzo 2026:
# trattamento dei turni non giocati negli spareggi che si basano sui risultati
# degli avversari, cioe' Buchholz, Sonneborn-Berger e le loro varianti.
# Fino alla versione 9.3.22 Tornello saltava del tutto quei turni, che e' la
# regola precedente al 2023 e produce classifiche non conformi.
BYE_ID = "BYE_PLAYER_ID"
# Le cinque categorie dell'articolo 16.2.
CAT_BYE_ABBINATORE = "bye_abbinatore"  # 16.2.1, bye assegnato dall'abbinatore
CAT_VITTORIA_FORFAIT = "vittoria_forfait"  # 16.2.2
CAT_BYE_RICHIESTO = "bye_richiesto"  # 16.2.3, seguito da almeno un turno giocato
CAT_SCONFITTA_FORFAIT = "sconfitta_forfait"  # 16.2.4
CAT_BYE_FINALE = "bye_finale"  # 16.2.5, seguito solo da turni non disponibili
# Turni non disponibili al gioco, i VUR dell'articolo 16.1.2.
CATEGORIE_VUR = frozenset({CAT_BYE_RICHIESTO, CAT_SCONFITTA_FORFAIT, CAT_BYE_FINALE})
CATEGORIE_FORFAIT = frozenset({CAT_VITTORIA_FORFAIT, CAT_SCONFITTA_FORFAIT})


def _players_dict(torneo):
    return torneo.get("players_dict") or {p["id"]: p for p in torneo.get("players", [])}


def _numero_float(valore, ripiego=0.0):
    try:
        return float(valore)
    except (ValueError, TypeError):
        return ripiego


def _turni_con_risultati(torneo):
    """Numeri dei turni in cui almeno una partita ha un risultato.
    Un turno appena generato non conta ancora per gli spareggi."""
    turni = set()
    for round_data in torneo.get("rounds", []):
        numero = round_data.get("round")
        if numero is None:
            continue
        for partita in round_data.get("matches", []):
            if partita.get("result"):
                turni.add(int(numero))
                break
    return sorted(turni)


def _ha_partita_in_attesa(torneo, player_id, numero_turno):
    """Vero se in quel turno il giocatore ha una partita ancora senza
    risultato: il turno e' in corso per lui, non un turno non giocato."""
    for round_data in torneo.get("rounds", []):
        if round_data.get("round") != numero_turno:
            continue
        for partita in round_data.get("matches", []):
            if player_id in (
                partita.get("white_player_id"),
                partita.get("black_player_id"),
            ):
                return not partita.get("result")
    return False


def categorie_turni_non_giocati(player_id, torneo, turni=None):
    """Classifica i turni non giocati dal giocatore secondo l'articolo 16.2.
    Restituisce un dizionario numero di turno, categoria."""
    giocatore = get_player_by_id(torneo, player_id)
    if not giocatore:
        return {}
    if turni is None:
        turni = _turni_con_risultati(torneo)
    ultimo_turno = int(torneo.get("total_rounds") or (turni[-1] if turni else 0))
    storico = {}
    for voce in giocatore.get("results_history", []):
        numero = voce.get("round")
        if numero is not None:
            storico[int(numero)] = voce

    categorie = {}
    for turno in turni:
        voce = storico.get(turno)
        if voce is None:
            # Nessuna traccia del turno: e' un bye a zero punti, che
            # l'articolo 16.1.1 equipara a un bye richiesto. E' il caso di
            # ogni turno successivo al ritiro di un giocatore.
            if _ha_partita_in_attesa(torneo, player_id, turno):
                continue
            categorie[turno] = CAT_BYE_RICHIESTO
            continue
        risultato = str(voce.get("result") or "").upper()
        if voce.get("opponent_id") == BYE_ID or risultato == "BYE":
            categorie[turno] = CAT_BYE_ABBINATORE
        elif "F" in risultato:
            punti = _numero_float(voce.get("score"))
            categorie[turno] = (
                CAT_VITTORIA_FORFAIT if punti > 0 else CAT_SCONFITTA_FORFAIT
            )

    # Un bye richiesto diventa della categoria 16.2.5 se e' nell'ultimo turno
    # del torneo o se dopo di esso ci sono soltanto altri turni non disponibili.
    for turno, categoria in list(categorie.items()):
        if categoria != CAT_BYE_RICHIESTO:
            continue
        successivi = [t for t in turni if t > turno]
        if (
            turno >= ultimo_turno
            or not successivi
            or all(categorie.get(t) in CATEGORIE_VUR for t in successivi)
        ):
            categorie[turno] = CAT_BYE_FINALE
    return categorie


def punteggio_aggiustato(player_id, torneo, turni=None):
    """Punteggio del giocatore come lo vedono gli spareggi dei suoi avversari,
    secondo l'articolo 16.3. Cambia solo per i turni della categoria 16.2.5,
    che vanno valutati come patte: e' il caso dei turni successivi a un ritiro."""
    giocatore = get_player_by_id(torneo, player_id)
    if not giocatore:
        return 0.0
    punteggio = _numero_float(giocatore.get("points"))
    categorie = categorie_turni_non_giocati(player_id, torneo, turni)
    for turno, categoria in categorie.items():
        if categoria != CAT_BYE_FINALE:
            continue
        voce_punti = 0.0
        for voce in giocatore.get("results_history", []):
            if voce.get("round") == turno:
                voce_punti = _numero_float(voce.get("score"))
                break
        punteggio += 0.5 - voce_punti
    return punteggio


def contributi_spareggio(player_id, torneo):
    """Contributi da usare per Buchholz, Sonneborn-Berger e varianti, uno per
    ogni turno, secondo gli articoli 16.3 e 16.4.
    Ogni contributo e' un dizionario con il turno, il punteggio dell'avversario
    reale o fittizio, i punti fatti dal giocatore in quel turno e l'indicazione
    se il turno era fra quelli non disponibili al gioco."""
    giocatore = get_player_by_id(torneo, player_id)
    if not giocatore:
        return []
    giocatori = _players_dict(torneo)
    turni = _turni_con_risultati(torneo)
    if not turni:
        return []
    categorie = categorie_turni_non_giocati(player_id, torneo, turni)
    punti_giocatore = _numero_float(giocatore.get("points"))
    # Articolo 16.4.2: il fittizio non puo' valere piu' di una patta per ogni
    # turno del torneo.
    tetto_patte = 0.5 * int(torneo.get("total_rounds") or len(turni))
    storico = {}
    for voce in giocatore.get("results_history", []):
        numero = voce.get("round")
        if numero is not None:
            storico[int(numero)] = voce

    contributi = []
    for turno in turni:
        voce = storico.get(turno)
        categoria = categorie.get(turno)
        punti_del_turno = _numero_float(voce.get("score")) if voce else 0.0
        if categoria is None:
            if not voce:
                continue
            avversario = giocatori.get(voce.get("opponent_id"))
            if not avversario:
                continue
            contributi.append(
                {
                    "turno": turno,
                    "punteggio": punteggio_aggiustato(
                        voce.get("opponent_id"), torneo, turni
                    ),
                    "punti": punti_del_turno,
                    "vur": False,
                    "elo": _numero_float(avversario.get("initial_elo"), DEFAULT_ELO),
                }
            )
            continue
        # Turno non giocato: l'articolo 16.4 lo valuta come una partita contro
        # un avversario fittizio che ha il punteggio del giocatore stesso.
        tetto = tetto_patte
        if categoria in CATEGORIE_FORFAIT and voce:
            avversario_previsto = voce.get("opponent_id")
            if avversario_previsto and avversario_previsto in giocatori:
                # Articolo 16.4.1: per i forfait il tetto e' il punteggio
                # aggiustato dell'avversario che era stato abbinato.
                tetto = punteggio_aggiustato(avversario_previsto, torneo, turni)
        contributi.append(
            {
                "turno": turno,
                "punteggio": min(punti_giocatore, tetto),
                "punti": punti_del_turno,
                "vur": categoria in CATEGORIE_VUR,
                "elo": None,
            }
        )
    return contributi


def taglia_i_contributi(contributi, bassi, alti=0):
    """I contributi che restano dopo i tagli, articoli 14 e 16.5. Ogni
    contributo e' il punteggio dell'avversario, quello che si somma, e se
    viene da un turno non giocato per scelta. Il meno significativo e' quello
    dell'avversario con meno punti, e fra piu' avversari pari il piu' basso
    (14.1.1). Con dei turni non giocati per scelta si toglie il piu' alto fra
    quello e il piu' basso venuto da uno di quei turni; se gia' quello viene da
    uno di loro, sono lo stesso (16.5). Ne resta sempre almeno uno. La usano
    anche le squadre."""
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


def compute_buchholz(player_id, torneo):
    """Buchholz totale, articoli 8.1 e 16 del regolamento FIDE sugli spareggi.
    Somma i punteggi degli avversari; i turni non giocati dal giocatore
    contano come partite contro un avversario fittizio, e i turni non giocati
    degli avversari sono valutati secondo l'articolo 16.3."""
    contributi = contributi_spareggio(player_id, torneo)
    if not contributi:
        return 0.0
    return float(format_points(sum(c["punteggio"] for c in contributi)))


def compute_buchholz_cut1(player_id, torneo):
    """Buchholz Cut-1: toglie il contributo meno significativo, dando la
    precedenza a quello piu' basso fra i turni non disponibili al gioco,
    come vuole l'eccezione dell'articolo 16.5."""
    return compute_buchholz_generic(player_id, torneo, cut1=True)


def giocata_sulla_scacchiera(result_entry):
    """Vero per una partita giocata sulla scacchiera: con un avversario, e
    non un bye o un forfait. Sono le sole che contano nella media dell'ARO,
    come vuole l'articolo 10.1 del regolamento FIDE sugli spareggi (C.07, in
    vigore dal 1 marzo 2026): la media dei rating degli avversari "played
    over the board". Fino alla 10.13.17 l'ARO contava anche gli avversari
    delle partite vinte o perse a forfait, 1-F, F-1 e 0-0F, che performance
    e variazione Elo escludevano gia'."""
    opponent_id = result_entry.get("opponent_id")
    return (
        bool(opponent_id)
        and opponent_id != "BYE_PLAYER_ID"
        and not is_forfeit_result(result_entry.get("result"))
    )


def compute_aro(player_id, torneo):
    """Calcola l'Average Rating of Opponents (ARO) basato sull'Elo iniziale,
    sulle sole partite giocate sulla scacchiera (articolo 10.1 di C.07)."""
    opponent_elos = []
    player = get_player_by_id(torneo, player_id)
    if not player:
        return None  # Non possiamo calcolare ARO
    players_dict = torneo.get(
        "players_dict", {p["id"]: p for p in torneo.get("players", [])}
    )
    opponent_ids_encountered = set()

    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if (
            giocata_sulla_scacchiera(result_entry)
            and opponent_id not in opponent_ids_encountered
        ):
            opponent = players_dict.get(opponent_id)
            if opponent:
                # Un Elo null vale DEFAULT_ELO, come in partite_valide_per_elo,
                # dalla correzione della issue 83: con il codice fino alla
                # 10.19.73 l'avversario sarebbe rimasto fuori dalla media,
                # con un Warning.
                opponent_elos.append(_elo_di_partenza(opponent))
                opponent_ids_encountered.add(opponent_id)
            # else: Giocatore non trovato o senza Elo iniziale, non includere in ARO

    if not opponent_elos:
        return None  # Nessun avversario valido trovato

    # Calcola la media e arrotonda all'intero
    aro = sum(opponent_elos) / len(opponent_elos)
    return round(aro)


def get_initial_elo_for_tournament(player_db_data: dict, category: str) -> float:
    """
    Risolve l'Elo iniziale di un giocatore per un torneo in base alla categoria.
    Gerarchia:
    - Blitz: elo_blitz -> current_elo -> elo_club -> DEFAULT_ELO (1399)
    - Rapid: elo_rapid -> current_elo -> elo_club -> DEFAULT_ELO (1399)
    - Standard: current_elo -> elo_club -> DEFAULT_ELO (1399)
    """
    category_lower = category.lower()

    # 1. Cerca elo specifico della cadenza
    elo = 0
    if category_lower == "blitz":
        elo = player_db_data.get("elo_blitz", 0) or player_db_data.get(
            "fide_elo_blitz", 0
        )
    elif category_lower == "rapid":
        elo = player_db_data.get("elo_rapid", 0) or player_db_data.get(
            "fide_elo_rapid", 0
        )

    # 2. Cerca Elo Standard (current_elo)
    if not elo:
        elo = player_db_data.get("current_elo", 0) or player_db_data.get("elo", 0)

    # 3. Cerca Elo Club
    if not elo:
        elo = player_db_data.get("elo_club", 0)

    # 4. Fallback al default
    if not elo:
        elo = DEFAULT_ELO

    return float(elo)


def campo_elo_della_cadenza(category) -> str:
    """Il campo della scheda del database che riceve la variazione Elo di un
    torneo alla finalizzazione: elo_blitz nei blitz, elo_rapid nei rapid,
    current_elo negli standard. E' il primo campo che
    get_initial_elo_for_tournament guarda per l'Elo di partenza, e una
    categoria mancante vale standard, come li'. Fino alla 10.13.3 la
    variazione andava sempre su current_elo, anche nei rapid e nei blitz;
    dalla 10.13.4 va sull'Elo della cadenza, per decisione di Gabriele come
    arbitro, nella finestra e nella console. La finalizzazione scrive il
    campo nella voce dello storico, elo_field, e lo storno della riapertura
    la toglie da li'."""
    categoria = str(category or "standard").lower()
    if categoria == "blitz":
        return "elo_blitz"
    if categoria == "rapid":
        return "elo_rapid"
    return "current_elo"


def elo_a_cui_sommare_la_variazione(player_db_data: dict, category) -> int:
    """L'Elo della scheda a cui la finalizzazione somma la variazione del
    torneo, per scriverla nel campo di campo_elo_della_cadenza.
    Negli standard e' current_elo, come e' sempre stato: DEFAULT_ELO se manca
    o non e' un numero. Nei rapid e nei blitz e' l'Elo della cadenza, e se il
    giocatore non lo ha, perche' manca o vale zero, si fa come per l'Elo di
    partenza del torneo, con get_initial_elo_for_tournament: l'Elo FIDE della
    cadenza, poi current_elo, poi l'Elo club, poi DEFAULT_ELO. Cosi' l'Elo
    della cadenza nasce dall'Elo con cui il giocatore ha cominciato il
    torneo, piu' la variazione, e current_elo resta com'e'."""
    try:
        if campo_elo_della_cadenza(category) == "current_elo":
            return int(player_db_data.get("current_elo", DEFAULT_ELO))
        return int(get_initial_elo_for_tournament(player_db_data, str(category)))
    except (ValueError, TypeError):
        return int(DEFAULT_ELO)


def parse_time_control(time_control_str: str) -> dict | None:
    """
    Parsa una stringa di controllo del tempo (es. "15+10", "90+30", "3+2")
    e restituisce un dizionario strutturato con minuti, incremento e valore PGN,
    oppure None se non è valida.
    """
    import re

    time_control_str = time_control_str.strip()

    # Riconosce formati tipo "15+10", "90 + 30", "15" (senza incremento)
    match = re.match(r"^(\d+)(?:\s*\+\s*(\d+))?$", time_control_str)
    if not match:
        return None

    minutes = int(match.group(1))
    increment = int(match.group(2)) if match.group(2) else 0

    if minutes < 0 or increment < 0:
        return None

    # Conversione in secondi per il valore PGN
    seconds = minutes * 60
    pgn_value = f"{seconds}+{increment}"

    return {"minutes": minutes, "increment": increment, "pgn_value": pgn_value}


def classify_tournament_category(minutes: int, increment: int) -> str:
    """
    Classifica il torneo in base al tempo di riflessione calcolato su 60 mosse:
    Tempo Totale (in minuti) = minuti + incremento.
    - Blitz: Tempo Totale <= 10 minuti
    - Rapid: 10 < Tempo Totale < 60 minuti
    - Standard (Classical): Tempo Totale >= 60 minuti
    """
    total_time = minutes + increment
    if total_time <= 10:
        return "blitz"
    if total_time < 60:
        return "rapid"
    return "standard"


def tempo_da_mostrare(torneo):
    """Il tempo di riflessione del torneo con la sua cadenza, per esempio
    60 min + 30 sec (Standard), nella lingua in uso, e N/D se manca. Per
    l'albero, i dati del torneo e la classifica: gli ultimi due, fino alla
    10.21.0, lo scrivevano ciascuno a modo suo, e in italiano (issue 99)."""
    tempo = torneo.get("time_control")
    if not tempo:
        return _("N/D")
    minuti, incremento = (tempo.get("minutes", 60), tempo.get("increment", 0)) if isinstance(tempo, dict) else (60, 0)
    cadenza = torneo.get("tournament_category") or classify_tournament_category(minuti, incremento)
    nomi = {"standard": _("Standard"), "rapid": _("Rapid"), "blitz": _("Blitz")}
    cadenza = nomi.get(cadenza.lower(), cadenza.capitalize())
    if isinstance(tempo, dict):
        return _("{} min + {} sec ({})").format(minuti, incremento, cadenza)
    return f"{tempo} ({cadenza})"


def compute_sonneborn_berger(player_id, torneo):
    """Sonneborn-Berger, articoli 9.1 e 16: per ogni turno il punteggio
    dell'avversario, reale o fittizio, moltiplicato per i punti che il
    giocatore ha fatto in quel turno."""
    contributi = contributi_spareggio(player_id, torneo)
    if not contributi:
        return 0.0
    totale = sum(c["punteggio"] * c["punti"] for c in contributi)
    # Niente format_points qui: arrotonda a un decimale, mentre il
    # Sonneborn-Berger e' un prodotto che cade spesso sui quarti di punto e
    # serve intero per ordinare la classifica.
    return round(totale, 4)


def compute_direct_encounter(player_id, torneo):
    """Calcola il punteggio dello scontro diretto contro i giocatori a pari
    punti, sulle sole partite giocate sulla scacchiera: nello svizzero
    l'articolo 6.1.1 del C.07 toglie i forfait. E' il valore di un giocatore
    da solo, come se lo scontro diretto fosse il primo criterio: quello della
    classifica, che dipende da chi e' ancora pari, viene da
    spareggi_svizzero."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0.0

    try:
        player_points = float(player.get("points", 0.0))
    except (ValueError, TypeError):
        player_points = 0.0

    players = torneo.get("players", [])
    # Trova gli ID dei giocatori a pari punti (escluso se stesso)
    tied_player_ids = set()
    for p in players:
        if p.get("id") != player_id:
            try:
                p_pts = float(p.get("points", 0.0))
            except (ValueError, TypeError):
                p_pts = 0.0
            if p_pts == player_points:
                tied_player_ids.add(p.get("id"))

    if not tied_player_ids:
        return 0.0

    de_score = 0.0
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if opponent_id in tied_player_ids and giocata_sulla_scacchiera(result_entry):
            score = result_entry.get("score")
            if score is not None:
                try:
                    de_score += float(score)
                except (ValueError, TypeError):
                    pass
    return float(format_points(de_score))


def compute_played_rounds_rep(player_id, torneo):
    """REP, articolo 7.6: i turni del torneo meno quelli che il giocatore ha
    scelto di non giocare, cioe' i bye chiesti, da mezzo punto o da zero, e le
    sconfitte a forfait. Una vittoria a forfait e il bye dell'abbinatore
    restano. Fino alla 12.0.0 contava le sole partite giocate (issue 102)."""
    if not get_player_by_id(torneo, player_id):
        return 0
    turni = _turni_con_risultati(torneo)
    categorie = categorie_turni_non_giocati(player_id, torneo, turni)
    return int(torneo.get("total_rounds") or len(turni)) - sum(
        categoria in CATEGORIE_VUR for categoria in categorie.values()
    )


def compute_number_of_wins(player_id, torneo):
    """Calcola il maggior numero di vittorie conseguite (incluse a tavolino/forfeit)."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    wins = 0
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if opponent_id == "BYE_PLAYER_ID":
            continue

        score = result_entry.get("score")
        if score is not None:
            try:
                score_val = float(score)
            except (ValueError, TypeError):
                score_val = 0.0

            if score_val == 1.0:
                wins += 1
    return wins


def compute_number_of_blacks(player_id, torneo):
    """Calcola il maggior numero di partite effettivamente disputate con il Nero."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    blacks = 0
    for result_entry in player.get("results_history", []):
        if result_entry.get("color") == "black":
            opponent_id = result_entry.get("opponent_id")
            if not opponent_id or opponent_id == "BYE_PLAYER_ID":
                continue

            result_str = result_entry.get("result")
            if result_str:
                result_upper = str(result_str).upper()
                if "F" in result_upper or "BYE" in result_upper:
                    continue
            blacks += 1
    return blacks


def compute_cumulative(player_id, torneo):
    """Calcola la somma dei punteggi progressivi turno per turno (criterio cumulativo)."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0.0

    history_sorted = sorted(
        player.get("results_history", []), key=lambda x: x.get("round", 0)
    )

    cumulative_sum = 0.0
    running_total = 0.0
    for result in history_sorted:
        score = result.get("score")
        if score is not None:
            try:
                running_total += float(score)
            except (ValueError, TypeError):
                pass
        cumulative_sum += running_total

    return float(format_points(cumulative_sum))


# ---------------------------------------------------------------------------
# FIDE Tiebreak Criteria – Additional Compute Functions
# ---------------------------------------------------------------------------


def compute_buchholz_generic(
    player_id, torneo, cut1=False, cut2=False, median1=False, median2=False
):
    """Buchholz con i modificatori dell'articolo 14, cioe' Cut-1, Cut-2,
    Median-1 e Median-2, calcolato sui contributi dell'articolo 16.
    I tagli in basso seguono l'eccezione dell'articolo 16.5: quando il
    giocatore ha turni non disponibili al gioco si toglie prima il contributo
    piu' basso proveniente da quei turni."""
    contributi = contributi_spareggio(player_id, torneo)
    if not contributi:
        return 0.0

    # Quanti contributi togliere, dai meno e dai piu' significativi. Fra i
    # modificatori ne vale uno solo, il primo.
    bassi, alti = next(
        (quanti for acceso, quanti in ((cut1, (1, 0)), (cut2, (2, 0)), (median1, (1, 1)), (median2, (2, 2))) if acceso),
        (0, 0),
    )
    restano = taglia_i_contributi([(c["punteggio"], c["punteggio"], c["vur"]) for c in contributi], bassi, alti)
    return float(format_points(sum(contributo for _avversario, contributo, _vur in restano)))


def compute_wins_all(player_id, torneo):
    """WIN: conta TUTTE le vittorie (score == 1.0), inclusi BYE e forfeit."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    wins = 0
    for result_entry in player.get("results_history", []):
        score = result_entry.get("score")
        if score is not None:
            try:
                if float(score) == 1.0:
                    wins += 1
            except (ValueError, TypeError):
                pass
    return wins


def compute_wins_otb(player_id, torneo):
    """WON: conta le vittorie 'over the board' (no BYE, no forfeit)."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    wins = 0
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if not opponent_id or opponent_id == "BYE_PLAYER_ID":
            continue

        result_str = str(result_entry.get("result", "")).upper()
        if "F" in result_str or "BYE" in result_str:
            continue

        score = result_entry.get("score")
        if score is not None:
            try:
                if float(score) == 1.0:
                    wins += 1
            except (ValueError, TypeError):
                pass
    return wins


def compute_black_wins(player_id, torneo):
    """BWG: conta le vittorie OTB con il Nero (esclude forfeit)."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    wins = 0
    for result_entry in player.get("results_history", []):
        if result_entry.get("color") != "black":
            continue

        opponent_id = result_entry.get("opponent_id")
        if not opponent_id or opponent_id == "BYE_PLAYER_ID":
            continue

        result_str = str(result_entry.get("result", "")).upper()
        if "F" in result_str:
            continue

        score = result_entry.get("score")
        if score is not None:
            try:
                if float(score) == 1.0:
                    wins += 1
            except (ValueError, TypeError):
                pass
    return wins


def punteggi_progressivi(giocatore, torneo):
    """I punteggi di un giocatore alla fine di ogni turno, articolo 7.5: anche
    di quelli in cui non ha giocato, o la sua partita e' ancora da giocare,
    fino all'ultimo turno con un risultato. La usano anche i gironi."""
    ultimo = max((v.get("round") or 0 for g in torneo.get("players", []) for v in g.get("results_history", [])), default=0)
    punti = {}
    for voce in giocatore.get("results_history", []):
        punti[voce.get("round")] = punti.get(voce.get("round"), 0.0) + _numero_float(voce.get("score"))
    return list(accumulate(punti.get(turno, 0.0) for turno in range(1, ultimo + 1)))


def compute_progressive_scores(player_id, torneo, cut1=False):
    """PS, articolo 7.5: la somma dei punteggi alla fine di ogni turno. Con
    Cut-1, articolo 14.1.1, esce il punteggio dopo il primo turno, e quello
    soltanto. Fino alla 12.0.0 i punti del primo turno uscivano da tutti i
    turni (issue 109)."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0.0
    parziali = punteggi_progressivi(player, torneo)
    return float(format_points(sum(parziali[1:] if cut1 else parziali)))


def punti_standard(giocatore):
    """STD, articolo 7.7: uno per ogni turno in cui il giocatore fa piu' punti
    dell'avversario, o ne riceve senza giocare piu' di quelli di una patta;
    mezzo per ogni turno in cui ne fa altrettanti. Nel doppio forfait, due
    sconfitte a forfait, nessuno riceve niente. La usano anche i gironi."""
    totale = 0.0
    for voce in giocatore.get("results_history", []):
        # In una partita fra due giocatori fare piu' punti dell'avversario e'
        # farne piu' di mezzo; per un bye e un forfait e' la stessa soglia.
        punti = _numero_float(voce.get("score"))
        totale += 1.0 if punti > 0.5 else 0.5 if punti == 0.5 else 0.0
    return totale


def compute_standard_points(player_id, torneo):
    """STD, i punti standard. Fino alla 12.0.0 il bye non contava (issue
    109)."""
    player = get_player_by_id(torneo, player_id)
    return punti_standard(player) if player else 0.0


def compute_tournament_pairing_number(player_id, torneo):
    """TPN: numero di abbinamento (seeding) del giocatore.

    Ordina tutti i giocatori per (-initial_elo, cognome, nome) e restituisce
    la posizione 1-based.
    """
    players = torneo.get("players", [])
    if not players:
        return 0

    def sort_key(p):
        # Dalla correzione della issue 83 l'Elo passa da elo_nei_conti di
        # utils: un Elo null vale DEFAULT_ELO, come nello start rank, e il
        # TPN coincide con il numero di partenza degli abbinamenti; con il
        # codice fino alla 10.19.73 sarebbe valso 0. Dalla correzione della
        # issue 97 vale lo stesso per un Elo che manca, che valeva ancora 0.
        elo = _elo_di_partenza(p)
        last = str(p.get("last_name", "")).lower()
        first = str(p.get("first_name", "")).lower()
        return (-elo, last, first)

    sorted_players = sorted(players, key=sort_key)

    for idx, p in enumerate(sorted_players, start=1):
        if p.get("id") == player_id:
            return idx

    return 0


def compute_average_opponent_buchholz(player_id, torneo):
    """AOB: media del Buchholz degli avversari giocati OTB.

    Per ogni avversario reale (no BYE, no forfeit), calcola il suo Buchholz
    e fa la media, senza arrotondarla: l'articolo 8.2 non lo chiede, e
    arrotondata all'intero, come fino alla 12.0.0, metteva pari due giocatori
    che non lo erano (issue 109).
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    opp_buchholz_values = []
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if not opponent_id or opponent_id == "BYE_PLAYER_ID":
            continue

        result_str = str(result_entry.get("result", "")).upper()
        if "F" in result_str or "BYE" in result_str:
            continue

        # Calcola il Buchholz dell'avversario
        opp_bh = compute_buchholz(opponent_id, torneo)
        opp_buchholz_values.append(opp_bh)

    if not opp_buchholz_values:
        return 0

    return sum(opp_buchholz_values) / len(opp_buchholz_values)


def _torneo_con_ultimo_turno_pari(torneo):
    """Copia del torneo in cui tutte le partite dell'ultimo turno abbinato
    sono patte, anche quelle ancora da giocare: e' per sapere il valore prima
    che si giochino che il Fore Buchholz esiste. Fino alla 12.0.0 quelle senza
    risultato non contavano (issue 109).
    Costruire il torneo virtuale e riusare il calcolo dell'articolo 16 evita
    di avere una seconda implementazione degli spareggi da tenere allineata."""
    ultimo_turno = max(
        (r["round"] for r in torneo.get("rounds", []) if r.get("round") is not None),
        default=torneo.get("current_round", 1),
    )
    rounds = []
    avversari = {}
    for round_data in torneo.get("rounds", []):
        copia_round = dict(round_data)
        if copia_round.get("round") == ultimo_turno:
            partite = []
            for partita in copia_round.get("matches", []):
                bianco, nero = partita.get("white_player_id"), partita.get("black_player_id")
                if partita.get("result") != "BYE" and nero not in (None, BYE_ID):
                    partita = {**partita, "result": "1/2-1/2"}
                    avversari[bianco], avversari[nero] = (nero, "white"), (bianco, "black")
                partite.append(partita)
            copia_round["matches"] = partite
        rounds.append(copia_round)

    giocatori = []
    for originale in torneo.get("players", []):
        storico = originale.get("results_history", [])
        dell_ultimo = [
            voce for voce in storico
            if voce.get("round") == ultimo_turno and voce.get("opponent_id") not in (None, BYE_ID)
        ]
        contro, colore = avversari.get(originale.get("id")) or (
            (dell_ultimo[0]["opponent_id"], dell_ultimo[0].get("color")) if dell_ultimo else (None, None)
        )
        if contro is None:
            giocatori.append(originale)
            continue
        patta = {"round": ultimo_turno, "opponent_id": contro, "color": colore, "result": "1/2-1/2", "score": 0.5}
        giocatori.append(
            {
                **originale,
                "results_history": [voce for voce in storico if voce not in dell_ultimo] + [patta],
                "points": _numero_float(originale.get("points")) + 0.5 - sum(_numero_float(voce.get("score")) for voce in dell_ultimo),
            }
        )
    return {**torneo, "rounds": rounds, "players": giocatori, "players_dict": {p["id"]: p for p in giocatori}}


def compute_fore_buchholz(player_id, torneo, cut1=False):
    """FB, Fore-Buchholz: il Buchholz che si otterrebbe se tutte le partite
    dell'ultimo turno finissero in parita'. E' una variante del Buchholz,
    quindi segue le stesse regole dell'articolo 16 sui turni non giocati."""
    return compute_buchholz_generic(
        player_id, _torneo_con_ultimo_turno_pari(torneo), cut1=cut1
    )


def compute_sonneborn_berger_generic(player_id, torneo, cut1=False):
    """Sonneborn-Berger con il modificatore Cut-1, calcolato sui contributi
    dell'articolo 16. Il taglio toglie il contributo dell'avversario con meno
    punti (14.1.1), con l'eccezione dell'articolo 16.5 per i turni non giocati
    per scelta. Fino alla 12.0.0 toglieva il prodotto piu' basso (issue
    109)."""
    contributi = [(c["punteggio"], c["punteggio"] * c["punti"], c["vur"]) for c in contributi_spareggio(player_id, torneo)]
    if not contributi:
        return 0.0
    return round(sum(prodotto for _avversario, prodotto, _vur in taglia_i_contributi(contributi, int(cut1))), 4)


def compute_aro_generic(player_id, torneo, cut1=False):
    """ARO con supporto modificatore Cut-1.

    Raccoglie gli Elo iniziali degli avversari delle partite giocate sulla
    scacchiera, senza bye e forfait (articolo 10.1 di C.07, dalla 10.13.18).
    Se cut1, rimuove il più basso prima di calcolare la media.
    Arrotondamento: 0.5 per eccesso.
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    players_dict = torneo.get(
        "players_dict", {p["id"]: p for p in torneo.get("players", [])}
    )

    opponent_elos = []
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if not giocata_sulla_scacchiera(result_entry):
            continue

        opponent = players_dict.get(opponent_id)
        if opponent:
            # Un Elo null vale DEFAULT_ELO, come in partite_valide_per_elo,
            # dalla correzione della issue 83: con il codice fino alla
            # 10.19.73 l'avversario sarebbe rimasto fuori dalla media.
            opponent_elos.append(_elo_di_partenza(opponent))

    if not opponent_elos:
        return 0

    if cut1 and len(opponent_elos) > 1:
        opponent_elos.remove(min(opponent_elos))

    avg = sum(opponent_elos) / len(opponent_elos)
    return math.floor(avg + 0.5)


def _get_dp_map():
    """La tabella FIDE della differenza di performance, una sola copia."""
    return DP_FIDE


def compute_tpr(player_id, torneo):
    """TPR: Tournament Performance Rating = ARO + dp(score_percentage).

    Stessa logica di calculate_performance_rating ma esposta come funzione
    di spareggio con la firma standard (player_id, torneo).
    Conta soltanto le partite giocate sulla scacchiera, come vuole
    l'articolo 10.2 del regolamento FIDE sugli spareggi (C.07, in vigore
    dal 1 marzo 2026): l'ARO degli avversari "played over the board" e il
    punteggio "achieved in games played over the board", diviso per quelle
    partite, e l'articolo 10.1 definisce l'ARO sugli stessi avversari.
    L'articolo 15.2, che per i criteri basati sul rating fa di ogni forfait
    un turno non giocato, vale per i tornei a turni prestabiliti; per lo
    svizzero l'articolo 15.3 rimanda al 16, che regola i criteri basati sui
    punteggi, e il fondamento resta il 10.2. Fino alla 10.13.33 le
    partite vinte o perse a forfait, 1-F, F-1 e 0-0F, entravano nella media
    e nel punteggio, mentre la colonna Perf e l'ARO (10.13.18) le
    escludevano gia'. Di conseguenza cambia anche l'APRO (articolo 10.4),
    la media dei TPR degli avversari.
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    players_dict = torneo.get(
        "players_dict", {p["id"]: p for p in torneo.get("players", [])}
    )

    initial_elo = _elo_di_partenza(player)

    opponent_elos = []
    total_score = 0.0
    games_played = 0

    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        score = result_entry.get("score")
        # Niente bye e niente forfait: soltanto le partite giocate sulla
        # scacchiera (C.07, articolo 10.2).
        if not giocata_sulla_scacchiera(result_entry) or score is None:
            continue

        opponent = players_dict.get(opponent_id)
        if not opponent:
            continue

        try:
            # Un Elo null vale DEFAULT_ELO, come in partite_valide_per_elo,
            # dalla correzione della issue 83, e con lui l'APRO.
            opp_elo = _elo_di_partenza(opponent)
            total_score += float(score)
            opponent_elos.append(opp_elo)
            games_played += 1
        except (ValueError, TypeError):
            continue

    if games_played == 0:
        return round(initial_elo)

    avg_opponent_elo = sum(opponent_elos) / games_played
    score_percentage = total_score / games_played

    dp_map = _get_dp_map()
    lookup_p = percentuale_per_la_tabella(score_percentage)
    lookup_p = max(0.0, min(1.0, lookup_p))
    dp = dp_map.get(lookup_p, 800 if lookup_p > 0.5 else -800)

    return performance_dalla_media(avg_opponent_elo, dp)


def compute_ptp(player_id, torneo):
    """PTP: Perfect Tournament Performance, articolo 10.3 del C.07.

    Trova il più basso intero R tale che il punteggio atteso, SENZA cap
    ±400, sia >= punteggio reale. Ricerca binaria nell'intervallo 0-4000.

    E = somma delle probabilita' di punteggio PD(R - Ri) per ogni Elo
    avversario Ri, dalla tabella 8.1.2 del regolamento FIDE sul rating
    (B.02), centesimi_della_tabella, con tutta la scala.

    Dalla 10.19.5 (issue 73) le probabilita' vengono dalla tabella, come
    vuole l'articolo 10.3: il punteggio atteso e' la somma delle
    probabilita' di punteggio che il regolamento FIDE sul rating definisce
    con la tabella di conversione, senza la soglia dei 400 punti. Fino alla
    10.19.0 venivano dalla formula logistica 1/(1+10^((Ri-R)/400)), che se
    ne allontana di pochi punti: per una patta contro un avversario da 1600
    la formula dava 1600, la tabella da' 1597, il rating piu' basso per cui
    la differenza, 3 punti, da' ancora 0,50.

    Agli estremi vale l'articolo, dalla 10.13.34: con zero punti il
    PTP e' 800 meno del rating dell'avversario piu' debole, e con tutte le
    partite vinte e' il rating dell'avversario piu' forte piu' 736, il piu'
    basso per cui la tabella 8.1.2 da' probabilita' 1,00 contro ciascuno
    (differenza oltre 735). Fino alla 10.13.33 la ricerca si fermava ai
    suoi limiti, 0 e 4000.

    Avversari e punteggio sono quelli delle sole partite giocate sulla
    scacchiera, come per il TPR (10.13.34). L'articolo 10.3 parla del
    punteggio del torneo e degli avversari affrontati, senza dire dei
    forfait: toglierli e' una scelta di coerenza con il TPR, decisa da
    Gabriele come arbitro, la stessa che l'articolo 15.2 prescrive per i
    tornei a turni prestabiliti, dove nei criteri basati sul rating un
    forfait resta un turno non giocato. Fino alla 10.13.33 entravano anche
    le partite vinte o perse a forfait. Con i forfait fuori dal conto gli
    estremi sono piu' frequenti: basta vincere tutte le partite giocate e
    perderne una a forfait. Di conseguenza cambia anche l'APPO (articolo
    10.5), la media dei PTP degli avversari.
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    players_dict = torneo.get(
        "players_dict", {p["id"]: p for p in torneo.get("players", [])}
    )

    opponent_elos = []
    total_score = 0.0

    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        score = result_entry.get("score")
        # Niente bye e niente forfait, come per il TPR (C.07, articolo 10.3,
        # letto in coerenza con il 10.2).
        if not giocata_sulla_scacchiera(result_entry) or score is None:
            continue

        opponent = players_dict.get(opponent_id)
        if not opponent:
            continue

        try:
            # Un Elo null vale DEFAULT_ELO, come in partite_valide_per_elo,
            # dalla correzione della issue 83, e con lui l'APPO.
            opp_elo = _elo_di_partenza(opponent)
            total_score += float(score)
            opponent_elos.append(opp_elo)
        except (ValueError, TypeError):
            continue

    if not opponent_elos:
        return round(_elo_di_partenza(player))

    # Gli estremi, che la ricerca non trova (10.13.34). Con zero punti il
    # punteggio atteso lo raggiunge qualunque rating, e l'articolo 10.3 fissa
    # il PTP a 800 meno dell'avversario piu' debole. Con tutte le partite
    # vinte vale la tabella 8.1.2 del B.02: probabilita' 1,00 soltanto oltre
    # 735 punti di differenza, quindi 736 piu' dell'avversario piu' forte.
    if total_score <= 0:
        return round(min(opponent_elos)) - 800
    if total_score >= len(opponent_elos):
        return round(max(opponent_elos)) + 736

    # Punteggio reale e atteso in centesimi, come nella tabella, perche' il
    # confronto sia esatto.
    punteggio_in_centesimi = round(total_score * 100)

    def expected_score_for_rating(r):
        """Punteggio atteso in centesimi, dalla tabella, senza cap ±400."""
        return sum(centesimi_della_tabella(r - ri) for ri in opponent_elos)

    # Ricerca binaria: trova il più basso R dove E(R) >= actual_score.
    # La somma delle probabilita' della tabella non scende mai quando R
    # cresce, e la ricerca vale come con la formula.
    lo, hi = 0, 4000
    while lo < hi:
        mid = (lo + hi) // 2
        if expected_score_for_rating(mid) >= punteggio_in_centesimi:
            hi = mid
        else:
            lo = mid + 1

    return lo


def compute_apro(player_id, torneo):
    """APRO: media del TPR di tutti gli avversari giocati OTB.

    Arrotondamento: 0.5 per eccesso (math.floor(value + 0.5)).
    Articolo 10.4 del C.07: gli avversari sono quelli affrontati sulla
    scacchiera, e il TPR di ciascuno, dalla 10.13.34, conta a sua volta
    soltanto le sue partite giocate sulla scacchiera (compute_tpr).
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    opp_tpr_values = []
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if not opponent_id or opponent_id == "BYE_PLAYER_ID":
            continue

        result_str = str(result_entry.get("result", "")).upper()
        if "F" in result_str or "BYE" in result_str:
            continue

        opp_tpr = compute_tpr(opponent_id, torneo)
        opp_tpr_values.append(opp_tpr)

    if not opp_tpr_values:
        return 0

    avg = sum(opp_tpr_values) / len(opp_tpr_values)
    return math.floor(avg + 0.5)


def compute_appo(player_id, torneo):
    """APPO: media del PTP di tutti gli avversari giocati OTB.

    Arrotondamento: 0.5 per eccesso (math.floor(value + 0.5)).
    Articolo 10.5 del C.07: gli avversari sono quelli affrontati sulla
    scacchiera, e il PTP di ciascuno, dalla 10.13.34, conta a sua volta
    soltanto le sue partite giocate sulla scacchiera (compute_ptp).
    """
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    opp_ptp_values = []
    for result_entry in player.get("results_history", []):
        opponent_id = result_entry.get("opponent_id")
        if not opponent_id or opponent_id == "BYE_PLAYER_ID":
            continue

        result_str = str(result_entry.get("result", "")).upper()
        if "F" in result_str or "BYE" in result_str:
            continue

        opp_ptp = compute_ptp(opponent_id, torneo)
        opp_ptp_values.append(opp_ptp)

    if not opp_ptp_values:
        return 0

    avg = sum(opp_ptp_values) / len(opp_ptp_values)
    return math.floor(avg + 0.5)


def elo_dello_spareggio(player):
    """Il valore di RTNG, lo spareggio sull'Elo iniziale, di un giocatore:
    initial_elo arrotondato. Dalla correzione della issue 83 un Elo null,
    che un file del torneo scritto a mano puo' avere, o uno che non e' un
    numero, vale DEFAULT_ELO, con elo_nei_conti di utils, come nello start
    rank; con il codice fino alla 10.19.73 sarebbe valso 0, ma la classifica
    con un Elo null si fermava prima. Dalla correzione della issue 97 vale
    lo stesso per un Elo che manca, che dava ancora 0. La usano compute_rating_tiebreak e la classifica dei tornei
    finalizzati prima della 10.13.19, _valore_salvato di reports."""
    return round(_elo_di_partenza(player))


def compute_rating_tiebreak(player_id, torneo):
    """RTNG: restituisce l'Elo iniziale del giocatore come criterio di spareggio,
    con elo_dello_spareggio."""
    player = get_player_by_id(torneo, player_id)
    if not player:
        return 0

    return elo_dello_spareggio(player)


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def compute_tiebreak_value(player_id, torneo, criterion_key, modifiers=None):
    """Dispatcher: calcola il valore di un criterio di spareggio con modificatori.
    Un girone all'italiana ha le sue regole, in spareggi_gironi (issue 92)."""
    if modifiers is None:
        modifiers = {}

    if e_un_girone(torneo):
        from spareggi_gironi import valore_dello_spareggio

        return valore_dello_spareggio(player_id, torneo, criterion_key, modifiers)

    if criterion_key == "DE":
        return compute_direct_encounter(player_id, torneo)
    if criterion_key == "WIN":
        return compute_wins_all(player_id, torneo)
    if criterion_key == "WON":
        return compute_wins_otb(player_id, torneo)
    if criterion_key == "BPG":
        return compute_number_of_blacks(player_id, torneo)
    if criterion_key == "BWG":
        return compute_black_wins(player_id, torneo)
    if criterion_key == "PS":
        return compute_progressive_scores(
            player_id, torneo, cut1=modifiers.get("cut1", False)
        )
    if criterion_key == "REP":
        return compute_played_rounds_rep(player_id, torneo)
    if criterion_key == "STD":
        return compute_standard_points(player_id, torneo)
    if criterion_key == "TPN":
        return compute_tournament_pairing_number(player_id, torneo)
    if criterion_key == "BH":
        return compute_buchholz_generic(
            player_id,
            torneo,
            cut1=modifiers.get("cut1", False),
            cut2=modifiers.get("cut2", False),
            median1=modifiers.get("median1", False),
            median2=modifiers.get("median2", False),
        )
    if criterion_key == "AOB":
        return compute_average_opponent_buchholz(player_id, torneo)
    if criterion_key == "FB":
        return compute_fore_buchholz(
            player_id, torneo, cut1=modifiers.get("cut1", False)
        )
    if criterion_key == "SB":
        return compute_sonneborn_berger_generic(
            player_id, torneo, cut1=modifiers.get("cut1", False)
        )
    if criterion_key == "ARO":
        return compute_aro_generic(player_id, torneo, cut1=modifiers.get("cut1", False))
    if criterion_key == "TPR":
        return compute_tpr(player_id, torneo)
    if criterion_key == "PTP":
        return compute_ptp(player_id, torneo)
    if criterion_key == "APRO":
        return compute_apro(player_id, torneo)
    if criterion_key == "APPO":
        return compute_appo(player_id, torneo)
    if criterion_key == "RTNG":
        return compute_rating_tiebreak(player_id, torneo)
    return 0.0


SECONDI_AL_GIORNO = 24 * 60 * 60


def _secondi_trascorsi(inizio, fine, adesso, concluso):
    """Secondi trascorsi fra due date del calendario e secondi in tutto;
    None se le date mancano o non si leggono. Il tempo comincia alla
    mezzanotte della data d'inizio e finisce alla mezzanotte dopo la data di
    fine, cosi' l'ultimo giorno e' compreso e i turni del calendario si
    toccano senza buchi. Prima dell'inizio vale zero, dopo la fine o a cose
    concluse il totale.
    Fino alla 10.4.1 il conto era a giorni interi: la percentuale restava
    ferma per tutto il giorno e a mezzanotte saltava, di 6,25 punti in un
    turno di 16 giorni (issue 53). Le date sono dell'ora locale: il cambio
    dell'ora sposta il conto di un'ora, lo 0,04 per cento su 98 giorni.
    Dalla correzione della issue 76 la mezzanotte dopo la data di fine si
    conta in secondi, un giorno dopo l'inizio della data di fine, e non si
    scrive piu' come data: dopo il 31 dicembre 9999, l'ultimo giorno che
    datetime sa scrivere, non c'e', e fino alla 10.19.73 un torneo che finiva
    quel giorno mandava il pie' di pagina in OverflowError. I secondi sono
    gli stessi di prima.
    """
    try:
        dt_inizio = datetime.strptime(inizio, DATE_FORMAT_ISO)
        dt_fine = datetime.strptime(fine, DATE_FORMAT_ISO)
    except (TypeError, ValueError):
        return None
    totale = max((dt_fine - dt_inizio).total_seconds() + SECONDI_AL_GIORNO, 1)
    if concluso:
        return totale, totale
    return min(max((adesso - dt_inizio).total_seconds(), 0), totale), totale


def giorno_del_torneo(torneo, adesso):
    """Il tempo trascorso del torneo e il tempo in tutto, in secondi, dalle
    date di inizio e di fine; None se le date mancano o non si leggono.
    Il conto arriva fino a questo momento. Fino alla 10.0.2 partiva dalla data
    d'inizio del turno in corso, e il pie' di pagina restava fermo per tutto
    il turno: Autunneo2, cominciato il 15 settembre, il 23 diceva ancora
    giorno 1 di 98 (issue 44). Dalla 10.4.2 si conta in secondi (issue 53).
    Prima dell'inizio vale zero, a torneo concluso il totale.
    """
    return _secondi_trascorsi(
        torneo.get("start_date"),
        torneo.get("end_date"),
        adesso,
        torneo.get("concluded", False),
    )


def tempo_del_turno(torneo, adesso):
    """Secondi trascorsi del turno in corso e secondi del turno, dalle date
    del calendario dei turni; None se il turno non ha date.
    """
    turno = next(
        (
            rd
            for rd in torneo.get("round_dates", [])
            if rd.get("round") == torneo.get("current_round")
        ),
        None,
    )
    if not turno:
        return None
    return _secondi_trascorsi(
        turno.get("start_date"),
        turno.get("end_date"),
        adesso,
        torneo.get("concluded", False),
    )


def partite_previste(torneo):
    """Le partite di tutto il torneo: quelle dei turni gia' abbinati, bye
    compresi, piu' quelle dei turni ancora da abbinare, una ogni due
    giocatori in gara, arrotondando per eccesso per il bye.
    Fino alla 10.0.3 il pie' di pagina contava solo i turni abbinati, e la
    percentuale dei risultati diceva quanto era avanti il turno, non il
    torneo: 10 partite su 13, il 76,9 per cento, al primo turno di sei
    (issue 44).
    """
    abbinati = torneo.get("rounds", [])
    partite = sum(len(r.get("matches", [])) for r in abbinati)
    in_gara = sum(1 for p in torneo.get("players", []) if not p.get("withdrawn", False))
    mancanti = max(torneo.get("total_rounds", 5) - len(abbinati), 0)
    if e_a_squadre(torneo):
        # Un incontro ha una partita per scacchiera, e il riposo nessuna.
        return partite + mancanti * (len(squadre_in_gioco(torneo)) // 2) * scacchiere(torneo)
    return partite + mancanti * ((in_gara + 1) // 2)


# Le soglie che fanno scattare le due manutenzioni, gli stessi valori degli
# avvisi all'avvio: 18 mesi per la pulizia dei backup, 30 giorni per
# l'aggiornamento del database FIDE.
SOGLIA_BACKUP_GIORNI = 548
SOGLIA_FIDE_GIORNI = 30
ESITI_SULLA_SCACCHIERA = ("1-0", "0-1", "1/2-1/2")


def _testo_nudo(testo):
    """Il testo in minuscolo, con gli spazi interni ridotti a uno e senza
    spazi ne' punteggiatura ai bordi: "  Non necessario. " diventa
    "non necessario"."""
    testo = " ".join(str(testo or "").split()).lower()
    return re.sub(r"^[\W_]+|[\W_]+$", "", testo)


def arbitro_non_necessario(programmazione):
    """Se chi ha programmato la partita ha detto che l'arbitro non serve.
    Dalla 10.2.0 lo dice la casella della finestra di programmazione; le
    programmazioni precedenti lo scrivevano a mano nel campo, come Non
    necessario o no, e valgono lo stesso. Il confronto e' sul campo intero:
    cercare "no" dentro il testo escluderebbe Bruno, Stefano o Luciano.
    Dalla 10.4.1 spazi e punteggiatura ai bordi non contano: in un torneo
    archiviato c'era "Non necessario." col punto, e la partita risultava
    avere un arbitro.
    """
    if programmazione.get("arbiter_not_needed"):
        return True
    return _testo_nudo(programmazione.get("arbiter")) in ("no", "non necessario")


# I servizi che capita di trovare nel campo Sala / URL, riconosciuti dal
# dominio: vale il dominio stesso o uno qualunque dei suoi sottodomini, come
# call.whatsapp.com o chat.whatsapp.com. Ogni nome sta negli 8 caratteri
# della sala: Chess.com, tagliato, diventerebbe Chess.co, che e' un altro
# dominio.
SERVIZI_NOTI = (
    ("whatsapp.com", "WhatsApp"),
    ("whatsapp.net", "WhatsApp"),
    ("wa.me", "WhatsApp"),
    ("lichess.org", "Lichess"),
    ("chess.com", "Chesscom"),
    ("meet.google.com", "Meet"),
    ("teams.microsoft.com", "Teams"),
    ("teams.live.com", "Teams"),
    ("zoom.us", "Zoom"),
    ("zoom.com", "Zoom"),
    ("discord.com", "Discord"),
    ("discord.gg", "Discord"),
    ("discordapp.com", "Discord"),
    ("jit.si", "Jitsi"),
    ("jitsi.org", "Jitsi"),
    ("skype.com", "Skype"),
)
# Un indirizzo comincia con http://, https:// o www., oppure e' un dominio
# scritto da solo, come lichess.org/abc. Nel secondo caso l'estensione deve
# essere fra queste: con una qualunque, anche Sala.Blu passerebbe per un
# indirizzo.
_ESTENSIONI = (
    "com", "org", "net", "it", "eu", "io", "me", "gg", "us", "si", "co",
    "uk", "ch", "de", "fr", "es", "pt", "app", "info", "tv", "ly", "live",
)
_INDIRIZZO = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|(?<![\w@.-])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:" + "|".join(_ESTENSIONI) + r")(?![\w-])(?:[/?#:]\S*)?",
    re.IGNORECASE,
)
# Le estensioni doppie, come co.uk: il nome sta un'etichetta piu' a sinistra.
_SECONDI_LIVELLI = ("co", "com", "org", "net", "gov", "edu", "ac")


def _nome_del_servizio(indirizzo):
    """La parte significativa di un indirizzo: il nome del servizio, se e'
    fra quelli noti, altrimenti il nome del dominio con l'iniziale
    maiuscola, per esempio Scacchierando per www.scacchierando.it/sala."""
    dominio = re.sub(r"^[a-z]+://", "", indirizzo, flags=re.IGNORECASE)
    dominio = re.split(r"[/?#]", dominio, maxsplit=1)[0].rsplit("@", 1)[-1]
    dominio = re.match(r"[a-z0-9.-]*", dominio.lower()).group()
    etichette = [e for e in dominio.split(".") if e]
    if etichette[:1] == ["www"]:
        etichette = etichette[1:]
    dominio = ".".join(etichette)
    for noto, nome in SERVIZI_NOTI:
        if dominio == noto or dominio.endswith("." + noto):
            return nome
    if len(etichette) >= 3 and etichette[-2] in _SECONDI_LIVELLI and len(etichette[-1]) == 2:
        nome = etichette[-3]
    elif len(etichette) >= 2:
        nome = etichette[-2]
    elif etichette:
        nome = etichette[0]
    else:
        return indirizzo
    return nome[:1].upper() + nome[1:]


def _chiave_di_parola(parola):
    """La parola in minuscolo e senza punteggiatura, per confrontarla."""
    return re.sub(r"[\W_]", "", parola).casefold()


def sala_breve(canale, cifre=8):
    """Il campo Sala / URL accorciato per l'etichetta della plancia.
    Ogni indirizzo diventa il nome del suo servizio, poi le parole
    consecutive uguali a meno di maiuscole e punteggiatura si fondono,
    tenendo la prima: "whatsapp https://call.whatsapp.com/voice/..." diventa
    "whatsapp". Infine il taglio, a 8 caratteri se non si chiede altro,
    senza spazi in coda. Il campo vuoto resta vuoto."""
    testo = _INDIRIZZO.sub(lambda m: _nome_del_servizio(m.group()), str(canale or ""))
    parole = []
    for parola in testo.split():
        chiave = _chiave_di_parola(parola)
        if parole and chiave and chiave == _chiave_di_parola(parole[-1]):
            continue
        parole.append(parola)
    return " ".join(parole)[:cifre].rstrip()


def sala_e_arbitro_brevi(programmazione, cifre_sala=8, cifre_arbitro=12):
    """Sala e arbitro di una partita programmata, accorciati per l'etichetta
    delle partite da giocare nella plancia (issue 52): la sala come dice
    sala_breve, l'arbitro ai primi 12 caratteri, oppure No se la partita non
    ne ha bisogno. Un campo vuoto o assente vale N/D. I valori interi restano
    nel dettaglio della partita, nell'area centrale."""
    sala = sala_breve(programmazione.get("channel"), cifre_sala)
    if arbitro_non_necessario(programmazione):
        arbitro = _("No")
    else:
        arbitro = " ".join(str(programmazione.get("arbiter") or "").split())
        arbitro = arbitro[:cifre_arbitro].rstrip()
    return sala or _("N/D"), arbitro or _("N/D")


def _percentuale(parte, totale):
    """Una percentuale con un decimale, oppure -- se non c'e' niente da contare."""
    return f"{parte / totale * 100:.1f}%" if totale else "--"


def _eta_in_percentuale(data, adesso, soglia_giorni):
    """L'eta' di un file, dalla data dell'ultima modifica, in percentuale
    sulla soglia in giorni; -- se il file non c'e'. Il conto e' in secondi,
    come quello di GT e TT. Un file con la data nel futuro, per esempio dopo
    che l'orologio e' stato rimesso indietro, ha eta' zero: fino alla 10.4.1
    dava una percentuale negativa."""
    if data is None:
        return "--"
    eta = max((adesso - data).total_seconds(), 0)
    return _percentuale(eta, soglia_giorni * SECONDI_AL_GIORNO)


def indicatori_pie_di_pagina(
    torneo, adesso, backup_piu_vecchio=None, aggiornamento_fide=None
):
    """Le percentuali del pie' di pagina, per acronimo, dalla 10.1.0.
    Ogni valore e' gia' scritto come xx.y%, oppure -- quando manca il dato o
    il totale e' zero. Gli acronimi sono spiegati nel manuale. Esiti, PGN e
    punteggio del bianco non contano i bye; PGN e punteggio del bianco non
    contano nemmeno i forfeit, che sulla scacchiera non si sono giocati.
    In un girone all'italiana i riposi di tutti i turni ci sono da subito, e
    non contano da nessuna parte: PG e RT partirebbero altrimenti da un
    risultato su tre, con cinque giocatori, prima della prima partita.
    backup_piu_vecchio e aggiornamento_fide sono le date di modifica della
    copia di sicurezza piu' vecchia e del database FIDE, None se mancano.
    Dalla 10.4.2 tutto il conto del tempo sta qui, sullo stesso adesso: fino
    alla 10.4.1 BK e FD arrivavano gia' come eta' in giorni interi.
    """
    from tournament import e_un_riposo

    turni = torneo.get("rounds", [])
    if e_un_girone(torneo):
        turni = [{**r, "matches": [m for m in r.get("matches", []) if m.get("result") != "BYE"]} for r in turni]
        torneo = {**torneo, "rounds": turni}
    partite = [m for r in turni for m in r.get("matches", [])]
    # Fino alla 12.0.3 il bye si riconosceva soltanto dal segnaposto dei turni
    # vecchi, e quello di oggi, senza avversario, contava negli esiti (issue
    # 103).
    vere = [m for m in partite if not e_un_riposo(m)]
    decise = [m for m in vere if m.get("result")]
    sulla_scacchiera = [m for m in decise if m.get("result") in ESITI_SULLA_SCACCHIERA]
    in_attesa = [m for m in vere if not m.get("result")]
    programmate = [m for m in in_attesa if (m.get("schedule_info") or {}).get("date")]
    con_arbitro_da_dare = [
        m for m in programmate if not arbitro_non_necessario(m["schedule_info"])
    ]
    esiti = Counter(m.get("result") for m in decise)
    turno = next(
        (r for r in turni if r.get("round") == torneo.get("current_round")), None
    )
    partite_turno = turno.get("matches", []) if turno else []
    conclusi = sum(
        1
        for r in turni
        if r.get("matches") and all(m.get("result") for m in r["matches"])
    )
    giorni = giorno_del_torneo(torneo, adesso)
    tempo = tempo_del_turno(torneo, adesso)
    return {
        "gt": _percentuale(*giorni) if giorni else "--",
        "tt": _percentuale(*tempo) if tempo else "--",
        "tc": _percentuale(conclusi, torneo.get("total_rounds", 5)),
        "pg": _percentuale(
            sum(1 for m in partite if m.get("result")), partite_previste(torneo)
        ),
        "rt": _percentuale(
            sum(1 for m in partite_turno if m.get("result")), len(partite_turno)
        ),
        "pr": _percentuale(len(programmate), len(in_attesa)),
        "ar": _percentuale(
            sum(
                1
                for m in con_arbitro_da_dare
                if (m["schedule_info"].get("arbiter") or "").strip()
            ),
            len(con_arbitro_da_dare),
        ),
        "pn": _percentuale(
            sum(1 for m in sulla_scacchiera if m.get("pgn")), len(sulla_scacchiera)
        ),
        "vb": _percentuale(esiti["1-0"], len(decise)),
        "pa": _percentuale(esiti["1/2-1/2"], len(decise)),
        "vn": _percentuale(esiti["0-1"], len(decise)),
        "fb": _percentuale(esiti["1-F"], len(decise)),
        "fn": _percentuale(esiti["F-1"], len(decise)),
        "pb": _percentuale(
            esiti["1-0"] + esiti["1/2-1/2"] / 2, len(sulla_scacchiera)
        ),
        "bk": _eta_in_percentuale(backup_piu_vecchio, adesso, SOGLIA_BACKUP_GIORNI),
        "fd": _eta_in_percentuale(aggiornamento_fide, adesso, SOGLIA_FIDE_GIORNI),
    }


# Le due righe di indicatori del pie' di pagina, nell'ordine di lettura.
# Dalla 10.5.0 si aggiornano da sole e sono dati in tempo reale, quindi a
# larghezza fissa per la barra braille: ogni indicatore occupa 10 caratteri,
# cioe' acronimo in 2, spazio, valore allineato a destra in 6 caratteri e
# spazio. Quattro indicatori fanno un blocco da 40, il secondo blocco parte
# dal carattere 41, e un valore resta nelle stesse celle quando passa da 9.9%
# a 10.0% o arriva a 100.0%.
RIGHE_DEL_PIE_DI_PAGINA = (
    ("gt", "tt", "tc", "pg", "rt", "pr", "ar", "pn"),
    ("vb", "pa", "vn", "fb", "fn", "pb", "bk", "fd"),
)
CIFRE_DEL_VALORE = 6


def _valore_in_sei(valore):
    """Il valore di un indicatore in 6 caratteri al massimo. Li superano solo
    BK e FD, da 1000.0% in su, cioe' dopo 15 anni senza pulizia dei backup o
    dopo 300 giorni senza aggiornare il database FIDE: diventano >999%."""
    return valore if len(valore) <= CIFRE_DEL_VALORE else ">999%"


def righe_pie_di_pagina(valori):
    """Le due righe di indicatori del pie' di pagina, dai valori di
    indicatori_pie_di_pagina: 80 caratteri ciascuna, cioe' due blocchi da 40
    di quattro indicatori, per esempio "GT  10.7% TT  65.6% TC   0.0% ...".
    Gli acronimi sono le chiavi, in tutte le lingue: li spiega la sezione
    2.3.1 del manuale, che e' solo in italiano, e tradotti non ci si
    ritrovavano (issue 88, decisione di Gabriele del 22 dicembre 2026)."""
    return [
        "".join(f"{chiave.upper()} {_valore_in_sei(valori[chiave]):>{CIFRE_DEL_VALORE}} " for chiave in riga)
        for riga in RIGHE_DEL_PIE_DI_PAGINA
    ]
