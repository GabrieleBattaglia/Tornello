"""Arbitra con Orologic nei gironi e nei tornei a squadre (issue 115): la
partita di un turno qualunque di un girone, e la scacchiera di un incontro,
col suo numero, il suo contesto e i giocatori della formazione. La finestra
principale e' vera, mai mostrata; Orologic e la finestra del risultato sono
finti."""

import os

import pytest
from test_arbitra_con_orologic import PGN, Banco
from test_avvio_del_girone import _apri
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_risultati_del_girone import _avviato, _partite
from test_squadre_nella_finestra import _cerca
from test_svizzero_a_squadre import avvia, in_preparazione  # noqa: F401 - fixture

import ponte_orologic as ponte

CADENZA = {"minutes": 45, "increment": 15, "pgn_value": "2700+15"}


@pytest.fixture
def banco(principale, monkeypatch):  # noqa: F811
    yield Banco(principale, monkeypatch)
    principale._timer_orologic.Stop()


def _manda(banco, partita):
    """Il comando sulla partita scelta nell'albero."""
    finestra = banco.finestra
    turno = partita["round"]
    voce = _cerca(finestra, action="activate_match", round=turno, board_num=finestra.get_board_num(partita, turno), match={"id": partita["id"]})
    assert voce
    finestra.tree_ctrl.SelectItem(voce)
    finestra.on_arbitra_con_orologic(None)
    assert banco.informativi == []
    return ponte.STATO["incarico"], lambda: finestra.tree_ctrl.GetItemText(_cerca(finestra, action="activate_match", round=turno, board_num=finestra.get_board_num(partita, turno), match={"id": partita["id"]}))


def _pgn_di(incarico):
    return PGN.replace("Russo, Marco", incarico.tag["White"]).replace("Ferrari, Elena", incarico.tag["Black"])


def test_una_partita_di_un_turno_lontano_di_un_girone(banco):
    aperte = banco.risultato_finto("0-1")
    _apri(banco.finestra, _avviato(6, time_control=CADENZA))
    partita = _partite(banco.finestra.current_tournament, 4)[1]
    incarico, voce = _manda(banco, partita)
    assert incarico.tag["Round"] == "4" and voce().startswith("In Orologic, Scacchiera")
    banco.esito(incarico, pgn=_pgn_di(incarico))
    banco.scatta()
    assert len(aperte) == 1 and aperte[0]["turno"] == 4
    assert _partite(banco.finestra.current_tournament, 4)[1]["result"] == "0-1"
    assert ponte.pendenti() == []


def test_un_ritirato_di_un_girone_non_si_arbitra(banco):
    _apri(banco.finestra, _avviato(6, time_control=CADENZA))
    torneo = banco.finestra.current_tournament
    partita = _partite(torneo, 2)[0]
    torneo["players_dict"][partita["white_player_id"]]["withdrawn"] = True
    banco.finestra._arbitra_con_orologic(partita, torneo["rounds"][1])
    assert "non si può cambiare" in banco.informativi[0][1] and banco.mandati == []


def test_una_scacchiera_di_un_incontro(banco, avvia):  # noqa: F811
    aperte = banco.risultato_finto("0-1")
    avvia(in_preparazione(time_control=CADENZA))
    torneo = banco.finestra.current_tournament
    partita = next(m for m in torneo["rounds"][-1]["matches"] if m["team_match_id"] == 2 and m["board"] == 2)
    incarico, voce = _manda(banco, partita)
    assert incarico.scacchiera == "2.2"
    assert incarico.dati["contesto"].startswith("Incontro 2, Bianco ")
    assert incarico.partita["bianco_id"] == partita["white_player_id"]
    assert voce().startswith("In Orologic, Scacchiera 2:")
    # Il segno sta solo nell'albero, e solo su quella.
    segnate = [m for m in torneo["rounds"][-1]["matches"] if ponte.e_la_partita(incarico, banco.finestra.active_filename, m)]
    assert segnate == [partita]
    banco.esito(incarico, pgn=_pgn_di(incarico))
    banco.scatta()
    assert len(aperte) == 1 and aperte[0]["con_ritiro"] is False and aperte[0]["contesto"].startswith("Incontro 2")
    partita = next(m for m in banco.finestra.current_tournament["rounds"][-1]["matches"] if m["id"] == incarico.partita["id"])
    assert partita["result"] == "0-1" and '[Board "2"]' in partita["pgn"]
    assert ponte.pendenti() == []


def test_la_formazione_cambiata_non_riceve_il_risultato_di_un_altro(banco, avvia):  # noqa: F811
    """La formazione cambia il giocatore sulla stessa partita, con lo stesso
    id: il risultato di prima non e' suo."""
    aperte = banco.risultato_finto("0-1")
    avvia(in_preparazione(time_control=CADENZA))
    partita = banco.finestra.current_tournament["rounds"][-1]["matches"][0]
    incarico, _voce = _manda(banco, partita)
    partita["black_player_id"] = "UN_ALTRO"
    banco.esito(incarico, pgn=_pgn_di(incarico))
    banco.scatta()
    assert aperte == [] and "non c'è più la partita" in banco.informativi[0][1]


def test_un_posto_vuoto_non_si_arbitra(banco, avvia):  # noqa: F811
    avvia(in_preparazione(time_control=CADENZA))
    turno = banco.finestra.current_tournament["rounds"][-1]
    partita = turno["matches"][0]
    partita["black_player_id"] = None
    banco.finestra._arbitra_con_orologic(partita, turno)
    assert "manca un giocatore" in banco.informativi[0][1]
    assert not os.path.exists(ponte.cartella())
