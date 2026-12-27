# Tornello, il ponte con Orologic: trovarlo, dargli una partita, riavere il risultato.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
# 25/12/2026: nasce con la 12.2.0, issue 115.

"""Il crossover con Orologic, dal lato di Tornello (issue 115).

Orologic arbitra una partita del torneo con l'orologio e la scacchiera. I due
programmi restano due processi separati, e nessuno apre i dati dell'altro: si
parlano con file JSON nella cartella scambio_orologic, accanto a Tornello, che
sta fuori da git e dal pacchetto. Ogni incarico, cioe' una partita data a
Orologic, ha un identificativo, e un file per ogni passo:

  ID.incarico.json   Tornello: la partita, coi nomi e la cadenza
  ID.presa.json      Orologic: la partita e' in mano a quel processo
  ID.esito.json      Orologic: il risultato e il PGN
  ID.chiuso.json     Orologic: niente risultato per Tornello, e il motivo
  ID.ricevuto.json   Tornello: l'esito e' arrivato
  ID.annullato.json  Tornello: l'incarico non vale piu'
  ID.concluso.json   Tornello: l'incarico e' finito, e non si guarda piu'

Ogni file si scrive una volta sola e non si sostituisce mai, cosi' nessuno dei
due tocca un file che l'altro puo' avere aperto. Il formato e' un contratto:
l'esempio sta in tests/contratto_tornello_orologic.json, uguale nei due
repository, e le prove di tutti e due lo leggono e lo scrivono.

Il risultato che torna e' soltanto una proposta: lo registra l'arbitro dalla
finestra del risultato, per la strada di sempre. Qui non ci sono wx ne' frasi
per l'arbitro: le parole stanno in gui/orologic_frame.py.
"""

import contextlib
import ctypes
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid

try:
    import winreg
except ImportError:  # fuori da Windows non c'e'
    winreg = None

from config import user_data_path
from version import __version__

FORMATO = 1
NOME_DELLA_CARTELLA = "scambio_orologic"
SEGNO_DELL_INCARICO = ".incarico.json"
RISULTATI = ("1-0", "0-1", "1/2-1/2")
MOTIVI = ("occupato", "rinuncia", "interrotta", "non_salvata", "senza_risultato", "non_valido")
# La prima versione di Orologic che capisce un incarico: una piu' vecchia si
# aprirebbe come sempre, e la partita non arriverebbe mai.
OROLOGIC_MINIMO = (9, 26, 0)
FILE_DI_OROLOGIC = ("orologic.exe", "orologic.py")
# L'AppId dell'installatore di Orologic, col suffisso di Inno Setup.
CHIAVE_DI_OROLOGIC = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{2F02E0E5-F793-4397-A56B-B2BC5D0B4CEC}_is1"
# I limiti degli orologi di Orologic, come nel suo incarico.py.
MINUTI_MASSIMI = 23 * 60 + 59
INCREMENTO_MASSIMO = 300
ATTESA_DELLA_SCRITTURA = 2.0
PAUSA_DELLA_SCRITTURA = 0.05
# Dopo quanti secondi senza la presa in carico Tornello smette di aspettare.
# L'avvio di Orologic, misurato sul computer piu' lento, ne vuole tre, e la
# prima volta, a freddo, cinque.
ATTESA_DELLA_PRESA = 60
# Un Orologic che esce subito puo' aver passato la partita a quello gia'
# aperto: la presa di quello si aspetta ancora un po'.
ATTESA_DOPO_L_USCITA = 10
# I giorni dopo i quali i file di un incarico finito passano in conclusi.
GIORNI_DEI_CONCLUSI = 1

# Lo stato del ponte: dov'e' Orologic, e l'incarico in corso, uno per volta.
# Li tiene aggiornati la finestra principale; l'albero e la finestra del
# risultato li leggono da qui, senza toccare il disco.
STATO = {"orologic": None, "incarico": None}


def cartella():
    """La cartella di scambio. Si chiede a ogni chiamata, come tutti i
    percorsi dei dati."""
    return user_data_path(NOME_DELLA_CARTELLA)


# Trovare Orologic.


def _dal_registro(reg):
    """(cartella, versione) dell'Orologic installato, o (None, None)."""
    if reg is None:
        return None, None
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, CHIAVE_DI_OROLOGIC, 0, reg.KEY_READ) as chiave:
            luogo, _tipo = reg.QueryValueEx(chiave, "InstallLocation")
            try:
                versione_, _tipo = reg.QueryValueEx(chiave, "DisplayVersion")
            except OSError:
                versione_ = None
            return luogo, versione_
    except OSError:
        return None, None


def e_compilato():
    """Vero se Tornello gira dal pacchetto, e non dai sorgenti."""
    return bool(getattr(sys, "frozen", False))


def e_orologic(percorso):
    """Vero se il percorso e' un file che c'e' e che si chiama come
    l'eseguibile o il sorgente di Orologic."""
    return isinstance(percorso, str) and os.path.basename(percorso).lower() in FILE_DI_OROLOGIC and os.path.isfile(percorso)


def trova(ricordato=None, reg=winreg):
    """Dov'e' Orologic su questo computer, o None. Prima quello indicato
    dall'arbitro; poi, con la preferenza per quello dello stesso tipo di
    Tornello, il sorgente nella cartella orologic accanto a questa,
    l'eseguibile installato e quello nella stessa cartella accanto (decisione
    11.9)."""
    if e_orologic(ricordato):
        return ricordato
    installato, _versione = _dal_registro(reg)
    accanto = os.path.join(os.path.dirname(os.path.abspath(user_data_path("."))), "orologic")
    eseguibili = [os.path.join(luogo, "orologic.exe") for luogo in (installato, accanto) if luogo]
    sorgenti = [os.path.join(accanto, "orologic.py")]
    in_ordine = eseguibili + sorgenti if e_compilato() else sorgenti + eseguibili
    return next((os.path.normpath(percorso) for percorso in in_ordine if e_orologic(percorso)), None)


def _numeri(testo):
    trovato = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", testo or "")
    return tuple(int(numero) for numero in trovato.groups()) if trovato else None


def versione(percorso, reg=winreg):
    """La versione di quell'Orologic come tre numeri, o None se non si puo'
    sapere, come per la copia portatile."""
    posto = os.path.dirname(os.path.abspath(percorso))
    if percorso.lower().endswith(".py"):
        try:
            with open(os.path.join(posto, "orologic_modules", "version.py"), encoding="utf-8") as file:
                trovata = re.search(r'^VERSION = "([^"]+)"', file.read(), re.MULTILINE)
        except (OSError, ValueError):
            return None
        return _numeri(trovata.group(1)) if trovata else None
    installato, versione_ = _dal_registro(reg)
    if installato and os.path.normcase(os.path.normpath(installato)) == os.path.normcase(posto):
        return _numeri(versione_)
    return None


# Il lancio.

# Che cosa deve avere un Python per far girare i sorgenti di Orologic: il
# programma risponde col percorso dell'interprete vero, perche' quello di
# pyenv e' un file batch che gli sta in mezzo.
ESAME_DI_PYTHON = "import sys,importlib.util as u;print(sys.executable if all(u.find_spec(m) for m in ('wx','chess','GBUtils')) else '')"


def interprete(ricordato=None):
    """Il Python con cui lanciare i sorgenti di Orologic, o None. Dai sorgenti
    e' quello che fa girare Tornello; dal pacchetto, che non ne ha uno da
    prestare, il primo del PATH che abbia le librerie. L'esame costa un
    processo per candidato: si fa solo al lancio, e la risposta si ricorda."""
    if not e_compilato():
        return sys.executable
    candidati = [os.path.join(posto, nome) for posto in os.environ.get("PATH", "").split(os.pathsep) if posto for nome in ("python.exe", "python.bat", "py.exe")]
    # Anche quello ricordato si riesamina: puo' avere perso le librerie.
    if isinstance(ricordato, str):
        candidati.insert(0, ricordato)
    visti = set()
    for candidato in candidati:
        if os.path.normcase(candidato) in visti or not os.path.isfile(candidato):
            continue
        visti.add(os.path.normcase(candidato))
        try:
            with _senza_le_mie_dll():
                esito = subprocess.run(
                    [candidato, "-c", ESAME_DI_PYTHON],
                    capture_output=True, text=True, timeout=20, check=False, env=ambiente_pulito(), creationflags=subprocess.CREATE_NO_WINDOW,
                )
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        righe = esito.stdout.strip().splitlines()
        vero = righe[-1].strip() if righe else ""
        if os.path.isfile(vero):
            return vero
    return None


def ambiente_pulito():
    """L'ambiente per un altro programma, senza le tracce che PyInstaller
    lascia nel nostro quando Tornello e' compilato: misurato al banco, un
    sorgente lanciato dal pacchetto caricava le librerie di Tornello."""
    ambiente = {nome: valore for nome, valore in os.environ.items() if not nome.upper().startswith(("_PYI", "_MEI"))}
    mia = getattr(sys, "_MEIPASS", None)
    if mia:
        mia = os.path.normcase(os.path.normpath(mia))
        voci = [voce for voce in ambiente.get("PATH", "").split(os.pathsep) if voce and not os.path.normcase(os.path.normpath(voce)).startswith(mia)]
        ambiente["PATH"] = os.pathsep.join(voci)
        ambiente["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return ambiente


@contextlib.contextmanager
def _senza_le_mie_dll():
    """La cartella delle DLL di Tornello compilato, che un processo figlio
    erediterebbe, tolta per il solo istante del lancio: vale per tutto il
    programma."""
    mia = getattr(sys, "_MEIPASS", None)
    if not mia:
        yield
        return
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetDllDirectoryW(None)
    try:
        yield
    finally:
        kernel32.SetDllDirectoryW(mia)


def lancia(orologic, incarico, python=None):
    """Apre Orologic con la partita dell'incarico, e restituisce il processo.
    Solleva OSError se non parte. CREATE_NO_WINDOW da' ai sorgenti una console
    loro, nascosta: con quella da cui parte Tornello, chiudere il prompt ucciderebbe
    Orologic a partita in corso (misurato al banco). L'eseguibile di oggi non
    ha console, e quella nuova la ignora; uno di prima della 9.0.0, che non
    capisce l'incarico, cosi' almeno si vede e si puo' chiudere."""
    dai_sorgenti = orologic.lower().endswith(".py")
    comando = [python, orologic] if dai_sorgenti else [orologic]
    with _senza_le_mie_dll():
        processo = subprocess.Popen(
            [*comando, "--incarico", incarico],
            cwd=os.path.dirname(orologic), env=ambiente_pulito(), close_fds=True,
            creationflags=subprocess.CREATE_NO_WINDOW if dai_sorgenti else subprocess.CREATE_NEW_CONSOLE,
        )
    # Il primo piano e' di Tornello, che lo lascia prendere a Orologic.
    with contextlib.suppress(OSError, AttributeError):
        ctypes.WinDLL("user32").AllowSetForegroundWindow(processo.pid)
    return processo


def manda(incarico):
    """La partita a un Orologic gia' aperto, con IstanzaUnica di GBUtils: vero
    se l'ha ricevuta. Se la prende o e' occupato lo dice poi il suo file."""
    from GBUtils import IstanzaUnica

    return IstanzaUnica("Orologic").manda({"incarico": incarico}, limite=1.5)


def _mutex_preso(nome):
    """Vero se un programma tiene il mutex con quel nome. Si guarda e basta:
    crearlo farebbe credere all'installatore di Orologic che sia aperto."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenMutexW.restype = ctypes.c_void_p
    kernel32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    maniglia = kernel32.OpenMutexW(0x00100000, False, nome)
    if not maniglia:
        return False
    kernel32.CloseHandle(maniglia)
    return True


def orologic_aperto():
    """Vero se un Orologic e' aperto, anche uno che non ascolta: uno vecchio,
    uno di prima della finestra, o il secondo di due."""
    from GBUtils import IstanzaUnica

    return sys.platform == "win32" and _mutex_preso(IstanzaUnica("Orologic").nome_del_mutex())


_MUTEX = []


def tieni_il_mutex(nome="Tornello"):
    """Tornello aperto tiene un mutex col suo nome, fino all'uscita: Orologic
    ci guarda per dire se il risultato arriva subito o alla riapertura."""
    if sys.platform != "win32" or _MUTEX:
        return
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    maniglia = kernel32.CreateMutexW(None, False, nome)
    if maniglia:
        _MUTEX.append(maniglia)


def porta_davanti(maniglia):
    """Il primo piano alla finestra di Orologic, che riesce solo mentre
    Tornello e' davanti. Le prove la sostituiscono."""
    if not isinstance(maniglia, int) or maniglia <= 0 or sys.platform != "win32":
        return False
    user32 = ctypes.WinDLL("user32")
    for funzione in (user32.IsWindow, user32.SetForegroundWindow, user32.GetLastActivePopup):
        funzione.argtypes = [ctypes.c_void_p]
    user32.GetLastActivePopup.restype = ctypes.c_void_p
    # Orologic puo' avere gia' aperto la creazione dell'orologio: davanti ci va
    # quella, perche' la finestra principale sotto e' spenta.
    return bool(user32.IsWindow(maniglia) and user32.SetForegroundWindow(user32.GetLastActivePopup(maniglia)))


def menu_aperto():
    """Vero se un menu di Tornello e' aperto: lo dice Windows. Il timer scatta
    anche li' dentro, e una finestra non ci si apre sopra."""
    if sys.platform != "win32":
        return False
    from ctypes import wintypes

    class Informazioni(ctypes.Structure):
        """GUITHREADINFO."""

        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            *((nome, wintypes.HWND) for nome in ("hwndActive", "hwndFocus", "hwndCapture", "hwndMenuOwner", "hwndMoveSize", "hwndCaret")),
            ("rcCaret", wintypes.RECT),
        ]

    info = Informazioni(cbSize=ctypes.sizeof(Informazioni))
    filo = ctypes.WinDLL("kernel32").GetCurrentThreadId()
    # GUI_INMENUMODE, GUI_SYSTEMMENUMODE e GUI_POPUPMENUMODE.
    return bool(ctypes.WinDLL("user32").GetGUIThreadInfo(filo, ctypes.byref(info)) and info.flags & 0x1C)


# I file.


def _adesso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def leggi_json(percorso):
    """Il dizionario nel file, o None se non c'e', non si legge o e' altro."""
    try:
        with open(percorso, encoding="utf-8") as file:
            dati = json.load(file)
    except (OSError, ValueError):
        return None
    return dati if isinstance(dati, dict) else None


def scrivi_una_volta(percorso, dati):
    """Scrive il JSON tutto intero e solo se il file non c'e' ancora: vero se
    l'ha scritto, falso se c'era gia'. Solleva OSError se non si scrive.
    os.rename, a differenza di os.replace di scrivi_json_atomico, su Windows
    non sostituisce mai un file che c'e'."""
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    descrittore, provvisorio = tempfile.mkstemp(prefix=".scambio_", suffix=".tmp", dir=os.path.dirname(percorso))
    try:
        with os.fdopen(descrittore, "w", encoding="utf-8") as file:
            json.dump(dati, file, indent=1, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        scadenza = time.monotonic() + ATTESA_DELLA_SCRITTURA
        while True:
            try:
                os.rename(provvisorio, percorso)
                return True
            except FileExistsError:
                return False
            except PermissionError:
                if time.monotonic() >= scadenza:
                    raise
            time.sleep(PAUSA_DELLA_SCRITTURA)
    finally:
        with contextlib.suppress(OSError):
            os.remove(provvisorio)


# L'incarico.


def cadenza_letta(torneo):
    """(minuti, incremento) del torneo, o None se la cadenza e' un testo
    libero, o i 60 minuti che la procedura guidata mette da se' quando non
    capisce quello che c'e' scritto, e che non hanno pgn_value; o se gli
    orologi di Orologic non la sanno segnare."""
    tempo = torneo.get("time_control")
    if not isinstance(tempo, dict) or not tempo.get("pgn_value"):
        return None
    minuti, incremento = tempo.get("minutes"), tempo.get("increment", 0)
    if not all(isinstance(numero, int) and not isinstance(numero, bool) for numero in (minuti, incremento)):
        return None
    return (minuti, incremento) if 1 <= minuti <= MINUTI_MASSIMI and 0 <= incremento <= INCREMENTO_MASSIMO else None


def nome_nel_pgn(giocatore):
    """Cognome, Nome: il nome di un giocatore nelle intestazioni del PGN."""
    return f"{giocatore.get('last_name', '')}, {giocatore.get('first_name', '')}".strip(", ")


def elo_nel_pgn(giocatore):
    """L'Elo nelle intestazioni del PGN, col trattino per chi non ce l'ha."""
    from utils import elo_intero_da_scrivere

    elo = giocatore.get("initial_elo")
    return "-" if elo is None else str(elo_intero_da_scrivere(elo))


def identita(torneo, percorso, partita):
    """Che cosa riconosce la partita al ritorno. Turno e id non bastano: la
    Time Machine li riusa, e la formazione di una squadra cambia il giocatore
    sulla stessa partita."""
    return {
        "file": os.path.basename(percorso or ""),
        "torneo_id": torneo.get("tournament_id") or "",
        "inizio": torneo.get("start_date") or "",
        "turno": partita.get("round"),
        "id": partita.get("id"),
        "bianco_id": partita.get("white_player_id"),
        "nero_id": partita.get("black_player_id"),
    }


def componi(torneo, percorso, partita, scacchiera, contesto=""):
    """I dati dell'incarico per una partita del torneo. Nessun percorso
    intero: il file si potra' portare anche su un altro computer."""
    giocatori = torneo.get("players_dict", {})
    bianco, nero = giocatori.get(partita.get("white_player_id"), {}), giocatori.get(partita.get("black_player_id"), {})
    minuti, incremento = cadenza_letta(torneo)
    quando = partita.get("schedule_info") if partita.get("is_scheduled") else None
    programmazione = None
    if quando:
        from stats import arbitro_non_necessario

        programmazione = {
            "data": quando.get("date") or "",
            "ora": quando.get("time") or "",
            "sala": quando.get("channel") or "",
            "arbitro": "" if arbitro_non_necessario(quando) else quando.get("arbiter") or "",
        }
    return {
        "formato": FORMATO,
        "tipo": "incarico",
        "id": f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}",
        "programma": {"nome": "Tornello", "versione": __version__},
        "quando": _adesso(),
        "partita": identita(torneo, percorso, partita),
        "tag": {
            "Event": torneo.get("name") or "",
            "Site": torneo.get("site") or "",
            "Round": str(partita.get("round", 1)),
            "White": nome_nel_pgn(bianco),
            "Black": nome_nel_pgn(nero),
            "WhiteElo": elo_nel_pgn(bianco),
            "BlackElo": elo_nel_pgn(nero),
        },
        "cadenza": {"minuti": minuti, "incremento": incremento},
        "scacchiera": str(scacchiera),
        "contesto": contesto,
        "programmazione": programmazione,
    }


class Incarico:
    """Una partita data a Orologic, e quello che ne e' tornato."""

    def __init__(self, percorso, dati):
        self.percorso = percorso
        self.dati = dati
        self.id = dati["id"]
        self.partita = dati["partita"]
        self.tag = dati["tag"]
        self.scacchiera = dati.get("scacchiera", "")
        # Lo stato di adesso, quello di cui la finestra si e' gia' occupata,
        # l'esito e il motivo della chiusura.
        self.stato = None
        self.visto = None
        self.esito = None
        self.motivo = None
        # Il processo di Orologic, se l'ha lanciato questo Tornello.
        self.processo = None
        # Vero quando l'arbitro ha confermato un risultato dalla finestra con
        # la proposta: anche se e' un altro, l'ha deciso sapendolo.
        self.proposto = False
        self.sparito_da_un_giro = False
        self.nato = time.monotonic()

    @classmethod
    def nuovo(cls, dati, file_del_torneo=None):
        """Scrive l'incarico nella cartella di scambio, e accanto, solo per
        Tornello, dove sta il file del torneo. Solleva OSError."""
        percorso = os.path.join(cartella(), dati["id"] + SEGNO_DELL_INCARICO)
        incarico = cls(percorso, dati)
        # L'incarico per ultimo: e' il file che pendenti cerca, e se una delle
        # due scritture non riesce non ne resta uno mai mandato.
        if file_del_torneo:
            incarico._scrivi("torneo", percorso=os.path.abspath(file_del_torneo))
        scrivi_una_volta(percorso, dati)
        return incarico

    @property
    def torneo_sparito(self):
        """Vero se il file del torneo non c'e' piu', perche' il torneo e' stato
        eliminato o finalizzato. Una cartella che manca, come una chiavetta
        tolta, non dice niente."""
        dove = (leggi_json(self.file("torneo")) or {}).get("percorso")
        return isinstance(dove, str) and os.path.isdir(os.path.dirname(dove)) and not os.path.exists(dove)

    def file(self, tipo):
        return f"{self.percorso[: -len(SEGNO_DELL_INCARICO)]}.{tipo}.json"

    def _scrivi(self, tipo, **altri):
        dati = {"formato": FORMATO, "tipo": tipo, "id": self.id, "programma": {"nome": "Tornello", "versione": __version__}, "quando": _adesso(), **altri}
        return scrivi_una_volta(self.file(tipo), dati)

    def ricevi(self, finestra):
        """La ricevuta: l'esito e' arrivato. Vuol dire arrivato e non
        registrato, e si scrive prima di aprire qualunque finestra, perche'
        Orologic l'aspetta. finestra e' la maniglia a cui Orologic ridara' il
        primo piano."""
        return self._scrivi("ricevuto", finestra=finestra)

    def annulla(self):
        """L'incarico non vale piu': se la partita e' ancora in Orologic, a
        fine partita Orologic lo dice."""
        self._scrivi("annullato")

    def concludi(self):
        """L'incarico e' finito, e all'avvio non si guarda piu'."""
        self._scrivi("concluso")

    @property
    def finito(self):
        return os.path.exists(self.file("concluso")) or os.path.exists(self.file("annullato"))

    def _risposta(self):
        """esito, chiuso o None. L'esito viene prima: una chiusura arrivata
        dopo non lo copre."""
        for tipo in ("esito", "chiuso"):
            dati = leggi_json(self.file(tipo))
            if dati is not None:
                if tipo == "esito":
                    self.esito = dati
                else:
                    self.motivo = dati.get("motivo")
                return tipo
        return None

    def aggiorna(self):
        """Lo stato di adesso, letto dai file: attesa, Orologic non ha ancora
        risposto; presa, la partita e' in Orologic; esito; chiuso; caduto, il
        processo e' finito senza rispondere; muto, non ha mai risposto."""
        if self.stato in ("esito", "chiuso"):
            return self.stato
        self.stato = self._risposta() or self._senza_risposta()
        return self.stato

    def _senza_risposta(self):
        from GBUtils import IstanzaUnica

        presa = leggi_json(self.file("presa"))
        if presa is not None:
            processo = presa.get("processo")
            # Anche il mutex: dopo un salto di corrente Windows puo' dare quel
            # numero a un altro programma.
            if isinstance(processo, int) and not IstanzaUnica.aspetta_l_uscita(processo, 0) and orologic_aperto():
                return "presa"
            # Finito: la risposta puo' essere arrivata un attimo fa.
            return self._risposta() or "caduto"
        passati = time.monotonic() - self.nato
        uscito = self.processo is not None and self.processo.poll() is not None and passati > ATTESA_DOPO_L_USCITA
        return "muto" if uscito or passati >= ATTESA_DELLA_PRESA else "attesa"

    def finestra_di_orologic(self):
        """La maniglia della finestra di Orologic, dalla presa in carico."""
        return (leggi_json(self.file("presa")) or {}).get("finestra")


def pendenti():
    """Gli incarichi non ancora finiti, dal piu' recente."""
    try:
        nomi = os.listdir(cartella())
    except OSError:
        return []
    trovati = []
    for nome in sorted(nomi, reverse=True):
        if not nome.endswith(SEGNO_DELL_INCARICO):
            continue
        percorso = os.path.join(cartella(), nome)
        dati = leggi_json(percorso)
        if not dati or dati.get("formato") != FORMATO or not all(isinstance(dati.get(parte), dict) for parte in ("partita", "tag")) or dati.get("id") != nome[: -len(SEGNO_DELL_INCARICO)]:
            continue
        incarico = Incarico(percorso, dati)
        if not incarico.finito:
            trovati.append(incarico)
    return trovati


def riordina():
    """I file degli incarichi finiti da piu' di un giorno passano nella
    sottocartella conclusi: li' dentro c'e' il PGN com'era arrivato, e non si
    cancella niente. Un file che non si sposta resta per la volta dopo."""
    try:
        nomi = os.listdir(cartella())
    except OSError:
        return
    limite = time.time() - GIORNI_DEI_CONCLUSI * 86400
    for nome in nomi:
        for segno in (".concluso.json", ".annullato.json"):
            if not nome.endswith(segno):
                continue
            with contextlib.suppress(OSError):
                if os.path.getmtime(os.path.join(cartella(), nome)) > limite:
                    continue
                arrivo = os.path.join(cartella(), "conclusi")
                os.makedirs(arrivo, exist_ok=True)
                prefisso = nome[: -len(segno)] + "."
                for suo in nomi:
                    if suo.startswith(prefisso):
                        with contextlib.suppress(OSError):
                            os.replace(os.path.join(cartella(), suo), os.path.join(arrivo, suo))


def _su_una_riga(testo):
    return " ".join(str(testo or "").split())


def che_cosa_non_torna(incarico):
    """Perche' l'esito non si puo' proporre, come codice, o None se va bene.
    Il PGN si controlla qui, prima di aprire la finestra: alla conferma
    Tornello riscrive le intestazioni, e un PGN in disaccordo o rovinato si
    perderebbe in silenzio."""
    import io

    import chess.pgn

    esito = incarico.esito
    if esito.get("formato") != FORMATO or esito.get("id") != incarico.id or esito.get("partita") != incarico.partita:
        return "altra_partita"
    if esito.get("risultato") not in RISULTATI:
        return "risultato"
    if not isinstance(esito.get("pgn"), str):
        return "pgn"
    try:
        partita = chess.pgn.read_game(io.StringIO(esito["pgn"]))
    except (ValueError, AttributeError):
        return "pgn"
    if partita is None or partita.errors or sum(1 for _mossa in partita.mainline_moves()) != esito.get("semimosse"):
        return "pgn"
    if partita.headers.get("Result") != esito["risultato"]:
        return "risultato"
    if any(partita.headers.get(tag) != _su_una_riga(incarico.tag.get(tag)) for tag in ("White", "Black")):
        return "altra_partita"
    return None


# Quello che chiedono l'albero e la finestra del risultato.


def _chiave_della_partita(dati):
    return tuple(dati.get(nome) for nome in ("turno", "id", "bianco_id", "nero_id"))


def e_la_partita(incarico, percorso, partita):
    """Vero se la partita, nel file del torneo percorso, e' quella
    dell'incarico, coi suoi due giocatori, e non ha ancora un risultato."""
    if incarico is None or not percorso or partita.get("result") is not None:
        return False
    if os.path.basename(percorso).lower() != str(incarico.partita.get("file", "")).lower():
        return False
    return _chiave_della_partita(identita({}, percorso, partita)) == _chiave_della_partita(incarico.partita)


def e_il_torneo(incarico, percorso, torneo):
    """Vero se il torneo aperto e' quello dell'incarico, dal file e
    dall'identificativo. Un'altra edizione con lo stesso nome li ha uguali:
    per quella l'incarico si annulla quando il file sparisce."""
    sua = identita(torneo or {}, percorso, {})
    return bool(torneo) and sua["file"].lower() == str(incarico.partita.get("file", "")).lower() and sua["torneo_id"] == incarico.partita.get("torneo_id")


def proposta(percorso, partita):
    """L'esito in attesa per la partita, come lo mostra la finestra del
    risultato, o None: risultato, pgn, senza_mosse e confermato."""
    incarico = STATO["incarico"]
    if incarico is None or incarico.stato != "esito" or not e_la_partita(incarico, percorso, partita):
        return None
    esito = incarico.esito
    senza_mosse = not esito.get("semimosse")
    return {
        "risultato": esito["risultato"],
        # Un PGN di sole intestazioni non e' una partita da raccogliere.
        "pgn": "" if senza_mosse else esito["pgn"],
        "senza_mosse": senza_mosse,
        "confermato": bool(esito.get("confermato")),
    }
