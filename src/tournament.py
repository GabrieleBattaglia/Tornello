import copy
import errno
import glob
import json
import math
import os
import traceback
from datetime import datetime, timedelta

import criteri_a_squadre
import tiebreak_criteria
from config import DATE_FORMAT_ISO, DEFAULT_ELO, MAX_ROUNDS, user_data_path
from engine import (
    genera_stringa_trf_per_bbpairings,
    parse_bbpairings_couples_output,
    run_bbpairings_engine,
)
from gironi import (
    GIRONI,
    MINIMO_ISCRITTI,
    SVIZZERO,
    bye_predefinito,
    calendario,
    e_un_girone,
    fuori_classifica,
    massimo_iscritti,
    nome_della_tipologia,
    numeri_completi,
    primo_turno_da_giocare,
    punti_in_classifica,
    tipologia,
    turni_del_girone,
    turno_completo,
)
from squadre import (
    ammetti_il_bye,
    conti,
    e_a_squadre,
    e_il_riposo,
    fissa_i_numeri,
    incontri,
    incontro_della_partita,
    partite_fuori_classifica,
    posto_vuoto,
    problemi_delle_squadre,
    ritirate,
    squadre,
    squadre_in_gioco,
    togli_la_squadra,
    turno_a_squadre,
)
from utils import (
    _ensure_players_dict,
    create_backup,
    descrizione_del_motivo,
    elo_nei_conti,
    format_date_locale,
    get_player_by_id,
    sanitize_filename,
    scrivi_json_atomico,
)


def ultimo_turno_nello_storico(player_obj):
    """Numero del turno piu' alto in cui il giocatore compare, zero se non ha
    mai giocato. Serve a capire fino a quando e' rimasto in gioco, per esempio
    per decidere se un ritiro va annullato durante un riavvolgimento."""
    turni = [
        res.get("round", 0) or 0
        for res in (player_obj or {}).get("results_history", [])
    ]
    return max(turni) if turni else 0


def _ricalcola_stato_giocatore_da_storico(player_obj):
    """
    Azzera e ricalcola i punti e le statistiche di un giocatore
    basandosi sulla sua lista 'results_history'.
    Modifica direttamente l'oggetto giocatore passato.
    """
    # Azzera tutte le statistiche del torneo
    player_obj["points"] = 0.0
    player_obj["opponents"] = set()
    player_obj["white_games"] = 0
    player_obj["black_games"] = 0
    player_obj["last_color"] = None
    player_obj["consecutive_white"] = 0
    player_obj["consecutive_black"] = 0
    player_obj["received_bye_count"] = 0
    player_obj["received_bye_in_round"] = []
    # Ordina lo storico per assicurare un calcolo progressivo corretto
    history_sorted = sorted(
        player_obj.get("results_history", []), key=lambda x: x.get("round", 0)
    )
    for result in history_sorted:
        player_obj["points"] += result.get("score", 0.0)
        opponent = result.get("opponent_id")
        if opponent == "BYE_PLAYER_ID":
            player_obj["received_bye_count"] += 1
            player_obj["received_bye_in_round"].append(result.get("round"))
        elif opponent:
            player_obj["opponents"].add(opponent)

        color = result.get("color")
        if color == "white":
            player_obj["white_games"] += 1
            player_obj["last_color"] = "white"
            player_obj["consecutive_white"] += 1
            player_obj["consecutive_black"] = 0
        elif color == "black":
            player_obj["black_games"] += 1
            player_obj["last_color"] = "black"
            player_obj["consecutive_black"] += 1
            player_obj["consecutive_white"] = 0


def time_machine_torneo(torneo, percorso=None):
    """
    Permette di riavvolgere il torneo a uno stato precedente, cancellando
    i risultati dei turni successivi a quello scelto.
    ORA CORREGGE ANCHE next_match_id e ricalcola i punti dei BYE.
    Restituisce True se il riavvolgimento è stato effettuato, False altrimenti.
    percorso e' il file del torneo, quello che la console ha aperto: la
    copia di sicurezza di prima del riavvolgimento si fa da li', come nella
    finestra. Dalla 10.19.41 la console lo passa sempre; senza, il file e'
    quello che nasce dal nome, come fino alla 10.19.40, quando per un torneo
    rinominato dal ramo Dati della finestra, che tiene il file di prima, la
    copia non si faceva (decisione di Gabriele del 7 novembre 2026).
    """
    current_round = torneo.get("current_round", 1)
    print(_("Time Machine"))
    print(_("Questa funzione ripristina lo stato del torneo a un turno precedente."))
    prompt_template_1 = _("Puoi tornare a un qualsiasi turno da 1 a {max_round}.")
    print(prompt_template_1.format(max_round=current_round))
    print(
        _(
            "Tutti i risultati e gli abbinamenti successivi al turno scelto verranno cancellati."
        )
    )
    try:
        prompt_template_2 = _(
            "A quale turno vuoi tornare? (1-{max_round}, o vuoto per annullare): "
        )
        prompt_formatted = prompt_template_2.format(max_round=current_round)
        target_round_str = input(prompt_formatted).strip()
        if not target_round_str:
            print(_("Operazione annullata."))
            return False
        target_round = int(target_round_str)
        if not (1 <= target_round <= current_round):
            print(_("Numero di turno non valido."))
            return False
    except ValueError:
        print(_("Input non valido. Inserisci un numero."))
        return False
    print(_("\nATTENZIONE: Stai per eseguire un'operazione distruttiva."))
    prompt_template_3 = _(
        "Verranno eliminati tutti i risultati e gli abbinamenti inseriti dal turno {target_round} in poi."
    )
    print(prompt_template_3.format(target_round=target_round))
    confirm = (
        input(
            _(
                "Sei assolutamente sicuro di voler procedere? (scrivi 'si' per confermare): "
            )
        )
        .strip()
        .lower()
    )
    # Anche con l'accento, come si scrive: fino alla 10.20.3 annullava.
    if confirm not in ("si", "sì"):
        print(_("Conferma non data. Operazione di riavvolgimento annullata."))
        return False
    prompt_template_4 = _("\nAvvio riavvolgimento al Turno {target_round}...")
    print(prompt_template_4.format(target_round=target_round))

    # Crea un backup del file torneo corrente prima dell'operazione
    if percorso or "name" in torneo:
        current_filename = percorso or user_data_path(
            f"Tornello - {sanitize_filename(torneo['name'])}.json"
        )
        if create_backup(current_filename, "pre_timemachine"):
            print(
                _("Backup di sicurezza creato: {filename}").format(
                    filename=current_filename
                )
            )
        else:
            print(
                _(
                    "ATTENZIONE: Impossibile creare il backup di sicurezza. Procedo ugualmente..."
                )
            )

    # Il turno di arrivo composto a mano dall'arbitro, dalla 10.12.0 (issue
    # 38): le sue coppie vanno lette prima di tagliare i turni, perche' dopo
    # il taglio tornano com'erano invece di passare dal motore. bbpPairings
    # non aveva trovato un abbinamento valido per quel turno, e rigenerarlo
    # lo faceva fallire di nuovo: fino alla 10.13.49 la Time Machine si
    # fermava li' (issue 61).
    turno_di_arrivo = next(
        (r for r in torneo.get("rounds", []) if r.get("round") == target_round),
        None,
    )
    coppie_a_mano = None
    if turno_di_arrivo and turno_di_arrivo.get("manual_pairing"):
        coppie_a_mano = [
            (m.get("white_player_id"), m.get("black_player_id"))
            for m in turno_di_arrivo.get("matches", [])
        ]

    # I turni che se ne vanno, compreso quello di arrivo, che rinasce senza
    # risultati: i loro file dei dettagli vanno nel cestino a riavvolgimento
    # riuscito, dalla 10.13.60 (issue 68).
    turni_tolti = [
        r.get("round") for r in torneo.get("rounds", []) if r.get("round", 0) >= target_round
    ]

    # Azzera lo stato futuro (rimuove i round >= target_round)
    torneo["rounds"] = [
        r for r in torneo.get("rounds", []) if r.get("round", 0) < target_round
    ]
    for player in torneo.get("players", []):
        # L'ultimo turno in cui il giocatore compare va letto prima di tagliare
        # lo storico: dice se il suo ritiro e' avvenuto prima o dopo il punto a
        # cui si sta tornando.
        ultimo_turno_giocato = ultimo_turno_nello_storico(player)
        player["results_history"] = [
            res
            for res in player.get("results_history", [])
            if res.get("round", 0) < target_round
        ]
        if player.get("withdrawn", False) and ultimo_turno_giocato >= target_round:
            player["withdrawn"] = False
        # Questa funzione azzererà i punti a 0 e li ricalcolerà dalla storia (ora ridotta)
        _ricalcola_stato_giocatore_da_storico(player)
    torneo["current_round"] = target_round

    # Ricalcola il prossimo ID partita
    max_id = 0
    for r in torneo.get("rounds", []):
        for m in r.get("matches", []):
            max_id = max(max_id, m.get("id", 0))
    torneo["next_match_id"] = max_id + 1
    print(_("Contatore ID Partita ripristinato a: {}").format(torneo["next_match_id"]))

    # <<< CORREZIONE 3: RIGENERAZIONE ABBINAMENTI PER IL TURNO DI DESTINAZIONE >>>
    if coppie_a_mano is not None:
        # Le coppie dell'arbitro, nell'ordine delle scacchiere di allora e
        # senza risultati, con la forma che crea_partite_turno_manuale da'
        # alle partite: numeri da next_match_id, BYE per chi riposa.
        print(
            _(
                "Il Turno {target_round} era stato composto a mano: le sue coppie tornano com'erano, senza risultati."
            ).format(target_round=target_round)
        )
        matches_new = []
        for bianco, nero in coppie_a_mano:
            numero = torneo["next_match_id"]
            matches_new.append(
                {
                    "id": numero,
                    "round": target_round,
                    "white_player_id": bianco,
                    "black_player_id": nero,
                    "result": None if nero is not None else "BYE",
                }
            )
            torneo["next_match_id"] = numero + 1
    else:
        print(
            _("Rigenerazione abbinamenti per il Turno {target_round}...").format(
                target_round=target_round
            )
        )
        matches_new = generate_pairings_for_round(torneo)
    if matches_new is None:
        print(_("ERRORE CRITICO: fallita rigenerazione turno post time machine."))
        torneo["current_round"] = current_round
        return False
    valore_bye_torneo = torneo.get("bye_value", 0.5)
    for match in matches_new:
        if match.get("result") == "BYE":
            bye_player_id = match.get("white_player_id")
            player_obj = get_player_by_id(torneo, bye_player_id)
            if player_obj:
                player_obj["points"] = player_obj.get("points", 0.0) + valore_bye_torneo
                player_obj.setdefault("results_history", []).append(
                    {
                        "round": target_round,
                        "opponent_id": "BYE_PLAYER_ID",
                        "color": None,
                        "result": "BYE",
                        "score": valore_bye_torneo,
                    }
                )
                print(
                    _(
                        "Ripristinato {score} punto/i per il BYE al Turno {round} per {name}."
                    ).format(
                        score=valore_bye_torneo,
                        round=target_round,
                        name=player_obj.get("first_name"),
                    )
                )

    # Aggiungiamo il nuovo set di abbinamenti alla lista dei round. Il turno
    # composto a mano resta tale, con il suo contrassegno.
    nuovo_turno = {"round": target_round, "matches": matches_new}
    if coppie_a_mano is not None:
        nuovo_turno["manual_pairing"] = True
    torneo.setdefault("rounds", []).append(nuovo_turno)

    # Ricostruisci il dizionario cache per coerenza
    torneo["players_dict"] = {p["id"]: p for p in torneo.get("players", [])}

    dettagli_dei_turni_nel_cestino(torneo, turni_tolti)

    print(_("\nRiavvolgimento completato con successo!"))
    prompt_template_5 = _(
        "Il torneo è ora al Turno {target_round}, pronto per l'inserimento dei risultati."
    )
    print(prompt_template_5.format(target_round=target_round))
    from utils import play_sound

    play_sound("time_machine", torneo)
    return True


def dettagli_dei_turni_nel_cestino(torneo, turni, cestino=None, cartella=None):
    """Manda nel cestino di Windows il file dei dettagli di ciascuno dei
    turni che la Time Machine ha tolto, Tornello - nome - Turno N
    Dettagli.txt, se c'e': lo scrive la conclusione del turno, e un turno che
    non c'e' piu' non deve lasciare un file che lo descrive. Dalla 10.13.60
    (issue 68), come i file di un torneo eliminato dalla 10.13.8: fino alla
    10.13.59 il file restava nella cartella del torneo. cestino e' la
    funzione che manda un percorso nel cestino e risponde vero se ci e'
    riuscita; senza, quella del programma. cartella e' quella di
    file_dei_dettagli_del_turno: dalla 10.19.51 la passa
    allinea_i_dettagli_dei_turni, che manda nel cestino i file dei turni che
    il torneo ripristinato non ha piu'. Restituisce i file che restano, per
    esempio su un disco senza cestino, e li dice; il messaggio della
    finestra lo da' messaggio_dei_dettagli_rimasti."""
    from GBUtils import nel_cestino

    from reports import file_dei_dettagli_del_turno

    cestino = cestino or nel_cestino
    rimasti = []
    for numero in turni:
        percorso = file_dei_dettagli_del_turno(torneo, numero, cartella)
        if os.path.isfile(percorso) and not cestino(percorso):
            rimasti.append(percorso)
            print(
                _(
                    "Il file {file} del turno tolto non è andato nel cestino, e resta dov'è."
                ).format(file=percorso)
            )
    return rimasti


def messaggio_dei_dettagli_rimasti(rimasti, torneo=None):
    """Il titolo e il testo del messaggio della finestra per i file dei
    dettagli dei turni tolti che il cestino non ha preso, rimasti, uno per
    riga: quello della Time Machine dalla 10.13.60, che dalla 10.19.51 esce
    anche dopo il ripristino di una copia con meno turni, dalla finestra
    Copie di sicurezza. Le parole stanno in un posto solo. Con torneo, se e'
    un girone all'italiana, dicono che il turno non e' completo: in un girone
    un turno perde i risultati, ma non sparisce (issue 92)."""
    girone = e_un_girone(torneo)
    if len(rimasti) == 1:
        titolo = _("File rimasto fuori dal cestino")
        frase = (
            _("Il file dei dettagli di un turno non completo non è andato nel cestino, e resta dov'è:")
            if girone
            else _(
                "Il file dei dettagli del turno tolto non è andato nel cestino, e resta dov'è, anche se il turno non c'è più:"
            )
        )
    else:
        titolo = _("File rimasti fuori dal cestino")
        frase = (
            _("I file dei dettagli dei turni non completi non sono andati nel cestino, e restano dove sono:")
            if girone
            else _(
                "I file dei dettagli dei turni tolti non sono andati nel cestino, e restano dove sono, anche se i turni non ci sono più:"
            )
        )
    return titolo, "\n".join([frase, *rimasti])


def rollback_to_previous_round(torneo, cestino=None):
    """
    Annulla l'ultimo turno (current_round) del torneo, eliminando tutti i risultati
    e gli abbinamenti del turno corrente e ripristinando lo stato del turno precedente.
    Ritorna True se il rollback ha avuto successo, False altrimenti.
    Dalla 10.13.60 il file dei dettagli del turno tolto, se il turno era
    concluso, va nel cestino con cestino, come dice
    dettagli_dei_turni_nel_cestino.
    Dalla 10.19.0 il lavoro sui dati lo fa _togli_l_ultimo_turno, lo stesso
    di torna_al_turno, che la finestra usa per Ctrl+Z e per CANC sulla voce
    di un turno.
    """
    # 1. Se il torneo ha rounds, rimuoviamo l'ultimo round
    rounds = torneo.get("rounds", [])
    if not rounds:
        return False

    # Crea un backup prima dell'operazione
    if "name" in torneo:
        current_filename = user_data_path(
            f"Tornello - {sanitize_filename(torneo['name'])}.json"
        )
        create_backup(current_filename, "pre_rollback")

    last_round_num = _togli_l_ultimo_turno(torneo)

    # Il turno tolto, se era concluso, aveva il suo file dei dettagli: per
    # esempio annullando due turni di seguito, il secondo e' quello gia'
    # concluso. Il turno che torna in corso tiene il suo, che descrive
    # ancora i suoi risultati.
    dettagli_dei_turni_nel_cestino(torneo, [last_round_num], cestino)

    from utils import play_sound

    play_sound("time_machine", torneo)
    return True


def torna_al_turno(torneo, numero):
    """Toglie dal torneo i turni che vengono dopo il turno numero, uno alla
    volta a partire dall'ultimo, con _togli_l_ultimo_turno, come altrettante
    chiamate di rollback_to_previous_round: il turno numero torna il turno
    corrente, con i suoi risultati, e con numero zero il torneo torna in
    preparazione. Dalla 10.19.0, per la Time Machine della finestra, Ctrl+Z
    e CANC sulla voce di un turno. Cambia soltanto il torneo che riceve:
    copia di sicurezza, salvataggio, cestino dei file dei dettagli e suono
    li fa chi la chiama, una volta sola, cosi' puo' lavorare su una copia e
    salvarla soltanto alla fine. Restituisce i numeri dei turni tolti,
    dall'ultimo; una lista vuota se dopo il turno numero non ce n'erano."""
    tolti = []
    while torneo.get("rounds") and torneo["rounds"][-1].get("round", 0) > numero:
        tolti.append(_togli_l_ultimo_turno(torneo))
    return tolti


def _togli_l_ultimo_turno(torneo):
    """Toglie l'ultimo turno del torneo, che deve averne almeno uno, con i
    suoi abbinamenti e i suoi risultati, e riporta il torneo allo stato del
    turno prima: storico, punti, colori e ritiri dei giocatori, turno
    corrente e numero della prossima partita. Restituisce il numero del
    turno tolto. Fino alla 10.18.1 stava dentro rollback_to_previous_round."""
    current_round = torneo.get("current_round", 1)
    rounds = torneo["rounds"]

    # Rimuovi l'ultimo round
    last_round_obj = rounds.pop()
    last_round_num = last_round_obj.get("round", current_round)

    # 2. Rimuovi le partite dell'ultimo round dallo storico di ciascun giocatore
    for player in torneo.get("players", []):
        ultimo_turno_giocato = ultimo_turno_nello_storico(player)
        player["results_history"] = [
            res
            for res in player.get("results_history", [])
            if res.get("round", 0) != last_round_num
        ]
        # Il ritiro si annulla solo se il giocatore era ancora in gioco nel
        # turno che viene cancellato: chi si era ritirato prima resta ritirato.
        if player.get("withdrawn", False) and ultimo_turno_giocato >= last_round_num:
            player["withdrawn"] = False

        # Ricalcola i punti e lo stato del giocatore dallo storico rimanente
        _ricalcola_stato_giocatore_da_storico(player)

    # 3. Aggiorna il numero del turno corrente
    if rounds:
        torneo["current_round"] = len(rounds)
    else:
        torneo["current_round"] = 1

    torneo["concluded"] = False
    if e_a_squadre(torneo):
        _le_squadre_senza_il_turno(torneo, last_round_obj)

    # 4. Ricalcola il prossimo ID partita
    max_id = 0
    for r in rounds:
        for m in r.get("matches", []):
            max_id = max(max_id, m.get("id", 0))
    torneo["next_match_id"] = max_id + 1

    # Ricostruisci il dizionario cache per coerenza
    torneo["players_dict"] = {p["id"]: p for p in torneo.get("players", [])}
    return last_round_num


def tornei_nella_cartella_del_programma():
    """I file dei tornei della cartella del programma, con il percorso
    intero: quelli in corso e in preparazione, senza i tornei conclusi non
    ancora archiviati, il database dei giocatori e le impostazioni. Sono i
    tornei che l'albero della finestra elenca da se', fuori dall'archivio,
    e dalla 10.19.41 anche quelli che la versione a riga di comando propone
    all'avvio: fino alla 10.19.40, e gia' nella 10.0.0, la console li
    cercava nella cartella da cui Tornello era avviato (decisione di
    Gabriele del 7 novembre 2026).
    La cartella passa da glob.escape, come in omonimi.py: le parentesi
    quadre di un nome come Tornello [prova] sono lettere, e non un insieme
    di caratteri. Senza, nella prima stesura della 10.19.41, la console
    avviata da quella cartella non trovava piu' i suoi tornei, che fino
    alla 10.19.40 trovava, e l'albero non li trovava gia' prima."""
    from config import PLAYER_DB_FILE

    return [
        f
        for f in glob.glob(os.path.join(glob.escape(user_data_path("")), "Tornello - *.json"))
        if "- concluso_" not in os.path.basename(f).lower()
        and os.path.basename(f) != os.path.basename(PLAYER_DB_FILE)
        and os.path.basename(f) != "Tornello - Settings.json"
    ]


def load_tournament(filename_to_load, motivi=None):
    """Carica lo stato del torneo corrente dal file JSON.
    Un file che non c'e', o che non si apre, da' None. Dalla 10.19.42 non si
    apre, come nella finestra, anche un file che non e' UTF-8 o un json
    annidato oltre il limite di Python: fino alla 10.19.41, e gia' nella
    10.0.0, l'errore usciva da qui, e fermava la console. Se motivi e' una
    lista, riceve del motivo la sola descrizione, come in save_tournament, e
    qui non si stampa niente, perche' il messaggio lo da' la console, con il
    file (decisione di Gabriele del 7 novembre 2026); senza, il motivo si
    stampa come prima.
    Dalla 10.19.47 un file che si legge, ma non ha la forma di un torneo, per
    esempio una lista, un oggetto senza il nome o con i turni che non sono
    una lista, solleva FileNonTorneo, con la frase del messaggio Non è un
    torneo della finestra, e un errore nei dati del torneo, per esempio un
    iscritto senza il suo identificativo, esce com'e': li dice la console,
    in _torneo_dal_file. La forma e' quella della finestra, di
    con_la_forma_di_un_torneo di omonimi.py. Fino alla 10.19.46, e gia' nella
    10.0.0, un oggetto senza il nome o senza gli iscritti si apriva, con il
    nome Torneo Sconosciuto o senza iscritti, e gli altri fermavano la
    console (decisione di Gabriele dell'8 novembre 2026)."""
    from omonimi import FileNonTorneo, con_la_forma_di_un_torneo

    if os.path.exists(filename_to_load):
        try:
            with open(filename_to_load, encoding="utf-8") as f:
                torneo_data = con_la_forma_di_un_torneo(json.load(f), filename_to_load)
                torneo_data.setdefault("name", _("Torneo Sconosciuto"))
                torneo_data.setdefault(
                    "start_date", datetime.now().strftime(DATE_FORMAT_ISO)
                )
                torneo_data.setdefault(
                    "end_date", datetime.now().strftime(DATE_FORMAT_ISO)
                )
                torneo_data.setdefault("total_rounds", 0)
                torneo_data.setdefault("current_round", 1)
                torneo_data.setdefault("next_match_id", 1)
                torneo_data.setdefault("rounds", [])
                torneo_data.setdefault("players", [])
                torneo_data.setdefault("launch_count", 0)
                torneo_data.setdefault("site", _("Luogo Sconosciuto"))
                torneo_data.setdefault(
                    "federation_code", "ITA"
                )  # Federazione del torneo
                torneo_data.setdefault("chief_arbiter", "N/D")
                torneo_data.setdefault("deputy_chief_arbiters", "")
                torneo_data.setdefault("time_control", "Standard")
                torneo_data.setdefault("bye_value", 0.5)
                if "players" in torneo_data:
                    for p in torneo_data["players"]:
                        p["opponents"] = set(p.get("opponents", []))
                        p.setdefault("white_games", 0)
                        p.setdefault("black_games", 0)
                        p.setdefault(
                            "received_bye_count", 0
                        )  # Esempio se avevi aggiunto questo
                        p.setdefault("received_bye_in_round", [])
                torneo_data["players_dict"] = {
                    p["id"]: p for p in torneo_data.get("players", [])
                }
                return torneo_data
        except FileNonTorneo:
            # E' anche un ValueError, ma non e' un file che non si legge: il
            # suo messaggio e' un altro.
            raise
        except (OSError, ValueError, RecursionError) as e:
            # ValueError comprende il JSON rovinato e il testo che non e'
            # UTF-8; RecursionError e' il json annidato oltre il limite di
            # Python. Sono gli errori che anche la finestra tratta come un
            # file che non si apre, in MainFrame.load_tournament.
            if motivi is None:
                print(
                    _(
                        "Errore durante il caricamento del torneo ({filename}): {error}"
                    ).format(filename=filename_to_load, error=e)
                )
            else:
                motivi.append(descrizione_del_motivo(e))
            return None
    if motivi is not None:
        # Il file che non c'e', per esempio sparito dopo che la console lo
        # aveva elencato: la descrizione e' quella che il sistema darebbe
        # aprendolo.
        motivi.append(os.strerror(errno.ENOENT))
    return None


def _turni_del_torneo(torneo):
    """Quanti turni ha il torneo, e in un girone quali sono completi, None in
    uno svizzero: quello che serve a _copia_se_torneo_avanza."""
    turni = torneo.get("rounds", [])
    completi = {t.get("round") for t in turni if turno_completo(t)} if e_un_girone(torneo) else None
    return len(turni), completi


def _turni_nel_file(percorso):
    """_turni_del_torneo del torneo gia' salvato su disco; None se il file
    non c'e' ancora, nessun turno se c'e' ma non si legge.
    """
    if not os.path.exists(percorso):
        return None
    try:
        with open(percorso, encoding="utf-8") as f_in:
            return _turni_del_torneo(json.load(f_in))
    except (OSError, ValueError, AttributeError):
        return 0, None


def _copia_se_torneo_avanza(percorso, prima, ora):
    """Copia di sicurezza quando il torneo nasce e a ogni turno nuovo.
    Fino alla 10.0.1 le copie nascevano solo prima di finalizzazione, Time
    Machine, annullamento e ritorno alla preparazione: nell'uso di tutti i
    giorni non se ne faceva nessuna (issue 45). La copia si fa dopo la
    scrittura, quindi contiene i risultati fin qui e gli abbinamenti del
    turno appena nato.
    In un girone i turni nascono tutti insieme: una copia si fa allora, e
    poi una ogni volta che un turno si completa (issue 92). prima e ora sono
    quello che da' _turni_del_torneo.
    """
    if prima is None:
        create_backup(percorso, "creazione")
        return
    (turni_prima, completi_prima), (turni_ora, completi_ora) = prima, ora
    appena_completi = (completi_ora or set()) - (completi_prima or set())
    if turni_ora > turni_prima:
        create_backup(percorso, f"turno_{turni_ora}" if completi_ora is None else "calendario")
    elif appena_completi:
        create_backup(percorso, f"turno_completo_{max(appena_completi)}")


# I numeri della classifica che il ricalcolo prima del salvataggio scrive
# nei giocatori di un torneo in corso: i punti, che vengono dallo storico,
# gli spareggi, la performance, il fattore K, la variazione Elo, RIT in
# final_rank per un ritirato e la posizione in display_rank.
CAMPI_DELLA_CLASSIFICA = (
    "points",
    "buchholz",
    "buchholz_cut1",
    "aro",
    "final_rank",
    "performance_rating",
    "k_factor",
    "elo_change",
    "display_rank",
)
# Il segno di un campo che il giocatore non aveva.
_CAMPO_ASSENTE = object()


def _numeri_della_classifica_aggiornati(torneo):
    """Prima della scrittura del file, nei giocatori di un torneo in corso,
    o in preparazione, i numeri della classifica che la classifica del turno
    scritta subito dopo mostra: Buchholz, Buchholz Cut-1, ARO, performance,
    fattore K, variazione Elo, RIT in final_rank per un ritirato e la
    posizione in display_rank, con i punti ricalcolati dallo storico. Li
    calcola aggiorna_la_classifica_in_corso di reports.py, la stessa strada
    della classifica, e il torneo in memoria li riceve come li riceveva
    dalla classifica. Un torneo concluso tiene i valori della
    finalizzazione, e un torneo senza giocatori non ha niente da calcolare.
    Fino alla 10.19.30, e gia' nella 10.0.0, li ricalcolava soltanto la
    classifica, scritta dopo il salvataggio: nel file restavano quelli del
    salvataggio prima, e nella console, che scrive la classifica su una
    copia del torneo, quelli letti all'apertura (decisione di Gabriele del
    7 novembre 2026).
    Il ricalcolo non impedisce mai il salvataggio: se solleva un errore, i
    giocatori riprendono i numeri di prima, tutti, il torneo si salva con
    quelli, e la console lo dice."""
    if not isinstance(torneo, dict) or torneo.get("concluded", False) or not torneo.get("players"):
        return
    fotografia = None
    try:
        from reports import aggiorna_la_classifica_in_corso

        fotografia = (
            [(g, {campo: g.get(campo, _CAMPO_ASSENTE) for campo in CAMPI_DELLA_CLASSIFICA}) for g in torneo["players"]],
            torneo.get("players_dict", _CAMPO_ASSENTE),
        )
        aggiorna_la_classifica_in_corso(torneo)
    except Exception as e:  # noqa: BLE001 - un ricalcolo guasto non deve impedire il salvataggio
        if fotografia is not None:
            giocatori, players_dict = fotografia
            for giocatore, valori in giocatori:
                for campo, valore in valori.items():
                    if valore is _CAMPO_ASSENTE:
                        giocatore.pop(campo, None)
                    else:
                        giocatore[campo] = valore
            if players_dict is _CAMPO_ASSENTE:
                torneo.pop("players_dict", None)
            else:
                torneo["players_dict"] = players_dict
        print(
            _(
                "Avviso: i numeri della classifica del torneo {name} non si sono potuti ricalcolare prima del salvataggio, e il file li salva come erano: {error}"
            ).format(name=torneo.get("name", ""), error=e)
        )
        traceback.print_exc()


def save_tournament(torneo, filepath=None, motivi=None):
    """Salva lo stato corrente del torneo nel file JSON.
    Risponde vero se il file e' stato scritto. Gli errori restano stampati e
    non salgono, come sempre, ma chi deve fermarsi davanti a un salvataggio
    mancato ora lo sa: la finalizzazione, fino alla 10.8.8, archiviava e
    toglieva il file di prima, che non conteneva la conclusione.
    Dalla 10.19.19, se motivi e' una lista, il salvataggio che non riesce ci
    aggiunge il motivo: quello che da' il sistema, o la frase del nome
    mancante, la stessa della console, che non cambia. La finestra lo dice
    nel suo messaggio Torneo non salvato (decisione di Gabriele del 5
    novembre 2026): fino ad allora lo diceva soltanto la riga in console.
    Del motivo che da' il sistema va nella lista soltanto la descrizione,
    strerror, per esempio Accesso negato, perche' il percorso del file il
    messaggio lo dice gia'; per un OSError senza descrizione, e per un errore
    che non viene dal sistema, il testo intero. Fino alla revisione della
    10.19.19 c'era sempre il testo intero, che per un file bloccato alla
    sostituzione ha due percorsi con le barre doppie (decisione di Gabriele
    del 5 novembre 2026). La console stampa il testo intero, come prima.
    Dalla 10.19.31, prima di scrivere, un torneo in corso o in preparazione
    riceve i numeri della sua classifica, in memoria e nel file: vedi
    _numeri_della_classifica_aggiornati."""
    if motivi is None:
        motivi = []
    tournament_name_for_file = None  # Inizializza a None
    dynamic_tournament_filename = None  # Inizializza a None
    try:
        tournament_name_for_file = torneo.get("name")
        if not tournament_name_for_file:
            messaggio = _("Errore: Nome del torneo non presente. Impossibile salvare.")
            print(messaggio)
            motivi.append(messaggio)
            return False
        sanitized_name = sanitize_filename(tournament_name_for_file)
        if filepath:
            dynamic_tournament_filename = filepath
        else:
            dynamic_tournament_filename = user_data_path(
                f"Tornello - {sanitized_name}.json"
            )
        # Dalla 10.19.31 il file riceve i numeri della classifica del torneo
        # che salva, gli stessi della classifica scritta subito dopo; fino ad
        # allora aveva quelli del salvataggio prima. Il ricalcolo non
        # solleva errori: se non riesce, i numeri restano quelli di prima.
        _numeri_della_classifica_aggiornati(torneo)
        torneo_to_save = torneo.copy()
        # L'esito dell'ultimo abbinamento fallito vale solo finche' il
        # programma e' aperto: fino alla 10.13.1 finiva nel json al primo
        # salvataggio dopo il fallimento, e ci restava.
        for chiave in CHIAVI_ESITO_ABBINAMENTO:
            torneo_to_save.pop(chiave, None)
        # Prepara i dati per il salvataggio JSON
        if "players" in torneo_to_save:
            temp_players = []
            for p in torneo_to_save["players"]:
                player_copy = p.copy()
                # Converti set in lista PRIMA di salvare
                player_copy["opponents"] = list(player_copy.get("opponents", set()))
                temp_players.append(player_copy)
            torneo_to_save["players"] = temp_players
        # Rimuovi il dizionario cache che non è serializzabile o necessario salvare
        if "players_dict" in torneo_to_save:
            del torneo_to_save["players_dict"]
        # Scrittura atomica: il file buono viene sostituito solo a
        # salvataggio completato. Rilievo C1.
        turni_sul_disco = _turni_nel_file(dynamic_tournament_filename)
        scrivi_json_atomico(dynamic_tournament_filename, torneo_to_save)
        _copia_se_torneo_avanza(dynamic_tournament_filename, turni_sul_disco, _turni_del_torneo(torneo_to_save))
    except OSError as e:
        print(
            _("Errore durante il salvataggio del torneo ({filename}): {error}").format(
                filename=dynamic_tournament_filename, error=e
            )
        )
        motivi.append(e.strerror or str(e))
        return False
    except Exception as e:
        print(_("Errore imprevisto durante il salvataggio del torneo: {}").format(e))
        traceback.print_exc()  # Stampa più dettagli in caso di errore non previsto
        motivi.append(str(e))
        return False
    return True


def _piu_turni_al_giorno(start_date, total_duration, total_rounds):
    """Il calendario di un torneo con meno giorni che turni: i turni si
    distribuiscono sui giorni il piu' possibile alla pari, con i giorni in
    piu' ai primi, e ogni turno comincia e finisce nel suo giorno, in ordine.
    Un giorno e tre turni: tutti e tre in quel giorno; due giorni e cinque
    turni: tre il primo giorno e due il secondo."""
    per_giorno, giorni_con_uno_in_piu = divmod(total_rounds, total_duration)
    round_dates = []
    for giorno in range(total_duration):
        data = (start_date + timedelta(days=giorno)).strftime(DATE_FORMAT_ISO)
        turni_del_giorno = per_giorno + (1 if giorno < giorni_con_uno_in_piu else 0)
        for _turno in range(turni_del_giorno):
            round_dates.append(
                {"round": len(round_dates) + 1, "start_date": data, "end_date": data}
            )
    return round_dates


def calculate_dates(start_date_str, end_date_str, total_rounds):
    """Calcola le date di inizio e fine per ogni turno, distribuendo il tempo.
    Con meno giorni che turni piu' turni cadono nello stesso giorno (vedi
    _piu_turni_al_giorno)."""
    try:
        start_date = datetime.strptime(start_date_str, DATE_FORMAT_ISO)
        end_date = datetime.strptime(end_date_str, DATE_FORMAT_ISO)
        if end_date < start_date:
            print(_("Errore: la data di fine non può precedere la data di inizio."))
            return None
        total_duration = (end_date - start_date).days + 1
        if total_rounds <= 0:
            print(_("Errore: Il numero dei turni deve essere positivo."))
            return None
        # Dalla correzione della issue 75 i turni oltre il tetto di config.py,
        # MAX_ROUNDS, si rifiutano qui, prima di costruire la lista, per
        # riparo: la console e la procedura guidata non li fanno arrivare.
        # Senza, con meno giorni che turni, 10000000 turni darebbero una voce
        # per turno, oltre un minuto e gigabyte di memoria. Fino alla 10.19.73
        # il tetto non c'era, e un numero assurdo si rifiutava soltanto perche'
        # servivano altrettanti giorni.
        if total_rounds > MAX_ROUNDS:
            print(
                _("Errore: Il numero dei turni non può superare {max_rounds}.").format(
                    max_rounds=MAX_ROUNDS
                )
            )
            return None
        # Dalla correzione della issue 75 un torneo con meno giorni che turni,
        # per esempio un rapid di un giorno con tre turni, e' un caso normale,
        # e ha piu' turni nello stesso giorno (decisione di Gabriele del 21
        # dicembre 2026). Fino alla 10.19.73 il calendario si rifiutava, con
        # La durata totale del torneo (1 giorni) e' inferiore al numero di
        # turni previsti: la console usciva perdendo tutto, e la finestra
        # creava il torneo con il calendario vuoto. Con almeno un giorno per
        # turno il calendario e' quello di prima, byte per byte.
        if total_duration < total_rounds:
            return _piu_turni_al_giorno(start_date, total_duration, total_rounds)
        # Distribuzione più equa
        days_per_round_float = total_duration / total_rounds
        round_dates = []
        current_start_date = start_date
        accumulated_days = 0.0
        for i in range(total_rounds):
            round_num = i + 1
            accumulated_days += days_per_round_float
            # Determina l'offset del giorno di fine basato sull'accumulo arrotondato
            end_day_offset = round(accumulated_days)
            # L'offset del giorno di inizio è l'offset finale del turno precedente
            start_day_offset = (
                round(accumulated_days - days_per_round_float) if i > 0 else 0
            )
            # Calcola i giorni effettivi per questo turno
            current_round_days = end_day_offset - start_day_offset
            # Assicura almeno 1 giorno per turno
            if current_round_days <= 0:
                current_round_days = 1
            # Calcola la data di fine, che l'ultimo turno, e ogni turno che
            # andrebbe oltre, prendono dal torneo. Dalla correzione della
            # issue 76 la fine del torneo si confronta con i giorni che
            # restano prima di sommarli, e dopo l'ultimo turno non si cerca
            # piu' il giorno dopo: con la fine al 9999-12-31, l'ultimo giorno
            # che datetime sa scrivere, il giorno dopo non c'e'. Fino alla
            # 10.19.73 la somma andava in OverflowError, e calculate_dates
            # dava None da qualunque inizio. Le date sono quelle di prima.
            giorni_che_restano = (end_date - current_start_date).days
            current_end_date = (
                end_date
                if round_num == total_rounds or current_round_days - 1 > giorni_che_restano
                else current_start_date + timedelta(days=current_round_days - 1)
            )
            round_dates.append(
                {
                    "round": round_num,
                    "start_date": current_start_date.strftime(DATE_FORMAT_ISO),
                    "end_date": current_end_date.strftime(DATE_FORMAT_ISO),
                }
            )
            if round_num == total_rounds:
                break
            # Se non c'è più spazio, usa l'ultimo giorno disponibile: il
            # turno dopo comincerebbe oltre la fine del torneo.
            # Dalla correzione della issue 75 qui arrivano solo i tornei con
            # almeno un giorno per turno, e l'avviso non si e' mai visto: non
            # esce in nessun torneo da 1 a 300 giorni, con ogni numero di
            # turni, ne' fino a 2000 giorni con fino a 40 turni. Resta come
            # riparo.
            if current_end_date >= end_date:
                print(
                    _(
                        "Avviso: Spazio insufficiente per i turni rimanenti. Il turno {round_num} inizierà il {date} (ultimo giorno)."
                    ).format(round_num=round_num + 1, date=format_date_locale(end_date))
                )
                current_start_date = end_date
            else:
                # Prepara la data di inizio per il prossimo turno
                current_start_date = current_end_date + timedelta(days=1)
        return round_dates
    except ValueError:
        print(
            _(
                "Formato data non valido ('{start_date}' o '{end_date}'). Usa {date_format}."
            ).format(
                start_date=start_date_str,
                end_date=end_date_str,
                date_format=DATE_FORMAT_ISO,
            )
        )
        return None
    except Exception as e:
        print(_("Errore nel calcolo delle date: {error}").format(error=e))
        return None


CHIAVE_ERRORE_ABBINAMENTO = "_errore_abbinamento"
# Dalla 10.12.0: vero quando bbpPairings ha risposto con il codice 1, cioe'
# che nessun abbinamento rispetta i criteri assoluti. E' il solo caso in cui
# l'arbitro puo' comporre il turno a mano (issue 38).
CHIAVE_ABBINAMENTO_ESAURITO = "_abbinamento_esaurito"
# Le chiavi dell'esito, che valgono solo in memoria: save_tournament non le
# scrive nel json, e le toglie chi registra un turno.
CHIAVI_ESITO_ABBINAMENTO = (CHIAVE_ERRORE_ABBINAMENTO, CHIAVE_ABBINAMENTO_ESAURITO)


def _abbinamento_fallito(torneo, motivo, esaurito=False):
    """
    Registra il motivo del fallimento sul torneo e restituisce None.

    generate_pairings_for_round restituiva qui il valore di
    handle_bbpairings_failure, cioe' una stringa nel percorso testuale e
    un'eccezione in quello grafico, mentre tutti i chiamanti verificano se il
    risultato e' None. Il percorso di recupero non veniva quindi mai
    raggiunto e nell'interfaccia grafica l'eccezione finiva nel gestore
    globale come errore imprevisto. Ora il fallimento si riconosce dal None e
    il motivo resta leggibile con motivo_ultimo_fallimento.
    esaurito dice se il motore ha risposto che non esiste un abbinamento
    valido: dalla 10.12.0 lo legge abbinamento_esaurito, e chi chiama sa
    distinguere l'esaurimento delle coppie da un file rifiutato o da un
    eseguibile mancante.
    """
    if isinstance(torneo, dict):
        torneo[CHIAVE_ERRORE_ABBINAMENTO] = motivo
        torneo[CHIAVE_ABBINAMENTO_ESAURITO] = bool(esaurito)
    return


def motivo_ultimo_fallimento(torneo):
    """Il motivo dell'ultimo fallimento di abbinamento, da mostrare all'utente."""
    if isinstance(torneo, dict):
        return torneo.get(CHIAVE_ERRORE_ABBINAMENTO)
    return None


def abbinamento_esaurito(torneo):
    """Vero se l'ultimo abbinamento e' fallito perche' bbpPairings non ha
    trovato nessun abbinamento valido, il suo codice di uscita 1: i giocatori
    rimasti hanno esaurito le coppie ammesse. Falso per ogni altro errore."""
    if isinstance(torneo, dict):
        return bool(torneo.get(CHIAVE_ABBINAMENTO_ESAURITO))
    return False


def pulisci_esito_abbinamento(torneo):
    """Toglie dal torneo l'esito dell'ultimo abbinamento fallito, quando un
    turno viene registrato: il motivo non vale piu'."""
    if isinstance(torneo, dict):
        for chiave in CHIAVI_ESITO_ABBINAMENTO:
            torneo.pop(chiave, None)


def _elo_per_lo_start_rank(giocatore):
    """L'Elo di partenza che ordina i giocatori per lo start rank: initial_elo
    come numero, e DEFAULT_ELO se manca o non e' positivo. Dalla correzione
    della issue 83 il numero lo da' elo_nei_conti di utils, e un Elo null,
    che un file del torneo scritto a mano puo' avere, vale come un Elo che
    manca: fino alla 10.19.73 float() si fermava con un TypeError, e
    l'abbinamento del turno, con bbpPairings o composto a mano, non arrivava
    in fondo. Dalla stessa correzione la usano anche l'ordine di partenza
    della classifica, _ordine_di_partenza di reports, e il ramo initial_elo
    di get_criterion_value, che fino ad allora ne avevano una copia
    ciascuno, con lo stesso errore."""
    elo = elo_nei_conti(giocatore.get("initial_elo", DEFAULT_ELO))
    return elo if elo > 0 else DEFAULT_ELO


def ordina_per_start_rank(giocatori):
    """I giocatori nell'ordine dello start rank: Elo dal piu' alto, poi
    cognome e nome. E' l'ordine con cui il TRF numera i giocatori, e dalla
    10.12.0 serve anche alla composizione manuale del turno, per l'ordine
    delle scacchiere e per i colori."""
    return sorted(
        giocatori,
        key=lambda p: (
            -_elo_per_lo_start_rank(p),
            p.get("last_name", "").lower(),
            p.get("first_name", "").lower(),
        ),
    )


def mappa_start_rank(giocatori):
    """Lo start rank di ogni giocatore, da 1, come dizionario per id."""
    return {p["id"]: i + 1 for i, p in enumerate(ordina_per_start_rank(giocatori))}


def generate_pairings_for_round(torneo):
    """
    Genera gli abbinamenti per il turno corrente usando bbpPairings.exe.
    NON modifica più lo stato dei giocatori (punti/storico) per i BYE.
    Restituisce solo la lista delle partite generate.
    """
    if e_a_squadre(torneo):
        # bbpPairings abbina i giocatori, e le squadre hanno un motore loro.
        raise ValueError("bbpPairings non abbina le squadre")
    round_number = torneo.get("current_round")
    if round_number is None:
        raise ValueError(_("Numero turno corrente non definito nel torneo."))
    print(
        _("Generazione Abbinamenti Turno {round_num} con bbpPairings").format(
            round_num=round_number
        )
    )
    for player in torneo.get("players", []):
        _ricalcola_stato_giocatore_da_storico(player)
    _ensure_players_dict(torneo)
    lista_giocatori_attivi = [p.copy() for p in torneo.get("players", [])]
    if not lista_giocatori_attivi:
        print(
            _("Nessun giocatore attivo per il turno {round_num}.").format(
                round_num=round_number
            )
        )
        return []

    # 1. Creare mappa ID Tornello -> StartRank e viceversa
    players_sorted_for_start_rank = ordina_per_start_rank(lista_giocatori_attivi)

    mappa_id_a_start_rank = {
        p["id"]: i + 1 for i, p in enumerate(players_sorted_for_start_rank)
    }
    mappa_start_rank_a_id = {
        i + 1: p["id"] for i, p in enumerate(players_sorted_for_start_rank)
    }
    # 2. Generare la stringa TRF
    trf_string = genera_stringa_trf_per_bbpairings(
        torneo, players_sorted_for_start_rank, mappa_id_a_start_rank
    )
    if not trf_string:
        print(_("ERRORE: Fallita generazione della stringa TRF per bbpPairings."))
        return _abbinamento_fallito(
            torneo, _("Non è stato possibile preparare i dati per bbpPairings.")
        )
    # 3. Eseguire bbpPairings.exe
    success, bbp_output_data, bbp_message = run_bbpairings_engine(trf_string)
    all_generated_matches = []
    if success:
        print(_("bbpPairings eseguito con successo."))

        # 4. Parsare l'output delle coppie
        parsed_pairing_list = parse_bbpairings_couples_output(
            bbp_output_data["coppie_raw"], mappa_start_rank_a_id
        )
        if parsed_pairing_list is None:
            print(_("ERRORE: Fallimento parsing output coppie di bbpPairings."))
            return _abbinamento_fallito(
                torneo,
                _("Gli abbinamenti prodotti da bbpPairings non sono leggibili."),
            )
        # 5. Convertire in formato `all_matches`
        for i, match_info in enumerate(parsed_pairing_list):
            match_id_counter = torneo.get("next_match_id", 1)
            current_match = {
                "id": match_id_counter,
                "round": round_number,
                "white_player_id": match_info["white_player_id"],
                "black_player_id": match_info.get("black_player_id"),
                "result": match_info.get("result"),  # Sarà "BYE" o None
            }
            all_generated_matches.append(current_match)
            torneo["next_match_id"] = match_id_counter + 1
            # ---> IN QUESTA VERSIONE CORRETTA, NON C'È PIÙ ALCUN AGGIORNAMENTO DI STATO QUI <---
            # Le righe che aggiornavano punti, storico, avversari, colori, etc. sono state rimosse.
            # La funzione ora fa solo UNA cosa: genera gli abbinamenti.
    else:  # bbpPairings.exe ha fallito
        returncode = bbp_output_data.get("returncode", -1) if bbp_output_data else -1
        if returncode == 1:
            print(_("ATTENZIONE: bbpPairings non ha trovato abbinamenti validi."))
            return _abbinamento_fallito(
                torneo,
                _(
                    "bbpPairings non ha trovato alcun abbinamento valido per questo turno."
                ),
                esaurito=True,
            )
        print(
            _("ERRORE CRITICO da bbpPairings.exe: {message}").format(
                message=bbp_message
            )
        )
        return _abbinamento_fallito(torneo, bbp_message)
    print(_("Abbinamenti Turno {} generati.").format(round_number))
    return all_generated_matches


# Quello che cambia fra uno svizzero e un girone: passando dall'uno all'altro
# si tiene da parte, e tornando indietro si ritrova com'era.
IMPOSTAZIONI_DELLA_TIPOLOGIA = ("total_rounds", "bye_value", "tiebreaks")
# I turni di uno svizzero che non li ha ancora avuti: gli stessi che la
# procedura guidata propone.
TURNI_DELLO_SVIZZERO = 5


def cambia_la_tipologia(torneo, nuova, da_parte):
    """Passa un torneo in preparazione alla tipologia nuova (issue 92).

    Fra le due italiane cambiano soltanto i turni, che li danno gli iscritti.
    Fra uno svizzero e un girone cambiano anche il Valore del BYE e gli
    spareggi: la prima volta prendono i valori di partenza, e di un elenco di
    spareggi scelto dall'arbitro resta quello che vale; da_parte, un
    dizionario che tiene chi chiama, ricorda i valori lasciati, e tornando
    alla tipologia di prima li si ritrova. Restituisce le chiavi dei criteri
    dell'arbitro che nella tipologia nuova non valgono e sono usciti.
    """
    vecchia = tipologia(torneo)
    usciti = []
    if (vecchia in GIRONI) != (nuova in GIRONI):
        spareggi = criteri_a_squadre if e_a_squadre(torneo) else tiebreak_criteria
        da_parte[vecchia in GIRONI] = {k: copy.deepcopy(torneo.get(k)) for k in IMPOSTAZIONI_DELLA_TIPOLOGIA}
        valori = da_parte.get(nuova in GIRONI) or {}
        if "tiebreaks" not in valori:
            criteri = torneo.get("tiebreaks")
            if criteri and isinstance(criteri[0], str):
                criteri = tiebreak_criteria.migrate_old_tiebreaks(criteri, vecchia)
            if criteri == spareggi.get_default_tiebreaks(vecchia):
                criteri = None
            rimasti = [c for c in criteri or [] if spareggi.vale_per(c.get("key", ""), nuova)]
            usciti = [c.get("key", "") for c in criteri or [] if c not in rimasti]
            valori = {
                "total_rounds": TURNI_DELLO_SVIZZERO,
                "bye_value": bye_predefinito(nuova),
                **valori,
                "tiebreaks": rimasti or None,
            }
        torneo.update(copy.deepcopy(valori))
        # Senza una scelta dell'arbitro la chiave non si scrive, come sempre.
        if torneo["tiebreaks"] is None:
            del torneo["tiebreaks"]
    if nuova == SVIZZERO:
        torneo.pop("tournament_type", None)
    else:
        torneo["tournament_type"] = nuova
    if e_a_squadre(torneo):
        ammetti_il_bye(torneo, da_parte)
    prepara_il_calendario(torneo)
    return usciti


def iscritti_al_girone(torneo):
    """Chi entra nel sorteggio: tutti i giocatori tranne i ritirati, e in un
    torneo a squadre tutte le squadre."""
    if e_a_squadre(torneo):
        return squadre_in_gioco(torneo)
    return [p for p in torneo.get("players", []) if not p.get("withdrawn")]


def prepara_il_calendario(torneo):
    """I turni e le date di un torneo ancora in preparazione, da rifare dopo
    un cambio delle date, dei turni o, in un girone, degli iscritti. In un
    girone i turni li danno gli iscritti: zero finche' sono meno di tre, e
    allora il calendario e' vuoto, come quando sono troppi. A torneo iniziato
    non cambia niente, perche' le date dei turni giocati entrano nei report e
    nel PGN."""
    if torneo.get("rounds"):
        return
    if e_un_girone(torneo):
        turni = turni_del_girone(len(iscritti_al_girone(torneo)), tipologia(torneo))
        torneo["total_rounds"] = turni
        if not 0 < turni <= MAX_ROUNDS:
            torneo["round_dates"] = []
            return
    date = calculate_dates(torneo.get("start_date"), torneo.get("end_date"), torneo.get("total_rounds"))
    if date is not None:
        torneo["round_dates"] = date


def allinea_i_turni_del_girone(torneo):
    """In un girone il numero dei turni e' quello del suo calendario, o quello
    che danno gli iscritti prima del sorteggio: un file scritto a mano puo'
    averne un altro, e l'albero proporrebbe di calcolare un turno in piu', o
    non proporrebbe la finalizzazione. In uno svizzero non fa niente.
    Restituisce il torneo."""
    if e_un_girone(torneo):
        if torneo.get("rounds"):
            torneo["total_rounds"] = len(torneo["rounds"])
        elif torneo.get("total_rounds") != turni_del_girone(len(iscritti_al_girone(torneo)), tipologia(torneo)):
            prepara_il_calendario(torneo)
    return torneo


def registra_il_girone(torneo, numeri):
    """Il calendario di un girone, tutto insieme, dai numeri del sorteggio,
    un dizionario per identificativo. Le coppie e i colori sono quelli delle
    tabelle di Berger, e le partite di ogni turno si numerano nell'ordine
    delle scacchiere della tabella. Chi riposa ha gia' la sua partita, BYE:
    i punti li prende quando il suo turno e' completo.
    Un ritirato, che resta fuori dal sorteggio, esce anche dagli iscritti:
    capita con un torneo nato svizzero e riportato alla preparazione, e senza
    una partita nel calendario falserebbe i nomi dei turni e il Koya."""
    from models import Match, Round

    if e_a_squadre(torneo):
        return _registra_il_girone_a_squadre(torneo, numeri)
    identificativi = {p["id"] for p in iscritti_al_girone(torneo)}
    if set(numeri) != identificativi or not numeri_completi(numeri):
        raise ValueError("i numeri del sorteggio non corrispondono agli iscritti")
    torneo["players"] = iscritti_al_girone(torneo)
    prepara_il_calendario(torneo)
    for giocatore in torneo.get("players", []):
        if giocatore.get("id") in numeri:
            giocatore["draw_number"] = numeri[giocatore["id"]]
    chi_ha = {numero: identificativo for identificativo, numero in numeri.items()}
    turni = []
    partita = torneo.get("next_match_id") or 1
    for numero, coppie in enumerate(calendario(len(numeri), tipologia(torneo)), 1):
        partite = []
        for bianco, nero in coppie:
            partite.append(
                Match(
                    id=partita,
                    round=numero,
                    white_player_id=chi_ha[bianco],
                    black_player_id=None if nero is None else chi_ha[nero],
                    result="BYE" if nero is None else None,
                )
            )
            partita += 1
        turni.append(Round(round=numero, matches=partite).to_dict())
    torneo["next_match_id"] = partita
    torneo["rounds"] = turni
    torneo["current_round"] = 1
    torneo.pop("creation_suspended", None)
    pulisci_esito_abbinamento(torneo)
    _ensure_players_dict(torneo)
    return turni


def _registra_il_girone_a_squadre(torneo, numeri):
    """registra_il_girone per le squadre: le tabelle di Berger danno gli
    incontri, e ogni incontro nasce con le partite delle sue scacchiere e i
    primi della lista di ogni squadra. Le ritirate escono con i loro
    giocatori."""
    if set(numeri) != {s["id"] for s in squadre_in_gioco(torneo)} or not numeri_completi(numeri):
        raise ValueError("i numeri del sorteggio non corrispondono alle squadre")
    for chi in ritirate(torneo):
        togli_la_squadra(torneo, chi)
    prepara_il_calendario(torneo)
    _ensure_players_dict(torneo)
    fissa_i_numeri(torneo, numeri)
    chi_ha = {numero: identificativo for identificativo, numero in numeri.items()}
    torneo["rounds"] = [
        turno_a_squadre(torneo, numero, [(chi_ha[prima], None if seconda is None else chi_ha[seconda]) for prima, seconda in coppie])
        for numero, coppie in enumerate(calendario(len(numeri), tipologia(torneo)), 1)
    ]
    torneo.pop("creation_suspended", None)
    pulisci_esito_abbinamento(torneo)
    aggiorna_dopo_le_squadre(torneo)
    return torneo["rounds"]


def aggiorna_dopo_le_squadre(torneo):
    """Quello che dipende dai risultati, da rifare dopo ogni cambio che fanno
    le funzioni di squadre.py: una formazione, un tavolino, un ritiro. In un
    girone il turno corrente e l'ordine dello storico, e sempre i punti dei
    giocatori."""
    _ensure_players_dict(torneo)
    aggiorna_il_girone(torneo)
    ricalcola_punti_tutti_giocatori(torneo)


def _le_squadre_senza_il_turno(torneo, turno):
    """La parte di _togli_l_ultimo_turno che riguarda le squadre: torna in
    gioco chi si e' ritirato ed era nel turno tolto, come per i giocatori, e
    se ne vanno le penalita' di quel turno. In preparazione restano i numeri
    cambiati dall'arbitro, e l'avvio li ripropone; quelli della media Elo si
    rifanno, perche' le liste possono cambiare."""
    numero = turno.get("round") or 0
    in_gioco = {chi for incontro in incontri(turno) for chi in (incontro.get("white_team_id"), incontro.get("black_team_id"))}
    for la_squadra in squadre(torneo):
        if la_squadra.get("withdrawn") and la_squadra["id"] in in_gioco:
            la_squadra["withdrawn"] = False
        if la_squadra.get("penalties"):
            la_squadra["penalties"] = [p for p in la_squadra["penalties"] if (p.get("round") or 0) < numero]
            if not la_squadra["penalties"]:
                del la_squadra["penalties"]
        if not torneo["rounds"]:
            la_squadra.pop("rating", None)
            if not la_squadra.get("number_by_hand"):
                la_squadra.pop("draw_number", None)


def _controlla_le_squadre(torneo):
    """controlla_iscritti_e_turni per un torneo a squadre (issue 92): prima
    le liste, poi il numero delle squadre. Nello svizzero vale il conto dei
    giocatori: fra N squadre ci sono N-1 avversarie a testa, e i turni
    consigliati sono quelli del logaritmo."""
    storte = problemi_delle_squadre(torneo)
    if storte:
        return False, "\n".join([_("Queste squadre non possono ancora giocare:"), *storte]), None
    iscritte = len(squadre_in_gioco(torneo))
    if e_un_girone(torneo):
        massimo = massimo_iscritti(tipologia(torneo), MAX_ROUNDS)
        if iscritte < MINIMO_ISCRITTI:
            motivo = _("Per un girone all'italiana servono almeno {minimo} squadre, e al momento ne risultano {iscritte}.").format(
                minimo=MINIMO_ISCRITTI, iscritte=iscritte
            )
            return False, motivo, None
        if iscritte > massimo:
            motivo = _(
                "Le squadre sono {iscritte}, e un torneo di tipologia {tipologia} ne può avere al massimo {massimo}: con di più supererebbe i {turni} turni. Togli qualche squadra, oppure cambia la tipologia."
            ).format(iscritte=iscritte, tipologia=nome_della_tipologia(tipologia(torneo)), massimo=massimo, turni=MAX_ROUNDS)
            return False, motivo, None
        return True, None, None
    turni = int(torneo.get("total_rounds") or 0)
    if turni < 1:
        return False, _("Il torneo non ha turni previsti."), None
    minimo = turni + 1
    if iscritte < minimo:
        motivo = _(
            "Per un torneo di {turni} turni servono almeno {minimo} squadre, e al momento ne risultano {iscritte}: due squadre non si incontrano due volte. Iscrivi altre squadre oppure riduci il numero dei turni."
        ).format(turni=turni, minimo=minimo, iscritte=iscritte)
        return False, motivo, None
    consigliati = math.ceil(math.log2(iscritte))
    if turni < consigliati:
        avviso = _(
            "Con {iscritte} squadre i turni consigliati sono almeno {consigliati}, mentre il torneo ne prevede {turni}: la classifica finale rischia di lasciare troppe squadre a pari punti. Puoi procedere lo stesso."
        ).format(iscritte=iscritte, consigliati=consigliati, turni=turni)
        return True, None, avviso
    return True, None, None


def _controlla_gli_iscritti_del_girone(torneo):
    """controlla_iscritti_e_turni per un girone: da tre giocatori in su, e
    non tanti da superare i turni che Tornello sa tenere."""
    iscritti = len(iscritti_al_girone(torneo))
    if iscritti < MINIMO_ISCRITTI:
        motivo = _("Per un girone all'italiana servono almeno {minimo} giocatori, e al momento ne risultano {iscritti}.").format(
            minimo=MINIMO_ISCRITTI, iscritti=iscritti
        )
        return False, motivo, None
    massimo = massimo_iscritti(tipologia(torneo), MAX_ROUNDS)
    if iscritti > massimo:
        motivo = _(
            "Gli iscritti sono {iscritti}, e un torneo di tipologia {tipologia} ne può avere al massimo {massimo}: con di più supererebbe i {turni} turni. Togli qualche giocatore, oppure cambia la tipologia."
        ).format(iscritti=iscritti, tipologia=nome_della_tipologia(tipologia(torneo)), massimo=massimo, turni=MAX_ROUNDS)
        return False, motivo, None
    return True, None, None


def controlla_iscritti_e_turni(torneo):
    """Verifica che il numero di iscritti regga i turni previsti, prima che il
    torneo parta.
    Il primo vincolo e' matematico: fra N giocatori esistono N-1 avversari
    possibili, quindi non si possono giocare piu' di N-1 turni senza ripetere
    un incontro, cosa che il sistema svizzero non ammette. Servono percio'
    almeno turni piu' uno iscritti, altrimenti l'abbinatore si troverebbe
    prima o poi senza abbinamenti validi.
    Il secondo e' una raccomandazione arbitrale: con pochi turni il torneo non
    riesce a separare i primi classificati, e il numero consigliato e' il
    logaritmo in base due degli iscritti, arrotondato per eccesso.
    Restituisce una tupla: si puo' partire, motivo del divieto, avvertimento.
    """
    if not torneo or not isinstance(torneo, dict):
        return False, _("Nessun torneo da controllare."), None
    if e_a_squadre(torneo):
        return _controlla_le_squadre(torneo)
    if e_un_girone(torneo):
        return _controlla_gli_iscritti_del_girone(torneo)

    iscritti = len([p for p in torneo.get("players", []) if not p.get("withdrawn")])
    turni = int(torneo.get("total_rounds") or 0)

    if turni < 1:
        return False, _("Il torneo non ha turni previsti."), None
    if iscritti < 2:
        return (
            False,
            _("Servono almeno due giocatori iscritti per avviare un torneo."),
            None,
        )

    minimo_iscritti = turni + 1
    if iscritti < minimo_iscritti:
        return (
            False,
            _(
                "Per un torneo di {turni} turni servono almeno {minimo} giocatori, e "
                "al momento ne risultano {iscritti}. Fra {iscritti} giocatori ci sono "
                "solo {avversari} avversari possibili a testa, quindi dal turno "
                "{primo_turno_impossibile} in poi l'abbinatore non troverebbe più "
                "incontri nuovi. Iscrivi altri giocatori oppure riduci il numero dei "
                "turni."
            ).format(
                turni=turni,
                minimo=minimo_iscritti,
                iscritti=iscritti,
                avversari=iscritti - 1,
                primo_turno_impossibile=iscritti,
            ),
            None,
        )

    turni_consigliati = math.ceil(math.log2(iscritti))
    if turni < turni_consigliati:
        return (
            True,
            None,
            _(
                "Con {iscritti} giocatori i turni consigliati sono almeno "
                "{consigliati}, mentre il torneo ne prevede {turni}: la classifica "
                "finale rischia di lasciare troppi giocatori a pari punti. Puoi "
                "procedere lo stesso."
            ).format(iscritti=iscritti, consigliati=turni_consigliati, turni=turni),
        )

    return True, None, None


def riporta_torneo_alla_preparazione(torneo, tieni_i_ritirati=False):
    """Riporta un torneo iniziato alla fase in cui si iscrivono i giocatori.
    Cancella tutti i turni, toglie dall'elenco i giocatori che si erano
    ritirati e azzera lo stato di quelli rimasti, lasciando intatti i dati
    generali del torneo.
    Serve al caso in cui l'arbitro si accorge di aver sbagliato la creazione:
    l'alternativa sarebbe eliminare il torneo e ricominciare da capo, e chi si
    era ritirato non tornera' comunque a giocare.
    Con tieni_i_ritirati anche loro tornano iscritti: e' la Time Machine di
    un girone all'italiana, che si usa anche per un sorteggio da rifare, e
    non deve perdere nessuno (issue 92).
    Restituisce True se il torneo e' stato riportato indietro.
    """
    if not torneo or not isinstance(torneo, dict):
        return False
    torneo["rounds"] = []
    torneo["current_round"] = 1
    torneo["next_match_id"] = 1
    pulisci_esito_abbinamento(torneo)
    torneo["concluded"] = False
    if e_a_squadre(torneo):
        _riporta_le_squadre_alla_preparazione(torneo, tieni_i_ritirati)
    # In un torneo a squadre il ritiro e' della squadra, e le ritirate sono
    # gia' uscite.
    rimasti = [p for p in torneo.get("players", []) if tieni_i_ritirati or e_a_squadre(torneo) or not p.get("withdrawn")]
    torneo["players"] = rimasti
    torneo["players_dict"] = {p["id"]: p for p in rimasti}
    for giocatore in rimasti:
        giocatore["results_history"] = []
        giocatore["withdrawn"] = False
        giocatore["final_rank"] = None
        giocatore["display_rank"] = None
        giocatore["buchholz"] = 0.0
        giocatore["buchholz_cut1"] = None
        giocatore["performance_rating"] = None
        giocatore["elo_change"] = None
        giocatore["games_this_tournament"] = 0
        giocatore["downfloat_count"] = 0
        # Il numero del sorteggio di un girone: il prossimo si rifa'.
        giocatore.pop("draw_number", None)
        giocatore.pop("final_board_performance", None)
        _ricalcola_stato_giocatore_da_storico(giocatore)
    # In un girone chi si era ritirato non conta piu', e i turni cambiano.
    if e_un_girone(torneo):
        prepara_il_calendario(torneo)
    return True


def _riporta_le_squadre_alla_preparazione(torneo, tieni_i_ritirati):
    """La parte di riporta_torneo_alla_preparazione che riguarda le squadre:
    le ritirate escono coi loro giocatori, o tornano in gioco, e delle altre
    se ne vanno il numero, le penalita' e la posizione."""
    for la_squadra in list(squadre(torneo)):
        if la_squadra.get("withdrawn") and not tieni_i_ritirati:
            togli_la_squadra(torneo, la_squadra["id"])
            continue
        la_squadra["withdrawn"] = False
        for chiave in ("draw_number", "number_by_hand", "rating", "penalties", "final_rank", "final_order", "final_match_points", "final_game_points", "final_tiebreaks"):
            la_squadra.pop(chiave, None)


# Margine di sicurezza sul numero minimo di giocatori necessari per portare a
# termine i turni che restano. Il minimo e' quello matematico, turni rimanenti
# piu' uno, senza margine: un ritiro non e' una scelta dell'arbitro ma un fatto,
# e un margine avrebbe costretto a rifare tornei che potevano proseguire. Se il
# sistema svizzero esaurisce ugualmente le combinazioni prima del limite, la
# via prevista e' l'abbinamento manuale dell'arbitro, Issue 38.
MARGINE_GIOCATORI = 0
# Sotto questo numero di giocatori attivi non si abbina piu' niente, nemmeno a
# mano: e' il solo caso in cui, dalla 10.13.1, il ritiro resta un bivio.
MINIMO_GIOCATORI_ATTIVI = 2


def controlla_ritiro_possibile(torneo, player_id):
    """Dice se il torneo puo' ancora arrivare in fondo dopo il ritiro di questo
    giocatore, o di questa squadra in un torneo a squadre. Restituisce una
    tupla: si puo' ritirare, quanti resterebbero attivi, quanti ne
    servirebbero, quanti turni restano da giocare.
    """
    if not torneo or not isinstance(torneo, dict):
        return False, 0, 0, 0

    attivi = [
        p
        for p in (squadre(torneo) if e_a_squadre(torneo) else torneo.get("players", []))
        if not p.get("withdrawn") and p.get("id") != player_id
    ]
    resterebbero = len(attivi)
    turni_totali = int(torneo.get("total_rounds") or 0)
    turno_corrente = int(torneo.get("current_round") or 1)
    turni_rimanenti = max(0, turni_totali - turno_corrente)

    if turni_rimanenti == 0:
        # Il torneo e' all'ultimo turno: non ci sono altri abbinamenti da fare.
        return resterebbero >= 1, resterebbero, 1, 0

    necessari = turni_rimanenti + 1 + MARGINE_GIOCATORI
    return resterebbero >= necessari, resterebbero, necessari, turni_rimanenti


def valuta_ritiro(torneo, player_id):
    """Che cosa fare davanti al ritiro di un giocatore, per le tre strade
    della finestra: il tasto CANC nell'albero, il pulsante Ritira Giocatore
    della finestra del risultato e la domanda dopo un forfait. Restituisce
    una tupla: l'esito, quanti resterebbero attivi, quanti ne servirebbero,
    quanti turni restano da giocare. L'esito e':
    libero, se i giocatori bastano per i turni che restano;
    avviso, se non bastano: dalla 10.13.1 il ritiro si conferma dopo un
    avviso, perche' se il motore non riesce ad abbinare un turno l'arbitro
    lo compone a mano (issue 38), mentre fino alla 10.13.0 veniva impedito;
    bivio, se resterebbero meno di MINIMO_GIOCATORI_ATTIVI giocatori con dei
    turni ancora da giocare, o nessuno all'ultimo turno: il ritiro non si
    registra e restano il ritorno alla fase di iscrizione e l'eliminazione.
    """
    si_puo, resterebbero, necessari, turni_rimanenti = controlla_ritiro_possibile(
        torneo, player_id
    )
    if turni_rimanenti > 0 and resterebbero < MINIMO_GIOCATORI_ATTIVI:
        esito = "bivio"
    elif si_puo:
        esito = "libero"
    else:
        esito = "avviso" if turni_rimanenti > 0 else "bivio"
    return esito, resterebbero, necessari, turni_rimanenti


def registra_turno_a_squadre(torneo, coppie, round_number, manuale=False):
    """registra_turno per uno svizzero a squadre: il turno nasce dalle coppie
    di squadre nell'ordine dei tavoli, con le formazioni di partenza e i
    forfait dei posti vuoti. Il bye non si scrive: lo contano i conti delle
    squadre (issue 92). Ogni incontro ricorda se le due squadre avevano un
    punteggio diverso: una penalita' data dopo, per un turno passato, non
    cambia chi era floater (C.04.6, articolo 1.5)."""
    _ensure_players_dict(torneo)
    torneo.pop("creation_suspended", None)
    conto = conti(torneo)
    torneo["current_round"] = round_number
    turno = turno_a_squadre(torneo, round_number, coppie)
    for incontro in incontri(turno):
        if not e_il_riposo(incontro):
            incontro["floater"] = conto[incontro["white_team_id"]].primario != conto[incontro["black_team_id"]].primario
    if manuale:
        turno["manual_pairing"] = True
    torneo.setdefault("rounds", []).append(turno)
    pulisci_esito_abbinamento(torneo)
    ricalcola_punti_tutti_giocatori(torneo)
    return turno


def registra_bye_del_turno(torneo, matches, round_number):
    """
    Assegna al giocatore che ha ricevuto il bye i punti previsti dal torneo e
    ne scrive la voce nello storico, con il conteggio dei bye ricevuti.

    Va chiamata subito dopo aver generato gli abbinamenti di un turno. Prima
    esisteva solo nel percorso testuale, dentro il controller, e l'interfaccia
    grafica non assegnava nulla: chi riceveva il bye restava a zero punti.
    Restituisce la lista degli identificativi a cui il bye e' stato assegnato.
    """
    valore_bye = torneo.get("bye_value", 0.5)
    _ensure_players_dict(torneo)
    assegnati = []
    for match in matches or []:
        if match.get("result") != "BYE":
            continue
        bye_id = match.get("white_player_id")
        giocatore = torneo["players_dict"].get(bye_id)
        if not giocatore:
            continue
        storico = giocatore.setdefault("results_history", [])
        # Se il turno e' gia' registrato non si somma due volte, per esempio
        # quando gli abbinamenti vengono rigenerati dopo la Time Machine.
        if any(
            v.get("round") == round_number and v.get("opponent_id") == "BYE_PLAYER_ID"
            for v in storico
        ):
            continue
        giocatore["points"] = float(giocatore.get("points", 0.0)) + valore_bye
        storico.append(
            {
                "round": round_number,
                "opponent_id": "BYE_PLAYER_ID",
                "color": None,
                "result": "BYE",
                "score": valore_bye,
            }
        )
        giocatore["received_bye_count"] = giocatore.get("received_bye_count", 0) + 1
        giocatore.setdefault("received_bye_in_round", []).append(round_number)
        assegnati.append(bye_id)
    return assegnati


def registra_turno(torneo, matches, round_number, manuale=False):
    """Aggiunge al torneo il turno appena abbinato e restituisce il suo
    dizionario. Fa cio' che la finestra ripeteva in due punti, all'avvio del
    torneo e a ogni turno successivo: il turno diventa quello corrente, il bye
    riceve i suoi punti, le partite passano da Match e Round per avere la
    forma di sempre, e l'esito dell'ultimo abbinamento fallito si toglie.
    Dalla 10.12.0 la usa anche il turno composto a mano, con manuale vero:
    il turno porta allora il contrassegno manual_pairing (issue 38).
    Un torneo con un turno ha l'iscrizione finita: il contrassegno
    creation_suspended, che la console scrive sospendendo l'iscrizione, se ne
    va. Prima della revisione della 10.13.49 la finestra lo lasciava nel
    json del torneo avviato, e la console vi faceva ripartire la creazione."""
    from models import Match, Round

    torneo.pop("creation_suspended", None)
    torneo["current_round"] = round_number
    registra_bye_del_turno(torneo, matches, round_number)
    round_obj = Round(
        round=round_number,
        matches=[Match.from_dict(m) for m in matches],
        manual_pairing=manuale,
    )
    torneo.setdefault("rounds", []).append(round_obj.to_dict())
    pulisci_esito_abbinamento(torneo)
    return torneo["rounds"][-1]


def aggiorna_il_girone(torneo):
    """Quello che in un girone dipende dai risultati, da rifare dopo ogni
    risultato registrato o tolto: il riposo di ogni turno, che da' i suoi
    punti quando il turno e' completo e li perde se non lo e' piu', il turno
    corrente, che e' il primo con partite da fare, e lo storico dei giocatori
    in ordine di turno, in qualunque ordine siano arrivati i risultati. Di uno
    svizzero non cambia niente."""
    if not e_un_girone(torneo):
        return
    _ensure_players_dict(torneo)
    for turno in torneo.get("rounds", []):
        numero, partite = turno.get("round"), turno.get("matches", [])
        if turno_completo(turno):
            registra_bye_del_turno(torneo, partite, numero)
        else:
            _togli_il_riposo(torneo, partite, numero)
    for giocatore in torneo.get("players", []):
        giocatore.get("results_history", []).sort(key=lambda voce: voce.get("round") or 0)
        giocatore.get("received_bye_in_round", []).sort()
    torneo["current_round"] = primo_turno_da_giocare(torneo)
    ricalcola_punti_tutti_giocatori(torneo)


def ritira_dal_girone(torneo, player_id):
    """Il ritiro di un giocatore da un girone all'italiana, C.05, articolo
    6.6 (issue 92): le partite che gli mancano le vincono a forfait i suoi
    avversari. Restituisce quante partite ha chiuso o cambiato."""
    _ensure_players_dict(torneo)
    torneo["players_dict"][player_id]["withdrawn"] = True
    return _forfait_dei_ritirati(torneo)


def annulla_il_ritiro(torneo, player_id):
    """Il contrario di ritira_dal_girone: le partite chiuse dal ritiro tornano
    da giocare, con la loro programmazione, e quelle con un altro ritirato
    tornano vinte a forfait. Restituisce quante ne ha cambiate."""
    _ensure_players_dict(torneo)
    giocatore = torneo["players_dict"][player_id]
    giocatore["withdrawn"] = False
    giocatore["final_rank"] = None
    return _forfait_dei_ritirati(torneo)


def _forfait_dei_ritirati(torneo):
    """Porta le partite di un girone allo stato che vogliono i ritiri di
    adesso, qualunque sia l'ordine in cui sono arrivati: con un ritirato solo
    vince a forfait l'altro, con due e' doppio forfait. Tocca soltanto le
    partite senza risultato e quelle che ha chiuso un ritiro, che lo dicono
    con forfeit_by_withdrawal: i risultati dell'arbitro restano."""
    giocatori = torneo["players_dict"]
    cambiate = 0
    for turno in torneo.get("rounds", []):
        for partita in turno.get("matches", []):
            if e_un_riposo(partita) or (partita.get("result") is not None and not partita.get("forfeit_by_withdrawal")):
                continue
            bianco, nero = (bool(giocatori.get(partita.get(chi), {}).get("withdrawn")) for chi in ("white_player_id", "black_player_id"))
            voluto = {(True, True): "0-0F", (True, False): "F-1", (False, True): "1-F"}.get((bianco, nero))
            if partita.get("result") == voluto:
                continue
            _riporta_da_giocare(torneo, turno.get("round"), partita)
            if voluto:
                _apply_match_result_to_players(torneo, partita, voluto, float(voluto == "1-F"), float(voluto == "F-1"))
                partita["forfeit_by_withdrawal"] = True
            cambiate += 1
    aggiorna_il_girone(torneo)
    return cambiate


def _togli_il_riposo(torneo, partite, numero_turno):
    """Il contrario di registra_bye_del_turno, per il turno di un girone che
    ha ancora partite da fare."""
    for partita in partite:
        giocatore = torneo["players_dict"].get(partita.get("white_player_id"))
        if partita.get("result") != "BYE" or not giocatore or numero_turno not in giocatore.get("received_bye_in_round", []):
            continue
        giocatore["results_history"] = [v for v in giocatore.get("results_history", []) if v.get("round") != numero_turno]
        giocatore["received_bye_in_round"].remove(numero_turno)
        giocatore["received_bye_count"] = len(giocatore["received_bye_in_round"])


def ricalcola_punti_tutti_giocatori(torneo):
    """
    Forza il ricalcolo dei punti per tutti i giocatori partendo da zero,
    basandosi unicamente sulla loro cronologia dei risultati.
    Questa è la fonte di verità per i punteggi.
    In un girone all'italiana un ritirato con meno della meta' delle partite
    giocate e' fuori classifica, e nessuno ha punti per le partite con lui; in
    uno a squadre vale per la squadra e per tutti i suoi giocatori.
    """
    if not torneo or "players" not in torneo:
        return  # Non fare nulla se il torneo non è valido

    fuori = fuori_classifica(torneo)
    senza_valore = partite_fuori_classifica(torneo) if e_a_squadre(torneo) else ()
    for p in torneo.get("players", []):
        if fuori:
            p["points"] = punti_in_classifica(p, fuori)
            continue
        p["points"] = 0.0  # Azzera i punti
        for res in p.get("results_history", []):
            if (p.get("id"), res.get("round")) not in senza_valore:
                p["points"] += float(res.get("score", 0.0))


def _apply_match_result_to_players(torneo, match_obj, result_str, w_score, b_score):
    """
    Funzione di supporto che applica il risultato di una partita ai due giocatori
    e aggiorna tutte le strutture dati necessarie.
    """
    # Il risultato appartiene al turno della partita, non al turno in corso:
    # dopo un riavvolgimento i due valori possono differire e la voce finirebbe
    # nello storico del turno sbagliato.
    current_round_num = match_obj.get("round") or torneo.get("current_round")
    if not current_round_num:
        return

    wp_id = match_obj.get("white_player_id")
    bp_id = match_obj.get("black_player_id")

    # Lavoriamo direttamente sul dizionario cache per coerenza
    wp_data_obj = torneo["players_dict"].get(wp_id)
    bp_data_obj = torneo["players_dict"].get(bp_id)

    if not wp_data_obj or not bp_data_obj:
        print(
            f"ERRORE INTERNO: Impossibile trovare i giocatori {wp_id} o {bp_id} per applicare il risultato."
        )
        return

    # 1. Applica i punteggi
    wp_data_obj["points"] = float(wp_data_obj.get("points", 0.0)) + w_score
    # --- ECCO LA CORREZIONE FONDAMENTALE ---
    bp_data_obj["points"] = float(bp_data_obj.get("points", 0.0)) + b_score

    # 2. Aggiorna lo storico dei risultati
    wp_data_obj.setdefault("results_history", []).append(
        {
            "round": current_round_num,
            "opponent_id": bp_id,
            "color": "white",
            "result": result_str,
            "score": w_score,
        }
    )
    bp_data_obj.setdefault("results_history", []).append(
        {
            "round": current_round_num,
            "opponent_id": wp_id,
            "color": "black",
            "result": result_str,
            "score": b_score,
        }
    )

    # 3. Aggiorna l'oggetto 'match' originale nella lista dei round
    for r in torneo.get("rounds", []):
        if r.get("round") == current_round_num:
            for i, m in enumerate(r.get("matches", [])):
                if m.get("id") == match_obj.get("id"):
                    r["matches"][i]["result"] = result_str
                    r["matches"][i].pop("forfeit_by_award", None)
                    # Rimuovi la pianificazione se c'era
                    if r["matches"][i].get("is_scheduled"):
                        r["matches"][i]["is_scheduled"] = False
                    break
            break
    print(_("\nRisultato registrato con successo."))


def togli_programmazione(partita):
    """Toglie la programmazione a una partita da giocare, dalla 10.15.0
    (issue 58), come fa la console: is_scheduled a False e schedule_info
    tolto. Non basta spegnere is_scheduled: il pie' di pagina riconosce le
    partite programmate dalla data in schedule_info. Restituisce vero se la
    partita aveva una programmazione. Il salvataggio lo fa chi la chiama."""
    aveva = bool(partita.get("is_scheduled") or partita.get("schedule_info"))
    partita["is_scheduled"] = False
    partita.pop("schedule_info", None)
    return aveva


def e_un_riposo(partita):
    """Vero se la partita e' il riposo di un giocatore, il bye: senza
    avversario, o con l'avversario segnaposto dei turni vecchi. In un torneo a
    squadre non lo e' mai: chi non ha avversario ha davanti un posto vuoto, e
    la squadra che riposa non ha partite."""
    if partita.get("team_match_id") is not None:
        return False
    nero = partita.get("black_player_id")
    return not nero or nero == "BYE_PLAYER_ID" or partita.get("result") == "BYE"


def motivo_per_tenere_il_risultato(torneo, numero_turno, partita):
    """Perche' il risultato di una partita non si riporta fra quelle da
    giocare, oppure None se si puo'. Dalla 10.14.0 CANC su una partita
    giocata, nell'albero della finestra, la riporta fra quelle da giocare
    (issue 71), come [cancella] della console, che vale soltanto per il
    turno corrente. I motivi sono:
    torneo_concluso, per un torneo finalizzato;
    senza_risultato, se non c'e' un risultato da togliere;
    riposo, per il bye, che non e' un risultato ma una parte
    dell'abbinamento: lo assegna il motore, insieme ai suoi punti, e la
    console non lo propone fra le partite da cancellare;
    turno_chiuso, se dopo il turno della partita ne e' gia' stato abbinato
    un altro: i suoi risultati hanno deciso quegli abbinamenti, e il turno si
    riapre con la Time Machine. Il turno corrente con tutti i risultati,
    finche' il seguente non e' abbinato, resta aperto. Il regolamento FIDE
    (C.04.2, articolo 4.3) farebbe valere una correzione tardiva per
    l'abbinamento seguente, senza toccare quello gia' pubblicato: in Tornello
    quella strada non c'e';
    ritirato, se uno dei due giocatori si e' ritirato. Il ritiro e' venuto
    con questa partita o dopo, e la Time Machine, che lo annulla solo a chi
    ha giocato il turno che toglie, lo riconosce dallo storico: senza il
    risultato quel turno non ci sarebbe piu', e il ritiro resterebbe anche
    togliendo il turno.
    In un girone all'italiana, dove nessun turno dipende dai risultati di un
    altro, turno_chiuso non c'e': un risultato si toglie in qualunque turno
    (issue 92).
    In un torneo a squadre il ritiro e' della squadra, e ci sono:
    posto_vuoto, per il forfait di una scacchiera a cui manca un giocatore,
    che se ne va cambiando la formazione;
    squadra_ritirata, in un girone, dove i forfait li decide il ritiro;
    a_tavolino, per un incontro assegnato intero."""
    if torneo.get("concluded"):
        return "torneo_concluso"
    if partita.get("result") is None:
        return "senza_risultato"
    if e_un_riposo(partita):
        return "riposo"
    if e_a_squadre(torneo) and posto_vuoto(partita):
        return "posto_vuoto"
    turni = torneo.get("rounds", [])
    if not e_un_girone(torneo) and (not turni or numero_turno != max(t.get("round", 0) for t in turni)):
        return "turno_chiuso"
    if e_a_squadre(torneo):
        incontro = incontro_della_partita(next(t for t in turni if t.get("round") == numero_turno), partita)
        if e_un_girone(torneo) and ritirate(torneo) & {incontro.get("white_team_id"), incontro.get("black_team_id")}:
            return "squadra_ritirata"
        return "a_tavolino" if incontro.get("awarded") else None
    giocatori = torneo.get("players_dict", {})
    for chi in (partita.get("white_player_id"), partita.get("black_player_id")):
        if giocatori.get(chi, {}).get("withdrawn"):
            return "ritirato"
    return None


def pgn_in_testo(partita):
    """Il PGN della partita letta da python-chess, con intestazioni,
    commenti e varianti: e' il testo che Tornello tiene nel torneo e nella
    raccolta, lo stesso con python-chess 1.11 e con python-chess 2 (issue
    95, decisione di Gabriele del 13 dicembre 2026).

    La 2 non toglie piu' gli spazi e gli a capo ai bordi dei commenti, e
    scrive fra graffe loro i commenti di fila dopo una mossa, che la 1.11
    univa con uno spazio. Qui escono come dalla 1.11: uno per mossa,
    ripulito. Un commento di soli spazi non si scrive. Tutte le
    esportazioni di Tornello passano da qui: lo controlla una prova."""
    import chess.pgn

    class Esportatore(chess.pgn.StringExporter):
        def visit_comment(self, comment):
            voci = [comment] if isinstance(comment, str) else comment
            testo = " ".join(filter(None, voci)).strip()
            if testo:
                super().visit_comment(testo)

    return partita.accept(Esportatore(headers=True, comments=True, variations=True))


def pgn_senza_risultato(testo):
    """Il PGN con il risultato in sospeso, *, nell'intestazione e in fondo
    alle mosse. Un testo che python-chess non legge resta com'e'."""
    import io

    import chess.pgn

    try:
        partita = chess.pgn.read_game(io.StringIO(testo))
    except Exception:  # noqa: BLE001
        return testo
    if partita is None:
        return testo
    partita.headers["Result"] = "*"
    return pgn_in_testo(partita)


def _data_pgn_completa(testo, formato):
    """La data nella forma del PGN, AAAA.MM.GG, se testo e' una data vera
    scritta nel formato dato; altrimenti None."""
    if not isinstance(testo, str):
        return None
    try:
        data = datetime.strptime(testo.strip(), formato)
    except ValueError:
        return None
    return data.strftime("%Y.%m.%d")


def data_della_partita_pgn(intestazioni, partita, torneo):
    """La data da scrivere nell'intestazione Date del PGN di una partita,
    dalla 10.19.70. Vale la prima data completa fra: la Date del PGN
    incollato, la sua UTCDate, la data della programmazione della partita,
    l'inizio del turno, l'inizio del torneo. Senza nessuna, ????.??.??.
    intestazioni sono quelle del PGN letto, partita e torneo i dizionari
    del file del torneo."""
    for chiave in ("Date", "UTCDate"):
        data = _data_pgn_completa(intestazioni.get(chiave), "%Y.%m.%d")
        if data:
            return data
    programmazione = partita.get("schedule_info") or {}
    data = _data_pgn_completa(programmazione.get("date"), DATE_FORMAT_ISO)
    if data:
        return data
    numero_turno = partita.get("round", 1)
    periodo = next(
        (
            rd
            for rd in torneo.get("round_dates", [])
            if rd.get("round") == numero_turno
        ),
        None,
    )
    for grezza in ((periodo or {}).get("start_date"), torneo.get("start_date")):
        data = _data_pgn_completa(grezza, DATE_FORMAT_ISO)
        if data:
            return data
    return "????.??.??"


def cancella_risultato(torneo, numero_turno, partita):
    """Riporta fra quelle da giocare una partita giocata del turno corrente,
    dalla 10.14.0 (issue 71). Fa quello che fa [cancella] della console:
    toglie il risultato e i punteggi della partita, la voce del turno dallo
    storico dei due giocatori, e ricalcola i punti di tutti. In piu':
    - la programmazione torna com'era: il risultato registrato spegne
      is_scheduled ma tiene schedule_info, e senza riaccenderlo l'albero
      metterebbe la partita fra le non programmate, mentre il pie' di pagina,
      che guarda la data, la conterebbe fra le programmate;
    - il PGN resta, con il risultato in sospeso, cosi' la raccolta delle
      partite non dice un risultato che non c'e' piu'. Quando la partita
      riceve il risultato, la finestra riscrive l'intestazione come sempre.
    Il salvataggio e i report li fa chi la chiama; i controlli sono in
    motivo_per_tenere_il_risultato.
    In un girone all'italiana la partita puo' essere di qualunque turno, e
    quello che dipende dai risultati lo rifa' aggiorna_il_girone."""
    _riporta_da_giocare(torneo, numero_turno, partita)
    ricalcola_punti_tutti_giocatori(torneo)
    aggiorna_il_girone(torneo)


def _riporta_da_giocare(torneo, numero_turno, partita):
    """Il lavoro di cancella_risultato sulla partita e sullo storico dei due
    giocatori, senza ricalcolare i punti."""
    partita["result"] = None
    partita.pop("forfeit_by_withdrawal", None)
    partita.pop("forfeit_by_award", None)
    partita.pop("white_score", None)
    partita.pop("black_score", None)
    giocatori = torneo.get("players_dict", {})
    for chi in (partita.get("white_player_id"), partita.get("black_player_id")):
        giocatore = giocatori.get(chi)
        if giocatore and "results_history" in giocatore:
            giocatore["results_history"] = [
                voce
                for voce in giocatore["results_history"]
                if voce.get("round") != numero_turno
            ]
    if (partita.get("schedule_info") or {}).get("date"):
        partita["is_scheduled"] = True
    if partita.get("pgn"):
        partita["pgn"] = pgn_senza_risultato(partita["pgn"])
