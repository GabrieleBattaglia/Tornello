# Tornello, utilita': prepara l'archivio per la distribuzione.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
# 02/09/2026: il lavoro e' passato a crea_archivio_release di GBUtils V93.

"""Comprime la cartella prodotta da PyInstaller in un solo archivio.

Tutto il mestiere sta in GBUtils, cosi' la regola sulle esclusioni e' una
sola per tutti i progetti. Qui restano soltanto i nomi di Tornello.

La versione precedente non escludeva niente: chi seguiva il prontuario e
provava l'eseguibile prima di comprimere si ritrovava nel pacchetto
pubblico i propri tornei, l'archivio giocatori e le impostazioni. Oltre
alle cartelle dei dati dell'utente, che la funzione salta da se', qui si
lasciano fuori i tornei chiusi, le copie di sicurezza, i file che
Tornello scrive accanto all'eseguibile, le raccolte delle partite e il
database FIDE, che l'utente si scarica da solo e pesa parecchio. Sono gli
stessi che Tornello.iss lascia fuori dall'installatore: una prova confronta i
due elenchi, e i nomi che Tornello scrive davvero.

I file di lavoro del motore degli abbinamenti stanno invece dentro _internal,
dove le esclusioni non arrivano: chi abbina un turno provando l'eseguibile li
crea li', con i nomi dei giocatori. Si tolgono da dist prima di comprimere
(issue 89).
"""

import os
import sys

from GBUtils import crea_archivio_release

FUORI = [
    "Closed Tournaments/",
    "backup/",
    "scambio_orologic/",
    "Tornello - *",
    "*.pgn",
    "selected_language.json",
    "fide_ratings*",
]


FILE_DEL_MOTORE = (
    "input_bbp.trf",
    "output_checklist.txt",
    "output_coppie.txt",
    "output_classifica.txt",
    "output_error.txt",
)


def togli_i_file_del_motore(cartella_dist):
    """Toglie dalla cartella compilata i file che bbpPairings riscrive a ogni
    abbinamento, e dice quali ha tolto."""
    cartella = os.path.join(cartella_dist, "_internal", "bbppairings")
    tolti = [nome for nome in FILE_DEL_MOTORE if os.path.isfile(os.path.join(cartella, nome))]
    for nome in tolti:
        os.remove(os.path.join(cartella, nome))
        print(f"Tolto dal pacchetto: {nome}")
    return tolti


def main():
    try:
        togli_i_file_del_motore(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist", "tornello"))
        crea_archivio_release("Tornello", cartella_dist="dist/tornello", escludi=FUORI)
    except (FileNotFoundError, OSError) as e:
        print(f"Archivio non creato: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
