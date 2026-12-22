import io
import json
import os
import traceback
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

import requests

from config import (
    DATE_FORMAT_ISO,
    DEFAULT_ELO,
    FIDE_DB_LOCAL_FILE,
    FIDE_XML_DOWNLOAD_URL,
    PLAYER_DB_FILE,
    PLAYER_DB_TXT_FILE,
    user_data_path,
)
from fide_db import (
    bulk_insert_players,
    cleanup_legacy_json,
    create_fide_db,
    fide_db_exists,
    get_player_by_fide_id,
    get_player_count,
    search_players_by_name,
)
from stats import get_k_factor
from utils import (
    elo_da_scrivere,
    enter_escape,
    format_date_locale,
    format_rank_ordinal,
    o_nd,
    scrivi_json_atomico,
)


def _scrivi_log_errore(messaggio):
    """
    Registra su file un errore che altrimenti resterebbe solo in console, dove
    su un eseguibile senza finestra di console o su una console che scorre
    sparisce senza che nessuno possa piu' leggerlo.
    """
    try:
        percorso = user_data_path("error.log")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(percorso, "a", encoding="utf-8") as f:
            f.write(f"\n{messaggio}, {timestamp}\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


def _cerca_giocatore_nel_db_fide(search_term):
    """
    Cerca un giocatore nel DB FIDE locale per nome/cognome o ID FIDE.
    Restituisce una lista di record corrispondenti.
    Utilizza il database SQLite locale tramite il modulo fide_db.
    """
    if not fide_db_exists():
        return []

    search_term = search_term.strip()
    if not search_term:
        return []

    # Ricerca per ID FIDE esatto
    if search_term.isdigit():
        player = get_player_by_fide_id(search_term)
        return [player] if player else []

    # Ricerca testuale tramite FTS5
    from fide_db import search_players

    return search_players(search_term, limit=50)


def valore_di_prima(scheda, campo):
    """Il valore di un campo della scheda prima della sincronizzazione, come
    lo mostrano la console e la finestra accanto a quello nuovo: un Elo
    intero, con elo_da_scrivere, e N/D quando manca, e' null o e' vuoto. Dalla
    correzione della issue 80: fino alla 10.20.0 la console scriveva da '0.0'
    a '1650' e da 'None' a '20', e la finestra None -> 1990-01-01."""
    valore = scheda.get(campo, _("N/D"))
    if "elo" in campo:
        return elo_da_scrivere(valore)
    return _("N/D") if valore is None or valore == "" else valore


def sincronizza_db_personale():
    """
    Carica il DB FIDE locale e il DB personale, li confronta, e propone
    aggiornamenti e associazioni di ID FIDE. Mostra un sommario e permette
    di applicare tutto in blocco o valutare singolarmente.
    """
    if not fide_db_exists():
        print(
            _("ERRORE: Database FIDE locale '{}' non trovato.").format(
                FIDE_DB_LOCAL_FILE
            )
        )
        print(_("Esegui prima la funzione di aggiornamento del DB FIDE."))
        return
    print(_("Avvio Sincronizzazione Database Personale con Database FIDE Locale"))
    player_count = get_player_count()
    print(_("Database FIDE locale disponibile con {} giocatori.").format(player_count))
    players_db = load_players_db()
    # Un database che non si legge non e' vuoto: lo si dice (10.13.15).
    if database_non_letto(players_db):
        print(messaggio_database_non_letto(players_db))
        return
    if not players_db:
        print(
            _(
                "Il tuo database personale dei giocatori è vuoto. Nessuna sincronizzazione da effettuare."
            )
        )
        return

    print(_("Analisi dei giocatori nel tuo database personale..."))

    all_potential_changes = []
    stats = {
        "id_associations": 0,
        "elo_updates": 0,
        "birth_date_updates": 0,
        "title_updates": 0,
        "k_factor_updates": 0,
    }

    # FASE 1: Colleziona le modifiche in silenzio
    for player_id, local_player in players_db.items():
        fide_id_str = local_player.get("fide_id_num_str", "0")
        fide_record = None
        new_fide_id = None
        is_ambiguous = False
        matches = []

        if fide_id_str and fide_id_str != "0":
            fide_record = get_player_by_fide_id(fide_id_str)
        else:  # Cerca per nome/cognome
            p_first_name = local_player.get("first_name", "")
            p_last_name = local_player.get("last_name", "")

            if p_first_name and p_last_name:
                matches = search_players_by_name(p_first_name, p_last_name)

                if len(matches) == 1:
                    new_fide_id = str(matches[0]["id_fide"])
                    fide_record = matches[0]
                elif len(matches) > 1:
                    is_ambiguous = True

        updates = {}
        if fide_record:
            # Elo Standard
            fide_elo = fide_record.get("elo_standard", 0)
            if fide_elo > 0 and fide_elo != local_player.get("current_elo"):
                updates["current_elo"] = fide_elo
                stats["elo_updates"] += 1

            # Titolo FIDE
            fide_title = fide_record.get("title", "")
            if fide_title and not local_player.get("fide_title"):
                updates["fide_title"] = fide_title
                stats["title_updates"] += 1

            # K-Factor
            fide_k = fide_record.get("k_factor")
            if fide_k is not None and fide_k != local_player.get("fide_k_factor"):
                updates["fide_k_factor"] = fide_k
                stats["k_factor_updates"] += 1

            # Anno Nascita
            fide_birth_year = fide_record.get("birth_year")
            if fide_birth_year and not local_player.get("birth_date"):
                updates["birth_date"] = f"{fide_birth_year}-01-01"
                stats["birth_date_updates"] += 1

            # Nuovi campi FIDE
            fide_fields_to_sync = [
                ("elo_rapid", "elo_rapid"),
                ("elo_blitz", "elo_blitz"),
                ("games", "fide_standard_games"),
                ("rapid_games", "fide_rapid_games"),
                ("rapid_k", "fide_rapid_k"),
                ("blitz_games", "fide_blitz_games"),
                ("blitz_k", "fide_blitz_k"),
                ("w_title", "w_title"),
                ("o_title", "o_title"),
                ("foa_title", "foa_title"),
                ("flag", "flag"),
            ]
            for fide_key, local_key in fide_fields_to_sync:
                fide_val = fide_record.get(fide_key)
                if (
                    fide_val is not None
                    and fide_val != ""
                    and fide_val != local_player.get(local_key)
                ):
                    if "elo" in fide_key and fide_val == 0:
                        continue
                    updates[local_key] = fide_val
                    stats["other_updates"] = stats.get("other_updates", 0) + 1

        if new_fide_id:
            stats["id_associations"] += 1

        if new_fide_id or updates or is_ambiguous:
            all_potential_changes.append(
                {
                    "player_id": player_id,
                    "current_data": local_player,
                    "new_fide_id": new_fide_id,
                    "updates": updates,
                    "is_ambiguous": is_ambiguous,
                    "matches": matches,
                }
            )

    # FASE 2: Riepilogo
    if not all_potential_changes:
        print(
            _(
                "\nAnalisi completata. Il tuo database personale è già perfettamente sincronizzato!"
            )
        )
        return

    print(_("Sommario Aggiornamenti Disponibili"))
    if stats["id_associations"] > 0:
        print(
            _(" - {num} nuovi ID FIDE da associare").format(
                num=stats["id_associations"]
            )
        )
    if stats["elo_updates"] > 0:
        print(_(" - {num} aggiornamenti Elo").format(num=stats["elo_updates"]))
    if stats["birth_date_updates"] > 0:
        print(
            _(" - {num} aggiornamenti anno di nascita").format(
                num=stats["birth_date_updates"]
            )
        )
    if stats["title_updates"] > 0:
        print(
            _(" - {num} aggiornamenti titoli FIDE").format(num=stats["title_updates"])
        )
    if stats["k_factor_updates"] > 0:
        print(
            _(" - {num} aggiornamenti K-Factor").format(num=stats["k_factor_updates"])
        )

    ambiguous_count = sum(1 for c in all_potential_changes if c["is_ambiguous"])
    if ambiguous_count > 0:
        print(
            _(
                " - {num} giocatori con omonimi multipli (richiedono risoluzione manuale)"
            ).format(num=ambiguous_count)
        )

    # Scelta Modalità (ESCAPE = Tutto, INVIO = Passo-passo)
    print(_("Premi ESCAPE per aggiornare in massa tutti i giocatori in automatico."))
    print(
        _(
            "Premi INVIO per confermare manualmente l'aggiornamento per ogni singolo giocatore."
        )
    )

    step_by_step = enter_escape(
        _(
            "Scegli la modalità (INVIO = Conferma singola | ESCAPE = Aggiorna in massa): "
        )
    )

    changes_applied = False

    # FASE 3: Applicazione
    for change in all_potential_changes:
        player_id = change["player_id"]
        player = change["current_data"]
        new_fide_id = change["new_fide_id"]
        updates = change["updates"]
        is_ambiguous = change["is_ambiguous"]
        matches = change["matches"]

        if not step_by_step:
            # Modalità "Applica Tutti"
            if is_ambiguous:
                print(
                    _(
                        "\nGiocatore: {} {} (ID Locale: {}) ha {} omonimi nel DB FIDE. Risoluzione manuale richiesta."
                    ).format(
                        player.get("first_name"),
                        player.get("last_name"),
                        player.get("id"),
                        len(matches),
                    )
                )
                for i, match in enumerate(matches):
                    print(
                        _(
                            " {}. FIDE ID: {}, FED: {}, Elo: {}, Anno Nascita: {}"
                        ).format(
                            i + 1,
                            match["id_fide"],
                            match["federation"],
                            match["elo_standard"],
                            match.get("birth_year") or _("N/D"),
                        )
                    )
                print(_("   0. Nessuno di questi"))
                choice = input(_("   Scelta (0-{}): ").format(len(matches))).strip()
                if choice.isdigit() and 1 <= int(choice) <= len(matches):
                    chosen_match = matches[int(choice) - 1]
                    new_fide_id = str(chosen_match["id_fide"])
                    fide_elo = chosen_match.get("elo_standard", 0)
                    if fide_elo > 0 and fide_elo != player.get("current_elo"):
                        updates["current_elo"] = fide_elo
                    fide_title = chosen_match.get("title", "")
                    if fide_title and not player.get("fide_title"):
                        updates["fide_title"] = fide_title
                    fide_k = chosen_match.get("k_factor")
                    if fide_k is not None and fide_k != player.get("fide_k_factor"):
                        updates["fide_k_factor"] = fide_k
                    fide_birth_year = chosen_match.get("birth_year")
                    if fide_birth_year and not player.get("birth_date"):
                        updates["birth_date"] = f"{fide_birth_year}-01-01"

                    # Nuovi campi FIDE
                    # Il secondo elemento di ogni coppia e' il nome di campo
                    # usato ovunque nel database locale, lo stesso scritto da
                    # crea_nuovo_giocatore_nel_db: prima non coincideva, e le
                    # associazioni finivano su chiavi mai lette da nessun'altra
                    # parte del programma.
                    fide_fields_to_sync = [
                        ("elo_rapid", "elo_rapid"),
                        ("elo_blitz", "elo_blitz"),
                        ("games", "fide_standard_games"),
                        ("rapid_games", "fide_rapid_games"),
                        ("rapid_k", "fide_rapid_k"),
                        ("blitz_games", "fide_blitz_games"),
                        ("blitz_k", "fide_blitz_k"),
                        ("w_title", "w_title"),
                        ("o_title", "o_title"),
                        ("foa_title", "foa_title"),
                        ("flag", "flag"),
                    ]
                    for fide_key, local_key in fide_fields_to_sync:
                        fide_val = chosen_match.get(fide_key)
                        if (
                            fide_val is not None
                            and fide_val != ""
                            and fide_val != player.get(local_key)
                        ):
                            if "elo" in fide_key and fide_val == 0:
                                continue
                            updates[local_key] = fide_val
                else:
                    print(_("   Saltato."))
                    continue

            # Applica in silenzio (salvo i log base)
            player_record_to_update = players_db[player_id]
            if new_fide_id:
                player_record_to_update["fide_id_num_str"] = new_fide_id
            if updates:
                player_record_to_update.update(updates)
            changes_applied = True

        else:
            # Modalità "Passo-passo"
            print(
                _("Modifiche per: {} {} (ID: {})").format(
                    player.get("first_name"), player.get("last_name"), player.get("id")
                )
            )

            if is_ambiguous:
                print(_("Trovati {} omonimi nel DB FIDE.").format(len(matches)))
                for i, match in enumerate(matches):
                    print(
                        _(
                            " {}. FIDE ID: {}, FED: {}, Elo: {}, Anno Nascita: {}"
                        ).format(
                            i + 1,
                            match["id_fide"],
                            match["federation"],
                            match["elo_standard"],
                            match.get("birth_year") or _("N/D"),
                        )
                    )
                print(_("   0. Nessuno di questi"))
                choice = input(_("   Scelta (0-{}): ").format(len(matches))).strip()
                if choice.isdigit() and 1 <= int(choice) <= len(matches):
                    chosen_match = matches[int(choice) - 1]
                    new_fide_id = str(chosen_match["id_fide"])
                    fide_elo = chosen_match.get("elo_standard", 0)
                    if fide_elo > 0 and fide_elo != player.get("current_elo"):
                        updates["current_elo"] = fide_elo
                    fide_title = chosen_match.get("title", "")
                    if fide_title and not player.get("fide_title"):
                        updates["fide_title"] = fide_title
                    fide_k = chosen_match.get("k_factor")
                    if fide_k is not None and fide_k != player.get("fide_k_factor"):
                        updates["fide_k_factor"] = fide_k
                    fide_birth_year = chosen_match.get("birth_year")
                    if fide_birth_year and not player.get("birth_date"):
                        updates["birth_date"] = f"{fide_birth_year}-01-01"

                    # Nuovi campi FIDE
                    # Il secondo elemento di ogni coppia e' il nome di campo
                    # usato ovunque nel database locale, lo stesso scritto da
                    # crea_nuovo_giocatore_nel_db: prima non coincideva, e le
                    # associazioni finivano su chiavi mai lette da nessun'altra
                    # parte del programma.
                    fide_fields_to_sync = [
                        ("elo_rapid", "elo_rapid"),
                        ("elo_blitz", "elo_blitz"),
                        ("games", "fide_standard_games"),
                        ("rapid_games", "fide_rapid_games"),
                        ("rapid_k", "fide_rapid_k"),
                        ("blitz_games", "fide_blitz_games"),
                        ("blitz_k", "fide_blitz_k"),
                        ("w_title", "w_title"),
                        ("o_title", "o_title"),
                        ("foa_title", "foa_title"),
                        ("flag", "flag"),
                    ]
                    for fide_key, local_key in fide_fields_to_sync:
                        fide_val = chosen_match.get(fide_key)
                        if (
                            fide_val is not None
                            and fide_val != ""
                            and fide_val != player.get(local_key)
                        ):
                            if "elo" in fide_key and fide_val == 0:
                                continue
                            updates[local_key] = fide_val
                else:
                    print(_("Saltato."))
                    continue

            if new_fide_id:
                print(_(" -> Associa nuovo ID FIDE: {}").format(new_fide_id))
            if updates:
                for key, value in updates.items():
                    print(
                        _(" -> Aggiorna {}: da '{}' a '{}'").format(
                            key.replace("_", " ").title(),
                            valore_di_prima(player, key),
                            value,
                        )
                    )

            if new_fide_id or updates:
                if enter_escape(
                    _("Applicare queste modifiche? (INVIO per Sì | ESCAPE per No): ")
                ):
                    player_record_to_update = players_db[player_id]
                    if new_fide_id:
                        player_record_to_update["fide_id_num_str"] = new_fide_id
                    if updates:
                        player_record_to_update.update(updates)
                    changes_applied = True
                    print(_("Modifiche applicate."))
                else:
                    print(_("Modifiche saltate."))
    if changes_applied:
        save_players_db(players_db)
        print(_("\nSincronizzazione completata e database personale salvato!"))


class ProgressFileObject:
    """Wrapper per file-like object che segnala il progresso della lettura al callback."""

    def __init__(self, fileobj, callback, total_size):
        self.fileobj = fileobj
        self.callback = callback
        self.total_size = total_size
        self.bytes_read = 0

    def read(self, size=-1):
        data = self.fileobj.read(size)
        self.bytes_read += len(data)
        if self.callback:
            try:
                self.callback("processing", self.bytes_read, self.total_size)
            except Exception:
                pass
        return data

    def readline(self, limit=-1):
        data = self.fileobj.readline(limit)
        self.bytes_read += len(data)
        if self.callback:
            try:
                self.callback("processing", self.bytes_read, self.total_size)
            except Exception:
                pass
        return data

    def close(self):
        self.fileobj.close()


class AggiornamentoInterrotto(Exception):
    """L'aggiornamento del database FIDE e' stato fermato da chi lo aveva chiesto."""


def aggiorna_db_fide_locale(progress_callback=None, stats_output=None, interrompi=None):
    """
    Scarica l'ultimo rating list FIDE (XML), lo elabora e salva i dati
    in un database SQLite locale (fide_ratings.db).
    Supporta un callback per notificare il progresso di scaricamento e analisi
    e un dizionario per salvare le statistiche dell'operazione.
    interrompi, se indicato, e' un threading.Event: quando viene alzato il
    lavoro si ferma al primo blocco utile, il database temporaneo viene
    scartato e la funzione risponde come per un fallimento, con il motivo
    nelle statistiche. Serve alla finestra di avanzamento, che prima non aveva
    modo di fermare il thread e restava a ricevere aggiornamenti anche dopo
    essere stata distrutta.
    Restituisce True in caso di successo, False altrimenti.
    """
    import time

    def controlla_interruzione():
        if interrompi is not None and interrompi.is_set():
            raise AggiornamentoInterrotto()

    from fide_db import (
        discard_temp_db,
        get_player_count,
        promote_temp_db,
        temp_db_path,
    )

    old_count = get_player_count()
    start_download = time.time()
    # Il database nuovo viene costruito a parte e prende il posto di quello buono
    # solo a importazione riuscita: un errore a meta' non lascia l'utente senza dati.
    db_temporaneo = temp_db_path()
    discard_temp_db(db_temporaneo)

    try:
        print(
            _("Download del file ZIP FIDE da: {url}").format(url=FIDE_XML_DOWNLOAD_URL)
        )
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        zip_response = requests.get(
            FIDE_XML_DOWNLOAD_URL, headers=headers, timeout=(30, 600), stream=True
        )
        zip_response.raise_for_status()

        total_length = zip_response.headers.get("content-length")
        chunks = []

        if total_length is None:
            # Nessun content-length disponibile, scarica normalmente
            chunks.append(zip_response.content)
        else:
            total_bytes = int(total_length)
            bytes_downloaded = 0
            # Usa chunk da 256KB per uno scaricamento efficiente
            for chunk in zip_response.iter_content(chunk_size=256 * 1024):
                controlla_interruzione()
                if chunk:
                    chunks.append(chunk)
                    bytes_downloaded += len(chunk)
                    if progress_callback:
                        try:
                            progress_callback("download", bytes_downloaded, total_bytes)
                        except Exception:
                            pass

        download_duration = time.time() - start_download
        print(
            _(
                "Download completato in {duration:.2f}s. Apertura archivio ZIP in memoria..."
            ).format(duration=download_duration)
        )

        start_processing = time.time()
        zip_data = b"".join(chunks)

        with zipfile.ZipFile(io.BytesIO(zip_data)) as zf:
            xml_filename = next(
                (name for name in zf.namelist() if name.lower().endswith(".xml")), None
            )

            if not xml_filename:
                print(_("ERRORE: Nessun file .xml trovato nell'archivio ZIP."))
                return False

            xml_info = zf.getinfo(xml_filename)
            xml_size = xml_info.file_size

            print(
                _(
                    "Estrazione ed elaborazione del file XML: {filename} ({size_mb:.1f} MB)..."
                ).format(filename=xml_filename, size_mb=xml_size / (1024 * 1024))
            )

            # Crea il database SQLite vuoto, sul file temporaneo
            create_fide_db(db_temporaneo)

            raw_xml_file = zf.open(xml_filename)
            progress_xml_file = ProgressFileObject(
                raw_xml_file, progress_callback, xml_size
            )

            # Generatore che produce record giocatori dal file XML
            def parse_xml_players():
                context = ET.iterparse(progress_xml_file, events=("end",))
                parse_count = 0

                for _event, elem in context:
                    if elem.tag == "player":
                        fide_id_node = elem.find("fideid")
                        if fide_id_node is not None and fide_id_node.text:
                            fide_id_str = fide_id_node.text.strip()
                            name = (
                                elem.find("name").text
                                if elem.find("name") is not None
                                and elem.find("name").text
                                else ""
                            )

                            last_name_fide, first_name_fide = name, ""
                            if "," in name:
                                parts = name.split(",", 1)
                                last_name_fide = parts[0].strip()
                                first_name_fide = parts[1].strip()

                            def get_text(tag, default=""):
                                node = elem.find(tag)
                                return (
                                    node.text
                                    if node is not None and node.text
                                    else default
                                )

                            def get_int(tag, default=0):
                                text = get_text(tag, "")
                                return (
                                    int(text) if text.lstrip("-").isdigit() else default
                                )

                            yield {
                                "fide_id": int(fide_id_str),
                                "first_name": first_name_fide,
                                "last_name": last_name_fide,
                                "federation": get_text("country"),
                                "sex": get_text("sex"),
                                "title": get_text("title"),
                                "w_title": get_text("w_title"),
                                "o_title": get_text("o_title"),
                                "foa_title": get_text("foa_title"),
                                "elo_standard": get_int("rating"),
                                "games": get_int("games"),
                                "k_factor": get_int("k", default=None),
                                "elo_rapid": get_int("rapid_rating"),
                                "rapid_games": get_int("rapid_games"),
                                "rapid_k": get_int("rapid_k", default=None),
                                "elo_blitz": get_int("blitz_rating"),
                                "blitz_games": get_int("blitz_games"),
                                "blitz_k": get_int("blitz_k", default=None),
                                "birth_year": get_int("birthday", default=None),
                                "flag": get_text("flag", default=None),
                            }
                            parse_count += 1
                            if parse_count % 5000 == 0:
                                controlla_interruzione()
                                time.sleep(0.001)

                        elem.clear()
                progress_xml_file.close()

            player_count = bulk_insert_players(
                parse_xml_players(), progress_callback=None, db_path=db_temporaneo
            )

            # Da qui in poi i dati nuovi sono completi: il database temporaneo puo'
            # prendere il posto di quello in uso.
            promote_temp_db(db_temporaneo)

            processing_duration = time.time() - start_processing
            new_count = get_player_count()

            if stats_output is not None:
                stats_output["old_count"] = old_count
                stats_output["new_count"] = new_count
                stats_output["saved_count"] = player_count
                stats_output["download_time"] = download_duration
                stats_output["processing_time"] = processing_duration

            print(
                _(
                    "Elaborazione completata. Trovati e salvati {count} giocatori FIDE."
                ).format(count=player_count)
            )

            # Elimina il vecchio file JSON se presente
            if cleanup_legacy_json():
                print(_("Vecchio file JSON FIDE rimosso."))

            print(_("Database FIDE locale 'fide_ratings.db' salvato con successo."))
            return True
    except AggiornamentoInterrotto:
        return _fallimento_aggiornamento(
            stats_output,
            db_temporaneo,
            _("Aggiornamento interrotto dall'utente."),
        )
    except requests.exceptions.Timeout:
        return _fallimento_aggiornamento(
            stats_output,
            db_temporaneo,
            _(
                "Il sito FIDE non ha risposto entro il tempo previsto. Riprova più tardi."
            ),
        )
    except requests.exceptions.RequestException as e_req:
        return _fallimento_aggiornamento(
            stats_output,
            db_temporaneo,
            _("Errore di rete durante lo scaricamento: {error}").format(error=e_req),
        )
    except Exception as e_main:
        traceback.print_exc()
        return _fallimento_aggiornamento(
            stats_output,
            db_temporaneo,
            _("Errore imprevisto durante l'elaborazione dei dati: {error}").format(
                error=e_main
            ),
        )


def _fallimento_aggiornamento(stats_output, db_temporaneo, messaggio):
    """
    Chiude un aggiornamento del database FIDE non riuscito: elimina il database
    temporaneo, lasciando intatto quello in uso, riporta il motivo a chi ha
    chiesto l'operazione e lo stampa anche in console.
    """
    from fide_db import discard_temp_db

    discard_temp_db(db_temporaneo)
    print(_("ERRORE: {message}").format(message=messaggio))
    if stats_output is not None:
        stats_output["error"] = messaggio
    return False


class DatabaseNonLetto(dict):
    """Il database dei giocatori quando il file c'e' ma non si e' potuto
    leggere: tenuto bloccato per un attimo da un altro programma, come
    Dropbox o l'antivirus, oppure rovinato. E' vuoto come un database che non
    c'e', cosi' chi lo riceve continua a funzionare, ma save_players_db
    rifiuta di scriverlo: il file sul disco verrebbe sostituito dalle sole
    schede aggiunte dopo, e tutti gli altri giocatori, con Elo, storici e
    medaglie, sparirebbero. errore e' il motivo della lettura non riuscita.
    Nato con la 10.13.15 e la 10.13.16: fino ad allora load_players_db
    restituiva un dizionario vuoto qualunque. La finalizzazione, che dalla
    10.13.16 crea nel database chi non trova, avrebbe scritto un database
    con i soli iscritti del torneo, e l'iscrizione dalla ricerca FIDE, dalla
    10.13.15, uno con il solo giocatore iscritto; lo stesso facevano gia'
    Nuovo Giocatore Da Zero e la consultazione del database FIDE (Ctrl+K)."""

    def __init__(self, errore=""):
        super().__init__()
        self.errore = str(errore)


def database_non_letto(players_db):
    """Vero se players_db e' il database dei giocatori che load_players_db
    non ha potuto leggere (DatabaseNonLetto): non si scrive, e chi lo
    riceve per modificarlo si ferma e lo dice."""
    return isinstance(players_db, DatabaseNonLetto)


def messaggio_database_non_letto(players_db):
    """La frase che dice all'utente che il database dei giocatori non si e'
    potuto leggere, con il motivo, e come rimediare."""
    return _(
        "Il database dei giocatori, {filename}, c'è ma non si è potuto leggere: {error}. Per non perdere i giocatori che contiene, Tornello non lo modifica. Se un altro programma lo tiene bloccato, per esempio Dropbox o l'antivirus, riprova più tardi; se il file è rovinato, ripristinalo dalla finestra Copie di sicurezza del menu File."
    ).format(
        filename=os.path.basename(PLAYER_DB_FILE),
        error=getattr(players_db, "errore", ""),
    )


def load_players_db():
    """Carica il database dei giocatori dal file JSON, eseguendo la migrazione se necessario.
    Un file che non c'e' vale un database vuoto. Un file che c'e' e non si
    legge, perche' bloccato o rovinato, vale un DatabaseNonLetto, vuoto
    anche lui, che pero' non si puo' salvare (10.13.15 e 10.13.16)."""
    if os.path.exists(PLAYER_DB_FILE):
        try:
            with open(PLAYER_DB_FILE, encoding="utf-8") as f:
                raw_data = json.load(f)

            # Rileva schema
            schema_version = 1
            if isinstance(raw_data, dict):
                schema_version = raw_data.get("schema_version", 1)
                db_list = raw_data.get("players", [])
            else:
                db_list = raw_data

            # Esegui migrazione a schema_version 2 se necessario
            needs_save = False
            if schema_version < 2 or isinstance(raw_data, list):
                print(
                    _(
                        "\nInfo: Rilevato database giocatori in formato obsoleto. Avvio migrazione a schema v2..."
                    )
                )
                needs_save = True

            for p in db_list:
                # Campi base v1
                medals_dict = p.setdefault("medals", {})
                medals_dict.setdefault("gold", 0)
                medals_dict.setdefault("silver", 0)
                medals_dict.setdefault("bronze", 0)
                medals_dict.setdefault("wood", 0)
                p.setdefault("tournaments_played", [])
                p.setdefault("fide_k_factor", None)

                # Nuovi campi v2 (Issue #14)
                p.setdefault("elo_club", 0.0)
                p.setdefault("elo_rapid", 0.0)
                p.setdefault("elo_blitz", 0.0)
                p.setdefault("fide_rapid_k", None)
                p.setdefault("fide_blitz_k", None)
                p.setdefault("fide_standard_games", 0)
                p.setdefault("fide_rapid_games", 0)
                p.setdefault("fide_blitz_games", 0)
                p.setdefault("w_title", "")
                p.setdefault("o_title", "")
                p.setdefault("foa_title", "")
                p.setdefault("flag", "")

            players_map = {p["id"]: p for p in db_list}

            if needs_save:
                save_players_db(players_map)
                print(_("Migrazione completata con successo."))

            return players_map
        # ValueError comprende il JSON rovinato e un file che non e' in
        # UTF-8. Fino alla 10.13.14 qui tornava un dizionario vuoto, e il
        # primo salvataggio avrebbe sostituito il file con un database nuovo:
        # adesso il file resta com'e', e chi voleva modificarlo lo dice.
        except (OSError, ValueError) as e:
            print(
                _(
                    "Errore durante il caricamento del DB giocatori ({filename}): {error}"
                ).format(filename=PLAYER_DB_FILE, error=e)
            )
            return DatabaseNonLetto(e)
    return {}


def save_players_db(players_db):
    """Salva il database dei giocatori nel file JSON e genera il file TXT.
    Risponde vero se il file JSON e' stato scritto; il TXT e' un riassunto
    che si rigenera, e un suo errore non conta. Fino alla 10.8.8 l'errore
    restava soltanto stampato, e la finalizzazione andava avanti come se gli
    Elo fossero arrivati nel database: archiviava il torneo e diceva i
    giocatori aggiornati quando non lo erano.
    Un database che load_players_db non ha potuto leggere non si scrive, e
    la risposta e' falso: il file sul disco ha giocatori che quello in
    memoria non conosce (10.13.15 e 10.13.16)."""
    if database_non_letto(players_db):
        print(messaggio_database_non_letto(players_db))
        return False
    try:
        data_to_save = {"schema_version": 2, "players": list(players_db.values())}
        # Scrittura atomica: il database contiene anagrafica, Elo, medaglie e
        # storico di tutti i giocatori, e non si potrebbe ricostruire. Rilievo C1.
        scrivi_json_atomico(PLAYER_DB_FILE, data_to_save)
    except OSError as e:
        print(
            _(
                "Errore durante il salvataggio del DB giocatori ({filename}): {error}"
            ).format(filename=PLAYER_DB_FILE, error=e)
        )
        return False
    except Exception as e:
        print(
            _("Errore imprevisto durante il salvataggio del DB: {error}").format(
                error=e
            )
        )
        return False
    save_players_db_txt(players_db)
    return True


def identita_del_torneo(dati):
    """Identificativo e data di inizio di un torneo, come li usa lo storico
    dei giocatori: un identificativo vuoto lascia il posto al nome.
    Nata in ui.py con la 10.8.8; sta qui dalla 10.10.0, perche' la usa anche
    lo storno del ripristino (copie_di_sicurezza.py)."""
    return (dati.get("tournament_id") or dati.get("name"), dati.get("start_date"))


def voce_di_questo_torneo(voce, identificativo, nome, inizio):
    """Vero se la voce dello storico di un giocatore e' quella del torneo con
    questo identificativo, nome e data di inizio.
    La data di inizio deve coincidere: due edizioni con lo stesso nome hanno
    lo stesso identificativo, perche' la finestra lo ricava dal nome. Una
    voce senza identificativo si riconosce dal nome: la console, fino alla
    10.8.7, scriveva nello storico l'identificativo vuoto dei tornei che non
    lo avevano, e senza questo confronto una seconda finalizzazione sommava
    di nuovo Elo, partite, voce e medaglia."""
    if voce.get("date_started") != inizio:
        return False
    identificativo_della_voce = voce.get("tournament_id")
    if identificativo_della_voce:
        return identificativo_della_voce == identificativo
    return voce.get("tournament_name") == nome


# La medaglia di ogni piazzamento, come la assegna la finalizzazione.
MEDAGLIE_DEI_PIAZZAMENTI = {1: "gold", 2: "silver", 3: "bronze", 4: "wood"}

# Le medaglie delle prime quattro squadre di un torneo a squadre, contate a
# parte da quelle individuali ma nello stesso dizionario, medals (issue 92).
# La chiave c'e' soltanto quando la medaglia c'e': le schede di chi non ne ha
# restano come sono, e load_players_db non le aggiunge.
MEDAGLIE_DI_SQUADRA = {posto: f"team_{medaglia}" for posto, medaglia in MEDAGLIE_DEI_PIAZZAMENTI.items()}


def togli_torneo_dallo_storico(scheda, indice):
    """Toglie dallo storico di un giocatore la voce in posizione indice, e
    con lei la medaglia che quel piazzamento gli aveva dato, mai sotto zero.
    Restituisce la voce tolta, oppure None se l'indice non c'e'.
    Nata nella finestra del database dei giocatori, che la usa per il tasto
    Canc sulle voci dello storico; dalla 10.10.0 la usa anche lo storno di un
    torneo riaperto da una copia di sicurezza (issue 39).
    La voce di un torneo a squadre non ha rank: la medaglia, se il giocatore
    l'ha avuta, e' in team_medal, e il suo contatore a zero se ne va
    (issue 92)."""
    storico = scheda.get("tournaments_played") or []
    if not 0 <= indice < len(storico):
        return None
    voce = storico.pop(indice)
    try:
        piazzamento = int(voce.get("rank"))
    except (ValueError, TypeError):
        piazzamento = None
    medaglia = MEDAGLIE_DEI_PIAZZAMENTI.get(piazzamento)
    if medaglia:
        medaglie = scheda.setdefault(
            "medals", {"gold": 0, "silver": 0, "bronze": 0, "wood": 0}
        )
        if medaglie.get(medaglia, 0) > 0:
            medaglie[medaglia] -= 1
    di_squadra = voce.get("team_medal")
    if di_squadra in MEDAGLIE_DI_SQUADRA.values():
        medaglie = scheda.get("medals") or {}
        if (medaglie.get(di_squadra) or 0) > 1:
            medaglie[di_squadra] -= 1
        else:
            medaglie.pop(di_squadra, None)
    return voce


def piazzamento_di_squadra(voce):
    """Il piazzamento di una voce dello storico di un torneo a squadre, che ha
    team, per esempio 1° su 4 squadre con Alfa. La usano il file TXT del
    database e Players_DB.py."""
    return _("{rank} su {total} squadre con {team}").format(
        rank=format_rank_ordinal(voce.get("team_rank")), total=voce.get("total_teams", "?"), team=voce.get("team")
    )


def storico_dal_piu_recente(storico):
    """Le voci dello storico dei tornei di un giocatore, dalla piu' recente
    alla piu' vecchia per la data di fine: una voce senza la data di fine va
    in fondo, come se fosse finita il primo gennaio 1900. Se una data di fine
    non e' nel formato AAAA-MM-GG, le voci restano nell'ordine in cui sono.
    La usano il file TXT del database e Players_DB.py, il programma a parte
    del database dei giocatori, nella scheda e nella modifica dello storico.
    Nata con la correzione della issue 87: da allora una data di fine null,
    o vuota, conta come una che manca. Players_DB.py la scrive null quando si
    aggiunge allo storico un torneo con INVIO alla data. Fino alla 10.19.73
    strptime riceveva None: la modifica dello storico fermava Players_DB.py
    con TypeError, senza il salvataggio finale, la sua scheda mostrava lo
    storico nell'ordine in cui era, e il file TXT si fermava a quel
    giocatore, con un errore."""
    try:
        return sorted(
            storico,
            key=lambda voce: datetime.strptime(
                voce.get("date_completed") or "1900-01-01", DATE_FORMAT_ISO
            ),
            reverse=True,
        )
    except (TypeError, ValueError):
        return list(storico)



def save_players_db_txt(players_db, percorso=None):
    """Genera un file TXT leggibile con lo stato del database giocatori,
    includendo partite giocate totali e K-Factor attuale.
    percorso e' il file da scrivere; senza, quello accanto al programma. Lo
    passa il ripristino del database, che riceve i suoi percorsi da chi lo
    chiama (10.10.0)."""
    destinazione = percorso or PLAYER_DB_TXT_FILE
    try:
        with open(
            destinazione, "w", encoding="utf-8-sig"
        ) as f:  # Usiamo utf-8-sig
            now = datetime.now()
            current_date_iso = now.strftime(
                DATE_FORMAT_ISO
            )  # Data corrente per calcolo K
            f.write(
                _("Report Database Giocatori Tornello - {date} {time}\n").format(
                    date=format_date_locale(now.date()), time=now.strftime("%H:%M:%S")
                )
            )
            sorted_players = sorted(
                players_db.values(),
                key=lambda p: (p.get("last_name", ""), p.get("first_name", "")),
            )
            if not sorted_players:
                f.write(_("Il database dei giocatori è vuoto.\n"))
                return
            for player in sorted_players:
                # Con o_nd dalla correzione della issue 84: fino alla 10.20.0
                # un null usciva None, per esempio K: None, perche'
                # load_players_db mette sempre la chiave.
                sesso = str(o_nd(player.get("sex"))).upper()
                federazione_giocatore = str(o_nd(player.get("federation"))).upper()
                fide_id_numerico = str(o_nd(player.get("fide_id_num_str")))
                titolo_fide = str(player.get("fide_title") or "").strip().upper()
                titolo_prefix = f"{titolo_fide} " if titolo_fide else ""
                player_id_display = o_nd(player.get("id"))
                # Un nome vuoto resta vuoto, come nella finestra.
                first_name_display = player.get("first_name", _("N/D"))
                last_name_display = player.get("last_name", _("N/D"))
                # I tre Elo interi, con elo_da_scrivere, dalla 10.19.64
                # (decisione di Gabriele del 9 novembre 2026): fino alla
                # 10.19.63 uscivano come li tiene il database, che ha l'Elo
                # rapid e l'Elo blitz quasi sempre con il punto zero, per
                # esempio Elo Rapid: 0.0.
                f.write(
                    f"ID: {player_id_display}, {titolo_prefix}{first_name_display} {last_name_display}\n"
                )

                extra_titles = [
                    player.get(t)
                    for t in ["w_title", "o_title", "foa_title"]
                    if player.get(t)
                ]
                extra_titles_str = (
                    _(", Titoli Extra: {titoli}").format(titoli=", ".join(extra_titles)) if extra_titles else ""
                )

                f.write(
                    _(
                        "\tSesso: {sesso}, Federazione: {federazione}, ID FIDE: {fide_id}, Flag: {flag}{extra}\n"
                    ).format(
                        sesso=sesso,
                        federazione=federazione_giocatore,
                        fide_id=fide_id_numerico,
                        flag=o_nd(player.get("flag")),
                        extra=extra_titles_str,
                    )
                )
                f.write(
                    _("\tElo Standard: {elo} (Partite FIDE: {partite})\n").format(
                        elo=elo_da_scrivere(player.get("current_elo", _("N/D"))),
                        partite=o_nd(player.get("fide_standard_games")),
                    )
                )
                for cadenza, nome_cadenza in (("rapid", _("Rapid")), ("blitz", _("Blitz"))):
                    f.write(
                        _("\tElo {cadenza}: {elo} (Partite FIDE: {partite}, K: {k})\n").format(
                            cadenza=nome_cadenza,
                            elo=elo_da_scrivere(player.get(f"elo_{cadenza}", _("N/D"))),
                            partite=o_nd(player.get(f"fide_{cadenza}_games")),
                            k=o_nd(player.get(f"fide_{cadenza}_k")),
                        )
                    )

                games_played_total = player.get("games_played", 0)
                # Dalla 10.20.3 (issue 74) la stima e' delle tre cadenze:
                # fino alla 10.20.2 diceva soltanto quella standard.
                current_k_factor = "{} (Rapid {}, Blitz {})".format(
                    *(get_k_factor(player, current_date_iso, cadenza) for cadenza in ("standard", "rapid", "blitz"))
                )
                registration_date_display = format_date_locale(
                    player.get("registration_date")
                )
                f.write(
                    _(
                        "\tPartite Valutate Totali: {games}, K-Factor Stimato: {k_factor}, Data Iscrizione DB: {reg_date}\n"
                    ).format(
                        games=games_played_total,
                        k_factor=current_k_factor,
                        reg_date=registration_date_display,
                    )
                )
                f.write(
                    _("\tData Nascita: {birth_date}\n").format(
                        birth_date=format_date_locale(player.get("birth_date"))
                    )
                )
                medals = player.get(
                    "medals", {"gold": 0, "silver": 0, "bronze": 0, "wood": 0}
                )
                # Prima del medagliere individuale, che finisce annunciando
                # lo storico, e soltanto a chi ne ha.
                if any(medals.get(chiave) for chiave in MEDAGLIE_DI_SQUADRA.values()):
                    f.write(
                        _("\tMedagliere di squadra: Oro: {gold}, Argento: {silver}, Bronzo: {bronze}, Legno: {wood}\n").format(
                            **{chiave.removeprefix("team_"): medals.get(chiave) or 0 for chiave in MEDAGLIE_DI_SQUADRA.values()}
                        )
                    )
                f.write(
                    _(
                        "\tMedagliere: Oro: {gold}, Argento: {silver}, Bronzo: {bronze}, Legno: {wood} in "
                    ).format(
                        gold=medals.get("gold", 0),
                        silver=medals.get("silver", 0),
                        bronze=medals.get("bronze", 0),
                        wood=medals.get("wood", 0),
                    )
                )
                tournaments = player.get("tournaments_played", [])
                f.write(_("({count}) tornei:\n").format(count=len(tournaments)))
                if tournaments:
                    # Con storico_dal_piu_recente dalla correzione della
                    # issue 87: una data di fine null non ferma piu' il file
                    # a questo giocatore.
                    tournaments_sorted = storico_dal_piu_recente(tournaments)
                    for t in tournaments_sorted:  # Non serve più l'indice 'i' separato
                        rank_val = t.get("rank", "?")
                        t_name = t.get("tournament_name", _("Nome Torneo Mancante"))
                        start_date_iso = t.get(
                            "date_started"
                        )  # Prende la nuova data ISO di inizio
                        end_date_iso = t.get("date_completed")  # Data di completamento
                        rank_formatted = format_rank_ordinal(
                            rank_val
                        )  # Usa la nuova funzione helper
                        start_date_formatted = format_date_locale(start_date_iso)
                        end_date_formatted = format_date_locale(end_date_iso)
                        if "team" in t:
                            history_line = _("{piazzamento} in {name} - {start} - {end}").format(
                                piazzamento=piazzamento_di_squadra(t),
                                name=t_name,
                                start=start_date_formatted,
                                end=end_date_formatted,
                            )
                            f.write(f"\t{history_line}\n")
                            continue
                        history_line = _(
                            "{rank} su {total} in {name} - {start} - {end}"
                        ).format(
                            rank=rank_formatted,
                            total=t.get("total_players", "?"),
                            name=t_name,
                            start=start_date_formatted,
                            end=end_date_formatted,
                        )
                        f.write(f"\t{history_line}\n")
                else:
                    f.write(_("\tNessuno\n"))
    except OSError as e:
        print(
            _(
                "Errore durante il salvataggio del file TXT del DB giocatori ({filename}): {error}"
            ).format(filename=destinazione, error=e)
        )
    except Exception as e:
        print(
            _("Errore imprevisto durante il salvataggio del TXT del DB: {}").format(e)
        )
        traceback.print_exc()
        # Il file JSON, l'unico che conta per i dati, e' gia' salvato a
        # questo punto: qui va solo il TXT leggibile. L'eccezione veniva
        # solo stampata in console, dove su un eseguibile senza console o
        # su una finestra che scorre sparisce senza lasciare traccia.
        _scrivi_log_errore(
            "Errore durante il salvataggio del TXT del database giocatori"
        )


def generate_player_id(first_name, last_name, players_db_dict):
    """Genera ID univoco per un giocatore, gestendo gli omonimi (es. BATGA001, BATGA002, ecc.)."""
    norm_first = first_name.strip().title()
    norm_last = last_name.strip().title()
    if not norm_first or not norm_last:
        return None
    last_initials = "".join(norm_last.split())[:3].upper().ljust(3, "X")
    first_initials = "".join(norm_first.split())[:2].upper().ljust(2, "X")
    base_id = f"{last_initials}{first_initials}"
    if not base_id or base_id == "XXXXX":
        base_id = "GIOCX"
    count = 1
    new_id = f"{base_id}{count:03d}"
    max_attempts = 1000
    current_attempt = 0
    while new_id in players_db_dict and current_attempt < max_attempts:
        count += 1
        new_id = f"{base_id}{count:03d}"
        current_attempt += 1
        if count > 999:
            timestamp_suffix = datetime.now().strftime("%S%f")
            new_id = f"{base_id}{timestamp_suffix[-4:]}"
            if new_id in players_db_dict:
                # Estrema rarità, usa un ID con timestamp esteso
                new_id = f"TEMP_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
                if new_id in players_db_dict:
                    return None
            break
    if new_id in players_db_dict and current_attempt >= max_attempts:
        return None
    return new_id


def crea_nuovo_giocatore_nel_db(
    players_db,
    first_name,
    last_name,
    elo,
    fide_title,
    sex,
    federation,
    fide_id_num_str,
    birth_date,
    experienced,
    silent=False,
    elo_club=0,
    elo_rapid=0,
    elo_blitz=0,
    fide_k_factor=None,
    fide_rapid_k=None,
    fide_blitz_k=None,
    fide_standard_games=0,
    fide_rapid_games=0,
    fide_blitz_games=0,
    w_title="",
    o_title="",
    foa_title="",
    flag="",
):
    """
    Crea SEMPRE un nuovo giocatore nel database principale (players_db),
    generando un ID univoco che gestisce gli omonimi.
    Salva il database principale aggiornato.
    Restituisce il nuovo ID del giocatore creato o None in caso di fallimento.
    """
    norm_first = first_name.strip().title()
    norm_last = last_name.strip().title()

    if not norm_first or not norm_last:
        print(
            _(
                "Errore: Nome e Cognome non possono essere vuoti per la creazione del giocatore nel DB."
            )
        )
        return None

    new_player_id = generate_player_id(norm_first, norm_last, players_db)
    if not new_player_id:
        print(
            _(
                "ERRORE CRITICO: Impossibile generare ID univoco per {first_name} {last_name}."
            ).format(first_name=norm_first, last_name=norm_last)
        )
        return None

    if not silent:
        print(
            _(
                "Creazione nuovo giocatore nel DB principale: {} {} con il nuovo ID: {}"
            ).format(norm_first, norm_last, new_player_id)
        )
    new_player_data_for_db = {
        "id": new_player_id,
        "first_name": norm_first,
        "last_name": norm_last,
        "current_elo": elo,
        "registration_date": datetime.now().strftime(DATE_FORMAT_ISO),
        "birth_date": birth_date,
        "games_played": 0,
        "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
        "tournaments_played": [],
        "fide_title": fide_title,
        "sex": sex,
        "federation": federation,
        "fide_id_num_str": fide_id_num_str,
        "experienced": experienced,
        "elo_club": elo_club,
        "elo_rapid": elo_rapid,
        "elo_blitz": elo_blitz,
        "fide_k_factor": fide_k_factor,
        "fide_rapid_k": fide_rapid_k,
        "fide_blitz_k": fide_blitz_k,
        "fide_standard_games": fide_standard_games,
        "fide_rapid_games": fide_rapid_games,
        "fide_blitz_games": fide_blitz_games,
        "w_title": w_title,
        "o_title": o_title,
        "foa_title": foa_title,
        "flag": flag,
    }
    players_db[new_player_id] = new_player_data_for_db
    # Salva subito il database principale. Se non si scrive, il giocatore
    # non nasce: fino alla 10.13.14 restava soltanto in memoria, la console
    # lo iscriveva lo stesso, e il database sul disco non lo aveva.
    if not save_players_db(players_db):
        del players_db[new_player_id]
        print(
            _(
                "Il database dei giocatori non si è potuto salvare: {first_name} {last_name} non è stato creato."
            ).format(first_name=norm_first, last_name=norm_last)
        )
        return None
    if not silent:
        print(
            _(
                "Nuovo giocatore '{first_name} {last_name}' (ID: {player_id}) aggiunto al database principale."
            ).format(
                first_name=norm_first, last_name=norm_last, player_id=new_player_id
            )
        )
    return new_player_id


def id_fide_vero(valore):
    """L'identificativo FIDE come stringa, oppure una stringa vuota se manca:
    le schede senza FIDE hanno una stringa vuota, oppure 0, che e' il valore
    di ripiego del giocatore del torneo (models.Player)."""
    testo = str(valore or "").strip()
    return "" if testo in ("", "0", "None") else testo


def scheda_con_lo_stesso_id_fide(players_db, id_fide):
    """La scheda del database locale che ha questo identificativo FIDE,
    oppure None. Un identificativo vuoto o zero non ne trova nessuna."""
    cercato = id_fide_vero(id_fide)
    if not cercato:
        return None
    for scheda in players_db.values():
        if id_fide_vero(scheda.get("fide_id_num_str")) == cercato:
            return scheda
    return None


def _sesso(valore):
    """Il sesso come lo scrive il database locale, m o w, e il genere, M o W:
    il FIDE scrive M e F."""
    sesso = "w" if str(valore or "").strip().lower() in ("w", "f") else "m"
    return sesso, sesso.upper()


def scheda_da_record_fide(record, players_db):
    """La scheda del database locale per un giocatore scelto nel database
    FIDE, con tutti i dati che il FIDE ne ha: Elo, fattore K e partite delle
    tre cadenze, titoli, bandiera, federazione, sesso e anno di nascita, che
    diventa il primo gennaio di quell'anno. L'identificativo locale nasce da
    cognome e nome, come per gli altri giocatori. Senza Elo standard la
    scheda parte da 1399, come un giocatore creato a mano: con zero la
    finalizzazione di un torneo standard gli sommerebbe la variazione a
    zero. Non la mette nel database e non salva: lo fa aggiungi_dal_fide.
    Nata con la 10.13.15: fino ad allora la finestra di iscrizione, la
    consultazione del database FIDE e la console costruivano ciascuna la sua
    scheda, e la console ne scriveva soltanto una parte, senza gli Elo rapid
    e blitz e senza i fattori K.
    La scheda non ha experienced, e partite giocate a zero: il fattore K lo
    decide soltanto get_k_factor, il K FIDE se e' valido, altrimenti 40,
    come per un giocatore nuovo con meno di trenta partite (articolo 8.3.3
    del regolamento FIDE sul rating, B.02). Fino alla 10.13.32 la console
    la segnava esperta, e un adulto senza un K FIDE valido, per esempio
    senza rating e con k_factor 0, aveva 20 invece di 40; sotto i diciotto
    anni, con Elo sotto 2300, get_k_factor dava 40 anche all'esperto. Le
    schede importate cosi' restano segnate esperte."""
    sesso, genere = _sesso(record.get("sex"))
    anno = record.get("birth_year")
    return {
        "id": generate_player_id(record.get("first_name") or "", record.get("last_name") or "", players_db),
        "first_name": record.get("first_name") or "",
        "last_name": record.get("last_name") or "",
        "current_elo": record.get("elo_standard") or int(DEFAULT_ELO),
        "elo_club": 0,
        "elo_rapid": record.get("elo_rapid") or 0,
        "elo_blitz": record.get("elo_blitz") or 0,
        "fide_k_factor": record.get("k_factor"),
        "fide_rapid_k": record.get("rapid_k"),
        "fide_blitz_k": record.get("blitz_k"),
        "fide_standard_games": record.get("games") or 0,
        "fide_rapid_games": record.get("rapid_games") or 0,
        "fide_blitz_games": record.get("blitz_games") or 0,
        "w_title": record.get("w_title") or "",
        "o_title": record.get("o_title") or "",
        "foa_title": record.get("foa_title") or "",
        "flag": record.get("flag") or "",
        "registration_date": datetime.now().strftime(DATE_FORMAT_ISO),
        "birth_date": f"{anno}-01-01" if anno else None,
        "sex": sesso,
        "gender": genere,
        "federation": record.get("federation") or "ITA",
        "fide_title": record.get("title") or "",
        "club": "",
        "games_played": 0,
        "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
        "tournaments_played": [],
        "fide_id_num_str": id_fide_vero(record.get("id_fide")),
    }


def aggiungi_dal_fide(players_db, record):
    """Il giocatore del database FIDE nel database locale: se una scheda ha
    gia' il suo identificativo FIDE e' quella, altrimenti ne nasce una con
    scheda_da_record_fide, e il database si salva subito.
    Restituisce (scheda, creata); (None, False) se il database non si e'
    potuto salvare, e allora la scheda nuova non resta nemmeno in memoria.
    Dalla 10.13.15 la usa l'iscrizione dalla ricerca FIDE, che fino ad
    allora iscriveva il giocatore al torneo con un identificativo FIDE_ e
    non lo metteva nel database, e con lei la console e la consultazione
    del database FIDE (Ctrl+K). Fino alla 10.13.32 accettava altri campi da
    aggiungere alla scheda, e la console ci metteva experienced: dalla
    10.13.33 la scheda e' la stessa per tutti, e con lei il fattore K."""
    esistente = scheda_con_lo_stesso_id_fide(players_db, record.get("id_fide"))
    if esistente is not None:
        return esistente, False
    scheda = scheda_da_record_fide(record, players_db)
    if not scheda["id"]:
        return None, False
    players_db[scheda["id"]] = scheda
    if not save_players_db(players_db):
        del players_db[scheda["id"]]
        return None, False
    return scheda, True


# Il valore di ripiego della data di nascita del giocatore del torneo
# (models.Player): vuol dire che la data non la si conosce.
NASCITA_SCONOSCIUTA = "1900-01-01"


def scheda_dal_torneo(giocatore):
    """La scheda del database per un iscritto che il database dei giocatori
    non ha, con i dati che il torneo ha gia' di lui: nome e cognome, Elo
    delle tre cadenze e Elo Club, dati FIDE, titoli, data di nascita, sesso
    e federazione. Storico, partite giocate e medaglie partono da zero, come
    per chi si iscrive per la prima volta, e la data di registrazione e' oggi.
    Non la mette nel database. Nata con la 10.13.16: la finalizzazione la crea
    per chi manca, invece di saltarlo in silenzio, e la classifica in corso la
    usa per il fattore K, lo stesso che la finalizzazione usera'.
    Come le schede importate dal database FIDE, non ha experienced: il
    fattore K segue le regole di get_k_factor, a partire da quello FIDE, e
    senza un K FIDE valido vale 40."""
    def numero(chiave):
        valore = giocatore.get(chiave)
        return valore if isinstance(valore, (int, float)) and not isinstance(valore, bool) else 0

    def testo(chiave, ripiego=""):
        valore = giocatore.get(chiave)
        return valore if isinstance(valore, str) and valore else ripiego

    sesso, genere = _sesso(giocatore.get("sex") or giocatore.get("gender"))
    nascita = giocatore.get("birth_date")
    if not nascita or nascita == NASCITA_SCONOSCIUTA:
        nascita = None
    return {
        "id": giocatore.get("id"),
        "first_name": testo("first_name"),
        "last_name": testo("last_name"),
        "current_elo": numero("current_elo") or numero("initial_elo") or int(DEFAULT_ELO),
        "elo_club": numero("elo_club"),
        "elo_rapid": numero("elo_rapid"),
        "elo_blitz": numero("elo_blitz"),
        "fide_k_factor": giocatore.get("fide_k_factor"),
        "fide_rapid_k": giocatore.get("fide_rapid_k"),
        "fide_blitz_k": giocatore.get("fide_blitz_k"),
        "fide_standard_games": numero("fide_standard_games"),
        "fide_rapid_games": numero("fide_rapid_games"),
        "fide_blitz_games": numero("fide_blitz_games"),
        "w_title": testo("w_title"),
        "o_title": testo("o_title"),
        "foa_title": testo("foa_title"),
        "flag": testo("flag"),
        "registration_date": datetime.now().strftime(DATE_FORMAT_ISO),
        "birth_date": nascita,
        "sex": sesso,
        "gender": genere,
        "federation": testo("federation", "ITA"),
        "fide_title": testo("fide_title"),
        "club": "",
        "games_played": 0,
        "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
        "tournaments_played": [],
        "fide_id_num_str": id_fide_vero(giocatore.get("fide_id_num_str")),
    }


def scheda_nel_database(giocatore, players_db):
    """La scheda del database dei giocatori di un iscritto: quella con il suo
    identificativo, oppure, se non c'e', quella con il suo identificativo
    FIDE; None se il database non ha nessuna delle due.
    La seconda strada serve agli iscritti con un identificativo FIDE_<id>,
    come i due di Autunneo2, che la finestra iscriveva dalla ricerca FIDE
    fino alla 10.13.14 senza scheda nel database: se nel frattempo la stessa
    persona e' entrata nel database con un altro identificativo, con Ctrl+K
    o con l'iscrizione FIDE a un altro torneo, la finalizzazione usa quella
    scheda invece di crearne un doppione (10.13.16)."""
    scheda = players_db.get(giocatore.get("id"))
    if scheda is not None:
        return scheda
    return scheda_con_lo_stesso_id_fide(players_db, giocatore.get("fide_id_num_str"))


def scheda_per_la_finalizzazione(giocatore, players_db):
    """La scheda su cui la finalizzazione calcola il fattore K di un iscritto:
    quella del database dei giocatori, trovata da scheda_nel_database,
    oppure, se il database non lo ha, quella che la finalizzazione creera'
    per lui (scheda_dal_torneo).
    Dalla 10.13.17 la usa anche la classifica in corso, per la colonna Elo
    Var.: fino alla 10.13.16 quella calcolava il K sul giocatore del torneo,
    che non ha experienced, partite giocate e data di nascita del database,
    e otteneva 40 dove la finalizzazione otteneva 20."""
    scheda = scheda_nel_database(giocatore, players_db)
    return scheda if scheda is not None else scheda_dal_torneo(giocatore)


def fattore_k_della_finalizzazione(giocatore, players_db, data_di_inizio, categoria="standard"):
    """Il fattore K che la finalizzazione usa per la variazione Elo di un
    iscritto: get_k_factor sulla scheda di scheda_per_la_finalizzazione.
    E' l'unico punto da cui passa il K di un iscritto: la finalizzazione
    della finestra e della console, la colonna Elo Var. della classifica
    in corso e, dalla 10.13.33, anche il primo calcolo del controller della
    console, che fino ad allora dava 20 a chi il database non aveva.
    categoria e' la cadenza del torneo, tournament_category: dalla 10.13.54
    il K di un rapid o di un blitz viene dai dati di quella cadenza."""
    return get_k_factor(scheda_per_la_finalizzazione(giocatore, players_db), data_di_inizio, categoria)


def allinea_giocatori_con_database(players_list, players_db, category="standard"):
    """
    Allinea gli initial_elo e i titoli dei giocatori in un torneo con
    l'ultimo stato presente nel database dei giocatori.
    Restituisce il numero di giocatori effettivamente aggiornati.
    """
    from stats import get_initial_elo_for_tournament

    aggiornati = 0
    for tp in players_list:
        # Supporta sia dict (v8) che oggetti Player (v9)
        p_id = tp.get("id") if isinstance(tp, dict) else tp.id
        if p_id in players_db:
            db_p = players_db[p_id]
            db_elo = get_initial_elo_for_tournament(db_p, category)
            if isinstance(tp, dict):
                if db_elo > 0 and db_elo != tp.get("initial_elo"):
                    tp["initial_elo"] = db_elo
                    if "elo" in tp:
                        tp["elo"] = db_elo
                    aggiornati += 1
                db_title = db_p.get("fide_title", "")
                if db_title and db_title != tp.get("fide_title", ""):
                    tp["fide_title"] = db_title
            else:
                if db_elo > 0 and db_elo != tp.initial_elo:
                    tp.initial_elo = db_elo
                    aggiornati += 1
                db_title = db_p.get("fide_title", "")
                if db_title and db_title != tp.fide_title:
                    tp.fide_title = db_title
    return aggiornati
