# Prove dei tornei a squadre in preparazione nella finestra, tappa 10 della
# issue 92: la voce Squadre, il ramo squadre e la finestra di una squadra.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""La voce Squadre sta nella procedura guidata e nel ramo Dati, dove INVIO la
cambia; col si' compaiono le sue impostazioni, e al posto degli iscritti c'e'
il ramo delle squadre. Le prove passano dalla finestra principale vera, mai
mostrata."""

import json

import pytest
from test_avvio_del_girone import _apri, _figlie, _nel_file, _testo, _torneo, _voce
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_squadre import giocatore, torneo_a_squadre

from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO
from squadre import e_a_squadre, squadra

IMPOSTAZIONI = ["Scacchiere per incontro: 4", "Ordine delle scacchiere: fisso", "Punti squadra: 2-1-0", "Punteggio primario: punti squadra"]
COLORE = "Preferenze di colore: tipo A"


def _aperto(principale, *a, **k):  # noqa: F811
    torneo = torneo_a_squadre(*a, **k)
    return _apri(principale, json.loads(json.dumps(torneo, default=list)))


def _cerca(principale, **dati):  # noqa: F811
    voce = principale._find_matching_item(principale.tree_root, {"filepath": principale.active_filename, **dati})
    return voce if voce and voce.IsOk() else None


def _testi(principale, voce):  # noqa: F811
    return [principale.tree_ctrl.GetItemText(v) for v in _figlie(principale, voce)]


def _scelta(principale):  # noqa: F811
    return principale.tree_ctrl.GetItemText(principale.tree_ctrl.GetSelection())


def _invio(principale, voce):  # noqa: F811
    class Evento:
        def GetItem(self):
            return voce

    principale.on_tree_item_activated(Evento())


def _canc(principale, voce):  # noqa: F811
    principale._canc_sulla_voce(voce, principale.tree_ctrl.GetItemData(voce))


@pytest.fixture
def scritto(monkeypatch):
    """La finestra in cui si scrive un testo, con la risposta gia' pronta."""
    import wx

    risposte = []

    class Finta:
        def __init__(self, *a, **k):
            self.testo = risposte.pop(0)

        def ShowModal(self):
            return wx.ID_CANCEL if self.testo is None else wx.ID_OK

        def GetValue(self):
            return self.testo or ""

        def Destroy(self):
            pass

    monkeypatch.setattr(wx, "TextEntryDialog", Finta)
    return risposte


@pytest.fixture
def risposte(monkeypatch):
    """Le finestre della squadra, con i dati gia' confermati, e i giocatori
    del database vuoto."""
    import wx

    from gui.dialogs import squadra_dialog

    pronte = []

    class Finta:
        def __init__(self, parent, torneo, la_squadra, players_db, settings):
            self.dati_confermati = pronte.pop(0)

        def ShowModal(self):
            return wx.ID_OK if self.dati_confermati else wx.ID_CANCEL

        def Destroy(self):
            pass

    monkeypatch.setattr(squadra_dialog, "SquadraDialog", Finta)
    return pronte


class TestProcedura:
    @pytest.fixture
    def procedura(self, principale, suoni, finestre):  # noqa: F811
        principale.start_new_tournament_wizard()
        principale.creation_data.update(name="Prova", start_date="2026-12-01", end_date="2026-12-31", time_control="G40/m3s")
        principale.populate_new_tournament_wizard_tree()
        suoni.clear()
        return principale

    @staticmethod
    def _voci(procedura):
        return _testi(procedura, procedura.tree_root)

    def test_invio_sulla_voce_squadre(self, procedura, suoni, finestre):  # noqa: F811
        prima = self._voci(procedura)
        assert prima[2:4] == ["Tipologia: svizzero", "Squadre: no"] and prima[-1] == "Iscrizione Giocatori"
        _invio(procedura, procedura.tree_squadre["teams"])
        voci = self._voci(procedura)
        assert voci[3:10] == ["Squadre: sì", *IMPOSTAZIONI, COLORE, "Luogo (Site): Online"]
        assert "Valore del BYE: patta, punti squadra 1, punti partita 2" in voci
        assert "Colore alla squadra numero 1: Bianco (scelto dall'arbitro)" in voci
        assert voci[-1] == "Crea il torneo e passa alle squadre"
        _invio(procedura, procedura.tree_squadre["teams"])
        assert self._voci(procedura) == prima
        assert (suoni, finestre) == (["conferma"] * 2, [])

    def test_le_impostazioni_girano_e_si_ritrovano(self, procedura, scritto):
        _invio(procedura, procedura.tree_squadre["teams"])
        scritto.append("6")
        for chiave in ("boards", "board_order", "win_points", "primary_score", "color_preference"):
            _invio(procedura, procedura.tree_squadre[chiave])
        cambiate = ["Scacchiere per incontro: 6", "Ordine delle scacchiere: libero", "Punti squadra: 3-1-0", "Punteggio primario: punti partita", "Preferenze di colore: tipo B"]
        assert self._voci(procedura)[4:9] == cambiate
        for _volta in range(2):
            _invio(procedura, procedura.tree_squadre["teams"])
        assert self._voci(procedura)[4:9] == cambiate
        _invio(procedura, procedura.tree_squadre["color_preference"])
        assert self._voci(procedura)[8] == "Preferenze di colore: nessuna"

    @pytest.mark.parametrize("testo", ["1", "11", "quattro", "", None])
    def test_le_scacchiere_fuori_misura(self, procedura, scritto, finestre, suoni, testo):  # noqa: F811
        _invio(procedura, procedura.tree_squadre["teams"])
        suoni.clear()
        scritto.append(testo)
        _invio(procedura, procedura.tree_squadre["boards"])
        assert self._voci(procedura)[4] == "Scacchiere per incontro: 4"
        assert len(finestre) == (testo is not None) and "conferma" not in suoni

    def test_nei_gironi(self, procedura):
        _invio(procedura, procedura.tree_type)
        _invio(procedura, procedura.tree_squadre["teams"])
        voci = self._voci(procedura)
        assert voci[2:9] == ["Tipologia: italiana di andata", "Squadre: sì", *IMPOSTAZIONI, "Luogo (Site): Online"]
        assert "Numero turni: li danno le squadre" in voci and "Valore del BYE: niente" in voci
        for atteso in ("patta, punti squadra 1, punti partita 2", "vittoria, punti squadra 2, punti partita 4", "niente"):
            _invio(procedura, procedura.tree_bye)
            assert f"Valore del BYE: {atteso}" in self._voci(procedura)

    def test_il_giro_delle_tipologie_con_le_squadre(self, procedura):
        """Le Preferenze di colore ci sono solo nello svizzero, e il BYE a
        niente, che lo svizzero non ammette, diventa una patta."""
        procedura.creation_data["bye_value"] = 0.0
        _invio(procedura, procedura.tree_squadre["teams"])
        prima = self._voci(procedura)
        assert "Valore del BYE: patta, punti squadra 1, punti partita 2" in prima
        for _volta in range(2):
            _invio(procedura, procedura.tree_type)
            assert not any(v.startswith(("Preferenze", "Colore")) for v in self._voci(procedura))
        _invio(procedura, procedura.tree_type)
        assert self._voci(procedura) == prima

    @pytest.mark.parametrize("giri", [0, 1, 2])
    def test_il_bye_dei_giocatori_si_ritrova(self, procedura, giri):
        """Trovato dalla revisione: provando le squadre il BYE a zero di uno
        svizzero restava una patta anche tornando ai giocatori."""
        procedura.creation_data["bye_value"] = 0.0
        for volta in range(2):
            for _giro in range(giri if volta else 0):
                _invio(procedura, procedura.tree_type)
            _invio(procedura, procedura.tree_squadre["teams"])
        while procedura.creation_data["tournament_type"] != SVIZZERO:
            _invio(procedura, procedura.tree_type)
        assert procedura.creation_data["bye_value"] == 0.0

    def test_il_colore_casuale_resta_a_sorteggio(self, procedura):
        """Trovato dalla revisione: era sorteggiato alla creazione, e la voce
        lo diceva scelto dall'arbitro."""
        procedura.creation_data["color_board1"] = "random"
        _invio(procedura, procedura.tree_squadre["teams"])
        _invio(procedura, _figlie(procedura, procedura.tree_root)[-1])
        assert _nel_file(procedura.active_filename)["initial_board1_color_setting"] == "random"

    @pytest.mark.parametrize(("tipo", "turni"), [(SVIZZERO, 5), (ANDATA_E_RITORNO, 0)])
    def test_la_creazione(self, procedura, tipo, turni):
        while procedura.creation_data["tournament_type"] != tipo:
            _invio(procedura, procedura.tree_type)
        _invio(procedura, procedura.tree_squadre["teams"])
        _invio(procedura, _figlie(procedura, procedura.tree_root)[-1])
        assert _scelta(procedura) == "aggiungi squadra"
        dati = _nel_file(procedura.active_filename)
        assert (dati["teams"], dati["players"], dati["total_rounds"]) == ([], [], turni)
        assert dati["team_settings"] == {"boards": 4, "board_order": "fixed", "win_points": 2, "primary_score": "match", "color_preference": "A"}
        assert "Aggiungi le squadre con la voce aggiungi squadra" in procedura._resoconto_del_turno_corrente(procedura.current_tournament)
        assert _testo(procedura, "teams") == "Squadre: sì"

    def test_un_torneo_individuale_non_ha_chiavi_in_piu(self, procedura):
        procedura.create_tournament_from_wizard([giocatore("Alfa", n) for n in range(1, 5)])
        assert not {"teams", "team_settings"} & set(_nel_file(procedura.active_filename))
        assert _testo(procedura, "teams") == "Squadre: no"
        assert not e_a_squadre(procedura.current_tournament)

    def test_le_spiegazioni(self, procedura):
        """Nell'area centrale, e a squadre niente parla dei giocatori."""

        class Evento:
            def __init__(self, voce):
                self.voce = voce

            def GetItem(self):
                return self.voce

            def Skip(self):
                pass

        _invio(procedura, procedura.tree_squadre["teams"])
        for tipo in range(2):
            for voce in _figlie(procedura, procedura.tree_root)[3:]:
                procedura.on_tree_selection_changed(Evento(voce))
                testo = procedura.main_text.GetValue()
                assert testo.strip(), procedura.tree_ctrl.GetItemText(voce)
                if procedura.tree_ctrl.GetItemText(voce).startswith(("Numero turni", "Valore del BYE", "Colore")):
                    assert "giocator" not in testo and (tipo == 0 or "squadre" in testo)
            _invio(procedura, procedura.tree_type)


class TestRamoDati:
    def test_le_voci(self, principale):  # noqa: F811
        _aperto(principale, 3, 2, tipo=SVIZZERO)
        dati = _testi(principale, principale.tree_ctrl.GetItemParent(_voce(principale, "name")))
        assert dati[1:8] == ["Tipologia: svizzero", "Squadre: sì", "Scacchiere per incontro: 2", *IMPOSTAZIONI[1:], COLORE]
        principale.show_tournament_data_verbose()
        assert "Squadre iscritte: 3" in principale.main_text.GetValue()

    def test_invio_cambia_e_salva(self, principale, suoni, scritto):  # noqa: F811
        percorso = _aperto(principale, 3, 2, 4)
        suoni.clear()
        for campo in ("team_board_order", "team_win_points", "team_primary_score", "bye_value"):
            principale.on_active_field_activated(_voce(principale, campo), campo)
            assert principale.tree_ctrl.GetSelection() == _voce(principale, campo)
        scritto.append("3")
        principale.on_active_field_activated(_voce(principale, "team_boards"), "team_boards")
        dati = _nel_file(percorso)
        assert dati["team_settings"] == {"boards": 3, "board_order": "free", "win_points": 3, "primary_score": "game", "color_preference": "A"}
        assert dati["bye_value"] == 0.5 and _testo(principale, "bye_value") == "Valore del BYE: patta, punti squadra 1, punti partita 1.5"
        assert suoni == ["conferma"] * 5

    def test_a_torneo_iniziato_non_si_cambia(self, principale, finestre):  # noqa: F811
        torneo = torneo_a_squadre(3, 2)
        from squadre import turno_a_squadre

        torneo["rounds"].append(turno_a_squadre(torneo, 1, [("S1", "S2"), ("S3", None)]))
        percorso = _apri(principale, json.loads(json.dumps(torneo, default=list)))
        with open(percorso, "rb") as file:
            prima = file.read()
        finestre.clear()
        campi = ("teams", "team_boards", "team_board_order", "team_win_points", "team_primary_score", "bye_value")
        for campo in campi:
            principale.on_active_field_activated(_voce(principale, campo), campo)
        assert len(finestre) == len(campi)
        with open(percorso, "rb") as file:
            assert file.read() == prima

    def test_dai_giocatori_alle_squadre_e_ritorno(self, principale, finestre):  # noqa: F811
        """Con degli iscritti c'e' una domanda; tornando indietro, finche' il
        programma resta aperto, si ritrovano."""
        percorso = _apri(principale, _torneo(6))
        prima = _nel_file(percorso)
        finestre.clear()
        principale.on_active_field_activated(_voce(principale, "teams"), "teams")
        assert "Iscritti che escono dal torneo: 6." in finestre[0][1]
        dati = _nel_file(percorso)
        assert dati["players"] == dati["teams"] == [] and dati["total_rounds"] == 0
        assert _cerca(principale, action="add_team_action") and not _cerca(principale, action="show_players")
        principale.on_active_field_activated(_voce(principale, "teams"), "teams")
        dopo = _nel_file(percorso)
        assert [p["id"] for p in dopo["players"]] == [p["id"] for p in prima["players"]]
        assert not {"teams", "team_settings"} & set(dopo) and dopo["total_rounds"] == prima["total_rounds"]

    def test_col_no_non_cambia_niente(self, principale, monkeypatch):  # noqa: F811
        percorso = _apri(principale, _torneo(6))
        monkeypatch.setattr(principale, "_si_o_no", lambda *a, **k: False)
        with open(percorso, "rb") as file:
            prima = file.read()
        principale.on_active_field_activated(_voce(principale, "teams"), "teams")
        with open(percorso, "rb") as file:
            assert file.read() == prima

    def test_uno_svizzero_iniziato_non_ha_la_voce(self, principale):  # noqa: F811
        torneo = _torneo(4)
        from tournament import registra_il_girone

        registra_il_girone(torneo, {p["id"]: n for n, p in enumerate(torneo["players"], 1)})
        _apri(principale, json.loads(json.dumps(torneo, default=list)))
        assert _voce(principale, "teams") is None and _voce(principale, "tournament_type")


class TestRamoSquadre:
    def test_le_voci(self, principale):  # noqa: F811
        _aperto(principale, 2, 2)
        ramo = _cerca(principale, action="show_teams")
        assert principale.tree_ctrl.GetItemText(ramo) == "squadre (2)"
        assert _testi(principale, ramo) == ["Alfa, giocatori 2, media Elo 1985", "Beta, giocatori 2, media Elo 1945", "aggiungi squadra"]
        assert _testi(principale, _figlie(principale, ramo)[0]) == ["1. Alfa1 Nome1 (Elo: 1990, Naz: ITA)", "2. Alfa2 Nome2 (Elo: 1980, Naz: ITA)"]

    def test_aggiungere_cambiare_e_togliere(self, principale, risposte, suoni):  # noqa: F811
        percorso = _aperto(principale, 2, 2)
        suoni.clear()
        nuovi = [giocatore("Gamma", 1, 1800), giocatore("Gamma", 2, 1700)]
        risposte += [{"name": "Gamma", "captain": "Neri", "players": nuovi[:1]}, None, {"name": "Gamma 1", "captain": "", "players": nuovi[::-1]}]
        _invio(principale, _cerca(principale, action="add_team_action"))
        assert _scelta(principale) == "aggiungi squadra"
        ramo = _cerca(principale, action="show_teams")
        assert _testi(principale, ramo)[2] == "Gamma, giocatori 1, media Elo 1800, ne servono almeno 2"
        assert _nel_file(percorso)["teams"][2] == {"id": "S3", "name": "Gamma", "captain": "Neri", "players": ["GAM01"], "withdrawn": False}
        assert _nel_file(percorso)["total_rounds"] == 3
        assert principale.status_text.GetValue().splitlines()[0].strip() == "Squadra Gamma aggiunta. Squadre iscritte: 3."
        # Annullata, non cambia niente.
        _invio(principale, _cerca(principale, action="show_team_detail", team_id="S3"))
        assert _nel_file(percorso)["teams"][2]["name"] == "Gamma"
        _invio(principale, _cerca(principale, action="show_team_detail", team_id="S3"))
        assert _nel_file(percorso)["teams"][2] == {"id": "S3", "name": "Gamma 1", "captain": "", "players": ["GAM02", "GAM01"], "withdrawn": False}
        assert _scelta(principale).startswith("Gamma 1, giocatori 2")
        # CANC su un giocatore, poi sulla squadra.
        _canc(principale, _figlie(principale, _cerca(principale, action="show_team_detail", team_id="S3"))[0])
        assert _nel_file(percorso)["teams"][2]["players"] == ["GAM01"] and "GAM02" not in {p["id"] for p in _nel_file(percorso)["players"]}
        assert _scelta(principale).startswith("Gamma 1, giocatori 1")
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S1"))
        dati = _nel_file(percorso)
        assert [s["id"] for s in dati["teams"]] == ["S2", "S3"] and [p["id"] for p in dati["players"]] == ["BET01", "BET02", "GAM01"]
        assert _scelta(principale) == "squadre (2)" and dati["total_rounds"] == 0

    def test_canc_col_no(self, principale, monkeypatch):  # noqa: F811
        percorso = _aperto(principale, 2, 2)
        chiesto = []
        monkeypatch.setattr(principale, "_si_o_no", lambda titolo, testo, *a, **k: chiesto.append(testo))
        ramo = _cerca(principale, action="show_team_detail", team_id="S1")
        _canc(principale, ramo)
        _canc(principale, _figlie(principale, ramo)[1])
        assert len(chiesto) == 2 and "Alfa" in chiesto[0] and "Alfa2 Nome2" in chiesto[1]
        assert len(_nel_file(percorso)["players"]) == 4

    def test_si_apre_solo_il_ramo_aperto(self, principale):  # noqa: F811
        """Aperta una squadra, il ridisegno non apre le altre."""
        _aperto(principale, 3, 2)
        principale.tree_ctrl.Expand(_cerca(principale, action="show_team_detail", team_id="S2"))
        principale.populate_tree()
        aperte = [chi for chi in ("S1", "S2", "S3") if principale.tree_ctrl.IsExpanded(_cerca(principale, action="show_team_detail", team_id=chi))]
        assert aperte == ["S2"]

    def test_i_comandi_del_menu(self, principale, risposte):  # noqa: F811
        percorso = _aperto(principale, 2, 2)
        assert principale.item_enroll.GetItemLabel() == "&Iscrizione Squadra...\tCtrl+I"
        risposte.append({"name": "Gamma", "captain": "", "players": []})
        principale.on_enroll_players(None)
        assert [s["name"] for s in _nel_file(percorso)["teams"]] == ["Alfa", "Beta", "Gamma"]
        principale.on_view_players(None)
        # Trovato dalla revisione: Ctrl+G non diceva i giocatori.
        assert "    1. Alfa1 Nome1, Elo " in principale.main_text.GetValue()
        assert "SQUADRE ISCRITTE (3)" in principale.main_text.GetValue()
        principale.show_players_list_verbose()
        assert "SQUADRE ISCRITTE (3)" in principale.main_text.GetValue()
        _apri(principale, _torneo(4))
        assert principale.item_enroll.GetItemLabel() == "&Iscrizione Giocatori...\tCtrl+I"

    def test_l_area_centrale(self, principale):  # noqa: F811
        _aperto(principale, 2, 3, 2)
        principale.show_team_detail_verbose("S1")
        assert principale.main_text.GetValue().strip().splitlines() == [
            "SCHEDA DELLA SQUADRA Alfa",
            "Capitano: Capitano Alfa",
            "Scacchiere per incontro: 3",
            "Media Elo dei 2 più forti: 1985",
            "Giocatori in ordine di scacchiera:",
            "1. Alfa1 Nome1, Elo 1990",
            "2. Alfa2 Nome2, Elo 1980",
            "Alfa: giocatori 2, ne servono almeno 3.",
        ]
        principale.show_player_detail_verbose(principale.current_tournament["players"][1])
        assert "Squadra: Alfa, numero 2 della lista" in principale.main_text.GetValue()
        principale.show_standings_verbose()
        testo = principale.main_text.GetValue()
        assert "Elenco Iniziale delle Squadre (Prima del Turno 1)" in testo and "svizzero" not in testo.lower()
        assert "    Alfa                     [1985]    2" in testo


class TestAvvioFermo:
    """I tornei a squadre che non possono partire."""

    def test_una_lista_corta_lo_dice_prima(self, principale, finestre):  # noqa: F811
        _aperto(principale, 4, 3, 2)
        finestre.clear()
        principale.start_tournament_matchmaking()
        assert "Queste squadre non possono ancora giocare:\nAlfa: giocatori 2, ne servono almeno 3." in finestre[0][1]

    def test_un_file_storto_non_lascia_l_albero_a_meta(self, principale, tmp_path):  # noqa: F811
        """Trovato dalla rilettura: una squadra senza nome fermava l'albero,
        per tutti i tornei."""
        torneo = json.loads(json.dumps(torneo_a_squadre(3, 2), default=list))
        torneo["name"] = "Storto"
        del torneo["teams"][1]["name"]
        torneo.pop("players_dict")
        (tmp_path / "Tornello - Storto.json").write_text(json.dumps(torneo), encoding="utf-8")
        _aperto(principale, 2, 2)
        principale.populate_tree()
        assert _cerca(principale, action="add_team_action") and _cerca(principale, action="start_tournament_matchmaking_action")


class TestFinestraDellaSquadra:
    @pytest.fixture
    def apri(self, principale, suoni, monkeypatch):  # noqa: F811
        """La finestra vera di una squadra, mai mostrata."""
        from gui.dialogs import squadra_dialog

        monkeypatch.setattr(squadra_dialog, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        aperte = []

        def _apri_la_squadra(torneo, la_squadra=None):
            dlg = squadra_dialog.SquadraDialog(principale, torneo, la_squadra, {}, principale.settings)
            dlg.messaggi, dlg.domande, dlg.chiusa = [], [], []
            dlg._messaggio = lambda titolo, testo: dlg.messaggi.append((titolo, testo))
            dlg._domanda = lambda titolo, testo: dlg.domande.append((titolo, testo)) or dlg.risposta
            dlg.EndModal = dlg.chiusa.append
            dlg.risposta = True
            aperte.append(dlg)
            suoni.clear()
            return dlg

        yield _apri_la_squadra
        for dlg in aperte:
            dlg.Destroy()

    @pytest.fixture
    def iscrizione(self, monkeypatch):
        """La finestra dell'iscrizione, con i giocatori scelti gia' pronti."""
        import wx

        from gui.dialogs import player_enrollment_dialog

        stato = {"scelti": None, "aperta": None}

        class Finta:
            def __init__(self, parent, players_db, iscritti, settings, **altro):
                stato["aperta"] = {"iscritti": [p["id"] for p in iscritti], "esclusi": [p["id"] for p in altro["esclusi"]], "nome": altro["nome_della_squadra"]}

            def ShowModal(self):
                return wx.ID_CANCEL if stato["scelti"] is None else wx.ID_OK

            def get_enrolled_players(self):
                return stato["scelti"] or []

            def Destroy(self):
                pass

        monkeypatch.setattr(player_enrollment_dialog, "PlayerEnrollmentDialog", Finta)
        return stato

    def test_una_squadra_nuova(self, apri, iscrizione, suoni):  # noqa: F811
        torneo = torneo_a_squadre(2, 2)
        dlg = apri(torneo)
        assert dlg.situazione.GetValue().splitlines() == ["Scacchiere per incontro: 2", "Giocatori: 0, da 2 a 4"]
        dlg.on_conferma(None)
        assert dlg.messaggi[0][0] == "Nome non valido" and dlg.chiusa == []
        dlg.nome.SetValue(" alfa ")
        dlg.on_conferma(None)
        assert "alfa" in dlg.messaggi[1][1]
        dlg.nome.SetValue("Gamma")
        dlg.capitano.SetValue(" Neri ")
        iscrizione["scelti"] = [giocatore("Gamma", 1, 1700), giocatore("Gamma", 2, 1900), giocatore("Gamma", 3, 1800)]
        dlg.on_aggiungi(None)
        assert iscrizione["aperta"] == {"iscritti": [], "esclusi": ["ALF01", "ALF02", "BET01", "BET02"], "nome": "Gamma"}
        assert list(dlg.lista.GetStrings()) == ["1. Gamma2 Nome2, Elo 1900", "2. Gamma3 Nome3, Elo 1800", "3. Gamma1 Nome1, Elo 1700"]
        assert dlg.situazione.GetValue().splitlines()[1:] == ["Giocatori: 3, da 2 a 4", "Media Elo dei 2 più forti: 1850"]
        dlg._sposta(1)
        assert dlg.lista.GetSelection() == 1 and dlg.lista.GetString(0) == "1. Gamma3 Nome3, Elo 1800"
        dlg.lista.SetSelection(2)
        dlg._sposta(1)
        assert suoni[-1] == "errore"
        dlg.on_togli(None)
        assert suoni[-1] == "rimozione_giocatore" and dlg.lista.GetSelection() == 1
        dlg.on_ordina(None)
        dlg.on_conferma(None)
        import wx

        assert dlg.chiusa == [wx.ID_OK]
        assert (dlg.dati_confermati["name"], dlg.dati_confermati["captain"]) == ("Gamma", "Neri")
        assert [g["id"] for g in dlg.dati_confermati["players"]] == ["GAM02", "GAM03"]
        assert [s["name"] for s in torneo["teams"]] == ["Alfa", "Beta"]

    def test_chi_c_era_resta_al_suo_posto(self, apri, iscrizione):
        torneo = torneo_a_squadre(2, 2, 3)
        dlg = apri(torneo, squadra(torneo, "S1"))
        dlg._sposta(1)
        iscrizione["scelti"] = [torneo["players_dict"]["ALF01"], giocatore("Alfa", 9, 2400), torneo["players_dict"]["ALF03"]]
        dlg.on_aggiungi(None)
        assert [g["id"] for g in dlg.giocatori] == ["ALF01", "ALF03", "ALF09"]

    def test_non_piu_del_doppio_delle_scacchiere(self, apri, iscrizione):
        torneo = torneo_a_squadre(2, 2)
        dlg = apri(torneo, squadra(torneo, "S1"))
        iscrizione["scelti"] = list(dlg.giocatori) + [giocatore("Alfa", n) for n in range(5, 8)]
        dlg.on_aggiungi(None)
        assert dlg.messaggi[0][0] == "Troppi giocatori" and len(dlg.giocatori) == 2

    def test_a_torneo_iniziato_si_aggiunge_soltanto_in_fondo(self, apri, iscrizione, suoni):  # noqa: F811
        import wx

        torneo = torneo_a_squadre(2, 2)
        torneo["rounds"] = [{"round": 1, "matches": [], "team_matches": []}]
        dlg = apri(torneo, squadra(torneo, "S1"))
        assert [p.IsShown() for p in (dlg.btn_aggiungi, dlg.btn_su, dlg.btn_giu, dlg.btn_togli, dlg.btn_elo)] == [True, False, False, False, False]

        class Canc:
            def GetKeyCode(self):
                return wx.WXK_DELETE

        dlg.on_tasto_lista(Canc())
        assert suoni == ["errore"] and len(dlg.giocatori) == 2
        iscrizione["scelti"] = [giocatore("Alfa", 9, 2400)]
        dlg.on_aggiungi(None)
        assert iscrizione["aperta"]["iscritti"] == [] and set(iscrizione["aperta"]["esclusi"]) == {"ALF01", "ALF02", "BET01", "BET02"}
        assert [g["id"] for g in dlg.giocatori] == ["ALF01", "ALF02", "ALF09"]
        dlg.risposta = False
        dlg.on_conferma(None)
        assert dlg.chiusa == [] and "Alfa9 Nome9" in dlg.domande[0][1]
        dlg.risposta = True
        dlg.on_conferma(None)
        assert dlg.chiusa == [wx.ID_OK]

    def test_annulla_chiede_soltanto_se_si_perde_qualcosa(self, apri, suoni):  # noqa: F811
        import wx

        torneo = torneo_a_squadre(2, 2)
        dlg = apri(torneo, squadra(torneo, "S1"))
        dlg.on_annulla(None)
        assert dlg.domande == [] and dlg.chiusa == [wx.ID_CANCEL] and dlg.dati_confermati is None
        dlg.capitano.SetValue("Altro")
        dlg.risposta = False
        dlg.on_annulla(None)
        assert len(dlg.domande) == 1 and dlg.chiusa == [wx.ID_CANCEL]

    @pytest.mark.parametrize("iniziato", [False, True])
    def test_l_iscrizione_vera_e_chi_e_in_un_altra_squadra(self, principale, monkeypatch, iniziato):  # noqa: F811
        """Chi ha gia' una squadra non si offre, ma cercandolo si trova, col
        nome della squadra, e INVIO lo rifiuta. Trovato dalla revisione:
        prima spariva, e l'arbitro lo credeva fuori dal database."""
        from gui.dialogs import player_enrollment_dialog as pe

        for m, nome in ((pe, "play_sound"),):
            monkeypatch.setattr(m, nome, lambda *a, **k: None)
        messaggi = []

        class Messaggio:
            def __init__(self, genitore, titolo, testo, **altro):
                messaggi.append(testo)

            def ShowModal(self):
                return 5100

            def Destroy(self):
                pass

        monkeypatch.setattr("gui.dialogs.accessible_msg_dialog.AccessibleMsgDialog", Messaggio)
        di_beta = giocatore("Beta", 1)
        di_beta["fide_id_num_str"] = "900001"
        database = {p["id"]: p for p in [giocatore("Alfa", 1), giocatore("Alfa", 2), di_beta]}
        monkeypatch.setattr(pe, "search_players", lambda query, exclude_fide_ids: [{"id_fide": n, "last_name": f"Fide{n}", "first_name": "X"} for n in (900001, 900002) if str(n) not in exclude_fide_ids])
        dlg = pe.PlayerEnrollmentDialog(principale, database, [], principale.settings, esclusi=[di_beta], nome_della_squadra="Torre & Re", squadra_di={"BET01": "Beta"}, da_aggiungere=iniziato)
        try:
            titolo = "Giocatori da aggiungere a Torre & Re" if iniziato else "Giocatori di Torre & Re"
            assert dlg.GetTitle() == titolo
            # La e commerciale si raddoppia nell'etichetta, e non per NVDA.
            assert dlg.sb_enrolled.GetLabelText() == dlg._nome_iscritti.nome == f"{titolo} (0)"
            dlg.on_search_local_changed(None)
            assert [p["id"] for p in dlg.local_results_map] == ["ALF01", "ALF02"]
            dlg.search_local.ChangeValue("beta1")
            dlg.on_search_local_changed(None)
            assert dlg.list_local_results.GetStrings()[0].startswith("Beta1 Nome1, già in Beta (")
            dlg.list_local_results.SetSelection(0)
            dlg.on_add_local(None)
            dlg.search_fide.ChangeValue("fide")
            dlg.esegui_ricerca_fide()
            assert [v.split(" (")[0] for v in dlg.list_fide_results.GetStrings()] == ["Fide900001 X, già in Beta", "Fide900002 X"]
            dlg.list_fide_results.SetSelection(0)
            dlg.on_add_fide(None)
            assert dlg.enrolled_players == [] and len(database) == 3
            assert messaggi == [f"{nome} è già nella squadra Beta, e un giocatore sta in una sola squadra." for nome in ("Beta1 Nome1", "Fide900001 X")]
        finally:
            import wx

            for valore in vars(dlg).values():
                if isinstance(valore, wx.Timer):
                    valore.Stop()
            dlg.DestroyChildren()
            dlg.Destroy()


def test_nessun_nome_del_mixin_e_anche_nella_finestra():
    """Un metodo di MainFrame, o di wx, con lo stesso nome vincerebbe in
    silenzio su quello delle squadre."""
    import wx

    from gui.main_frame import MainFrame
    from gui.squadre_frame import SquadreFrame

    nomi = {n for n in vars(SquadreFrame) if not n.startswith("__")}
    assert len(nomi) > 20
    assert not nomi & (set(vars(MainFrame)) | set(dir(wx.Frame)))
    assert "__init__" not in vars(SquadreFrame)


@pytest.mark.parametrize("tipo", [ANDATA, SVIZZERO])
def test_il_file_della_classifica_e_l_elenco_delle_squadre(principale, tmp_path, tipo):  # noqa: F811
    _aperto(principale, 3, 2, tipo=tipo)
    principale._save_state()
    testo = (tmp_path / "Tornello - Squadre - Classifica.txt").read_text(encoding="utf-8-sig")
    assert "Elenco Iniziale delle Squadre" in testo and "Punteggio primario: punti squadra" in testo
    assert ("tabelle di Berger" in testo) is (tipo == ANDATA) and "bbpPairings" not in testo
    assert not any(p.get("display_rank") for p in _nel_file(principale.active_filename)["players"])
