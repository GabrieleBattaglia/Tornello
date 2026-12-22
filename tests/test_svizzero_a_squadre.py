# Prove di uno svizzero a squadre giocato nella finestra, tappa 14 della issue
# 92: numeri, abbinamenti, ritiri, Time Machine e composizione a mano.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Gli abbinamenti di ogni turno si confrontano con la ricerca completa di
test_svizzero_squadre.py, su squadre che qui si rifanno dalle partite, con un
conto scritto a parte che non passa da squadre.conti. Le prove usano la
finestra principale vera, mai mostrata."""

import copy
import itertools
import json
import random

import pytest
from test_avvio_del_girone import _apri, _nel_file
from test_finalizzazione_squadre import (  # noqa: F401 - fixture
    _database,
    _finalizza,
    _gioca_il_turno,
    _riapri,
    banco,
)
from test_girone_a_squadre import dettagli, le_partite, punti_attesi, punti_di_tornello
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_squadre import torneo_a_squadre
from test_squadre_nella_finestra import _canc, _cerca, _invio, _testi
from test_svizzero_squadre import ricerca_completa

import squadre as modulo
from abbinamento_squadre import squadre_per_il_motore
from gironi import SVIZZERO
from svizzero_squadre import BIANCO, NERO, Squadra, colori_della_coppia

ESITI = ("1-0", "0-1", "1/2-1/2", "1/2-1/2")


def in_preparazione(quante=6, tavoli=2, in_lista=None, turni=5, **altro):
    torneo = torneo_a_squadre(quante, tavoli, in_lista, SVIZZERO, total_rounds=turni, **altro)
    torneo.pop("players_dict", None)
    return json.loads(json.dumps(torneo, default=list))


@pytest.fixture
def avvia(principale, monkeypatch):  # noqa: F811
    """Apre un torneo e lo avvia dalla voce dell'albero, coi numeri della
    media Elo o con quelli dati. Restituisce il file."""
    import wx

    from gui.dialogs import numeri_squadre_dialog

    def fa(torneo, numeri=None):
        class Finta:
            def __init__(self, genitore, il_torneo, impostazioni):
                self.numeri_confermati = numeri or {s["id"]: n for n, s in enumerate(il_torneo["teams"], 1)}

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        monkeypatch.setattr(numeri_squadre_dialog, "NumeriSquadreDialog", Finta)
        percorso = _apri(principale, torneo)
        _invio(principale, _cerca(principale, action="start_tournament_matchmaking_action"))
        return percorso

    return fa


def gioca(principale, caso, esiti=ESITI, soltanto=None):  # noqa: F811
    """Tutte le scacchiere dell'ultimo turno che non hanno un risultato."""
    for partita in principale.current_tournament["rounds"][-1]["matches"]:
        if partita["result"] is None and (soltanto is None or partita["team_match_id"] in soltanto):
            principale.apply_match_result(partita, caso.choice(esiti))
    # Lo fa la finestra del risultato, dopo averlo registrato.
    principale.populate_tree()


def per_la_ricerca(torneo):
    """Le squadre come le vuole il motore, rifatte dalle partite del file."""
    vittoria = torneo["team_settings"]["win_points"]
    a_partita = torneo["team_settings"]["primary_score"] == "game"
    numeri = {s["id"]: s["draw_number"] for s in torneo["teams"]}

    def primari(fino):
        parte = {**torneo, "rounds": torneo["rounds"][:fino]}
        attesi = punti_attesi(parte, vittoria)
        for s in torneo["teams"]:
            for p in s.get("penalties", []):
                if p["round"] <= fino:
                    attesi[s["id"]] = tuple(v - (p["points"] if posto == (p["score"] == "game") else 0) for posto, v in enumerate(attesi[s["id"]]))
        return {chi: (partita, squadra) if a_partita else (squadra, partita) for chi, (squadra, partita) in attesi.items()}

    adesso, ultimo = primari(len(torneo["rounds"])), len(torneo["rounds"])
    prima = primari(ultimo - 1) if ultimo else adesso
    pronte = {s["id"]: Squadra(numeri[s["id"]], *adesso[s["id"]]) for s in torneo["teams"]}
    for turno in torneo["rounds"]:
        for incontro in turno["team_matches"]:
            una, altra = incontro["white_team_id"], incontro["black_team_id"]
            if altra is None:
                pronte[una].bye = False
                continue
            sue = le_partite(turno, incontro)
            if not any(p["result"] in ESITI for p in sue):
                vinti = {"1-F": una, "F-1": altra}.get(incontro.get("awarded"))
                if vinti:
                    pronte[vinti].bye = False
                assert incontro.get("awarded"), "le prove chiudono a tavolino gli incontri senza partite"
                continue
            for chi, contro, colore in ((una, altra, BIANCO), (altra, una, NERO)):
                pronte[chi].colori += (colore,)
                pronte[chi].avversarie |= {numeri[contro]}
                if turno["round"] == ultimo:
                    pronte[chi].floater = prima[chi][0] != prima[contro][0]
    return {chi: s for chi, s in pronte.items() if not next(t for t in torneo["teams"] if t["id"] == chi)["withdrawn"]}


# ---------------------------------------------------------------------------
# Tornei interi
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quante", "tavoli", "turni", "impostate", "bye", "colore"),
    [
        (6, 2, 4, {}, 0.5, "white1"),
        (7, 4, 4, {"color_preference": "B"}, 1.0, "black1"),
        (8, 3, 5, {"color_preference": "none", "win_points": 3}, 0.5, "white1"),
        (9, 2, 5, {"primary_score": "game"}, 0.5, "black1"),
        (5, 5, 4, {"primary_score": "game", "win_points": 3, "color_preference": "B"}, 1.0, "white1"),
        (10, 3, 5, {}, 0.5, "white1"),
    ],
)
def test_tornei_interi(principale, avvia, suoni, finestre, tmp_path, quante, tavoli, turni, impostate, bye, colore):  # noqa: F811
    """Ogni turno ha le coppie, i colori e il bye della ricerca completa, coi
    risultati, i tavolini, le penalita' e i ritiri che arrivano nel mezzo; i
    punti sono quelli delle partite."""
    caso = random.Random(quante * tavoli)
    percorso = avvia(in_preparazione(quante, tavoli, tavoli + 1, turni, impostate=impostate, bye_value=bye, initial_board1_color_setting=colore))
    torneo = principale.current_tournament
    for numero in range(1, turni + 1):
        assert torneo["current_round"] == numero == len(torneo["rounds"])
        prima = copy.deepcopy(torneo)
        prima["rounds"].pop()
        pronte = per_la_ricerca(prima)
        coppie, il_bye = ricerca_completa(list(pronte.values()), numero, turni, BIANCO if colore == "white1" else NERO, impostate.get("color_preference", "A"))
        numeri = {s["id"]: s["draw_number"] for s in torneo["teams"]}
        fatte = [(i["white_team_id"], i["black_team_id"]) for i in torneo["rounds"][-1]["team_matches"]]
        assert {frozenset((numeri[a], numeri[b])) for a, b in fatte if b} == coppie
        assert [numeri[a] for a, b in fatte if b is None] == ([il_bye] if il_bye else [])
        for bianca, nera in fatte:
            if nera:
                assert colori_della_coppia(pronte[nera], pronte[bianca], BIANCO if colore == "white1" else NERO, impostate.get("color_preference", "A"), numero == turni)[0].numero == numeri[bianca]
        if numero == 2:
            turno = torneo["rounds"][-1]
            principale._assegna_a_tavolino(turno, turno["team_matches"][0], "1-F")
            modulo.aggiungi_la_penalita(torneo, fatte[-1][0], 1, "match", "ritardo")
        gioca(principale, caso)
        assert "conclusione_turno" in suoni
        suoni.clear()
        if numero == 3 and quante > turni + 2:
            _canc(principale, _cerca(principale, action="show_team_detail", team_id=fatte[1][0]))
            assert finestre[-1][0] == "Ritiro dal torneo"
        attesi = {chi: tuple(v - (chi == s["id"]) * sum(p["points"] for p in s.get("penalties", [])) if posto == 0 else v for posto, v in enumerate(valori)) for chi, valori in punti_attesi(torneo, impostate.get("win_points", 2)).items() for s in torneo["teams"] if s["id"] == chi}
        assert punti_di_tornello(torneo) == attesi
        if numero < turni:
            _invio(principale, _cerca(principale, action="generate_next_round_action"))
    # Un incontro a tavolino, senza partite, si puo' ripetere.
    giocate = [frozenset((i["white_team_id"], i["black_team_id"])) for t in torneo["rounds"] for i in t["team_matches"] if i["black_team_id"] and not i.get("awarded")]
    assert len(set(giocate)) == len(giocate)
    assert set(dettagli(tmp_path)) == set(range(1, turni + 1))
    assert _nel_file(percorso)["rounds"] == json.loads(json.dumps(torneo["rounds"]))
    finestre.clear()
    principale.generate_next_round()
    assert "numero massimo di turni" in finestre[0][0]


def test_il_turno_non_finito(principale, avvia, finestre):  # noqa: F811
    avvia(in_preparazione())
    finestre.clear()
    principale.generate_next_round()
    assert "ci sono ancora partite senza risultato" in finestre[0][0] and len(principale.current_tournament["rounds"]) == 1


def test_annullando_i_numeri_resta_in_preparazione(principale, avvia, monkeypatch):  # noqa: F811
    from gui.dialogs import numeri_squadre_dialog

    torneo = in_preparazione(initial_board1_color_setting="random")
    percorso = _apri(principale, torneo)
    prima = _nel_file(percorso)
    finta = type("Finta", (), {"numeri_confermati": None, "__init__": lambda self, *a: None, "ShowModal": lambda self: 5101, "Destroy": lambda self: None})
    monkeypatch.setattr(numeri_squadre_dialog, "NumeriSquadreDialog", finta)
    _invio(principale, _cerca(principale, action="start_tournament_matchmaking_action"))
    assert _nel_file(percorso) == prima and "Avvio annullato" in principale.status_text.GetValue()


def test_il_colore_a_sorteggio(principale, avvia, monkeypatch):  # noqa: F811
    """C.04.6, 4.1: il colore sorteggiato si scrive, e vale per la squadra
    numero 1."""
    import abbinamento_squadre

    for uscito, prima in (("white1", "S1"), ("black1", "S4")):
        monkeypatch.setattr(abbinamento_squadre.random, "choice", lambda _due, uscito=uscito: uscito)
        dati = _nel_file(avvia(in_preparazione(initial_board1_color_setting="random")))
        assert dati["initial_board1_color_setting"] == uscito
        assert dati["rounds"][0]["team_matches"][0]["white_team_id"] == prima


# ---------------------------------------------------------------------------
# I file dei turni, la finalizzazione e la riapertura
# ---------------------------------------------------------------------------


def test_i_dettagli_rifatti_da_una_copia(principale, avvia, tmp_path, cestino_finto):  # noqa: F811
    """Dopo il ripristino di una copia i file dei turni si rifanno dal torneo,
    e sono gli stessi scritti giocando, con penalita', tavolini e ritiri."""
    from reports import allinea_i_dettagli_dei_turni

    caso = random.Random(8)
    avvia(in_preparazione(8, 2, 3, turni=4))
    torneo = principale.current_tournament
    for numero in (1, 2, 3):
        if numero == 2:
            principale._assegna_a_tavolino(torneo["rounds"][1], torneo["rounds"][1]["team_matches"][1], "0-0F")
            modulo.aggiungi_la_penalita(torneo, "S3", 1, "match", "ritardo")
        gioca(principale, caso)
        if numero == 2:
            _canc(principale, _cerca(principale, action="show_team_detail", team_id="S8"))
        if numero < 3:
            principale.generate_next_round()
    scritti = dettagli(tmp_path)
    assert set(scritti) == {1, 2, 3} and "ritardo" in scritti[2] and "ritardo" not in scritti[1]
    for percorso in tmp_path.rglob("*Dettagli.txt"):
        percorso.unlink()
    allinea_i_dettagli_dei_turni(torneo)
    assert dettagli(tmp_path) == scritti


@pytest.mark.parametrize("primario", ["match", "game"])
def test_dalla_finalizzazione_alla_riapertura(banco, cestino_finto, primario):  # noqa: F811
    from abbinamento_squadre import abbina_il_turno
    from squadre import fissa_i_numeri, numeri_dalla_media, ritira_la_squadra
    from tournament import aggiorna_dopo_le_squadre, registra_turno_a_squadre

    torneo = torneo_a_squadre(7, 2, 3, SVIZZERO, name="Campionato", tournament_id="CAMPIONATO", total_rounds=4, impostate={"primary_score": primario})
    fissa_i_numeri(torneo, numeri_dalla_media(torneo))
    for numero in range(1, 5):
        turno = registra_turno_a_squadre(torneo, abbina_il_turno(torneo, numero), numero)
        _gioca_il_turno(torneo, turno)
        if numero == 2:
            ritira_la_squadra(torneo, "S7")
        aggiorna_dopo_le_squadre(torneo)
    messo = banco(torneo=torneo)
    prima = _nel_file(messo.percorso)
    riuscita, chiuso, avvisi = _finalizza(messo.percorso)
    # Il banco lascia apposta un giocatore fuori dal database, e lo si dice.
    assert riuscita is True and len(avvisi) == 1 and "Alfa1" in avvisi[0]
    posti = {s["id"]: s["final_rank"] for s in chiuso["teams"]}
    assert posti["S1"] == 1 and posti["S7"] == "RIT" and sorted(p for p in posti.values() if p != "RIT")[0] == 1
    assert all(set(s["final_tiebreaks"]) >= {"EDE"} for s in chiuso["teams"])
    storico = _database()["ALF01"]["tournaments_played"][-1]
    assert storico["team"] == "Alfa" and storico["team_rank"] == 1
    _riapri(cestino_finto)
    dopo = _nel_file(messo.percorso)
    assert [dopo["rounds"], dopo["teams"], dopo["concluded"]] == [prima["rounds"], prima["teams"], False]


def test_di_un_torneo_concluso_non_si_cambiano_i_criteri(principale, avvia, finestre, monkeypatch):  # noqa: F811
    """Trovato dalla revisione: la testata diceva i criteri nuovi sopra le
    colonne e le posizioni di quelli vecchi."""
    import gui.dialogs

    monkeypatch.setattr(gui.dialogs, "TiebreakConfigDialog", lambda *a: pytest.fail("la finestra dei criteri si e' aperta"))
    avvia(in_preparazione())
    principale.current_tournament["concluded"] = True
    finestre.clear()
    principale.on_configure_tiebreaks()
    assert "i suoi criteri di spareggio non si cambiano più" in finestre[0][1]
    principale.show_tiebreaks_verbose()
    assert "Invio" not in principale.main_text.GetValue()


# ---------------------------------------------------------------------------
# La Time Machine
# ---------------------------------------------------------------------------


def _senza_i_numeri_della_classifica(percorso):
    dati = _nel_file(percorso)
    return [dati["rounds"], dati["teams"], dati["current_round"], dati["next_match_id"], [(p["id"], p["points"], p["results_history"]) for p in dati["players"]]]


def test_ctrl_z(principale, avvia, finestre, cestino_finto):  # noqa: F811
    """Prima del turno 2 e dopo averlo tolto il torneo e' lo stesso: tornano
    in gioco le ritirate, e se ne vanno le penalita' di quel turno."""
    caso = random.Random(3)
    percorso = avvia(in_preparazione(7, 2, 3))
    torneo = principale.current_tournament
    gioca(principale, caso)
    modulo.aggiungi_la_penalita(torneo, "S1", 1, "match", "del turno 1")
    principale._save_state()
    prima = _senza_i_numeri_della_classifica(percorso)
    principale.generate_next_round()
    turno = torneo["rounds"][-1]
    gioca(principale, caso, soltanto={2, 3})
    primo = turno["team_matches"][0]
    principale._assegna_a_tavolino(turno, primo, "F-1")
    modulo.aggiungi_la_penalita(torneo, "S2", 0.5, "game", "telefono")
    _canc(principale, _cerca(principale, action="show_team_detail", team_id=primo["white_team_id"]))
    assert modulo.squadra(torneo, primo["white_team_id"])["withdrawn"]
    finestre.clear()
    principale.on_rollback_round(None)
    nome = modulo.nome_della_squadra(torneo, primo["white_team_id"])
    assert f"Tornano in gioco le squadre ritirate: {nome}." in finestre[0][1]
    assert "Spariscono le penalità date nei turni che si tolgono:\nBeta: -0.5 in punti partita, turno 2: telefono" in finestre[0][1]
    assert "del turno 1" not in finestre[0][1]
    assert _senza_i_numeri_della_classifica(percorso) == prima
    # E poi fino alla preparazione: i numeri della media Elo si rifanno.
    principale.on_rollback_round(None)
    dati = _nel_file(percorso)
    assert dati["rounds"] == []
    assert not any({"draw_number", "number_by_hand", "rating", "penalties"} & set(s) for s in dati["teams"])


@pytest.mark.parametrize("a_mano", [False, True])
def test_i_numeri_dopo_il_ritorno_alla_preparazione(principale, avvia, finestre, cestino_finto, a_mano):  # noqa: F811
    """Trovato dalla revisione: la finestra riproponeva i numeri di prima, e
    diceva che venivano dalla media Elo. Restano soltanto quelli cambiati
    dall'arbitro, e la Situazione lo dice."""
    from abbinamento_squadre import numeri_delle_squadre
    from gui.dialogs.numeri_squadre_dialog import NumeriSquadreDialog
    from report_squadre import _elenco_iniziale

    scambiati = {"S1": 2, "S2": 1, "S3": 3, "S4": 4, "S5": 5}
    avvia(in_preparazione(5, turni=4), scambiati if a_mano else None)
    torneo = principale.current_tournament
    assert len(torneo["rounds"]) == 1
    principale.on_rollback_round(None)
    torneo = principale.current_tournament
    assert torneo["rounds"] == []
    # L'ultima squadra diventa la piu' forte.
    for giocatore_ in modulo.giocatori_della_squadra(torneo, torneo["teams"][4]):
        giocatore_["initial_elo"] = 2500.0
    dlg = NumeriSquadreDialog(principale, torneo, principale.settings)
    chiusa = []
    dlg.EndModal = chiusa.append
    try:
        detto = "Numeri cambiati a mano." if a_mano else "Numeri dalla media Elo."
        assert detto in dlg.situazione.GetValue().splitlines()
        assert dlg.numeri == numeri_delle_squadre(torneo) == (scambiati if a_mano else {"S5": 1, "S1": 2, "S2": 3, "S3": 4, "S4": 5})
        assert dlg._domanda_dei_numeri() == ("Numeri cambiati a mano", "I numeri cambiati a mano si perdono. Vuoi continuare?")
        # Annullando non si perde niente, e non c'e' una domanda.
        dlg.on_annulla(None)
        assert chiusa == [5101]
    finally:
        dlg.Destroy()
    elenco = [r for r in _elenco_iniziale(torneo) if "[" in r][1:]
    assert [r[:3].strip() for r in elenco] == (["1", "2", "3", "4", "5"] if a_mano else [""] * 5)
    torneo["tournament_type"] = "round_robin"
    assert all(not r[:3].strip() for r in _elenco_iniziale(torneo) if "[" in r and not r.startswith("Num"))


def test_una_penalita_data_dopo_non_cambia_i_floater(principale, avvia):  # noqa: F811
    """Trovato dalla revisione: una penalita' per un turno passato faceva
    floater due squadre che si erano incontrate a pari punti."""
    avvia(in_preparazione(8, turni=6))
    torneo = principale.current_tournament
    caso = random.Random(4)
    for _turno in range(2):
        gioca(principale, caso)
        principale.generate_next_round()
    gioca(principale, caso)
    ultimo = torneo["rounds"][-1]
    veri = {chi: i["floater"] for i in ultimo["team_matches"] for chi in (i["white_team_id"], i["black_team_id"])}
    assert set(veri) == {f"S{n}" for n in range(1, 9)} and False in veri.values()

    def floater():
        return {chi: s.floater for chi, s in squadre_per_il_motore(torneo).items()}

    assert floater() == veri
    pari = next(chi for chi, vero in veri.items() if not vero)
    modulo.aggiungi_la_penalita(torneo, pari, 1, "match", "trovata tardi", 2)
    assert floater() == veri
    # Un file di prima non lo dice, e il conto si rifa'.
    for incontro in ultimo["team_matches"]:
        del incontro["floater"]
    assert floater()[pari] is True


# ---------------------------------------------------------------------------
# I ritiri
# ---------------------------------------------------------------------------


class TestRitiro:
    def test_un_incontro_cominciato_si_finisce_prima(self, principale, avvia, finestre):  # noqa: F811
        avvia(in_preparazione())
        torneo = principale.current_tournament
        turno = torneo["rounds"][0]
        principale.apply_match_result(le_partite(turno, turno["team_matches"][0])[0], "1-0")
        finestre.clear()
        chi = turno["team_matches"][0]["white_team_id"]
        _canc(principale, _cerca(principale, action="show_team_detail", team_id=chi))
        assert finestre[0][0] == "Incontro ancora aperto" and not modulo.squadra(torneo, chi)["withdrawn"]

    @pytest.mark.parametrize("nera", [False, True])
    def test_uno_non_cominciato_si_perde_a_tavolino(self, principale, avvia, finestre, suoni, nera):  # noqa: F811
        percorso = avvia(in_preparazione(7))
        torneo = principale.current_tournament
        incontro = torneo["rounds"][0]["team_matches"][0]
        chi = incontro["black_team_id" if nera else "white_team_id"]
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id=chi))
        assert finestre[0][0] == "Ritiro dal torneo" and "lo perde a tavolino" in finestre[0][1]
        assert incontro["awarded"] == ("1-F" if nera else "F-1") and "ritiro_giocatore" in suoni
        gioca(principale, random.Random(1))
        principale.generate_next_round()
        dati = _nel_file(percorso)
        assert chi not in {i[k] for i in dati["rounds"][1]["team_matches"] for k in ("white_team_id", "black_team_id")}
        assert len(dati["rounds"][1]["team_matches"]) == 3
        # Il secondo CANC lo dice, e non annulla niente.
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id=chi))
        assert finestre[0][0] == "Squadra già ritirata" and modulo.squadra(principale.current_tournament, chi)["withdrawn"]

    def test_con_poche_squadre_lo_dice(self, principale, avvia, finestre):  # noqa: F811
        avvia(in_preparazione(6))
        gioca(principale, random.Random(1))
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S6"))
        assert "Resterebbero 5 squadre in gioco per i 4 turni che mancano" not in finestre[0][1]
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S5"))
        assert "Resterebbero 4 squadre in gioco per i 4 turni che mancano, e per non ripetere un incontro ne servirebbero almeno 5" in finestre[0][1]

    def test_ne_resterebbe_una_sola(self, principale, avvia, finestre):  # noqa: F811
        percorso = avvia(in_preparazione(3, turni=2))
        gioca(principale, random.Random(1))
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S3"))
        finestre.clear()
        _canc(principale, _cerca(principale, action="show_team_detail", team_id="S2"))
        assert finestre[0][0] == "Il torneo non potrebbe proseguire" and "resterebbe una sola squadra in gioco" in finestre[0][1]
        # Il si' riporta alla preparazione, e la ritirata di prima esce.
        dati = _nel_file(percorso)
        assert dati["rounds"] == [] and [s["id"] for s in dati["teams"]] == ["S1", "S2"] and len(dati["players"]) == 4


# ---------------------------------------------------------------------------
# La composizione a mano
# ---------------------------------------------------------------------------


def esaurito(principale, avvia):  # noqa: F811
    """Un torneo di quattro squadre rimaste, che si sono gia' incontrate tutte
    in tre turni, con un quarto turno da fare."""
    avvia(in_preparazione(6, turni=5))
    torneo = principale.current_tournament
    for chi in ("S5", "S6"):
        principale._assegna_a_tavolino(torneo["rounds"][0], next(i for i in torneo["rounds"][0]["team_matches"] if chi in (i["white_team_id"], i["black_team_id"])), "0-0F") if chi == "S5" else None
    gioca(principale, random.Random(5))
    for s in torneo["teams"][4:]:
        s["withdrawn"] = True
    torneo["rounds"].clear()
    for p in torneo["players"]:
        p["results_history"] = []
    from tournament import registra_turno_a_squadre

    for numero, coppie in enumerate([[("S1", "S2"), ("S3", "S4")], [("S3", "S1"), ("S4", "S2")], [("S1", "S4"), ("S2", "S3")]], 1):
        registra_turno_a_squadre(torneo, coppie, numero)
        gioca(principale, random.Random(numero))
    return torneo


class TestAMano:
    def test_si_propone_e_si_registra(self, principale, avvia, finestre, monkeypatch):  # noqa: F811
        import wx

        from gui.dialogs import manual_pairing_dialog

        torneo = esaurito(principale, avvia)
        viste = []

        class Finta:
            def __init__(self, genitore, il_torneo, turno, impostazioni):
                viste.append(turno)
                self.coppie_confermate = [("S2", "S1"), ("S4", "S3")]

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        monkeypatch.setattr(manual_pairing_dialog, "ManualPairingDialog", Finta)
        finestre.clear()
        principale.generate_next_round()
        assert finestre[0][0] == "Nessun abbinamento valido" and "C.04.6, articolo 3.3.3" in finestre[0][1] and "bbpPairings" not in finestre[0][1]
        turno = torneo["rounds"][-1]
        assert viste == [4] and turno["round"] == 4 and turno["manual_pairing"] is True
        assert {(i["white_team_id"], i["black_team_id"]) for i in turno["team_matches"]} == {("S2", "S1"), ("S4", "S3")}
        assert [len(le_partite(turno, i)) for i in turno["team_matches"]] == [2, 2]
        assert "_abbinamento_esaurito" not in _nel_file(principale.active_filename)
        assert "abbinamenti manuali" in principale.tree_ctrl.GetItemText(_cerca(principale, action="show_round_report", round=4))
        # Trovato dalla revisione: Ctrl+U non lo diceva.
        assert "Abbinamenti composti a mano dall'arbitro." in principale._resoconto_del_turno_corrente(torneo)

    def test_col_no_resta_tutto_com_era(self, principale, avvia, monkeypatch):  # noqa: F811
        import wx

        import gui.main_frame as mf

        torneo = esaurito(principale, avvia)
        monkeypatch.setattr(mf, "AccessibleMsgDialog", type("No", (), {"__init__": lambda self, *a, **k: None, "ShowModal": lambda self: wx.ID_NO, "Destroy": lambda self: None}))
        principale.generate_next_round()
        assert len(torneo["rounds"]) == 3 and torneo["current_round"] == 3

    @pytest.fixture
    def finestra(self, principale, monkeypatch, suoni):  # noqa: F811
        """La finestra vera della composizione, senza mostrarla."""
        from gui.dialogs import manual_pairing_dialog

        monkeypatch.setattr(manual_pairing_dialog, "play_sound", lambda evento, *a, **k: suoni.append(evento))
        monkeypatch.setattr(manual_pairing_dialog, "suona_in_fila", lambda eventi, *a, **k: suoni.extend(eventi))
        aperte, domande = [], []

        def fa(torneo, turno=4):
            dlg = manual_pairing_dialog.ManualPairingDialog(principale, torneo, turno, principale.settings)
            dlg._domanda = lambda titolo, testo: domande.append((titolo, testo)) or True
            dlg.EndModal = lambda codice: suoni.append(f"fine {codice}")
            aperte.append(dlg)
            return dlg

        fa.domande = domande
        yield fa
        for dlg in aperte:
            dlg.Destroy()

    def test_la_finestra(self, principale, avvia, finestra):  # noqa: F811
        torneo = esaurito(principale, avvia)
        dlg = finestra(torneo)
        assert dlg.lbl_liberi.GetLabel() == "S&quadre da abbinare:" and dlg.lbl_avversari.GetLabel() == "A&vversaria:"
        assert dlg.situazione.GetValue().splitlines() == ["Turno 4 di 5, a mano", "Squadre 4, da abbinare 0", "Incontri 2, bye 0 di 0", "Avvertimenti 2"]
        assert all(voce.startswith(f"Incontro {n}: ") and ", già incontrate al turno " in voce for n, voce in enumerate(dlg.lista_coppie.GetStrings(), 1))
        # Trovato dalla revisione: chi ha il Bianco non si leggeva.
        assert all(voce.count(" (B) contro ") == 1 and " (N)" in voce for voce in dlg.lista_coppie.GetStrings())
        assert dlg.lista_liberi.GetStrings() == ["Nessuna squadra da abbinare"]
        dlg.on_togli(None)
        prima = dlg.lista_liberi.GetStrings()[0]
        nome = prima.split(",")[0]
        chi = next(s["id"] for s in torneo["teams"] if s["name"] == nome)
        colori = ["B" if i["white_team_id"] == chi else "N" for t in torneo["rounds"] for i in t["team_matches"] if chi in (i["white_team_id"], i["black_team_id"])]
        assert " in punti squadra, colori " + " ".join(colori) in prima
        assert "bianco a " in dlg.lista_avversari.GetStrings()[0]
        dlg.on_aggiungi(None)
        dlg.on_conferma(None)
        assert "Registrare il turno 4 composto a mano? Incontri: 2." in finestra.domande[-1][1]
        assert {frozenset(c) for c in dlg.coppie_confermate} <= {frozenset(c) for c in itertools.combinations(("S1", "S2", "S3", "S4"), 2)}

    def test_la_prima_apertura_e_la_proposta(self, principale, avvia, finestra):  # noqa: F811
        """Con squadre che si possono ancora incontrare la proposta non ha
        avvertimenti, e il riposo va a chi ne ha diritto."""
        avvia(in_preparazione(7, turni=5))
        gioca(principale, random.Random(2))
        principale.generate_next_round()
        gioca(principale, random.Random(3))
        torneo = principale.current_tournament
        dlg = finestra(torneo, 3)
        assert len(dlg.coppie) == 4 and "Avvertimenti 0" in dlg.situazione.GetValue()
        gia_a_riposo = {i["white_team_id"] for t in torneo["rounds"] for i in t["team_matches"] if i["black_team_id"] is None}
        assert next(a for a, b in dlg.coppie if b is None) not in gia_a_riposo
        dlg.coppie = [c for c in dlg.coppie if None not in c][:2]
        dlg._aggiorna()
        for posto, chi in enumerate(dlg._liberi):
            dlg.lista_liberi.SetSelection(posto)
            dlg._aggiorna_avversari()
            riposo = dlg.lista_avversari.GetStrings()[-1]
            assert riposo.startswith("Riposo (bye)") and ("ha già avuto un bye" in riposo) == (chi in gia_a_riposo)
        assert not dlg.btn_conferma.IsEnabled()

    def test_gli_errori(self, principale, avvia):  # noqa: F811
        from turno_manuale_squadre import RegoleDelleSquadre

        regole = RegoleDelleSquadre(esaurito(principale, avvia), 4)
        errori, _avvertimenti = regole.valida_turno_manuale([("S1", "S2"), ("S1", None), ("S6", "S3")])
        assert errori == [
            "Delta non ha ancora una coppia.",
            "Alfa compare in più di una coppia.",
            "Zeta non è fra le squadre da abbinare.",
            "Squadre in gioco 4, un numero pari: non ne riposa nessuna, e le coppie hanno 1 bye.",
        ]


# ---------------------------------------------------------------------------
# La finestra dei numeri
# ---------------------------------------------------------------------------


class TestNumeri:
    @pytest.fixture
    def dlg(self, principale, monkeypatch, suoni):  # noqa: F811
        from gui.dialogs import numeri_squadre_dialog, sorteggio_dialog

        for m in (numeri_squadre_dialog, sorteggio_dialog):
            monkeypatch.setattr(m, "play_sound", lambda evento, *a, **k: suoni.append(evento))
        finestra = numeri_squadre_dialog.NumeriSquadreDialog(principale, in_preparazione(5), principale.settings)
        finestra.EndModal = lambda codice: suoni.append(f"fine {codice}")
        yield finestra
        finestra.Destroy()

    def test_dalla_media(self, dlg, suoni):  # noqa: F811
        assert dlg.GetTitle() == "Numeri delle squadre"
        assert dlg.lista.GetStrings()[:2] == ["1. Alfa, media Elo 1985", "2. Beta, media Elo 1945"]
        assert dlg.situazione.GetValue().splitlines() == [
            "Squadre: 5, turni: 5",
            "A ogni turno una squadra riposa.",
            "Numeri dalla media Elo.",
            "Dal turno 1 non cambiano più.",
            "INVIO su una squadra scrive il suo numero.",
            "Le altre squadre scalano.",
        ]
        dlg.on_conferma(None)
        assert dlg.numeri_confermati == {f"S{n}": n for n in range(1, 6)} and suoni[-1] == "fine 5100"

    def test_spostare(self, dlg, monkeypatch, suoni):  # noqa: F811
        import wx

        dlg.lista.SetSelection(0)
        suoni.clear()
        dlg._sposta(-1)
        assert suoni == ["errore"] and not dlg.a_mano
        dlg._sposta(1)
        assert dlg.righe[:3] == ["S2", "S1", "S3"] and dlg.lista.GetSelection() == 1 and "Numeri cambiati a mano." in dlg.situazione.GetValue()

        def scrive(testo):
            monkeypatch.setattr(wx, "TextEntryDialog", type("F", (), {"__init__": lambda self, *a, **k: None, "ShowModal": lambda self: wx.ID_OK, "GetValue": lambda self: testo, "Destroy": lambda self: None}))
            dlg.on_numero(None)

        scrive("5")
        assert dlg.righe == ["S2", "S3", "S4", "S5", "S1"] and dlg.numeri["S1"] == 5
        messaggi = []
        dlg._messaggio = lambda titolo, testo: messaggi.append(titolo)
        for storto in ("0", "6", "tre", ""):
            scrive(storto)
        assert messaggi == ["Numero non valido"] * 4 and dlg.numeri["S1"] == 5
        dlg._si_possono_perdere = lambda: True
        dlg.on_media(None)
        assert dlg.righe == ["S1", "S2", "S3", "S4", "S5"] and not dlg.a_mano
        dlg._sposta(1)
        dlg._sposta(-1)
        assert not dlg.a_mano, "tornati quelli della media, non c'e' niente da perdere"


def test_le_voci_dell_albero(principale, avvia):  # noqa: F811
    avvia(in_preparazione(5, 2, turni=4))
    assert _testi(principale, _cerca(principale, action="show_round_report", round=1))[-1].startswith("Riposa ")
    principale.show_team_detail_verbose("S5")
    assert "Incontri:" in principale.main_text.GetValue()
    principale.show_teams_verbose()
    assert principale.main_text.GetValue().rstrip().endswith("con Canc si ritira.")
