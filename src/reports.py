import os
import re
import traceback
from datetime import datetime

from config import DATE_FORMAT_ISO
from criteri_a_squadre import catena_valida
from gironi import (
    andata_o_ritorno,
    e_un_girone,
    fuori_classifica,
    nome_della_tipologia,
    numero_del_turno,
    punti_in_classifica,
    tipologia,
)
from spareggi_svizzero import classifica_dello_svizzero, dipende_dai_pari
from squadre import e_a_squadre, numero_della_scacchiera
from stats import (
    compute_aro,
    compute_buchholz,
    compute_buchholz_cut1,
    compute_cumulative,
    compute_direct_encounter,
    compute_number_of_blacks,
    compute_number_of_wins,
    compute_played_rounds_rep,
    compute_sonneborn_berger,
    compute_tiebreak_value,
    elo_dello_spareggio,
    tempo_da_mostrare,
)
from tiebreak_criteria import (
    CRESCENTI,
    con_un_taglio_solo,
    get_column_header,
    get_criterion_display_name,
    get_default_tiebreaks,
    intestazioni_delle_colonne,
    migrate_old_tiebreaks,
    normalize_tiebreak_entry,
    vale_per,
)
from utils import (
    _ensure_players_dict,
    elo_da_scrivere,
    elo_intero_da_scrivere,
    format_date_locale,
    format_points,
    o_nd,
    sanitize_filename,
)
from version import VERSIONE


def calcola_tempo_rimanente(end_date_str):
    from datetime import datetime, time

    try:
        end_dt = datetime.strptime(end_date_str, DATE_FORMAT_ISO)
        end_dt = datetime.combine(end_dt.date(), time(23, 59, 59))
        now = datetime.now()
        diff = end_dt - now
        return diff
    except Exception:
        return None


def _periodo_del_turno(torneo, round_num):
    """L'inizio e la fine di un turno come si leggono, e la riga con il tempo
    che manca, vuota se il turno e' finito o non ha date."""
    round_dates_info = torneo.get("round_dates", [])
    current_round_period_info = next(
        (rd for rd in round_dates_info if rd.get("round") == round_num), None
    )
    periodo = current_round_period_info or {}
    start_date_turn_display = format_date_locale(periodo.get("start_date"))
    end_date_turn_display = format_date_locale(periodo.get("end_date"))
    time_left_str = ""
    if current_round_period_info and current_round_period_info.get("end_date"):
        end_date_str = current_round_period_info.get("end_date")
        diff = calcola_tempo_rimanente(end_date_str)
        if diff and diff.total_seconds() > 0:
            days = diff.days
            hours = diff.seconds // 3600
            time_left_str = _(
                " Mancano {days} giorni e {hours} ore al termine del periodo utile per questo turno."
            ).format(days=days, hours=hours)
    return start_date_turn_display, end_date_turn_display, time_left_str


def testata_del_turno(torneo, round_num, round_data):
    """Le prime righe del report di un turno, uguali per ogni torneo."""
    start_date_turn_display, end_date_turn_display, time_left_str = _periodo_del_turno(torneo, round_num)
    out = []
    out.append(_("Nome Torneo: {} - ").format(torneo.get("name", "Torneo_Senza_Nome")))
    out.append(_("Turno: {}\n").format(numero_del_turno(torneo, round_num)))
    # Dalla 10.12.0 il turno composto a mano dall'arbitro lo dice (issue 38).
    if round_data and round_data.get("manual_pairing"):
        out.append(_(" Abbinamenti composti a mano dall'arbitro\n"))
    out.append(
        _(" Periodo Turno: {} - {}\n").format(
            start_date_turn_display, end_date_turn_display
        )
    )
    if time_left_str:
        out.append(time_left_str + "\n")
    else:
        out.append("\n")
    return "".join(out)


def get_current_round_report_text(torneo, round_num=None):
    """
    Restituisce lo stato del turno specificato (o corrente) come stringa.
    Mostra intestazione, partite da giocare (pianificate e non), e partite giocate.
    I giocatori ritirati sono raggruppati in fondo a ciascuna sezione.
    """
    import io
    from datetime import datetime

    from utils import format_date_locale

    if round_num is None:
        round_num = torneo.get("current_round")

    if round_num is None:
        return _("Numero turno non definito.")

    tournament_name_for_file = torneo.get("name", "Torneo_Senza_Nome")

    round_data = None
    for rnd in torneo.get("rounds", []):
        if rnd.get("round") == round_num:
            round_data = rnd
            break

    if "players_dict" not in torneo or len(torneo["players_dict"]) != len(
        torneo.get("players", [])
    ):
        torneo["players_dict"] = {p["id"]: p for p in torneo.get("players", [])}
    players_dict = torneo["players_dict"]

    start_date_turn_display, end_date_turn_display, time_left_str = _periodo_del_turno(torneo, round_num)
    played_matches_active = []
    played_matches_withdrawn = []
    scheduled_pending_active = []
    scheduled_pending_withdrawn = []
    unscheduled_pending_active = []
    unscheduled_pending_withdrawn = []
    bye_player_display_line = None
    all_matches_in_round = []
    if round_data and "matches" in round_data:
        all_matches_in_round = sorted(
            round_data.get("matches", []), key=lambda m: m.get("id", 0)
        )

    if not all_matches_in_round and round_data is None:
        out = io.StringIO()
        out.write(_("Nome Torneo: {name} - ").format(name=tournament_name_for_file))
        out.write(_("Turno: {round_num}\n").format(round_num=numero_del_turno(torneo, round_num)))
        out.write(
            _(" Periodo Turno: {start} - {end}\n").format(
                start=start_date_turn_display, end=end_date_turn_display
            )
        )
        if time_left_str:
            out.write(time_left_str + "\n")
        else:
            out.write("\n")
        out.write(_(" (Nessuna partita ancora definita o caricata per questo turno)\n"))
        return out.getvalue()

    if e_a_squadre(torneo) and round_data is not None:
        from report_squadre import testo_del_turno

        return testo_del_turno(torneo, round_num, round_data)

    for match in all_matches_in_round:
        wp_obj = players_dict.get(match.get("white_player_id"))
        bp_obj = players_dict.get(match.get("black_player_id"))

        # Gli Elo con elo_intero_da_scrivere, dalla correzione della issue
        # 83: interi come prima, troncati come faceva int(), e ? per un Elo
        # null, che un file del torneo scritto a mano puo' avere, come nei
        # file dei dettagli dalla 10.19.65. Fino alla 10.19.73 int() si
        # fermava con un TypeError, e il file del turno corrente non si
        # scriveva.
        if bp_obj is None and wp_obj is not None:
            bye_player_display_line = _(
                " {first_name} {last_name} ({elo}) ha il BYE"
            ).format(
                first_name=wp_obj.get("first_name", "?"),
                last_name=wp_obj.get("last_name", "?"),
                elo=elo_intero_da_scrivere(wp_obj.get("initial_elo")),
            )
            continue
        if bp_obj is None or wp_obj is None:
            continue

        wp_name = f"{wp_obj.get('first_name', _('Bianco?'))} {wp_obj.get('last_name', '')} ({elo_intero_da_scrivere(wp_obj.get('initial_elo'))})"
        if wp_obj.get("withdrawn"):
            wp_name += f" [{_('RIT')}]"
        bp_name = f"{bp_obj.get('first_name', _('Nero?'))} {bp_obj.get('last_name', '')} ({elo_intero_da_scrivere(bp_obj.get('initial_elo'))})"
        if bp_obj.get("withdrawn"):
            bp_name += f" [{_('RIT')}]"

        match_id_display = match.get("id", "?")
        is_withdrawn_match = wp_obj.get("withdrawn", False) or bp_obj.get(
            "withdrawn", False
        )

        if match.get("result") is not None:
            line = (
                f"  IDG:{match_id_display} {wp_name} - {bp_name}  {match.get('result')}"
            )
            (
                played_matches_withdrawn
                if is_withdrawn_match
                else played_matches_active
            ).append(line)
        else:
            if match.get("is_scheduled") and match.get("schedule_info"):
                schedule = match.get("schedule_info")
                try:
                    s_date = datetime.strptime(
                        schedule.get("date"), DATE_FORMAT_ISO
                    ).date()
                    s_time = datetime.strptime(schedule.get("time"), "%H:%M").time()
                    sortable_datetime = datetime.combine(s_date, s_time)
                    details_tuple = (
                        sortable_datetime,
                        match,
                        schedule,
                        wp_name,
                        bp_name,
                    )
                    (
                        scheduled_pending_withdrawn
                        if is_withdrawn_match
                        else scheduled_pending_active
                    ).append(details_tuple)
                except (ValueError, TypeError):
                    line = _(
                        " IDG:{match_id} {white_player} - {black_player} (Pianificazione Errata)"
                    ).format(
                        match_id=match_id_display,
                        white_player=wp_name,
                        black_player=bp_name,
                    )
                    (
                        unscheduled_pending_withdrawn
                        if is_withdrawn_match
                        else unscheduled_pending_active
                    ).append(line)
            else:
                line = f"   IDG:{match_id_display} {wp_name} - {bp_name}"
                (
                    unscheduled_pending_withdrawn
                    if is_withdrawn_match
                    else unscheduled_pending_active
                ).append(line)

    scheduled_pending_active.sort(key=lambda x: x[0])
    scheduled_pending_withdrawn.sort(key=lambda x: x[0])

    out = io.StringIO()
    out.write(testata_del_turno(torneo, round_num, round_data))

    current_printed_date_str = None
    if scheduled_pending_active:
        out.write(
            _(" Partite già pianificate, da giocare ({count}):\n").format(
                count=len(scheduled_pending_active)
            )
        )
        for dt_obj, match, schedule, wp_n, bp_n in scheduled_pending_active:
            match_date_iso = schedule.get("date")
            if match_date_iso != current_printed_date_str:
                out.write(f"  {format_date_locale(match_date_iso)}\n")
                current_printed_date_str = match_date_iso
            time_str = schedule.get("time", "HH:MM")
            out.write(
                _(
                    "   {time} IDG:{match_id}, {white} vs {black}, Canale: {channel}, Arbitro: {arbiter}\n"
                ).format(
                    time=time_str,
                    match_id=match.get("id", "?"),
                    white=wp_n,
                    black=bp_n,
                    channel=schedule.get("channel", _("N/D")),
                    arbiter=schedule.get("arbiter", _("N/D")),
                )
            )

    if unscheduled_pending_active:
        out.write(
            _("\n  Ancora non pianificate ({count}):\n").format(
                count=len(unscheduled_pending_active)
            )
        )
        for line in unscheduled_pending_active:
            out.write(f"   {line.strip()}\n")

    if scheduled_pending_withdrawn or unscheduled_pending_withdrawn:
        out.write(_("\n  -- Partite da giocare con giocatori ritirati --\n"))
        current_printed_date_withdrawn = None
        for dt_obj, match, schedule, wp_n, bp_n in scheduled_pending_withdrawn:
            match_date_iso = schedule.get("date")
            if match_date_iso != current_printed_date_withdrawn:
                out.write(f"   {format_date_locale(match_date_iso)}\n")
                current_printed_date_withdrawn = match_date_iso
            time_str = schedule.get("time", "HH:MM")
            out.write(
                _(
                    "    {time} IDG:{match_id}, {white} vs {black}, Canale: {channel}, Arbitro: {arbiter}\n"
                ).format(
                    time=time_str,
                    match_id=match.get("id", "?"),
                    white=wp_n,
                    black=bp_n,
                    channel=schedule.get("channel", _("N/D")),
                    arbiter=schedule.get("arbiter", _("N/D")),
                )
            )
        if unscheduled_pending_withdrawn:
            out.write(_("   Non pianificate (con ritirati):\n"))
            for line in unscheduled_pending_withdrawn:
                out.write(f"   {line.strip()}\n")

    out.write(
        _("\n  Partite già giocate o con risultato convalidato ({count}):\n").format(
            count=len(played_matches_active)
        )
    )
    if played_matches_active:
        for line in played_matches_active:
            out.write(f"{line}\n")
    else:
        out.write(_("  Ancora nessun risultato assegnato\n"))

    if played_matches_withdrawn:
        out.write(_("  -- Partite giocate con giocatori ritirati --\n"))
        for line in played_matches_withdrawn:
            out.write(f"{line}\n")

    if bye_player_display_line:
        out.write(f"\n{bye_player_display_line}\n")

    out.write(f"\n\nTornello ({VERSIONE})\n")
    return out.getvalue()


def cartella_dei_report(torneo):
    """La cartella dei report del torneo: quella scelta per il torneo, e
    senza una cartella scelta quella del programma. Una cartella scelta che
    non si raggiunge, per esempio su una chiavetta staccata, la sostituisce
    resolve_and_verify_save_path con quella del programma, e l'avviso esce
    nel prompt dei comandi."""
    from utils import resolve_and_verify_save_path

    cartella, avviso = resolve_and_verify_save_path(torneo.get("custom_save_path"))
    if avviso:
        print(avviso)
    return cartella


def _nella_cartella_dei_report(torneo, nome_file):
    """Il percorso completo di un report del torneo: nella cartella scelta
    per il torneo, e senza una cartella scelta accanto al programma. Fino
    alla 10.3.2 in quel caso restava il solo nome del file, e il report
    finiva nella cartella da cui Tornello era stato avviato, dove la
    finalizzazione non lo trovava piu' per archiviarlo."""
    return os.path.join(cartella_dei_report(torneo), nome_file)


def save_current_tournament_round_file(torneo):
    """
    Salva lo stato del turno corrente in un file TXT che viene sovrascritto.
    """
    current_round_num = torneo.get("current_round")
    if current_round_num is None:
        print(_("Salvataggio file turno corrente: Numero turno non definito."))
        return

    tournament_name_for_file = torneo.get("name", "Torneo_Senza_Nome")
    sanitized_name = sanitize_filename(tournament_name_for_file)
    filename = _("Tornello - {name} - Turno corrente.txt").format(name=sanitized_name)
    filename = _nella_cartella_dei_report(torneo, filename)

    try:
        text = get_current_round_report_text(torneo, current_round_num)
        with open(filename, "w", encoding="utf-8-sig") as f:
            f.write(text)
        print(
            _("File {filename} aggiornato con raggruppamento ritirati.").format(
                filename=filename
            )
        )
    except OSError as e:
        print(
            _("Errore durante la sovrascrittura del file stato turno corrente '{filename}': {error}").format(
                filename=filename, error=e
            )
        )
    except Exception as e_general:
        print(
            _(
                "Errore imprevisto in save_current_tournament_round_file: {error}"
            ).format(error=e_general)
        )
        traceback.print_exc()


def file_dei_dettagli_del_turno(torneo, numero, cartella=None):
    """Il percorso del file con i dettagli di un turno concluso, Tornello -
    nome - Turno N Dettagli.txt, nella cartella dei report del torneo. Lo
    scrive append_completed_round_to_history_file quando il turno si
    conclude, e dalla 10.13.60 la Time Machine lo manda nel cestino quando
    toglie il turno (issue 68): il nome si fa in un posto solo, perche' le
    due strade trovino lo stesso file. Con cartella il file sta li', in una
    cartella dei report gia' cercata con cartella_dei_report:
    allinea_i_dettagli_dei_turni la cerca una volta per tutti i turni, e
    dalla 10.19.51 ci cerca anche i file dei turni che il torneo non ha, con
    turni_con_i_dettagli_nella_cartella."""
    nome = _("Tornello - {name} - Turno {round_num} Dettagli.txt").format(
        name=sanitize_filename(torneo.get("name", "Torneo_Senza_Nome")),
        round_num=numero,
    )
    if cartella is None:
        return _nella_cartella_dei_report(torneo, nome)
    return os.path.join(cartella, nome)


def turni_con_i_dettagli_nella_cartella(torneo, cartella):
    """I numeri dei turni di cui la cartella ha il file dei dettagli del
    torneo, Tornello - nome - Turno N Dettagli.txt, dal primo. Il nome lo fa
    file_dei_dettagli_del_turno, con un segnaposto al posto del numero, e
    si confronta per intero, senza badare alle maiuscole, come fa Windows:
    il file di un altro torneo con un nome che comincia allo stesso modo,
    come Tornello - Prova2 - Turno 1 Dettagli.txt per il torneo Prova, non
    e' suo, e nemmeno un file come Tornello - Prova - Turno 3 bis
    Dettagli.txt. La cartella si legge con os.listdir, senza glob: le
    parentesi quadre di una cartella come Tornello [prova] restano lettere.
    Una cartella che non si legge non ne ha. Dalla 10.19.51, per
    allinea_i_dettagli_dei_turni.
    Dalla correzione della 10.19.51 il file deve essere anche di questa
    edizione del torneo, con _dettagli_di_questa_edizione: il nome non
    distingue le edizioni, che si distinguono dalla data di inizio. Con una
    cartella di lavoro esterna la finalizzazione vi lascia gli originali dei
    report, e una nuova edizione con lo stesso nome e la stessa cartella vi
    trova i file dei turni della prima edizione: fino a quella correzione
    erano suoi, e dopo un ripristino andavano nel cestino anche quelli dei
    turni che la nuova edizione non ha mai avuto."""
    segnaposto = "\0"
    prima, dopo = os.path.basename(file_dei_dettagli_del_turno(torneo, segnaposto, cartella)).split(segnaposto)
    prima, dopo = os.path.normcase(prima), os.path.normcase(dopo)
    try:
        nomi = os.listdir(cartella)
    except OSError:
        return []
    numeri = []
    for nome in nomi:
        chiave = os.path.normcase(nome)
        if len(chiave) <= len(prima) + len(dopo) or not (chiave.startswith(prima) and chiave.endswith(dopo)):
            continue
        numero = chiave[len(prima) : len(chiave) - len(dopo)]
        # Il numero come lo scrive la conclusione del turno: Turno 01 non e'
        # il file del turno 1.
        percorso = os.path.join(cartella, nome)
        if re.fullmatch(r"[1-9][0-9]*", numero) and os.path.isfile(percorso) and _dettagli_di_questa_edizione(torneo, percorso):
            numeri.append(int(numero))
    return sorted(numeri)


def _dettagli_di_questa_edizione(torneo, percorso):
    """Vero se il file dei dettagli di un turno percorso e' di questa
    edizione del torneo: le sue prime due righe sono l'intestazione che
    scrive _righe_dei_dettagli_del_turno, con il nome del torneo, senza
    badare alle maiuscole, come il nome del file, e la sua data di inizio,
    con qualunque sito. Un file con un'altra data di inizio e' di un'altra
    edizione con lo stesso nome; un file che non si legge, o senza
    quell'intestazione, non si sa di chi sia. Le parole sono quelle della
    lingua di oggi: un file scritto con Tornello in un'altra lingua, o prima
    di cambiare la data di inizio del torneo dal ramo Dati, ha un'altra
    intestazione, e non e' di questa edizione. Nata con la correzione della
    10.19.51, per turni_con_i_dettagli_nella_cartella."""
    try:
        with open(percorso, encoding="utf-8-sig") as f:
            nome, sito_e_data = f.readline(), f.readline()
    except (OSError, ValueError):
        return False
    segnaposto = "\0"
    suo_nome, sua_data = _intestazione_dei_dettagli(torneo, segnaposto)
    prima, dopo = sua_data.split(segnaposto)
    return nome.casefold() == suo_nome.casefold() and sito_e_data.startswith(prima) and sito_e_data.endswith(dopo)


def nome_della_raccolta_pgn(nome_sanitizzato):
    """Il nome del file della raccolta delle partite in PGN del torneo il cui
    nome ripulito da sanitize_filename e' nome_sanitizzato, senza cartella:
    <nome> - raccolta partite.pgn, nella lingua di Tornello. Non comincia con
    Tornello -, come i report, e file_del_torneo non lo riconosce."""
    return _("{name} - raccolta partite.pgn").format(name=nome_sanitizzato)


def file_della_raccolta_pgn(torneo, file_del_torneo=None):
    """Il percorso della raccolta delle partite in PGN del torneo: nella
    cartella di lavoro scelta per il torneo, come i report, e senza una
    cartella scelta in quella di file_del_torneo, il file del torneo, o,
    senza nemmeno quello, accanto al programma. La scrive la finestra a ogni
    salvataggio; dalla 10.19.7 la finalizzazione la porta in archivio con i
    report, e il primo salvataggio di un torneo nuovo, o rinominato da Dati,
    mette in salvo quella di un altro torneo che trova al suo posto (issue
    66): il percorso si fa in un posto solo, perche' le tre strade trovino
    lo stesso file."""
    from utils import resolve_and_verify_save_path

    cartella = torneo.get("custom_save_path")
    if cartella:
        cartella, _avviso = resolve_and_verify_save_path(cartella)
    elif file_del_torneo:
        cartella = os.path.dirname(os.path.abspath(file_del_torneo))
    else:
        cartella, _avviso = resolve_and_verify_save_path(None)
    nome = nome_della_raccolta_pgn(
        sanitize_filename(torneo.get("name", "Torneo_Senza_Nome"))
    )
    return os.path.join(cartella, nome)


def byte_della_raccolta_pgn(torneo):
    """Il contenuto della raccolta delle partite del torneo, come si scrive
    sul disco: il PGN di ogni partita che lo ha, turno dopo turno, separati
    da una riga vuota e con l'a capo in fondo, in UTF-8 e con l'a capo del
    sistema. None se nessuna partita ha il PGN: allora la raccolta non c'e'.
    Le stesse parole servono a scriverla e a riconoscerla, nella cartella di
    un torneo nuovo, come quella di un'edizione archiviata (10.19.7)."""
    partite = [
        m["pgn"].strip()
        for r in torneo.get("rounds", [])
        for m in r.get("matches", [])
        if m.get("pgn")
    ]
    if not partite:
        return None
    testo = "\n\n".join(partite) + "\n"
    return testo.replace("\n", os.linesep).encode("utf-8")


def _turno_del_torneo(torneo, numero):
    """Il turno numero del torneo, None se non c'e'."""
    for rnd in torneo.get("rounds", []):
        if rnd.get("round") == numero:
            return rnd
    return None


def numeri_delle_scacchiere(round_data):
    """Il numero della scacchiera di ogni partita del turno round_data, come
    dizionario per identificativo: le partite in ordine di identificativo,
    numerate da 1, con il riposo. E' l'ordine in cui le danno bbpPairings,
    con sortResults di common.cpp, e la composizione a mano, con
    ordina_coppie di turno_manuale: quello dell'articolo 3.6 di C.04.2, con
    il riposo in fondo. Lo usa l'albero della finestra, e dalla 10.19.54 il
    file dei dettagli del turno (decisione di Gabriele dell'8 novembre
    2026): il numero si fa in un posto solo, perche' le due strade numerino
    allo stesso modo. Dopo la 10.19.54, con un'altra decisione di Gabriele
    dello stesso giorno, lo usano anche gli altri posti che numerano le
    scacchiere, e che fino ad allora facevano lo stesso calcolo ognuno per
    conto suo: get_board_num della finestra, per la finestra del risultato,
    il dettaglio della partita e le domande di CANC e di Togli
    programmazione, il ramo Partite PGN dell'albero, la raccolta delle
    partite nell'area centrale, il cursore che dopo un risultato passa alla
    partita successiva, il calendario ics e la console. Con due partite con
    lo stesso identificativo, che i file del programma non hanno, vale
    l'ultima, come nell'albero."""
    partite = sorted(round_data.get("matches", []), key=lambda m: m.get("id", 0))
    # In un torneo a squadre il numero dice anche l'incontro: 3.2 e' la
    # seconda scacchiera del terzo.
    if round_data.get("team_matches") is not None:
        return {m.get("id"): numero_della_scacchiera(m) for m in partite}
    return {m.get("id"): numero for numero, m in enumerate(partite, 1)}


def _partite_dei_dettagli(torneo, round_data):
    """I giocatori del torneo per identificativo, le partite del turno
    round_data senza il riposo, come coppie di numero della scacchiera e
    partita, in ordine di scacchiera, e il riposo, None se non c'e': quello
    che servira' alle righe del file dei dettagli del turno. Il numero lo da'
    numeri_delle_scacchiere, lo stesso dell'albero. Fino alla 10.19.53 le
    partite erano in ordine di Elo medio, dal piu' alto, e si numeravano da
    1 in quell'ordine: nel Turno 3 di Prova time machine, sul banco del
    collaudo, la scacchiera 1 del file era la Scacchiera 2 dell'albero."""
    # Assicura che il dizionario dei giocatori sia aggiornato
    _ensure_players_dict(torneo)
    players_dict = torneo["players_dict"]
    all_matches_in_round = round_data.get("matches", [])
    numeri = numeri_delle_scacchiere(round_data)
    scacchiere = sorted(
        (
            (numeri[m.get("id")], m)
            for m in all_matches_in_round
            if m.get("black_player_id") is not None
        ),
        key=lambda scacchiera: scacchiera[0],
    )
    bye_match = next(
        (m for m in all_matches_in_round if m.get("black_player_id") is None), None
    )
    return players_dict, scacchiere, bye_match


def _intestazione_dei_dettagli(torneo, sito=None):
    """Le prime due righe del file dei dettagli di un turno del torneo: il
    nome, e il sito con la data di inizio, che distingue le edizioni con lo
    stesso nome. Con sito, nella seconda riga c'e' quello al posto del sito
    del torneo. Le parole stanno in un posto solo dalla correzione della
    10.19.51: le scrive _righe_dei_dettagli_del_turno, e le riconosce
    _dettagli_di_questa_edizione."""
    nome = _("Torneo: {name}\n").format(name=torneo.get("name", _("Nome Mancante")))
    sito_e_data = _("Sito: {site}, Data Inizio Torneo: {start_date}\n").format(
        site=o_nd(torneo.get("site")) if sito is None else sito,
        start_date=format_date_locale(torneo.get("start_date")),
    )
    return nome, sito_e_data


def _righe_dei_dettagli_del_turno(torneo, round_data, completed_round_number, partite):
    """Le righe del file dei dettagli del turno concluso round_data, una per
    una, senza la riga in fondo con la versione di Tornello, che cambia a
    ogni versione e non dice niente del turno. partite e' quello che
    restituisce _partite_dei_dettagli. append_completed_round_to_history_file
    le scrive nel file man mano, come quando le scriveva lei, e dalla 10.19.50
    allinea_i_dettagli_dei_turni le confronta con il file che c'e' gia'.
    Dalla 10.19.57 (decisione di Gabriele dell'8 novembre 2026) l'Elo dei
    giocatori e' intero, e ? se il giocatore non lo ha: fino alla 10.19.56
    usciva com'era nel torneo, per esempio [1844.0] nel Turno 3 di
    Autunneo2, e la colonna si allargava di due caratteri. Lo da'
    elo_da_scrivere di utils, che fino alla 10.19.62 si chiamava
    _elo_dei_dettagli e stava qui. Dalla 10.19.65 (decisione di Gabriele
    del 9 novembre 2026) anche un Elo null, in un json scritto a mano, e' ?,
    e il file si scrive intero: fino alla 10.19.64 si fermava
    all'intestazione delle colonne."""
    players_dict, playable_matches, bye_match = partite
    # Scrivi sempre l'intestazione completa del torneo e del turno per questo file
    yield from _intestazione_dei_dettagli(torneo)
    yield (
        _("Dettaglio del turno {round_num} concluso\n").format(
            round_num=completed_round_number
        )
    )
    if round_data.get("manual_pairing"):
        yield _("\tAbbinamenti composti a mano dall'arbitro\n")
    parte = andata_o_ritorno(torneo, completed_round_number)
    if parte:
        yield _("\tGirone: {parte}\n").format(parte=parte)
    round_dates_list = torneo.get("round_dates", [])
    current_round_dates = next(
        (
            rd
            for rd in round_dates_list
            if rd.get("round") == completed_round_number
        ),
        None,
    )
    if current_round_dates:
        start_d_str = current_round_dates.get("start_date")
        end_d_str = current_round_dates.get("end_date")
        yield (
            _("\tPeriodo del Turno: {start} - {end}\n").format(
                start=format_date_locale(start_d_str),
                end=format_date_locale(end_d_str),
            )
        )
    else:
        yield _("\tPeriodo del Turno: Date non trovate\n")
    if round_data.get("team_matches") is not None:
        from report_squadre import righe_del_turno_concluso

        yield from righe_del_turno_concluso(torneo, round_data)
        return
    # Le colonne sono quelle delle righe qui sotto (issue 99).
    header_partite = _(
        "Sc | ID  | Bianco                   [ Elo] (Pt  ) - Nero                     [ Elo] (Pt  ) | Risultato"
    )
    yield f"\t{header_partite}\n"
    for board_num, match in playable_matches:
        match_id = match.get("id", "?")
        white_p_id = match.get("white_player_id")
        black_p_id = match.get("black_player_id")
        result_str = match.get("result", _("ERRORE_RISULTATO_MANCANTE"))
        white_p = players_dict.get(white_p_id)
        black_p = players_dict.get(black_p_id)
        w_name = "? ?"
        w_elo = "?"
        w_pts = "?"
        if white_p:
            w_name = f"{white_p.get('first_name', '?')} {white_p.get('last_name', '')}"
            w_elo = elo_da_scrivere(white_p.get("initial_elo"))
            # Recupera i punti che il giocatore aveva *alla fine di quel turno*
            # Questo è più complesso, per ora usiamo i punti correnti come approssimazione o li omettiamo se troppo difficile.
            # Per semplicità, usiamo i punti totali correnti dal dizionario principale.
            w_pts = format_points(white_p.get("points", 0.0))
        b_name = "? ?"
        b_elo = "?"
        b_pts = "?"
        if black_p:
            b_name = f"{black_p.get('first_name', '?')} {black_p.get('last_name', '')}"
            b_elo = elo_da_scrivere(black_p.get("initial_elo"))
            b_pts = format_points(black_p.get("points", 0.0))
        line = (
            f"{board_num:<3}| "
            f"{match_id:<4}| "
            f"{w_name:<24} [{w_elo:>4}] ({w_pts:<4}) - "
            f"{b_name:<24} [{b_elo:>4}] ({b_pts:<4}) | "
            f"{result_str}"
        )
        yield f"\t{line}\n"
    if bye_match:
        match_id = bye_match.get("id", "?")
        white_p_id = bye_match.get("white_player_id")
        white_p = players_dict.get(white_p_id)
        if white_p:
            w_name = f"{white_p.get('first_name', '?')} {white_p.get('last_name', '')}"
            w_elo = elo_da_scrivere(white_p.get("initial_elo"))
            w_pts = format_points(white_p.get("points", 0.0))
            line = (
                f"{_('bye'):<3}| "
                f"{match_id:<4}| "
                f"{w_name:<24} [{w_elo:>4}] ({w_pts:<4}) - {'BYE':<38} | BYE"
            )
            yield f"\t{line}\n"
        else:
            line = _(
                "{dashes:<3}| {match_id:<4}| Errore Giocatore Bye ID: {player_id:<10} | BYE"
            ).format(dashes=_("bye"), match_id=match_id, player_id=white_p_id)
            yield f"\t{line}\n"


def append_completed_round_to_history_file(torneo, completed_round_number, cartella=None):
    """
    Salva i dettagli di un turno concluso in un FILE SEPARATO per quel turno.
    Il file viene creato o sovrascritto. Le righe le da'
    _righe_dei_dettagli_del_turno, e in fondo va la riga con la versione di
    Tornello. cartella e' quella di file_dei_dettagli_del_turno.
    """
    filename = file_dei_dettagli_del_turno(torneo, completed_round_number, cartella)

    round_data = _turno_del_torneo(torneo, completed_round_number)

    if round_data is None or "matches" not in round_data:
        print(
            _(
                "Dati o partite del turno concluso {round_num} non trovati per il salvataggio."
            ).format(round_num=completed_round_number)
        )
        return

    partite = _partite_dei_dettagli(torneo, round_data)

    try:
        # Apri in modalità "w" (scrittura) per creare/sovrascrivere il file specifico del turno
        with open(filename, "w", encoding="utf-8-sig") as f:
            for riga in _righe_dei_dettagli_del_turno(torneo, round_data, completed_round_number, partite):
                f.write(riga)
            f.write(f"\n\nTornello ({VERSIONE})\n")
        print(
            _(
                "Dettaglio Turno Concluso {round_num} salvato nel file separato '{filename}'"
            ).format(round_num=completed_round_number, filename=filename)
        )
    except OSError as e:
        print(
            _(
                "Errore durante il salvataggio del file del turno '{filename}': {error}"
            ).format(filename=filename, error=e)
        )
    except Exception as general_e:
        print(
            _(
                "Errore inatteso durante il salvataggio del file del turno: {error}"
            ).format(error=general_e)
        )
        traceback.print_exc()


def _numeri_dei_turni_completati(torneo):
    """I numeri dei turni completati del torneo, dal primo: quelli che hanno
    le partite, e in cui ogni partita, tranne il riposo, ha il risultato,
    come i Completati dell'albero della finestra."""
    return [
        r.get("round")
        for r in torneo.get("rounds", [])
        if "matches" in r
        and all(
            m.get("result") is not None or m.get("black_player_id") is None
            for m in r["matches"]
        )
    ]


def _dettagli_scritti_nel_file(percorso):
    """Il testo del file dei dettagli di un turno, senza la riga in fondo con
    la versione di Tornello che lo ha scritto, come la scrive
    append_completed_round_to_history_file; None se il file non c'e' o non
    si legge. Un file che dopo quella riga ha altro testo resta intero."""
    try:
        with open(percorso, encoding="utf-8-sig") as f:
            testo = f.read()
    except (OSError, ValueError):
        return None
    piede = re.search(r"\n\nTornello \(.*\)\n\Z", testo, re.S)
    return testo[: piede.start()] if piede else testo


def allinea_i_dettagli_dei_turni(torneo, cestino=None, riaperti=()):
    """Dalla 10.19.50 (decisione di Gabriele dell'8 novembre 2026), dopo il
    ripristino di una copia, nella cartella dei report i dettagli dei turni
    completati del torneo ripristinato dicono quello che dice il torneo: il
    file di un turno che manca si scrive, e quello che dice altro si
    riscrive, con append_completed_round_to_history_file, come quando il
    turno si conclude. Ogni turno si scrive com'era alla sua conclusione: su
    una copia del torneo, torna_al_turno toglie i turni che vengono dopo, e
    i punti dei giocatori sono quelli di allora. Un file che cambia soltanto
    nella riga della versione resta com'e'. Il torneo non cambia. Fino alla
    10.19.49 i file restavano come li avevano lasciati l'ultima conclusione
    di un turno e l'ultima Time Machine: dopo la Time Machine e il ripristino
    della copia di prima, il file del turno tolto restava nel cestino, e
    quello di un turno cambiato diceva i risultati di prima.
    Dalla 10.19.51 (decisione di Gabriele dell'8 novembre 2026) i file dei
    turni che il torneo ripristinato non ha piu' vanno nel cestino con
    dettagli_dei_turni_nel_cestino di tournament, come quello del turno che
    la Time Machine toglie, con cestino, la funzione che manda un percorso
    nel cestino: senza, quella del programma. Il file di un turno che il
    torneo ha, ma non completo, resta dov'e', come quello del turno che con
    la Time Machine torna in corso. Fino alla 10.19.50 restavano tutti: dopo
    il ripristino della copia di un turno appena abbinato, nella cartella
    dei report restavano i dettagli dei turni che venivano dopo. Dalla
    correzione della 10.19.51 vanno nel cestino soltanto i file di questa
    edizione del torneo, che nell'intestazione hanno la sua data di inizio:
    quelli di un'altra edizione con lo stesso nome, come quelli che la
    finalizzazione lascia nella cartella di lavoro esterna, restano dove
    sono, e cosi' un file che non si legge o senza l'intestazione.
    La cartella dei report si cerca una volta sola, per tutti i turni: se
    non si raggiunge, per esempio su una chiavetta staccata, i file vanno
    nella cartella del programma, come alla conclusione di un turno, l'avviso
    esce una volta, e nel cestino vanno soltanto i file dei turni che il
    torneo non ha che stanno nella cartella del programma, come con la Time
    Machine: quelli della chiavetta restano dove sono. Fino alla correzione
    della 10.19.50 la cartella si cercava due volte per ogni turno, e nel
    prompt dei comandi uscivano quattro righe d'avviso per turno. Fino alla
    10.19.50 la cartella si cercava soltanto per un torneo con turni
    completati. Restituisce i file che il cestino non ha preso, e che restano
    dove sono.
    In un girone all'italiana, che ha tutti i turni da subito, i file li
    scrive aggiorna_i_dettagli_del_girone, e nel cestino vanno anche quelli
    dei turni non completi (issue 92). riaperti sono i turni che hanno appena
    smesso di essere completi: il loro file e' di questa edizione anche se
    l'intestazione ha un'altra data di inizio, corretta a girone iniziato."""
    import copy

    from tournament import dettagli_dei_turni_nel_cestino, torna_al_turno

    cartella = cartella_dei_report(torneo)
    numeri = _numeri_dei_turni_completati(torneo)
    if e_un_girone(torneo):
        aggiorna_i_dettagli_del_girone(torneo, cartella=cartella)
        tolti = {*turni_con_i_dettagli_nella_cartella(torneo, cartella), *riaperti} - set(numeri)
        return dettagli_dei_turni_nel_cestino(torneo, sorted(tolti, reverse=True), cestino, cartella)
    al_turno = copy.deepcopy(torneo)
    al_turno.pop("players_dict", None)
    # Dall'ultimo turno al primo: ogni torna_al_turno toglie soltanto i turni
    # dopo quello da scrivere, come se il turno si fosse appena concluso.
    for numero in reversed(numeri):
        torna_al_turno(al_turno, numero)
        _scrivi_i_dettagli_se_cambiano(al_turno, numero, cartella)
    del_torneo = {r.get("round") for r in torneo.get("rounds", [])}
    tolti = [n for n in reversed(turni_con_i_dettagli_nella_cartella(torneo, cartella)) if n not in del_torneo]
    return dettagli_dei_turni_nel_cestino(torneo, tolti, cestino, cartella)


def _scrivi_i_dettagli_se_cambiano(torneo, numero, cartella):
    """Il file dei dettagli di un turno completato, se non dice gia' quello
    che dice il torneo: un file che cambierebbe soltanto nella riga della
    versione resta com'e'."""
    percorso = file_dei_dettagli_del_turno(torneo, numero, cartella)
    turno = _turno_del_torneo(torneo, numero)
    try:
        testo = "".join(_righe_dei_dettagli_del_turno(torneo, turno, numero, _partite_dei_dettagli(torneo, turno)))
    except Exception:  # noqa: BLE001 - l'errore lo dice la scrittura, come alla conclusione del turno
        testo = None
    if testo is None or _dettagli_scritti_nel_file(percorso) != testo:
        append_completed_round_to_history_file(torneo, numero, cartella)


def aggiorna_i_dettagli_del_girone(torneo, dal_turno=1, cartella=None):
    """I file dei dettagli dei turni completati di un girone all'italiana,
    dal turno dal_turno in su. I risultati arrivano in qualunque ordine, e i
    punti scritti accanto ai giocatori sono quelli alla fine del turno del
    file: una partita rinviata del turno 2, giocata dopo il turno 3, cambia
    anche il file del turno 3. Si riscrivono soltanto i file che cambiano
    (issue 92)."""
    cartella = cartella or cartella_dei_report(torneo)
    fuori = fuori_classifica(torneo)
    for numero in _numeri_dei_turni_completati(torneo):
        if numero < dal_turno:
            continue
        giocatori = {g.get("id"): {**g, "points": punti_in_classifica(g, fuori, numero)} for g in torneo.get("players", [])}
        alla_fine_del_turno = {**torneo, "players": list(giocatori.values()), "players_dict": giocatori}
        _scrivi_i_dettagli_se_cambiano(alla_fine_del_turno, numero, cartella)


def get_criterion_value(player_item, criterion, torneo):
    """Calcola il valore di un criterio per l'ordinamento della classifica.

    Supporta sia il vecchio formato stringa sia il nuovo formato dizionario
    con chiavi FIDE e modificatori.
    """
    p_id = player_item.get("id")

    # Supporto retrocompatibilità: criterio come stringa (vecchio formato)
    if isinstance(criterion, str):
        if criterion == "points":
            try:
                return float(player_item.get("points", 0.0))
            except (ValueError, TypeError):
                return 0.0
        elif criterion == "withdrawn":
            return 1 if not player_item.get("withdrawn", False) else 0
        # Prova a normalizzare la vecchia chiave al nuovo formato
        entry = normalize_tiebreak_entry(criterion)
        if entry:
            val = compute_tiebreak_value(
                p_id, torneo, entry["key"], entry.get("modifiers")
            )
            return float(val) if val is not None else 0.0
        # Fallback per chiavi legacy dirette
        if criterion == "buchholz_cut1":
            return compute_buchholz_cut1(p_id, torneo)
        if criterion == "buchholz":
            return compute_buchholz(p_id, torneo)
        if criterion == "aro":
            val = compute_aro(p_id, torneo)
            return val if val is not None else 0.0
        if criterion == "initial_elo":
            # Dalla correzione della issue 83 l'Elo e' quello dello start
            # rank, _elo_per_lo_start_rank di tournament, con la stessa
            # regola: DEFAULT_ELO se manca, non e' positivo o e' null; prima
            # float() si sarebbe fermato con un Elo null. Oggi il ramo non si
            # raggiunge: normalize_tiebreak_entry traduce initial_elo in
            # RTNG, che da' anche lui DEFAULT_ELO per un Elo null o che manca,
            # con elo_dello_spareggio di stats.
            from tournament import _elo_per_lo_start_rank

            return _elo_per_lo_start_rank(player_item)
        if criterion == "sonneborn_berger":
            return compute_sonneborn_berger(p_id, torneo)
        if criterion == "direct_encounter":
            return compute_direct_encounter(p_id, torneo)
        if criterion == "played_rounds_rep":
            return compute_played_rounds_rep(p_id, torneo)
        if criterion == "number_of_wins":
            return compute_number_of_wins(p_id, torneo)
        if criterion == "number_of_blacks":
            return compute_number_of_blacks(p_id, torneo)
        if criterion == "cumulative":
            return compute_cumulative(p_id, torneo)
        return 0.0

    # Nuovo formato: criterio come dizionario {"key": "BH", "modifiers": {...}}
    if isinstance(criterion, dict):
        key = criterion.get("key", "")
        modifiers = criterion.get("modifiers", {})
        val = compute_tiebreak_value(p_id, torneo, key, modifiers)
        return float(val) if val is not None else 0.0

    return 0.0


# I criteri di spareggio che danno un numero intero; gli altri, come BH, FB,
# SB, PS e STD, si scrivono con un decimale. Con due la media AOB, e lo scontro
# diretto, che ha i quarti di punto quando due giocatori si sono incontrati due
# volte. Fino alla 12.0.0 STD e AOB si scrivevano interi: 3,5 punti standard si
# leggevano 3 (issue 102).
CRITERI_INTERI = frozenset(
    {"WIN", "WON", "BPG", "BWG", "REP", "TPN", "ARO", "TPR", "PTP", "APRO", "APPO", "RTNG"}
)
CRITERI_CON_DUE_DECIMALI = frozenset({"AOB", "DE"})


def _larghezza_di_colonna(chiave, intestazione):
    """I caratteri di una colonna di spareggio: quelli dell'intestazione, e
    mai meno del valore piu' lungo, 4 per i numeri interi, 6 per la media AOB,
    che coi tornei lunghi passa 100, e 5 per gli altri."""
    return max(len(intestazione), 4 if chiave in CRITERI_INTERI else 6 if chiave == "AOB" else 5)


def _valore_di_colonna(key, hdr, raw_val):
    """Il valore di una colonna di spareggio come lo scrive la classifica,
    allineato a destra sotto la sua intestazione; n.d. se il valore manca.
    Separato da get_column_data con la 10.13.19, per scrivere allo stesso
    modo i valori salvati alla finalizzazione."""
    larghezza = _larghezza_di_colonna(key, hdr)
    if raw_val is None:
        return _("n.d.").rjust(larghezza)
    if key in CRITERI_INTERI:
        return f"{int(raw_val):{larghezza}d}"
    return f"{float(raw_val):{larghezza}.{2 if key in CRITERI_CON_DUE_DECIMALI else 1}f}"


# Nei gironi il Sonneborn-Berger, che puo' avere i quarti di punto, si scrive
# con due decimali: larghezza e decimali. Le altre colonne sono come nello
# svizzero.
COLONNE_DEI_GIRONI = {"SB": (7, 2)}


def _colonna_del_girone(chiave, intestazione, valore):
    """L'intestazione di una colonna di spareggio di un girone e il suo
    valore, larghi uguale; n.d. se il valore manca."""
    if chiave not in COLONNE_DEI_GIRONI:
        return intestazione.rjust(_larghezza_di_colonna(chiave, intestazione)), _valore_di_colonna(chiave, intestazione, valore)
    minimo, decimali = COLONNE_DEI_GIRONI[chiave]
    larghezza = max(len(intestazione), minimo)
    scritto = _("n.d.") if valore is None else f"{float(valore):.{decimali}f}"
    return intestazione.rjust(larghezza), scritto.rjust(larghezza)


def _colonna_dello_svizzero(chiave, intestazione, valore):
    """Come _colonna_del_girone, per uno svizzero con lo scontro diretto."""
    return intestazione.rjust(_larghezza_di_colonna(chiave, intestazione)), _valore_di_colonna(chiave, intestazione, valore)


def si_ordina_per_gruppi(torneo, criteri):
    """Vero se la classifica si costruisce dividendo i gruppi dei pari, e non
    con una chiave per giocatore: in un girone all'italiana, e in uno svizzero
    con lo scontro diretto fra i criteri (C.07, articolo 4.2)."""
    return e_un_girone(torneo) or dipende_dai_pari(criteri)


def _classifica_per_gruppi(torneo, criteri):
    """I gruppi dei giocatori ancora pari dopo tutti i criteri, dal primo
    posto, e per ogni giocatore il valore di ogni criterio."""
    if e_un_girone(torneo):
        from spareggi_gironi import classifica_del_girone

        return classifica_del_girone(torneo, criteri)
    return classifica_dello_svizzero(torneo, criteri)


def spareggi_per_gruppi(torneo, criteri):
    """Gli spareggi di una classifica che si ordina per gruppi, per
    identificativo del giocatore: per ogni colonna, dalla sua intestazione, il
    valore. E' quello che la finalizzazione salva in final_tiebreaks."""
    intestazioni = intestazioni_delle_colonne(criteri)
    _gruppi, valori = _classifica_per_gruppi(torneo, criteri)
    return {chi: dict(zip(intestazioni, del_giocatore, strict=True)) for chi, del_giocatore in valori.items()}


def criteri_di_spareggio(torneo):
    """I criteri di spareggio del torneo, nel formato a dizionari: quelli
    scelti dall'arbitro, i nomi del formato vecchio convertiti, o quelli
    predefiniti se il torneo non ne ha. In un girone all'italiana restano
    fuori quelli che il regolamento non ammette nei gironi e le voci senza
    un criterio, che un file scritto a mano puo' avere; se non ne resta
    nessuno valgono i predefiniti dei gironi. Un torneo a squadre ha i suoi,
    che sono in criteri_a_squadre.py. Di piu' tagli accesi insieme, in un
    torneo non concluso resta quello che il conto usa."""
    raw_tiebreaks = torneo.get("tiebreaks", None)
    if e_a_squadre(torneo):
        return catena_valida(raw_tiebreaks, tipologia(torneo))
    if raw_tiebreaks is None:
        return get_default_tiebreaks(tipologia(torneo))
    if raw_tiebreaks and isinstance(raw_tiebreaks[0], str):
        raw_tiebreaks = migrate_old_tiebreaks(raw_tiebreaks, tipologia(torneo))
    if raw_tiebreaks and e_un_girone(torneo):
        ammessi = [c for c in raw_tiebreaks if isinstance(c, dict) and c.get("key") and vale_per(c["key"], tipologia(torneo))]
        return ammessi or get_default_tiebreaks(tipologia(torneo))
    # Le voci senza un criterio, che un file scritto a mano puo' avere, non
    # contano nemmeno in uno svizzero.
    raw_tiebreaks = [c for c in raw_tiebreaks if not isinstance(c, dict) or c.get("key")]
    if torneo.get("concluded"):
        # Le intestazioni ritrovano i valori salvati alla finalizzazione.
        return raw_tiebreaks
    return [con_un_taglio_solo(c) if isinstance(c, dict) else c for c in raw_tiebreaks]


def _ha_una_colonna(criterio):
    """Vero per i criteri che hanno una colonna loro nella classifica: punti,
    ritiro ed Elo iniziale ce l'hanno gia' nella parte fissa della riga."""
    chiave = criterio.get("key", "") if isinstance(criterio, dict) else criterio
    return chiave not in ("points", "withdrawn", "initial_elo")


def valori_degli_spareggi(player, torneo, criteri=None):
    """Il valore di ogni colonna di spareggio della classifica per un
    giocatore, per intestazione, per esempio {"BH-C1": 15.5, "ARO": 1648},
    calcolato come lo calcola la classifica. La finalizzazione lo salva nel
    giocatore, in final_tiebreaks, dalla 10.13.19: la classifica di un
    torneo concluso lo rilegge da li' invece di ricalcolarlo con le regole
    di oggi. I criteri del formato vecchio, a stringhe, non hanno un valore
    salvato."""
    if criteri is None:
        criteri = criteri_di_spareggio(torneo)
    valori = {}
    for criterio in criteri:
        if not isinstance(criterio, dict) or not _ha_una_colonna(criterio):
            continue
        chiave = criterio.get("key", "")
        modificatori = criterio.get("modifiers", {})
        valori[get_column_header(chiave, modificatori)] = compute_tiebreak_value(
            player.get("id"), torneo, chiave, modificatori
        )
    return valori


# Le colonne di spareggio che le finalizzazioni fino alla 10.13.18 salvavano
# gia' nel giocatore, con il campo in cui stanno: Buchholz Cut-1, Buchholz e
# ARO, i tre criteri predefiniti che si calcolano dai risultati.
CAMPI_DELLE_VECCHIE_FINALIZZAZIONI = {
    "BH-C1": "buchholz_cut1",
    "BH": "buchholz",
    "ARO": "aro",
}


def _valore_salvato(player, criterio, intestazione=None):
    """Il valore di una colonna di spareggio salvato alla finalizzazione,
    come (trovato, valore). intestazione e' quella della colonna, se non e'
    quella del criterio: il secondo scontro diretto e' DE-2. Prima
    final_tiebreaks, dalla 10.13.19; poi, per
    i tornei finalizzati prima, i campi buchholz_cut1, buchholz e aro, che la
    finalizzazione scriveva gia'. L'Elo di partenza, RTNG, e' un dato del
    torneo e non un calcolo. Per ogni altra colonna di un torneo finalizzato
    prima della 10.13.19 il valore di allora non c'e'."""
    if not isinstance(criterio, dict):
        return False, None
    chiave = criterio.get("key", "")
    intestazione = intestazione or get_column_header(chiave, criterio.get("modifiers", {}))
    salvati = player.get("final_tiebreaks")
    if isinstance(salvati, dict) and intestazione in salvati:
        return True, salvati[intestazione]
    if chiave == "RTNG":
        # Il valore di compute_rating_tiebreak, con elo_dello_spareggio di
        # stats, dalla correzione della issue 83: un Elo null vale
        # DEFAULT_ELO; con il codice fino alla 10.19.73 la colonna avrebbe
        # scritto n.d., ma la classifica si fermava prima.
        return True, elo_dello_spareggio(player)
    campo = CAMPI_DELLE_VECCHIE_FINALIZZAZIONI.get(intestazione)
    if campo and player.get(campo) is not None:
        return True, player.get(campo)
    return False, None


def _intestazione_di_colonna(criterio, torneo):
    """L'intestazione della colonna di un criterio di spareggio, larga quanto
    i suoi valori: fino alla 10.21.0 quelle corte, come BH e ARO, spostavano a
    sinistra tutte le intestazioni che venivano dopo (issue 99)."""
    if isinstance(criterio, dict):
        chiave = criterio.get("key", "")
        intestazione = get_column_header(chiave, criterio.get("modifiers", {}))
        return intestazione and intestazione.rjust(_larghezza_di_colonna(chiave, intestazione))
    colonna = get_column_data(criterio, {}, torneo)
    return colonna[0] if colonna else None


def _posizione_salvata(player):
    """La posizione salvata alla finalizzazione, final_rank; RIT per un
    ritirato; None se non c'e'. display_rank non conta: e' l'ultima
    posizione mostrata durante il torneo, e nei tre tornei archiviati del 2025
    e del 2026, finalizzati senza final_rank, non coincide con il piazzamento
    che la finalizzazione ha scritto nello storico dei giocatori e nella
    classifica scritta da Tornello alla finalizzazione, nel file
    Classifica.txt archiviato, per 10, 11 e 14 giocatori. Per ASCId
    Primavera 1 quel file ha anche la classifica dell'arbitro, diversa per
    dieci giocatori."""
    if player.get("withdrawn", False):
        return "RIT"
    valore = player.get("final_rank")
    if isinstance(valore, int) and not isinstance(valore, bool) and valore > 0:
        return valore
    return None


def posizioni_dallo_storico(torneo, players_db):
    """Il piazzamento che la finalizzazione ha scritto nello storico dei
    giocatori del database per questo torneo, per identificativo del
    giocatore nel torneo: e' quello assegnato e premiato allora, con le
    medaglie. La voce si riconosce come la riconosce la finalizzazione; una
    voce scritta su una scheda trovata per identificativo FIDE vale per
    l'identificativo del torneo, id_nel_torneo (10.13.16). Contano soltanto
    le posizioni intere: RIT e N/A no.
    Nata con la 10.13.19, per i tornei conclusi che non hanno salvato
    final_rank: le finalizzazioni di allora ordinavano con criteri che oggi
    non sono piu' quelli, per esempio la performance al posto dell'ARO, e
    ricavare le posizioni dai valori salvati con i criteri di oggi potrebbe
    cambiare un piazzamento assegnato allora. Nei tre tornei archiviati del
    2025 e del 2026 le due strade danno le stesse posizioni; in ASCId 52
    lo storico non le ha tutte, perche' la finalizzazione di allora ha
    saltato un giocatore che il database non aveva."""
    from db_players import identita_del_torneo, voce_di_questo_torneo

    identificativo, inizio = identita_del_torneo(torneo)
    nome = torneo.get("name")
    posizioni = {}
    for chiave, scheda in (players_db or {}).items():
        if not isinstance(scheda, dict):
            continue
        for voce in scheda.get("tournaments_played") or []:
            if not isinstance(voce, dict) or not voce_di_questo_torneo(voce, identificativo, nome, inizio):
                continue
            rank = voce.get("rank")
            if isinstance(rank, int) and not isinstance(rank, bool) and rank > 0:
                posizioni[voce.get("id_nel_torneo") or scheda.get("id") or chiave] = rank
    return posizioni


def get_column_data(criterion, player, torneo):
    """Restituisce (header, valore_formattato) per una colonna della classifica.

    Supporta sia il vecchio formato stringa sia il nuovo formato dizionario.
    """
    p_id = player.get("id")
    is_rit = player.get("withdrawn", False)

    # Nuovo formato dizionario con chiavi FIDE
    if isinstance(criterion, dict):
        key = criterion.get("key", "")
        modifiers = criterion.get("modifiers", {})
        hdr = get_column_header(key, modifiers)

        if is_rit:
            return hdr, _valore_di_colonna(key, hdr, None)

        raw_val = compute_tiebreak_value(p_id, torneo, key, modifiers)
        return hdr, _valore_di_colonna(key, hdr, raw_val)

    # Retrocompatibilità: vecchio formato stringa
    if isinstance(criterion, str):
        if criterion == "points":
            hdr = _("Punti")
            val = f"{float(player.get('points', 0.0)):5.1f}"
        elif criterion == "buchholz_cut1":
            hdr = _("Bucch-1")
            val = (
                f"{float(compute_buchholz_cut1(p_id, torneo)):7.2f}"
                if not is_rit
                else "   " + _("n.d.")
            )
        elif criterion == "buchholz":
            hdr = _("Bucch")
            val = (
                f"{float(compute_buchholz(p_id, torneo)):5.1f}"
                if not is_rit
                else " " + _("n.d.")
            )
        elif criterion == "aro":
            hdr = _(" ARO")
            aro_val = compute_aro(p_id, torneo)
            val = (
                f"{int(aro_val):4d}"
                if aro_val is not None and not is_rit
                else _("n.d.")
            )
        elif criterion == "sonneborn_berger":
            hdr = _("Sonn-B")
            sb_val = compute_sonneborn_berger(p_id, torneo)
            val = f"{float(sb_val):6.2f}" if not is_rit else "  " + _("n.d.")
        elif criterion == "direct_encounter":
            hdr = _("ScrDir")
            de_val = compute_direct_encounter(p_id, torneo)
            val = f"{float(de_val):6.1f}" if not is_rit else "  " + _("n.d.")
        elif criterion == "played_rounds_rep":
            hdr = _("REP")
            rep_val = compute_played_rounds_rep(p_id, torneo)
            val = f"{int(rep_val):3d}" if not is_rit else _("nd.")
        elif criterion == "number_of_wins":
            hdr = _("Vitt")
            wins_val = compute_number_of_wins(p_id, torneo)
            val = f"{int(wins_val):4d}" if not is_rit else "   -"
        elif criterion == "number_of_blacks":
            hdr = _("Neri")
            blacks_val = compute_number_of_blacks(p_id, torneo)
            val = f"{int(blacks_val):4d}" if not is_rit else "   -"
        elif criterion == "cumulative":
            hdr = _("Cumul")
            cum_val = compute_cumulative(p_id, torneo)
            val = f"{float(cum_val):5.1f}" if not is_rit else "    -"
        else:
            return None
        return hdr, val

    return None


def _e_ritirato(giocatore):
    """Vero per un giocatore del torneo, scritto come dizionario, che si e'
    ritirato."""
    return bool(giocatore.get("withdrawn", False))


def posizioni_con_i_pari_merito(ordinati, chiave_di, e_ritirato):
    """Le posizioni di una classifica gia' ordinata, una per elemento e
    nello stesso ordine. La posizione e' il numero d'ordine, contando
    dall'uno, ma chi ha la stessa chiave di chi lo precede, cioe' gli
    stessi punti e gli stessi valori in tutti i criteri di spareggio, ne
    condivide la posizione, e chi viene dopo riprende dal suo numero
    d'ordine: 1, 1, 3. Un ritirato ha None, e il suo posto nella lista
    conta nel numero d'ordine, come e' sempre stato. chiave_di da' la
    chiave di un elemento, e_ritirato dice se e' un ritirato.
    L'articolo 4.2 del regolamento FIDE sugli spareggi (C.07, in vigore dal
    1 marzo 2026) vuole che un pari rimasto dopo l'ultimo criterio si
    risolva per sorteggio, a meno che il regolamento del torneo dica che
    quei pari non si risolvono. Tornello non sorteggia: i pari dopo tutti
    i criteri condividono la posizione (decisione di Gabriele come arbitro,
    10.13.35), e per restare nel 4.2 il regolamento del torneo deve dirlo,
    come ricorda la sezione 9.1 del manuale.
    Una regola sola per la classifica in corso, per quella di un torneo
    concluso ricavata dai valori salvati e per la finalizzazione, della
    finestra e della console. Fino alla 10.13.34 la finalizzazione non
    faceva mai condividere una posizione: la chiave dell'ultimo confronto
    non si aggiornava mai, e per di piu' non conteneva i punti."""
    posizioni = []
    posizione = 0
    ultima_chiave = None
    prima = True
    for indice, elemento in enumerate(ordinati):
        if e_ritirato(elemento):
            posizioni.append(None)
            continue
        chiave = chiave_di(elemento)
        if prima or chiave != ultima_chiave:
            posizione = indice + 1
        posizioni.append(posizione)
        ultima_chiave = chiave
        prima = False
    return posizioni


def _ordine_di_partenza(players):
    """I giocatori nell'ordine di partenza, il tabellone: Elo iniziale
    decrescente, con l'Elo di ripiego per chi non lo ha, poi cognome e nome.
    Da' la colonna Tab della classifica e l'ordine dell'elenco iniziale.
    Dalla correzione della issue 83 e' l'ordine dello start rank,
    ordina_per_start_rank di tournament, che aveva gia' la stessa regola: un
    Elo null vale DEFAULT_ELO, come un Elo che manca. Fino alla 10.19.73 la
    copia che stava qui si fermava con un Elo null, float() argument must
    be a string or a real number, not 'NoneType', e la classifica non si
    scriveva."""
    from tournament import ordina_per_start_rank

    return ordina_per_start_rank(players)


def _ha_risultati_veri(players):
    """Vero se un giocatore ha nello storico un risultato che non e' un bye."""
    return any(
        res.get("result") not in [None, "BYE"]
        for p in players
        for res in p.get("results_history", [])
    )


def _e_l_elenco_iniziale(torneo, players, final=False):
    """Vero se la classifica in corso e' l'elenco iniziale dei partecipanti,
    prima del turno 1: nessun risultato che non sia un bye, e il turno
    corrente non oltre il primo."""
    return (
        not final
        and not _ha_risultati_veri(players)
        and torneo.get("current_round", 0) <= 1
    )


def _chiave_della_classifica(player_item, torneo, criteri):
    """La chiave di ordinamento della classifica con le regole di oggi:
    punti, giocatori in gioco prima dei ritirati, e poi i criteri di
    spareggio, tutti decrescenti tranne il numero di sorteggio, che va dal
    piu' basso (C.07, articolo 7.8): fino alla 12.0.0 andava dal piu' alto
    (issue 102). torneo e' il torneo su cui calcolare gli spareggi: per un
    torneo concluso e' una sua copia, che il calcolo puo' toccare."""
    # Criteri impliciti sempre attivi: punti (decrescente) e stato attivo/ritirato
    try:
        pts = float(player_item.get("points", 0.0))
    except (ValueError, TypeError):
        pts = 0.0
    withdrawn_val = 1 if not player_item.get("withdrawn", False) else 0
    sort_tuple = [-pts, -withdrawn_val]

    # Criteri di spareggio configurati
    for criterion in criteri:
        sort_tuple.append(_per_l_ordine(criterion, get_criterion_value(player_item, criterion, torneo)))
    return tuple(sort_tuple)


def _per_l_ordine(criterio, valore):
    """Il valore di un criterio come serve a ordinare: con il segno cambiato,
    perche' viene prima il piu' alto, tranne in quelli crescenti."""
    crescente = isinstance(criterio, dict) and criterio.get("key") in CRESCENTI
    return valore if crescente else -valore


def chiave_della_classifica(torneo, criteri):
    """La funzione che da' a ogni giocatore la sua chiave di ordinamento nella
    classifica. Di solito e' _chiave_della_classifica, un giocatore per volta.
    In un girone all'italiana, e in uno svizzero con lo scontro diretto,
    l'ordine dipende da chi e' ancora pari, e la classifica si calcola una
    volta sola, per tutti: la chiave e' il numero d'ordine del gruppo, uguale
    per chi resta pari dopo tutti i criteri."""
    if not si_ordina_per_gruppi(torneo, criteri):
        return lambda giocatore: _chiave_della_classifica(giocatore, torneo, criteri)

    gruppi, _valori = _classifica_per_gruppi(torneo, criteri)
    ordine = {giocatore.get("id"): (numero,) for numero, gruppo in enumerate(gruppi) for giocatore in gruppo}
    return lambda giocatore: ordine[giocatore.get("id")]


def _posizioni_dall_ordine(ordinati, chiave_di):
    """Le posizioni di una lista ordinata con _chiave_della_classifica, per
    identificativo: a parita' di tutti i criteri la stessa posizione, RIT ai
    ritirati. chiave_di da' la chiave di un giocatore. La regola e' quella
    della finalizzazione, posizioni_con_i_pari_merito."""
    calcolate = posizioni_con_i_pari_merito(ordinati, chiave_di, _e_ritirato)
    return {
        p_item.get("id"): "RIT" if posizione is None else posizione
        for p_item, posizione in zip(ordinati, calcolate, strict=True)
    }


def aggiorna_i_numeri_in_corso(torneo, players_db=None):
    """Scrive nei giocatori di un torneo in corso, o in preparazione, i
    numeri della sua classifica: i punti, ricalcolati dallo storico,
    Buchholz, Buchholz Cut-1, ARO, performance, fattore K e variazione
    Elo, e RIT in final_rank per un ritirato. players_dict si rifa' se manca
    o se non ha tutti i giocatori. players_db e' il database dei giocatori,
    che serve al K; senza, lo si legge dal disco. Risponde vero se il
    database non si e' potuto leggere. Gli errori salgono.
    Nata con la 10.19.31 dalla parte di get_standings_text che calcola: la
    usano la classifica e save_tournament, che prima di scrivere il file del
    torneo ci mette gli stessi numeri della classifica scritta subito dopo."""
    from db_players import database_non_letto, fattore_k_della_finalizzazione
    from stats import calculate_elo_change, calculate_performance_rating
    from tournament import ricalcola_punti_tutti_giocatori

    ricalcola_punti_tutti_giocatori(torneo)
    players = torneo.get("players", [])
    if "players_dict" not in torneo or len(torneo["players_dict"]) != len(players):
        torneo["players_dict"] = {p["id"]: p for p in torneo.get("players", [])}

    if players_db is None:
        from db_players import load_players_db

        players_db = load_players_db()
    # Senza le schede del database il K della finalizzazione non si
    # conosce: la colonna Elo Var. dice n.d., e una riga in fondo lo
    # spiega. Con il database letto vuoto direbbe per tutti la variazione
    # di un giocatore nuovo, con K 40.
    database_illeggibile = database_non_letto(players_db)
    for p in players:
        p_id = p.get("id")
        if not p_id:
            continue
        if e_un_girone(torneo) or e_a_squadre(torneo):
            # Il regolamento non lo ammette nei gironi (C.07, articolo 8), e
            # in un torneo a squadre e' delle squadre.
            p["buchholz"], p["buchholz_cut1"] = 0.0, None
        else:
            p["buchholz"] = compute_buchholz(p_id, torneo)
            p["buchholz_cut1"] = compute_buchholz_cut1(p_id, torneo)
        p["aro"] = compute_aro(p_id, torneo)
        if p.get("withdrawn", False):
            p["final_rank"] = "RIT"
            p["performance_rating"] = None
        else:
            p["performance_rating"] = calculate_performance_rating(
                p, torneo["players_dict"]
            )
        # Il K e' quello della finalizzazione, ricalcolato ogni volta:
        # fino alla 10.13.16 veniva dal giocatore del torneo, che non
        # ha experienced, partite giocate e data di nascita del
        # database, e poi restava salvato nel torneo. Per chi non li
        # ha la regola dava 40 dove la finalizzazione dava 20.
        # Dalla 10.19.5 (issue 73) anche un ritirato ha la variazione
        # delle partite giocate prima del ritiro, come alla
        # finalizzazione; fino alla 10.19.0 la colonna diceva n.d.
        if database_illeggibile:
            p["k_factor"] = None
            p["elo_change"] = None
        else:
            categoria = torneo.get("tournament_category", "standard")
            p["k_factor"] = fattore_k_della_finalizzazione(
                p,
                players_db,
                torneo.get("start_date"),
                categoria,
            )
            p["elo_change"] = calculate_elo_change(
                p, torneo["players_dict"], categoria
            )
    return database_illeggibile


def ordina_la_classifica_in_corso(torneo, final=False, criteri=None):
    """L'ordine della classifica di un torneo in corso, o in preparazione,
    con la posizione di ogni giocatore scritta in display_rank, come la
    classifica ha sempre fatto: nell'elenco iniziale l'ordine di partenza;
    poi punti e criteri di spareggio, con i pari merito e RIT ai ritirati.
    criteri sono i criteri di spareggio; senza, quelli del torneo. Risponde
    la lista ordinata. Gli errori salgono.
    Nata con la 10.19.31 dalla parte di get_standings_text che ordina, per
    save_tournament: vedi aggiorna_i_numeri_in_corso."""
    players = torneo.get("players", [])
    if criteri is None:
        criteri = criteri_di_spareggio(torneo)
    if _e_l_elenco_iniziale(torneo, players, final):
        players_sorted = _ordine_di_partenza(players)
        for i, p_item in enumerate(players_sorted):
            p_item["display_rank"] = i + 1
        return players_sorted

    chiave = chiave_della_classifica(torneo, criteri)
    players_sorted = sorted(players, key=chiave)
    if not final or (
        players_sorted
        and players_sorted[0].get("final_rank") is None
        and not players_sorted[0].get("withdrawn")
    ):
        calcolate = _posizioni_dall_ordine(players_sorted, chiave)
        for p_item in players_sorted:
            p_item["display_rank"] = calcolate[p_item.get("id")]
    elif final:
        for i, p_item in enumerate(players_sorted):
            if p_item.get("final_rank") is not None:
                p_item["display_rank"] = p_item["final_rank"]
            elif p_item.get("withdrawn", False):
                p_item["display_rank"] = "RIT"
            else:
                p_item["display_rank"] = i + 1
    return players_sorted


def aggiorna_la_classifica_in_corso(torneo, players_db=None):
    """I numeri della classifica scritti nei giocatori di un torneo in
    corso, o in preparazione, come li scrive la classifica parziale:
    aggiorna_i_numeri_in_corso e poi ordina_la_classifica_in_corso, per
    display_rank. Un torneo concluso, che tiene i valori della
    finalizzazione, e un torneo senza giocatori restano come sono, e la
    risposta e' falso. Gli errori salgono.
    La chiama save_tournament prima di scrivere il file del torneo, dalla
    10.19.31: fino ad allora quei numeri li ricalcolava soltanto la
    classifica, scritta dopo il salvataggio, e nel file restavano quelli del
    salvataggio prima."""
    if torneo.get("concluded", False) or not torneo.get("players"):
        return False
    aggiorna_i_numeri_in_corso(torneo, players_db)
    # In un torneo a squadre la classifica e' delle squadre, e un giocatore
    # non ha una posizione.
    if not e_a_squadre(torneo):
        ordina_la_classifica_in_corso(torneo)
    return True


def testata_della_classifica(torneo):
    """Le prime righe della classifica, uguali per ogni torneo: dal nome al
    controllo del tempo."""
    out = [_("Nome Torneo: {name}\n").format(name=o_nd(torneo.get("name")))]
    out.append(_("Luogo: {site}\n").format(site=o_nd(torneo.get("site"))))
    out.append(
        _("Date: {start_date} - {end_date}\n").format(
            start_date=format_date_locale(torneo.get("start_date")),
            end_date=format_date_locale(torneo.get("end_date")),
        )
    )
    out.append(
        _("Federazione Organizzante: {fed}\n").format(
            fed=o_nd(torneo.get("federation_code"))
        )
    )
    out.append(
        _("Arbitro Capo: {arbiter}\n").format(
            arbiter=o_nd(torneo.get("chief_arbiter"))
        )
    )
    deputy_arbiters_str = torneo.get("deputy_chief_arbiters", "")
    if deputy_arbiters_str and deputy_arbiters_str.strip():
        out.append(_("Vice Arbitri: {arbiters}\n").format(arbiters=deputy_arbiters_str))
    out.append(_("Controllo Tempo: {time_control}\n").format(time_control=tempo_da_mostrare(torneo)))
    return "".join(out)


def data_del_report():
    """La riga con il momento in cui si scrive la classifica."""
    adesso = datetime.now()
    return _("Data Report: {date} {time}\n").format(date=format_date_locale(adesso.date()), time=adesso.strftime("%H:%M:%S"))


def get_standings_text(torneo, final=False, players_db=None, con_tabellone=False):
    """
    Genera la classifica (parziale o finale) del torneo come stringa.
    Mostra sempre gli spareggi, incluso ARO. Mostra Perf/Var Elo solo alla fine.
    Include la variazione rispetto alla posizione iniziale in tabellone (Seed).
    Un torneo concluso mostra sempre la classifica finale con i valori
    salvati alla finalizzazione: posizione, spareggi, performance e
    variazione Elo calcolati allora, non ricalcolati con le regole di oggi,
    perche' la classifica pubblicata non deve cambiare a posteriori
    (decisione di Gabriele, 10.13.19). Il torneo concluso resta com'e': fino
    alla 10.13.18 la classifica riscriveva nei suoi giocatori i valori
    ricalcolati, e il primo salvataggio li avrebbe portati nel file. Un
    valore che il torneo non ha salvato si legge n.d., e una riga in fondo
    lo spiega. Se mancano delle posizioni, come nei tornei finalizzati fino
    alla 10.13.18, sono quelle scritte allora nello storico dei giocatori
    del database; se lo storico non le ha tutte, si ricavano dai punti e
    dagli spareggi salvati, e in mancanza anche di quelli si calcolano con
    le regole di oggi, su una copia del torneo. Una riga in fondo dice da
    dove vengono, e un'altra dice i giocatori per cui differiscono dallo
    storico.
    Durante il torneo la colonna Elo Var. e' la variazione che la
    finalizzazione applichera': stesso fattore K, calcolato sulla scheda del
    database dei giocatori, o su quella che la finalizzazione creera' per chi
    il database non ha (10.13.17); se il database non si legge, n.d., con una
    riga in fondo. players_db e' il database dei giocatori; senza, lo si
    legge dal disco.
    I numeri di un torneo in corso, scritti nei suoi giocatori, e la loro
    posizione in display_rank, dalla 10.19.31 li calcolano
    aggiorna_i_numeri_in_corso e ordina_la_classifica_in_corso, le stesse
    funzioni che save_tournament chiama prima di scrivere il file del
    torneo: il testo della classifica non cambia.
    con_tabellone, per il file della classifica, in un girone all'italiana ci
    mette in coda il tabellone e le statistiche (issue 92).
    """
    import copy
    import io

    if e_a_squadre(torneo):
        from report_squadre import testo_della_classifica

        return testo_della_classifica(torneo, final, players_db, con_tabellone)

    concluso = bool(torneo.get("concluded", False))
    if concluso:
        final = True
    players = torneo.get("players", [])
    if not players:
        return _("Attenzione: Nessun giocatore per generare la classifica.")

    # --- CALCOLO SEEDING (ORDINE DI PARTENZA) ---
    players_for_seeding = _ordine_di_partenza(players)
    seeding_map = {p["id"]: i + 1 for i, p in enumerate(players_for_seeding)}
    # --------------------------------------------

    # Vero se il database dei giocatori, che serve alla colonna Elo Var. di
    # un torneo in corso, non si e' potuto leggere. I numeri di un torneo in
    # corso li calcola aggiorna_i_numeri_in_corso, la stessa funzione che
    # dalla 10.19.31 save_tournament chiama prima di scrivere il file.
    database_illeggibile = False
    if not concluso:
        database_illeggibile = aggiorna_i_numeri_in_corso(torneo, players_db)

    tiebreak_order = criteri_di_spareggio(torneo)

    # --- DETERMINAZIONE STATO E TITOLO REPORT ---
    current_round_in_state = torneo.get("current_round", 0)
    has_real_results = _ha_risultati_veri(players)

    show_ratings = final or has_real_results
    status_line = ""
    if final:
        status_line = _("CLASSIFICA FINALE")
    else:
        if not has_real_results and current_round_in_state <= 1:
            status_line = _("Elenco Iniziale Partecipanti (Prima del Turno 1)")
        else:
            all_matches_for_current_round_done = True
            if current_round_in_state > 0 and current_round_in_state <= torneo.get(
                "total_rounds", 0
            ):
                for r_data in torneo.get("rounds", []):
                    if r_data.get("round") == current_round_in_state:
                        for m in r_data.get("matches", []):
                            if (
                                m.get("result") is None
                                and m.get("black_player_id") is not None
                            ):
                                all_matches_for_current_round_done = False
                                break
                        break
                if all_matches_for_current_round_done:
                    status_line = _(
                        "Classifica Parziale - Dopo Turno {round_num}"
                    ).format(round_num=current_round_in_state)
                else:
                    status_line = _(
                        "Classifica Parziale - Durante Turno {round_num}"
                    ).format(round_num=current_round_in_state)

    # Le posizioni per identificativo. Durante il torneo si scrivono anche
    # nei giocatori, in display_rank, come sempre; per un torneo concluso
    # restano qui, e il torneo non cambia.
    posizioni = {}
    posizioni_calcolate_oggi = False
    posizioni_dai_valori_salvati = False
    posizioni_dallo_storico_usate = False
    # I giocatori la cui posizione ricavata o calcolata non e' il
    # piazzamento scritto nello storico, per la riga in fondo.
    diverse_dallo_storico = []

    def chiave_dai_valori_salvati(p_item):
        """Punti e colonne di spareggio salvati, nell'ordine dei criteri,
        per ordinare un torneo concluso senza final_rank; None se ne manca
        uno. Nei gironi, e con lo scontro diretto, sempre None: l'ordine di
        uno scontro diretto riapplicato ai pari non sta in una colonna, e le
        posizioni si calcolano con le regole di oggi."""
        if si_ordina_per_gruppi(torneo, tiebreak_order):
            return None
        try:
            chiave = [-float(p_item.get("points", 0.0))]
        except (ValueError, TypeError):
            return None
        for criterio in tiebreak_order:
            if not _ha_una_colonna(criterio):
                continue
            trovato, valore = _valore_salvato(p_item, criterio)
            try:
                chiave.append(_per_l_ordine(criterio, float(valore)))
            except (ValueError, TypeError):
                return None
            if not trovato:
                return None
        return tuple(chiave)

    try:
        if concluso:
            salvate = {p.get("id"): _posizione_salvata(p) for p in players}

            def ordine_salvato(p_item):
                try:
                    punti = float(p_item.get("points", 0.0))
                except (ValueError, TypeError):
                    punti = 0.0
                posizione = posizioni.get(p_item.get("id"))
                return (
                    -punti,
                    bool(p_item.get("withdrawn", False)),
                    posizione if isinstance(posizione, int) else float("inf"),
                    p_item.get("last_name", "").lower(),
                    p_item.get("first_name", "").lower(),
                )

            senza_posizione = any(valore is None for valore in salvate.values())
            dallo_storico = {}
            if senza_posizione:
                # Senza final_rank, come nei tornei finalizzati fino alla
                # 10.13.18 che non lo scrivevano, la posizione e' il
                # piazzamento scritto allora nello storico dei giocatori, lo
                # stesso delle medaglie.
                if players_db is None:
                    from db_players import load_players_db

                    players_db = load_players_db()
                dallo_storico = posizioni_dallo_storico(torneo, players_db)
            non_ritirati = [p.get("id") for p in players if not p.get("withdrawn", False)]
            if senza_posizione and non_ritirati and all(pid in dallo_storico for pid in non_ritirati):
                posizioni_dallo_storico_usate = True
                posizioni = {
                    p.get("id"): "RIT" if p.get("withdrawn", False) else dallo_storico[p.get("id")]
                    for p in players
                }
                players_sorted = sorted(players, key=ordine_salvato)
            elif senza_posizione and all(
                chiave_dai_valori_salvati(p) is not None
                for p in players
                if not p.get("withdrawn", False)
            ):
                # Se lo storico non le ha tutte, per esempio perche' la
                # finalizzazione di allora saltava chi il database non
                # aveva, le posizioni si ricavano dai punti e dagli spareggi
                # salvati, nell'ordine dei criteri di spareggio, e lo si dice.
                posizioni_dai_valori_salvati = True
                chiavi_salvate = {
                    p.get("id"): chiave_dai_valori_salvati(p)
                    for p in players
                    if not p.get("withdrawn", False)
                }

                def ordine_dei_valori(p_item):
                    ritirato = bool(p_item.get("withdrawn", False))
                    chiave = chiavi_salvate.get(p_item.get("id"))
                    if ritirato or chiave is None:
                        try:
                            punti = -float(p_item.get("points", 0.0))
                        except (ValueError, TypeError):
                            punti = 0.0
                        return (punti, 1)
                    return (chiave[0], 0, *chiave[1:])

                players_sorted = sorted(players, key=ordine_dei_valori)
                ricavate = posizioni_con_i_pari_merito(
                    players_sorted, lambda g: chiavi_salvate[g.get("id")], _e_ritirato
                )
                for p_item, posizione in zip(players_sorted, ricavate, strict=True):
                    posizioni[p_item.get("id")] = "RIT" if posizione is None else posizione
            elif senza_posizione:
                # Senza la posizione salvata di qualcuno, e senza i valori
                # per ricavarla, le posizioni si calcolano tutte con le
                # regole di oggi, e lo si dice. Il calcolo lavora su una
                # copia: sul torneo concluso aggiungerebbe players_dict.
                posizioni_calcolate_oggi = True
                copia = copy.deepcopy(torneo)
                copia["players_dict"] = {g.get("id"): g for g in copia.get("players", [])}
                chiave_di_oggi = chiave_della_classifica(copia, tiebreak_order)
                chiavi_di_oggi = {g.get("id"): chiave_di_oggi(g) for g in copia.get("players", [])}
                players_sorted = sorted(players, key=lambda g: chiavi_di_oggi[g.get("id")])
                posizioni = _posizioni_dall_ordine(
                    players_sorted, lambda g: chiavi_di_oggi[g.get("id")]
                )
            else:
                posizioni = salvate
                players_sorted = sorted(players, key=ordine_salvato)
            if not posizioni_dallo_storico_usate:
                diverse_dallo_storico = [
                    (p, posizioni.get(p.get("id")), dallo_storico[p.get("id")])
                    for p in players_sorted
                    if p.get("id") in dallo_storico
                    and posizioni.get(p.get("id")) != dallo_storico[p.get("id")]
                ]
        else:
            # L'ordine e le posizioni di un torneo in corso, scritte nei
            # giocatori in display_rank: dalla 10.19.31 le calcola
            # ordina_la_classifica_in_corso, che usa anche save_tournament.
            players_sorted = ordina_la_classifica_in_corso(torneo, final, tiebreak_order)
    except Exception as e:
        print(_("Errore durante l'ordinamento dei giocatori per la classifica: {error}").format(error=e))
        traceback.print_exc()
        players_sorted = players
    if not concluso:
        posizioni = {p.get("id"): p.get("display_rank", "?") for p in players}

    out = io.StringIO()
    out.write(testata_della_classifica(torneo))
    girone = e_un_girone(torneo)
    if girone:
        out.write(_("Sistema di Abbinamento: {tipologia}, con le tabelle di Berger\n").format(tipologia=nome_della_tipologia(tipologia(torneo))))
    else:
        out.write(_("Sistema di Abbinamento: Svizzero Olandese (via bbpPairings)\n"))

    # Lista ordinata per importanza dei criteri di spareggio attivi negli headers
    tiebreak_order_display = tiebreak_order

    # Genera la stringa dei nomi dei criteri per il report
    criteri_display = []
    for entry in tiebreak_order_display:
        if isinstance(entry, dict):
            criteri_display.append(
                get_criterion_display_name(entry.get("key", ""), entry.get("modifiers"))
            )
        elif isinstance(entry, str):
            # Retrocompatibilità vecchie chiavi stringa
            criteri_nomi_legacy = {
                "points": _("Punti"),
                "withdrawn": _("Ritirato"),
                "buchholz_cut1": _("Buchholz Cut-1"),
                "buchholz": _("Buchholz Totale"),
                "aro": _("ARO"),
                "initial_elo": _("Elo Iniziale"),
                "sonneborn_berger": _("Sonneborn-Berger"),
                "direct_encounter": _("Scontro Diretto"),
                "played_rounds_rep": _("REP (Turni Giocati)"),
                "number_of_wins": _("Vittorie"),
                "number_of_blacks": _("Neri"),
                "cumulative": _("Cumulativo"),
            }
            criteri_display.append(criteri_nomi_legacy.get(entry, entry))
    out.write(
        _("Criteri di Spareggio: {tiebreaks}\n").format(
            tiebreaks=", ".join(criteri_display)
        )
    )

    out.write(data_del_report())

    out.write(f"{status_line}\n")

    # --- HEADER TABELLA DINAMICO ---
    # Le colonne sono quelle delle righe qui sotto: posizione in 11
    # caratteri, titolo in 3, nome in 27, Elo in 6 e punti in 5 (issue 99).
    header_table = _("Pos. (Tab)  Tit Cognome, Nome               [ Elo] Punti")

    # I criteri che hanno una colonna loro: punti, ritiro ed Elo iniziale
    # stanno gia' nella parte fissa della riga.
    dynamic_cols = [crit for crit in tiebreak_order_display if _ha_una_colonna(crit)]

    headers_list = []
    per_gruppi = si_ordina_per_gruppi(torneo, dynamic_cols)
    if per_gruppi:
        colonna = _colonna_del_girone if girone else _colonna_dello_svizzero
        intestazioni = intestazioni_delle_colonne(dynamic_cols)
        spareggi = {} if concluso else spareggi_per_gruppi(torneo, dynamic_cols)
        headers_list = [colonna(crit["key"], hdr, None)[0] for crit, hdr in zip(dynamic_cols, intestazioni, strict=True)]
    for crit in () if per_gruppi else dynamic_cols:
        intestazione = _intestazione_di_colonna(crit, torneo)
        if intestazione:
            headers_list.append(intestazione)

    if headers_list:
        header_table += " " + " ".join(headers_list)

    if show_ratings:
        header_table += " " + _("Perf") + " " + _("Elo Var.")

    out.write(header_table + "\n")

    # I valori che un torneo concluso non ha salvato, per la riga in fondo.
    valori_mancanti = 0
    for player in players_sorted:
        p_id = player.get("id")
        rank_to_show = posizioni.get(p_id, "?")
        ritirato = player.get("withdrawn", False)

        starting_rank = seeding_map.get(p_id, 0)
        delta_str = ""
        if isinstance(rank_to_show, (int, float)):
            delta = starting_rank - int(rank_to_show)
            delta_str = f"({delta:+})"
            rank_display_str = f"{int(rank_to_show):>3} {delta_str:<7}"
        else:
            posizione = _("RIT") if rank_to_show == "RIT" else str(rank_to_show)
            rank_display_str = f"{posizione:>3} {' ':<7}"

        fide_title = str(player.get("fide_title", "")).strip().upper()
        # Un nome vuoto resta vuoto, come nella finestra e nei dettagli.
        player_name_str = f"{player.get('last_name', _('N/D'))}, {player.get('first_name', _('N/D'))}"

        title_display_str = f"{fide_title:<3}"
        name_display_str = f"{player_name_str:<27.27}"
        # Con elo_intero_da_scrivere, dalla correzione della issue 83: intero
        # come prima, anche con i decimali, che la colonna resti allineata,
        # e [   ?] per un Elo null, come nei file dei dettagli.
        elo_ini_str = f"[{elo_intero_da_scrivere(player.get('initial_elo')):>4}]"

        # Costruzione dinamica della riga dati
        pts_val = float(player.get("points", 0.0))
        line = f"{rank_display_str} {title_display_str} {name_display_str} {elo_ini_str} {pts_val:5.1f}"

        vals_list = []
        if per_gruppi:
            for crit, intestazione in zip(dynamic_cols, intestazioni, strict=True):
                valore = None
                if not ritirato:
                    # A torneo concluso i valori salvati alla finalizzazione.
                    valore = _valore_salvato(player, crit, intestazione)[1] if concluso else spareggi[p_id][intestazione]
                    if valore is None and not girone:
                        # Fino alla 12.0.0 uno svizzero salvava una volta sola
                        # un criterio che tornava uguale, e lo mostrava in
                        # tutte e due le colonne.
                        valore = _valore_salvato(player, crit)[1]
                    valori_mancanti += valore is None
                vals_list.append(colonna(crit["key"], intestazione, valore)[1])
        for crit in () if per_gruppi else dynamic_cols:
            if not concluso:
                col_res = get_column_data(crit, player, torneo)
                if col_res:
                    vals_list.append(col_res[1])
                continue
            # Torneo concluso: il valore salvato alla finalizzazione.
            intestazione = _intestazione_di_colonna(crit, torneo)
            if not intestazione:
                continue
            chiave = crit.get("key", "") if isinstance(crit, dict) else ""
            trovato, valore = (False, None) if ritirato else _valore_salvato(player, crit)
            if not trovato and not ritirato:
                valori_mancanti += 1
            vals_list.append(_valore_di_colonna(chiave, intestazione, valore))

        if vals_list:
            line += " " + " ".join(vals_list)

        if show_ratings:
            elo_change_val = player.get("elo_change")
            # Largo come i numeri anche nelle lingue che lo dicono piu' corto.
            mancante = _("n.d.").rjust(4)
            elo_change_str = (
                f"{int(elo_change_val):+4d}"
                if elo_change_val is not None
                else mancante
            )
            if ritirato:
                # Il ritirato non ha performance, ma dalla 10.19.5 ha la
                # variazione Elo delle partite giocate prima del ritiro
                # (issue 73). Nei tornei finalizzati fino alla 10.19.0 non
                # l'ha, e la colonna dice n.d. senza la riga in fondo.
                perf_str = mancante
            else:
                perf_val = player.get("performance_rating")
                perf_str = f"{int(perf_val):4d}" if perf_val is not None else mancante
                if concluso:
                    valori_mancanti += (perf_val is None) + (elo_change_val is None)
            line += f" {perf_str} {elo_change_str}"

        if ritirato:
            line = f"{line.ljust(90)} [{_('RITIRATO')}]"

        out.write(line + "\n")

    fuori = fuori_classifica(torneo)
    if fuori:
        out.write(
            "\n"
            + _(
                "Ritirati fuori classifica, con meno della metà delle partite giocate: {players}. Le partite con loro non danno punti e non entrano negli spareggi; quelle giocate valgono per l'Elo."
            ).format(players=", ".join(f"{p.get('last_name', '')} {p.get('first_name', '')}".strip() for p in players if p.get("id") in fuori))
            + "\n"
        )
    if posizioni_dallo_storico_usate:
        out.write(
            "\n"
            + _(
                "Le posizioni di questo torneo concluso non erano salvate nel suo file: sono il piazzamento che la finalizzazione ha scritto allora nello storico dei giocatori, nel database dei giocatori."
            )
            + "\n"
        )
    if posizioni_dai_valori_salvati:
        out.write(
            "\n"
            + _(
                "Le posizioni di questo torneo concluso non erano salvate alla finalizzazione: sono ricavate dai punti e dagli spareggi salvati allora, nell'ordine dei criteri di spareggio."
            )
            + "\n"
        )
    if posizioni_calcolate_oggi:
        out.write(
            "\n"
            + _(
                "Le posizioni di questo torneo concluso non erano salvate alla finalizzazione: sono calcolate con le regole di oggi."
            )
            + "\n"
        )
    if diverse_dallo_storico:
        elenco = ", ".join(
            _("{name} {rank} invece di {history_rank}").format(
                name=f"{p.get('last_name', '')} {p.get('first_name', '')}".strip(),
                rank=posizione,
                history_rank=nello_storico,
            )
            for p, posizione, nello_storico in diverse_dallo_storico
        )
        if len(diverse_dallo_storico) == 1:
            frase = _(
                "Per un giocatore la posizione è diversa dal piazzamento che la finalizzazione ha scritto allora nel suo storico, nel database dei giocatori: {players}."
            ).format(players=elenco)
        else:
            frase = _(
                "Per {count} giocatori la posizione è diversa dal piazzamento che la finalizzazione ha scritto allora nel loro storico, nel database dei giocatori: {players}."
            ).format(count=len(diverse_dallo_storico), players=elenco)
        out.write("\n" + frase + "\n")
    if valori_mancanti:
        out.write(
            "\n"
            + _(
                "I valori n.d. dei giocatori non ritirati non erano salvati alla finalizzazione di questo torneo: la classifica di un torneo concluso non li ricalcola con le regole di oggi."
            )
            + "\n"
        )
    if database_illeggibile and show_ratings:
        out.write(
            "\n"
            + _(
                "La colonna Elo Var. si legge n.d. perché il database dei giocatori non si è potuto leggere: senza le schede dei giocatori il fattore K della finalizzazione non si conosce."
            )
            + "\n"
        )

    if con_tabellone and e_un_girone(torneo) and torneo.get("rounds"):
        from tabellone import testo_del_tabellone

        out.write("\n" + testo_del_tabellone(torneo) + "\n")

    out.write(f"\n\nTornello ({VERSIONE})\n")
    return out.getvalue()


def save_standings_text(torneo, final=False):
    """
    Salva/Sovrascrive la classifica (parziale o finale) in un unico file TXT.
    Quello di un girone ha in coda il tabellone e le statistiche.
    """
    players = torneo.get("players", [])
    if not players:
        print(_("Attenzione: Nessun giocatore per generare la classifica."))
        return

    tournament_name_file = torneo.get("name", "Torneo_Senza_Nome")
    sanitized_name_file = sanitize_filename(tournament_name_file)
    filename = _("Tornello - {name} - Classifica.txt").format(name=sanitized_name_file)
    filename = _nella_cartella_dei_report(torneo, filename)

    try:
        text = get_standings_text(torneo, final, con_tabellone=True)
        with open(filename, "w", encoding="utf-8-sig") as f:
            f.write(text)
        print(
            _("File classifica '{filename}' salvato/sovrascritto.").format(
                filename=filename
            )
        )
    except OSError as e:
        print(
            _(
                "Errore durante il salvataggio del file classifica '{filename}': {error}"
            ).format(filename=filename, error=e)
        )
    except Exception as general_e:
        print(_("Errore inatteso durante save_standings_text: {error}").format(error=general_e))
        traceback.print_exc()


def display_status(torneo):
    """Mostra lo stato attuale del torneo."""
    print(_("Stato del torneo"))
    print(_("Nome: {name}").format(name=torneo.get("name", "N/D")))
    start_d_str = torneo.get("start_date")
    end_d_str = torneo.get("end_date")
    print(
        _("Periodo: {start} - {end}").format(
            start=format_date_locale(start_d_str), end=format_date_locale(end_d_str)
        )
    )
    current_r = torneo.get("current_round", "?")
    total_r = torneo.get("total_rounds", "?")
    print(
        _("Turno Corrente: {current} / {total}").format(
            current=current_r, total=total_r
        )
    )
    datetime.now()
    # Mostra date turno corrente
    round_dates_list = torneo.get("round_dates", [])
    current_round_dates = next(
        (rd for rd in round_dates_list if rd.get("round") == current_r), None
    )
    if current_round_dates:
        r_start_str = current_round_dates.get("start_date")
        r_end_str = current_round_dates.get("end_date")
        print(
            _("Periodo Turno {round_num}: {start} - {end}").format(
                round_num=current_r,
                start=format_date_locale(r_start_str),
                end=format_date_locale(r_end_str),
            )
        )
        try:
            # Calcola giorni rimanenti per il turno
            time_left_round = calcola_tempo_rimanente(r_end_str)
            if time_left_round:
                if time_left_round.total_seconds() < 0:
                    print(
                        _(" -> Termine turno superato da {days} giorni.").format(
                            days=abs(time_left_round.days)
                        )
                    )
                else:
                    days_left_round = time_left_round.days
                    if days_left_round == 0 and time_left_round.total_seconds() > 0:
                        print(_(" -> Ultimo giorno per completare il turno."))
                    elif days_left_round > 0:
                        print(
                            _(" -> Giorni rimanenti per il turno: {days}").format(
                                days=days_left_round
                            )
                        )
        except (ValueError, TypeError):
            # Ignora errore se le date non sono valide
            pass
    # Mostra giorni rimanenti alla fine del torneo
    try:
        time_left_tournament = calcola_tempo_rimanente(end_d_str)
        if time_left_tournament:
            if time_left_tournament.total_seconds() < 0:
                print(_("Termine torneo superato."))
            else:
                days_left_tournament = time_left_tournament.days
                if (
                    days_left_tournament == 0
                    and time_left_tournament.total_seconds() > 0
                ):
                    print("Ultimo giorno del torneo.")
                elif days_left_tournament > 0:
                    print(
                        _("Giorni rimanenti alla fine del torneo: {days}").format(
                            days=days_left_tournament
                        )
                    )
        else:
            raise ValueError()
    except (ValueError, TypeError):
        print(
            _(
                "Data fine torneo ('{date}') non valida per calcolo giorni rimanenti."
            ).format(date=format_date_locale(end_d_str))
        )
    # Conta partite pendenti nel turno corrente
    pending_match_count = 0
    found_current_round_data = False
    for r in torneo.get("rounds", []):
        if r.get("round") == current_r:
            found_current_round_data = True
            if "matches" in r:
                for m in r["matches"]:
                    # Pendente se non ha risultato e non è un BYE
                    if m.get("result") is None and m.get("black_player_id") is not None:
                        pending_match_count += 1
            break  # Trovato il round corrente, esci dal loop
    if found_current_round_data:
        if pending_match_count > 0:
            print(
                _(
                    "\nPartite da giocare/registrare per il Turno {round_num}: {count}"
                ).format(round_num=current_r, count=pending_match_count)
            )
            # La lista dettagliata verrà mostrata da update_match_result
        else:
            # Se il turno corrente è valido e non ci sono partite pendenti
            if current_r is not None and total_r is not None and current_r <= total_r:
                print(
                    _(
                        "\nTutte le partite del Turno {round_num} sono state registrate."
                    ).format(round_num=current_r)
                )
    # Caso: il torneo è finito (turno corrente > totale)
    elif current_r is not None and total_r is not None and current_r > total_r:
        print(_("\nIl torneo è concluso."))
    else:  # Caso: dati del turno corrente non trovati (potrebbe essere un errore)
        print(
            _("\nDati per il Turno {round_num} non trovati o turno non valido.").format(
                round_num=current_r
            )
        )


def save_suspended_tournament_summary(torneo_obj, filename_base):
    """Genera un file di testo riepilogativo per un torneo con creazione sospesa."""
    try:
        report_filename = f"{filename_base}_sospeso.txt"
        with open(report_filename, "w", encoding="utf-8") as f:
            f.write(
                _("Riepilogo del torneo in preparazione: {}\n").format(
                    torneo_obj.get("name", _("Senza Nome"))
                )
            )
            f.write(_("Luogo: {}\n").format(torneo_obj.get("site", _("N/D"))))
            f.write(
                _("Date: {} - {}\n").format(
                    torneo_obj.get("start_date", _("N/D")),
                    torneo_obj.get("end_date", _("N/D")),
                )
            )
            f.write(
                _("Turni previsti: {}\n").format(
                    torneo_obj.get("total_rounds", _("N/D"))
                )
            )
            # Dalla correzione della issue 86 il tempo si scrive come nella
            # domanda Controllo del Tempo, per esempio 90+30: fino alla
            # 10.19.79 usciva il dizionario interno, con le parentesi graffe.
            tempo = torneo_obj.get("time_control")
            if tempo and isinstance(tempo, dict):
                tempo = f"{tempo.get('minutes', 60)}+{tempo.get('increment', 0)}"
            f.write(
                _("Tempo di riflessione: {}\n\n").format(tempo or _("N/D"))
            )

            players = torneo_obj.get("players", [])
            f.write(_("Giocatori inseriti: {}\n").format(len(players)))
            if not players:
                f.write(_("Nessun giocatore inserito finora.\n"))
            else:
                for idx, p in enumerate(players, 1):
                    nome_cognome = (
                        f"{p.get('last_name', '')} {p.get('first_name', '')}".strip()
                    )
                    id_player = p.get("id", "")
                    # Intero, con elo_da_scrivere, dalla 10.19.63 (decisione
                    # di Gabriele del 9 novembre 2026): fino alla 10.19.62 i
                    # giocatori iscritti in una sessione di prima, che la
                    # console tiene in Player di models, avevano il punto
                    # zero, 1844.0, e quelli iscritti nella sessione no.
                    elo = elo_da_scrivere(p.get("initial_elo"))
                    f.write(
                        _("{idx:02d}. {name} (ID: {id}, Elo: {elo})\n").format(
                            idx=idx, name=nome_cognome, id=id_player, elo=elo
                        )
                    )
            f.write(f"\n\nTornello ({VERSIONE})\n")
        print(
            _("Riepilogo promemoria salvato in: '{report}'").format(
                report=report_filename
            )
        )
    except Exception as e:
        print(_("Errore nel salvataggio del riepilogo sospeso: {e}").format(e=e))


def generate_ics_content(torneo):
    """
    Genera il contenuto di un file iCalendar (.ics) con tutte le partite
    pianificate del torneo.

    Risponde con il contenuto e con l'elenco delle partite che non sono
    entrate, come coppie di turno e identificativo: una scacchiera che manca
    dal calendario va detta a chi esporta, non lasciata sparire.
    """
    partite_saltate = []
    rounds = torneo.get("rounds", [])
    name = torneo.get("name", "Torneo")
    t_id = torneo.get("tournament_id", "TEST")

    tc = torneo.get("time_control", {})
    if isinstance(tc, dict):
        minutes = tc.get("minutes", 60)
        inc = tc.get("increment", 0)
        # Supponiamo 60 mosse di durata media per calcolare la fine stimata
        game_duration = int(minutes * 2 + (inc * 60) / 60)
    else:
        game_duration = 180  # 3 ore di default

    from datetime import datetime, timedelta

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Tornello//Chess Tournament Calendar//IT",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]

    players_dict = torneo.get("players_dict", {})
    if not players_dict:
        players_dict = {p["id"]: p for p in torneo.get("players", [])}

    for r in rounds:
        r_num = r.get("round", 1)
        matches = r.get("matches", [])
        # Il numero della scacchiera, come nell'albero e nel file dei
        # dettagli, lo da' numeri_delle_scacchiere.
        numeri = numeri_delle_scacchiere(r)
        for m in matches:
            if m.get("is_scheduled") and m.get("schedule_info"):
                sched = m["schedule_info"]
                date_str = sched.get("date")
                time_str = sched.get("time")
                if not date_str or not time_str:
                    continue

                w_id = m.get("white_player_id")
                b_id = m.get("black_player_id")
                w_p = players_dict.get(w_id, {})
                b_p = players_dict.get(b_id, {}) if b_id else None
                w_name = (
                    f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
                )
                b_name = (
                    f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
                    if b_p
                    else _("BYE")
                )

                try:
                    dt_start = datetime.strptime(
                        f"{date_str} {time_str}", "%Y-%m-%d %H:%M"
                    )
                    dt_end = dt_start + timedelta(minutes=game_duration)
                except ValueError:
                    # Le partite senza data sono gia' state scartate sopra: qui
                    # arriva solo chi la data ce l'ha ma scritta male.
                    partite_saltate.append((r_num, m.get("id")))
                    continue

                board_num = numeri.get(m.get("id"), 1)
                uid = f"Tornello_{t_id}_R{r_num}_M{m.get('id', 0)}@tornello"
                summary = _("Turno {turno} - Scacchiera {scacchiera}: {bianco} vs {nero}").format(
                    turno=r_num, scacchiera=board_num, bianco=w_name, nero=b_name
                )

                arbiter = o_nd(sched.get("arbiter") or torneo.get("chief_arbiter"))
                channel = o_nd(sched.get("channel"))

                description = _("Torneo: {torneo}\nTurno: {turno}\nScacchiera: {scacchiera}\nArbitro: {arbitro}").format(
                    torneo=name, turno=r_num, scacchiera=board_num, arbitro=arbiter
                )
                if r.get("team_matches") is not None:
                    from report_squadre import testi_del_calendario

                    summary, description = testi_del_calendario(torneo, r, m, arbiter)
                # In un file .ics l'a capo dentro un testo si scrive \n.
                description = description.replace("\n", "\\n")

                lines.extend(
                    [
                        "BEGIN:VEVENT",
                        f"UID:{uid}",
                        f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%S')}",
                        f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%S')}",
                        f"SUMMARY:{summary}",
                        f"DESCRIPTION:{description}",
                        f"LOCATION:{channel}",
                        "END:VEVENT",
                    ]
                )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", partite_saltate
