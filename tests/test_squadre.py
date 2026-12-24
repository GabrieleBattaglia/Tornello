# Prove del modello dei tornei a squadre, tappa 10 della issue 92: squadre,
# formazioni, incontri, punti, penalita' e json.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Un incontro e' fatto delle partite di sempre, una per scacchiera, e i punti
delle squadre si calcolano da quelle. Queste prove lavorano sul modulo squadre,
senza finestre, con tornei inventati."""

import copy
import json

import pytest

import squadre as modulo
from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO, calendario
from squadre import (
    IMPOSTAZIONI_DI_PARTENZA,
    PUNTI_PARTITA,
    PUNTI_SQUADRA,
    aggiungi_la_penalita,
    aggiungi_la_squadra,
    assegna_a_tavolino,
    bastano_per_giocare,
    cambia_i_giocatori,
    cambia_la_modalita,
    conti,
    e_a_squadre,
    formazione,
    formazione_di_partenza,
    impostazioni,
    in_formazione,
    incontro_giocato,
    media_della_squadra,
    numeri_dalla_media,
    problema_del_nome,
    problema_della_formazione,
    problemi_delle_squadre,
    punti_partita,
    punti_squadra,
    riserve,
    schiera,
    scrivi_il_risultato,
    squadra,
    squadra_del_giocatore,
    squadre_senza_giocatori,
    togli_il_tavolino,
    togli_la_squadra,
    turno_a_squadre,
    valore_del_bye,
)

NOMI = ("Alfa", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa")


def giocatore(squadra_, posto, elo=1800):
    from models import Player

    chi = f"{squadra_[:3].upper()}{posto:02d}"
    return Player.from_dict({"id": chi, "first_name": f"Nome{posto}", "last_name": f"{squadra_}{posto}", "current_elo": elo, "initial_elo": float(elo)}).to_dict()


def torneo_a_squadre(quante=4, tavoli=4, in_lista=None, tipo=ANDATA, **altro):
    """Un torneo a squadre in preparazione, come lo scrive la finestra: la
    prima squadra e' la piu' forte, e in ogni squadra il primo giocatore."""
    from models import Tournament
    from tournament import prepara_il_calendario

    impostate = {**IMPOSTAZIONI_DI_PARTENZA, "boards": tavoli, **altro.pop("impostate", {})}
    torneo = Tournament.from_dict(
        {
            "name": "Squadre",
            "tournament_id": "SQUADRE",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
            "total_rounds": 5,
            "tournament_type": tipo,
            "bye_value": 0.5 if tipo == SVIZZERO else 0.0,
            "team_settings": impostate,
            "teams": [],
            **altro,
        }
    ).to_dict()
    for posto, nome in enumerate(NOMI[:quante]):
        aggiungi_la_squadra(torneo, nome, f"Capitano {nome}", [giocatore(nome, n, 2000 - 40 * posto - 10 * n) for n in range(1, (in_lista or tavoli) + 1)])
    prepara_il_calendario(torneo)
    return torneo


def con_un_turno(torneo, coppie=(("S1", "S2"),)):
    """Il turno 1 con questi incontri. Restituisce il turno."""
    turno = turno_a_squadre(torneo, len(torneo["rounds"]) + 1, coppie)
    torneo["rounds"].append(turno)
    return turno


def gioca(torneo, turno, incontro, esiti):
    """I risultati di un incontro, scacchiera per scacchiera, dalla parte del
    Bianco."""
    for partita, esito in zip([p for p in turno["matches"] if p["team_match_id"] == incontro["id"]], esiti, strict=True):
        scrivi_il_risultato(torneo, partita, esito)


class TestImpostazioni:
    def test_di_partenza(self):
        torneo = {"team_settings": {}}
        assert e_a_squadre(torneo) and not e_a_squadre({}) and not e_a_squadre({"team_settings": None})
        assert impostazioni(torneo) == {"boards": 4, "board_order": "fixed", "win_points": 2, "primary_score": PUNTI_SQUADRA, "color_preference": "A"}

    @pytest.mark.parametrize("guasto", [{"boards": 11}, {"boards": 1}, {"boards": "4"}, {"boards": True}, {"win_points": 5}, {"board_order": None}, {"color_preference": "C"}])
    def test_un_valore_guasto_vale_quello_di_partenza(self, guasto):
        assert impostazioni({"team_settings": guasto}) == IMPOSTAZIONI_DI_PARTENZA

    @pytest.mark.parametrize(
        ("bye", "vittoria", "tavoli", "attesi", "testo"),
        [
            (0.0, 2, 4, (0, 0.0), "niente"),
            (0.5, 2, 4, (1, 2.0), "patta, punti squadra 1, punti partita 2"),
            (0.5, 3, 5, (1, 2.5), "patta, punti squadra 1, punti partita 2.5"),
            (1.0, 2, 4, (2, 4.0), "vittoria, punti squadra 2, punti partita 4"),
            (1.0, 3, 10, (3, 10.0), "vittoria, punti squadra 3, punti partita 10"),
        ],
    )
    def test_il_valore_del_bye(self, bye, vittoria, tavoli, attesi, testo):
        torneo = {"bye_value": bye, "team_settings": {"boards": tavoli, "win_points": vittoria}}
        assert valore_del_bye(torneo) == attesi
        assert modulo.testo_del_bye(torneo) == testo


class TestSquadre:
    def test_i_giocatori_stanno_in_ordine_di_squadra(self):
        torneo = torneo_a_squadre(3, 2, 3)
        assert [s["id"] for s in torneo["teams"]] == ["S1", "S2", "S3"]
        assert [p["id"] for p in torneo["players"]] == [chi for s in torneo["teams"] for chi in s["players"]]
        assert list(torneo["players_dict"]) == [p["id"] for p in torneo["players"]]
        assert squadra_del_giocatore(torneo, "BET02")["name"] == "Beta"
        assert squadra_del_giocatore(torneo, "NESSUNO") is None

    def test_chi_esce_dalla_lista_esce_dal_torneo(self):
        torneo = torneo_a_squadre(2, 2, 3)
        beta = squadra(torneo, "S2")
        tutti = torneo["players_dict"]
        cambia_i_giocatori(torneo, beta, [tutti["BET03"], giocatore("Beta", 7), tutti["BET01"]])
        assert beta["players"] == ["BET03", "BET07", "BET01"]
        assert [p["id"] for p in torneo["players"]] == ["ALF01", "ALF02", "ALF03", "BET03", "BET07", "BET01"]
        assert set(torneo["players_dict"]) == {p["id"] for p in torneo["players"]}

    def test_togliere_una_squadra_e_riusarne_il_numero(self):
        torneo = torneo_a_squadre(3, 2)
        togli_la_squadra(torneo, "S2")
        assert [p["id"][:3] for p in torneo["players"]] == ["ALF", "ALF", "GAM", "GAM"]
        assert aggiungi_la_squadra(torneo, "Nuova", "", [])["id"] == "S2"
        assert [s["name"] for s in torneo["teams"]] == ["Alfa", "Gamma", "Nuova"]

    def test_i_nomi_sono_tutti_diversi(self):
        torneo = torneo_a_squadre(2, 2)
        assert problema_del_nome(torneo, "  ") and problema_del_nome(torneo, " ALFA ")
        assert problema_del_nome(torneo, "Alfa", "S1") is None and problema_del_nome(torneo, "Omega") is None

    @pytest.mark.parametrize(("in_lista", "problemi"), [(1, 1), (2, 0), (4, 0), (5, 1)])
    def test_la_misura_della_lista(self, in_lista, problemi):
        """Da due a quattro giocatori, con due scacchiere."""
        torneo = torneo_a_squadre(2, 2, 2)
        cambia_i_giocatori(torneo, squadra(torneo, "S1"), [giocatore("Alfa", n) for n in range(1, in_lista + 1)])
        assert len(problemi_delle_squadre(torneo)) == problemi

    def test_un_giocatore_in_due_squadre(self):
        torneo = torneo_a_squadre(2, 2)
        squadra(torneo, "S2")["players"].append("ALF01")
        assert problemi_delle_squadre(torneo) == ["Alfa1 Nome1 è scritto in più di una squadra."]
        # Tolto dalla seconda, resta con la prima, e nel torneo una volta.
        cambia_i_giocatori(torneo, squadra(torneo, "S2"), [torneo["players_dict"][chi] for chi in ("BET01", "BET02")])
        assert problemi_delle_squadre(torneo) == []
        assert [p["id"] for p in torneo["players"]] == ["ALF01", "ALF02", "BET01", "BET02"]

    def test_la_media_dei_piu_forti_e_i_numeri(self):
        """La media e' dei piu' forti della lista, tanti quante le
        scacchiere, dovunque stiano; a pari media decide il nome."""
        torneo = torneo_a_squadre(0, 2)
        for nome, elo in (("Zeta", (1500, 2000, 1900)), ("Alfa", (1950, 1950)), ("Beta", (2100, 1700, 1000)), ("Gamma", (2300, 1700))):
            aggiungi_la_squadra(torneo, nome, "", [giocatore(nome, n, e) for n, e in enumerate(elo, 1)])
        assert [media_della_squadra(torneo, s) for s in torneo["teams"]] == [1950, 1950, 1900, 2000]
        assert numeri_dalla_media(torneo) == {"S4": 1, "S2": 2, "S1": 3, "S3": 4}


class TestFormazioni:
    @pytest.mark.parametrize("tavoli", range(2, 11))
    def test_giocano_i_primi_della_lista(self, tavoli):
        torneo = torneo_a_squadre(2, tavoli, 2 * tavoli)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        assert [p["board"] for p in turno["matches"]] == list(range(1, tavoli + 1))
        for chi in ("S1", "S2"):
            lista = squadra(torneo, chi)["players"]
            assert formazione(turno, incontro, chi) == lista[:tavoli]
            assert riserve(torneo, turno, incontro, chi) == lista[tavoli:]
        # Il Bianco alla prima squadra sulle dispari.
        for partita in turno["matches"]:
            assert partita["white_player_id"].startswith("ALF" if partita["board"] % 2 else "BET")
            assert partita["black_player_id"].startswith("BET" if partita["board"] % 2 else "ALF")
            assert partita["result"] is None

    @pytest.mark.parametrize("tavoli", range(2, 11))
    def test_chi_c_e_sale_e_i_vuoti_stanno_in_fondo(self, tavoli):
        """C.05, 7.2: per ogni numero di presenti, i forfait dei posti vuoti e
        se l'incontro e' valido."""
        for presenti in range(tavoli + 1):
            torneo = torneo_a_squadre(2, tavoli)
            turno = con_un_turno(torneo)
            incontro = turno["team_matches"][0]
            lista = squadra(torneo, "S1")["players"]
            nuova = in_formazione(torneo, squadra(torneo, "S1"), lista[tavoli - presenti :])
            assert nuova == lista[tavoli - presenti :] + [None] * (tavoli - presenti)
            schiera(torneo, turno, incontro, "S1", nuova)
            for partita in turno["matches"]:
                vuota = partita["board"] > presenti
                bianca = partita["board"] % 2 == 1
                assert partita["result"] == (("F-1" if bianca else "1-F") if vuota else None)
            assert squadre_senza_giocatori(torneo, turno, incontro) == ([] if 2 * presenti > tavoli else ["S1"])
            assert bastano_per_giocare(torneo, presenti) == (2 * presenti > tavoli)

    def test_una_formazione_nuova_rimette_le_scacchiere_vuote(self):
        """Schierare meno giocatori e poi di nuovo tutti non lascia forfait,
        ne' nelle partite ne' nello storico."""
        torneo = torneo_a_squadre(2, 4, 5)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        prima = copy.deepcopy(turno)
        schiera(torneo, turno, incontro, "S2", ["BET01", "BET02", "BET04", None])
        assert [p["result"] for p in turno["matches"]] == [None, None, None, "F-1"]
        assert torneo["players_dict"]["ALF04"]["results_history"] == [{"round": 1, "opponent_id": None, "color": "black", "result": "F-1", "score": 1.0}]
        schiera(torneo, turno, incontro, "S2", ["BET01", "BET02", "BET03", "BET04"])
        assert turno == prima
        assert not any(p["results_history"] for p in torneo["players"])

    @pytest.mark.parametrize("ordine", ["fixed", "free"])
    @pytest.mark.parametrize("nuova", [["BET01", None, "BET03", "BET04"], ["BET01", "BET01", "BET02", "BET03"], ["BET01", "BET02", "BET03"], ["ALF01", "BET02", "BET03", "BET04"]])
    def test_le_formazioni_che_non_si_possono_schierare(self, nuova, ordine):
        torneo = torneo_a_squadre(2, 4, impostate={"board_order": ordine})
        assert problema_della_formazione(torneo, squadra(torneo, "S2"), nuova)

    def test_l_ordine_della_lista(self):
        """Con quello libero si sceglie anche la scacchiera, con quello fisso
        no."""
        libera, in_ordine = ["BET04", "BET02", "BET01", None], ["BET01", "BET02", "BET04", None]
        for ordine, va_bene in (("free", True), ("fixed", False)):
            torneo = torneo_a_squadre(2, 4, impostate={"board_order": ordine})
            assert (problema_della_formazione(torneo, squadra(torneo, "S2"), libera) is None) is va_bene
            assert problema_della_formazione(torneo, squadra(torneo, "S2"), in_ordine) is None

    def test_schierare_dopo_il_tavolino(self):
        """Trovato dalla rilettura: il tavolino restava, e copriva i risultati
        veri; e il PGN restava ai giocatori nuovi."""
        torneo = torneo_a_squadre(2, 4, 5)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        turno["matches"][0]["pgn"] = turno["matches"][3]["pgn"] = "1. e4"
        schiera(torneo, turno, incontro, "S1", ["ALF01", "ALF02", None, None])
        assegna_a_tavolino(torneo, turno, incontro, "F-1")
        schiera(torneo, turno, incontro, "S1", ["ALF01", "ALF02", "ALF03", "ALF05"])
        assert "awarded" not in incontro and [p["result"] for p in turno["matches"]] == [None] * 4
        assert ["pgn" in p for p in turno["matches"]] == [True, False, False, False]
        gioca(torneo, turno, incontro, ["1-0", "0-1", "1-0", "0-1"])
        assert conti(torneo)["S1"].punti_squadra == 2

    def test_mancano_tutte_e_due(self):
        torneo = torneo_a_squadre(2, 2)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        for chi in ("S1", "S2"):
            schiera(torneo, turno, incontro, chi, [None, None])
        assert [p["result"] for p in turno["matches"]] == ["0-0F", "0-0F"]
        assert punti_squadra(torneo, turno, incontro) == (0, 0) and punti_partita(torneo, turno, incontro) == (0.0, 0.0)
        assert not incontro_giocato(turno, incontro)

    def test_i_numeri_delle_partite_vanno_avanti(self):
        torneo = torneo_a_squadre(5, 3)
        primo = con_un_turno(torneo, (("S1", "S2"), ("S3", "S4"), ("S5", None)))
        secondo = con_un_turno(torneo, (("S2", "S3"), ("S5", "S1"), ("S4", None)))
        assert [p["id"] for t in (primo, secondo) for p in t["matches"]] == list(range(1, 13))
        assert torneo["next_match_id"] == 13
        assert [i["id"] for i in primo["team_matches"]] == [1, 2, 3]
        assert formazione_di_partenza(torneo, squadra(torneo, "S5")) == ["EPS01", "EPS02", "EPS03"]


class TestPunti:
    @pytest.mark.parametrize("vittoria", [2, 3])
    @pytest.mark.parametrize(
        ("esiti", "partita"),
        [
            (["1-0", "0-1", "1-0", "0-1"], (4.0, 0.0)),
            (["1-0", "1-0", "1/2-1/2", "0-1"], (2.5, 1.5)),
            (["1/2-1/2"] * 4, (2.0, 2.0)),
            (["0-1", "1/2-1/2", "1/2-1/2", "1-0"], (1.0, 3.0)),
            (["1-F", "0-1", "F-1", "0-0F"], (2.0, 1.0)),
        ],
    )
    def test_dalle_scacchiere_all_incontro(self, vittoria, esiti, partita):
        torneo = torneo_a_squadre(2, 4, impostate={"win_points": vittoria})
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        assert punti_squadra(torneo, turno, incontro) is None
        gioca(torneo, turno, incontro, esiti)
        assert punti_partita(torneo, turno, incontro) == partita
        della_prima = vittoria if partita[0] > partita[1] else 1 if partita[0] == partita[1] else 0
        della_seconda = vittoria if partita[1] > partita[0] else 1 if partita[0] == partita[1] else 0
        assert punti_squadra(torneo, turno, incontro) == (della_prima, della_seconda)
        fatti = conti(torneo)
        assert (fatti["S1"].punti_squadra, fatti["S2"].punti_partita) == (della_prima, partita[1])

    def test_il_primario_e_il_secondario(self):
        for primario in (PUNTI_SQUADRA, PUNTI_PARTITA):
            torneo = torneo_a_squadre(2, 2, impostate={"primary_score": primario})
            turno = con_un_turno(torneo)
            gioca(torneo, turno, turno["team_matches"][0], ["1-0", "1/2-1/2"])
            conto = conti(torneo)["S1"]
            attesi = (2, 1.5) if primario == PUNTI_SQUADRA else (1.5, 2)
            assert (conto.primario, conto.secondario) == attesi

    def test_un_incontro_a_meta_non_conta(self):
        torneo = torneo_a_squadre(2, 2)
        turno = con_un_turno(torneo)
        scrivi_il_risultato(torneo, turno["matches"][0], "1-0")
        assert conti(torneo)["S1"].storia == [] and punti_partita(torneo, turno, turno["team_matches"][0]) == (1.0, 0.0)

    def test_a_tavolino_la_vittoria_e_piena(self):
        """Le partite gia' giocate restano, per l'Elo; quelle che mancano sono
        forfait, e togliendo il tavolino tornano da giocare."""
        torneo = torneo_a_squadre(2, 4)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        scrivi_il_risultato(torneo, turno["matches"][1], "1-0")
        prima = copy.deepcopy(torneo)
        assegna_a_tavolino(torneo, turno, incontro, "1-F")
        assert [p["result"] for p in turno["matches"]] == ["1-F", "1-0", "1-F", "F-1"]
        assert punti_partita(torneo, turno, incontro) == (4.0, 0.0) and punti_squadra(torneo, turno, incontro) == (2, 0)
        assert conti(torneo)["S1"].storia[0].tavolino
        assegna_a_tavolino(torneo, turno, incontro, "0-0F")
        assert punti_partita(torneo, turno, incontro) == (0.0, 0.0) and punti_squadra(torneo, turno, incontro) == (0, 0)
        togli_il_tavolino(torneo, turno, incontro)
        assert torneo == prima

    def test_un_risultato_vero_sopra_un_forfait(self):
        """Trovato dalla rilettura: il segno del forfait restava, e togliendo
        il tavolino spariva il risultato dell'arbitro."""
        torneo = torneo_a_squadre(2, 2)
        turno = con_un_turno(torneo)
        incontro = turno["team_matches"][0]
        assegna_a_tavolino(torneo, turno, incontro, "1-F")
        scrivi_il_risultato(torneo, turno["matches"][0], "0-1")
        togli_il_tavolino(torneo, turno, incontro)
        assert [p["result"] for p in turno["matches"]] == ["0-1", None]

    def test_le_penalita(self):
        torneo = torneo_a_squadre(2, 2)
        turno = con_un_turno(torneo)
        gioca(torneo, turno, turno["team_matches"][0], ["1-0", "0-1"])
        squadra_ = aggiungi_la_penalita(torneo, "S1", 1, PUNTI_SQUADRA, "ritardo")
        della_partita = aggiungi_la_penalita(torneo, "S1", 0.5, PUNTI_PARTITA, "")
        conto = conti(torneo)["S1"]
        assert (conto.punti_squadra, conto.punti_partita, conto.penalita_squadra, conto.penalita_partita) == (1, 1.5, 1, 0.5)
        assert modulo.testo_della_penalita(squadra_) == "-1 in punti squadra, turno 1: ritardo"
        assert modulo.testo_della_penalita(della_partita) == "-0.5 in punti partita, turno 1: senza motivo"
        assert conti(torneo, fino_al_turno=0)["S1"].punti_squadra == 0
        assert aggiungi_la_penalita(torneo, "S1", 1, PUNTI_SQUADRA, "", 3)["round"] == 3


class TestRitiri:
    """In un girone, C.05, articolo 6.6: gli incontri che mancano li vincono le
    avversarie, e sotto la meta' degli incontri giocati la squadra esce dalla
    classifica."""

    @staticmethod
    def _girone(quante, tavoli=2):
        torneo = torneo_a_squadre(quante, tavoli)
        for coppie in calendario(quante):
            con_un_turno(torneo, [(f"S{uno}", altro and f"S{altro}") for uno, altro in coppie])
        return torneo

    @staticmethod
    def _incontro(torneo, uno, altro):
        return next((t, i) for t in torneo["rounds"] for i in t["team_matches"] if {uno, altro} == {i["white_team_id"], i["black_team_id"]})

    def test_la_soglia_non_la_cambia_il_ritiro(self):
        """Trovato dalla rilettura: un incontro a meta', chiuso dal ritiro,
        contava come giocato."""
        torneo = self._girone(4)
        gioca(torneo, *self._incontro(torneo, "S1", "S2"), ["1-0", "0-1"])
        scrivi_il_risultato(torneo, modulo.partite_dell_incontro(*self._incontro(torneo, "S1", "S3"))[0], "1/2-1/2")
        prima = copy.deepcopy(torneo)
        assert modulo.giocati_e_previsti(torneo, "S1") == (1, 3)
        assert modulo.ritira_la_squadra(torneo, "S1") == 2
        assert modulo.giocati_e_previsti(torneo, "S1") == (1, 3) and modulo.squadre_fuori_classifica(torneo) == {"S1"}
        assert conti(torneo)["S2"].storia == [] == conti(torneo)["S3"].storia
        modulo.annulla_il_ritiro_della_squadra(torneo, "S1")
        assert torneo == prima

    def test_la_meta_esatta_resta(self):
        torneo = self._girone(5)
        for altra in ("S1", "S2"):
            gioca(torneo, *self._incontro(torneo, "S5", altra), ["1-0", "0-1"])
        modulo.ritira_la_squadra(torneo, "S5")
        assert modulo.squadre_fuori_classifica(torneo) == frozenset()
        turno, incontro = self._incontro(torneo, "S5", "S3")
        assert incontro["awarded_by_withdrawal"] and punti_squadra(torneo, turno, incontro) in ((2, 0), (0, 2))
        assert conti(torneo)["S3"].punti_squadra == 2 == conti(torneo)["S3"].punti_partita

    def test_due_ritirate_in_qualunque_ordine(self):
        esiti = []
        for ordine in (("S1", "S2"), ("S2", "S1")):
            torneo = self._girone(4)
            for chi in ordine:
                modulo.ritira_la_squadra(torneo, chi)
            assert self._incontro(torneo, "S1", "S2")[1]["awarded"] == "0-0F"
            esiti.append(json.dumps(torneo["rounds"]))
            for chi in ordine:
                modulo.annulla_il_ritiro_della_squadra(torneo, chi)
            assert all(p["result"] is None for t in torneo["rounds"] for p in t["matches"])
            assert not any("awarded" in i for t in torneo["rounds"] for i in t["team_matches"])
        assert esiti[0] == esiti[1]

    @pytest.mark.parametrize("prima_il_ritiro", [False, True])
    def test_il_tavolino_e_il_ritiro_in_qualunque_ordine(self, prima_il_ritiro):
        """Trovato dalla rilettura: il tavolino dato dopo un ritiro a meta'
        incontro lasciava i forfait del ritiro, e la squadra usciva dalla
        classifica."""
        torneo = self._girone(3)
        turno, incontro = self._incontro(torneo, "S1", "S2")
        scrivi_il_risultato(torneo, modulo.partite_dell_incontro(turno, incontro)[0], "1-0")
        perde = "F-1" if incontro["white_team_id"] == "S1" else "1-F"
        if prima_il_ritiro:
            modulo.ritira_la_squadra(torneo, "S1")
        assegna_a_tavolino(torneo, turno, incontro, perde)
        modulo.ritira_la_squadra(torneo, "S1")
        assert modulo.giocati_e_previsti(torneo, "S1") == (1, 2)
        assert [(conti(torneo)[chi].punti_squadra, conti(torneo)[chi].punti_partita) for chi in ("S2", "S3")] == [(2, 2.0), (2, 2.0)]
        assert not any(p.get("forfeit_by_withdrawal") for p in turno["matches"])

    @pytest.mark.parametrize("annullato", [False, True])
    def test_il_tavolino_tolto_dopo_il_ritiro(self, annullato):
        """Trovato dalla rilettura: le scacchiere tornavano da giocare con una
        ritirata, o tenevano i forfait di un ritiro annullato."""
        torneo = self._girone(4)
        turno, incontro = self._incontro(torneo, "S1", "S2")
        scrivi_il_risultato(torneo, modulo.partite_dell_incontro(turno, incontro)[0], "1/2-1/2")
        modulo.ritira_la_squadra(torneo, "S1")
        assegna_a_tavolino(torneo, turno, incontro, "0-0F")
        if annullato:
            modulo.annulla_il_ritiro_della_squadra(torneo, "S1")
        togli_il_tavolino(torneo, turno, incontro)
        partite = modulo.partite_dell_incontro(turno, incontro)
        assert partite[0]["result"] == "1/2-1/2" and (partite[1]["result"] is None) is annullato
        assert modulo.incontro_finito(turno, incontro) is not annullato

    def test_la_classifica_per_scacchiera(self):
        """Per percentuale, con i forfait; senza gli incontri con chi e' fuori
        classifica, trovato dalla rilettura."""
        torneo = self._girone(6)
        for altra in ("S2", "S3"):
            turno, incontro = self._incontro(torneo, "S1", altra)
            prima = incontro["white_team_id"] == "S1"
            gioca(torneo, turno, incontro, ["1-0", "0-1"] if prima else ["0-1", "1-0"])
        modulo.ritira_la_squadra(torneo, "S1")
        for uno, altra in ((a, b) for a in range(2, 7) for b in range(a + 1, 7)):
            gioca(torneo, *self._incontro(torneo, f"S{uno}", f"S{altra}"), ["1/2-1/2"] * 2)
        classifica = modulo.classifica_per_scacchiera(torneo, lambda g: 2000)
        assert set(classifica) == {1, 2}
        for righe in classifica.values():
            assert [(r.percentuale, r.partite, r.in_classifica) for r in righe] == [(50.0, 4, True)] * 5
            assert "Alfa" not in {r.squadra["name"] for r in righe}


class TestJson:
    def test_andata_e_ritorno(self):
        from models import Tournament

        torneo = torneo_a_squadre(3, 2, 3)
        turno = con_un_turno(torneo, (("S1", "S2"), ("S3", None)))
        assegna_a_tavolino(torneo, turno, turno["team_matches"][0], "F-1")
        torneo.pop("players_dict")
        scritto = json.loads(json.dumps(torneo, default=list))
        riletto = json.loads(json.dumps(Tournament.from_dict(scritto).to_dict(), default=list))
        for chiave in ("team_settings", "teams", "rounds"):
            assert riletto[chiave] == scritto[chiave]
        assert scritto["rounds"][0]["matches"][0]["forfeit_by_award"] is True

    def test_un_torneo_individuale_non_ha_chiavi_nuove(self):
        from models import Match, Round, Tournament

        torneo = Tournament.from_dict({"name": "Uno", "rounds": [Round(round=1, matches=[Match(1, 1, "A", "B")]).to_dict()]}).to_dict()
        assert not {"teams", "team_settings"} & set(torneo)
        assert set(torneo["rounds"][0]) == {"round", "matches"}
        assert set(torneo["rounds"][0]["matches"][0]) == {"id", "round", "white_player_id", "black_player_id", "result", "is_scheduled"}


class TestForma:
    @pytest.mark.parametrize("guasto", ["squadre", "nome", "giocatori", "sparito", "incontri", "estranea", "tavolo", "tavoli", "orfana", "ignoto", "risultato", "bye", "turno", "partita", "senza forfait", "forfait storto"])
    def test_un_file_storto_si_rifiuta(self, guasto):
        torneo = torneo_a_squadre(3, 2)
        turno = con_un_turno(torneo, (("S1", "S2"), ("S3", None)))
        modulo.controlla_la_forma(torneo)
        modulo.controlla_la_forma({"players": []})
        if guasto == "squadre":
            torneo["teams"] = None
        elif guasto == "nome":
            del torneo["teams"][1]["name"]
        elif guasto == "giocatori":
            torneo["teams"][0]["players"] = [{"id": "X"}]
        elif guasto == "sparito":
            torneo["teams"][0]["players"].insert(0, "SPARITO")
        elif guasto == "incontri":
            del turno["team_matches"]
        elif guasto == "estranea":
            turno["team_matches"][0]["black_team_id"] = "S9"
        elif guasto == "tavolo":
            turno["matches"][0]["board"] = None
        elif guasto == "tavoli":
            torneo["team_settings"]["boards"] = 3
        elif guasto == "ignoto":
            turno["matches"][1]["black_player_id"] = "SPARITO"
        elif guasto == "risultato":
            turno["matches"][1]["result"] = "0-0"
        elif guasto == "bye":
            torneo["bye_value"] = "mezzo"
        elif guasto == "turno":
            turno["round"] = None
        elif guasto == "partita":
            turno["matches"][1]["id"] = None
        elif guasto.endswith(("forfait", "storto")):
            turno["matches"][1]["black_player_id"] = None
            turno["matches"][1]["result"] = None if guasto == "senza forfait" else "F-1"
        else:
            turno["matches"][0]["team_match_id"] = 7
        with pytest.raises((KeyError, TypeError, ValueError, AttributeError)):
            modulo.controlla_la_forma(torneo)


class TestModalita:
    """Da individuale a squadre e ritorno, in preparazione."""

    def _individuale(self, **altro):
        from models import Tournament

        return Tournament.from_dict({"name": "Uno", "total_rounds": 5, "players": [giocatore("Solo", n) for n in range(1, 5)], **altro}).to_dict()

    def test_gli_iscritti_escono_e_tornano(self):
        torneo = self._individuale()
        prima, da_parte = copy.deepcopy(torneo), {}
        cambia_la_modalita(torneo, da_parte)
        assert e_a_squadre(torneo) and torneo["players"] == torneo["teams"] == [] and torneo["players_dict"] == {}
        cambia_la_modalita(torneo, da_parte)
        assert {k: v for k, v in torneo.items() if k != "players_dict"} == prima

    def test_le_squadre_restano_iscritte_e_tornano(self):
        torneo = torneo_a_squadre(2, 2, tipo=SVIZZERO, impostate={"win_points": 3})
        squadre_, giocatori, da_parte = copy.deepcopy(torneo["teams"]), [p["id"] for p in torneo["players"]], {}
        cambia_la_modalita(torneo, da_parte)
        assert not e_a_squadre(torneo) and "teams" not in torneo and [p["id"] for p in torneo["players"]] == giocatori
        cambia_la_modalita(torneo, da_parte)
        assert torneo["teams"] == squadre_ and impostazioni(torneo)["win_points"] == 3

    def test_il_bye_a_zero_di_uno_svizzero_diventa_una_patta(self):
        torneo = self._individuale(bye_value=0.0, tiebreaks=[{"key": "BH", "modifiers": {}}])
        da_parte = {True: {"tiebreaks": None, "total_rounds": 3}, False: {"tiebreaks": None, "total_rounds": 7}}
        cambia_la_modalita(torneo, da_parte)
        assert torneo["bye_value"] == 0.5 and "tiebreaks" not in torneo
        assert da_parte[True] == {"total_rounds": 3} and da_parte[False] == {"total_rounds": 7}
        # Trovato dalla revisione: tornando ai giocatori restava la patta.
        cambia_la_modalita(torneo, da_parte)
        assert torneo["bye_value"] == 0.0 and "bye_dei_giocatori" not in da_parte

    def test_il_bye_scelto_per_le_squadre_resta(self):
        torneo, da_parte = self._individuale(bye_value=0.0), {}
        cambia_la_modalita(torneo, da_parte)
        torneo["bye_value"] = 1.0
        cambia_la_modalita(torneo, da_parte)
        assert torneo["bye_value"] == 1.0

    def test_turni_e_bye_restano_fra_due_cambi_di_tipologia(self):
        """Trovato dalla revisione: provando le squadre in mezzo, lo svizzero
        tornava con 5 turni e il bye a mezzo punto."""
        from tournament import cambia_la_tipologia

        for passi in ("gssg", "sgsg", "sggs"):
            torneo, da_parte = self._individuale(total_rounds=7, bye_value=0.0, tiebreaks=[{"key": "WIN", "modifiers": {}}]), {}
            for passo in passi:
                if passo == "s":
                    cambia_la_modalita(torneo, da_parte)
                else:
                    cambia_la_tipologia(torneo, ANDATA if modulo.e_un_girone(torneo) is False else SVIZZERO, da_parte)
            assert not e_a_squadre(torneo) and not modulo.e_un_girone(torneo), passi
            assert (torneo["total_rounds"], torneo["bye_value"]) == (7, 0.0), passi

    def test_l_elo_e_quello_della_cadenza_di_adesso(self):
        """Trovato dalla revisione: cambiando il tempo di riflessione mentre
        gli iscritti erano da parte, rientravano con l'Elo di prima."""
        torneo, da_parte = self._individuale(tournament_category="standard"), {}
        for n, p in enumerate(torneo["players"]):
            p.update(current_elo=1800, elo_rapid=1501 + n, initial_elo=1777.0)
        cambia_la_modalita(torneo, da_parte)
        cambia_la_modalita(torneo, da_parte)
        assert {p["initial_elo"] for p in torneo["players"]} == {1777.0}, "senza un cambio di cadenza non si tocca"
        cambia_la_modalita(torneo, da_parte)
        torneo["tournament_category"] = "rapid"
        cambia_la_modalita(torneo, da_parte)
        assert sorted(p["initial_elo"] for p in torneo["players"]) == [1501, 1502, 1503, 1504]

    def test_il_colore_a_sorteggio_resta_tornando_ai_giocatori(self):
        """Lo sorteggia l'avvio, per le squadre e per i giocatori."""
        torneo = torneo_a_squadre(2, 2, tipo=SVIZZERO, initial_board1_color_setting="random")
        cambia_la_modalita(torneo, {})
        assert torneo["initial_board1_color_setting"] == "random"

    def test_gli_spareggi_si_ritrovano(self):
        """Trovato dalla revisione: Squadre a no e poi a si' perdeva la catena
        composta dall'arbitro, senza dirlo."""
        delle_squadre, dei_giocatori = [{"key": "EDEBT", "modifiers": {}}], [{"key": "WIN", "modifiers": {}}]
        torneo, da_parte = self._individuale(tiebreaks=dei_giocatori), {}
        cambia_la_modalita(torneo, da_parte)
        assert "tiebreaks" not in torneo
        torneo["tiebreaks"] = delle_squadre
        cambia_la_modalita(torneo, da_parte)
        assert torneo["tiebreaks"] == dei_giocatori
        cambia_la_modalita(torneo, da_parte)
        assert torneo["tiebreaks"] == delle_squadre
        # Passato a girone, i criteri di uno svizzero non si riprendono.
        cambia_la_modalita(torneo, da_parte)
        torneo["tournament_type"] = ANDATA
        cambia_la_modalita(torneo, da_parte)
        assert "tiebreaks" not in torneo

    def test_gli_iscritti_si_ritrovano_anche_dopo_aver_provato_le_squadre(self):
        """Trovato dalla rilettura: bastava una squadra aggiunta per perdere
        gli iscritti di prima, che la domanda promette di ritrovare."""
        torneo, da_parte = self._individuale(), {}
        for _volta in range(2):
            assert len(modulo.chi_esce_con_le_squadre(torneo, da_parte)) == 4
            cambia_la_modalita(torneo, da_parte)
            if not torneo["teams"]:
                aggiungi_la_squadra(torneo, "Alfa", "", [giocatore("Alfa", 1), torneo_a_squadre(1, 1)["players"][0]])
            cambia_la_modalita(torneo, da_parte)
            assert sorted(p["id"] for p in torneo["players"]) == ["ALF01", "SOL01", "SOL02", "SOL03", "SOL04"]

    def test_chi_e_tolto_nel_frattempo_esce_dalla_sua_squadra(self):
        """Trovato dalla rilettura: restava in lista senza essere iscritto, e
        la formazione di partenza lo metteva in prima scacchiera."""
        torneo, da_parte = torneo_a_squadre(4, 4, 6), {}
        cambia_la_modalita(torneo, da_parte)
        torneo["players"].remove(torneo["players"][0])
        cambia_la_modalita(torneo, da_parte)
        assert [len(s["players"]) for s in torneo["teams"]] == [5, 6, 6, 6]
        assert formazione_di_partenza(torneo, squadra(torneo, "S1")) == ["ALF02", "ALF03", "ALF04", "ALF05"]
        modulo.controlla_la_forma(torneo)

    def test_il_bye_di_un_girone(self):
        torneo = self._individuale()
        cambia_la_modalita(torneo, {})
        del torneo["team_settings"]
        torneo.update(bye_value=0.0, tournament_type=ANDATA)
        cambia_la_modalita(torneo, {})
        assert torneo["bye_value"] == 0.0


class TestPreparazione:
    @pytest.mark.parametrize(("quante", "tipo", "turni", "parte"), [(2, ANDATA, 0, False), (3, ANDATA, 3, True), (6, ANDATA, 5, True), (5, ANDATA_E_RITORNO, 10, True), (5, SVIZZERO, 5, False), (6, SVIZZERO, 5, True)])
    def test_i_turni_li_danno_le_squadre(self, quante, tipo, turni, parte):
        from tournament import controlla_iscritti_e_turni

        torneo = torneo_a_squadre(quante, 2, tipo=tipo)
        assert torneo["total_rounds"] == turni == len(torneo["round_dates"])
        si_puo, motivo, _avviso = controlla_iscritti_e_turni(torneo)
        assert si_puo is parte and bool(motivo) is not parte

    def test_una_lista_corta_ferma_l_avvio(self):
        from tournament import controlla_iscritti_e_turni

        torneo = torneo_a_squadre(4, 4)
        cambia_i_giocatori(torneo, squadra(torneo, "S3"), [giocatore("Gamma", 1)])
        si_puo, motivo, _avviso = controlla_iscritti_e_turni(torneo)
        assert not si_puo and "Gamma: giocatori 1, ne servono almeno 4." in motivo

    def test_troppi_pochi_turni_avvisano(self):
        from tournament import controlla_iscritti_e_turni

        si_puo, motivo, avviso = controlla_iscritti_e_turni(torneo_a_squadre(10, 2, tipo=SVIZZERO, total_rounds=3))
        assert si_puo and motivo is None and "Con 10 squadre" in avviso

    @pytest.mark.parametrize("tieni", [False, True])
    def test_il_ritorno_alla_preparazione(self, tieni):
        from tournament import riporta_torneo_alla_preparazione

        torneo = torneo_a_squadre(4, 2)
        turno = con_un_turno(torneo)
        gioca(torneo, turno, turno["team_matches"][0], ["1-0", "1-0"])
        aggiungi_la_penalita(torneo, "S1", 1, PUNTI_SQUADRA, "x")
        squadra(torneo, "S1")["draw_number"] = 1
        squadra(torneo, "S4")["withdrawn"] = True
        for giocatore in torneo["players"]:
            giocatore["final_board_performance"] = 1800
        riporta_torneo_alla_preparazione(torneo, tieni_i_ritirati=tieni)
        assert not any("final_board_performance" in p for p in torneo["players"])
        assert torneo["rounds"] == [] and len(torneo["teams"]) == (4 if tieni else 3) and len(torneo["players"]) == 2 * len(torneo["teams"])
        assert all(set(s) == {"id", "name", "captain", "players", "withdrawn"} and not s["withdrawn"] for s in torneo["teams"])
        assert not any(p["results_history"] for p in torneo["players"])

    def test_bbppairings_rifiuta_le_squadre(self):
        from tournament import generate_pairings_for_round

        with pytest.raises(ValueError):
            generate_pairings_for_round(torneo_a_squadre(6, 2, tipo=SVIZZERO))


class TestConsole:
    def test_la_console_rifiuta_e_non_tocca_il_file(self, tmp_path):
        """Come per i gironi: dice che si apre dalla finestra."""
        from types import SimpleNamespace

        from controller import TournamentController

        for tipo in (SVIZZERO, ANDATA):
            torneo = torneo_a_squadre(4, 2, tipo=tipo)
            torneo.pop("players_dict")
            percorso = tmp_path / f"{tipo}.json"
            percorso.write_text(json.dumps(torneo, default=list), encoding="utf-8")
            prima = percorso.read_bytes()
            detti = []
            falso = SimpleNamespace(ui=SimpleNamespace(show_error=detti.append))
            assert TournamentController._rifiuta_il_girone(falso, str(percorso)) is True
            assert detti == ["Squadre è un torneo a squadre, e la versione a riga di comando non lo gestisce: aprilo dalla finestra di Tornello, che si avvia senza --cli. Il file non è stato toccato."]
            assert percorso.read_bytes() == prima
