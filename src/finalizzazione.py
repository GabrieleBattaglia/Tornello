import copy
import glob
import json
import os
import shutil
from datetime import datetime

from avvisi import guasto, scrivi_nel_log
from config import (
    ARCHIVED_TOURNAMENTS_DIR,
    DATE_FORMAT_ISO,
    PLAYER_DB_FILE,
    user_data_path,
)
from db_players import (
    database_non_letto,
    fattore_k_della_finalizzazione,
    messaggio_database_non_letto,
    save_players_db,
    scheda_dal_torneo,
    scheda_nel_database,
)

# Le due funzioni che riconoscono il torneo nello storico dei giocatori
# stanno in db_players dalla 10.10.0: le usa anche lo storno del ripristino,
# che deve trovare le stesse voci che la finalizzazione ha scritto.
from db_players import identita_del_torneo as _identita_del_torneo
from db_players import voce_di_questo_torneo as _voce_di_questo_torneo
from finalizzazione_squadre import (
    assegna_le_posizioni_finali,
    dai_la_medaglia_di_squadra,
    piazzamento_nello_storico,
)
from gironi import e_un_girone
from reports import (
    byte_della_raccolta_pgn,
    file_della_raccolta_pgn,
    save_standings_text,
)
from squadre import e_a_squadre
from stats import (
    calculate_elo_change,
    calculate_performance_rating,
    campo_elo_della_cadenza,
    campo_partite_della_cadenza,
    compute_aro,
    compute_buchholz,
    compute_buchholz_cut1,
    elo_a_cui_sommare_la_variazione,
    partite_della_cadenza,
    partite_giocate_nel_torneo,
    partite_valide_per_elo,
)
from tournament import (
    save_tournament,
)
from utils import (
    copia_di_sicurezza,
    create_backup,
    file_del_torneo,
    play_sound,
    sanitize_filename,
)

# Il confronto dei byte sta in utils dalla 10.10.0, condiviso con il
# ripristino delle copie di sicurezza e con le copie di chiusura.
from utils import stessi_byte as _stessi_byte


def cartella_di_lavoro_esterna(custom_path):
    """
    Dice se la cartella di lavoro del torneo e' davvero un'altra cartella
    rispetto a quella dell'applicazione.
    Serve all'archiviazione: i file del torneo concluso restano al loro posto
    solo quando l'arbitro ha scelto una cartella esterna, altrimenti vanno
    spostati in archivio invece di essere lasciati accanto al programma.
    Le due cartelle si confrontano come le confronta Windows, senza badare
    alle maiuscole: fino alla 10.13.47 la cartella del
    programma scritta in minuscolo, come succede in qualche json, contava
    come esterna, e alla finalizzazione i report restavano dov'erano
    invece di andare in archivio (issue 67).
    """
    if not custom_path:
        return False

    def chiave(percorso):
        return os.path.normcase(os.path.normpath(os.path.abspath(percorso)))

    try:
        return chiave(custom_path) != chiave(user_data_path(""))
    except (OSError, ValueError):
        # Percorso non risolvibile: meglio conservare gli originali che
        # rischiare di cancellarli.
        return True


def _stesso_file(primo, secondo):
    """Vero se i due percorsi portano allo stesso file sul disco."""
    try:
        return os.path.exists(secondo) and os.path.samefile(primo, secondo)
    except OSError:
        return False


def _copia_verificata(origine, destinazione, avvisa):
    """Copia un file del torneo concluso, il json o un report, in
    destinazione, in archivio o nella cartella di lavoro esterna, e rilegge
    la copia.
    Restituisce vero solo se alla fine la destinazione ha gli stessi byte
    dell'origine. Un file diverso che c'era gia' passa prima da una copia di
    sicurezza, e se quella non riesce resta com'e'. Fino alla 10.8.8 un file
    gia' presente non veniva sostituito e il json del torneo veniva cancellato
    lo stesso: una seconda finalizzazione lasciava in archivio il file della
    prima e perdeva quello giusto. avvisa riceve le frasi per l'utente.
    """
    nome = os.path.basename(destinazione)
    cartella = os.path.dirname(destinazione)
    if os.path.exists(destinazione):
        if _stessi_byte(origine, destinazione):
            return True
        if not create_backup(destinazione, "pre_archiviazione"):
            avvisa(
                _(
                    "Il file {name} in {path} non è stato sostituito: la copia di sicurezza del file che c'era non è riuscita."
                ).format(name=nome, path=cartella)
            )
            return False
        avvisa(
            _(
                "In {path} c'era già un file {name}: prima di sostituirlo ne è stata fatta una copia di sicurezza, nella cartella backup."
            ).format(name=nome, path=cartella)
        )
    try:
        shutil.copy2(origine, destinazione)
    except OSError as errore:
        avvisa(
            _("Copia di {name} in {path} non riuscita: {error}").format(
                name=nome, path=cartella, error=errore
            )
        )
        return False
    if not _stessi_byte(origine, destinazione):
        avvisa(
            _(
                "La copia di {name} in {path}, riletta, non è uguale all'originale."
            ).format(name=nome, path=cartella)
        )
        return False
    return True


def _metti_da_parte(percorso, avvisa):
    """Porta un file nella cartella backup, con rifinalizzazione nel nome, e
    lo toglie dal suo posto solo dopo aver riletto la copia. Serve ai file
    di una finalizzazione ripetuta che non entrano in archivio. Se la copia
    non torna il file resta dov'e', e avvisa lo dice."""
    copia = copia_di_sicurezza(percorso, "rifinalizzazione")
    if copia and _stessi_byte(percorso, copia):
        try:
            os.remove(percorso)
            return True
        except OSError as errore:
            avvisa(
                _("Il file {name} non si è potuto togliere da {path}: {error}").format(
                    name=os.path.basename(percorso),
                    path=os.path.dirname(percorso),
                    error=errore,
                )
            )
            return False
    avvisa(
        _(
            "Il file {name} resta in {path}: la sua copia nella cartella backup non è riuscita."
        ).format(name=os.path.basename(percorso), path=os.path.dirname(percorso))
    )
    return False


def _leggi_json_del_torneo(percorso):
    """Il contenuto di un json di torneo come dizionario, o None se il file
    non si legge o non contiene un dizionario."""
    try:
        with open(percorso, encoding="utf-8") as f:
            dati = json.load(f)
    except (OSError, ValueError):
        return None
    return dati if isinstance(dati, dict) else None


def _cartella_d_archivio(cartella_del_mese, nome_cartella, identita):
    """La cartella d'archivio del torneo dentro quella del mese: la cartella
    con il suo nome, se non contiene il json di un altro torneo; altrimenti
    la stessa seguita dalla data di inizio, e poi da _2, _3.
    Due edizioni con lo stesso nome concluse nello stesso mese finivano nella
    stessa cartella, e il json della seconda prendeva il posto di quello
    della prima, che spariva dai tornei conclusi. Un json che non si legge
    conta come quello di un altro torneo: meglio una cartella in piu' che
    sostituire un file di cui non si sa niente.
    Conta ogni json della cartella, con qualunque nome: fino alla revisione
    della 10.19.7 si guardava soltanto quello con il nome del file del
    torneo, e un torneo rinominato da Dati con il nome di un'edizione
    archiviata, che tiene il file di prima, per esempio Tornello - Alfa.json,
    entrava nella cartella di quell'edizione, se concluso nello stesso mese,
    e ne sostituiva la classifica, gli altri report e la raccolta delle
    partite (issue 66). Una cartella che c'e' e non si legge non si usa;
    una che non c'e' va bene, e nasce dopo."""

    def adatta(cartella):
        try:
            nomi = os.listdir(cartella)
        except OSError:
            return not os.path.exists(cartella)
        for nome in nomi:
            if not nome.lower().endswith(".json"):
                continue
            dati = _leggi_json_del_torneo(os.path.join(cartella, nome))
            if dati is None or _identita_del_torneo(dati) != identita:
                return False
        return True

    base = os.path.join(cartella_del_mese, nome_cartella)
    if adatta(base):
        return base
    inizio = identita[1]
    if inizio:
        base = f"{base}_{inizio}"
        if adatta(base):
            return base
    numero = 2
    while not adatta(f"{base}_{numero}"):
        numero += 1
    return f"{base}_{numero}"


def _raccolta_del_torneo_scritta(torneo, file_del_torneo, avvisa, rimaste=None):
    """La raccolta delle partite in PGN del torneo che si finalizza, come la
    lascerebbe l'ultimo salvataggio della finestra (10.19.13, issue 66):
    quella di un'altra edizione archiviata, identica byte per byte a quella
    che il suo json scriverebbe, va nella sua cartella d'archivio, con una
    copia riletta, e l'originale nel cestino (raccolta_altrui_in_salvo);
    poi quella del torneo si scrive, o, se il torneo non ha partite in PGN,
    quella che c'e' va nel cestino (aggiorna_la_raccolta_pgn). Le frasi per
    l'utente passano da avvisa, che le stampa e le da' alla finestra Avvisi
    della finalizzazione. Vero se al percorso della raccolta c'e' adesso
    quella del torneo, da portare in archivio con i report.
    rimaste sono le raccolte che il cestino non ha preso, come chiavi di
    percorso: la finestra passa le sue, e senza la finalizzazione ne ha di
    sue, cosi' la guardia e l'aggiornamento non chiedono due volte al
    cestino la stessa raccolta. Dalla revisione della 10.19.13 una raccolta
    che non si e' potuta scrivere, per esempio perche' un altro programma
    la tiene bloccata, lo dice un avviso: fino ad allora l'archivio restava
    senza raccolta, e la finestra non lo diceva. Una raccolta di un'altra edizione archiviata che
    resta dov'e' la dice soltanto l'avviso della guardia: fino alla stessa
    revisione la seguiva quello della raccolta rimasta, che la chiamava
    raccolta del torneo.
    Dalla stessa revisione la raccolta che ha partite che il torneo non ha,
    e che non e' di un'altra edizione archiviata, e' una raccolta rimasta
    anche qui, con la regola dell'apertura nella finestra,
    raccolta_rimasta_all_apertura, e va nella cartella backup prima di
    essere sostituita: fino ad allora, senza rimaste, si
    sostituiva senza copia, per esempio dopo una copia non riuscita nella
    finestra e una chiusura di Tornello (decisione di Gabriele del 4
    novembre 2026)."""
    from omonimi import (
        _contiene,
        aggiorna_la_raccolta_pgn,
        raccolta_altrui_in_salvo,
        raccolta_rimasta,
        raccolta_rimasta_all_apertura,
    )

    rimaste = set() if rimaste is None else rimaste
    nome = torneo.get("name", "")
    esito = raccolta_altrui_in_salvo(torneo, file_del_torneo, solo_archiviate=True, rimaste=rimaste)
    if not esito.in_salvo:
        avvisa(
            esito.testo
            + "\n"
            + _(
                "La raccolta delle partite del torneo {name} non è stata scritta e non va in archivio, e quella che c'è resta dov'è: spostala tu in un'altra cartella. Le partite del torneo restano nel suo file, in archivio."
            ).format(name=nome)
        )
        return False
    if esito.testo:
        avvisa(esito.testo)
    ritrovata = raccolta_rimasta_all_apertura(torneo, file_del_torneo)
    aggiornata = aggiorna_la_raccolta_pgn(torneo, file_del_torneo, rimaste=rimaste, ritrovate={ritrovata} if ritrovata else None)
    # La raccolta di un'altra edizione archiviata, che la guardia ha appena
    # riconosciuto e che resta dov'e', non e' la raccolta rimasta del torneo:
    # l'avviso di raccolta_rimasta la chiamerebbe sua, e direbbe che il
    # torneo non ha piu' partite in PGN. Non segue, come nella finestra, dove
    # non segue gia' dalla revisione della 10.19.13 (decisione di Gabriele
    # del 4 novembre 2026).
    if aggiornata.rimasta and not esito.di_un_altra_edizione:
        avvisa(
            raccolta_rimasta(aggiornata.rimasta, nome)
            + " "
            + _("Non va in archivio con il torneo.")
        )
    percorso = file_della_raccolta_pgn(torneo, file_del_torneo)
    if aggiornata.non_scritta:
        if os.path.isfile(percorso):
            coda = _(
                "Non va in archivio con il torneo, e nella cartella {cartella} resta quella che c'era prima, che non ha le partite del torneo come sono alla fine: se non ti serve più, spostala o cancellala tu. Le partite del torneo restano nel suo file, in archivio."
            )
        else:
            coda = _("Non va in archivio con il torneo. Le partite del torneo restano nel suo file, in archivio.")
        avvisa(aggiornata.non_scritta + "\n" + coda.format(cartella=os.path.dirname(percorso)))
        return False
    proprio = byte_della_raccolta_pgn(torneo)
    return proprio is not None and _contiene(percorso, proprio)


def finalize_tournament(torneo, players_db, current_tournament_filename, avvisi=None, raccolte_rimaste=None):
    """
    Completa il torneo: calcola Elo/Performance/Spareggi, aggiorna DB giocatori,
    e archivia tutti i file del torneo in una sottocartella dedicata.
    Restituisce True se la finalizzazione (inclusa l'archiviazione) ha avuto successo, False altrimenti.
    Dalla 10.8.9 e' False anche quando il database e' aggiornato ma il json
    del torneo non ha raggiunto l'archivio: prima la finestra annunciava il
    torneo concluso e archiviato, e il file restava nella radice, nascosto
    dall'albero perche' concluso.
    avvisi, se c'e', e' una lista che riceve le frasi da mostrare all'utente:
    senza di loro la finestra non saprebbe dei giocatori lasciati come erano o del file del
    torneo rimasto al suo posto.
    raccolte_rimaste, se c'e', e' l'insieme delle raccolte delle partite
    che il cestino della finestra non ha preso, come chiavi di percorso:
    la finalizzazione non ci riprova, e una rimasta, prima di essere
    sostituita, va nella cartella backup, come nei salvataggi della
    finestra (revisione della 10.19.13).
    """
    if avvisi is None:
        avvisi = []

    def avvisa(frase):
        avvisi.append(frase)

    tournament_name_original = torneo.get("name")
    if not tournament_name_original:
        avvisa(
            _(
                "ERRORE CRITICO: Nome del torneo non presente nell'oggetto torneo. Impossibile finalizzare."
            )
        )
        return False
    # Un database dei giocatori che c'e' ma non si e' potuto leggere arriva
    # vuoto: tutti gli iscritti risulterebbero mancanti, la fase 5 li
    # creerebbe e il salvataggio lascerebbe sul disco un database con i soli
    # iscritti del torneo. La finalizzazione non parte, e niente cambia: il
    # torneo resta da concludere (10.13.16).
    if database_non_letto(players_db):
        avvisa(messaggio_database_non_letto(players_db))
        avvisa(
            _(
                "La finalizzazione non parte: il torneo resta da concludere, e il database dei giocatori e l'archivio restano come sono."
            )
        )
        return False
    sanitized_tournament_name = sanitize_filename(tournament_name_original)
    # Il torneo concluso si salva nel file da cui e' stato aperto. Fino alla
    # 10.8.8 si salvava sempre nella radice: con un torneo aperto da un'altra
    # cartella, in archivio andava il file aperto, ancora da concludere, e
    # nella radice nasceva un json concluso che l'albero non mostrava, sopra
    # un eventuale torneo con lo stesso nome.
    percorso_del_torneo = current_tournament_filename or user_data_path(
        f"Tornello - {sanitized_tournament_name}.json"
    )

    # --- Creazione backup pre-finalizzazione ---
    backup_db_ok = create_backup(PLAYER_DB_FILE, "pre_finalize_db")
    backup_torneo_ok = True
    if current_tournament_filename and os.path.exists(current_tournament_filename):
        backup_torneo_ok = create_backup(
            current_tournament_filename, "pre_finalize_torneo"
        )

    if not backup_db_ok or not backup_torneo_ok:
        avvisa(
            _(
                "ATTENZIONE: Fallita la creazione di uno o più file di backup. Procedo ugualmente..."
            )
        )

    if "players_dict" not in torneo or len(torneo["players_dict"]) != len(
        torneo.get("players", [])
    ):
        torneo["players_dict"] = {p["id"]: p for p in torneo.get("players", [])}
    num_players = len(torneo.get("players", []))
    if num_players == 0:
        avvisa(_("Nessun giocatore nel torneo, impossibile finalizzare."))
        return False
    # --- Fase 1: Determina K-Factor e conta partite giocate nel torneo ---
    tournament_start_date = torneo.get("start_date")
    # La cadenza del torneo, che sceglie il fattore K, la tabella del
    # punteggio atteso e le regole della soglia dei 400 punti e dei 600 punti.
    cadenza_del_torneo = torneo.get("tournament_category", "standard")
    for p in torneo.get("players", []):
        player_id = p.get("id")
        # Anche un ritirato ha il suo K e le sue partite: quelle che ha
        # giocato prima del ritiro si valutano, come tutte le partite in cui
        # i due giocatori hanno fatto almeno una mossa (articolo 5.1 del
        # regolamento FIDE sul rating, B.02, e 4.1 di quello rapid e blitz).
        # Fino alla 10.19.0 (issue 73) restavano fuori dalla sua variazione
        # e dalle sue partite giocate, mentre i suoi avversari le avevano.
        if not player_id:
            p["k_factor"] = None
            p["games_this_tournament"] = 0
            continue
        # Il K viene dalla scheda del database, oppure, per chi il database
        # non ha, dalla scheda che la fase 5 creera' per lui con i dati del
        # torneo (10.13.16). Fino alla 10.13.15 per lui valeva il K di
        # ripiego, 20, e la fase 5 lo saltava. La classifica in corso passa
        # dalla stessa funzione, cosi' la sua colonna Elo Var. e' quella che
        # la finalizzazione applica (10.13.17).
        # Dalla 10.13.54 il K e' quello della cadenza del torneo (issue 65).
        p["k_factor"] = fattore_k_della_finalizzazione(
            p, players_db, tournament_start_date, cadenza_del_torneo
        )
        # Le partite che entrano nelle partite giocate del database: dalla
        # 10.13.53 non i forfait, come vuole l'articolo 5.1 del regolamento
        # FIDE sul rating (issue 65), e dalla 10.19.5, nei rapid e nei
        # blitz, non quelle della regola dei 600 punti (issue 73).
        p["games_this_tournament"] = partite_giocate_nel_torneo(
            p, torneo["players_dict"], cadenza_del_torneo
        )
    # --- Fase 2: Calcola Spareggi, Performance, Elo Change ---
    players_dict_for_calculations = torneo[
        "players_dict"
    ]  # Usiamo il dizionario per coerenza
    for p in torneo.get("players", []):
        p_id = p.get("id")
        if not p_id or p.get("withdrawn", False):
            p["buchholz"] = 0.0
            p["buchholz_cut1"] = None  # O 0.0 se preferisci non avere None
            p["aro"] = None
            p["performance_rating"] = None
            # Il ritirato ha la variazione delle partite giocate prima del
            # ritiro, dalla 10.19.5 (issue 73): vedi la fase 1.
            p["elo_change"] = (
                calculate_elo_change(p, players_dict_for_calculations, cadenza_del_torneo)
                if p_id
                else None
            )
            continue

        if e_un_girone(torneo) or e_a_squadre(torneo):
            # Il regolamento non lo ammette nei gironi (C.07, articolo 8), e in
            # un torneo a squadre e' delle squadre, non dei giocatori.
            p["buchholz"], p["buchholz_cut1"] = 0.0, None
        else:
            p["buchholz"] = compute_buchholz(p_id, torneo)
            p["buchholz_cut1"] = compute_buchholz_cut1(p_id, torneo)
        p["aro"] = compute_aro(p_id, torneo)
        p["performance_rating"] = calculate_performance_rating(
            p, players_dict_for_calculations
        )
        p["elo_change"] = calculate_elo_change(
            p, players_dict_for_calculations, cadenza_del_torneo
        )  # Usa K da p['k_factor']

    # --- Fase 3: Ordinamento Finale e Assegnazione Rank ---

    # I criteri di spareggio configurati dall'arbitro, gli stessi che usa la
    # classifica mostrata durante il torneo. Prima qui c'era una sequenza fissa
    # scritta nel codice, Buchholz Cut-1, Buchholz, performance ed Elo, che
    # ignorava la configurazione: il piazzamento assegnato non corrispondeva
    # all'ordine con cui la classifica veniva poi stampata, e nel report finale
    # le posizioni comparivano fuori sequenza. Rilievo D1.
    # Dalla 10.23.0 la chiave e' proprio quella della classifica, una sola,
    # che sa ordinare anche i gironi all'italiana (issue 92).
    from reports import chiave_della_classifica, criteri_di_spareggio

    # In un torneo a squadre le posizioni sono delle squadre, coi loro criteri,
    # e i giocatori non ne hanno.
    a_squadre = e_a_squadre(torneo)
    tiebreak_order_final = None if a_squadre else criteri_di_spareggio(torneo)
    if torneo.get("tiebreaks") and not a_squadre:
        # Nel file concluso restano proprio questi: di due tagli accesi
        # insieme quello usato, che da' il nome alla colonna salvata.
        torneo["tiebreaks"] = tiebreak_order_final

    # Resta None se l'ordinamento si ferma prima del salvataggio.
    torneo_salvato = None
    try:
        if a_squadre:
            assegna_le_posizioni_finali(torneo)
        else:
            sort_key_final = chiave_della_classifica(torneo, tiebreak_order_final)
            players_sorted = sorted(torneo.get("players", []), key=sort_key_final)
            # Due giocatori pari nei punti e in tutti i criteri di spareggio
            # hanno la stessa posizione finale, come nella classifica in corso:
            # Tornello non sorteggia (C.07, articolo 4.2; decisione di
            # Gabriele, 10.13.35). Fino alla 10.13.34 la chiave dell'ultimo
            # confronto non si aggiornava mai, e per di piu' escludeva i punti:
            # nessuna posizione era mai condivisa. La medaglia segue la
            # posizione, e due primi a pari merito hanno tutti e due l'oro.
            from reports import posizioni_con_i_pari_merito

            posizioni_finali = posizioni_con_i_pari_merito(
                players_sorted, sort_key_final, lambda g: g.get("withdrawn", False)
            )
            # I valori delle colonne di spareggio, come li mostra la classifica,
            # restano salvati nel giocatore: la classifica di un torneo concluso
            # li rilegge da qui invece di ricalcolarli con le regole di oggi
            # (decisione di Gabriele, 10.13.19). Fino alla 10.13.18 restavano
            # soltanto Buchholz, Buchholz Cut-1 e ARO.
            from reports import si_ordina_per_gruppi, spareggi_per_gruppi, valori_degli_spareggi

            dei_gruppi = spareggi_per_gruppi(torneo, tiebreak_order_final) if si_ordina_per_gruppi(torneo, tiebreak_order_final) else None
            if dei_gruppi is None:
                dei_gruppi = {p["id"]: valori_degli_spareggi(p, torneo, tiebreak_order_final) for p in players_sorted}
            # Si scrive soltanto quando i conti sono riusciti tutti.
            for p_item, posizione in zip(players_sorted, posizioni_finali, strict=True):
                p_item["final_rank"] = "RIT" if posizione is None else posizione
                if p_item.get("withdrawn", False):
                    p_item.pop("final_tiebreaks", None)
                else:
                    p_item["final_tiebreaks"] = dei_gruppi[p_item["id"]]
            torneo["players"] = players_sorted
        # Segna il torneo come concluso e salva lo stato su file prima di archiviarlo
        torneo["concluded"] = True
        torneo_salvato = save_tournament(torneo, filepath=percorso_del_torneo)
    except Exception as e_sort:
        # Il database riceverebbe un piazzamento che non c'e': ci si ferma
        # prima di toccare qualcosa. Fino alla 12.0.6 un torneo individuale
        # andava avanti senza dirlo (issue 111).
        scrivi_nel_log("Classifica finale non calcolata")
        torneo["concluded"] = False
        if a_squadre:
            messaggio = _(
                "La classifica finale delle squadre non si è potuta calcolare: {error}. La finalizzazione si ferma qui, e il torneo, il database dei giocatori e l'archivio restano come erano."
            )
        else:
            messaggio = _(
                "La classifica finale non si è potuta calcolare: {error}. La finalizzazione si ferma qui, e il torneo, il database dei giocatori e l'archivio restano come erano."
            )
        avvisa(messaggio.format(error=e_sort))
        return False

    # Senza il file salvato ci si ferma prima di toccare il database e
    # l'archivio. Fino alla 10.8.8 si andava avanti: in archivio finiva il
    # file di prima, ancora da concludere, "verificato" contro se stesso, e
    # il json attivo veniva tolto. Il torneo in memoria torna da concludere,
    # cosi' la finestra permette di riprovare.
    if torneo_salvato is False:
        torneo["concluded"] = False
        avvisa(
            _(
                "Il file del torneo non si è potuto salvare in {path}: la finalizzazione si ferma qui, e il database dei giocatori e l'archivio restano come erano. Il motivo più comune è un file tenuto bloccato da un altro programma, per esempio Dropbox o l'antivirus: riprova la finalizzazione più tardi."
            ).format(path=percorso_del_torneo)
        )
        return False

    # --- Fase 4: Salva Classifica Finale TXT (nella directory corrente, prima dell'archiviazione) ---
    save_standings_text(torneo, final=True)

    # --- Fase 5: Aggiornamento Database Giocatori ---
    db_updated_count = 0
    # Il torneo si riconosce nello storico dall'identificativo e dalla data di
    # inizio. L'identificativo da solo non basta: la finestra lo ricava dal
    # nome, e due edizioni con lo stesso nome avrebbero lo stesso. Un
    # identificativo vuoto, come nei file che non lo hanno mai avuto, lascia
    # il posto al nome, e _voce_di_questo_torneo riconosce anche le voci
    # scritte senza identificativo.
    id_nello_storico, inizio_nello_storico = _identita_del_torneo(torneo)
    gia_registrati = []
    # Le schede come erano prima di questa finalizzazione, per rimetterle in
    # memoria se il database non si salva: chi chiama puo' tenerlo
    # aperto, e alla finalizzazione successiva le voci di storico rimaste in
    # memoria farebbero passare i giocatori per gia' aggiornati.
    schede_di_prima = {}
    # La cadenza del torneo, letta come la legge l'Elo di partenza, e il
    # campo dell'Elo che riceve la variazione (decisione di Gabriele come
    # arbitro, 10.13.4).
    categoria = torneo.get("tournament_category", "standard")
    campo_elo = campo_elo_della_cadenza(categoria)
    campo_partite = campo_partite_della_cadenza(categoria)
    # I giocatori che il database non aveva, creati da questa finalizzazione,
    # e i loro nomi per gli avvisi.
    creati = []
    nomi_creati = []
    # Gli iscritti trovati nel database con lo stesso identificativo FIDE ma
    # con un altro identificativo, per gli avvisi.
    trovati_per_fide = []
    for p_final_data in torneo.get("players", []):
        player_id = p_final_data.get("id")
        if not player_id:
            continue
        nome_completo = " ".join(
            parte
            for parte in (
                p_final_data.get("first_name", ""),
                p_final_data.get("last_name", ""),
            )
            if parte
        )

        # La scheda del giocatore: quella con il suo identificativo, oppure
        # quella con il suo identificativo FIDE, che la finalizzazione usa
        # invece di crearne un doppione. Succede agli iscritti FIDE_<id> che
        # la finestra metteva nel torneo senza scheda fino alla 10.13.14, se
        # nel frattempo sono entrati nel database con Ctrl+K o con
        # l'iscrizione FIDE a un altro torneo. La voce dello storico si
        # ricorda allora l'identificativo del torneo, id_nel_torneo, per la
        # riapertura (10.13.16).
        scheda_trovata = scheda_nel_database(p_final_data, players_db)
        # Chi il database non ha nasce qui, con i dati che il torneo ha gia'
        # di lui, e riceve Elo, partite, storico e medaglia come gli altri
        # (decisione di Gabriele, 10.13.16). Fino alla 10.13.15 veniva
        # saltato in silenzio, com'e' successo a due iscritti di Autunneo2
        # venuti dalla ricerca FIDE. La sua voce dello storico lo ricorda,
        # con created_by_finalization, e la riapertura del torneo dalle
        # copie di sicurezza lo toglie di nuovo dal database.
        creato = scheda_trovata is None
        if creato:
            db_id = player_id
            players_db[db_id] = scheda_dal_torneo(p_final_data)
            creati.append(db_id)
            nomi_creati.append(nome_completo or player_id)
        elif player_id in players_db:
            db_id = player_id
        else:
            db_id = next(
                chiave
                for chiave, scheda in players_db.items()
                if scheda is scheda_trovata
            )

        if db_id in players_db:
            db_player_record = players_db[db_id]
            scheda_di_prima = copy.deepcopy(db_player_record)
            if "tournaments_played" not in db_player_record:
                db_player_record["tournaments_played"] = []
            # Se il torneo e' gia' nello storico, questa finalizzazione ha
            # gia' scritto tutto del giocatore, e lui resta com'e'. Fino alla
            # 10.8.7 la guardia valeva solo per storico e medaglie: una
            # seconda finalizzazione, per esempio di un torneo rimesso in uso
            # da una copia di sicurezza, sommava di nuovo Elo e partite.
            if any(
                _voce_di_questo_torneo(
                    t, id_nello_storico, tournament_name_original, inizio_nello_storico
                )
                for t in db_player_record["tournaments_played"]
            ):
                gia_registrati.append(nome_completo or player_id)
                continue
            # Chi e' appena nato non ha una scheda di prima: se il database
            # non si salva, esce dalla memoria (vedi sotto).
            if not creato:
                schede_di_prima[db_id] = scheda_di_prima
            if db_id != player_id:
                trovati_per_fide.append((nome_completo or player_id, player_id, db_id))
            elo_change_from_tournament = p_final_data.get("elo_change")
            games_played_in_tournament = p_final_data.get("games_this_tournament", 0)

            # La variazione va sull'Elo della cadenza del torneo, quello da
            # cui viene l'Elo di partenza: current_elo negli standard,
            # elo_rapid nei rapid, elo_blitz nei blitz. Fino alla 10.13.3
            # andava sempre su current_elo; la base, per chi non ha l'Elo
            # della cadenza, e' in elo_a_cui_sommare_la_variazione.
            # La voce dello storico si ricorda il campo, il valore di prima,
            # se il campo c'era, e quello scritto: lo storno della riapertura
            # (copie_di_sicurezza) toglie la variazione dallo stesso campo e
            # rimette il valore di prima anche senza la copia pre_finalize_db.
            # Una voce senza elo_field e' di una finalizzazione fino alla
            # 10.13.3, che la variazione la metteva su current_elo, oppure di
            # un giocatore senza variazione: un ritirato, fino alla 10.19.0,
            # o chi resta senza l'Elo della cadenza, qui sotto.
            elo_nello_storico = {}
            # Nei rapid e nei blitz l'Elo della cadenza nasce solo con almeno
            # una partita valida per l'Elo, scelta come la sceglie il calcolo
            # della variazione: non un bye, non un forfait (decisione di
            # Gabriele come arbitro, 10.13.7). Chi non lo ha, perche' manca o
            # vale zero, e nel torneo non ha nessuna partita cosi', ha la
            # variazione zero e non lo riceve: il campo resta com'era, e la
            # sua voce dello storico non registra variazione. Nella 10.13.4
            # l'Elo della cadenza gli nasceva uguale all'Elo di partenza.
            resta_senza_elo_della_cadenza = (
                campo_elo != "current_elo"
                and not db_player_record.get(campo_elo)
                and not partite_valide_per_elo(p_final_data, torneo["players_dict"], category=categoria)
            )
            if elo_change_from_tournament is not None and not resta_senza_elo_della_cadenza:
                elo_nello_storico["elo_field"] = campo_elo
                if campo_elo in db_player_record:
                    elo_nello_storico["elo_before"] = db_player_record[campo_elo]
                db_player_record[campo_elo] = (
                    elo_a_cui_sommare_la_variazione(db_player_record, categoria)
                    + elo_change_from_tournament
                )
                elo_nello_storico["elo_after"] = db_player_record[campo_elo]

            db_player_record["games_played"] = (
                db_player_record.get("games_played", 0) + games_played_in_tournament
            )
            # Nei rapid e nei blitz le partite si sommano anche al campo
            # delle partite della cadenza, da cui il fattore K di quella
            # cadenza conta le trenta partite (10.13.54, issue 65). La voce
            # dello storico si ricorda il campo, games_field, e il valore di
            # prima, games_before, se il campo c'era: la riapertura del
            # torneo le toglie anche da li', e un campo che non c'era
            # sparisce di nuovo. Una voce senza games_field e' di uno
            # standard, o di una finalizzazione fino alla 10.13.53.
            partite_nello_storico = {}
            if campo_partite:
                if campo_partite in db_player_record:
                    partite_nello_storico["games_before"] = db_player_record[campo_partite]
                db_player_record[campo_partite] = (
                    partite_della_cadenza(db_player_record, categoria)
                    + games_played_in_tournament
                )
                partite_nello_storico["games_field"] = campo_partite

            tournament_history_entry = {
                "tournament_name": tournament_name_original,
                "tournament_id": id_nello_storico,
                **(
                    piazzamento_nello_storico(torneo, p_final_data)
                    if a_squadre
                    else {"rank": p_final_data.get("final_rank", "N/A"), "total_players": num_players}
                ),
                "date_started": inizio_nello_storico,
                "date_completed": torneo.get(
                    "end_date", datetime.now().strftime(DATE_FORMAT_ISO)
                ),
                **elo_nello_storico,
                **partite_nello_storico,
            }
            if creato:
                tournament_history_entry["created_by_finalization"] = True
            if db_id != player_id:
                tournament_history_entry["id_nel_torneo"] = player_id
            db_player_record["tournaments_played"].append(tournament_history_entry)
            dai_la_medaglia_di_squadra(db_player_record, tournament_history_entry)

            player_final_rank = p_final_data.get("final_rank")
            if isinstance(player_final_rank, int) and player_final_rank in [
                1,
                2,
                3,
                4,
            ]:
                if "medals" not in db_player_record:
                    db_player_record["medals"] = {
                        "gold": 0,
                        "silver": 0,
                        "bronze": 0,
                        "wood": 0,
                    }
                # Assicura tutte le chiavi medaglia per sicurezza
                for medal_key_init in ["gold", "silver", "bronze", "wood"]:
                    db_player_record["medals"].setdefault(medal_key_init, 0)

                medal_map = {1: "gold", 2: "silver", 3: "bronze", 4: "wood"}
                medal_type_to_add = medal_map.get(player_final_rank)
                if medal_type_to_add:
                    db_player_record["medals"][medal_type_to_add] += 1
            db_updated_count += 1

    if gia_registrati:
        avvisa(
            _(
                "Giocatori che avevano già questo torneo nello storico: {count}. Elo, partite giocate, storico e medaglie restano come erano per: {names}."
            ).format(count=len(gia_registrati), names=", ".join(gia_registrati))
        )
    if db_updated_count > 0:
        # Salva sia JSON che TXT del DB giocatori. Se il JSON non si scrive ci
        # si ferma: fino alla 10.8.8 la finalizzazione andava avanti, toglieva
        # il json attivo e diceva i giocatori aggiornati, mentre il database
        # sul disco era quello di prima. Adesso tutto torna com'era prima
        # della finalizzazione, schede in memoria e torneo da concludere, e
        # si puo' riprovare.
        if not save_players_db(players_db):
            players_db.update(schede_di_prima)
            for player_id in creati:
                players_db.pop(player_id, None)
            torneo["concluded"] = False
            avvisa(
                _(
                    "Il database dei giocatori non si è potuto salvare: Elo, partite giocate, storico e medaglie restano come erano, il torneo torna da concludere e non viene archiviato. Il motivo più comune è un file tenuto bloccato da un altro programma, per esempio Dropbox o l'antivirus: riprova la finalizzazione più tardi."
                )
            )
            if not save_tournament(torneo, filepath=percorso_del_torneo):
                avvisa(
                    _(
                        "Anche il file del torneo, in {path}, non si è potuto riportare allo stato di prima: sul disco risulta concluso, anche se il database non ha ricevuto niente."
                    ).format(path=percorso_del_torneo)
                )
            return False
        # Chi e' nato nel database lo dicono gli avvisi, dopo il salvataggio
        # riuscito (10.13.16).
        if len(creati) == 1:
            avvisa(
                _(
                    "Un giocatore non era nel database dei giocatori: {names}. La finalizzazione lo ha creato con i dati che aveva nel torneo, e gli ha dato Elo, partite giocate, storico e medaglia come agli altri."
                ).format(names=nomi_creati[0])
            )
        elif creati:
            avvisa(
                _(
                    "{count} giocatori non erano nel database dei giocatori: {names}. La finalizzazione li ha creati con i dati che avevano nel torneo, e ha dato loro Elo, partite giocate, storico e medaglie come agli altri."
                ).format(count=len(creati), names=", ".join(nomi_creati))
            )
        # Chi e' andato su una scheda trovata per identificativo FIDE lo
        # dicono gli avvisi, uno per giocatore (10.13.16).
        for nome, id_nel_torneo, id_nel_database in trovati_per_fide:
            avvisa(
                _(
                    "{name} è nel torneo con l'identificativo {tournament_id}, che il database dei giocatori non ha, e nel database con l'identificativo {db_id}, con lo stesso identificativo FIDE: Elo, partite giocate, storico e medaglia sono andati alla scheda {db_id}, senza crearne un doppione."
                ).format(name=nome, tournament_id=id_nel_torneo, db_id=id_nel_database)
            )
    # --- Fase 6: Archiviazione File Torneo ---
    # L'archivio e' ordinato per anno e per mese di conclusione del torneo, e
    # le due sottocartelle nascono solo quando c'e' un torneo da metterci.
    end_date_str = torneo.get("end_date")
    data_archivio = datetime.now()
    if end_date_str:
        try:
            data_archivio = datetime.strptime(end_date_str, DATE_FORMAT_ISO)
        except ValueError:
            guasto(
                _(
                    " Warning: Formato data di fine ('{date_str}') non valido. Uso data corrente per la cartella archivio."
                ).format(date_str=end_date_str)
            )
    from utils import cartella_per_data

    cartella_del_mese = cartella_per_data(ARCHIVED_TOURNAMENTS_DIR, data_archivio)
    if not cartella_del_mese:
        cartella_del_mese = ARCHIVED_TOURNAMENTS_DIR

    custom_path = torneo.get("custom_save_path")
    if custom_path:
        from utils import resolve_and_verify_save_path

        custom_path, _avviso = resolve_and_verify_save_path(custom_path)

    # I file restano al loro posto soltanto quando la cartella di lavoro e' una
    # cartella esterna scelta dall'arbitro. Da quando la procedura guidata
    # propone la cartella dell'applicazione, custom_save_path e' sempre
    # valorizzato: senza questo confronto i report del torneo concluso
    # restavano accanto al programma invece di finire in archivio.
    conserva_originali = cartella_di_lavoro_esterna(custom_path)

    # 1. Trova il file JSON principale del torneo (locale)
    local_json_filename = user_data_path(f"Tornello - {sanitized_tournament_name}.json")
    if current_tournament_filename and os.path.exists(current_tournament_filename):
        local_json_path = current_tournament_filename
    elif os.path.exists(local_json_filename):
        local_json_path = local_json_filename
    else:
        local_json_path = None
        guasto(
            _(
                " Warning: File JSON principale del torneo ('{current_filename}') non trovato per l'archiviazione."
            ).format(current_filename=current_tournament_filename)
        )
    nome_json_del_torneo = f"Tornello - {sanitized_tournament_name}.json"
    json_filename_only = (
        os.path.basename(local_json_path) if local_json_path else nome_json_del_torneo
    )

    # La cartella del torneo in archivio. Un'altra edizione con lo stesso nome
    # conclusa nello stesso mese ha gia' la sua: questa ne prende una con la
    # data di inizio nel nome, invece di sostituirle il json.
    full_archive_path = _cartella_d_archivio(
        cartella_del_mese,
        sanitized_tournament_name,
        (id_nello_storico, inizio_nello_storico),
    )
    try:
        os.makedirs(full_archive_path, exist_ok=True)
    except OSError as e:
        avvisa(
            _(
                "ERRORE: Creazione cartella di archivio '{path}' fallita: {error}"
            ).format(path=full_archive_path, error=e)
        )
        avvisa(
            _(
                "I file del torneo non saranno archiviati ma il resto della finalizzazione è completo."
            )
        )
        return False  # L'archiviazione è una parte importante della finalizzazione
    if os.path.basename(full_archive_path) != sanitized_tournament_name:
        avvisa(
            _(
                "Nell'archivio di questo mese c'è già un altro torneo con il nome {name}: questo va nella cartella {path}."
            ).format(name=tournament_name_original, path=full_archive_path)
        )

    destination_json = os.path.join(full_archive_path, json_filename_only)
    json_gia_in_archivio = os.path.exists(destination_json)
    # Il file aperto puo' essere gia' quello dell'archivio, o quello della
    # cartella di lavoro esterna: allora non va tolto, perche' e' lui la copia
    # da tenere, e da quando la conclusione si salva nel file aperto contiene
    # davvero il torneo concluso.
    gia_al_suo_posto = bool(local_json_path) and _stesso_file(
        local_json_path, destination_json
    )
    custom_json_dest = (
        os.path.join(custom_path, json_filename_only) if conserva_originali else None
    )
    copia_di_lavoro = bool(local_json_path and custom_json_dest) and _stesso_file(
        local_json_path, custom_json_dest
    )

    # 2. Trova gli altri file di testo (.txt) associati al torneo (nella cartella custom o in locale)
    report_files = []
    if custom_path:
        file_pattern_prefix = os.path.join(
            custom_path, f"Tornello - {sanitized_tournament_name}"
        )
    else:
        file_pattern_prefix = user_data_path(f"Tornello - {sanitized_tournament_name}")

    # Dalla 10.19.46 la cartella e il nome passano da glob.escape, come in
    # omonimi.py: le parentesi quadre di una cartella come Tornello [prova],
    # quella del programma o la cartella di lavoro scelta, sono lettere, e
    # non un insieme di caratteri. Fino alla 10.19.45, e gia' nella 10.0.0,
    # in una cartella cosi' il glob non trovava i report, che restavano
    # dov'erano, e in archivio andavano soltanto il json del torneo e, dalla
    # 10.19.7, la raccolta delle partite, che non passa dal glob (decisione
    # di Gabriele dell'8 novembre 2026). Il nome del torneo, ripulito da
    # sanitize_filename, le parentesi non le ha mai.
    for file_in_dir in glob.glob(f"{glob.escape(file_pattern_prefix)}*.*"):
        # Il glob prende tutto cio' che comincia con il nome del torneo,
        # quindi anche i file di Autunneo2 finalizzando Autunneo: si tengono
        # solo quelli che portano il nome per intero. Il json del torneo non
        # e' un report: quello della cartella esterna lo tratta il ramo del
        # json, e preso anche qui passava due volte dalla copia di sicurezza,
        # con un avviso su un file che in archivio non c'era.
        nome_del_file = os.path.basename(file_in_dir)
        if (
            os.path.isfile(file_in_dir)
            and nome_del_file != nome_json_del_torneo
            and file_del_torneo(nome_del_file, sanitized_tournament_name)
        ):
            # Escludiamo il file JSON del torneo attivo da questa lista per gestirlo separatamente
            if not local_json_path or os.path.abspath(file_in_dir) != os.path.abspath(
                local_json_path
            ):
                report_files.append(file_in_dir)

    # La raccolta delle partite in PGN, che la finestra scrive a ogni
    # salvataggio, dalla 10.19.7 va in archivio con i report, per la stessa
    # strada: spostata, o copiata dalla cartella di lavoro esterna, e nella
    # finalizzazione ripetuta messa nella cartella backup (decisione di
    # Gabriele del 4 novembre 2026, issue 66). Fino alla 10.19.5 restava nella
    # cartella di salvataggio, dove il primo salvataggio di una nuova edizione
    # con lo stesso nome la cancellava o la sostituiva. Il nome non comincia
    # con Tornello -, e il glob dei report non la prende. Quella che e' gia'
    # nella cartella d'archivio, come per un torneo aperto dall'archivio
    # senza una cartella di lavoro, resta dov'e'.
    # Dalla 10.19.13 la finalizzazione la scrive prima, come ogni salvataggio
    # della finestra, con la stessa guardia, raccolta_altrui_in_salvo, e lo
    # stesso aggiornamento, aggiorna_la_raccolta_pgn, di omonimi.py, e porta
    # in archivio soltanto quella con le partite del torneo: l'archivio ha
    # la raccolta com'e' alla fine. Fino alla 10.19.10 prendeva qualunque raccolta trovasse al
    # suo percorso: una nuova edizione portava nel suo archivio
    # quella lasciata nella cartella del programma da un'edizione archiviata
    # prima della 10.19.7, che invece va nella cartella d'archivio di
    # quell'edizione (decisione di Gabriele del 4 novembre 2026, issue 66).
    if _raccolta_del_torneo_scritta(torneo, percorso_del_torneo, avvisa, raccolte_rimaste):
        raccolta = file_della_raccolta_pgn(torneo, percorso_del_torneo)
        if not _stesso_file(
            raccolta, os.path.join(full_archive_path, os.path.basename(raccolta))
        ):
            report_files.append(raccolta)

    # Una finalizzazione ripetuta di un torneo gia' archiviato: l'archivio ha
    # il json della stessa edizione, e almeno un giocatore aveva gia' la voce
    # nello storico, quindi non ha ricevuto niente. Il json in archivio
    # contiene i valori che il database ha ricevuto la prima volta, e resta
    # com'e': quello nuovo li ricalcola sul database gia' aggiornato, per
    # esempio con un K diverso, e se sostituisse l'archivio lo storno dei
    # valori applicati non avrebbe piu' da dove prenderli. I file nuovi vanno
    # nella cartella backup, cosi' non restano nella radice.
    # Dalla 10.13.61 vale anche quando il json nuovo e' identico a quello
    # dell'archivio (decisione di Gabriele, issue 68): fino alla 10.13.60 la
    # strada partiva solo con il json diverso, e con quello identico i report
    # appena scritti sostituivano quelli dell'archivio, per esempio una
    # Classifica.txt scritta da una versione precedente, con la copia
    # pre_archiviazione: dalla 10.13.19 la classifica pubblicata non deve
    # cambiare a posteriori, e l'archivio cambiava senza che il torneo fosse
    # cambiato.
    if (
        gia_registrati
        and local_json_path
        and json_gia_in_archivio
        and not gia_al_suo_posto
    ):
        avvisa(
            _(
                "Il torneo {name} era già finalizzato e archiviato in {path}, con i valori che il database dei giocatori ha ricevuto allora: l'archivio resta com'era, e questa finalizzazione non lo sostituisce. Se il torneo aveva risultati diversi, il database e l'archivio non li hanno ricevuti. I file che ha prodotto nella cartella del programma sono stati messi nella cartella backup, con rifinalizzazione nel nome; quelli della cartella di lavoro esterna, se ne hai scelta una, restano dove sono."
            ).format(name=tournament_name_original, path=full_archive_path)
        )
        da_mettere_da_parte = [] if copia_di_lavoro else [local_json_path]
        if not conserva_originali:
            da_mettere_da_parte += report_files
        for percorso in da_mettere_da_parte:
            _metti_da_parte(percorso, avvisa)
        if db_updated_count == 1:
            avvisa(
                _(
                    "Il database ha però ricevuto questa finalizzazione per un giocatore, che non aveva il torneo nello storico: per lui l'archivio non coincide con il database."
                )
            )
        elif db_updated_count > 1:
            avvisa(
                _(
                    "Il database ha però ricevuto questa finalizzazione per {count} giocatori, che non avevano il torneo nello storico: per loro l'archivio non coincide con il database."
                ).format(count=db_updated_count)
            )
        play_sound("conclusione_torneo", torneo)
        return True

    moved_files_count = 0
    # Processa e copia/sposta i report di testo. Passano dalla stessa copia
    # riletta del json: fino alla 10.8.8 un report gia' presente in archivio
    # non veniva sostituito, e senza cartella esterna quello nuovo restava
    # per sempre nella radice, mentre l'archivio mescolava il json nuovo con
    # i report vecchi.
    for filepath in report_files:
        try:
            filename_only = os.path.basename(filepath)
            destination_path = os.path.join(full_archive_path, filename_only)
            if _copia_verificata(filepath, destination_path, avvisa):
                moved_files_count += 1
                if not conserva_originali:
                    # Sposta: l'originale se ne va solo dopo la copia riletta.
                    os.remove(filepath)
        except Exception as e_move:
            guasto(
                f"  Errore durante lo spostamento di '{os.path.basename(filepath)}': {e_move}"
            )

    # Processa e archivia il file JSON locale
    archiviato = True
    if local_json_path:
        try:
            archiviato = gia_al_suo_posto or _copia_verificata(
                local_json_path, destination_json, avvisa
            )
            if archiviato and not gia_al_suo_posto:
                moved_files_count += 1

            # Se l'utente ha una cartella personalizzata, salva una copia del JSON concluso anche lì
            if conserva_originali and not copia_di_lavoro:
                _copia_verificata(local_json_path, custom_json_dest, avvisa)

            # Il file JSON attivo si toglie solo quando la copia in archivio
            # e' stata riletta ed e' uguale: fino alla 10.8.8 si cancellava
            # comunque, anche quando in archivio non era stato copiato niente.
            # La copia nella cartella esterna non conta: se non riesce, lo
            # dicono i suoi avvisi.
            if archiviato and not (gia_al_suo_posto or copia_di_lavoro):
                os.remove(local_json_path)
            elif not archiviato:
                avvisa(
                    _(
                        "Il file del torneo resta in {path}: la sua copia in archivio non è verificata, e senza quella il file non si toglie. Il torneo è concluso e il database dei giocatori lo contiene già, ma l'archiviazione non è completa: risolto il problema, per completarla sposta a mano quel file nella cartella {folder}."
                    ).format(path=local_json_path, folder=full_archive_path)
                )
        except Exception as e_json:
            archiviato = False
            avvisa(
                _("Errore durante l'archiviazione del file JSON '{name}': {error}").format(
                    name=os.path.basename(local_json_path), error=e_json
                )
            )

    # Senza una finalizzazione gia' archiviata con cui confrontarsi, i valori
    # di chi aveva gia' il torneo nello storico sono ricalcolati sul database
    # che li contiene gia', e possono non essere quelli che ha ricevuto.
    if gia_registrati and not json_gia_in_archivio:
        avvisa(
            _(
                "Per i giocatori che avevano già questo torneo nello storico, le variazioni Elo scritte nel file archiviato sono ricalcolate adesso, e possono non coincidere con quelle che il database ha ricevuto la prima volta."
            )
        )

    # Un torneo il cui json non ha raggiunto l'archivio non e' archiviato, e
    # la finestra non deve dirlo: fino alla 10.8.8 si rispondeva vero lo
    # stesso.
    if not archiviato:
        return False
    play_sound("conclusione_torneo", torneo)
    return True
