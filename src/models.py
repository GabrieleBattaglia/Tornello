import copy
from dataclasses import dataclass, field
from typing import Any

from gironi import SVIZZERO


@dataclass
class ResultEntry:
    round: int
    opponent_id: str
    color: str | None  # "white", "black", or None (for BYE)
    result: str  # "1-0", "0-1", "1/2-1/2", etc.
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "round": self.round,
            "opponent_id": self.opponent_id,
            "color": self.color,
            "result": self.result,
            "score": self.score,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ResultEntry":
        return cls(
            round=d.get("round", 0),
            opponent_id=d.get("opponent_id", ""),
            color=d.get("color"),
            result=d.get("result", ""),
            score=float(d.get("score", 0.0)),
        )


@dataclass
class Player:
    id: str
    first_name: str
    last_name: str
    # None per un Elo di partenza null, come nel json: vedi from_dict.
    initial_elo: float | None
    fide_title: str = ""
    sex: str = "m"
    federation: str = "ITA"
    fide_id_num_str: str = "0"
    birth_date: str = "1900-01-01"
    points: float = 0.0
    results_history: list[ResultEntry] = field(default_factory=list)
    opponents: set[str] = field(default_factory=set)
    white_games: int = 0
    black_games: int = 0
    last_color: str | None = None
    consecutive_white: int = 0
    consecutive_black: int = 0
    received_bye_count: int = 0
    received_bye_in_round: list[int] = field(default_factory=list)
    buchholz: float = 0.0
    buchholz_cut1: float | None = None
    # L'ARO si ricalcola ogni volta che serve, dallo storico: il valore
    # salvato e' la fotografia scritta con la classifica, come il Buchholz, e
    # nessun calcolo lo rilegge. Dalla 10.8.3 il modello lo conserva, cosi' il
    # json salvato dalla console ha le stesse chiavi di quello della finestra,
    # e l'ARO che la finalizzazione della console assegna al giocatore arriva
    # nel dizionario come gli altri spareggi (issue 56).
    aro: float | None = None
    performance_rating: float | None = None
    elo_change: float | None = None
    k_factor: int | None = None
    games_this_tournament: int = 0
    downfloat_count: int = 0
    final_rank: int | None = None
    withdrawn: bool = False
    display_rank: int | None = None

    # Issue #14: Fallback Elo and complete FIDE fields
    elo_club: float | None = None
    elo_rapid: float | None = None
    elo_blitz: float | None = None
    fide_k_factor: int | None = None
    fide_rapid_k: int | None = None
    fide_blitz_k: int | None = None
    fide_standard_games: int = 0
    fide_rapid_games: int = 0
    fide_blitz_games: int = 0
    w_title: str = ""
    o_title: str = ""
    foa_title: str = ""
    flag: str = ""
    current_elo: float = 1399.0
    gender: str = "M"
    # Il numero avuto al sorteggio di un girone all'italiana, da 1 (issue 92).
    # None negli svizzeri e prima del sorteggio, e allora la chiave non si
    # scrive: i giocatori degli svizzeri restano scritti come prima.
    draw_number: int | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "id": self.id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "initial_elo": self.initial_elo,
            "fide_title": self.fide_title,
            "sex": self.sex,
            "gender": self.gender,
            "federation": self.federation,
            "fide_id_num_str": self.fide_id_num_str,
            "birth_date": self.birth_date,
            "points": self.points,
            "results_history": [r.to_dict() for r in self.results_history],
            "opponents": list(self.opponents),
            "white_games": self.white_games,
            "black_games": self.black_games,
            "last_color": self.last_color,
            "consecutive_white": self.consecutive_white,
            "consecutive_black": self.consecutive_black,
            "received_bye_count": self.received_bye_count,
            "received_bye_in_round": self.received_bye_in_round,
            "buchholz": self.buchholz,
            "buchholz_cut1": self.buchholz_cut1,
            "aro": self.aro,
            "performance_rating": self.performance_rating,
            "elo_change": self.elo_change,
            "k_factor": self.k_factor,
            "games_this_tournament": self.games_this_tournament,
            "downfloat_count": self.downfloat_count,
            "final_rank": self.final_rank,
            "withdrawn": self.withdrawn,
            "display_rank": self.display_rank,
            "elo_club": self.elo_club,
            "elo_rapid": self.elo_rapid,
            "elo_blitz": self.elo_blitz,
            "fide_k_factor": self.fide_k_factor,
            "fide_rapid_k": self.fide_rapid_k,
            "fide_blitz_k": self.fide_blitz_k,
            "fide_standard_games": self.fide_standard_games,
            "fide_rapid_games": self.fide_rapid_games,
            "fide_blitz_games": self.fide_blitz_games,
            "w_title": self.w_title,
            "o_title": self.o_title,
            "foa_title": self.foa_title,
            "flag": self.flag,
            "current_elo": self.current_elo,
        }
        if self.draw_number is not None:
            d["draw_number"] = self.draw_number
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Player":
        history_list = d.get("results_history", [])
        results_history = [ResultEntry.from_dict(h) for h in history_list]
        opponents = set(d.get("opponents", []))

        raw_sex = d.get("sex") or d.get("gender") or "m"
        sex_val = str(raw_sex).strip().lower()
        if sex_val not in ("m", "w", "f"):
            sex_val = "m"
        gender_val = "W" if sex_val in ("w", "f") else "M"
        sex_val = "w" if gender_val == "W" else "m"

        # Un Elo di partenza null, "initial_elo": null, che i file del
        # programma non hanno ma un file del torneo scritto a mano puo'
        # avere, resta None, come nella finestra, che tiene il torneo nei
        # dizionari del json: nei conti vale DEFAULT_ELO, 1399, con
        # elo_nei_conti di utils, per l'utente si scrive ?, e il file del
        # torneo lo tiene null. Dalla correzione della issue 83 (decisione di
        # Gabriele del 21 dicembre 2026): fino alla 10.19.73 diventava l'Elo
        # standard del giocatore nel torneo, current_elo, o 1399, la console
        # lo scriveva nel file al primo salvataggio, e la sua finalizzazione
        # dava al database un risultato diverso da quella della finestra.
        # Dalla correzione della issue 97 vale lo stesso per una chiave che
        # manca, e la console la scrive null al primo salvataggio; uno 0 e gli
        # altri valori restano come prima.
        initial_elo = d.get("initial_elo")
        if initial_elo is not None:
            initial_elo = float(initial_elo or d.get("current_elo") or 1399.0)

        return cls(
            id=d.get("id", ""),
            first_name=d.get("first_name", ""),
            last_name=d.get("last_name", ""),
            initial_elo=initial_elo,
            fide_title=d.get("fide_title", ""),
            sex=sex_val,
            gender=gender_val,
            federation=d.get("federation", "ITA"),
            fide_id_num_str=d.get("fide_id_num_str", "0"),
            birth_date=d.get("birth_date", "1900-01-01"),
            points=float(d.get("points", 0.0)),
            results_history=results_history,
            opponents=opponents,
            white_games=int(d.get("white_games", 0)),
            black_games=int(d.get("black_games", 0)),
            last_color=d.get("last_color"),
            consecutive_white=int(d.get("consecutive_white", 0)),
            consecutive_black=int(d.get("consecutive_black", 0)),
            received_bye_count=int(d.get("received_bye_count", 0)),
            received_bye_in_round=list(d.get("received_bye_in_round", [])),
            buchholz=float(d.get("buchholz", 0.0)),
            buchholz_cut1=d.get("buchholz_cut1"),
            aro=d.get("aro"),
            performance_rating=d.get("performance_rating"),
            elo_change=d.get("elo_change"),
            k_factor=d.get("k_factor"),
            games_this_tournament=int(d.get("games_this_tournament", 0)),
            downfloat_count=int(d.get("downfloat_count", 0)),
            final_rank=d.get("final_rank"),
            withdrawn=bool(d.get("withdrawn", False)),
            display_rank=d.get("display_rank"),
            elo_club=d.get("elo_club"),
            elo_rapid=d.get("elo_rapid"),
            elo_blitz=d.get("elo_blitz"),
            fide_k_factor=d.get("fide_k_factor"),
            fide_rapid_k=d.get("fide_rapid_k"),
            fide_blitz_k=d.get("fide_blitz_k"),
            fide_standard_games=int(d.get("fide_standard_games", 0)),
            fide_rapid_games=int(d.get("fide_rapid_games", 0)),
            fide_blitz_games=int(d.get("fide_blitz_games", 0)),
            w_title=d.get("w_title", ""),
            o_title=d.get("o_title", ""),
            foa_title=d.get("foa_title", ""),
            flag=d.get("flag", ""),
            current_elo=float(d.get("current_elo") or d.get("initial_elo") or 1399.0),
            draw_number=d.get("draw_number"),
        )


@dataclass
class Match:
    id: int
    round: int
    white_player_id: str
    black_player_id: str | None  # None if BYE
    result: str | None = (
        None  # "1-0", "0-1", "1/2-1/2", "1-F", "F-1", "0-0F", "BYE", or None
    )
    is_scheduled: bool = False
    schedule_info: dict[str, Any] | None = None
    pgn: str | None = None
    # Vero per una partita di un girone chiusa dal ritiro di un giocatore, che
    # torna da giocare se il ritiro si annulla (issue 92).
    forfeit_by_withdrawal: bool = False
    # Nei soli tornei a squadre (issue 92, seconda parte): di quale incontro
    # del turno e' la partita, su quale scacchiera si gioca, e se e' stata
    # chiusa assegnando l'incontro a tavolino. In quei tornei il Bianco, il
    # Nero o tutti e due possono mancare, None, e il risultato e' un forfait.
    team_match_id: int | None = None
    board: int | None = None
    forfeit_by_award: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = {
            "id": self.id,
            "round": self.round,
            "white_player_id": self.white_player_id,
            "black_player_id": self.black_player_id,
            "result": self.result,
            "is_scheduled": self.is_scheduled,
        }
        if self.schedule_info is not None:
            d["schedule_info"] = self.schedule_info
        if self.pgn is not None:
            d["pgn"] = self.pgn
        if self.forfeit_by_withdrawal:
            d["forfeit_by_withdrawal"] = True
        if self.team_match_id is not None:
            d["team_match_id"] = self.team_match_id
            d["board"] = self.board
        if self.forfeit_by_award:
            d["forfeit_by_award"] = True
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Match":
        return cls(
            id=d.get("id", 0),
            round=d.get("round", 0),
            white_player_id=d.get("white_player_id", ""),
            black_player_id=d.get("black_player_id"),
            result=d.get("result"),
            is_scheduled=d.get("is_scheduled", False),
            schedule_info=d.get("schedule_info"),
            pgn=d.get("pgn"),
            forfeit_by_withdrawal=bool(d.get("forfeit_by_withdrawal", False)),
            team_match_id=d.get("team_match_id"),
            board=d.get("board"),
            forfeit_by_award=bool(d.get("forfeit_by_award", False)),
        )


@dataclass
class RoundDate:
    round: int
    start_date: str
    end_date: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "round": self.round,
            "start_date": self.start_date,
            "end_date": self.end_date,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RoundDate":
        return cls(
            round=d.get("round", 0),
            start_date=d.get("start_date", ""),
            end_date=d.get("end_date", ""),
        )


@dataclass
class Round:
    round: int
    matches: list[Match] = field(default_factory=list)
    # Dalla 10.12.0: vero per un turno composto a mano dall'arbitro, perche'
    # bbpPairings non trovava un abbinamento valido (issue 38). Nel json la
    # chiave compare solo quando e' vera, e un file che non la ha vale falso:
    # i turni del motore restano scritti come prima.
    manual_pairing: bool = False
    # Gli incontri di un turno a squadre, nell'ordine dei tavoli, con la forma
    # che da' squadre.nuovo_incontro; None negli altri tornei, dove la chiave
    # non si scrive (issue 92, seconda parte).
    team_matches: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {"round": self.round, "matches": [m.to_dict() for m in self.matches]}
        if self.manual_pairing:
            d["manual_pairing"] = True
        if self.team_matches is not None:
            d["team_matches"] = copy.deepcopy(self.team_matches)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Round":
        matches_list = d.get("matches", [])
        matches = [Match.from_dict(m) for m in matches_list]
        return cls(
            round=d.get("round", 0),
            matches=matches,
            manual_pairing=bool(d.get("manual_pairing", False)),
            team_matches=copy.deepcopy(d.get("team_matches")),
        )


@dataclass
class Tournament:
    name: str
    tournament_id: str
    start_date: str
    end_date: str
    total_rounds: int
    site: str = "Online"
    federation_code: str = "ITA"
    chief_arbiter: str = "N/D"
    deputy_chief_arbiters: str = ""
    time_control: Any = "Standard"  # Issue #12: string or dict
    initial_board1_color_setting: str = "white1"
    # Vero se il colore l'ha sorteggiato Tornello, dalla 12.0.9.
    initial_board1_color_drawn: bool = False
    round_dates: list[RoundDate] = field(default_factory=list)
    players: list[Player] = field(default_factory=list)
    rounds: list[Round] = field(default_factory=list)
    next_match_id: int = 1
    bye_value: float = 0.5
    launch_count: int = 0
    schema_version: int = 1
    tournament_category: str = "standard"  # Issue #13
    current_round: int = 1
    concluded: bool = False
    custom_save_path: str = ""
    save_path: str = ""
    # I criteri di spareggio scelti dall'arbitro, come li scrive la finestra
    # degli spareggi: una lista di voci {"key", "modifiers"}, oppure, nei file
    # vecchi, di nomi. None vuol dire mai scelti, cioe' quelli predefiniti, e
    # la chiave non si scrive. Fino alla 10.8.2 il modello non li conosceva:
    # la console classificava e finalizzava con quelli predefiniti, e salvando
    # li perdeva (issue 56). Il formato vecchio resta com'e': lo convertono
    # migrate_old_tiebreaks e chi li legge.
    tiebreaks: list[Any] | None = None
    # Vero per un torneo la cui iscrizione dei giocatori e' stata sospesa
    # dalla console, con la S alla fine dell'inserimento: il controller lo
    # riconosce e fa riprendere la creazione. Nel json la chiave compare
    # solo quando e' vera, come manual_pairing dei turni. Fino alla 10.13.48
    # il modello non la conosceva e la scartava: la ripresa non partiva
    # mai, e il torneo si apriva come se l'iscrizione fosse finita (issue 60).
    creation_suspended: bool = False
    # La tipologia del torneo (issue 92): svizzero, oppure girone all'italiana
    # di sola andata o di andata e ritorno, con i valori di gironi.py. Nel
    # json la chiave compare solo quando il torneo non e' uno svizzero, cosi'
    # i file degli svizzeri restano quelli di prima; un file che non la ha e'
    # uno svizzero.
    tournament_type: str = SVIZZERO
    # Le impostazioni e le squadre di un torneo a squadre, con la forma che
    # hanno in squadre.py; None negli altri tornei, e allora le chiavi non si
    # scrivono (issue 92, seconda parte).
    team_settings: dict[str, Any] | None = None
    teams: list[dict[str, Any]] | None = None

    # players_dict is a cache of player objects, not saved directly to file
    players_dict: dict[str, Player] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self):
        self.update_players_dict()

    def update_players_dict(self):
        self.players_dict = {p.id: p for p in self.players}

    def to_dict(self) -> dict[str, Any]:
        d = {
            "launch_count": self.launch_count,
            "name": self.name,
            "tournament_id": self.tournament_id,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "total_rounds": self.total_rounds,
            "site": self.site,
            "federation_code": self.federation_code,
            "chief_arbiter": self.chief_arbiter,
            "deputy_chief_arbiters": self.deputy_chief_arbiters,
            "time_control": self.time_control,
            "initial_board1_color_setting": self.initial_board1_color_setting,
            "round_dates": [rd.to_dict() for rd in self.round_dates],
            "players": [p.to_dict() for p in self.players],
            "rounds": [r.to_dict() for r in self.rounds],
            "next_match_id": self.next_match_id,
            "bye_value": self.bye_value,
            "schema_version": self.schema_version,
            "tournament_category": self.tournament_category,
            "current_round": self.current_round,
            "concluded": self.concluded,
            "custom_save_path": self.custom_save_path,
            "save_path": self.save_path,
        }
        # Una copia: il dizionario va ai calcoli e al salvataggio, e le voci
        # hanno dentro il dizionario dei modificatori.
        if self.tiebreaks is not None:
            d["tiebreaks"] = copy.deepcopy(self.tiebreaks)
        if self.initial_board1_color_drawn:
            d["initial_board1_color_drawn"] = True
        if self.creation_suspended:
            d["creation_suspended"] = True
        if self.tournament_type != SVIZZERO:
            d["tournament_type"] = self.tournament_type
        if self.team_settings is not None:
            d["team_settings"] = copy.deepcopy(self.team_settings)
        if self.teams is not None:
            d["teams"] = copy.deepcopy(self.teams)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Tournament":
        rd_list = d.get("round_dates", [])
        round_dates = [RoundDate.from_dict(rd) for rd in rd_list]

        p_list = d.get("players", [])
        players = [Player.from_dict(p) for p in p_list]

        r_list = d.get("rounds", [])
        rounds = [Round.from_dict(r) for r in r_list]

        return cls(
            name=d.get("name", "Torneo Sconosciuto"),
            tournament_id=d.get("tournament_id", ""),
            start_date=d.get("start_date", ""),
            end_date=d.get("end_date", ""),
            total_rounds=int(d.get("total_rounds", 0)),
            site=d.get("site", "Online"),
            federation_code=d.get("federation_code", "ITA"),
            chief_arbiter=d.get("chief_arbiter", "N/D"),
            deputy_chief_arbiters=d.get("deputy_chief_arbiters", ""),
            time_control=d.get("time_control", "Standard"),
            initial_board1_color_setting=d.get(
                "initial_board1_color_setting", "white1"
            ),
            initial_board1_color_drawn=bool(d.get("initial_board1_color_drawn", False)),
            round_dates=round_dates,
            players=players,
            rounds=rounds,
            next_match_id=int(d.get("next_match_id", 1)),
            bye_value=float(d.get("bye_value", 0.5)),
            launch_count=int(d.get("launch_count", 0)),
            schema_version=int(d.get("schema_version", 1)),
            tournament_category=d.get("tournament_category", "standard"),
            current_round=int(d.get("current_round", 1)),
            concluded=bool(d.get("concluded", False)),
            custom_save_path=d.get("custom_save_path", ""),
            save_path=d.get("save_path", ""),
            tiebreaks=copy.deepcopy(d.get("tiebreaks")),
            creation_suspended=bool(d.get("creation_suspended", False)),
            tournament_type=d.get("tournament_type") or SVIZZERO,
            team_settings=copy.deepcopy(d.get("team_settings")),
            teams=copy.deepcopy(d.get("teams")),
        )
