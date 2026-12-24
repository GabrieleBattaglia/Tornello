"""Gli spareggi di uno svizzero individuale secondo il C.07 della FIDE, in
vigore dal 1 marzo 2026 (issue 102, 105 e 109): ogni criterio con un torneo
piccolo e il risultato calcolato a mano sugli articoli, lo scontro diretto
confrontato con tutti gli esiti possibili degli incontri che mancano, e la
classifica scritta."""

import itertools
import random
from types import SimpleNamespace

import pytest

import stats
from spareggi_svizzero import classifica_dello_svizzero, divisi, scontro_diretto, separa

PUNTI = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5), "1-F": (1.0, 0.0), "F-1": (0.0, 1.0), "0-0F": (0.0, 0.0)}


def _svizzero(chi, turni, elo=None, ritirati="", in_tutto=None, bye=0.5, da_giocare=()):
    """Un torneo coi giocatori di chi, una lettera ciascuno. Ogni turno e' una
    stringa di partite, "AB 1-0, C bye"; un * al posto del risultato e' una
    partita ancora da giocare."""
    giocatori = {
        lettera: {
            "id": lettera,
            "first_name": "Nome",
            "last_name": "Cognome" + lettera,
            "initial_elo": float((elo or {}).get(lettera, 1500 - numero)),
            "points": 0.0,
            "results_history": [],
            "withdrawn": lettera in ritirati,
        }
        for numero, lettera in enumerate(chi)
    }

    def segna(turno, lettera, avversario, colore, risultato, punti):
        giocatori[lettera]["results_history"].append({"round": turno, "opponent_id": avversario, "color": colore, "result": risultato, "score": punti})
        giocatori[lettera]["points"] += punti

    rounds = []
    for numero, turno in enumerate(turni, 1):
        partite = []
        for partita in filter(None, turno.split(", ")):
            coppia, risultato = partita.split()
            if risultato == "bye":
                partite.append({"white_player_id": coppia, "black_player_id": None, "result": "BYE"})
                segna(numero, coppia, "BYE_PLAYER_ID", None, "BYE", bye)
                continue
            bianco, nero = coppia
            partite.append({"white_player_id": bianco, "black_player_id": nero, "result": None if risultato == "*" else risultato})
            if risultato != "*":
                segna(numero, bianco, nero, "white", risultato, PUNTI[risultato][0])
                segna(numero, nero, bianco, "black", risultato, PUNTI[risultato][1])
        rounds.append({"round": numero, "matches": partite})
    return {
        "name": "Svizzero",
        "total_rounds": in_tutto or len(turni),
        "current_round": len(turni),
        "bye_value": bye,
        "players": list(giocatori.values()),
        "players_dict": giocatori,
        "rounds": rounds,
    }


def _classifica(torneo, *criteri):
    """I gruppi di pari, come stringhe di lettere in ordine alfabetico, e i
    valori di ogni giocatore."""
    gruppi, valori = classifica_dello_svizzero(torneo, [{"key": c, "modifiers": {}} if isinstance(c, str) else c for c in criteri])
    return ["".join(sorted(g["id"] for g in gruppo)) for gruppo in gruppi], valori


def _valore(torneo, chi, chiave, **modificatori):
    return stats.compute_tiebreak_value(chi, torneo, chiave, modificatori)


class TestScontroDiretto:
    def test_i_forfait_non_contano(self):
        """Articolo 6.1.1: A ha battuto B a forfait e ha perso con C."""
        torneo = _svizzero("ABC", ["AB 1-F", "CA 1-0", "BC 1-0"], elo={"A": 1800})
        gruppi, valori = _classifica(torneo, "DE")
        assert {chi: valore for chi, (valore,) in valori.items()} == {"A": 0.0, "B": 1.0, "C": 1.0}
        # Fra A e B manca una partita: C ha un punto come B, e non e' da solo.
        assert gruppi == ["ABC"]
        assert _valore(torneo, "A", "DE") == 0.0

    def test_si_applica_a_chi_e_ancora_pari(self):
        """Articolo 4.2. A, B e C hanno due punti, e fra loro un giro: 1 a
        testa. WIN prima mette C sotto, che ha due patte, e fra A e B decide
        la partita, vinta da B."""
        torneo = _svizzero(
            "ABCDEF",
            ["AC 1-0, BD 0-1", "CB 1-0, AE 1-0", "BA 1-0, CD 1/2-1/2", "BE 1-0, CF 1/2-1/2, AF 0-1"],
        )
        punti = {g["id"]: g["points"] for g in torneo["players"]}
        assert (punti["A"], punti["B"], punti["C"]) == (2.0, 2.0, 2.0)
        assert [g for g in _classifica(torneo, "DE")[0] if "A" in g] == ["ABC"]
        gruppi, valori = _classifica(torneo, "WIN", "DE")
        assert [g for g in gruppi if set(g) <= set("ABC")] == ["B", "A", "C"]
        # Fra i soli A e B; C, che non e' piu' pari con nessuno, ha zero.
        assert [valori[chi][1] for chi in "ABC"] == [0.0, 1.0, 0.0]

    def test_si_riapplica_a_chi_resta_pari(self):
        """Articolo 6.2. Fra loro A ha 2,5 punti, B e C 1,5, D 0,5; B e C
        restano pari, e decide la loro partita, vinta da C."""
        torneo = _svizzero("ABCD", ["AB 1/2-1/2, CD 1/2-1/2", "AC 1-0, BD 1-0", "AD 1-0, CB 1-0"])
        for giocatore in torneo["players"]:
            giocatore["points"] = 3.0
        gruppi, valori = _classifica(torneo, "DE")
        assert {chi: valore for chi, (valore,) in valori.items()} == {"A": 2.5, "B": 1.5, "C": 1.5, "D": 0.5}
        assert gruppi == ["A", "C", "B", "D"]

    def test_primo_qualunque_sia_l_esito_di_chi_manca(self):
        """Articolo 6.3. A ha battuto B, C e D. A B, C e D manca soltanto la
        partita C-D; B ha perso con tutti. A e' primo; C e D hanno un punto, e
        chi vincesse fra loro ne avrebbe due: restano pari, con B, che non si
        puo' mettere terzo se il secondo non c'e'."""
        torneo = _svizzero("ABCD", ["AB 1-0", "AC 1-0", "AD 1-0", "CB 1-0", "DB 1-0"])
        for giocatore in torneo["players"]:
            giocatore["points"] = 3.0
        assert _classifica(torneo, "DE")[0] == ["A", "BCD"]

    def test_la_media_di_due_partite(self):
        """Articolo 6.1.2: chi si e' incontrato due volte conta la media."""
        torneo = _svizzero("AB", ["AB 1-0", "BA 1/2-1/2"])
        for giocatore in torneo["players"]:
            giocatore["points"] = 1.0
        gruppi, valori = _classifica(torneo, "DE")
        assert (gruppi, valori) == (["A", "B"], {"A": [0.75], "B": [0.25]})

    def test_i_ritirati_contano_ma_vanno_in_fondo(self):
        torneo = _svizzero("ABC", ["CA 1-0", "AB 1/2-1/2", "CB 1-0"], ritirati="C")
        for giocatore in torneo["players"]:
            giocatore["points"] = 1.0
        gruppi, valori = _classifica(torneo, "DE")
        assert gruppi == ["AB", "C"]
        assert valori["C"] == [2.0]

    def test_ogni_esito_degli_incontri_che_mancano(self):
        """L'articolo 6.3 alla lettera, su gruppi a caso: chi e' primo da solo
        in tutti gli esiti possibili, e cosi' via per il secondo."""
        caso = random.Random(102)
        divisi_dal_6_3 = 0
        for _volta in range(400):
            gruppo = "ABCDE"[: caso.randint(2, 5)]
            coppie = list(itertools.combinations(gruppo, 2))
            giocate = {coppia: caso.choice((0.0, 0.5, 1.0)) for coppia in coppie if caso.random() < 0.7}
            fra_loro = {chi: {} for chi in gruppo}
            for (a, b), punti in giocate.items():
                fra_loro[a][b], fra_loro[b][a] = punti, 1 - punti
            mancano = [coppia for coppia in coppie if coppia not in giocate]
            if not mancano:
                continue
            scenari = []
            for esiti in itertools.product((0.0, 0.5, 1.0), repeat=len(mancano)):
                punti = {chi: sum(fra_loro[chi].values()) for chi in gruppo}
                for (a, b), esito in zip(mancano, esiti, strict=True):
                    punti[a] += esito
                    punti[b] += 1 - esito
                scenari.append(divisi(gruppo, punti))
            attesi = []
            for posto in range(len(gruppo)):
                primi = {tuple(s[posto]) if len(s) > posto and all(len(g) == 1 for g in s[:posto]) else None for s in scenari}
                if len(primi) != 1 or None in primi or len(next(iter(primi))) != 1:
                    break
                attesi.append(list(next(iter(primi))))
            resto = [chi for chi in gruppo if [chi] not in attesi]
            ottenuti = separa(list(gruppo), fra_loro, 1.0)
            assert ottenuti == attesi + ([resto] if resto else []), (giocate, mancano)
            divisi_dal_6_3 += bool(attesi)
        assert divisi_dal_6_3 > 30

    def test_in_un_girone_in_corso_non_si_separa_nessuno(self):
        """Il 6.3 vale soltanto nello svizzero: vittoria e' None."""
        fra_loro = {"A": {"B": 2.0, "C": 2.0}, "B": {"A": 0.0}, "C": {"A": 0.0}}
        assert separa(["A", "B", "C"], fra_loro, None) == [["A", "B", "C"]]
        assert separa(["A", "B", "C"], fra_loro, 2.0) == [["A"], ["B", "C"]]

    def test_i_punti_sono_quelli_del_gruppo(self):
        torneo = _svizzero("ABC", ["AB 1-0", "AC 1-0"])
        storici = {g["id"]: g["results_history"] for g in torneo["players"]}
        assert scontro_diretto(["B", "C"], storici) == ([["B", "C"]], {"B": 0, "C": 0})


class TestCriteri:
    def test_rep_toglie_soltanto_i_turni_scelti(self):
        """Articolo 7.6. A vince a forfait e perde: 3 turni su 3, col bye. B
        perde a forfait: 2. D si e' ritirato dopo il primo turno: 1."""
        torneo = _svizzero("ABCD", ["AB 1-F, CD 1-0", "CA 1-0, B bye", "A bye, CB 1-0"], ritirati="D")
        assert {chi: _valore(torneo, chi, "REP") for chi in "ABCD"} == {"A": 3, "B": 2, "C": 3, "D": 1}

    def test_rep_a_torneo_in_corso(self):
        """I turni ancora da fare contano come quelli fatti."""
        torneo = _svizzero("AB", ["AB 1-F"], in_tutto=5)
        assert (_valore(torneo, "A", "REP"), _valore(torneo, "B", "REP")) == (5, 4)

    def test_progressivi_cut_1(self):
        """Articolo 14.1.1: coi punteggi 1, 1, 2 esce il primo, e resta 3."""
        torneo = _svizzero("AB", ["AB 1-0", "BA 1-0", "AB 1-0"])
        assert (_valore(torneo, "A", "PS"), _valore(torneo, "A", "PS", cut1=True)) == (4.0, 3.0)

    def test_progressivi_coi_turni_saltati(self):
        """Articolo 7.5, "at the end of each round": anche quelli dopo il
        ritiro. A ha 1 punto alla fine di ognuno dei tre turni."""
        torneo = _svizzero("ABC", ["AB 1-0", "BC 1-0", "BC 1-0"], ritirati="A")
        assert _valore(torneo, "A", "PS") == 3.0

    @pytest.mark.parametrize(("bye", "valore"), [(1.0, 2.5), (0.5, 2.0), (0.0, 1.5)])
    def test_punti_standard_col_bye(self, bye, valore):
        """Articolo 7.7: vittoria, patta, e il bye secondo i suoi punti."""
        torneo = _svizzero("AB", ["AB 1-0", "AB 1/2-1/2", "A bye"], bye=bye)
        assert _valore(torneo, "A", "STD") == valore

    def test_sonneborn_berger_cut_1(self):
        """Articolo 14.1.1: esce il prodotto dell'avversario con meno punti, e
        non il prodotto piu' basso, che e' zero. A ha battuto B, che ha mezzo
        punto, e C, che ne ha uno, e ha perso con D."""
        torneo = _svizzero("ABCD", ["AB 1-0, CD 1/2-1/2", "AC 1-0, DB 1-0", "DA 1-0, BC 1/2-1/2"])
        assert (_valore(torneo, "A", "SB"), _valore(torneo, "A", "SB", cut1=True)) == (1.5, 1.0)

    def test_numero_di_sorteggio_dal_piu_basso(self):
        """Articolo 7.8. A, il numero 1, viene prima di B e di C."""
        from reports import chiave_della_classifica

        torneo = _svizzero("CAB", ["AB 1/2-1/2"], elo={"A": 1900, "B": 1800, "C": 1700})
        torneo["players_dict"]["C"]["points"] = 0.5
        for criteri in ([{"key": "TPN", "modifiers": {}}], [{"key": "DE", "modifiers": {}}, {"key": "TPN", "modifiers": {}}]):
            assert "".join(g["id"] for g in sorted(torneo["players"], key=chiave_della_classifica(torneo, criteri))) == "ABC"

    def test_media_dei_buchholz_senza_arrotondare(self):
        """Articolo 8.2. Gli avversari di A hanno Buchholz 1, 1 e 2."""
        torneo = _svizzero("ABCD", ["AB 1/2-1/2", "AC 1/2-1/2", "DA 1/2-1/2"])
        attesa = sum(stats.compute_buchholz(chi, torneo) for chi in "BCD") / 3
        assert _valore(torneo, "A", "AOB") == attesa
        assert attesa != round(attesa)

    def test_fore_buchholz_a_turno_da_giocare(self):
        """Articolo 8.3: l'ultimo turno come patte, giocato o no. Da giocare,
        A ha incontrato B, che con la patta arriva a 0,5, e incontra C, che
        arriva a 1,5: 2 in tutto, lo stesso di quando si e' giocato."""
        prima = _svizzero("ABCD", ["AB 1-0, CD 1-0", "AC *, BD *"])
        dopo = _svizzero("ABCD", ["AB 1-0, CD 1-0", "AC 0-1, BD 1-0"])
        for chi, valore in {"A": 2.0, "B": 2.0, "C": 2.0, "D": 2.0}.items():
            assert (_valore(prima, chi, "FB"), _valore(dopo, chi, "FB")) == (valore, valore)
        # Il torneo vero non cambia.
        assert [len(g["results_history"]) for g in prima["players"]] == [1, 1, 1, 1]

    def test_fore_buchholz_con_un_bye_e_una_ritirata(self):
        """Il bye dell'ultimo turno resta un bye, e chi si e' ritirato vale
        come se pattasse i turni saltati (16.3)."""
        prima = _svizzero("ABCDE", ["AB 1-0, CD 1-0, E bye", "AC *, B bye"], ritirati="DE")
        dopo = _svizzero("ABCDE", ["AB 1-0, CD 1-0, E bye", "AC 1-0, B bye"], ritirati="DE")
        for chi in "ABC":
            assert _valore(prima, chi, "FB") == _valore(dopo, chi, "FB")
        # C ha incontrato D, che vale 0,5, e incontra A, che pattando ha 1,5.
        assert _valore(prima, "C", "FB") == 2.0

    def test_performance_con_la_media_a_meta(self):
        """Articoli 10.1 e 10.2: prima l'ARO arrotondata, 1501, poi la
        differenza. La colonna Perf e' la stessa."""
        torneo = _svizzero("ABC", ["AB 1/2-1/2", "AC 1/2-1/2"], elo={"A": 1600, "B": 1500, "C": 1501})
        assert (_valore(torneo, "A", "ARO"), _valore(torneo, "A", "TPR")) == (1501, 1501)
        assert stats.calculate_performance_rating(torneo["players_dict"]["A"], torneo["players_dict"]) == 1501

    def test_performance_a_meta_con_una_differenza_dispari(self):
        """1 punto su 2 contro 1500 e 1501 da' 0; 1 su 1 e una patta il 75%,
        +193: 1501 e 193 fanno 1694, che round dava gia'."""
        for ultimo, attesa in (("AC 0-1", 1501), ("AC 1/2-1/2", 1694)):
            torneo = _svizzero("ABC", ["AB 1-0", ultimo], elo={"A": 1600, "B": 1500, "C": 1501})
            assert _valore(torneo, "A", "TPR") == attesa

    @pytest.mark.parametrize(
        ("esiti", "differenza"),
        [
            (("1/2-1/2", "0-1", "0-1", "0-1"), -322),
            (("1-0", "1/2-1/2", "0-1", "0-1"), -87),
            (("1-0", "1-0", "1/2-1/2", "0-1"), 95),
            (("1-0", "1-0", "1-0", "1/2-1/2"), 336),
        ],
    )
    def test_la_percentuale_a_meta_sale(self, esiti, differenza):
        """B.01, articolo 1.4.9 (issue 112): il 12,5, il 37,5, il 62,5 e
        l'87,5% valgono 13, 38, 63 e 88 nella tabella dell'8.1.1 del B.02."""
        torneo = _svizzero("ABCDE", [f"A{chi} {esito}" for chi, esito in zip("BCDE", esiti, strict=True)], elo=dict.fromkeys("ABCDE", 1600))
        assert _valore(torneo, "A", "TPR") == 1600 + differenza
        assert stats.calculate_performance_rating(torneo["players_dict"]["A"], torneo["players_dict"]) == 1600 + differenza


class TestClassificaScritta:
    @pytest.fixture
    def torneo(self):
        """Quattro pari con 1,5 punti: scontri diretti e forfait."""
        torneo = _svizzero("ABCD", ["AB 1-0, CD 1-F", "BC 1-0, DA 1-0", "AC 1/2-1/2, BD 1/2-1/2"], elo={"A": 1700, "B": 1600, "C": 1500, "D": 1400})
        assert [g["points"] for g in torneo["players"]] == [1.5] * 4
        return torneo

    def test_le_colonne_e_l_ordine(self, torneo):
        """Il DE scritto e' quello della classifica, i punti standard hanno i
        mezzi, e la media dei Buchholz due decimali."""
        from reports import get_standings_text

        torneo["tiebreaks"] = [{"key": chiave, "modifiers": {}} for chiave in ("WIN", "DE", "STD", "AOB", "TPN", "DE")]
        righe = get_standings_text(torneo, players_db={}).splitlines()
        testata = next(i for i, riga in enumerate(righe) if riga.startswith("Pos."))
        assert "WIN    DE   STD    AOB  TPN  DE-2" in righe[testata]
        colonne = {riga.split("Cognome")[1][0]: riga.split("] ")[1].split()[:7] for riga in righe[testata + 1 : testata + 5]}
        # Fra loro manca C-D, finita a forfait: A e B hanno 1,5, C e D mezzo
        # punto e 1,5, e nessuno e' primo da solo.
        assert colonne["A"] == ["1.5", "1", "1.50", "1.5", "4.50", "1", "0.00"]
        assert colonne["C"] == ["1.5", "1", "0.50", "1.5", colonne["C"][4], "3", "0.00"]
        assert [riga.split("Cognome")[1][0] for riga in righe[testata + 1 : testata + 5]] == list("ABCD")
        assert [g["display_rank"] for g in torneo["players"]] == [1, 2, 3, 4]

    def test_un_torneo_concluso_rilegge_i_valori_salvati(self, torneo):
        """Anche il secondo scontro diretto; senza le posizioni, che un DE
        non dice, si calcolano con le regole di oggi."""
        from reports import get_standings_text, spareggi_per_gruppi

        torneo["tiebreaks"] = [{"key": "DE", "modifiers": {}}, {"key": "TPN", "modifiers": {}}, {"key": "DE", "modifiers": {}}]
        for giocatore, valori in zip(torneo["players"], spareggi_per_gruppi(torneo, torneo["tiebreaks"]).values(), strict=True):
            giocatore.update(final_tiebreaks={**valori, "DE": 9.0, "DE-2": 7.0}, performance_rating=1500, elo_change=0)
        torneo["concluded"] = True
        testo = get_standings_text(torneo, players_db={})
        assert testo.count(" 9.00    ") == 4
        assert testo.count(" 7.00") == 4
        assert "n.d." not in testo

    def test_un_concluso_di_prima_con_una_colonna_sola(self, torneo):
        """Fino alla 12.0.0 un criterio che tornava uguale si salvava una
        volta sola: il suo valore vale per tutte e due le colonne. Senza
        nessun valore salvato c'e' la riga che lo spiega."""
        from reports import get_standings_text

        torneo["tiebreaks"] = [{"key": chiave, "modifiers": {}} for chiave in ("DE", "SB", "DE", "SB")]
        torneo["concluded"] = True
        for posto, giocatore in enumerate(torneo["players"], 1):
            giocatore.update(final_rank=posto, final_tiebreaks={"DE": 9.0, "SB": 7.5}, performance_rating=1500, elo_change=0)
        testo = get_standings_text(torneo, players_db={})
        assert testo.count(" 9.00    7.50  9.00    7.50") == 4 and "n.d." not in testo
        for giocatore in torneo["players"]:
            del giocatore["final_tiebreaks"]
        testo = get_standings_text(torneo, players_db={})
        assert testo.count("n.d.    n.d.  n.d.    n.d.") == 4 and "non erano salvati" in testo

    @pytest.mark.parametrize("criteri", [("SB", "WIN"), ("DE", "SB", "WIN")])
    def test_il_sonneborn_berger_ha_i_quarti_di_punto(self, torneo, criteri):
        """Due decimali, con e senza lo scontro diretto, in corso e a torneo
        concluso (issue 113)."""
        from reports import get_standings_text, spareggi_per_gruppi, valori_degli_spareggi

        torneo["tiebreaks"] = [{"key": chiave, "modifiers": {}} for chiave in criteri]
        dove = criteri.index("SB") + 1

        def colonne():
            righe = get_standings_text(torneo, players_db={}).splitlines()
            testata = next(i for i, riga in enumerate(righe) if riga.startswith("Pos."))
            fine = righe[testata].index("SB") + 2
            for riga in righe[testata + 1 : testata + 5]:
                # Il valore finisce sotto la fine della sua intestazione.
                assert riga[fine - 1].isdigit() and riga[fine] == " "
            return {riga.split("Cognome")[1][0]: riga.split("] ")[1].split()[dove] for riga in righe[testata + 1 : testata + 5]}

        # A ha battuto B e pattato con C, che hanno 1,5 punti: 1,5 e 0,75.
        attesi = colonne()
        assert attesi["A"] == "2.25"
        assert attesi == {g["id"]: f"{_valore(torneo, g['id'], 'SB'):.2f}" for g in torneo["players"]}
        dei_gruppi = spareggi_per_gruppi(torneo, torneo["tiebreaks"]) if "DE" in criteri else None
        for posto, giocatore in enumerate(torneo["players"], 1):
            salvati = dei_gruppi[giocatore["id"]] if dei_gruppi else valori_degli_spareggi(giocatore, torneo)
            giocatore.update(final_rank=posto, final_tiebreaks=salvati, performance_rating=1500, elo_change=0)
        torneo["concluded"] = True
        assert colonne() == attesi

    def test_una_voce_senza_criterio_non_conta(self, torneo):
        """In un file scritto a mano, accanto a uno scontro diretto."""
        from reports import criteri_di_spareggio, get_standings_text

        torneo["tiebreaks"] = [{"key": "DE", "modifiers": {}}, {"modifiers": {}}, {"key": "", "modifiers": {}}, {"key": "WIN"}]
        assert [c["key"] for c in criteri_di_spareggio(torneo)] == ["DE", "WIN"]
        righe = get_standings_text(torneo, players_db={}).splitlines()
        assert next(riga for riga in righe if riga.startswith("Pos.")).split("Punti")[1].split()[:2] == ["DE", "WIN"]
        # In mezzo ai criteri un nome del formato vecchio resta dov'e'.
        torneo["tiebreaks"] = [{"key": "WIN"}, {"modifiers": {}}, "aro"]
        assert criteri_di_spareggio(torneo) == [{"key": "WIN"}, "aro"]

    def test_la_media_dei_buchholz_sopra_cento(self):
        from reports import _larghezza_di_colonna, _valore_di_colonna

        for valore in (4.5, 45.25, 242.06):
            assert len(_valore_di_colonna("AOB", "AOB", valore)) == _larghezza_di_colonna("AOB", "AOB")
        assert _valore_di_colonna("DE", "DE", 0.75) == " 0.75"

    def test_dalla_chiave_e_dai_gruppi_lo_stesso_ordine(self):
        """Senza lo scontro diretto la classifica per gruppi e quella con una
        chiave per giocatore danno lo stesso ordine, su tornei a caso."""
        from reports import _chiave_della_classifica

        caso = random.Random(42)
        chiavi = ["WIN", "WON", "BPG", "PS", "REP", "STD", "TPN", "BH", "FB", "SB", "AOB", "ARO", "TPR", "RTNG"]
        for _volta in range(40):
            chi = "ABCDEFGH"[: caso.randint(4, 8)]
            turni = []
            for _turno in range(4):
                sparsi = caso.sample(chi, len(chi))
                partite = [f"{a}{b} {caso.choice(list(PUNTI))}" for a, b in zip(sparsi[::2], sparsi[1::2], strict=False)]
                turni.append(", ".join(partite + ([f"{sparsi[-1]} bye"] if len(chi) % 2 else [])))
            torneo = _svizzero(chi, turni, ritirati=caso.choice(["", chi[0]]))
            criteri = [{"key": chiave, "modifiers": {}} for chiave in caso.sample(chiavi, 3)]
            gruppi, _valori = classifica_dello_svizzero(torneo, criteri)
            con_la_chiave = itertools.groupby(
                sorted(torneo["players"], key=lambda g, t=torneo, c=criteri: _chiave_della_classifica(g, t, c)),
                key=lambda g, t=torneo, c=criteri: _chiave_della_classifica(g, t, c),
            )
            assert [{g["id"] for g in gruppo} for gruppo in gruppi] == [{g["id"] for g in gruppo} for _chiave, gruppo in con_la_chiave]


class TestUnTaglioSolo:
    def test_in_corso_resta_quello_usato(self):
        """Fino alla 12.0.0 la finestra permetteva di accenderne due, e il
        conto usava il primo."""
        from reports import criteri_di_spareggio

        torneo = {"tiebreaks": [{"key": "BH", "modifiers": {"median1": True, "cut1": True}}, {"key": "ARO"}]}
        assert criteri_di_spareggio(torneo) == [{"key": "BH", "modifiers": {"cut1": True}}, {"key": "ARO"}]
        # Un torneo concluso ha le colonne coi nomi di allora.
        assert criteri_di_spareggio({**torneo, "concluded": True}) == torneo["tiebreaks"]
        assert torneo["tiebreaks"][0]["modifiers"] == {"median1": True, "cut1": True}

    def test_nella_finestra_uno_spegne_l_altro(self, monkeypatch):
        from gui.dialogs import tiebreak_config_dialog as modulo

        def niente(*_a, **_k):
            return None

        lista = SimpleNamespace(GetSelection=lambda: 0, SetSelection=niente)
        finestra = SimpleNamespace(a_squadre=False, torneo=None, list_applied=lista, populate_applied=niente, update_explanation=niente)
        finestra.applied_entries = [{"key": "BH", "modifiers": {"cut1": True}}]
        monkeypatch.setattr(modulo, "play_sound", niente)
        modulo.TiebreakConfigDialog.on_toggle_modifier(finestra, None, "median1")
        assert finestra.applied_entries == [{"key": "BH", "modifiers": {"median1": True}}]
