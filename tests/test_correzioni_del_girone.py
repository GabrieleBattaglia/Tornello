# Prove di CANC, della Time Machine e della finalizzazione in un girone
# all'italiana, tappa 5 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""In un girone il calendario non si tocca (decisione di Gabriele del 22
dicembre 2026). CANC su una partita toglie il suo risultato, in qualunque
turno; CANC su un turno toglie tutti i risultati di quel turno; Ctrl+Z riporta
il torneo alla preparazione. Finalizza e' accesa da subito, e finche' mancano
delle partite le elenca. Le prove passano dalla finestra principale vera, mai
mostrata, con domande e cestino finti."""

import copy
import glob
import os

import pytest
from test_avvio_del_girone import _apri, _nel_file, _torneo, _voci_dei_turni
from test_canc_nell_albero import _canc, _domande
from test_canc_nell_albero import _voce as _voce_con
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_risultati_del_girone import _avviato, _dettagli, _gioca, _partite, _punti

# finalizzazione prende create_backup da utils quando si importa: si importa adesso, prima
# che una prova sostituisca quella di utils, o le resterebbe la finta.
import finalizzazione

NO_PREDEFINITO = "Il pulsante predefinito è No."


@pytest.fixture
def momenti(monkeypatch):
    """I momenti delle copie di sicurezza chieste dalla finestra, che le
    prende da utils; con riesce falso la copia non riesce."""
    import utils

    chiesti = type("Momenti", (list,), {"riesce": True})()
    monkeypatch.setattr(utils, "create_backup", lambda percorso, momento="backup", cartella=None: chiesti.append(momento) or chiesti.riesce)
    return chiesti


@pytest.fixture
def report(tmp_path):
    """La cartella dei report, senza dentro quella del cestino finto."""
    cartella = tmp_path / "report"
    cartella.mkdir()
    return cartella


def _voce_del_turno(principale, turno):  # noqa: F811
    return _voce_con(principale, action="show_round_report", filepath=principale.active_filename, round=turno)


def _voce_della_partita(principale, turno, partita):  # noqa: F811
    return _voce_con(principale, action="activate_match", filepath=principale.active_filename, round=turno, board_num=principale.get_board_num(partita, turno), match={"id": partita["id"]})


def _scelta(principale):  # noqa: F811
    return principale.tree_ctrl.GetItemData(principale.tree_ctrl.GetSelection())


def _senza_numeri(torneo):
    """Quello che un risultato tolto deve riportare com'era: turni, turno
    corrente, storico, punti e riposi. I numeri della classifica si rifanno a
    ogni salvataggio."""
    return copy.deepcopy({
        "rounds": torneo["rounds"],
        "current_round": torneo["current_round"],
        "players": {
            p["id"]: (p["points"], p.get("results_history", []), p.get("received_bye_count", 0), list(p.get("received_bye_in_round", [])))
            for p in torneo["players"]
        },
    })


class TestCancSullaPartita:
    @pytest.mark.parametrize("turno", [1, 3, 5])
    def test_in_qualunque_turno(self, principale, suoni, monkeypatch, cestino_finto, report, turno):  # noqa: F811
        """Primo, di mezzo e ultimo, a girone finito: tutto torna come prima
        di quel risultato, il riposo del turno compreso, e il file dei
        dettagli del turno va nel cestino."""
        percorso = _apri(principale, _avviato(5, bye_value=1.0, custom_save_path=str(report)))
        torneo = principale.current_tournament
        partita = _partite(torneo, turno)[1]
        _gioca(principale, [m for m in _partite(torneo) if m is not partita])
        prima, dettagli = _senza_numeri(torneo), _dettagli(report)
        assert torneo["current_round"] == turno and turno not in dettagli
        _gioca(principale, [partita])
        assert sorted(_dettagli(report)) == [1, 2, 3, 4, 5]
        principale.populate_tree()
        domande = _domande(monkeypatch)
        suoni.clear()

        _canc(principale, _voce_della_partita(principale, turno, partita))

        assert _senza_numeri(torneo) == prima == _senza_numeri(_nel_file(percorso))
        assert _dettagli(report) == dettagli
        assert [os.path.basename(p) for p in cestino_finto.ricevuti] == [f"Tornello - Girone - Turno {turno} Dettagli.txt"]
        assert suoni == ["cancellato"]
        assert len(domande.aperte) == 1 and domande.aperte[0].no_predefinito
        assert _scelta(principale)["match"]["id"] == partita["id"]
        assert _voci_dei_turni(principale) == ["Completati (4)", f"Turno corrente ({turno}/5)"]

    def test_il_riposo_resta(self, principale, suoni, monkeypatch):  # noqa: F811
        _apri(principale, _avviato(5))
        torneo = principale.current_tournament
        riposo = next(m for m in torneo["rounds"][1]["matches"] if m["black_player_id"] is None)
        domande = _domande(monkeypatch)
        _canc(principale, _voce_della_partita(principale, 2, riposo))
        assert domande.aperte[0].titolo == "Riposo" and not domande.aperte[0].domanda
        assert "viene dal calendario del girone" in domande.aperte[0].testo and "Time Machine" not in domande.aperte[0].testo
        assert riposo["result"] == "BYE"

    def test_il_cestino_che_non_prende(self, principale, suoni, monkeypatch, cestino_finto, report):  # noqa: F811
        _apri(principale, _avviato(4, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 2))
        principale.populate_tree()
        cestino_finto.prende = False
        domande = _domande(monkeypatch)
        _canc(principale, _voce_della_partita(principale, 2, _partite(torneo, 2)[0]))
        assert [d.titolo for d in domande.aperte] == ["Cancellazione del risultato", "File rimasto fuori dal cestino"]
        assert domande.aperte[1].testo.startswith("Il file dei dettagli di un turno non completo non è andato nel cestino")
        assert _partite(torneo, 2)[0]["result"] is None


class TestCancSulTurno:
    def test_toglie_tutti_i_risultati_del_turno(self, principale, suoni, monkeypatch, momenti, cestino_finto, report):  # noqa: F811
        percorso = _apri(principale, _avviato(5, bye_value=1.0, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 1) + _partite(torneo, 3) + _partite(torneo, 4)[:1])
        prima, dettagli = _senza_numeri(torneo), _dettagli(report)
        _gioca(principale, _partite(torneo, 2))
        principale.populate_tree()
        momenti.clear()
        suoni.clear()
        domande = _domande(monkeypatch)

        _canc(principale, _voce_del_turno(principale, 2))

        domanda = domande.aperte[0]
        assert (len(domande.aperte), domanda.titolo, domanda.no_predefinito) == (1, "Risultati del turno 2", True)
        assert "Risultati da togliere: 2." in domanda.testo and domanda.testo.endswith(NO_PREDEFINITO)
        assert _senza_numeri(torneo) == prima == _senza_numeri(_nel_file(percorso))
        assert _dettagli(report) == dettagli and sorted(dettagli) == [1, 3]
        assert momenti == ["pre_risultati_tolti"] and suoni == ["cancellato"]
        assert (_scelta(principale)["action"], _scelta(principale)["round"]) == ("show_round_report", 2)
        assert principale.status_text.GetValue().startswith("Risultati tolti dal turno 2: 2.")

    def test_con_no_o_senza_copia_non_cambia_niente(self, principale, suoni, monkeypatch, momenti, cestino_finto):  # noqa: F811
        import wx

        percorso = _apri(principale, _avviato(6))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 5))
        principale.populate_tree()
        prima = _nel_file(percorso)
        domande = _domande(monkeypatch, wx.ID_NO)
        _canc(principale, _voce_del_turno(principale, 5))
        assert len(domande.aperte) == 1 and momenti == []
        momenti.riesce = False
        domande = _domande(monkeypatch)
        _canc(principale, _voce_del_turno(principale, 5))
        assert [d.titolo for d in domande.aperte] == ["Risultati del turno 5", "Copia di sicurezza non riuscita"]
        assert _nel_file(percorso) == prima and cestino_finto.tentativi == []
        assert all(m["result"] for m in _partite(torneo, 5))

    def test_un_turno_senza_risultati(self, principale, suoni, monkeypatch, momenti):  # noqa: F811
        """Il riposo non e' un risultato da togliere, e il turno resta."""
        _apri(principale, _avviato(5))
        domande = _domande(monkeypatch)
        suoni.clear()
        _canc(principale, _voce_del_turno(principale, 5))
        assert not domande.aperte[0].domanda and "non ha risultati da togliere" in domande.aperte[0].testo
        assert suoni == ["errore"] and momenti == []
        assert len(principale.current_tournament["rounds"]) == 5


class TestTimeMachine:
    def test_torna_alla_preparazione(self, principale, suoni, monkeypatch, momenti, cestino_finto, report):  # noqa: F811
        percorso = _apri(principale, _avviato(5, bye_value=1.0, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 1) + _partite(torneo, 4) + _partite(torneo, 2)[:1])
        torneo["players"][2]["withdrawn"] = True
        _partite(torneo, 4)[0]["pgn"] = '[Event "Girone"]'
        momenti.clear()
        suoni.clear()
        domande = _domande(monkeypatch)

        principale.on_rollback_round(None)

        domanda = domande.aperte[0]
        assert (len(domande.aperte), domanda.titolo, domanda.no_predefinito) == (1, "Torna alla preparazione", True)
        assert "e i PGN delle partite. Risultati registrati: 5. Partite con il PGN: 1." in domanda.testo and domanda.testo.endswith(NO_PREDEFINITO)
        assert momenti == ["pre_ritorno_preparazione"] and suoni == ["time_machine"]
        for dati in (principale.current_tournament, _nel_file(percorso)):
            assert dati["rounds"] == [] and dati["total_rounds"] == 5 and dati["current_round"] == 1
            assert dati["tournament_type"] == "round_robin" and dati["bye_value"] == 1.0
            assert len(dati["players"]) == 5 and not any(p["withdrawn"] or p["points"] or p["results_history"] for p in dati["players"])
            assert not any("draw_number" in p for p in dati["players"])
        assert _dettagli(report) == {} and len(cestino_finto.ricevuti) == 2
        assert _scelta(principale)["action"] == "start_tournament_matchmaking_action"
        assert principale.item_enroll.IsEnabled()

    def test_poi_si_sorteggia_di_nuovo(self, principale, suoni, monkeypatch, momenti, cestino_finto):  # noqa: F811
        from tournament import registra_il_girone

        percorso = _apri(principale, _avviato(4))
        _gioca(principale, _partite(principale.current_tournament))
        _domande(monkeypatch)
        principale.on_rollback_round(None)
        torneo = principale.current_tournament
        registra_il_girone(torneo, {p["id"]: n for n, p in zip((3, 1, 4, 2), torneo["players"], strict=True)})
        assert principale._save_state()
        _gioca(principale, _partite(torneo))
        assert sum(_punti(_nel_file(percorso)).values()) == 6

    def test_con_no_o_senza_copia_resta_tutto(self, principale, suoni, monkeypatch, momenti, cestino_finto):  # noqa: F811
        import wx

        percorso = _apri(principale, _avviato(5))
        _gioca(principale, _partite(principale.current_tournament, 1))
        prima = _nel_file(percorso)
        _domande(monkeypatch, wx.ID_NO)
        principale.on_rollback_round(None)
        assert momenti == [] and _nel_file(percorso) == prima
        momenti.riesce = False
        domande = _domande(monkeypatch)
        principale.on_rollback_round(None)
        assert domande.aperte[-1].titolo == "Copia di sicurezza non riuscita"
        assert _nel_file(percorso) == prima and len(principale.current_tournament["rounds"]) == 5

    def test_se_il_file_non_si_scrive(self, principale, suoni, monkeypatch, momenti, cestino_finto):  # noqa: F811
        import tournament

        _apri(principale, _avviato(5))
        aperto = principale.current_tournament
        monkeypatch.setattr(tournament, "save_tournament", lambda *a, **k: False)
        domande = _domande(monkeypatch)
        principale.on_rollback_round(None)
        assert domande.aperte[-1].titolo == "Time Machine non riuscita"
        assert principale.current_tournament is aperto and len(aperto["rounds"]) == 5
        assert all("draw_number" in p for p in aperto["players"])

    def test_la_copia_si_ripristina(self, principale, suoni, monkeypatch, cestino_finto, report):  # noqa: F811
        """Con le copie vere: dalla preparazione al girone com'era, risultati,
        numeri del sorteggio e file dei dettagli compresi."""
        from copie_di_sicurezza import percorsi_del_programma, ripristina

        percorso = _apri(principale, _avviato(5, custom_save_path=str(report)))
        _gioca(principale, _partite(principale.current_tournament, 2) + _partite(principale.current_tournament, 1)[:1])
        prima, dettagli = _nel_file(percorso), _dettagli(report)
        _domande(monkeypatch)
        principale.on_rollback_round(None)
        assert _nel_file(percorso)["rounds"] == [] and _dettagli(report) == {}
        (copia,) = glob.glob(os.path.join(percorsi_del_programma().backup, "**", "*_pre_ritorno_preparazione_*.json"), recursive=True)
        esito = ripristina(copia, percorsi_del_programma(), percorso, cestino=cestino_finto)
        assert esito.riuscito, esito.righe
        assert _nel_file(percorso) == prima and _dettagli(report) == dettagli


class TestFinalizza:
    def test_dice_quali_partite_mancano(self, principale, suoni, monkeypatch):  # noqa: F811
        """Turno per turno, una per riga, coi numeri dell'albero; il riposo
        non e' una partita da fare."""
        percorso = _apri(principale, _avviato(5))
        torneo = principale.current_tournament
        rimaste = [_partite(torneo, 2)[1], _partite(torneo, 4)[0]]
        _gioca(principale, [m for m in _partite(torneo) if m not in rimaste])
        principale.update_menu_states()
        assert principale.item_finalize.IsEnabled()
        prima = _nel_file(percorso)
        domande = _domande(monkeypatch)
        suoni.clear()

        principale.on_finalize_tournament(None)

        assert len(domande.aperte) == 1 and domande.aperte[0].titolo == "Partite da completare" and not domande.aperte[0].domanda
        righe = domande.aperte[0].testo.split("\n")
        assert righe[0] == "Il torneo Girone non si può ancora finalizzare. Partite senza risultato: 2."
        assert [r.split(":")[0] for r in righe[2:]] == [
            f"Turno {turno}, scacchiera {principale.get_board_num(m, turno)}" for turno, m in zip((2, 4), rimaste, strict=True)
        ]
        assert all(principale._nome_del_giocatore(m["white_player_id"]) in r for r, m in zip(righe[2:], rimaste, strict=True))
        assert suoni == ["errore"] and _nel_file(percorso) == prima

    @pytest.mark.parametrize("tipo", ["round_robin", "double_round_robin"])
    def test_si_finalizza(self, principale, suoni, monkeypatch, cestino_finto, tipo):  # noqa: F811
        """Dopo i forfait alle partite rimaste: Elo, medaglie e storico nel
        database, e il torneo in archivio, col turno corrente qualunque."""
        from db_players import load_players_db

        _apri(principale, _avviato(5, tipo))
        torneo = principale.current_tournament
        partite = _partite(torneo)
        ultima = partite.pop(2)
        _gioca(principale, partite)
        torneo["players_dict"][ultima["black_player_id"]]["withdrawn"] = False
        import wx

        # Alla domanda del ritiro dopo il forfait si risponde No.
        _domande(monkeypatch, wx.ID_NO)
        principale.apply_match_result(ultima, "1-F")
        punti = _punti(torneo)
        domande = _domande(monkeypatch)

        principale.on_finalize_tournament(None)

        assert domande.aperte[0].titolo == "Finalizza Torneo"
        assert principale.current_tournament is None
        (archiviato,) = glob.glob(os.path.join(finalizzazione.ARCHIVED_TOURNAMENTS_DIR, "**", "Tornello - Girone*.json"), recursive=True)
        finito = _nel_file(archiviato)
        assert finito["concluded"] and finito["tournament_type"] == tipo and _punti(finito) == punti
        database = load_players_db()
        assert set(database) >= set(punti)
        for giocatore in finito["players"]:
            scheda = database[giocatore["id"]]
            (voce,) = scheda["tournaments_played"]
            assert (voce["rank"], voce["total_players"]) == (giocatore["final_rank"], 5)
            giocate = (4 if tipo == "round_robin" else 8) - (giocatore["id"] in (ultima["white_player_id"], ultima["black_player_id"]))
            assert giocatore["games_this_tournament"] == giocate == scheda["games_played"]
        assert sum(database[p["id"]]["medals"]["gold"] for p in finito["players"]) == sum(p["final_rank"] == 1 for p in finito["players"]) >= 1

    def test_concluso_canc_non_toglie(self, principale, suoni, monkeypatch, momenti):  # noqa: F811
        """Un girone concluso aperto dal suo file: ne' il turno ne' la
        partita perdono risultati."""
        torneo = _avviato(4)
        for partita in _partite(torneo):
            partita["result"] = "1-0"
        torneo["concluded"] = True
        principale.current_tournament = torneo
        torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}
        principale.active_filename = "Tornello - Girone.json"
        domande = _domande(monkeypatch)
        principale._canc_sul_turno({"round": 2, "filepath": principale.active_filename})
        assert domande.aperte[0].titolo == "Torneo concluso" and "i risultati dei suoi turni non si tolgono più" in domande.aperte[0].testo
        assert all(m["result"] == "1-0" for m in _partite(torneo)) and momenti == []


class TestSalvataggioCheNonRiesce:
    """Trovati dalla rilettura delle tappe 4 e 5."""

    @pytest.fixture
    def disco(self, monkeypatch):
        """Il file del torneo che si scrive, o no."""
        import tournament

        vero = tournament.scrivi_json_atomico
        stato = type("Disco", (), {"pieno": False})()

        def scrivi(*a, **k):
            if stato.pieno:
                raise PermissionError(13, "Accesso negato")
            return vero(*a, **k)

        monkeypatch.setattr(tournament, "scrivi_json_atomico", scrivi)
        return stato

    @pytest.mark.parametrize("azione", ["turno", "time_machine"])
    def test_la_copia_ha_le_ultime_modifiche(self, principale, suoni, monkeypatch, cestino_finto, disco, azione):  # noqa: F811
        """Due risultati soltanto in memoria: prima della copia il torneo si
        salva, e la copia li ha; se non si salva, non cambia niente."""
        import utils

        percorso = _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        nella_copia = []

        def copia(percorso_del_file, momento="backup", cartella=None):
            nella_copia.append(sum(m["result"] is not None for m in _partite(_nel_file(percorso_del_file))))
            return True

        monkeypatch.setattr(utils, "create_backup", copia)
        _gioca(principale, _partite(torneo, 1))
        disco.pieno = True
        _domande(monkeypatch)
        _gioca(principale, _partite(torneo, 2))
        principale.populate_tree()

        def agisci():
            if azione == "turno":
                _canc(principale, _voce_del_turno(principale, 2))
            else:
                principale.on_rollback_round(None)

        domande = _domande(monkeypatch)
        agisci()
        assert domande.aperte[-1].titolo == "Copia di sicurezza non riuscita" and nella_copia == []
        assert sum(m["result"] is not None for m in _partite(principale.current_tournament)) == 4

        disco.pieno = False
        agisci()
        assert nella_copia == [4]
        assert sum(m["result"] is not None for m in _partite(_nel_file(percorso))) == (2 if azione == "turno" else 0)

    @pytest.mark.parametrize("su_tutto_il_turno", [True, False])
    def test_i_dettagli_restano_col_file_di_prima(self, principale, suoni, monkeypatch, momenti, cestino_finto, report, disco, su_tutto_il_turno):  # noqa: F811
        _apri(principale, _avviato(4, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 1) + _partite(torneo, 2))
        principale.populate_tree()
        _domande(monkeypatch)
        disco.pieno = True
        if su_tutto_il_turno:
            _canc(principale, _voce_del_turno(principale, 2))
        else:
            _canc(principale, _voce_della_partita(principale, 2, _partite(torneo, 2)[0]))
        assert sorted(_dettagli(report)) == [1, 2] and cestino_finto.ricevuti == []

    @pytest.mark.parametrize("azione", ["turno", "partita", "ritiro"])
    def test_i_dettagli_si_allineano_al_primo_salvataggio_riuscito(self, principale, suoni, monkeypatch, momenti, cestino_finto, report, disco, azione):  # noqa: F811
        """Trovato dalla rilettura delle tappe 6 e 7: i file dei turni
        riaperti restavano, coi risultati tolti."""
        from tournament import ritira_dal_girone

        _apri(principale, _avviato(4, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 1) + _partite(torneo, 2))
        _domande(monkeypatch)
        if azione == "ritiro":
            _gioca(principale, [m for m in _partite(torneo, 3) if "G000" not in (m["white_player_id"], m["black_player_id"])])
            ritira_dal_girone(torneo, "G000")
            principale._save_state()
            principale._dettagli_dei_turni_riaperti(set(), True)
        principale.populate_tree()
        completi = [1, 2, 3] if azione == "ritiro" else [1, 2]
        assert sorted(_dettagli(report)) == completi
        disco.pieno = True
        if azione == "turno":
            _canc(principale, _voce_del_turno(principale, 2))
        elif azione == "partita":
            _canc(principale, _voce_della_partita(principale, 2, _partite(torneo, 2)[0]))
        else:
            assert principale._annulla_il_ritiro_dal_girone(torneo["players"][0])
        assert sorted(_dettagli(report)) == completi and cestino_finto.ricevuti == []
        disco.pieno = False
        principale._save_state()
        assert sorted(_dettagli(report)) == completi[:-1]
        assert [os.path.basename(p) for p in cestino_finto.ricevuti] == [f"Tornello - Girone - Turno {completi[-1]} Dettagli.txt"]
        # Una volta sola.
        principale._save_state()
        assert len(cestino_finto.ricevuti) == 1

    def test_riaperto_dal_file_di_prima_i_dettagli_restano(self, principale, suoni, monkeypatch, momenti, cestino_finto, report, disco):  # noqa: F811
        percorso = _apri(principale, _avviato(4, custom_save_path=str(report)))
        _gioca(principale, _partite(principale.current_tournament, 1))
        principale.populate_tree()
        _domande(monkeypatch)
        disco.pieno = True
        _canc(principale, _voce_del_turno(principale, 1))
        disco.pieno = False
        principale.load_tournament(percorso)
        principale._save_state()
        assert sorted(_dettagli(report)) == [1] and cestino_finto.ricevuti == []


class TestDataDiInizioCorretta:
    def test_il_file_del_turno_riaperto_va_nel_cestino(self, principale, suoni, monkeypatch, momenti, cestino_finto, report):  # noqa: F811
        """La data di inizio cambiata a girone iniziato non fa sembrare il
        file di un'altra edizione; quello di un turno che non era completo,
        di un'altra edizione davvero, resta."""
        _apri(principale, _avviato(4, custom_save_path=str(report)))
        torneo = principale.current_tournament
        _gioca(principale, _partite(torneo, 1) + _partite(torneo, 2))
        (uno,) = glob.glob(str(report / "*Turno 1 Dettagli.txt"))
        altra_edizione = uno.replace("Turno 1", "Turno 3")
        with open(uno, encoding="utf-8-sig") as origine, open(altra_edizione, "w", encoding="utf-8-sig") as copia_di_prima:
            copia_di_prima.write(origine.read())
        torneo["start_date"] = "2026-12-02"
        principale._save_state()
        principale.populate_tree()
        _domande(monkeypatch)
        _canc(principale, _voce_del_turno(principale, 2))
        assert sorted(_dettagli(report)) == [1, 3]
        assert [os.path.basename(p) for p in cestino_finto.ricevuti] == ["Tornello - Girone - Turno 2 Dettagli.txt"]


class TestConfrontoPrimaDelRipristino:
    """Un sorteggio nuovo da' gli stessi numeri di partita ad altri
    giocatori."""

    def _due_sorteggi(self, quanti, esito_attuale):
        from tournament import _apply_match_result_to_players, aggiorna_il_girone, registra_il_girone

        tornei = []
        for ordine, esito in ((1, "1-0"), (-1, esito_attuale)):
            torneo = _torneo(quanti)
            registra_il_girone(torneo, {p["id"]: n for n, p in enumerate(torneo["players"][::ordine], 1)})
            for partita in _partite(torneo, 1):
                _apply_match_result_to_players(torneo, partita, esito, *((1.0, 0.0) if esito == "1-0" else (0.0, 1.0)))
            aggiorna_il_girone(torneo)
            tornei.append(torneo)
        return tornei

    @pytest.mark.parametrize("esito", ["1-0", "0-1"])
    def test_dice_che_cambia_il_calendario(self, esito):
        from copie_di_sicurezza import confronta_torneo, righe_del_confronto_torneo

        copia, attuale = self._due_sorteggi(5, esito)
        confronto = confronta_torneo(copia, attuale)
        chi = [{(m["round"], m["id"]): (m["white_player_id"], m["black_player_id"]) for m in _partite(t)} for t in (copia, attuale)]
        diverse = sum(chi[0][k] != chi[1][k] for k in chi[0])
        assert diverse >= 8
        righe = righe_del_confronto_torneo(confronto)
        assert righe[0] == f"Il calendario del girone tornerebbe quello della copia. Partite con altri giocatori: {diverse}"
        cognomi = {p["id"]: p["last_name"] for p in copia["players"]}
        for torneo, elenco in ((attuale, "risultati_persi"), (copia, "risultati_ritrovati")):
            attesi = [(m["id"], m["result"]) for m in _partite(torneo, 1) if chi[0][1, m["id"]] != chi[1][1, m["id"]]]
            assert [(p["id"], p["result"]) for _k, p in confronto[elenco]] == attesi and attesi
        prima = _partite(copia, 1)[0]
        assert f"  T1, {cognomi[prima['white_player_id']]}-{cognomi[prima['black_player_id']]}: 1-0" in righe

    def test_lo_stesso_calendario_e_uno_svizzero_come_prima(self):
        from copie_di_sicurezza import confronta_torneo, righe_del_confronto_torneo

        copia, attuale = self._due_sorteggi(5, "1-0")
        stesso = copy.deepcopy(copia)
        _partite(stesso, 1)[0]["result"] = "0-1"
        confronto = confronta_torneo(copia, stesso)
        assert confronto["partite_con_altri_giocatori"] == 0 and len(confronto["risultati_diversi"]) == 1
        svizzeri = [{**t, "tournament_type": "swiss"} for t in (copia, attuale)]
        assert "restano gli stessi" in righe_del_confronto_torneo(confronta_torneo(*svizzeri))[0]


class TestMotivi:
    def test_nei_gironi_nessun_turno_e_chiuso(self):
        from tournament import motivo_per_tenere_il_risultato

        girone = _avviato(4)
        girone["players_dict"] = {p["id"]: p for p in girone["players"]}
        partita = _partite(girone, 1)[0]
        assert motivo_per_tenere_il_risultato(girone, 1, partita) == "senza_risultato"
        partita["result"] = "1-0"
        assert motivo_per_tenere_il_risultato(girone, 1, partita) is None
        assert motivo_per_tenere_il_risultato({**girone, "tournament_type": "swiss"}, 1, partita) == "turno_chiuso"

    def test_i_ritirati_solo_nella_time_machine_restano(self):
        """Il bivio di uno svizzero toglie i ritirati, come sempre."""
        from tournament import riporta_torneo_alla_preparazione

        for tieni, attesi in ((False, 3), (True, 4)):
            torneo = _torneo(4)
            torneo["players"][0]["withdrawn"] = True
            assert riporta_torneo_alla_preparazione(torneo, tieni_i_ritirati=tieni)
            assert len(torneo["players"]) == attesi and torneo["total_rounds"] == 3
            assert not any(p["withdrawn"] for p in torneo["players"])
