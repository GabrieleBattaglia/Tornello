"""L'installatore (issue 93): la ricetta Tornello.iss, setup_maker.py e la
versione in App installate. Inno Setup qui non parte, il registro e' finto, e
quello vero non si tocca. Lo zip e l'installatore lasciano fuori gli stessi
dati, confrontati coi nomi che i moduli di Tornello scrivono davvero."""

import ast
import fnmatch
import glob
import inspect
import os
import re
import runpy
import types
import zipfile

import pytest

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINGUE = ("italiano", "english", "espanol", "francais", "portugues")
# Quello che Tornello scrive accanto all'eseguibile. I nomi che stanno in una
# costante del programma si controllano in test_i_nomi_sono_quelli_veri.
DATI = (
    "Tornello - Players_db.json",
    "Tornello - Players_db.txt",
    "Tornello - Settings.json",
    "Tornello - Autunneo2.json",
    "Tornello - Autunneo2 - Classifica.txt",
    "Tornello - Autunneo2 - Turno corrente.txt",
    "Tornello - Autunneo2 - Calendario.ics",
    "Autunneo2 - raccolta partite.pgn",
    "Autunneo2 - games collection.pgn",
    "selected_language.json",
    "fide_ratings.db",
    "fide_ratings.db.import",
    "fide_ratings.db-wal",
    "fide_ratings.db-shm",
    "fide_ratings_local.json",
    "error.log",
    "auto_updater_error.log",
    ".tornello_abc.tmp",
    "Tornello.zip",
    "Closed Tournaments/2026/12 Dicembre/Autunneo2/Tornello - Autunneo2.json",
    "backup/2026/12 Dicembre/Tornello - Autunneo2_x.json",
    "scambio_orologic/20261227-1.esito.json",
    "_internal/bbppairings/input_bbp.trf",
    "_internal/bbppairings/output_coppie.txt",
    "_internal/bbppairings/output_checklist.txt",
    "_internal/bbppairings/output_classifica.txt",
    "_internal/bbppairings/output_error.txt",
)
PROGRAMMA = (
    "tornello.exe",
    "_internal/base_library.zip",
    "_internal/MANUALE.txt",
    "_internal/Acu_Collection.json",
    "_internal/bbppairings/bbpPairings.exe",
    "_internal/bbppairings/README-BBPpairings.txt",
    "_internal/locales/en/LC_MESSAGES/messages.mo",
)


@pytest.fixture(scope="module")
def ricetta():
    with open(os.path.join(RADICE, "Tornello.iss"), encoding="utf-8-sig") as file:
        return file.read()


@pytest.fixture
def importa(monkeypatch):
    monkeypatch.syspath_prepend(RADICE)

    def _importa(nome):
        return __import__(nome)

    return _importa


def _chiamate(nome):
    """Le chiamate a quella funzione nel blocco d'avvio di tornello.py."""
    with open(os.path.join(RADICE, "tornello.py"), encoding="utf-8") as file:
        albero = ast.parse(file.read())
    avvio = next(nodo for nodo in albero.body if isinstance(nodo, ast.If) and "__main__" in ast.dump(nodo.test))
    return [nodo for nodo in ast.walk(avvio) if isinstance(nodo, ast.Call) and getattr(nodo.func, "attr", None) == nome]


def _sezione(testo, nome):
    """Le righe di una sezione della ricetta, senza i commenti."""
    dentro = testo.split(f"\n[{nome}]\n", 1)[1].split("\n[", 1)[0]
    return [riga for riga in dentro.splitlines() if riga and not riga.startswith(";")]


def _appid(testo):
    return re.search(r"^AppId=\{\{([0-9A-Fa-f-]{36})\}", testo, re.MULTILINE).group(1).upper()


def _esclusi(testo):
    riga = next(riga for riga in testo.splitlines() if riga.startswith('Source: "dist\\tornello\\*"'))
    return re.search(r'Excludes: "([^"]*)"', riga).group(1).split(",")


def _fuori_dall_installatore(nome, motivi):
    """La regola di Inno Setup: con la barra davanti il motivo parte dalla
    cartella del pacchetto, e un motivo di cartella la salta intera."""
    pezzi = nome.replace("/", "\\").split("\\")
    percorsi = ["\\" + "\\".join(pezzi[: fine + 1]) for fine in range(len(pezzi))]
    return any(
        percorso.count("\\") == motivo.count("\\") and fnmatch.fnmatch(percorso.lower(), motivo.lower())
        for percorso in percorsi
        for motivo in motivi
    )


class TestRicetta:
    def test_l_identita_e_solo_di_tornello(self, ricetta, importa):
        mio = _appid(ricetta)
        # Scritta anche qui: cambiarla lascerebbe due Tornello in App installate.
        assert mio == "AA977202-43D2-4037-A582-8B7200E4FE9C"
        installazione = importa("installazione")
        assert installazione.CHIAVE.endswith("\\{" + mio + "}_is1")
        altri = [percorso for percorso in glob.glob(os.path.join(os.path.dirname(RADICE), "*", "*.iss")) if os.path.basename(percorso) != "Tornello.iss"]
        for percorso in altri:
            with open(percorso, encoding="utf-8-sig") as file:
                assert _appid(file.read()) != mio, percorso

    def test_i_mutex_sono_quelli_di_tornello_aperto(self, ricetta, importa):
        """La finestra tiene il suo, che Orologic guarda, e la riga di comando
        un altro: senza, disinstallando si toglierebbero i file da sotto."""
        finestra = inspect.signature(importa("ponte_orologic").tieni_il_mutex).parameters["nome"].default
        presi = [chiamata.args[0].value if chiamata.args else finestra for chiamata in _chiamate("tieni_il_mutex")]
        assert sorted(presi) == ["Tornello", "TornelloConsole"]
        assert "\nAppMutex=Tornello,TornelloConsole\n" in ricetta

    def test_i_dati_restano_fuori_e_il_programma_entra(self, ricetta):
        motivi = _esclusi(ricetta)
        assert [nome for nome in DATI if not _fuori_dall_installatore(nome, motivi)] == []
        assert [nome for nome in PROGRAMMA if _fuori_dall_installatore(nome, motivi)] == []

    def test_la_disinstallazione_non_tocca_i_dati(self, ricetta):
        """Si toglie solo _internal, e la cartella se e' vuota: nella ricetta
        non c'e' nessun altro comando che cancelli."""
        assert "DelTree" not in ricetta
        assert "DeleteFile" not in ricetta

    @pytest.mark.parametrize("sezione", ["InstallDelete", "UninstallDelete"])
    def test_si_toglie_tutto_il_programma_di_prima_e_basta(self, ricetta, sezione):
        """Installando, un manifesto rimasto dallo zip farebbe cancellare a
        pulisci_residui i file nuovi, al primo avvio."""
        assert _sezione(ricetta, sezione) == [f'Type: filesandordirs; Name: "{{app}}\\{cartella}"' for cartella in ("_internal", "_internal_vecchio")]

    def test_ogni_frase_c_e_in_ogni_lingua(self, ricetta):
        assert re.findall(r'^Name: "(\w+)"; MessagesFile:', ricetta, re.MULTILINE) == list(LINGUE)
        frasi = {}
        for lingua, nome, testo in re.findall(r"^(\w+)\.(\w+)=(.+)$", ricetta, re.MULTILINE):
            frasi.setdefault(nome, {})[lingua] = testo
        assert set(frasi) == {"SelectDirBrowseLabel", "ConfirmUninstall", "UninstalledMost", "AltroProgramma", "TornelloCeGia", "IDatiRestano"}
        for nome, testi in frasi.items():
            assert sorted(testi) == sorted(LINGUE), nome
            assert len(set(testi.values())) == len(LINGUE), nome
            # Il nome del programma, o la cartella, dove la frase ne ha bisogno.
            assert all(("%1" in testo) == (nome != "SelectDirBrowseLabel") for testo in testi.values()), nome

    def test_il_portoghese_e_quello_del_programma(self, ricetta):
        """Il catalogo locales/pt e' in portoghese del Brasile."""
        assert "Languages\\BrazilianPortuguese.isl" in ricetta

    def test_la_cartella_scelta_resta_quella(self, ricetta):
        """Di serie Inno Setup aggiunge Tornello in coda alla cartella scelta
        con Sfoglia: chi indica la sua finirebbe in una nuova, senza dati."""
        assert "\nAppendDefaultDirName=no\n" in ricetta
        assert "\nDirExistsWarning=no\n" in ricetta
        # E la pagina c'e' sempre, anche per chi ha gia' installato altrove.
        assert "\nDisableDirPage=no\n" in ricetta

    def test_a_meta_copia_non_si_annulla(self, ricetta):
        """_internal di prima a quel punto non c'e' gia' piu'."""
        assert "\nAllowCancelDuringInstall=no\n" in ricetta


class TestZip:
    def test_lo_zip_lascia_fuori_gli_stessi_dati(self, importa, tmp_path, monkeypatch):
        zip_maker = importa("zip_maker")
        dist = tmp_path / "dist" / "tornello"
        for nome in (*DATI, *PROGRAMMA):
            file = dist / nome
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("x", encoding="utf-8")
        archivio = tmp_path / "Tornello.zip"
        zip_maker.togli_i_file_del_motore(str(dist))
        zip_maker.crea_archivio_release("Tornello", cartella_dist=str(dist), archivio=str(archivio), escludi=zip_maker.FUORI, silenzioso=True)
        with zipfile.ZipFile(archivio) as zip_:
            dentro = set(zip_.namelist())
        assert dentro == {*PROGRAMMA, "_internal/manifesto.txt"}

    def test_i_due_elenchi_sono_lo_stesso(self, ricetta, importa):
        """Un motivo aggiunto da una parte sola non si noterebbe. Registri,
        temporanei, copie e zip crea_archivio_release li salta da se'."""
        motivi = {motivo.lstrip("\\") for motivo in _esclusi(ricetta)}
        del_setup = {motivo for motivo in motivi if not motivo.startswith("_internal") and not motivo.endswith("\\*")}
        dello_zip = {motivo.rstrip("/") for motivo in importa("zip_maker").FUORI}
        assert del_setup == dello_zip | {"*.log", "*.tmp", "*.bak", "*.zip"}
        cartelle = {motivo.rstrip("/") for motivo in importa("zip_maker").FUORI if motivo.endswith("/")}
        assert {motivo[:-2] for motivo in motivi if motivo.endswith("\\*")} == cartelle

    def test_i_nomi_sono_quelli_veri(self, importa):
        config, ponte = importa("config"), importa("ponte_orologic")
        from gui.settings import SETTINGS_FILE

        costanti = (config.PLAYER_DB_FILE, config.PLAYER_DB_TXT_FILE, config.FIDE_DB_LOCAL_FILE, config.FIDE_DB_JSON_LEGACY, SETTINGS_FILE)
        assert {os.path.basename(percorso) for percorso in costanti} <= set(DATI)
        del_motore = (config.BBP_INPUT_TRF, config.BBP_OUTPUT_COUPLES, config.BBP_OUTPUT_CHECKLIST)
        assert {"_internal/bbppairings/" + os.path.basename(percorso) for percorso in del_motore} <= set(DATI)
        assert set(importa("zip_maker").FILE_DEL_MOTORE) == {nome.split("/")[-1] for nome in DATI if nome.startswith("_internal")}
        cartelle = {nome.split("/")[0] for nome in DATI if "/" in nome}
        assert {os.path.basename(config.ARCHIVED_TOURNAMENTS_DIR), ponte.NOME_DELLA_CARTELLA, "backup"} <= cartelle


class TestSetupMaker:
    @pytest.fixture
    def progetto(self, importa, tmp_path, monkeypatch):
        """setup_maker con una cartella di scarto e senza lanciare niente."""
        setup_maker = importa("setup_maker")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "version.py").write_text('__version__ = "1.2.3"\n', encoding="utf-8")
        iscc = tmp_path / "ISCC.exe"
        iscc.write_text("", encoding="utf-8")
        lanciati = []

        def finto(comando, **opzioni):
            lanciati.append((comando, opzioni))
            if finto.scrive:
                (tmp_path / "Tornello-Setup.exe").write_text("nuovo", encoding="utf-8")
            return types.SimpleNamespace(returncode=finto.codice)

        finto.codice = 0
        finto.scrive = True
        (tmp_path / "Tornello-Setup.exe").write_text("di prima", encoding="utf-8")
        monkeypatch.setattr(setup_maker, "RADICE", str(tmp_path))
        monkeypatch.setattr(setup_maker.subprocess, "run", finto)
        monkeypatch.setenv(setup_maker.VARIABILE_DEL_COMPILATORE, str(iscc))
        return types.SimpleNamespace(modulo=setup_maker, radice=tmp_path, iscc=str(iscc), lanciati=lanciati, finto=finto)

    def _eseguibile(self, progetto, eta=0):
        exe = progetto.radice / "dist" / "tornello" / "tornello.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("", encoding="utf-8")
        quando = os.path.getmtime(progetto.radice / "src" / "version.py") - eta
        os.utime(exe, (quando, quando))

    def test_passa_la_versione_al_compilatore(self, progetto, capsys):
        self._eseguibile(progetto)
        assert progetto.modulo.compilatore() == progetto.iscc
        assert progetto.modulo.main() == 0
        assert progetto.lanciati == [([progetto.iscc, "/Q", "/DVersione=1.2.3", "Tornello.iss"], {"cwd": str(progetto.radice), "check": False})]
        assert "Tornello-Setup.exe, versione 1.2.3" in capsys.readouterr().out

    def test_dice_se_il_compilatore_non_riesce(self, progetto, capsys):
        self._eseguibile(progetto)
        progetto.finto.codice, progetto.finto.scrive = 2, False
        assert progetto.modulo.main() == 2
        assert "codice 2" in capsys.readouterr().out
        progetto.finto.codice = 0
        assert progetto.modulo.main() == 1
        assert "non c'e'" in capsys.readouterr().out
        # Quello della release di prima, col nome uguale, non resta accanto allo zip.
        assert not (progetto.radice / "Tornello-Setup.exe").exists()

    def test_senza_compilatore_o_senza_pacchetto_si_ferma(self, progetto, monkeypatch, capsys):
        assert progetto.modulo.main() == 1
        assert "tornello.exe" in capsys.readouterr().out
        monkeypatch.setattr(progetto.modulo, "compilatore", lambda: None)
        assert progetto.modulo.main() == 1
        assert "TORNELLO_ISCC" in capsys.readouterr().out
        assert progetto.lanciati == []
        assert not (progetto.radice / "Tornello-Setup.exe").exists()

    @pytest.mark.parametrize(("variabile", "sotto"), [("LOCALAPPDATA", "Programs"), ("PROGRAMFILES(X86)", ""), ("PROGRAMFILES", "")])
    def test_trova_il_compilatore_dove_si_installa(self, progetto, monkeypatch, tmp_path, variabile, sotto):
        monkeypatch.delenv("TORNELLO_ISCC")
        monkeypatch.setattr(progetto.modulo.shutil, "which", lambda _nome: None)
        for nome in ("LOCALAPPDATA", "PROGRAMFILES(X86)", "PROGRAMFILES"):
            monkeypatch.delenv(nome, raising=False)
        assert progetto.modulo.compilatore() is None
        iscc = tmp_path / "programmi" / sotto / "Inno Setup 6" / "ISCC.exe"
        iscc.parent.mkdir(parents=True)
        iscc.write_text("", encoding="utf-8")
        monkeypatch.setenv(variabile, str(tmp_path / "programmi"))
        assert progetto.modulo.compilatore() == str(iscc)

    def test_un_pacchetto_piu_vecchio_della_versione_non_passa(self, progetto, capsys):
        self._eseguibile(progetto, eta=60)
        assert progetto.modulo.main() == 1
        assert "Ricompila" in capsys.readouterr().out
        assert progetto.lanciati == []

    def test_la_versione_e_quella_vera(self, importa):
        vera = runpy.run_path(os.path.join(RADICE, "src", "version.py"))["__version__"]
        assert importa("setup_maker").versione() == vera
        with open(os.path.join(RADICE, "ChangeLog.txt"), encoding="utf-8") as file:
            assert file.read().split("\n", 3)[2].startswith(vera + " ")


class Registro:
    """winreg finto: una chiave sola, coi suoi valori."""

    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1
    KEY_WRITE = 2
    REG_SZ = 1

    def __init__(self, chiave, valori=None):
        self.chiave = chiave
        self.valori = valori

    def OpenKey(self, radice, chiave, _riservato, accesso):
        if self.valori is None or chiave != self.chiave or radice != "HKCU":
            raise OSError("chiave assente")
        self.accesso = accesso
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_eccezione):
        return False

    def QueryValueEx(self, _chiave, nome):
        if nome not in self.valori:
            raise OSError(nome)
        return self.valori[nome], self.REG_SZ

    def SetValueEx(self, _chiave, nome, _riservato, tipo, valore):
        if not self.accesso & self.KEY_WRITE:
            raise PermissionError(nome)
        assert tipo == self.REG_SZ
        self.valori[nome] = valore


class TestVersioneInAppInstallate:
    def test_si_corregge_solo_nella_sua_cartella(self, importa):
        installazione = importa("installazione")
        registro = Registro(installazione.CHIAVE, {"InstallLocation": "C:\\Programmi\\Tornello\\", "DisplayVersion": "12.3.0"})
        assert installazione.aggiorna_la_versione("12.4.0", "c:\\programmi\\tornello", registro)
        assert registro.valori["DisplayVersion"] == "12.4.0"
        # Gia' giusta non si riscrive, e una copia portatile altrove non la tocca.
        assert not installazione.aggiorna_la_versione("12.4.0", "C:\\Programmi\\Tornello", registro)
        assert not installazione.aggiorna_la_versione("12.5.0", "D:\\Scacchi\\Tornello", registro)
        assert registro.valori["DisplayVersion"] == "12.4.0"

    def test_senza_installazione_non_succede_niente(self, importa):
        installazione = importa("installazione")
        assert not installazione.aggiorna_la_versione("12.4.0", "C:\\Programmi\\Tornello", Registro(installazione.CHIAVE))
        assert not installazione.aggiorna_la_versione("12.4.0", "C:\\Programmi\\Tornello", None)

    def test_dai_sorgenti_non_si_guarda_nemmeno(self, importa, monkeypatch):
        installazione = importa("installazione")
        chiamate = []
        monkeypatch.setattr(installazione, "aggiorna_la_versione", lambda *argomenti: chiamate.append(argomenti) or True)
        assert installazione.all_avvio("registro") is False
        assert chiamate == []
        monkeypatch.setattr(installazione.sys, "frozen", True, raising=False)
        assert installazione.all_avvio("registro") is True
        assert chiamate == [(installazione.__version__, installazione.user_data_path(""), "registro")]

    def test_tornello_la_chiama_per_tutte_e_due_le_facce(self):
        avvio = _chiamate("all_avvio")
        assert len(avvio) == 1
        assert avvio[0].lineno < min(chiamata.lineno for chiamata in _chiamate("tieni_il_mutex"))
