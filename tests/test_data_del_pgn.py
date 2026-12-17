"""La data dell'intestazione Date del PGN di una partita, dalla 10.19.70.
Fino alla 10.19.69, e gia' dalla 9.0, confermando un risultato con un PGN la
finestra scriveva sempre l'inizio del turno, o del torneo, al posto della
data del PGN incollato: in Autunneo2 tutte le 70 partite con il PGN avevano
la data d'inizio del loro turno."""

from types import SimpleNamespace

import pytest
from test_canc_nell_albero import _apri, _domande, _partita, _torneo, principale, suoni  # noqa: F401

from tournament import data_della_partita_pgn

TORNEO = {
    "start_date": "2026-09-15",
    "round_dates": [
        {"round": 1, "start_date": "2026-09-15", "end_date": "2026-09-30"},
        {"round": 2, "start_date": "2026-10-01", "end_date": "2026-10-16"},
    ],
}


class TestDataDellaPartita:
    """L'ordine delle date: Date, UTCDate, programmazione, turno, torneo."""

    def test_tiene_la_date_del_pgn(self):
        intestazioni = {"Date": "2026.10.09", "UTCDate": "2026.10.08"}
        partita = {"round": 2, "schedule_info": {"date": "2026-10-05"}}
        assert data_della_partita_pgn(intestazioni, partita, TORNEO) == "2026.10.09"

    def test_senza_date_vale_utcdate(self):
        intestazioni = {"Date": "????.??.??", "UTCDate": "2026.09.16"}
        assert data_della_partita_pgn(intestazioni, {"round": 1}, TORNEO) == "2026.09.16"

    @pytest.mark.parametrize("data", ["2026.??.??", "2026.10.??", "2026.13.40", "9 ottobre", ""])
    def test_una_date_incompleta_o_sbagliata_non_vale(self, data):
        partita = {"round": 2, "schedule_info": {"date": "2026-10-05"}}
        assert data_della_partita_pgn({"Date": data}, partita, TORNEO) == "2026.10.05"

    def test_senza_date_ne_utcdate_vale_la_programmazione(self):
        partita = {"round": 2, "is_scheduled": False, "schedule_info": {"date": "2026-10-05", "time": "21:00"}}
        assert data_della_partita_pgn({"Date": "????.??.??"}, partita, TORNEO) == "2026.10.05"

    def test_poi_l_inizio_del_turno(self):
        partita = {"round": 2, "schedule_info": {"date": "", "time": ""}}
        assert data_della_partita_pgn({}, partita, TORNEO) == "2026.10.01"

    def test_poi_l_inizio_del_torneo(self):
        torneo = {"start_date": "2026-09-15", "round_dates": [{"round": 1, "start_date": "2026-09-15"}]}
        assert data_della_partita_pgn({}, {"round": 3}, torneo) == "2026.09.15"

    def test_senza_nessuna_data(self):
        assert data_della_partita_pgn({}, {"round": 1}, {}) == "????.??.??"


PGN_LICHESS = """[Event "Rated classical game"]
[Site "https://lichess.org/QVRtg59o"]
[Date "2026.11.07"]
[White "uno"]
[Black "due"]
[Result "1-0"]
[UTCDate "2026.11.07"]
[UTCTime "18:55:38"]
[WhiteElo "1844"]
[BlackElo "1399"]

1. d4 Nf6 2. c4 e6 1-0
"""

PGN_SENZA_DATA = "1. e4 e5 2. Nf3 Nc6 1-0"


class TestFinestraDelRisultato:
    """La finestra principale vera, mai mostrata: il risultato confermato con
    un PGN incollato nella finestra del risultato, sulla partita da giocare
    del turno corrente, programmata per il 6 novembre."""

    def _conferma(self, principale, monkeypatch, pgn, senza_programmazione=False):  # noqa: F811
        import wx

        from gui.dialogs import result_dialog

        torneo = _torneo()
        if senza_programmazione:
            _partita(torneo, 5).pop("schedule_info")
        _apri(principale, torneo)
        _domande(monkeypatch)

        class Risultato:
            def __init__(self, *a, **k):
                self.selected_action = None
                self.txt_pgn = SimpleNamespace(GetValue=lambda: pgn)

            def ShowModal(self):
                return wx.ID_OK

            def get_selected_result(self):
                return "1-0"

            def Destroy(self):
                pass

        monkeypatch.setattr(result_dialog, "ResultDialog", Risultato)
        principale.on_activate_match(_partita(principale.current_tournament, 5))
        return _partita(principale.current_tournament, 5)["pgn"]

    def test_la_data_del_pgn_resta(self, principale, monkeypatch):  # noqa: F811
        pgn = self._conferma(principale, monkeypatch, PGN_LICHESS)
        assert '[Date "2026.11.07"]' in pgn
        assert '[UTCDate "2026.11.07"]' in pgn
        assert '[Event "Canc"]' in pgn and '[Round "2"]' in pgn

    def test_senza_data_vale_la_programmazione(self, principale, monkeypatch):  # noqa: F811
        pgn = self._conferma(principale, monkeypatch, PGN_SENZA_DATA)
        assert '[Date "2026.11.06"]' in pgn

    def test_senza_programmazione_vale_l_inizio_del_torneo(self, principale, monkeypatch):  # noqa: F811
        pgn = self._conferma(principale, monkeypatch, PGN_SENZA_DATA, senza_programmazione=True)
        assert '[Date "2026.11.01"]' in pgn
