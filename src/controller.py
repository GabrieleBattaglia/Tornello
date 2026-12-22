import json
import os
from abc import ABC, abstractmethod
from datetime import datetime

from config import (
    DATE_FORMAT_ISO,
    FIDE_DB_JSON_LEGACY,
    FIDE_DB_LOCAL_FILE,
    MAX_ROUNDS,
    user_data_path,
)
from db_players import (
    aggiorna_db_fide_locale,
    database_non_letto,
    fattore_k_della_finalizzazione,
    load_players_db,
    messaggio_database_non_letto,
    sincronizza_db_personale,
)
from engine import handle_bbpairings_failure
from gironi import e_un_girone
from models import Match, Player, ResultEntry, Round, RoundDate, Tournament
from omonimi import (
    FileNonTorneo,
    coincidenza_del_nome,
    frase_del_nome_in_uso,
    nome_di_soli_simboli,
    nuova_edizione_nell_archivio,
)
from reports import (
    append_completed_round_to_history_file,
    posizioni_con_i_pari_merito,
    save_current_tournament_round_file,
    save_standings_text,
)
from squadre import e_a_squadre
from stats import (
    calculate_elo_change,
    calculate_performance_rating,
    classify_tournament_category,
    compute_aro,
    compute_buchholz,
    compute_buchholz_cut1,
    compute_tiebreak_value,
    parse_time_control,
    partite_giocate_nel_torneo,
)
from tiebreak_criteria import (
    get_default_tiebreaks,
    migrate_old_tiebreaks,
)
from tournament import (
    abbinamento_esaurito,
    generate_pairings_for_round,
    load_tournament,
    motivo_ultimo_fallimento,
    save_tournament,
    time_machine_torneo,
    tornei_nella_cartella_del_programma,
)
from utils import (
    descrizione_del_motivo,
    fine_proposta,
    format_date_locale,
    parse_flexible_date,
    sanitize_filename,
)
from version import __version__


class UIAdapter(ABC):
    @abstractmethod
    def show_message(self, message: str) -> None:
        pass

    @abstractmethod
    def show_error(self, message: str) -> None:
        pass

    @abstractmethod
    def confirm(self, prompt: str, default: bool = True) -> bool:
        pass

    @abstractmethod
    def input_text(self, prompt: str, default: str = "") -> str:
        pass

    @abstractmethod
    def input_int(
        self, prompt: str, min_val: int | None = None, max_val: int | None = None
    ) -> int:
        pass

    @abstractmethod
    def select_option(self, prompt: str, options: list[str]) -> int:
        pass

    @abstractmethod
    def input_players(
        self,
        players_db: dict,
        existing_players: list[Player],
        tournament: Tournament,
        tournament_filename: str | None,
    ) -> list[Player] | None:
        pass

    @abstractmethod
    def confirm_player_list(self, tournament: Tournament, players_db: dict) -> bool:
        pass

    @abstractmethod
    def update_match_results(
        self, tournament: Tournament, tournament_filename: str | None = None
    ) -> bool:
        pass

    @abstractmethod
    def play_sound(
        self,
        sound_name: str,
        tournament: Tournament | None = None,
        sync: bool = False,
    ) -> None:
        pass

    @abstractmethod
    def display_tournament_status(self, tournament: Tournament) -> None:
        pass


class TournamentController:
    def __init__(self, ui_adapter: UIAdapter):
        self.ui = ui_adapter
        self.players_db = load_players_db()
        self.tournament: Tournament | None = None
        self.active_filename: str | None = None

    def start(self) -> None:
        self.ui.show_message(_("\nBENVENUTI! Sono Tornello {versione}").format(versione=__version__))
        self.ui.play_sound("avvio")
        # Un database dei giocatori che c'e' ma non si legge arriva vuoto, e
        # non si salva: lo si dice subito, prima delle iscrizioni (10.13.15).
        if database_non_letto(self.players_db):
            self.ui.show_error(messaggio_database_non_letto(self.players_db))

        self._check_fide_db()
        self._select_or_create_tournament()

        if self.tournament:
            self._main_loop()

    def _check_fide_db(self) -> None:
        self.ui.show_message(_("\nVerifica stato database FIDE locale..."))

        # Fallback: se esiste il vecchio JSON ma non il nuovo SQLite, elimina il JSON
        from fide_db import cleanup_legacy_json, fide_db_exists

        if not fide_db_exists() and os.path.exists(FIDE_DB_JSON_LEGACY):
            cleanup_legacy_json()
            self.ui.show_message(
                _(
                    "Vecchio database FIDE JSON rimosso. È necessario riscaricare il database."
                )
            )

        db_fide_esiste = os.path.exists(FIDE_DB_LOCAL_FILE)
        db_fide_appena_aggiornato = False

        if not db_fide_esiste:
            self.ui.show_message(
                _("\nIl database FIDE locale non è presente sul tuo computer.")
            )
            if self.ui.confirm(
                _(
                    "Vuoi scaricarlo ora? (L'operazione potrebbe richiedere alcuni minuti)"
                )
            ):
                if aggiorna_db_fide_locale():
                    db_fide_appena_aggiornato = True
                    self.ui.show_message(
                        _("Database FIDE locale aggiornato con successo.")
                    )
        else:
            try:
                file_mod_timestamp = os.path.getmtime(FIDE_DB_LOCAL_FILE)
                file_age_days = (
                    datetime.now() - datetime.fromtimestamp(file_mod_timestamp)
                ).days
                self.ui.show_message(
                    _("Info: Il tuo database FIDE locale ha {} giorni.").format(
                        file_age_days
                    )
                )
                if file_age_days >= 32:
                    self.ui.show_message(
                        _(
                            "Essendo trascorsi più di 32 giorni dall'ultimo download, potrebbe essere stato rilasciato un aggiornamento."
                        )
                    )
                    if self.ui.confirm(
                        _(
                            "Si consiglia di aggiornarlo. Vuoi scaricare la versione più recente?"
                        )
                    ):
                        if aggiorna_db_fide_locale():
                            db_fide_appena_aggiornato = True
            except Exception as e:
                self.ui.show_error(
                    _(
                        "Errore nel controllare la data del file DB FIDE locale: {}"
                    ).format(e)
                )

        if os.path.exists(FIDE_DB_LOCAL_FILE):
            file_age_days = (
                datetime.now()
                - datetime.fromtimestamp(os.path.getmtime(FIDE_DB_LOCAL_FILE))
            ).days
            if db_fide_appena_aggiornato or file_age_days >= 32:
                prompt_sync = (
                    _(
                        "\nDatabase FIDE aggiornato. Vuoi sincronizzare ora il tuo DB personale?"
                    )
                    if db_fide_appena_aggiornato
                    else _(
                        "\nVuoi sincronizzare il tuo DB personale con i dati FIDE locali?"
                    )
                )
                if self.ui.confirm(prompt_sync):
                    sincronizza_db_personale()

    def _select_or_create_tournament(self) -> None:
        # Dalla 10.19.41 i tornei si cercano nella cartella del programma,
        # con il percorso intero, come l'albero della finestra, da qualunque
        # cartella Tornello sia avviato, e il torneo aperto si salva sempre
        # nel suo file, active_filename (vedi _save_state). Fino alla
        # 10.19.40, e gia' nella 10.0.0, si cercavano con glob nella cartella
        # di avvio, e si salvavano nel file che nasce dal nome, nella
        # cartella del programma: avviata da un'altra cartella, la console
        # apriva la copia che trovava li' e la scriveva sopra il torneo
        # della cartella del programma; un torneo rinominato dal ramo Dati
        # della finestra, che tiene il file di prima, finiva in un file
        # nuovo, e quello aperto restava com'era, anche con la creazione
        # sospesa, che tornava a ogni avvio (decisione di Gabriele del 7
        # novembre 2026).
        potential_tournament_files = tornei_nella_cartella_del_programma()

        deve_creare_nuovo_torneo = False
        nome_nuovo_torneo_suggerito = None

        if not potential_tournament_files:
            self.ui.show_message(_("Nessun torneo esistente trovato."))
            if self.ui.confirm(_("Vuoi creare un nuovo torneo?")):
                deve_creare_nuovo_torneo = True
            else:
                self.ui.show_message(_("Uscita dal programma."))
                self._exit_program(0)
        elif len(potential_tournament_files) == 1:
            single_found_filepath = potential_tournament_files[0]
            single_tournament_name_guess = _("Torneo Sconosciuto")
            try:
                with open(single_found_filepath, encoding="utf-8") as f_temp:
                    data_temp = json.load(f_temp)
                single_tournament_name_guess = data_temp.get(
                    "name",
                    os.path.basename(single_found_filepath)
                    .replace("Tornello - ", "")
                    .replace(".json", ""),
                )
            except Exception as e:
                self.ui.show_message(
                    _(
                        "Info: impossibile leggere i dettagli da '{filename}' ({error}). Uso il nome del file."
                    ).format(filename=os.path.basename(single_found_filepath), error=e)
                )
                base_name = os.path.basename(single_found_filepath)
                if base_name.startswith("Tornello - ") and base_name.endswith(".json"):
                    single_tournament_name_guess = base_name[
                        len("Tornello - ") : -len(".json")
                    ]
                else:
                    single_tournament_name_guess = base_name

            self.ui.show_message(
                _(
                    "\nTrovato un solo torneo esistente: '{name}' (File: {filename})"
                ).format(
                    name=single_tournament_name_guess,
                    filename=os.path.basename(single_found_filepath),
                )
            )

            # Senza i due punti in fondo, che input_text aggiunge da se',
            # dalla 10.19.56: fino alla 10.19.55 la domanda finiva con due
            # volte i due punti (decisione di Gabriele dell'8 novembre 2026).
            choice_str = self.ui.input_text(
                _(
                    "Vuoi caricare '{name}'? (Premi INVIO per sì, o inserisci il nome di un NUOVO torneo da creare)"
                ).format(name=single_tournament_name_guess)
            ).strip()

            if not choice_str and self._rifiuta_il_girone(single_found_filepath):
                if self.ui.confirm(_("Vuoi creare un nuovo torneo?")):
                    deve_creare_nuovo_torneo = True
                else:
                    self.ui.show_message(_("Uscita dal programma."))
                    self._exit_program(0)
            elif not choice_str:
                self.active_filename = single_found_filepath
                self.ui.show_message(
                    _("Caricamento di '{name}'...").format(
                        name=single_tournament_name_guess
                    )
                )
                self.tournament = self._torneo_dal_file(self.active_filename)
                if not self.tournament:
                    self.ui.show_error(
                        _(
                            "Errore fatale nel caricamento del torneo '{filename}'."
                        ).format(filename=self.active_filename)
                    )
                    if self.ui.confirm(_("Vuoi creare un nuovo torneo?")):
                        deve_creare_nuovo_torneo = True
                    else:
                        self._exit_program(0)
            else:
                deve_creare_nuovo_torneo = True
                nome_nuovo_torneo_suggerito = choice_str
        else:
            self.ui.show_message(_("Tornei Esistenti Trovati"))
            tournament_options = []
            for idx, filepath in enumerate(potential_tournament_files):
                try:
                    with open(filepath, encoding="utf-8") as f_temp:
                        data_temp = json.load(f_temp)
                    t_name = data_temp.get("name", _("Nome Sconosciuto"))
                    t_start = data_temp.get("start_date")
                    t_end = data_temp.get("end_date")
                    start_display = format_date_locale(t_start) if t_start else "N/D"
                    end_display = format_date_locale(t_end) if t_end else "N/D"
                    tournament_options.append(
                        {"id_lista": idx + 1, "filepath": filepath, "name": t_name}
                    )
                    self.ui.show_message(
                        _(
                            " {num}. {name} (dal {start_date} al {end_date}) - File: {filename}"
                        ).format(
                            num=idx + 1,
                            name=t_name,
                            start_date=start_display,
                            end_date=end_display,
                            filename=os.path.basename(filepath),
                        )
                    )
                except Exception as e:
                    self.ui.show_error(
                        _(
                            " Errore durante la lettura dei metadati da {filename}: {error} (file saltato)"
                        ).format(filename=os.path.basename(filepath), error=e)
                    )

            if not tournament_options:
                self.ui.show_message(
                    _(
                        "Nessun torneo valido trovato nonostante la presenza di file. Si procederà con la creazione."
                    )
                )
                deve_creare_nuovo_torneo = True
            else:
                suspended_tournaments = []
                for opt in tournament_options:
                    try:
                        with open(opt["filepath"], encoding="utf-8") as f_temp:
                            data_temp = json.load(f_temp)
                        # Un torneo con dei turni ha l'iscrizione finita, anche
                        # se porta ancora il contrassegno: vedi piu' sotto.
                        # Un girone non si riprende qui: l'iscrizione
                        # sospesa in console e la tipologia cambiata poi
                        # nella finestra (issue 92).
                        if data_temp.get("creation_suspended", False) and not data_temp.get("rounds") and not e_un_girone(data_temp) and not e_a_squadre(data_temp):
                            suspended_tournaments.append(opt)
                    except Exception:
                        pass

                if suspended_tournaments:
                    # Senza asterischi attorno, dalla 10.13.30: NVDA li
                    # leggeva uno per uno.
                    self.ui.show_message(
                        _("\nTrovati tornei con la creazione sospesa:")
                    )
                    for st in suspended_tournaments:
                        self.ui.show_message(
                            _(" - '{name}' (File: {filename})").format(
                                name=st["name"],
                                filename=os.path.basename(st["filepath"]),
                            )
                        )

                    if len(suspended_tournaments) == 1:
                        if self.ui.confirm(
                            _("Vuoi riprendere la creazione di '{name}'?").format(
                                name=suspended_tournaments[0]["name"]
                            )
                        ):
                            # Il file si rilegge dopo la domanda, che aspetta
                            # un tasto: nel frattempo puo' essere sparito o
                            # cambiato. Dalla 10.19.42 un file che non si apre
                            # piu' lo dice il messaggio di _torneo_dal_file, e
                            # la console continua con l'elenco dei tornei, come
                            # dopo un No; fino alla 10.19.41, e gia' nella
                            # 10.0.0, si fermava con un errore (decisione di
                            # Gabriele del 7 novembre 2026). Dalla 10.19.47 vale
                            # anche per un file diventato una lista, o un altro
                            # file che non ha la forma di un torneo.
                            ripreso = self._torneo_dal_file(
                                suspended_tournaments[0]["filepath"]
                            )
                            if ripreso:
                                self.active_filename = suspended_tournaments[0]["filepath"]
                                self.tournament = ripreso
                                deve_creare_nuovo_torneo = False
                                self.ui.show_message(
                                    _("Ripresa creazione torneo '{name}'...").format(
                                        name=self.tournament.name
                                    )
                                )
                    else:
                        self.ui.show_message(
                            _(
                                "Ci sono più tornei in stato sospeso. Selezionali dal menu per riprenderli."
                            )
                        )

                if not self.tournament:
                    options_list = [opt["name"] for opt in tournament_options] + [
                        _("Crea un nuovo torneo")
                    ]
                    # Dopo un girone, che la console rifiuta, l'elenco si
                    # propone di nuovo (issue 92).
                    while True:
                        idx_choice = self.ui.select_option(
                            _("Scegli un torneo da caricare o creane uno nuovo"),
                            options_list,
                        )
                        if idx_choice >= len(tournament_options) or not self._rifiuta_il_girone(tournament_options[idx_choice]["filepath"]):
                            break
                    if idx_choice < len(tournament_options):
                        chosen = tournament_options[idx_choice]
                        self.active_filename = chosen["filepath"]
                        self.ui.show_message(
                            _("Caricamento di '{name}'...").format(name=chosen["name"])
                        )
                        self.tournament = self._torneo_dal_file(self.active_filename)
                        if not self.tournament:
                            self.ui.show_error(
                                _("Errore nel caricamento del torneo. Riprova.")
                            )
                            self._exit_program(1)
                    else:
                        deve_creare_nuovo_torneo = True

        # Gestione ripresa torneo sospeso. Dalla 10.13.49 il modello conosce
        # creation_suspended (issue 60): fino ad allora la scartava, e la
        # ripresa non partiva mai. Ripresa l'iscrizione, la creazione prosegue
        # dal valore del bye in poi, come per un torneo nuovo, fino al turno 1:
        # il torneo c'e' gia', e non se ne crea un altro. Riprende solo un
        # torneo senza turni: uno sospeso in console e poi avviato nella
        # finestra puo' portare ancora il contrassegno, che si spegne, e il
        # torneo si apre com'e'. Prima della revisione della 10.13.49 la
        # ripresa partiva anche li', e completando la creazione azzerava i
        # turni giocati e abbinava di nuovo il turno 1.
        if self.tournament and self.tournament.creation_suspended and self.tournament.rounds:
            self.tournament.creation_suspended = False
        if (
            self.tournament
            and self.tournament.schema_version == 1
            and self.tournament.creation_suspended
        ):
            self._resume_suspended_creation()
            deve_creare_nuovo_torneo = False

        if deve_creare_nuovo_torneo or self.tournament is None:
            self._create_new_tournament(nome_nuovo_torneo_suggerito)

    def _rifiuta_il_girone(self, percorso: str) -> bool:
        """Vero, dopo averlo detto, se il file e' un girone all'italiana: la
        versione a riga di comando lavora su un turno alla volta, e salvando
        lo rovinerebbe. Il file si legge soltanto, e non si tocca; si
        gestisce dalla finestra (issue 92, decisione di Gabriele del 22
        dicembre 2026). Allo stesso modo rifiuta i tornei a squadre, svizzeri
        o gironi. Un file che non si legge non e' affar suo: lo dice
        _torneo_dal_file."""
        try:
            with open(percorso, encoding="utf-8") as f:
                dati = json.load(f)
        except (OSError, ValueError, RecursionError):
            return False
        if not isinstance(dati, dict) or not (e_un_girone(dati) or e_a_squadre(dati)):
            return False
        frase = (
            _(
                "{name} è un torneo a squadre, e la versione a riga di comando non lo gestisce: aprilo dalla finestra di Tornello, che si avvia senza --cli. Il file non è stato toccato."
            )
            if e_a_squadre(dati)
            else _(
                "{name} è un girone all'italiana, e la versione a riga di comando non lo gestisce: aprilo dalla finestra di Tornello, che si avvia senza --cli. Il file non è stato toccato."
            )
        )
        self.ui.show_error(frase.format(name=dati.get("name", os.path.basename(percorso))))
        return True

    def _torneo_dal_file(self, percorso: str) -> Tournament | None:
        """Il torneo scritto nel file, letto da load_tournament, come
        Tournament, o None se il file non si apre. Dalla 10.19.42 un file che
        non si apre lo dice un messaggio, con il file e del motivo la sola descrizione,
        come Apertura non riuscita nella finestra, per esempio No such file
        or directory, il testo dell'errore di json per un file rovinato o
        quello della decodifica per un file che non e' UTF-8; poi chi chiama
        continua come ha sempre fatto con un file che non si apre. Fino alla
        10.19.41, e gia' nella 10.0.0, un file che non e' UTF-8, o un json
        annidato oltre il limite di Python, fermava la console con un
        errore, e la ripresa di una creazione sospesa si fermava anche con un
        file che non c'era piu'; per gli altri file load_tournament stampava
        il testo intero dell'errore (decisione di Gabriele del 7 novembre
        2026).
        Dalla 10.19.47 la console fa come la finestra anche con un file che si
        legge, ma non e' un torneo, o i cui dati non si aprono. Un file senza
        la forma di un torneo, per esempio una lista, o un oggetto senza il
        nome, con lo stesso controllo della finestra, ha la frase di Non è un
        torneo: "Il file Tornello - Rotto.json non è un torneo di Tornello, e
        non si apre."; un errore nei dati, che load_tournament o
        Tournament.from_dict sollevano, per esempio per un iscritto senza il
        suo identificativo, o per un turno che non e' un oggetto, ha il
        messaggio di sopra, con la descrizione del motivo, come Apertura non
        riuscita, per esempio 'id'. Poi chi chiama continua allo stesso modo.
        Fino alla 10.19.46, e gia' nella 10.0.0, questi file fermavano la
        console con un errore, anche quando lo diventavano mentre la console
        aspettava una risposta; un oggetto senza il nome, o senza gli
        iscritti, si apriva (decisione di Gabriele dell'8 novembre 2026)."""
        motivi = []
        try:
            torneo_dict = load_tournament(percorso, motivi)
            if torneo_dict is not None:
                return Tournament.from_dict(torneo_dict)
        except FileNonTorneo as errore:
            self.ui.show_error(str(errore))
            return None
        except Exception as errore:  # noqa: BLE001 - qualunque errore dei dati e' un file che non si apre, come nella finestra
            motivi.append(descrizione_del_motivo(errore))
        self.ui.show_error(
            _("Il file {file} non si è potuto aprire: {motivo}.").format(
                file=percorso, motivo="; ".join(motivi)
            )
        )
        return None

    def _resume_suspended_creation(self) -> None:
        self.ui.show_message(
            _("\nRipresa inserimento giocatori per '{name}'...").format(
                name=self.tournament.name
            )
        )
        res = self.ui.input_players(
            self.players_db,
            self.tournament.players,
            self.tournament,
            self.active_filename,
        )
        if res is None:
            self._exit_program(0)
        self.tournament.players = res
        self.tournament.update_players_dict()

        if not self.ui.confirm_player_list(self.tournament, self.players_db):
            self.ui.show_message(
                _(
                    "Creazione torneo annullata a causa di problemi con la lista giocatori."
                )
            )
            self._exit_program(0)

        # L'iscrizione e' finita: il contrassegno se ne va, e con lui la
        # chiave nel json, che si riscrive alla fine della creazione.
        self.tournament.creation_suspended = False
        self._completa_la_creazione()

        # Il riepilogo della creazione sospesa non serve piu', e dalla 10.20.3
        # va nel cestino, come i dettagli di un turno annullato; se il cestino
        # non lo prende resta dov'e'. Fino alla 10.20.2 restava accanto al
        # torneo fino alla sua finalizzazione (issue 74).
        riepilogo = os.path.splitext(self.active_filename)[0] + "_sospeso.txt"
        if os.path.isfile(riepilogo):
            from GBUtils import nel_cestino

            nel_cestino(riepilogo)

    def _nome_del_torneo_libero(self, nome: str) -> bool:
        """Vero se un torneo nuovo creato in console puo' chiamarsi nome. Un
        nome il cui file coinciderebbe con un file del programma, come il
        database dei giocatori o le impostazioni, o con un torneo della
        cartella del programma, per il nome del file o per il nome scritto
        nel suo json, come un torneo rinominato dal ramo Dati della finestra,
        non si accetta: coincidenza_del_nome di omonimi.py, la stessa della
        procedura guidata, dice con che cosa coincide, e il messaggio, senza
        suono come gli altri errori della console, e' il testo della
        procedura guidata, da frase_del_nome_in_uso; poi la console chiede di
        nuovo il nome. I tornei dell'archivio non contano qui: dalla
        10.19.53 li guarda _create_new_tournament dopo la data di inizio, con
        la domanda sulla nuova edizione e il rifiuto della stessa data.
        Nata con la 10.19.48. Fino alla 10.19.47, e gia' nella 10.0.0, la
        console guardava soltanto se il file che nasce dal nome c'era gia', e
        chiedeva se sovrascriverlo: con Si' un torneo chiamato Players_db
        prendeva il posto del database dei giocatori, e uno chiamato come un
        torneo della cartella ne sovrascriveva il file, con i turni e i
        risultati; un torneo chiamato Corona nasceva accanto al Corona
        rinominato nel file Tornello - Prova_stessa_data.json, e i report e la
        raccolta delle partite dei due tornei avevano lo stesso nome
        (decisione di Gabriele dell'8 novembre 2026). La domanda
        Sovrascriverlo non esce piu': ogni file che la faceva uscire e' un
        file Tornello - *.json della cartella del programma, e
        coincidenza_del_nome lo trova prima."""
        if nome_di_soli_simboli(nome):
            self.ui.show_error(_("Il nome del torneo deve avere almeno una lettera o una cifra."))
            return False
        coincidenza = coincidenza_del_nome(nome)
        if coincidenza is None:
            return True
        self.ui.show_error(frase_del_nome_in_uso(nome, coincidenza))
        return False

    def _data_di_inizio_chiesta(self) -> str:
        """La data di inizio di un torneo nuovo, nel formato AAAA-MM-GG,
        chiesta finche' non se ne scrive una valida; con INVIO e' quella di
        oggi."""
        # Dalla 10.19.56 il formato si dice a parole, AAAA-MM-GG, come nella
        # finestra, nella domanda e nel messaggio della data sbagliata: fino
        # alla 10.19.55 mostravano %Y-%m-%d, il formato grezzo di strftime
        # (decisione di Gabriele dell'8 novembre 2026). Le date che si
        # accettano sono le stesse.
        start_date = ""
        while not start_date:
            oggi_str_iso = datetime.now().strftime(DATE_FORMAT_ISO)
            oggi_str_locale = format_date_locale(oggi_str_iso)
            inp_date = self.ui.input_text(
                _(
                    "Inserisci data inizio (AAAA-MM-GG) [Default: {default_date}]"
                ).format(default_date=oggi_str_locale)
            ).strip()
            if not inp_date:
                inp_date = oggi_str_iso
            try:
                dt = parse_flexible_date(inp_date)
                start_date = dt.strftime(DATE_FORMAT_ISO)
            except ValueError:
                self.ui.show_error(
                    _("Formato data non valido. Usa AAAA-MM-GG o AAAAMMGG.")
                )
        return start_date

    def _create_new_tournament(self, suggested_name: str | None = None) -> None:
        self.ui.show_message(_("Creazione Nuovo Torneo"))
        new_name = ""
        start_date = ""
        # Il nome che la domanda del nome propone fra parentesi quadre, e che
        # si tiene con INVIO, dopo il rifiuto della stessa data di inizio di
        # un'edizione archiviata.
        proposto = ""

        if suggested_name:
            self.ui.show_message(
                _("Nome suggerito per il nuovo torneo: '{name}'").format(
                    name=suggested_name
                )
            )
            if self._nome_del_torneo_libero(suggested_name):
                new_name = suggested_name

        # Dalla 10.19.53 un nome che coincide soltanto con tornei dei Tornei
        # Conclusi, dopo la data di inizio, passa dal controllo della
        # procedura guidata, con i suoi testi, da nuova_edizione_nell_archivio
        # di omonimi.py. Se un'edizione archiviata ha la stessa data di
        # inizio, il messaggio del rifiuto, senza suono come gli altri errori
        # della console, e poi di nuovo il nome, con quello di prima proposto,
        # e la data di inizio. Altrimenti la domanda sulla nuova edizione: con
        # Si' si va avanti, con No si chiede di nuovo soltanto il nome, e la
        # data di inizio resta. Fino alla 10.19.52, e gia' nella 10.0.0, il
        # nome si accettava senza domande, anche con la stessa data di inizio
        # (decisione di Gabriele dell'8 novembre 2026).
        while True:
            while not new_name:
                input_name = self.ui.input_text(
                    _("Inserisci il nome del nuovo torneo"), proposto
                ).strip()
                if not input_name:
                    self.ui.show_message(_("Il nome del torneo non può essere vuoto."))
                    continue
                if not self._nome_del_torneo_libero(input_name):
                    continue
                new_name = input_name
            if not start_date:
                start_date = self._data_di_inizio_chiesta()
            edizione = nuova_edizione_nell_archivio(new_name, start_date)
            if edizione is None:
                break
            if edizione.rifiuto:
                self.ui.show_error(edizione.rifiuto)
                proposto, new_name, start_date = new_name, "", ""
                continue
            self.ui.show_message("\n".join(t for t in (edizione.premessa, edizione.spiegazione) if t))
            if self.ui.confirm(edizione.domanda):
                break
            proposto, new_name = "", ""
        sanitized = sanitize_filename(new_name)
        self.active_filename = user_data_path(f"Tornello - {sanitized}.json")

        # Date fine. Il formato a parole, come per la data di inizio, dalla
        # 10.19.56. Dalla 10.19.61 la data di fine si legge come quella di
        # inizio, con parse_flexible_date, che accetta anche AAAAMMGG, e si
        # scrive sempre nella forma AAAA-MM-GG, per esempio 2026-12-05 anche
        # per 2026-12-5; il messaggio della data sbagliata e' quello della
        # data di inizio, con i due formati. Le date che si accettavano si
        # accettano ancora, e la fine non puo' venire prima dell'inizio. Fino
        # alla 10.19.60, e gia' nella 10.0.0, 20261231 si rifiutava con il
        # messaggio della finestra, Formato data non valido. Usa AAAA-MM-GG.,
        # e la data si scriveva nel torneo come la si digitava (decisione di
        # Gabriele del 9 novembre 2026).
        # Dalla correzione della issue 76 la data di fine proposta, sessanta
        # giorni dopo l'inizio, non va oltre il 31 dicembre 9999, l'ultimo
        # giorno che datetime sa scrivere: con l'inizio al 99991231 la
        # proposta e' lo stesso giorno. Fino alla 10.19.73 la somma, fuori dal
        # try, fermava la console con OverflowError: date value out of range.
        end_date = ""
        while not end_date:
            start_dt = datetime.strptime(start_date, DATE_FORMAT_ISO)
            default_end_iso = fine_proposta(start_date)
            default_end_locale = format_date_locale(default_end_iso)
            inp_date = self.ui.input_text(
                _(
                    "Inserisci data fine (AAAA-MM-GG) [Default: {default_date}]"
                ).format(default_date=default_end_locale)
            ).strip()
            if not inp_date:
                inp_date = default_end_iso
            try:
                end_dt = parse_flexible_date(inp_date)
                if end_dt < start_dt:
                    self.ui.show_error(
                        _(
                            "La data di fine non può essere precedente alla data di inizio."
                        )
                    )
                    continue
                end_date = end_dt.strftime(DATE_FORMAT_ISO)
            except ValueError:
                self.ui.show_error(
                    _("Formato data non valido. Usa AAAA-MM-GG o AAAAMMGG.")
                )
            except OverflowError:
                self.ui.show_error(
                    _("La data calcolata risulta troppo lontana nel futuro.")
                )

        # Turni. Dalla correzione della issue 75 al massimo MAX_ROUNDS, 99:
        # oltre, input_int dice Il valore non puo' superare 99, e chiede di
        # nuovo. Fino alla 10.19.73 non c'era tetto (vedi config.py).
        total_rounds = self.ui.input_int(
            _("Inserisci il numero totale dei turni"), min_val=1, max_val=MAX_ROUNDS
        )

        # Dettagli aggiuntivi
        site = self.ui.input_text(
            _("Luogo del torneo [Default: Luogo Sconosciuto]")
        ).strip() or _("Luogo Sconosciuto")
        fed_code = (
            self.ui.input_text(
                _("Federazione organizzante (codice 3 lettere) [Default: ITA]")
            )
            .strip()
            .upper()
            or "ITA"
        )
        fed_code = fed_code[:3]
        chief_arbiter = (
            self.ui.input_text(_("Arbitro Capo [Default: N/D]")).strip() or "N/D"
        )
        deputy_chief_arbiters = (
            self.ui.input_text(
                _("Vice Arbitri (separati da virgola) [Default: nessuno]")
            ).strip()
            or ""
        )
        # Controllo del tempo. Il valore che INVIO tiene una volta sola, con
        # la parola Default, come le domande qui sopra, dalla 10.19.60: fino
        # alla 10.19.59, e gia' nella 10.0.0, input_text lo ripeteva fra
        # parentesi quadre, [Default: 90+30] [90+30]: (decisione di Gabriele
        # dell'8 novembre 2026). INVIO tiene 90+30, come prima.
        time_control_parsed = None
        while not time_control_parsed:
            time_control_entered = (
                self.ui.input_text(
                    _("Controllo del Tempo (es. 15+10, 90+30, 3+2) [Default: 90+30]")
                ).strip()
                or "90+30"
            )
            time_control_parsed = parse_time_control(time_control_entered)
            if not time_control_parsed:
                self.ui.show_error(
                    _("Formato non valido. Usa minuti+incremento o solo minuti.")
                )

        tournament_category = classify_tournament_category(
            time_control_parsed["minutes"], time_control_parsed["increment"]
        )

        initial_board1_color_setting = "white1"
        if not self.ui.confirm(_("Bianco alla prima scacchiera del Turno 1?")):
            initial_board1_color_setting = "black1"

        from tournament import calculate_dates

        # Dalla correzione della issue 75 calculate_dates da' il calendario
        # anche con meno giorni che turni, e dalle risposte valide il None non
        # arriva piu'. Se arrivasse, la console fa come la finestra: il
        # calendario dei turni resta vuoto, un avviso lo dice, e la creazione
        # va avanti. Fino alla 10.19.73 usciva con il codice 1, e tutto quello
        # che si era scritto andava perso.
        round_dates_raw = calculate_dates(start_date, end_date, total_rounds)
        if round_dates_raw is None:
            self.ui.show_error(
                _(
                    "Il calendario dei turni non si è potuto calcolare: il torneo nasce senza le date dei turni."
                )
            )
            round_dates_raw = []

        round_dates = [RoundDate.from_dict(rd) for rd in round_dates_raw]
        tournament_id = (
            f"{sanitize_filename(new_name)}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        )

        self.tournament = Tournament(
            name=new_name,
            tournament_id=tournament_id,
            start_date=start_date,
            end_date=end_date,
            total_rounds=total_rounds,
            site=site,
            federation_code=fed_code,
            chief_arbiter=chief_arbiter,
            deputy_chief_arbiters=deputy_chief_arbiters,
            time_control=time_control_parsed,
            initial_board1_color_setting=initial_board1_color_setting,
            round_dates=round_dates,
            players=[],
            rounds=[],
            next_match_id=1,
            bye_value=0.5,
            launch_count=1,
            tournament_category=tournament_category,
        )

        # Inserimento giocatori
        existing_players = []
        while True:
            res = self.ui.input_players(
                self.players_db, existing_players, self.tournament, self.active_filename
            )
            if res is None:
                # Sospeso
                self._exit_program(0)
            self.tournament.players = res
            self.tournament.update_players_dict()

            if self.ui.confirm_player_list(self.tournament, self.players_db):
                break
            self.ui.show_message(
                _("\nReindirizzamento all'inserimento giocatori...")
            )
            existing_players = self.tournament.players

        self._completa_la_creazione()

    def _completa_la_creazione(self) -> None:
        """La creazione dopo l'iscrizione dei giocatori: valore del bye,
        abbinamenti del turno 1, cartella e salvataggio. La usano il torneo
        nuovo e la ripresa di una creazione sospesa."""
        valore_bye_suggerito = 0.5
        valore_alternativo = 1.0

        self.ui.show_message(_("Calcolo Valore del BYE secondo la regola FIDE"))
        self.ui.show_message(
            _("Il valore suggerito è: {val}").format(val=valore_bye_suggerito)
        )
        if self.ui.confirm(
            _("Accetti il valore suggerito? (No = usa {alt_val})").format(
                alt_val=valore_alternativo
            )
        ):
            self.tournament.bye_value = valore_bye_suggerito
        else:
            self.tournament.bye_value = valore_alternativo

        self.ui.show_message(
            _("Valore del BYE impostato a: {val}").format(val=self.tournament.bye_value)
        )

        min_req = self.tournament.total_rounds + 1
        if len(self.tournament.players) < min_req:
            self.ui.show_error(
                _(
                    "Numero insufficiente di giocatori ({num_players}) per {num_rounds} turni. Torneo annullato."
                ).format(
                    num_players=len(self.tournament.players),
                    num_rounds=self.tournament.total_rounds,
                )
            )
            self._exit_program(0)

        self.tournament.current_round = 1
        self.tournament.rounds = []
        self.tournament.next_match_id = 1

        self.ui.show_message(_("\nGenerazione abbinamenti per il Turno 1..."))
        # Per la generazione passiamo il dizionario temporaneo del torneo per compatibilità con il vecchio motore
        # In seguito lo modificheremo in Fase 4 per accettare direttamente il modello dati.
        torneo_dict = self.tournament.to_dict()
        matches_r1_raw = generate_pairings_for_round(torneo_dict)
        if matches_r1_raw is None:
            self.ui.show_error(
                _(
                    "ERRORE CRITICO: Fallimento generazione abbinamenti Turno 1. Torneo non avviato."
                )
            )
            self._exit_program(1)

        matches_r1 = [Match.from_dict(m) for m in matches_r1_raw]
        self.ui.play_sound("nuovo_turno", self.tournament)
        self.ui.show_message(
            _("Registrazione risultati automatici per il Turno 1 (BYE)...")
        )

        for m in matches_r1:
            if m.result == "BYE":
                bye_player = self.tournament.players_dict.get(m.white_player_id)
                if bye_player:
                    bye_player.points = self.tournament.bye_value
                    bye_player.results_history.append(
                        ResultEntry(
                            round=1,
                            opponent_id="BYE_PLAYER_ID",
                            color=None,
                            result="BYE",
                            score=self.tournament.bye_value,
                        )
                    )
                    # Aggiorna contatori
                    bye_player.received_bye_count += 1
                    bye_player.received_bye_in_round.append(1)
                    self.ui.show_message(
                        _(
                            " > Giocatore {name} (ID: {id}) ha ricevuto un BYE. Punti e storico aggiornati."
                        ).format(name=bye_player.first_name, id=bye_player.id)
                    )

        self.tournament.rounds.append(Round(round=1, matches=matches_r1))

        # La cartella di salvataggio, come nella procedura guidata della
        # finestra (manuale, sezione 4.1): quella dei report e della raccolta
        # delle partite, mentre il file del torneo sta sempre nella cartella
        # del programma: e' active_filename, dove _save_state lo scrive, e
        # all'avvio ce lo cercano l'albero della finestra e, dalla 10.19.41,
        # anche la console (vedi _select_or_create_tournament). Fino alla
        # 10.19.40 la console cercava i tornei nella cartella da cui Tornello
        # era avviato, che coincide con quella del programma soltanto se lo
        # si avvia da li'. Dalla 10.19.40 la cartella
        # proposta e' quella del programma, come nella finestra, dove con Si'
        # vanno davvero i report: fino alla 10.19.39, e gia' nella 10.0.0, era
        # la cartella da cui Tornello era stato avviato, che coincide con
        # quella del programma soltanto se lo si avvia da li' (decisione di
        # Gabriele del 7 novembre 2026). Dalla correzione della 10.19.40 la
        # domanda dice che cosa ci va, i report e la raccolta delle partite:
        # fino ad allora diceva i dati, e il file del torneo non ci va mai.
        default_path = os.path.abspath(user_data_path(""))
        if not self.ui.confirm(
            _(
                "Vuoi che i report e la raccolta delle partite vengano salvati in {}?"
            ).format(default_path)
        ):
            while True:
                custom_path = self.ui.input_text(
                    _("Inserisci il percorso di salvataggio desiderato")
                ).strip()
                if not custom_path:
                    self.ui.show_message(_("Il percorso non può essere vuoto."))
                    continue
                try:
                    if not os.path.exists(custom_path):
                        os.makedirs(custom_path, exist_ok=True)
                    test_file = os.path.join(custom_path, ".tornello_test")
                    with open(test_file, "w") as f:
                        f.write("test")
                    os.remove(test_file)
                    # Dalla 10.19.40 la cartella scelta riceve i report e la
                    # raccolta delle partite, come nella finestra, che la
                    # mette in custom_save_path e in save_path; il file del
                    # torneo, e con lui active_filename e il messaggio qui
                    # sotto, resta nella cartella del programma. Fino alla
                    # 10.19.39, e gia' nella 10.0.0, active_filename
                    # diventava un file nella cartella scelta, che non
                    # nasceva mai, perche' _save_state scriveva sempre nella
                    # cartella del programma: il messaggio Torneo creato
                    # diceva un file che non c'era, la copia di sicurezza
                    # della chiusura non si faceva, e i report andavano nella
                    # cartella del programma (decisione di Gabriele del 7
                    # novembre 2026).
                    cartella = os.path.abspath(custom_path)
                    self.tournament.custom_save_path = cartella
                    self.tournament.save_path = cartella
                    break
                except Exception as e:
                    self.ui.show_error(
                        _("Percorso non valido o non scrivibile: {}").format(e)
                    )

        self._save_state()
        self.ui.show_message(
            _("\nTorneo '{name}' creato e Turno 1 generato. File: '{filename}'").format(
                name=self.tournament.name, filename=self.active_filename
            )
        )

    def _save_state(self) -> None:
        # Il torneo si salva nel file che la console ha aperto, o creato,
        # come nella finestra: dalla 10.19.41. Fino alla 10.19.40, e gia'
        # nella 10.0.0, save_tournament riceveva soltanto il torneo, e lo
        # scriveva nel file che nasce dal nome, nella cartella del programma
        # (vedi _select_or_create_tournament).
        if self.tournament and self.active_filename:
            dict_to_save = self.tournament.to_dict()
            save_tournament(dict_to_save, filepath=self.active_filename)
            save_current_tournament_round_file(dict_to_save)
            save_standings_text(dict_to_save, final=False)

    def _main_loop(self) -> None:
        self.ui.show_message(
            _("Torneo Attivo: {name}").format(name=self.tournament.name)
        )
        self.ui.show_message(
            _("Copyright 2026, dedicato all'ASCId e al gruppo Scacchierando.")
        )

        try:
            while True:
                curr_round = self.tournament.current_round
                tot_rounds = self.tournament.total_rounds

                if curr_round > tot_rounds:
                    self.ui.show_message(
                        _("\nIl torneo '{name}' si è concluso.").format(
                            name=self.tournament.name
                        )
                    )
                    break

                self.ui.show_message(
                    _("Gestione Turno {round_num}").format(round_num=curr_round)
                )
                self.ui.display_tournament_status(self.tournament)

                round_data = next(
                    (r for r in self.tournament.rounds if r.round == curr_round), None
                )
                if not round_data:
                    self.ui.show_error(
                        _("ERRORE CRITICO: Dati turno {round_num} non trovati!").format(
                            round_num=curr_round
                        )
                    )
                    break

                round_completed = (
                    all(
                        m.result is not None or m.black_player_id is None
                        for m in round_data.matches
                    )
                    if round_data.matches
                    else False
                )

                if not round_completed:
                    modifications = self.ui.update_match_results(
                        self.tournament, self.active_filename
                    )
                    self.ui.show_message(
                        _("\nSessione di inserimento/modifica risultati terminata.")
                    )
                    if modifications:
                        self.ui.show_message(_("Salvataggio modifiche al torneo..."))
                        self._save_state()

                    if not self.ui.confirm(_("Vuoi continuare?")):
                        self.ui.show_message(
                            _("Salvataggio finale prima dell'uscita...")
                        )
                        self._save_state()
                        break
                else:
                    self.ui.show_message(
                        _("\nTurno {round_num} completato.").format(
                            round_num=curr_round
                        )
                    )
                    self.ui.play_sound("conclusione_turno", self.tournament)

                    dict_for_reports = self.tournament.to_dict()
                    append_completed_round_to_history_file(dict_for_reports, curr_round)
                    save_standings_text(dict_for_reports, final=False)

                    if curr_round == tot_rounds:
                        self.ui.show_message(
                            _(
                                "\nUltimo turno completato. Avvio finalizzazione torneo..."
                            )
                        )
                        if self._finalize_tournament():
                            self.ui.show_message(
                                _("Torneo Concluso e Finalizzato Correttamente")
                            )
                            self.tournament = None
                            self.active_filename = None
                        else:
                            self.ui.show_error(
                                _("ERRORE durante la Finalizzazione del Torneo")
                            )
                            self._save_state()
                        break
                    next_round = curr_round + 1
                    if self.ui.confirm(
                        _(
                            "\nVuoi procedere e generare gli abbinamenti per il Turno {round_num}?"
                        ).format(round_num=next_round)
                    ):
                        self.tournament.current_round = next_round
                        self.ui.show_message(
                            _(
                                "Generazione abbinamenti per il Turno {round_num}..."
                            ).format(round_num=next_round)
                        )

                        torneo_dict = self.tournament.to_dict()
                        next_matches_raw = generate_pairings_for_round(torneo_dict)

                        if next_matches_raw is None:
                            # Dalla 10.13.3 il motivo vero, e se le coppie
                            # sono esaurite il rimando alla finestra, dove il
                            # turno si compone a mano (issue 38).
                            user_action = handle_bbpairings_failure(
                                torneo_dict,
                                next_round,
                                motivo_ultimo_fallimento(torneo_dict)
                                or _("Errore durante la generazione."),
                                esaurito=abbinamento_esaurito(torneo_dict),
                            )
                            if user_action == "time_machine":
                                self.tournament.current_round = curr_round
                                torneo_dict = self.tournament.to_dict()
                                if time_machine_torneo(
                                    torneo_dict, self.active_filename
                                ):
                                    self.tournament = Tournament.from_dict(
                                        torneo_dict
                                    )
                                    self._save_state()
                                else:
                                    self.ui.show_message(
                                        _(
                                            "Time Machine annullata o fallita. Uscita per sicurezza."
                                        )
                                    )
                                    break
                                continue
                            if user_action == "terminate":
                                self.tournament.current_round = curr_round
                                self._save_state()
                                break

                        next_matches = [
                            Match.from_dict(m) for m in next_matches_raw
                        ]
                        self.ui.play_sound("nuovo_turno", self.tournament)
                        self.ui.show_message(
                            _(
                                "Registrazione risultati automatici per il Turno {round_num} (BYE)..."
                            ).format(round_num=next_round)
                        )

                        for m in next_matches:
                            if m.result == "BYE":
                                bye_player = self.tournament.players_dict.get(
                                    m.white_player_id
                                )
                                if bye_player:
                                    bye_player.points += self.tournament.bye_value
                                    bye_player.results_history.append(
                                        ResultEntry(
                                            round=next_round,
                                            opponent_id="BYE_PLAYER_ID",
                                            color=None,
                                            result="BYE",
                                            score=self.tournament.bye_value,
                                        )
                                    )
                                    bye_player.received_bye_count += 1
                                    bye_player.received_bye_in_round.append(
                                        next_round
                                    )
                                    self.ui.show_message(
                                        _(
                                            " > Giocatore {name} (ID: {id}) ha ricevuto un BYE. Punti e storico aggiornati."
                                        ).format(
                                            name=bye_player.first_name,
                                            id=bye_player.id,
                                        )
                                    )

                        self.tournament.rounds.append(
                            Round(round=next_round, matches=next_matches)
                        )
                        self._save_state()
                        self.ui.show_message(
                            _("Turno {round_num} generato e salvato.").format(
                                round_num=next_round
                            )
                        )
                    else:
                        self.ui.show_message(
                            _(
                                "Generazione prossimo turno annullata. Salvataggio stato attuale."
                            )
                        )
                        self._save_state()
                        break

        except KeyboardInterrupt:
            self.ui.show_message(_("\nOperazione interrotta dall'utente."))
            if self.tournament:
                self._save_state()
            self._exit_program(0)
        except Exception as e:
            self.ui.show_error(
                _("\nERRORE CRITICO NON GESTITO nel flusso principale: {error}").format(
                    error=e
                )
            )
            import traceback

            traceback.print_exc()
            if self.tournament:
                self._save_state()
            self._exit_program(1)

    def _finalize_tournament(self) -> bool:
        if not self.tournament:
            return False
        # Il database letto all'avvio, se non si era potuto leggere, si
        # rilegge: il blocco di un altro programma puo' essere passato. Se
        # ancora non si legge, la finalizzazione non parte, e il torneo resta
        # da concludere: creerebbe nel database tutti gli iscritti, e il file
        # sul disco perderebbe tutti gli altri giocatori (10.13.16). Le
        # schede aggiunte nel frattempo non ci sono: con il database non
        # letto nessuna si e' potuta salvare, e nessuna e' rimasta.
        if database_non_letto(self.players_db):
            self.players_db = load_players_db()
        if database_non_letto(self.players_db):
            self.ui.show_error(messaggio_database_non_letto(self.players_db))
            self.ui.show_error(
                _(
                    "La finalizzazione non parte: il torneo resta da concludere, e il database dei giocatori e l'archivio restano come sono."
                )
            )
            return False

        # Le copie di sicurezza pre_finalize_db e pre_finalize_torneo le fa
        # ui.finalize_tournament, chiamata in fondo, prima di toccare il
        # database. Fino alla 10.8.9 le faceva anche questa funzione, e la
        # seconda pre_finalize_db nasceva quando gli Elo erano gia' scritti.
        self.tournament.update_players_dict()
        if not self.tournament.players:
            self.ui.show_error(
                _("Nessun giocatore nel torneo, impossibile finalizzare.")
            )
            return False

        # Fase 1: Determina K-Factor e conta partite
        self.ui.show_message(_("Accesso al DB e calcolo K-Factor e partite giocate..."))
        giocatori_del_torneo = {q.id: q.to_dict() for q in self.tournament.players}
        cadenza_del_torneo = self.tournament.tournament_category
        for p in self.tournament.players:
            # Anche un ritirato ha il suo K, le sue partite e la sua
            # variazione, sulle partite giocate prima del ritiro, come in
            # ui.finalize_tournament (10.19.5, issue 73).
            # Il K passa dallo stesso punto della finalizzazione e della
            # colonna Elo Var. (10.13.33): fino alla 10.13.32 qui chi il
            # database non aveva prendeva 20, mentre la finalizzazione gli
            # crea la scheda e, senza un K FIDE valido, gli da' 40.
            p.k_factor = fattore_k_della_finalizzazione(
                p.to_dict(),
                self.players_db,
                self.tournament.start_date,
                cadenza_del_torneo,
            )

            # Le partite contate come in ui.finalize_tournament: dalla
            # 10.13.53 senza i forfait (articolo 5.1 del regolamento FIDE
            # sul rating, issue 65), dalla 10.19.5 nei rapid e nei blitz
            # senza quelle della regola dei 600 punti (issue 73).
            p.games_this_tournament = partite_giocate_nel_torneo(
                giocatori_del_torneo[p.id], giocatori_del_torneo, cadenza_del_torneo
            )

        # Fase 2: Calcola spareggi
        self.ui.show_message(
            _("Ricalcolo finale Buchholz, ARO, Performance Rating, Variazione Elo...")
        )
        # Riconvertiamo a dizionario temporaneamente per le vecchie librerie pure di calcolo
        torneo_dict = self.tournament.to_dict()
        torneo_dict["players_dict"] = {
            p.id: p.to_dict() for p in self.tournament.players
        }

        for p in self.tournament.players:
            if p.withdrawn:
                p.buchholz = 0.0
                p.buchholz_cut1 = None
                p.aro = None
                p.performance_rating = None
                p.elo_change = calculate_elo_change(
                    p.to_dict(), torneo_dict["players_dict"], cadenza_del_torneo
                )
                continue

            p.buchholz = compute_buchholz(p.id, torneo_dict)
            p.buchholz_cut1 = compute_buchholz_cut1(p.id, torneo_dict)
            p.aro = compute_aro(p.id, torneo_dict)
            p.performance_rating = calculate_performance_rating(
                p.to_dict(), torneo_dict["players_dict"]
            )
            p.elo_change = calculate_elo_change(
                p.to_dict(), torneo_dict["players_dict"], cadenza_del_torneo
            )

        # Fase 3: Ordinamento dinamico basato sui criteri di spareggio configurati
        self.ui.show_message(_("Ordinamento classifica finale..."))

        # Leggi i criteri di spareggio dal torneo con retrocompatibilità
        raw_tiebreaks = torneo_dict.get("tiebreaks", None)
        if raw_tiebreaks is None:
            tiebreak_entries = get_default_tiebreaks()
        elif raw_tiebreaks and isinstance(raw_tiebreaks[0], str):
            tiebreak_entries = migrate_old_tiebreaks(raw_tiebreaks)
        else:
            tiebreak_entries = raw_tiebreaks

        def sort_key_final(player: Player):
            points = float(player.points)
            status_val = 0 if player.withdrawn else 1
            sort_tuple = [-points, -status_val]

            # Applica dinamicamente ogni criterio di spareggio configurato
            for entry in tiebreak_entries:
                if isinstance(entry, dict):
                    key = entry.get("key", "")
                    modifiers = entry.get("modifiers", {})
                else:
                    key = str(entry)
                    modifiers = {}
                val = compute_tiebreak_value(player.id, torneo_dict, key, modifiers)
                sort_tuple.append(-(float(val) if val is not None else 0.0))

            return tuple(sort_tuple)

        players_sorted = sorted(self.tournament.players, key=sort_key_final)
        # Le posizioni con la regola di ui.finalize_tournament e della
        # classifica: stessa posizione soltanto a parita' di punti e di
        # tutti i criteri (10.13.35). Fino alla 10.13.34 qui la chiave
        # escludeva i punti, e due giocatori con punti diversi e spareggi
        # uguali avevano la stessa posizione. I ritirati restano senza.
        posizioni_finali = posizioni_con_i_pari_merito(
            players_sorted, sort_key_final, lambda g: g.withdrawn
        )
        for p_item, posizione in zip(players_sorted, posizioni_finali, strict=True):
            p_item.final_rank = posizione

        self.tournament.players = players_sorted
        self.tournament.update_players_dict()

        # Elo, partite, storico e medaglie li scrive nel database soltanto
        # ui.finalize_tournament, come nella finestra. Fino alla 10.8.9 qui
        # c'era un primo aggiornamento di Elo e partite, salvato su disco, e
        # poi ui.finalize_tournament li sommava una seconda volta: in console
        # ogni giocatore riceveva le partite due volte, e due volte la
        # variazione Elo, nei tornei standard tutte e due sull'Elo principale,
        # nei rapid e nei blitz una su quello della cadenza e una sul
        # principale. Dalla 10.13.4 ui.finalize_tournament mette la
        # variazione sull'Elo della cadenza, per la console e per la finestra
        # insieme: la 10.8.10 l'aveva lasciata su current_elo in via
        # provvisoria.

        # Archiviazione
        # Richiama la finalizzazione/archiviazione dei report
        # Per compatibilità, creiamo una versione temporanea dict e richiamiamo ui.finalize_tournament
        # o lo facciamo direttamente noi. La finalizzazione sposta i file.
        # Facciamolo tramite ui per non duplicare i percorsi di spostamento
        from ui import finalize_tournament

        return finalize_tournament(
            self.tournament.to_dict(), self.players_db, self.active_filename
        )

    def _exit_program(self, code: int = 0) -> None:
        from utils import copie_di_chiusura

        copie_di_chiusura(self.active_filename)
        # Tempo massimo invece di attesa senza limite: vedi il commento
        # gemello in gui/main_frame.py on_close.
        self.ui.play_sound("chiusura", self.tournament, sync=1.5)
        import sys

        sys.exit(code)
