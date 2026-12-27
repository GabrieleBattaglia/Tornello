# Entry point per Tornello v9
import os
import sys
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)


def install_excepthook():
    def custom_excepthook(exctype, value, traceback_obj):
        import traceback
        from datetime import datetime

        err_msg = "".join(traceback.format_exception(exctype, value, traceback_obj))
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"Errore imprevisto del {timestamp}\n{err_msg}\n"

        # Il log va accanto all'applicazione: con un percorso relativo finiva
        # nella directory da cui il programma era stato avviato, mentre il
        # messaggio mostrato all'utente dice comunque di cercarlo in error.log.
        try:
            from config import user_data_path

            percorso_log = user_data_path("error.log")
        except Exception:
            percorso_log = "error.log"

        try:
            with open(percorso_log, "a", encoding="utf-8") as f:
                f.write(log_line)
        except Exception:
            pass

        try:
            import wx

            if wx.GetApp():
                wx.MessageBox(
                    f"Si è verificato un errore imprevisto.\n\nDettagli:\n{value}\n\nI dettagli completi sono stati salvati in error.log.",
                    "Errore Imprevisto",
                    wx.ICON_ERROR | wx.OK,
                )
        except Exception:
            pass

        sys.__excepthook__(exctype, value, traceback_obj)

    sys.excepthook = custom_excepthook


install_excepthook()

# Aggiungi src a sys.path per lo sviluppo locale
try:
    sys._MEIPASS
except AttributeError:
    sys.path.insert(0, os.path.join(os.path.abspath(os.path.dirname(__file__)), "src"))

from config import BBP_SUBDIR


def avvisa_prima_della_finestra(titolo, messaggio):
    """Un messaggio quando la finestra di Tornello non c'e' ancora, e non ci
    sara', perche' il programma non puo' partire."""
    import wx

    app_avviso = wx.App(False)
    wx.MessageBox(messaggio, titolo, wx.OK | wx.ICON_ERROR)
    app_avviso.Destroy()


def verifica_permessi_di_scrittura():
    """Tornello e' portabile e tiene i propri dati accanto a se stesso: il
    database dei giocatori, i tornei, l'archivio, i backup e i file di lavoro
    dell'abbinatore. Se quella cartella non e' scrivibile non c'e' ripiego che
    tenga, perche' anche la cartella di default e' quella. Meglio dirlo subito
    e con chiarezza, invece di far fallire una operazione alla volta.
    """
    from config import user_data_path
    from utils import cartella_scrivibile

    cartella = os.path.abspath(user_data_path(""))
    if cartella_scrivibile(cartella):
        return True

    messaggio = _(
        "Tornello non può scrivere nella propria cartella:\n{cartella}\n\n"
        "Il programma tiene accanto a sé il database dei giocatori, i tornei, "
        "l'archivio e le copie di sicurezza, quindi senza permesso di scrittura "
        "non può funzionare.\n\n"
        "Sposta la cartella di Tornello dove hai i permessi di scrittura, per "
        "esempio nei tuoi Documenti o sul Desktop, e riavvia il programma."
    ).format(cartella=cartella)
    avvisa_prima_della_finestra(_("Cartella non scrivibile"), messaggio)
    return False


def prepara_la_cartella_del_motore():
    """La cartella in cui il motore degli abbinamenti scrive i suoi file. Nel
    pacchetto c'e' gia'; se manca e non si crea, Tornello non parte. Fino alla
    12.3.0 lo diceva soltanto una riga stampata, e la finestra non si apriva
    senza un perche' (issue 100)."""
    try:
        os.makedirs(BBP_SUBDIR, exist_ok=True)
        return True
    except OSError as errore:
        avvisa_prima_della_finestra(
            _("Cartella del motore non creata"),
            _("Tornello non può creare la cartella del motore degli abbinamenti, e senza non può partire:\n{cartella}\n\n{errore}").format(
                cartella=BBP_SUBDIR, errore=errore.strerror or errore
            ),
        )
        return False


if __name__ == "__main__":
    if not verifica_permessi_di_scrittura() or not prepara_la_cartella_del_motore():
        sys.exit(1)

    import installazione

    # La versione in App installate, ferma a quella dell'installatore dopo un
    # aggiornamento automatico (issue 93).
    installazione.all_avvio()

    import ponte_orologic
    from gui import TornelloApp

    # Orologic ci guarda per sapere se Tornello e' aperto (issue 115), e
    # l'installatore per non togliere i file da sotto (issue 93).
    ponte_orologic.tieni_il_mutex()
    app = TornelloApp()
    app.MainLoop()
