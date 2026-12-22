"""I gironi all'italiana (issue 92): le tabelle di Berger, il calendario, la
tipologia nel json e il rifiuto della versione a riga di comando."""

import json

import pytest
from test_console import Copione, _adattatore, _torneo_al_primo_turno, muto  # noqa: F401 - muto e' una fixture

import gironi

# Le tabelle dell'Annex 1 del C.05, General Regulations for Competitions,
# come le pubblica l'Handbook FIDE: bianco e nero di ogni partita, turno per
# turno. La chiave e' il numero pari dei posti.
ANNEX_1 = {
    4: """
        1-4, 2-3
        4-3, 1-2
        2-4, 3-1""",
    6: """
        1-6, 2-5, 3-4
        6-4, 5-3, 1-2
        2-6, 3-1, 4-5
        6-5, 1-4, 2-3
        3-6, 4-2, 5-1""",
    8: """
        1-8, 2-7, 3-6, 4-5
        8-5, 6-4, 7-3, 1-2
        2-8, 3-1, 4-7, 5-6
        8-6, 7-5, 1-4, 2-3
        3-8, 4-2, 5-1, 6-7
        8-7, 1-6, 2-5, 3-4
        4-8, 5-3, 6-2, 7-1""",
    10: """
        1-10, 2-9, 3-8, 4-7, 5-6
        10-6, 7-5, 8-4, 9-3, 1-2
        2-10, 3-1, 4-9, 5-8, 6-7
        10-7, 8-6, 9-5, 1-4, 2-3
        3-10, 4-2, 5-1, 6-9, 7-8
        10-8, 9-7, 1-6, 2-5, 3-4
        4-10, 5-3, 6-2, 7-1, 8-9
        10-9, 1-8, 2-7, 3-6, 4-5
        5-10, 6-4, 7-3, 8-2, 9-1""",
    12: """
        1-12, 2-11, 3-10, 4-9, 5-8, 6-7
        12-7, 8-6, 9-5, 10-4, 11-3, 1-2
        2-12, 3-1, 4-11, 5-10, 6-9, 7-8
        12-8, 9-7, 10-6, 11-5, 1-4, 2-3
        3-12, 4-2, 5-1, 6-11, 7-10, 8-9
        12-9, 10-8, 11-7, 1-6, 2-5, 3-4
        4-12, 5-3, 6-2, 7-1, 8-11, 9-10
        12-10, 11-9, 1-8, 2-7, 3-6, 4-5
        5-12, 6-4, 7-3, 8-2, 9-1, 10-11
        12-11, 1-10, 2-9, 3-8, 4-7, 5-6
        6-12, 7-5, 8-4, 9-3, 10-2, 11-1""",
    14: """
        1-14, 2-13, 3-12, 4-11, 5-10, 6-9, 7-8
        14-8, 9-7, 10-6, 11-5, 12-4, 13-3, 1-2
        2-14, 3-1, 4-13, 5-12, 6-11, 7-10, 8-9
        14-9, 10-8, 11-7, 12-6, 13-5, 1-4, 2-3
        3-14, 4-2, 5-1, 6-13, 7-12, 8-11, 9-10
        14-10, 11-9, 12-8, 13-7, 1-6, 2-5, 3-4
        4-14, 5-3, 6-2, 7-1, 8-13, 9-12, 10-11
        14-11, 12-10, 13-9, 1-8, 2-7, 3-6, 4-5
        5-14, 6-4, 7-3, 8-2, 9-1, 10-13, 11-12
        14-12, 13-11, 1-10, 2-9, 3-8, 4-7, 5-6
        6-14, 7-5, 8-4, 9-3, 10-2, 11-1, 12-13
        14-13, 1-12, 2-11, 3-10, 4-9, 5-8, 6-7
        7-14, 8-6, 9-5, 10-4, 11-3, 12-2, 13-1""",
    16: """
        1-16, 2-15, 3-14, 4-13, 5-12, 6-11, 7-10, 8-9
        16-9, 10-8, 11-7, 12-6, 13-5, 14-4, 15-3, 1-2
        2-16, 3-1, 4-15, 5-14, 6-13, 7-12, 8-11, 9-10
        16-10, 11-9, 12-8, 13-7, 14-6, 15-5, 1-4, 2-3
        3-16, 4-2, 5-1, 6-15, 7-14, 8-13, 9-12, 10-11
        16-11, 12-10, 13-9, 14-8, 15-7, 1-6, 2-5, 3-4
        4-16, 5-3, 6-2, 7-1, 8-15, 9-14, 10-13, 11-12
        16-12, 13-11, 14-10, 15-9, 1-8, 2-7, 3-6, 4-5
        5-16, 6-4, 7-3, 8-2, 9-1, 10-15, 11-14, 12-13
        16-13, 14-12, 15-11, 1-10, 2-9, 3-8, 4-7, 5-6
        6-16, 7-5, 8-4, 9-3, 10-2, 11-1, 12-15, 13-14
        16-14, 15-13, 1-12, 2-11, 3-10, 4-9, 5-8, 6-7
        7-16, 8-6, 9-5, 10-4, 11-3, 12-2, 13-1, 14-15
        16-15, 1-14, 2-13, 3-12, 4-11, 5-10, 6-9, 7-8
        8-16, 9-7, 10-6, 11-5, 12-4, 13-3, 14-2, 15-1""",
}


def _tabella(posti):
    return [
        [tuple(int(n) for n in coppia.split("-")) for coppia in riga.split(",")]
        for riga in ANNEX_1[posti].split("\n")
        if riga.strip()
    ]


class TestTabelleDiBerger:
    @pytest.mark.parametrize("posti", list(ANNEX_1))
    def test_con_i_giocatori_pari_e_la_tabella_dell_annex_1(self, posti):
        """Coppie, colori e ordine delle scacchiere, turno per turno."""
        assert gironi.tabella_di_berger(posti) == _tabella(posti)

    @pytest.mark.parametrize("posti", list(ANNEX_1))
    def test_con_i_giocatori_dispari_chi_incontra_il_numero_piu_alto_riposa(self, posti):
        """Annex 1: Where there is an odd number of players, the highest
        number counts as a bye."""
        for turno, della_tabella in zip(gironi.tabella_di_berger(posti - 1), _tabella(posti), strict=True):
            (riposa,) = [bianco + nero - posti for bianco, nero in della_tabella if posti in (bianco, nero)]
            assert turno == [c for c in della_tabella if posti not in c] + [(riposa, None)]


class TestCalendario:
    @pytest.mark.parametrize("iscritti", range(3, 101))
    def test_nell_andata_ognuno_incontra_tutti_una_volta(self, iscritti):
        turni = gironi.calendario(iscritti)
        assert len(turni) == gironi.turni_del_girone(iscritti) == iscritti - 1 + iscritti % 2
        incontri = set()
        riposi = []
        for turno in turni:
            presenti = [n for coppia in turno for n in coppia if n is not None]
            assert sorted(presenti) == list(range(1, iscritti + 1))
            riposi += [bianco for bianco, nero in turno if nero is None]
            incontri |= {frozenset(c) for c in turno if None not in c}
        assert len(incontri) == iscritti * (iscritti - 1) // 2 == sum(len([c for c in t if None not in c]) for t in turni)
        assert sorted(riposi) == (list(range(1, iscritti + 1)) if iscritti % 2 else [])

    @pytest.mark.parametrize("iscritti", range(3, 101))
    def test_nell_andata_i_bianchi_e_i_neri_si_equilibrano(self, iscritti):
        """Con i giocatori dispari tutti hanno tanti bianchi quanti neri; con
        i pari la prima meta' dei numeri ha un bianco in piu': per questo i
        numeri si sorteggiano, e non si danno per Elo."""
        bianchi = dict.fromkeys(range(1, iscritti + 1), 0)
        neri = dict.fromkeys(range(1, iscritti + 1), 0)
        for turno in gironi.calendario(iscritti):
            for bianco, nero in turno:
                if nero is not None:
                    bianchi[bianco] += 1
                    neri[nero] += 1
        for numero in bianchi:
            atteso = 0 if iscritti % 2 else (1 if numero <= iscritti // 2 else -1)
            assert bianchi[numero] - neri[numero] == atteso, numero

    @pytest.mark.parametrize("iscritti", range(3, 51))
    def test_nel_doppio_girone_ogni_coppia_gioca_due_volte_a_colori_invertiti(self, iscritti):
        turni = gironi.calendario(iscritti, gironi.ANDATA_E_RITORNO)
        assert len(turni) == gironi.turni_del_girone(iscritti, gironi.ANDATA_E_RITORNO) == 2 * gironi.turni_del_girone(iscritti)
        partite = [c for turno in turni for c in turno if None not in c]
        assert len(partite) == len(set(partite)) == iscritti * (iscritti - 1)
        meta = len(turni) // 2
        andata = {c for turno in turni[:meta] for c in turno if None not in c}
        ritorno = {c for turno in turni[meta:] for c in turno if None not in c}
        assert ritorno == {(nero, bianco) for bianco, nero in andata}
        for ciclo in (turni[:meta], turni[meta:]):
            assert sorted(b for turno in ciclo for b, n in turno if n is None) == (list(range(1, iscritti + 1)) if iscritti % 2 else [])

    @pytest.mark.parametrize("iscritti", range(3, 51))
    def test_nel_doppio_girone_nessuno_ha_tre_colori_uguali_di_fila(self, iscritti):
        """E' il motivo dello scambio degli ultimi due turni dell'andata."""
        turni = gironi.calendario(iscritti, gironi.ANDATA_E_RITORNO)
        for numero in range(1, iscritti + 1):
            colori = "".join("B" if c[0] == numero else "N" for turno in turni for c in turno if numero in c and None not in c)
            assert "BBB" not in colori and "NNN" not in colori, (numero, colori)

    def test_lo_scambio_tocca_la_sola_andata(self):
        """Annex 1: For a double-round tournament it is recommended to
        reverse the order of the last two rounds of the first cycle."""
        tabella = _tabella(6)
        invertita = [[(n, b) for b, n in turno] for turno in tabella]
        assert gironi.calendario(6, gironi.ANDATA_E_RITORNO) == [*tabella[:3], tabella[4], tabella[3], *invertita]

    def test_quanti_giocatori_al_massimo(self):
        from config import MAX_ROUNDS

        assert gironi.massimo_iscritti(gironi.ANDATA, MAX_ROUNDS) == 100
        assert gironi.massimo_iscritti(gironi.ANDATA_E_RITORNO, MAX_ROUNDS) == 50

    @pytest.mark.parametrize("iscritti", [0, 1, 2])
    def test_troppo_pochi_per_un_girone(self, iscritti):
        assert gironi.turni_del_girone(iscritti) == 0
        assert gironi.turni_del_girone(iscritti, gironi.ANDATA_E_RITORNO) == 0


class TestTurnoCorrente:
    @staticmethod
    def _torneo(*turni):
        return {"rounds": [{"round": n, "matches": [{"result": r} for r in risultati]} for n, risultati in enumerate(turni, 1)]}

    def test_e_il_primo_con_partite_da_fare(self):
        torneo = self._torneo(["1-0", None], ["1-0", "0-1"], [None, None])
        assert gironi.primo_turno_da_giocare(torneo) == 1
        torneo["rounds"][0]["matches"][1]["result"] = "1/2-1/2"
        assert gironi.primo_turno_da_giocare(torneo) == 3

    def test_il_riposo_non_e_una_partita_da_fare(self):
        assert gironi.primo_turno_da_giocare(self._torneo(["1-0", "BYE"], [None, "BYE"])) == 2

    def test_a_girone_finito_e_l_ultimo(self):
        assert gironi.primo_turno_da_giocare(self._torneo(["1-0"], ["0-0F"])) == 2

    def test_senza_calendario_e_il_primo(self):
        assert gironi.primo_turno_da_giocare({"rounds": []}) == 1
        assert gironi.primo_turno_da_giocare({}) == 1


class TestTipologiaNelModello:
    def test_uno_svizzero_non_ha_la_chiave(self):
        from models import Tournament

        dati = _torneo_al_primo_turno().to_dict()
        assert "tournament_type" not in dati
        assert all("draw_number" not in g for g in dati["players"])
        assert gironi.tipologia(dati) == gironi.tipologia(Tournament.from_dict(dati)) == gironi.SVIZZERO
        assert not gironi.e_un_girone(dati) and not gironi.e_un_girone(None)

    @pytest.mark.parametrize("valore", gironi.GIRONI)
    def test_un_girone_la_tiene_con_i_numeri_del_sorteggio(self, valore):
        from models import Tournament

        dati = _torneo_al_primo_turno().to_dict()
        dati["tournament_type"] = valore
        for numero, giocatore in enumerate(dati["players"], 1):
            giocatore["draw_number"] = numero
        torneo = Tournament.from_dict(json.loads(json.dumps(dati)))
        assert gironi.e_un_girone(torneo) and gironi.tipologia(torneo) == valore
        riletto = torneo.to_dict()
        assert riletto["tournament_type"] == valore
        assert [g["draw_number"] for g in riletto["players"]] == [1, 2, 3, 4]

    def test_invio_fa_il_giro_delle_tipologie(self):
        giro = [gironi.SVIZZERO]
        for _volta in gironi.TIPOLOGIE:
            giro.append(gironi.tipologia_seguente(giro[-1]))
        assert giro == [gironi.SVIZZERO, gironi.ANDATA, gironi.ANDATA_E_RITORNO, gironi.SVIZZERO]
        assert gironi.tipologia_seguente("sconosciuta") == gironi.SVIZZERO

    def test_ogni_tipologia_ha_un_nome(self):
        nomi = [gironi.nome_della_tipologia(t) for t in gironi.TIPOLOGIE]
        assert nomi == ["svizzero", "italiana di andata", "italiana di andata e ritorno"]


class TestIlGironeInConsole:
    """La versione a riga di comando rifiuta un girone, dice di aprirlo dalla
    finestra e non ne tocca il file (decisione di Gabriele del 22 dicembre
    2026)."""

    @staticmethod
    def _messaggio(nome):
        return f"{nome} è un girone all'italiana, e la versione a riga di comando non lo gestisce: aprilo dalla finestra di Tornello, che si avvia senza --cli. Il file non è stato toccato."

    @staticmethod
    def _scrivi(nome, **altro):
        import config

        torneo = _torneo_al_primo_turno().to_dict()
        torneo.update(name=nome, **altro)
        percorso = config.user_data_path(f"Tornello - {nome}.json")
        with open(percorso, "w", encoding="utf-8") as f:
            json.dump(torneo, f)
        return percorso

    @staticmethod
    def _byte(percorso):
        with open(percorso, "rb") as f:
            return f.read()

    def test_l_unico_torneo_e_un_girone(self, monkeypatch, muto):  # noqa: F811
        from controller import TournamentController

        percorso = self._scrivi("Girone", tournament_type=gironi.ANDATA)
        prima = self._byte(percorso)
        copione = Copione(monkeypatch, tasti=[""], conferme=[False])
        adattatore = _adattatore(copione)
        guida = TournamentController(adattatore)

        with pytest.raises(SystemExit) as uscita:
            guida._select_or_create_tournament()

        assert uscita.value.code == 0
        assert self._messaggio("Girone") in adattatore.messaggi
        assert copione.domande[-1] == "Vuoi creare un nuovo torneo?"
        assert guida.tournament is None and guida.active_filename is None
        assert self._byte(percorso) == prima

    def test_scelto_dall_elenco_si_torna_all_elenco(self, monkeypatch, muto):  # noqa: F811
        """Alfa e' uno svizzero, Girone un girone: scelto Girone, il
        messaggio e di nuovo l'elenco; poi Alfa si apre."""
        from controller import TournamentController

        self._scrivi("Alfa")
        percorso = self._scrivi("Girone", tournament_type=gironi.ANDATA_E_RITORNO)
        prima = self._byte(percorso)
        copione = Copione(monkeypatch, tasti=["2", "1"])
        adattatore = _adattatore(copione)
        guida = TournamentController(adattatore)

        guida._select_or_create_tournament()

        assert copione.tasti == []
        assert adattatore.messaggi.count(self._messaggio("Girone")) == 1
        assert guida.tournament.name == "Alfa"
        assert self._byte(percorso) == prima

    def test_un_girone_sospeso_non_si_riprende(self, monkeypatch, muto):  # noqa: F811
        """L'iscrizione sospesa in console, poi la tipologia cambiata nella
        finestra: la console non propone di riprenderla."""
        from controller import TournamentController

        self._scrivi("Alfa")
        self._scrivi("Girone", tournament_type=gironi.ANDATA, creation_suspended=True, rounds=[])
        copione = Copione(monkeypatch, tasti=["1"])
        adattatore = _adattatore(copione)
        guida = TournamentController(adattatore)

        guida._select_or_create_tournament()

        assert "\nTrovati tornei con la creazione sospesa:" not in adattatore.messaggi
        assert guida.tournament.name == "Alfa"

    def test_un_file_che_non_si_legge_resta_affare_di_chi_lo_apre(self, monkeypatch, tmp_path):
        from controller import TournamentController

        guida = TournamentController(_adattatore(Copione(monkeypatch)))
        rotto = tmp_path / "rotto.json"
        rotto.write_text("[1, 2", encoding="utf-8")
        lista = tmp_path / "lista.json"
        lista.write_text("[1, 2]", encoding="utf-8")
        assert not guida._rifiuta_il_girone(str(rotto))
        assert not guida._rifiuta_il_girone(str(lista))
        assert not guida._rifiuta_il_girone(str(tmp_path / "non c'e'.json"))
