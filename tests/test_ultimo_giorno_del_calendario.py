"""Il 31 dicembre 9999, l'ultimo giorno che datetime sa scrivere, come data
di inizio e di fine di un torneo nuovo, dalla correzione della issue 76.

Nella versione a riga di comando la data di fine proposta, sessanta giorni
dopo l'inizio, non va oltre il 31 dicembre 9999: con l'inizio al 99991231 la
proposta e' lo stesso giorno. Fino alla 10.19.73 il conto stava fuori dal
blocco try, e la console si fermava con OverflowError: date value out of
range, prima ancora della domanda della data di fine. calculate_dates da' il
calendario con la fine al 9999-12-31 da qualunque inizio: fino alla 10.19.73
calcolava il giorno dopo l'ultimo turno, che non c'e', e dava None. Anche chi
legge il calendario sa arrivare all'ultimo giorno: il pie' di pagina, che
conta fino alla mezzanotte dopo la data di fine, e la finestra della
programmazione, che propone i giorni fino a tre giorni dopo la fine del
turno; fino alla 10.19.73 andavano in OverflowError. Con tutte e due le date
al 9999-12-31 il torneo nasce, nella console e nella finestra.
Tutto sta nella cartella temporanea della prova."""

import datetime
import itertools

import pytest
import test_console as console
import test_numeri_nel_file as numeri
from test_console import Copione, _adattatore
from test_prompt_della_console import _leggi
from test_turni_nello_stesso_giorno import _calendario, _turni

# Le fixture delle altre prove: la console muta, la finestra principale mai
# mostrata e le sue finestre di messaggio annotate.
muto = console.muto
suoni = numeri.suoni
finestre = numeri.finestre
principale = numeri.principale
_dal_file = numeri._dal_file

ULTIMO_GIORNO = "9999-12-31"
# La data di inizio, con la data di fine che la console propone: sessanta
# giorni dopo, ma non oltre il 31 dicembre 9999.
FINE_PROPOSTA = {
    "2026-11-08": "Giovedì 7 gennaio 2027",
    "9999-10-31": "Giovedì 30 dicembre 9999",
    "9999-11-01": "Venerdì 31 dicembre 9999",
    "9999-11-15": "Venerdì 31 dicembre 9999",
    "99991231": "Venerdì 31 dicembre 9999",
    "9999-12-31": "Venerdì 31 dicembre 9999",
}


class TestNellaConsole:
    @pytest.mark.parametrize("inizio", list(FINE_PROPOSTA))
    def test_la_fine_proposta(self, monkeypatch, muto, inizio):
        """La data di inizio, poi INVIO alla data di fine: la domanda propone
        la fine dentro l'anno 9999, INVIO la tiene, e si arriva alla domanda
        dei turni. Fino alla 10.19.73, dal 9999-11-02 in poi, OverflowError
        prima della domanda."""
        from controller import TournamentController

        class AiTurni(Exception):
            pass

        def ai_turni(*a, **k):
            raise AiTurni

        copione = Copione(monkeypatch, tasti=["Libero", inizio, ""])
        adattatore = _adattatore(copione)
        adattatore.input_int = ai_turni

        with pytest.raises(AiTurni):
            TournamentController(adattatore)._create_new_tournament()

        fine = [d for d in copione.domande if d.startswith("Inserisci data fine")]
        assert fine == [f"Inserisci data fine (AAAA-MM-GG) [Default: {FINE_PROPOSTA[inizio]}]: "]
        assert (copione.tasti, adattatore.messaggi) == ([], ["Creazione Nuovo Torneo"])

    def test_tutte_e_due_le_date_all_ultimo_giorno(self, monkeypatch, muto, cestino_finto, capsys):
        """Inizio 99991231, INVIO alla fine proposta, tre turni, INVIO alle
        altre domande, nessun giocatore e s: il torneo nasce sospeso, dal 31
        al 31 dicembre 9999, con i tre turni in quel giorno, e la console
        esce con il codice 0 della sospensione."""
        import config
        from controller import TournamentController

        copione = Copione(monkeypatch, tasti=["Libero", "99991231", "", "3", "", "", "", "", "", "", "s"], conferme=[True])

        with pytest.raises(SystemExit) as uscita:
            TournamentController(_adattatore(copione))._create_new_tournament()

        assert uscita.value.code == 0
        assert copione.tasti == [] and copione.conferme == []
        libero = _leggi(config.user_data_path("Tornello - Libero.json"))
        assert (libero["start_date"], libero["end_date"], libero["creation_suspended"]) == (ULTIMO_GIORNO, ULTIMO_GIORNO, True)
        assert libero["round_dates"] == _turni(ULTIMO_GIORNO, ULTIMO_GIORNO, ULTIMO_GIORNO)
        assert "Errore" not in capsys.readouterr().out
        assert cestino_finto.tentativi == []


class TestIlCalendarioFinoAllUltimoGiorno:
    @pytest.mark.parametrize(
        "inizio, turni",
        [("2026-11-08", 1), ("2026-11-08", 7), ("9999-12-01", 31), ("9999-12-20", 3), ("9999-12-30", 2), (ULTIMO_GIORNO, 1), (ULTIMO_GIORNO, 3)],
    )
    def test_la_fine_al_9999_12_31(self, inizio, turni):
        """Con la fine al 9999-12-31, da qualunque inizio, il calendario
        c'e', senza messaggi: i turni vanno in ordine dall'inizio, ognuno
        comincia il giorno dopo la fine del turno prima, o lo stesso giorno
        quando i giorni sono meno dei turni, e l'ultimo finisce il 31
        dicembre 9999. Fino alla 10.19.73 None, con Errore nel calcolo delle
        date: date value out of range."""
        calendario, testo = _calendario(inizio, ULTIMO_GIORNO, turni)

        assert testo == ""
        assert [rd["round"] for rd in calendario] == list(range(1, turni + 1))
        assert calendario[0]["start_date"] == inizio and calendario[-1]["end_date"] == ULTIMO_GIORNO
        giorni = (datetime.date(9999, 12, 31) - datetime.date.fromisoformat(inizio)).days + 1
        for prima, dopo in itertools.pairwise(calendario):
            assert prima["start_date"] <= prima["end_date"] and dopo["start_date"] <= dopo["end_date"]
            # In giorni, senza sommarli alle date: dopo il 31 dicembre 9999
            # non ce ne sono.
            distanza = datetime.date.fromisoformat(dopo["start_date"]).toordinal() - datetime.date.fromisoformat(prima["end_date"]).toordinal()
            assert distanza in ({1} if giorni >= turni else {0, 1})

    def test_un_giorno_per_turno_fino_all_ultimo(self):
        """Dal 29 al 31 dicembre 9999 con tre turni: un giorno per turno,
        come per tre giorni di un altro anno."""
        assert _calendario("9999-12-29", ULTIMO_GIORNO, 3) == (_turni("9999-12-29", "9999-12-30", ULTIMO_GIORNO), "")


def _all_ultimo_giorno(inizio=ULTIMO_GIORNO):
    """Un torneo fino al 31 dicembre 9999, al primo dei suoi tre turni,
    senza partite."""
    return {
        "name": "Lontano",
        "start_date": inizio,
        "end_date": ULTIMO_GIORNO,
        "total_rounds": 3,
        "current_round": 1,
        "round_dates": _turni(ULTIMO_GIORNO, ULTIMO_GIORNO, ULTIMO_GIORNO),
        "players": [],
        "rounds": [],
    }


class TestChiLeggeIlCalendario:
    def test_il_pie_di_pagina(self):
        """GT e TT, il giorno del torneo e il tempo del turno, contano fino
        alla mezzanotte dopo il 31 dicembre 9999, che non e' una data: a
        mezzogiorno dell'ultimo giorno meta' del giorno; nel 2026, per un
        torneo che comincia oggi e finisce nel 9999, quasi niente. Fino alla
        10.19.73 OverflowError."""
        from stats import giorno_del_torneo, indicatori_pie_di_pagina, tempo_del_turno

        mezzogiorno = datetime.datetime(9999, 12, 31, 12)
        torneo = _all_ultimo_giorno()

        assert giorno_del_torneo(torneo, mezzogiorno) == (43200.0, 86400.0)
        assert tempo_del_turno(torneo, mezzogiorno) == (43200.0, 86400.0)
        valori = indicatori_pie_di_pagina(torneo, mezzogiorno)
        assert (valori["gt"], valori["tt"]) == ("50.0%", "50.0%")
        lungo = _all_ultimo_giorno("2026-11-08")
        valori = indicatori_pie_di_pagina(lungo, datetime.datetime(2026, 11, 8, 12))
        assert (valori["gt"], valori["tt"]) == ("0.0%", "0.0%")

    def test_la_finestra_della_programmazione(self, app_grafica, monkeypatch):
        """La finestra della programmazione, con il turno che finisce il 31
        dicembre 9999: i giorni vanno da oggi a trenta giorni dopo, il
        massimo che propone. Fino alla 10.19.73 OverflowError, sommando tre
        giorni alla fine del turno."""
        import wx

        import utils
        from gui.dialogs.result_dialog import ScheduleDialog
        from gui.settings import DEFAULT_SETTINGS

        monkeypatch.setattr(utils, "play_sound", lambda *a, **k: True)
        monkeypatch.setattr(utils, "bip_di_scelta", lambda *a, **k: None)
        oggi = datetime.date.today()
        telaio = wx.Frame(None)
        telaio.settings = dict(DEFAULT_SETTINGS)
        dlg = ScheduleDialog(telaio, {}, telaio.settings, _all_ultimo_giorno())
        try:
            assert [giorno for giorno, _pulsante in dlg.radio_buttons] == [oggi + datetime.timedelta(days=n) for n in range(31)]
        finally:
            dlg.DestroyChildren()
            dlg.Destroy()
            telaio.Destroy()


class TestNellaFinestra:
    def test_la_procedura_guidata_con_tutte_e_due_le_date_all_ultimo_giorno(self, principale, finestre, tmp_path):
        """La procedura guidata con inizio e fine il 31 dicembre 9999 e tre
        turni: il torneo nasce, con i tre turni in quel giorno, e la barra di
        stato lo dice, con il pie' di pagina. Fino alla 10.19.73 il pie' di
        pagina andava in OverflowError, e il torneo nasceva anche con il
        calendario vuoto."""
        from config import user_data_path

        iscritti = [
            {"id": "VER", "first_name": "Anna", "last_name": "Verdi", "current_elo": 1500},
            {"id": "BIA", "first_name": "Luca", "last_name": "Bianchi", "current_elo": 1700},
        ]
        principale.start_new_tournament_wizard()
        principale.creation_data.update(name="Lontano", save_path=str(tmp_path), start_date=ULTIMO_GIORNO, end_date=ULTIMO_GIORNO, rounds=3)

        principale.create_tournament_from_wizard(iscritti)

        salvato = _dal_file(user_data_path("Tornello - Lontano.json"))
        assert (salvato["start_date"], salvato["end_date"]) == (ULTIMO_GIORNO, ULTIMO_GIORNO)
        assert salvato["round_dates"] == _turni(ULTIMO_GIORNO, ULTIMO_GIORNO, ULTIMO_GIORNO)
        assert principale.last_status_msg == "Torneo creato. Quando gli iscritti sono al completo, avvialo con la voce calcola il turno 1."
        assert "GT   0.0% TT   0.0% " in principale._testo_pie_di_pagina
        assert finestre == []
