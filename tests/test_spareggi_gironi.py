"""Gli spareggi e la classifica dei gironi all'italiana (issue 92): ogni
criterio con un girone piccolo e il risultato calcolato a mano sul C.07, i
pari a gruppi, i forfait, l'andata e ritorno, e la finestra che offre i soli
criteri della tipologia."""

import pytest

import gironi
from spareggi_gironi import classifica_del_girone, scontro_diretto, valore_dello_spareggio

PUNTI = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5), "1-F": (1.0, 0.0), "F-1": (0.0, 1.0), "0-0F": (0.0, 0.0)}


def _girone(chi, partite, tipologia=gironi.ANDATA, riposi=None, riposo=0.0, ritirati=()):
    """Un torneo coi giocatori di chi, una lettera ciascuno, e le partite
    scritte "AB 1-0", bianco e nero e risultato, una per turno."""
    giocatori = {
        lettera: {
            "id": lettera,
            "first_name": "Nome",
            "last_name": "Cognome" + lettera,
            "initial_elo": 1500.0 + 100 * numero,
            "draw_number": numero,
            "points": 0.0,
            "results_history": [],
            "withdrawn": lettera in ritirati,
        }
        for numero, lettera in enumerate(chi, 1)
    }

    def segna(turno, lettera, avversario, colore, risultato, punti):
        voce = {"round": turno, "opponent_id": avversario, "color": colore, "result": risultato, "score": punti}
        giocatori[lettera]["results_history"].append(voce)
        giocatori[lettera]["points"] += punti

    for turno, partita in enumerate(partite, 1):
        (bianco, nero), risultato = partita.split()
        punti_bianco, punti_nero = PUNTI[risultato]
        segna(turno, bianco, nero, "white", risultato, punti_bianco)
        segna(turno, nero, bianco, "black", risultato, punti_nero)
    for lettera in riposi or "":
        segna(len(partite) + 1, lettera, "BYE_PLAYER_ID", None, "BYE", riposo)
    return {
        "name": "Girone",
        "tournament_type": tipologia,
        "bye_value": riposo,
        "total_rounds": gironi.turni_del_girone(len(chi), tipologia),
        "current_round": 1,
        "players": list(giocatori.values()),
        "players_dict": giocatori,
        "rounds": [],
    }


def _nei_turni(torneo, turni):
    """Le partite di _girone, che sono una per turno, spostate nei turni
    dati."""
    for giocatore in torneo["players"]:
        for voce in giocatore["results_history"]:
            voce["round"] = turni[voce["round"] - 1]


def _criteri(*chiavi):
    return [{"key": c, "modifiers": {}} if isinstance(c, str) else {"key": c[0], "modifiers": c[1]} for c in chiavi]


def _ordine(torneo, *chiavi):
    """La classifica come si legge: AB C=D vuol dire A, B, e C e D pari."""
    gruppi, _valori = classifica_del_girone(torneo, _criteri(*chiavi))
    return " ".join("=".join(g["id"] for g in gruppo) for gruppo in gruppi)


def _valori(torneo, chiave, **modificatori):
    return "".join(f"{g['id']}{valore_dello_spareggio(g['id'], torneo, chiave, modificatori):g} " for g in torneo["players"]).strip()


# Sei giocatori. A, B, C e D hanno 3 punti, E 2,5 e F mezzo. Fra i quattro
# pari A ha battuto B e pattato con C e D, B ha battuto C e D, e C ha pattato
# con D: nello scontro diretto A e B fanno 2 punti, C e D uno.
QUATTRO_PARI = [
    "AB 1-0", "CA 1/2-1/2", "AD 1/2-1/2", "BC 1-0", "DB 0-1", "CD 1/2-1/2",
    "AE 0-1", "FA 0-1", "EB 1-0", "BF 1-0",
    "CE 1-0", "FC 0-1", "ED 0-1", "DF 1-0", "EF 1/2-1/2",
]  # fmt: skip


@pytest.fixture
def quattro_pari():
    return _girone("ABCDEF", QUATTRO_PARI)


class TestScontroDiretto:
    def test_chi_resta_pari_si_confronta_di_nuovo(self, quattro_pari):
        """Articolo 6.2: A e B restano pari a 2, e fra loro decide la loro
        partita; C e D hanno pattato, e restano pari."""
        assert _ordine(quattro_pari, "DE") == "A B C=D E F"
        assert _valori(quattro_pari, "DE") == "A2 B2 C1 D1 E0 F0"

    def test_si_applica_ai_soli_ancora_pari(self, quattro_pari):
        """Articolo 4.2: dopo le vittorie, tre per B e due per gli altri, lo
        scontro diretto e' fra A, C e D, che hanno pattato tutte le partite; B
        non e' piu' pari con nessuno."""
        criteri = _criteri("WIN", "DE")
        gruppi, valori = classifica_del_girone(quattro_pari, criteri)
        assert ["".join(g["id"] for g in gruppo) for gruppo in gruppi] == ["B", "ACD", "E", "F"]
        assert {chi: v for chi, v in valori.items() if chi in "ABCD"} == {"A": [2, 1.0], "B": [3, 0.0], "C": [2, 1.0], "D": [2, 1.0]}

    def test_il_giro_a_tre_non_si_scioglie(self):
        """A batte B, B batte C, C batte A, e tutti battono D."""
        torneo = _girone("ABCD", ["AB 1-0", "BC 1-0", "CA 1-0", "AD 1-0", "DB 0-1", "CD 1-0"])
        assert _ordine(torneo, "DE", "WIN", "SB", "KS") == "A=B=C D"

    def test_si_puo_usare_due_volte(self):
        """Nel giro a tre di prima il primo scontro diretto non scioglie
        niente; le vittorie col nero separano B, e il secondo e' fra i soli A
        e C, dove C ha battuto A (articolo 4.3, tipo A)."""
        torneo = _girone("ABCD", ["AB 1-0", "BC 1-0", "CA 1-0", "AD 1-0", "DB 0-1", "CD 1-0"])
        assert _ordine(torneo, "DE", "BWG") == "B A=C D"
        assert _ordine(torneo, "DE", "BWG", "DE") == "B C A D"
        _gruppi, valori = classifica_del_girone(torneo, _criteri("DE", "BWG", "DE"))
        assert valori == {"A": [1.0, 0, 0.0], "B": [1.0, 1, 0.0], "C": [1.0, 0, 1.0], "D": [0.0, 0, 0.0]}

    def test_finche_manca_un_incontro_non_separa_nessuno(self):
        """A girone in corso A ha battuto B, e C non ha ancora incontrato
        nessuno dei due: i tre hanno un punto, e decide il criterio dopo."""
        torneo = _girone("ABCDE", ["AB 1-0", "BD 1-0", "CE 1-0"])
        assert _ordine(torneo, "DE") == "A=B=C D=E"
        assert _ordine(torneo, "DE", "TPN") == "A B C D E"
        assert scontro_diretto(torneo["players"][:3])[1] == {"A": 1.0, "B": 0.0, "C": 0.0}

    def test_i_forfait_contano_come_partite(self):
        """Articolo 15.2."""
        torneo = _girone("ABC", ["AB F-1", "CA 0-1", "BC 0-1"])
        assert _valori(torneo, "DE") == "A1 B1 C1"
        torneo = _girone("ABCD", ["AB F-1", "CA 0-1", "BC 0-1", "AD 1-0", "BD 1-0", "CD 1/2-1/2"])
        assert _ordine(torneo, "DE") == "B A C D"

    def test_nell_andata_e_ritorno_vale_la_media(self):
        """Articolo 6.1.2: A ha vinto l'andata e pattato il ritorno, e la media
        e' 0,75 a 0,25."""
        torneo = _girone("ABC", ["AB 1-0", "BA 1/2-1/2", "AC 0-1", "CA 1/2-1/2", "BC 1-0", "CB 1/2-1/2"], gironi.ANDATA_E_RITORNO)
        assert [g["points"] for g in torneo["players"]] == [2.0, 2.0, 2.0]
        assert _valori(torneo, "DE") == "A1 B1 C1"
        torneo["players"].pop()
        assert _valori(torneo, "DE") == "A0.75 B0.25"

    def test_un_ritirato_viene_dopo_i_pari_ma_le_sue_partite_contano(self):
        """C.05, 6.6: chi si ritira dopo la meta' delle partite resta in
        classifica coi suoi risultati. Nel giro a tre di prima C ha perso con
        B e ha battuto A, ritirato: B e C restano pari, e A e' dopo di loro."""
        torneo = _girone("ABCD", ["AB 1-0", "BC 1-0", "CA 1-0", "AD 1-0", "DB 0-1", "CD 1-0"], ritirati="A")
        assert _ordine(torneo, "DE") == "B=C A D"
        assert _valori(torneo, "DE") == "A1 B1 C1 D0"

    def test_quattro_pari_con_un_ritirato(self):
        """Trovato dalla rilettura: A si ritira prima dell'ultima, che C vince
        a forfait, e tutti hanno 1,5 punti in tutti i criteri. Senza le
        partite di A lo scontro diretto metteva B, D e C in fila."""
        torneo = _girone("ABCD", ["AD 1/2-1/2", "BC 1/2-1/2", "DC 1-0", "AB 1-0", "BD 1-0", "CA 1-F"], ritirati="A")
        assert [g["points"] for g in torneo["players"]] == [1.5] * 4
        assert _ordine(torneo, "DE", "WIN", "SB", "KS") == "B=C=D A"

    def test_un_ritirato_primo_nello_spareggio_resta_dopo(self):
        """A e B hanno 1,5 punti, e A, ritirato, ha battuto B."""
        torneo = _girone("ABCD", ["AB 1-0", "AC 1/2-1/2", "AD 0-1", "BC 1/2-1/2", "BD 1-0", "CD 1-0"], ritirati="A")
        assert _ordine(torneo, "DE") == "C B A D"
        assert _valori(torneo, "DE") == "A1 B0 C0 D0"


class TestGliAltriCriteri:
    def test_vittorie_sonneborn_berger_e_koya(self, quattro_pari):
        """SB, articolo 9.1: per A, 3 di B, 1,5 di C, 1,5 di D e 0,5 di F. KS,
        articolo 9.2: la meta' dei 5 punti possibili e' 2,5, e conta anche E."""
        assert _valori(quattro_pari, "WIN") == "A2 B3 C2 D2 E2 F0"
        assert _valori(quattro_pari, "SB") == "A6.5 B6.5 C6 D6 E6.25 F1.25"
        assert _valori(quattro_pari, "KS") == "A2 B2 C2 D2 E2 F0.5"

    def test_il_limite_del_koya(self, quattro_pari):
        """Articolo 14.5: a mezzo punto in piu' E resta fuori; a due e mezzo
        in meno contano tutti, e il Koya e' il punteggio."""
        assert _valori(quattro_pari, "KS", limit=0.5) == "A2 B2 C1 D1 E2 F0"
        assert _valori(quattro_pari, "KS", limit=-2.5) == "A3 B3 C3 D3 E2.5 F0.5"

    def test_il_massimo_dei_punti_comprende_il_riposo(self):
        from spareggi_gironi import punti_possibili

        torneo = _girone("ABCDE", [], riposo=0.5)
        assert punti_possibili(torneo) == 4.5
        torneo["tournament_type"] = gironi.ANDATA_E_RITORNO
        assert punti_possibili(torneo) == 9.0
        assert punti_possibili(_girone("ABCD", [], riposo=0.5)) == 3.0

    def test_sonneborn_berger_cut_1(self):
        """Articolo 14.1.1: si toglie il contributo dell'avversario con meno
        punti, e fra C e D, che ne hanno mezzo tutti e due, il piu' basso, la
        patta con C."""
        torneo = _girone("ABCD", ["AB 0-1", "AC 1/2-1/2", "AD 1-0", "BC 1-0", "BD 1/2-1/2", "CD 0-0F"])
        assert [g["points"] for g in torneo["players"]] == [1.5, 2.5, 0.5, 0.5]
        assert valore_dello_spareggio("A", torneo, "SB") == 0.75
        assert valore_dello_spareggio("A", torneo, "SB", {"cut1": True}) == 0.5

    def test_un_avversario_incontrato_due_volte_conta_due_volte(self):
        """Articolo 4.4, per il Sonneborn-Berger, il Koya e l'ARO."""
        torneo = _girone("ABC", ["AB 1-0", "BA 0-1", "AC 1-0", "CA 1-0", "BC 1-0", "CB 0-1"], gironi.ANDATA_E_RITORNO)
        assert [g["points"] for g in torneo["players"]] == [3.0, 2.0, 1.0]
        assert _valori(torneo, "SB") == "A5 B2 C3"
        assert _valori(torneo, "KS") == "A2 B0 C1"
        assert valore_dello_spareggio("C", torneo, "ARO") == 1650

    def test_i_forfait_nei_criteri_sul_rendimento(self):
        """Articolo 15.2: la vittoria a forfait e' una partita, la sconfitta
        no. A vince a forfait col nero contro B, B vince sul campo col nero
        contro C, e A e C non si presentano."""
        torneo = _girone("ABC", ["BA F-1", "CB 0-1", "AC 0-0F"], riposi="ABC", riposo=0.5)
        assert _valori(torneo, "WIN") == "A1 B1 C0"
        assert _valori(torneo, "WON") == "A1 B1 C0"
        assert _valori(torneo, "BPG") == "A1 B1 C0"
        assert _valori(torneo, "BWG") == "A1 B1 C0"
        assert _valori(torneo, "REP") == "A2 B2 C2"
        assert _valori(torneo, "STD") == "A1.5 B1.5 C0.5"

    def test_nei_criteri_dal_rating_nessun_forfait(self):
        torneo = _girone("ABC", ["BA F-1", "CB 0-1", "AC 1-0"])
        assert valore_dello_spareggio("A", torneo, "ARO") == 1800
        assert valore_dello_spareggio("B", torneo, "ARO") == 1800

    def test_le_medie_delle_performance_sono_quelle_dello_svizzero(self, quattro_pari):
        """La classifica le calcola in un altro modo, per fare presto, ma il
        numero e' lo stesso; un forfait resta fuori."""
        from stats import compute_appo, compute_apro

        torneo = _girone("ABCDEF", [*QUATTRO_PARI[:-1], "EF 1-F"])
        for girone in (quattro_pari, torneo):
            _gruppi, valori = classifica_del_girone(girone, _criteri("APRO", "APPO"))
            assert valori == {chi: [compute_apro(chi, girone), compute_appo(chi, girone)] for chi in "ABCDEF"}
            assert all(apro and appo for apro, appo in valori.values())

    def test_il_numero_di_sorteggio_dal_piu_basso(self):
        torneo = _girone("ABC", ["AB 1/2-1/2", "BC 1/2-1/2", "CA 1/2-1/2"])
        for giocatore, numero in zip(torneo["players"], (3, 1, 2), strict=True):
            giocatore["draw_number"] = numero
        assert _ordine(torneo, "TPN") == "B C A"

    def test_i_punteggi_progressivi_vanno_per_turno(self):
        """Con i risultati registrati in ordine sparso: A ha 1, 1,5 e 1,5."""
        torneo = _girone("ABCD", ["AB 1-0", "AC 1/2-1/2", "DA 1-0"])
        torneo["players"][0]["results_history"].reverse()
        assert valore_dello_spareggio("A", torneo, "PS") == 4.0

    def test_i_progressivi_col_cut_1(self):
        """Esce il solo punteggio dopo il primo turno, articolo 14.1.1."""
        torneo = _girone("ABCD", ["AD 1-0", "BC 1-0", "DC 0-1", "AB 0-1", "BD 0-1", "CA 1-0"])
        _nei_turni(torneo, (1, 1, 2, 2, 3, 3))
        assert _valori(torneo, "PS") == "A3 B5 C3 D1"
        assert _valori(torneo, "PS", cut1=True) == "A2 B4 C3 D1"
        assert _ordine(torneo, ("PS", {"cut1": True})) == "B C A D"

    def test_i_progressivi_con_una_partita_rinviata(self):
        """Il turno senza la partita ha il punteggio che il giocatore aveva:
        A fa 1, 1 e 1,5, C 0,5, 1 e 1,5."""
        torneo = _girone("ABCD", ["AD 1-0", "BC 1/2-1/2", "DC 1/2-1/2", "BD 1/2-1/2", "CA 1/2-1/2"])
        _nei_turni(torneo, (1, 1, 2, 3, 3))
        assert _valori(torneo, "PS") == "A3.5 B2 C3 D1.5"
        assert _valori(torneo, "PS", cut1=True) == "A2.5 B1.5 C2.5 D1.5"

    def test_il_numero_di_sorteggio_scritto_a_mano(self):
        """Un numero scritto come testo vale come numero; chi non ce l'ha
        viene dopo gli altri."""
        torneo = _girone("ABCD", ["AB 1/2-1/2", "CD 1/2-1/2"])
        for giocatore, numero in zip(torneo["players"], ("3", None, 2, "1"), strict=True):
            giocatore["draw_number"] = numero
        assert _ordine(torneo, "TPN") == "D C A B"


class TestClassificaScritta:
    def test_posizioni_colonne_e_sistema(self, quattro_pari):
        """Le colonne predefinite dei gironi, con i quarti di punto scritti
        interi e ogni valore sotto il suo titolo."""
        from reports import get_standings_text

        quattro_pari["current_round"] = 5
        righe = get_standings_text(quattro_pari, players_db={}).splitlines()
        assert "Sistema di Abbinamento: italiana di andata, con le tabelle di Berger" in righe
        assert "Criteri di Spareggio: Incontro Diretto, Numero di Vittorie, Sonneborn-Berger, Sistema Koya" in righe
        titoli = next(r for r in righe if r.startswith("Pos."))
        assert titoli.split()[-6:] == ["WIN", "SB", "KS", "Perf", "Elo", "Var."]
        tabella = righe[righe.index(titoli) + 1 :][:6]
        assert [r.split()[0] for r in tabella] == ["1", "2", "3", "3", "5", "6"]
        fine = titoli.index("Perf")
        assert [r[titoli.index("Punti") + 5 : fine].split() for r in tabella[:3]] == [
            ["2.00", "2", "6.50", "2.0"],
            ["2.00", "3", "6.50", "2.0"],
            ["1.00", "2", "6.00", "2.0"],
        ]
        for titolo in ("DE", "WIN", "SB", "KS"):
            colonna = titoli.index(f" {titolo} ") + len(titolo)
            assert all(r[colonna] != " " and r[colonna + 1] == " " for r in tabella), titolo

    def test_lo_stesso_criterio_due_volte_ha_due_colonne(self, quattro_pari):
        from reports import get_standings_text, spareggi_per_gruppi

        quattro_pari["tiebreaks"] = _criteri("DE", "WIN", "DE", ("KS", {"limit": 0.5}))
        quattro_pari["current_round"] = 5
        assert " DE-2 KS+0.5 " in get_standings_text(quattro_pari, players_db={})
        assert list(spareggi_per_gruppi(quattro_pari, quattro_pari["tiebreaks"])["A"]) == ["DE", "WIN", "DE-2", "KS+0.5"]

    def test_il_buchholz_non_entra_in_un_girone(self, quattro_pari):
        """La nota dell'articolo 8: un file scritto a mano puo' averlo."""
        from reports import criteri_di_spareggio

        quattro_pari["tiebreaks"] = _criteri("BH", "FB", "AOB", "SB")
        assert criteri_di_spareggio(quattro_pari) == _criteri("SB")

    @pytest.mark.parametrize(
        ("scritti", "attesi"),
        [
            ([{"key": "DE"}, "aro"], ["DE"]),
            ([{"key": "DE"}, {"modifiers": {}}], ["DE"]),
            ([{"modifiers": {}}, {"key": ""}], ["DE", "WIN", "SB", "KS"]),
            (["points", "withdrawn"], ["DE", "WIN", "SB", "KS"]),
            (["boh"], ["DE", "WIN", "SB", "KS"]),
            ([{"key": "BH", "modifiers": {}}], ["DE", "WIN", "SB", "KS"]),
            (["aro"], ["ARO"]),
            ([], []),
        ],
        ids=str,
    )
    def test_i_criteri_scritti_a_mano(self, quattro_pari, scritti, attesi):
        """La classifica esce lo stesso, coi criteri che si capiscono."""
        from reports import criteri_di_spareggio, get_standings_text

        quattro_pari["tiebreaks"] = scritti
        assert [c["key"] for c in criteri_di_spareggio(quattro_pari)] == attesi
        assert "CognomeA" in get_standings_text(quattro_pari, players_db={})

    def test_un_valore_che_manca_in_un_girone_resta_nd(self, quattro_pari):
        """I gironi salvano da sempre anche la seconda colonna: se manca, non
        si prende il valore della prima, che puo' essere un altro."""
        from reports import get_standings_text

        quattro_pari["tiebreaks"] = [{"key": chiave, "modifiers": {}} for chiave in ("DE", "SB", "DE")]
        quattro_pari["concluded"] = True
        for posto, giocatore in enumerate(quattro_pari["players"], 1):
            giocatore.update(final_rank=posto, final_tiebreaks={"DE": 9.0, "SB": 7.5}, performance_rating=1500, elo_change=0)
        testo = get_standings_text(quattro_pari, players_db={})
        assert testo.count(" 9.00    7.50  n.d.") == len(quattro_pari["players"])
        assert "non erano salvati" in testo

    @pytest.mark.parametrize("criteri", [("DE", "WIN", "SB", "KS"), ("DE",), ("TPN",), ("DE", "SB", "DE")])
    def test_un_girone_concluso_senza_posizioni(self, quattro_pari, criteri):
        """Un file a cui manca final_rank ritrova le posizioni della
        finalizzazione, anche col TPN, che sale, e con lo scontro diretto
        riapplicato."""
        from reports import get_standings_text, spareggi_per_gruppi

        quattro_pari["tiebreaks"] = _criteri(*criteri)
        attese, posto = {}, 1
        for gruppo in classifica_del_girone(quattro_pari, _criteri(*criteri))[0]:
            attese |= {g["last_name"]: str(posto) for g in gruppo}
            posto += len(gruppo)
        salvati = spareggi_per_gruppi(quattro_pari, quattro_pari["tiebreaks"])
        for giocatore in quattro_pari["players"]:
            giocatore["final_tiebreaks"] = salvati[giocatore["id"]]
        quattro_pari["concluded"] = True
        righe = get_standings_text(quattro_pari, final=True, players_db={}).splitlines()
        trovate = {nome: r.split()[0] for r in righe for nome in attese if f" {nome}, " in r}
        assert trovate == attese

    def test_cento_giocatori_in_poco_tempo(self):
        """La classifica si rifa' a ogni salvataggio."""
        import time

        chi = [chr(200 + n) for n in range(100)]
        partite = [f"{chi[b - 1]}{chi[n - 1]} {'1-0' if (b * n) % 3 else '1/2-1/2'}" for turno in gironi.calendario(100) for b, n in turno]
        torneo = _girone(chi, partite)
        inizio = time.perf_counter()
        gruppi, _valori_dei_criteri = classifica_del_girone(torneo, _criteri("DE", "WIN", "SB", "KS"))
        # Un decimo di secondo da sola; il margine e' per la suite in parallelo.
        assert time.perf_counter() - inizio < 3
        assert sum(len(g) for g in gruppi) == 100


class TestCriteriPerTipologia:
    @pytest.mark.parametrize("scritta", ["boh", "Swiss", "", None, 3])
    def test_una_tipologia_sconosciuta_e_uno_svizzero(self, scritta):
        """Per tutto, criteri compresi."""
        from reports import criteri_di_spareggio
        from tiebreak_criteria import get_default_tiebreaks

        torneo = {"tournament_type": scritta, "players": []}
        assert gironi.tipologia(torneo) == gironi.SVIZZERO and not gironi.e_un_girone(torneo)
        assert criteri_di_spareggio(torneo) == get_default_tiebreaks()

    def test_quali_criteri(self):
        from tiebreak_criteria import get_all_criteria_keys

        svizzero = get_all_criteria_keys()
        assert len(svizzero) == 19 and "KS" not in svizzero
        for tipologia in gironi.GIRONI:
            girone = get_all_criteria_keys(tipologia)
            assert len(girone) == 17 and "KS" in girone
            assert set(svizzero) - set(girone) == {"BH", "AOB", "FB"}

    def test_i_predefiniti(self):
        from tiebreak_criteria import get_default_tiebreaks

        assert [c["key"] for c in get_default_tiebreaks()] == ["BH", "BH", "ARO", "RTNG"]
        assert get_default_tiebreaks(gironi.ANDATA) == _criteri("DE", "WIN", "SB", "KS")

    def test_i_nomi_del_koya(self):
        from tiebreak_criteria import get_column_header, get_criterion_display_name

        assert get_criterion_display_name("KS") == "Sistema Koya"
        assert get_criterion_display_name("KS", {"limit": 0.5}) == "Sistema Koya [limite 50% +0.5]"
        assert get_column_header("KS", {"limit": -1.0}) == "KS-1.0"

    def test_la_spiegazione_dice_che_cosa_cambia_nei_gironi(self):
        from tiebreak_criteria import get_criterion_explanation

        assert "Nei gironi all'italiana:" not in get_criterion_explanation("TPN")
        assert "viene prima chi ha il numero più basso" in get_criterion_explanation("TPN", None, gironi.ANDATA)
        assert "Limite (50% +0.0)" in get_criterion_explanation("KS", None, gironi.ANDATA)


class TestFinestraDegliSpareggi:
    @pytest.fixture
    def finestra(self, app_grafica, monkeypatch, quattro_pari):
        import wx

        from gui.dialogs import tiebreak_config_dialog

        monkeypatch.setattr(tiebreak_config_dialog, "play_sound", lambda *a, **k: True)
        aperte = []

        def apri(**altro):
            quattro_pari.update(altro)
            aperte.append(tiebreak_config_dialog.TiebreakConfigDialog(None, quattro_pari))
            return aperte[-1]

        yield apri
        for dialogo in aperte:
            dialogo.Destroy()
        wx.SafeYield()

    def test_offre_i_criteri_dei_gironi(self, finestra):
        dialogo = finestra()
        offerti = dialogo.list_available.GetStrings()
        assert len(offerti) == 17
        assert "Sistema Koya" in offerti and "Buchholz" not in offerti
        assert dialogo.list_applied.GetStrings() == ["1. Incontro Diretto", "2. Numero di Vittorie", "3. Sonneborn-Berger", "4. Sistema Koya"]

    def test_nello_svizzero_offre_quelli_di_sempre(self, finestra):
        dialogo = finestra(tournament_type=gironi.SVIZZERO)
        offerti = dialogo.list_available.GetStrings()
        assert len(offerti) == 19
        assert "Sistema Koya" not in offerti and "Buchholz" in offerti

    def test_il_menu_sposta_il_limite_del_koya(self, finestra, monkeypatch, quattro_pari):
        import wx

        dialogo = finestra()
        mostrati = []

        def apri_menu(menu):
            voci = [(menu.GetLabelText(v.GetId()), v.IsEnabled(), v.GetId()) for v in menu.GetMenuItems()]
            mostrati.append([(nome, accesa) for nome, accesa, _id in voci])
            evento = wx.CommandEvent(wx.wxEVT_MENU, voci[scelta][2])
            dialogo.ProcessEvent(evento)

        monkeypatch.setattr(dialogo, "PopupMenu", apri_menu)
        dialogo.list_applied.SetSelection(3)
        scelta = 0
        dialogo.on_show_modifiers()
        dialogo.on_show_modifiers()
        assert dialogo.list_applied.GetString(3) == "4. Sistema Koya [limite 50% +1.0]"
        assert dialogo.list_applied.GetSelection() == 3
        scelta = 2
        dialogo.on_show_modifiers()
        assert dialogo.applied_entries[3] == {"key": "KS", "modifiers": {}}
        alza, abbassa, riporta = "Alza il limite di mezzo punto", "Abbassa il limite di mezzo punto", "Riporta il limite al 50%"
        assert mostrati == [
            [(alza, True), (abbassa, True), (riporta, False)],
            [(alza, True), (abbassa, True), (riporta, True)],
            [(alza, True), (abbassa, True), (riporta, True)],
        ]
        assert "tiebreaks" not in quattro_pari
