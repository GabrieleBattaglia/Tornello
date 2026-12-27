"""I guasti che nessuna finestra sta aspettando (issue 100).

Un report che non si scrive, una cartella che non si raggiunge, un file che
non si legge: li trova un modulo che non conosce la finestra, e fino alla
12.3.0 li diceva soltanto una riga stampata. Dalla 13.0.0 Tornello e' soltanto
una finestra, e una riga stampata non la vede nessuno. Qui ci sono due strade:
- guasto scrive in error.log;
- da_dire scrive in error.log, e chiede alla finestra di dirlo.
La finestra si presenta con ascolta e ritira le frasi con in_attesa. Quello
che e' stato detto non si ripete finche' a_posto non dice che e' passato: i
report si riscrivono a ogni salvataggio, e lo stesso messaggio tornerebbe ogni
volta.
"""

import sys
import traceback
from datetime import datetime

from config import user_data_path

# I guasti gia' scritti in error.log da quando Tornello e' aperto: i conti
# della classifica si rifanno a ogni salvataggio, e lo riempirebbero.
_scritti = set()
_detti = set()
_in_attesa = []
_ascoltatore = []


def scrivi_nel_log(messaggio):
    """Una riga in error.log, accanto al programma, con l'errore di Python se
    ce n'e' uno in corso. Se non si scrive non c'e' altro da fare."""
    try:
        with open(user_data_path("error.log"), "a", encoding="utf-8") as f:
            f.write(f"\n{messaggio}, {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            if sys.exc_info()[0] is not None:
                f.write(traceback.format_exc())
    except OSError:
        pass


def guasto(messaggio):
    """Un errore di cui la finestra non dice niente: in error.log, una volta
    per ogni messaggio, e sullo schermo di chi lancia Tornello dai sorgenti."""
    print(messaggio)
    if messaggio not in _scritti:
        _scritti.add(messaggio)
        scrivi_nel_log(messaggio)


def da_dire(chiave, messaggio):
    """Un errore che l'arbitro deve sapere: come guasto, e la finestra lo
    dice. chiave e' la cosa che non va, per esempio il percorso di un file:
    finche' non e' a posto, il messaggio non torna. Con None si dice sempre."""
    guasto(messaggio)
    if chiave in _detti:
        return
    if chiave is not None:
        _detti.add(chiave)
    _in_attesa.append(messaggio)
    if _ascoltatore:
        _ascoltatore[0]()


def a_posto(chiave):
    """Quella cosa adesso va: se si guasta di nuovo, si ridice."""
    _detti.discard(chiave)


def in_attesa():
    """Le frasi che la finestra non ha ancora detto, che da qui escono."""
    frasi = list(_in_attesa)
    _in_attesa.clear()
    return frasi


def ascolta(funzione):
    """funzione si chiama a ogni frase nuova da dire. La finestra principale
    e' una: chi arriva dopo prende il posto di chi c'era."""
    _ascoltatore[:] = [funzione]


def dimentica():
    """Come all'avvio: niente di detto e nessuno che ascolta."""
    for ricordo in (_scritti, _detti, _in_attesa, _ascoltatore):
        ricordo.clear()
