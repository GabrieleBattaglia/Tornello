# Entry point per Tornello v9
import atexit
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

from GBUtils import Donazione

from cli_adapter import CLIAdapter
from config import BBP_SUBDIR
from controller import TournamentController


def check_updates():
    """L'aggiornamento della versione a riga di comando. Dalla 10.8.0 la
    conversazione la conduce gestisci_aggiornamento di GBUtils, attraverso
    aggiornamenti.aggiorna_da_console: le note della release si leggono a
    pagine prima della domanda, mentre fino alla 10.6.5 si decideva sulle sole
    due versioni. Si chiama prima di registrare l'invito alla donazione, cosi'
    chi esce per aggiornarsi non lo riceve: lo script che applica
    l'aggiornamento aspetta la chiusura del programma una trentina di secondi
    soltanto.
    """
    try:
        from aggiornamenti import aggiorna_da_console

        if aggiorna_da_console():
            sys.exit(0)
    except Exception as e_update:  # noqa: BLE001 - un controllo aggiornamenti guasto non deve impedire l'avvio
        print(_("Controllo aggiornamenti fallito: {}").format(e_update))
        # Come nella finestra, il guasto resta anche in error.log (10.20.3).
        from db_players import _scrivi_log_errore

        _scrivi_log_errore(f"Controllo aggiornamenti non riuscito: {e_update}")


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
    print(messaggio)
    if "--cli" not in sys.argv:
        try:
            import wx

            app_avviso = wx.App(False)
            wx.MessageBox(
                messaggio, _("Cartella non scrivibile"), wx.OK | wx.ICON_ERROR
            )
            app_avviso.Destroy()
        except (ImportError, RuntimeError):
            # Senza interfaccia grafica resta il messaggio in console.
            pass
    return False


if __name__ == "__main__":
    if not verifica_permessi_di_scrittura():
        sys.exit(1)

    if not os.path.exists(BBP_SUBDIR):
        try:
            os.makedirs(BBP_SUBDIR)
            print(
                _("Info: Creata sottocartella '{}' per i file di bbpPairings.").format(
                    BBP_SUBDIR
                )
            )
        except OSError as e:
            print(
                _("ATTENZIONE: Impossibile creare la sottocartella '{}': {}").format(
                    BBP_SUBDIR, e
                )
            )
            print(_("bbpPairings potrebbe non funzionare correttamente."))
            sys.exit(1)

    import installazione

    # La versione in App installate, ferma a quella dell'installatore dopo un
    # aggiornamento automatico (issue 93).
    installazione.all_avvio()

    # Avvia controller con CLI adapter se --cli è presente, altrimenti avvia la GUI
    if "--cli" in sys.argv:
        import ponte_orologic

        # Lo cerca l'installatore, per non togliere i file da sotto (issue 93).
        # Il nome non e' quello della finestra: Orologic guarda quello per
        # sapere se il risultato arriva subito, e qui non arriverebbe.
        ponte_orologic.tieni_il_mutex("TornelloConsole")
        check_updates()
        from config import lingua_rilevata

        atexit.register(lambda: Donazione(lang=lingua_rilevata))
        adapter = CLIAdapter()
        controller = TournamentController(adapter)
        controller.start()
    else:
        import ponte_orologic
        from gui import TornelloApp

        # Orologic ci guarda per sapere se Tornello e' aperto (issue 115).
        ponte_orologic.tieni_il_mutex()
        app = TornelloApp()
        app.MainLoop()
