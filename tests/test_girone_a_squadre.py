# Prove di un girone a squadre giocato nella finestra, tappa 11 della issue 92:
# calendario, incontri, formazioni, tavolino, penalita', ritiri e report.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Un girone a squadre nasce col sorteggio, tutto insieme, e si gioca una
scacchiera alla volta, in qualunque ordine. I punti delle squadre si
confrontano con quelli di un conto scritto qui, dalle partite, senza passare
da squadre.conti. Le prove usano la finestra principale vera, mai mostrata."""

import copy
import glob
import json
import os
import random
from collections import defaultdict
from types import SimpleNamespace

import pytest
from test_avvio_del_girone import _apri, _figlie, _nel_file
from test_numeri_delle_scacchiere import _finestra_del_risultato
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_squadre import torneo_a_squadre
from test_squadre_nella_finestra import (  # noqa: F401 - fixture
    _canc,
    _cerca,
    _invio,
    _scelta,
    _testi,
    scritto,
)

import squadre as modulo
from gironi import ANDATA, ANDATA_E_RITORNO, calendario

ESITI = ("1-0", "0-1", "1/2-1/2")
PUNTI = {"1-0": (1, 0), "0-1": (0, 1), "1/2-1/2": (0.5, 0.5), "1-F": (1, 0), "F-1": (0, 1), "0-0F": (0, 0)}


def avviato(quante=4, tavoli=2, in_lista=None, tipo=ANDATA, **altro):
    """Un girone a squadre col calendario gia' creato, i numeri nell'ordine
    delle squadre, come si legge dal file."""
    from tournament import registra_il_girone

    torneo = torneo_a_squadre(quante, tavoli, in_lista, tipo, **altro)
    registra_il_girone(torneo, {s["id"]: n for n, s in enumerate(torneo["teams"], 1)})
    # Come nel file: l'indice dei giocatori non si scrive.
    torneo.pop("players_dict", None)
    return json.loads(json.dumps(torneo, default=list))


def l_incontro(torneo, uno, altro, volta=0):
    """Il turno e l'incontro fra due squadre; volta 1 e' il ritorno."""
    trovati = [(t, i) for t in torneo["rounds"] for i in t["team_matches"] if {uno, altro} == {i["white_team_id"], i["black_team_id"]}]
    return trovati[volta]


def le_partite(turno, incontro):
    return sorted((p for p in turno["matches"] if p["team_match_id"] == incontro["id"]), key=lambda p: p["board"])


def esito(partita):
    """Un risultato che dipende soltanto dalla partita."""
    return ESITI[partita["id"] * 7 % 3]


def punti_attesi(torneo, vittoria=2, fuori=()):
    """I punti squadra e partita di ogni squadra, rifatti dalle partite: un
    conto scritto a parte, che non conosce squadre.conti."""
    tavoli = torneo["team_settings"]["boards"]
    attesi = defaultdict(lambda: [0, 0.0])
    for turno in torneo["rounds"]:
        completo = all(p["result"] for p in turno["matches"])
        for incontro in turno["team_matches"]:
            uno, altro = incontro["white_team_id"], incontro["black_team_id"]
            if {uno, altro} & set(fuori):
                continue
            if altro is None:
                if completo:
                    bye = torneo["bye_value"]
                    attesi[uno][0] += {0.0: 0, 0.5: 1, 1.0: vittoria}[bye]
                    attesi[uno][1] += bye * tavoli
                continue
            sue = le_partite(turno, incontro)
            if not all(p["result"] for p in sue):
                continue
            conto = {uno: 0.0, altro: 0.0}
            for p in sue:
                bianco, nero = PUNTI[p["result"]]
                # Il Bianco e' della prima squadra sulle scacchiere dispari.
                conto[uno] += bianco if p["board"] in (1, 3, 5, 7, 9) else nero
                conto[altro] += nero if p["board"] in (1, 3, 5, 7, 9) else bianco
            if incontro.get("awarded"):
                conto = {"1-F": {uno: tavoli, altro: 0}, "F-1": {uno: 0, altro: tavoli}, "0-0F": {uno: 0, altro: 0}}[incontro["awarded"]]
            for chi, contro in ((uno, altro), (altro, uno)):
                attesi[chi][1] += conto[chi]
                if conto[chi] > conto[contro]:
                    attesi[chi][0] += vittoria
                elif conto[chi] == conto[contro] > 0:
                    attesi[chi][0] += 1
    return {s["id"]: tuple(attesi[s["id"]]) for s in torneo["teams"]}


def punti_di_tornello(torneo):
    return {chi: (c.punti_squadra, c.punti_partita) for chi, c in modulo.conti(torneo).items()}


def lo_stato(torneo):
    """Il torneo senza i numeri che ogni salvataggio ricalcola."""
    return copy.deepcopy([torneo["rounds"], torneo["current_round"], torneo["teams"], {p["id"]: (p["points"], p["results_history"]) for p in torneo["players"]}])


def dettagli(cartella):
    trovati = {}
    for percorso in glob.glob(os.path.join(cartella, "**", "*Dettagli.txt"), recursive=True):
        with open(percorso, encoding="utf-8-sig") as file:
            trovati[int(percorso.split("Turno ")[1].split()[0])] = file.read()
    return trovati


@pytest.fixture
def sceglie(monkeypatch):
    """Gli elenchi da cui si sceglie una voce, con le risposte gia' pronte:
    il testo di una voce, o None per Annulla. Annota le voci offerte."""
    import wx

    risposte = []
    offerte = []

    class Finta:
        def __init__(self, genitore, messaggio, titolo, voci, *a, **k):
            self.voci, self.risposta = list(voci), risposte.pop(0)
            offerte.append((titolo, messaggio, self.voci))

        def ShowModal(self):
            return wx.ID_CANCEL if self.risposta is None else wx.ID_OK

        def GetSelection(self):
            return self.voci.index(self.risposta) if self.risposta else wx.NOT_FOUND

        def Destroy(self):
            pass

    monkeypatch.setattr(wx, "SingleChoiceDialog", Finta)
    return SimpleNamespace(risposte=risposte, offerte=offerte)


@pytest.fixture
def forma(monkeypatch):
    """La finestra della formazione, con quella confermata gia' pronta."""
    import wx

    from gui.dialogs import formazione_dialog

    pronte = []

    class Finta:
        def __init__(self, parent, torneo, turno, incontro, team_id, settings):
            self.di_partenza = modulo.formazione(turno, incontro, team_id)
            self.formazione_confermata = pronte.pop(0)

        def ShowModal(self):
            return wx.ID_OK if self.formazione_confermata else wx.ID_CANCEL

        def Destroy(self):
            pass

    monkeypatch.setattr(formazione_dialog, "FormazioneDialog", Finta)
    return pronte


def voce_dell_incontro(principale, turno, incontro):  # noqa: F811
    return _cerca(principale, action="show_team_match", round=turno["round"], team_match=incontro["id"])


class TestCalendario:
    @pytest.mark.parametrize("tipo", [ANDATA, ANDATA_E_RITORNO])
    @pytest.mark.parametrize("quante", range(3, 9))
    def test_gli_incontri_sono_quelli_della_tabella(self, quante, tipo):
        torneo = avviato(quante, 3, 4, tipo)
        coppie = calendario(quante, tipo)
        assert [[(i["white_team_id"], i["black_team_id"]) for i in t["team_matches"]] for t in torneo["rounds"]] == [
            [(f"S{uno}", altro and f"S{altro}") for uno, altro in turno] for turno in coppie
        ]
        partite = [p for t in torneo["rounds"] for p in t["matches"]]
        assert [p["id"] for p in partite] == list(range(1, len(partite) + 1)) and torneo["next_match_id"] == len(partite) + 1
        assert len(partite) == 3 * quante * (quante - 1) // 2 * (2 if tipo == ANDATA_E_RITORNO else 1)
        assert torneo["total_rounds"] == len(torneo["round_dates"]) == len(coppie) and torneo["current_round"] == 1
        assert [s["draw_number"] for s in torneo["teams"]] == list(range(1, quante + 1))
        assert len(torneo["players"]) == 4 * quante and all(p["points"] == 0 for p in torneo["players"])

    def test_i_numeri_che_non_tornano(self):
        from tournament import registra_il_girone

        torneo = torneo_a_squadre(4, 2)
        prima = copy.deepcopy(torneo)
        for numeri in ({"S1": 1, "S2": 2, "S3": 3}, {"S1": 1, "S2": 1, "S3": 3, "S4": 4}, {p["id"]: n for n, p in enumerate(torneo["players"], 1)}):
            with pytest.raises(ValueError, match="sorteggio"):
                registra_il_girone(torneo, numeri)
        assert torneo == prima

    def test_una_ritirata_di_prima_esce_coi_suoi_giocatori(self):
        """Capita con uno svizzero riportato alla preparazione."""
        from gironi import andata_o_ritorno
        from tournament import registra_il_girone

        torneo = torneo_a_squadre(5, 2, tipo=ANDATA_E_RITORNO)
        torneo["teams"][0]["withdrawn"] = True
        registra_il_girone(torneo, {f"S{n}": n - 1 for n in range(2, 6)})
        assert len(torneo["teams"]) == 4 and len(torneo["players"]) == 8 and torneo["total_rounds"] == 6
        nomi = [andata_o_ritorno(torneo, n) for n in range(1, 7)]
        assert nomi == ["andata"] * 3 + ["ritorno"] * 3


class TestGironeIntero:
    @pytest.mark.parametrize(("quante", "tavoli", "tipo", "vittoria", "bye"), [(3, 2, ANDATA_E_RITORNO, 2, 1.0), (4, 4, ANDATA, 3, 0.0), (5, 3, ANDATA, 2, 0.5)])
    def test_gli_stessi_dati_in_qualunque_ordine(self, principale, suoni, tmp_path, quante, tavoli, tipo, vittoria, bye):  # noqa: F811
        """Lo stesso girone giocato in ordine, al contrario e a caso, una
        scacchiera alla volta: file del torneo, classifica e dettagli sono
        uguali, e i punti sono quelli del conto a parte."""
        from reports import get_standings_text

        esiti = []
        for modo in ("in ordine", "al contrario", "a caso"):
            cartella = tmp_path / modo
            cartella.mkdir()
            percorso = _apri(principale, avviato(quante, tavoli, tavoli + 1, tipo, impostate={"win_points": vittoria}, bye_value=bye, custom_save_path=str(cartella)))
            torneo = principale.current_tournament
            partite = [p for t in torneo["rounds"] for p in t["matches"]]
            if modo == "al contrario":
                partite.reverse()
            elif modo == "a caso":
                random.Random(92).shuffle(partite)
            for partita in partite:
                principale.apply_match_result(partita, esito(partita))
                assert punti_di_tornello(torneo) == punti_attesi(torneo, vittoria)
            nel_file = _nel_file(percorso)
            nel_file.pop("custom_save_path")
            assert nel_file["current_round"] == len(nel_file["rounds"])
            classifica = [r for r in get_standings_text(torneo, con_tabellone=True).splitlines() if not r.startswith("Data Report")]
            esiti.append((nel_file, classifica, dettagli(cartella)))
        assert esiti[1] == esiti[0] == esiti[2]
        assert sorted(esiti[0][2]) == list(range(1, len(esiti[0][0]["rounds"]) + 1))

    def test_il_riposo_vale_a_turno_completo(self, principale):  # noqa: F811
        _apri(principale, avviato(3, 2, bye_value=0.5))
        torneo = principale.current_tournament
        primo = torneo["rounds"][0]
        riposa = next(i["white_team_id"] for i in primo["team_matches"] if i["black_team_id"] is None)
        principale.apply_match_result(primo["matches"][0], "1-0")
        assert punti_di_tornello(torneo)[riposa] == (0, 0.0)
        principale.apply_match_result(primo["matches"][1], "1-0")
        assert punti_di_tornello(torneo)[riposa] == (1, 1.0) and torneo["current_round"] == 2


class TestAlbero:
    def test_turni_incontri_e_scacchiere(self, principale):  # noqa: F811
        _apri(principale, avviato(3, 2, 3))
        principale.apply_match_result(principale.current_tournament["rounds"][0]["matches"][0], "1-0")
        principale.populate_tree()
        turno = _cerca(principale, action="show_round_report", round=1)
        assert principale.tree_ctrl.GetItemText(turno) == "Turno corrente (1/3)"
        assert _testi(principale, turno) == ["Incontro 1: Beta - Gamma, 1 a 0, scacchiere 1 di 2", "Riposa Alfa"]
        assert _testi(principale, _figlie(principale, turno)[0]) == ["Scacchiera 1: Beta1 Nome1 vs Gamma1 Nome1 [1-0]", "Scacchiera 2: Gamma2 Nome2 vs Beta2 Nome2"]
        torneo = principale.tree_ctrl.GetItemParent(_cerca(principale, action="show_standings"))
        assert [t.split(" (")[0] for t in _testi(principale, torneo)] == ["Dati", "squadre", "turni", "Classifica", "Classifica per scacchiera", "Tabellone", "regole di spareggio", "Partite PGN"]

    def test_le_schede(self, principale):  # noqa: F811
        _apri(principale, avviato(3, 2, 3))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S2", "S3")
        principale.show_team_match_verbose({"filepath": principale.active_filename, "round": turno["round"], "team_match": incontro["id"]})
        testo = principale.main_text.GetValue()
        assert "INCONTRO 1 - TURNO 1\nIncontro 1: Beta - Gamma, da giocare" in testo and "INVIO apre formazioni" in testo
        principale.show_match_detail_verbose(turno["matches"][1], 1)
        assert principale.main_text.GetValue().strip().splitlines() == [
            "DETTAGLIO PARTITA - TURNO 1",
            "Incontro 1: Beta - Gamma, da giocare",
            "Scacchiera Numero: 2",
            "Bianco: Gamma2 Nome2 (Elo: 1900, Naz: ITA), Gamma",
            "Nero: Beta2 Nome2 (Elo: 1940, Naz: ITA), Beta",
            "Risultato Registrato: Non ancora disputata",
        ]
        principale.show_rounds_report_verbose()
        assert "Turno 1: incontri conclusi 0 di 1, scacchiere 0 di 2" in principale.main_text.GetValue()
        principale.show_current_round_report()
        assert "Incontri del turno 1:\n  Incontro 1: Beta - Gamma, da giocare\n  Riposa Alfa" in principale.main_text.GetValue()
        principale.show_team_detail_verbose("S2")
        assert "Turno 1, Incontro 1: Beta - Gamma, da giocare" in principale.main_text.GetValue()


class TestFormazioni:
    def test_una_riserva_in_campo(self, principale, sceglie, forma, suoni):  # noqa: F811
        percorso = _apri(principale, avviato(4, 4, 6))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        suoni.clear()
        sceglie.risposte.append("Formazione di Alfa")
        forma.append(["ALF01", "ALF03", "ALF04", "ALF06"])
        _invio(principale, voce_dell_incontro(principale, turno, incontro))
        assert sceglie.offerte[-1][2] == ["Formazione di Alfa", "Formazione di Delta", "Incontro a tavolino", "Penalità di Alfa", "Penalità di Delta"]
        turno, incontro = l_incontro(_nel_file(percorso), "S1", "S4")
        assert modulo.formazione(turno, incontro, "S1") == ["ALF01", "ALF03", "ALF04", "ALF06"]
        assert modulo.formazione(turno, incontro, "S4") == ["DEL01", "DEL02", "DEL03", "DEL04"]
        assert suoni == ["apertura", "conferma"] and _scelta(principale).startswith("Incontro 1: Alfa - Delta")

    @pytest.mark.parametrize(("presenti", "chiede"), [(3, False), (2, True), (1, True), (0, True)])
    @pytest.mark.parametrize("risposta", [True, False])
    def test_pochi_giocatori(self, principale, sceglie, forma, monkeypatch, presenti, chiede, risposta):  # noqa: F811
        """Con la meta' o meno Tornello propone il tavolino, e con No si gioca
        lo stesso."""
        percorso = _apri(principale, avviato(4, 4))
        chiesto = []
        monkeypatch.setattr(principale, "_si_o_no", lambda titolo, testo: chiesto.append((titolo, testo)) or risposta)
        turno, incontro = l_incontro(principale.current_tournament, "S1", "S4")
        lista = ["DEL01", "DEL02", "DEL03", "DEL04"]
        sceglie.risposte.append("Formazione di Delta")
        forma.append(lista[:presenti] + [None] * (4 - presenti))
        _invio(principale, voce_dell_incontro(principale, turno, incontro))
        assert [titolo for titolo, _testo in chiesto] == ["Incontro non valido"] * chiede
        turno, incontro = l_incontro(_nel_file(percorso), "S1", "S4")
        assert incontro.get("awarded") == ("1-F" if chiede and risposta else None)
        chiuse = sum(p["result"] is not None for p in le_partite(turno, incontro))
        assert chiuse == (4 if chiede and risposta else 4 - presenti)
        if chiede and risposta:
            assert "Delta" in chiesto[0][1] and "4 a 0" in chiesto[0][1]
            assert punti_di_tornello(principale.current_tournament)["S1"] == (2, 4.0)

    def test_un_giocatore_che_ha_gia_giocato_resta(self, principale):  # noqa: F811
        """Le partite di un incontro si giocano anche in giorni diversi: le
        altre scacchiere si cambiano lo stesso."""
        _apri(principale, avviato(4, 3, 5))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        principale.apply_match_result(le_partite(turno, incontro)[0], "1-0")
        assert modulo.scacchiere_gia_giocate(turno, incontro, "S1", ["ALF02", "ALF03", "ALF04"]) == [1]
        nuova = ["ALF01", "ALF04", "ALF05"]
        assert modulo.scacchiere_gia_giocate(turno, incontro, "S1", nuova) == []
        modulo.schiera(torneo, turno, incontro, "S1", nuova)
        assert modulo.formazione(turno, incontro, "S1") == nuova and [p["result"] for p in le_partite(turno, incontro)] == ["1-0", None, None]
        with pytest.raises(ValueError, match="risultato"):
            modulo.schiera(torneo, turno, incontro, "S1", ["ALF02", "ALF04", "ALF05"])

    def test_invio_su_un_posto_vuoto(self, principale, finestre):  # noqa: F811
        """Bianco o Nero che sia, il forfait c'e' gia', e un messaggio dice
        come si cambia. Trovato dalla rilettura: col Bianco vuoto si apriva la
        finestra del risultato, e il Nero perdeva il suo punto."""
        _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        modulo.schiera(torneo, turno, incontro, "S4", ["DEL01", "DEL02", None, None])
        principale._save_state()
        prima = lo_stato(torneo)
        for tavolo in (2, 3):
            finestre.clear()
            principale.on_activate_match(le_partite(turno, incontro)[tavolo])
            assert finestre[0][0] == "Posto vuoto" and "Delta" in finestre[0][1]
            finestre.clear()
            principale.populate_tree()
            _canc(principale, _figlie(principale, voce_dell_incontro(principale, turno, incontro))[tavolo])
            assert finestre[0][0] == "Posto vuoto"
        assert lo_stato(torneo) == prima


class TestRisultati:
    def test_la_finestra_del_risultato(self, principale, monkeypatch, finestre):  # noqa: F811
        import wx

        _apri(principale, avviato(4, 2))
        turno, incontro = l_incontro(principale.current_tournament, "S1", "S4")
        aperte = _finestra_del_risultato(monkeypatch, wx.ID_OK, "1-0")
        principale.on_activate_match(le_partite(turno, incontro)[0])
        aperta = aperte[-1]
        assert aperta["contesto"] == "Incontro 1, Bianco Alfa, Nero Delta" and aperta["con_ritiro"] is False and aperta["board_num"] == "1.1"
        assert "Risultato registrato: 1-0. Incontro 1: Alfa - Delta, 1 a 0, scacchiere 1 di 2" in principale.status_text.GetValue()
        assert _scelta(principale) == "Scacchiera 2: Delta2 Nome2 vs Alfa2 Nome2"
        assert finestre == []

    def test_il_pulsante_del_ritiro_non_c_e(self, principale):  # noqa: F811
        from gui.dialogs.result_dialog import ResultDialog

        for con_ritiro in (True, False):
            dlg = ResultDialog(principale, "A", "B", "1", "2", "1.1", None, None, principale.settings, contesto="Incontro 1, Bianco Alfa, Nero Beta", con_ritiro=con_ritiro)
            assert dlg.btn_withdraw.IsShown() is con_ritiro
            assert dlg.lbl_info.GetLabel().startswith("Incontro 1, Bianco Alfa, Nero Beta\nScacchiera 1.1:")
            dlg.DestroyChildren()
            dlg.Destroy()

    def test_un_forfait_non_chiede_il_ritiro_del_giocatore(self, principale, monkeypatch):  # noqa: F811
        """Il giocatore che non arriva lascia il forfait sulla sua scacchiera;
        quando la squadra non ha piu' della meta' dei giocatori, una domanda
        sola propone il tavolino."""
        _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        chiesto = []
        monkeypatch.setattr(principale, "_si_o_no", lambda titolo, testo: chiesto.append(titolo))
        turno, incontro = l_incontro(torneo, "S1", "S4")
        for partita, attese in zip(le_partite(turno, incontro), (0, 1, 1, 1), strict=True):
            # Manca sempre Delta: ha il Nero sulle dispari.
            principale.apply_match_result(partita, "1-F" if partita["board"] % 2 else "F-1")
            assert chiesto == ["Incontro non valido"] * attese
        assert not any(p.get("withdrawn") for p in torneo["players"])
        assert punti_di_tornello(torneo)["S1"] == (2, 4.0)

    def test_canc_su_una_scacchiera_e_su_un_incontro(self, principale, suoni):  # noqa: F811
        percorso = _apri(principale, avviato(4, 2))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        prima = lo_stato(torneo)
        for partita in le_partite(turno, incontro):
            principale.apply_match_result(partita, "1-0")
        principale.populate_tree()
        _canc(principale, _figlie(principale, voce_dell_incontro(principale, turno, incontro))[1])
        assert [p["result"] for p in le_partite(turno, incontro)] == ["1-0", None]
        _canc(principale, voce_dell_incontro(principale, turno, incontro))
        assert lo_stato(torneo) == prima and _nel_file(percorso)["rounds"] == torneo["rounds"]
        assert _scelta(principale) == "Incontro 1: Alfa - Delta, da giocare"

    def test_canc_su_un_turno(self, principale, tmp_path, cestino_finto):  # noqa: F811
        """Toglie risultati e tavolini, tiene formazioni e posti vuoti, e il
        file dei dettagli va nel cestino."""
        _apri(principale, avviato(4, 4, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        uno, altro = l_incontro(torneo, "S1", "S4"), l_incontro(torneo, "S2", "S3")
        modulo.schiera(torneo, *uno, "S1", ["ALF01", "ALF02", "ALF03", None])
        principale._save_state()
        prima = lo_stato(torneo)
        for partita in le_partite(*uno)[:3]:
            principale.apply_match_result(partita, "1/2-1/2")
        principale._assegna_a_tavolino(*altro, "1-F")
        assert sorted(dettagli(tmp_path)) == [1]
        _canc(principale, _cerca(principale, action="show_round_report", round=1))
        assert lo_stato(torneo) == prima and torneo["current_round"] == 1
        assert [p["result"] for p in le_partite(*uno)] == [None, None, None, "1-F" if le_partite(*uno)[3]["black_player_id"] is None else "F-1"]
        assert cestino_finto.ricevuti

    def test_un_turno_senza_risultati(self, principale, finestre):  # noqa: F811
        _apri(principale, avviato(4, 2))
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_round_report", round=1))
        assert "non ha risultati da togliere" in finestre[0][1]


class TestTavolino:
    @pytest.mark.parametrize(("voce", "atteso", "punti"), [("Vince Alfa", "1-F", ((2, 4.0), (0, 0.0))), ("Vince Delta", "F-1", ((0, 0.0), (2, 4.0))), ("Perdono tutte e due", "0-0F", ((0, 0.0), (0, 0.0)))])
    def test_si_da_e_si_toglie(self, principale, sceglie, suoni, voce, atteso, punti):  # noqa: F811
        percorso = _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        principale.apply_match_result(le_partite(turno, incontro)[0], "0-1")
        prima = lo_stato(torneo)
        suoni.clear()
        sceglie.risposte += ["Incontro a tavolino", voce]
        principale.populate_tree()
        _invio(principale, voce_dell_incontro(principale, turno, incontro))
        assert l_incontro(_nel_file(percorso), "S1", "S4")[1]["awarded"] == atteso
        conto = punti_di_tornello(torneo)
        assert (conto["S1"], conto["S4"]) == punti and conto == punti_attesi(torneo)
        assert suoni == ["apertura", "apertura", f"risultato_{atteso}"] and "a tavolino" in _scelta(principale)
        # La partita giocata resta, per l'Elo.
        assert le_partite(turno, incontro)[0]["result"] == "0-1"
        _canc(principale, voce_dell_incontro(principale, turno, incontro))
        assert lo_stato(torneo) == prima

    def test_una_scacchiera_non_si_cambia(self, principale, monkeypatch, finestre):  # noqa: F811
        import wx

        _apri(principale, avviato(4, 2))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        principale._assegna_a_tavolino(turno, incontro, "1-F")
        aperte = _finestra_del_risultato(monkeypatch, wx.ID_CANCEL, None)
        principale.on_activate_match(le_partite(turno, incontro)[0])
        assert aperte[-1]["disable_result_change"] is True
        finestre.clear()
        _canc(principale, _figlie(principale, voce_dell_incontro(principale, turno, incontro))[0])
        assert finestre[0][0] == "Incontro a tavolino" and incontro["awarded"] == "1-F"


class TestPenalita:
    def test_nella_classifica_e_nel_file(self, principale, sceglie, monkeypatch, tmp_path):  # noqa: F811
        import wx

        from gui.dialogs import penalita_dialog

        percorso = _apri(principale, avviato(4, 2, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        for partita in torneo["rounds"][0]["matches"]:
            principale.apply_match_result(partita, "1-0" if partita["board"] == 1 else "0-1")
        pronte = [[{"points": 1, "score": "match", "reason": "ritardo", "round": 1}], []]

        class Finta:
            def __init__(self, parent, torneo, la_squadra, settings, turno=None):
                self.penalita_confermate = pronte.pop(0)

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        monkeypatch.setattr(penalita_dialog, "PenalitaDialog", Finta)
        turno, incontro = l_incontro(torneo, "S1", "S4")
        sceglie.risposte += ["Penalità di Alfa", "Penalità"]
        principale.populate_tree()
        _invio(principale, voce_dell_incontro(principale, turno, incontro))
        assert _nel_file(percorso)["teams"][0]["penalties"][0]["reason"] == "ritardo"
        assert punti_di_tornello(torneo)["S1"] == (1, 2.0)
        testo = (tmp_path / "Tornello - Squadre - Classifica.txt").read_text(encoding="utf-8-sig")
        assert "Alfa: -1 in punti squadra, turno 1: ritardo" in testo
        assert "Alfa                        1     2" in dettagli(tmp_path)[1]
        _invio(principale, _cerca(principale, action="show_team_detail", team_id="S1"))
        assert "penalties" not in _nel_file(percorso)["teams"][0] and "Alfa                        2     2" in dettagli(tmp_path)[1]


class TestRitiro:
    @pytest.mark.parametrize("giocati", [1, 2])
    def test_sotto_e_sopra_la_meta(self, principale, finestre, suoni, giocati):  # noqa: F811
        percorso = _apri(principale, avviato(5, 2))
        torneo = principale.current_tournament
        for altra in ("S2", "S3")[:giocati]:
            for partita in le_partite(*l_incontro(torneo, "S1", altra)):
                principale.apply_match_result(partita, "1/2-1/2")
        prima = lo_stato(torneo)
        principale.populate_tree()
        finestre.clear()
        suoni.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S1"))
        testo = finestre[0][1]
        assert f"Incontri giocati: {giocati} su 4." in testo and ("È almeno la metà" in testo) is (giocati == 2)
        assert f"vincono a tavolino: {4 - giocati}." in testo and suoni == ["ritiro_giocatore"]
        fuori = () if giocati == 2 else ("S1",)
        assert modulo.squadre_fuori_classifica(torneo) == set(fuori)
        assert punti_di_tornello(torneo) == punti_attesi(torneo, fuori=fuori)
        assert _nel_file(percorso)["teams"][0]["withdrawn"] is True and "ritirata" in _scelta(principale)
        # Un secondo CANC annulla, e torna tutto com'era.
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S1"))
        assert lo_stato(torneo) == prima

    def test_un_incontro_cominciato(self, principale, finestre):  # noqa: F811
        """Diventano forfait le sole scacchiere che mancano."""
        _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        principale.apply_match_result(le_partite(turno, incontro)[0], "1-0")
        finestre.clear()
        principale._ritiro_della_squadra("S1")
        assert "Incontri già cominciati, dove diventano forfait soltanto le scacchiere che mancano: 1." in finestre[0][1]
        assert [p["result"] for p in le_partite(turno, incontro)] == ["1-0", "1-F", "F-1", "1-F"] and "awarded" not in incontro
        finestre.clear()
        principale.populate_tree()
        _canc(principale, _figlie(principale, voce_dell_incontro(principale, turno, incontro))[0])
        assert finestre[0][0] == "Squadra ritirata" and "Annulla prima il ritiro" in finestre[0][1]

    def test_due_ritirate_e_i_turni_che_si_completano(self, principale, tmp_path):  # noqa: F811
        _apri(principale, avviato(4, 2, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        for chi in ("S1", "S2"):
            principale._ritira_a_squadre(chi)
        assert l_incontro(torneo, "S1", "S2")[1]["awarded"] == "0-0F"
        for partita in le_partite(*l_incontro(torneo, "S3", "S4")):
            principale.apply_match_result(partita, "1-0")
        assert sorted(dettagli(tmp_path)) == [1, 2, 3]
        assert modulo.squadre_fuori_classifica(torneo) == {"S1", "S2"} and not principale._mancano_partite_del_girone()


class TestCtrlZEFinalizza:
    def test_torna_alla_preparazione(self, principale, finestre, cestino_finto):  # noqa: F811
        percorso = _apri(principale, avviato(4, 2, 3))
        torneo = principale.current_tournament
        principale.apply_match_result(torneo["rounds"][0]["matches"][0], "1-0")
        principale._assegna_a_tavolino(*l_incontro(torneo, "S2", "S4"), "1-F")
        modulo.aggiungi_la_penalita(torneo, "S1", 1, "match", "x")
        principale._ritira_a_squadre("S3")
        finestre.clear()
        principale.on_rollback_round(None)
        assert "Scacchiere con un risultato: 1. Incontri a tavolino: 1. Penalità: 1. Partite con il PGN: 0." in finestre[0][1]
        dati = _nel_file(percorso)
        assert dati["rounds"] == [] and len(dati["teams"]) == 4 and len(dati["players"]) == 12
        assert all(set(s) == {"id", "name", "captain", "players", "withdrawn"} and not s["withdrawn"] for s in dati["teams"])

    def test_gli_incontri_che_mancano(self, principale, finestre):  # noqa: F811
        """Un incontro per riga, non una scacchiera per riga."""
        _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        for partita in torneo["rounds"][0]["matches"]:
            principale.apply_match_result(partita, "1-0")
        finestre.clear()
        assert principale._mancano_partite_del_girone()
        righe = finestre[0][1].splitlines()
        assert righe[0].endswith("Incontri da finire: 4.") and len(righe) == 6 and righe[2].startswith("Turno 2, Incontro 1: ")


class TestSorteggio:
    def test_la_finestra_dice_le_squadre(self, principale, monkeypatch, suoni):  # noqa: F811
        from gui.dialogs import sorteggio_dialog

        monkeypatch.setattr(sorteggio_dialog, "play_sound", lambda *a, **k: None)
        torneo = torneo_a_squadre(5, 2)
        torneo["teams"][4]["withdrawn"] = True
        dlg = sorteggio_dialog.SorteggioDialog(principale, torneo, principale.settings)
        try:
            assert sorted(r.split(". ")[1] for r in dlg.lista.GetStrings()) == ["Alfa", "Beta", "Delta", "Gamma"]
            testo = dlg.situazione.GetValue().splitlines()
            assert testo[1:3] == ["Squadre: 4, turni: 3", "Numeri dati: 4 su 4"] and testo[3:] == ["Ritirate, fuori dal girone: Epsilon", "INVIO su una squadra scrive il suo numero."]
            assert dlg.btn_numero.GetLabel() == "&Numero della squadra" and dlg.lbl_lista.GetLabel() == "S&quadre e numeri:"
        finally:
            dlg.Destroy()

    def test_l_avvio_dalla_finestra(self, principale, monkeypatch):  # noqa: F811
        import wx

        from gui.dialogs import sorteggio_dialog

        class Finto:
            def __init__(self, parent, torneo, settings):
                self.numeri_confermati = {"S1": 3, "S2": 1, "S3": 4, "S4": 2}

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        monkeypatch.setattr(sorteggio_dialog, "SorteggioDialog", Finto)
        percorso = _apri(principale, json.loads(json.dumps(torneo_a_squadre(4, 2, 3), default=list)))
        _invio(principale, _cerca(principale, action="start_tournament_matchmaking_action"))
        dati = _nel_file(percorso)
        assert [s["draw_number"] for s in dati["teams"]] == [3, 1, 4, 2] and len(dati["players"]) == 12
        primo = dati["rounds"][0]["team_matches"]
        assert [(i["white_team_id"], i["black_team_id"]) for i in primo] == [("S2", "S4" if calendario(4)[0][0] == (1, 2) else "S3"), tuple({1: "S2", 2: "S4", 3: "S1", 4: "S3"}[n] for n in calendario(4)[0][1])]


class TestFinestraDellaFormazione:
    @pytest.fixture
    def apri(self, principale, suoni, monkeypatch):  # noqa: F811
        from gui.dialogs import formazione_dialog

        monkeypatch.setattr(formazione_dialog, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        aperte = []

        def _apri_la_formazione(torneo, turno, incontro, chi="S1"):
            dlg = formazione_dialog.FormazioneDialog(principale, torneo, turno, incontro, chi, principale.settings)
            dlg.messaggi, dlg.domande, dlg.chiusa, dlg.risposta = [], [], [], True
            dlg._messaggio = lambda titolo, testo: dlg.messaggi.append((titolo, testo))
            dlg._domanda = lambda titolo, testo: dlg.domande.append(testo) or dlg.risposta
            dlg.EndModal = dlg.chiusa.append
            aperte.append(dlg)
            suoni.clear()
            return dlg

        yield _apri_la_formazione
        for dlg in aperte:
            dlg.Destroy()

    @staticmethod
    def _righe(dlg):
        return list(dlg.lista.GetStrings())

    def test_ordine_fisso(self, apri, suoni):  # noqa: F811
        torneo = avviato(4, 3, 5)
        dlg = apri(torneo, *l_incontro(torneo, "S1", "S4"))
        assert self._righe(dlg) == ["1, Bianco: Alfa1 Nome1", "2, Nero: Alfa2 Nome2", "3, Bianco: Alfa3 Nome3", "riserva: Alfa4 Nome4", "riserva: Alfa5 Nome5"]
        assert dlg.situazione.GetValue().splitlines() == ["Turno 1, incontro 1", "Contro Delta", "In gioco: 3 su 3 scacchiere", "INVIO mette in riserva o in gioco.", "Ordine fisso: quello della lista."]
        assert not dlg.btn_su.IsShown() and not dlg.btn_giu.IsShown()
        dlg.lista.SetSelection(3)
        dlg.on_cambia(None)
        assert dlg.messaggi[0][0] == "Scacchiere occupate"
        dlg.lista.SetSelection(0)
        dlg.on_cambia(None)
        # Il cursore segue il giocatore, ora fra le riserve.
        assert self._righe(dlg)[:4] == ["1, Bianco: Alfa2 Nome2", "2, Nero: Alfa3 Nome3", "3, Bianco: posto vuoto", "riserva: Alfa1 Nome1"] and dlg.lista.GetSelection() == 3
        dlg.lista.SetSelection(4)
        dlg.on_cambia(None)
        assert self._righe(dlg)[2] == "3, Bianco: Alfa4 Nome4" and dlg.lista.GetSelection() == 2
        dlg.on_conferma(None)
        assert dlg.formazione_confermata == ["ALF02", "ALF03", "ALF04"] and len(dlg.chiusa) == 1

    def test_ordine_libero(self, apri, suoni):  # noqa: F811
        torneo = avviato(4, 3, 4, impostate={"board_order": "free"})
        dlg = apri(torneo, *l_incontro(torneo, "S1", "S4"))
        dlg.lista.SetSelection(2)
        dlg._sposta(-1)
        assert self._righe(dlg)[1:3] == ["2, Nero: Alfa3 Nome3", "3, Bianco: Alfa2 Nome2"] and dlg.lista.GetSelection() == 1
        dlg.lista.SetSelection(2)
        dlg._sposta(1)
        assert suoni[-1] == "errore"
        dlg.on_conferma(None)
        assert dlg.formazione_confermata == ["ALF01", "ALF03", "ALF02"]
        dlg.on_primi(None)
        assert dlg._formazione() == ["ALF01", "ALF02", "ALF03"]

    def test_pochi_e_nessuno(self, apri):
        torneo = avviato(4, 4)
        dlg = apri(torneo, *l_incontro(torneo, "S1", "S4"))
        for _volta in range(2):
            dlg.lista.SetSelection(0)
            dlg.on_cambia(None)
        assert "Pochi per un incontro valido: più di 2." in dlg.situazione.GetValue()
        dlg.on_conferma(None)
        assert dlg.formazione_confermata == ["ALF03", "ALF04", None, None]

    def test_un_risultato_e_un_pgn(self, apri):
        torneo = avviato(4, 3, 5)
        turno, incontro = l_incontro(torneo, "S1", "S4")
        partite = le_partite(turno, incontro)
        modulo.scrivi_il_risultato(torneo, partite[0], "1-0")
        partite[2]["pgn"] = "1. e4"
        dlg = apri(torneo, turno, incontro)
        assert self._righe(dlg)[0] == "1, Bianco: Alfa1 Nome1 [1-0]"
        dlg.lista.SetSelection(0)
        dlg.on_cambia(None)
        dlg.on_conferma(None)
        assert dlg.messaggi[-1][0] == "Formazione non valida" and "non si cambia: 1." in dlg.messaggi[-1][1] and dlg.chiusa == []
        dlg.on_primi(None)
        dlg.lista.SetSelection(2)
        dlg.on_cambia(None)
        dlg.risposta = False
        dlg.on_conferma(None)
        assert dlg.domande == ["Cambia chi gioca, e si perde il PGN di queste scacchiere: 3. Vuoi continuare?"] and dlg.chiusa == []
        dlg.risposta = True
        dlg.on_conferma(None)
        assert dlg.formazione_confermata == ["ALF01", "ALF02", None]


class TestFinestraDellePenalita:
    @pytest.fixture
    def dlg(self, principale, suoni, monkeypatch):  # noqa: F811
        from gui.dialogs import penalita_dialog

        monkeypatch.setattr(penalita_dialog, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        torneo = avviato(4, 2)
        for partita in torneo["rounds"][0]["matches"]:
            modulo.scrivi_il_risultato(torneo, partita, "1/2-1/2")
        finestra = penalita_dialog.PenalitaDialog(principale, torneo, torneo["teams"][0], principale.settings, 2)
        finestra.messaggi, finestra.chiusa = [], []
        finestra._messaggio = lambda titolo, testo: finestra.messaggi.append(testo)
        finestra.EndModal = finestra.chiusa.append
        yield finestra
        finestra.Destroy()

    def test_aggiungere_e_togliere(self, dlg):
        assert list(dlg.lista.GetStrings()) == ["Nessuna penalità"] and dlg.turno.GetValue() == "2"
        assert dlg.situazione.GetValue().splitlines() == ["Punti squadra: 1, tolti 0", "Punti partita: 1, tolti 0"]
        dlg.punti.SetValue("0,5")
        dlg.punteggio.SetSelection(1)
        dlg.motivo.SetValue("telefono acceso")
        assert dlg.on_aggiungi(None)
        assert list(dlg.lista.GetStrings()) == ["-0.5 in punti partita, turno 2: telefono acceso"]
        assert dlg.situazione.GetValue().splitlines()[1] == "Punti partita: 0.5, tolti 0.5"
        # Conferma prende anche quella scritta e non ancora aggiunta.
        dlg.punti.SetValue("1")
        dlg.punteggio.SetSelection(0)
        dlg.motivo.SetValue("ritardo")
        dlg.turno.SetValue("1")
        dlg.on_conferma(None)
        assert dlg.penalita_confermate == [{"points": 0.5, "score": "game", "reason": "telefono acceso", "round": 2}, {"points": 1, "score": "match", "reason": "ritardo", "round": 1}]
        dlg.lista.SetSelection(0)
        dlg.on_togli(None)
        assert len(dlg.penalita) == 1 and "penalties" not in dlg.squadra

    @pytest.mark.parametrize(("punti", "motivo", "turno"), [("", "x", "1"), ("0", "x", "1"), ("-1", "x", "1"), ("1.3", "x", "1"), ("100", "x", "1"), ("nan", "x", "1"), ("inf", "x", "1"), ("1", " ", "1"), ("1", "x", "0"), ("1", "x", "4"), ("1", "x", "due")])
    def test_i_valori_che_non_vanno(self, dlg, punti, motivo, turno):
        dlg.punti.SetValue(punti)
        dlg.motivo.SetValue(motivo)
        dlg.turno.SetValue(turno)
        assert not dlg.on_aggiungi(None)
        assert len(dlg.messaggi) == 1 and dlg.penalita == []


class TestReport:
    @pytest.fixture
    def torneo(self):
        """Un'andata di cinque squadre: un posto vuoto, un tavolino, una
        penalita', una partita programmata."""
        torneo = avviato(5, 3, 4)
        from tournament import aggiorna_dopo_le_squadre

        for turno in torneo["rounds"][:2]:
            for partita in turno["matches"]:
                modulo.scrivi_il_risultato(torneo, partita, esito(partita))
        turno, incontro = l_incontro(torneo, "S1", "S4")
        assert turno["round"] == 4
        modulo.schiera(torneo, turno, incontro, "S1", ["ALF01", "ALF02", None])
        terzo = torneo["rounds"][2]
        modulo.assegna_a_tavolino(torneo, terzo, terzo["team_matches"][0], "1-F")
        terzo["matches"][4].update(is_scheduled=True, schedule_info={"date": "2026-12-23", "time": "21:00", "channel": "Zoom", "arbiter": "Neri"})
        modulo.aggiungi_la_penalita(torneo, "S3", 1, "match", "ritardo", 1)
        aggiorna_dopo_le_squadre(torneo)
        return torneo

    def test_il_turno(self, torneo):
        from reports import get_current_round_report_text

        testo = get_current_round_report_text(torneo, 3)
        assert " Partite già pianificate, da giocare (1):\n  Mercoledì 23 dicembre 2026\n   21:00 Scacchiera 2.2, " in testo
        assert " Incontri da finire (1):\n  Incontro 2: " in testo and " Incontri conclusi (1):\n  Incontro 1: " in testo
        assert "3 a 0, a tavolino, punti squadra 2 a 0" in testo and "BYE" not in testo and "\n Riposa " in testo
        testo = get_current_round_report_text(torneo, 4)
        assert "posto vuoto" in testo and "scacchiere 1 di 3" in testo

    def test_il_tabellone(self, torneo):
        from tabellone import testo_del_tabellone

        righe = testo_del_tabellone(torneo).splitlines()
        griglia = [r for r in righe if len(r) == 40 and (r[:2].strip().isdigit() or not r.strip(" 0123456789"))]
        # Due blocchi, di quattro e di una colonna: il secondo e' piu' corto.
        assert len(griglia) == 6 and griglia[0].split() == ["1", "2", "3", "4"]
        assert max(len(r) for r in righe if r[:2].strip().isdigit() and "," not in r) <= 40
        for riga in griglia[1:]:
            numero = int(riga[:2])
            assert riga[16 + 6 * (numero - 1) : 16 + 6 * numero].strip() == "X" if numero <= 4 else True
        assert any("2/3+" in r for r in griglia) and any("0/0F" in r for r in righe)
        assert "Incontri in calendario: 10" in righe and "Incontri a tavolino: 1 (20.0%)" in righe and "Partite in calendario: 30" in righe

    def test_andata_e_ritorno_due_griglie(self):
        from tabellone import testo_del_tabellone

        torneo = avviato(3, 2, tipo=ANDATA_E_RITORNO)
        for partita in le_partite(*l_incontro(torneo, "S1", "S2", 1)):
            modulo.scrivi_il_risultato(torneo, partita, "1-0")
        righe = testo_del_tabellone(torneo).splitlines()
        andata, ritorno = righe.index("Andata"), righe.index("Ritorno")
        assert "1/1" not in "".join(righe[andata:ritorno]) and "".join(righe[ritorno:]).count("1/1") == 2

    @pytest.mark.parametrize("primario", ["match", "game"])
    def test_la_classifica(self, torneo, primario):
        from reports import get_standings_text

        torneo["team_settings"]["primary_score"] = primario
        testo = get_standings_text(torneo, con_tabellone=True)
        righe = testo.splitlines()
        inizio = next(n for n, r in enumerate(righe) if r.startswith("Pos Num"))
        assert righe[inizio][40:].split() == [*(["PSq", "PPar"] if primario == "match" else ["PPar", "PSq"]), "EDE", "EMGSB"]
        ordine = [r[8:32].strip() for r in righe[inizio + 1 : inizio + 6]]
        attesi = punti_attesi(torneo)
        attesi["S3"] = (attesi["S3"][0] - 1, attesi["S3"][1])
        nomi = {s["name"]: s["id"] for s in torneo["teams"]}
        chiavi = [attesi[nomi[n]] if primario == "match" else attesi[nomi[n]][::-1] for n in ordine]
        assert chiavi == sorted(chiavi, reverse=True)
        assert all(r[38:40] == "] " or r[39] == " " for r in righe[inizio + 1 : inizio + 6])
        assert "Gamma: -1 in punti squadra, turno 1: ritardo" in righe and "Classifica per scacchiera" in righe
        assert "bbpPairings" not in testo.split("Tornello (")[0]

    def test_il_calendario_ics(self, torneo):
        from reports import generate_ics_content

        testo, saltate = generate_ics_content(torneo)
        assert saltate == [] and testo.count("BEGIN:VEVENT") == 1
        incontro = torneo["rounds"][2]["team_matches"][1]
        nomi = " - ".join(modulo.nome_della_squadra(torneo, incontro[lato]) for lato in ("white_team_id", "black_team_id"))
        assert "SUMMARY:Turno 3 - Incontro 2 - Scacchiera 2: " in testo and f"\\nIncontro 2: {nomi}\\nScacchiera: 2" in testo

    def test_le_colonne_in_ogni_lingua(self, torneo, monkeypatch):
        """I valori stanno sotto i loro titoli."""
        import builtins
        import gettext

        import report_squadre

        cartella = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "locales")
        for lingua in ("it", "en", "es", "fr", "pt"):
            traduttore = gettext.translation("messages", cartella, [lingua], fallback=lingua == "it").gettext
            monkeypatch.setattr(builtins, "_", traduttore)
            tabella = report_squadre._tabella_delle_squadre(torneo)
            assert [tabella[0].index("["), tabella[0].index("]")] == [tabella[1].index("["), tabella[1].index("]")] == [33, 38], lingua
            assert len({len(r) for r in tabella}) == 1, lingua
            scacchiere = report_squadre.righe_per_scacchiera(torneo, {})
            titoli = next(r for r in scacchiere if "%" in r and "[" in r)
            riga = scacchiere[scacchiere.index(titoli) + 1]
            assert (titoli.index("["), titoli.index("]"), titoli.index("%")) == (riga.index("["), riga.index("]"), riga.index("%")), lingua
            concluso = list(report_squadre.righe_del_turno_concluso(torneo, torneo["rounds"][0]))
            titoli = next(r for r in concluso if " | " in r and "[" in r)
            riga = concluso[concluso.index(titoli) + 1]
            assert [n for n, c in enumerate(titoli) if c in "[]|"] == [n for n, c in enumerate(riga) if c in "[]|"], lingua


def test_il_pgn_ha_le_squadre(principale, monkeypatch):  # noqa: F811
    """Dalla finestra del risultato al file: le intestazioni dicono la
    scacchiera e le due squadre."""
    import wx

    from gui.dialogs import result_dialog

    class Risultato:
        def __init__(self, *a, **k):
            self.selected_action = None
            self.txt_pgn = SimpleNamespace(GetValue=lambda: "1. e4 e5 0-1")

        def ShowModal(self):
            return wx.ID_OK

        def get_selected_result(self):
            return "0-1"

        def Destroy(self):
            pass

    monkeypatch.setattr(result_dialog, "ResultDialog", Risultato)
    percorso = _apri(principale, avviato(4, 2))
    turno, incontro = l_incontro(principale.current_tournament, "S1", "S4")
    principale.on_activate_match(le_partite(turno, incontro)[1])
    pgn = le_partite(*l_incontro(_nel_file(percorso), "S1", "S4"))[1]["pgn"]
    assert '[Board "2"]' in pgn and '[WhiteTeam "Delta"]' in pgn and '[BlackTeam "Alfa"]' in pgn


class TestTrovatiDallaRevisione:
    """Quello che la revisione della tappa 11 ha trovato, una prova per
    difetto."""

    @pytest.mark.parametrize("risposta", [True, False])
    def test_la_formazione_di_un_incontro_a_tavolino(self, principale, monkeypatch, suoni, risposta):  # noqa: F811
        """Guardarla e confermarla non toglie il tavolino; cambiarla lo chiede
        prima."""
        from gui.dialogs import formazione_dialog

        monkeypatch.setattr(formazione_dialog, "play_sound", lambda *a, **k: None)
        _apri(principale, avviato(4, 2, 3))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        principale._assegna_a_tavolino(turno, incontro, "1-F")
        prima = lo_stato(torneo)
        chiesto = []
        # Con un giocatore solo su due l'incontro non e' valido: No.
        monkeypatch.setattr(principale, "_si_o_no", lambda *a: False)

        def mostra(dlg):
            dlg._domanda = lambda titolo, testo: chiesto.append(titolo) or risposta
            dlg.EndModal = lambda esito: None
            assert "A tavolino: vince Alfa" in dlg.situazione.GetValue().splitlines()
            if cambia:
                dlg.lista.SetSelection(0)
                dlg.on_cambia(None)
            dlg.on_conferma(None)
            import wx

            return wx.ID_OK if dlg.formazione_confermata else wx.ID_CANCEL

        monkeypatch.setattr(formazione_dialog.FormazioneDialog, "ShowModal", mostra)
        cambia = False
        principale.on_formazione(turno, incontro, "S1")
        assert lo_stato(torneo) == prima and chiesto == [] and "lasciata com'era" in principale.status_text.GetValue()
        cambia = True
        principale.on_formazione(turno, incontro, "S1")
        assert chiesto == ["Incontro a tavolino"] and ("awarded" in incontro) is not risposta

    def test_i_due_punteggi_non_si_toccano(self):
        from report_squadre import _tabella_delle_squadre, righe_del_turno_concluso

        torneo = avviato(3, 2)
        for turno in torneo["rounds"]:
            for partita in turno["matches"]:
                modulo.scrivi_il_risultato(torneo, partita, "1/2-1/2")
        # Penalita' al contrario: danno 120,5 punti partita e 14,5 di squadra.
        torneo["teams"][0]["penalties"] = [{"points": 2 - 120.5, "score": "game", "reason": "x", "round": 1}, {"points": 2 - 14.5, "score": "match", "reason": "x", "round": 1}]
        for primario in ("match", "game"):
            torneo["team_settings"]["primary_score"] = primario
            riga = next(r for r in _tabella_delle_squadre(torneo) if "Alfa" in r)
            assert riga[40:].split()[:2] == (["14.5", "120.5"] if primario == "match" else ["120.5", "14.5"])
        assert any(r.split()[-2:] == ["14.5", "120.5"] for r in righe_del_turno_concluso(torneo, torneo["rounds"][-1]) if "Alfa" in r and "[" not in r and "Incontro" not in r)

    def test_due_squadre_dello_stesso_circolo(self):
        from report_squadre import _tabella_delle_squadre, righe_del_turno_concluso

        torneo = avviato(3, 2)
        for s, lettera in zip(torneo["teams"], "AB", strict=False):
            s["name"] = f"Circolo Scacchistico Lunghissimo {lettera}"
        for partita in torneo["rounds"][0]["matches"]:
            modulo.scrivi_il_risultato(torneo, partita, "1-0")
        righe = _tabella_delle_squadre(torneo) + [r.strip("\t\n") for r in righe_del_turno_concluso(torneo, torneo["rounds"][0])]
        for lettera in "AB":
            intere = [r for r in righe if r.endswith(f" Circolo Scacchistico Lunghissimo {lettera}")]
            assert len(intere) == 2 and all(r[4:28] == "Circolo Scacchistico Lun" or r[8:32] == "Circolo Scacchistico Lun" for r in intere)

    def test_fuori_classifica_e_penalita_nei_report(self, principale, tmp_path):  # noqa: F811
        """I report di un turno dicono perche' certi punti non contano, e
        riportano le penalita' con il motivo."""
        from reports import get_current_round_report_text

        _apri(principale, avviato(4, 2, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        for partita in torneo["rounds"][0]["matches"]:
            principale.apply_match_result(partita, "1-0")
        modulo.aggiungi_la_penalita(torneo, "S2", 1, "match", "telefono", 1)
        principale._ritira_a_squadre("S1")
        incontro = l_incontro(torneo, "S1", "S4")[1]
        testo, dettaglio = get_current_round_report_text(torneo, 1), dettagli(tmp_path)[1]
        for scritto_ in (testo, dettaglio):
            assert "1 a 1, non conta per la classifica" in scritto_
            assert "Beta: -1 in punti squadra, turno 1: telefono" in scritto_
        assert "Fuori classifica: Alfa. I loro incontri non danno punti." in dettaglio
        principale.show_team_match_verbose({"filepath": principale.active_filename, "round": 1, "team_match": incontro["id"]})
        scheda = principale.main_text.GetValue()
        assert "Non conta per la classifica" in scheda and "INVIO apre le penalità." in scheda and "Alfa è ritirata" in scheda

    def test_l_elenco_iniziale_a_calendario_appena_nato(self):
        from reports import get_standings_text

        torneo = avviato(4, 2, 3)
        testo = get_standings_text(torneo, con_tabellone=True)
        assert "Elenco Iniziale delle Squadre (Prima del Turno 1)" in testo and "Durante Turno" not in testo
        assert "posto " not in testo and "Classifica per scacchiera" not in testo and "Tabellone" in testo
        modulo.scrivi_il_risultato(torneo, torneo["rounds"][0]["matches"][0], "1-0")
        testo = get_standings_text(torneo, con_tabellone=True)
        assert "Classifica Parziale" in testo and "posto 1" in testo and "Classifica per scacchiera" in testo

    @pytest.mark.parametrize("cominciato", [False, True])
    def test_un_ritirato_non_vince_contro_un_posto_vuoto(self, principale, cominciato):  # noqa: F811
        """Due assenti, 0-0F; a incontro cominciato il forfait c'era gia', e
        resta. Annullando il ritiro, o togliendo il tavolino, torna tutto
        com'era."""
        _apri(principale, avviato(4, 4))
        torneo = principale.current_tournament
        turno, incontro = l_incontro(torneo, "S1", "S4")
        modulo.schiera(torneo, turno, incontro, "S1", ["ALF01", "ALF02", "ALF03", None])
        principale._save_state()
        if cominciato:
            principale.apply_match_result(le_partite(turno, incontro)[0], "0-1")
        prima = lo_stato(torneo)
        principale._ritira_a_squadre("S4")
        esiti = [p["result"] for p in le_partite(turno, incontro)]
        assert esiti == (["0-1", "F-1", "1-F", "1-F"] if cominciato else ["1-F", "F-1", "1-F", "0-0F"])
        modulo.annulla_il_ritiro_della_squadra(torneo, "S4")
        principale._save_state()
        assert lo_stato(torneo) == prima
        for risultato in modulo.TAVOLINO:
            principale._assegna_a_tavolino(turno, incontro, risultato)
            principale._togli_il_tavolino(turno, incontro)
            assert lo_stato(torneo) == prima

    def test_la_classifica_per_scacchiera_coi_pari_e_coi_fuori(self):
        """I pari in tutto hanno lo stesso posto, e le partite con chi e'
        uscito non contano nemmeno per la performance e per i punti."""
        from report_squadre import righe_per_scacchiera
        from tournament import aggiorna_dopo_le_squadre

        torneo = avviato(5, 2)
        for p in torneo["players"]:
            p["initial_elo"] = 1800.0
        for coppia in (("S1", "S2"), ("S1", "S3"), ("S1", "S4"), ("S2", "S3"), ("S2", "S4"), ("S3", "S4")):
            for partita in le_partite(*l_incontro(torneo, *coppia)):
                modulo.scrivi_il_risultato(torneo, partita, "1/2-1/2")
        for partita in le_partite(*l_incontro(torneo, "S5", "S2")):
            modulo.scrivi_il_risultato(torneo, partita, "1-0")
        # La 5 ne ha giocato uno su quattro, ed esce.
        modulo.ritira_la_squadra(torneo, "S5")
        aggiorna_dopo_le_squadre(torneo)
        righe = righe_per_scacchiera(torneo, {})
        assert not any("Epsilon" in r for r in righe)
        for tavolo in ("Scacchiera 1", "Scacchiera 2"):
            inizio = righe.index(tavolo) + 2
            assert [r[40:60].split() for r in righe[inizio : inizio + 4]] == [["1.5", "3", "50.0%", "1800"]] * 4
            assert [r.split()[0] for r in righe[inizio : inizio + 4]] == ["1"] * 4
        # E nemmeno i forfait dei suoi incontri che mancavano.
        assert {p["id"][:3]: p["points"] for p in torneo["players"]} == {"ALF": 1.5, "BET": 1.5, "GAM": 1.5, "DEL": 1.5, "EPS": 0.0}

    def test_dopo_un_no_non_si_richiede(self, principale, monkeypatch):  # noqa: F811
        _apri(principale, avviato(4, 4))
        chiesto = []
        monkeypatch.setattr(principale, "_si_o_no", lambda titolo, testo: chiesto.append(testo))
        partite = le_partite(*l_incontro(principale.current_tournament, "S1", "S4"))
        principale.apply_match_result(partite[0], "1-F")
        principale.apply_match_result(partite[1], "F-1")
        assert len(chiesto) == 1 and "Scacchiere che hanno già un risultato: 2." in chiesto[0] and "Elo" not in chiesto[0]
        # Mancava anche l'altro giocatore: Delta era gia' sotto la meta'.
        principale.apply_match_result(partite[1], "0-0F")
        assert len(chiesto) == 1

    def test_il_nome_nuovo_arriva_nei_pgn(self, principale, monkeypatch):  # noqa: F811
        percorso = _apri(principale, avviato(4, 2))
        torneo = principale.current_tournament
        partita = le_partite(*l_incontro(torneo, "S1", "S4"))[0]
        partita["pgn"] = '[Event "x"]\n[WhiteTeam "Alfa"]\n[BlackTeam "Delta"]\n\n1. e4 e5 *'
        monkeypatch.setattr(principale, "_finestra_della_squadra", lambda s: {"name": "Alfieri Roma", "captain": "", "players": modulo.giocatori_della_squadra(torneo, s)})
        principale.on_modifica_squadra("S1")
        pgn = le_partite(*l_incontro(_nel_file(percorso), "S1", "S4"))[0]["pgn"]
        assert '[WhiteTeam "Alfieri Roma"]' in pgn and '[BlackTeam "Delta"]' in pgn and "1. e4 e5" in pgn

    def test_un_albero_vecchio(self, principale, finestre):  # noqa: F811
        """Il file del torneo aperto e' cambiato dopo che l'albero lo aveva
        letto: ogni voce delle squadre lo dice, senza errori."""
        _apri(principale, avviato(4, 2))
        torneo = principale.current_tournament
        dati = {"filepath": principale.active_filename, "round": 1, "team_match": 1, "action": "show_team_match"}
        partita = torneo["rounds"][0]["matches"][0]
        torneo["rounds"], torneo["teams"] = [], torneo["teams"][1:]
        principale.show_match_detail_verbose(partita, 1)
        assert "non è più nel torneo" in principale.main_text.GetValue()
        for azione, titolo in (
            (lambda: principale.on_activate_match(partita), "Incontro non trovato"),
            (lambda: principale.on_incontro(dati), "Incontro non trovato"),
            (lambda: principale._canc_sull_incontro(dati), "Incontro non trovato"),
            (lambda: principale.on_squadra("S1"), "Squadra non trovata"),
            (lambda: principale._canc_sulla_squadra("S1"), "Squadra non trovata"),
        ):
            finestre.clear()
            azione()
            assert [f[0] for f in finestre] == [titolo]
            torneo = principale.current_tournament
            torneo["rounds"], torneo["teams"] = [], [s for s in torneo["teams"] if s["id"] != "S1"]


def test_la_penalita_scritta_a_meta(principale, suoni, monkeypatch):  # noqa: F811
    """Col motivo e senza i punti Conferma lo dice, invece di chiudere; e la
    conferma suona una volta, dalla finestra principale."""
    from gui.dialogs import penalita_dialog

    monkeypatch.setattr(penalita_dialog, "play_sound", lambda nome, *a, **k: suoni.append(nome))
    torneo = avviato(4, 2)
    dlg = penalita_dialog.PenalitaDialog(principale, torneo, torneo["teams"][0], principale.settings)
    try:
        dlg.chiusa, dlg.messaggi = [], []
        dlg.EndModal = dlg.chiusa.append
        dlg._messaggio = lambda titolo, testo: dlg.messaggi.append(testo)
        dlg.motivo.SetValue("ritardo")
        dlg.on_conferma(None)
        assert dlg.chiusa == [] and "quanti punti" in dlg.messaggi[0]
        suoni.clear()
        dlg.punti.SetValue("1")
        dlg.on_conferma(None)
        assert len(dlg.chiusa) == 1 and len(dlg.penalita_confermate) == 1 and suoni == []
    finally:
        dlg.Destroy()
