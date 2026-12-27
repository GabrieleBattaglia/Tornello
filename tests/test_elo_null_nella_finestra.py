"""Un Elo null nella finestra principale, dalla correzione della issue 78.

Un file di torneo scritto a mano puo' avere l'Elo di partenza di un
iscritto null, "initial_elo": null; i file del programma non lo hanno.
Fino alla 10.19.73, e gia' nella 10.0.0, la finestra lo passava a int(): il
torneo non si apriva, con il messaggio Apertura non riuscita e il suono
dell'errore, e il ridisegno dell'albero si fermava a meta' con un TypeError,
anche senza un torneo aperto, finche' il file restava nella cartella. Lo
stesso int() c'era nell'elenco e nella scheda degli iscritti, nel dettaglio
della partita e nelle intestazioni WhiteElo e BlackElo del PGN incollato
nella finestra del risultato. Adesso l'Elo null si scrive ?, come nei file
dei dettagli dei turni dalla 10.19.65, con elo_intero_da_scrivere di utils,
e nel PGN con il trattino, -, come vuole lo standard del PGN (decisione di
Gabriele del 21 dicembre 2026); gli altri Elo restano interi, come prima,
anche quelli con il punto zero, e quelli con i decimali si troncano, come
faceva int(): 1612 per 1612.5.
Le prove girano sulla finestra principale vera, mai mostrata, con il
torneo Canc di test_canc_nell_albero, i messaggi finti, che annotano titolo
e testo, e i suoni annotati. Tutto sta nella cartella temporanea della
prova."""

import json
from types import SimpleNamespace

import pytest
from test_canc_nell_albero import _domande, _partita, _torneo, principale, suoni  # noqa: F401

# Un Elo che nel file del torneo manca del tutto, senza la chiave.
MANCA = object()

# Le voci del ramo iscritti del torneo Canc con l'Elo di Neri null, quello
# di Verdi con il punto zero, come lo tiene un torneo nato nella finestra, e
# quello di Ferrari con i decimali, troncato come faceva int().
ISCRITTI_NELL_ALBERO = [
    "Bianchi Luca (Elo: 1500, Naz: ITA)",
    "Verdi Anna (Elo: 1500, Naz: ITA)",
    "Neri Paolo (Elo: ?, Naz: ITA)",
    "Russo Marco (Elo: 1500, Naz: ITA)",
    "Ferrari Elena (Elo: 1612, Naz: ITA)",
    "aggiungi giocatore",
]


@pytest.fixture(params=["null", "manca"], autouse=True)
def come(request, monkeypatch):
    """L'Elo di partenza null, oppure senza la chiave nel file del torneo:
    dalla correzione della issue 97 le due forme danno le stesse righe e gli
    stessi numeri. Fino alla 10.20.0 un Elo che mancava si scriveva 1399 o 0,
    e gli avversari lasciavano fuori la partita dai loro conti."""
    monkeypatch.setitem(COME, "manca", request.param == "manca")
    return request.param


COME = {"manca": False}


def _senza_elo(giocatore, chiave="initial_elo"):
    """Toglie l'Elo al giocatore, nella forma della prova."""
    giocatore[chiave] = None
    if COME["manca"]:
        del giocatore[chiave]


def _torneo_con_l_elo_null():
    """Il torneo Canc con l'Elo di partenza e l'Elo attuale di Neri null,
    come in un file scritto a mano, l'Elo di Verdi con il punto zero e
    quello di Ferrari con i decimali, che una modifica a mano puo' dare."""
    torneo = _torneo()
    neri = torneo["players_dict"]["NER"]
    _senza_elo(neri)
    neri["current_elo"] = None
    torneo["players_dict"]["VER"]["initial_elo"] = 1500.0
    torneo["players_dict"]["FER"]["initial_elo"] = 1612.5
    return torneo


def test_la_funzione_che_scrive_l_elo():
    """elo_intero_da_scrivere di utils, dalla correzione della issue 78:
    intero, come int(), anche con il punto zero o i decimali, ? per un Elo
    null, e com'e' un valore che non e' un numero."""
    from utils import elo_intero_da_scrivere

    casi = [(1844, 1844), (1844.0, 1844), (1612.5, 1612), ("1600", 1600), (0, 0), (None, "?"), ("?", "?"), ("N/D", "N/D")]
    assert [(elo, elo_intero_da_scrivere(elo)) for elo, _atteso in casi] == casi


def _scrivi(torneo):
    """Il torneo nel suo file, nella cartella del programma deviata nella
    cartella della prova: il percorso e i byte."""
    from config import user_data_path

    percorso = user_data_path("Tornello - Canc.json")
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in torneo.items() if k != "players_dict"}, f)
    with open(percorso, "rb") as f:
        return percorso, f.read()


def _figli(principale, **dati):  # noqa: F811
    """I testi delle voci figlie della voce dell'albero con i dati dati."""
    albero = principale.tree_ctrl
    voce = principale._find_matching_item(principale.tree_root, dati)
    assert voce and voce.IsOk(), dati
    testi = []
    figlio, segno = albero.GetFirstChild(voce)
    while figlio.IsOk():
        testi.append(albero.GetItemText(figlio))
        figlio, segno = albero.GetNextChild(voce, segno)
    return testi


def _area_centrale(principale):  # noqa: F811
    return principale.main_text.GetValue().splitlines()


def test_il_torneo_si_apre(principale, suoni, monkeypatch):  # noqa: F811
    """Il torneo con l'Elo null si apre, senza messaggi e senza il suono
    dell'errore, e l'albero e' intero: gli iscritti, con ? per Neri, i turni,
    la classifica e le partite in PGN. Il file resta com'era."""
    percorso, prima = _scrivi(_torneo_con_l_elo_null())
    domande = _domande(monkeypatch)
    suoni.clear()

    principale.load_tournament(percorso)

    assert [(d.titolo, d.testo) for d in domande.aperte] == []
    assert "errore" not in suoni
    assert principale.current_tournament is not None
    assert principale._e_il_torneo_aperto(percorso)
    assert principale.last_status_msg == "Torneo 'Canc' caricato con successo."
    assert _figli(principale, action="show_players", filepath=principale.active_filename) == ISCRITTI_NELL_ALBERO
    assert _figli(principale, action="select_tournament", filepath=principale.active_filename)[-4:] == [
        "turni (2)",
        "Classifica",
        "regole di spareggio",
        "Partite PGN (1)",
    ]
    with open(percorso, "rb") as f:
        assert f.read() == prima


def test_l_albero_senza_un_torneo_aperto(principale, suoni, monkeypatch):  # noqa: F811
    """Con il file nella cartella e nessun torneo aperto il ridisegno
    dell'albero arriva in fondo: il torneo ha la sua voce, con gli iscritti,
    e la voce Nuovo torneo c'e'. Nessun torneo si apre."""
    percorso, _prima = _scrivi(_torneo_con_l_elo_null())
    domande = _domande(monkeypatch)
    suoni.clear()

    principale.populate_tree()

    assert domande.aperte == []
    assert principale.current_tournament is None
    assert _figli(principale, action="show_players", filepath=percorso) == ISCRITTI_NELL_ALBERO
    assert principale._find_matching_item(principale.tree_root, {"action": "start_new_tournament"}) is not None
    assert "errore" not in suoni


def test_l_elenco_la_scheda_e_la_partita(principale, suoni, monkeypatch):  # noqa: F811
    """L'elenco degli iscritti, la scheda di Neri e il dettaglio della sua
    partita del turno 2, come li mostra l'area centrale quando il cursore
    arriva sulle loro voci, e la scheda di show_player_detail: ? per l'Elo
    null, gli altri interi."""
    percorso, _prima = _scrivi(_torneo_con_l_elo_null())
    _domande(monkeypatch)
    principale.load_tournament(percorso)
    torneo = principale.current_tournament
    neri = torneo["players_dict"]["NER"]

    principale.show_players_list_verbose()
    assert _area_centrale(principale) == [
        "GIOCATORI ISCRITTI (5)",
        "1. Bianchi Luca (Elo: 1500, Naz: ITA)",
        "2. Verdi Anna (Elo: 1500, Naz: ITA)",
        "3. Neri Paolo (Elo: ?, Naz: ITA)",
        "4. Russo Marco (Elo: 1500, Naz: ITA)",
        "5. Ferrari Elena (Elo: 1612, Naz: ITA)",
    ]

    principale.show_player_detail_verbose(neri)
    assert "Elo Iniziale: ?" in _area_centrale(principale)
    principale.show_player_detail_verbose(torneo["players_dict"]["FER"])
    assert "Elo Iniziale: 1612" in _area_centrale(principale)

    principale.show_match_detail_verbose(_partita(torneo, 4), 2)
    righe = _area_centrale(principale)
    assert "Bianco (White): Verdi Anna (Elo: 1500, Naz: ITA)" in righe
    assert "Nero (Black): Neri Paolo (Elo: ?, Naz: ITA)" in righe
    principale.show_match_detail_verbose(_partita(torneo, 5), 2)
    assert "Nero (Black): Ferrari Elena (Elo: 1612, Naz: ITA)" in _area_centrale(principale)

    principale.show_player_detail(neri)
    assert "ELO Iniziale: ? | ELO Attuale: ?" in _area_centrale(principale)
    # Il colore a parole, e non white e black, dalla 10.21.1 (issue 99).
    scheda = "\n".join(_area_centrale(principale))
    assert "(Bianco)" in scheda or "(Nero)" in scheda
    assert "white" not in scheda and "black" not in scheda
    principale.show_player_detail(torneo["players_dict"]["VER"])
    assert "ELO Iniziale: 1500 | ELO Attuale: 1500" in _area_centrale(principale)
    principale.show_player_detail(torneo["players_dict"]["FER"])
    assert "ELO Iniziale: 1612 | ELO Attuale: 1500" in _area_centrale(principale)


@pytest.mark.parametrize(("elo_di_russo", "white_elo"), [(None, "-"), (MANCA, "-")], ids=["null", "manca"])
def test_il_pgn_della_partita_con_l_elo_null(principale, suoni, monkeypatch, elo_di_russo, white_elo):  # noqa: F811
    """Il risultato della partita da giocare del turno 2, Russo contro
    Ferrari, confermato con un PGN incollato nella finestra del risultato,
    finta, con l'Elo di Russo null e quello di Ferrari con i decimali: il
    PGN ha le intestazioni del torneo, con WhiteElo "-", il trattino che lo
    standard del PGN (9.1.2) da' a un giocatore senza Elo, e BlackElo
    intero, troncato come faceva int(). Il trattino e' una decisione di
    Gabriele del 21 dicembre 2026: la correzione della issue 78 scriveva
    ?. Dalla correzione della issue 97 vale lo stesso per un Elo che manca
    del tutto, che scriveva 1399. Fino alla
    10.19.73 un torneo con l'Elo null nella finestra non si apriva."""
    import wx

    from gui.dialogs import result_dialog

    torneo = _torneo()
    if elo_di_russo is MANCA:
        del torneo["players_dict"]["RUS"]["initial_elo"]
    else:
        torneo["players_dict"]["RUS"]["initial_elo"] = elo_di_russo
    torneo["players_dict"]["FER"]["initial_elo"] = 1612.5
    percorso, _prima = _scrivi(torneo)
    _domande(monkeypatch)
    principale.load_tournament(percorso)

    class Risultato:
        def __init__(self, *a, **k):
            self.selected_action = None
            self.txt_pgn = SimpleNamespace(GetValue=lambda: "1. e4 e5 2. Nf3 Nc6 1-0")

        def ShowModal(self):
            return wx.ID_OK

        def get_selected_result(self):
            return "1-0"

        def Destroy(self):
            pass

    monkeypatch.setattr(result_dialog, "ResultDialog", Risultato)
    principale.on_activate_match(_partita(principale.current_tournament, 5))

    pgn = _partita(principale.current_tournament, 5)["pgn"]
    assert f'[WhiteElo "{white_elo}"]' in pgn
    assert '[BlackElo "1612"]' in pgn
    assert '[Event "Canc"]' in pgn and '[White "Russo, Marco"]' in pgn
    with open(percorso, encoding="utf-8") as f:
        salvato = json.load(f)
    assert _partita(salvato, 5)["pgn"] == pgn
    russo = next(g for g in salvato["players"] if g["id"] == "RUS")
    assert russo.get("initial_elo", MANCA) is elo_di_russo
