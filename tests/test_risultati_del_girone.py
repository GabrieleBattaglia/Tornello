# Prove dei risultati di un girone all'italiana in qualunque turno e in
# qualunque ordine, tappa 4 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""In un girone i turni nascono tutti insieme, e le partite si giocano quando
si puo'. Il turno corrente e' il primo con partite da fare; il riposo da' i
suoi punti quando il suo turno e' completo; il file dei dettagli e la copia di
sicurezza nascono quando un turno si completa, qualunque sia. Le prove passano
dalla finestra principale vera, mai mostrata."""

import copy
import datetime
import glob
import itertools
import json
import os
import random

import pytest
from test_avvio_del_girone import _apri, _nel_file, _torneo, _voci_dei_turni
from test_numeri_delle_scacchiere import _finestra_del_risultato
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)

from gironi import ANDATA, ANDATA_E_RITORNO, turno_completo

ESITI = ("1-0", "0-1", "1/2-1/2")


def _avviato(quanti, tipo=ANDATA, **altro):
    """Un girone col calendario gia' creato, i numeri nell'ordine degli
    iscritti."""
    from tournament import registra_il_girone

    torneo = _torneo(quanti, tipo, **altro)
    registra_il_girone(torneo, {p["id"]: n for n, p in enumerate(torneo["players"], 1)})
    return json.loads(json.dumps(torneo, default=list))


def _partite(torneo, turno=None):
    return [m for t in torneo["rounds"] if turno in (None, t["round"]) for m in t["matches"] if m["black_player_id"]]


def _esito(partita):
    """Un risultato che dipende soltanto dalla partita."""
    return ESITI[partita["id"] * 7 % 3]


def _gioca(principale, partite, esito=_esito):  # noqa: F811
    for partita in partite:
        principale.apply_match_result(partita, esito(partita))


def _dettagli(cartella):
    """I file dei dettagli, dal numero del turno al testo."""
    trovati = {}
    for percorso in glob.glob(os.path.join(cartella, "**", "*Dettagli.txt"), recursive=True):
        with open(percorso, encoding="utf-8-sig") as file:
            trovati[int(percorso.split("Turno ")[1].split()[0])] = file.read()
    return trovati


def _punti(torneo):
    return {p["id"]: p["points"] for p in torneo["players"]}


@pytest.fixture
def copie(monkeypatch):
    """I momenti delle copie di sicurezza che il salvataggio chiede."""
    import tournament

    momenti = []
    monkeypatch.setattr(tournament, "create_backup", lambda percorso, momento="backup", cartella=None: momenti.append(momento) or True)
    return momenti


def test_i_suoni_seguono_la_conferma(principale, monkeypatch):  # noqa: F811
    """Dalla 10.29.4 il risultato, il turno concluso e il ritiro si mettono
    in fila dopo la conferma della finestra, e non le suonano piu' sopra."""
    import utils

    in_fila = []
    monkeypatch.setattr(utils, "accoda_suono", lambda evento, *a, **k: in_fila.append(evento))
    _apri(principale, _avviato(4))
    prima, seconda = _partite(principale.current_tournament, 1)
    principale.apply_match_result(prima, "1-0")
    principale.apply_match_result(seconda, "1/2-1/2")
    principale.withdraw_player(prima["white_player_id"])
    assert in_fila == ["risultato_1-0", "conclusione_turno", "ritiro_giocatore"]


class TestOrdineSparso:
    @pytest.mark.parametrize(("quanti", "tipo"), [(5, ANDATA), (6, ANDATA), (5, ANDATA_E_RITORNO)])
    def test_gli_stessi_dati_in_qualunque_ordine(self, principale, suoni, tmp_path, quanti, tipo):  # noqa: F811
        """Lo stesso girone, giocato in ordine, al contrario e a caso: file
        del torneo, classifica e file dei dettagli sono uguali."""
        from reports import get_standings_text

        esiti = []
        for modo in ("in ordine", "al contrario", "a caso"):
            cartella = tmp_path / modo
            cartella.mkdir()
            percorso = _apri(principale, _avviato(quanti, tipo, bye_value=1.0, custom_save_path=str(cartella)))
            partite = _partite(principale.current_tournament)
            if modo == "al contrario":
                partite.reverse()
            elif modo == "a caso":
                random.Random(92).shuffle(partite)
            _gioca(principale, partite)
            torneo = _nel_file(percorso)
            torneo.pop("custom_save_path")
            assert all(turno_completo(t) for t in torneo["rounds"])
            # Senza la riga con l'ora del report, che cambia a ogni secondo.
            classifica = [r for r in get_standings_text(principale.current_tournament).splitlines() if not r.startswith("Data Report")]
            esiti.append((torneo, classifica, _dettagli(cartella)))
        assert len(esiti[0][2]) == len(esiti[0][0]["rounds"])
        assert esiti[1] == esiti[0]
        assert esiti[2] == esiti[0]

    def test_i_punti_sono_quelli_delle_partite(self, principale, suoni):  # noqa: F811
        """Contati qui, partita per partita, coi riposi da mezzo punto."""
        _apri(principale, _avviato(7, bye_value=0.5))
        partite = _partite(principale.current_tournament)
        random.Random(7).shuffle(partite)
        _gioca(principale, partite)
        attesi = dict.fromkeys(_punti(principale.current_tournament), 0.5)
        for partita in partite:
            bianco = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[_esito(partita)]
            attesi[partita["white_player_id"]] += bianco
            attesi[partita["black_player_id"]] += 1 - bianco
        assert _punti(principale.current_tournament) == attesi


class TestTurnoCompleto:
    def test_un_turno_completato_prima_degli_altri(self, principale, suoni, copie, tmp_path):  # noqa: F811
        percorso = _apri(principale, _avviato(5, bye_value=1.0, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        riposa = next(m["white_player_id"] for m in torneo["rounds"][2]["matches"] if m["black_player_id"] is None)
        prima, seconda = _partite(torneo, 3)
        suoni.clear()
        _gioca(principale, [prima], lambda _p: "1-0")
        assert (torneo["current_round"], _punti(torneo)[riposa], _dettagli(tmp_path), copie) == (1, 0, {}, [])
        _gioca(principale, [seconda], lambda _p: "1-0")
        assert suoni == ["risultato_1-0", "conclusione_turno"]
        assert (torneo["current_round"], _punti(torneo)[riposa]) == (1, 1.0)
        assert list(_dettagli(tmp_path)) == [3] and copie == ["turno_completo_3"]
        riposo = next(p for p in _nel_file(percorso)["players"] if p["id"] == riposa)
        assert riposo["results_history"] == [{"round": 3, "opponent_id": "BYE_PLAYER_ID", "color": None, "result": "BYE", "score": 1.0}]
        assert (riposo["received_bye_count"], riposo["received_bye_in_round"]) == (1, [3])
        principale.populate_tree()
        assert _voci_dei_turni(principale) == ["Completati (1)", "Turno corrente (1/5)", "Turno 2", "Turno 4", "Turno 5"]

    def test_il_turno_corrente_e_il_primo_con_partite_da_fare(self, principale, suoni):  # noqa: F811
        _apri(principale, _avviato(6))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 2))
        assert torneo["current_round"] == 1
        _gioca(principale, _partite(torneo, 1)[:-1])
        assert torneo["current_round"] == 1
        assert "Turno Corrente: 1 di 5" in principale._resoconto_del_turno_corrente(torneo)
        _gioca(principale, _partite(torneo, 1)[-1:])
        assert torneo["current_round"] == 3
        _gioca(principale, _partite(torneo, 3) + _partite(torneo, 4) + _partite(torneo, 5))
        assert torneo["current_round"] == 5
        principale.populate_tree()
        assert _voci_dei_turni(principale) == ["Completati (5)", "Finalizza il torneo"]
        principale.update_menu_states()
        assert principale.item_finalize.IsEnabled()

    def test_una_partita_rinviata_corregge_i_dettagli_dopo(self, principale, suoni, tmp_path):  # noqa: F811
        """I punti nel file del turno 3 comprendono la partita del turno 2
        giocata dopo; il file del turno 1 non si riscrive."""
        _apri(principale, _avviato(4, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        rinviata = _partite(torneo, 2)[0]
        _gioca(principale, [m for m in _partite(torneo) if m is not rinviata], lambda _p: "1-0")
        prima = _dettagli(tmp_path)
        assert sorted(prima) == [1, 3] and torneo["current_round"] == 2
        primo = next(iter(glob.glob(str(tmp_path / "*Turno 1 Dettagli.txt"))))
        os.utime(primo, (1_000_000_000, 1_000_000_000))
        _gioca(principale, [rinviata], lambda _p: "1-0")
        dopo = _dettagli(tmp_path)
        assert sorted(dopo) == [1, 2, 3] and dopo[3] != prima[3]
        assert os.path.getmtime(primo) == 1_000_000_000

    def test_un_risultato_cambiato_a_turno_aperto(self, principale, suoni):  # noqa: F811
        """La partita non si conta due volte."""
        _apri(principale, _avviato(6))
        torneo = principale.current_tournament
        partita = _partite(torneo, 4)[0]
        _gioca(principale, [partita], lambda _p: "1-0")
        _gioca(principale, [partita], lambda _p: "0-1")
        assert _punti(torneo)[partita["white_player_id"]] == 0 and _punti(torneo)[partita["black_player_id"]] == 1
        assert sum(len(p["results_history"]) for p in torneo["players"]) == 2


class TestCursore:
    """Dove va il cursore dell'albero dopo la finestra del risultato."""

    @staticmethod
    def _scelta(principale):  # noqa: F811
        albero = principale.tree_ctrl
        dati = albero.GetItemData(albero.GetSelection())
        return dati["action"], dati.get("round"), (dati.get("match") or {}).get("id")

    def test_resta_nel_turno_e_poi_va_al_corrente(self, principale, suoni, monkeypatch):  # noqa: F811
        import wx

        _apri(principale, _avviato(6))
        torneo = principale.current_tournament
        aperte = _finestra_del_risultato(monkeypatch, wx.ID_OK, "1-0")
        partite = _partite(torneo, 4)
        for indice, partita in enumerate(partite):
            principale.on_activate_match(partita)
            attesa = ("show_round_report", 1, None) if indice == 2 else ("activate_match", 4, partite[indice + 1]["id"])
            assert self._scelta(principale) == attesa
        assert [a["turno"] for a in aperte] == [4, 4, 4]
        assert [a["disable_result_change"] for a in aperte] == [False] * 3
        # A turno completo il risultato si toglie soltanto con CANC.
        principale.on_activate_match(partite[0])
        assert aperte[-1]["disable_result_change"] is True

    def test_dopo_l_ultima_va_su_finalizza(self, principale, suoni, monkeypatch):  # noqa: F811
        import wx

        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        ultima = _partite(torneo, 2)[1]
        _gioca(principale, [m for m in _partite(torneo) if m is not ultima])
        _finestra_del_risultato(monkeypatch, wx.ID_OK, "0-1")
        principale.on_activate_match(ultima)
        assert self._scelta(principale)[0] == "finalize_tournament_action"


class TestRiposiNeiConteggi:
    def test_un_riposo_non_e_una_partita_giocata(self, principale, suoni):  # noqa: F811
        """Nell'albero e nel report dei turni; la voce del riposo resta."""
        _apri(principale, _avviato(5))
        _gioca(principale, _partite(principale.current_tournament, 3)[:1])
        principale.populate_tree()
        albero = principale.tree_ctrl
        for turno, attesa in ((1, "giocate (0/2, 0.0%)"), (3, "giocate (1/2, 50.0%)")):
            voce = principale._find_matching_item(principale.tree_root, {"action": "category_giocate", "filepath": principale.active_filename, "round": turno})
            assert albero.GetItemText(voce) == attesa
            assert albero.GetChildrenCount(voce, False) == turno // 2 + 1
        principale.show_rounds_report_verbose()
        righe = principale.main_text.GetValue().splitlines()
        assert "Turno 1: 2 partite (0 concluse)" in righe and "Turno 3: 2 partite (1 concluse)" in righe

    def test_canc_vale_in_qualunque_turno(self, principale, suoni):  # noqa: F811
        """Il testo del ramo giocate, in un girone e in uno svizzero."""
        for torneo, attesa in (
            (_avviato(4), "fra quelle da giocare, in qualunque turno."),
            (_avviato(4, name="Svizzero") | {"tournament_type": "swiss"}, "Nel turno corrente, con Canc su una partita"),
        ):
            _apri(principale, torneo)
            # Il turno 3 e' l'ultimo, il solo che uno svizzero mostra.
            voce = principale._find_matching_item(principale.tree_root, {"action": "category_giocate", "filepath": principale.active_filename, "round": 3})
            assert voce and voce.IsOk()
            principale.tree_ctrl.SelectItem(voce)
            assert attesa in principale.main_text.GetValue()


class TestPieDiPagina:
    def test_i_riposi_non_contano(self, principale, suoni):  # noqa: F811
        from stats import indicatori_pie_di_pagina

        _apri(principale, _avviato(5))
        torneo = principale.current_tournament
        adesso = datetime.datetime(2026, 12, 1, 12)

        def valori():
            tutti = indicatori_pie_di_pagina(torneo, adesso)
            return [tutti[k] for k in ("tc", "pg", "rt", "vb", "pa", "pr")]

        assert valori() == ["0.0%", "0.0%", "0.0%", "--", "--", "0.0%"]
        _gioca(principale, _partite(torneo, 3), lambda _p: "1-0")
        assert valori() == ["20.0%", "20.0%", "0.0%", "100.0%", "0.0%", "0.0%"]
        _gioca(principale, _partite(torneo, 1)[:1], lambda _p: "1/2-1/2")
        assert valori() == ["20.0%", "30.0%", "50.0%", "66.7%", "33.3%", "0.0%"]


class TestGiorniProposti:
    """La programmazione di una partita in un turno qualunque."""

    OGGI = datetime.date(2026, 12, 22)

    def _giorni(self, inizio, fine, **altro):
        """Il primo giorno, l'ultimo, quanti sono, quello scelto, e i salti:
        l'ultimo giorno prima di ognuno e il primo dopo."""
        from gui.dialogs.result_dialog import giorni_del_turno_di_un_girone

        torneo = {"round_dates": [{"round": 7, "start_date": inizio, "end_date": fine}], **altro}
        giorni, scelto = giorni_del_turno_di_un_girone(torneo, 7, self.OGGI)
        assert scelto in giorni and giorni == sorted(set(giorni)) and giorni[0] >= self.OGGI
        salti = [(a.isoformat(), b.isoformat()) for a, b in itertools.pairwise(giorni) if (b - a).days > 1]
        return giorni[0].isoformat(), giorni[-1].isoformat(), len(giorni), scelto.isoformat(), *salti

    @pytest.mark.parametrize(
        ("inizio", "fine", "attesi"),
        [
            # In corso, passato, vicino.
            ("2026-12-20", "2026-12-26", ("2026-12-22", "2026-12-29", 8, "2026-12-22")),
            ("2026-11-01", "2026-11-07", ("2026-12-22", "2026-12-25", 4, "2026-12-22")),
            ("2026-12-28", "2027-01-03", ("2026-12-22", "2027-01-06", 16, "2026-12-28")),
            # Lontano: i dieci giorni del turno, e i primi ventuno da oggi.
            ("2027-03-01", "2027-03-07", ("2026-12-22", "2027-03-10", 31, "2027-03-01", ("2027-01-11", "2027-03-01"))),
            # Lontano e lungo: dieci giorni da oggi, per anticipare, e i primi
            # trentuno del turno.
            ("2027-03-01", "2027-05-30", ("2026-12-22", "2027-03-31", 41, "2027-03-01", ("2026-12-31", "2027-03-01"))),
            # Vicino e lungo: senza buchi, neanche di pochi giorni.
            ("2026-12-27", "2027-05-30", ("2026-12-22", "2027-01-26", 36, "2026-12-27")),
            ("2027-01-02", "2027-05-30", ("2026-12-22", "2027-02-01", 42, "2027-01-02")),
            ("2027-01-06", "2027-05-30", ("2026-12-22", "2027-02-05", 46, "2027-01-06")),
            ("2027-01-07", "2027-05-30", ("2026-12-22", "2027-02-06", 41, "2027-01-07", ("2026-12-31", "2027-01-07"))),
            ("2027-01-11", "2027-01-22", ("2026-12-22", "2027-01-25", 35, "2027-01-11")),
            # Un turno al mese: ci sono tutti i suoi giorni.
            ("2027-01-04", "2027-01-31", ("2026-12-22", "2027-02-03", 44, "2027-01-04")),
            ("2026-12-20", "9999-12-31", ("2026-12-22", "2027-01-21", 31, "2026-12-22")),
        ],
    )
    def test_i_giorni(self, inizio, fine, attesi):
        assert self._giorni(inizio, fine) == attesi

    @pytest.mark.parametrize(
        ("inizio", "fine", "fine_del_torneo", "attesi"),
        [
            # Rinviata: un turno passato, o in corso, a torneo ancora lungo.
            ("2026-12-02", "2026-12-08", "2027-04-30", ("2026-12-22", "2027-01-21", 31, "2026-12-22")),
            ("2026-12-20", "2026-12-26", "2027-04-30", ("2026-12-22", "2027-01-21", 31, "2026-12-22")),
            # La fine del torneo vicina, passata, scritta male.
            ("2026-12-02", "2026-12-08", "2027-01-05", ("2026-12-22", "2027-01-08", 18, "2026-12-22")),
            ("2026-12-02", "2026-12-08", "2026-12-20", ("2026-12-22", "2026-12-25", 4, "2026-12-22")),
            ("2026-12-28", "2027-01-03", "boh", ("2026-12-22", "2027-01-06", 16, "2026-12-28")),
            ("2026-12-02", "2026-12-08", "9999-12-31", ("2026-12-22", "2027-01-21", 31, "2026-12-22")),
        ],
    )
    def test_i_rinvii(self, inizio, fine, fine_del_torneo, attesi):
        assert self._giorni(inizio, fine, end_date=fine_del_torneo) == attesi

    @pytest.mark.parametrize("date", [[], [{"round": 7}], [{"round": 7, "start_date": None, "end_date": "boh"}]])
    def test_senza_date(self, date):
        from gui.dialogs.result_dialog import giorni_del_turno_di_un_girone

        assert giorni_del_turno_di_un_girone({"round_dates": date}, 7, self.OGGI) is None

    def test_la_finestra_propone_il_turno_della_partita(self, principale, suoni):  # noqa: F811
        """Quella vera, con il turno 1 oggi e il 5 fra due mesi."""
        from gui.dialogs.result_dialog import ScheduleDialog

        oggi = datetime.date.today()
        lontano = oggi + datetime.timedelta(days=60)
        torneo = _avviato(6)
        torneo["round_dates"] = [
            {"round": 1, "start_date": oggi.isoformat(), "end_date": oggi.isoformat()},
            {"round": 5, "start_date": lontano.isoformat(), "end_date": lontano.isoformat()},
        ]
        # Una programmazione di un giorno passato vale come nessuna.
        passata = {"date": (oggi - datetime.timedelta(days=2)).isoformat(), "time": "21:00"}
        fra_tre_giorni = {"date": (oggi + datetime.timedelta(days=3)).isoformat(), "time": "21:00"}
        for turno, programmazione, scelto in (
            (1, {}, oggi),
            (5, {}, lontano),
            (5, passata, lontano),
            (5, fra_tre_giorni, oggi + datetime.timedelta(days=3)),
        ):
            dlg = ScheduleDialog(principale, programmazione, principale.settings, torneo, turno=turno)
            assert [d for d, rb in dlg.radio_buttons if rb.GetValue()] == [scelto]
            dlg.DestroyChildren()
            dlg.Destroy()


class TestCopieDiSicurezza:
    def test_quando_nascono(self, principale, suoni, copie):  # noqa: F811
        """Una quando nasce il calendario, e una per ogni turno completo."""
        from tournament import registra_il_girone, save_tournament

        percorso = _apri(principale, _torneo(4))
        torneo = principale.current_tournament
        registra_il_girone(torneo, {p["id"]: n for n, p in enumerate(torneo["players"], 1)})
        assert save_tournament(torneo, percorso)
        _gioca(principale, _partite(torneo, 2) + _partite(torneo, 1))
        assert copie == ["calendario", "turno_completo_2", "turno_completo_1"]

    def test_uno_svizzero_le_ha_come_prima(self, principale, suoni, copie):  # noqa: F811
        from tournament import save_tournament

        torneo = _torneo(4, "swiss")
        percorso = _apri(principale, torneo)
        partite = [{"id": 1, "round": 1, "white_player_id": "G000", "black_player_id": "G001", "result": None}]
        torneo["rounds"] = [{"round": 1, "matches": partite}]
        assert save_tournament(torneo, percorso)
        partite[0]["result"] = "1-0"
        assert save_tournament(torneo, percorso)
        assert copie == ["turno_1"]

    def test_come_si_leggono(self):
        from copie_di_sicurezza import momento_in_parole, riassunto_torneo

        assert momento_in_parole("calendario") == "al calendario del girone creato"
        assert momento_in_parole("turno_completo_12") == "al turno 12 completo"
        assert momento_in_parole("turno_3") == "al turno 3 abbinato"
        assert riassunto_torneo(_avviato(5))["girone"] is True

    def test_i_dettagli_dopo_un_ripristino(self, principale, suoni, tmp_path):  # noqa: F811
        """La copia di quando era completo il solo turno 2: il file del turno
        3 va nel cestino, e quello del turno 2 torna com'era."""
        from reports import allinea_i_dettagli_dei_turni

        _apri(principale, _avviato(4, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 2))
        copia = copy.deepcopy(torneo)
        dettagli = _dettagli(tmp_path)
        _gioca(principale, _partite(torneo, 1)[:1] + _partite(torneo, 3))
        assert sorted(_dettagli(tmp_path)) == [2, 3] and _dettagli(tmp_path)[2] != dettagli[2]
        buttati = []

        def cestino(percorso):
            buttati.append(os.path.basename(percorso))
            os.remove(percorso)
            return True

        assert allinea_i_dettagli_dei_turni(copia, cestino) == []
        assert buttati == ["Tornello - Girone - Turno 3 Dettagli.txt"]
        assert _dettagli(tmp_path) == dettagli
