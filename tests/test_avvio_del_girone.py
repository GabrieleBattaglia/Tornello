# Prove della creazione e dell'avvio di un girone all'italiana, tappa 3 della
# issue 92: la voce Tipologia, il sorteggio e il calendario nell'albero.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""La tipologia si sceglie nella procedura guidata e nel ramo Dati, dove INVIO
passa alla seguente; i turni li danno gli iscritti; all'avvio la finestra del
sorteggio da' i numeri, e il calendario nasce tutto insieme. Le prove passano
dalla finestra principale vera, mai mostrata, e dal modulo tournament."""

import copy
import json
from itertools import combinations

import pytest
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)

from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO, calendario, numeri_completi, sorteggia

COGNOMI = ("Alfieri", "Bruni", "Caruso", "Donati", "Esposito", "Fabbri", "Gallo", "Longo")


def _giocatori(quanti):
    return [
        {"id": f"G{n:03d}", "first_name": f"Nome{n}", "last_name": COGNOMI[n] if n < len(COGNOMI) else f"Cognome{n}", "current_elo": 1800 - n, "initial_elo": 1800.0 - n}
        for n in range(quanti)
    ]


def _torneo(quanti, tipo=ANDATA, **altro):
    """Un torneo in preparazione, come lo scrive la procedura guidata."""
    from models import Tournament
    from tournament import prepara_il_calendario

    torneo = Tournament.from_dict({
        "name": "Girone",
        "tournament_id": "GIRONE",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "total_rounds": 5,
        "players": _giocatori(quanti),
        "tournament_type": tipo,
        "bye_value": 0.5 if tipo == SVIZZERO else 0.0,
        **altro,
    }).to_dict()
    prepara_il_calendario(torneo)
    return torneo


def _apri(principale, torneo):  # noqa: F811
    from config import user_data_path

    percorso = user_data_path(f"Tornello - {torneo['name']}.json")
    with open(percorso, "w", encoding="utf-8") as file:
        json.dump({k: v for k, v in torneo.items() if k != "players_dict"}, file)
    principale.load_tournament(percorso)
    assert principale.current_tournament["name"] == torneo["name"]
    return percorso


def _nel_file(percorso):
    with open(percorso, encoding="utf-8") as file:
        return json.load(file)


def _voce(principale, campo):  # noqa: F811
    voce = principale._find_matching_item(principale.tree_root, {"action": "show_data", "filepath": principale.active_filename, "field_active": campo})
    return voce if voce and voce.IsOk() else None


def _testo(principale, campo):  # noqa: F811
    voce = _voce(principale, campo)
    return principale.tree_ctrl.GetItemText(voce) if voce else None


def _figlie(principale, voce):  # noqa: F811
    trovate = []
    figlia, cookie = principale.tree_ctrl.GetFirstChild(voce)
    while figlia.IsOk():
        trovate.append(figlia)
        figlia, cookie = principale.tree_ctrl.GetNextChild(voce, cookie)
    return trovate


def _voci_dei_turni(principale):  # noqa: F811
    """I testi delle voci sotto turni, nel ramo del torneo aperto."""
    dati = principale.tree_ctrl.GetItemParent(principale.tree_ctrl.GetItemParent(_voce(principale, "name")))
    turni = next(v for v in _figlie(principale, dati) if principale.tree_ctrl.GetItemText(v).startswith("turni ("))
    return [principale.tree_ctrl.GetItemText(v) for v in _figlie(principale, turni)]


class TestCalendario:
    """registra_il_girone, senza finestre."""

    @pytest.mark.parametrize("tipo", [ANDATA, ANDATA_E_RITORNO])
    @pytest.mark.parametrize("quanti", [3, 4, 7, 8, 15, 16])
    def test_le_partite_sono_quelle_della_tabella(self, quanti, tipo):
        from tournament import registra_il_girone

        torneo = _torneo(quanti, tipo)
        numeri = sorteggia(p["id"] for p in torneo["players"])
        registra_il_girone(torneo, numeri)

        assert {p["id"]: p["draw_number"] for p in torneo["players"]} == numeri
        attesi = calendario(quanti, tipo)
        assert [t["round"] for t in torneo["rounds"]] == list(range(1, len(attesi) + 1))
        for turno, coppie in zip(torneo["rounds"], attesi, strict=True):
            assert [(numeri[m["white_player_id"]], numeri.get(m["black_player_id"])) for m in turno["matches"]] == coppie
            assert [m["result"] for m in turno["matches"]] == ["BYE" if nero is None else None for _bianco, nero in coppie]
        partite = [m for t in torneo["rounds"] for m in t["matches"]]
        assert [m["id"] for m in partite] == list(range(1, len(partite) + 1))
        assert torneo["next_match_id"] == len(partite) + 1
        assert torneo["total_rounds"] == len(torneo["round_dates"]) == len(attesi)
        assert torneo["current_round"] == 1
        # Ognuno incontra tutti, una volta o due.
        incontri = [frozenset((m["white_player_id"], m["black_player_id"])) for m in partite if m["black_player_id"]]
        volte = 2 if tipo == ANDATA_E_RITORNO else 1
        assert sorted(map(sorted, incontri)) == sorted(sorted(c) for c in combinations(numeri, 2) for _volta in range(volte))

    def test_il_riposo_non_da_ancora_punti(self):
        """Li da' quando il suo turno e' completo."""
        from tournament import registra_il_girone

        torneo = _torneo(5, bye_value=1.0)
        registra_il_girone(torneo, sorteggia(p["id"] for p in torneo["players"]))
        assert all(p["points"] == 0 and not p["results_history"] for p in torneo["players"])

    @pytest.mark.parametrize("guasto", ["doppio", "mancante", "vuoto", "estraneo", "fuori"])
    def test_numeri_che_non_tornano(self, guasto):
        from tournament import registra_il_girone

        torneo = _torneo(4)
        numeri = {p["id"]: n for n, p in enumerate(torneo["players"], 1)}
        if guasto == "doppio":
            numeri["G003"] = 1
        elif guasto == "mancante":
            del numeri["G003"]
        elif guasto == "vuoto":
            numeri["G003"] = None
        elif guasto == "estraneo":
            numeri["ALTRO"] = numeri.pop("G003")
        else:
            numeri["G003"] = 5
        prima = copy.deepcopy(torneo)
        with pytest.raises(ValueError):
            registra_il_girone(torneo, numeri)
        assert torneo == prima

    def test_il_sorteggio_da_numeri_diversi(self):
        """Con dieci giocatori due sorteggi uguali capitano una volta su tre
        milioni e mezzo: cinque uguali di fila no."""
        numeri = [sorteggia(range(10)) for _volta in range(5)]
        assert all(numeri_completi(n) for n in numeri)
        assert any(n != numeri[0] for n in numeri[1:])

    def test_salvataggio_e_riapertura(self):
        from models import Tournament
        from tournament import registra_il_girone

        torneo = _torneo(5, ANDATA_E_RITORNO)
        registra_il_girone(torneo, sorteggia(p["id"] for p in torneo["players"]))
        torneo.pop("players_dict")
        riletto = Tournament.from_dict(json.loads(json.dumps(torneo, default=list))).to_dict()
        assert riletto["rounds"] == torneo["rounds"]
        assert riletto["tournament_type"] == ANDATA_E_RITORNO
        assert [p["draw_number"] for p in riletto["players"]] == [p["draw_number"] for p in torneo["players"]]

    def test_il_ritorno_alla_preparazione_toglie_i_numeri(self):
        from tournament import registra_il_girone, riporta_torneo_alla_preparazione

        torneo = _torneo(6)
        registra_il_girone(torneo, sorteggia(p["id"] for p in torneo["players"]))
        torneo["players"][0]["withdrawn"] = True
        riporta_torneo_alla_preparazione(torneo)
        assert torneo["rounds"] == [] and len(torneo["players"]) == 5
        assert all("draw_number" not in p for p in torneo["players"])
        assert torneo["total_rounds"] == len(torneo["round_dates"]) == 5


class TestIscrittiETurni:
    @pytest.mark.parametrize(
        ("quanti", "tipo", "parte", "turni"),
        [(0, ANDATA, False, 0), (2, ANDATA, False, 0), (3, ANDATA, True, 3), (100, ANDATA, True, 99), (101, ANDATA, False, 101), (50, ANDATA_E_RITORNO, True, 98), (51, ANDATA_E_RITORNO, False, 102)],
    )
    def test_i_limiti(self, quanti, tipo, parte, turni):
        from tournament import controlla_iscritti_e_turni

        torneo = _torneo(quanti, tipo)
        si_puo, motivo, avvertimento = controlla_iscritti_e_turni(torneo)
        assert (si_puo, avvertimento, torneo["total_rounds"]) == (parte, None, turni)
        assert bool(motivo) != parte
        assert len(torneo["round_dates"]) == (turni if parte else 0)

    @pytest.mark.parametrize("quanti", [6, 7])
    def test_il_ritirato_di_uno_svizzero_esce_dagli_iscritti(self, quanti):
        """Trovato dalla rilettura: ritirato in uno svizzero riportato alla
        preparazione, restava nel girone senza una partita, e i nomi dei
        turni e il Koya lo contavano."""
        from gironi import andata_o_ritorno
        from spareggi_gironi import punti_possibili
        from tournament import iscritti_al_girone, registra_il_girone

        torneo = _torneo(quanti, ANDATA_E_RITORNO)
        torneo["players"][0]["withdrawn"] = True
        veri = [p["id"] for p in iscritti_al_girone(torneo)]
        registra_il_girone(torneo, {chi: n for n, chi in enumerate(veri, 1)})
        assert [p["id"] for p in torneo["players"]] == veri == list(torneo["players_dict"])
        assert punti_possibili(torneo) == 2 * (quanti - 2)
        meta = len(torneo["rounds"]) // 2
        nomi = [andata_o_ritorno(torneo, r["round"]) for r in torneo["rounds"]]
        assert len(set(nomi[:meta])) == len(set(nomi[meta:])) == 1 and nomi[0] != nomi[-1]

    def test_uno_svizzero_resta_com_era(self):
        """prepara_il_calendario rifa' le sue date, e i turni restano quelli
        dell'arbitro."""
        from tournament import controlla_iscritti_e_turni

        torneo = _torneo(4, SVIZZERO)
        assert torneo["total_rounds"] == 5 and len(torneo["round_dates"]) == 5
        assert controlla_iscritti_e_turni(torneo)[0] is False


BH = {"key": "BH", "modifiers": {"cut": 1}}
SB = {"key": "SB", "modifiers": {}}


class TestCambioDiTipologia:
    """cambia_la_tipologia, senza finestre."""

    def test_il_giro_intero_lascia_il_torneo_com_era(self):
        from tournament import cambia_la_tipologia

        torneo = _torneo(6, SVIZZERO, total_rounds=4, bye_value=1.0, tiebreaks=[BH, SB])
        prima = copy.deepcopy(torneo)
        da_parte = {}
        assert cambia_la_tipologia(torneo, ANDATA, da_parte) == ["BH"]
        assert (torneo["tournament_type"], torneo["total_rounds"], torneo["bye_value"], torneo["tiebreaks"]) == (ANDATA, 5, 0.0, [SB])
        torneo["bye_value"] = 0.5
        assert cambia_la_tipologia(torneo, ANDATA_E_RITORNO, da_parte) == []
        assert (torneo["total_rounds"], torneo["bye_value"], len(torneo["round_dates"])) == (10, 0.5, 10)
        assert cambia_la_tipologia(torneo, SVIZZERO, da_parte) == []
        assert torneo == prima
        # Anche il girone ritrova quello che l'arbitro gli aveva dato.
        cambia_la_tipologia(torneo, ANDATA, da_parte)
        assert (torneo["bye_value"], torneo["tiebreaks"]) == (0.5, [SB])

    @pytest.mark.parametrize("scritti", [False, True])
    def test_i_predefiniti_diventano_quelli_del_tipo_nuovo(self, scritti):
        """Anche scritti per esteso nel file, come li lascia la finestra
        degli spareggi confermata senza cambiare niente."""
        from reports import criteri_di_spareggio
        from tiebreak_criteria import get_default_tiebreaks
        from tournament import cambia_la_tipologia

        torneo = _torneo(6, SVIZZERO, **({"tiebreaks": get_default_tiebreaks()} if scritti else {}))
        assert cambia_la_tipologia(torneo, ANDATA, {}) == []
        assert "tiebreaks" not in torneo
        assert [c["key"] for c in criteri_di_spareggio(torneo)] == ["DE", "WIN", "SB", "KS"]

    def test_i_criteri_del_formato_vecchio(self):
        from tournament import cambia_la_tipologia

        torneo = _torneo(6, SVIZZERO, tiebreaks=["buchholz_cut1", "buchholz", "aro"])
        usciti = cambia_la_tipologia(torneo, ANDATA, {})
        assert set(usciti) == {"BH"}
        assert [c["key"] for c in torneo["tiebreaks"]] == ["ARO"]

    def test_dal_girone_riaperto_allo_svizzero(self):
        """Senza niente da parte i turni sono quelli che la procedura guidata
        propone, il BYE mezzo punto, e il Koya esce."""
        from tournament import cambia_la_tipologia

        torneo = _torneo(8, ANDATA, tiebreaks=[{"key": "KS", "modifiers": {}}, SB])
        assert cambia_la_tipologia(torneo, SVIZZERO, {}) == ["KS"]
        assert "tournament_type" not in torneo
        assert (torneo["total_rounds"], torneo["bye_value"], torneo["tiebreaks"], len(torneo["round_dates"])) == (5, 0.5, [SB], 5)


class TestProceduraGuidata:
    @pytest.fixture
    def procedura(self, principale, suoni, finestre):  # noqa: F811
        principale.start_new_tournament_wizard()
        principale.creation_data.update(start_date="2026-12-01", end_date="2026-12-31")
        suoni.clear()
        return principale

    @staticmethod
    def _voci(procedura):
        return [procedura.tree_ctrl.GetItemText(v) for v in _figlie(procedura, procedura.tree_root)]

    def _invio(self, procedura, voce):
        """INVIO sulla voce, come lo manda l'albero."""

        class Evento:
            def GetItem(self):
                return voce

        procedura.on_tree_item_activated(Evento())

    def test_invio_fa_girare_la_tipologia(self, procedura, suoni, finestre):  # noqa: F811
        prima = self._voci(procedura)
        assert prima[1:3] == ["Nome torneo *: Non impostato", "Tipologia: svizzero"]
        assert "Colore al giocatore più forte: Bianco (scelto dall'arbitro)" in prima
        for nome in ("italiana di andata", "italiana di andata e ritorno"):
            self._invio(procedura, procedura.tree_type)
            voci = self._voci(procedura)
            assert voci[2] == f"Tipologia: {nome}"
            assert "Numero turni: li danno gli iscritti" in voci and "Valore del BYE: 0.0" in voci
            assert not any(v.startswith("Colore") for v in voci)
        self._invio(procedura, procedura.tree_type)
        assert self._voci(procedura) == prima
        assert (suoni, finestre) == (["conferma"] * 3, [])

    def test_il_bye_e_il_colore_scelti_si_ritrovano(self, procedura):
        procedura.creation_data.update(bye_value=1.0, color_board1="black1", rounds=7)
        procedura.populate_new_tournament_wizard_tree()
        for _volta in range(3):
            self._invio(procedura, procedura.tree_type)
        voci = self._voci(procedura)
        assert "Valore del BYE: 1.0" in voci and "Numero turni: 7" in voci
        assert "Colore al giocatore più forte: Nero (scelto dall'arbitro)" in voci

    def test_invio_sui_turni_del_girone_spiega(self, procedura, suoni, finestre):  # noqa: F811
        self._invio(procedura, procedura.tree_type)
        suoni.clear()
        self._invio(procedura, procedura.tree_rounds)
        assert [titolo for titolo, _testo_ in finestre] == ["Numero Turni"]
        assert "li danno gli iscritti" in finestre[0][1]
        assert suoni == ["apertura"]

    @pytest.mark.parametrize(("quanti", "voce"), [(2, "Numero turni: servono almeno 3 iscritti"), (5, "Numero turni: 5"), (6, "Numero turni: 5")])
    def test_il_girone_nasce_in_preparazione(self, procedura, finestre, tmp_path, quanti, voce):  # noqa: F811
        self._invio(procedura, procedura.tree_type)
        procedura.creation_data.update(name="Nuovo", save_path=str(tmp_path))
        procedura.create_tournament_from_wizard(_giocatori(quanti))
        salvato = _nel_file(procedura.active_filename)
        assert (salvato["tournament_type"], salvato["bye_value"], salvato["rounds"]) == (ANDATA, 0.0, [])
        assert len(salvato["round_dates"]) == salvato["total_rounds"]
        assert _testo(procedura, "total_rounds") == voce
        assert _testo(procedura, "tournament_type") == "Tipologia: italiana di andata"
        assert _testo(procedura, "color_board1") is None
        assert _voci_dei_turni(procedura) == ["sorteggia i numeri e crea il calendario"]
        assert finestre == []

    def test_uno_svizzero_non_ha_la_tipologia_nel_file(self, procedura, tmp_path):
        procedura.creation_data.update(name="Nuovo", save_path=str(tmp_path))
        procedura.create_tournament_from_wizard(_giocatori(6))
        salvato = _nel_file(procedura.active_filename)
        assert "tournament_type" not in salvato and "draw_number" not in salvato["players"][0]
        assert _voci_dei_turni(procedura) == ["calcola il turno 1"]


def test_il_benvenuto_cita_i_gironi(principale):  # noqa: F811
    principale.main_text.Clear()
    principale.show_intro_message()
    testo = principale.main_text.GetValue()
    assert "con sistema svizzero/olandese e i gironi all'italiana." in testo
    assert "Ctrl+Z: Time Machine (annulla l'ultimo turno generato; in un girone riporta alla preparazione)" in testo


class TestRamoDati:
    def test_invio_fa_girare_la_tipologia(self, principale, suoni, finestre):  # noqa: F811
        percorso = _apri(principale, _torneo(6, SVIZZERO, total_rounds=4))
        prima = _nel_file(percorso)
        suoni.clear()
        visti = []
        for _volta in range(3):
            principale.on_active_field_activated(_voce(principale, "tournament_type"), "tournament_type")
            visti.append((_testo(principale, "tournament_type"), _testo(principale, "total_rounds"), _testo(principale, "bye_value"), _testo(principale, "color_board1") is None))
            assert principale.tree_ctrl.GetSelection() == _voce(principale, "tournament_type")
            assert f"Tipologia: {visti[-1][0][11:]}" in principale.main_text.GetValue()
        assert visti == [
            ("Tipologia: italiana di andata", "Numero turni: 5", "Valore del BYE: 0.0", True),
            ("Tipologia: italiana di andata e ritorno", "Numero turni: 10", "Valore del BYE: 0.0", True),
            ("Tipologia: svizzero", "Numero turni: 4", "Valore del BYE: 0.5", False),
        ]
        dopo = _nel_file(percorso)
        assert {k: dopo.get(k) for k in ("total_rounds", "bye_value", "tournament_type", "tiebreaks", "round_dates")} == {
            k: prima.get(k) for k in ("total_rounds", "bye_value", "tournament_type", "tiebreaks", "round_dates")
        }
        assert (suoni, finestre) == (["conferma"] * 3, [])

    @staticmethod
    def _tre_voci(principale):  # noqa: F811
        return [_testo(principale, campo) for campo in ("tournament_type", "total_rounds", "bye_value")]

    def test_ogni_torneo_ritrova_le_sue_impostazioni(self, principale, suoni, finestre):  # noqa: F811
        """Trovato dalla rilettura: cambiando tipologia a un secondo torneo,
        quelle del primo si perdevano."""
        def cambia():
            principale.on_active_field_activated(_voce(principale, "tournament_type"), "tournament_type")

        alfa = _apri(principale, _torneo(8, SVIZZERO, name="Alfa", total_rounds=6, bye_value=1.0))
        cambia()
        _apri(principale, _torneo(8, SVIZZERO, name="Beta", total_rounds=4))
        cambia()
        principale.load_tournament(alfa)
        cambia()
        cambia()
        assert self._tre_voci(principale) == ["Tipologia: svizzero", "Numero turni: 6", "Valore del BYE: 1.0"]

    def test_una_copia_ripristinata_parte_dalle_sue(self, principale, suoni, finestre):  # noqa: F811
        """Le impostazioni messe da parte prima del ripristino non sono del
        torneo che torna."""
        from types import SimpleNamespace

        percorso = _apri(principale, _torneo(8, SVIZZERO, total_rounds=6, bye_value=1.0))
        principale.on_active_field_activated(_voce(principale, "tournament_type"), "tournament_type")
        principale._dopo_il_ripristino(SimpleNamespace(riuscito=True, tipo="torneo", destinazione=percorso, tolti=[]))
        assert principale._impostazioni_da_parte == {}

    @pytest.mark.parametrize("quanti", [0, 2])
    def test_con_meno_di_tre_iscritti_i_turni_non_si_sanno(self, principale, quanti):  # noqa: F811
        """Trovato dalla rilettura: diceva Turno Corrente: 1 di 0."""
        _apri(principale, _torneo(quanti))
        assert principale.main_text.GetValue().startswith("Torneo: Girone\nNumero turni: servono almeno 3 iscritti\n")
        principale.show_tournament_data_verbose()
        testo = principale.main_text.GetValue()
        assert "Numero turni: servono almeno 3 iscritti" in testo and "Numero totale di turni" not in testo

    def test_i_criteri_che_escono_li_dice_un_messaggio(self, principale, finestre):  # noqa: F811
        _apri(principale, _torneo(6, SVIZZERO, tiebreaks=[{"key": "BH", "modifiers": {}}, {"key": "SB", "modifiers": {}}]))
        principale.on_active_field_activated(_voce(principale, "tournament_type"), "tournament_type")
        assert [titolo for titolo, _testo_ in finestre] == ["Spareggi cambiati"]
        assert "italiana di andata" in finestre[0][1] and "Buchholz" in finestre[0][1] and "Sonneborn" not in finestre[0][1]

    def test_a_torneo_iniziato_non_si_cambia(self, principale, suoni, finestre):  # noqa: F811
        from tournament import registra_il_girone

        torneo = _torneo(4)
        registra_il_girone(torneo, sorteggia(p["id"] for p in torneo["players"]))
        torneo = json.loads(json.dumps(torneo, default=list))
        percorso = _apri(principale, torneo)
        with open(percorso, "rb") as file:
            prima = file.read()
        suoni.clear()
        principale.on_active_field_activated(_voce(principale, "tournament_type"), "tournament_type")
        with open(percorso, "rb") as file:
            assert file.read() == prima
        assert suoni == ["errore"]
        assert _testo(principale, "tournament_type") == "Tipologia: italiana di andata"

    def test_un_iscritto_in_meno_cambia_i_turni(self, principale, monkeypatch):  # noqa: F811
        import wx

        import gui.main_frame as mf

        class Si:
            def __init__(self, *a, **k):
                pass

            def ShowModal(self):
                return wx.ID_YES

            def Destroy(self):
                pass

        percorso = _apri(principale, _torneo(8, ANDATA_E_RITORNO))
        assert _testo(principale, "total_rounds") == "Numero turni: 14"
        monkeypatch.setattr(mf, "AccessibleMsgDialog", Si)
        for quanti, turni in ((7, 14), (6, 10)):
            giocatore = principale.current_tournament["players"][0]
            voce = principale._find_matching_item(principale.tree_root, {"action": "show_player_detail", "filepath": percorso, "player": giocatore})
            principale.delete_player_from_tournament(voce, giocatore)
            salvato = _nel_file(percorso)
            assert (len(salvato["players"]), salvato["total_rounds"], len(salvato["round_dates"])) == (quanti, turni, turni)
            assert _testo(principale, "total_rounds") == f"Numero turni: {turni}"


class _SorteggioFinto:
    """La finestra del sorteggio con la risposta gia' pronta."""

    risposta = None

    def __init__(self, parent, torneo, settings):
        self.numeri_confermati = self.risposta

    def ShowModal(self):
        import wx

        return wx.ID_OK if self.numeri_confermati else wx.ID_CANCEL

    def Destroy(self):
        pass


class TestAvvio:
    @pytest.fixture
    def sorteggio(self, monkeypatch):
        from gui.dialogs import sorteggio_dialog

        monkeypatch.setattr(sorteggio_dialog, "SorteggioDialog", _SorteggioFinto)
        monkeypatch.setattr(_SorteggioFinto, "risposta", {f"G{n:03d}": n + 1 for n in range(5)})
        return _SorteggioFinto

    def test_l_albero_ha_tutti_i_turni(self, principale, suoni, sorteggio):  # noqa: F811
        percorso = _apri(principale, _torneo(5))
        suoni.clear()
        principale.start_tournament_matchmaking()
        assert _voci_dei_turni(principale) == ["Turno corrente (1/5)", "Turno 2", "Turno 3", "Turno 4", "Turno 5"]
        assert principale.tree_ctrl.GetItemText(principale.tree_ctrl.GetSelection()) == "Turno corrente (1/5)"
        assert suoni == ["nuovo_turno"]
        assert principale.status_text.GetValue().startswith("Girone iniziato: creato il calendario di 5 turni.")
        salvato = _nel_file(percorso)
        assert len(salvato["rounds"]) == 5 and [p["draw_number"] for p in salvato["players"]] == [1, 2, 3, 4, 5]
        # Riaperto dal file e' lo stesso, e non si iscrive piu' nessuno.
        principale.load_tournament(percorso)
        assert _voci_dei_turni(principale)[0] == "Turno corrente (1/5)"
        # Finalizza e' accesa dalla 10.26.0: dice quali partite mancano.
        assert not principale.item_enroll.IsEnabled() and principale.item_finalize.IsEnabled()

    def test_i_turni_completati_stanno_da_parte(self, principale, sorteggio):  # noqa: F811
        """Il turno 3 completo prima del primo: il corrente resta l'1."""
        percorso = _apri(principale, _torneo(5))
        principale.start_tournament_matchmaking()
        torneo = _nel_file(percorso)
        for partita in torneo["rounds"][2]["matches"]:
            partita["result"] = partita["result"] or "1-0"
        _apri(principale, torneo)
        assert _voci_dei_turni(principale) == ["Completati (1)", "Turno corrente (1/5)", "Turno 2", "Turno 4", "Turno 5"]

    def test_tutti_i_turni_completi_si_finalizza(self, principale, sorteggio):  # noqa: F811
        percorso = _apri(principale, _torneo(5))
        principale.start_tournament_matchmaking()
        torneo = _nel_file(percorso)
        for turno in torneo["rounds"]:
            for partita in turno["matches"]:
                partita["result"] = partita["result"] or "1-0"
        torneo["current_round"] = 5
        _apri(principale, torneo)
        assert _voci_dei_turni(principale) == ["Completati (5)", "Finalizza il torneo"]
        assert principale.item_finalize.IsEnabled()

    @pytest.mark.parametrize("scritti", [0, 2, 9])
    def test_un_numero_di_turni_sbagliato_nel_file(self, principale, sorteggio, monkeypatch, scritti):  # noqa: F811
        """Trovato dalla rilettura: con un numero piu' grande, a partite
        finite l'albero proponeva di calcolare un altro turno, e con uno piu'
        piccolo non proponeva la finalizzazione."""
        import wx

        import tournament

        percorso = _apri(principale, {**_torneo(5), "total_rounds": scritti})
        assert _testo(principale, "total_rounds") == "Numero turni: 5"
        principale.start_tournament_matchmaking()
        torneo = _nel_file(percorso)
        for partita in (m for turno in torneo["rounds"] for m in turno["matches"]):
            partita["result"] = partita["result"] or "1-0"
        torneo.update(current_round=5, total_rounds=scritti)
        _apri(principale, torneo)
        assert _voci_dei_turni(principale) == ["Completati (5)", "Finalizza il torneo"]
        # Anche quando il torneo aperto e' un altro.
        _apri(principale, _torneo(4, name="Altro"))
        voce = principale._find_matching_item(principale.tree_root, {"action": "finalize_tournament_action", "filepath": percorso})
        assert voce and voce.IsOk()
        # E l'abbinatore svizzero non aggiunge un turno al calendario.
        messaggi = []
        monkeypatch.setattr(wx, "MessageBox", lambda testo, *a, **k: messaggi.append(testo))
        monkeypatch.setattr(tournament, "generate_pairings_for_round", lambda _t: pytest.fail("abbinatore chiamato"))
        principale.load_tournament(percorso)
        principale.current_tournament["total_rounds"] = 9
        principale.generate_next_round()
        assert messaggi == ["Il torneo ha già raggiunto il numero massimo di turni previsto."]

    def test_annullato_resta_in_preparazione(self, principale, suoni, sorteggio, monkeypatch):  # noqa: F811
        percorso = _apri(principale, _torneo(5))
        with open(percorso, "rb") as file:
            prima = file.read()
        monkeypatch.setattr(sorteggio, "risposta", None)
        principale.start_tournament_matchmaking()
        with open(percorso, "rb") as file:
            assert file.read() == prima
        assert principale.status_text.GetValue().startswith("Sorteggio annullato")

    def test_con_due_iscritti_non_parte(self, principale, suoni, finestre, sorteggio):  # noqa: F811
        _apri(principale, _torneo(2))
        suoni.clear()
        principale.start_tournament_matchmaking()
        assert [titolo for titolo, _testo_ in finestre] == ["Torneo non avviabile"]
        assert "almeno 3 giocatori" in finestre[0][1] and suoni == ["errore"]
        assert principale.current_tournament["rounds"] == []


class TestFinestraDelSorteggio:
    """La finestra vera, mai mostrata, con i cognomi in disordine."""

    @pytest.fixture
    def finestra(self, principale, suoni, monkeypatch):  # noqa: F811
        from gui.dialogs import sorteggio_dialog

        monkeypatch.setattr(sorteggio_dialog, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        torneo = _torneo(5)
        torneo["players"].reverse()
        dlg = sorteggio_dialog.SorteggioDialog(principale, torneo, principale.settings)
        dlg.messaggi = []
        dlg.chiusa = []
        monkeypatch.setattr(dlg, "_messaggio", lambda titolo, testo: dlg.messaggi.append((titolo, testo)))
        monkeypatch.setattr(dlg, "EndModal", dlg.chiusa.append)
        suoni.clear()
        yield dlg
        dlg.Destroy()

    @staticmethod
    def _scrivi(dlg, monkeypatch, riga, testo):
        import wx

        class CampoFinto:
            def __init__(self, *a, **k):
                pass

            def ShowModal(self):
                return wx.ID_OK

            def GetValue(self):
                return testo

            def Destroy(self):
                pass

        monkeypatch.setattr(wx, "TextEntryDialog", CampoFinto)
        dlg.lista.SetSelection(riga)
        dlg.on_numero(None)

    def test_si_apre_col_sorteggio_fatto(self, finestra):
        import wx

        assert numeri_completi(finestra.numeri)
        assert [voce.split(".")[0] for voce in finestra.lista.GetStrings()] == ["1", "2", "3", "4", "5"]
        assert finestra.situazione.GetValue().splitlines() == [
            "Tipologia: italiana di andata",
            "Giocatori: 5, turni: 5",
            "Numeri dati: 5 su 5",
            "A ogni turno un giocatore riposa.",
            "INVIO su un giocatore scrive il suo numero.",
        ]
        finestra.on_conferma(None)
        assert finestra.numeri_confermati == finestra.numeri and finestra.chiusa == [wx.ID_OK]

    def test_i_numeri_a_mano(self, finestra, suoni, monkeypatch):  # noqa: F811
        finestra.on_togli(None)
        assert finestra.lista.GetStrings()[0] == "senza numero, Alfieri Nome0"
        for riga, numero in enumerate((3, 1, 5, 2)):
            self._scrivi(finestra, monkeypatch, riga, f" {numero} ")
            assert finestra.lista.GetSelection() == riga + 1
        finestra.on_conferma(None)
        assert finestra.messaggi == [("Sorteggio incompleto", "Manca ancora il numero di questi giocatori:\nEsposito Nome4")]
        assert finestra.numeri_confermati is None and finestra.chiusa == []
        self._scrivi(finestra, monkeypatch, 4, "4")
        assert list(finestra.lista.GetStrings()) == ["3. Alfieri Nome0", "1. Bruni Nome1", "5. Caruso Nome2", "2. Donati Nome3", "4. Esposito Nome4"]
        finestra.on_conferma(None)
        assert finestra.numeri_confermati == {"G000": 3, "G001": 1, "G002": 5, "G003": 2, "G004": 4}
        assert suoni == ["numeri_tolti"] + ["numero_del_sorteggio"] * 5

    @pytest.mark.parametrize("scritto", ["0", "6", "-1", "due", "1,5"])
    def test_un_numero_sbagliato(self, finestra, monkeypatch, scritto):
        finestra.on_togli(None)
        self._scrivi(finestra, monkeypatch, 2, scritto)
        assert finestra.messaggi == [("Numero non valido", "Scrivi un numero intero da 1 a 5.")]
        assert set(finestra.numeri.values()) == {None} and finestra.lista.GetSelection() == 2

    def test_un_numero_gia_dato(self, finestra, monkeypatch):
        finestra.on_togli(None)
        self._scrivi(finestra, monkeypatch, 0, "2")
        self._scrivi(finestra, monkeypatch, 1, "2")
        assert [titolo for titolo, _testo_ in finestra.messaggi] == ["Numero già dato"]
        assert "Alfieri Nome0" in finestra.messaggi[0][1]
        # Il suo stesso numero invece va bene, e vuoto lo toglie.
        self._scrivi(finestra, monkeypatch, 0, "2")
        self._scrivi(finestra, monkeypatch, 0, "")
        assert finestra.numeri["G000"] is None and len(finestra.messaggi) == 1

    def test_un_sorteggio_nuovo(self, finestra, suoni):  # noqa: F811
        finestra.on_togli(None)
        finestra.on_sorteggia(None)
        assert numeri_completi(finestra.numeri) and finestra.lista.GetSelection() == 0
        assert suoni == ["numeri_tolti", "sorteggio"]

    @pytest.mark.parametrize("azione", ["on_sorteggia", "on_togli", "on_annulla"])
    def test_i_numeri_a_mano_non_si_perdono_senza_domanda(self, finestra, suoni, monkeypatch, azione):  # noqa: F811
        """Trovato dalla rilettura: un tasto rapido sbagliato cancellava i
        numeri del sorteggio fatto in sala."""
        import wx

        from gui.dialogs import sorteggio_dialog

        domande = []

        class DomandaFinta:
            risposta = wx.ID_NO

            def __init__(self, _parent, titolo, testo, style=wx.OK, settings=None, no_predefinito=False):
                domande.append((titolo, testo, bool(style & wx.YES_NO), no_predefinito))

            def ShowModal(self):
                return self.risposta

            def Destroy(self):
                pass

        monkeypatch.setattr(sorteggio_dialog, "AccessibleMsgDialog", DomandaFinta)
        finestra.on_togli(None)
        self._scrivi(finestra, monkeypatch, 0, "3")
        self._scrivi(finestra, monkeypatch, 1, "4")
        self._scrivi(finestra, monkeypatch, 1, "")
        self._scrivi(finestra, monkeypatch, 2, "1")
        prima = dict(finestra.numeri)
        suoni.clear()
        getattr(finestra, azione)(None)
        assert domande == [
            ("Numeri scritti a mano", "Numeri scritti a mano che si perdono: 2. Vuoi continuare?\n\nIl pulsante predefinito è No.", True, True)
        ]
        assert (finestra.numeri, finestra.chiusa, suoni) == (prima, [], [])
        monkeypatch.setattr(DomandaFinta, "risposta", wx.ID_YES)
        getattr(finestra, azione)(None)
        assert finestra.numeri != prima or finestra.chiusa == [wx.ID_CANCEL]
        # Persi quelli, non c'e' piu' niente da chiedere.
        if azione != "on_annulla":
            finestra.on_sorteggia(None)
        assert len(domande) == 2

    def test_un_numero_confermato_non_e_scritto_a_mano(self, finestra, monkeypatch):
        """Trovato dal controllo della 10.29.1: INVIO per leggere il numero,
        e INVIO per chiudere, e la domanda diceva di un numero scritto."""
        self._scrivi(finestra, monkeypatch, 0, "1")
        assert finestra.a_mano == set()
        finestra.on_togli(None)
        self._scrivi(finestra, monkeypatch, 0, "4")
        self._scrivi(finestra, monkeypatch, 0, "4")
        assert finestra.a_mano == {"G000"}

    def test_due_giocatori_con_lo_stesso_nome(self, principale):  # noqa: F811
        """E un ritirato, che resta fuori, detto nella situazione."""
        from gui.dialogs.sorteggio_dialog import SorteggioDialog

        torneo = _torneo(5)
        for chi in (1, 3):
            torneo["players"][chi].update(last_name="Rossi", first_name="Mario")
        torneo["players"][4]["withdrawn"] = True
        dlg = SorteggioDialog(principale, torneo, principale.settings)
        try:
            dlg.on_togli(None)
            assert list(dlg.lista.GetStrings()) == [
                "senza numero, Alfieri Nome0",
                "senza numero, Caruso Nome2",
                "senza numero, Rossi Mario (ID: G001)",
                "senza numero, Rossi Mario (ID: G003)",
            ]
            assert "Ritirati, fuori dal girone: Esposito Nome4" in dlg.situazione.GetValue().splitlines()
        finally:
            dlg.Destroy()

    def test_annulla(self, finestra, suoni):  # noqa: F811
        import wx

        finestra.on_annulla(None)
        assert finestra.numeri_confermati is None
        assert (finestra.chiusa, suoni) == ([wx.ID_CANCEL], ["cancellato"])
