"""I guasti che fino alla 12.3.0 si leggevano soltanto nella finestra nera
(issue 100): in error.log, e quelli che contano in un messaggio della finestra,
una volta sola finche' non tornano a posto."""

import ast
import importlib.util
import os
import sys

import pytest
from conftest import CARTELLA_SRC, RADICE, moduli_di_tornello
from test_canc_sui_turni import _apri, _torneo_vero
from test_numeri_nel_file import _aperto, finestre, principale, suoni  # noqa: F401 - fixture

TITOLO = "Qualcosa non è riuscito"
RIPROVA = " Tornello ci riprova a ogni salvataggio."
CHIUDILO = " Se un altro programma tiene aperto il file, chiudilo."


def _log():
    from config import user_data_path

    percorso = user_data_path("error.log")
    if not os.path.exists(percorso):
        return ""
    with open(percorso, encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def detti(principale, finestre, suoni, monkeypatch):  # noqa: F811
    """Una funzione che lascia parlare la finestra, come farebbe il ciclo
    degli eventi, e dice che cosa ha detto."""
    import wx

    rinviate = []
    monkeypatch.setattr(wx, "CallAfter", lambda funzione, *a, **k: rinviate.append((funzione, a)))

    def ascolta():
        finestre.clear()
        suoni.clear()
        for funzione, argomenti in rinviate:
            if argomenti[:1] == (principale._di_gli_avvisi,):
                funzione(*argomenti)
        rinviate.clear()
        assert ("errore" in suoni) == bool(finestre)
        assert all(titolo == TITOLO for titolo, _testo in finestre)
        return [testo for _titolo, testo in finestre]

    return ascolta


class TestIlRegistro:
    def test_un_guasto_si_scrive_una_volta(self, capsys):
        import avvisi

        for _volta in range(3):
            avvisi.guasto("Elo che non è un numero")
        avvisi.guasto("un altro")
        assert (_log().count("Elo che non è un numero, 20"), _log().count("un altro, 20")) == (1, 1)
        assert "Traceback" not in _log() and "NoneType" not in _log()
        assert capsys.readouterr().out.count("Elo che non è un numero") == 3

    def test_con_l_errore_di_python(self):
        import avvisi

        try:
            int("tre")
        except ValueError:
            avvisi.guasto("un conto")
        assert "ValueError: invalid literal" in _log()

    def test_senza_uno_schermo_su_cui_stampare(self, monkeypatch):
        """Nel pacchetto senza finestra nera sys.stdout e' None."""
        import avvisi

        monkeypatch.setattr(sys, "stdout", None)
        avvisi.guasto("nel pacchetto")
        assert "nel pacchetto" in _log()

    def test_si_ridice_soltanto_dopo_che_e_tornato_a_posto(self):
        import avvisi

        chiamate = []
        avvisi.ascolta(lambda: chiamate.append(1))
        for _volta in range(2):
            avvisi.da_dire("file", "non si scrive")
        assert (avvisi.in_attesa(), avvisi.in_attesa(), len(chiamate)) == (["non si scrive"], [], 1)
        avvisi.a_posto("file")
        avvisi.da_dire("file", "non si scrive")
        avvisi.da_dire(None, "ogni volta")
        avvisi.da_dire(None, "ogni volta")
        assert avvisi.in_attesa() == ["non si scrive", "ogni volta", "ogni volta"]

    def test_nessun_altro_modulo_stampa(self):
        """Una riga stampata non la vede nessuno: chi ha qualcosa da dire
        passa da avvisi."""
        stampe = []
        for cartella, _sotto, nomi in os.walk(CARTELLA_SRC):
            for nome in nomi:
                percorso = os.path.join(cartella, nome)
                if not nome.endswith(".py") or nome == "avvisi.py":
                    continue
                with open(percorso, encoding="utf-8") as f:
                    albero = ast.parse(f.read())
                stampe += [f"{nome}:{n.lineno}" for n in ast.walk(albero) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("print", "input", "traceback.print_exc")]
        assert stampe == []


class TestIReport:
    def test_la_classifica_e_il_turno_che_non_si_scrivono(self, principale, detti):  # noqa: F811
        """Con una cartella al posto dei due file: il primo salvataggio li
        dice tutti e due in un messaggio solo, il secondo tace, e dopo che si
        sono scritti il messaggio puo' tornare."""
        from config import user_data_path

        aperto = _aperto(principale)
        turno = aperto.classifica.replace("Classifica", "Turno corrente")
        for file in (aperto.classifica, turno):
            if os.path.exists(file):
                os.remove(file)
            os.mkdir(file)
        assert user_data_path("") in turno

        principale._save_state()
        (testo,) = detti()
        righe = testo.split("\n")
        assert [r.split(" nel file ")[0] for r in righe] == ["Il turno corrente non si è potuto scrivere", "La classifica non si è potuta scrivere"]
        assert f" nel file {turno}: " in righe[0] and f" nel file {aperto.classifica}: " in righe[1]
        assert all(r.endswith("." + RIPROVA + CHIUDILO) for r in righe)
        assert all(r in _log() for r in righe)

        principale._save_state()
        assert detti() == []

        os.rmdir(aperto.classifica)
        principale._save_state()
        assert detti() == [] and os.path.isfile(aperto.classifica)
        os.remove(aperto.classifica)
        os.mkdir(aperto.classifica)
        principale._save_state()
        (testo,) = detti()
        assert testo.startswith("La classifica ") and "\n" not in testo

    def test_i_dettagli_di_un_turno(self, principale, detti, cestino_finto):  # noqa: F811
        from reports import append_completed_round_to_history_file, file_dei_dettagli_del_turno

        torneo, _fotografie, _ritirato = _torneo_vero(abbinati=2)
        percorso = file_dei_dettagli_del_turno(torneo, 1)
        os.remove(percorso)
        os.mkdir(percorso)
        append_completed_round_to_history_file(torneo, 1)
        (testo,) = detti()
        assert testo.startswith(f"I dettagli del turno 1 non si sono potuti scrivere nel file {percorso}: ")
        assert testo.endswith(CHIUDILO) and RIPROVA not in testo

    def test_un_errore_che_non_viene_dal_disco(self, principale, detti, monkeypatch):  # noqa: F811
        """Chiudere un altro programma non servirebbe a niente."""
        import reports

        aperto = _aperto(principale)

        def guasta(*_a, **_k):
            raise ValueError("un conto")

        monkeypatch.setattr(reports, "get_standings_text", guasta)
        reports.save_standings_text(principale.current_tournament)
        reports.save_standings_text(principale.current_tournament)
        frase = f"La classifica non si è potuta scrivere nel file {aperto.classifica}: un conto."
        assert detti() == [frase + RIPROVA]
        assert "ValueError: un conto" in _log()
        # Quella finale si scrive una volta sola: si dice anche se la stessa
        # classifica aveva gia' avuto il suo avviso, e senza promesse.
        reports.save_standings_text(principale.current_tournament, final=True)
        assert detti() == [frase]

    def test_la_cartella_che_non_si_raggiunge(self, principale, detti):  # noqa: F811
        """Una volta sola, anche con piu' report e piu' salvataggi."""
        from test_utils import _unita_che_non_esiste

        from config import user_data_path

        _aperto(principale)
        unita = _unita_che_non_esiste()
        principale.current_tournament["custom_save_path"] = unita + "\\Tornei"
        principale._save_state()
        principale._save_state()
        assert detti() == [f"L'unità '{unita}' non è disponibile. Uso la cartella di default: '{os.path.abspath(user_data_path(''))}'."]

    def test_una_cartella_creata_non_e_un_guasto(self, tmp_path):
        import avvisi
        from reports import cartella_dei_report

        nuova = tmp_path / "Nuova"
        assert cartella_dei_report({"custom_save_path": str(nuova)}) == str(nuova)
        assert nuova.is_dir() and avvisi.in_attesa() == [] and _log() == ""


class TestLaFinestra:
    def test_la_copia_prima_della_time_machine(self, principale, detti, monkeypatch, cestino_finto):  # noqa: F811
        import avvisi
        import tournament
        import utils

        torneo, _fotografie, _ritirato = _torneo_vero()
        _apri(principale, torneo)
        detti()
        monkeypatch.setattr(utils, "create_backup", lambda *a, **k: False)
        vero = tournament.save_tournament
        monkeypatch.setattr(tournament, "save_tournament", lambda *a, **k: False)
        principale.on_rollback_round(None)
        assert principale.current_tournament["current_round"] == 4
        assert avvisi.in_attesa() == []
        monkeypatch.setattr(tournament, "save_tournament", vero)
        principale.on_rollback_round(None)
        assert principale.current_tournament["current_round"] == 3
        assert detti() == ["La copia di sicurezza di prima della Time Machine non è riuscita, e la Time Machine è andata avanti lo stesso."]

    def test_una_partita_in_pgn_che_non_si_legge(self, principale, monkeypatch):  # noqa: F811
        """Il risultato si registra, e il PGN resta com'e'."""
        import chess.pgn
        from test_data_del_pgn import PGN_SENZA_DATA, TestFinestraDelRisultato

        import avvisi

        def guasta(_file):
            raise ValueError("mossa impossibile")

        monkeypatch.setattr(chess.pgn, "read_game", guasta)
        assert TestFinestraDelRisultato()._conferma(principale, monkeypatch, PGN_SENZA_DATA) == PGN_SENZA_DATA
        assert avvisi.in_attesa() == ["La partita in PGN non si è potuta leggere: mossa impossibile. Resta scritta come l'hai incollata, senza i dati del torneo."]

    def test_mai_sopra_un_altra_finestra(self, principale, detti, monkeypatch):  # noqa: F811
        import wx

        import avvisi

        rimandate = []
        monkeypatch.setattr(wx, "CallLater", lambda ms, funzione, *a: rimandate.append((funzione, a)))
        monkeypatch.setattr(principale, "_finestra_libera", lambda: False)
        avvisi.da_dire(None, "aspetta")
        assert detti() == [] and len(rimandate) == 1
        monkeypatch.setattr(principale, "_finestra_libera", lambda: True)
        funzione, argomenti = rimandate[0]
        funzione(*argomenti)
        assert avvisi.in_attesa() == []


class TestLAvvio:
    @pytest.fixture
    def avvio(self, monkeypatch, app_grafica):
        """tornello.py caricato come modulo, senza eseguirne l'avvio. Il suo
        gestore delle eccezioni e il percorso dei moduli tornano com'erano."""
        import wx

        monkeypatch.setattr(sys, "excepthook", sys.excepthook)
        monkeypatch.setattr(sys, "path", list(sys.path))
        specifica = importlib.util.spec_from_file_location("tornello_avvio", os.path.join(RADICE, "tornello.py"))
        modulo = importlib.util.module_from_spec(specifica)
        specifica.loader.exec_module(modulo)
        modulo.detti = []
        monkeypatch.setattr(wx, "App", lambda *a: type("App", (), {"Destroy": lambda self: None})())
        monkeypatch.setattr(wx, "MessageBox", lambda testo, titolo, *a: modulo.detti.append((titolo, testo)))
        return modulo

    def test_la_cartella_del_motore_che_non_si_crea(self, avvio, tmp_path, monkeypatch):
        """Fino alla 12.3.0 Tornello si chiudeva senza che nessuna finestra
        dicesse perche'."""
        occupato = tmp_path / "bbppairings"
        occupato.write_text("un file al suo posto", encoding="utf-8")
        monkeypatch.setattr(avvio, "BBP_SUBDIR", str(occupato))
        assert avvio.prepara_la_cartella_del_motore() is False
        ((titolo, testo),) = avvio.detti
        assert titolo == "Cartella del motore non creata"
        assert testo.startswith("Tornello non può creare la cartella del motore") and str(occupato) in testo

    def test_la_cartella_del_motore_nasce(self, avvio, tmp_path, monkeypatch):
        monkeypatch.setattr(avvio, "BBP_SUBDIR", str(tmp_path / "bbppairings"))
        assert avvio.prepara_la_cartella_del_motore() is True
        assert avvio.prepara_la_cartella_del_motore() is True
        assert (tmp_path / "bbppairings").is_dir() and avvio.detti == []

    def test_la_cartella_del_programma_che_non_si_scrive(self, avvio, monkeypatch):
        import utils

        monkeypatch.setattr(utils, "cartella_scrivibile", lambda _cartella: False)
        assert avvio.verifica_permessi_di_scrittura() is False
        assert [titolo for titolo, _testo in avvio.detti] == ["Cartella non scrivibile"]


class TestNienteFinestraNera:
    def test_il_motore_non_ne_apre_una(self, monkeypatch):
        """Un programma senza la sua ne aprirebbe una per il motore, a ogni
        turno."""
        import subprocess

        import engine

        chiesti = []

        def finto(comando, **opzioni):
            chiesti.append(opzioni["creationflags"])
            return subprocess.CompletedProcess(comando, 2, "", "")

        monkeypatch.setattr(engine.subprocess, "run", finto)
        assert engine.run_bbpairings_engine("")[0] is False
        assert chiesti == [subprocess.CREATE_NO_WINDOW]

    def test_nessun_modulo_della_riga_di_comando(self):
        import gui.main_frame  # noqa: F401

        assert not {"ui", "controller", "cli_adapter"} & {m.__name__ for m in moduli_di_tornello()}
        assert not [n for n in ("Players_DB.py", "Sync_DB.py", "consulta.py") if os.path.exists(os.path.join(RADICE, n))]
