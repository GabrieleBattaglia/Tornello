import io

import chess.pgn


def validate_pgn_helper(text):
    text = text.strip()
    if not text:
        return True
    pgn_io = io.StringIO(text)
    try:
        game = chess.pgn.read_game(pgn_io)
        if game is None:
            return False
        if game.errors:
            return False
        has_moves = any(True for _ in game.mainline_moves())
        has_brackets = "[" in text and "]" in text
        if not has_moves and not has_brackets:
            return False
        return True
    except Exception:
        return False


def test_validate_pgn_valid_moves():
    pgn_data = "1. e4 e5 2. Nf3 Nc6 3. Bb5"
    assert validate_pgn_helper(pgn_data) is True


def test_validate_pgn_valid_headers():
    pgn_data = '[Event "Test Event"]\n[Result "*"]\n*'
    assert validate_pgn_helper(pgn_data) is True


def test_validate_pgn_invalid_moves():
    pgn_data = "1. e5 e4"  # Black e5 on move 1 is illegal
    assert validate_pgn_helper(pgn_data) is False


def test_validate_pgn_random_text():
    pgn_data = "this is some random text that is not a pgn"
    assert validate_pgn_helper(pgn_data) is False


def test_validate_pgn_empty():
    assert validate_pgn_helper("") is True


def test_pgn_header_injection():
    pgn_data = "1. e4 e5 2. Nf3 Nc6"
    game = chess.pgn.read_game(io.StringIO(pgn_data))
    assert game is not None

    # Inject tournament tags
    game.headers["Event"] = "Spring Tournament"
    game.headers["Site"] = "Rome, ITA"
    game.headers["Date"] = "2026.07.02"
    game.headers["Round"] = "3"
    game.headers["White"] = "Rossi, Mario"
    game.headers["Black"] = "Bianchi, Luigi"
    game.headers["Result"] = "1-0"
    game.headers["WhiteElo"] = "1650"
    game.headers["BlackElo"] = "1420"

    exporter = chess.pgn.StringExporter(headers=True, comments=True, variations=True)
    modified = game.accept(exporter)

    # Reload and assert headers are present
    reloaded_game = chess.pgn.read_game(io.StringIO(modified))
    assert reloaded_game.headers["Event"] == "Spring Tournament"
    assert reloaded_game.headers["Site"] == "Rome, ITA"
    assert reloaded_game.headers["Date"] == "2026.07.02"
    assert reloaded_game.headers["Round"] == "3"
    assert reloaded_game.headers["White"] == "Rossi, Mario"
    assert reloaded_game.headers["Black"] == "Bianchi, Luigi"
    assert reloaded_game.headers["Result"] == "1-0"
    assert reloaded_game.headers["WhiteElo"] == "1650"
    assert reloaded_game.headers["BlackElo"] == "1420"


# Issue 95: il PGN che Tornello tiene nel torneo e nella raccolta e' lo
# stesso con python-chess 1.11 e con python-chess 2. La partita ha un
# commento su righe sue, uno con gli spazi intorno, due di fila dopo una
# mossa, uno in una variante e uno di soli spazi.
INTESTAZIONI = (
    '[Event "Prova"]\n[Site "N/D"]\n[Date "2026.12.13"]\n[Round "1"]\n'
    '[White "Bianchi, Bruno"]\n[Black "Verdi, Vera"]\n'
)
COMMENTATA = (
    INTESTAZIONI + '[Result "1-0"]\n\n'
    "1. e4 {\nbella mossa\n} e5 {   con spazi   } 2. Nf3 { uno } { due } (2. f4 { gambetto }) Nc6 {   } 3. Bb5 $1 1-0"
)
MOSSE_RIPULITE = (
    "1. e4 { bella mossa } 1... e5 { con spazi } 2. Nf3 { uno due } ( 2. f4\n"
    "{ gambetto } ) 2... Nc6 3. Bb5 $1 "
)


def test_il_pgn_del_torneo_ha_i_commenti_ripuliti_con_le_due_versioni():
    """python-chess 2 lascia gli spazi e gli a capo ai bordi dei commenti e
    ripete le graffe per i commenti di fila; la 1.11 li toglieva e li
    univa. Da pgn_in_testo esce sempre il testo della 1.11 (decisione di
    Gabriele del 13 dicembre 2026)."""
    from tournament import pgn_in_testo

    partita = chess.pgn.read_game(io.StringIO(COMMENTATA))
    assert pgn_in_testo(partita) == INTESTAZIONI + '[Result "1-0"]\n\n' + MOSSE_RIPULITE + "1-0"


def test_il_pgn_senza_risultato_ha_gli_stessi_commenti_e_non_cambia_piu():
    from tournament import pgn_senza_risultato

    senza = pgn_senza_risultato(COMMENTATA)
    assert senza == INTESTAZIONI + '[Result "*"]\n\n' + MOSSE_RIPULITE + "*"
    # Tolto un'altra volta, per esempio dopo un secondo CANC, resta uguale:
    # la raccolta riconosce la stessa partita dal testo.
    assert pgn_senza_risultato(senza) == senza


def test_una_partita_senza_commenti_esce_come_dalla_libreria():
    from tournament import pgn_in_testo

    partita = chess.pgn.read_game(io.StringIO("1. e4 e5 (1... c5 2. Nf3) 2. Nf3 $1 Nc6 1/2-1/2"))
    libreria = chess.pgn.StringExporter(headers=True, comments=True, variations=True)
    assert pgn_in_testo(partita) == partita.accept(libreria)


def test_solo_tournament_esporta_i_pgn():
    """Una guardia sui sorgenti: l'esportatore di python-chess si nomina
    solo in pgn_in_testo, cosi' nessun punto di Tornello scrive un PGN che
    cambia con la versione della libreria. Nemmeno il commento dei nodi,
    che nella 2 e' una lista con un altro nome."""
    import os
    import re

    radice = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    vietati = re.compile(r"StringExporter|FileExporter|\.(starting_)?comments?\b")
    trovati = []
    cartelle = [os.path.join(radice, "src")]
    sorgenti = [os.path.join(radice, nome) for nome in os.listdir(radice) if nome.endswith(".py")]
    for cartella in cartelle:
        for dove, _cartelle, nomi in os.walk(cartella):
            sorgenti += [os.path.join(dove, nome) for nome in nomi if nome.endswith(".py")]
    for percorso in sorgenti:
        relativo = os.path.relpath(percorso, radice)
        with open(percorso, encoding="utf-8") as flusso:
            for numero, riga in enumerate(flusso, 1):
                if vietati.search(riga):
                    trovati.append(f"{relativo}:{numero}")
    permessi = [riga for riga in trovati if riga.startswith(os.path.join("src", "tournament.py") + ":")]
    assert [riga for riga in trovati if riga not in permessi] == []
    # In tournament.py il nome sta in pgn_in_testo, una volta sola.
    assert len(permessi) == 1
