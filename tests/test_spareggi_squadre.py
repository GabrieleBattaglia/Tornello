# Prove degli spareggi a squadre, tappa 12 della issue 92: ogni criterio del
# C.07 per le squadre, sul torneo svolto da Mario Held e contro i criteri
# individuali.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""I valori attesi vengono da tre fonti che non sono questo programma:

Gli esercizi di Mario Held sul C.07 (Exercises in Tie-Breaking, pubblicati
dalla commissione arbitri della FIDE), con uno svizzero di 14 squadre e 7
turni: ci sono un forfait, un bye dell'abbinamento e due chiesti. Sono scritti
sul regolamento del 2023, e quello del 2026 cambia due cose, dette dove
contano: il tetto dell'avversaria finta di un forfait, e lo scontro diretto
esteso che a ogni gruppo nuovo riparte dal punteggio primario.

I criteri individuali di stats.py e spareggi_gironi.py: con una scacchiera
sola e i punti partita una squadra e' un giocatore, e i valori devono essere
gli stessi dovunque il codice individuale segue il regolamento.

Conti fatti a mano, scritti accanto a ogni prova."""

import copy
import json
import random

import pytest
from test_squadre import con_un_turno, gioca, torneo_a_squadre

import criteri_a_squadre
import spareggi_squadre as modulo
import squadre
from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO, calendario
from spareggi_squadre import Criteri, classifica_a_squadre
from squadre import PUNTI_PARTITA, PUNTI_SQUADRA, assegna_a_tavolino, scrivi_il_risultato, turno_a_squadre

# ---------------------------------------------------------------------------
# Il torneo di Held
# ---------------------------------------------------------------------------

# Il tabellone: per ogni squadra i suoi turni, con l'avversaria, il colore in
# prima scacchiera e i punti partita.
TABELLONE = {
    1: "8w2.5 4b1.5 7w3 2b2.5 5w1.5 +F 3b2.5",
    2: "9b3 3w4 5b0 1w1.5 13w3 4b2.5 10b3",
    3: "10w2.5 2b0 9w3 6b2.5 4w3 5b3.5 1w1.5",
    4: "11b3 1w2.5 13b3 5w3.5 3b1 2w1.5 9b2.5",
    5: "12w4 6b3 2w4 4b0.5 1b2.5 3w0.5 13b3.5",
    6: "13b2 5w1 8b3 3w1.5 11b2.5 -F 12w2.5",
    7: "14w2 8b2 1b1 10w2.5 9b2 13w2 ZPB",
    8: "1b1.5 7w2 6w1 12b3.5 10b2 9w2 11w3",
    9: "2w1 12b4 3b1 14w3 7w2 8b2 4w1.5",
    10: "3b1.5 11w1.5 12b2.5 7b1.5 8w2 14b3 2w1",
    11: "4w1 10b2.5 14w2 13b1.5 6w1.5 12w2 8b1",
    12: "5b0 9w0 10w1.5 8w0.5 PAB 11b2 6b1.5",
    13: "6w2 14b2.5 4w1 11w2.5 2b1 7b2 5w0.5",
    14: "7b2 13w1.5 11b2 9b1 HPB 10w1 PAB",
}
# L'unico incontro di cui il documento da' le scacchiere: 11 contro 14, dalla
# parte di 11.
SCACCHIERE_DI_11_E_14 = (1, 0.5, 0.5, 0)
TOTALI = {1: (10, 17.5), 2: (10, 17), 3: (10, 16), 4: (10, 17), 5: (10, 18), 6: (7, 12.5), 7: (6, 11.5), 8: (7, 15), 9: (6, 14.5), 10: (5, 13), 11: (4, 11.5), 12: (2, 7.5), 13: (6, 11.5), 14: (4, 11.5)}


def _scacchiere(punti):
    """Quattro risultati che danno questi punti."""
    interi = int(punti)
    return ((1,) * interi + ((0.5,) if punti % 1 else ()) + (0,) * 4)[:4]


def torneo_di_held():
    torneo = torneo_a_squadre(2, 4, tipo=SVIZZERO, total_rounds=7)
    torneo.update(players=[], teams=[], rounds=[], bye_value=0.5, total_rounds=7)
    for numero in range(1, 15):
        giocatori = [{"id": f"H{numero}_{posto}", "first_name": "N", "last_name": f"H{numero}", "initial_elo": 2100.0 - 10 * numero, "results_history": [], "points": 0.0} for posto in range(1, 5)]
        squadre.aggiungi_la_squadra(torneo, f"Squadra {numero}", "", giocatori)["draw_number"] = numero
    torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}
    voci = {numero: riga.split() for numero, riga in TABELLONE.items()}
    for turno in range(7):
        coppie, punti = [], {}
        for numero, riga in voci.items():
            voce = riga[turno]
            if "w" in voce:
                altra, fatti = voce.split("w")
                coppie.append((f"S{numero}", f"S{altra}"))
                punti[len(coppie)] = SCACCHIERE_DI_11_E_14 if (numero, altra) == (11, "14") else _scacchiere(float(fatti))
                assert voci[int(altra)][turno] == f"{numero}b{4 - float(fatti):g}"
            elif voce == "+F":
                coppie.append((f"S{numero}", "S6"))
                punti[len(coppie)] = None
            elif voce == "PAB":
                coppie.append((f"S{numero}", None))
        nuovo = turno_a_squadre(torneo, turno + 1, coppie)
        torneo["rounds"].append(nuovo)
        torneo["current_round"] = turno + 1
        for incontro in nuovo["team_matches"]:
            if incontro["black_team_id"] is None:
                continue
            sue = punti[incontro["id"]]
            if sue is None:
                assegna_a_tavolino(torneo, nuovo, incontro, "1-F")
                continue
            for partita, fatti in zip(squadre.partite_dell_incontro(nuovo, incontro), sue, strict=True):
                bianco = fatti if partita["board"] % 2 else 1 - fatti
                scrivi_il_risultato(torneo, partita, {1: "1-0", 0.5: "1/2-1/2", 0: "0-1"}[bianco])
    return torneo


@pytest.fixture
def held(monkeypatch):
    """Il torneo di Held. Il bye da mezzo punto della 14 al turno 5, che in
    Tornello una squadra non puo' chiedere, si aggiunge al prospetto."""
    senza = modulo._prospetto_senza_aggiustare

    def col_mezzo_punto(torneo):
        p = senza(torneo)
        voce = next(v for v in p.voci["S14"] if v.turno == 5)
        assert voce.stato == modulo.ASSENTE
        voce.punti = {PUNTI_SQUADRA: 1.0, PUNTI_PARTITA: 2.0}
        p.totale["S14"][PUNTI_SQUADRA] += 1
        p.totale["S14"][PUNTI_PARTITA] += 2
        return p

    monkeypatch.setattr(modulo, "_prospetto_senza_aggiustare", col_mezzo_punto)
    return torneo_di_held()


def valori(torneo, chiave, **modificatori):
    """I valori di un criterio, dal numero della squadra."""
    return {int(chi[1:]): valore for chi, (valore, _ordine) in Criteri(torneo).di_tutte(chiave, modificatori).items()}


# Nel 2023 l'avversaria finta di un forfait aveva i punti della squadra, 10 e
# 17,5 per la 1; dal 2026 non piu' di quelli dell'avversaria prevista, la 6, 7
# e 12,5 (articolo 16.4.1). Cambia soltanto la squadra 1: qui il suo valore e'
# rifatto a mano, e accanto c'e' quello del documento.
ATTESI = [
    ("BH", {"score": "match"}, {1: 61, 2: 57, 3: 58, 4: 56, 5: 55, 6: 46, 7: 44, 8: 41, 9: 50, 10: 44, 11: 41, 12: 41, 13: 52, 14: 36}, 64),
    ("BH", {"score": "match", "cut1": True}, {1: 54, 2: 52, 3: 53, 4: 52, 5: 53, 6: 39, 7: 38, 8: 39, 9: 48, 10: 42, 11: 39, 12: 39, 13: 48, 14: 32}, 57),
    ("BH", {"score": "game"}, {1: 109, 2: 107.5, 3: 109.5, 4: 106, 5: 99, 6: 92, 7: 94.5, 8: 90, 9: 97.5, 10: 92, 11: 88, 12: 92, 13: 101, 14: 87}, 114),
    ("BH", {"score": "game", "cut1": True}, {1: 96.5, 2: 96, 3: 97, 4: 94.5, 5: 91.5, 6: 79.5, 7: 83, 8: 82.5, 9: 90, 10: 84.5, 11: 80.5, 12: 84.5, 13: 89.5, 14: 75.5}, 100.5),
    ("EMMSB", {}, {1: 82, 2: 74, 3: 76, 4: 72, 5: 70, 6: 32, 7: 33, 8: 30, 9: 26, 10: 19, 11: 16, 12: 6, 13: 30, 14: 19}, 88),
    ("EGMSB", {}, {1: 148, 2: 144, 3: 150, 4: 146, 5: 132, 6: 79.5, 7: 78.5, 8: 79, 9: 66.5, 10: 53, 11: 45, 12: 19, 13: 72, 14: 48}, 158),
    ("EMGSB", {}, {1: 146.5, 2: 131, 3: 128, 4: 130, 5: 125, 6: 73, 7: 68.5, 8: 77, 9: 83, 10: 72.5, 11: 61, 12: 33.5, 13: 73, 14: 58}, 158.5),
    ("EGGSB", {}, {1: 263, 2: 249.75, 3: 247.5, 4: 253.5, 5: 236, 6: 157.5, 7: 155, 8: 181.5, 9: 180, 10: 161.75, 11: 138.5, 12: 83.75, 13: 152.5, 14: 140.75}, 283),
    ("SSSC", {}, {1: 37.8, 2: 36, 3: 35.3, 4: 35.7, 5: 36.3, 6: 27.8, 7: 26.2, 8: 28.7, 9: 31.2, 10: 27.7, 11: 25.2, 12: 21.2, 13: 28.8, 14: 23.5}, 38.8),
]


class TestTorneoDiHeld:
    def test_i_punti(self, held):
        p = Criteri(held).p
        assert {int(chi[1:]): (t[PUNTI_SQUADRA], t[PUNTI_PARTITA]) for chi, t in p.totale.items()} == TOTALI
        # Il solo punteggio aggiustato e' quello della 7, che salta l'ultimo
        # turno: come una patta, 7 e 13,5.
        diversi = {chi: p.aggiustato[chi] for chi in p.totale if p.aggiustato[chi] != p.totale[chi]}
        assert diversi == {"S7": {PUNTI_SQUADRA: 7, PUNTI_PARTITA: 13.5}}

    @pytest.mark.parametrize(("chiave", "modificatori", "attesi", "nel_2023"), ATTESI, ids=[criteri_a_squadre.get_column_header(c, m) for c, m, _a, _v in ATTESI])
    def test_i_valori(self, held, monkeypatch, chiave, modificatori, attesi, nel_2023):
        assert {chi: round(v, 1 if chiave == "SSSC" else 2) for chi, v in valori(held, chiave, **modificatori).items()} == attesi
        # Senza il tetto del 2026 anche la 1 torna quella del documento.
        com_e = modulo._punteggio_dell_avversaria
        monkeypatch.setattr(modulo, "_punteggio_dell_avversaria", lambda p, chi, voce, u: p.totale[chi][u] if voce.stato == modulo.VINTO_A_FORFAIT else com_e(p, chi, voce, u))
        assert round(valori(held, chiave, **modificatori)[1], 1) == nel_2023

    def test_emmsb_cut_1(self, held):
        """Esercizio 38, per le squadre a 10 punti: alla 1 si toglie il
        contributo di una fra le avversarie da 7 punti, 14."""
        assert {chi: v for chi, v in valori(held, "EMMSB", cut1=True).items() if chi < 6} == {1: 82 - 14, 2: 64, 3: 66, 4: 64, 5: 66}

    @staticmethod
    def _ordine(torneo, numeri, variante="EDE"):
        return [[int(chi[1:]) for chi in parte] for parte in modulo.scontro_diretto_esteso(Criteri(torneo).p, [f"S{n}" for n in numeri], variante)]

    def test_scontro_diretto_esteso(self, held):
        """Esercizi da 42 a 45. Nell'ultimo la 1, la 2 e la 3 restano pari dopo
        i punti partita: il documento continua coi punti partita, 2, 1 e 3; il
        13.3.3 di oggi riparte dai punti squadra, e la 1 ha battuto tutte e
        due."""
        assert self._ordine(held, (11, 14)) == [[11, 14]]
        assert self._ordine(held, (8, 6)) == [[6], [8]]
        assert self._ordine(held, (7, 9, 13)) == [[7, 9, 13]]
        assert self._ordine(held, (5, 4, 3, 2, 1)) == [[4], [1], [2], [3], [5]]

    @pytest.mark.parametrize("variante", ["EDEBT", "EDEBB", "EDET", "EDEB"])
    def test_le_eliminatorie(self, held, variante):
        """Esercizi 46, 47 e 48: contano le scacchiere del solo incontro
        diretto."""
        assert self._ordine(held, (14, 11), variante) == [[11], [14]]
        # Fra due squadre che non si sono incontrate non decidono.
        assert self._ordine(held, (9, 13), variante) == [[9, 13]]

    def test_i_valori_delle_eliminatorie(self, held):
        p = Criteri(held).p
        della_11, della_14 = modulo.punti_per_scacchiera(p, "S11", "S14"), modulo.punti_per_scacchiera(p, "S14", "S11")
        assert (modulo._a_scacchiere("BC", della_11)[0], modulo._a_scacchiere("BC", della_14)[0]) == (3.5, 6.5)
        assert (modulo._a_scacchiere("BBE", della_11)[0], modulo._a_scacchiere("BBE", della_14)[0]) == (2, 1)

    def test_la_classifica_per_punti_partita(self, held):
        """Esercizio 34, coi punti partita primari."""
        held["team_settings"]["primary_score"] = "game"
        gruppi, _valori = classifica_a_squadre(held, [{"key": "MPvGP", "modifiers": {}}])
        assert [sorted(int(chi[1:]) for chi in gruppo) for gruppo in gruppi] == [[5], [1], [2, 4], [3], [8], [9], [10], [6], [7, 13], [11, 14], [12]]


# ---------------------------------------------------------------------------
# Una squadra di un giocatore solo e' un giocatore
# ---------------------------------------------------------------------------

ESITI = ["1-0"] * 5 + ["0-1"] * 4 + ["1/2-1/2"] * 4 + ["1-F", "F-1", "0-0F"]


def gemelli(caso, quante, turni, tipo=SVIZZERO, bye=0.5):
    """Lo stesso torneo a caso due volte: di squadre con una scacchiera, coi
    punti partita primari, e di giocatori."""
    a_squadre = torneo_a_squadre(2, 2, tipo=tipo, total_rounds=turni, impostate={"boards": 1, "primary_score": "game"})
    a_squadre.update(players=[], teams=[], rounds=[], bye_value=bye, total_rounds=turni)
    giocatori = {}
    for numero in range(1, quante + 1):
        chi = f"S{numero}"
        elo = float(caso.randint(1400, 2300))
        sua = {"id": f"G{numero}", "first_name": "N", "last_name": chi, "initial_elo": elo, "results_history": [], "points": 0.0}
        squadre.aggiungi_la_squadra(a_squadre, chi, "", [sua]).update(draw_number=numero, rating=int(elo))
        giocatori[chi] = {"id": chi, "first_name": "N", "last_name": chi, "initial_elo": elo, "draw_number": numero, "results_history": [], "points": 0.0, "withdrawn": False}
    a_squadre["players_dict"] = {p["id"]: p for p in a_squadre["players"]}
    individuale = {"name": "P", "total_rounds": turni, "current_round": turni, "players": list(giocatori.values()), "players_dict": giocatori, "rounds": [], "bye_value": bye}
    if tipo != SVIZZERO:
        individuale["tournament_type"] = tipo
    ritirate = set()
    for turno in range(1, turni + 1):
        if tipo != SVIZZERO:
            coppie = [(f"S{a}", b and f"S{b}") for a, b in calendario(quante, tipo)[turno - 1]]
        else:
            if turno > 2 and len(ritirate) < 2 and caso.random() < 0.4:
                ritirate.add(caso.choice(sorted(set(giocatori) - ritirate)))
            vive = sorted(set(giocatori) - ritirate)
            caso.shuffle(vive)
            coppie = [(vive[n], vive[n + 1] if n + 1 < len(vive) else None) for n in range(0, len(vive), 2)]
        nuovo = turno_a_squadre(a_squadre, turno, coppie)
        a_squadre["rounds"].append(nuovo)
        partite = []
        for incontro in nuovo["team_matches"]:
            prima, seconda = incontro["white_team_id"], incontro["black_team_id"]
            if seconda is None:
                giocatori[prima]["results_history"].append({"round": turno, "opponent_id": "BYE_PLAYER_ID", "color": None, "result": "BYE", "score": bye})
                partite.append({"round": turno, "white_player_id": prima, "black_player_id": None, "result": "BYE"})
                continue
            risultato = caso.choice(ESITI)
            scrivi_il_risultato(a_squadre, squadre.partite_dell_incontro(nuovo, incontro)[0], risultato)
            partite.append({"round": turno, "white_player_id": prima, "black_player_id": seconda, "result": risultato})
            for chi, contro, colore, punti in zip((prima, seconda), (seconda, prima), ("white", "black"), squadre.PUNTI_DEL_RISULTATO[risultato], strict=True):
                giocatori[chi]["results_history"].append({"round": turno, "opponent_id": contro, "color": colore, "result": risultato, "score": float(punti)})
        individuale["rounds"].append({"round": turno, "matches": partite})
    for g in giocatori.values():
        g["points"] = sum(v["score"] for v in g["results_history"])
    return a_squadre, individuale


@pytest.fixture
def una_scacchiera(monkeypatch):
    monkeypatch.setattr(squadre, "MINIMO_SCACCHIERE", 1)


# Restano fuori i criteri dove lo svizzero individuale segue un'altra regola:
# SB-C1, PS, STD, REP, AOB, DE e TPN (issue a parte).
NELLO_SVIZZERO = [("BH", {}), ("BH", {"cut1": True}), ("BH", {"cut2": True}), ("BH", {"median1": True}), ("BH", {"median2": True}), ("FB", {}), ("FB", {"cut1": True}), ("WIN", {}), ("WON", {}), ("BPG", {}), ("BWG", {}), ("ARO", {}), ("ARO", {"cut1": True}), ("PTP", {}), ("APPO", {}), ("RTNG", {})]
NEI_GIRONI = [("WIN", {}), ("WON", {}), ("BPG", {}), ("BWG", {}), ("PS", {}), ("PS", {"cut1": True}), ("REP", {}), ("STD", {}), ("TPN", {}), ("KS", {}), ("KS", {"limit": 0.5}), ("KS", {"limit": -1.0}), ("ARO", {}), ("PTP", {}), ("APPO", {}), ("RTNG", {})]


class TestComeUnGiocatore:
    @pytest.mark.parametrize("seme", range(12))
    def test_nello_svizzero(self, una_scacchiera, seme):
        from stats import compute_sonneborn_berger_generic, compute_tiebreak_value

        a_squadre, individuale = gemelli(random.Random(seme), 9, 6)
        criteri = Criteri(a_squadre)
        for chiave, modificatori in NELLO_SVIZZERO:
            attesi = {chi: compute_tiebreak_value(chi, individuale, chiave, modificatori) for chi in individuale["players_dict"]}
            assert {chi: v for chi, (v, _o) in criteri.di_tutte(chiave, modificatori).items()} == pytest.approx(attesi), (chiave, modificatori)
        assert {chi: v for chi, (v, _o) in criteri.di_tutte("EGGSB").items()} == pytest.approx({chi: compute_sonneborn_berger_generic(chi, individuale) for chi in individuale["players_dict"]})

    @pytest.mark.parametrize("tipo", [ANDATA, ANDATA_E_RITORNO])
    @pytest.mark.parametrize("quante", [5, 6, 7])
    @pytest.mark.parametrize("bye", [0.0, 0.5])
    def test_nei_gironi(self, una_scacchiera, quante, tipo, bye):
        """Con la classifica intera: scontro diretto e Sonneborn-Berger."""
        from spareggi_gironi import classifica_del_girone, valore_dello_spareggio

        a_squadre, individuale = gemelli(random.Random(quante), quante, len(calendario(quante, tipo)), tipo, bye)
        criteri = Criteri(a_squadre)
        for chiave, modificatori in NEI_GIRONI:
            attesi = {chi: valore_dello_spareggio(chi, individuale, chiave, modificatori) for chi in individuale["players_dict"]}
            assert {chi: v for chi, (v, _o) in criteri.di_tutte(chiave, modificatori).items()} == pytest.approx(attesi), (chiave, modificatori)
        catena = [("DE", "EDE", {}), ("SB", "EGGSB", {"cut1": True}), ("SB", "EGGSB", {}), ("KS", "KS", {})]
        suoi, valori_suoi = classifica_del_girone(individuale, [{"key": k, "modifiers": m} for k, _s, m in catena])
        miei, valori_miei = classifica_a_squadre(a_squadre, [{"key": k, "modifiers": m} for _s, k, m in catena])
        assert [sorted(gruppo) for gruppo in miei] == [sorted(g["id"] for g in gruppo) for gruppo in suoi]
        for chi, attesi in valori_suoi.items():
            assert valori_miei[chi] == pytest.approx(attesi)


# ---------------------------------------------------------------------------
# I casi a mano
# ---------------------------------------------------------------------------


def svizzero(quante, turni, tavoli=4, **impostate):
    torneo = torneo_a_squadre(quante, tavoli, tipo=SVIZZERO, total_rounds=turni, impostate=impostate)
    torneo["bye_value"] = 0.5
    for numero, s in enumerate(torneo["teams"], 1):
        s["draw_number"] = numero
    return torneo


def turno(torneo, coppie, punti):
    """Un turno giocato: per ogni coppia i punti della prima, scacchiera per
    scacchiera."""
    nuovo = turno_a_squadre(torneo, len(torneo["rounds"]) + 1, coppie)
    torneo["rounds"].append(nuovo)
    torneo["current_round"] = nuovo["round"]
    for incontro, sue in zip(nuovo["team_matches"], punti, strict=False):
        for partita, fatti in zip(squadre.partite_dell_incontro(nuovo, incontro), sue or (), strict=False):
            bianco = fatti if partita["board"] % 2 else 1 - fatti
            scrivi_il_risultato(torneo, partita, {1: "1-0", 0.5: "1/2-1/2", 0: "0-1"}[bianco])
    return nuovo


class TestScontroDiretto:
    def test_chi_resta_primo_comunque(self):
        """Articolo 6.3: fra tre pari la prima ha battuto le altre due, che non
        si sono incontrate: e' prima comunque finisse il loro incontro."""
        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1, 1, 1)])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [(1, 1, 0.5, 0), (1, 1, 1, 1)])
        p = Criteri(torneo).p
        assert modulo.scontro_diretto(p, ["S3", "S2", "S1"], PUNTI_SQUADRA) == [["S1"], ["S3", "S2"]]
        # Coi punti partita la 1 ha 5,5, ma la 3 ne ha 1,5 e puo' arrivarci.
        assert modulo.scontro_diretto(p, ["S3", "S2", "S1"], PUNTI_PARTITA) == [["S3", "S2", "S1"]]
        # Con un incontro pari il primo posto non e' sicuro.
        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 0, 0), (1, 1, 1, 1)])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [(1, 1, 0.5, 0), (1, 1, 1, 1)])
        assert len(modulo.scontro_diretto(Criteri(torneo).p, ["S3", "S2", "S1"], PUNTI_SQUADRA)) == 1

    def test_un_forfait_nello_svizzero_non_conta(self):
        torneo = svizzero(4, 3)
        nuovo = turno(torneo, [("S1", "S2"), ("S3", "S4")], [None, (1, 1, 0, 0)])
        assegna_a_tavolino(torneo, nuovo, nuovo["team_matches"][0], "1-F")
        for variante in ("EDE", "EDEBT"):
            assert modulo.scontro_diretto_esteso(Criteri(torneo).p, ["S1", "S2"], variante) == [["S1", "S2"]]

    def test_il_valore_e_quello_contro_i_pari(self):
        """Nella colonna, i punti contro chi era ancora pari; zero per chi non
        lo era con nessuna."""
        torneo = torneo_a_squadre(3, 4)
        for numero, s in enumerate(torneo["teams"], 1):
            s["draw_number"] = numero
        for coppia, punti in ((("S1", "S2"), (1, 1, 0.5, 0)), (("S2", "S3"), (1, 1, 1, 0)), (("S3", "S1"), (1, 1, 0, 0.5))):
            turno(torneo, [coppia], [punti])
        gruppi, valori_ = classifica_a_squadre(torneo, [{"key": "EDE", "modifiers": {}}])
        # Una vittoria per una, a 2: coi punti partita 2,5+1,5, 1,5+3 e 1+2,5.
        assert gruppi == [["S2"], ["S1"], ["S3"]] and valori_ == {"S1": [2.0], "S2": [2.0], "S3": [2.0]}


class TestScacchiere:
    def test_il_board_count_vuole_gli_stessi_punti_partita(self):
        """Articolo 12.1: fra due squadre con punti partita diversi non
        decide."""
        torneo = svizzero(4, 1)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(0, 1, 1, 1), (1, 1, 1, 1)])
        criterio = [{"key": "BC", "modifiers": {}}]
        assert classifica_a_squadre(torneo, criterio)[0][0] == ["S1", "S3"]
        torneo = svizzero(4, 1)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(0, 1, 1, 1), (1, 1, 1, 0)])
        gruppi, valori_ = classifica_a_squadre(torneo, criterio)
        # 2+3+4 contro 1+2+3: viene prima il piu' basso.
        assert gruppi[:2] == [["S3"], ["S1"]] and (valori_["S1"], valori_["S3"]) == ([9], [6])

    @pytest.mark.parametrize(("chiave", "prima"), [("TBR", "S1"), ("BBE", "S3")])
    def test_le_prime_e_le_ultime(self, chiave, prima):
        """Pari in prima scacchiera, decide la seconda; tutte meno l'ultima."""
        torneo = svizzero(4, 1)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 0, 1), (1, 0.5, 1, 0.5)])
        assert classifica_a_squadre(torneo, [{"key": chiave, "modifiers": {}}])[0][0] == [prima]

    def test_tavolino_e_bye(self):
        """L'incontro a tavolino vale i suoi punti e non quelli delle partite
        gia' giocate; col bye ogni scacchiera e' vinta, anche se il bye vale
        una patta."""
        torneo = svizzero(3, 2)
        nuovo = turno(torneo, [("S1", "S2"), ("S3", None)], [(0, 1)])
        assegna_a_tavolino(torneo, nuovo, nuovo["team_matches"][0], "1-F")
        p = Criteri(torneo).p
        assert [modulo.punti_per_scacchiera(p, chi) for chi in ("S1", "S2", "S3")] == [[1] * 4, [0] * 4, [1] * 4]


class TestIValori:
    def test_il_divisore_dell_sssc(self):
        """Con sei scacchiere e due turni il fattore sarebbe zero, 4 diviso 6:
        vale uno. E un divisore dell'arbitro prende il suo posto."""
        torneo = svizzero(4, 2, tavoli=6)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 1, 0, 0), (1,) * 6])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [(1, 1, 1, 1, 1, 1), (1,) * 6])
        # La 1: 10 punti partita, avversarie da 2 e 2.
        assert valori(torneo, "SSSC")[1] == 14
        assert valori(torneo, "SSSC", divisor=8)[1] == 10.5
        # 9 turni e 4 scacchiere: 18 diviso 4 fa 4.
        assert modulo.divisore_calcolato({**torneo, "total_rounds": 9, "team_settings": {"boards": 4}}) == 4

    def test_fore_buchholz_a_turno_da_giocare(self):
        """L'ultimo turno abbinato e non giocato conta come pari."""
        torneo = svizzero(4, 2)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 1), (1, 1, 1, 0)])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [None, None])
        # La 1: la 2 arriva a 1, la 3 a 3.
        assert valori(torneo, "FB")[1] == 4 and valori(torneo, "BH")[1] == 0
        assert valori(torneo, "SSSC", fore=True)[1] == 4 + 4 / 1
        assert valori(torneo, "AOB", fore=True)[1] == valori(torneo, "FB")[2] == 3 + 1

    def test_i_punti_squadra_3_1_0(self):
        """Una vittoria e una patta: WIN conta la vittoria, PS somma 3 e 4,
        STD fa uno e mezzo."""
        torneo = svizzero(4, 2, win_points=3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1, 1, 0)])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [(1, 1, 0, 0), (1, 1, 0, 0)])
        assert [valori(torneo, k)[1] for k in ("WIN", "WON", "PS", "STD", "BH")] == [1, 1, 7, 1.5, 5]
        assert valori(torneo, "PS", cut1=True)[1] == 4 and valori(torneo, "PS", score="game")[1] == 3 + 5
        # Il Nero e' della squadra nominata per seconda.
        assert [valori(torneo, "BPG")[n] for n in (1, 2, 3, 4)] == [0, 1, 1, 2]

    def test_le_performance(self):
        """La 2, da 1950, fa 3 punti su 4 contro 2000 e 1900: ARO 1950, 75%,
        193 in piu'. La performance perfetta: la somma delle probabilita' deve
        arrivare a 1,50 su 2."""
        torneo = svizzero(4, 2)
        for s, rating in zip(torneo["teams"], (2000, 1950, 1900, 1800), strict=True):
            s["rating"] = rating
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(0, 0, 1, 1), (1, 1, 1, 0)])
        turno(torneo, [("S2", "S3"), ("S1", "S4")], [(1, 1, 1, 0), (1, 1, 1, 0)])
        assert valori(torneo, "ARO")[2] == 1950 and valori(torneo, "TPR")[2] == 1950 + 193
        from stats import centesimi_della_tabella

        perfetta = valori(torneo, "PTP")[2]
        assert sum(centesimi_della_tabella(perfetta - r) for r in (2000, 1900)) >= 150 > sum(centesimi_della_tabella(perfetta - 1 - r) for r in (2000, 1900))
        # Coi punti partita 5 su 8, il 62,5%: la tabella ha 63 per cento.
        assert valori(torneo, "TPR", score="game")[2] == 1950 + 95
        assert valori(torneo, "APRO")[2] == round((valori(torneo, "TPR")[1] + valori(torneo, "TPR")[3]) / 2 + 0.01)
        assert valori(torneo, "ARO", cut1=True)[2] == 2000 and valori(torneo, "ARO", median1=True)[2] == 2000

    def test_il_rating_resta_quello_dei_numeri(self):
        """Un giocatore aggiunto a torneo iniziato non cambia il rating della
        squadra."""
        from tournament import registra_il_girone

        torneo = torneo_a_squadre(3, 2, 2)
        registra_il_girone(torneo, {"S1": 1, "S2": 2, "S3": 3})
        prima = valori(torneo, "RTNG")
        nuovo = {**copy.deepcopy(torneo["players"][0]), "id": "NUOVO", "initial_elo": 2800.0}
        squadre.cambia_i_giocatori(torneo, torneo["teams"][2], [*squadre.giocatori_della_squadra(torneo, torneo["teams"][2]), nuovo])
        assert valori(torneo, "RTNG") == prima and squadre.media_della_squadra(torneo, torneo["teams"][2]) > prima[3] + 100

    def test_le_penalita(self):
        """Una penalita' toglie punti alla squadra, e quindi anche al Buchholz
        di chi l'ha incontrata: e' il suo punteggio nella classifica."""
        torneo = svizzero(4, 2)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1, 1, 0)])
        turno(torneo, [("S1", "S3"), ("S2", "S4")], [(1, 1, 0, 0), (1, 1, 0, 0)])
        prima = valori(torneo, "BH")[1], valori(torneo, "PS")[2]
        squadre.aggiungi_la_penalita(torneo, "S2", 1, "match", "ritardo", 2)
        assert (valori(torneo, "BH")[1], valori(torneo, "PS")[2]) == (prima[0] - 1, prima[1] - 1)
        squadre.aggiungi_la_penalita(torneo, "S2", 0.5, "game", "telefono", 1)
        assert valori(torneo, "PS", score="game")[2] == (1 + 3) - 0.5 * 2

    def test_una_ritirata_nello_svizzero(self):
        """Ritirata dopo il primo turno, che ha vinto: i turni dopo sono bye
        chiesti e seguiti da niente, e per chi l'ha incontrata valgono una
        patta (16.3.2). A pari punti viene dopo le altre."""
        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1, 0, 0)])
        torneo["teams"][0]["withdrawn"] = True
        turno(torneo, [("S2", "S3"), ("S4", None)], [(1, 1, 0, 0)])
        p = Criteri(torneo).p
        assert p.totale["S1"][PUNTI_SQUADRA] == 2 and p.aggiustato["S1"] == {PUNTI_SQUADRA: 3, PUNTI_PARTITA: 5}
        assert valori(torneo, "BH")[2] == 3 + 2 and valori(torneo, "REP") == {1: 2, 2: 3, 3: 3, 4: 3}
        gruppi, _v = classifica_a_squadre(torneo, [])
        assert gruppi == [["S3", "S4"], ["S1"], ["S2"]]

    def test_un_incontro_in_corso_non_e_un_turno_saltato(self):
        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1)])
        assert valori(torneo, "REP") == dict.fromkeys(range(1, 5), 3)
        assert Criteri(torneo).p.voci["S3"] == []


class TestCatalogo:
    @pytest.mark.parametrize("tipo", [SVIZZERO, ANDATA])
    def test_ogni_criterio_ha_un_valore_e_un_testo(self, tipo):
        torneo = torneo_a_squadre(4, 4, tipo=tipo)
        nuovo = con_un_turno(torneo)
        gioca(torneo, nuovo, nuovo["team_matches"][0], ["1-0", "1-0", "1/2-1/2", "0-1"])
        chiavi = criteri_a_squadre.get_all_criteria_keys(tipo)
        assert len(chiavi) == len(set(chiavi)) == (32 if tipo == SVIZZERO else 29)
        for chiave in chiavi:
            gruppi, valori_ = classifica_a_squadre(torneo, [{"key": chiave, "modifiers": {}}])
            assert sorted(chi for g in gruppi for chi in g) == ["S1", "S2", "S3", "S4"]
            assert all(isinstance(v[0], (int, float)) for v in valori_.values()), chiave
            testo = criteri_a_squadre.get_criterion_explanation(chiave, {}, tipo)
            assert "giocatore " not in testo
            seconda = testo.splitlines()[1]
            assert seconda.endswith(chiave) if chiave != "MPvGP" else seconda == "Colonna nella classifica: PPar, o PSq se il punteggio primario sono i punti partita"
        # Trovato dalla revisione: su una barra da 40 celle, col numero
        # davanti, due nomi non devono sembrare lo stesso; e la virgola
        # separa altro.
        nomi = [criteri_a_squadre.get_criterion_display_name(k) for k in chiavi]
        assert len({nome[:36] for nome in nomi}) == len(nomi) and not any("," in nome for nome in nomi)

    def test_una_chiave_sconosciuta(self):
        torneo = torneo_a_squadre(4, 4)
        con_un_turno(torneo)
        for chiave in ("SB", "XYZ", ""):
            with pytest.raises(ValueError, match="sconosciuto"):
                classifica_a_squadre(torneo, [{"key": chiave}])
            assert not criteri_a_squadre.vale_per(chiave, ANDATA)

    def test_nomi_e_sigle(self):
        casi = [
            ("BH", {"score": "game", "cut1": True}, "Buchholz in punti partita [Cut-1]", "BH:GP-C1"),
            ("BH", {"score": "match"}, "Buchholz in punti squadra", "BH:MP"),
            ("KS", {"score": "game", "limit": 1.5}, "Sistema Koya in punti partita [limite 50% +1.5]", "KS:GP+1.5"),
            ("SSSC", {"fore": True, "divisor": 5}, "Punteggio e forza del calendario [Fore Buchholz, divisore 5]", "SSSC-F-K5"),
            ("TPN", {"reverse": True}, "Numero della squadra [al contrario]", "TPN-R"),
            ("EDE", {"cut1": True}, "Scontro diretto esteso", "EDE"),
        ]
        for chiave, modificatori, nome, sigla in casi:
            assert (criteri_a_squadre.get_criterion_display_name(chiave, modificatori), criteri_a_squadre.get_column_header(chiave, modificatori)) == (nome, sigla)
        assert criteri_a_squadre.intestazioni_delle_colonne([{"key": "EDE"}, {"key": "EGMSB"}, {"key": "EDE"}]) == ["EDE", "EGMSB", "EDE-2"]

    def test_una_catena_scritta_a_mano(self):
        """Restano le voci e i modificatori che valgono."""
        catena = [
            {"key": "BH", "modifiers": {"score": "game", "cut1": True, "limit": 2}},
            {"key": "SB"},
            "BH",
            {"modifiers": {}},
            {"key": "SSSC", "modifiers": {"divisor": 0, "fore": "si"}},
            {"key": "BH", "modifiers": {"score": "boh"}},
        ]
        attesa = [{"key": "BH", "modifiers": {"score": "game", "cut1": True}}, {"key": "SSSC", "modifiers": {}}, {"key": "BH", "modifiers": {}}]
        assert criteri_a_squadre.catena_valida(catena, SVIZZERO) == attesa
        predefinita = [{"key": k, "modifiers": {}} for k in ("MPvGP", "EDE", "EMGSB")]
        assert criteri_a_squadre.catena_valida(catena, ANDATA) == criteri_a_squadre.catena_valida(None, SVIZZERO) == predefinita
        json.dumps(attesa)

    def test_una_catena_svuotata_resta_vuota(self):
        """Trovato dalla revisione: tornavano i tre criteri di partenza. A
        pari punteggio primario la posizione e' la stessa."""
        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 1), (1, 1, 1, 0)])
        torneo["tiebreaks"] = []
        assert criteri_a_squadre.catena_valida([], SVIZZERO) == []
        assert [(r.squadra["id"], r.posizione, r.valori) for r in squadre.classifica_delle_squadre(torneo)] == [("S1", 1, {}), ("S3", 1, {}), ("S2", 3, {}), ("S4", 3, {})]

    def test_ogni_taglio_dice_che_cosa_toglie(self):
        """Trovato dalla revisione: per l'ARO e per i progressivi la
        spiegazione parlava dei punti dell'avversaria."""

        def riga(chiave, taglio, tipo=SVIZZERO):
            return next(r for r in criteri_a_squadre.get_criterion_explanation(chiave, {}, tipo).splitlines() if f"• {taglio} " in r)

        assert "Toglie il rating più basso fra le avversarie" in riga("ARO", "Cut-1") and "i due più alti" in riga("ARO", "Median-2")
        assert "Toglie il punteggio dopo il primo turno" in riga("PS", "Cut-1", ANDATA)
        assert "ha saltato un turno per scelta" in riga("EMGSB", "Cut-1") and "saltato" not in riga("EMGSB", "Cut-1", ANDATA)


class TestTrovatiDallaRevisione:
    def test_fore_buchholz_con_una_ritirata_e_nessun_bye(self):
        """Chi non e' nell'ultimo turno lo salta anche prima che si giochi: il
        valore non cambia quando gli incontri finiscono pari."""
        torneo = svizzero(5, 2)
        turno(torneo, [("S1", "S2"), ("S3", "S5"), ("S4", None)], [(1, 1, 1, 1), (1, 1, 1, 0)])
        torneo["teams"][4]["withdrawn"] = True
        nuovo = turno(torneo, [("S1", "S3"), ("S2", "S4")], [None, None])
        prima = valori(torneo, "FB")
        # La 3: la 1 arriva a 3; la 5, ferma a zero, ha la patta del turno
        # saltato, che per lei e' l'ultimo.
        assert prima[3] == 3 + 1
        for incontro in nuovo["team_matches"]:
            gioca(torneo, nuovo, incontro, ["1/2-1/2"] * 4)
        assert valori(torneo, "FB") == prima == valori(torneo, "BH")

    def test_il_secondo_taglio_non_dipende_dall_ordine(self):
        """Articolo 16.5.1: se il meno significativo viene gia' da un turno
        saltato per scelta, i due valori sono lo stesso, e si toglie quello."""
        from stats import taglia_i_contributi

        saltati, giocati = [(5, 0, True), (1, 0, True)], [(3, 6, False), (2, 4, False)]
        for contributi in (saltati + giocati, saltati[::-1] + giocati):
            assert sorted(taglia_i_contributi(contributi, 2)) == [(3, 6, False), (5, 0, True)]

    def test_la_performance_al_mezzo_centesimo(self, monkeypatch):
        """11,5 punti su 20 sono il 57,5%, e in binario 57,49999: la tabella
        vuole 58, che vale 57 punti in piu'."""
        from types import SimpleNamespace

        voci = [SimpleNamespace(contro="S2", punti={PUNTI_PARTITA: punti}) for punti in (2.5, 2.5, 2.5, 2, 2)]
        monkeypatch.setattr(modulo, "_giocati", lambda _p, _chi: voci)
        monkeypatch.setattr(modulo, "_rating", lambda _p, _chi: 2000)
        assert modulo._performance(SimpleNamespace(vittoria={PUNTI_PARTITA: 4}), "S1", PUNTI_PARTITA) == 2057

    def test_fuori_classifica_non_ci_sono_spareggi(self, monkeypatch):
        """Una squadra fuori classifica ha n.d., e RIT si traduce."""
        import builtins

        import report_squadre
        from finalizzazione_squadre import assegna_le_posizioni_finali

        torneo = svizzero(5, 4)
        torneo["tournament_type"] = ANDATA
        for giro in calendario(5):
            turno(torneo, [(f"S{a}", None if b is None else f"S{b}") for a, b in giro], [])
        squadre.ritira_la_squadra(torneo, "S5")
        torneo["tiebreaks"] = [{"key": k, "modifiers": {}} for k in ("BC", "RTNG")]

        def traduci(testo):
            return "WDN" if testo == "RIT" else testo

        monkeypatch.setattr(builtins, "_", traduci, raising=False)
        monkeypatch.setattr(report_squadre, "_", traduci, raising=False)
        nome = torneo["teams"][4]["name"]
        riga = next(r for r in report_squadre._tabella_delle_squadre(torneo) if nome in r)
        assert riga.startswith(f"WDN   5 {nome}") and riga.count("n.d.") == 2
        assegna_le_posizioni_finali(torneo)
        assert torneo["teams"][4]["final_tiebreaks"] == {"BC": None, "RTNG": None}

    @pytest.mark.parametrize("seme", range(6))
    def test_un_torneo_concluso_tiene_l_ordine(self, seme):
        """Anche fra due ritirate, che non hanno una posizione."""
        from finalizzazione_squadre import assegna_le_posizioni_finali

        caso = random.Random(seme)
        torneo = svizzero(6, 5)
        torneo["tournament_type"] = ANDATA
        for giro in calendario(6):
            turno(torneo, [(f"S{a}", f"S{b}") for a, b in giro], [])
        for nuovo in torneo["rounds"]:
            for incontro in nuovo["team_matches"]:
                gioca(torneo, nuovo, incontro, [caso.choice(["1-0", "0-1", "1/2-1/2"]) for _tavolo in range(4)])
        for chi in caso.sample(["S1", "S2", "S3", "S4", "S5", "S6"], 3):
            squadre.squadra(torneo, chi)["withdrawn"] = True
        prima = [r.squadra["id"] for r in squadre.classifica_delle_squadre(torneo)]
        assegna_le_posizioni_finali(torneo)
        torneo["concluded"] = True
        assert [r.squadra["id"] for r in squadre.classifica_delle_squadre(torneo)] == prima


class TestFinestra:
    """La configurazione degli spareggi di un torneo a squadre."""

    @pytest.fixture
    def finestra(self, app_grafica, monkeypatch):
        import wx

        from gui.dialogs import tiebreak_config_dialog

        monkeypatch.setattr(tiebreak_config_dialog, "play_sound", lambda *a, **k: True)
        aperte = []

        def apri(torneo, *chiavi):
            """La finestra coi criteri dati, e il primo scelto."""
            if chiavi:
                torneo["tiebreaks"] = [{"key": k, "modifiers": {}} for k in chiavi]
            dialogo = tiebreak_config_dialog.TiebreakConfigDialog(None, torneo)
            aperte.append(dialogo)
            dialogo.menu = []

            def apri_menu(menu):
                voci = {menu.GetLabelText(v.GetId()): v for v in menu.GetMenuItems()}
                dialogo.menu.append([(nome, v.IsEnabled()) for nome, v in voci.items()])
                scelta = next(v for nome, v in voci.items() if nome.startswith(dialogo.scelta))
                dialogo.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, scelta.GetId()))

            dialogo.PopupMenu = apri_menu
            dialogo.list_applied.SetSelection(0)
            return dialogo

        yield apri
        for dialogo in aperte:
            dialogo.Destroy()
        wx.SafeYield()

    @staticmethod
    def _scegli(dialogo, voce):
        dialogo.scelta = voce
        dialogo.on_show_modifiers()
        assert dialogo.list_applied.GetSelection() == 0
        return dialogo.list_applied.GetString(0), dialogo.applied_entries[0]["modifiers"]

    @pytest.mark.parametrize(("tipo", "quanti"), [(SVIZZERO, 32), (ANDATA, 29)])
    def test_i_criteri_offerti(self, finestra, tipo, quanti):
        dialogo = finestra(torneo_a_squadre(4, 4, tipo=tipo))
        assert dialogo.list_available.GetCount() == quanti
        assert dialogo.list_applied.GetStrings() == ["1. Punteggio secondario", "2. Scontro diretto esteso", "3. Sonneborn-Berger EMGSB: punti squadra per punti partita"]
        assert "Buchholz" in dialogo.list_available.GetStrings() if tipo == SVIZZERO else "Sistema Koya" in dialogo.list_available.GetStrings()

    def test_il_punteggio_e_i_tagli(self, finestra):
        """Il punteggio si sceglie fra tre voci; di tagli ne vale uno."""
        torneo = torneo_a_squadre(4, 4, tipo=SVIZZERO)
        dialogo = finestra(torneo, "BH")
        assert self._scegli(dialogo, "Punti partita") == ("1. Buchholz in punti partita", {"score": "game"})
        assert self._scegli(dialogo, "Cut-1") == ("1. Buchholz in punti partita [Cut-1]", {"score": "game", "cut1": True})
        assert self._scegli(dialogo, "Median-2") == ("1. Buchholz in punti partita [Median-2]", {"score": "game", "median2": True})
        assert self._scegli(dialogo, "Punteggio primario") == ("1. Buchholz [Median-2]", {"median2": True})
        assert self._scegli(dialogo, "Median-2") == ("1. Buchholz", {})
        assert [nome for nome, _accesa in dialogo.menu[1]] == ["Punteggio primario - disattivo", "Punti squadra - disattivo", "Punti partita - attivo", "Cut-1 - disattivo", "Cut-2 - disattivo", "Median-1 - disattivo", "Median-2 - disattivo"]
        assert "BH" in dialogo.text_expl.GetValue() and "Punteggio (quello primario)" in dialogo.text_expl.GetValue()

    def test_il_divisore(self, finestra):
        """Con 5 turni e 4 scacchiere il calcolato e' 2: il torneo non lo
        scrive, e sotto uno non si va."""
        dialogo = finestra(torneo_a_squadre(4, 4, tipo=SVIZZERO), "SSSC")
        assert self._scegli(dialogo, "Abbassa") == ("1. Punteggio e forza del calendario [divisore 1]", {"divisor": 1})
        assert self._scegli(dialogo, "Alza")[1] == {}
        assert self._scegli(dialogo, "Alza")[1] == {"divisor": 3}
        assert self._scegli(dialogo, "Riporta")[1] == {}
        assert self._scegli(dialogo, "Fore")[1] == {"fore": True}
        assert dialogo.menu[1][:3] == [("Alza il divisore di uno, ora 1", True), ("Abbassa il divisore di uno, ora 1", False), ("Riporta il divisore a quello calcolato, 2", True)]

    def test_la_conferma_arriva_alla_classifica(self, finestra):
        from reports import get_standings_text

        torneo = svizzero(4, 3)
        turno(torneo, [("S1", "S2"), ("S3", "S4")], [(1, 1, 1, 0), (1, 1, 1, 0)])
        dialogo = finestra(torneo, "BH", "EDE")
        self._scegli(dialogo, "Punti partita")
        dialogo.EndModal = lambda esito: None
        dialogo.on_ok(None)
        righe = get_standings_text(torneo).splitlines()
        assert "Criteri di Spareggio: Buchholz in punti partita; Scontro diretto esteso" in righe
        assert next(r for r in righe if r.startswith("Pos Num"))[40:].split() == ["PSq", "PPar", "BH:GP", "EDE"]
        assert [r[40:].split() for r in righe if r[4:7].strip() in ("1", "2") and r[8:12].strip()] == [["2", "3", "1", "0"], ["0", "1", "3", "0"]]
