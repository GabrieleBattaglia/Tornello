"""Il calendario dei turni di un torneo con meno giorni che turni, dalla
correzione della issue 75 (decisione di Gabriele del 21 dicembre 2026).

Un torneo con meno giorni che turni e' un caso normale, per esempio un rapid
di un giorno con tre turni: calculate_dates mette piu' turni nello stesso
giorno, distribuiti il piu' possibile alla pari, con i giorni in piu' ai
primi. Ogni turno comincia e finisce nel suo giorno, e i turni restano in
ordine. Fino alla 10.19.73 calculate_dates rifiutava il calendario: la
versione a riga di comando usciva con il codice 1, e tutto quello che si era
scritto andava perso; la finestra creava il torneo con il calendario dei
turni vuoto. Quando i giorni sono almeno quanti i turni il calendario resta
quello della 10.19.73, byte per byte: i casi e le impronte qui sotto sono
misurati sulla 10.19.73. Dalla stessa correzione i turni sono al massimo 99
(decisione di Gabriele del 21 dicembre 2026): oltre, la console, la
procedura guidata e calculate_dates li rifiutano. In fondo, chi legge il
calendario: il tempo del turno del pie' di pagina, il report del turno e la
finestra della programmazione, con piu' turni nello stesso giorno.
Tutto sta nella cartella temporanea della prova."""

import datetime
import hashlib
import io
import json
from contextlib import redirect_stdout

import pytest
import test_console as console
import test_numeri_nel_file as numeri
from test_console import Copione, _adattatore
from test_prompt_della_console import _leggi

# Le fixture delle altre prove: la console muta, la finestra principale mai
# mostrata e le sue finestre di messaggio annotate.
muto = console.muto
suoni = numeri.suoni
finestre = numeri.finestre
principale = numeri.principale
_dal_file = numeri._dal_file


def _calendario(inizio, fine, turni):
    """Il calendario di calculate_dates e quello che ha scritto."""
    from tournament import calculate_dates

    uscita = io.StringIO()
    with redirect_stdout(uscita):
        calendario = calculate_dates(inizio, fine, turni)
    return calendario, uscita.getvalue()


def _fine(inizio, giorni):
    """La data di fine di un torneo di tanti giorni dall'inizio."""
    return (datetime.date.fromisoformat(inizio) + datetime.timedelta(days=giorni - 1)).isoformat()


def _turni(*date):
    """Il calendario con un turno per data, dal turno 1, ogni turno nel suo
    giorno."""
    return [{"round": n, "start_date": d, "end_date": d} for n, d in enumerate(date, start=1)]


# I casi di oggi, con almeno un giorno per turno: inizio, fine, turni e il
# calendario della 10.19.73.
CASI_DI_OGGI = {
    "un giorno, un turno": (
        "2026-11-08", "2026-11-08", 1,
        [{"round": 1, "start_date": "2026-11-08", "end_date": "2026-11-08"}],
    ),
    "tre giorni, tre turni": (
        "2026-11-08", "2026-11-10", 3,
        [
            {"round": 1, "start_date": "2026-11-08", "end_date": "2026-11-08"},
            {"round": 2, "start_date": "2026-11-09", "end_date": "2026-11-09"},
            {"round": 3, "start_date": "2026-11-10", "end_date": "2026-11-10"},
        ],
    ),
    "sette turni fino a fine anno": (
        "2026-11-08", "2026-12-31", 7,
        [
            {"round": 1, "start_date": "2026-11-08", "end_date": "2026-11-15"},
            {"round": 2, "start_date": "2026-11-16", "end_date": "2026-11-22"},
            {"round": 3, "start_date": "2026-11-23", "end_date": "2026-11-30"},
            {"round": 4, "start_date": "2026-12-01", "end_date": "2026-12-08"},
            {"round": 5, "start_date": "2026-12-09", "end_date": "2026-12-16"},
            {"round": 6, "start_date": "2026-12-17", "end_date": "2026-12-23"},
            {"round": 7, "start_date": "2026-12-24", "end_date": "2026-12-31"},
        ],
    ),
    "sei turni, da settembre a dicembre": (
        "2026-09-15", "2026-12-21", 6,
        [
            {"round": 1, "start_date": "2026-09-15", "end_date": "2026-09-30"},
            {"round": 2, "start_date": "2026-10-01", "end_date": "2026-10-17"},
            {"round": 3, "start_date": "2026-10-18", "end_date": "2026-11-02"},
            {"round": 4, "start_date": "2026-11-03", "end_date": "2026-11-18"},
            {"round": 5, "start_date": "2026-11-19", "end_date": "2026-12-05"},
            {"round": 6, "start_date": "2026-12-06", "end_date": "2026-12-21"},
        ],
    ),
}
# Le impronte dei calendari della 10.19.73 per ogni torneo da 1 a 120
# giorni, con ogni numero di turni da 1 ai giorni del torneo, da due date di
# inizio: una nel 2026 e una alla fine di febbraio di un anno bisestile.
# Ogni calendario si somma con i suoi giorni, i suoi turni e quello che
# calculate_dates ha scritto, che nella 10.19.73 era sempre niente.
IMPRONTE_DI_OGGI = {
    "2026-11-08": "38705be82072eea4f92c7e49fb46a8ff50944f7cae8e7613abcef61aa447212c",
    "2028-02-27": "c4107322f326b26178bd570b0f9e5979771c68355545c38b4db38ad715ef5e9f",
}


class TestIlCalendarioDiOggi:
    @pytest.mark.parametrize("caso", list(CASI_DI_OGGI))
    def test_i_casi_di_oggi(self, caso):
        """Con almeno un giorno per turno il calendario e' quello della
        10.19.73, e calculate_dates non scrive niente."""
        inizio, fine, turni, atteso = CASI_DI_OGGI[caso]

        assert _calendario(inizio, fine, turni) == (atteso, "")

    @pytest.mark.parametrize("inizio", list(IMPRONTE_DI_OGGI))
    def test_le_impronte_di_oggi(self, inizio, monkeypatch):
        """Ogni torneo da 1 a 120 giorni, con ogni numero di turni da 1 ai
        giorni del torneo: i calendari e quello che calculate_dates scrive
        hanno l'impronta della 10.19.73. Il tetto dei turni, 99, si alza a
        120: e' un controllo a parte, prima del calendario, e i turni oltre
        il tetto li prova TestIlTettoDeiTurni. Con il tetto alzato le
        impronte restano quelle misurate sulla 10.19.73, e provano che sotto
        il controllo il calendario e' quello di prima, byte per byte."""
        import tournament

        monkeypatch.setattr(tournament, "MAX_ROUNDS", 120, raising=False)
        impronta = hashlib.sha256()
        for giorni in range(1, 121):
            for turni in range(1, giorni + 1):
                calendario, testo = _calendario(inizio, _fine(inizio, giorni), turni)
                impronta.update(json.dumps([giorni, turni, calendario, testo]).encode())

        assert impronta.hexdigest() == IMPRONTE_DI_OGGI[inizio]


class TestPiuTurniNelloStessoGiorno:
    def test_un_giorno_e_tre_turni(self):
        """Il rapid di un giorno con tre turni: tutti e tre l'8 novembre.
        Fino alla 10.19.73 None, con due righe di errore."""
        assert _calendario("2026-11-08", "2026-11-08", 3) == (_turni("2026-11-08", "2026-11-08", "2026-11-08"), "")

    def test_due_giorni_e_cinque_turni(self):
        """Due giorni e cinque turni: tre il primo giorno, due il secondo."""
        atteso = _turni("2026-11-08", "2026-11-08", "2026-11-08", "2026-11-09", "2026-11-09")

        assert _calendario("2026-11-08", "2026-11-09", 5) == (atteso, "")

    def test_tre_giorni_e_sette_turni(self):
        """Tre giorni e sette turni: tre il primo giorno, due il secondo e
        due il terzo, anche a cavallo di un mese."""
        atteso = _turni("2026-11-30", "2026-11-30", "2026-11-30", "2026-12-01", "2026-12-01", "2026-12-02", "2026-12-02")

        assert _calendario("2026-11-30", "2026-12-02", 7) == (atteso, "")

    def test_la_distribuzione(self):
        """Ogni torneo da 1 a 20 giorni con piu' turni che giorni, fino a 60
        turni: i turni sono numerati in ordine dal primo, ognuno comincia e
        finisce nel suo giorno, i giorni vanno in ordine dall'inizio alla
        fine e ci sono tutti, i turni di due giorni differiscono al piu' di
        uno, e i giorni con un turno in piu' sono i primi."""
        inizio = "2026-11-08"
        for giorni in range(1, 21):
            fine = _fine(inizio, giorni)
            giorni_del_torneo = [_fine(inizio, g) for g in range(1, giorni + 1)]
            for turni in range(giorni + 1, 61):
                calendario, testo = _calendario(inizio, fine, turni)
                caso = (giorni, turni)
                assert testo == "", caso
                assert [rd["round"] for rd in calendario] == list(range(1, turni + 1)), caso
                assert all(rd["start_date"] == rd["end_date"] for rd in calendario), caso
                date = [rd["start_date"] for rd in calendario]
                assert date == sorted(date), caso
                per_giorno = [date.count(g) for g in giorni_del_torneo]
                assert sum(per_giorno) == turni, caso
                assert per_giorno == sorted(per_giorno, reverse=True), caso
                assert max(per_giorno) - min(per_giorno) <= 1 and min(per_giorno) >= 1, caso


# Il messaggio di calculate_dates per i turni oltre il tetto.
OLTRE_IL_TETTO = "Errore: Il numero dei turni non può superare 99.\n"


class TestIlTettoDeiTurni:
    """Dalla correzione della issue 75 (decisione di Gabriele del 21
    dicembre 2026) i turni sono al massimo 99, MAX_ROUNDS di config.py: con
    meno giorni che turni il calendario ha una voce per turno, e senza tetto
    un numero assurdo, come 10000000 per un tasto ripetuto, bloccherebbe
    Tornello per oltre un minuto, con gigabyte di memoria. Fino alla 10.19.73
    il tetto non c'era, e un numero assurdo si rifiutava soltanto perche'
    servivano altrettanti giorni."""

    @pytest.mark.parametrize("giorni, turni", [(1, 100), (200, 100), (1, 10000000)])
    def test_oltre_il_tetto_nessun_calendario(self, giorni, turni, monkeypatch):
        """100 turni, in un giorno o in duecento, e 10000000 turni in un
        giorno: calculate_dates da' None subito, con il messaggio del tetto,
        prima di costruire la lista. Il calendario con piu' turni nello
        stesso giorno, qui sostituito, non si chiede nemmeno: senza tetto,
        con 10000000 turni, avrebbe una voce per turno."""
        import tournament

        def senza_lista(*_argomenti):
            pytest.fail("calculate_dates costruisce il calendario dei turni oltre il tetto")

        monkeypatch.setattr(tournament, "_piu_turni_al_giorno", senza_lista)

        assert _calendario("2026-11-08", _fine("2026-11-08", giorni), turni) == (None, OLTRE_IL_TETTO)

    def test_99_turni_in_un_giorno(self):
        """Al tetto il calendario c'e': 99 turni in un giorno, tutti l'8
        novembre, in ordine, senza messaggi."""
        assert _calendario("2026-11-08", "2026-11-08", 99) == (_turni(*["2026-11-08"] * 99), "")

    def test_oltre_il_tetto_fino_a_120_giorni(self):
        """Ogni torneo da 100 a 120 giorni, con ogni numero di turni da 100
        ai giorni del torneo: None, con il messaggio del tetto. Con 99 turni
        il calendario c'e', senza messaggi."""
        inizio = "2026-11-08"
        for giorni in range(100, 121):
            fine = _fine(inizio, giorni)
            for turni in range(100, giorni + 1):
                assert _calendario(inizio, fine, turni) == (None, OLTRE_IL_TETTO), (giorni, turni)
            calendario, testo = _calendario(inizio, fine, 99)
            assert testo == "" and [rd["round"] for rd in calendario] == list(range(1, 100)), giorni


class TestInConsole:
    def test_un_rapid_di_un_giorno_con_tre_turni(self, monkeypatch, muto, cestino_finto, capsys):
        """In console: inizio e fine l'8 novembre 2026, tre turni, INVIO
        alle altre domande, nessun giocatore e s. Il torneo nasce sospeso,
        con i tre turni l'8 novembre nel calendario, e la console esce con
        il codice 0 della sospensione. Fino alla 10.19.73, dopo la domanda
        del Bianco, due righe di errore, Errore fatale nel calcolo delle date
        dei turni, e l'uscita con il codice 1, senza il file del torneo."""
        import config
        from controller import TournamentController

        copione = Copione(monkeypatch, tasti=["Libero", "2026-11-08", "2026-11-08", "3", "", "", "", "", "", "", "s"], conferme=[True])
        adattatore = _adattatore(copione)

        with pytest.raises(SystemExit) as uscita:
            TournamentController(adattatore)._create_new_tournament()

        assert uscita.value.code == 0
        assert copione.tasti == [] and copione.conferme == []
        libero = _leggi(config.user_data_path("Tornello - Libero.json"))
        assert (libero["start_date"], libero["end_date"], libero["total_rounds"]) == ("2026-11-08", "2026-11-08", 3)
        assert libero["round_dates"] == _turni("2026-11-08", "2026-11-08", "2026-11-08")
        scritto = capsys.readouterr().out
        assert "ERRORE" not in scritto and "sovrapposizioni" not in scritto
        assert not any("calcolo delle date" in m or "calendario" in m for m in adattatore.messaggi)
        assert cestino_finto.tentativi == []

    def test_il_calendario_che_non_si_calcola(self, monkeypatch, muto, cestino_finto):
        """Se calculate_dates non desse il calendario, la console fa come la
        finestra: un avviso, il calendario vuoto, e la creazione va avanti,
        fino alla sospensione. Fino alla 10.19.73 usciva con il codice 1,
        perdendo tutto."""
        import config
        import tournament
        from controller import TournamentController

        monkeypatch.setattr(tournament, "calculate_dates", lambda *a: None)
        copione = Copione(monkeypatch, tasti=["Libero", "2026-11-08", "2026-12-31", "3", "", "", "", "", "", "", "s"], conferme=[True])
        adattatore = _adattatore(copione)

        with pytest.raises(SystemExit) as uscita:
            TournamentController(adattatore)._create_new_tournament()

        assert uscita.value.code == 0
        assert copione.tasti == [] and copione.conferme == []
        assert adattatore.messaggi[:2] == [
            "Creazione Nuovo Torneo",
            "Il calendario dei turni non si è potuto calcolare: il torneo nasce senza le date dei turni.",
        ]
        libero = _leggi(config.user_data_path("Tornello - Libero.json"))
        assert (libero["total_rounds"], libero["round_dates"], libero["creation_suspended"]) == (3, [], True)
        assert cestino_finto.tentativi == []

    def test_il_tetto_dei_turni(self, monkeypatch, muto, cestino_finto):
        """In console, con inizio e fine l'8 novembre 2026, 100 e 10000000
        turni si rifiutano, ognuno con Il valore non puo' superare 99., e la
        domanda dei turni torna; 99 si accetta, e il torneo nasce sospeso con
        i suoi 99 turni l'8 novembre. Fino alla correzione 100 si accettava,
        e 10000000, con meno giorni che turni, avrebbe bloccato la console
        per oltre un minuto."""
        import config
        from controller import TournamentController

        copione = Copione(monkeypatch, tasti=["Libero", "2026-11-08", "2026-11-08", "100", "10000000", "99", "", "", "", "", "", "", "s"], conferme=[True])
        adattatore = _adattatore(copione)

        with pytest.raises(SystemExit) as uscita:
            TournamentController(adattatore)._create_new_tournament()

        assert uscita.value.code == 0
        assert copione.tasti == [] and copione.conferme == []
        assert copione.domande.count("Inserisci il numero totale dei turni: ") == 3
        assert adattatore.messaggi[:3] == ["Creazione Nuovo Torneo", "Il valore non può superare 99.", "Il valore non può superare 99."]
        libero = _leggi(config.user_data_path("Tornello - Libero.json"))
        assert (libero["total_rounds"], libero["creation_suspended"]) == (99, True)
        assert libero["round_dates"] == _turni(*["2026-11-08"] * 99)
        assert cestino_finto.tentativi == []


class TestNellaFinestra:
    def test_la_procedura_guidata_con_un_giorno_e_tre_turni(self, principale, finestre, tmp_path):
        """La procedura guidata con inizio e fine l'8 novembre 2026 e tre
        turni: il torneo nasce con i tre turni l'8 novembre nel calendario.
        Fino alla 10.19.73 nasceva con il calendario vuoto."""
        from config import user_data_path

        iscritti = [
            {"id": "VER", "first_name": "Anna", "last_name": "Verdi", "current_elo": 1500},
            {"id": "BIA", "first_name": "Luca", "last_name": "Bianchi", "current_elo": 1700},
        ]
        principale.start_new_tournament_wizard()
        principale.creation_data.update(name="Rapid", save_path=str(tmp_path), start_date="2026-11-08", end_date="2026-11-08", rounds=3)

        principale.create_tournament_from_wizard(iscritti)

        salvato = _dal_file(user_data_path("Tornello - Rapid.json"))
        assert salvato["round_dates"] == _turni("2026-11-08", "2026-11-08", "2026-11-08")
        assert principale.current_tournament["round_dates"] == salvato["round_dates"]
        assert finestre == []

    @staticmethod
    def _turni_scritti(principale, monkeypatch, testo):
        """Il numero dei turni scritto nella finestra Numero Turni della
        procedura guidata, e confermato con OK."""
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
        principale.on_wizard_field_activated(principale.tree_rounds, "rounds")

    @pytest.mark.parametrize("testo", ["100", "10000000"])
    def test_oltre_il_tetto_si_rifiuta(self, principale, finestre, suoni, monkeypatch, testo):
        """Nella procedura guidata 100 e 10000000 turni si rifiutano come un
        numero non valido, con la finestra Errore che dice il tetto, e senza
        il suono della conferma: i turni restano quelli di prima, 7, anche
        nella voce dell'albero. Fino alla correzione si accettava ogni
        numero. Dalla 10.20.0 la finestra e' quella accessibile, con il suono
        dell'errore."""
        principale.start_new_tournament_wizard()
        self._turni_scritti(principale, monkeypatch, "7")
        suoni.clear()

        self._turni_scritti(principale, monkeypatch, testo)

        assert principale.creation_data["rounds"] == 7
        assert principale.tree_ctrl.GetItemText(principale.tree_rounds) == "Numero turni: 7"
        assert finestre == [("Errore", "Il numero dei turni non può superare 99.")]
        assert suoni == ["apertura", "errore"]

    def test_il_numero_non_valido_come_prima(self, principale, finestre, suoni, monkeypatch):
        """Il rifiuto di un numero non valido, tre a parole, resta quello di
        prima, e il tetto ne prende la forma: la stessa finestra Errore,
        senza il suono della conferma, e i turni di prima. Dalla 10.20.0 la
        finestra e' quella accessibile, con il suono dell'errore."""
        principale.start_new_tournament_wizard()
        suoni.clear()

        self._turni_scritti(principale, monkeypatch, "tre")

        assert principale.creation_data["rounds"] == 5
        assert finestre == [("Errore", "Inserisci un numero intero valido.")]
        assert suoni == ["apertura", "errore"]

    def test_99_turni_si_accettano(self, principale, finestre, suoni, monkeypatch, tmp_path):
        """Nella procedura guidata 99 turni si accettano, con il suono della
        conferma, e un torneo di un giorno nasce con i suoi 99 turni l'8
        novembre."""
        from config import user_data_path

        iscritti = [
            {"id": "VER", "first_name": "Anna", "last_name": "Verdi", "current_elo": 1500},
            {"id": "BIA", "first_name": "Luca", "last_name": "Bianchi", "current_elo": 1700},
        ]
        principale.start_new_tournament_wizard()
        suoni.clear()

        self._turni_scritti(principale, monkeypatch, "99")

        assert principale.creation_data["rounds"] == 99
        assert principale.tree_ctrl.GetItemText(principale.tree_rounds) == "Numero turni: 99"
        assert suoni == ["apertura", "conferma"]
        assert finestre == []
        principale.creation_data.update(name="Rapid", save_path=str(tmp_path), start_date="2026-11-08", end_date="2026-11-08")

        principale.create_tournament_from_wizard(iscritti)

        salvato = _dal_file(user_data_path("Tornello - Rapid.json"))
        assert (salvato["total_rounds"], salvato["round_dates"]) == (99, _turni(*["2026-11-08"] * 99))
        assert finestre == []


def _rapid(giorno, turno):
    """Un torneo di un giorno con tre turni, al turno indicato, senza
    partite."""
    return {
        "name": "Rapid",
        "start_date": giorno,
        "end_date": giorno,
        "total_rounds": 3,
        "current_round": turno,
        "round_dates": _turni(giorno, giorno, giorno),
        "players": [],
        "rounds": [],
    }


class TestChiLeggeIlCalendario:
    def test_il_tempo_del_turno(self):
        """Il tempo del turno, TT nel pie' di pagina, per il secondo dei tre
        turni dell'8 novembre: a mezzogiorno meta' del giorno, come per il
        turno di un giorno di un torneo piu' lungo."""
        from stats import indicatori_pie_di_pagina, tempo_del_turno

        torneo = _rapid("2026-11-08", 2)
        adesso = datetime.datetime(2026, 11, 8, 12)

        assert tempo_del_turno(torneo, adesso) == (43200.0, 86400.0)
        valori = indicatori_pie_di_pagina(torneo, adesso)
        assert (valori["tt"], valori["gt"]) == ("50.0%", "50.0%")

    def test_il_report_del_turno(self):
        """Il report del secondo turno dice il suo periodo, dall'8 all'8
        novembre."""
        from reports import get_current_round_report_text

        testo = get_current_round_report_text(_rapid("2026-11-08", 2))

        assert " Periodo Turno: Domenica 8 novembre 2026 - Domenica 8 novembre 2026\n" in testo

    def test_la_finestra_della_programmazione(self, app_grafica, monkeypatch):
        """La finestra della programmazione, al secondo dei tre turni di
        oggi: i giorni vanno da oggi a tre giorni dopo la fine del turno,
        come per ogni turno che finisce oggi."""
        import wx

        import utils
        from gui.dialogs.result_dialog import ScheduleDialog
        from gui.settings import DEFAULT_SETTINGS

        monkeypatch.setattr(utils, "play_sound", lambda *a, **k: True)
        monkeypatch.setattr(utils, "bip_di_scelta", lambda *a, **k: None)
        oggi = datetime.date.today()
        telaio = wx.Frame(None)
        telaio.settings = dict(DEFAULT_SETTINGS)
        dlg = ScheduleDialog(telaio, {}, telaio.settings, _rapid(oggi.isoformat(), 2))
        try:
            assert [giorno for giorno, _pulsante in dlg.radio_buttons] == [oggi + datetime.timedelta(days=n) for n in range(4)]
        finally:
            dlg.DestroyChildren()
            dlg.Destroy()
            telaio.Destroy()
