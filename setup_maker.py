"""Tornello, utilita': compila l'installatore con Inno Setup.

Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
Nasce il 27 dicembre 2026 per la 12.3.0, sul modello di setup_maker.py di
Orologic (issue 93). Compila Tornello.iss col compilatore di Inno Setup 6,
passandogli la versione di src/version.py, e scrive Tornello-Setup.exe nella
cartella del progetto, accanto a Tornello.zip: il nome non ha la versione,
perche' il link a releases/latest/download degli annunci resti valido. Si
lancia dopo PyInstaller e zip_maker.py, con dist ripulita (prontuario, fase
7.0 e 7.5). Il compilatore si cerca nella variabile TORNELLO_ISCC, poi sulla
path, poi nelle cartelle dove Inno Setup si installa.
La versione si legge da version.py senza importare altro: config
all'importazione scrive selected_language.json e prepara la lingua.
Si lancia a mano: importarlo non fa niente.
"""

import os
import runpy
import shutil
import subprocess
import sys

# La cartella del progetto, dove stanno Tornello.iss e dist e dove nasce
# l'installatore, da qualunque cartella si lanci lo script.
RADICE = os.path.dirname(os.path.abspath(__file__))
VARIABILE_DEL_COMPILATORE = "TORNELLO_ISCC"
RICETTA = "Tornello.iss"
INSTALLATORE = "Tornello-Setup.exe"
ESEGUIBILE = os.path.join("dist", "tornello", "tornello.exe")
FILE_DELLA_VERSIONE = os.path.join("src", "version.py")


def versione():
    return runpy.run_path(os.path.join(RADICE, FILE_DELLA_VERSIONE))["__version__"]


def compilatore():
    """Il percorso di ISCC.exe, o None."""
    candidati = [os.environ.get(VARIABILE_DEL_COMPILATORE), shutil.which("iscc")]
    if os.environ.get("LOCALAPPDATA"):
        candidati.append(os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Inno Setup 6", "ISCC.exe"))
    for radice in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES")):
        if radice:
            candidati.append(os.path.join(radice, "Inno Setup 6", "ISCC.exe"))
    return next((c for c in candidati if c and os.path.isfile(c)), None)


def main():
    # Il nome non dice la versione: se qualcosa qui sotto si ferma, quello della
    # release di prima non deve restare accanto allo zip nuovo.
    installatore = os.path.join(RADICE, INSTALLATORE)
    try:
        if os.path.exists(installatore):
            os.remove(installatore)
    except OSError as errore:
        print(f"Installatore non creato: non riesco a togliere {INSTALLATORE} di prima: {errore}")
        return 1
    iscc = compilatore()
    if iscc is None:
        print(f"Installatore non creato: non trovo ISCC.exe di Inno Setup 6. Indica il percorso con la variabile {VARIABILE_DEL_COMPILATORE}.")
        return 1
    eseguibile = os.path.join(RADICE, ESEGUIBILE)
    if not os.path.isfile(eseguibile):
        print(f"Installatore non creato: manca {ESEGUIBILE}. Compila prima con PyInstaller.")
        return 1
    # Una dist rimasta da prima darebbe un programma vecchio col numero nuovo.
    if os.path.getmtime(eseguibile) < os.path.getmtime(os.path.join(RADICE, FILE_DELLA_VERSIONE)):
        print(f"Installatore non creato: {ESEGUIBILE} e' piu' vecchio di {FILE_DELLA_VERSIONE}. Ricompila con PyInstaller.")
        return 1
    numero = versione()
    esito = subprocess.run([iscc, "/Q", f"/DVersione={numero}", RICETTA], cwd=RADICE, check=False)
    if esito.returncode:
        print(f"Installatore non creato: ISCC ha finito con il codice {esito.returncode}.")
        return esito.returncode
    if not os.path.isfile(installatore):
        print(f"Installatore non creato: ISCC ha finito, ma {INSTALLATORE} non c'e'.")
        return 1
    print(f"Installatore creato: {INSTALLATORE}, versione {numero}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
