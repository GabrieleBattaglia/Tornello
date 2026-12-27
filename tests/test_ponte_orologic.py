"""Il ponte con Orologic, senza finestra: il formato dei file, che e' un
contratto fra due programmi, la ricerca di Orologic, il lancio, lo stato di un
incarico e i controlli sull'esito prima di proporlo (issue 115)."""

import copy
import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

import ponte_orologic as ponte

QUI = pathlib.Path(__file__).parent
CONTRATTO = QUI / "contratto_tornello_orologic.json"
TROVA_VERO = ponte.trova


def _esempio():
    return json.loads(CONTRATTO.read_text(encoding="utf-8"))


def _torneo():
    """Il torneo da cui nasce l'incarico del contratto."""
    giocatori = {
        "ROSAN001": {"id": "ROSAN001", "last_name": "Rossi", "first_name": "Anna", "initial_elo": 1505.0},
        "FIDE_552017923": {"id": "FIDE_552017923", "last_name": "Müller", "first_name": "Jörg", "initial_elo": None},
    }
    return {
        "name": "Città d'Autunno",
        "site": "Online",
        "tournament_id": "CITTA_D_AUTUNNO",
        "start_date": "2026-11-02",
        "time_control": {"minutes": 45, "increment": 15, "pgn_value": "2700+15"},
        "players_dict": giocatori,
    }


def _partita():
    return {
        "id": 12,
        "round": 3,
        "white_player_id": "ROSAN001",
        "black_player_id": "FIDE_552017923",
        "result": None,
        "is_scheduled": True,
        "schedule_info": {"date": "2026-12-26", "time": "18:00", "channel": "WhatsApp", "arbiter": "Gabry", "arbiter_not_needed": False},
    }


PERCORSO = r"C:\Tornei\Tornello - Città d'Autunno.json"


@pytest.fixture
def incarico():
    return ponte.Incarico.nuovo(copy.deepcopy(_esempio()["incarico"]))


def _risponde(incarico, tipo, **cambi):
    dati = {**copy.deepcopy(_esempio()[tipo]), **cambi}
    pathlib.Path(incarico.file(tipo)).write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")


# Il contratto.


def test_l_incarico_si_scrive_come_nel_contratto():
    voluto = _esempio()["incarico"]
    dati = ponte.componi(_torneo(), PERCORSO, _partita(), "2.1", "Incontro 2, Bianco Alfieri & Torri, Nero Pedoni")
    assert dati["id"] != voluto["id"] and dati["programma"]["nome"] == "Tornello"
    for chiave in ("id", "quando", "programma"):
        dati[chiave] = voluto[chiave]
    assert dati == voluto
    # Nessun percorso intero: il formato si puo' portare altrove.
    assert ":\\" not in json.dumps(dati)


def test_le_risposte_del_contratto_si_leggono(incarico, monkeypatch):
    assert incarico.aggiorna() == "attesa"
    _risponde(incarico, "presa", processo=os.getpid())
    monkeypatch.setattr(ponte, "orologic_aperto", lambda: True)
    assert incarico.aggiorna() == "presa" and incarico.finestra_di_orologic() == 65550
    _risponde(incarico, "esito")
    assert incarico.aggiorna() == "esito"
    assert ponte.che_cosa_non_torna(incarico) is None


def test_la_ricevuta_e_l_annullo_come_nel_contratto(incarico, monkeypatch):
    esempio = _esempio()
    monkeypatch.setattr(ponte, "__version__", esempio["ricevuto"]["programma"]["versione"])
    monkeypatch.setattr(ponte, "_adesso", lambda: esempio["ricevuto"]["quando"])
    assert incarico.ricevi(65552) is True
    assert ponte.leggi_json(incarico.file("ricevuto")) == esempio["ricevuto"]
    assert incarico.ricevi(1) is False
    monkeypatch.setattr(ponte, "_adesso", lambda: esempio["annullato"]["quando"])
    incarico.annulla()
    assert ponte.leggi_json(incarico.file("annullato")) == esempio["annullato"]
    assert list(ponte.MOTIVI) == esempio["motivi"]


def test_il_contratto_e_lo_stesso_in_orologic():
    vicini = [QUI.parent.parent / nome / "tests" / CONTRATTO.name for nome in ("orologic_crossover", "orologic")]
    trovati = [vicino for vicino in vicini if vicino.is_file()]
    if not trovati:
        pytest.skip("il sorgente di Orologic non c'e'")
    assert json.loads(trovati[0].read_text(encoding="utf-8")) == _esempio()


# Che cosa entra nell'incarico.


@pytest.mark.parametrize(("tempo", "atteso"), [
    ({"minutes": 45, "increment": 15, "pgn_value": "2700+15"}, (45, 15)),
    ({"minutes": 60, "increment": 0, "pgn_value": "3600+0"}, (60, 0)),
    # Il ripiego della procedura guidata: nessuno ha scritto 60+0.
    ({"minutes": 60, "increment": 0}, None),
    ("Standard 40+20", None),
    ("Standard", None),
    (None, None),
    ({"minutes": 0, "increment": 10, "pgn_value": "0+10"}, None),
    ({"minutes": 2000, "increment": 0, "pgn_value": "120000+0"}, None),
])
def test_la_cadenza_letta_davvero(tempo, atteso):
    assert ponte.cadenza_letta({"time_control": tempo}) == atteso


def test_senza_programmazione_e_senza_arbitro():
    partita = _partita()
    partita["is_scheduled"] = False
    assert ponte.componi(_torneo(), PERCORSO, partita, 1)["programmazione"] is None
    partita["is_scheduled"] = True
    partita["schedule_info"].update(arbiter="Non necessario", arbiter_not_needed=True, channel=None)
    assert ponte.componi(_torneo(), PERCORSO, partita, 1)["programmazione"] == {"data": "2026-12-26", "ora": "18:00", "sala": "", "arbitro": ""}


# L'esito, prima di proporlo.


@pytest.mark.parametrize(("cambi", "codice"), [
    ({"id": "un-altro"}, "altra_partita"),
    ({"formato": 2}, "altra_partita"),
    ({"partita": {"turno": 1}}, "altra_partita"),
    ({"risultato": "*"}, "risultato"),
    ({"risultato": "1-0"}, "risultato"),
    ({"pgn": None}, "pgn"),
    ({"pgn": ""}, "pgn"),
    ({"semimosse": 5}, "pgn"),
])
def test_un_esito_che_non_torna_non_si_propone(incarico, cambi, codice):
    _risponde(incarico, "esito", **cambi)
    assert incarico.aggiorna() == "esito"
    assert ponte.che_cosa_non_torna(incarico) == codice


def test_un_pgn_rovinato_o_di_altri_non_si_propone(incarico):
    buono = _esempio()["esito"]["pgn"]
    for pgn, codice in ((buono.replace("Qh4#", "Qh9#"), "pgn"), (buono.replace("Rossi, Anna", "Verdi, Anna"), "altra_partita")):
        incarico.stato = None
        _risponde(incarico, "esito", pgn=pgn)
        incarico.aggiorna()
        assert ponte.che_cosa_non_torna(incarico) == codice


def test_gli_spazi_doppi_nei_nomi_non_fermano_l_esito(incarico):
    """Orologic mette i tag su una riga sola, con uno spazio solo."""
    incarico.tag["White"] = "Rossi,  Anna"
    _risponde(incarico, "esito")
    incarico.aggiorna()
    assert ponte.che_cosa_non_torna(incarico) is None


# Lo stato.


def test_una_chiusura_dice_il_motivo_e_l_esito_vince(incarico):
    _risponde(incarico, "chiuso")
    assert incarico.aggiorna() == "chiuso" and incarico.motivo == "rinuncia"
    incarico.stato = None
    _risponde(incarico, "esito")
    assert incarico.aggiorna() == "esito"


def test_un_orologic_finito_senza_rispondere_e_caduto(incarico):
    figlio = subprocess.Popen([sys.executable, "-c", "pass"])
    figlio.wait()
    _risponde(incarico, "presa", processo=figlio.pid)
    assert incarico.aggiorna() == "caduto"


def test_un_incarico_scritto_a_meta_non_resta(monkeypatch):
    """Se una scrittura non riesce non ne resta uno mai mandato, che il
    passaggio al prossimo raccoglierebbe."""
    prima = len(ponte.pendenti())
    dati = copy.deepcopy(_esempio()["incarico"])
    dati["id"] += "-meta"

    def _disco_pieno(*_argomenti, **_altri):
        raise OSError("disco pieno")

    monkeypatch.setattr(ponte.Incarico, "_scrivi", _disco_pieno)
    with pytest.raises(OSError, match="disco pieno"):
        ponte.Incarico.nuovo(dati, "E:/x/Tornello - X.json")
    assert len(ponte.pendenti()) == prima


def test_un_numero_di_processo_riusato_non_e_orologic(incarico):
    """Dopo un salto di corrente quel numero puo' essere di un altro
    programma: senza il mutex di Orologic la partita non e' piu' li'."""
    _risponde(incarico, "presa", processo=os.getpid())
    assert incarico.aggiorna() == "caduto"


def test_il_file_del_torneo_sparito(tmp_path):
    torneo = tmp_path / "posto" / "Tornello - X.json"
    torneo.parent.mkdir()
    torneo.write_text("{}", encoding="utf-8")
    incarico = ponte.Incarico.nuovo(copy.deepcopy(_esempio()["incarico"]), str(torneo))
    assert not incarico.torneo_sparito
    # Dove sta il torneo resta un fatto di Tornello, fuori dall'incarico.
    assert str(tmp_path) not in pathlib.Path(incarico.percorso).read_text(encoding="utf-8")
    torneo.unlink()
    assert incarico.torneo_sparito
    torneo.parent.rmdir()
    assert not incarico.torneo_sparito


def test_chi_non_risponde_mai_e_muto(incarico, monkeypatch):
    monkeypatch.setattr(ponte, "ATTESA_DELLA_PRESA", 0)
    assert incarico.aggiorna() == "muto"


def test_un_orologic_uscito_subito_puo_aver_passato_la_partita(incarico):
    class Uscito:
        def poll(self):
            return 0

    incarico.processo = Uscito()
    assert incarico.aggiorna() == "attesa"
    incarico.nato -= ponte.ATTESA_DOPO_L_USCITA + 1
    assert incarico.aggiorna() == "muto"


def test_i_pendenti_sono_quelli_non_finiti(incarico):
    altro = copy.deepcopy(_esempio()["incarico"])
    altro["id"] = "20261226-100000-aaaaaa"
    secondo = ponte.Incarico.nuovo(altro)
    pathlib.Path(ponte.cartella(), "rotto.incarico.json").write_text("{", encoding="utf-8")
    pathlib.Path(ponte.cartella(), "copiato.incarico.json").write_text(json.dumps(altro), encoding="utf-8")
    assert [i.id for i in ponte.pendenti()] == [secondo.id, incarico.id]
    secondo.concludi()
    assert [i.id for i in ponte.pendenti()] == [incarico.id]
    incarico.annulla()
    assert ponte.pendenti() == []


def test_i_finiti_vecchi_si_mettono_da_parte_e_non_si_cancellano(incarico):
    _risponde(incarico, "esito")
    incarico.concludi()
    ponte.riordina()
    assert os.path.exists(incarico.file("esito"))
    vecchio = time.time() - 3 * 86400
    os.utime(incarico.file("concluso"), (vecchio, vecchio))
    ponte.riordina()
    assert os.listdir(ponte.cartella()) == ["conclusi"]
    assert sorted(os.listdir(os.path.join(ponte.cartella(), "conclusi"))) == [f"{incarico.id}.{tipo}.json" for tipo in ("concluso", "esito", "incarico")]


def test_senza_la_cartella_non_succede_niente():
    assert ponte.pendenti() == []
    ponte.riordina()
    assert not os.path.exists(ponte.cartella())


def test_un_file_gia_scritto_non_si_sostituisce(tmp_path):
    percorso = str(tmp_path / "uno.json")
    assert ponte.scrivi_una_volta(percorso, {"n": 1}) is True
    assert ponte.scrivi_una_volta(percorso, {"n": 2}) is False
    assert ponte.leggi_json(percorso) == {"n": 1}


# La partita giusta.


def test_la_partita_si_riconosce_dai_giocatori(incarico):
    partita = _partita()
    assert ponte.e_la_partita(incarico, PERCORSO, partita)
    assert ponte.e_la_partita(incarico, PERCORSO.upper(), partita)
    for cambi in ({"round": 2}, {"id": 13}, {"white_player_id": "ALTRO"}, {"black_player_id": None}, {"result": "1-0"}):
        assert not ponte.e_la_partita(incarico, PERCORSO, {**partita, **cambi}), cambi
    assert not ponte.e_la_partita(incarico, r"C:\Tornei\Tornello - Altro.json", partita)


def test_la_proposta_per_la_finestra(incarico):
    ponte.STATO["incarico"] = incarico
    assert ponte.proposta(PERCORSO, _partita()) is None
    _risponde(incarico, "esito", confermato=False)
    incarico.aggiorna()
    proposta = ponte.proposta(PERCORSO, _partita())
    assert proposta["risultato"] == "0-1" and proposta["confermato"] is False and not proposta["senza_mosse"]
    assert "Qh4#" in proposta["pgn"]
    assert ponte.proposta(PERCORSO, {**_partita(), "id": 13}) is None


def test_senza_mosse_il_pgn_non_si_propone(incarico):
    ponte.STATO["incarico"] = incarico
    pgn = _esempio()["esito"]["pgn"].replace("1. f3 e5 2. g4 Qh4# 0-1", "0-1")
    _risponde(incarico, "esito", pgn=pgn, semimosse=0)
    incarico.aggiorna()
    assert ponte.che_cosa_non_torna(incarico) is None
    proposta = ponte.proposta(PERCORSO, _partita())
    assert proposta["senza_mosse"] and proposta["pgn"] == ""


# Trovare Orologic.


class Registro:
    """Un winreg finto, con l'Orologic installato in luogo, o senza."""

    HKEY_CURRENT_USER, KEY_READ = 1, 2

    def __init__(self, luogo=None, versione="9.26.0"):
        self.valori = {"InstallLocation": luogo, "DisplayVersion": versione}

    def OpenKey(self, *_argomenti):
        if self.valori["InstallLocation"] is None:
            raise FileNotFoundError(2, "La chiave non c'e'")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_errore):
        return False

    def QueryValueEx(self, _chiave, nome):
        return self.valori[nome], 1


def _mette(cartella, nome):
    cartella.mkdir(parents=True, exist_ok=True)
    (cartella / nome).write_text("", encoding="utf-8")
    return str(cartella / nome)


@pytest.fixture
def posti(tmp_path, monkeypatch):
    """Tornello in una cartella sua, con accanto quella di Orologic."""
    (tmp_path / "Tornello").mkdir()
    monkeypatch.setattr(ponte, "user_data_path", lambda relativo: os.path.join(str(tmp_path / "Tornello"), relativo))
    return tmp_path


def test_orologic_non_c_e(posti):
    assert TROVA_VERO(None, Registro()) is None
    assert TROVA_VERO(r"C:\sparito\orologic.exe", Registro(str(posti / "vuota"))) is None


def test_i_sorgenti_cercano_prima_i_sorgenti(posti, monkeypatch):
    installato = _mette(posti / "Programmi", "orologic.exe")
    registro = Registro(str(posti / "Programmi") + "\\")
    assert TROVA_VERO(None, registro) == installato
    sorgente = _mette(posti / "orologic", "orologic.py")
    accanto = _mette(posti / "orologic", "orologic.exe")
    assert TROVA_VERO(None, registro) == sorgente
    monkeypatch.setattr(ponte, "e_compilato", lambda: True)
    assert TROVA_VERO(None, registro) == installato
    assert TROVA_VERO(None, Registro()) == accanto


def test_quello_indicato_dall_arbitro_viene_prima(posti):
    _mette(posti / "orologic", "orologic.py")
    scelto = _mette(posti / "altrove", "Orologic.exe")
    assert TROVA_VERO(scelto, Registro()) == scelto
    # Un altro programma no, anche se il file c'e'.
    assert TROVA_VERO(_mette(posti / "altrove", "altro.exe"), Registro()).endswith("orologic.py")


def test_la_versione_di_orologic(posti):
    sorgente = _mette(posti / "orologic", "orologic.py")
    assert ponte.versione(sorgente, Registro()) is None
    (posti / "orologic" / "orologic_modules").mkdir()
    (posti / "orologic" / "orologic_modules" / "version.py").write_text('X = 1\nVERSION = "9.25.1"\n', encoding="utf-8")
    assert ponte.versione(sorgente, Registro()) == (9, 25, 1) < ponte.OROLOGIC_MINIMO
    installato = _mette(posti / "Programmi", "orologic.exe")
    registro = Registro(str(posti / "Programmi") + "\\", "9.26.0")
    assert ponte.versione(installato, registro) == (9, 26, 0)
    # La copia portatile non lascia tracce.
    assert ponte.versione(_mette(posti / "chiavetta", "orologic.exe"), registro) is None


# Il lancio.


@pytest.fixture
def lanciati(monkeypatch):
    lanci = []

    class Processo:
        pid = 1

        def __init__(self, comando, **opzioni):
            lanci.append((comando, opzioni))

    monkeypatch.setattr(ponte.subprocess, "Popen", Processo)
    return lanci


def test_il_lancio_dell_eseguibile_e_dei_sorgenti(lanciati):
    ponte.lancia(r"C:\Programmi\Orologic\orologic.exe", r"C:\una cartella\x.incarico.json")
    ponte.lancia(r"E:\git\orologic\orologic.py", "x.incarico.json", r"C:\Python\python.exe")
    assert lanciati[0][0] == [r"C:\Programmi\Orologic\orologic.exe", "--incarico", r"C:\una cartella\x.incarico.json"]
    assert lanciati[1][0] == [r"C:\Python\python.exe", r"E:\git\orologic\orologic.py", "--incarico", "x.incarico.json"]
    # Con la finestra nera da cui parte Tornello, chiuderla lo ucciderebbe; un
    # eseguibile vecchio, di prima che Orologic avesse la finestra, si vede.
    assert [opzioni["creationflags"] for _comando, opzioni in lanciati] == [subprocess.CREATE_NEW_CONSOLE, subprocess.CREATE_NO_WINDOW]
    assert not any("shell" in opzioni for _comando, opzioni in lanciati)
    assert lanciati[0][1]["cwd"] == r"C:\Programmi\Orologic"


def test_dal_pacchetto_l_ambiente_si_ripulisce(monkeypatch, tmp_path):
    interno = str(tmp_path / "_internal")
    monkeypatch.setattr(sys, "_MEIPASS", interno, raising=False)
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "x")
    monkeypatch.setenv("PATH", os.pathsep.join([os.path.join(interno, "pywin32_system32"), r"C:\Windows"]))
    ambiente = ponte.ambiente_pulito()
    assert ambiente["PATH"] == r"C:\Windows"
    assert not [nome for nome in ambiente if nome.upper().startswith(("_PYI", "_MEI"))]
    assert ambiente["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_dai_sorgenti_il_python_e_quello_di_tornello(monkeypatch, tmp_path):
    assert ponte.interprete() == sys.executable
    monkeypatch.setattr(ponte, "e_compilato", lambda: True)
    monkeypatch.setenv("PATH", "")
    assert os.path.samefile(ponte.interprete(sys.executable), sys.executable)
    # Quello ricordato che non va piu' non si riusa.
    rotto = tmp_path / "python.exe"
    rotto.write_text("", encoding="utf-8")
    assert ponte.interprete(str(rotto)) is None


def test_dal_pacchetto_si_cerca_un_python_con_le_librerie(monkeypatch, tmp_path):
    """Il candidato vero, che risponde col suo percorso; uno che non parte e
    una cartella che non c'e' si saltano."""
    monkeypatch.setattr(ponte, "e_compilato", lambda: True)
    finto = tmp_path / "finto"
    finto.mkdir()
    (finto / "python.exe").write_text("non e' un programma", encoding="utf-8")
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "manca"), str(finto), os.path.dirname(sys.executable)]))
    trovato = ponte.interprete()
    assert trovato and os.path.samefile(trovato, sys.executable)
    monkeypatch.setenv("PATH", str(finto))
    assert ponte.interprete() is None


def test_il_mutex_di_tornello_e_quello_di_orologic(monkeypatch):
    monkeypatch.setattr(ponte, "_MUTEX", [])
    nome = f"tornello_prove_mutex_{os.getpid()}"
    assert ponte._mutex_preso(nome) is False
    ponte.tieni_il_mutex(nome)
    assert ponte._mutex_preso(nome) is True
    # Il nome vero e' deviato dal conftest: l'Orologic di Gabriele non conta.
    assert ponte.orologic_aperto() is False
    assert ponte.manda("x") is False


def test_senza_menu_aperti_non_c_e_un_menu():
    assert ponte.menu_aperto() is False


def test_nessun_messaggio_arriva_all_orologic_vero():
    from GBUtils import IstanzaUnica

    assert str(os.getpid()) in IstanzaUnica("Orologic").nome_della_pipe()
