# -*- mode: python ; coding: utf-8 -*-

import os

# Definiamo i percorsi assoluti per le dipendenze
base_path = os.path.abspath(SPECPATH)
src_path = os.path.join(base_path, 'src')
gbutils_path = os.path.abspath(os.path.join(base_path, '..', 'GBUtils'))

# La collezione dei suoni condivisa va dentro il pacchetto: da quando
# play_sound si appoggia ad Acusticator e' li' che stanno tutti i preset,
# compresi i trentuno che prima Tornello si portava in audio_presets.py.
import os
from pathlib import Path

import GBUtils
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

COLLEZIONE_SUONI = os.path.join(os.path.dirname(GBUtils.__file__), 'Acu_Collection.json')

# Delle traduzioni al programma servono soltanto i cataloghi compilati: i .po
# sono il testo su cui si lavora e nel pacchetto pubblico non c'entrano, come
# dice il punto 4.6 del prontuario di rilascio. L'elenco si ricava da SPECPATH,
# cosi' non dipende dalla cartella da cui si lancia PyInstaller.
CATALOGHI = [
    (str(percorso), str(percorso.parent.relative_to(Path(SPECPATH))))
    for percorso in Path(SPECPATH, 'locales').rglob('*.mo')
]

# Del motore servono l'eseguibile e le tre licenze, scritti uno per uno: con la
# cartella intera entravano nel pacchetto anche i file che il motore riscrive a
# ogni abbinamento, con i nomi dei giocatori veri (issue 89).
MOTORE = [
    (f'bbppairings/{nome}', 'bbppairings')
    for nome in ('bbpPairings.exe', 'Apache-2.0.txt', 'LICENSE-BBPpairings.txt', 'README-BBPpairings.txt')
]

# Le DLL con cui accessible_output2 parla agli screen reader, come in MESS.spec
# (issue 118). Fuori restano quelle proprietarie, di PC-Talker, ZDSR, Dolphin e
# System Access, che non si possono ridistribuire, e quella a 32 bit di NVDA.
FUORI = {'pctkusr.dll', 'pctkusr64.dll', 'zdsrapi.dll', 'zdsrapi_x64.dll', 'dolapi.dll', 'saapi32.dll', 'nvdacontrollerclient32.dll'}


def _dentro(voce):
    return os.path.basename(voce[0]).lower() not in FUORI


VOCI = [voce for voce in collect_data_files('accessible_output2', include_py_files=False) if _dentro(voce)]

a = Analysis(
    ['tornello.py'],
    pathex=[src_path, gbutils_path],
    binaries=[],
    datas=[
        ('MANUALE.txt', '.'),
        ('ChangeLog.txt', '.'),
        ('CREDITS.txt', '.'),
        (COLLEZIONE_SUONI, '.'),  # Collezione condivisa di GBUtils (v9.3.16)
    ] + MOTORE + CATALOGHI + VOCI,
    # GBsintesi apre le voci per nome, con importlib.
    hiddenimports=collect_submodules('accessible_output2.outputs'),
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'doctest', 'pdb', 'PyQt5',
              'PyQt6', 'PySide2', 'PySide6', 'matplotlib', 'pandas'],
    cipher=None,
    noarchive=False,
)

a.binaries = [voce for voce in a.binaries if _dentro(voce)]
a.datas = [voce for voce in a.datas if _dentro(voce)]

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    [], # Niente librerie qui per la modalità onedir (directory singola)
    exclude_binaries=True, # Importante per la modalità onedir: esclude i binari dall'exe
    name='tornello',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False, # Meglio False per la modalità onedir
    upx=True, # Usa UPX se installato per ridurre le dimensioni
    console=False, # Solo la finestra, senza quella nera (issue 100)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# Blocco COLLECT per creare la directory _internal
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='tornello',
)