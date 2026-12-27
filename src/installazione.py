"""L'installazione fatta con Tornello-Setup.exe (issue 93).

L'installatore di Inno Setup, Tornello.iss, scrive la voce della
disinstallazione in HKCU, con la versione installata. L'aggiornamento
automatico pero' sostituisce i file senza passare dall'installatore, e in App
installate resterebbe la versione di partenza. All'avvio, dal programma
compilato, all_avvio la corregge, come installazione.py di Orologic, ma solo
se la voce e' quella di questa cartella: una copia portatile, da zip, accanto
a una installata non la tocca.
I mutex che l'installatore cerca con AppMutex li prende tornello.py, uno per la
finestra e uno per la riga di comando."""

import os
import sys

try:
    import winreg
except ImportError:
    winreg = None

from percorsi import user_data_path
from version import __version__

# AppId di Tornello.iss, con il suffisso che Inno Setup aggiunge. Non cambia mai.
CHIAVE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{AA977202-43D2-4037-A582-8B7200E4FE9C}_is1"


def _stessa_cartella(una, altra):
    return os.path.normcase(os.path.normpath(una)) == os.path.normcase(os.path.normpath(altra))


def aggiorna_la_versione(versione, cartella, reg=winreg):
    """Scrive versione nella voce di App installate, se Tornello e' installato
    in cartella e la voce dice un'altra versione. Torna vero se l'ha scritta.
    Ogni problema del registro si tace: e' solo un'etichetta."""
    if reg is None:
        return False
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, CHIAVE, 0, reg.KEY_READ | reg.KEY_WRITE) as chiave:
            luogo, _tipo = reg.QueryValueEx(chiave, "InstallLocation")
            if not _stessa_cartella(luogo, cartella):
                return False
            try:
                attuale, _tipo = reg.QueryValueEx(chiave, "DisplayVersion")
            except OSError:
                attuale = None
            if attuale == versione:
                return False
            reg.SetValueEx(chiave, "DisplayVersion", 0, reg.REG_SZ, versione)
            return True
    except OSError:
        return False


def all_avvio(reg=winreg):
    """Dai sorgenti non c'e' niente da correggere."""
    return bool(getattr(sys, "frozen", False)) and aggiorna_la_versione(__version__, user_data_path(""), reg)
