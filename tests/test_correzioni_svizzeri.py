"""Le correzioni degli svizzeri individuali nate dai tornei a squadre: gli
esiti del pie' di pagina senza i bye (issue 103), la programmazione di un
giorno passato (104), il colore a sorteggio scelto dal ramo Dati (110), la
finalizzazione che si ferma se la classifica non si calcola (111), e la voce
scelta dell'albero che si legge anche con gli occhi (106)."""

import collections
import copy
import ctypes
import datetime
import json
import os
import pathlib

import pytest
import test_canc_nell_albero as canc

principale = canc.principale
suoni = canc.suoni

GIOCATORI = (("ALF", "Alfieri", 2010), ("BAR", "Barbieri", 1955), ("CAR", "Caruso", 1902), ("DEL", "Delfini", 1848), ("ESP", "Esposito", 1799))


def _in_preparazione(principale, monkeypatch, tmp_path, colore="white1", quanti=5):
    """Uno svizzero nato dalla procedura guidata, e il colore scelto poi nel
    ramo Dati."""
    import finalizzazione
    import gui.main_frame as mf
    from config import PLAYER_DB_FILE

    domande = canc._Domande()
    monkeypatch.setattr(mf, "AccessibleMsgDialog", domande)
    monkeypatch.setattr(finalizzazione, "play_sound", lambda *a, **k: None)
    schede = [
        {"id": c, "first_name": "Nome", "last_name": k, "current_elo": float(e), "initial_elo": float(e), "games_played": 40, "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0}, "tournaments_played": []}
        for c, k, e in GIOCATORI
    ]
    with open(PLAYER_DB_FILE, "w", encoding="utf-8") as f:
        json.dump({"schema_version": 2, "players": schede}, f)
    principale.start_new_tournament_wizard()
    principale.creation_data.update(name="Prova", start_date="2026-11-01", end_date="2026-11-28", rounds=2, chief_arbiter="Gabry")
    principale.create_tournament_from_wizard([{"id": c, "first_name": "Nome", "last_name": k, "current_elo": e} for c, k, e in GIOCATORI[:quanti]])
    principale.current_tournament["initial_board1_color_setting"] = colore
    principale._save_state()
    return domande


def _nel_file(principale):
    with open(principale.active_filename, encoding="utf-8") as f:
        return json.load(f)


def _gioca_il_turno(principale, risultato="1-0"):
    for partita in principale.current_tournament["rounds"][-1]["matches"]:
        if not partita.get("result"):
            principale.apply_match_result(partita, risultato)


class TestPieDiPagina:
    def test_il_bye_non_conta_negli_esiti(self, principale, monkeypatch, suoni, tmp_path):
        """Due vittorie del Bianco e un bye: VB 100%, come dice il manuale.
        Il turno invece conta tutte le partite, bye compreso."""
        from stats import indicatori_pie_di_pagina

        _in_preparazione(principale, monkeypatch, tmp_path)
        principale.start_tournament_matchmaking()
        torneo = principale.current_tournament
        riposo = next(m for m in torneo["rounds"][0]["matches"] if m["result"] == "BYE")
        assert riposo["black_player_id"] is None
        adesso = datetime.datetime(2026, 11, 3)
        assert indicatori_pie_di_pagina(torneo, adesso)["vb"] == "--"
        _gioca_il_turno(principale)
        valori = indicatori_pie_di_pagina(torneo, adesso)
        assert [valori[chiave] for chiave in ("vb", "pa", "vn", "fb", "fn", "pb", "rt")] == ["100.0%", "0.0%", "0.0%", "0.0%", "0.0%", "100.0%", "100.0%"]
        # Il segnaposto dei turni vecchi vale lo stesso.
        riposo["black_player_id"] = "BYE_PLAYER_ID"
        assert indicatori_pie_di_pagina(torneo, adesso) == valori


class TestProgrammazione:
    @pytest.mark.parametrize(("giorni", "scelto"), [(-3, 0), (None, 0), (2, 2), (400, 0)])
    def test_un_giorno_che_non_si_propone_lascia_oggi(self, app_grafica, monkeypatch, giorni, scelto):
        import wx

        import utils
        from gui.dialogs.result_dialog import ScheduleDialog
        from gui.settings import DEFAULT_SETTINGS

        monkeypatch.setattr(utils, "play_sound", lambda *a, **k: True)
        monkeypatch.setattr(utils, "bip_di_scelta", lambda *a, **k: None)
        oggi = datetime.date.today()
        turno = {"round": 1, "start_date": (oggi - datetime.timedelta(days=5)).isoformat(), "end_date": (oggi + datetime.timedelta(days=5)).isoformat()}
        torneo = {"current_round": 1, "round_dates": [turno], "end_date": turno["end_date"]}
        programmazione = {} if giorni is None else {"date": (oggi + datetime.timedelta(days=giorni)).isoformat(), "time": "21:00"}
        telaio = wx.Frame(None)
        telaio.settings = dict(DEFAULT_SETTINGS)
        dlg = ScheduleDialog(telaio, programmazione, telaio.settings, torneo)
        try:
            assert [giorno for giorno, pulsante in dlg.radio_buttons if pulsante.GetValue()] == [oggi + datetime.timedelta(days=scelto)]
        finally:
            dlg.DestroyChildren()
            dlg.Destroy()
            telaio.Destroy()


class TestColoreASorteggio:
    @pytest.mark.parametrize(("uscito", "lato"), [("white1", "white_player_id"), ("black1", "black_player_id")])
    def test_si_sorteggia_all_avvio(self, principale, monkeypatch, suoni, tmp_path, uscito, lato):
        import abbinamento_squadre

        monkeypatch.setattr(abbinamento_squadre.random, "choice", lambda _due: uscito)
        _in_preparazione(principale, monkeypatch, tmp_path, "random")
        assert _nel_file(principale)["initial_board1_color_setting"] == "random"
        principale.start_tournament_matchmaking()
        salvato = _nel_file(principale)
        assert salvato["initial_board1_color_setting"] == uscito
        # Anche in memoria, e coi salvataggi che seguono.
        _gioca_il_turno(principale)
        assert _nel_file(principale)["initial_board1_color_setting"] == uscito
        # L'albero e i dati del torneo dicono chi ha scelto il colore.
        nome = {"white1": "Bianco", "black1": "Nero"}[uscito] + " (sorteggiato da Tornello)"
        voce = canc._voce(principale, action="show_data", field_active="color_board1", filepath=principale.active_filename)
        assert principale.tree_ctrl.GetItemText(voce) == "Colore al giocatore più forte: " + nome
        principale.show_tournament_data_verbose()
        assert "scacchiera 1: " + nome in principale.main_text.GetValue()
        assert any(partita[lato] == "ALF" for partita in salvato["rounds"][0]["matches"])

    @pytest.mark.parametrize("esaurito", [True, False])
    def test_se_il_turno_non_nasce_torna_casuale(self, principale, monkeypatch, suoni, tmp_path, esaurito):
        import tournament

        _in_preparazione(principale, monkeypatch, tmp_path, "random")
        visti = []
        monkeypatch.setattr(tournament, "generate_pairings_for_round", lambda t: visti.append(t["initial_board1_color_setting"]))
        monkeypatch.setattr(tournament, "abbinamento_esaurito", lambda _t: esaurito)
        monkeypatch.setattr(principale, "_proponi_abbinamento_manuale", lambda numero: visti.append(principale.current_tournament["initial_board1_color_setting"]))
        monkeypatch.setattr(principale, "_avvisa_abbinamento_fallito", lambda _t: None)
        principale.start_tournament_matchmaking()
        # La composizione a mano parte dal colore uscito.
        assert len(visti) == 1 + esaurito and set(visti) <= {"white1", "black1"}
        assert principale.current_tournament["initial_board1_color_setting"] == "random"
        assert "initial_board1_color_drawn" not in principale.current_tournament

    def test_dalla_procedura_guidata_resta_casuale(self, principale, monkeypatch, suoni, tmp_path):
        """Lo sorteggia l'avvio, come per le squadre."""
        _in_preparazione(principale, monkeypatch, tmp_path)
        principale.start_new_tournament_wizard()
        principale.creation_data.update(name="Altra", start_date="2026-11-01", end_date="2026-11-28", rounds=2, chief_arbiter="Gabry", color_board1="random")
        principale.create_tournament_from_wizard([{"id": c, "first_name": "Nome", "last_name": k, "current_elo": e} for c, k, e in GIOCATORI])
        assert _nel_file(principale)["initial_board1_color_setting"] == "random"
        voce = canc._voce(principale, action="show_data", field_active="color_board1", filepath=principale.active_filename)
        assert principale.tree_ctrl.GetItemText(voce) == "Colore al giocatore più forte: Casuale (scelto da Tornello)"
        principale.show_tournament_data_verbose()
        assert "scacchiera 1: Casuale (scelto da Tornello)" in principale.main_text.GetValue()

    @pytest.mark.parametrize(("scelta", "valore"), [(0, "white1"), (1, "black1"), (2, "random")])
    def test_scelto_dopo_una_time_machine_non_e_piu_sorteggiato(self, principale, monkeypatch, suoni, tmp_path, scelta, valore):
        """Il colore uscito resta, finche' l'arbitro non ne sceglie uno, anche
        lo stesso."""
        import wx

        _in_preparazione(principale, monkeypatch, tmp_path, "white1")
        principale.current_tournament["initial_board1_color_drawn"] = True
        principale._save_state()
        principale.populate_tree()

        class Finta:
            def __init__(self, *_a):
                pass

            def SetSelection(self, _i):
                pass

            def ShowModal(self):
                return wx.ID_OK

            def GetSelection(self):
                return scelta

            def Destroy(self):
                pass

        monkeypatch.setattr(wx, "SingleChoiceDialog", Finta)
        voce = canc._voce(principale, action="show_data", field_active="color_board1", filepath=principale.active_filename)
        principale.tree_ctrl.SelectItem(voce)
        principale.on_active_field_activated(voce, "color_board1")
        salvato = _nel_file(principale)
        assert (salvato["initial_board1_color_setting"], "initial_board1_color_drawn" in salvato) == (valore, False)
        assert "sorteggiato" not in principale.tree_ctrl.GetItemText(voce)

    def test_il_modello_lo_conserva(self):
        from models import Tournament

        dati = {"name": "Prova", "initial_board1_color_setting": "black1", "initial_board1_color_drawn": True}
        assert Tournament.from_dict(dati).to_dict()["initial_board1_color_drawn"] is True
        assert "initial_board1_color_drawn" not in Tournament.from_dict({"name": "Prova"}).to_dict()

    def test_un_colore_scelto_non_si_sorteggia(self, principale, monkeypatch, suoni, tmp_path):
        import abbinamento_squadre

        monkeypatch.setattr(abbinamento_squadre.random, "choice", lambda _due: pytest.fail("sorteggiato"))
        _in_preparazione(principale, monkeypatch, tmp_path, "black1")
        principale.start_tournament_matchmaking()
        assert _nel_file(principale)["initial_board1_color_setting"] == "black1"


class TestFinalizzazione:
    @pytest.mark.parametrize("guasta", ["chiave_della_classifica", "valori_degli_spareggi"])
    def test_un_errore_nella_classifica_ferma_tutto(self, principale, monkeypatch, suoni, tmp_path, cestino_finto, guasta):
        """Fino alla 12.0.6 si andava avanti: gli Elo cambiavano, il torneo
        finiva in archivio non concluso, senza che la finestra lo dicesse."""
        import config
        import finalizzazione
        import reports
        from db_players import load_players_db

        _in_preparazione(principale, monkeypatch, tmp_path)
        principale.start_tournament_matchmaking()
        _gioca_il_turno(principale)
        principale.generate_next_round()
        _gioca_il_turno(principale)
        percorso = principale.active_filename
        file = (pathlib.Path(percorso), pathlib.Path(config.PLAYER_DB_FILE))
        prima = [p.read_bytes() for p in file]

        def rotta(*_a, **_k):
            raise KeyError("S9")

        torneo, avvisi = copy.deepcopy(principale.current_tournament), []
        with monkeypatch.context() as guasto:
            guasto.setattr(reports, guasta, rotta)
            assert finalizzazione.finalize_tournament(torneo, load_players_db(), percorso, avvisi) is False
        assert len(avvisi) == 1
        assert avvisi[0].startswith("La classifica finale non si è potuta calcolare: 'S9'. La finalizzazione si ferma qui")
        assert torneo["concluded"] is False
        assert not any(g.get("final_rank") or g.get("final_tiebreaks") for g in torneo["players"])
        assert [p.read_bytes() for p in file] == prima
        assert not list(tmp_path.glob("Closed Tournaments/**/*.json"))
        # Passato il guasto, si finalizza.
        assert finalizzazione.finalize_tournament(torneo, load_players_db(), percorso, []) is True

    def test_nel_file_concluso_resta_il_taglio_usato(self, principale, monkeypatch, suoni, tmp_path, cestino_finto):
        """Con due tagli accesi insieme la colonna salvata ha il nome di
        quello che il conto usa, e la classifica conclusa la ritrova."""
        import finalizzazione
        from db_players import load_players_db
        from reports import get_standings_text

        _in_preparazione(principale, monkeypatch, tmp_path)
        principale.current_tournament["tiebreaks"] = [{"key": "BH", "modifiers": {"median1": True, "cut1": True}}, {"key": "DE", "modifiers": {}}]
        principale.start_tournament_matchmaking()
        _gioca_il_turno(principale)
        principale.generate_next_round()
        _gioca_il_turno(principale)
        torneo = copy.deepcopy(principale.current_tournament)
        in_corso = get_standings_text(copy.deepcopy(torneo), players_db=load_players_db())
        assert finalizzazione.finalize_tournament(torneo, load_players_db(), principale.active_filename, []) is True
        assert torneo["tiebreaks"][0] == {"key": "BH", "modifiers": {"cut1": True}}
        assert all(set(g["final_tiebreaks"]) == {"BH-C1", "DE"} for g in torneo["players"])
        concluso = get_standings_text(torneo, players_db=load_players_db())

        def righe(testo):
            return [riga for riga in testo.splitlines() if ", Nome " in riga and "[" in riga.split(", Nome ")[1][:20] and not riga.startswith("Pos")]

        assert len(righe(concluso)) == 5
        assert [riga[:75] for riga in righe(concluso)] == [riga[:75] for riga in righe(in_corso)]


@pytest.mark.skipif(os.name != "nt", reason="i temi sono di Windows")
@pytest.mark.parametrize(("testo", "sfondo"), [([0, 100, 0], [0, 0, 0]), ([0, 0, 0], [100, 100, 100])])
@pytest.mark.parametrize("fuoco", [True, False])
def test_la_voce_scelta_si_legge(app_grafica, testo, sfondo, fuoco):
    """Issue 106: l'albero fotografato, e il contrasto fra lo sfondo della
    voce scelta e il suo testo, almeno 4,5 a 1 come vogliono le WCAG."""
    import wx

    from gui.settings import CONTRASTO_MINIMO_DEI_DIALOGHI, DEFAULT_SETTINGS, apply_visual_settings, rapporto_di_contrasto

    telaio = wx.Frame(None, size=(500, 200))
    try:
        altrove = wx.TextCtrl(telaio, size=(50, 20))
        albero = wx.TreeCtrl(telaio, size=(480, 150), style=wx.TR_DEFAULT_STYLE | wx.TR_HIDE_ROOT)
        apply_visual_settings(albero, {**DEFAULT_SETTINGS, "rgb_text": testo, "rgb_back": sfondo})
        scelta = albero.AppendItem(albero.AddRoot(""), "Tornei in corso")
        (albero if fuoco else altrove).SetFocus()
        albero.SelectItem(scelta)
        assert albero.HasFocus() is fuoco

        larga, alta = albero.GetClientSize()
        figura = wx.Bitmap(larga, alta, 24)
        dc = wx.MemoryDC(figura)
        # WM_PRINTCLIENT, col contenuto della finestra.
        ctypes.windll.user32.SendMessageW(ctypes.c_void_p(albero.GetHandle()), 0x0318, ctypes.c_void_p(dc.GetHDC()), ctypes.c_void_p(4))
        dc.SelectObject(wx.NullBitmap)
        foto = figura.ConvertToImage()
        zona = albero.GetBoundingRect(scelta, textOnly=True)
        conto = collections.Counter(
            (foto.GetRed(x, y), foto.GetGreen(x, y), foto.GetBlue(x, y)) for x in range(zona.x, zona.right) for y in range(zona.y, zona.bottom)
        )
        # Mezzo in piu', che pct_to_byte non perda un'unita'. Il blu della
        # selezione di Windows col bianco fa 4,499, che si scrive 4,5.
        colori = [[(canale + 0.5) / 255 * 100 for canale in colore] for colore, quanti in conto.most_common() if quanti >= 20]
        contrasto = max((rapporto_di_contrasto(colori[0], altro) for altro in colori[1:]), default=1)
        assert round(contrasto, 1) >= CONTRASTO_MINIMO_DEI_DIALOGHI, conto.most_common(5)
    finally:
        telaio.Destroy()
