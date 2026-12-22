# Prove delle osservazioni raccolte a novembre 2026, issue 74.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Dalla 10.20.3. Piccole cose viste durante altri lavori, ognuna con la sua
prova: l'esportazione del calendario, il testo del ramo giocate, il messaggio
di un file che non si apre, l'etichetta di un torneo, il fattore K stimato, il
volume a zero, la cancellazione di un risultato in console, il riepilogo di
una creazione sospesa, il guasto del controllo degli aggiornamenti."""

import copy
import json
import os
import re
from types import SimpleNamespace

import pytest
import test_canc_sui_turni as turni
import test_console as console
from test_canc_nell_albero import _apri, _domande, _partita, _torneo, _voce, principale, suoni  # noqa: F401
from test_console import Copione, _adattatore

muto = console.muto
RADICE = os.path.join(os.path.dirname(__file__), "..")


class TestIlCalendario:
    @staticmethod
    def _finestra_del_file(monkeypatch, percorso):
        """La finestra Salva con nome finta: gli argomenti con cui si apre, e
        il percorso che risponde."""
        import wx

        aperte = []

        class Finta:
            def __init__(self, genitore, messaggio, **opzioni):
                aperte.append(opzioni)

            def ShowModal(self):
                return wx.ID_OK

            def GetPath(self):
                return str(percorso)

            def Destroy(self):
                pass

        monkeypatch.setattr(wx, "FileDialog", Finta)
        return aperte

    @pytest.mark.parametrize("scelta", [False, True])
    def test_si_apre_nella_cartella_dei_report(self, principale, suoni, monkeypatch, tmp_path, scelta):  # noqa: F811
        """Li' l'eliminazione e la finalizzazione riconoscono il calendario:
        fino alla 10.20.2 Windows proponeva l'ultima cartella usata."""
        from config import user_data_path

        torneo = _torneo()
        cartella = tmp_path / "report scelti"
        cartella.mkdir()
        if scelta:
            torneo["custom_save_path"] = str(cartella)
        _apri(principale, torneo)
        aperte = self._finestra_del_file(monkeypatch, cartella / "Tornello - Canc - Calendario.ics")
        suoni.clear()

        principale.on_export_ics(None)

        attesa = str(cartella) if scelta else user_data_path("")
        assert os.path.normcase(os.path.abspath(aperte[0]["defaultDir"])) == os.path.normcase(os.path.abspath(attesa))
        assert "BEGIN:VCALENDAR" in (cartella / "Tornello - Canc - Calendario.ics").read_text(encoding="utf-8")
        assert suoni == ["conferma"]

    def test_un_file_che_non_si_scrive(self, principale, suoni, monkeypatch, tmp_path):  # noqa: F811
        """Il messaggio accessibile, con il suono dell'errore e la sola
        descrizione del motivo, senza il percorso con le barre doppie."""
        _apri(principale)
        self._finestra_del_file(monkeypatch, tmp_path / "manca" / "calendario.ics")
        domande = _domande(monkeypatch)
        suoni.clear()

        principale.on_export_ics(None)

        assert [(d.titolo, d.testo) for d in domande.aperte] == [("Errore", "Errore durante l'esportazione: No such file or directory")]
        assert suoni == ["errore"]

    def test_senza_partite_programmate(self, principale, suoni, monkeypatch):  # noqa: F811
        torneo = _torneo()
        for turno in torneo["rounds"]:
            for partita in turno["matches"]:
                partita.pop("schedule_info", None)
                partita["is_scheduled"] = False
        _apri(principale, torneo)
        domande = _domande(monkeypatch)
        suoni.clear()

        principale.on_export_ics(None)

        assert [(d.titolo, d.testo) for d in domande.aperte] == [("Esporta Calendario", "Non ci sono partite pianificate in questo torneo.")]
        assert suoni == ["errore"]


class TestNellAlbero:
    def test_il_ramo_giocate_nomina_canc(self, principale):  # noqa: F811
        percorso = _apri(principale)
        voce = _voce(principale, action="category_giocate", filepath=percorso, round=2)
        principale.on_tree_selection_changed(SimpleNamespace(GetItem=lambda: voce))
        testo = principale.main_text.GetValue()
        assert "Partite Giocate - Turno 2" in testo
        assert "Nel turno corrente, con Canc su una partita la si riporta fra quelle da giocare." in testo

    def test_un_file_che_non_si_apre_lo_dice_una_volta(self, principale, suoni, monkeypatch):  # noqa: F811
        """Le frecce sulle altre voci dello stesso torneo lasciano parlare la
        barra di stato; il messaggio torna passando da un altro torneo, e con
        INVIO. Fino alla 10.20.2 usciva a ogni freccia."""
        from config import user_data_path

        altro = _torneo()
        altro["name"] = "Altro"
        percorso_altro = user_data_path("Tornello - Altro.json")
        with open(percorso_altro, "w", encoding="utf-8") as file:
            json.dump({k: v for k, v in altro.items() if k != "players_dict"}, file)
        rotto = _apri(principale)
        principale.populate_tree()
        principale.load_tournament(percorso_altro, rebuild_tree=False)
        os.remove(rotto)
        domande = _domande(monkeypatch)

        def freccia(**dati):
            voce = _voce(principale, **dati)
            principale.on_tree_selection_changed(SimpleNamespace(GetItem=lambda: voce))
            return len(domande.aperte)

        assert freccia(action="show_players", filepath=rotto) == 1
        assert domande.aperte[0].titolo == "Apertura non riuscita"
        assert freccia(action="show_standings", filepath=rotto) == 1
        assert freccia(action="show_tiebreaks", filepath=rotto) == 1
        assert principale.last_status_msg == "Il torneo non si è aperto: nessun torneo aperto."
        assert freccia(action="show_players", filepath=percorso_altro) == 1
        assert principale._e_il_torneo_aperto(percorso_altro)
        assert freccia(action="show_standings", filepath=rotto) == 2

    @pytest.mark.parametrize(
        ("etichetta", "nome", "atteso"),
        [
            ("Alfa", "Alfa", ""),
            ("Alfa (dalla cartella chiavetta)", "Alfa", " (dalla cartella chiavetta)"),
            ("Alfa", "Al", None),
            ("Alfa due", "Alfa", None),
            ("Alfa", "Beta", None),
        ],
    )
    def test_il_seguito_dell_etichetta(self, etichetta, nome, atteso):
        """Fino alla 10.20.2 la voce Alfa di un torneo che in memoria si
        chiamava Al diventava Xfa con il nome nuovo X."""
        from gui.main_frame import _seguito_dell_etichetta

        assert _seguito_dell_etichetta(etichetta, nome) == atteso


def test_il_fattore_k_stimato_delle_tre_cadenze():
    """Il file txt del database diceva soltanto quello standard."""
    from test_elo_nel_database import _scrivi_il_database

    import config
    from db_players import load_players_db, save_players_db

    _scrivi_il_database(({"id": "ROSMA001", "first_name": "Mario", "last_name": "Rossi", "current_elo": 1900, "elo_rapid": 1800, "elo_blitz": 0, "fide_k_factor": 20, "fide_rapid_k": 10, "fide_blitz_k": None, "games_played": 50},))
    assert save_players_db(load_players_db())
    with open(config.PLAYER_DB_TXT_FILE, encoding="utf-8-sig") as file:
        testo = file.read()
    assert "K-Factor Stimato: 20 (Rapid 10, Blitz 40)," in testo


class TestIlVolumeAZero:
    """Tre preset hanno note piu' forti del volume di base: a zero si
    sentivano ancora."""

    @pytest.mark.parametrize(("impostazioni", "torneo", "suona"), [(0.0, None, False), (0.5, {"base_volume": 0}, False), (0.5, {"base_volume": None}, True), (0.0, {"base_volume": 0.3}, True), (0.01, {}, True)])
    def test_zero_e_silenzio(self, monkeypatch, impostazioni, torneo, suona):
        import GBUtils

        import utils

        partiti = []
        monkeypatch.setattr(utils, "_volume_impostazioni", impostazioni)
        monkeypatch.setattr(GBUtils.Acusticator, "riproduci", lambda *a, **k: partiti.append(True) or True)
        for evento in ("avvertimento", "proposta_coppie", "coppia_invertita", "conferma"):
            assert bool(utils.play_sound(evento, torneo)) is suona, evento
        utils.bip_di_scelta(3, 24, torneo)
        assert len(partiti) == (5 if suona else 0)


class TestCancellaInConsole:
    def test_come_cancella_risultato(self, monkeypatch, muto, capsys):
        """La partita torna fra le programmate, con il PGN in sospeso, e il
        torneo e' quello che da' cancella_risultato, che usa la finestra."""
        import config
        from controller import TournamentController
        from models import Tournament
        from tournament import _apply_match_result_to_players, cancella_risultato, load_tournament

        torneo, _fotografie, _ritirato = turni._torneo_vero(abbinati=4)
        partita = next(m for m in torneo["rounds"][3]["matches"] if m["id"] == 14)
        partita["schedule_info"] = {"date": "2026-11-20", "time": "17:30", "channel": "Sala A", "arbiter": ""}
        partita["is_scheduled"] = False
        partita["pgn"] = '[Event "Turni"]\n[Result "1-0"]\n\n1. e4 e5 1-0'
        _apply_match_result_to_players(torneo, partita, "1-0", 1.0, 0.0)
        copione = Copione(monkeypatch, tasti=["cancella", "2", ""], conferme=[True, False])
        guida = TournamentController(_adattatore(copione))
        guida.tournament = Tournament.from_dict({k: v for k, v in torneo.items() if k != "players_dict"})
        guida.active_filename = config.user_data_path("Tornello - Turni.json")
        guida._save_state()
        atteso = load_tournament(guida.active_filename)
        atteso["players_dict"] = {g["id"]: g for g in atteso["players"]}
        cancella_risultato(atteso, 4, next(m for m in atteso["rounds"][3]["matches"] if m["id"] == 14))

        guida._main_loop()

        salvato = load_tournament(guida.active_filename)
        cancellata = next(m for m in salvato["rounds"][3]["matches"] if m["id"] == 14)
        assert (cancellata["result"], cancellata["is_scheduled"]) == (None, True)
        assert '[Result "*"]' in cancellata["pgn"]
        assert salvato["rounds"] == atteso["rounds"]
        assert [(g["id"], g["points"], g["results_history"]) for g in salvato["players"]] == [(g["id"], g["points"], g["results_history"]) for g in atteso["players"]]
        righe = capsys.readouterr().out.splitlines()
        punto = righe.index("Risultato cancellato e punteggi ricalcolati.")
        assert righe[punto + 1].startswith("Torna fra le programmate, con la programmazione di prima: ")
        assert righe[punto + 1].endswith(" alle 17:30.")


@pytest.mark.parametrize("prende", [True, False], ids=["il cestino lo prende", "il cestino non lo prende"])
def test_il_riepilogo_di_una_creazione_completata(monkeypatch, muto, tmp_path, cestino_finto, prende):
    """Completata la creazione sospesa, il file _sospeso.txt va nel cestino.
    Fino alla 10.20.2 restava accanto al torneo."""
    import config
    import ui
    from controller import TournamentController

    console.TestRipresaDellaCreazioneSospesa()._sospeso()
    riepilogo = config.user_data_path("Tornello - Console_Prova_sospeso.txt")
    with open(riepilogo, "w", encoding="utf-8") as file:
        file.write("Riepilogo del torneo in preparazione: Console_Prova\n")
    cestino_finto.prende = prende
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ui, "_conferma_lista_giocatori_torneo", lambda torneo, db: True)
    copione = Copione(monkeypatch, tasti=["", "", "c"], conferme=[True, True])
    guida = TournamentController(_adattatore(copione))

    guida._select_or_create_tournament()

    assert [r.round for r in guida.tournament.rounds] == [1]
    assert cestino_finto.tentativi == [riepilogo]
    assert os.path.exists(riepilogo) is not prende


def test_il_valore_del_bye_di_un_file_che_non_lo_dice(principale, monkeypatch):  # noqa: F811
    """La voce Valore del BYE del ramo Dati dice 0.5, e la scelta parte da
    li': fino alla 10.20.2 partiva da 1.0."""
    import wx

    # In preparazione: dal primo abbinamento il valore non si cambia piu'.
    torneo = copy.deepcopy(_torneo())
    torneo["rounds"] = []
    torneo.pop("bye_value")
    percorso = _apri(principale, torneo)
    scelte = []

    class SceltaFinta:
        def __init__(self, genitore, messaggio, titolo, voci, *a, **k):
            self.voci = voci

        def SetSelection(self, indice):
            scelte.append(self.voci[indice])

        def ShowModal(self):
            return wx.ID_CANCEL

        def Destroy(self):
            pass

        def __getattr__(self, nome):
            return lambda *a, **k: None

    monkeypatch.setattr(wx, "SingleChoiceDialog", SceltaFinta)
    voce = _voce(principale, action="show_data", filepath=percorso, field_active="bye_value")
    principale.on_tree_item_activated(SimpleNamespace(GetItem=lambda: voce, Skip=lambda: None))
    assert scelte and scelte[0].startswith("0.5")


def test_il_manuale_usa_il_simbolo_della_percentuale():
    with open(os.path.join(RADICE, "MANUALE.txt"), encoding="utf-8") as file:
        assert not re.search(r"\d per cento", file.read())
