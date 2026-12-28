import builtins
import glob
import json
import math
import os
from contextlib import contextmanager

import wx
from GBwx import dentro_area_utile

from gui import misure
from gui.dialogs import AccessibleMsgDialog, VisualSettingsDialog
from gui.incontri_frame import IncontriFrame
from gui.orologic_frame import OrologicFrame, col_segno_di_orologic
from gui.settings import apply_visual_settings, salva_impostazione, save_settings
from gui.sigle_frame import SigleFrame
from gui.squadre_frame import SquadreFrame
from version import __authors__, __bbp_info__, __date__, __version__

_ = getattr(builtins, "_", lambda s: s)


import avvisi
import ponte_orologic
from config import ARCHIVED_TOURNAMENTS_DIR, MAX_ROUNDS, user_data_path
from gironi import (
    GIRONI,
    MINIMO_ISCRITTI,
    SVIZZERO,
    andata_o_ritorno,
    bye_predefinito,
    e_un_girone,
    fuori_classifica,
    giocate_e_previste,
    nome_della_tipologia,
    numero_del_turno,
    partite_del_giocatore,
    partite_senza_risultato,
    resta_in_classifica,
    tipologia,
    tipologia_seguente,
    turni_del_girone,
    turno_completo,
)

# I controlli sui tornei con lo stesso nome e i loro aiuti stanno in
# omonimi.py dalla 10.19.13, senza wx: li usa anche la finalizzazione
# (issue 66).
from omonimi import (
    FileNonTorneo,
    _cartella_nell_archivio,
    _chiave_del_percorso,
    _file_del_torneo_nuovo,
    _ha_la_forma_di_un_torneo,
    coincidenza_del_nome,
    con_la_forma_di_un_torneo,
    edizione_con_l_identita,
    edizioni_nell_archivio,
    frase_del_nome_in_uso,
    nome_di_soli_simboli,
    nuova_edizione_nell_archivio,
)
from sigle import SEZIONE_DEGLI_ACRONIMI
from squadre import controlla_la_forma, e_a_squadre
from stats import tempo_da_mostrare

# Del motivo di un errore la sola descrizione, nei messaggi che nominano gia'
# il file, dalla 10.19.30: dalla 10.19.42 la funzione sta in utils.py.
from utils import descrizione_del_motivo as _descrizione_del_motivo

# L'Elo intero, come lo scriveva int(), e ? per un Elo null, come nei file dei
# dettagli dei turni, dalla correzione della issue 78:
# elo_intero_da_scrivere di utils.py.
from utils import elo_intero_da_scrivere, o_nd

# Ogni quanto il pie' di pagina ricalcola le sue percentuali quando non ha il
# focus. Il valore che si muove piu' in fretta, TT, con un decimale cambia
# ogni 23 minuti circa in un turno di 16 giorni: un minuto basta e avanza.
INTERVALLO_PIE_DI_PAGINA_MS = 60 * 1000

# Ogni quanto riprovano la proposta di aggiornamento, i suoi esiti e le
# domande dell'avvio quando li trovano con un dialogo aperto (issue 37).
RIPROVA_A_FINESTRA_LIBERA_MS = 1000

# La chiave delle impostazioni con la data, nel formato AAAA-MM-GG, fino alla
# quale l'avviso di avvio sulle copie di sicurezza vecchie resta rinviato.
RINVIO_AVVISO_BACKUP = "backup_check_postponed_until"

# La chiave di creation_data con il nome per cui l'arbitro ha risposto Si'
# alla domanda sulla nuova edizione di un torneo dell'archivio: per quel nome
# la domanda non si ripete nei controlli successivi della stessa procedura
# guidata (10.13.52, issue 66).
NUOVA_EDIZIONE_CONFERMATA = "nuova_edizione_confermata"


def _cartella_predefinita_tornei():
    """La cartella dove proporre di salvare un torneo nuovo, cioe' quella del
    programma. Prima veniva proposta la directory di lavoro corrente, che
    coincide con quella del programma solo se lo si avvia da li'."""
    return os.path.abspath(user_data_path(""))


def _nome_della_cartella(percorso):
    """Il nome della cartella che contiene il file, da dire a voce. La radice
    di un disco, che un nome non ce l'ha, si dice per intero."""
    cartella = os.path.dirname(os.path.abspath(percorso))
    return os.path.basename(cartella) or cartella


def _nella_cartella_del_programma(percorso):
    """Vero se il file percorso sta nella cartella del programma, quella
    dove l'albero cerca i tornei, anche scritto con altre maiuscole."""
    cartella = os.path.dirname(os.path.abspath(percorso))
    return os.path.normcase(cartella) == os.path.normcase(_cartella_predefinita_tornei())


def _programmazione_e_pgn(m, info):
    """Le righe della programmazione e del PGN di una partita, in fondo alla
    sua scheda."""
    if m.get("is_scheduled") and m.get("schedule_info"):
        sched = m["schedule_info"]
        info.append(_("Pianificazione Partita:"))
        from utils import format_date_locale

        info.append(f"  {_('Data')}: {format_date_locale(sched.get('date'))}")
        info.append(f"  {_('Ora')}: {sched.get('time')}")
        info.append(f"  {_('Sala/URL')}: {sched.get('channel') or _('N/D')}")
        info.append(f"  {_('Arbitro')}: {sched.get('arbiter') or _('N/D')}")

    if m.get("pgn"):
        info.append("")
        info.append(_("Mosse della partita (PGN):"))
        info.append(m.get("pgn"))


def _chiave_del_ramo(data):
    """Che cosa distingue un ramo aperto dell'albero dagli altri. Le squadre e
    gli incontri di un turno hanno un ramo ciascuno (issue 92)."""
    return tuple(data.get(k) for k in ("action", "filepath", "round", "team_id", "team_match"))


def _dati_del_file_di_un_torneo(percorso):
    """I dati scritti nel file di un torneo, letti come li legge l'albero.
    Un JSON che non ha la forma di un torneo, per esempio una lista, solleva
    FileNonTorneo, con il motivo da dire, come un file che non si legge.
    Dalla 10.19.36 la usano anche CANC su un iscritto e CANC su un torneo,
    che fino alla 10.19.35 leggevano il file con json.load e basta: un file
    che era una lista li fermava con un errore che la finestra non diceva."""
    with open(percorso, encoding="utf-8") as f:
        dati = json.load(f)
    if not _ha_la_forma_di_un_torneo(dati):
        raise FileNonTorneo(_("non ha la forma di un torneo di Tornello"))
    # Quello che un torneo a squadre ha in piu': storto, fermerebbe l'albero
    # a meta', per tutti i tornei.
    controlla_la_forma(dati)
    return dati


class _SenzaLAvvisoSulTasto(wx.Log):
    """Il bersaglio dei messaggi di wx che li passa tutti a quello di prima,
    precedente, come fa wx.LogChain, tranne uno: l'avviso di debug che wx
    scrive quando non riconosce il nome del tasto dopo la tabulazione
    nell'etichetta di una voce di menu, per la voce Elimina o annulla la
    voce scelta, che dopo la tabulazione ha Canc, il nome scritto sul tasto,
    che NVDA legge. avviso e' quel messaggio, intero.
    Misurato il 4 novembre 2026 con wxPython 4.3.2 e wxWidgets 3.3.4, sulla
    finestra principale mostrata sul desktop nascosto: wx legge l'etichetta
    una volta quando la voce entra nel menu, in wxMenu::UpdateAccel, e poi a
    ogni tasto premuto in qualunque controllo della finestra, tranne quelli
    della tabella degli acceleratori, come CANC: per sapere se il tasto e'
    l'acceleratore di una voce, wxWindow::MSWShouldUseAcceleratorForKey
    chiede a FindItemForAccelKey della barra dei menu, che rilegge l'etichetta
    di ogni voce con GetAccel. Ogni lettura stampava Unrecognized
    accel key 'Canc', accel string ignored., una riga per tasto: 62 righe in
    una prova del banco. La lettura a ogni tasto avviene nel ciclo degli
    eventi, dove una chiamata di Python non si puo' racchiudere in un
    wx.LogNull, e un GetAccel scritto in Python, in una sottoclasse di
    wx.MenuItem, wx non lo chiama. Gli altri messaggi di wx passano come
    prima, compresi quelli su un altro tasto sconosciuto, e Flush passa a
    precedente, che per esempio mostra gli errori in una finestra (revisione
    della 10.19.15, decisione di Gabriele del 4 novembre 2026).
    Il bersaglio lo tiene wx, da wx.Log.SetActiveTarget: nessun riferimento
    di Python lo deve tenere in vita, e tiene lui quello di prima."""

    def __init__(self, avviso, precedente):
        super().__init__()
        self.avviso = avviso
        self.precedente = precedente

    def DoLogRecord(self, livello, testo, informazioni):
        if livello == wx.LOG_Debug and testo == self.avviso:
            return
        if self.precedente is not None:
            self.precedente.LogRecord(livello, testo, informazioni)

    def Flush(self):
        if self.precedente is not None:
            self.precedente.Flush()


def _senza_l_avviso_sul_tasto(etichetta):
    """Mette davanti ai messaggi di wx un _SenzaLAvvisoSulTasto per il nome
    del tasto dopo la tabulazione di etichetta, se il bersaglio attivo non
    e' gia' uno per lo stesso avviso: ogni finestra principale lo chiede,
    prima di mettere la voce nel menu, e un bersaglio messo nel frattempo
    da altri, per esempio da una prova, riceve anche lui un filtro davanti.
    Un'etichetta senza tabulazione non fa niente. GetActiveTarget crea, se
    manca, il bersaglio normale di wx, che cosi' diventa quello di prima."""
    nome = etichetta.partition("\t")[2]
    if not nome:
        return
    avviso = f"Unrecognized accel key '{nome}', accel string ignored."
    attivo = wx.Log.GetActiveTarget()
    if isinstance(attivo, _SenzaLAvvisoSulTasto) and attivo.avviso == avviso:
        return
    filtro = _SenzaLAvvisoSulTasto(avviso, None)
    filtro.precedente = wx.Log.SetActiveTarget(filtro)


class CustomAccessible(wx.Accessible):
    """Classe custom per MSAA per esporre il nome corretto del controllo ai lettori dello schermo."""

    def __init__(self, win, name):
        super().__init__(win)
        self.name = name

    def GetName(self, childId):
        if childId == wx.ACC_SELF:
            return wx.ACC_OK, self.name
        return wx.ACC_NOT_SUPPORTED, ""


def _seguito_dell_etichetta(etichetta, nome):
    """Quello che la voce di un torneo dice dopo il suo nome: niente, o le
    parti fra parentesi, con lo spazio davanti. None se la voce non e' di un
    torneo con quel nome, per esempio Alfa con il nome Al: fino alla 10.20.2
    bastava che cominciasse allo stesso modo, e con il nome nuovo X la voce
    diventava Xfa (issue 74)."""
    if etichetta == nome:
        return ""
    return etichetta[len(nome):] if etichetta.startswith(f"{nome} (") else None


class MainFrame(SquadreFrame, IncontriFrame, OrologicFrame, SigleFrame, wx.Frame):
    """
    Finestra principale (MainFrame) di Tornello v9.0.
    Implementa la barra dei menu, l'area centrale dei report, l'albero di navigazione
    a destra e la barra di stato personalizzata per NVDA in basso.
    """

    def __init__(self, parent, title, settings):
        # Titolo iniziale dell'app
        title_str = f"Tornello - {_('Versione {} - Data Rilascio {} - [Nessun Torneo Caricato]').format(__version__, __date__)}"
        super().__init__(parent, title=title_str)
        # Dalla 10.6.3 la finestra ripristinata, quella che torna con
        # Win+freccia giu', sta dentro lo schermo (issue 49): i 768 pixel di
        # prima, con la scala dello schermo al 150 per cento, erano piu' dei
        # 688 disponibili, e il pie' di pagina finiva sotto il bordo. Le
        # misure sono in pixel al 100 per cento, anche il minimo.
        dentro_area_utile(self, (1024, 768))
        self.SetMinSize(self.FromDIP(wx.Size(480, 360)))

        self.settings = settings
        self.current_tournament = None
        self.active_filename = None
        self.creation_data = {}  # Contiene i dati transitori del nuovo torneo in fase di inserimento nell'albero
        self.creation_mode = (
            False  # True se stiamo compilando l'albero per il Nuovo Torneo
        )
        self.last_status_msg = _("Pronto.")
        # La frase di riposo che show_intro_message ha scritto per ultima
        # nella barra di stato: dalla 10.19.32 puo' nominare il torneo
        # aperto, e non e' un esito da conservare (vedi
        # _mostra_i_file_non_leggibili).
        self._frase_di_riposo = None
        # L'ultimo testo scritto nel pie' di pagina, per non riscriverlo se
        # non cambia (vedi update_status_display).
        self._testo_pie_di_pagina = None
        # Vero quando il focus logico e' sul pie' di pagina: ce l'ha, oppure
        # ce l'aveva quando Tornello e' passato in secondo piano o si e'
        # aperta una finestra di sistema (vedi _on_focus_pie_di_pagina).
        self._pie_di_pagina_col_focus = False
        # Vero dopo un guasto del ricalcolo automatico gia' scritto in
        # error.log, perche' non si ripeta a ogni minuto.
        self._guasto_pie_di_pagina = False
        # L'aggiornamento del programma (issue 37): la finestra che accompagna
        # lo scaricamento e il blocco delle altre finestre finche' dura. Fino
        # alla 10.16.1 c'era anche il segnale che la chiusura serviva ad
        # applicarlo, perche' on_close saltasse l'invito alla donazione: dalla
        # 10.17.0 l'invito alla chiusura non c'e' piu', e il segnale non
        # serviva ad altro (issue 69).
        self._dialogo_avanzamento = None
        self._disabilitatore = None
        # Vero mentre l'albero si svuota e si ricostruisce: gli eventi di
        # selezione che il controllo di Windows manda in quel momento non
        # caricano tornei (vedi _albero_senza_caricamenti).
        self._albero_in_ricostruzione = False
        # I file di torneo non leggibili gia' segnalati, perche' la riga
        # nell'area centrale e l'avviso nella barra non si ripetano a ogni
        # ricostruzione dell'albero.
        self._illeggibili_segnalati = set()
        # Le raccolte delle partite, come chiavi di percorso, che dovevano
        # andare nel cestino perche' il loro torneo non ha piu' partite in PGN
        # e che il cestino non ha preso: fino alla chiusura i salvataggi non
        # ci riprovano, e il messaggio non si ripete (10.19.13). Dalla
        # revisione della 10.19.13 ci entrano anche quelle di un'altra
        # edizione archiviata, gia' copiate nella sua cartella d'archivio,
        # che la guardia della raccolta non ha potuto mandare nel cestino:
        # fino ad allora ogni salvataggio ci riprovava, e ripeteva il
        # messaggio. Le usano raccolta_altrui_in_salvo e
        # aggiorna_la_raccolta_pgn di omonimi.py.
        self._raccolte_rimaste = set()
        # Le raccolte rimaste ritrovate sul disco all'apertura del loro
        # torneo, con raccolta_rimasta_all_apertura di omonimi.py: la
        # raccolta nella cartella del torneo, con o senza partite in PGN, che
        # ha partite che il torneo non ha, e che non e' quella di un'altra
        # edizione archiviata. Senza PGN il cestino si riprova, come per ogni
        # raccolta; al primo salvataggio che scrive la raccolta nuova, per un
        # torneo senza PGN al primo PGN nuovo, la raccolta va nella cartella
        # backup prima di essere sostituita, anche dopo una chiusura di
        # Tornello: fino alla revisione della 10.19.13 la copia la faceva
        # soltanto una raccolta rimasta nella stessa sessione (decisione di
        # Gabriele del 4 novembre 2026).
        self._raccolte_ritrovate = set()
        # Le raccolte rimaste che non si sono potute mettere nella cartella
        # backup prima di sostituirle con la raccolta nuova: il messaggio si
        # dice una volta, fino alla chiusura (revisione della 10.19.13).
        self._copie_non_riuscite = set()
        # Le raccolte delle partite che un salvataggio non ha potuto
        # scrivere, per esempio perche' un altro programma le tiene aperte o
        # bloccate, o perche' non si leggono e quindi non si sostituiscono:
        # il messaggio, con il suono dell'errore, si dice una volta per
        # raccolta, fino alla chiusura di Tornello. Fino alla decisione di
        # Gabriele del 5 novembre 2026 la finestra non lo diceva.
        self._raccolte_non_scritte = set()
        # I file dei tornei che un salvataggio non ha potuto scrivere, per
        # esempio perche' un altro programma li tiene bloccati, e il cui
        # messaggio Torneo non salvato si e' gia' sentito: si dice una volta,
        # finche' un salvataggio di quel torneo non riesce di nuovo
        # (10.19.19, decisione di Gabriele del 5 novembre 2026), o finche' il
        # torneo non esce dalla memoria, quando si apre un torneo dal suo file
        # o nessun torneo resta aperto (vedi load_tournament).
        self._tornei_non_salvati = set()
        # Turni, Valore del BYE e spareggi che un cambio di tipologia ha messo
        # da parte, per ogni file di torneo (issue 92). Un torneo nuovo e una
        # copia ripristinata partono senza.
        self._impostazioni_da_parte = {}
        # I turni riaperti di un girone i cui file dei dettagli aspettano un
        # salvataggio riuscito, e None se non ne aspetta nessuno (vedi
        # _dettagli_dei_turni_riaperti).
        self._turni_riaperti = None
        # Il file che le frecce non hanno potuto aprire, finche' il cursore
        # resta sulle voci del suo ramo (vedi on_tree_selection_changed).
        self._file_non_aperto = None

        self._init_ui()
        self._setup_shortcuts()
        # Dalla 10.5.0 il pie' di pagina si aggiorna da solo ogni minuto,
        # finche' non ha il focus (issue 53): il timer gira sul thread
        # principale, solo quando il ciclo degli eventi e' libero, e legge
        # soltanto.
        self._timer_pie_di_pagina = wx.Timer(self)
        self.Bind(
            wx.EVT_TIMER, self._on_timer_pie_di_pagina, self._timer_pie_di_pagina
        )
        self._timer_pie_di_pagina.Start(INTERVALLO_PIE_DI_PAGINA_MS)
        # Dalla 12.2.0 le partite si arbitrano anche con Orologic (issue 115).
        self._prepara_orologic()
        avvisi.ascolta(self._un_avviso_da_dire)
        # Dalla 10.8.2 le domande sul database FIDE e sui backup non partono
        # da qui ma da _controlli_di_avvio, quando l'aggiornamento del
        # programma ha finito di parlare: prima si aprivano tutte insieme, e
        # la proposta di aggiornamento compariva sopra la finestra FIDE.
        wx.CallAfter(self._scan_and_load_initial_tournament)
        wx.CallAfter(self._check_updates_async)
        self.Maximize(True)

        # Gestione chiusura per riprodurre il suono
        self.Bind(wx.EVT_CLOSE, self.on_close)

        # Suono di avvio applicazione
        from utils import play_sound

        play_sound("avvio")

    def _init_ui(self):
        # Pannello principale di contenimento
        self.top_panel = wx.Panel(self)
        main_layout = wx.BoxSizer(wx.VERTICAL)

        # Splitter per dividere l'area centrale e l'albero a destra
        self.splitter = wx.SplitterWindow(
            self.top_panel, style=wx.SP_3D | wx.SP_LIVE_UPDATE
        )

        # Area Sinistra Pane (Panel + Sizer con etichetta adiacente precedente)
        self.left_pane = wx.Panel(self.splitter)
        left_sizer = wx.BoxSizer(wx.VERTICAL)
        self.lbl_main = wx.StaticText(self.left_pane, label=_("Vista principale"))
        self.main_text = wx.TextCtrl(
            self.left_pane, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2
        )
        self.main_text.SetName(_("Vista principale"))
        left_sizer.Add(self.lbl_main, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 2)
        left_sizer.Add(self.main_text, 1, wx.EXPAND)
        self.left_pane.SetSizer(left_sizer)

        # Area Destra Pane (Panel + Sizer con etichetta adiacente precedente)
        self.right_pane = wx.Panel(self.splitter)
        right_sizer = wx.BoxSizer(wx.VERTICAL)
        self.lbl_tree = wx.StaticText(self.right_pane, label=_("Centro comandi"))
        self.tree_ctrl = wx.TreeCtrl(
            self.right_pane, style=wx.TR_DEFAULT_STYLE | wx.TR_HIDE_ROOT
        )
        self.tree_ctrl.SetName(_("Centro comandi"))
        self.tree_ctrl.Bind(wx.EVT_TREE_SEL_CHANGING, self.on_tree_selection_changing)
        self.tree_ctrl.Bind(wx.EVT_TREE_SEL_CHANGED, self.on_tree_selection_changed)
        self.tree_ctrl.Bind(wx.EVT_TREE_ITEM_ACTIVATED, self.on_tree_item_activated)
        self.tree_ctrl.Bind(wx.EVT_KEY_DOWN, self.on_tree_key_down)
        right_sizer.Add(self.lbl_tree, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 2)
        right_sizer.Add(self.tree_ctrl, 1, wx.EXPAND)
        self.right_pane.SetSizer(right_sizer)

        # Configurazione splitter
        self.splitter.SplitVertically(
            self.left_pane, self.right_pane, self.FromDIP(misure.TESTO_DI_FABBRICA)
        )
        self.splitter.SetMinimumPaneSize(self.FromDIP(misure.PANNELLO_MINIMO))
        # Dalla 12.1.0 la larghezza dell'albero si puo' scegliere in
        # percentuale, col mouse o nelle impostazioni, e resta alla chiusura
        # (issue 107). Il passaggio per EVT_SPLITTER_SASH_POS_CHANGING dice
        # che a muovere la barra e' il mouse: wx manda CHANGED anche quando la
        # sposta lui, al cambio di misura della finestra.
        self._barra_trascinata = False
        self._barra_di_partenza = 0
        self.splitter.Bind(wx.EVT_SPLITTER_SASH_POS_CHANGING, self._on_barra_in_movimento)
        self.splitter.Bind(wx.EVT_SPLITTER_SASH_POS_CHANGED, self._on_barra_lasciata)
        self.splitter.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self._on_barra_perduta)
        self.splitter.Bind(wx.EVT_SIZE, self._on_misura_dello_splitter)

        main_layout.Add(self.splitter, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 5)
        # Al posto dei cinque punti di margine che c'erano sotto lo splitter.
        self.bordo_della_barra = misure.BordoTrascinabile(
            self.top_panel,
            lambda: self.status_text.GetSize().height,
            self._alza_la_barra_di_stato,
            self._barra_di_stato_lasciata,
        )
        main_layout.Add(self.bordo_della_barra, 0, wx.EXPAND)
        # La barra dei menu, qui sotto, cambia la misura del pannello prima
        # che apply_theme abbia misurato il carattere.
        self._tre_righe = 0
        self.top_panel.Bind(wx.EVT_SIZE, self._on_misura_del_pannello)

        # Barra di Stato personalizzata in basso (con etichetta adiacente precedente)
        self.lbl_status = wx.StaticText(self.top_panel, label=_("Barra di stato"))
        # L'altezza la decide apply_theme, dal carattere. Dalla 10.8.7 il
        # testo non va mai a capo: ogni riga di indicatori, da 80 caratteri,
        # resta una riga, e i due blocchi da 40 restano intatti anche con un
        # carattere grande o la finestra stretta. Chi vede scorre di lato con
        # la barra orizzontale; lo screen reader legge la riga intera.
        self.status_text = wx.TextCtrl(
            self.top_panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 | wx.TE_DONTWRAP,
        )
        self.status_text.SetName(_("Barra di stato"))
        self.status_text.Bind(wx.EVT_SET_FOCUS, self._on_focus_pie_di_pagina)
        self.status_text.Bind(wx.EVT_KILL_FOCUS, self._on_uscita_pie_di_pagina)
        self._prepara_le_sigle()
        main_layout.Add(self.lbl_status, 0, wx.LEFT | wx.RIGHT, 5)
        main_layout.Add(
            self.status_text, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 5
        )

        self.top_panel.SetSizer(main_layout)

        # Barra dei Menu
        self._init_menubar()

        # Applica i colori e font salvati
        self.apply_theme()
        self._disponi_l_albero()

        # Messaggio introduttivo iniziale
        self.show_intro_message()

    def _init_menubar(self):
        self.menu_bar = wx.MenuBar()

        # Ogni voce ha la sua lettera: fino alla 10.13.28 Esporta, Elimina ed
        # Esci avevano tutte e tre la E, e la lettera non ne sceglieva
        # nessuna.
        file_menu = wx.Menu()
        file_menu.Append(wx.ID_NEW, _("&Nuovo Torneo...\tCtrl+N"))
        file_menu.Append(wx.ID_OPEN, _("&Apri Torneo...\tCtrl+O"))
        self.item_salva = file_menu.Append(wx.ID_SAVE, _("&Salva Torneo\tCtrl+S"))
        self.item_export_ics = file_menu.Append(
            wx.ID_ANY, _("Es&porta partite pianificate...\tCtrl+Shift+E")
        )
        # Dalla 10.19.0 la voce fa quello che fa CANC, sulla voce scelta
        # nell'albero, e ne porta il nome: fino alla 10.18.1 si chiamava
        # Elimina Torneo Attivo. Dopo la tabulazione c'e' Canc, il nome
        # scritto sul tasto, che NVDA legge con la voce: wx non lo riconosce
        # come tasto, e l'acceleratore lo da' _setup_shortcuts. Dalla
        # revisione della 10.19.15 l'avviso che wx ne stampava,
        # qui e a ogni tasto premuto, lo tiene fuori _senza_l_avviso_sul_tasto,
        # e soltanto lui.
        etichetta_canc = _("E&limina o annulla la voce scelta...\tCanc")
        _senza_l_avviso_sul_tasto(etichetta_canc)
        self.item_canc = file_menu.Append(wx.ID_ANY, etichetta_canc)
        # Dalla 10.9.0 la finestra di pulizia e' la finestra Copie di
        # sicurezza, che legge, confronta e ripristina le copie (issue 39).
        self.item_backup_cleanup = file_menu.Append(wx.ID_ANY, _("&Copie di sicurezza..."))
        file_menu.AppendSeparator()
        file_menu.Append(wx.ID_EXIT, _("&Esci\tCtrl+Q"))
        self.menu_bar.Append(file_menu, _("&File"))

        # Torneo
        torneo_menu = wx.Menu()
        self.item_enroll = torneo_menu.Append(
            wx.ID_ANY, _("&Iscrizione Giocatori...\tCtrl+I")
        )
        self.item_players = torneo_menu.Append(
            wx.ID_ANY, _("Visualizza &Giocatori\tCtrl+G")
        )
        self.item_round = torneo_menu.Append(
            wx.ID_ANY, _("&Abbinamenti / Turno Corrente\tCtrl+U")
        )
        self.item_standings = torneo_menu.Append(
            wx.ID_ANY, _("&Classifica Corrente\tCtrl+L")
        )
        self.item_rollback = torneo_menu.Append(
            wx.ID_ANY, _("&Time Machine (Annulla Turno)\tCtrl+Z")
        )
        self.item_finalize = torneo_menu.Append(
            wx.ID_ANY, _("&Finalizza Torneo\tCtrl+F")
        )
        # Dalla 12.2.0 la partita scelta nell'albero si arbitra con Orologic:
        # la voce e' accesa quando Tornello sa dov'e' (issue 115).
        self.item_orologic = torneo_menu.Append(wx.ID_ANY, _("Arbitra con &Orologic"))
        self.menu_bar.Append(torneo_menu, _("&Torneo"))

        # Database
        db_menu = wx.Menu()
        self.item_local_db = db_menu.Append(
            wx.ID_ANY, _("&Gestione Giocatori Locale\tCtrl+D")
        )
        self.item_sync_db = db_menu.Append(
            wx.ID_ANY, _("&Sincronizza DB Locale con FIDE\tCtrl+Y")
        )
        self.menu_bar.Append(db_menu, _("&Database"))

        # Visualizza. Ogni voce ha la sua lettera: fino alla 10.13.4 Albero
        # di Destra e Barra di Stato avevano tutte e due la B.
        view_menu = wx.Menu()
        self.item_view_central = view_menu.Append(wx.ID_ANY, _("&Area Centrale\tF5"))
        self.item_view_tree = view_menu.Append(wx.ID_ANY, _("Al&bero di Destra\tF6"))
        self.item_view_status = view_menu.Append(wx.ID_ANY, _("Barra di &Stato\tF7"))
        self.menu_bar.Append(view_menu, _("&Visualizza"))

        # Strumenti
        tools_menu = wx.Menu()
        self.item_fide_query = tools_menu.Append(
            wx.ID_ANY, _("&Consulta Database FIDE\tCtrl+K")
        )
        self.item_fide_update = tools_menu.Append(
            wx.ID_ANY, _("&Verifica Aggiornamenti FIDE")
        )
        self.item_dove_orologic = tools_menu.Append(wx.ID_ANY, _("Indica dov'è &Orologic..."))
        tools_menu.Append(
            wx.ID_PREFERENCES, _("&Impostazioni (Audio/Video/Lingua)...\tCtrl+P")
        )
        self.menu_bar.Append(tools_menu, _("&Strumenti"))

        # Aiuto
        help_menu = wx.Menu()
        help_menu.Append(wx.ID_HELP, _("&Guida Accessibile\tF1"))
        self.item_changelog = help_menu.Append(wx.ID_ANY, _("&Changelog\tF2"))
        self.item_credits = help_menu.Append(wx.ID_ABOUT, _("C&rediti\tF3"))
        # Dalla 10.17.0 l'invito a offrire un caffe' sta qui, e non compare
        # piu' alla chiusura (issue 69).
        self.item_caffe = help_menu.Append(wx.ID_ANY, _("&Offrimi un caffè..."))
        # Dalla 10.18.0 le due voci del PUB, il gruppo di supporto, dopo un
        # separatore (issue 70). Chiedi aiuto ha la A: la C e' di Changelog.
        help_menu.AppendSeparator()
        self.item_entra_al_pub = help_menu.Append(wx.ID_ANY, _("&Entra al PUB (gruppo di supporto)..."))
        self.item_chiedi_aiuto_al_pub = help_menu.Append(wx.ID_ANY, _("Chiedi &aiuto al PUB..."))
        self.menu_bar.Append(help_menu, _("&Aiuto"))

        self.SetMenuBar(self.menu_bar)

        # Menu Bindings
        self.Bind(wx.EVT_MENU, self.on_exit, id=wx.ID_EXIT)
        self.Bind(wx.EVT_MENU, self.on_preferences, id=wx.ID_PREFERENCES)
        self.Bind(wx.EVT_MENU, self.on_help, id=wx.ID_HELP)
        self.Bind(wx.EVT_MENU, self.on_fide_query, self.item_fide_query)
        self.Bind(wx.EVT_MENU, self.on_fide_update, self.item_fide_update)
        self.Bind(wx.EVT_MENU, self.on_local_db, self.item_local_db)
        self.Bind(wx.EVT_MENU, self.on_sync_db, self.item_sync_db)
        self.Bind(wx.EVT_MENU, self.on_changelog, self.item_changelog)
        self.Bind(wx.EVT_MENU, self.on_credits, self.item_credits)
        self.Bind(wx.EVT_MENU, self.on_offrimi_un_caffe, self.item_caffe)
        self.Bind(wx.EVT_MENU, self.on_entra_al_pub, self.item_entra_al_pub)
        self.Bind(wx.EVT_MENU, self.on_chiedi_aiuto_al_pub, self.item_chiedi_aiuto_al_pub)
        self.Bind(wx.EVT_MENU, self.on_new_tournament, id=wx.ID_NEW)
        self.Bind(wx.EVT_MENU, self.on_open_tournament, id=wx.ID_OPEN)
        self.Bind(wx.EVT_MENU, self.on_save_tournament, self.item_salva)
        self.Bind(wx.EVT_MENU, self.on_export_ics, self.item_export_ics)
        self.Bind(wx.EVT_MENU, self.on_canc, self.item_canc)
        self.Bind(wx.EVT_MENU, self.on_backup_cleanup, self.item_backup_cleanup)
        self.Bind(wx.EVT_MENU, self.on_enroll_players, self.item_enroll)
        self.Bind(wx.EVT_MENU, self.on_view_players, self.item_players)
        self.Bind(wx.EVT_MENU, self.on_view_current_round, self.item_round)
        self.Bind(wx.EVT_MENU, self.on_view_standings, self.item_standings)
        self.Bind(wx.EVT_MENU, self.on_rollback_round, self.item_rollback)
        self.Bind(wx.EVT_MENU, self.on_finalize_tournament, self.item_finalize)
        self.Bind(wx.EVT_MENU, self.on_arbitra_con_orologic, self.item_orologic)
        self.Bind(wx.EVT_MENU, self.on_indica_orologic, self.item_dove_orologic)
        self.Bind(wx.EVT_MENU, self.on_view_central, self.item_view_central)
        self.Bind(wx.EVT_MENU, self.on_view_tree, self.item_view_tree)
        self.Bind(wx.EVT_MENU, self.on_view_status, self.item_view_status)

    def _setup_shortcuts(self):
        # Mappa i tasti funzione globali F1-F7
        self.Bind(wx.EVT_CHAR_HOOK, self.on_key_hook)
        # CANC e' il tasto della voce Elimina o annulla la voce scelta del
        # menu File, e arriva con lei a on_canc: dalla 10.19.0 tasto e menu
        # fanno la stessa cosa. La voce mostra il tasto come Canc, che wx non
        # riconosce, e l'acceleratore sta nella tabella della finestra
        # principale, con l'identificativo della voce. CANC arriva a on_canc
        # soltanto dall'albero: nei campi di testo, anche in sola lettura come
        # l'area centrale e la barra di stato, wx lascia il tasto al campo e
        # non lo passa alla tabella. La voce del menu, scelta da qualunque
        # punto, agisce sulla voce scelta nell'albero. Le finestre di dialogo
        # hanno i loro tasti, perche' wx non guarda gli acceleratori della
        # finestra che le ha aperte. Dalla revisione della 10.14.0 alla
        # 10.18.1 CANC aveva un identificativo suo, e la voce scelta dal
        # menu eliminava soltanto il torneo o toglieva il giocatore.
        self.SetAcceleratorTable(wx.AcceleratorTable([(wx.ACCEL_NORMAL, wx.WXK_DELETE, self.item_canc.GetId())]))

    def on_key_hook(self, event):
        key_code = event.GetKeyCode()
        from utils import play_sound

        if key_code == wx.WXK_F1:
            play_sound("apertura")
            self.on_help(None)
        elif key_code == wx.WXK_F2:
            play_sound("lista")
            self.on_changelog(None)
        elif key_code == wx.WXK_F3:
            play_sound("melodia_del_campanello_1")
            self.on_credits(None)
        elif key_code == wx.WXK_F5:
            self.on_view_central(None)
        elif key_code == wx.WXK_F6:
            self.on_view_tree(None)
        elif key_code == wx.WXK_F7:
            self.on_view_status(None)
        else:
            event.Skip()

    # F5, F6 e F7 e le tre voci del menu Visualizza passano dagli stessi
    # gestori, con lo stesso suono e lo stesso effetto. Fino alla 10.8.4 le
    # voci del menu non avevano gestore, e scelte dal menu non facevano
    # niente. Il menu non sposta il focus: quando la voce arriva, il focus e'
    # ancora dove l'utente l'aveva lasciato, e l'arrivo sul pie' di pagina
    # segue la strada di F7, ricalcolo e sezione degli acronimi compresi.

    def on_view_central(self, event):
        from utils import play_sound

        play_sound("spostamento_f5")
        self.main_text.SetFocus()

    def on_view_tree(self, event):
        from utils import play_sound

        play_sound("spostamento_f6")
        self.tree_ctrl.SetFocus()

    def on_view_status(self, event):
        from utils import play_sound

        play_sound("spostamento_f7")
        # Se il focus e' gia' sul pie' di pagina SetFocus non genera
        # EVT_SET_FOCUS, e il ricalcolo va fatto qui, prima. Negli altri
        # casi lo fa _on_focus_pie_di_pagina, e rifarlo qui costerebbe un
        # secondo giro nella cartella dei backup prima che NVDA legga.
        if self.status_text.HasFocus():
            self.update_status_display()
        self.status_text.SetFocus()

    def apply_theme(self):
        """Applica la combinazione di colori ed il font impostati in settings a tutti i controlli."""
        apply_visual_settings(self.main_text, self.settings)
        apply_visual_settings(self.tree_ctrl, self.settings)
        apply_visual_settings(self.status_text, self.settings, force_dialog=True)

        # Applica il tema anche ai sotto-pannelli e alle etichette adiacenti
        if hasattr(self, "left_pane") and self.left_pane:
            apply_visual_settings(self.left_pane, self.settings)
        if hasattr(self, "right_pane") and self.right_pane:
            apply_visual_settings(self.right_pane, self.settings)
        if hasattr(self, "lbl_main") and self.lbl_main:
            apply_visual_settings(self.lbl_main, self.settings)
        if hasattr(self, "lbl_tree") and self.lbl_tree:
            apply_visual_settings(self.lbl_tree, self.settings)
        if hasattr(self, "lbl_status") and self.lbl_status:
            apply_visual_settings(self.lbl_status, self.settings)

        # Il pie' di pagina e' alto tre righe del suo carattere, piu' il bordo
        # e mezza riga di margine. Fino alla 10.6.2 era alto 60 pixel fissi, e
        # con i caratteri dei dialoghi sopra i 12 punti la terza riga spariva;
        # dalla 10.6.3 segue il carattere, anche quando cambia dalle
        # preferenze, che passano di qui (issue 49).
        # Dalla 10.8.7 sotto le righe c'e' la barra di scorrimento
        # orizzontale, che sta fuori dall'area del testo: si conta anche
        # quando, nel momento della misura, non e' ancora comparsa. Il
        # RichEdit la mostra sempre, spenta quando non serve, e allora la
        # differenza fra le due misure la comprende gia'.
        riga = self.status_text.GetCharHeight()
        fuori = self.status_text.GetSize().height - self.status_text.GetClientSize().height
        barra = wx.SystemSettings.GetMetric(wx.SYS_HSCROLL_Y, self.status_text)
        fuori = max(fuori, self.status_text.GetWindowBorderSize().height + barra)
        # Dalla 12.1.0 e' il minimo: chi vede puo' averla piu' alta (issue
        # 107).
        self._tre_righe = riga * 3 + riga // 2 + fuori
        self.status_text.SetMinSize(wx.Size(-1, self._altezza_della_barra_di_stato()))
        self.top_panel.Layout()

    # La larghezza dell'albero e l'altezza della barra di stato (issue 107).

    def _larghezza_scelta(self):
        return misure.scelta(self.settings, "tree_width_percent", misure.ALBERO_MINIMO, misure.ALBERO_MASSIMO)

    def _spazio_dello_splitter(self):
        """La larghezza dello splitter e lo spessore della sua barra."""
        return self.splitter.GetClientSize().width, self.splitter.GetSashSize()

    def _disponi_l_albero(self):
        """Mette la barra fra testo e albero dove dice la percentuale scelta,
        o i 700 punti di fabbrica. La percentuale si ricalcola a ogni cambio
        di misura della finestra; con la misura di fabbrica fa tutto wx, come
        prima della 12.1.0."""
        scelta = self._larghezza_scelta()
        if scelta is None:
            self.splitter.SetMinimumPaneSize(self.FromDIP(misure.PANNELLO_MINIMO))
            self.splitter.SetSashPosition(self.FromDIP(misure.TESTO_DI_FABBRICA))
            return
        larghezza, barra = self._spazio_dello_splitter()
        self.splitter.SetMinimumPaneSize(self.FromDIP(misure.PANNELLO_MINIMO_SCELTO))
        self.splitter.SetSashPosition(max(1, larghezza - barra - round(larghezza * scelta / 100)))

    def _on_misura_dello_splitter(self, event):
        # wx sposta la barra nel suo gestore, che viene dopo questo.
        event.Skip()
        if self._larghezza_scelta() is not None:
            wx.CallAfter(self._ridisponi_l_albero)

    def _ridisponi_l_albero(self):
        if self and self._larghezza_scelta() is not None:
            self._disponi_l_albero()

    def _on_barra_in_movimento(self, event):
        """Il mouse trascina la barra: l'albero resta fra il 15 e l'85 per
        cento della finestra."""
        if not self._barra_trascinata:
            self._barra_trascinata = True
            self._barra_di_partenza = self.splitter.GetSashPosition()
            # Col minimo di fabbrica, in una finestra stretta l'albero non
            # arriverebbe ai suoi limiti.
            self.splitter.SetMinimumPaneSize(self.FromDIP(misure.PANNELLO_MINIMO_SCELTO))
        larghezza, barra = self._spazio_dello_splitter()
        meno = larghezza - barra - round(larghezza * misure.ALBERO_MASSIMO / 100)
        piu = larghezza - barra - round(larghezza * misure.ALBERO_MINIMO / 100)
        event.SetSashPosition(misure.entro(event.GetSashPosition(), max(1, meno), max(1, piu)))

    def _on_barra_lasciata(self, event):
        event.Skip()
        if not self._barra_trascinata:
            return
        if event.GetSashPosition() == self._barra_di_partenza:
            # Un clic senza spostamento: wx manda gli stessi eventi, ma non e'
            # una scelta.
            self._annulla_la_barra()
            return
        self._barra_trascinata = False
        larghezza, barra = self._spazio_dello_splitter()
        albero = misure.percentuale(larghezza - barra - event.GetSashPosition(), larghezza)
        self._ricorda_la_misura("tree_width_percent", misure.entro(albero, misure.ALBERO_MINIMO, misure.ALBERO_MASSIMO))

    def _on_barra_perduta(self, event):
        """Windows ha tolto il mouse a meta': wx smette di trascinare senza
        dirlo, e il prossimo cambio di misura sembrerebbe una scelta."""
        event.Skip()
        if self._barra_trascinata:
            self._annulla_la_barra()

    def _annulla_la_barra(self):
        """La barra fra testo e albero torna dov'era prima del mouse."""
        self._barra_trascinata = False
        self.splitter.SetSashPosition(self._barra_di_partenza)
        if self._larghezza_scelta() is None:
            self.splitter.SetMinimumPaneSize(self.FromDIP(misure.PANNELLO_MINIMO))

    def _altezza_della_barra_di_stato(self):
        """Le tre righe di fabbrica, o la percentuale scelta se e' piu' alta."""
        scelta = misure.scelta(self.settings, "status_height_percent", 0, misure.BARRA_MASSIMA)
        if scelta is None:
            return self._tre_righe
        return max(self._tre_righe, round(self.top_panel.GetClientSize().height * scelta / 100))

    def _on_misura_del_pannello(self, event):
        # Prima della disposizione, che wx fa nel suo gestore, dopo questo.
        event.Skip()
        self.status_text.SetMinSize(wx.Size(-1, self._altezza_della_barra_di_stato()))

    def _alza_la_barra_di_stato(self, altezza):
        """Il mouse trascina il bordo: la barra va dalle sue tre righe al 30
        per cento della finestra."""
        massima = round(self.top_panel.GetClientSize().height * misure.BARRA_MASSIMA / 100)
        altezza = misure.entro(altezza, self._tre_righe, max(self._tre_righe, massima))
        self.status_text.SetMinSize(wx.Size(-1, altezza))
        self.top_panel.Layout()

    def _barra_di_stato_lasciata(self):
        altezza = misure.percentuale(self.status_text.GetSize().height, self.top_panel.GetClientSize().height)
        self._ricorda_la_misura("status_height_percent", min(altezza, misure.BARRA_MASSIMA))

    def _ricorda_la_misura(self, chiave, valore):
        """La scelta fatta col mouse vale subito e resta alla chiusura. Se il
        file non si scrive lo dice error.log: qui non c'e' niente da
        annunciare a chi non sta guardando la barra."""
        self.settings[chiave] = valore
        salva_impostazione(chiave, valore)

    def misure_della_finestra(self):
        """Le misure in percentuale, per la finestra delle impostazioni."""
        larghezza, barra = self._spazio_dello_splitter()
        altezza = self.top_panel.GetClientSize().height
        testo = min(self.FromDIP(misure.TESTO_DI_FABBRICA), larghezza - barra - self.FromDIP(misure.PANNELLO_MINIMO))
        minima = min(misure.BARRA_MASSIMA, math.ceil(100 * self._tre_righe / max(1, altezza)))

        def dell_albero(largo):
            return misure.entro(round(100 * largo / max(1, larghezza)), misure.ALBERO_MINIMO, misure.ALBERO_MASSIMO)

        return misure.Misure(
            albero=dell_albero(self.right_pane.GetSize().width),
            albero_di_fabbrica=dell_albero(larghezza - barra - testo),
            barra=misure.entro(round(100 * self.status_text.GetSize().height / max(1, altezza)), minima, misure.BARRA_MASSIMA),
            barra_di_fabbrica=minima,
            barra_minima=minima,
        )

    def set_status(self, text):
        """Aggiorna il contenuto della barra di stato personalizzata in basso."""
        self.update_status_display(text)

    def update_status_display(self, action_msg=None):
        """Calcola e visualizza le metriche avanzate di progresso e statistiche di gioco.
        Oltre che dopo ogni azione, dalla 10.5.0 la chiamano il timer di un
        minuto, l'arrivo del focus sul pie' di pagina e F7 (issue 53)."""
        if action_msg is not None:
            self.last_status_msg = action_msg
        else:
            if not hasattr(self, "last_status_msg"):
                self.last_status_msg = _("Pronto.")

        lines = [self.last_status_msg]

        if self.current_tournament:
            # Dalla 10.1.0 il pie' di pagina e' fatto di sole percentuali, per
            # acronimo, spiegate nel manuale: i numeri assoluti stanno nella
            # plancia, qui serve la fotografia dello stato del torneo.
            # Dalla 10.5.0 le due righe sono a larghezza fissa, due blocchi
            # da 40 caratteri ciascuna, per la barra braille.
            from datetime import datetime

            from stats import indicatori_pie_di_pagina, righe_pie_di_pagina

            valori = indicatori_pie_di_pagina(
                self.current_tournament,
                datetime.now(),
                self._data_backup_piu_vecchio(),
                self._data_database_fide(),
            )
            lines.extend(righe_pie_di_pagina(valori))

        # Dalla 10.5.0 il testo si riscrive solo se cambia (issue 53). Anche
        # quando cambia, in wxMSW la scrittura riporta il cursore all'inizio
        # e lo stile si applica selezionando tutto il testo: su un campo con
        # il focus la barra braille salterebbe alla prima riga e NVDA potrebbe
        # annunciare la selezione. Il confronto e' con l'ultimo testo scritto
        # e non con GetValue, che nel RichEdit puo' restituire i ritorni a
        # capo in un'altra forma; ChangeValue non genera EVT_TEXT.
        testo = "\n".join(lines)
        if testo == self._testo_pie_di_pagina:
            return
        self._testo_pie_di_pagina = testo
        posto = self._posto_da_tenere()
        self.status_text.ChangeValue(testo)
        apply_visual_settings(self.status_text, self.settings, force_dialog=True)
        if posto is not None:
            self._rimetti_il_cursore(posto)
        self._ricorda_il_cursore()

    def _on_timer_pie_di_pagina(self, event):
        """Ricalcola il pie' di pagina ogni minuto, ma non mentre ha il focus
        logico: sotto il cursore di chi legge non deve cambiare niente. I
        valori si rinfrescano comunque all'arrivo del focus e con F7.
        HasFocus da solo non basta: in wxMSW, con Tornello in secondo piano,
        nessuna finestra ha il focus, e il timer riscriverebbe la barra
        lasciata con il cursore sulla terza riga. Al ritorno la scrittura
        avrebbe riportato il cursore all'inizio, e la barra braille
        ripartirebbe dal messaggio di stato."""
        if self.status_text.HasFocus():
            return
        finestra = self.FindFocus()
        if finestra is not None and finestra is not self:
            # Il focus e' su un'altra finestra di Tornello, quindi non sulla
            # barra, anche se ci e' arrivato passando da una finestra di
            # sistema, senza lasciare traccia in _on_uscita_pie_di_pagina.
            self._pie_di_pagina_col_focus = False
        elif self._pie_di_pagina_col_focus:
            # Tornello e' in secondo piano, o sopra c'e' una finestra di
            # sistema, e il focus tornera' sulla barra: resta com'e'.
            return
        self._ricalcola_pie_di_pagina()

    def _ricalcola_pie_di_pagina(self):
        """Il ricalcolo che nessuno ha chiesto con un'azione, cioe' quello del
        timer e dell'arrivo del focus. Un guasto qui non apre la finestra
        dell'errore imprevisto: dal timer tornerebbe ogni minuto, e dal focus
        senza fine, perche' chiudendola il focus torna sulla barra e il
        ricalcolo si guasta di nuovo. Il guasto va in error.log, con il
        traceback, una volta sola finche' un ricalcolo non riesce; il timer
        continua a girare, cosi' l'aggiornamento riprende da se' appena i dati
        tornano leggibili. Le azioni e F7 premuto sulla barra seguono la
        strada di sempre."""
        try:
            self.update_status_display()
        except Exception as errore:  # noqa: BLE001
            if not self._guasto_pie_di_pagina:
                self._guasto_pie_di_pagina = True
                from gui.settings import _registra

                _registra(f"Aggiornamento automatico del pie' di pagina non riuscito: {errore}")
        else:
            self._guasto_pie_di_pagina = False

    def _on_focus_pie_di_pagina(self, event):
        """Ricalcola il pie' di pagina quando il focus ci arriva, da F7, da
        Tab o dal mouse, prima che lo screen reader lo legga. Il ricalcolo e'
        sincrono: NVDA interroga il controllo solo dopo che il gestore ha
        restituito il thread, e trova gia' i valori nuovi. event.Skip() serve
        perche' il controllo nativo prenda il cursore.
        Non ricalcola quando il focus torna sulla barra che ce l'aveva gia',
        cioe' al ritorno da un'altra applicazione o dopo una finestra di
        sistema: allora il focus non arriva da un'altra finestra di Tornello,
        ma dal nulla o, di passaggio, dalla cornice, e la barra si ritrova
        com'era, con il cursore dove era rimasto. F7 la rinfresca, e
        un'azione fatta nel frattempo l'ha gia' riscritta.
        Dalla 10.6.0, se il focus arriva dall'albero o dall'area principale,
        cioe' con F7, Tab, Maiusc+Tab o un clic, l'area principale mostra la
        sezione del manuale sugli acronimi (issue 54). Non quando torna da un
        dialogo chiuso o da un'altra applicazione: cancellerebbe il report
        appena scritto dall'azione lanciata dalla barra."""
        event.Skip()
        provenienza = event.GetWindow()
        ritorno = self._pie_di_pagina_col_focus and (
            provenienza is None or provenienza is self
        )
        # Chi sta arrivando non e' ancora sulla barra: se il testo cambia si
        # riparte dal messaggio di stato (_posto_da_tenere).
        self._pie_di_pagina_col_focus = ritorno
        if not ritorno:
            self._ricalcola_pie_di_pagina()
        self._pie_di_pagina_col_focus = True
        self._sigle_all_arrivo()
        if provenienza is self.main_text or provenienza is self.tree_ctrl:
            self._mostra_acronimi()

    def _mostra_acronimi(self):
        """Scrive nell'area principale la sezione del manuale che spiega gli
        acronimi del pie' di pagina, da leggere con F5. La sezione resta
        finche' un'altra azione non riscrive l'area: l'albero, F1, un report o
        un messaggio; il timer del pie' di pagina non la tocca mai.
        Non fa niente senza un torneo aperto, perche' senza percentuali non
        c'e' niente da spiegare, ne' durante la procedura guidata, dove l'area
        spiega il campo dell'albero. Se l'area mostra gia' la sezione non la
        riscrive, cosi' il cursore resta dove l'aveva lasciato chi la stava
        leggendo. Non sposta il focus: NVDA non legge i cambi di un controllo
        che non ce l'ha, e la sostituzione e' silenziosa."""
        if not self.current_tournament or self.creation_mode:
            return
        from utils import sezione_del_manuale

        sezione = sezione_del_manuale(self._leggi_manuale(), SEZIONE_DEGLI_ACRONIMI)
        if not sezione:
            return
        # Il RichEdit puo' restituire i ritorni a capo in un'altra forma, e
        # append_log aggiunge quello finale.
        attuale = self.main_text.GetValue().replace("\r\n", "\n").replace("\r", "\n")
        if attuale.rstrip() == sezione.rstrip():
            return
        self.main_text.Clear()
        self.append_log(sezione)

    def _on_uscita_pie_di_pagina(self, event):
        """Il focus lascia il pie' di pagina. Se va su un'altra finestra di
        Tornello, dialoghi compresi, il focus logico se ne va con lui. Se va in
        un'altra applicazione o in una finestra di sistema, come quella per
        aprire i file, wx non la conosce e GetWindow vale None; se va sulla
        cornice, ci passa soltanto. In quei casi il focus logico resta sulla
        barra, dove tornera'."""
        event.Skip()
        self._sigle_all_uscita()
        destinazione = event.GetWindow()
        if destinazione is not None and destinazione is not self:
            self._pie_di_pagina_col_focus = False

    @staticmethod
    def _data_backup_piu_vecchio():
        """Data del backup piu' vecchio; None se non ce ne sono.
        Fino alla 10.4.1 restituiva l'eta' in giorni interi: dalla 10.4.2 il
        conto lo fa indicatori_pie_di_pagina, in secondi. Dalla 10.8.11 e' la
        data in cui la copia e' nata, letta dal nome del file, e non piu'
        quella di modifica, che la copia eredita dall'originale."""
        from config import user_data_path
        from utils import elenca_file_di_backup

        tutti, _vecchi = elenca_file_di_backup(user_data_path("backup"))
        if not tutti:
            return None
        return min(f["data"] for f in tutti)

    @staticmethod
    def _data_database_fide():
        """Data di modifica del database FIDE locale; None se non c'e'."""
        from datetime import datetime

        from config import FIDE_DB_LOCAL_FILE

        try:
            return datetime.fromtimestamp(os.path.getmtime(FIDE_DB_LOCAL_FILE))
        except OSError:
            return None

    def append_log(self, text):
        """Aggiunge testo all'area centrale posizionando il cursore all'inizio del blocco inserito."""
        if not text.endswith("\n"):
            text += "\n"
        insertion_point = self.main_text.GetLastPosition()
        self.main_text.AppendText(text)
        self.main_text.SetInsertionPoint(insertion_point)
        self.main_text.ShowPosition(insertion_point)

    def show_intro_message(self):
        self.main_text.Clear()

        from datetime import datetime

        birth_date = datetime(2025, 6, 10, 0, 34)
        now = datetime.now()

        try:
            from dateutil.relativedelta import relativedelta

            delta = relativedelta(now, birth_date)
            y, m, d, h, mi = (
                delta.years,
                delta.months,
                delta.days,
                delta.hours,
                delta.minutes,
            )
        except Exception:
            diff = now - birth_date
            y = diff.days // 365
            rem_days = diff.days % 365
            m = rem_days // 30
            d = rem_days % 30
            h = diff.seconds // 3600
            mi = (diff.seconds % 3600) // 60

        age_parts = []
        if y > 0:
            age_parts.append(
                _("{} anno").format(y) if y == 1 else _("{} anni").format(y)
            )
        if m > 0:
            age_parts.append(
                _("{} mese").format(m) if m == 1 else _("{} mesi").format(m)
            )
        if d > 0:
            age_parts.append(
                _("{} giorno").format(d) if d == 1 else _("{} giorni").format(d)
            )
        if h > 0:
            age_parts.append(_("{} ora").format(h) if h == 1 else _("{} ore").format(h))
        if mi > 0 or not age_parts:
            age_parts.append(
                _("{} minuto").format(mi) if mi == 1 else _("{} minuti").format(mi)
            )

        age_str = ", ".join(age_parts)

        from utils import format_date_locale

        intro = _(
            "Ciao! Benvenuto, sono Tornello v{} - Sviluppato da {}\n"
            "  sono nato il 10/06/2025 alle 00:34 e oggi ho {} e sarò felicissimo di aiutarti\n"
            "  a gestire i tuoi tornei con sistema svizzero/olandese e i gironi all'italiana.\n\n"
            "La data del mio ultimo rilascio è {}\n\n"
            "Sono progettato con orgoglio per essere completamente utilizzabile con screen reader (NVDA/JAWS).\n"
            "Premi tab, shift+tab o f5, f6 e f7 per esplorare le mie 3 sezioni principali\n"
            "  ma soprattutto presta attenzione a f6, il centro magico dei comandi, si fa quasi tutto da lì, è la tua plancia, capitano!\n\n"
            "Ed ora un po' di tasti rapidi:\n"
            " - F1: Guida / Manuale completo\n"
            " - F2: Visualizza il ChangeLog completo\n"
            " - F3: Visualizza i Crediti e Ringraziamenti\n"
            " - F5: Sposta il focus sulla grande area centrale dei report\n"
            " - F6: Sposta il focus sull'albero di navigazione dei tornei\n"
            " - F7: Sposta il focus sulla barra di stato inferiore\n"
            " - Ctrl+N: Nuovo Torneo (Wizard)\n"
            " - Ctrl+O: Apri Torneo esistente\n"
            " - Ctrl+Shift+E: Esporta le partite pianificate in formato calendario (.ics)\n"
            " - Ctrl+S: Salva lo stato del torneo corrente\n"
            " - Ctrl+I: Finestra di iscrizione e registrazione giocatori\n"
            " - Ctrl+G: Mostra l'elenco dei giocatori iscritti\n"
            " - Ctrl+U: Mostra gli abbinamenti / turno corrente\n"
            " - Ctrl+L: Mostra la classifica del torneo corrente\n"
            " - Ctrl+Z: Time Machine (annulla l'ultimo turno generato; in un girone riporta alla preparazione)\n"
            " - Ctrl+F: Finalizza il torneo (calcola spareggi, aggiorna database ed archivia)\n"
            " - Ctrl+D: Gestione del Database locale dei giocatori\n"
            " - Ctrl+K: Cerca / consulta direttamente il Database FIDE Ratings\n"
            " - Ctrl+Y: Sincronizzazione del Database locale con il tracciato FIDE\n"
        ).format(
            __version__,
            __authors__,
            age_str,
            format_date_locale(__date__.replace(".", "-")),
        )
        # Dalla 10.19.0 anche CANC, in una stringa sua, cosi' le traduzioni
        # del resto della presentazione restano buone.
        intro += _(
            " - Canc: nell'albero, elimina o annulla la voce scelta (torneo, giocatore, turno, partita giocata o programmata)\n"
        )
        self.append_log(intro)
        self._barra_di_riposo()

    def _barra_di_riposo(self):
        """La barra di stato a riposo, dopo il benvenuto e dopo Indietro
        nella procedura guidata, che dalla 10.19.45 con un torneo aperto
        mostra il suo turno corrente al posto del benvenuto. Dalla 10.19.32
        (decisione di Gabriele del 7 novembre 2026), con un torneo aperto, la
        barra lo nomina, anche quando ha le ultime modifiche soltanto in
        memoria: succede con Indietro, che lascia aperto il torneo di prima.
        Fino alla 10.19.31 diceva sempre Nessun torneo caricato, mentre il
        torneo era aperto, e il titolo della finestra lo diceva. La frase si
        ricorda in _frase_di_riposo, perche' non e' un esito da conservare
        (vedi _mostra_i_file_non_leggibili)."""
        if self.current_tournament:
            self._frase_di_riposo = _("Pronto. Torneo aperto: {nome}.").format(
                nome=self.current_tournament.get("name", _("Torneo Sconosciuto"))
            )
        else:
            self._frase_di_riposo = _("Pronto. Nessun torneo caricato.")
        self.set_status(self._frase_di_riposo)

    def _check_fide_db_on_startup(self):
        """Verifica se il DB FIDE locale ha più di 30 giorni e propone l'aggiornamento."""
        if not self.settings.get("check_fide_at_startup", True):
            return

        from config import FIDE_DB_JSON_LEGACY, FIDE_DB_LOCAL_FILE
        from fide_db import cleanup_legacy_json, fide_db_exists

        # Fallback: se esiste il vecchio JSON ma non il nuovo SQLite, elimina il JSON
        if not fide_db_exists() and os.path.exists(FIDE_DB_JSON_LEGACY):
            cleanup_legacy_json()

        if os.path.exists(FIDE_DB_LOCAL_FILE):
            from datetime import datetime

            # Nel try ci sta soltanto la lettura della data del file, che e'
            # l'unica cosa che puo' fallire per un errore di sistema: prima
            # copriva anche le finestre qui sotto, e se una di quelle si
            # rompeva chi aveva appena risposto di si' non vedeva aprirsi
            # niente e non sapeva perche'. Il ramo else, poche righe piu'
            # giu', le stesse finestre le apre senza rete.
            try:
                file_mod_timestamp = os.path.getmtime(FIDE_DB_LOCAL_FILE)
                file_age_days = (
                    datetime.now() - datetime.fromtimestamp(file_mod_timestamp)
                ).days
            except OSError:
                # Senza la data del file non si puo' decidere niente: si tace e
                # si lascia perdere il controllo, che e' facoltativo.
                return
            if file_age_days >= 30:
                msg = _(
                    "Il database FIDE locale è stato aggiornato {days} giorni fa.\n"
                    "Si consiglia di verificare e scaricare l'aggiornamento più recente.\n"
                    "Vuoi procedere con il controllo e lo scaricamento ora?"
                ).format(days=file_age_days)
                dlg = AccessibleMsgDialog(
                    self, _("Aggiornamento Database FIDE"), msg, style=wx.YES_NO
                )
                if dlg.ShowModal() == wx.ID_YES:
                    dlg.Destroy()
                    from gui.dialogs.fide_update_dialog import FideUpdateDialog

                    update_dlg = FideUpdateDialog(self, self.settings)
                    update_dlg.ShowModal()
                    # Se nel frattempo la finestra e' stata distrutta, per
                    # esempio perche' il programma si chiude, non c'e' piu'
                    # niente da distruggere.
                    if update_dlg:
                        update_dlg.Destroy()
                else:
                    dlg.Destroy()
        else:
            # Nessun DB FIDE trovato: proponi il download
            msg = _(
                "Il database FIDE locale non è presente.\n"
                "È necessario scaricarlo per poter cercare giocatori "
                "nel database FIDE internazionale.\n\n"
                "Vuoi scaricarlo ora?"
            )
            dlg = AccessibleMsgDialog(
                self, _("Database FIDE Mancante"), msg, style=wx.YES_NO
            )
            if dlg.ShowModal() == wx.ID_YES:
                dlg.Destroy()
                from gui.dialogs.fide_update_dialog import FideUpdateDialog

                update_dlg = FideUpdateDialog(self, self.settings)
                update_dlg.ShowModal()
                if update_dlg:
                    update_dlg.Destroy()
            else:
                dlg.Destroy()

    def _controlli_di_avvio(self):
        """Le domande dell'avvio sul database FIDE e sui backup, una dopo
        l'altra. Le chiama la fine del controllo aggiornamenti, dalla 10.8.2:
        prima partivano insieme a lui, ciascuna con il suo CallAfter, e il
        ciclo modale della prima faceva aprire le altre sopra di lei. Da
        sorgente il controllo aggiornamenti finisce subito, e la domanda FIDE
        arriva come prima.
        Un guasto della domanda FIDE non fa saltare quella sui backup, come
        quando partivano separate: la domanda sui backup arriva lo stesso, e
        il guasto va poi alla finestra dell'errore imprevisto."""
        try:
            self._check_fide_db_on_startup()
        finally:
            try:
                self._check_backup_on_startup()
            finally:
                # Dalla 12.2.0, per ultimo: un risultato di Orologic rimasto
                # in attesa, o una partita ancora aperta li' (issue 115).
                self._orologic_all_avvio()

    def _finestra_libera(self):
        """Vero se nessun dialogo modale e' aperto. Un dialogo modale di wx,
        o una finestra di sistema come quella di scelta di un file, disabilita
        la finestra principale; i dialoghi di wx si riconoscono anche da
        IsModal."""
        if not self.IsEnabled():
            return False
        return not any(
            isinstance(finestra, wx.Dialog) and finestra.IsModal()
            for finestra in wx.GetTopLevelWindows()
        )

    def _quando_libera(self, funzione, *argomenti):
        """Chiama funzione subito se la finestra e' libera, altrimenti
        riprova ogni secondo finche' non lo diventa: cosi' un messaggio o una
        domanda non si aprono mai sopra un dialogo che l'utente sta usando.
        Se nel frattempo la finestra principale si chiude, lascia perdere."""
        if not self or self.IsBeingDeleted():
            return
        if self._finestra_libera():
            funzione(*argomenti)
        else:
            wx.CallLater(RIPROVA_A_FINESTRA_LIBERA_MS, self._quando_libera, funzione, *argomenti)

    def _un_avviso_da_dire(self):
        """A cose fatte, e mai sopra un'altra finestra."""
        if wx.GetApp():
            wx.CallAfter(self._quando_libera, self._di_gli_avvisi)

    def _di_gli_avvisi(self):
        """I guasti trovati da chi non conosce la finestra, per esempio un
        report che non si scrive, in un messaggio solo, a cose fatte. Fino
        alla 12.3.0 li diceva soltanto una riga stampata (issue 100)."""
        from utils import play_sound

        frasi = avvisi.in_attesa()
        if frasi:
            play_sound("errore")
            self._dialogo_informativo(_("Qualcosa non è riuscito"), "\n".join(frasi))

    def _check_updates_async(self):
        """Avvia il controllo aggiornamenti in un thread asincrono per non bloccare l'avvio della GUI."""
        import threading

        t = threading.Thread(target=self._run_update_check, daemon=True)
        t.start()

    def _run_update_check(self):
        """Nel thread: il giro intero dell'aggiornamento, condotto da
        gestisci_aggiornamento di GBUtils (issue 37). Tace finche' non c'e'
        una versione nuova, e da sorgente non fa niente. La proposta con le
        note la fa _proponi_aggiornamento, lo scaricamento lo segue
        _avanzamento_aggiornamento, e gli esiti, pochi e tutti utili, si
        raccolgono per mostrarli alla fine, sul thread della finestra.
        Fino alla 10.6.5 il controllo chiamava update_checker, ignorava le
        note e ingoiava qualunque errore con un except: pass."""
        avvisi = []
        try:
            from GBUtils import gestisci_aggiornamento

            from aggiornamenti import API_RELEASE, NOME_APP

            pronto = gestisci_aggiornamento(
                NOME_APP,
                __version__,
                API_RELEASE,
                proponi=self._proponi_aggiornamento,
                avvisa=avvisi.append,
                avanzamento=self._avanzamento_aggiornamento,
                traduci=_,
            )
        except Exception as errore:  # noqa: BLE001 - il thread non ha nessuno a cui passare un guasto
            # Senza aggiornamento il programma prosegue, e le domande
            # dell'avvio devono arrivare lo stesso: il guasto va in error.log.
            from gui.settings import _registra

            _registra(f"Controllo aggiornamenti non riuscito: {errore}")
            pronto = False
        wx.CallAfter(self._fine_aggiornamento, pronto, avvisi)

    def _proponi_aggiornamento(self, versione_attuale, versione_nuova, note):
        """La risposta dell'utente, che gestisci_aggiornamento aspetta.

        Arriva dal thread del controllo, ma la finestra vive su quello
        principale: la domanda si porta li' con CallAfter e il thread resta
        fermo finche' non si sa la risposta, perche' e' lei a dire se
        scaricare. La finestra si apre soltanto quando nessun dialogo modale
        e' aperto, altrimenti si riprova dopo un secondo senza rispondere.
        Col si' si apre la finestra dello scaricamento prima di rispondere,
        cosi' il resto del programma e' gia' bloccato quando lo scaricamento
        comincia. E' il ponte di Dadillo e di Cartella.
        """
        import threading

        risposta = []
        risposto = threading.Event()

        def nella_finestra():
            if not self or self.IsBeingDeleted():
                # La finestra principale non c'e' piu': si risponde di no.
                risposto.set()
                return
            if not self._finestra_libera():
                wx.CallLater(RIPROVA_A_FINESTRA_LIBERA_MS, nella_finestra)
                return
            try:
                # Dalla 10.20.3 (issue 74) un torneo con modifiche soltanto in
                # memoria si salva, o si lascia con Si' alla domanda, prima
                # dello scaricamento: con No l'aggiornamento non parte. Fino
                # alla 10.20.2 la domanda arrivava alla chiusura, con lo
                # script che aspetta trenta secondi e poi rinuncia.
                if self._chiedi_aggiornamento(versione_attuale, versione_nuova, note) and self._si_puo_lasciare_il_torneo():
                    self._apri_avanzamento()
                    risposta.append(True)
            finally:
                risposto.set()

        wx.CallAfter(nella_finestra)
        risposto.wait()
        return bool(risposta)

    def _chiedi_aggiornamento(self, versione_attuale, versione_nuova, note):
        """La finestra con le due versioni e le note: vero per Aggiorna
        adesso, falso per Non adesso, ESC o la chiusura della finestra."""
        from gui.dialogs.update_dialog import UpdateDialog

        dlg = UpdateDialog(self, versione_attuale, versione_nuova, note, self.settings)
        scelta = dlg.ShowModal()
        dlg.Destroy()
        return scelta == wx.ID_YES

    def _apri_avanzamento(self):
        """Apre la finestra dello scaricamento e blocca tutte le altre. Il
        blocco e' un wx.WindowDisabler e non un ShowModal: il ciclo modale
        annidato non tornerebbe finche' la finestra resta aperta, e il thread
        del controllo aspetterebbe la risposta per tutto quel tempo, senza
        mai scaricare. Durante lo scaricamento non si puo' cominciare niente,
        per esempio l'inserimento di un risultato, che la chiusura per
        l'aggiornamento interromperebbe a meta'."""
        from gui.dialogs.update_dialog import UpdateProgressDialog

        dialogo = UpdateProgressDialog(self, self.settings)
        dialogo.Show()
        self._dialogo_avanzamento = dialogo
        self._disabilitatore = wx.WindowDisabler(dialogo)

    def _avanzamento_aggiornamento(self, preso, totale):
        """Nel thread dello scaricamento: i byte presi e il totale, a ogni
        punto percentuale, passano alla finestra sul thread principale."""
        wx.CallAfter(self._mostra_avanzamento, preso, totale)

    def _mostra_avanzamento(self, preso, totale):
        if self and self._dialogo_avanzamento:
            self._dialogo_avanzamento.aggiorna(preso, totale)

    def _chiudi_avanzamento(self):
        """Toglie il blocco e poi chiude la finestra dello scaricamento. In
        quest'ordine: chiusa per prima, con il resto ancora disabilitato,
        Windows darebbe il fuoco a un'altra applicazione."""
        self._disabilitatore = None
        if self._dialogo_avanzamento:
            self._dialogo_avanzamento.Destroy()
        self._dialogo_avanzamento = None

    def _fine_aggiornamento(self, pronto, avvisi):
        """Sul thread della finestra, quando gestisci_aggiornamento ha finito.

        Se l'aggiornamento e' pronto lo script che lo applica e' gia' partito
        e aspetta la chiusura del programma soltanto una trentina di secondi:
        l'esito va nella barra di stato e non in una finestra modale, che
        aspetterebbe chi la chiude, e il programma si chiude da solo, con le
        copie di chiusura di sempre.
        Altrimenti si mostrano gli esiti raccolti, se ce ne sono, per esempio
        lo scaricamento non riuscito, e poi arrivano le domande dell'avvio.
        """
        if not self:
            return
        self._chiudi_avanzamento()
        if pronto:
            # La chiusura non dipende dal messaggio: scriverlo ricalcola il
            # pie' di pagina, che legge la cartella dei backup e la data del
            # database FIDE, e un guasto li' lascerebbe il programma aperto,
            # con la finestra dell'errore imprevisto e lo script che dopo
            # trenta secondi rinuncia all'aggiornamento. Il guasto va in
            # error.log, come quelli del ricalcolo automatico.
            if avvisi:
                try:
                    self.set_status(avvisi[-1])
                except Exception as errore:  # noqa: BLE001 - la chiusura che applica l'aggiornamento viene prima del messaggio
                    from gui.settings import _registra

                    _registra(f"Esito dell'aggiornamento non scritto nella barra di stato: {errore}")
            # Una chiusura che non si puo' fermare: la domanda sul torneo non
            # salvato e' gia' venuta prima dello scaricamento, e on_close
            # riprova il salvataggio senza chiedere niente.
            self.Close(True)
            return
        self._quando_libera(self._dopo_aggiornamento, list(avvisi))

    def _dopo_aggiornamento(self, avvisi):
        """Gli esiti dell'aggiornamento non applicato, se ce ne sono, e poi le
        domande dell'avvio, che arrivano anche se il messaggio degli esiti si
        guasta: il guasto va poi alla finestra dell'errore imprevisto."""
        try:
            if avvisi:
                dlg = AccessibleMsgDialog(self, _("Aggiornamento di Tornello"), "\n".join(avvisi))
                dlg.ShowModal()
                dlg.Destroy()
        finally:
            self._controlli_di_avvio()

    def _check_backup_on_startup(self):
        """Scansiona la cartella dei backup alla ricerca di file più vecchi di 18 mesi."""
        backup_dir = user_data_path("backup")
        if not os.path.exists(backup_dir):
            return

        from datetime import datetime, timedelta

        from config import DATE_FORMAT_ISO

        try:
            from dateutil.relativedelta import relativedelta

            has_dateutil = True
        except ImportError:
            has_dateutil = False

        today = datetime.now()
        # Fino alla 10.8.10 il ripiego senza dateutil era datetime.timedelta,
        # che sulla classe datetime non esiste, e il controllo si fermava.
        diciotto_mesi = relativedelta(months=18) if has_dateutil else timedelta(days=548)
        limit_date = today - diciotto_mesi

        # Stessa lettura della finestra di pulizia, e come li' si tolgono
        # prima le cartelle dell'anno e del mese rimaste vuote.
        from utils import elenca_file_di_backup, rimuovi_cartelle_vuote

        rimuovi_cartelle_vuote(backup_dir)

        # Il No di un avvio precedente rinvia l'avviso di 18 mesi. Fino alla
        # 10.8.10 il rinvio si otteneva portando a oggi la data di modifica
        # dei file vecchi: le copie cambiavano data, e la loro eta' non si
        # poteva piu' ricostruire. Adesso la data sta nelle impostazioni e i
        # file restano come sono; una data illeggibile non rinvia niente.
        impostazioni = self.settings
        rinvio = impostazioni.get(RINVIO_AVVISO_BACKUP) if impostazioni else None
        if rinvio:
            try:
                if today.date() < datetime.strptime(rinvio, DATE_FORMAT_ISO).date():
                    return
            except (TypeError, ValueError):
                pass

        _tutti, vecchi = elenca_file_di_backup(backup_dir, limit_date)
        if not vecchi:
            return

        old_count = len(vecchi)
        # Con un file solo il messaggio va al singolare: fino alla 10.13.27
        # diceva Sono stati individuati 1 file di backup piu' vecchi.
        if old_count == 1:
            msg = _(
                "È stato individuato un file di backup più vecchio di 18 mesi.\n"
                "Si consiglia di effettuare una pulizia per liberare spazio su disco.\n\n"
                "Vuoi aprire la finestra delle copie di sicurezza adesso? La copia più vecchia di 18 mesi sarà già selezionata.\n\n"
                "Nota: Scegliendo 'No', questo controllo non ti verrà riproposto per altri 18 mesi, "
                "e il file resta com'è."
            )
        else:
            msg = _(
                "Sono stati individuati {count} file di backup più vecchi di 18 mesi.\n"
                "Si consiglia di effettuare una pulizia per liberare spazio su disco.\n\n"
                "Vuoi aprire la finestra delle copie di sicurezza adesso? Le copie più vecchie di 18 mesi saranno già selezionate.\n\n"
                "Nota: Scegliendo 'No', questo controllo non ti verrà riproposto per altri 18 mesi, "
                "e i file restano come sono."
            ).format(count=old_count)

        dlg = AccessibleMsgDialog(
            self, _("Pulizia Backup Consigliata"), msg, style=wx.YES_NO
        )
        res = dlg.ShowModal()
        dlg.Destroy()

        if res == wx.ID_YES:
            # La finestra delle copie, con le copie vecchie gia' selezionate:
            # dalla 10.9.0 non c'e' piu' il pulsante Elimina consigliati, e
            # basta premere Elimina selezionati.
            self.on_backup_cleanup(None, seleziona=[f["path"] for f in vecchi])
        elif impostazioni is not None:
            impostazioni[RINVIO_AVVISO_BACKUP] = (today + diciotto_mesi).strftime(
                DATE_FORMAT_ISO
            )
            # Sul disco va la sola chiave del rinvio. save_settings riscrive
            # anche selected_language.json con la lingua delle impostazioni:
            # a chi non ha mai salvato le Preferenze avrebbe rimesso
            # l'italiano dei valori di fabbrica al posto della lingua del
            # sistema. salva_impostazione scrive gia' in error.log il motivo
            # di un salvataggio mancato: in quel caso l'avviso torna al
            # prossimo avvio, che e' il male minore.
            salva_impostazione(
                RINVIO_AVVISO_BACKUP, impostazioni[RINVIO_AVVISO_BACKUP]
            )

    def _scan_and_load_initial_tournament(self):
        """Scansiona i file torneo in corso ed effettua il caricamento automatico se ce n'è solo uno."""
        tournament_files = self._file_dei_tornei()[0]

        # Se c'è esattamente un solo torneo attivo, lo carichiamo all'avvio
        if len(tournament_files) == 1:
            filepath = tournament_files[0]
            self.load_tournament(filepath)
        else:
            self.populate_tree()

    def load_tournament(self, filepath, rebuild_tree=True, tieni_il_precedente=False, gia_letto=None):
        """Carica un torneo dal file JSON. Se il file non si legge, o non e'
        un torneo, lo dicono un messaggio e la barra di stato. Con
        tieni_il_precedente, che passa Apri Torneo, il torneo aperto prima
        resta aperto, se e' un altro file (vedi _torneo_non_aperto). Con
        gia_letto, i dati che _leggi_il_torneo ha gia' letto dal file, il file
        non si rilegge: dalla 10.19.29 Apri Torneo lo legge prima della
        domanda Torneo non salvato, e dalla correzione della 10.19.29 passa
        quei dati soltanto se la domanda non puo' essere uscita."""
        try:
            data = self._leggi_il_torneo(filepath) if gia_letto is None else gia_letto
        except (OSError, ValueError, RecursionError) as errore:
            # ValueError comprende il JSON rovinato, il testo che non e'
            # UTF-8 e FileNonTorneo. Dalla correzione della 10.19.29 anche un
            # json annidato oltre il limite di Python, che json.load rifiuta
            # con RecursionError, e' un file che non si legge, come in
            # omonimi.py dalla 10.19.13: dalla 10.13.10 l'errore usciva
            # dall'apertura, e la finestra non lo diceva.
            self._torneo_non_aperto(filepath, errore, rebuild_tree, tieni_il_precedente)
            return
        try:
            from tournament import allinea_i_turni_del_girone

            iscritti = self._conti_dell_apertura(allinea_i_turni_del_girone(data))
        except Exception as errore:  # noqa: BLE001 - qualunque errore dei conti e' un file che non si apre
            # Dalla correzione della 10.19.29 i conti sui dati si fanno prima
            # che il torneo prenda il posto di quello aperto: con
            # tieni_il_precedente un file con la forma di un torneo, ma con un
            # iscritto senza il suo identificativo, lascia aperto il torneo di
            # prima, come un file che non si legge. Fino ad allora l'errore
            # arrivava con il torneo gia' al suo posto, e nessun torneo
            # restava aperto: quello di prima perdeva le modifiche soltanto
            # in memoria.
            self._torneo_non_aperto(filepath, errore, rebuild_tree, tieni_il_precedente)
            return
        try:
            self.current_tournament = data
            # Il percorso si tiene nella forma in cui lo scrive l'albero:
            # Apri Torneo puo' restituire lo stesso file con altre maiuscole,
            # e i confronti esatti fra percorsi, come i bersagli del cursore
            # dopo un risultato, non lo riconoscerebbero.
            self.active_filename, elencato = self._percorso_come_nell_albero(filepath)
            # Il torneo appena letto dal suo file non ha modifiche soltanto in
            # memoria, e quelle del torneo di prima non ci sono piu': il
            # messaggio Torneo non salvato puo' tornare al primo salvataggio
            # che non riesce. Fino alla correzione della revisione della
            # 10.19.19 la memoria si svuotava soltanto con un salvataggio
            # riuscito: un torneo riaperto, per esempio scendendo con le
            # frecce su un altro torneo e risalendo, non diceva piu' che le
            # modifiche nuove non si salvavano.
            self._tornei_non_salvati.clear()
            self._turni_riaperti = None

            # Ricostruisce players_dict per l'interfaccia grafica
            self.current_tournament["players_dict"] = iscritti
            self._ricorda_la_raccolta_rimasta(self.current_tournament, self.active_filename)

            t_name = data.get("name", _("Torneo Sconosciuto"))
            self._aggiorna_titolo()
            # Il menu Torneo segue il torneo appena caricato, qualunque strada
            # lo abbia caricato. Fino alla 10.13.12 lo accendeva solo la
            # ricostruzione dell'albero: scegliendo un torneo con le frecce
            # le voci restavano spente, e Ctrl+L e Ctrl+F tacevano.
            self.update_menu_states()

            # Carica il report del turno corrente nell'area centrale
            self.show_current_round_report()

            if rebuild_tree:
                self.populate_tree()
            if elencato:
                esito = _("Torneo '{name}' caricato con successo.").format(name=t_name)
            else:
                # Un file preso fuori dalla cartella del programma e
                # dall'archivio puo' avere lo stesso nome di un torneo
                # dell'albero: la cartella li distingue.
                esito = _(
                    "Torneo '{name}' caricato con successo, dalla cartella {cartella}."
                ).format(name=t_name, cartella=_nome_della_cartella(filepath))
            self.set_status(esito)
        except Exception as errore:
            self._torneo_non_aperto(filepath, errore, rebuild_tree, False)

    def _ricorda_la_raccolta_rimasta(self, torneo, file_del_torneo):
        """All'apertura del torneo, con il file file_del_torneo, se la sua
        raccolta delle partite nella cartella ha partite che il torneo non
        ha, e' una raccolta rimasta, e
        si ricorda in _raccolte_ritrovate: al primo salvataggio che scrive la
        raccolta nuova, che per un torneo senza partite in PGN e' quello del
        primo PGN nuovo, va nella cartella backup prima di essere sostituita,
        anche dopo una chiusura di Tornello. Anche una raccolta che non si
        legge, per esempio perche' un altro programma la tiene aperta, e'
        rimasta, e non si sostituisce finche' non si legge. La raccolta di
        un'altra edizione archiviata non lo e', e
        segue la strada della guardia; nemmeno quella identica alla raccolta
        che il torneo scriverebbe. Lo decide raccolta_rimasta_all_apertura di
        omonimi.py; l'apertura non salva il torneo, e non tocca la raccolta
        (revisione della 10.19.13, decisione di Gabriele del 4 novembre
        2026). Vale per ogni strada che apre il torneo, anche per il
        ripristino dalla finestra Copie di sicurezza, che carica il torneo
        ripristinato: fino alla stessa revisione era rimasta soltanto la
        raccolta di un torneo senza partite in PGN, e un ripristino che gli
        ridava partite in PGN lasciava sostituire la raccolta senza copia.
        Dalla 10.19.58 la chiede anche _report_del_torneo_ripristinato, per
        il torneo ripristinato che la finestra non carica, prima di
        scriverne la raccolta, come se lo aprisse e lo salvasse."""
        from omonimi import raccolta_rimasta_all_apertura

        chiave = raccolta_rimasta_all_apertura(torneo, file_del_torneo)
        if chiave:
            self._raccolte_ritrovate.add(chiave)

    def _leggi_il_torneo(self, filepath):
        """I dati del torneo scritto nel file. Un file del programma, come il
        database dei giocatori, le impostazioni o la lingua scelta, e un JSON
        senza la forma di un torneo sollevano FileNonTorneo: fino alla
        10.13.11 Apri Torneo li apriva come tornei, e con il database dei
        giocatori CANC su una persona la toglieva dal database, con il suo
        Elo e il suo storico."""
        from config import PLAYER_DB_FILE
        from gui.settings import SETTINGS_FILE

        nome = os.path.basename(filepath)
        del_programma = {
            _chiave_del_percorso(f)
            for f in (
                PLAYER_DB_FILE,
                SETTINGS_FILE,
                user_data_path("selected_language.json"),
            )
        }
        if _chiave_del_percorso(filepath) in del_programma:
            raise FileNonTorneo(
                _(
                    "Il file {name} è un file del programma, non un torneo, e Tornello non lo apre come torneo."
                ).format(name=nome)
            )
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        # La forma e la frase di Non è un torneo, dalla 10.19.47, vengono
        # da con_la_forma_di_un_torneo di omonimi.py.
        return con_la_forma_di_un_torneo(data, filepath)

    def _conti_dell_apertura(self, data):
        """Correzione della 10.19.29. I conti che l'apertura fa sui dati del
        torneo letti dal file, prima di mostrarlo: players_dict, che
        restituisce, il testo dell'area centrale e il giro dell'albero sui
        turni e sulle loro partite. Non cambiano niente: sollevano l'errore
        che l'apertura darebbe, per esempio per un file che ha il nome, gli
        iscritti e i turni, ma un iscritto senza il suo identificativo, o un
        turno o una partita che non sono un dizionario. Li fanno
        load_tournament, prima che il torneo prenda il posto di quello
        aperto, e Apri Torneo, prima della domanda Torneo non salvato: fino
        ad allora quel file faceva uscire la domanda, e con Si' l'errore
        arrivava dopo, e chiudeva il torneo di prima con le sue modifiche
        soltanto in memoria. _ha_la_forma_di_un_torneo, che usano anche
        l'albero e omonimi.py, resta com'e'."""
        iscritti = {p["id"]: p for p in data.get("players", [])}
        self._resoconto_del_turno_corrente({**data, "players_dict": iscritti})
        for turno in data.get("rounds", []):
            for partita in turno.get("matches", []):
                partita.get("result")
        controlla_la_forma(data)
        return iscritti

    def _torneo_non_aperto(self, filepath, errore, rebuild_tree, tieni_il_precedente):
        """Dice perche' il file non si e' aperto, e lascia il torneo aperto
        in uno stato vero. Con tieni_il_precedente resta aperto il torneo di
        prima, se c'e' ed e' un altro file, e la barra di stato lo dice: fino
        alla 10.13.9 lo riapriva per caso il ridisegno dell'albero, e la
        barra diceva caricato con successo. Altrimenti nessun torneo resta
        aperto: un torneo che non si rilegge non resta in memoria in una
        versione vecchia, che il primo salvataggio riscriverebbe sul file."""
        from utils import play_sound

        play_sound("errore")
        if isinstance(errore, FileNonTorneo):
            self._dialogo_informativo(_("Non è un torneo"), str(errore))
        else:
            # Dalla 10.19.33 (decisione di Gabriele del 7 novembre 2026) il
            # file che non si apre lo dice il messaggio Apertura non
            # riuscita, nella finestra accessibile e con il suono
            # dell'errore, con il file e del motivo la sola descrizione: per
            # un file sparito No such file or directory, per un json rovinato
            # il testo dell'errore di json. Vale per ogni strada che apre un
            # torneo: Apri Torneo, le frecce e INVIO sulla voce di un torneo,
            # l'avvio con un torneo solo nella cartella. Fino alla 10.19.32,
            # e gia' nella 10.0.0, era un wx.MessageBox senza suono, Errore
            # nel caricamento del torneo, con il testo intero dell'errore,
            # che per un file sparito aveva il percorso con le barre doppie.
            self._dialogo_informativo(
                _("Apertura non riuscita"),
                _("Il file {file} non si è potuto aprire: {motivo}.").format(
                    file=filepath, motivo=_descrizione_del_motivo(errore)
                ),
            )
        if (
            tieni_il_precedente
            and self.current_tournament
            and not self._e_il_torneo_aperto(filepath)
        ):
            self.set_status(
                _("Il torneo non si è aperto: resta aperto '{name}'.").format(
                    name=self.current_tournament.get("name", _("Torneo Sconosciuto"))
                )
            )
            return
        self._nessun_torneo_aperto()
        if rebuild_tree:
            self.populate_tree()
        self.set_status(_("Il torneo non si è aperto: nessun torneo aperto."))

    def _file_dei_tornei(self):
        """I file che l'albero legge da se': i tornei della cartella del
        programma, senza il database dei giocatori e le impostazioni, e
        quelli dell'archivio dei tornei conclusi. Due elenchi, in quest'ordine.
        I primi li cerca tornei_nella_cartella_del_programma di tournament.py.
        Dalla 10.19.46 anche la cartella dell'archivio passa da glob.escape,
        come in omonimi.py: in una cartella del programma con le parentesi
        quadre nel nome, come Tornello [prova], glob le leggeva come un
        insieme di caratteri, e fino alla 10.19.45, e gia' nella 10.0.0,
        l'albero non trovava i Tornei Conclusi (decisione di Gabriele dell'8
        novembre 2026)."""
        from tournament import tornei_nella_cartella_del_programma

        in_cartella = tornei_nella_cartella_del_programma()
        in_archivio = glob.glob(
            os.path.join(glob.escape(ARCHIVED_TOURNAMENTS_DIR), "**", "Tornello - *.json"),
            recursive=True,
        )
        return in_cartella, in_archivio

    def _percorso_come_nell_albero(self, filepath):
        """Il percorso del file nella forma in cui lo scrive l'albero, e se
        l'albero lo trova da se'. Un file fuori dalla cartella del programma
        e dall'archivio resta com'e', reso assoluto."""
        chiave = _chiave_del_percorso(filepath)
        in_cartella, in_archivio = self._file_dei_tornei()
        for f in in_cartella + in_archivio:
            if _chiave_del_percorso(f) == chiave:
                return f, True
        return os.path.abspath(filepath), False

    def _aggiorna_titolo(self):
        """Il titolo della finestra dice il torneo aperto, oppure che non ce
        n'e' nessuno."""
        if self.current_tournament:
            t_name = self.current_tournament.get("name", _("Torneo Sconosciuto"))
            titolo = _("Versione {version} - Data Rilascio {date} - [{name}]").format(
                version=__version__, date=__date__, name=t_name
            )
        else:
            titolo = _(
                "Versione {} - Data Rilascio {} - [Nessun Torneo Caricato]"
            ).format(__version__, __date__)
        self.SetTitle(f"Tornello - {titolo}")

    def _nome_nuovo_nel_titolo_e_nell_albero(self, vecchio, nuovo):
        """Dopo il cambio di nome dal ramo Dati, da vecchio a nuovo, il titolo
        della finestra e le voci dell'albero che dicono il nome del torneo
        aperto, la voce del torneo e, per un torneo in preparazione, Avvio
        torneo, dicono subito il nome nuovo. L'albero non si ricostruisce, e
        il cursore resta dov'era, sulla voce Nome torneo del ramo Dati: NVDA
        non sente un albero nuovo. La voce del torneo tiene quello che ha
        dopo il nome, come la cartella fra parentesi di un torneo aperto da
        un'altra cartella. Fino alla 10.19.15, e gia' nella 10.0.0, il titolo
        diceva il nome di prima finche' il torneo non si riapriva, e quelle
        voci finche' l'albero non si ricostruiva (decisione di Gabriele del 5
        novembre 2026)."""
        self._aggiorna_titolo()
        radice = getattr(self, "tree_root", None)
        if not (radice and radice.IsOk()):
            return
        voce = self._voce_del_torneo_aperto()
        if voce is not None:
            testo = self.tree_ctrl.GetItemText(voce)
            # Dalla 10.19.17 il ramo Dati non accetta un nome vuoto: un nome
            # di prima vuoto viene soltanto da un file scritto cosi', e
            # allora anche la voce lo dice vuoto. Il controllo che la
            # revisione della 10.19.16 aveva aggiunto per il nome vuoto
            # accettato da Dati non serve piu'.
            seguito = _seguito_dell_etichetta(testo, vecchio)
            if seguito is not None:
                self.tree_ctrl.SetItemText(voce, nuovo + seguito)
        # Avvio torneo sta al primo livello; sotto i turni c'e' calcola il
        # turno 1, con la stessa azione, che il nome non lo dice.
        figlia, cookie = self.tree_ctrl.GetFirstChild(radice)
        while figlia.IsOk():
            dati = self.tree_ctrl.GetItemData(figlia)
            if (
                isinstance(dati, dict)
                and dati.get("action") == "start_tournament_matchmaking_action"
                and self._e_il_torneo_aperto(dati.get("filepath"))
            ):
                self.tree_ctrl.SetItemText(figlia, _("Avvio torneo: {name}").format(name=nuovo))
            figlia, cookie = self.tree_ctrl.GetNextChild(radice, cookie)

    def _nessun_torneo_aperto(self):
        """Toglie dalla memoria il torneo aperto, e il titolo e il menu
        Torneo lo dicono subito. Fino alla 10.13.9, dopo una finalizzazione,
        il titolo restava sul torneo appena chiuso. Con il torneo esce dalla
        memoria anche il ricordo del suo messaggio Torneo non salvato, come
        in load_tournament: fino alla correzione della revisione della
        10.19.19 restava, e un torneo nuovo della procedura guidata con lo
        stesso file, che di nuovo non si salvava, non lo diceva piu'."""
        self._tornei_non_salvati.clear()
        self._turni_riaperti = None
        self.current_tournament = None
        self.active_filename = None
        self._aggiorna_titolo()
        self.update_menu_states()

    def _e_il_torneo_aperto(self, filepath):
        """Vero se filepath e' il file del torneo aperto, anche scritto con
        altre maiuscole o in un'altra forma."""
        if not (filepath and self.current_tournament and self.active_filename):
            return False
        return _chiave_del_percorso(filepath) == _chiave_del_percorso(
            self.active_filename
        )

    @contextmanager
    def _albero_senza_caricamenti(self):
        """Il blocco in cui l'albero si svuota o perde una voce. Cancellando
        la voce selezionata il controllo di Windows sposta la selezione su
        un'altra voce, e manda un evento di selezione per ognuna: fino alla
        10.13.9 on_tree_selection_changed caricava il torneo di ciascuna,
        cosi' a ogni ricostruzione dell'albero passavano in memoria tutti i
        tornei, e alla fine ne restava aperto uno che nessuno aveva scelto."""
        prima = self._albero_in_ricostruzione
        self._albero_in_ricostruzione = True
        try:
            yield
        finally:
            self._albero_in_ricostruzione = prima

    def show_current_round_report(self):
        """Visualizza l'abbinamento del turno corrente o lo stato del torneo concluso."""
        if not self.current_tournament:
            return
        report = self._resoconto_del_turno_corrente(self.current_tournament)
        self.main_text.Clear()
        self.append_log(report)

    @staticmethod
    def _resoconto_del_turno_corrente(torneo):
        """Il testo che show_current_round_report mostra nell'area centrale
        per torneo, che ha gia' players_dict. Dalla correzione della 10.19.29
        lo calcola anche _conti_dell_apertura, prima che il torneo si apra:
        fino ad allora si calcolava soltanto con l'area centrale gia'
        svuotata."""
        t_name = torneo.get("name", _("Torneo Sconosciuto"))
        curr_round = torneo.get("current_round", 1)
        tot_rounds = torneo.get("total_rounds", 5)

        if e_un_girone(torneo) and not tot_rounds:
            report = _("Torneo: {name}\n").format(name=t_name) + MainFrame._voce_dei_turni(torneo) + "\n"
        else:
            report = _("Torneo: {name}\nTurno Corrente: {curr} di {total}\n").format(
                name=t_name, curr=curr_round, total=tot_rounds
            )

        # Mostra abbinamenti se presenti
        rounds = torneo.get("rounds", [])
        active_round_data = next(
            (r for r in rounds if r.get("round") == curr_round), None
        )
        if active_round_data and e_a_squadre(torneo):
            from report_squadre import righe_degli_incontri

            if active_round_data.get("manual_pairing"):
                report += _("Abbinamenti composti a mano dall'arbitro.\n")
            report += "\n".join(righe_degli_incontri(torneo, active_round_data)) + "\n"
        elif active_round_data:
            report += _("Abbinamenti Turno {}:\n").format(curr_round)
            if active_round_data.get("manual_pairing"):
                report += _("Abbinamenti composti a mano dall'arbitro.\n")
            matches = active_round_data.get("matches", [])
            for m in matches:
                w_id = m.get("white_player_id")
                b_id = m.get("black_player_id")
                res = m.get("result")
                # Recupera nomi
                players_dict = torneo.get("players_dict", {})
                w_player = players_dict.get(w_id, {})
                b_player = players_dict.get(b_id, {}) if b_id else None

                w_name = f"{w_player.get('last_name', '')} {w_player.get('first_name', '')}".strip()
                if b_player:
                    b_name = f"{b_player.get('last_name', '')} {b_player.get('first_name', '')}".strip()
                    res_str = f" [{res}] " if res else " - "
                    report += _("  {white} vs {black}{result}\n").format(
                        white=w_name, black=b_name, result=res_str
                    )
                else:
                    # I punti con il singolare per il bye da un punto, come
                    # nella composizione manuale: fino alla 10.13.27 si leggeva
                    # BYE (1.0 punti).
                    from turno_manuale import testo_punti

                    report += _("  {name} - BYE ({punti})\n").format(
                        name=w_name, punti=testo_punti(torneo.get("bye_value", 0.5))
                    )
        else:
            report += _("Nessun abbinamento generato per questo turno.\n")
            if not rounds and e_a_squadre(torneo):
                report += _(
                    "\nIl torneo è in fase di preparazione.\n"
                    "Aggiungi le squadre con la voce aggiungi squadra, nel ramo squadre dell'albero di destra (F6), o con Ctrl+I.\n"
                    "Quando le squadre sono al completo, premi INVIO sulla voce Avvio torneo: {name}, in fondo all'albero.\n"
                ).format(name=t_name)
            elif not rounds:
                # Le voci hanno il loro nome vero, quello del menu e
                # dell'albero: fino alla 10.19.79 il testo mandava a cercare
                # Iscrizioni e Inizia torneo, che non ci sono (issue 90).
                report += _(
                    "\nIl torneo è in fase di preparazione.\n"
                    "Puoi iscrivere altri giocatori con Ctrl+I, o con Iscrizione Giocatori del menu Torneo.\n"
                    "Quando gli iscritti sono al completo, premi INVIO sulla voce Avvio torneo: {name}, in fondo all'albero di destra (F6).\n"
                ).format(name=t_name)
        if rounds and e_un_girone(torneo):
            from tabellone import righe_delle_statistiche

            report += "\n".join(righe_delle_statistiche(torneo)) + "\n"
        return report

    def _get_tree_expansion_state(self, parent_node, expanded_actions):
        if not parent_node.IsOk():
            return
        child, cookie = self.tree_ctrl.GetFirstChild(parent_node)
        while child.IsOk():
            if self.tree_ctrl.IsExpanded(child):
                data = self.tree_ctrl.GetItemData(child)
                if data and isinstance(data, dict) and "action" in data:
                    key = _chiave_del_ramo(data)
                    expanded_actions.add(key)
            self._get_tree_expansion_state(child, expanded_actions)
            child, cookie = self.tree_ctrl.GetNextChild(parent_node, cookie)

    def _restore_tree_expansion_state(self, parent_node, expanded_actions):
        if not parent_node.IsOk():
            return
        child, cookie = self.tree_ctrl.GetFirstChild(parent_node)
        while child.IsOk():
            data = self.tree_ctrl.GetItemData(child)
            if data and isinstance(data, dict) and "action" in data:
                key = _chiave_del_ramo(data)
                if key in expanded_actions:
                    self.tree_ctrl.Expand(child)
            self._restore_tree_expansion_state(child, expanded_actions)
            child, cookie = self.tree_ctrl.GetNextChild(parent_node, cookie)

    def _find_matching_item(self, parent_node, saved_data):
        if not parent_node.IsOk():
            return None

        child, cookie = self.tree_ctrl.GetFirstChild(parent_node)
        while child.IsOk():
            child_data = self.tree_ctrl.GetItemData(child)
            if (
                child_data
                and isinstance(child_data, dict)
                and isinstance(saved_data, dict)
            ):
                match = True
                for k in ["action", "field_active", "round", "board_num", "team_id", "team_match"]:
                    if saved_data.get(k) != child_data.get(k):
                        match = False
                        break
                # Il file si riconosce anche scritto con altre maiuscole: i
                # bersagli del cursore scritti con il percorso del torneo
                # aperto altrimenti non si trovavano, e l'albero restava
                # senza voce scelta.
                if match and _chiave_del_percorso(
                    saved_data.get("filepath")
                ) != _chiave_del_percorso(child_data.get("filepath")):
                    match = False
                if match:
                    if "player" in saved_data and "player" in child_data:
                        if saved_data["player"].get("id") != child_data["player"].get(
                            "id"
                        ):
                            match = False
                    elif "match" in saved_data and "match" in child_data:
                        if saved_data["match"].get("id") != child_data["match"].get(
                            "id"
                        ):
                            match = False

                if match:
                    return child

            res = self._find_matching_item(child, saved_data)
            if res:
                return res

            child, cookie = self.tree_ctrl.GetNextChild(parent_node, cookie)
        return None

    def populate_tree(self, prendi_il_fuoco=True):
        """Costruisce e popola l'albero TreeCtrl destro con la struttura unificata di tutti i tornei.
        Rimessa la voce di prima, l'albero prende il fuoco: dopo un'azione
        fatta dall'albero il cursore resta li'. Con prendi_il_fuoco falso
        l'albero non tocca il fuoco: serve dopo una finestra che si puo'
        aprire anche dalla barra di stato o dall'area centrale, come le copie
        di sicurezza, perche' il fuoco torni dove GBwx lo rimette quando la
        finestra se ne va davvero, cioe' dopo, fra gli eventi successivi.
        Dalla 10.19.49 (decisione di Gabriele dell'8 novembre 2026), con un
        dialogo modale aperto sopra la finestra principale l'albero non tocca
        il fuoco, come con prendi_il_fuoco falso: succede durante il
        ripristino dalla finestra Copie di sicurezza, che ricarica il torneo
        ripristinato, chiude la procedura guidata o rilegge l'albero mentre la
        finestra delle copie e' ancora aperta. La finestra principale e'
        spenta, Windows rifiuta il fuoco a un suo controllo, e wx stampava
        una riga 'SetFocus' failed with error 0x00000057
        per ogni richiesta: per il SetFocus di _ripristina_la_selezione e per
        ogni voce che DeleteAllItems toglieva sotto il cursore, 23 righe con
        la procedura guidata e 11 fuori, misurate sul desktop nascosto. Il
        fuoco, quando il dialogo se ne va, lo rimette GBwx sul controllo che
        lo aveva alla sua apertura, come prima: le richieste non riuscivano
        comunque."""
        if self.creation_mode:
            return
        prendi_il_fuoco = prendi_il_fuoco and self._finestra_libera()

        expanded_actions = set()
        saved_data = None

        # Gestione override target per il focus
        if hasattr(self, "_tree_restore_target") and self._tree_restore_target:
            saved_data = self._tree_restore_target
            self._tree_restore_target = None
        else:
            try:
                selected_item = self.tree_ctrl.GetSelection()
                if selected_item.IsOk():
                    saved_data = self.tree_ctrl.GetItemData(selected_item)
            except Exception:
                pass

        try:
            if self.tree_root and self.tree_root.IsOk():
                self._get_tree_expansion_state(self.tree_root, expanded_actions)
        except Exception:
            pass

        with self._albero_senza_caricamenti():
            if not prendi_il_fuoco:
                # DeleteAllItems portava il fuoco sull'albero anche senza il
                # SetFocus di _ripristina_la_selezione: cancellata la voce
                # col cursore, il controllo di Windows sposta il cursore
                # sulla voce dopo, e wxMSW, a ogni cambio di selezione che
                # non viene dalle sue funzioni come SelectItem o Unselect,
                # da' il fuoco all'albero (wxTreeCtrl::MSWOnNotify,
                # TVN_SELCHANGING, in src/msw/treectrl.cpp). Misurato sul
                # desktop nascosto con wxPython 4.3.1. Unselect toglie il
                # cursore senza quel SetFocus, e con l'albero senza voce
                # scelta la cancellazione non sposta niente. La voce da
                # rimettere e' gia' in saved_data.
                self.tree_ctrl.Unselect()
            file_illeggibili = self._ricostruisci_albero(expanded_actions)

        if saved_data:
            target_item = self._find_matching_item(self.tree_root, saved_data)
            if target_item and target_item.IsOk():
                self._ripristina_la_selezione(target_item, prendi_il_fuoco)
        if not self.tree_ctrl.GetSelection().IsOk():
            self._cursore_senza_caricare()

        self.update_menu_states()
        self.update_status_display()
        self._segnala_i_file_non_leggibili(file_illeggibili)

    def _cursore_senza_caricare(self):
        """Mette il cursore sulla voce del torneo aperto o, senza torneo
        aperto, sulla voce Nuovo torneo, senza caricare niente. Un albero
        senza voce scelta, per esempio all'avvio o quando la voce di prima
        non c'e' piu', la sceglie da se' quando riceve il fuoco, con F6, TAB
        o un clic: il controllo di Windows prende la prima voce e manda
        l'evento di selezione, e fino alla 10.13.9 si apriva il primo torneo
        dell'elenco, anche al posto di quello aperto. Nuovo torneo non apre
        niente, e un torneo si apre spostandosi con le frecce sulla sua
        voce, come sempre: il cursore fermo sulla voce di un torneo chiuso
        lo farebbe credere aperto."""
        voce = self._voce_del_torneo_aperto()
        if voce is None:
            voce = self._find_matching_item(
                self.tree_root, {"action": "start_new_tournament"}
            )
        if voce and voce.IsOk():
            with self._albero_senza_caricamenti():
                self.tree_ctrl.SelectItem(voce)

    def _ripristina_la_selezione(self, voce, prendi_il_fuoco=True):
        """Rimette il cursore sulla voce che aveva prima della ricostruzione.
        Una voce di un altro torneo non si sceglie come farebbero le frecce,
        perche' caricherebbe quel torneo al posto di quello aperto: fino alla
        10.13.9 Apri Torneo, con il cursore su un altro torneo, lasciava
        aperto quello, mentre la barra diceva caricato il torneo scelto. Con
        un torneo aperto il cursore va sulla sua voce; senza, per esempio
        dopo l'eliminazione del torneo aperto, resta dov'era, senza caricare
        niente. Poi l'albero prende il fuoco, se prendi_il_fuoco e' vero:
        vedi populate_tree."""
        dati = self.tree_ctrl.GetItemData(voce)
        percorso = dati.get("filepath") if isinstance(dati, dict) else None
        if percorso and not self._e_il_torneo_aperto(percorso):
            voce = self._voce_del_torneo_aperto() or voce
            with self._albero_senza_caricamenti():
                self.tree_ctrl.SelectItem(voce)
        else:
            self.tree_ctrl.SelectItem(voce)
        self.tree_ctrl.EnsureVisible(voce)
        if prendi_il_fuoco:
            self.tree_ctrl.SetFocus()

    def _voce_del_torneo_aperto(self):
        """La voce del torneo aperto nell'albero, None se non c'e' un torneo
        aperto. Le voci dei tornei stanno al primo livello e nelle due
        categorie In Preparazione e Tornei Conclusi."""
        if not self.current_tournament:
            return None
        da_guardare = [self.tree_root]
        while da_guardare:
            genitore = da_guardare.pop(0)
            voce, cookie = self.tree_ctrl.GetFirstChild(genitore)
            while voce.IsOk():
                dati = self.tree_ctrl.GetItemData(voce)
                azione = dati.get("action") if isinstance(dati, dict) else None
                if azione == "select_tournament" and self._e_il_torneo_aperto(
                    dati.get("filepath")
                ):
                    return voce
                if azione in ("category_prep", "category_closed"):
                    da_guardare.append(voce)
                voce, cookie = self.tree_ctrl.GetNextChild(genitore, cookie)
        return None

    def _segnala_i_file_non_leggibili(self, file_illeggibili):
        """Dice nella barra di stato, e con una riga per file nell'area
        centrale, i file di torneo che non si leggono, quando si scoprono.
        Fino alla 10.13.10 lo ripeteva a ogni ricostruzione dell'albero: la
        riga si accodava di nuovo all'area centrale, e l'avviso prendeva il
        posto dell'esito dell'azione appena fatta. Un file rimesso a posto
        esce dall'elenco, e se si rovina di nuovo si segnala di nuovo.
        La segnalazione arriva ad azione finita, con wx.CallAfter: molte azioni,
        dopo aver ridisegnato l'albero, riscrivono l'area centrale e la barra
        di stato, e l'avrebbero cancellata prima che qualcuno la leggesse."""
        chiavi = {_chiave_del_percorso(f): (f, e) for f, e in file_illeggibili}
        nuovi = [
            valore
            for chiave, valore in chiavi.items()
            if chiave not in self._illeggibili_segnalati
        ]
        self._illeggibili_segnalati = set(chiavi)
        if nuovi:
            wx.CallAfter(self._mostra_i_file_non_leggibili, nuovi)

    def _mostra_i_file_non_leggibili(self, nuovi):
        """L'avviso in coda all'esito dell'azione nella barra di stato, e una
        riga per file in fondo all'area centrale."""
        if not self:
            return
        # Con un file solo la frase va al singolare: fino alla 10.13.5
        # diceva 1 file di torneo non leggibili.
        avviso = (
            _("Attenzione: un file di torneo non leggibile, dettagli sotto.")
            if len(nuovi) == 1
            else _(
                "Attenzione: {n} file di torneo non leggibili, dettagli sotto."
            ).format(n=len(nuovi))
        )
        # Il messaggio di riposo non e' un esito da conservare: dalla 10.19.32
        # nemmeno quello che nomina il torneo aperto, che show_intro_message
        # ricorda in _frase_di_riposo.
        esito = getattr(self, "last_status_msg", "")
        riposo = (_("Pronto."), _("Pronto. Nessun torneo caricato."), getattr(self, "_frase_di_riposo", None))
        if esito and esito not in riposo:
            avviso = f"{esito} {avviso}"
        self.set_status(avviso)
        for percorso, errore in nuovi:
            self.append_log(
                _("Torneo non leggibile: {nome}. Motivo: {motivo}").format(
                    nome=os.path.basename(percorso), motivo=errore
                )
            )

    def _ricostruisci_albero(self, expanded_actions):
        """Svuota l'albero e lo riempie con i tornei in corso, in preparazione
        e conclusi. Il torneo aperto ha sempre la sua voce, anche se il suo
        file sta fuori dalla cartella del programma e dall'archivio.
        Restituisce i file di torneo che non si leggono, come coppie di
        percorso ed errore. populate_tree la chiama dentro
        _albero_senza_caricamenti."""
        self.tree_ctrl.DeleteAllItems()
        self.tree_root = self.tree_ctrl.AddRoot("Root")

        # Scansiona file
        active_files, closed_files = self._file_dei_tornei()

        in_prep_files = []
        started_files = []
        # Un file di torneo che non si apre, perche' un altro programma lo
        # tiene bloccato o perche' un salvataggio e' finito male, sparirebbe
        # dall'albero senza una parola: chi lo cerca penserebbe di averlo
        # perso, mentre sul disco c'e' ancora. I file si raccolgono qui, e
        # _segnala_i_file_non_leggibili li dice una volta sola.
        file_illeggibili = []

        # Il torneo aperto si prende sempre dalla memoria, anche quando il
        # suo file c'e', e il file non si legge: dopo una modifica che non si
        # e' salvata, per esempio con il file bloccato, l'albero mostra
        # quello che c'e' in memoria, cioe' quello su cui si lavora. Fino
        # alla proposta 1 del nono giro, e gia' nella 10.0.0, le voci del
        # torneo aperto venivano dal file: dopo CANC su un iscritto con il
        # file bloccato l'iscritto tolto restava nell'albero, e un secondo
        # CANC sulla sua voce, con Si', non faceva niente, in silenzio. Gli
        # altri tornei si leggono dai loro file, come sempre.
        chiave_dell_aperto = (
            _chiave_del_percorso(self.active_filename)
            if self.current_tournament and self.active_filename
            else None
        )

        from tournament import allinea_i_turni_del_girone

        def leggi(f):
            if chiave_dell_aperto and _chiave_del_percorso(f) == chiave_dell_aperto:
                return self.current_tournament
            # Un JSON che non e' un torneo non ha una voce: scelta, non si
            # aprirebbe, perche' load_tournament lo rifiuta.
            return allinea_i_turni_del_girone(_dati_del_file_di_un_torneo(f))

        for f in active_files:
            try:
                data = leggi(f)
                if data.get("concluded"):
                    continue
                if len(data.get("rounds", [])) == 0:
                    in_prep_files.append((f, data))
                else:
                    started_files.append((f, data))
            except Exception as errore:
                file_illeggibili.append((f, errore))

        concluded_files = []
        for f in closed_files:
            try:
                concluded_files.append((f, leggi(f)))
            except Exception as errore:
                file_illeggibili.append((f, errore))

        # Il torneo aperto ha sempre la sua voce, con i suoi rami, anche
        # quando Apri Torneo lo ha preso da una cartella che l'albero non
        # legge: fino alla 10.13.11 non compariva, e le sue partite non si
        # potevano aprire. I dati sono quelli in memoria, e il ramo e' quello
        # del suo stato. La sua voce dice fra parentesi la cartella da cui
        # e' stato aperto: un torneo con lo stesso nome, come la copia su una
        # chiavetta o l'edizione archiviata, altrimenti avrebbe nell'albero
        # una voce identica, e con NVDA non si distinguerebbero.
        dalla_memoria = None
        if self.current_tournament and self.active_filename:
            elencati = {
                _chiave_del_percorso(f)
                for f, _data in started_files + in_prep_files + concluded_files
            }
            if _chiave_del_percorso(self.active_filename) not in elencati:
                # Un torneo nuovo che non si e' ancora salvato ha il suo file
                # nella cartella del programma, dove l'albero lo trovera'
                # dopo il primo salvataggio riuscito: la cartella fra
                # parentesi non serve, e la sua voce e' fin da subito quella
                # che avra' sul disco. Fino alla proposta 2 del nono giro
                # diceva per esempio Nuovo Sociale (dalla cartella Tornello),
                # e dopo il primo salvataggio la parentesi restava finche'
                # l'albero non si ricostruiva. Un torneo aperto da un'altra
                # cartella la dice sempre, sul disco o no.
                if os.path.exists(self.active_filename) or not _nella_cartella_del_programma(self.active_filename):
                    dalla_memoria = _chiave_del_percorso(self.active_filename)
                aperto = (self.active_filename, self.current_tournament)
                if self.current_tournament.get("concluded"):
                    concluded_files.append(aperto)
                elif self.current_tournament.get("rounds"):
                    started_files.append(aperto)
                else:
                    in_prep_files.append(aperto)

        def tra_parentesi(f, *parti):
            """Il seguito dell'etichetta di un torneo: le parti fra parentesi,
            con la cartella in coda per la voce aggiunta dalla memoria."""
            parti = [p for p in parti if p]
            if dalla_memoria and _chiave_del_percorso(f) == dalla_memoria:
                parti.append(
                    _("dalla cartella {cartella}").format(
                        cartella=_nome_della_cartella(f)
                    )
                )
            return f" ({', '.join(parti)})" if parti else ""

        # 1. TORNEI IN CORSO (Attivi)
        for f, data in started_files:
            t_node = self.add_tournament_node(
                self.tree_root, f, data, label_suffix=tra_parentesi(f)
            )
            if not expanded_actions:
                if self._e_il_torneo_aperto(f):
                    # Si apre il torneo, cosi' i suoi rami si vedono, ma i rami
                    # partono chiusi: e' l'utente a decidere cosa espandere, e
                    # per il resto della sessione l'albero ricorda come li ha
                    # lasciati. Fino alla 10.0.0 si aprivano iscritti e turni
                    # (issue 46).
                    self.tree_ctrl.Expand(t_node)

        # 2. TORNEI IN PREPARAZIONE
        if in_prep_files:
            prep_parent = self.tree_ctrl.AppendItem(
                self.tree_root, f"{_('In Preparazione')} ({len(in_prep_files)})"
            )
            self.tree_ctrl.SetItemData(prep_parent, {"action": "category_prep"})
            for f, data in in_prep_files:
                t_node = self.add_tournament_node(
                    prep_parent, f, data, label_suffix=tra_parentesi(f)
                )
                if not expanded_actions:
                    if self._e_il_torneo_aperto(f):
                        self.tree_ctrl.Expand(t_node)
                        self.tree_ctrl.Expand(prep_parent)

        # 3. TORNEI CONCLUSI
        if concluded_files:
            closed_parent = self.tree_ctrl.AppendItem(
                self.tree_root, f"{_('Tornei Conclusi')} ({len(concluded_files)})"
            )
            self.tree_ctrl.SetItemData(closed_parent, {"action": "category_closed"})
            for f, data in concluded_files:
                end_date_str = data.get("end_date")
                month_year = None
                if end_date_str:
                    try:
                        from datetime import datetime

                        dt = datetime.strptime(end_date_str, "%Y-%m-%d")
                        mesi = [
                            _("gennaio"),
                            _("febbraio"),
                            _("marzo"),
                            _("aprile"),
                            _("maggio"),
                            _("giugno"),
                            _("luglio"),
                            _("agosto"),
                            _("settembre"),
                            _("ottobre"),
                            _("novembre"),
                            _("dicembre"),
                        ]
                        month_name = mesi[dt.month - 1].capitalize()
                        month_year = f"{month_name} {dt.year}"
                    except Exception:
                        pass
                label_suffix = tra_parentesi(f, month_year)
                t_node = self.add_tournament_node(
                    closed_parent, f, data, label_suffix=label_suffix
                )
                if not expanded_actions:
                    if self._e_il_torneo_aperto(f):
                        self.tree_ctrl.Expand(t_node)
                        self.tree_ctrl.Expand(closed_parent)

        # 4. NUOVO TORNEO
        new_item = self.tree_ctrl.AppendItem(self.tree_root, _("Nuovo torneo"))
        self.tree_ctrl.SetItemData(new_item, {"action": "start_new_tournament"})

        # 5. AVVIO DEL TORNEO APERTO, se non e' ancora iniziato. E' la voce che
        #    ha preso il posto della domanda che compariva a fine creazione.
        if (
            self.current_tournament
            and self.active_filename
            and not self.current_tournament.get("rounds")
            and not self.current_tournament.get("concluded")
        ):
            avvio_item = self.tree_ctrl.AppendItem(
                self.tree_root,
                _("Avvio torneo: {name}").format(
                    name=self.current_tournament.get("name", "")
                ),
            )
            self.tree_ctrl.SetItemData(
                avvio_item,
                {
                    "action": "start_tournament_matchmaking_action",
                    "filepath": self.active_filename,
                },
            )

        if expanded_actions:
            self._restore_tree_expansion_state(self.tree_root, expanded_actions)
        return file_illeggibili

    def add_round_subnodes(
        self, parent_node, r, data, filepath, players_dict, is_concluded
    ):
        r_num = r.get("round")
        tot_rounds = data.get("total_rounds", 5)

        # In un girone i turni ci sono tutti da subito: il corrente e' il
        # primo con partite da fare.
        is_current = r_num == data.get("current_round", 1) and (
            e_un_girone(data) or len(data.get("rounds", [])) == r_num
        )
        r_label = _("Turno {}").format(r_num)
        if is_current and not is_concluded:
            all_done = True
            for m in r.get("matches", []):
                if m.get("result") is None and m.get("black_player_id") is not None:
                    all_done = False
                    break
            if not all_done:
                r_label = _("Turno corrente ({}/{})").format(r_num, tot_rounds)
        # Nell'andata e ritorno il nome dice di quale girone e' il turno.
        parte = andata_o_ritorno(data, r_num)
        if parte:
            r_label = f"{r_label}, {parte}"
        # Dalla 10.12.0 un turno composto a mano dall'arbitro si riconosce
        # dal nome (issue 38).
        if r.get("manual_pairing"):
            r_label = _("{turno}, abbinamenti manuali").format(turno=r_label)

        r_node = self.tree_ctrl.AppendItem(parent_node, r_label)
        self.tree_ctrl.SetItemData(
            r_node,
            {"action": "show_round_report", "filepath": filepath, "round": r_num},
        )
        if e_a_squadre(data):
            self._ramo_del_turno_a_squadre(r_node, r, data, filepath, players_dict)
            return

        giocate_parent = self.tree_ctrl.AppendItem(r_node, _("giocate"))
        self.tree_ctrl.SetItemData(
            giocate_parent,
            {"action": "category_giocate", "filepath": filepath, "round": r_num},
        )

        matches_played = []
        matches_to_play = []
        for m in r.get("matches", []):
            if m.get("result") is not None or m.get("black_player_id") is None:
                matches_played.append(m)
            else:
                matches_to_play.append(m)

        # Calcola numero e percentuale per le giocate. In un girone il riposo
        # c'e' in tutti i turni, anche in quelli da giocare, e non si conta.
        riposi = sum(m.get("black_player_id") is None for m in r.get("matches", [])) if e_un_girone(data) else 0
        played_count = len(matches_played) - riposi
        total_count = len(r.get("matches", [])) - riposi
        pct = (played_count / total_count * 100.0) if total_count > 0 else 0.0
        giocate_label = f"{_('giocate')} ({played_count}/{total_count}, {pct:.1f}%)"
        self.tree_ctrl.SetItemText(giocate_parent, giocate_label)

        # Il numero della scacchiera lo da' numeri_delle_scacchiere di
        # reports, che dalla 10.19.54 numera allo stesso modo il file dei
        # dettagli del turno.
        from reports import numeri_delle_scacchiere

        match_id_to_board = numeri_delle_scacchiere(r)

        matches_played.sort(key=lambda x: match_id_to_board.get(x.get("id"), 0))

        from datetime import datetime

        from config import DATE_FORMAT_ISO

        def get_match_sort_key(m_item):
            board_num = match_id_to_board.get(m_item.get("id"), 0)
            if m_item.get("is_scheduled") and m_item.get("schedule_info"):
                sched = m_item["schedule_info"]
                try:
                    dt = datetime.strptime(
                        f"{sched.get('date')} {sched.get('time')}",
                        f"{DATE_FORMAT_ISO} %H:%M",
                    )
                    return (0, dt, board_num)
                except Exception:
                    pass
            return (1, datetime.max, board_num)

        matches_to_play.sort(key=get_match_sort_key)

        for m in matches_played:
            w_id = m.get("white_player_id")
            b_id = m.get("black_player_id")
            res = m.get("result")
            w_p = players_dict.get(w_id, {})
            b_p = players_dict.get(b_id, {}) if b_id else None
            w_name = f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
            board_num = match_id_to_board.get(m.get("id"), 1)
            if b_p:
                b_name = (
                    f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
                )
                match_label = _("Scacchiera {}: {} vs {}").format(
                    board_num, w_name, b_name
                )
            else:
                match_label = _("Scacchiera {}: {} - BYE").format(board_num, w_name)
            if res is not None:
                match_label += f" [{res}]"
            m_node = self.tree_ctrl.AppendItem(giocate_parent, match_label)
            self.tree_ctrl.SetItemData(
                m_node,
                {
                    "action": "activate_match",
                    "filepath": filepath,
                    "match": m,
                    "round": r_num,
                    "board_num": board_num,
                },
            )

        if matches_to_play:
            da_giocare_parent = self.tree_ctrl.AppendItem(
                r_node, f"{_('da giocare')} ({len(matches_to_play)})"
            )
            self.tree_ctrl.SetItemData(
                da_giocare_parent,
                {"action": "category_da_giocare", "filepath": filepath, "round": r_num},
            )
            # Dalla 10.16.0 le partite da giocare stanno in due rami, che ci
            # sono sempre, anche vuoti, con il conteggio fra parentesi: le
            # programmate, per giorno e ora, e quelle da programmare, per
            # scacchiera, nell'ordine che matches_to_play ha gia'. Fino alla
            # 10.15.0 stavano tutte nel ramo da giocare, prima le programmate.
            # La voce di una partita resta la stessa, e il ripristino del
            # cursore la ritrova in qualunque ramo stia.
            programmate = [
                m for m in matches_to_play if m.get("is_scheduled") and m.get("schedule_info")
            ]
            programmate_parent = self.tree_ctrl.AppendItem(
                da_giocare_parent, f"{_('programmate')} ({len(programmate)})"
            )
            self.tree_ctrl.SetItemData(
                programmate_parent,
                {"action": "category_programmate", "filepath": filepath, "round": r_num},
            )
            da_programmare_parent = self.tree_ctrl.AppendItem(
                da_giocare_parent,
                f"{_('da programmare')} ({len(matches_to_play) - len(programmate)})",
            )
            self.tree_ctrl.SetItemData(
                da_programmare_parent,
                {"action": "category_da_programmare", "filepath": filepath, "round": r_num},
            )
            for m in matches_to_play:
                w_id = m.get("white_player_id")
                b_id = m.get("black_player_id")
                w_p = players_dict.get(w_id, {})
                b_p = players_dict.get(b_id, {})
                w_name = (
                    f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
                )
                b_name = (
                    f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
                )
                board_num = match_id_to_board.get(m.get("id"), 1)

                programmata = bool(m.get("is_scheduled") and m.get("schedule_info"))
                if programmata:
                    sched = m["schedule_info"]
                    from stats import sala_e_arbitro_brevi
                    from utils import format_date_locale

                    # Dalla 10.4.0 anche sala e arbitro, accorciati perche'
                    # l'etichetta resti leggibile: i valori interi li mostra
                    # il dettaglio della partita nell'area centrale, appena
                    # la voce prende il fuoco (issue 52).
                    sala, arbitro = sala_e_arbitro_brevi(sched)
                    # Le parole Pianificata e Non pianificata non ci sono piu'
                    # dalla 10.21.0: lo dice gia' il ramo (issue 74).
                    match_label = _(
                        "Scacchiera {board}: {white} vs {black} ({date} {time}, sala {room}, arbitro {arbiter})"
                    ).format(
                        board=board_num,
                        white=w_name,
                        black=b_name,
                        date=format_date_locale(sched.get("date")),
                        time=sched.get("time"),
                        room=sala,
                        arbiter=arbitro,
                    )
                else:
                    match_label = _("Scacchiera {}: {} vs {}").format(board_num, w_name, b_name)
                match_label = col_segno_di_orologic(match_label, filepath, m)
                m_node = self.tree_ctrl.AppendItem(
                    programmate_parent if programmata else da_programmare_parent,
                    match_label,
                )
                self.tree_ctrl.SetItemData(
                    m_node,
                    {
                        "action": "activate_match",
                        "filepath": filepath,
                        "match": m,
                        "round": r_num,
                        "board_num": board_num,
                    },
                )

    def _ramo_degli_iscritti(self, t_node, players, filepath):
        """Il ramo iscritti di un torneo individuale, con la voce che ne
        aggiunge."""
        iscritti_node = self.tree_ctrl.AppendItem(
            t_node, f"{_('iscritti')} ({len(players)})"
        )
        self.tree_ctrl.SetItemData(
            iscritti_node, {"action": "show_players", "filepath": filepath}
        )

        for p in players:
            # Dalla correzione della issue 78 l'Elo lo scrive
            # elo_intero_da_scrivere, intero come prima, anche con i decimali,
            # e un Elo null, che un file del torneo scritto a mano puo' avere,
            # e' ?, come nei file dei dettagli dalla 10.19.65. Fino alla
            # 10.19.73, e gia' nella 10.0.0, int() si fermava con un
            # TypeError: il torneo non si apriva, e l'albero restava a meta' a
            # ogni ridisegno, finche' il file era nella cartella.
            p_label = _("{last} {first} (Elo: {elo}, Naz: {fed})").format(
                last=p.get("last_name", ""),
                first=p.get("first_name", ""),
                elo=elo_intero_da_scrivere(p.get("initial_elo")),
                fed=p.get("federation", "ITA"),
            )
            if p.get("withdrawn"):
                # Parola intera e non la sigla: allo screen reader "RIT" non
                # dice nulla, ed e' l'unico modo per sapere dall'albero che il
                # giocatore ha lasciato il torneo.
                p_label += _(", ritirato")
            p_node = self.tree_ctrl.AppendItem(iscritti_node, p_label)
            self.tree_ctrl.SetItemData(
                p_node,
                {"action": "show_player_detail", "filepath": filepath, "player": p},
            )

        add_p_node = self.tree_ctrl.AppendItem(iscritti_node, _("aggiungi giocatore"))
        self.tree_ctrl.SetItemData(
            add_p_node, {"action": "add_player_action", "filepath": filepath}
        )

    def add_tournament_node(self, parent, filepath, data, label_suffix="", dopo=None):
        """La voce del torneo, con i suoi rami, in fondo a parent; con dopo,
        subito dopo quella voce, come per il torneo lasciato che si rifa' dal
        suo file (vedi _rifai_le_voci_del_torneo_lasciato)."""
        t_name = data.get("name", os.path.basename(filepath))
        etichetta = f"{t_name}{label_suffix}"
        t_node = (
            self.tree_ctrl.AppendItem(parent, etichetta)
            if dopo is None
            else self.tree_ctrl.InsertItem(parent, dopo, etichetta)
        )
        self.tree_ctrl.SetItemData(
            t_node, {"action": "select_tournament", "filepath": filepath}
        )

        dati_node = self.tree_ctrl.AppendItem(t_node, _("Dati"))
        self.tree_ctrl.SetItemData(
            dati_node, {"action": "show_data", "filepath": filepath}
        )

        from utils import format_date_locale

        name_item = self.tree_ctrl.AppendItem(
            dati_node, _("Nome torneo: {}").format(data.get("name"))
        )
        self.tree_ctrl.SetItemData(
            name_item,
            {"action": "show_data", "filepath": filepath, "field_active": "name"},
        )

        # La tipologia, dalla 10.24.0 (issue 92): INVIO passa alla seguente,
        # finche' il torneo e' in preparazione.
        tipo_item = self.tree_ctrl.AppendItem(
            dati_node, _("Tipologia: {}").format(nome_della_tipologia(tipologia(data)))
        )
        self.tree_ctrl.SetItemData(
            tipo_item,
            {"action": "show_data", "filepath": filepath, "field_active": "tournament_type"},
        )
        self._voci_delle_squadre_nei_dati(dati_node, data, filepath)

        site_item = self.tree_ctrl.AppendItem(
            dati_node, _("Luogo (Site): {}").format(o_nd(data.get("site")))
        )
        self.tree_ctrl.SetItemData(
            site_item,
            {"action": "show_data", "filepath": filepath, "field_active": "site"},
        )

        start_item = self.tree_ctrl.AppendItem(
            dati_node,
            _("Data inizio: {}").format(format_date_locale(data.get("start_date"))),
        )
        self.tree_ctrl.SetItemData(
            start_item,
            {"action": "show_data", "filepath": filepath, "field_active": "start_date"},
        )

        end_item = self.tree_ctrl.AppendItem(
            dati_node,
            _("Data fine: {}").format(format_date_locale(data.get("end_date"))),
        )
        self.tree_ctrl.SetItemData(
            end_item,
            {"action": "show_data", "filepath": filepath, "field_active": "end_date"},
        )

        # Dalla correzione della issue 96 anche il numero dei turni, che si
        # cambia finche' il torneo e' in preparazione: il messaggio Torneo non
        # avviabile consiglia di ridurre i turni, e fino alla 10.19.79 nella
        # finestra non c'era il modo di farlo.
        rounds_item = self.tree_ctrl.AppendItem(
            dati_node, self._voce_dei_turni(data)
        )
        self.tree_ctrl.SetItemData(
            rounds_item,
            {"action": "show_data", "filepath": filepath, "field_active": "total_rounds"},
        )

        tc_item = self.tree_ctrl.AppendItem(
            dati_node, _("Tempo riflessione: {}").format(tempo_da_mostrare(data))
        )
        self.tree_ctrl.SetItemData(
            tc_item,
            {
                "action": "show_data",
                "filepath": filepath,
                "field_active": "time_control",
            },
        )

        arb_item = self.tree_ctrl.AppendItem(
            dati_node, _("Arbitro Capo: {}").format(o_nd(data.get("chief_arbiter")))
        )
        self.tree_ctrl.SetItemData(
            arb_item,
            {
                "action": "show_data",
                "filepath": filepath,
                "field_active": "chief_arbiter",
            },
        )

        dep_item = self.tree_ctrl.AppendItem(
            dati_node,
            _("Collaboratori: {}").format(
                data.get("deputy_chief_arbiters", "") or _("Nessuno")
            ),
        )
        self.tree_ctrl.SetItemData(
            dep_item,
            {
                "action": "show_data",
                "filepath": filepath,
                "field_active": "deputy_chief_arbiters",
            },
        )

        fed_item = self.tree_ctrl.AppendItem(
            dati_node,
            _("Codice Federazione: {}").format(data.get("federation_code", "ITA")),
        )
        self.tree_ctrl.SetItemData(
            fed_item,
            {
                "action": "show_data",
                "filepath": filepath,
                "field_active": "federation_code",
            },
        )

        # In un girone i colori li da' il sorteggio, e la voce non c'e'.
        if not e_un_girone(data):
            col_val = self._nome_del_colore(data.get("initial_board1_color_setting"), data.get("initial_board1_color_drawn"))
            col_item = self.tree_ctrl.AppendItem(
                dati_node, self._voce_del_colore(data, col_val)
            )
            self.tree_ctrl.SetItemData(
                col_item,
                {
                    "action": "show_data",
                    "filepath": filepath,
                    "field_active": "color_board1",
                },
            )

        bye_item = self.tree_ctrl.AppendItem(
            dati_node, self._voce_del_bye(data)
        )
        self.tree_ctrl.SetItemData(
            bye_item,
            {"action": "show_data", "filepath": filepath, "field_active": "bye_value"},
        )
        players = data.get("players", [])
        if e_a_squadre(data):
            self._ramo_delle_squadre(t_node, data, filepath)
        else:
            self._ramo_degli_iscritti(t_node, players, filepath)

        rounds = data.get("rounds", [])
        turni_node = self.tree_ctrl.AppendItem(t_node, f"{_('turni')} ({len(rounds)})")
        self.tree_ctrl.SetItemData(
            turni_node, {"action": "show_rounds", "filepath": filepath}
        )

        players_dict = {p["id"]: p for p in players}
        is_concluded = data.get("concluded", False)

        if len(rounds) > 0:
            completed_rounds = []
            pending_rounds = []
            for r in rounds:
                all_done = True
                for m in r.get("matches", []):
                    if m.get("result") is None and m.get("black_player_id") is not None:
                        all_done = False
                        break
                if all_done:
                    completed_rounds.append(r)
                else:
                    pending_rounds.append(r)
            # In uno svizzero in sospeso ce n'e' uno solo, l'ultimo; in un
            # girone tutti quelli con partite da fare.
            if not e_un_girone(data):
                pending_rounds = pending_rounds[-1:]

            if completed_rounds:
                completati_parent = self.tree_ctrl.AppendItem(
                    turni_node, f"{_('Completati')} ({len(completed_rounds)})"
                )
                self.tree_ctrl.SetItemData(
                    completati_parent, {"action": "show_rounds", "filepath": filepath}
                )
                for r in completed_rounds:
                    self.add_round_subnodes(
                        completati_parent, r, data, filepath, players_dict, is_concluded
                    )

            for r in pending_rounds:
                self.add_round_subnodes(
                    turni_node,
                    r,
                    data,
                    filepath,
                    players_dict,
                    is_concluded,
                )
            if not pending_rounds and not is_concluded:
                tot_rounds = data.get("total_rounds", 5)
                last_r_num = len(rounds)
                if last_r_num < tot_rounds:
                    action_node = self.tree_ctrl.AppendItem(
                        turni_node, _("calcola il turno successivo")
                    )
                    self.tree_ctrl.SetItemData(
                        action_node,
                        {"action": "generate_next_round_action", "filepath": filepath},
                    )
                elif last_r_num == tot_rounds:
                    action_node = self.tree_ctrl.AppendItem(
                        turni_node, _("Finalizza il torneo")
                    )
                    self.tree_ctrl.SetItemData(
                        action_node,
                        {"action": "finalize_tournament_action", "filepath": filepath},
                    )
        else:
            if not is_concluded:
                node_act = self.tree_ctrl.AppendItem(
                    turni_node,
                    _("sorteggia i numeri e crea il calendario") if e_un_girone(data) else _("calcola il turno 1"),
                )
                self.tree_ctrl.SetItemData(
                    node_act,
                    {
                        "action": "start_tournament_matchmaking_action",
                        "filepath": filepath,
                    },
                )

        # Sotto-nodo: Classifica
        classifica_node = self.tree_ctrl.AppendItem(t_node, _("Classifica"))
        self.tree_ctrl.SetItemData(
            classifica_node, {"action": "show_standings", "filepath": filepath}
        )
        if rounds and e_a_squadre(data):
            per_scacchiera_node = self.tree_ctrl.AppendItem(t_node, _("Classifica per scacchiera"))
            self.tree_ctrl.SetItemData(per_scacchiera_node, {"action": "show_board_standings", "filepath": filepath})
        # Il tabellone di un girone nasce col calendario (issue 92).
        if rounds and e_un_girone(data):
            tabellone_node = self.tree_ctrl.AppendItem(t_node, _("Tabellone"))
            self.tree_ctrl.SetItemData(tabellone_node, {"action": "show_crosstable", "filepath": filepath})

        # Sotto-nodo: regole di spareggio
        tiebreaks_node = self.tree_ctrl.AppendItem(t_node, _("regole di spareggio"))
        self.tree_ctrl.SetItemData(
            tiebreaks_node, {"action": "show_tiebreaks", "filepath": filepath}
        )

        # Sotto-nodo: partite
        total_pgn_matches = sum(
            1 for r in rounds for m in r.get("matches", []) if m.get("pgn")
        )
        partite_pgn_node = self.tree_ctrl.AppendItem(
            t_node, _("Partite PGN") + f" ({total_pgn_matches})"
        )
        self.tree_ctrl.SetItemData(
            partite_pgn_node, {"action": "show_pgn_matches_list", "filepath": filepath}
        )
        from reports import numeri_delle_scacchiere

        for r in rounds:
            r_num = r.get("round")
            round_matches_sorted = sorted(
                r.get("matches", []), key=lambda x: x.get("id", 0)
            )

            # Check if there is any match in this round with PGN
            has_pgn_in_round = any(m.get("pgn") for m in round_matches_sorted)
            if not has_pgn_in_round:
                continue

            pgn_count_in_round = sum(1 for m in round_matches_sorted if m.get("pgn"))
            r_pgn_node = self.tree_ctrl.AppendItem(
                partite_pgn_node, _("T{turno} ({partite})").format(turno=r_num, partite=pgn_count_in_round)
            )
            self.tree_ctrl.SetItemData(
                r_pgn_node,
                {
                    "action": "show_pgn_matches_list",
                    "filepath": filepath,
                    "round": r_num,
                },
            )

            # Il numero della scacchiera, come nei rami del turno, lo da'
            # numeri_delle_scacchiere di reports.
            match_id_to_board = numeri_delle_scacchiere(r)
            for m in round_matches_sorted:
                if m.get("pgn"):
                    w_id = m.get("white_player_id")
                    b_id = m.get("black_player_id")
                    # Dalla 10.14.0 una partita riportata fra quelle da
                    # giocare tiene il suo PGN (issue 71): senza risultato
                    # la voce lo dice, invece di None.
                    res = m.get("result") or _("da giocare")
                    w_p = players_dict.get(w_id, {})
                    b_p = players_dict.get(b_id, {}) if b_id else None
                    w_name = f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
                    board_num = match_id_to_board.get(m.get("id"), 1)
                    if b_p:
                        b_name = f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
                        label = _("Scacchiera {}: {} vs {} [{}]").format(
                            board_num, w_name, b_name, res
                        )
                    else:
                        label = _("Scacchiera {}: {} - BYE [{}]").format(
                            board_num, w_name, res
                        )
                    m_node = self.tree_ctrl.AppendItem(r_pgn_node, label)
                    self.tree_ctrl.SetItemData(
                        m_node,
                        {
                            "action": "show_single_pgn",
                            "filepath": filepath,
                            "match": m,
                            "round": r_num,
                            "board_num": board_num,
                        },
                    )

        return t_node

    def on_tree_selection_changing(self, event):
        """Prima che il cursore passi sulla voce di un altro torneo, con le
        frecce, con un clic o con SelectItem, il torneo aperto che ha le
        ultime modifiche soltanto in memoria si riprova a salvare, e se non si
        salva viene la domanda di _si_puo_lasciare_il_torneo. Con No la
        selezione non cambia, perche' l'evento si ferma con Veto, e il cursore
        resta sulla voce da cui partiva; con Si', o dopo un salvataggio
        riuscito, la selezione cambia, e on_tree_selection_changed apre
        l'altro torneo senza chiedere di nuovo. wxMSW manda questo evento
        prima di ogni cambio di selezione, anche per SelectItem chiamato dal
        codice. Correzione della revisione della 10.19.21: fino ad allora la
        domanda arrivava in on_tree_selection_changed, a selezione gia'
        cambiata, e con No il cursore tornava indietro con wx.CallAfter;
        misurato sul desktop nascosto con SetWinEventHook, chiusa la domanda
        il controllo di Windows mandava a NVDA il fuoco e la selezione sulla
        voce dell'altro torneo, poi sulla voce di partenza, che riceveva il
        fuoco due volte. Con il veto arrivano gli stessi eventi di un
        messaggio qualunque: un fuoco solo, sulla voce di partenza."""
        if (
            not self
            or not getattr(self, "tree_ctrl", None)
            or getattr(self, "_albero_in_ricostruzione", False)
            or self.creation_mode
        ):
            event.Skip()
            return
        voce = event.GetItem()
        dati = self.tree_ctrl.GetItemData(voce) if voce and voce.IsOk() else None
        filepath = dati.get("filepath") if isinstance(dati, dict) else None
        if filepath and not self._e_il_torneo_aperto(filepath) and not self._si_puo_lasciare_il_torneo():
            # Senza Skip: per SelectItem wxMSW guarda il veto soltanto se
            # l'evento e' stato gestito.
            event.Veto()
            return
        event.Skip()

    def on_tree_selection_changed(self, event):
        if not self or not getattr(self, "tree_ctrl", None) or not self.tree_ctrl:
            return
        # Le selezioni che il controllo fa da se' mentre l'albero si svuota
        # non sono scelte di chi usa il programma.
        if getattr(self, "_albero_in_ricostruzione", False):
            return
        try:
            item = event.GetItem()
            if not item or not item.IsOk():
                return
        except Exception:
            return

        try:
            data = self.tree_ctrl.GetItemData(item)
        except Exception:
            return

        if not data or not isinstance(data, dict):
            return

        if self.creation_mode:
            field = data.get("field")
            action = data.get("action")
            self.main_text.Clear()
            delle_squadre = SquadreFrame._spiegazione_del_campo(field or action, self.creation_data)
            if delle_squadre:
                self.append_log(delle_squadre)
            elif field == "name":
                self.append_log(
                    _(
                        "Nome Torneo\n\nSeleziona questa voce (premi Invio o doppio clic) per impostare il nome del torneo. Questo campo è obbligatorio."
                    )
                )
            elif field == "tournament_type":
                self.append_log(
                    _(
                        "Tipologia\n\nPremi Invio su questa voce per passare alla tipologia seguente: svizzero, italiana di andata, italiana di andata e ritorno. Nelle due italiane ognuno incontra tutti gli altri, una volta o due: il calendario nasce tutto insieme dopo il sorteggio, e i turni li danno gli iscritti."
                    )
                )
            elif field == "site":
                self.append_log(
                    _(
                        "Luogo (Site)\n\nSeleziona questa voce per impostare il luogo del torneo (es. città o 'Online')."
                    )
                )
            elif field == "start_date":
                self.append_log(
                    _(
                        "Data inizio\n\nSeleziona questa voce per impostare la data di inizio del torneo."
                    )
                )
            elif field == "end_date":
                self.append_log(
                    _(
                        "Data fine\n\nSeleziona questa voce per impostare la data di conclusione del torneo."
                    )
                )
            elif field == "rounds" and self.creation_data.get("tournament_type") in GIRONI:
                self.append_log(self._spiega_i_turni_del_girone())
            elif field == "rounds":
                self.append_log(
                    _(
                        "Numero turni\n\nSeleziona questa voce per definire il numero totale di turni previsti."
                    )
                )
            elif field == "time_control":
                self.append_log(
                    _(
                        "Tempo riflessione\n\nSeleziona questa voce per impostare la cadenza di gioco (es. '60+0' o '15+10'). Questo campo è obbligatorio."
                    )
                )
            elif field == "save_path":
                self.append_log(
                    _(
                        "Cartella di salvataggio\n\nSeleziona questa voce per modificare la directory in cui verrà salvato il file del torneo."
                    )
                )
            elif field == "chief_arbiter":
                self.append_log(
                    _(
                        "Arbitro Capo\n\nSeleziona questa voce per indicare il nome dell'Arbitro Capo."
                    )
                )
            elif field == "deputy_chief_arbiters":
                self.append_log(
                    _(
                        "Collaboratori / Vice Arbitri\n\nSeleziona questa voce per elencare eventuali collaboratori o vice arbitri."
                    )
                )
            elif field == "federation_code":
                self.append_log(
                    _(
                        "Codice Federazione\n\nSeleziona questa voce per impostare il codice federazione (es. ITA)."
                    )
                )
            elif field == "color_board1":
                self.append_log(
                    _(
                        "Colore al giocatore più forte\n\nSeleziona questa voce per definire se il primo giocatore in tabellone avrà il Bianco, il Nero, o se verrà scelto a caso al turno 1."
                    )
                )
            elif field == "bye_value" and self.creation_data.get("tournament_type") in GIRONI:
                self.append_log(
                    _(
                        "Valore del BYE\n\nCon un numero dispari di giocatori a ogni turno uno riposa. Seleziona questa voce per definire quanti punti vale il riposo: nei gironi il valore di partenza è zero."
                    )
                )
            elif field == "bye_value":
                self.append_log(
                    _(
                        "Valore del BYE\n\nSeleziona questa voce per definire il punteggio del BYE per i giocatori senza avversario (default 0.5)."
                    )
                )
            elif action == "wizard_next":
                self.append_log(
                    _(
                        "Procedi\n\nSeleziona questa voce per concludere la configurazione dei parametri e passare all'iscrizione dei giocatori."
                    )
                )
            elif action == "wizard_back":
                self.append_log(
                    _(
                        "Indietro\n\nSeleziona questa voce per annullare la creazione del torneo e tornare al torneo aperto, o, senza un torneo aperto, alla schermata iniziale."
                    )
                )
            return

        filepath = data.get("filepath")
        chiave = _chiave_del_percorso(filepath) if filepath else None
        if chiave is not None and chiave == self._file_non_aperto and not self.current_tournament:
            # Dalla 10.20.3 (issue 74) un file che non si e' aperto lo dice il
            # messaggio una volta, sulla prima voce del suo ramo: sulle altre
            # resta la barra di stato. INVIO riprova, e cosi' le frecce quando
            # tornano da un altro torneo. Fino alla 10.20.2 ogni freccia
            # dentro il ramo riapriva lo stesso messaggio.
            self.set_status(_("Il torneo non si è aperto: nessun torneo aperto."))
            return
        self._file_non_aperto = None
        if filepath and not self._e_il_torneo_aperto(filepath):
            # Dalla 10.19.21 il torneo aperto con le ultime modifiche
            # soltanto in memoria si lascia dopo un salvataggio riuscito, o
            # con Si' alla domanda. Dalla correzione della revisione della
            # 10.19.21 la domanda arriva prima che la selezione cambi, in
            # on_tree_selection_changing, che con No la ferma: qui si arriva
            # soltanto quando il torneo si puo' lasciare.
            lasciato = self._file_del_torneo_senza_file()
            da_rifare = self._voci_da_rifare_dal_file(lasciato)
            self.load_tournament(filepath, rebuild_tree=False)
            # Dalla correzione della revisione della 10.19.20 la voce di un
            # torneo lasciato senza il suo file sul disco esce dall'albero, a
            # gestore della selezione finito: dentro, il controllo di Windows
            # usa ancora la voce di partenza, che puo' essere proprio quella
            # da togliere. Allo stesso modo, dalla correzione della proposta 1
            # del nono giro, si rifa' dal suo file la voce del torneo lasciato
            # che aveva modifiche soltanto in memoria.
            if lasciato:
                wx.CallAfter(self._togli_le_voci_del_torneo_lasciato, lasciato)
            if da_rifare:
                wx.CallAfter(self._rifai_le_voci_del_torneo_lasciato, *da_rifare)
            # Un file che non si e' aperto l'ha gia' detto il messaggio, e
            # quello che segue non vale per un altro torneo.
            if not self._e_il_torneo_aperto(filepath):
                self._file_non_aperto = chiave
                return

        action = data.get("action")
        if e_a_squadre(self.current_tournament) and self._mostra_la_voce_delle_squadre(data):
            return
        if action == "select_tournament":
            self.show_tournament_data_verbose()
        elif action == "show_data":
            self.show_tournament_data_verbose(data.get("field_active"))
        elif action == "show_players":
            self.show_players_list_verbose()
        elif action == "show_player_detail":
            self.show_player_detail_verbose(data.get("player"))
        elif action == "show_rounds":
            self.show_rounds_report_verbose()
        elif action == "show_round_report":
            self.show_single_round_report_verbose(data.get("round"))
        elif action == "activate_match":
            self.show_match_detail_verbose(
                data.get("match"), data.get("round"), data.get("board_num")
            )
        elif action == "show_pgn_matches_list":
            self.show_pgn_matches_list_verbose(data.get("round"))
        elif action == "show_single_pgn":
            self.show_single_pgn_text(data.get("match"))
        elif action == "show_standings":
            self.show_standings_verbose()
        elif action == "show_crosstable":
            self.show_crosstable_verbose()
        elif action == "show_tiebreaks":
            self.show_tiebreaks_verbose()
        elif action == "category_prep":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Tornei In Preparazione\n\nIn questa sezione trovi i tornei creati ma non ancora avviati (ossia per cui non sono ancora stati generati gli abbinamenti del primo turno)."
                )
            )
        elif action == "category_closed":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Tornei Conclusi\n\nIn questa sezione sono archiviati i tornei per cui è stata completata l'elaborazione dei turni e che sono stati finalizzati."
                )
            )
        elif action == "category_giocate":
            self.main_text.Clear()
            round_num = data.get("round")
            self.append_log(
                _(
                    "Partite Giocate - Turno {num}\n\nQuesta sezione elenca le partite del turno {num} che sono già state disputate o che hanno un risultato registrato."
                ).format(num=round_num)
                + (
                    _("\n\nCon Canc su una partita la si riporta fra quelle da giocare, in qualunque turno.")
                    if e_un_girone(self.current_tournament)
                    else _("\n\nNel turno corrente, con Canc su una partita la si riporta fra quelle da giocare.")
                )
            )
        elif action == "category_da_giocare":
            self.main_text.Clear()
            round_num = data.get("round")
            self.append_log(
                _(
                    "Partite Da Giocare - Turno {num}\n\nQuesta sezione elenca le partite ancora da disputare nel turno {num}.\n\nSelezionando una partita e premendo Invio (o facendo doppio clic) potrai registrarne il risultato o pianificarne data e ora."
                ).format(num=round_num)
            )
        # Dalla 10.16.0 i due rami dentro da giocare.
        elif action == "category_programmate":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Partite Programmate - Turno {num}\n\nQuesta sezione elenca le partite da giocare del turno {num} che hanno giorno e ora, in ordine di giorno e ora.\n\nCon Invio su una partita si apre la sua finestra del risultato; con Canc se ne toglie la programmazione."
                ).format(num=data.get("round"))
            )
        elif action == "category_da_programmare":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Partite Da Programmare - Turno {num}\n\nQuesta sezione elenca le partite da giocare del turno {num} che non hanno ancora giorno e ora, in ordine di scacchiera.\n\nCon Invio su una partita si apre la sua finestra del risultato, da cui si registra il risultato o si programma la partita."
                ).format(num=data.get("round"))
            )
        elif action == "add_player_action":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Aggiungi Giocatore\n\nFai doppio clic o premi Invio su questa voce per aprire la finestra di iscrizione e inserimento di nuovi giocatori al torneo."
                )
            )
        elif action == "start_tournament_matchmaking_action":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Sorteggio e Calendario\n\nFai doppio clic o premi Invio su questa voce per sorteggiare i numeri delle squadre, o scrivere quelli di un sorteggio fatto in sala, e creare il calendario di tutto il girone. Da allora non si iscrivono altre squadre, e a una squadra si aggiungono giocatori solo in fondo alla lista."
                )
                if e_a_squadre(self.current_tournament) and e_un_girone(self.current_tournament)
                else _(
                    "Sorteggio e Calendario\n\nFai doppio clic o premi Invio su questa voce per sorteggiare i numeri dei giocatori, o scrivere quelli di un sorteggio fatto in sala, e creare il calendario di tutto il girone. Da allora non si iscrive più nessuno."
                )
                if e_un_girone(self.current_tournament)
                else _(
                    "Numeri e Turno 1\n\nFai doppio clic o premi Invio su questa voce per controllare i numeri delle squadre, che vengono dalla media Elo, e avviare il torneo con gli incontri del Turno 1. Da allora non si iscrivono altre squadre, e a una squadra si aggiungono giocatori solo in fondo alla lista."
                )
                if e_a_squadre(self.current_tournament)
                else _(
                    "Genera Turno\n\nFai doppio clic o premi Invio su questa voce per avviare il torneo generando gli abbinamenti del Turno 1."
                )
            )
        elif action == "generate_next_round_action":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Genera Turno\n\nFai doppio clic o premi Invio su questa voce per generare gli abbinamenti del turno successivo."
                )
            )
        elif action == "finalize_tournament_action":
            self.main_text.Clear()
            self.append_log(
                _(
                    "Finalizza Torneo\n\nFai doppio clic o premi Invio su questa voce per concludere il torneo e salvarlo tra i tornei conclusi."
                )
            )

    def show_tournament_data_verbose(self, highlight_field=None):
        if not self.current_tournament:
            return
        t = self.current_tournament
        self.main_text.Clear()

        info = []
        info.append(_("INFORMAZIONI DETTAGLIATE DEL TORNEO"))
        info.append(_("Nome Torneo: {name}").format(name=o_nd(t.get("name"))))
        info.append(_("Tipologia: {}").format(nome_della_tipologia(tipologia(t))))
        if e_a_squadre(t):
            info += self._righe_delle_squadre_nei_dati(t)
        info.append(_("Luogo: {site}").format(site=o_nd(t.get("site"))))
        info.append(
            _("Data Inizio: {start_date}").format(start_date=o_nd(t.get("start_date")))
        )
        info.append(
            _("Data Fine: {end_date}").format(end_date=o_nd(t.get("end_date")))
        )
        info.append(_("Tempo di Riflessione: {tc}").format(tc=tempo_da_mostrare(t)))
        info.append(
            _("Arbitro Capo: {arbiter}").format(arbiter=o_nd(t.get("chief_arbiter")))
        )
        info.append(
            _("Collaboratori / Vice Arbitri: {arbiters}").format(
                arbiters=t.get("deputy_chief_arbiters") or _("Nessuno")
            )
        )
        info.append(
            _("Codice Federazione: {fed}").format(fed=t.get("federation_code", "ITA"))
        )

        colore = self._nome_del_colore(t.get("initial_board1_color_setting"), t.get("initial_board1_color_drawn"))
        if e_a_squadre(t) and not e_un_girone(t):
            info.append(self._voce_del_colore(t, colore))
        elif not e_un_girone(t):
            info.append(
                _(
                    "Colore assegnato al giocatore più forte in scacchiera 1: {color}"
                ).format(color=colore)
            )
        info.append(self._voce_del_bye(t) if e_a_squadre(t) else _("Valore del BYE: {val}").format(val=t.get("bye_value", 0.5)))
        info.append(
            _("Categoria Elo Torneo: {cat}").format(
                cat=t.get("tournament_category", "Standard")
            )
        )
        if e_un_girone(t) and not t.get("total_rounds"):
            info.append(self._voce_dei_turni(t))
        else:
            info.append(
                _("Numero totale di turni: {rounds}").format(
                    rounds=t.get("total_rounds", 5)
                )
            )
        info.append(
            _("Turno corrente: {round}").format(round=t.get("current_round", 1))
        )
        info.append(
            _("Giocatori iscritti: {count}").format(count=len(t.get("players", [])))
        )
        self.append_log("\n".join(info))

    def show_tiebreaks_verbose(self):
        if not self.current_tournament:
            return
        self.main_text.Clear()

        from reports import criteri_di_spareggio

        get_criterion_display_name = self._nome_di_un_criterio()
        tiebreak_entries = criteri_di_spareggio(self.current_tournament)

        lines = []
        lines.append(_("REGOLE DI SPAREGGIO CONFIGURATE"))
        lines.append(_("Ordine di priorità dei criteri di spareggio attivi:\n"))

        for idx, entry in enumerate(tiebreak_entries, 1):
            if isinstance(entry, dict):
                nome = get_criterion_display_name(
                    entry.get("key", ""), entry.get("modifiers")
                )
            else:
                # Retrocompatibilità vecchio formato stringa
                criteri_nomi = {
                    "points": _("Punti Totali"),
                    "withdrawn": _("Ritirato"),
                    "buchholz_cut1": _("Buchholz Cut-1"),
                    "buchholz": _("Buchholz Totale"),
                    "aro": _("ARO (Average Rating of Opponents)"),
                    "initial_elo": _("Elo Iniziale (Seed)"),
                    "sonneborn_berger": _("Sonneborn-Berger"),
                    "direct_encounter": _("Scontro Diretto"),
                    "played_rounds_rep": _("Turni Giocati (REP)"),
                    "number_of_wins": _("Maggior Numero di Vittorie"),
                    "number_of_blacks": _("Incontri col Nero"),
                    "cumulative": _("Punteggio Progressivo"),
                }
                nome = criteri_nomi.get(entry, entry)
            lines.append(f"  {idx}. {nome}")

        if not (e_a_squadre(self.current_tournament) and self.current_tournament.get("concluded")):
            lines.append(
                _(
                    "Fai doppio clic o premi Invio su questa voce per modificare le regole di spareggio."
                )
            )

        self.append_log("\n".join(lines))
        self.main_text.SetInsertionPoint(0)
        self.main_text.ShowPosition(0)

    def _nome_di_un_criterio(self):
        """La funzione che da' il nome di un criterio di spareggio, dal
        catalogo dei tornei individuali o da quello delle squadre."""
        import criteri_a_squadre
        import tiebreak_criteria

        return (criteri_a_squadre if e_a_squadre(self.current_tournament) else tiebreak_criteria).get_criterion_display_name

    def on_configure_tiebreaks(self):
        from gui.dialogs import TiebreakConfigDialog
        from utils import play_sound

        torneo = self.current_tournament
        if e_a_squadre(torneo) and torneo.get("concluded"):
            # La classifica pubblicata resta quella coi criteri di allora.
            self._valore_rifiutato(_("Il torneo {name} è concluso, e i suoi criteri di spareggio non si cambiano più.").format(name=torneo.get("name", "")))
            return
        play_sound("apertura", self.current_tournament)
        dlg = TiebreakConfigDialog(self, self.current_tournament)
        if dlg.ShowModal() == wx.ID_OK:
            self._save_state()
            self.show_tiebreaks_verbose()
        dlg.Destroy()

    def show_players_list_verbose(self):
        if not self.current_tournament:
            return
        if e_a_squadre(self.current_tournament):
            self.show_teams_verbose()
            return
        t = self.current_tournament
        self.main_text.Clear()

        info = []
        info.append(
            _("GIOCATORI ISCRITTI ({count})").format(count=len(t.get("players", [])))
        )

        for idx, p in enumerate(t.get("players", [])):
            withdrawn_str = f" [{_('RITIRATO')}]" if p.get("withdrawn") else ""
            info.append(
                _("{num}. {last} {first} (Elo: {elo}, Naz: {fed}){withdrawn}").format(
                    num=idx + 1,
                    last=p.get("last_name", ""),
                    first=p.get("first_name", ""),
                    # Elo null ?, dalla correzione della issue 78, come
                    # nell'albero.
                    elo=elo_intero_da_scrivere(p.get("initial_elo")),
                    fed=p.get("federation", "ITA"),
                    withdrawn=withdrawn_str,
                )
            )

        self.append_log("\n".join(info))

    def show_player_detail_verbose(self, p):
        if not p or not self.current_tournament:
            return
        self.main_text.Clear()

        info = []
        info.append(_("SCHEDA DETTAGLIATA GIOCATORE"))
        info.append(_("Cognome: {last_name}").format(last_name=p.get("last_name", "")))
        info.append(_("Nome: {first_name}").format(first_name=p.get("first_name", "")))
        # Elo null ?, dalla correzione della issue 78, come nell'albero.
        info.append(
            _("Elo Iniziale: {elo}").format(elo=elo_intero_da_scrivere(p.get("initial_elo")))
        )
        info.append(_("ID Interno: {id}").format(id=p.get("id", "")))
        info.append(
            _("Fide ID: {fide}").format(fide=p.get("fide_id_num_str") or _("N/D"))
        )
        info.append(_("Sesso: {gender}").format(gender=p.get("gender", "M")))
        info.append(_("Federazione: {fed}").format(fed=p.get("federation", "ITA")))
        info.append(
            # Il giocatore del torneo ha birth_date: fino alla 10.20.0 si leggeva
            # birth_year, che non ha, e la scheda diceva sempre N/D.
            _("Anno di nascita: {year}").format(year=str(p.get("birth_date") or p.get("birth_year") or _("N/D"))[:4])
        )
        info.append(
            _("Titolo FIDE: {title}").format(title=p.get("fide_title") or _("Nessuno"))
        )
        if e_a_squadre(self.current_tournament):
            info += self._righe_della_squadra_del_giocatore(p)
        info.append(_("Punti correnti: {pts}").format(pts=p.get("points", 0.0)))

        if p.get("id") in fuori_classifica(self.current_tournament):
            status_str = _("Ritirato dal torneo e fuori classifica, con meno della metà delle partite giocate")
        else:
            status_str = _("Ritirato dal torneo") if p.get("withdrawn") else _("Attivo nel torneo")
        if not e_a_squadre(self.current_tournament):
            info.append(_("Stato: {status}").format(status=status_str))

        history = p.get("results_history", [])
        if history:
            info.append("\n" + _("Storico Turni e Risultati:"))
            for h in history:
                r_num = h.get("round")
                opp_id = h.get("opponent_id")
                res = h.get("result")
                color = h.get("color", "")

                color_str = (
                    _("Bianco")
                    if color == "white"
                    else _("Nero")
                    if color == "black"
                    else ""
                )

                opp_name = _("posto vuoto") if e_a_squadre(self.current_tournament) else "BYE"
                if opp_id:
                    players_dict = self.current_tournament.get("players_dict", {})
                    opp_p = players_dict.get(opp_id)
                    if opp_p:
                        opp_name = f"{opp_p.get('last_name')} {opp_p.get('first_name')}"

                res_str = f"[{res}]" if res is not None else _("Non disputata")
                info.append(
                    _(
                        "  Turno {}: Colore: {color} vs {opponent} -> Risultato: {result}"
                    ).format(r_num, color=color_str, opponent=opp_name, result=res_str)
                )

        self.append_log("\n".join(info))

    def show_rounds_report_verbose(self):
        if not self.current_tournament:
            return
        t = self.current_tournament
        self.main_text.Clear()

        info = []
        info.append(_("REPORT TURNI DEL TORNEO"))

        rounds = t.get("rounds", [])
        if not rounds:
            info.append(_("Nessun turno disputato o generato."))
        elif e_a_squadre(t):
            info += self._righe_dei_turni_a_squadre(t)
        else:
            for r in rounds:
                r_num = r.get("round")
                matches = r.get("matches", [])
                if e_un_girone(t):
                    # Senza il riposo, che non e' una partita.
                    matches = [m for m in matches if m.get("black_player_id") is not None]
                concluded = sum(1 for m in matches if m.get("result") is not None)
                info.append(
                    _("Turno {num}: {m_count} partite ({c_count} concluse)").format(
                        num=numero_del_turno(t, r_num), m_count=len(matches), c_count=concluded
                    )
                )

        self.append_log("\n".join(info))

    def show_single_round_report_verbose(self, round_num):
        if not self.current_tournament:
            return
        from reports import get_current_round_report_text

        self.main_text.Clear()
        text = get_current_round_report_text(self.current_tournament, round_num)
        self.append_log(text)

    def show_single_pgn_text(self, match):
        if not self.current_tournament or not match:
            return
        self.main_text.Clear()
        pgn_text = match.get("pgn", "")
        if pgn_text:
            self.append_log(pgn_text)
        else:
            self.append_log(_("Nessun PGN disponibile per questa partita."))

    def show_pgn_matches_list_verbose(self, round_num=None):
        if not self.current_tournament:
            return
        from reports import numeri_delle_scacchiere

        self.main_text.Clear()
        info = []
        if round_num is not None:
            info.append(_("RACCOLTA PARTITE PGN - TURNO {num}").format(num=round_num))
        else:
            info.append(_("RACCOLTA PARTITE PGN"))

        has_pgn = False
        for r in self.current_tournament.get("rounds", []):
            r_num = r.get("round")
            if round_num is not None and r_num != round_num:
                continue
            # Il numero della scacchiera, come nell'albero, lo da'
            # numeri_delle_scacchiere di reports.
            match_id_to_board = numeri_delle_scacchiere(r)

            for m in r.get("matches", []):
                if m.get("pgn"):
                    has_pgn = True
                    w_id = m.get("white_player_id")
                    b_id = m.get("black_player_id")
                    # Come nell'albero: senza risultato, da giocare.
                    res = m.get("result") or _("da giocare")
                    players_dict = self.current_tournament.get("players_dict", {})
                    w_p = players_dict.get(w_id, {})
                    b_p = players_dict.get(b_id, {}) if b_id else None
                    w_name = f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
                    board_num = match_id_to_board.get(m.get("id"), 1)
                    if b_p:
                        b_name = f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
                        info.append(
                            _("  Turno {} Scacchiera {}: {} vs {} [{}]").format(
                                r_num, board_num, w_name, b_name, res
                            )
                        )
                    else:
                        info.append(
                            _("  Turno {} Scacchiera {}: {} - BYE [{}]").format(
                                r_num, board_num, w_name, res
                            )
                        )

        if not has_pgn:
            if round_num is not None:
                info.append(
                    _("Nessuna partita ha ancora un PGN inserito in questo turno.")
                )
            else:
                info.append(_("Nessuna partita ha ancora un PGN inserito."))

        self.append_log("\n".join(info))

    def get_board_num(self, match, round_num):
        """Il numero della scacchiera di match nel turno round_num del torneo
        aperto, 1 se il turno o la partita non ci sono. Serve alla finestra
        del risultato, al dettaglio della partita e alle domande di CANC e di
        Togli programmazione. Il numero lo da' numeri_delle_scacchiere di
        reports, come all'albero e al file dei dettagli, per una decisione
        di Gabriele dell'8 novembre 2026, presa dopo la 10.19.54: prima lo
        calcolava da se', con la stessa regola, e con due partite con lo
        stesso identificativo dava il numero della prima, l'albero quello
        dell'ultima."""
        if not self.current_tournament or not match:
            return 1
        rounds = self.current_tournament.get("rounds", [])
        r_data = next((r for r in rounds if r.get("round") == round_num), None)
        if not r_data:
            return 1
        from reports import numeri_delle_scacchiere

        return numeri_delle_scacchiere(r_data).get(match.get("id"), 1)

    def show_match_detail_verbose(self, m, round_num, board_num=None):
        if not m or not self.current_tournament:
            return
        if board_num is None:
            board_num = self.get_board_num(m, round_num)
        self.main_text.Clear()

        info = []
        if e_a_squadre(self.current_tournament):
            info += self._righe_della_scacchiera(m, round_num)
            _programmazione_e_pgn(m, info)
            self.append_log("\n".join(info))
            return
        info.append(_("DETTAGLIO PARTITA - TURNO {num}").format(num=round_num))
        info.append(_("Scacchiera Numero: {board}").format(board=board_num))

        players_dict = self.current_tournament.get("players_dict", {})
        w_id = m.get("white_player_id")
        b_id = m.get("black_player_id")
        res = m.get("result")

        w_p = players_dict.get(w_id, {})
        w_name = f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
        # I due Elo con elo_intero_da_scrivere, ? per un Elo null, dalla
        # correzione della issue 78, come nell'albero.
        info.append(
            _("Bianco (White): {name} (Elo: {elo}, Naz: {fed})").format(
                name=w_name,
                elo=elo_intero_da_scrivere(w_p.get("initial_elo")),
                fed=w_p.get("federation", "ITA"),
            )
        )

        if b_id:
            b_p = players_dict.get(b_id, {})
            b_name = f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()
            info.append(
                _("Nero (Black): {name} (Elo: {elo}, Naz: {fed})").format(
                    name=b_name,
                    elo=elo_intero_da_scrivere(b_p.get("initial_elo")),
                    fed=b_p.get("federation", "ITA"),
                )
            )
        else:
            info.append(_("Nero: BYE"))

        res_disp = res if res else _("Non ancora disputata")
        info.append(_("Risultato Registrato: {res}").format(res=res_disp))
        _programmazione_e_pgn(m, info)
        self.append_log("\n".join(info))

    def update_menu_states(self):
        """Abilita o disabilita le voci di menù del torneo in base allo stato corrente."""
        self.item_salva.Enable(self._il_torneo_si_salva_dal_menu())
        self.item_enroll.SetItemLabel(_("&Iscrizione Squadra...\tCtrl+I") if e_a_squadre(self.current_tournament) else _("&Iscrizione Giocatori...\tCtrl+I"))
        if not self.current_tournament:
            self.item_enroll.Enable(False)
            self.item_players.Enable(False)
            self.item_round.Enable(False)
            self.item_standings.Enable(False)
            self.item_rollback.Enable(False)
            self.item_finalize.Enable(False)
            self.item_orologic.Enable(False)
            self.item_export_ics.Enable(False)
            return

        self.item_players.Enable(True)
        self.item_standings.Enable(True)

        rounds = self.current_tournament.get("rounds", [])
        is_started = len(rounds) > 0

        is_concluded = (
            self.current_tournament.get("concluded", False)
            if self.current_tournament
            else False
        )

        # Gestione abilitazione esportazione ICS
        has_scheduled = False
        for r in rounds:
            for m in r.get("matches", []):
                if m.get("is_scheduled") and m.get("schedule_info"):
                    sched = m["schedule_info"]
                    if sched.get("date") and sched.get("time"):
                        has_scheduled = True
                        break
            if has_scheduled:
                break
        self.item_export_ics.Enable(has_scheduled)

        # Iscrizione abilitata solo se non iniziato e non concluso
        self.item_enroll.Enable(not is_started and not is_concluded)

        # Turno corrente abilitato solo se iniziato
        self.item_round.Enable(is_started)

        # Arbitra con Orologic: se la partita scelta non si puo' arbitrare, lo
        # dice il comando.
        self.item_orologic.Enable(is_started and not is_concluded and ponte_orologic.STATO["orologic"] is not None)

        # Rollback abilitato solo se iniziato e non concluso
        self.item_rollback.Enable(is_started and not is_concluded)

        # Finalizzazione abilitata solo se:
        # non è concluso, siamo all'ultimo turno, e tutte le partite dell'ultimo turno hanno un risultato.
        # In un girone la voce e' accesa da subito: con delle partite da fare
        # dice quali sono, turno per turno, e non finalizza.
        can_finalize = False
        if e_un_girone(self.current_tournament):
            can_finalize = is_started and not is_concluded
        elif is_started and not is_concluded:
            curr_round = self.current_tournament.get("current_round", 1)
            tot_rounds = self.current_tournament.get("total_rounds", 5)
            if curr_round == tot_rounds:
                r_data = next((r for r in rounds if r.get("round") == curr_round), None)
                if r_data:
                    all_done = True
                    for m in r_data.get("matches", []):
                        if (
                            m.get("result") is None
                            and m.get("black_player_id") is not None
                        ):
                            all_done = False
                            break
                    if all_done:
                        can_finalize = True

        self.item_finalize.Enable(can_finalize)

    def show_standings_verbose(self):
        if not self.current_tournament:
            return
        from reports import get_standings_text

        self.main_text.Clear()

        is_concluded = (
            self.current_tournament.get("concluded", False)
            if self.current_tournament
            else False
        )

        text = get_standings_text(self.current_tournament, final=is_concluded)
        self.append_log(text)

    def show_crosstable_verbose(self):
        """Il tabellone del girone aperto, con le statistiche."""
        if not self.current_tournament:
            return
        from tabellone import testo_del_tabellone

        self.main_text.Clear()
        self.append_log(testo_del_tabellone(self.current_tournament))

    def on_tree_item_activated(self, event):
        item = event.GetItem()
        data = self.tree_ctrl.GetItemData(item)
        if not data:
            return

        field = data.get("field")
        if field:
            self.on_wizard_field_activated(item, field)
            return

        action = data.get("action")
        filepath = data.get("filepath")

        if filepath and not self._e_il_torneo_aperto(filepath):
            # Come per le frecce, dalla 10.19.21: con No alla domanda di
            # _si_puo_lasciare_il_torneo il torneo aperto resta, e l'azione
            # non parte.
            if not self._si_puo_lasciare_il_torneo():
                return
            lasciato = self._file_del_torneo_senza_file()
            da_rifare = self._voci_da_rifare_dal_file(lasciato)
            self.load_tournament(filepath, rebuild_tree=False)
            # Come per le frecce, dalla correzione della revisione della
            # 10.19.20 la voce di un torneo lasciato senza il suo file sul
            # disco esce dall'albero, e dalla correzione della proposta 1 del
            # nono giro quella del torneo lasciato con le modifiche soltanto
            # in memoria si rifa' dal suo file; qui subito, perche' la voce
            # scelta e' quella dell'altro torneo, e prima che l'azione apra
            # le sue finestre.
            if lasciato:
                self._togli_le_voci_del_torneo_lasciato(lasciato)
            if da_rifare:
                self._rifai_le_voci_del_torneo_lasciato(*da_rifare)
            # Se il torneo della voce non si e' aperto, per esempio perche'
            # il suo file non c'e' piu', l'azione non parte: fino alla
            # 10.13.9 Avvio torneo proseguiva dopo il messaggio d'errore,
            # senza un torneo da avviare. Dalla 10.19.18 lo stesso vale per
            # i campi del ramo Dati, che fino ad allora, gia' nella 10.0.0,
            # passavano prima di questo controllo: con il torneo della voce
            # che non si apriva, on_active_field_activated leggeva
            # current_tournament, che era None, e si vedeva la finestra
            # Errore Imprevisto.
            if not self._e_il_torneo_aperto(filepath):
                return

        field_active = data.get("field_active")
        if field_active:
            self.on_active_field_activated(item, field_active)
            return
        if e_a_squadre(self.current_tournament) and self._invio_sulla_voce_delle_squadre(data):
            return

        if action == "add_player_action":
            self.on_enroll_players(None)
        elif action == "start_tournament_matchmaking_action":
            self.start_tournament_matchmaking()
        elif action == "generate_next_round_action":
            self.generate_next_round()
        elif action == "finalize_tournament_action":
            self.on_finalize_tournament(None)
        elif action == "activate_match":
            self.on_activate_match(data.get("match"))
        elif action == "show_tiebreaks":
            self.on_configure_tiebreaks()
        elif action == "start_new_tournament":
            self.start_new_tournament_wizard()
        elif action == "wizard_next":
            self.on_wizard_next()
        elif action == "wizard_back":
            self.on_wizard_back()

    def _valore_rifiutato(self, motivo):
        """Il suono dell'errore e il motivo, in una finestra accessibile."""
        from utils import play_sound

        play_sound("errore")
        self._dialogo_informativo(_("Errore"), motivo)

    def _data_accettata(self, testo, campo, altra=None):
        """La data scritta nel campo start_date o end_date, nella forma
        AAAA-MM-GG, o None dopo il messaggio. altra e' l'altra data del
        torneo, e la fine non puo' venire prima dell'inizio; un'altra data che
        manca o che non si legge, in un file scritto a mano, non blocca.
        Dalla correzione della issue 77 valgono le stesse regole nella
        procedura guidata e nel ramo Dati: si accetta anche
        AAAAMMGG, e la data si scrive sempre con gli zeri. Fino alla 10.19.79
        20261231 si rifiutava, 2026-12-5 si scriveva com'era, e cosi' passava
        anche la guardia delle edizioni archiviate, che confronta le date come
        testo; la fine prima dell'inizio si accettava."""
        from config import DATE_FORMAT_ISO
        from utils import parse_flexible_date

        try:
            data = parse_flexible_date(testo)
        except ValueError:
            self._valore_rifiutato(_("Formato data non valido. Usa AAAA-MM-GG o AAAAMMGG."))
            return None
        try:
            altra = parse_flexible_date(altra or "")
        except (AttributeError, ValueError):
            altra = None
        if altra and (altra < data if campo == "start_date" else data < altra):
            self._valore_rifiutato(_("La data di fine non può essere precedente alla data di inizio."))
            return None
        return data.strftime(DATE_FORMAT_ISO)

    def _turni_accettati(self, testo):
        """Il numero dei turni scritto, da 1 a MAX_ROUNDS, o None dopo il
        messaggio. Il tetto e' della issue 75: con meno giorni che turni il
        calendario ha una voce per turno, e 10000000 turni bloccherebbero la
        creazione del torneo per oltre un minuto (vedi config.py). Dalla
        correzione della issue 96 c'e' anche il minimo: fino
        alla 10.19.79 lo 0 si accettava, e il torneo nasceva senza calendario
        e non partiva. int sta nel try, perche' isdigit accetta anche ² e i
        numeri oltre le 4300 cifre, che int rifiuta."""
        try:
            turni = int(testo)
        except ValueError:
            self._valore_rifiutato(_("Inserisci un numero intero valido."))
            return None
        if turni < 1:
            self._valore_rifiutato(_("Il valore deve essere almeno {min_val}.").format(min_val=1))
            return None
        if turni > MAX_ROUNDS:
            self._valore_rifiutato(_("Il numero dei turni non può superare {max_rounds}.").format(max_rounds=MAX_ROUNDS))
            return None
        return turni

    def _calendario_della_preparazione(self):
        """Il calendario dei turni del torneo aperto, rifatto dopo un cambio
        dei turni o delle date dal ramo Dati, se il torneo e' ancora in
        preparazione (issue 96). A torneo iniziato resta com'e', perche' le
        date dei turni giocati entrano nei report e nel PGN. In un girone
        rifa' anche i turni, che li danno gli iscritti."""
        from tournament import prepara_il_calendario

        prepara_il_calendario(self.current_tournament)

    @staticmethod
    def _voce_dei_turni(dati):
        """La voce Numero turni del ramo Dati. In un girone ancora con meno
        di tre iscritti i turni non si sanno."""
        if e_un_girone(dati) and e_a_squadre(dati) and not dati.get("total_rounds"):
            return _("Numero turni: servono almeno {minimo} squadre").format(minimo=MINIMO_ISCRITTI)
        if e_un_girone(dati) and not dati.get("total_rounds"):
            return _("Numero turni: servono almeno {minimo} iscritti").format(minimo=MINIMO_ISCRITTI)
        return _("Numero turni: {}").format(dati.get("total_rounds", 5))

    @staticmethod
    def _spiega_i_turni_del_girone():
        return _(
            "Numero turni\n\nNei gironi all'italiana i turni non si scelgono: li danno gli iscritti. Con un numero pari di giocatori sono uno di meno dei giocatori, con un numero dispari sono tanti quanti i giocatori, e nell'andata e ritorno raddoppiano."
        )

    def _tipologia_nella_procedura(self, item):
        """INVIO su Tipologia nella procedura guidata: la tipologia passa alla
        seguente, e le voci che ne dipendono, turni, Valore del BYE e colore
        al giocatore piu' forte, la seguono. Il Valore del BYE lasciato si
        ritrova tornando indietro."""
        from utils import play_sound

        dati = self.creation_data
        vecchia = dati["tournament_type"]
        nuova = dati["tournament_type"] = tipologia_seguente(vecchia)
        if (vecchia in GIRONI) != (nuova in GIRONI):
            da_parte = dati.setdefault("bye_da_parte", {})
            da_parte[vecchia in GIRONI] = dati["bye_value"]
            dati["bye_value"] = da_parte.get(nuova in GIRONI, bye_predefinito(nuova))
        play_sound("conferma")
        if e_a_squadre(dati):
            self._ammetti_il_bye(dati)
        if nuova in GIRONI:
            if self.tree_col:
                self.tree_ctrl.Delete(self.tree_col)
                self.tree_col = None
        elif not self.tree_col:
            self.tree_col = self._voce_del_colore_nella_procedura()
        self._impostazioni_nella_procedura()
        self._altre_voci_nella_procedura()
        self.tree_ctrl.SetItemText(item, _("Tipologia: {}").format(nome_della_tipologia(nuova)))

    def _voce_dei_turni_nella_procedura(self):
        if self.creation_data["tournament_type"] in GIRONI and e_a_squadre(self.creation_data):
            return _("Numero turni: li danno le squadre")
        if self.creation_data["tournament_type"] in GIRONI:
            return _("Numero turni: li danno gli iscritti")
        return _("Numero turni: {}").format(self.creation_data["rounds"])

    def _voce_del_colore_nella_procedura(self):
        """La voce Colore al giocatore piu' forte, dopo il codice della
        federazione."""
        nomi = {
            "white1": _("Bianco (scelto dall'arbitro)"),
            "black1": _("Nero (scelto dall'arbitro)"),
            "random": _("Casuale (scelto da {app})").format(app="Tornello"),
        }
        colore = nomi.get(self.creation_data["color_board1"], _("Bianco (scelto dall'arbitro)"))
        voce = self.tree_ctrl.InsertItem(self.tree_root, self.tree_fed, self._voce_del_colore(self.creation_data, colore))
        self.tree_ctrl.SetItemData(voce, {"field": "color_board1"})
        return voce

    def _tipologia_nei_dati(self):
        """INVIO su Tipologia nel ramo Dati di un torneo in preparazione: la
        tipologia passa alla seguente, il torneo si salva e l'albero si
        ridisegna, con il cursore sulla stessa voce. Dei criteri di spareggio
        scelti dall'arbitro che nella tipologia nuova non valgono dice i nomi;
        tornando alla tipologia di prima, finche' il programma resta aperto,
        si ritrovano, come i turni e il Valore del BYE."""
        from tournament import cambia_la_tipologia
        from utils import play_sound

        da_parte = self._impostazioni_da_parte.setdefault(_chiave_del_percorso(self._file_del_torneo_aperto()), {})
        usciti = cambia_la_tipologia(self.current_tournament, tipologia_seguente(tipologia(self.current_tournament)), da_parte)
        self._save_state()
        play_sound("conferma")
        self._tree_restore_target = {"action": "show_data", "filepath": self.active_filename, "field_active": "tournament_type"}
        self.populate_tree()
        self.show_tournament_data_verbose()
        if usciti:
            self._dialogo_informativo(
                _("Spareggi cambiati"),
                _("Questi criteri di spareggio non valgono nella tipologia {tipologia}, e sono usciti dall'elenco del torneo:\n{criteri}").format(
                    tipologia=nome_della_tipologia(tipologia(self.current_tournament)),
                    criteri="\n".join(map(self._nome_di_un_criterio(), usciti)),
                ),
            )

    def on_wizard_field_activated(self, item, field):
        from utils import fine_proposta, format_date_locale, play_sound

        if field == "tournament_type":
            self._tipologia_nella_procedura(item)
            return
        if self._campo_delle_squadre_nella_procedura(item, field):
            return
        play_sound("apertura")
        if field == "rounds" and self.creation_data["tournament_type"] in GIRONI:
            self._dialogo_informativo(_("Numero Turni"), self._spiegazione_del_campo(field, self.creation_data) or self._spiega_i_turni_del_girone())
            return

        if field == "name":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il nome del torneo:"),
                _("Nome Torneo"),
                self.creation_data["name"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                nuovo_nome = dlg.GetValue().strip()
                # Dalla 10.13.52 un nome il cui file coincide con un file
                # del programma o con un torneo della sua cartella non si
                # accetta (issue 66): il messaggio dice perche', e il nome
                # resta quello di prima. Uno che coincide soltanto con un
                # torneo dell'archivio si accetta dopo una domanda.
                if not nuovo_nome or self._nome_del_torneo_libero(nuovo_nome):
                    play_sound("conferma")
                    self.creation_data["name"] = nuovo_nome
                    # Il Si' alla domanda sulla nuova edizione vale soltanto
                    # per il suo nome: con un altro, anche tornando a quello
                    # di prima, si chiede da capo.
                    if self.creation_data.get(NUOVA_EDIZIONE_CONFERMATA) != nuovo_nome:
                        self.creation_data.pop(NUOVA_EDIZIONE_CONFERMATA, None)
                    self.tree_ctrl.SetItemText(
                        item,
                        _("Nome torneo *: {}").format(
                            self.creation_data["name"] or _("Non impostato")
                        ),
                    )
            dlg.Destroy()
        elif field == "site":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il luogo (Site):"),
                _("Luogo Torneo"),
                self.creation_data["site"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["site"] = dlg.GetValue().strip()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Luogo (Site): {}").format(
                        self.creation_data["site"] or _("Non impostato")
                    ),
                )
            dlg.Destroy()
        elif field == "rounds":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il numero di turni:"),
                _("Numero Turni"),
                str(self.creation_data["rounds"]),
            )
            if dlg.ShowModal() == wx.ID_OK:
                turni = self._turni_accettati(dlg.GetValue().strip())
                if turni is not None:
                    play_sound("conferma")
                    self.creation_data["rounds"] = turni
                    self.tree_ctrl.SetItemText(item, _("Numero turni: {}").format(turni))
            dlg.Destroy()
        elif field == "time_control":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il tempo di riflessione (es. 15+10 o 90+30 o 60+0):"),
                _("Tempo di riflessione"),
                self.creation_data["time_control"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["time_control"] = dlg.GetValue().strip()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Tempo riflessione: {}").format(
                        self.creation_data["time_control"] or _("Non impostato")
                    ),
                )
            dlg.Destroy()
        elif field == "save_path":
            dlg = wx.DirDialog(
                self,
                _("Seleziona la cartella di salvataggio per i report:"),
                self.creation_data["save_path"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["save_path"] = dlg.GetPath()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Cartella di salvataggio: {}").format(
                        self.creation_data["save_path"]
                    ),
                )
            dlg.Destroy()
        elif field == "start_date":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci la data di inizio (AAAA-MM-GG):"),
                _("Data Inizio"),
                self.creation_data["start_date"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                # Una fine che e' ancora quella proposta segue l'inizio nuovo;
                # una scritta a mano resta, e l'inizio non
                # puo' superarla (issue 96).
                fine = self.creation_data["end_date"]
                proposta = fine == fine_proposta(self.creation_data["start_date"])
                val = self._data_accettata(dlg.GetValue(), "start_date", None if proposta else fine)
                if val is not None:
                    play_sound("conferma")
                    self.creation_data["start_date"] = val
                    self.tree_ctrl.SetItemText(item, _("Data inizio: {}").format(format_date_locale(val)))
                    if proposta:
                        fine = self.creation_data["end_date"] = fine_proposta(val)
                        self.tree_ctrl.SetItemText(self.tree_end, _("Data fine: {}").format(format_date_locale(fine)))
            dlg.Destroy()
        elif field == "end_date":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci la data di fine (AAAA-MM-GG):"),
                _("Data Fine"),
                self.creation_data["end_date"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                val = self._data_accettata(dlg.GetValue(), "end_date", self.creation_data["start_date"])
                if val is not None:
                    play_sound("conferma")
                    self.creation_data["end_date"] = val
                    self.tree_ctrl.SetItemText(item, _("Data fine: {}").format(format_date_locale(val)))
            dlg.Destroy()
        elif field == "chief_arbiter":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il nome dell'Arbitro Capo:"),
                _("Arbitro Capo"),
                self.creation_data["chief_arbiter"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["chief_arbiter"] = dlg.GetValue().strip()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Arbitro Capo: {}").format(self._arbitro_della_procedura()),
                )
            dlg.Destroy()
        elif field == "deputy_chief_arbiters":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci i collaboratori / vice arbitri (separati da virgola):"),
                _("Collaboratori / Vice Arbitri"),
                self.creation_data["deputy_chief_arbiters"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["deputy_chief_arbiters"] = dlg.GetValue().strip()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Collaboratori / Vice Arbitri: {}").format(
                        self.creation_data["deputy_chief_arbiters"]
                        or _("Non impostate")
                    ),
                )
            dlg.Destroy()
        elif field == "federation_code":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il codice della federazione ospitante (es. ITA, FRA):"),
                _("Codice Federazione"),
                self.creation_data["federation_code"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["federation_code"] = dlg.GetValue().strip().upper()
                self.tree_ctrl.SetItemText(
                    item,
                    _("Codice Federazione: {}").format(
                        self.creation_data["federation_code"]
                    ),
                )
            dlg.Destroy()
        elif field == "color_board1":
            choices = [
                _("Bianco (scelto dall'arbitro)"),
                _("Nero (scelto dall'arbitro)"),
                _("Casuale (scelto da {app})").format(app="Tornello"),
            ]
            dlg = wx.SingleChoiceDialog(self, *self._domanda_del_colore(self.creation_data), choices)
            curr_raw = self.creation_data["color_board1"]
            curr_idx = 0
            if curr_raw == "black1":
                curr_idx = 1
            elif curr_raw == "random":
                curr_idx = 2
            dlg.SetSelection(curr_idx)
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                sel = dlg.GetSelection()
                val_raw = "white1"
                if sel == 1:
                    val_raw = "black1"
                elif sel == 2:
                    val_raw = "random"
                self.creation_data["color_board1"] = val_raw
                col_disp = choices[sel]
                self.tree_ctrl.SetItemText(
                    item, self._voce_del_colore(self.creation_data, col_disp)
                )
            dlg.Destroy()
        elif field == "bye_value":
            choices = ["0.0", "0.5", "1.0"]
            dlg = wx.SingleChoiceDialog(
                self,
                _("Seleziona il valore del BYE secondo la regola FIDE:"),
                _("Valore del BYE"),
                choices,
            )
            curr_str = str(self.creation_data["bye_value"])
            if curr_str in choices:
                dlg.SetSelection(choices.index(curr_str))
            if dlg.ShowModal() == wx.ID_OK:
                play_sound("conferma")
                self.creation_data["bye_value"] = float(dlg.GetStringSelection())
                self.tree_ctrl.SetItemText(
                    item,
                    _("Valore del BYE: {}").format(self.creation_data["bye_value"]),
                )
            dlg.Destroy()

        # Controlla se dobbiamo aggiungere il bottone "Avanti"
        if self.creation_data["name"] and self.creation_data["time_control"]:
            has_next = False
            child, cookie = self.tree_ctrl.GetFirstChild(self.tree_root)
            while child.IsOk():
                if self.tree_ctrl.GetItemData(child).get("action") == "wizard_next":
                    has_next = True
                    break
                child, cookie = self.tree_ctrl.GetNextChild(self.tree_root, cookie)

            if not has_next:
                next_item = self.tree_ctrl.AppendItem(
                    self.tree_root, self._voce_dell_iscrizione(self.creation_data)
                )
                self.tree_ctrl.SetItemData(next_item, {"action": "wizard_next"})
                if not (self.tree_ctrl.GetWindowStyleFlag() & wx.TR_HIDE_ROOT):
                    self.tree_ctrl.Expand(self.tree_root)

    def _nome_del_torneo_libero(self, nome, controllo=None, escluso=None, nome_suo=False, da_dati=False):
        """Vero se un torneo nuovo puo' chiamarsi nome. Se il suo file
        coinciderebbe con un file del programma o con un torneo della
        cartella del programma, in corso, in preparazione o concluso
        (coincidenza_del_nome), suona l'errore, lo dice in un messaggio e
        restituisce False: la procedura guidata resta dov'e' (10.13.52,
        issue 66). Se coincide soltanto con tornei dell'archivio e' una
        nuova edizione, che si accetta dopo una domanda
        (_nuova_edizione_confermata), a meno che una di loro abbia la stessa
        data di inizio del torneo nuovo: lo storico dei giocatori e
        l'archivio distinguono le edizioni dalla data di inizio, e con la
        stessa la finalizzazione le confonderebbe.
        controllo e' il dizionario con la data di inizio, start_date, e con il
        Si' alla domanda, NUOVA_EDIZIONE_CONFERMATA: creation_data nella
        procedura guidata, quello di _nome_e_inizio_accettati per i campi di
        Dati, dalla 10.19.7. escluso e' il file del torneo aperto, che non
        conta ne' fra i file della cartella del programma ne' fra le
        edizioni archiviate. nome_suo dice che il nome e' gia' quello del
        torneo aperto, e allora i file della cartella del programma non si
        guardano: il nome non cambia, e non porta via il file a nessuno.
        Dalla 10.19.13 un torneo, nella cartella del programma o
        nell'archivio, coincide anche per il nome scritto nel suo json, con
        un file di nome diverso, come un torneo rinominato dal ramo Dati: il
        messaggio dice allora il motivo vero, i report e la raccolta delle
        partite con lo stesso nome, e il file di quel torneo (issue 66).
        da_dati dice che il nome viene dai campi di Dati, dove il file del
        torneo non cambia nome: dalla 10.19.15 i messaggi non dicono come si
        chiamerebbe il file del torneo, ma il motivo vero, i report e la
        raccolta delle partite con lo stesso nome di quelli dell'altro torneo,
        e per un nome che coincide soltanto con un file del programma, o con
        il file di un torneo che si chiama in un altro modo, che il nome e'
        riservato. La procedura guidata tiene i suoi testi (issue 66,
        decisione di Gabriele del 4 novembre 2026). Dalla revisione della
        10.19.15 e' riservato anche il nome di un'edizione archiviata trovata
        soltanto per il nome del file, come Beta nel file Tornello -
        Alfa.json per il nome Alfa: fino ad allora il rifiuto della stessa
        data di inizio diceva che aveva lo stesso nome, e che i report e la
        raccolta delle partite si sarebbero chiamati come i suoi, e non era
        vero. I nomi rifiutati restano gli stessi. Dalla stessa revisione la
        seconda frase di quel rifiuto dice che con un'altra data il nome si
        usa dopo la domanda, e non spiega piu' le edizioni con lo stesso
        nome, che la finalizzazione confonderebbe: identita', cartella
        d'archivio e file sono diversi (decisione di Gabriele del 4 novembre
        2026). Con nome_suo, quando il nome e' gia' quello del torneo, come
        quando da Dati cambia soltanto la data di inizio, la domanda non
        viene, e la seconda frase dice che con un'altra data il nome resta:
        fino alla stessa revisione prometteva la domanda anche li' (decisione
        di Gabriele del 4 novembre 2026)."""
        from utils import play_sound

        if controllo is None:
            controllo = self.creation_data
        if not nome_suo and self._rifiutato_per_i_soli_simboli(nome):
            return False
        coincidenza = None if nome_suo else coincidenza_del_nome(nome, escluso, da_dati=da_dati)
        if coincidenza is None:
            # I testi del rifiuto della stessa data di inizio e della domanda
            # sulla nuova edizione li da' nuova_edizione_nell_archivio di
            # omonimi.py dalla 10.19.53.
            edizione = nuova_edizione_nell_archivio(nome, controllo.get("start_date"), escluso, da_dati=da_dati, nome_suo=nome_suo)
            if edizione is None:
                return True
            if edizione.rifiuto is None:
                return self._nuova_edizione_confermata(nome, edizione, controllo)
            play_sound("errore")
            self._dialogo_informativo(_("Nome del torneo già in uso"), edizione.rifiuto)
            return False
        # I testi sono quelli di frase_del_nome_in_uso di omonimi.py dalla
        # 10.19.48.
        play_sound("errore")
        self._dialogo_informativo(
            _("Nome del torneo già in uso"),
            frase_del_nome_in_uso(nome, coincidenza, da_dati=da_dati),
        )
        return False

    def _rifiutato_per_i_soli_simboli(self, nome):
        """Vero se il nome non ha lettere ne' cifre: suona l'errore, e un
        messaggio lo dice (10.21.0, issue 74)."""
        from utils import play_sound

        if not nome_di_soli_simboli(nome):
            return False
        play_sound("errore")
        self._dialogo_informativo(
            _("Nome del torneo non valido"),
            _("Il nome del torneo deve avere almeno una lettera o una cifra."),
        )
        return True

    def _nuova_edizione_confermata(self, nome, edizione, controllo=None):
        """La domanda per un nome il cui file coincide soltanto con tornei
        dell'archivio, con i testi di edizione, una NuovaEdizione senza
        rifiuto, come la da' nuova_edizione_nell_archivio: dice
        quali e in quale cartella, e chiede se creare una nuova edizione.
        No e' il pulsante predefinito, ed ESC vale No. Risponde vero con Si',
        e il Si' resta in creation_data per quel nome: i controlli successivi
        della stessa procedura, prima dell'iscrizione e prima di scrivere il
        file, non chiedono di nuovo, mentre un altro nome si controlla da
        capo (10.13.52, issue 66, decisione di Gabriele del 4 novembre
        2026). controllo, se c'e', prende il posto di creation_data, come per i
        campi di Dati (10.19.7).
        Dalla 10.19.13 fra le edizioni c'e' anche un torneo archiviato con un
        file di nome diverso e lo stesso nome scritto nel suo json, come
        un'edizione rinominata dal ramo Dati prima di finalizzarla: la sua
        descrizione dice anche il suo file, e la domanda dice il motivo vero,
        i report e la raccolta delle partite con lo stesso nome (issue 66).
        Con da_dati, dai campi di Dati, dove il file del torneo non cambia
        nome, dalla 10.19.15 la domanda dice sempre il motivo vero, i report e
        la raccolta delle partite con lo stesso nome, e mai come si
        chiamerebbe il file; il resto della domanda, fino alla revisione della
        10.19.15, era quello della procedura guidata (decisione di Gabriele
        del 4 novembre 2026).
        Dalla revisione della 10.19.15, sempre da Dati, un'edizione trovata
        soltanto per il nome del file, come Beta nel file Tornello - Alfa.json
        per il nome Alfa, ha un altro nome: la premessa dice che il nome e'
        riservato, perche' il file di un torneo nuovo con quel nome si
        chiamerebbe come il suo, e la nomina con il suo nome, la sua cartella
        e il suo file. Fino ad allora diceva che aveva lo stesso nome, e che
        i report e la raccolta delle partite si sarebbero chiamati come i
        suoi, e non era vero. Con edizioni dei due tipi la premessa ha una
        frase per ciascuno, e ogni edizione la sua descrizione vera; la
        domanda si fa per gli stessi nomi di prima (decisione di Gabriele del
        4 novembre 2026). Dalla stessa revisione anche il seguito, da Dati,
        ha parole sue: il torneo c'e' gia', e la domanda chiede se debba
        diventare una nuova edizione, non se crearne una, come nella
        procedura guidata, che tiene i suoi testi. Il titolo, il No
        predefinito, ESC che vale No e il ricordo del Si' restano come sono.
        Quando tutte le edizioni trovate coincidono soltanto per il nome del
        file, un torneo archiviato con quel nome non c'e': il seguito non
        parla di una nuova edizione, e chiede soltanto se dare lo stesso il
        nome al torneo. Con almeno un'edizione trovata per il nome il
        seguito resta quello della nuova edizione, perche' quel torneo c'e'
        davvero (revisione della 10.19.15, decisione di Gabriele del 4
        novembre 2026). Il Si' accetta soltanto il nome: il file e
        l'identificativo del torneo restano i suoi.
        Fino alla 10.19.52 i testi nascevano qui; dalla 10.19.53 li da'
        nuova_edizione_nell_archivio di omonimi.py, senza le parole sul
        pulsante predefinito e la riga vuota prima della domanda, che si
        aggiungono qui."""
        if controllo is None:
            controllo = self.creation_data
        if controllo.get(NUOVA_EDIZIONE_CONFERMATA) == nome:
            return True
        seguito = edizione.domanda + " " + _("Il pulsante predefinito è No.")
        if edizione.spiegazione:
            seguito = edizione.spiegazione + "\n\n" + seguito
        testo = edizione.premessa + "\n" + seguito
        dlg = AccessibleMsgDialog(
            self,
            _("Nuova edizione di un torneo concluso"),
            testo,
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        if risposta != wx.ID_YES:
            return False
        controllo[NUOVA_EDIZIONE_CONFERMATA] = nome
        return True

    def _nome_e_inizio_accettati(self, nome, inizio):
        """Vero se il torneo aperto puo' avere, dai campi di Dati, il nome
        nome e la data di inizio inizio, uno dei due appena cambiato: gli
        stessi controlli della procedura guidata, con _nome_del_torneo_libero
        (10.19.7, issue 66, decisione di Gabriele del 4 novembre 2026). Il
        file del torneo aperto non conta, ne' nella cartella del programma
        ne' nell'archivio. Un nome il cui file coincide con quello del nome
        di adesso, come lo stesso nome con la data di inizio cambiata o con
        altre maiuscole, e' gia' quello del torneo: i file della cartella del
        programma non si guardano, la domanda sulla nuova edizione non si
        fa, e resta il rifiuto della data di inizio di un'edizione archiviata
        con lo stesso nome. Fino alla 10.19.5 Dati non controllava niente:
        una nuova edizione poteva prendere la data di inizio di quella
        archiviata, e alla finalizzazione Tornello la prendeva per una
        finalizzazione ripetuta della prima, e i giocatori restavano senza
        Elo, partite e storico della seconda. Dalla 10.19.15 i messaggi sono
        quelli di Dati, che dicono il motivo vero senza parlare del nome del
        file del torneo, che da Dati non cambia (da_dati di
        _nome_del_torneo_libero, issue 66).
        Prima del nome si guarda l'identita', con _identita_libera: dalla
        revisione della 10.19.13 un torneo rinominato, che tiene il suo
        identificativo, non prende la data di inizio di un'edizione
        archiviata con lo stesso identificativo e un altro nome."""
        controllo = {"start_date": inizio}
        attuale = self.current_tournament.get("name", "")
        suo = _file_del_torneo_nuovo(nome).lower() == _file_del_torneo_nuovo(attuale).lower()
        if suo:
            controllo[NUOVA_EDIZIONE_CONFERMATA] = nome
        if not self._identita_libera(nome, inizio):
            return False
        return self._nome_del_torneo_libero(nome, controllo, escluso=self.active_filename, nome_suo=suo, da_dati=True)

    def _identita_libera(self, nome, inizio):
        """Vero se il torneo aperto, con il nome nome e la data di inizio
        inizio dai campi di Dati, non ha l'identita' di un torneo concluso
        dell'archivio: lo stesso identificativo e la stessa data di inizio,
        con cui lo storico dei giocatori riconosce un torneo. Altrimenti
        suona l'errore, un messaggio lo dice, e la risposta e' falso.
        L'identificativo non cambia quando il torneo cambia nome: la seconda
        edizione di Coppa, con l'identificativo COPPA, rinominata Beta da
        Dati, prendeva la data di inizio della prima, perche' i controlli
        guardavano soltanto il nome, e alla finalizzazione i giocatori
        risultavano gia' registrati, senza ricevere ne' l'Elo ne' le partite
        (revisione della 10.19.13, issue 66, decisione di Gabriele del 4
        novembre 2026). Non si guarda un'identita' che non cambia, ne' il
        file del torneo aperto, ne' le edizioni con lo stesso nome, per le
        quali la stessa data di inizio la rifiuta gia' _nome_del_torneo_libero,
        con il suo messaggio."""
        from db_players import identita_del_torneo
        from utils import format_date_locale, play_sound

        dopo = identita_del_torneo(dict(self.current_tournament, name=nome, start_date=inizio))
        if not inizio or dopo == identita_del_torneo(self.current_tournament):
            return True
        con_lo_stesso_nome = [p for p, _dati in edizioni_nell_archivio(nome, self.active_filename)]
        trovata = edizione_con_l_identita(dopo, escluso=self.active_filename, saltati=con_lo_stesso_nome)
        if trovata is None:
            return True
        percorso, dati = trovata
        play_sound("errore")
        self._dialogo_informativo(
            _("Data di inizio già in uso"),
            _(
                "La data di inizio {data} non si può usare per il torneo {nome}: il torneo {torneo}, concluso e archiviato nella cartella {cartella} con il file {file}, ha lo stesso identificativo, {identificativo}, e la stessa data di inizio.\n"
                "Nello storico dei giocatori un torneo si riconosce dall'identificativo e dalla data di inizio, e l'identificativo resta lo stesso quando il torneo cambia nome: con la stessa data la finalizzazione prenderebbe il torneo {nome} per quello archiviato, e i giocatori non ne riceverebbero né l'Elo né le partite. Scegli un'altra data di inizio."
            ).format(
                data=format_date_locale(inizio),
                nome=nome,
                torneo=dati["name"],
                cartella=_cartella_nell_archivio(percorso),
                file=os.path.basename(percorso),
                identificativo=dopo[0],
            ),
        )
        return False

    def _nome_da_dati_accettato(self, nome):
        """Vero se il torneo aperto puo' prendere da Dati il nome nome: i
        controlli di _nome_e_inizio_accettati e la raccolta delle partite di
        un altro torneo, al posto di quella che il torneo scrivera' con il
        nome nuovo, messa in salvo (10.19.7, issue 66). Il file del torneo
        non cambia nome: i report e la raccolta delle partite prendono il
        nome nuovo, e quelli con il nome di prima restano dove sono.
        Dalla 10.19.17 un nome vuoto, anche fatto di soli spazi, che la
        finestra del campo ripulisce, non si accetta: si sente l'errore, e un
        messaggio dice che il nome resta quello di prima (decisione di
        Gabriele del 5 novembre 2026). Fino alla 10.19.16, e gia' nella
        10.0.0, si accettava, e da quel momento save_tournament rifiutava
        ogni salvataggio, senza che la finestra lo dicesse."""
        from reports import file_della_raccolta_pgn
        from utils import play_sound

        if not nome:
            play_sound("errore")
            self._dialogo_informativo(
                _("Nome del torneo mancante"),
                _("Il nome del torneo non può essere vuoto: il nome resta quello di prima."),
            )
            return False
        # Qui il nome cambia davvero: _nome_e_inizio_accettati guarda il nome
        # del file, e da Torneo Senza Nome a *** lo direbbe lo stesso (10.21.2).
        if self._rifiutato_per_i_soli_simboli(nome):
            return False
        if not self._nome_e_inizio_accettati(nome, self.current_tournament.get("start_date")):
            return False
        rinominato = dict(self.current_tournament, name=nome)
        prima = file_della_raccolta_pgn(self.current_tournament, self.active_filename)
        dopo = file_della_raccolta_pgn(rinominato, self.active_filename)
        if _chiave_del_percorso(prima) == _chiave_del_percorso(dopo):
            return True
        return self._raccolta_altrui_in_salvo(
            rinominato,
            self.active_filename,
            _("Il nome del torneo resta quello di prima: sposta quel file in un'altra cartella, poi riprova."),
        )

    def _raccolta_altrui_in_salvo(self, torneo, file_del_torneo, conclusione, solo_archiviate=False):
        """Vero se il torneo, con il file file_del_torneo, puo' salvare la
        sua raccolta delle partite in PGN senza distruggere quella di un
        altro torneo: la guardia raccolta_altrui_in_salvo di omonimi.py, con
        il cestino della finestra e le sue finestre di messaggio. Lo chiede
        il primo salvataggio di un torneo nuovo, e di un torneo rinominato da
        Dati, che al posto della sua raccolta non hanno ancora scritto niente,
        e con solo_archiviate ogni salvataggio della finestra (issue 66). Un
        messaggio dice dov'e' andata la raccolta dell'altro torneo. Se non va
        da nessuna parte, per esempio su un disco senza cestino, si sente
        l'errore, un messaggio lo dice, con conclusione in fondo, e la
        risposta e' falso: il torneo non nasce, o non cambia nome, o non
        scrive la sua raccolta. Fino alla 10.19.10 la guardia stava tutta
        qui, e la finalizzazione non la faceva (10.19.13).
        La guardia riceve _raccolte_rimaste: una raccolta che il cestino non
        ha preso non si riprova, e il messaggio non si ripete (revisione della
        10.19.13)."""
        from omonimi import raccolta_altrui_in_salvo
        from utils import play_sound

        esito = raccolta_altrui_in_salvo(torneo, file_del_torneo, solo_archiviate, self._nel_cestino, self._raccolte_rimaste)
        titolo = _("Raccolta delle partite di un altro torneo")
        if esito.in_salvo:
            if esito.testo:
                self._dialogo_informativo(titolo, esito.testo)
            return True
        play_sound("errore")
        self._dialogo_informativo(titolo, esito.testo + "\n" + conclusione)
        return False

    def _raccolta_del_torneo_nuovo_in_salvo(self):
        """_raccolta_altrui_in_salvo per il torneo della procedura guidata,
        con la sua cartella di salvataggio e il file che avra' nella
        cartella del programma: prima dell'iscrizione dei giocatori, che
        altrimenti andrebbe persa, e prima di scrivere il file del torneo
        (10.19.7, issue 66)."""
        from utils import sanitize_filename

        torneo = {
            "name": self.creation_data.get("name", ""),
            "custom_save_path": self.creation_data.get("save_path"),
        }
        return self._raccolta_altrui_in_salvo(
            torneo,
            user_data_path(f"Tornello - {sanitize_filename(torneo['name'])}.json"),
            _("Il torneo non è stato creato: sposta quel file in un'altra cartella, poi riprova."),
        )

    def on_wizard_next(self):
        from utils import play_sound

        # Il nome si controlla di nuovo prima dell'iscrizione: un file con
        # lo stesso nome puo' essere nato dopo che lo si e' scritto, e
        # l'iscrizione andrebbe persa (10.13.52). La domanda sulla nuova
        # edizione di un torneo dell'archivio non si ripete, se per questo
        # nome ha gia' avuto il Si'.
        if not self._nome_del_torneo_libero(self.creation_data.get("name", "")):
            return

        # Un torneo a squadre nasce senza iscritti: le squadre si aggiungono
        # dopo, dal loro ramo dell'albero (issue 92).
        if e_a_squadre(self.creation_data):
            play_sound("conferma")
            self.create_tournament_from_wizard([])
            return

        # Un database che non si legge non apre la finestra di iscrizione:
        # un giocatore aggiunto dalla ricerca FIDE o da zero non si potrebbe
        # salvare (10.13.15).
        players_db = self._database_dei_giocatori()
        if players_db is None:
            return

        # La raccolta delle partite di un altro torneo, al posto di quella
        # del torneo nuovo, si mette in salvo gia' qui: se non si puo', il
        # torneo non nascera', e l'iscrizione andrebbe persa (10.19.7).
        if not self._raccolta_del_torneo_nuovo_in_salvo():
            return

        play_sound("conferma")

        # Calcola la categoria del torneo in base al tempo di riflessione inserito
        from gui.dialogs import PlayerEnrollmentDialog
        from stats import classify_tournament_category, parse_time_control

        tc_parsed = parse_time_control(
            self.creation_data.get("time_control", "60+0")
        ) or {
            "minutes": 60,
            "increment": 0,
        }
        category = classify_tournament_category(
            tc_parsed.get("minutes", 60), tc_parsed.get("increment", 0)
        )
        self.creation_data["tournament_category"] = category

        dlg = PlayerEnrollmentDialog(
            self, players_db, [], self.settings, category=category
        )
        if dlg.ShowModal() == wx.ID_OK:
            enrolled = dlg.get_enrolled_players()
            if len(enrolled) < 2:
                wx.MessageBox(
                    _("Sono necessari almeno 2 giocatori per avviare un torneo."),
                    _("Errore"),
                    wx.ICON_ERROR,
                )
                dlg.Destroy()
                return

            self.create_tournament_from_wizard(enrolled)
        dlg.Destroy()

    def on_wizard_back(self):
        """Indietro nella procedura guidata di un torneo nuovo: la procedura
        si chiude, l'albero torna con i tornei, con il cursore sulla voce del
        torneo aperto o, senza un torneo aperto, su Nuovo torneo, e il fuoco
        resta sull'albero, dove era arrivato INVIO. Dalla 10.19.45
        (decisione di Gabriele del 7 novembre 2026) con un torneo aperto
        l'area centrale mostra il suo turno corrente, con
        show_current_round_report, come dopo Apri Torneo dentro la procedura
        dalla 10.19.34 (vedi _chiudi_la_procedura_guidata); senza un torneo
        aperto mostra il benvenuto. La barra di stato e' quella a riposo
        della 10.19.32, in tutti e due i casi (vedi _barra_di_riposo). Fino
        alla 10.19.44, e gia' nella 10.0.0, l'area centrale mostrava sempre il
        benvenuto, anche con il torneo aperto."""
        self.creation_mode = False
        self.creation_data = {}
        self.populate_tree()
        if self.current_tournament:
            self.show_current_round_report()
            self._barra_di_riposo()
        else:
            self.show_intro_message()

    def create_tournament_from_wizard(self, enrolled):
        from models import Player, RoundDate, Tournament
        from stats import get_initial_elo_for_tournament
        from utils import sanitize_filename

        # L'ultima guardia prima di scrivere il file, dalla 10.13.52 (issue
        # 66): fino alla 10.13.51 un torneo con il nome di uno che c'era
        # gia' ne sovrascriveva il file, e uno chiamato Players_db o
        # Settings quello del database dei giocatori o delle impostazioni.
        # Il nome di un torneo dell'archivio, gia' confermato come nuova
        # edizione, passa senza chiedere di nuovo.
        if not self._nome_del_torneo_libero(self.creation_data["name"]):
            return

        category = self.creation_data.get("tournament_category", "standard")
        for p in enrolled:
            p["initial_elo"] = get_initial_elo_for_tournament(p, category)

        players = []
        for p in enrolled:
            players.append(Player.from_dict(p))

        save_dir = self.creation_data["save_path"]
        from utils import resolve_and_verify_save_path

        resolved_save_dir, warning = resolve_and_verify_save_path(save_dir)
        if warning:
            wx.MessageBox(warning, _("Avviso Percorso"), wx.OK | wx.ICON_WARNING)
        save_dir = resolved_save_dir

        sanitized = sanitize_filename(self.creation_data["name"])
        # Il file del torneo nuovo diventa quello aperto solo quando il
        # torneo nasce davvero, dopo la guardia sulla raccolta delle partite.
        nuovo_file = user_data_path(f"Tornello - {sanitized}.json")

        from tournament import calculate_dates

        # Dalla correzione della issue 75 il calendario c'e' anche con meno
        # giorni che turni, con piu' turni nello stesso giorno: fino alla
        # 10.19.73 il torneo nasceva con il calendario dei turni vuoto. Dalla
        # correzione delle issue 77 e 96 la procedura guidata non accetta piu'
        # le date e i turni che calculate_dates rifiuta; se il calendario
        # manca lo stesso, il torneo nasce, e un avviso lo dice.
        # In un girone i turni li danno gli iscritti; finche' sono troppo
        # pochi, o troppi, il calendario resta vuoto, e lo dice l'avvio.
        tipo = self.creation_data["tournament_type"]
        turni = turni_del_girone(len(players), tipo) if tipo in GIRONI else self.creation_data["rounds"]
        fuori_misura = tipo in GIRONI and not 0 < turni <= MAX_ROUNDS
        round_dates_raw = [] if fuori_misura else calculate_dates(self.creation_data["start_date"], self.creation_data["end_date"], turni)

        # Classificazione categoria Elo
        from stats import classify_tournament_category, parse_time_control

        tc_parsed = parse_time_control(self.creation_data["time_control"]) or {
            "minutes": 60,
            "increment": 0,
        }
        tournament_category = classify_tournament_category(
            tc_parsed.get("minutes", 60), tc_parsed.get("increment", 0)
        )

        t_dict = {
            "name": self.creation_data["name"],
            "tournament_id": sanitized.upper(),
            "site": self.creation_data["site"] or "N/D",
            "start_date": self.creation_data["start_date"],
            "end_date": self.creation_data["end_date"],
            "total_rounds": turni,
            "tournament_type": tipo,
            "current_round": 1,
            "time_control": tc_parsed,
            "chief_arbiter": self.creation_data["chief_arbiter"] or "N/D",
            "deputy_chief_arbiters": self.creation_data["deputy_chief_arbiters"] or "",
            "federation_code": self.creation_data["federation_code"] or "ITA",
            "initial_board1_color_setting": self.creation_data["color_board1"],
            "round_dates": [
                rd.to_dict() for rd in [RoundDate.from_dict(x) for x in round_dates_raw or []]
            ],
            "players": [p.to_dict() for p in players],
            "rounds": [],
            "custom_save_path": save_dir,
            "save_path": save_dir,
            "bye_value": self.creation_data["bye_value"],
            "tournament_category": tournament_category,
        }
        if e_a_squadre(self.creation_data):
            t_dict.update(team_settings=self.creation_data["team_settings"], teams=[])

        # Il primo salvataggio scrive la raccolta delle partite, o la toglie
        # se non ci sono partite in PGN: una raccolta che c'e' gia' e' di un
        # altro torneo, per esempio di un'edizione archiviata prima della
        # 10.19.7, e va messa in salvo prima (issue 66), anche se e' nata
        # dopo l'iscrizione. Fino alla 10.19.5 il primo salvataggio la
        # cancellava per sempre.
        if not self._raccolta_del_torneo_nuovo_in_salvo():
            return
        if round_dates_raw is None:
            self._valore_rifiutato(
                _("Il calendario dei turni non si è potuto calcolare: il torneo nasce senza le date dei turni.")
            )

        tournament = Tournament.from_dict(t_dict)
        tournament.update_players_dict()

        # Il torneo nasce sempre in preparazione. L'avvio e' una voce
        # dell'albero, "calcola il turno 1" sotto i turni oppure la voce in
        # fondo al centro comandi: piu' chiaro di una domanda che compariva una
        # volta sola e che, se rispondevi di no, spariva.
        self.active_filename = nuovo_file
        self.current_tournament = tournament.to_dict()
        self.current_tournament["players_dict"] = {
            p["id"]: p for p in self.current_tournament.get("players", [])
        }
        # Il torneo nuovo prende in memoria il posto di quello di prima, come
        # in load_tournament: se il suo primo salvataggio non riesce, il
        # messaggio Torneo non salvato lo dice, anche a un secondo tentativo
        # con lo stesso nome.
        self._tornei_non_salvati.clear()
        self._turni_riaperti = None
        self._impostazioni_da_parte.pop(_chiave_del_percorso(nuovo_file), None)
        salvato = self._save_state()
        self.creation_mode = False
        self._tree_restore_target = {
            "action": "add_team_action" if e_a_squadre(t_dict) else "start_tournament_matchmaking_action",
            "filepath": self.active_filename,
        }
        if salvato:
            self.load_tournament(self.active_filename)
            self.set_status(
                _("Torneo a squadre creato. Aggiungi le squadre con la voce aggiungi squadra.")
                if e_a_squadre(t_dict)
                else _("Girone creato. Quando gli iscritti sono al completo, avvialo con la voce sorteggia i numeri e crea il calendario.")
                if tipo in GIRONI
                else _(
                    "Torneo creato. Quando gli iscritti sono al completo, avvialo con la voce calcola il turno 1."
                )
            )
            return
        # Il file non si e' scritto, per esempio con la cartella del
        # programma che non si puo' scrivere, con il disco pieno o con un
        # nome troppo lungo per un file, e il messaggio Torneo non salvato lo
        # ha gia' detto. Il torneo nuovo resta aperto, in memoria e
        # nell'albero, che per un torneo aperto che non e' sul disco prende
        # la voce dalla memoria, e i salvataggi dopo riprovano a scriverlo.
        # Fino alla 10.19.19, e gia' nella 10.0.0, load_tournament rileggeva
        # il file che non c'era: il messaggio Errore nel caricamento del
        # torneo, il torneo nuovo e i suoi iscritti fuori dalla memoria, e la
        # barra di stato che diceva lo stesso Torneo creato (decisione di
        # Gabriele del 5 novembre 2026).
        self._aggiorna_titolo()
        self.update_menu_states()
        self.show_current_round_report()
        self.populate_tree()
        self.set_status(_("Torneo creato, ma non ancora salvato nel suo file."))

    def _save_state(self, motivi=None):
        """Salva il torneo aperto, con i suoi report. Risponde vero se il
        file del torneo si e' scritto, e falso se non si e' scritto o se non
        c'e' un torneo aperto: dalla 10.19.20 la procedura guidata lo guarda,
        e con un torneo nuovo che non si e' salvato non rilegge il file. In
        motivi, se e' una lista, arriva il motivo di un salvataggio che non
        riesce, come in save_tournament: dalla 10.19.21 lo dice la domanda di
        _si_puo_lasciare_il_torneo."""
        if not self.current_tournament:
            return False
        from tournament import save_tournament

        motivi = [] if motivi is None else motivi
        salvato = save_tournament(self.current_tournament, filepath=self.active_filename, motivi=motivi)
        self._esito_del_salvataggio(salvato, motivi)
        self._salva_i_report(torneo_salvato=salvato)
        if salvato and self._turni_riaperti is not None:
            self._allinea_i_turni_riaperti()
        return salvato

    def _file_del_torneo_aperto(self):
        """Il file in cui save_tournament scrive il torneo aperto: il suo,
        oppure, se non l'ha ancora, quello che nasce dal nome."""
        if self.active_filename:
            return self.active_filename
        from tournament import sanitize_filename

        return user_data_path(f"Tornello - {sanitize_filename(self.current_tournament.get('name', ''))}.json")

    def _esito_del_salvataggio(self, salvato, motivi):
        """Dalla 10.19.19 un salvataggio del torneo aperto che non riesce, per
        esempio perche' un altro programma tiene bloccato il suo file, lo
        dice nella finestra, con il suono dell'errore e il messaggio Torneo
        non salvato, con il motivo che da' il sistema: una volta, finche' un
        salvataggio di quel torneo non riesce di nuovo, e allora il
        messaggio puo' tornare (decisione di Gabriele del 5 novembre 2026).
        Fino alla 10.19.18, e gia' nella 10.0.0, le modifiche restavano
        soltanto in memoria senza che la finestra lo dicesse. Del
        motivo che da' il sistema il messaggio dice soltanto la descrizione,
        come Accesso negato, che save_tournament mette in motivi: il percorso
        del file c'e' gia' (revisione della 10.19.19).
        Riuscito vale anche per le scritture del file del torneo aperto che
        non passano da _save_state, come la Time Machine; CANC su un
        iscritto, che dalla correzione della revisione della 10.19.19 lo
        diceva da se', dalla 10.19.22 salva con _save_state. Il ricordo si
        perde anche quando il torneo esce dalla memoria (vedi
        load_tournament e _nessun_torneo_aperto)."""
        from utils import play_sound

        percorso = self._file_del_torneo_aperto()
        chiave = _chiave_del_percorso(percorso)
        if salvato:
            self._tornei_non_salvati.discard(chiave)
            return
        if chiave in self._tornei_non_salvati:
            return
        self._tornei_non_salvati.add(chiave)
        play_sound("errore")
        if not self.current_tournament.get("name"):
            # Un nome vuoto viene soltanto da un file scritto a mano, e il
            # rimedio non e' chiudere un altro programma (10.20.3, issue 74).
            self._dialogo_informativo(
                _("Torneo non salvato"),
                _(
                    "Il torneo del file {file} non ha un nome, e senza nome non si può salvare. Le ultime modifiche sono soltanto in memoria. Dagli un nome dalla voce Nome torneo del ramo Dati."
                ).format(file=percorso),
            )
            return
        self._dialogo_informativo(
            _("Torneo non salvato"),
            _(
                "Il torneo {nome} non si è potuto salvare nel file {file}: {errore}. Le ultime modifiche sono soltanto in memoria, e Tornello riprova a ogni salvataggio. Se un altro programma tiene aperto il file, chiudilo."
            ).format(
                nome=self.current_tournament.get("name", ""),
                file=percorso,
                errore="; ".join(motivi).rstrip("."),
            ),
        )

    def _ha_modifiche_soltanto_in_memoria(self):
        """Vero se l'ultimo salvataggio del torneo aperto non e' riuscito, e
        le sue ultime modifiche sono quindi soltanto in memoria: lo dice
        _tornei_non_salvati, che tiene al piu' il file del torneo aperto."""
        if not self.current_tournament:
            return False
        return _chiave_del_percorso(self._file_del_torneo_aperto()) in self._tornei_non_salvati

    def _si_puo_lasciare_il_torneo(self):
        """Dalla 10.19.21 (decisione di Gabriele del 5 novembre 2026), prima
        di lasciare un torneo che ha le ultime modifiche soltanto in memoria,
        o di rileggerlo dal suo file, Tornello riprova a salvarlo, con
        _save_state. Se ci riesce, si va avanti senza dire niente. Se non ci
        riesce, con il suono dell'errore, la domanda Torneo non salvato dice
        il motivo, che le ultime modifiche si perdono, e chiede se lasciarlo
        lo stesso, con No predefinito; il messaggio Torneo non salvato in
        questo tentativo non esce, perche' il torneo e' gia' fra quelli non
        salvati. Risponde vero se si puo' andare avanti: con un torneo che
        non ha modifiche soltanto in memoria, dopo un salvataggio riuscito o
        con Si'. Fino alla 10.19.20, e gia' nella 10.0.0, le modifiche si
        perdevano senza avviso: con le frecce su un altro torneo, con Apri
        Torneo, con una procedura guidata, alla chiusura di Tornello e dopo
        il ripristino di un altro torneo dalla finestra Copie di sicurezza.
        Dalla proposta 4 del nono giro, per un torneo che non ha ancora il
        suo file sul disco, come il torneo nuovo che non si e' salvato, la
        domanda dice che il suo file non c'e' ancora, e che lasciandolo si
        perdono il torneo e i suoi iscritti: fino alla proposta diceva che si
        perdevano le ultime modifiche, mentre con Si' si perdeva tutto il
        torneo."""
        if not self._ha_modifiche_soltanto_in_memoria():
            return True
        from utils import play_sound

        motivi = []
        if self._save_state(motivi):
            return True
        play_sound("errore")
        if self._file_del_torneo_senza_file():
            testo = _(
                "Il torneo {nome} non si è potuto salvare: {errore}. Il suo file non c'è ancora: se lo lasci, il torneo e i suoi iscritti si perdono. Vuoi lasciarlo lo stesso? Il pulsante predefinito è No."
            )
        else:
            testo = _(
                "Il torneo {nome} non si è potuto salvare: {errore}. Se lo lasci, le ultime modifiche si perdono. Vuoi lasciarlo lo stesso? Il pulsante predefinito è No."
            )
        dlg = AccessibleMsgDialog(
            self,
            _("Torneo non salvato"),
            testo.format(
                nome=self.current_tournament.get("name", ""),
                errore="; ".join(motivi).rstrip("."),
            ),
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        return risposta == wx.ID_YES

    def _file_del_torneo_senza_file(self):
        """Il file del torneo aperto, se non e' sul disco, come per un torneo
        nuovo che non si e' salvato; None se il file c'e' o se non c'e' un
        torneo aperto."""
        if not self.current_tournament:
            return None
        percorso = self._file_del_torneo_aperto()
        return None if os.path.exists(percorso) else percorso

    def _togli_le_voci_del_torneo_lasciato(self, percorso):
        """Correzione della revisione della 10.19.20. Le frecce e INVIO
        aprono un altro torneo senza ricostruire l'albero, e la voce del
        torneo lasciato resta, per tornarci. Un torneo lasciato senza il suo
        file sul disco, percorso, come un torneo nuovo che non si e' salvato,
        non ha piu' niente da cui riaprirsi: la sua voce, con i suoi rami, e
        la voce Avvio torneo con il suo nome escono dall'albero, e il ramo In
        Preparazione, o Tornei Conclusi, conta un torneo in meno, o esce se
        resta vuoto. Le altre voci non si toccano, e il cursore resta dov'e',
        senza che NVDA senta un albero nuovo; se stesse in un ramo che esce,
        l'albero si ricostruisce. Fino alla revisione le voci restavano, e
        tornando sulla voce del torneo lasciato si vedeva il messaggio Errore
        nel caricamento del torneo, con il testo intero dell'errore, e nessun
        torneo restava aperto."""
        if not self or not getattr(self, "tree_ctrl", None) or self.creation_mode:
            return
        if self._e_il_torneo_aperto(percorso) or os.path.exists(percorso):
            return
        radice = getattr(self, "tree_root", None)
        if not (radice and radice.IsOk()):
            return
        chiave = _chiave_del_percorso(percorso)
        da_togliere = []
        da_guardare = [radice]
        while da_guardare:
            genitore = da_guardare.pop(0)
            voce, cookie = self.tree_ctrl.GetFirstChild(genitore)
            while voce.IsOk():
                dati = self.tree_ctrl.GetItemData(voce)
                azione = dati.get("action") if isinstance(dati, dict) else None
                if azione in ("select_tournament", "start_tournament_matchmaking_action") and _chiave_del_percorso(dati.get("filepath")) == chiave:
                    da_togliere.append(voce)
                elif azione in ("category_prep", "category_closed"):
                    da_guardare.append(voce)
                voce, cookie = self.tree_ctrl.GetNextChild(genitore, cookie)
        if not da_togliere:
            return
        scelta = self.tree_ctrl.GetSelection()
        while scelta.IsOk() and scelta != radice:
            if scelta in da_togliere:
                self.populate_tree()
                return
            scelta = self.tree_ctrl.GetItemParent(scelta)
        categorie = {"category_prep": _("In Preparazione"), "category_closed": _("Tornei Conclusi")}
        with self._albero_senza_caricamenti():
            for voce in da_togliere:
                genitore = self.tree_ctrl.GetItemParent(voce)
                self.tree_ctrl.Delete(voce)
                dati = self.tree_ctrl.GetItemData(genitore) if genitore != radice else None
                categoria = categorie.get(dati.get("action")) if isinstance(dati, dict) else None
                if categoria:
                    rimasti = self.tree_ctrl.GetChildrenCount(genitore, False)
                    if rimasti:
                        self.tree_ctrl.SetItemText(genitore, f"{categoria} ({rimasti})")
                    else:
                        self.tree_ctrl.Delete(genitore)

    def _voci_da_rifare_dal_file(self, lasciato):
        """Prima che le frecce o INVIO lascino il torneo aperto: se ha le
        ultime modifiche soltanto in memoria e il suo file c'e', cioe' se
        lasciato, il file del torneo senza file, e' None, il file e il nome
        del torneo in memoria, per _rifai_le_voci_del_torneo_lasciato;
        altrimenti None."""
        if lasciato or not self._ha_modifiche_soltanto_in_memoria():
            return None
        percorso = self._file_del_torneo_aperto()
        return percorso, self.current_tournament.get("name", os.path.basename(percorso))

    def _rifai_le_voci_del_torneo_lasciato(self, percorso, nome_in_memoria):
        """Correzione della proposta 1 del nono giro. Le voci del torneo
        aperto vengono dalla memoria, e le frecce e INVIO aprono un altro
        torneo senza ricostruire l'albero. Un torneo lasciato con Si' alla
        domanda Torneo non salvato, con il suo file percorso sul disco, perde
        le modifiche che erano soltanto in memoria: la sua voce, con i suoi
        rami, si rifa' dal file, al suo posto, con quello che l'etichetta ha
        dopo il nome, nome_in_memoria, e con i rami aperti come prima. Le
        altre voci non si toccano, e il cursore resta dov'e', senza che NVDA
        senta un albero nuovo. Se il file non si legge, se nel file il torneo
        sta in un altro ramo, per esempio perche' l'avvio non si era salvato,
        o se il cursore e' dentro la voce, l'albero si ricostruisce. Fino
        alla correzione la voce mostrava le modifiche perse, anche dopo che
        il torneo si riapriva dal suo file."""
        if not self or not getattr(self, "tree_ctrl", None) or self.creation_mode:
            return
        if self._e_il_torneo_aperto(percorso) or not os.path.exists(percorso):
            return
        radice = getattr(self, "tree_root", None)
        if not (radice and radice.IsOk()):
            return
        chiave = _chiave_del_percorso(percorso)
        vecchia = None
        da_guardare = [radice]
        while da_guardare and vecchia is None:
            genitore = da_guardare.pop(0)
            voce, cookie = self.tree_ctrl.GetFirstChild(genitore)
            while voce.IsOk():
                dati = self.tree_ctrl.GetItemData(voce)
                azione = dati.get("action") if isinstance(dati, dict) else None
                if azione == "select_tournament" and _chiave_del_percorso(dati.get("filepath")) == chiave:
                    vecchia = voce
                    break
                if azione in ("category_prep", "category_closed"):
                    da_guardare.append(voce)
                voce, cookie = self.tree_ctrl.GetNextChild(genitore, cookie)
        if vecchia is None:
            return
        scelta = self.tree_ctrl.GetSelection()
        while scelta.IsOk() and scelta != radice:
            if scelta == vecchia:
                self.populate_tree()
                return
            scelta = self.tree_ctrl.GetItemParent(scelta)
        try:
            data = self._leggi_il_torneo(percorso)
        except (OSError, ValueError):
            self.populate_tree()
            return
        genitore = self.tree_ctrl.GetItemParent(vecchia)
        dati_del_genitore = self.tree_ctrl.GetItemData(genitore) if genitore != radice else None
        ramo = dati_del_genitore.get("action") if isinstance(dati_del_genitore, dict) else None
        if data.get("concluded"):
            ramo_del_file = "category_closed"
        elif data.get("rounds"):
            ramo_del_file = None
        else:
            ramo_del_file = "category_prep"
        seguito = _seguito_dell_etichetta(self.tree_ctrl.GetItemText(vecchia), nome_in_memoria)
        if ramo != ramo_del_file or seguito is None:
            self.populate_tree()
            return
        file_della_voce = self.tree_ctrl.GetItemData(vecchia).get("filepath")
        aperti = set()
        if self.tree_ctrl.IsExpanded(vecchia):
            aperti.add(("select_tournament", file_della_voce, None))
        self._get_tree_expansion_state(vecchia, aperti)
        with self._albero_senza_caricamenti():
            nuova = self.add_tournament_node(
                genitore,
                file_della_voce,
                data,
                label_suffix=seguito,
                dopo=vecchia,
            )
            self.tree_ctrl.Delete(vecchia)
            if ("select_tournament", file_della_voce, None) in aperti:
                self.tree_ctrl.Expand(nuova)
            self._restore_tree_expansion_state(nuova, aperti)

    def _salva_i_report(self, torneo_salvato=True):
        """I file che descrivono il torneo aperto: il turno corrente, la
        classifica e la raccolta delle partite. Dalla 10.19.0 stanno qui, fuori
        da _save_state, perche' la Time Machine li scrive soltanto dopo aver
        salvato il file del torneo. Senza torneo_salvato il salvataggio del
        file del torneo non e' riuscito: i file si scrivono lo stesso, ma il
        messaggio della raccolta non scritta, che dice che il torneo e'
        salvato, non esce, e puo' uscire a un salvataggio dopo (10.19.19)."""
        if self.current_tournament:
            from reports import save_current_tournament_round_file, save_standings_text

            save_current_tournament_round_file(self.current_tournament)
            save_standings_text(self.current_tournament, final=False)

            # Accumula ed esporta il file PGN del torneo, con
            # _scrivi_la_raccolta, che dalla 10.19.58 scrive anche quella
            # del torneo ripristinato che la finestra non carica.
            if self.active_filename:
                self._scrivi_la_raccolta(self.current_tournament, self.active_filename, torneo_salvato)

    def _scrivi_la_raccolta(self, torneo, file_del_torneo, torneo_salvato=True, finali=None):
        """La raccolta delle partite in PGN del torneo, con il file
        file_del_torneo, come la scrive ogni salvataggio della finestra: la
        guardia della raccolta di un'altra edizione archiviata, poi
        aggiorna_la_raccolta_pgn di omonimi.py, con le raccolte rimaste e
        ritrovate della finestra, e i messaggi della raccolta rimasta e di
        quella non scritta. Senza torneo_salvato il salvataggio del file del
        torneo non e' riuscito, come in _salva_i_report. Fino alla 10.19.57
        stava dentro _salva_i_report, per il solo torneo aperto; dalla
        10.19.58 la chiama anche _report_del_torneo_ripristinato, per il
        torneo ripristinato che la finestra non carica (decisione di
        Gabriele dell'8 novembre 2026).
        Dalla 10.19.66 (decisione di Gabriele del 9 novembre 2026) finali,
        se c'e', e' la coppia delle frasi con cui finiscono i due messaggi
        Raccolta delle partite non scritta: quello della raccolta che non si
        e' potuta scrivere, e quello della copia nella cartella backup che
        non e' riuscita. La passa soltanto _report_del_torneo_ripristinato,
        con il nome del torneo ripristinato. Senza, le frasi sono quelle dei
        salvataggi, che promettono il prossimo salvataggio, e restano come
        sono. Fino alla 10.19.65 anche dopo il ripristino i due messaggi
        finivano con le frasi dei salvataggi, ma il prossimo salvataggio era
        quello del torneo aperto, e la raccolta la scriveva soltanto il primo
        salvataggio del torneo ripristinato, dopo che lo si apriva.
        Dalla correzione della 10.19.66 (decisione di Gabriele del 9
        novembre 2026) la seconda frase di finali e' la coda intera del
        messaggio della copia non riuscita, compresa la frase su quali
        salvataggi ci riprovano: nella prima stesura restava I salvataggi ci
        riprovano, ma con un altro torneo aperto i suoi salvataggi non ci
        riprovano, ci riprova soltanto quello del torneo ripristinato."""
        from omonimi import aggiorna_la_raccolta_pgn, raccolta_rimasta
        from reports import file_della_raccolta_pgn
        from utils import play_sound

        # La raccolta partite e' un file che appartiene al torneo, non
        # al programma: va nella cartella di lavoro scelta dall'arbitro,
        # come i report di testo. Percorso e contenuto vengono da
        # reports, come per la finalizzazione, che dalla 10.19.7 la
        # porta in archivio (issue 66).
        # La raccolta di un'edizione archiviata, al posto di quella
        # del torneo, si mette in salvo prima di sostituirla o di
        # cancellarla, in ogni salvataggio (correzione della revisione della 10.19.7, issue
        # 66). Se non si mette in salvo, resta com'e', e la raccolta
        # del torneo non si scrive.
        if not self._raccolta_altrui_in_salvo(
            torneo,
            file_del_torneo,
            _("La raccolta delle partite del torneo non è stata scritta: sposta quel file in un'altra cartella, e la scriverà il prossimo salvataggio."),
            solo_archiviate=True,
        ):
            return
        # Scritta, o tolta se il torneo non ha piu' partite in PGN:
        # dalla 10.19.13 va nel cestino, e fino alla 10.19.10 si
        # cancellava per sempre con os.remove (decisione di Gabriele
        # del 4 novembre 2026). Se il cestino non la prende resta
        # dov'e', un messaggio lo dice una volta, e fino alla chiusura
        # i salvataggi dopo non ci riprovano: niente messaggi e niente
        # domande di Windows a ogni salvataggio. Dalla revisione della
        # 10.19.13 una raccolta rimasta, prima di essere sostituita
        # dalla raccolta nuova, va nella cartella backup: fino ad
        # allora le partite di prima si perdevano al primo PGN nuovo.
        # Lo stesso per una raccolta rimasta ritrovata all'apertura
        # del torneo, dopo una chiusura di Tornello, che dalla stessa
        # revisione sta in _raccolte_ritrovate: senza PGN il cestino
        # si riprova, come per ogni raccolta. La copia si fa se la
        # raccolta ha ancora partite che il torneo non ha, se non e'
        # quella di un'altra edizione archiviata, e se la sua ultima
        # copia nella cartella backup non le e' gia' identica.
        aggiornata = aggiorna_la_raccolta_pgn(
            torneo,
            file_del_torneo,
            self._nel_cestino,
            self._raccolte_rimaste,
            self._raccolte_ritrovate,
        )
        if aggiornata.rimasta and not aggiornata.gia_detta:
            play_sound("errore")
            self._dialogo_informativo(
                _("Raccolta delle partite rimasta"),
                raccolta_rimasta(aggiornata.rimasta, torneo.get("name", ""))
                + "\n"
                + _(
                    "Fino alla chiusura di Tornello i salvataggi non ci riprovano, e questo messaggio non si ripete. Quando il torneo ha di nuovo una partita in PGN, se la raccolta ha ancora partite che il torneo non ha, prima di sostituirla con la raccolta nuova Tornello la mette nella cartella backup, anche dopo una chiusura di Tornello. Se non ti serve più, spostala o cancellala tu."
                ),
            )
        percorso_della_raccolta = file_della_raccolta_pgn(torneo, file_del_torneo)
        chiave = _chiave_del_percorso(percorso_della_raccolta)
        if not aggiornata.copia_non_riuscita:
            # Il messaggio della copia non riuscita puo' tornare
            # soltanto dopo un salvataggio che ha scritto la
            # raccolta, o che non doveva scriverla: uno che non ha
            # potuto scriverla, o leggerla, non ha nemmeno fatto la
            # copia. Fino alla correzione della revisione della
            # 10.19.13 la memoria si svuotava anche li', e il
            # messaggio, che promette di non ripetersi fino alla
            # chiusura, tornava.
            if aggiornata.errore is None:
                self._copie_non_riuscite.discard(chiave)
            # La raccolta che non si e' potuta scrivere, o leggere
            # prima di sostituirla: un messaggio, una volta per
            # raccolta fino alla chiusura, e mai nello stesso
            # salvataggio del messaggio della copia non riuscita, qui
            # sotto (decisione di Gabriele del 5 novembre 2026).
            # Dalla 10.19.19 non esce, e non si ricorda, quando il
            # file del torneo non si e' salvato: direbbe che il torneo
            # e' salvato, e lo dice gia' il messaggio Torneo non
            # salvato.
            if aggiornata.errore is not None and torneo_salvato and chiave not in self._raccolte_non_scritte:
                self._raccolte_non_scritte.add(chiave)
                cartella, file = os.path.split(percorso_della_raccolta)
                fine = finali[0] if finali else _("Il torneo è salvato, e la raccolta si riscrive al prossimo salvataggio.")
                play_sound("errore")
                self._dialogo_informativo(
                    _("Raccolta delle partite non scritta"),
                    _("La raccolta delle partite {file}, nella cartella {cartella}, non si è potuta scrivere: {errore}. Forse un altro programma la tiene aperta.").format(
                        file=file, cartella=cartella, errore=aggiornata.errore
                    )
                    + " "
                    + fine,
                )
        elif chiave not in self._copie_non_riuscite:
            self._copie_non_riuscite.add(chiave)
            coda = (
                finali[1]
                if finali
                else _("I salvataggi ci riprovano, anche dopo una chiusura di Tornello, e fino alla chiusura questo messaggio non si ripete.")
                + " "
                + _("Se la raccolta di prima non ti serve più, spostala o cancellala tu, e il prossimo salvataggio scriverà quella nuova.")
            )
            play_sound("errore")
            self._dialogo_informativo(
                _("Raccolta delle partite non scritta"),
                aggiornata.non_scritta + "\n" + coda,
            )

    def on_tree_key_down(self, event):
        if not self or not getattr(self, "tree_ctrl", None) or not self.tree_ctrl:
            return
        try:
            key_code = event.GetKeyCode()
            item = self.tree_ctrl.GetSelection()
            if not item or not item.IsOk():
                event.Skip()
                return
            data = self.tree_ctrl.GetItemData(item)
        except Exception:
            event.Skip()
            return

        # Di solito CANC non arriva qui: lo prende l'acceleratore della voce
        # Elimina o annulla la voce scelta, che chiama on_canc. Se arriva,
        # fa lo stesso, dallo stesso smistamento.
        if key_code == wx.WXK_DELETE and item and data:
            self._canc_sulla_voce(item, data)
            return

        event.Skip()

    def _etichetta_del_torneo_della_voce(self, voce):
        """L'etichetta della voce del torneo che contiene voce, o di voce
        stessa se e' la voce di un torneo, com'e' scritta nell'albero: il nome
        di un torneo il cui file non si legge, per i messaggi. None se voce
        non sta sotto la voce di un torneo."""
        albero = self.tree_ctrl
        while voce and voce.IsOk():
            dati = albero.GetItemData(voce)
            if isinstance(dati, dict) and dati.get("action") == "select_tournament":
                return albero.GetItemText(voce)
            voce = albero.GetItemParent(voce)
        return None

    def _voce_che_non_c_e_piu(self, titolo, testo, bersaglio):
        """CANC su una voce dell'albero che non c'e' piu' nel torneo, per
        esempio perche' il file del torneo e' cambiato dopo che l'albero lo
        aveva letto, dalla 10.19.35 (decisione di Gabriele del 7 novembre
        2026): il suono dell'errore, l'albero che si ridisegna, con il
        cursore sulla voce bersaglio, come dopo un'azione riuscita, e poi il
        messaggio titolo, con testo, che lo dice. Il torneo non cambia, e la
        barra di stato resta com'era."""
        from utils import play_sound

        play_sound("errore", self.current_tournament)
        self._tree_restore_target = bersaglio
        self.populate_tree()
        self._dialogo_informativo(titolo, testo)

    def delete_player_from_tournament(self, item, player_data):
        node_data = self.tree_ctrl.GetItemData(item)
        if not node_data:
            return
        filepath = node_data.get("filepath")
        if not filepath:
            return

        from utils import play_sound

        # Dalla 10.19.22 il torneo aperto si legge dalla memoria, e non dal
        # suo file: le ultime modifiche, che dopo un salvataggio non riuscito
        # sono soltanto in memoria, restano, e un file bloccato non ferma la
        # rimozione (decisione di Gabriele del 5 novembre 2026). Fino alla
        # 10.19.21, e gia' nella 10.0.0, CANC rileggeva il file e lo rimetteva
        # in memoria, e le modifiche si perdevano senza avviso.
        p_name = f"{player_data.get('last_name', '')} {player_data.get('first_name', '')}".strip()
        aperto = self._e_il_torneo_aperto(filepath)
        if aperto:
            t_data = self.current_tournament
        else:
            try:
                t_data = _dati_del_file_di_un_torneo(filepath)
            except Exception as e:
                # Dalla 10.19.30 il file che manca, per esempio sparito dopo
                # che l'albero l'aveva elencato, o che non si legge, lo dice
                # il messaggio Giocatore non rimosso, nella finestra
                # accessibile e con il suono dell'errore, con il giocatore, il
                # torneo, come lo dice la sua voce nell'albero, e il file, e
                # del motivo la sola descrizione: fino alla 10.19.29, e gia'
                # nella 10.0.0, era un wx.MessageBox senza suono, Impossibile
                # leggere il file del torneo, con il testo intero dell'errore.
                # Dalla 10.19.36 vale anche per un file senza la forma di un
                # torneo, per esempio una lista: fino alla 10.19.35 CANC si
                # fermava con un errore che la finestra non diceva.
                play_sound("errore")
                self._dialogo_informativo(
                    _("Giocatore non rimosso"),
                    _(
                        "Il giocatore {giocatore} non si è potuto rimuovere dal torneo {nome}, perché il file {file} non si è potuto leggere: {errore}. Il torneo e i suoi iscritti restano com'erano."
                    ).format(
                        giocatore=p_name,
                        nome=self._etichetta_del_torneo_della_voce(item) or os.path.basename(filepath),
                        file=filepath,
                        errore=_descrizione_del_motivo(e),
                    ),
                )
                return

        # Dalla 10.19.0 i giocatori di un torneo concluso restano come sono,
        # come i suoi turni: fino alla 10.18.1 CANC ne proponeva il ritiro,
        # dal turno dopo, che non c'e', e con Si' cambiava il file del torneo
        # archiviato e scriveva i report nella cartella di salvataggio.
        if t_data.get("concluded"):
            self._canc_sul_torneo_concluso(
                _("Il torneo {name} è concluso, e i suoi giocatori non si tolgono e non si ritirano più.").format(
                    name=t_data.get("name", "")
                )
            )
            return
        # Qui si arriva da un torneo a squadre che non e' quello aperto: la
        # lista della squadra si cambia soltanto nel torneo aperto.
        if e_a_squadre(t_data):
            self._canc_non_lavora_qui(_("{name} è un torneo a squadre: aprilo, con INVIO sul suo nome, per togliere un giocatore da una squadra.").format(name=t_data.get("name", "")), _("Giocatore non rimosso"))
            return

        if len(t_data.get("rounds", [])) > 0:
            self._proponi_ritiro_dal_torneo(item, player_data, filepath)
            return

        # Dalla 10.19.35 (decisione di Gabriele del 7 novembre 2026) l'iscritto
        # che non c'e' piu' nel torneo, per esempio perche' il file e' cambiato
        # dopo che l'albero lo aveva letto, lo dice il messaggio Giocatore non
        # rimosso, con il suono dell'errore e senza la domanda prima, come il
        # file che non si legge, e l'albero si ridisegna, senza di lui. Fino
        # alla 10.19.34, e gia' nella 10.0.0, usciva la domanda, e dopo il Si'
        # non succedeva niente, senza suono e senza messaggio.
        players = t_data.get("players", [])
        try:
            to_remove = next(
                (p for p in players if p.get("id") == player_data.get("id")), None
            )
        except AttributeError as e:
            # Correzione della 10.19.35: un file con gli iscritti scritti
            # male, per esempio una lista di numeri, lo dice il messaggio
            # Giocatore non rimosso dell'errore imprevisto, con il suono
            # dell'errore, subito e senza la domanda, come il file che non si
            # legge. Nella 10.19.35, prima della correzione, la ricerca
            # dell'iscritto, uscita dal try e messa prima della domanda,
            # fermava CANC con un errore che la finestra non diceva;
            # fino alla 10.19.34 lo stesso messaggio usciva dopo il Si'.
            play_sound("errore")
            self._dialogo_informativo(
                _("Giocatore non rimosso"),
                _(
                    "Il giocatore {giocatore} non si è potuto rimuovere dal torneo {nome}, nel file {file}, per un errore imprevisto: {errore}. Il file del torneo e i suoi iscritti restano com'erano."
                ).format(
                    giocatore=p_name,
                    nome=t_data.get("name", ""),
                    file=filepath,
                    errore=_descrizione_del_motivo(e),
                ),
            )
            return
        if to_remove is None:
            self._voce_che_non_c_e_piu(
                _("Giocatore non rimosso"),
                _(
                    "Il giocatore {giocatore} non si è potuto rimuovere dal torneo {nome}, perché non è più fra i suoi iscritti: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo e i suoi iscritti restano com'erano, e l'albero adesso li mostra aggiornati."
                ).format(
                    giocatore=p_name,
                    nome=t_data.get("name", ""),
                    file=filepath,
                ),
                {"action": "show_players", "filepath": filepath},
            )
            return

        msg = _("Sei sicuro di voler rimuovere il giocatore {name} dal torneo?").format(
            name=p_name
        )
        dlg = AccessibleMsgDialog(
            self, _("Conferma Rimozione Giocatore"), msg, style=wx.YES_NO
        )
        if dlg.ShowModal() == wx.ID_YES:
            # Vero da quando il giocatore e' uscito dal torneo: dalla memoria,
            # per il torneo aperto, o dal file scritto, per un altro torneo.
            # Lo guarda il messaggio dell'errore imprevisto.
            rimosso = False
            try:
                players.remove(to_remove)
                if e_un_girone(t_data):
                    from tournament import prepara_il_calendario

                    prepara_il_calendario(t_data)
                if aperto:
                    # L'iscritto esce dalla memoria, da players e da
                    # players_dict, gli unici posti in cui un torneo in
                    # preparazione lo tiene, e il torneo si salva come
                    # dopo ogni altra modifica, con la scrittura atomica
                    # e senza players_dict nel file. Un file bloccato lo
                    # dice il messaggio Torneo non salvato, e la rimozione
                    # resta in memoria. Fino alla 10.19.21 la scrittura
                    # era json.dump, che non e' atomica e metteva nel file
                    # anche players_dict, e con il file bloccato usciva
                    # Impossibile rimuovere il giocatore.
                    rimosso = True
                    self.current_tournament["players_dict"] = {p["id"]: p for p in players}
                    self._save_state()
                else:
                    # Un torneo che non e' quello aperto si scrive con
                    # save_tournament, senza players_dict: fino alla
                    # 10.19.21 con json.dump, che ce lo metteva.
                    from tournament import save_tournament

                    motivi = []
                    if not save_tournament(t_data, filepath=filepath, motivi=motivi):
                        # Dalla proposta 5 del nono giro il messaggio
                        # nomina il giocatore, il torneo e il file, con
                        # la descrizione del motivo, come Torneo non
                        # salvato, nella finestra accessibile e con il
                        # suono dell'errore: fino alla proposta, e gia'
                        # nella 10.0.0, era un wx.MessageBox senza suono,
                        # che dalla revisione della 10.19.19 diceva
                        # soltanto la descrizione, senza il torneo e
                        # senza il file.
                        dlg.Destroy()
                        play_sound("errore")
                        self._dialogo_informativo(
                            _("Giocatore non rimosso"),
                            _(
                                "Il giocatore {giocatore} non si è potuto rimuovere dal torneo {nome}, perché il file {file} non si è potuto salvare: {errore}. Il file del torneo e i suoi iscritti restano com'erano. Se un altro programma tiene aperto il file, chiudilo e riprova."
                            ).format(
                                giocatore=p_name,
                                nome=t_data.get("name", ""),
                                file=filepath,
                                errore="; ".join(motivi).rstrip("."),
                            ),
                        )
                        return
                    rimosso = True

                self._tree_restore_target = {
                    "action": "show_players",
                    "filepath": filepath,
                }
                self.populate_tree()
                play_sound("rimozione_giocatore")

                if aperto:
                    self.show_players_list_verbose()

                self.set_status(
                    _("Giocatore '{name}' rimosso con successo.").format(
                        name=p_name
                    )
                )
            except Exception as e:
                # Dalla 10.19.30 l'errore imprevisto lo dice la finestra
                # accessibile, con il suono dell'errore e, del motivo, la sola
                # descrizione: Giocatore non rimosso finche' il giocatore e'
                # ancora nel torneo, e Rimozione non conclusa quando ne e' gia'
                # uscito, perche' l'albero puo' non essersi ridisegnato. Fino
                # alla 10.19.29, e gia' nella 10.0.0, era un wx.MessageBox
                # senza suono, Impossibile rimuovere il giocatore, con il testo
                # intero dell'errore, anche a giocatore gia' uscito.
                dlg.Destroy()
                play_sound("errore")
                if rimosso:
                    titolo = _("Rimozione non conclusa")
                    testo = _(
                        "Il giocatore {giocatore} è uscito dal torneo {nome}, ma poi un errore imprevisto ha interrotto l'operazione: {errore}. L'albero potrebbe mostrarlo ancora fra gli iscritti."
                    )
                else:
                    titolo = _("Giocatore non rimosso")
                    testo = _(
                        "Il giocatore {giocatore} non si è potuto rimuovere dal torneo {nome}, nel file {file}, per un errore imprevisto: {errore}. Il file del torneo e i suoi iscritti restano com'erano."
                    )
                self._dialogo_informativo(
                    titolo,
                    testo.format(
                        giocatore=p_name,
                        nome=t_data.get("name", ""),
                        file=filepath,
                        errore=_descrizione_del_motivo(e),
                    ),
                )
                return
        else:
            parent_item = self.tree_ctrl.GetItemParent(item)
            if parent_item and parent_item.IsOk():
                self.tree_ctrl.SelectItem(parent_item)
                self.tree_ctrl.SetFocus()
        dlg.Destroy()

    def _partita_del_turno_corrente(self, player_id):
        """Dice cosa fa il giocatore nel turno in corso: 'assente' se non ha
        partita, 'giocata' se il risultato c'e' gia', 'da_giocare' altrimenti."""
        rounds = self.current_tournament.get("rounds", [])
        if not rounds:
            return "assente"
        ultimo = rounds[-1]
        for partita in ultimo.get("matches", []):
            if player_id in (
                partita.get("white_player_id"),
                partita.get("black_player_id"),
            ):
                return "giocata" if partita.get("result") else "da_giocare"
        return "assente"

    def _proponi_ritiro_dal_torneo(self, item, player_data, filepath):
        """A torneo iniziato l'iscrizione non si puo' piu' togliere, perche'
        lascerebbe abbinamenti e risultati riferiti a un giocatore che non
        esiste piu'. Al suo posto si offre il ritiro, che e' l'operazione che
        l'arbitro sta cercando davvero."""
        from utils import play_sound

        p_name = f"{player_data.get('last_name', '')} {player_data.get('first_name', '')}".strip()
        if not self._e_il_torneo_aperto(filepath):
            play_sound("errore")
            self._dialogo_informativo(
                _("Torneo non aperto"),
                _(
                    "Il torneo è già iniziato, quindi l'iscrizione di {name} non si può più togliere: al suo posto si può ritirare il giocatore. Apri prima il torneo, poi ripeti l'operazione."
                ).format(name=p_name),
            )
            return

        giocatore = self.current_tournament.get("players_dict", {}).get(
            player_data.get("id")
        )
        if not giocatore:
            # Dalla 10.19.37 (decisione di Gabriele del 7 novembre 2026)
            # l'iscritto che nel torneo aperto non c'e' piu', per esempio
            # perche' le frecce hanno aperto il torneo dal suo file, cambiato
            # dopo che l'albero lo aveva letto, lo dice il messaggio Giocatore
            # non ritirato, con il suono dell'errore, e l'albero si ridisegna,
            # come per l'iscritto di un torneo in preparazione dalla 10.19.35.
            # Fino alla 10.19.36, e gia' nella 10.0.0, CANC usciva in
            # silenzio.
            self._voce_che_non_c_e_piu(
                _("Giocatore non ritirato"),
                _(
                    "Il giocatore {giocatore} non si è potuto ritirare dal torneo {nome}, perché non è più fra i suoi iscritti: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo e i suoi iscritti restano com'erano, e l'albero adesso li mostra aggiornati."
                ).format(
                    giocatore=p_name,
                    nome=self.current_tournament.get("name", ""),
                    file=filepath,
                ),
                {"action": "show_players", "filepath": filepath},
            )
            return

        if e_un_girone(self.current_tournament):
            # In un girone CANC ritira, e su un ritirato annulla il ritiro.
            if giocatore.get("withdrawn"):
                cambiato = self._annulla_il_ritiro_dal_girone(giocatore)
            else:
                cambiato = self._conferma_ritiro(giocatore.get("id"), filepath)
                if cambiato:
                    self.withdraw_player(giocatore.get("id"))
            if cambiato:
                self._tree_restore_target = {"action": "show_players", "filepath": filepath}
                self.populate_tree()
                self.show_players_list_verbose()
            return

        if giocatore.get("withdrawn"):
            # Dalla 10.19.37 con il suono dell'errore, come gli altri messaggi
            # di CANC che lasciano il torneo com'e': fino alla 10.19.36, e gia'
            # nella 10.0.0, il messaggio usciva senza suono.
            play_sound("errore")
            self._dialogo_informativo(
                _("Giocatore già ritirato"),
                _("{name} risulta già ritirato dal torneo.").format(name=p_name),
            )
            return

        turno_corrente = self.current_tournament.get("current_round", 1)
        stato = self._partita_del_turno_corrente(giocatore.get("id"))
        if stato == "da_giocare":
            play_sound("errore")
            self._dialogo_informativo(
                _("Partita ancora aperta"),
                _(
                    "{name} ha una partita senza risultato nel turno {round}. Registra prima quel risultato, indicando il forfait se non si è presentato: subito dopo il programma ti proporrà il ritiro."
                ).format(name=p_name, round=turno_corrente),
            )
            return

        if stato == "giocata":
            messaggio = _(
                "Il torneo è iniziato, quindi l'iscrizione di {name} non si può più togliere: i risultati già registrati resterebbero senza giocatore.\n\nVuoi ritirarlo dal torneo? La partita che ha già giocato nel turno {round} resta valida e il ritiro vale dal turno successivo."
            ).format(name=p_name, round=turno_corrente)
        else:
            messaggio = _(
                "Il torneo è iniziato, quindi l'iscrizione di {name} non si può più togliere: i risultati già registrati resterebbero senza giocatore.\n\nVuoi ritirarlo dal torneo? Non verrà più abbinato nei turni successivi."
            ).format(name=p_name)

        if not self._conferma_ritiro(giocatore.get("id"), filepath, domanda=messaggio):
            return

        self.withdraw_player(giocatore.get("id"))
        self._tree_restore_target = {"action": "show_players", "filepath": filepath}
        self.populate_tree()
        self.show_players_list_verbose()

    def _conferma_ritiro(self, player_id, filepath, domanda=None):
        """Il controllo sul ritiro, uguale nelle tre strade da cui si ritira un
        giocatore: il tasto CANC nell'albero, il pulsante Ritira Giocatore
        della finestra del risultato e la domanda dopo un forfait. Fino alla
        10.13.0 lo facevano solo il tasto CANC, e le altre due lo saltavano.
        Risponde vero se il ritiro va registrato.
        Quando i giocatori attivi non bastano per i turni che restano, dalla
        10.13.1 il ritiro non e' piu' impedito: un avviso, con No come
        pulsante predefinito, dice che il motore potrebbe non riuscire ad
        abbinare un turno, e che in quel caso il turno si compone a mano
        (issue 38). Il bivio fra ritorno all'iscrizione ed eliminazione resta
        solo quando i giocatori attivi scenderebbero sotto due, e risponde
        falso: la finestra del risultato controlla poi con
        _bivio_ha_cambiato_il_torneo se il torneo e' cambiato sotto di lei.
        domanda e' la domanda di conferma della strada, se ne ha una: senza
        avviso si pone da sola, con l'avviso ne diventa l'inizio.
        In un girone all'italiana non c'e' niente da abbinare, e la domanda e'
        un'altra, con No predefinito: _domanda_del_ritiro_dal_girone."""
        from tournament import valuta_ritiro

        if e_un_girone(self.current_tournament):
            return self._si_o_no(_("Ritiro dal torneo"), self._domanda_del_ritiro_dal_girone(player_id))

        giocatore = self.current_tournament.get("players_dict", {}).get(player_id, {})
        nome = f"{giocatore.get('last_name', '')} {giocatore.get('first_name', '')}".strip()
        esito, resterebbero, necessari, turni_rimanenti = valuta_ritiro(
            self.current_tournament, player_id
        )
        if esito == "bivio":
            self._bivio_torneo_non_proseguibile(
                filepath, nome, resterebbero, necessari, turni_rimanenti
            )
            return False
        if esito == "avviso":
            from utils import play_sound

            play_sound("errore")
            # Con l'avviso restano almeno due giocatori e due turni: fra due
            # giocatori l'avversario possibile e' uno solo, e la frase va al
            # singolare. Il numero che servirebbe e' di giocatori, non di
            # avversari, e la frase lo dice.
            if resterebbero - 1 == 1:
                avviso = _(
                    "Ritirando {name} resterebbero {resterebbero} giocatori attivi per i {turni} turni che mancano. Fra {resterebbero} giocatori c'è un solo avversario possibile a testa, e per giocare tutti i turni che mancano senza incontri ripetuti servirebbero almeno {necessari} giocatori attivi: il motore di abbinamento potrebbe non riuscire ad abbinare uno dei prossimi turni. In quel caso Tornello ti proporrà di comporre il turno a mano."
                )
            else:
                avviso = _(
                    "Ritirando {name} resterebbero {resterebbero} giocatori attivi per i {turni} turni che mancano. Fra {resterebbero} giocatori ci sono solo {avversari} avversari possibili a testa, e per giocare tutti i turni che mancano senza incontri ripetuti servirebbero almeno {necessari} giocatori attivi: il motore di abbinamento potrebbe non riuscire ad abbinare uno dei prossimi turni. In quel caso Tornello ti proporrà di comporre il turno a mano."
                )
            avviso = avviso.format(
                name=nome,
                resterebbero=resterebbero,
                avversari=max(resterebbero - 1, 0),
                turni=turni_rimanenti,
                necessari=necessari,
            )
            testo = "\n\n".join(
                [
                    *([domanda] if domanda else []),
                    avviso,
                    _("Vuoi ritirarlo comunque? Il pulsante predefinito è No."),
                ]
            )
            dlg = AccessibleMsgDialog(
                self,
                _("Ritiro con pochi giocatori"),
                testo,
                style=wx.YES_NO,
                settings=self.settings,
                no_predefinito=True,
            )
            conferma = dlg.ShowModal()
            dlg.Destroy()
            return conferma == wx.ID_YES
        if domanda:
            dlg = AccessibleMsgDialog(
                self,
                _("Ritiro dal torneo"),
                domanda,
                style=wx.YES_NO,
                settings=self.settings,
            )
            conferma = dlg.ShowModal()
            dlg.Destroy()
            return conferma == wx.ID_YES
        return True

    def _si_o_no(self, titolo, testo):
        """Una domanda con No predefinito. Vero con Si'."""
        dlg = AccessibleMsgDialog(self, titolo, testo, style=wx.YES_NO, settings=self.settings, no_predefinito=True)
        risposta = dlg.ShowModal()
        dlg.Destroy()
        return risposta == wx.ID_YES

    def _domanda_del_ritiro_dal_girone(self, player_id):
        """Che cosa succede con il ritiro da un girone all'italiana, prima di
        farlo (issue 92, C.05, articolo 6.6): quante partite ha giocato, se i
        suoi risultati restano in classifica, e quante partite diventano
        forfait."""
        torneo = self.current_tournament
        giocate, previste = giocate_e_previste(torneo, player_id)
        ritirati = {p.get("id") for p in torneo.get("players", []) if p.get("withdrawn")}
        partite = partite_del_giocatore(torneo, player_id)
        da_giocare = sum(p.get("result") is None for p in partite)
        doppi = sum(bool(p.get("forfeit_by_withdrawal")) and bool(ritirati & {p.get("white_player_id"), p.get("black_player_id")}) for p in partite)
        parti = [
            _("Vuoi ritirare {name} dal torneo {tournament}? Partite giocate sulla scacchiera: {played} su {total}.").format(
                name=self._nome_del_giocatore(player_id), tournament=torneo.get("name", _("Torneo Sconosciuto")), played=giocate, total=previste
            ),
            _("È almeno la metà: i suoi risultati restano validi in classifica, e i forfait danno il punto agli avversari.")
            if resta_in_classifica(giocate, previste)
            else _(
                "È meno della metà: esce dalla classifica, e le sue partite non danno punti a nessuno, nemmeno quelle già giocate, che restano valide per l'Elo."
            ),
            _("Partite ancora da giocare, che gli avversari vincono a forfait: {count}.").format(count=da_giocare),
        ]
        if doppi:
            parti.append(_("Partite con chi si è già ritirato, che diventano un doppio forfait: {count}.").format(count=doppi))
        parti.append(_("Se è un errore, il ritiro si annulla con CANC sul suo nome, fra gli iscritti."))
        parti.append(_("Il pulsante predefinito è No."))
        return "\n\n".join(parti)

    def _annulla_il_ritiro_dal_girone(self, giocatore):
        """CANC su un ritirato di un girone all'italiana, dalla 10.27.0 (issue
        92, decisione di Gabriele del 22 dicembre 2026): dopo una domanda con
        No predefinito il ritiro si annulla, e le partite che aveva chiuso
        tornano da giocare. Vero se il ritiro si e' annullato."""
        from tournament import annulla_il_ritiro
        from utils import play_sound

        torneo = self.current_tournament
        nome = self._nome_del_giocatore(giocatore.get("id"))
        chiuse = sum(bool(p.get("forfeit_by_withdrawal")) for p in partite_del_giocatore(torneo, giocatore.get("id")))
        parti = [
            _("{name} è ritirato dal torneo {tournament}. Vuoi annullare il ritiro?").format(name=nome, tournament=torneo.get("name", _("Torneo Sconosciuto"))),
            _(
                "Partite chiuse dal ritiro: {count}. Tornano da giocare, tranne quelle con un altro ritirato, che restano vinte a forfait. I risultati che avevi registrato tu restano, e tutti i suoi risultati contano di nuovo in classifica."
            ).format(count=chiuse),
            _("Il pulsante predefinito è No."),
        ]
        if not self._si_o_no(_("Annulla ritiro"), "\n\n".join(parti)):
            return False
        completi = self._turni_completi()
        annulla_il_ritiro(torneo, giocatore.get("id"))
        salvato = self._save_state()
        self.set_status(_("Ritiro annullato: {name} è di nuovo nel torneo.").format(name=nome))
        play_sound("cancellato", torneo)
        self._dettagli_dei_turni_riaperti(completi, salvato)
        return True

    def _bivio_torneo_non_proseguibile(
        self, filepath, nome_giocatore, resterebbero, necessari, turni_rimanenti
    ):
        """Il ritiro lascerebbe il torneo con meno di due giocatori attivi, e
        nessun turno si potrebbe piu' abbinare, nemmeno a mano. Il ritiro non
        viene registrato e restano due strade: riportare il torneo alla fase di
        iscrizione, che conserva tutto e permette di rifarlo, oppure eliminarlo.
        Fino alla 10.13.0 il bivio arrivava gia' quando i giocatori non
        bastavano per i turni rimanenti: dalla 10.13.1 quello e' un avviso di
        _conferma_ritiro."""
        from tournament import riporta_torneo_alla_preparazione
        from utils import create_backup, play_sound

        a_squadre = e_a_squadre(self.current_tournament)
        play_sound("errore")
        # Con un giocatore solo che resterebbe, la prima frase va al
        # singolare: fino alla 10.13.5 diceva resterebbero 1 giocatori.
        if a_squadre:
            premessa = (
                _("Ritirando {name} resterebbe una sola squadra in gioco: con meno di due squadre non si abbina più nessun turno, nemmeno a mano.")
                if resterebbero == 1
                else _("Ritirando {name} non resterebbe nessuna squadra in gioco: con meno di due squadre non si abbina più nessun turno, nemmeno a mano.")
            ).format(name=nome_giocatore)
        elif resterebbero == 1:
            premessa = _(
                "Ritirando {name} resterebbe un solo giocatore attivo: con meno di due giocatori non si abbina più nessun turno, nemmeno a mano."
            ).format(name=nome_giocatore)
        else:
            premessa = _(
                "Ritirando {name} resterebbero {resterebbero} giocatori attivi: con meno di due giocatori non si abbina più nessun turno, nemmeno a mano."
            ).format(name=nome_giocatore, resterebbero=resterebbero)
        messaggio = premessa + "\n\n" + _(
            "Il ritiro non viene registrato, perché il torneo si fermerebbe a metà senza possibilità di rimediare. Restano due strade: riportare il torneo alla fase di iscrizione, dove i turni giocati vengono cancellati, le squadre già ritirate tolte dall'elenco e tutto torna modificabile, oppure eliminare il torneo.\n\n"
            "Vuoi riportare il torneo alla fase di iscrizione? Prima dell'operazione viene creata una copia di sicurezza."
        ) if a_squadre else premessa + "\n\n" + _(
            "Il ritiro non viene registrato, perché il torneo si fermerebbe a metà senza possibilità di rimediare. Restano due strade: riportare il torneo alla fase di iscrizione, dove i turni giocati vengono cancellati, i giocatori già ritirati tolti dall'elenco e tutto torna modificabile, oppure eliminare il torneo.\n\n"
            "Vuoi riportare il torneo alla fase di iscrizione? Prima dell'operazione viene creata una copia di sicurezza."
        )
        dlg = AccessibleMsgDialog(
            self,
            _("Il torneo non potrebbe proseguire"),
            messaggio,
            style=wx.YES_NO,
            settings=self.settings,
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()

        if conferma != wx.ID_YES:
            self._proponi_eliminazione_torneo(filepath)
            return

        create_backup(filepath, "pre_ritorno_preparazione")
        if not riporta_torneo_alla_preparazione(self.current_tournament):
            play_sound("errore")
            self._dialogo_informativo(
                _("Operazione non riuscita"),
                _(
                    "Non è stato possibile riportare il torneo alla fase di iscrizione."
                ),
            )
            return

        self._save_state()
        self._tree_restore_target = {"action": "show_teams" if a_squadre else "show_players", "filepath": filepath}
        self.populate_tree()
        if a_squadre:
            self.show_teams_verbose()
        else:
            self.show_players_list_verbose()
        self.set_status(
            _(
                "Torneo riportato alla fase di iscrizione. I turni sono stati cancellati."
            )
        )

    def _bivio_ha_cambiato_il_torneo(self, torneo, turno):
        """Vero se il bivio di _conferma_ritiro, raggiunto dalla finestra del
        risultato, ha riportato il torneo alla fase di iscrizione, e il turno
        della partita non c'e' piu', oppure lo ha eliminato, e il torneo
        aperto non e' piu' quello. Dalla 10.13.1 il bivio si raggiunge anche
        dal pulsante Ritira Giocatore e dalla domanda dopo un forfait: in quel
        caso on_activate_match esce subito, e barra di stato, albero e area
        centrale restano come li ha lasciati il bivio. Se l'arbitro ha
        rifiutato entrambe le strade il torneo e' quello di prima, e la
        finestra del risultato prosegue come sempre."""
        if self.current_tournament is not torneo:
            return True
        return turno is not None and not any(r is turno for r in torneo.get("rounds", []))

    def _proponi_eliminazione_torneo(self, filepath):
        """Seconda strada del bivio: eliminare il torneo. Si riusa la stessa
        funzione dell'albero, che chiede conferma elencando i file e li manda
        nel cestino."""
        dlg = AccessibleMsgDialog(
            self,
            _("Eliminare il torneo"),
            _(
                "Vuoi allora mandare nel cestino di Windows il torneo e tutti i suoi file? Se rispondi di no non viene fatto nulla, e il torneo resta come si trova ora."
            ),
            style=wx.YES_NO,
            settings=self.settings,
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()
        if conferma != wx.ID_YES:
            return

        nodo = self._find_matching_item(
            self.tree_root, {"action": "select_tournament", "filepath": filepath}
        )
        if nodo and nodo.IsOk():
            self.delete_tournament_completely(nodo, filepath)
            return

        self._dialogo_informativo(
            _("Eliminazione dall'albero"),
            _(
                "Per eliminare il torneo posizionati sul suo nome nell'albero e premi il tasto Canc."
            ),
        )

    def _torneo_puo_partire(self, torneo):
        """Controlla il rapporto fra iscritti e turni prima di generare il
        primo turno. Il divieto ferma l'avvio, l'avvertimento chiede solo
        conferma. Serve a non far partire tornei che l'abbinatore non potrebbe
        portare a termine: era il caso dei cinque giocatori su cinque turni."""
        from tournament import controlla_iscritti_e_turni
        from utils import play_sound

        si_puo, motivo, avvertimento = controlla_iscritti_e_turni(torneo)
        if not si_puo:
            play_sound("errore")
            self._dialogo_informativo(_("Torneo non avviabile"), motivo)
            return False
        if avvertimento:
            dlg = AccessibleMsgDialog(
                self,
                _("Turni consigliati"),
                avvertimento + _("\n\nVuoi avviare comunque il torneo?"),
                style=wx.YES_NO,
                settings=self.settings,
            )
            conferma = dlg.ShowModal()
            dlg.Destroy()
            if conferma != wx.ID_YES:
                return False
        return True

    def _dialogo_informativo(self, titolo, messaggio):
        dlg = AccessibleMsgDialog(self, titolo, messaggio, settings=self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def load_concluded_tournament_report(self, filepath):
        """Visualizza i report e la classifica di un torneo concluso nell'area centrale."""
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
            t_name = data.get("name", _("Torneo Concluso"))

            self.main_text.Clear()
            report = _("Torneo Concluso: {}\n").format(t_name)
            report += _("Data Inizio: {start} | Fine: {end}\n").format(
                start=data.get("start_date", _("N/D")),
                end=data.get("end_date", _("N/D")),
            )

            # Aggiungi classifica finale se presente nel json
            report += _("Classifica Finale:\n")
            players = data.get("players", [])
            players_sorted = sorted(
                players, key=lambda p: p.get("points", 0.0), reverse=True
            )
            for idx, p in enumerate(players_sorted):
                p_name = f"{p.get('last_name', '')} {p.get('first_name', '')}".strip()
                report += _(" {rank:>2}. {name:<30} Punti: {pts:.1f}\n").format(
                    rank=idx + 1, name=p_name, pts=p.get("points", 0.0)
                )

            self.append_log(report)
            self.set_status(
                _("Visualizzazione report torneo concluso '{name}'.").format(
                    name=t_name
                )
            )
        except Exception as e:
            wx.MessageBox(
                _("Impossibile leggere il report: {}").format(e),
                _("Errore"),
                wx.ICON_ERROR,
            )

    def _nel_cestino(self, percorso):
        """Il cestino di Windows, con la finestra principale come proprietaria
        della domanda che Windows fa prima di cancellare per sempre un file
        che il cestino non puo' prendere, come nella finestra Copie di
        sicurezza: cosi' la domanda prende il fuoco, invece di restare
        nascosta. Su un disco senza cestino il file resta dov'e', e la
        risposta e' falso."""
        from GBUtils import nel_cestino

        return nel_cestino(percorso, finestra=self.GetHandle())

    def _file_correlati_del_torneo(self, filepath, data, t_name):
        """I file che vanno nel cestino insieme al file del torneo, e le
        cartelle che non si sono potute leggere: li elenca la conferma, e li
        manda nel cestino delete_tournament_completely.
        Sono i file che portano il nome intero del torneo, riconosciuti con
        file_del_torneo come dalla 10.3.4, nella cartella del file del torneo
        e nella sua cartella di salvataggio. Dalla 10.13.8 un json ci va solo
        se e' la copia dello stesso torneo nell'altra cartella, cioe' quella
        del torneo concluso nella cartella di lavoro esterna: stesso nome di
        file, stesso nome del torneo e stessa edizione. Ogni altro json e' un
        altro torneo, o un file del programma: l'edizione in corso accanto a
        quella conclusa, la copia che Esplora risorse chiama "- Copia", il
        torneo vero accanto a un file aperto con un altro nome, il database
        dei giocatori e le impostazioni per un torneo di nome Players db o
        Settings. Fino alla 10.13.7 sparivano insieme al torneo.
        La cartella di salvataggio si prende com'e', senza
        resolve_and_verify_save_path, che la crea se manca e ripiega sulla
        cartella del programma se manca la sua unita'. Per un torneo in
        archivio conta solo se e' una cartella esterna, come per la
        finalizzazione: altrimenti i suoi report sono gia' in archivio, e
        quelli con lo stesso nome accanto al programma sono di un'altra
        edizione. Una cartella scritta con maiuscole diverse si legge una
        volta sola."""
        from copie_di_sicurezza import stessa_edizione
        from finalizzazione import cartella_di_lavoro_esterna
        from tournament import sanitize_filename
        from utils import file_del_torneo

        def chiave(percorso):
            return os.path.normcase(os.path.abspath(percorso))

        cartella_del_file = os.path.dirname(os.path.abspath(filepath))
        cartelle = [cartella_del_file]
        custom_path = data.get("custom_save_path") or data.get("save_path")
        in_archivio = chiave(filepath).startswith(
            chiave(ARCHIVED_TOURNAMENTS_DIR) + os.sep
        )
        if (
            custom_path
            and os.path.isdir(custom_path)
            and (not in_archivio or cartella_di_lavoro_esterna(custom_path))
        ):
            cartelle.append(os.path.abspath(custom_path))

        sanitized_name = sanitize_filename(t_name)
        nome_del_json = f"Tornello - {sanitized_name}.json"
        correlati, illeggibili, lette = [], [], set()
        for cartella in cartelle:
            if chiave(cartella) in lette:
                continue
            lette.add(chiave(cartella))
            try:
                nomi = sorted(os.listdir(cartella))
            except OSError:
                illeggibili.append(cartella)
                continue
            for f_name in nomi:
                f_path = os.path.join(cartella, f_name)
                if not file_del_torneo(f_name, sanitized_name) or not os.path.isfile(
                    f_path
                ):
                    continue
                if f_name.lower().endswith(".json"):
                    if chiave(cartella) == chiave(cartella_del_file):
                        continue
                    if f_name != nome_del_json:
                        continue
                    try:
                        with open(f_path, encoding="utf-8") as f_in:
                            altro = json.load(f_in)
                    except (OSError, ValueError):
                        continue
                    if not (
                        isinstance(altro, dict)
                        and altro.get("name") == t_name
                        and stessa_edizione(data, altro)
                    ):
                        continue
                correlati.append(f_path)
        return correlati, illeggibili

    @staticmethod
    def _righe_per_cartella(percorsi):
        """I percorsi raggruppati per cartella: una riga con la cartella e
        una per ogni file, perche' sulla barra braille il nome di un file si
        legge meglio senza la cartella davanti."""
        gruppi = {}
        for percorso in percorsi:
            cartella = os.path.dirname(percorso)
            gruppi.setdefault(os.path.normcase(cartella), (cartella, []))[1].append(
                os.path.basename(percorso)
            )
        righe = []
        for cartella, nomi in gruppi.values():
            righe.append(_("Nella cartella {cartella}:").format(cartella=cartella))
            righe.extend(nomi)
        return righe

    def _righe_della_conferma_senza_file(self, t_type, t_name, correlati):
        """Le righe della conferma dell'eliminazione per il torneo aperto
        che non ha ancora il suo file sul disco, dalla proposta 3 del nono
        giro: la domanda, la frase che dice che il torneo si perde, e i file
        che vanno nel cestino, cioe' soltanto quelli che ci sono davvero,
        come i report che il torneo ha gia' scritto, cartella per
        cartella."""
        righe = [
            _("Vuoi eliminare il torneo {t_type} '{t_name}'?").format(
                t_type=t_type, t_name=t_name
            ),
            _(
                "Il suo file non c'è ancora: se lo elimini, il torneo e i suoi iscritti si perdono, e dal cestino non si possono recuperare."
            ),
        ]
        if len(correlati) == 1:
            righe.append(
                _(
                    "Nel cestino di Windows va un file che porta il suo nome intero, e dal cestino si può recuperare:"
                )
            )
        elif correlati:
            righe.append(
                _(
                    "Nel cestino di Windows vanno {count} file che portano il suo nome intero, e dal cestino si possono recuperare:"
                ).format(count=len(correlati))
            )
        else:
            righe.append(_("Nel cestino di Windows non va nessun file."))
        righe.extend(self._righe_per_cartella(correlati))
        return righe

    def delete_tournament_completely(self, item, filepath):
        """Manda nel cestino di Windows un torneo (attivo, concluso o in
        preparazione) e i suoi file correlati, quelli di
        _file_correlati_del_torneo, che la conferma elenca cartella per
        cartella. Fino alla 10.13.7 li cancellava per sempre con os.remove, e
        si recuperavano solo da GitHub; dalla 10.13.8 passano da _nel_cestino,
        e un file che il cestino non prende resta dov'e', senza ripiegare su
        os.remove (decisione di Gabriele, avvertenza della issue 55). Il file
        del torneo va per primo: se non va nel cestino non si tocca
        nient'altro, e il torneo resta intero; se ci va, il torneo esce subito
        dall'albero e dalla memoria, e un file correlato rimasto fuori, o una
        cartella che non si legge, li nomina il messaggio finale, con il suono
        dell'errore. Un errore a meta' dice anche che il file del torneo e'
        gia' nel cestino. Dalla proposta 3 del nono giro il torneo aperto che
        non ha ancora il suo file sul disco si prende dalla memoria: con Si'
        alla conferma, che lo dice, esce dalla memoria e dall'albero, e nel
        cestino vanno soltanto i suoi file correlati. Dalla 10.19.30 il file
        di un torneo che manca, o che non si legge, lo dice il messaggio
        Torneo non eliminato, con il suono dell'errore, e dalla 10.19.36
        anche il file che non ha la forma di un torneo, per esempio una
        lista."""
        from utils import play_sound

        t_label = self.tree_ctrl.GetItemText(item)

        # Determina la categoria del torneo per un messaggio di conferma dettagliato
        parent = self.tree_ctrl.GetItemParent(item)
        parent_data = self.tree_ctrl.GetItemData(parent) if parent else None

        is_closed = "closed tournaments" in filepath.lower() or (
            parent_data and parent_data.get("action") == "category_closed"
        )
        is_prep = parent_data and parent_data.get("action") == "category_prep"

        if is_closed:
            t_type = _("concluso")
        elif is_prep:
            t_type = _("in preparazione")
        else:
            t_type = _("attivo")

        # Il torneo aperto che non ha ancora il suo file sul disco, come il
        # torneo nuovo che non si e' salvato, aperto dalla memoria dalla
        # 10.19.20, si prende dalla memoria, e la conferma lo dice: il torneo
        # non va nel cestino, ma si perde, e nel cestino vanno soltanto i
        # file che ci sono davvero. Fino alla proposta 3 del nono giro la
        # lettura del file, che non c'era, dava il messaggio Impossibile
        # leggere il file del torneo, con il testo intero dell'errore e senza
        # suono, e il torneo restava aperto, senza modo di toglierlo
        # dall'albero.
        senza_file = self._e_il_torneo_aperto(filepath) and not os.path.exists(filepath)
        if senza_file:
            data = self.current_tournament
        else:
            try:
                # Dalla 10.19.36 un file che non ha la forma di un torneo, per
                # esempio una lista, e' un file che non si legge, come per
                # l'albero: fino alla 10.19.35 CANC si fermava con un errore
                # che la finestra non diceva.
                data = _dati_del_file_di_un_torneo(filepath)
            except Exception as e:
                # Dalla 10.19.30 il file di un torneo che non e' quello
                # aperto, che manca, per esempio sparito dopo che l'albero
                # l'aveva elencato, o che non si legge, lo dice il messaggio
                # Torneo non eliminato, nella finestra accessibile e con il
                # suono dell'errore, con il torneo, come lo dice la sua voce,
                # e il file, e del motivo la sola descrizione: la conferma
                # non esce, e nel cestino non va niente. Fino alla 10.19.29, e
                # gia' nella 10.0.0, era un wx.MessageBox senza suono,
                # Impossibile leggere il file del torneo, con il testo intero
                # dell'errore.
                play_sound("errore", self.current_tournament)
                self._dialogo_informativo(
                    _("Torneo non eliminato"),
                    _(
                        "Il torneo {nome} non si è potuto eliminare, perché il file {file} non si è potuto leggere: {errore}. Il torneo e i suoi file restano com'erano, e nel cestino di Windows non va niente."
                    ).format(
                        nome=t_label,
                        file=filepath,
                        errore=_descrizione_del_motivo(e),
                    ),
                )
                return

        t_name = data.get("name", t_label)
        if not t_name:
            t_name = t_label

        correlati, illeggibili = self._file_correlati_del_torneo(
            filepath, data, t_name
        )
        if len(illeggibili) == 1:
            frase_illeggibili = _(
                "Una cartella non si è potuta leggere, e i file del torneo che contiene restano dove sono:"
            )
        else:
            frase_illeggibili = _(
                "{count} cartelle non si sono potute leggere, e i file del torneo che contengono restano dove sono:"
            ).format(count=len(illeggibili))

        # La conferma elenca i file che vanno nel cestino, un nome per riga
        # sotto la sua cartella, da leggere con le frecce.
        if senza_file:
            righe = self._righe_della_conferma_senza_file(t_type, t_name, correlati)
        else:
            righe = [
                _("Vuoi mandare nel cestino di Windows il torneo {t_type} '{t_name}'?").format(
                    t_type=t_type, t_name=t_name
                )
            ]
            if correlati:
                righe.append(
                    _(
                        "Ci vanno {count} file, quello del torneo e quelli che portano il suo nome intero, e dal cestino si possono recuperare:"
                    ).format(count=len(correlati) + 1)
                )
            else:
                righe.append(
                    _("Ci va il file del torneo, e dal cestino si può recuperare:")
                )
            righe.extend(
                self._righe_per_cartella([os.path.abspath(filepath), *correlati])
            )
        if illeggibili:
            righe.append(frase_illeggibili)
            righe.extend(illeggibili)
        dlg = AccessibleMsgDialog(
            self, _("Conferma Eliminazione Torneo"), "\n".join(righe), style=wx.YES_NO
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()
        if conferma != wx.ID_YES:
            return
        torneo_nel_cestino = False
        try:
            # 1. Il file JSON del torneo, per primo. Se il cestino non lo
            # prende, per esempio su un disco senza cestino, il torneo resta
            # com'e', report compresi, e non si cancella niente per sempre.
            if os.path.exists(filepath) and not self._nel_cestino(filepath):
                play_sound("errore", self.current_tournament)
                err_msg = _(
                    "Il file del torneo {path} non è andato nel cestino, e il torneo '{t_name}' resta com'è, con tutti i suoi file. Succede su un disco senza cestino, per esempio una cartella di rete, con un file tenuto bloccato da un altro programma, oppure se hai risposto No alla domanda di Windows di cancellarlo per sempre."
                ).format(t_name=t_name, path=filepath)
                self.set_status(err_msg)
                self._dialogo_informativo(_("Eliminazione non riuscita"), err_msg)
                return
            # Un torneo senza il suo file non ha niente da mandare nel
            # cestino: un errore a meta' non dice che il file ci e' gia'.
            torneo_nel_cestino = not senza_file

            # 2. Il torneo non c'e' piu': esce subito dall'albero e, se era
            # quello aperto, dalla memoria, prima dei file correlati. Cosi' un
            # errore che arrivasse dopo non lo lascerebbe aperto, a rinascere
            # nella cartella del programma al primo salvataggio. Il cursore
            # passa da solo a un'altra voce, che non carica il suo torneo:
            # fino alla 10.13.9 al posto di quello eliminato se ne apriva un
            # altro, senza avviso.
            with self._albero_senza_caricamenti():
                self.tree_ctrl.Delete(item)
            if self._e_il_torneo_aperto(filepath):
                self._nessun_torneo_aperto()
                self.show_intro_message()
            # L'albero si ridisegna, con il cursore sulla voce dove l'ha
            # portato la cancellazione, senza caricare niente: fino alla
            # 10.13.9 restavano la voce Avvio torneo del torneo eliminato,
            # che con INVIO dava un errore, e il conteggio vecchio della sua
            # categoria.
            self.populate_tree()

            # 3. I file correlati vanno nel cestino uno per uno: quelli che non
            # ci vanno restano dove sono, e il messaggio finale li nomina.
            deleted_count = 0
            non_andati = []
            for f_path in correlati:
                if not os.path.isfile(f_path):
                    continue
                if self._nel_cestino(f_path):
                    deleted_count += 1
                else:
                    non_andati.append(f_path)

            if senza_file:
                # Il torneo senza il suo file e' uscito dalla memoria, e nel
                # cestino ci sono andati soltanto i suoi file correlati.
                info_msg = _(
                    "Torneo '{t_name}' eliminato: il suo file non c'era ancora."
                ).format(t_name=t_name)
                if deleted_count == 1:
                    info_msg += " " + _("Un file correlato è andato nel cestino di Windows.")
                elif deleted_count:
                    info_msg += " " + _(
                        "{deleted_count} file correlati sono andati nel cestino di Windows."
                    ).format(deleted_count=deleted_count)
            elif deleted_count == 0:
                info_msg = _(
                    "Torneo '{t_name}' mandato nel cestino di Windows."
                ).format(t_name=t_name)
            elif deleted_count == 1:
                info_msg = _(
                    "Torneo '{t_name}' mandato nel cestino di Windows, con un file correlato."
                ).format(t_name=t_name)
            else:
                info_msg = _(
                    "Torneo '{t_name}' mandato nel cestino di Windows, con {deleted_count} file correlati."
                ).format(t_name=t_name, deleted_count=deleted_count)
            righe_finali = [info_msg]
            stato = [info_msg]
            if non_andati:
                if len(non_andati) == 1:
                    frase = _(
                        "Un file correlato non è andato nel cestino, e resta dov'è:"
                    )
                else:
                    frase = _(
                        "{count} file correlati non sono andati nel cestino, e restano dove sono:"
                    ).format(count=len(non_andati))
                righe_finali += [frase, *non_andati]
                stato.append(f"{frase} {', '.join(non_andati)}")
            if illeggibili:
                righe_finali += [frase_illeggibili, *illeggibili]
                stato.append(f"{frase_illeggibili} {', '.join(illeggibili)}")
            if len(righe_finali) == 1:
                play_sound("cancellato", self.current_tournament)
                self.set_status(info_msg)
                return
            # Qualcosa e' rimasto fuori: il suono dell'errore, e non quello del
            # successo pieno, poi una finestra con un percorso per riga.
            play_sound("errore", self.current_tournament)
            self.set_status(" ".join(stato))
            testo = "\n".join(righe_finali)
            self._dialogo_informativo(_("File rimasti fuori dal cestino"), testo)
        except Exception as e:
            play_sound("errore", self.current_tournament)
            err_msg = _("Errore durante l'eliminazione del torneo: {}").format(e)
            if torneo_nel_cestino:
                err_msg += " " + _(
                    "Il file del torneo {path} è già nel cestino di Windows, e da lì si può recuperare."
                ).format(path=filepath)
            self.set_status(err_msg)
            self._dialogo_informativo(_("Eliminazione non riuscita"), err_msg)

    def on_canc(self, event):
        """CANC e la voce Elimina o annulla la voce scelta del menu File, che
        dalla 10.19.0 sono la stessa cosa: agiscono sulla voce scelta
        nell'albero, con _canc_sulla_voce. Dalla revisione della 10.14.0
        alla 10.18.1 la voce del menu, che si chiamava Elimina Torneo
        Attivo, aveva un gestore suo, che eliminava soltanto il torneo o
        toglieva il giocatore, e sulle altre voci diceva di scegliere prima
        un torneo."""
        item = self.tree_ctrl.GetSelection()
        data = self.tree_ctrl.GetItemData(item) if item and item.IsOk() else None
        self._canc_sulla_voce(item, data)

    def _canc_sulla_voce(self, item, data):
        """CANC sulla voce scelta nell'albero. Sul torneo lo elimina, sul
        giocatore lo toglie o ne propone il ritiro, come prima, tranne che in
        un torneo concluso, dalla 10.19.0; dalla
        10.14.0, sulla partita, decide _canc_sulla_partita, e dalla 10.19.0,
        sul turno, _canc_sul_turno. Sulle altre voci suona l'errore, e dalla
        10.19.0 un messaggio di una riga dice su quali voci CANC lavora:
        dalla 10.14.0 alla 10.18.1 si sentiva soltanto l'errore, e fino alla
        10.13.62 il messaggio diceva di scegliere un torneo, che non
        c'entrava con quello che si voleva fare."""
        dati = data if isinstance(data, dict) else {}
        azione = dati.get("action")
        if self._canc_sulla_voce_delle_squadre(dati):
            return
        if azione == "show_player_detail":
            self.delete_player_from_tournament(item, dati.get("player"))
            return
        if azione in ("select_tournament", "load_concluded") and dati.get("filepath"):
            self.delete_tournament_completely(item, dati["filepath"])
            return
        if azione == "activate_match":
            self._canc_sulla_partita(dati)
            return
        if azione == "show_round_report":
            self._canc_sul_turno(dati)
            return
        self._canc_non_lavora_qui(
            _("CANC lavora sulle voci di tornei, squadre, giocatori, turni, incontri e scacchiere.")
            if e_a_squadre(self.current_tournament)
            else _("CANC lavora sulle voci di tornei, giocatori, turni, partite giocate e partite programmate.")
        )

    def _canc_non_lavora_qui(self, messaggio, titolo=None):
        """Il suono dell'errore e un messaggio che dice perche' CANC non fa
        niente sulla voce scelta, dalla 10.19.0."""
        from utils import play_sound

        play_sound("errore", self.current_tournament)
        self._dialogo_informativo(titolo or _("Elimina o annulla"), messaggio)

    def _canc_sul_torneo_concluso(self, frase):
        """Il messaggio Torneo concluso di CANC sui turni e sui giocatori di
        un torneo concluso, dalla 10.19.0: frase dice che cosa CANC non fa, e
        il messaggio aggiunge come si riapre il torneo."""
        self._canc_non_lavora_qui(
            " ".join(
                [
                    frase,
                    _(
                        "Un torneo finalizzato si riapre dalla finestra Copie di sicurezza del menu File, ripristinando la sua copia di prima della finalizzazione."
                    ),
                ]
            ),
            _("Torneo concluso"),
        )

    def _canc_sul_turno(self, dati):
        """CANC sulla voce di un turno, dalla 10.19.0: la Time Machine. Sul
        turno corrente, l'ultimo abbinato, anche quando ha tutti i risultati
        e sta fra i Completati, fa quello che fa Ctrl+Z, con la stessa
        domanda. Su un turno di prima torna a quel turno, che ridiventa il
        turno corrente con i suoi risultati, togliendo tutti i turni dopo,
        come tanti Ctrl+Z quanti sono quei turni. Il cursore dell'albero va
        sul turno che torna corrente. Su un torneo concluso, dove Ctrl+Z e'
        spento, e su un turno che non e' del torneo aperto suona l'errore, e
        un messaggio dice perche'. Dalla 10.19.44 un turno del torneo aperto
        che nel torneo non c'e' piu' lo dice il messaggio Turno non trovato,
        e l'albero si ridisegna. In un girone all'italiana la Time Machine
        non c'entra: CANC toglie i risultati del turno, e il turno resta
        (issue 92)."""
        numero = dati.get("round")
        turni = [r.get("round") for r in (self.current_tournament or {}).get("rounds", [])]
        if not self._e_il_torneo_aperto(dati.get("filepath")):
            self._canc_non_lavora_qui(
                _(
                    "Il turno {round} non è del torneo aperto: spostati prima sul suo torneo, nell'albero, poi ripeti l'operazione."
                ).format(round=numero),
                _("Torneo non aperto"),
            )
            return
        if numero not in turni:
            # Dalla 10.19.44 (decisione di Gabriele del 7 novembre 2026) il
            # turno che nel torneo aperto non c'e' piu', per esempio perche'
            # le frecce hanno aperto il torneo dal suo file, cambiato dopo
            # che l'albero lo aveva letto, lo dice il messaggio Turno non
            # trovato, con il suono dell'errore, come la partita della
            # 10.19.38, e l'albero si ridisegna, con il cursore sulla voce del
            # torneo. Fino alla 10.19.43, e gia' dalla 10.19.0, usciva il
            # messaggio Torneo non aperto, che diceva di spostarsi sul suo
            # torneo, anche se era proprio quello aperto; l'albero non si
            # ridisegnava, e ogni CANC lo ripeteva.
            self._voce_che_non_c_e_piu(
                _("Turno non trovato"),
                _(
                    "Il turno {round} non è più nel torneo {nome}: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo resta com'era, e l'albero adesso mostra i suoi turni aggiornati."
                ).format(round=numero, nome=self.current_tournament.get("name", ""), file=self.active_filename),
                {"action": "select_tournament", "filepath": self.active_filename},
            )
            return
        girone = e_un_girone(self.current_tournament)
        if self.current_tournament.get("concluded"):
            frase = (
                _("Il torneo {name} è concluso, e i risultati dei suoi turni non si tolgono più.")
                if girone
                else _("Il torneo {name} è concluso, e la Time Machine non toglie i turni di un torneo finalizzato.")
            )
            self._canc_sul_torneo_concluso(frase.format(name=self.current_tournament.get("name", "")))
            return
        if girone:
            self._togli_i_risultati_del_turno(numero)
            return
        ultimo = max(turni)
        self._time_machine(numero if numero < ultimo else ultimo - 1, cursore_sul_turno=True)

    def _togli_i_risultati_del_turno(self, numero):
        """CANC sulla voce di un turno di un girone all'italiana, dalla
        10.26.0 (issue 92, decisione di Gabriele del 22 dicembre 2026): dopo
        una domanda con No predefinito, e una copia di sicurezza, toglie tutti
        i risultati del turno, come tanti CANC sulle sue partite. Il
        calendario non cambia, e gli altri turni nemmeno. I risultati che CANC
        non toglie, per motivo_per_tenere_il_risultato, restano, e la domanda
        lo dice."""
        from tournament import cancella_risultato, e_un_riposo, motivo_per_tenere_il_risultato
        from utils import play_sound

        torneo = self.current_tournament
        if e_a_squadre(torneo):
            self._togli_i_risultati_del_turno_a_squadre(numero)
            return
        turno = next(r for r in torneo["rounds"] if r.get("round") == numero)
        con_risultato = [m for m in turno.get("matches", []) if m.get("result") is not None and not e_un_riposo(m)]
        da_togliere = [m for m in con_risultato if motivo_per_tenere_il_risultato(torneo, numero, m) is None]
        restano = len(con_risultato) - len(da_togliere)
        if not da_togliere:
            self._canc_non_lavora_qui(
                _("I risultati del turno {round} sono soltanto di partite con un giocatore ritirato, e CANC non li toglie.").format(round=numero)
                if restano
                else _("Il turno {round} non ha risultati da togliere. Il calendario di un girone non si tocca: i suoi turni restano tutti.").format(
                    round=numero
                )
            )
            return
        parti = [
            _(
                "Vuoi togliere tutti i risultati del turno {round} del torneo {name}? Risultati da togliere: {count}. Le partite tornano fra quelle da giocare, con la loro programmazione e il loro PGN, e i punti vengono ricalcolati. Gli altri turni restano come sono."
            ).format(round=numero, name=torneo.get("name", _("Torneo Sconosciuto")), count=len(da_togliere))
        ]
        if restano:
            parti.append(_("Restano i risultati delle partite con un giocatore ritirato: {count}.").format(count=restano))
        parti.append(_("Prima Tornello fa una copia di sicurezza."))
        parti.append(_("Il pulsante predefinito è No."))
        dlg = AccessibleMsgDialog(
            self,
            _("Risultati del turno {round}").format(round=numero),
            "\n\n".join(parti),
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()
        if conferma != wx.ID_YES or not self._copia_prima_di_togliere("pre_risultati_tolti"):
            return

        completi = self._turni_completi()
        for partita in da_togliere:
            cancella_risultato(torneo, numero, partita)
        salvato = self._save_state()
        self._tree_restore_target = {"action": "show_round_report", "filepath": self.active_filename, "round": numero}
        self.populate_tree()
        self.show_single_round_report_verbose(numero)
        self.set_status(_("Risultati tolti dal turno {round}: {count}.").format(round=numero, count=len(da_togliere)))
        play_sound("cancellato", torneo)
        self._dettagli_dei_turni_riaperti(completi, salvato)

    def _copia_prima_di_togliere(self, momento):
        """La copia di sicurezza del torneo aperto prima che un girone perda
        dei risultati. Vero se e' riuscita: la domanda l'ha promessa, e senza
        non si toglie niente. La copia e' quella del file: se le ultime
        modifiche sono soltanto in memoria, prima si riprova a salvarle."""
        from utils import create_backup, play_sound

        salvato = not self._ha_modifiche_soltanto_in_memoria() or self._save_state()
        if salvato and create_backup(self.active_filename, momento):
            return True
        play_sound("errore", self.current_tournament)
        self._dialogo_informativo(
            _("Copia di sicurezza non riuscita"),
            _("La copia di sicurezza del torneo {name} non è riuscita, e niente è cambiato: i risultati restano tutti. Controlla lo spazio sul disco e riprova.").format(
                name=self.current_tournament.get("name", "")
            ),
        )
        return False

    def _turni_completi(self):
        """I numeri dei turni completi del torneo aperto."""
        return {r.get("round") for r in self.current_tournament.get("rounds", []) if turno_completo(r)}

    def _dettagli_dei_turni_riaperti(self, completi_prima, salvato):
        """I file dei dettagli di un girone dopo dei risultati tolti. In uno
        svizzero non fa niente. Si allineano soltanto a torneo salvato:
        riaperto dal file di prima, il turno sarebbe completo senza i suoi
        dettagli. Se il salvataggio non e' riuscito aspettano il primo che
        riesce, in _save_state. completi_prima sono i turni che lo erano
        prima di togliere."""
        if not e_un_girone(self.current_tournament):
            return
        self._turni_riaperti = (self._turni_riaperti or set()) | (completi_prima - self._turni_completi())
        if salvato:
            self._allinea_i_turni_riaperti()

    def _allinea_i_turni_riaperti(self):
        """I file dei dettagli dei turni non piu' completi vanno nel cestino,
        e negli altri tornano giusti i punti. Un file che il cestino non
        prende lo si dice."""
        from reports import allinea_i_dettagli_dei_turni
        from tournament import messaggio_dei_dettagli_rimasti
        from utils import play_sound

        riaperti = self._turni_riaperti - self._turni_completi()
        self._turni_riaperti = None
        rimasti = allinea_i_dettagli_dei_turni(self.current_tournament, self._nel_cestino, riaperti)
        if rimasti:
            play_sound("errore", self.current_tournament)
            self._dialogo_informativo(*messaggio_dei_dettagli_rimasti(rimasti, self.current_tournament))

    def _partita_della_voce(self, dati):
        """La partita e il turno di una voce dell'albero, presi dal torneo
        aperto e non dai dati della voce, che possono essere di un albero
        disegnato prima. None e None se la voce non e' del torneo aperto, o
        la partita non c'e' piu'."""
        if not self.current_tournament or not self._e_il_torneo_aperto(dati.get("filepath")):
            return None, None
        numero = dati.get("round")
        id_partita = (dati.get("match") or {}).get("id")
        for turno in self.current_tournament.get("rounds", []):
            if turno.get("round") != numero:
                continue
            for partita in turno.get("matches", []):
                if partita.get("id") == id_partita:
                    return partita, turno
        return None, None

    def _nome_del_giocatore(self, player_id):
        giocatore = self.current_tournament.get("players_dict", {}).get(player_id, {})
        return f"{giocatore.get('last_name', '')} {giocatore.get('first_name', '')}".strip()

    def _canc_sulla_partita(self, dati):
        """CANC su una partita dell'albero, dalla 10.14.0 (issue 71): una
        partita giocata, o il riposo, passa da _cancella_risultato, che dice
        anche perche' un risultato resta. Dalla 10.15.0 una partita da
        giocare programmata perde la programmazione, dopo una domanda (issue
        58). Su una partita da giocare non programmata suona l'errore, e
        dalla 10.19.0 un messaggio dice che non c'e' niente da togliere; lo
        stesso per una partita di un torneo che non e' quello aperto. Dalla
        10.19.38 una partita che nel torneo aperto non c'e' piu' lo dice il
        messaggio Partita non cambiata, e l'albero si ridisegna."""
        from tournament import e_un_riposo

        partita, turno = self._partita_della_voce(dati)
        if partita is None:
            if not self._e_il_torneo_aperto(dati.get("filepath")):
                self._canc_non_lavora_qui(
                    _(
                        "La partita non è del torneo aperto: spostati prima sul suo torneo, nell'albero, poi ripeti l'operazione."
                    ),
                    _("Torneo non aperto"),
                )
                return
            # Dalla 10.19.38 (decisione di Gabriele del 7 novembre 2026) la
            # partita che nel torneo aperto non c'e' piu', per esempio perche'
            # le frecce hanno aperto il torneo dal suo file, cambiato dopo
            # che l'albero lo aveva letto, lo dice il messaggio Partita non
            # cambiata, con il suono dell'errore, e l'albero si ridisegna, con
            # il cursore sul turno della partita. Fino alla 10.19.37, e gia'
            # dalla 10.14.0, si sentiva soltanto il suono dell'errore.
            self._voce_che_non_c_e_piu(
                _("Partita non cambiata"),
                _(
                    "La partita della scacchiera {board} del turno {round} non è più nel torneo {nome}: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo resta com'era, e l'albero adesso mostra le sue partite aggiornate."
                ).format(
                    board=dati.get("board_num"),
                    round=dati.get("round"),
                    nome=self.current_tournament.get("name", ""),
                    file=self.active_filename,
                ),
                {"action": "show_round_report", "filepath": self.active_filename, "round": dati.get("round")},
            )
            return
        if partita.get("result") is not None or e_un_riposo(partita):
            self._cancella_risultato(partita, turno)
            return
        if partita.get("is_scheduled") and partita.get("schedule_info"):
            self._togli_programmazione_dall_albero(partita, turno)
            return
        self._canc_non_lavora_qui(
            _("La partita è da giocare e non è programmata: CANC non ha niente da togliere.")
        )

    def _togli_programmazione_dall_albero(self, partita, turno):
        """CANC su una partita da giocare programmata, dalla 10.15.0 (issue
        58): la stessa domanda del pulsante Togli programmazione, con No
        predefinito, poi la programmazione tolta, con il cursore che resta
        sulla partita."""
        from gui.dialogs.result_dialog import domanda_togli_programmazione

        numero = turno.get("round")
        scacchiera = self.get_board_num(partita, numero)
        dlg = AccessibleMsgDialog(
            self,
            _("Togli programmazione"),
            domanda_togli_programmazione(
                scacchiera,
                self._nome_del_giocatore(partita.get("white_player_id")),
                self._nome_del_giocatore(partita.get("black_player_id")),
                partita.get("schedule_info"),
            ),
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()
        if conferma != wx.ID_YES:
            return
        self._registra_programmazione_tolta(partita, numero, scacchiera)
        self._tree_restore_target = {
            "action": "activate_match",
            "filepath": self.active_filename,
            "match": partita,
            "round": numero,
            "board_num": scacchiera,
        }
        self.populate_tree()
        self.show_match_detail_verbose(partita, numero, scacchiera)

    def _registra_programmazione_tolta(self, partita, numero, scacchiera):
        """Toglie la programmazione con togli_programmazione di
        tournament.py, salva, lo dice nella barra di stato e suona il suono
        della programmazione tolta, dalla 10.15.0
        (issue 58). L'albero lo ridisegna chi la chiama."""
        from tournament import togli_programmazione
        from utils import play_sound

        togli_programmazione(partita)
        self._save_state()
        self.set_status(
            _("Programmazione tolta: la scacchiera {board} del turno {round} resta da giocare, senza giorno e ora.").format(board=scacchiera, round=numero)
        )
        play_sound("pianifica_rimuovi", self.current_tournament)

    def _cancella_risultato(self, partita, turno):
        """Riporta fra quelle da giocare una partita giocata del turno
        corrente, o di qualunque turno in un girone all'italiana, dalla
        10.14.0 (issue 71), dopo una domanda con No predefinito che nomina i due giocatori e il
        risultato. Lo fa cancella_risultato di tournament.py; qui il
        salvataggio, l'albero, l'area centrale, la barra di stato e il suono
        della cancellazione. Un risultato che resta,
        per i motivi di motivo_per_tenere_il_risultato, fa suonare l'errore e
        un messaggio dice perche' e che cosa fare."""
        from tournament import cancella_risultato, motivo_per_tenere_il_risultato
        from utils import format_date_locale, play_sound

        numero = turno.get("round")
        scacchiera = self.get_board_num(partita, numero)
        motivo = motivo_per_tenere_il_risultato(self.current_tournament, numero, partita)
        if motivo:
            play_sound("errore", self.current_tournament)
            titolo, messaggio = self._perche_il_risultato_resta(motivo, partita, numero, scacchiera)
            self._dialogo_informativo(titolo, messaggio)
            return

        bianco = self._nome_del_giocatore(partita.get("white_player_id"))
        nero = self._nome_del_giocatore(partita.get("black_player_id"))
        parti = [
            _(
                "Vuoi cancellare il risultato {result} della scacchiera {board} del turno {round}, {white} contro {black}? La partita torna fra quelle da giocare, e i punti dei due giocatori vengono ricalcolati."
            ).format(result=partita.get("result"), board=scacchiera, round=numero, white=bianco, black=nero)
        ]
        programmazione = partita.get("schedule_info") or {}
        if programmazione.get("date"):
            parti.append(
                _("Torna fra le programmate, con la programmazione di prima: {date} alle {time}.").format(
                    date=format_date_locale(programmazione.get("date")), time=programmazione.get("time")
                )
            )
        if partita.get("pgn"):
            parti.append(_("Il PGN resta con la partita, con il risultato in sospeso, e lo ritrovi quando apri di nuovo la sua finestra del risultato."))
        if e_a_squadre(self.current_tournament):
            parti.append(_("L'incontro torna da finire, e i suoi punti squadra non contano finché non ha tutti i risultati."))
        parti.append(_("Il pulsante predefinito è No."))
        dlg = AccessibleMsgDialog(
            self,
            _("Cancellazione del risultato"),
            "\n\n".join(parti),
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        conferma = dlg.ShowModal()
        dlg.Destroy()
        if conferma != wx.ID_YES:
            return

        completi = self._turni_completi()
        cancella_risultato(self.current_tournament, numero, partita)
        salvato = self._save_state()
        self._tree_restore_target = {
            "action": "activate_match",
            "filepath": self.active_filename,
            "match": partita,
            "round": numero,
            "board_num": scacchiera,
        }
        self.populate_tree()
        self.show_match_detail_verbose(partita, numero, scacchiera)
        self.set_status(
            _("Risultato cancellato: la scacchiera {board} del turno {round} torna fra le partite da giocare.").format(board=scacchiera, round=numero)
        )
        play_sound("cancellato", self.current_tournament)
        self._dettagli_dei_turni_riaperti(completi, salvato)

    def _perche_il_risultato_resta(self, motivo, partita, numero, scacchiera):
        """Titolo e testo del messaggio che spiega perche' CANC non riporta
        la partita fra quelle da giocare, per i motivi di
        motivo_per_tenere_il_risultato."""
        if motivo == "torneo_concluso":
            return _("Torneo concluso"), _(
                "Il torneo {name} è concluso, e i risultati delle sue partite non si cancellano più. Un torneo finalizzato si riapre dalla finestra Copie di sicurezza del menu File, ripristinando la sua copia di prima della finalizzazione."
            ).format(name=self.current_tournament.get("name", ""))
        delle_squadre = self._perche_la_scacchiera_resta(motivo, partita, numero) if e_a_squadre(self.current_tournament) else None
        if delle_squadre:
            return delle_squadre
        if motivo == "riposo" and e_un_girone(self.current_tournament):
            return _("Riposo"), _(
                "Il riposo di {name} nel turno {round} non è un risultato da cancellare: viene dal calendario del girone. I suoi punti ci sono quando il turno è completo."
            ).format(name=self._nome_del_giocatore(partita.get("white_player_id")), round=numero)
        if motivo == "riposo":
            return _("Riposo"), _(
                "Il riposo di {name} nel turno {round} non è un risultato da cancellare: lo ha assegnato l'abbinamento, insieme ai suoi punti, e resta finché resta il turno. La Time Machine (Ctrl+Z) toglie il turno intero, con i suoi abbinamenti."
            ).format(name=self._nome_del_giocatore(partita.get("white_player_id")), round=numero)
        if motivo == "turno_chiuso":
            # Dalla 10.19.0 il messaggio dice anche la strada di CANC sulla
            # voce del turno, che riapre il turno in una volta sola.
            return _("Turno chiuso"), _(
                "Il risultato della scacchiera {board} del turno {round} non si cancella: dopo quel turno è già stato abbinato il turno {next}, e i risultati del turno {round} ne hanno deciso gli abbinamenti. Per riaprire il turno {round} c'è la Time Machine: CANC sulla voce Turno {round}, fra i Completati, toglie in una volta sola tutti i turni che vengono dopo, e il turno {round} torna il turno corrente con i suoi risultati; Ctrl+Z invece toglie l'ultimo turno abbinato, uno alla volta. Poi CANC su questa partita la riporta fra quelle da giocare."
            ).format(board=scacchiera, round=numero, next=numero + 1)
        if motivo == "ritirato" and e_un_girone(self.current_tournament):
            ritirato = next(
                chi
                for chi in (partita.get("white_player_id"), partita.get("black_player_id"))
                if self.current_tournament.get("players_dict", {}).get(chi, {}).get("withdrawn")
            )
            return _("Giocatore ritirato"), _(
                "Il risultato della scacchiera {board} del turno {round} non si cancella, perché {name} è ritirato dal torneo. Per correggerlo annulla prima il ritiro, con CANC sul suo nome fra gli iscritti; poi, se serve, ritiralo di nuovo."
            ).format(board=scacchiera, round=numero, name=self._nome_del_giocatore(ritirato))
        if motivo == "ritirato":
            ritirati = [
                self._nome_del_giocatore(chi)
                for chi in (partita.get("white_player_id"), partita.get("black_player_id"))
                if self.current_tournament.get("players_dict", {}).get(chi, {}).get("withdrawn")
            ]
            if len(ritirati) == 1:
                premessa = _(
                    "Il risultato della scacchiera {board} non si cancella: {name} si è ritirato dal torneo con questa partita, e senza il risultato il suo ritiro resterebbe senza il turno da cui vale."
                ).format(board=scacchiera, name=ritirati[0])
            else:
                premessa = _(
                    "Il risultato della scacchiera {board} non si cancella: {white} e {black} si sono ritirati dal torneo con questa partita, e senza il risultato il loro ritiro resterebbe senza il turno da cui vale."
                ).format(board=scacchiera, white=ritirati[0], black=ritirati[1])
            return _("Giocatore ritirato"), premessa + "\n\n" + _(
                "Finché il turno ha partite da giocare, il risultato si cambia aprendo la partita con INVIO e scegliendone un altro. Altrimenti c'è la Time Machine (Ctrl+Z), che toglie il turno corrente con i suoi abbinamenti e annulla anche il ritiro."
            )
        return _("Risultato"), _("La partita non ha un risultato da cancellare.")

    def start_new_tournament_wizard(self):
        """Inizia il flusso guidato di inserimento dati nell'albero per il Nuovo Torneo."""
        from datetime import datetime

        from config import DATE_FORMAT_ISO
        from utils import fine_proposta, play_sound

        # Il torneo nuovo prende il posto di quello aperto: dalla 10.19.21,
        # se quello ha le ultime modifiche soltanto in memoria e alla domanda
        # di _si_puo_lasciare_il_torneo si risponde No, la procedura guidata
        # non parte.
        if not self._si_puo_lasciare_il_torneo():
            return
        oggi_str = datetime.now().strftime(DATE_FORMAT_ISO)

        self.creation_mode = True
        self.last_activated_field = None
        self.creation_data = {
            "name": "",
            "tournament_type": SVIZZERO,
            "team_settings": None,
            "site": "Online",
            "start_date": oggi_str,
            "end_date": fine_proposta(oggi_str),
            "rounds": 5,
            "time_control": "60+0",
            # La cartella del programma, non quella da cui e' stato avviato:
            # con os.path.abspath(".") un torneo creato lanciando Tornello da
            # un'altra cartella finiva li', lontano da tutti gli altri.
            "save_path": _cartella_predefinita_tornei(),
            "chief_arbiter": "N/D",
            "deputy_chief_arbiters": "",
            "federation_code": "ITA",
            "color_board1": "white1",
            "bye_value": 0.5,
        }
        self.update_menu_states()
        # Dalla 10.13.62 un suono suo, e non piu' la campanella (issue 57).
        play_sound("nuovo_torneo")
        self.populate_new_tournament_wizard_tree()

    def _arbitro_della_procedura(self):
        """L'arbitro capo del torneo nuovo come lo dice l'albero: Non
        impostato se il campo e' vuoto, e N/D, che e' il valore di partenza,
        nella lingua in uso."""
        arbitro = self.creation_data["chief_arbiter"]
        return o_nd(arbitro) if arbitro else _("Non impostato")

    def populate_new_tournament_wizard_tree(self):
        self.tree_ctrl.DeleteAllItems()
        self.tree_root = self.tree_ctrl.AddRoot(_("Nuovo Torneo"))

        # Voce Indietro per annullare
        back_item = self.tree_ctrl.AppendItem(self.tree_root, _("Indietro"))
        self.tree_ctrl.SetItemData(back_item, {"action": "wizard_back"})

        name_val = self.creation_data["name"] or _("Non impostato")
        site_val = self.creation_data["site"] or _("Non impostato")

        from utils import format_date_locale

        start_val = format_date_locale(self.creation_data["start_date"])
        end_val = format_date_locale(self.creation_data["end_date"])

        tc_val = self.creation_data["time_control"] or _("Non impostato")
        path_val = self.creation_data["save_path"]
        arb_val = self._arbitro_della_procedura()
        dep_val = self.creation_data["deputy_chief_arbiters"] or _("Non impostate")
        fed_val = self.creation_data["federation_code"] or "ITA"

        self.tree_name = self.tree_ctrl.AppendItem(
            self.tree_root, _("Nome torneo *: {}").format(name_val)
        )
        self.tree_ctrl.SetItemData(self.tree_name, {"field": "name"})

        self.tree_type = self.tree_ctrl.AppendItem(
            self.tree_root, _("Tipologia: {}").format(nome_della_tipologia(self.creation_data["tournament_type"]))
        )
        self.tree_ctrl.SetItemData(self.tree_type, {"field": "tournament_type"})
        self._metti_le_voci_delle_squadre()

        self.tree_site = self.tree_ctrl.AppendItem(
            self.tree_root, _("Luogo (Site): {}").format(site_val)
        )
        self.tree_ctrl.SetItemData(self.tree_site, {"field": "site"})

        self.tree_start = self.tree_ctrl.AppendItem(
            self.tree_root, _("Data inizio: {}").format(start_val)
        )
        self.tree_ctrl.SetItemData(self.tree_start, {"field": "start_date"})

        self.tree_end = self.tree_ctrl.AppendItem(
            self.tree_root, _("Data fine: {}").format(end_val)
        )
        self.tree_ctrl.SetItemData(self.tree_end, {"field": "end_date"})

        self.tree_rounds = self.tree_ctrl.AppendItem(
            self.tree_root, self._voce_dei_turni_nella_procedura()
        )
        self.tree_ctrl.SetItemData(self.tree_rounds, {"field": "rounds"})

        self.tree_tc = self.tree_ctrl.AppendItem(
            self.tree_root, _("Tempo riflessione: {}").format(tc_val)
        )
        self.tree_ctrl.SetItemData(self.tree_tc, {"field": "time_control"})

        self.tree_path = self.tree_ctrl.AppendItem(
            self.tree_root, _("Cartella di salvataggio: {}").format(path_val)
        )
        self.tree_ctrl.SetItemData(self.tree_path, {"field": "save_path"})

        self.tree_arb = self.tree_ctrl.AppendItem(
            self.tree_root, _("Arbitro Capo: {}").format(arb_val)
        )
        self.tree_ctrl.SetItemData(self.tree_arb, {"field": "chief_arbiter"})

        self.tree_dep = self.tree_ctrl.AppendItem(
            self.tree_root, _("Collaboratori / Vice Arbitri: {}").format(dep_val)
        )
        self.tree_ctrl.SetItemData(self.tree_dep, {"field": "deputy_chief_arbiters"})

        self.tree_fed = self.tree_ctrl.AppendItem(
            self.tree_root, _("Codice Federazione: {}").format(fed_val)
        )
        self.tree_ctrl.SetItemData(self.tree_fed, {"field": "federation_code"})

        # In un girone i colori li da' il sorteggio, e la voce non c'e'.
        in_un_girone = self.creation_data["tournament_type"] in GIRONI
        self.tree_col = None if in_un_girone else self._voce_del_colore_nella_procedura()

        self.tree_bye = self.tree_ctrl.AppendItem(
            self.tree_root, self._voce_del_bye(self.creation_data)
        )
        self.tree_ctrl.SetItemData(self.tree_bye, {"field": "bye_value"})

        # Verifica se i campi obbligatori sono validati per mostrare "Iscrizione Giocatori"
        if self.creation_data["name"] and self.creation_data["time_control"]:
            next_item = self.tree_ctrl.AppendItem(
                self.tree_root, self._voce_dell_iscrizione(self.creation_data)
            )
            self.tree_ctrl.SetItemData(next_item, {"action": "wizard_next"})

        if not (self.tree_ctrl.GetWindowStyleFlag() & wx.TR_HIDE_ROOT):
            self.tree_ctrl.Expand(self.tree_root)

        # Ripristina la selezione ed il focus sul campo modificato dopo 300 ms per lo screen reader
        if hasattr(self, "last_activated_field") and self.last_activated_field:
            target_item = self.find_tree_item_by_field(self.last_activated_field)
            if target_item:
                wx.CallLater(300, self._restore_tree_focus, target_item)
        else:
            if hasattr(self, "tree_name") and self.tree_name:
                wx.CallLater(300, self._restore_tree_focus, self.tree_name)

    def find_tree_item_by_field(self, field_name):
        field_map = {
            "name": getattr(self, "tree_name", None),
            "tournament_type": getattr(self, "tree_type", None),
            "site": getattr(self, "tree_site", None),
            "start_date": getattr(self, "tree_start", None),
            "end_date": getattr(self, "tree_end", None),
            "rounds": getattr(self, "tree_rounds", None),
            "time_control": getattr(self, "tree_tc", None),
            "save_path": getattr(self, "tree_path", None),
            "chief_arbiter": getattr(self, "tree_arb", None),
            "deputy_chief_arbiters": getattr(self, "tree_dep", None),
            "federation_code": getattr(self, "tree_fed", None),
            "color_board1": getattr(self, "tree_col", None),
            "bye_value": getattr(self, "tree_bye", None),
        }
        return field_map.get(field_name) or self._voce_di_un_campo_delle_squadre(field_name)

    def _restore_tree_focus(self, item):
        """Il cursore della procedura guidata torna sulla voce item, e
        l'albero prende il fuoco, 300 millisecondi dopo che la procedura ha
        ridisegnato le sue voci. Dalla 10.19.49 (decisione di Gabriele dell'8
        novembre 2026), se nel frattempo si e' aperto un dialogo modale, per
        esempio la finestra Copie di sicurezza subito dopo Nuovo torneo, il
        cursore torna sulla voce, ma l'albero non chiede il fuoco, come in
        populate_tree: Windows lo rifiutava, e wx scriveva nel prompt dei
        comandi la riga 'SetFocus' failed. Il fuoco lo rimette GBwx quando il
        dialogo se ne va."""
        if item and item.IsOk():
            if self._finestra_libera():
                self.tree_ctrl.SetFocus()
            self.tree_ctrl.SelectItem(item)
            self.tree_ctrl.EnsureVisible(item)

    def on_exit(self, event):
        self.Close()

    def on_preferences(self, event):
        old_lang = self.settings.get("language", "it")
        # Il fuoco torna dove era prima delle impostazioni, in qualunque modo
        # si chiudano: dalla 10.13.38 lo rimette GBwx 1.0.1 alla distruzione
        # della finestra, come per tutte le altre. Dalla 10.13.25 alla
        # 10.13.37 lo rimetteva un rimedio qui, pensato per questa finestra
        # sola, mentre il fuoco restava sulla cornice, dove NVDA legge
        # soltanto il titolo, dopo ogni finestra costruita con GBwx.
        dlg = VisualSettingsDialog(self, self.settings, self.misure_della_finestra())
        if dlg.ShowModal() == wx.ID_OK:
            new_settings = dlg.get_settings()
            new_lang = new_settings.get("language", "it")
            # Le Preferenze conoscono solo le chiavi che mostrano: le altre,
            # come il rinvio dell'avviso sulle copie di sicurezza vecchie,
            # restano quelle di prima invece di sparire dal file.
            larghezza_di_prima = self.settings.get("tree_width_percent")
            self.settings = {**self.settings, **new_settings}
            salvate = save_settings(self.settings)
            self.apply_theme()
            # Solo se e' cambiata, o se si e' chiesto di ripristinarla: con la
            # misura di fabbrica la barra puo' stare altrove, dopo una
            # finestra ristretta, e un OK per altro non la sposta.
            if dlg.misure_ripristinate or self.settings.get("tree_width_percent") != larghezza_di_prima:
                self._disponi_l_albero()
            if salvate:
                self.set_status(_("Impostazioni salvate ed applicate."))
            else:
                self.set_status(
                    _("Impostazioni applicate adesso, ma non salvate su disco: al prossimo avvio torneranno le precedenti. Dettagli in error.log.")
                )

            if old_lang != new_lang:
                msg = _(
                    "La lingua è stata cambiata. Riavvia l'applicazione affinché le modifiche abbiano effetto."
                )
                dlg_msg = AccessibleMsgDialog(
                    self,
                    _("Riavvio Richiesto"),
                    msg,
                    style=wx.OK,
                    settings=self.settings,
                )
                dlg_msg.ShowModal()
                dlg_msg.Destroy()
        else:
            # Il cursore del volume scrive il file a ogni scatto, per il
            # suono di prova: annullando si rimette il volume di prima
            # (10.13.26).
            dlg.rimetti_il_volume()
        dlg.Destroy()

    @staticmethod
    def _leggi_manuale():
        """Il testo di MANUALE.txt, o una stringa vuota se manca o non si
        legge. Lo usano F1, che lo mostra intero, e l'arrivo del focus sul pie'
        di pagina, che ne mostra la sezione degli acronimi."""
        from config import resource_path

        try:
            with open(resource_path("MANUALE.txt"), encoding="utf-8") as f:
                return f.read()
        except (OSError, ValueError):
            return ""

    def on_help(self, event):
        # Visualizza la guida accessibile caricandola da file
        self.main_text.Clear()
        guide_text = self._leggi_manuale()
        if not guide_text:
            guide_text = _(
                "Manuale guida di Tornello\n"
                "File MANUALE.txt non trovato. Consultare la guida online o ripristinare il file."
            )
        self.append_log(guide_text)
        self.main_text.SetFocus()

    def on_changelog(self, event):
        self.main_text.Clear()
        changelog_str = ""
        from config import resource_path

        changelog_path = resource_path("ChangeLog.txt")
        if os.path.exists(changelog_path):
            try:
                with open(changelog_path, encoding="utf-8") as f:
                    changelog_str = f.read()
            except Exception:
                pass

        if not changelog_str:
            changelog_str = _(
                "Changelog di Tornello\n"
                "File ChangeLog.txt non trovato. Consultare la guida online o ripristinare il file."
            )
        self.append_log(changelog_str)
        self.main_text.SetFocus()

    def on_credits(self, event):
        self.main_text.Clear()
        credits_str = ""
        from config import resource_path

        credits_path = resource_path("CREDITS.txt")
        if os.path.exists(credits_path):
            try:
                with open(credits_path, encoding="utf-8") as f:
                    credits_str = f.read()
            except Exception:
                pass

        if not credits_str:
            credits_str = _(
                "CREDITI DI TORNELLO\n\nTornello è sviluppato da {}."
            ).format(__authors__)
        self.append_log(credits_str)
        self.main_text.SetFocus()

    def on_fide_query(self, event):
        players_db = self._database_dei_giocatori()
        if players_db is None:
            return
        from gui.dialogs.fide_query_dialog import FideQueryDialog

        dlg = FideQueryDialog(self, players_db, self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def on_backup_cleanup(self, event, seleziona=None):
        """La finestra Copie di sicurezza, dal menu File, dalla domanda
        dell'avvio e da Apri Torneo su una copia. seleziona e' l'elenco delle
        copie da trovare gia' selezionate. Alla chiusura l'albero si rilegge:
        un ripristino o una cancellazione possono averlo cambiato, ma senza
        toccare il fuoco: GBwx lo rimette, quando la finestra se ne va
        davvero, sul controllo che lo aveva alla sua apertura, l'albero, la
        barra di stato o l'area centrale. Fino alla 10.13.38 la rilettura lo
        portava sempre sull'albero, prima ancora che la finestra se ne
        andasse."""
        from gui.dialogs.backup_cleanup_dialog import BackupCleanupDialog

        dlg = BackupCleanupDialog(
            self,
            self.settings,
            torneo_aperto=self.active_filename,
            seleziona=seleziona,
            dopo_il_ripristino=self._dopo_il_ripristino,
        )
        dlg.ShowModal()
        dlg.Destroy()
        self.populate_tree(prendi_il_fuoco=False)
        self.update_status_display()

    def _dopo_il_ripristino(self, esito):
        """Riallinea la finestra a un ripristino riuscito, subito, mentre la
        finestra delle copie e' ancora aperta. Se il torneo ripristinato e'
        quello aperto, o il file aperto se n'e' andato nel cestino con
        l'archivio, o non c'e' un torneo aperto, il torneo ripristinato si
        carica: tenuto in memoria quello di prima, il primo salvataggio lo
        riscriverebbe sul disco al posto della copia. Poi _save_state
        rigenera classifica, turno e raccolta delle partite. Con un altro
        torneo aperto basta rileggere l'albero.
        Dalla 10.19.43 (decisione di Gabriele del 7 novembre 2026) dentro la
        procedura guidata di un torneo nuovo il ripristino di una copia del
        torneo aperto, nel suo file, o con il suo file nel cestino insieme
        all'archivio, chiude la procedura, con _chiudi_la_procedura_guidata,
        come Apri Torneo dalla 10.19.34, e il torneo ripristinato si carica,
        come fuori dalla procedura. Con la copia di un altro torneo, o senza
        un torneo aperto, la procedura resta com'e', e l'albero dei tornei si
        rilegge quando la procedura si chiude. Fino alla 10.19.42, e gia'
        dalla 10.10.0, durante la creazione non si faceva niente: il file
        tornava com'era nella copia, ma in memoria restava il torneo di
        prima, e dopo Indietro il primo salvataggio lo riscriveva sul disco
        al posto della copia, senza avviso.
        Una raccolta delle partite con partite che il torneo ripristinato non
        ha la ritrova load_tournament, qui o quando il torneo si apre dopo,
        anche dopo una chiusura di Tornello, e va nella cartella backup prima
        di essere sostituita (revisione della 10.19.13).
        Dalla 10.19.52 un torneo ripristinato che la finestra non carica, con
        un altro torneo aperto o dentro la procedura senza un torneo aperto,
        ha il turno corrente e la classifica scritti da
        _report_del_torneo_ripristinato, e dalla 10.19.58 anche la raccolta
        delle partite, con la raccolta di prima nella cartella backup se ha
        partite che il torneo ripristinato non ha."""
        if not esito.riuscito or esito.tipo not in ("torneo", "finalizzato") or not esito.destinazione:
            self.populate_tree()
            return
        self._impostazioni_da_parte.pop(_chiave_del_percorso(esito.destinazione), None)
        aperto = self.active_filename
        stesso = bool(aperto) and os.path.normcase(os.path.abspath(aperto)) == os.path.normcase(
            os.path.abspath(esito.destinazione)
        )
        procedura = getattr(self, "creation_mode", False)
        if procedura and not (stesso or self._il_file_aperto_e_nel_cestino(esito)):
            self._report_del_torneo_ripristinato(esito)
            return
        if stesso or not self.current_tournament or not (aperto and os.path.exists(aperto)):
            # Il torneo ripristinato prende il posto di un altro torneo
            # aperto, che non ha il suo file sul disco, come un torneo nuovo
            # che non si e' salvato: dalla 10.19.21, se ha le ultime modifiche
            # soltanto in memoria, prima si riprova a salvarlo, e con No alla
            # domanda resta aperto, e il torneo ripristinato resta sul disco.
            # Il ripristino del torneo aperto, invece, lo sostituisce
            # apposta: un salvataggio riscriverebbe sul disco lo stato di
            # prima al posto della copia.
            if not stesso and not self._si_puo_lasciare_il_torneo():
                self._report_del_torneo_ripristinato(esito)
                self.populate_tree()
                return
            self.load_tournament(esito.destinazione)
            # Un torneo ripristinato che non si apre lascia la procedura
            # com'e', come Apri Torneo che non riesce.
            if procedura and self._e_il_torneo_aperto(esito.destinazione):
                self._chiudi_la_procedura_guidata()
            if self.current_tournament:
                self._save_state()
            return
        self._report_del_torneo_ripristinato(esito)
        self.populate_tree()

    def _report_del_torneo_ripristinato(self, esito):
        """Dalla 10.19.52 (decisione di Gabriele dell'8 novembre 2026), dopo
        il ripristino riuscito di un torneo che la finestra non carica, in
        corso o riaperto, nella sua cartella dei report il turno corrente e
        la classifica dicono quello che dice il torneo ripristinato: li
        scrivono save_current_tournament_round_file e save_standings_text, le
        funzioni che li scrivono a ogni salvataggio del torneo aperto, in
        _salva_i_report, dal file appena ripristinato, letto come lo legge
        load_tournament, con _leggi_il_torneo e _conti_dell_apertura: i file
        sono quelli che la finestra scriverebbe aprendo il torneo ripristinato
        e salvandolo. Succede con un altro torneo aperto, dentro e fuori
        dalla procedura guidata, dentro la procedura senza un torneo aperto,
        e quando, alla domanda di _si_puo_lasciare_il_torneo, resta aperto il
        torneo di prima. Il torneo che la finestra carica li ha da
        _save_state, come prima. Fino alla 10.19.51, e gia' dalla 10.10.0,
        quando e' nato il ripristino, restavano quelli di prima del
        ripristino, e per un torneo riaperto mancavano, andati nel cestino
        con la cartella d'archivio della finalizzazione. Un file che non si
        legge non scrive niente.
        Dalla 10.19.58 (decisione di Gabriele dell'8 novembre 2026) negli
        stessi casi anche la raccolta delle partite in PGN del torneo
        ripristinato e' quella che la finestra scriverebbe aprendolo e
        salvandolo: _ricorda_la_raccolta_rimasta, come l'apertura, ricorda
        la raccolta che ha partite che il torneo ripristinato non ha, e
        _scrivi_la_raccolta, come il salvataggio, la mette nella cartella
        backup prima di sostituirla, o la manda nel cestino se il torneo
        ripristinato non ha partite in PGN, con gli stessi messaggi. Una
        raccolta nello stesso file di quella del torneo aperto, per esempio di
        un torneo con lo stesso nome preso da un'altra cartella e con la
        stessa cartella di salvataggio, resta com'e': e' del torneo aperto.
        Fino alla 10.19.57, e gia' dalla 10.10.0, restava quella di prima del
        ripristino, finche' il torneo non si apriva e si salvava; per un
        torneo riaperto che teneva la raccolta accanto al programma mancava,
        andata nel cestino con la cartella d'archivio.
        Dalla correzione della 10.19.58 resta com'e' anche la raccolta di
        un'altra edizione archiviata con lo stesso nome, che
        raccolta_di_un_altra_edizione di omonimi.py riconosce come la
        guardia: senza cestino, senza copie e senza messaggi, perche' non e'
        del torneo ripristinato. La mette in salvo il primo salvataggio del
        torneo ripristinato, quando lo si apre, come ogni salvataggio della
        finestra. Nella prima stesura la guardia di _scrivi_la_raccolta la
        mandava subito nel cestino, dopo la copia nella cartella d'archivio
        di quell'edizione, con il messaggio Raccolta delle partite di un
        altro torneo (decisione di Gabriele dell'8 novembre 2026: mai toccare
        la raccolta di un'altra edizione con lo stesso nome).
        Dalla 10.19.66 (decisione di Gabriele del 9 novembre 2026) i due
        messaggi Raccolta delle partite non scritta, della raccolta che non si
        e' potuta scrivere e della copia nella cartella backup che non e'
        riuscita, finiscono con una frase propria, con il nome del torneo
        ripristinato, che dice che la raccolta si scrive quando si apre il
        torneo e lo si salva: il prossimo salvataggio della finestra e' quello
        del torneo aperto, o non c'e', e nemmeno l'apertura del torneo
        ripristinato la scrive. Le frasi le riceve _scrivi_la_raccolta, e i
        salvataggi tengono le loro. Fino alla 10.19.65 i due messaggi
        finivano con le frasi dei salvataggi, che promettevano il prossimo
        salvataggio, e Il torneo e' salvato non diceva quale torneo. Dalla
        correzione della 10.19.66 anche la frase I salvataggi ci riprovano
        del messaggio della copia dice il nome del torneo ripristinato: con
        un altro torneo aperto ci riprovano soltanto i salvataggi del torneo
        ripristinato."""
        from omonimi import raccolta_di_un_altra_edizione
        from reports import file_della_raccolta_pgn, save_current_tournament_round_file, save_standings_text

        try:
            torneo = self._leggi_il_torneo(esito.destinazione)
            torneo["players_dict"] = self._conti_dell_apertura(torneo)
        except Exception:  # noqa: BLE001 - un file che non si apre, come in load_tournament
            return
        save_current_tournament_round_file(torneo)
        save_standings_text(torneo, final=False)
        if self.current_tournament and _chiave_del_percorso(
            file_della_raccolta_pgn(self.current_tournament, self.active_filename)
        ) == _chiave_del_percorso(file_della_raccolta_pgn(torneo, esito.destinazione)):
            return
        if raccolta_di_un_altra_edizione(torneo, esito.destinazione):
            return
        self._ricorda_la_raccolta_rimasta(torneo, esito.destinazione)
        nome = torneo.get("name", "")
        self._scrivi_la_raccolta(
            torneo,
            esito.destinazione,
            finali=(
                _("Il torneo {nome} è salvato, e la raccolta si scrive quando apri il torneo e lo salvi.").format(nome=nome),
                _("I salvataggi del torneo {nome} ci riprovano, anche dopo una chiusura di Tornello, e fino alla chiusura questo messaggio non si ripete.").format(nome=nome)
                + " "
                + _("Se la raccolta di prima non ti serve più, spostala o cancellala tu, e la raccolta nuova del torneo {nome} si scrive quando apri il torneo e lo salvi.").format(
                    nome=nome
                ),
            ),
        )

    def _il_file_aperto_e_nel_cestino(self, esito):
        """Vero se il ripristino di esito ha mandato nel cestino il file del
        torneo aperto, da solo o con la cartella d'archivio che lo contiene:
        succede riaprendo il torneo concluso aperto con una sua copia di
        prima della finalizzazione (10.19.43)."""
        from utils import dentro_la_cartella

        aperto = self.active_filename
        if not aperto:
            return False
        return any(
            _chiave_del_percorso(aperto) == _chiave_del_percorso(tolto) or dentro_la_cartella(aperto, tolto)
            for tolto in esito.tolti
        )

    def on_fide_update(self, event):
        import os
        from datetime import datetime

        from config import FIDE_DB_JSON_LEGACY, FIDE_DB_LOCAL_FILE
        from fide_db import cleanup_legacy_json

        # Fallback: elimina vecchio JSON se presente
        if os.path.exists(FIDE_DB_JSON_LEGACY):
            cleanup_legacy_json()

        msg = ""
        if os.path.exists(FIDE_DB_LOCAL_FILE):
            file_mod_timestamp = os.path.getmtime(FIDE_DB_LOCAL_FILE)
            file_age_days = (
                datetime.now() - datetime.fromtimestamp(file_mod_timestamp)
            ).days
            msg = _(
                "Il database FIDE locale corrente è stato aggiornato {days} giorni fa.\n\n"
            ).format(days=file_age_days)
        else:
            msg = _("Nessun database FIDE locale trovato.\n\n")

        msg += _(
            "Desideri collegarti a ratings.fide.com e scaricare l'ultimo aggiornamento?"
        )

        dlg = AccessibleMsgDialog(
            self, _("Verifica Aggiornamenti FIDE"), msg, style=wx.YES_NO
        )
        if dlg.ShowModal() == wx.ID_YES:
            dlg.Destroy()
            from gui.dialogs.fide_update_dialog import FideUpdateDialog

            update_dlg = FideUpdateDialog(self, self.settings)
            esito = update_dlg.ShowModal()
            update_dlg.Destroy()

            # La versione testuale propone la sincronizzazione subito dopo un
            # aggiornamento riuscito; qui mancava del tutto. FideUpdateDialog
            # chiude con wx.ID_OK solo quando l'aggiornamento e' andato a buon
            # fine, vedi il suo on_update_complete.
            if esito == wx.ID_OK:
                dlg_prop = AccessibleMsgDialog(
                    self,
                    _("Sincronizzazione Database"),
                    _(
                        "Database FIDE aggiornato. Vuoi sincronizzare ora il tuo database personale dei giocatori con i nuovi dati?"
                    ),
                    style=wx.YES_NO,
                )
                if dlg_prop.ShowModal() == wx.ID_YES:
                    dlg_prop.Destroy()
                    self.on_sync_db(None)
                else:
                    dlg_prop.Destroy()
        else:
            dlg.Destroy()

    def on_sync_db(self, event):
        from gui.dialogs.sync_database_dialog import SyncDatabaseDialog

        # La finestra legge e salva il database da se': se non si legge, non
        # si apre (10.13.15).
        if self._database_dei_giocatori() is None:
            return
        dlg = SyncDatabaseDialog(self, self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def on_local_db(self, event):
        from gui.dialogs.players_db_dialog import PlayersDbDialog

        # La finestra legge e salva il database da se': se non si legge, non
        # si apre (10.13.15).
        if self._database_dei_giocatori() is None:
            return
        dlg = PlayersDbDialog(self, self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    def on_close(self, event):
        # Dalla 10.19.21 un torneo con le ultime modifiche soltanto in
        # memoria si riprova a salvare; se non si salva, con No alla domanda
        # di _si_puo_lasciare_il_torneo la finestra resta aperta. Una
        # chiusura che non si puo' fermare, come quella di Windows che si
        # spegne, riprova il salvataggio senza domande, e va avanti.
        if event.CanVeto():
            if not self._si_puo_lasciare_il_torneo():
                event.Veto()
                return
        elif self._ha_modifiche_soltanto_in_memoria():
            self._save_state()
        # Il timer del pie' di pagina si ferma per primo: un timer ancora
        # acceso dopo la chiusura scatterebbe su controlli ormai distrutti.
        self._timer_pie_di_pagina.Stop()
        self._sigle_all_uscita()
        # Una partita ancora in Orologic non ferma la chiusura: il risultato
        # resta nella cartella di scambio fino alla riapertura (issue 115).
        self._timer_orologic.Stop()
        from utils import copie_di_chiusura, play_sound

        copie_di_chiusura(self.active_filename)

        # sync=True aspetterebbe senza limite che l'audio segnali la fine:
        # se lo stream smette di rispondere, per esempio subito dopo un
        # carico pesante come l'importazione FIDE, l'applicazione resta
        # bloccata in chiusura e va terminata a forza. Un tempo massimo
        # tiene comunque l'attesa breve, senza lasciare la chiusura in balia
        # dell'audio.
        play_sound("chiusura", self.current_tournament, sync=1.5)

        # Dalla 10.17.0 la chiusura non mostra piu' l'invito a offrire un
        # caffe', decisione di Gabriele del 6 ottobre 2026 per tutti i
        # programmi del parco che hanno una finestra: lo mostra, sempre, la
        # voce Offrimi un caffe' del menu Aiuto (issue 69). Fino alla 10.16.1
        # l'invito compariva una chiusura su cinque, tranne in quella che
        # applica un aggiornamento.
        event.Skip()

    def on_offrimi_un_caffe(self, event):
        """La voce Offrimi un caffe' del menu Aiuto: l'invito a offrire un
        caffe', nella lingua delle impostazioni, che compare sempre.

        Donazione di GBUtils, con probabilita=100, non sorteggia e restituisce
        sempre il messaggio, e con stampa=False non stampa niente. Dalla
        10.17.0 e' l'unica strada per l'invito (issue 69): fino alla 10.16.1
        lo mostrava la chiusura della finestra, una volta su cinque.
        """
        from GBUtils import Donazione

        lingua = self.settings.get("language") if self.settings else None
        testo = Donazione(lang=lingua, probabilita=100, stampa=False)
        if not testo:
            return
        from gui.dialogs.donation_dialog import DonationDialog

        # Dalla 10.19.10 la finestra si intitola come la voce, Offrimi un
        # caffe': fino alla 10.19.7 era Offri un caffe' (decisione di Gabriele
        # del 4 novembre 2026).
        dlg = DonationDialog(self, _("Offrimi un caffè"), testo, self.settings)
        dlg.ShowModal()
        dlg.Destroy()

    # Il PUB, il gruppo di supporto, dalla 10.18.0 (issue 70): indirizzi,
    # informazioni sul computer e mail vengono da GBUtils, la finestra della
    # mail da GBwx, le parole da gui/pub.py. La finestra si apre sempre, anche
    # quando il programma di posta c'e', e senza posta guida un passo alla
    # volta, copiando negli appunti un campo per volta. Dalla 10.19.10 ogni
    # voce ha il suo suono, che parte appena la si sceglie, prima della
    # finestra, come in MeTeOra.

    def on_entra_al_pub(self, event):
        """Entra al PUB, nel menu Aiuto: la mail che iscrive al gruppo di
        supporto."""
        from gui import pub
        from utils import play_sound

        play_sound("pub_entra")
        self._mail_al_pub(
            pub.mail_d_iscrizione(),
            _("Entra al PUB: la mail d'iscrizione è pronta, spediscila tu."),
            _("Entra al PUB: finestra chiusa, nessuna mail preparata."),
        )

    def on_chiedi_aiuto_al_pub(self, event):
        """Chiedi aiuto al PUB, nel menu Aiuto: la mail al gruppo, con
        l'oggetto che dice la versione, la riga da sostituire con la domanda
        e le informazioni su Tornello, sul motore degli abbinamenti, sulla
        lingua dell'interfaccia e sul computer, che l'utente vede e puo'
        cancellare prima di spedire. La lingua e' quella in cui Tornello sta
        parlando, la stessa delle date, e decide anche il punto decimale delle
        memorie."""
        import sys

        from GBUtils import informazioni_di_sistema

        from config import lingua_rilevata
        from gui import pub
        from utils import play_sound

        play_sound("pub_aiuto")
        informazioni = informazioni_di_sistema(pub.separatore_decimale(lingua_rilevata))
        mail = pub.mail_d_aiuto(__version__, bool(getattr(sys, "frozen", False)), informazioni, lingua_rilevata, __bbp_info__)
        self._mail_al_pub(
            mail,
            _("Chiedi aiuto al PUB: la mail è pronta, scrivi la domanda e spediscila tu."),
            _("Chiedi aiuto al PUB: finestra chiusa, nessuna mail preparata."),
        )

    def _mail_al_pub(self, mail, pronta, annullata):
        """La finestra di GBwx che prepara la mail. La barra di stato dice se
        la mail e' pronta, cioe' aperta nel programma di posta o scritta passo
        per passo, o se la finestra si e' chiusa prima."""
        from GBwx import finestra_mail

        from gui import pub

        riuscita = finestra_mail(
            self,
            mail["titolo"],
            mail["destinatario"],
            mail["oggetto"],
            mail["corpo"],
            mail["spiegazione"],
            mail["passi"],
            pub.pulsanti(),
            pub.senza_posta(),
            aspetto=lambda controllo: apply_visual_settings(controllo, self.settings),
        )
        self.set_status(pronta if riuscita else annullata)

    def _il_torneo_si_salva_dal_menu(self):
        """Vero se Salva Torneo ha un torneo da salvare. Un torneo concluso
        non si salva: riscriverebbe i report d'archivio. Nella procedura
        guidata il torneo aperto e' ancora quello di prima, e Torneo salvato
        farebbe credere salvato quello nuovo, che nasce soltanto alla fine
        (10.21.2)."""
        return bool(self.current_tournament) and not self.creation_mode and not self.current_tournament.get("concluded", False)

    def on_save_tournament(self, event):
        """Salva Torneo, Ctrl+S (10.21.0, issue 74). Tornello salva da se'
        dopo ogni azione: serve a riprovare subito quando un altro programma
        teneva bloccato il file, e l'esito si dice ogni volta. Fino alla
        10.20.5 il benvenuto e il manuale promettevano il tasto, che non
        faceva niente."""
        from utils import play_sound

        if not self._il_torneo_si_salva_dal_menu():
            return
        self._tornei_non_salvati.discard(_chiave_del_percorso(self._file_del_torneo_aperto()))
        if self._save_state():
            play_sound("salvato")
            self.set_status(_("Torneo salvato."))

    def on_new_tournament(self, event):
        self.start_new_tournament_wizard()

    def on_open_tournament(self, event):
        # Dalla proposta 7 del nono giro la finestra Apri si apre senza
        # domande, e annullarla non chiede niente. La domanda di
        # _si_puo_lasciare_il_torneo arriva dopo la scelta, e prima di aprire
        # il file, soltanto se il file scelto non e' quello del torneo
        # aperto, che con le modifiche soltanto in memoria non si rilegge
        # (vedi _il_torneo_scelto_e_gia_aperto), e se e' un torneo che si
        # legge. Dalla 10.19.21 fino alla proposta la domanda arrivava prima
        # della finestra Apri, perche' il file scelto non si conosceva
        # ancora, e scegliendo lo stesso file il torneo si rileggeva, e le
        # modifiche soltanto in memoria si perdevano.
        dlg = wx.FileDialog(
            self,
            _("Apri Torneo"),
            wildcard="JSON files (*.json)|*.json",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        scelto = dlg.GetPath() if dlg.ShowModal() == wx.ID_OK else None
        dlg.Destroy()
        if not scelto:
            return
        # Una copia di sicurezza aperta come torneo diventava il file attivo:
        # ogni salvataggio la modificava sul posto, e rigenerava classifica,
        # turni e raccolta delle partite del torneo vero con lo stato vecchio
        # della copia. Fino alla 10.8.11 Tornello la apriva senza dire niente.
        from utils import dentro_la_cartella, play_sound

        if dentro_la_cartella(scelto, user_data_path("backup")):
            play_sound("errore")
            # Dalla 10.9.0 le copie si usano dalla finestra delle copie di
            # sicurezza, e la domanda la propone con la copia gia'
            # selezionata. Si' e' il predefinito: aprire la finestra non
            # cambia niente. ESC vale No, come in tutte le domande dalla
            # 10.13.23.
            dlg_rifiuto = AccessibleMsgDialog(
                self,
                _("Copia di sicurezza"),
                _(
                    "Il file {name} è una copia di sicurezza: sta nella cartella backup, e Tornello non lo apre come torneo.\n"
                    "Aperto così, verrebbe modificato a ogni salvataggio, e classifica, turni e raccolta delle partite del torneo verrebbero riscritti con lo stato vecchio della copia.\n"
                    "Vuoi aprire la finestra delle copie di sicurezza, con questa copia già selezionata? Da lì puoi leggerla, confrontarla con lo stato attuale e ripristinarla."
                ).format(name=os.path.basename(scelto)),
                style=wx.YES_NO,
                settings=self.settings,
            )
            risposta = dlg_rifiuto.ShowModal()
            dlg_rifiuto.Destroy()
            if risposta == wx.ID_YES:
                self.on_backup_cleanup(None, seleziona=[scelto])
            return
        # Dalla correzione della proposta 7 il torneo aperto non si rilegge
        # soltanto se ha le ultime modifiche soltanto in memoria. Un torneo
        # salvato si rilegge come sempre: il suo file puo' essere cambiato
        # da fuori, per esempio rimesso da git o da un'altra macchina, e la
        # versione in memoria, vecchia, il primo salvataggio la riscriverebbe
        # sopra quella nuova. Fino alla correzione non si rileggeva mai.
        if self._e_il_torneo_aperto(scelto) and self._ha_modifiche_soltanto_in_memoria():
            self._il_torneo_scelto_e_gia_aperto()
            return
        # Dalla 10.19.29 il file scelto si legge prima della domanda di
        # _si_puo_lasciare_il_torneo: un file che non e' un torneo, o che non
        # si legge, da' subito il suo messaggio, senza la domanda e senza
        # riprovare il salvataggio, perche' il torneo aperto non si lascia, e
        # resta com'e', anche con le modifiche soltanto in memoria; con Si'
        # il torneo scelto si apre, e il suo file si rilegge (vedi sotto). Dalla
        # 10.19.21 fino ad allora la domanda usciva anche per quel file, e con
        # Si' usciva poi il messaggio, con il torneo aperto che restava,
        # insieme alle modifiche che la domanda aveva detto perse (decisione
        # di Gabriele del 7 novembre 2026). Per un torneo che si e' salvato
        # la domanda non esce, e la lettura e' quella che faceva
        # load_tournament: niente cambia.
        domanda_possibile = self._ha_modifiche_soltanto_in_memoria()
        try:
            letto = self._leggi_il_torneo(scelto)
        except (OSError, ValueError, RecursionError) as errore:
            # Se il file scelto non si apre, o non e' un torneo, resta aperto
            # il torneo di prima; se e' il file del torneo aperto, che si e'
            # salvato, nessun torneo resta aperto (vedi _torneo_non_aperto).
            self._torneo_non_aperto(scelto, errore, True, True)
            return
        # Dalla correzione della 10.19.29 prima della domanda si fanno anche i
        # conti che l'apertura fa sui dati, con lo stesso errore e lo stesso
        # messaggio: un file con la forma di un torneo, ma con un iscritto
        # senza il suo identificativo, non fa uscire la domanda (vedi
        # _conti_dell_apertura).
        try:
            self._conti_dell_apertura(letto)
        except Exception as errore:  # noqa: BLE001 - qualunque errore dei conti e' un file che non si apre
            self._torneo_non_aperto(scelto, errore, True, True)
            return
        if not self._si_puo_lasciare_il_torneo():
            return
        # Dalla correzione della 10.19.29, se la domanda puo' essere uscita,
        # il file scelto si rilegge: la domanda puo' restare sullo schermo a
        # lungo, e intanto il file puo' cambiare, per esempio rimesso da git
        # o da un'altra macchina, o sparire. Il torneo si apre com'e' adesso
        # nel suo file, e un file che ora non si apre lascia aperto il torneo
        # di prima, con il messaggio. Fino alla correzione si apriva dalla
        # lettura di prima della domanda: il primo salvataggio riscriveva la
        # versione vecchia sopra quella nuova, e un file sparito si apriva
        # lo stesso, senza il suo file.
        self.load_tournament(scelto, tieni_il_precedente=True, gia_letto=None if domanda_possibile else letto)
        if self._e_il_torneo_aperto(scelto):
            # Dalla 10.19.34 (decisione di Gabriele del 7 novembre 2026) ogni
            # Apri Torneo riuscito dentro la procedura guidata di un torneo
            # nuovo la chiude, come la 10.19.29 per il torneo aperto con le
            # modifiche soltanto in memoria. Fino alla 10.19.33, con il torneo
            # aperto e salvato, che si rilegge, o con un altro torneo, il
            # torneo si apriva, ma la procedura restava sullo schermo, gia'
            # sulla base, e il cursore non andava su nessuna voce. Un Apri
            # Torneo che non riesce, o annullato, lascia la procedura com'e'.
            self._chiudi_la_procedura_guidata()
            self._cursore_sulla_voce_del_torneo_aperto()

    def _chiudi_la_procedura_guidata(self):
        """Se la procedura guidata di un torneo nuovo e' aperta, la chiude:
        l'albero torna con i tornei e prende il fuoco, con il cursore sulla
        voce del torneo aperto, e l'area centrale mostra il turno corrente,
        come dopo un caricamento. Fuori dalla procedura non fa niente. La
        usano Apri Torneo riuscito, dalla 10.19.34, e
        _il_torneo_scelto_e_gia_aperto, dalla 10.19.29."""
        if not self.creation_mode:
            return
        self.creation_mode = False
        self.creation_data = {}
        self._tree_restore_target = {"action": "select_tournament", "filepath": self.active_filename}
        # La voce del torneo si sceglie senza mostrare i suoi dati: l'area
        # centrale la riscrive subito dopo.
        with self._albero_senza_caricamenti():
            self.populate_tree()
        self.show_current_round_report()

    def _cursore_sulla_voce_del_torneo_aperto(self):
        """Il cursore dell'albero passa sulla voce del torneo aperto, anche
        se stava su una voce che non e' di un torneo, come Nuovo torneo;
        senza caricare di nuovo e senza cambiare l'area centrale."""
        voce = self._voce_del_torneo_aperto()
        if voce and voce.IsOk():
            with self._albero_senza_caricamenti():
                self.tree_ctrl.SelectItem(voce)

    def _il_torneo_scelto_e_gia_aperto(self):
        """Dalla proposta 7 del nono giro, Apri Torneo sul file del torneo
        aperto, anche scritto con altre maiuscole, quando il torneo ha le
        ultime modifiche soltanto in memoria, non rilegge il torneo e non
        chiede niente: il torneo resta com'e' in memoria, con le modifiche che
        un salvataggio non riuscito ha lasciato soltanto li', il cursore
        dell'albero passa sulla sua voce, e la barra di stato dice che il
        torneo e' gia' aperto. Fino alla proposta la domanda di
        _si_puo_lasciare_il_torneo arrivava prima della finestra Apri, e il
        torneo si rileggeva dal suo file: le modifiche soltanto in memoria si
        perdevano, e un file che non si rileggeva chiudeva il torneo.
        Dalla 10.19.29 vale anche dentro la procedura guidata di un torneo
        nuovo, dove si arriva con Si' alla domanda di
        _si_puo_lasciare_il_torneo, che lascia il torneo in memoria, con le
        sue modifiche, finche' il torneo nuovo non nasce: la procedura si
        chiude, l'albero torna con i tornei e prende il fuoco, con il cursore
        sulla voce del torneo, e l'area centrale mostra il torneo, come dopo
        un caricamento. Fino ad allora la procedura restava sullo schermo, e
        il cursore non andava sulla voce, che nel suo albero non c'e'; dalla
        10.19.21 alla proposta la domanda usciva di nuovo, e con Si' il
        torneo si rileggeva, e le modifiche si perdevano (decisione di
        Gabriele del 7 novembre 2026). Dalla 10.19.34 la procedura la chiude
        _chiudi_la_procedura_guidata, che chiude anche quella di ogni altro
        Apri Torneo riuscito."""
        self._chiudi_la_procedura_guidata()
        self._cursore_sulla_voce_del_torneo_aperto()
        self.set_status(
            _("Il torneo '{name}' è già aperto, e resta com'è: Tornello non lo rilegge dal suo file.").format(
                name=self.current_tournament.get("name", _("Torneo Sconosciuto"))
            )
        )

    def on_enroll_players(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return
        if len(self.current_tournament.get("rounds", [])) > 0:
            wx.MessageBox(
                _(
                    "Impossibile modificare l'iscrizione dei giocatori: il torneo è già iniziato."
                ),
                _("Errore"),
                wx.ICON_ERROR,
            )
            return
        if e_a_squadre(self.current_tournament):
            self.on_aggiungi_squadra()
            return
        players_db = self._database_dei_giocatori()
        if players_db is None:
            return
        from gui.dialogs import PlayerEnrollmentDialog

        enrolled_raw = [p for p in self.current_tournament.get("players", [])]
        category = self.current_tournament.get("tournament_category", "standard")
        dlg = PlayerEnrollmentDialog(
            self, players_db, enrolled_raw, self.settings, category=category
        )
        if dlg.ShowModal() == wx.ID_OK:
            enrolled = dlg.get_enrolled_players()
            if len(enrolled) < 2:
                wx.MessageBox(
                    _("Sono necessari almeno 2 giocatori per il torneo."),
                    _("Errore"),
                    wx.ICON_ERROR,
                )
                dlg.Destroy()
                return

            from stats import get_initial_elo_for_tournament

            category = self.current_tournament.get("tournament_category", "standard")
            for p in enrolled:
                p["initial_elo"] = get_initial_elo_for_tournament(p, category)

            from models import Player

            self.current_tournament["players"] = [
                Player.from_dict(p).to_dict() for p in enrolled
            ]
            self.current_tournament["players_dict"] = {
                p["id"]: p for p in self.current_tournament["players"]
            }
            if e_un_girone(self.current_tournament):
                self._calendario_della_preparazione()
            self._save_state()
            self.populate_tree()
            self.show_current_round_report()
        dlg.Destroy()

    def on_view_players(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return
        if e_a_squadre(self.current_tournament):
            self.show_teams_verbose(coi_giocatori=True)
            self.main_text.SetFocus()
            return
        self.main_text.Clear()
        report = _("Elenco Giocatori Iscritti:\n\n")
        for i, p in enumerate(self.current_tournament.get("players", []), 1):
            elo_str = (
                f"({int(p.get('current_elo', 0))})" if p.get("current_elo") else ""
            )
            report += f"{i:2d}. {p.get('first_name', '')} {p.get('last_name', '')} {elo_str}\n"
        self.append_log(report)
        self.main_text.SetFocus()

    def on_view_current_round(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return
        self.show_current_round_report()
        self.main_text.SetFocus()

    def on_view_standings(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return
        # La stessa classifica della voce dell'albero: per un torneo concluso
        # e' quella finale. Fino alla 10.13.13 Ctrl+L la dava sempre parziale,
        # Dopo Turno N, e senza le posizioni finali.
        self.show_standings_verbose()
        self.main_text.SetFocus()

    def on_rollback_round(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return
        rounds = self.current_tournament.get("rounds", [])
        if not rounds:
            wx.MessageBox(
                _("Impossibile annullare il turno: nessun turno giocato."),
                _("Errore"),
                wx.ICON_ERROR,
            )
            return
        # In un girone i turni sono nati tutti insieme, e se ne vanno insieme.
        if e_un_girone(self.current_tournament):
            self._time_machine(0, cursore_sul_turno=True)
            return
        # Ctrl+Z toglie l'ultimo turno abbinato, e il cursore dell'albero
        # resta dov'era, se la sua voce c'e' ancora.
        self._time_machine(max(r.get("round", 0) for r in rounds) - 1)

    def _time_machine(self, arrivo, cursore_sul_turno=False):
        """La Time Machine della finestra: riporta il torneo aperto al turno
        arrivo, che torna il turno corrente con i suoi risultati, togliendo
        i turni dopo con torna_al_turno di tournament.py; con arrivo zero il
        torneo torna in preparazione. La usano Ctrl+Z e, dalla 10.19.0, CANC
        sulla voce di un turno. Per un turno solo la domanda e' quella di
        Ctrl+Z, Annulla Turno, con Si' predefinito; per piu' turni una
        domanda li conta e li nomina, con No predefinito. Poi una copia di
        sicurezza sola, il lavoro su una copia del torneo e un salvataggio
        solo, alla fine: se il file del torneo non si scrive, il torneo resta
        com'era, in memoria e sul disco, e un messaggio lo dice. Fino alla
        10.18.1 Ctrl+Z, con rollback_to_previous_round, cambiava il torneo in
        memoria prima di salvarlo, e un salvataggio mancato non si sapeva.
        Salvato il torneo, i report, i file dei dettagli dei turni tolti nel
        cestino, il suono della Time Machine, l'albero, l'area centrale e la
        barra di stato. Con cursore_sul_turno il cursore dell'albero va sul
        turno che torna corrente, o sul calcolo del turno 1 se non ne resta
        nessuno; senza, resta dov'era, come dopo Ctrl+Z.
        Un girone all'italiana, dalla 10.26.0 (issue 92), torna sempre alla
        preparazione, con tutti i suoi iscritti, anche i ritirati, e senza i
        numeri del sorteggio; se la copia di sicurezza non riesce non cambia
        niente."""
        import copy

        from tournament import (
            dettagli_dei_turni_nel_cestino,
            messaggio_dei_dettagli_rimasti,
            riporta_torneo_alla_preparazione,
            save_tournament,
            torna_al_turno,
        )
        from utils import create_backup, play_sound

        nome = self.current_tournament.get("name", _("Torneo Sconosciuto"))
        nuovo = copy.deepcopy(self.current_tournament)
        girone = e_un_girone(nuovo)
        if girone:
            tolti = sorted((r.get("round", 0) for r in nuovo.get("rounds", [])), reverse=True)
            riporta_torneo_alla_preparazione(nuovo, tieni_i_ritirati=True)
        else:
            tolti = torna_al_turno(nuovo, arrivo)
        if not tolti:
            return
        if girone:
            dlg = AccessibleMsgDialog(
                self,
                _("Torna alla preparazione"),
                self._domanda_del_ritorno_di_un_girone(),
                style=wx.YES_NO,
                settings=self.settings,
                no_predefinito=True,
            )
        elif len(tolti) == 1:
            # La domanda nomina il torneo: il menu Torneo vale per il torneo
            # appena scelto nell'albero, e l'ultima parola prima di un'azione
            # irreversibile deve dire su quale torneo si agisce.
            dlg = AccessibleMsgDialog(
                self,
                _("Annulla Turno"),
                "\n\n".join(
                    [
                        _(
                            "Sei sicuro di voler annullare l'ultimo turno del torneo {name} e tornare indietro? Questa azione è irreversibile."
                        ).format(name=nome),
                        *self._che_cosa_perdono_le_squadre(nuovo),
                    ]
                ),
                style=wx.YES_NO,
            )
        else:
            dlg = AccessibleMsgDialog(
                self,
                _("Torna al turno {round}").format(round=arrivo),
                self._domanda_del_ritorno(nuovo, tolti, arrivo),
                style=wx.YES_NO,
                settings=self.settings,
                no_predefinito=True,
            )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        if risposta != wx.ID_YES:
            return

        # La copia di sicurezza del file com'e' adesso, una sola anche per
        # piu' turni. Se non riesce si va avanti, come la Time Machine ha
        # sempre fatto.
        copiato = True
        if girone:
            if not self._copia_prima_di_togliere("pre_ritorno_preparazione"):
                return
        else:
            copiato = create_backup(self.active_filename, "pre_rollback" if len(tolti) == 1 else "pre_timemachine")
        if not save_tournament(nuovo, filepath=self.active_filename):
            play_sound("errore", self.current_tournament)
            messaggio = _(
                "Il file del torneo {path} non si è potuto scrivere, e la Time Machine si è fermata: il torneo {name} resta com'era, con tutti i suoi turni. Succede per esempio quando un altro programma, come Dropbox o l'antivirus, tiene bloccato il file, o con il disco pieno."
            ).format(path=self.active_filename, name=nome)
            self.set_status(messaggio)
            self._dialogo_informativo(_("Time Machine non riuscita"), messaggio)
            return
        if not copiato:
            avvisi.da_dire(None, _("La copia di sicurezza di prima della Time Machine non è riuscita, e la Time Machine è andata avanti lo stesso."))
        self.current_tournament = nuovo
        # Anche questo e' un salvataggio riuscito: dalla 10.19.19 il
        # messaggio Torneo non salvato puo' tornare al prossimo che non
        # riesce.
        self._esito_del_salvataggio(True, [])
        self._salva_i_report()
        # Dalla 10.13.60 i file dei dettagli dei turni tolti vanno nel
        # cestino, con la finestra principale come proprietaria della
        # domanda di Windows, come per l'eliminazione di un torneo (issue
        # 68): soltanto adesso, a torneo salvato. Un file che il cestino non
        # prende resta, e lo si dice.
        rimasti = dettagli_dei_turni_nel_cestino(nuovo, tolti, self._nel_cestino)
        play_sound("time_machine", nuovo)
        if cursore_sul_turno:
            if arrivo:
                self._tree_restore_target = {"action": "show_round_report", "filepath": self.active_filename, "round": arrivo}
            else:
                self._tree_restore_target = {"action": "start_tournament_matchmaking_action", "filepath": self.active_filename}
        self.populate_tree()
        self.show_current_round_report()
        if girone:
            self.set_status(_("Time Machine attivata: il girone è tornato alla preparazione, con i suoi iscritti."))
        elif len(tolti) == 1:
            self.set_status(_("Time Machine attivata: tornati al turno precedente."))
        else:
            self.set_status(
                _("Time Machine attivata: tornati al turno {round}, tolti {count} turni.").format(round=arrivo, count=len(tolti))
            )
        if rimasti:
            play_sound("errore", self.current_tournament)
            self._dialogo_informativo(*messaggio_dei_dettagli_rimasti(rimasti))

    def _domanda_del_ritorno_di_un_girone(self):
        """Il testo della domanda di _time_machine in un girone all'italiana:
        perche' non toglie un turno solo, che cosa sparisce e che cosa resta."""
        from tournament import e_un_riposo

        torneo = self.current_tournament
        if e_a_squadre(torneo):
            return self._domanda_del_ritorno_a_squadre()
        risultati = sum(
            m.get("result") is not None and not e_un_riposo(m) for r in torneo.get("rounds", []) for m in r.get("matches", [])
        )
        parti = [
            _(
                "Vuoi riportare il torneo {name} alla preparazione? In un girone i turni nascono tutti insieme, e non se ne toglie uno solo. Spariscono il calendario, i numeri del sorteggio e tutti i risultati, con le programmazioni e i PGN delle partite. Risultati registrati: {count}. Partite con il PGN: {pgn}."
            ).format(
                name=torneo.get("name", _("Torneo Sconosciuto")),
                count=risultati,
                pgn=sum(bool(m.get("pgn")) for r in torneo.get("rounds", []) for m in r.get("matches", [])),
            ),
            _("Gli iscritti restano, compreso chi si è ritirato: potrai cambiarli, e sorteggiare di nuovo."),
            _("Per correggere un risultato c'è invece CANC sulla sua partita, in qualunque turno."),
            _("Prima Tornello fa una copia di sicurezza."),
            _("Il pulsante predefinito è No."),
        ]
        return "\n\n".join(parti)

    def _domanda_del_ritorno(self, nuovo, tolti, arrivo):
        """Il testo della domanda di _time_machine quando i turni da togliere
        sono piu' di uno, dalla 10.19.0: quanti e quali, il turno che torna
        corrente, i ritiri che si annullano, uno per riga, e il pulsante
        predefinito. nuovo e' il torneo come sara' dopo."""
        primo, ultimo = min(tolti), max(tolti)
        quali = (_("il turno {first} e il turno {last}") if len(tolti) == 2 else _("dal turno {first} al turno {last}")).format(first=primo, last=ultimo)
        parti = [
            _(
                "Vuoi tornare al turno {round} del torneo {name}? Spariscono {count} turni, {which}, con i loro abbinamenti e i loro risultati, e il turno {round} torna il turno corrente, con i suoi risultati. Questa azione è irreversibile."
            ).format(round=arrivo, name=self.current_tournament.get("name", _("Torneo Sconosciuto")), count=len(tolti), which=quali)
        ]
        # Chi e' ritirato adesso e non lo sara' piu': ha un risultato in uno
        # dei turni che spariscono, come per tanti Ctrl+Z.
        tornano = [
            self._nome_del_giocatore(giocatore.get("id"))
            for giocatore in self.current_tournament.get("players", [])
            if giocatore.get("withdrawn") and not nuovo.get("players_dict", {}).get(giocatore.get("id"), {}).get("withdrawn")
        ]
        if len(tornano) == 1:
            parti.append(
                _("Torna in gioco {name}, ritirato, che ha un risultato in uno dei turni che spariscono.").format(name=tornano[0])
            )
        elif tornano:
            parti.append("\n".join([_("Tornano in gioco i giocatori ritirati che hanno un risultato in uno dei turni che spariscono:"), *tornano]))
        parti += self._che_cosa_perdono_le_squadre(nuovo)
        parti.append(_("Il pulsante predefinito è No."))
        return "\n\n".join(parti)

    def _database_dei_giocatori(self):
        """Il database dei giocatori letto dal disco, oppure None, dopo il
        suono d'errore e un messaggio, se il file c'e' ma non si legge,
        perche' un altro programma lo tiene bloccato o perche' e' rovinato.
        Chi lo chiede lo modificherebbe e lo salverebbe: il salvataggio non
        riuscirebbe, ed e' meglio dirlo prima. Fino alla 10.13.14 il database
        illeggibile arrivava vuoto, e il primo salvataggio lo sostituiva sul
        disco con le sole schede aggiunte: nell'iscrizione e nelle finestre
        del database dalla 10.13.15, nella finalizzazione dalla 10.13.16."""
        from db_players import (
            database_non_letto,
            load_players_db,
            messaggio_database_non_letto,
        )
        from utils import play_sound

        players_db = load_players_db()
        if not database_non_letto(players_db):
            return players_db
        play_sound("errore")
        dlg = AccessibleMsgDialog(
            self,
            _("Errore"),
            messaggio_database_non_letto(players_db),
            settings=self.settings,
        )
        dlg.ShowModal()
        dlg.Destroy()
        return None

    @staticmethod
    def _esito_della_finalizzazione(riuscita, avvisi):
        """Titolo e testo della finestra che chiude la finalizzazione, oppure
        None quando basta il messaggio di successo, cioe' quando la
        finalizzazione e' riuscita e non ha niente da segnalare.
        Con degli avvisi il messaggio di successo non compare: diceva i
        giocatori aggiornati anche quando nessuno lo era, e arrivava a NVDA
        prima degli avvisi che lo smentivano. La prima riga dice com'e' andata,
        le altre sono gli avvisi."""
        if riuscita and not avvisi:
            return None
        if riuscita:
            apertura = _(
                "Il torneo è concluso e archiviato, ma non tutto è andato come al solito: leggi gli avvisi qui sotto."
            )
        else:
            apertura = _(
                "La finalizzazione non è andata fino in fondo: gli avvisi qui sotto dicono che cosa è stato fatto e che cosa no."
            )
        return _("Avvisi della finalizzazione"), "\n".join([apertura, *avvisi])

    def _mancano_partite_del_girone(self):
        """Vero se il girone aperto ha ancora partite da fare: un messaggio
        le elenca turno per turno, una per riga, e dice come si chiudono
        quelle che non si giocano piu' (issue 92, decisione di Gabriele del
        22 dicembre 2026)."""
        from reports import numeri_delle_scacchiere
        from utils import play_sound

        mancano = partite_senza_risultato(self.current_tournament)
        if not mancano:
            return False
        if e_a_squadre(self.current_tournament):
            play_sound("errore", self.current_tournament)
            self._dialogo_informativo(_("Incontri da finire"), "\n".join(self._righe_degli_incontri_che_mancano()))
            return True
        righe = [
            _("Il torneo {name} non si può ancora finalizzare. Partite senza risultato: {count}.").format(
                name=self.current_tournament.get("name", ""), count=len(mancano)
            ),
            _("Una partita che non si gioca più si chiude con un forfait, a uno dei due giocatori o a tutti e due: premi INVIO sulla partita, nel suo turno."),
        ]
        for turno, partita in mancano:
            righe.append(
                _("Turno {round}, scacchiera {board}: {white} - {black}").format(
                    round=turno.get("round"),
                    board=numeri_delle_scacchiere(turno).get(partita.get("id")),
                    white=self._nome_del_giocatore(partita.get("white_player_id")),
                    black=self._nome_del_giocatore(partita.get("black_player_id")),
                )
            )
        play_sound("errore", self.current_tournament)
        self._dialogo_informativo(_("Partite da completare"), "\n".join(righe))
        return True

    def on_finalize_tournament(self, event):
        if not self.current_tournament:
            wx.MessageBox(_("Nessun torneo attivo."), _("Errore"), wx.ICON_ERROR)
            return

        is_concluded = (
            self.current_tournament.get("concluded", False)
            if self.current_tournament
            else False
        )

        if is_concluded:
            wx.MessageBox(
                _("Il torneo è già concluso e finalizzato."), _("Errore"), wx.ICON_ERROR
            )
            return

        rounds = self.current_tournament.get("rounds", [])
        if not rounds:
            wx.MessageBox(
                _("Il torneo non è ancora iniziato."), _("Errore"), wx.ICON_ERROR
            )
            return

        if e_un_girone(self.current_tournament):
            if self._mancano_partite_del_girone():
                return
            curr_round_num = total_rounds = len(rounds)
        else:
            curr_round_num = self.current_tournament.get("current_round", 1)
            total_rounds = self.current_tournament.get("total_rounds", 0)

        if curr_round_num < total_rounds:
            wx.MessageBox(
                _(
                    "Impossibile finalizzare il torneo prima di aver completato tutti i turni previsti."
                ),
                _("Errore"),
                wx.ICON_ERROR,
            )
            return

        last_round = rounds[-1]
        for m in last_round.get("matches", []):
            if m.get("result") is None:
                wx.MessageBox(
                    _(
                        "Impossibile finalizzare il torneo: ci sono ancora partite senza risultato nell'ultimo turno."
                    ),
                    _("Errore"),
                    wx.ICON_ERROR,
                )
                return

        # La domanda nomina il torneo, come quella di Annulla Turno: il
        # database dei giocatori cambia per sempre.
        dlg = AccessibleMsgDialog(
            self,
            _("Finalizza Torneo"),
            _(
                "Sei sicuro di voler concludere definitivamente il torneo {name}? Verranno calcolati i piazzamenti finali, gli spareggi e aggiornati gli ELO nel database giocatori."
            ).format(name=self.current_tournament.get("name", _("Torneo Sconosciuto"))),
            style=wx.YES_NO,
        )
        if dlg.ShowModal() == wx.ID_YES:
            # Con il database che non si legge la finalizzazione non parte:
            # creerebbe nel database tutti gli iscritti, e il file sul disco
            # perderebbe tutti gli altri giocatori (10.13.16).
            players_db = self._database_dei_giocatori()
            if players_db is None:
                dlg.Destroy()
                return

            from finalizzazione import finalize_tournament

            # Gli avvisi della finalizzazione: giocatori che avevano gia' il torneo
            # nello storico, copie di sicurezza non riuscite, file del torneo
            # rimasto al suo posto perche' la copia in archivio non torna.
            avvisi = []
            # Le raccolte delle partite che il cestino della finestra non ha
            # preso valgono anche qui: niente domande ripetute a Windows, e
            # una rimasta va nella cartella backup prima di essere
            # sostituita (revisione della 10.19.13).
            success = finalize_tournament(
                self.current_tournament, players_db, self.active_filename, avvisi, self._raccolte_rimaste
            )
            esito = self._esito_della_finalizzazione(success, avvisi)
            if esito is None:
                # Dalla 10.13.43 il messaggio sta nella finestra accessibile
                # delle domande, con il testo da leggere con le frecce, e non
                # piu' nel MessageBox di Windows.
                dlg_riuscita = AccessibleMsgDialog(
                    self,
                    _("Successo"),
                    _(
                        "Torneo finalizzato con successo! I dati dei giocatori sono stati aggiornati."
                    ),
                    settings=self.settings,
                )
                dlg_riuscita.ShowModal()
                dlg_riuscita.Destroy()
            else:
                titolo, testo = esito
                dlg_avvisi = AccessibleMsgDialog(
                    self, titolo, testo, settings=self.settings
                )
                dlg_avvisi.ShowModal()
                dlg_avvisi.Destroy()
            if success:
                # Nessun torneo resta aperto: fino alla 10.13.9 la
                # ricostruzione dell'albero ne apriva un altro senza avviso.
                self._nessun_torneo_aperto()
                # Dopo la finestra di conferma il focus resterebbe nel vuoto:
                # lo si riporta nell'albero, sulla voce che serve subito dopo
                # aver chiuso un torneo.
                self._tree_restore_target = {"action": "start_new_tournament"}
                self.populate_tree()
                self.show_intro_message()
                self.set_status(_("Torneo concluso e archiviato."))
            else:
                # Con l'archiviazione non riuscita il torneo resta aperto, ed
                # e' gia' concluso: le voci che non valgono piu' si spengono
                # (10.21.2).
                self.update_menu_states()
        dlg.Destroy()

    def on_active_field_activated(self, item, field_active):
        from utils import format_date_locale, play_sound

        is_started = len(self.current_tournament.get("rounds", [])) > 0
        fermi = ["tournament_type", "total_rounds", "time_control", "color_board1", "bye_value"]
        if is_started and (field_active in fermi or self._campo_fermo_a_torneo_iniziato(field_active)):
            play_sound("errore")
            dlg_err = AccessibleMsgDialog(
                self,
                _("Errore"),
                _("Non è possibile modificare questo parametro a torneo iniziato."),
                settings=self.settings,
            )
            dlg_err.ShowModal()
            dlg_err.Destroy()
            return

        if field_active == "tournament_type":
            self._tipologia_nei_dati()
            return
        if self._campo_delle_squadre_nei_dati(field_active):
            return
        play_sound("apertura")
        if field_active == "total_rounds" and e_un_girone(self.current_tournament):
            testo = self._spiegazione_del_campo("rounds", self.current_tournament)
            self._dialogo_informativo(_("Numero Turni"), testo or self._spiega_i_turni_del_girone())
            return

        if field_active == "name":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il nome del torneo:"),
                _("Nome Torneo"),
                self.current_tournament["name"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                new_val = dlg.GetValue().strip()
                if new_val != self.current_tournament.get("name"):
                    # Dalla 10.19.7 il nome nuovo passa dagli stessi
                    # controlli della procedura guidata, e la raccolta delle
                    # partite di un altro torneo che ha gia' quel nome si
                    # mette in salvo (issue 66): con un rifiuto o con No il
                    # nome resta quello di prima. Il file del torneo resta
                    # quello di prima, come sempre.
                    if not self._nome_da_dati_accettato(new_val):
                        dlg.Destroy()
                        return
                    vecchio = self.current_tournament.get("name", "")
                    self.current_tournament["name"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Nome torneo: {}").format(new_val)
                    )
                    self._nome_nuovo_nel_titolo_e_nell_albero(vecchio, new_val)
                    self._save_state()
                    # Dalla 10.19.39 anche la barra di stato dice il nome
                    # nuovo, come il titolo e l'albero: fino alla 10.19.38, e
                    # gia' nella 10.0.0, teneva il messaggio di prima, per
                    # esempio quello dell'apertura del torneo, con il nome
                    # vecchio (decisione di Gabriele del 7 novembre 2026).
                    self.set_status(
                        _("Nome del torneo cambiato in '{name}'.").format(name=new_val)
                    )
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "site":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il luogo (Site):"),
                _("Luogo Torneo"),
                self.current_tournament["site"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                new_val = dlg.GetValue().strip()
                if new_val != self.current_tournament.get("site"):
                    self.current_tournament["site"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Luogo (Site): {}").format(o_nd(new_val))
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "start_date":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci la data di inizio (AAAA-MM-GG):"),
                _("Data Inizio"),
                self.current_tournament["start_date"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                val = dlg.GetValue().strip()
                if val != self.current_tournament.get("start_date"):
                    val = self._data_accettata(val, "start_date", self.current_tournament.get("end_date"))
                    # Dalla 10.19.7 la data nuova passa dagli stessi controlli
                    # della procedura guidata (issue 66): la data di inizio di
                    # un'edizione archiviata con lo stesso nome non si
                    # accetta, e il campo resta com'era. Un nome vuoto, come
                    # nella procedura, non si controlla.
                    nome = self.current_tournament.get("name", "")
                    if val is not None and (not nome or self._nome_e_inizio_accettati(nome, val)):
                        self.current_tournament["start_date"] = val
                        self.tree_ctrl.SetItemText(item, _("Data inizio: {}").format(format_date_locale(val)))
                        self._calendario_della_preparazione()
                        self._save_state()
                        play_sound("conferma")
            dlg.Destroy()
        elif field_active == "end_date":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci la data di fine (AAAA-MM-GG):"),
                _("Data Fine"),
                self.current_tournament["end_date"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                val = dlg.GetValue().strip()
                if val != self.current_tournament.get("end_date"):
                    val = self._data_accettata(val, "end_date", self.current_tournament.get("start_date"))
                    if val is not None:
                        self.current_tournament["end_date"] = val
                        self.tree_ctrl.SetItemText(item, _("Data fine: {}").format(format_date_locale(val)))
                        self._calendario_della_preparazione()
                        self._save_state()
                        play_sound("conferma")
            dlg.Destroy()
        elif field_active == "total_rounds":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il numero di turni:"),
                _("Numero Turni"),
                str(self.current_tournament.get("total_rounds", 5)),
            )
            if dlg.ShowModal() == wx.ID_OK:
                turni = self._turni_accettati(dlg.GetValue().strip())
                if turni is not None:
                    if turni != self.current_tournament.get("total_rounds"):
                        self.current_tournament["total_rounds"] = turni
                        self.tree_ctrl.SetItemText(item, _("Numero turni: {}").format(turni))
                        self._calendario_della_preparazione()
                        self._save_state()
                    play_sound("conferma")
            dlg.Destroy()
        elif field_active == "time_control":
            tc = self.current_tournament.get("time_control", {})
            tc_val = (
                tc
                if isinstance(tc, str)
                else f"{tc.get('minutes', 60)}+{tc.get('increment', 0)}"
            )
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il tempo di riflessione (es. 15+10 o 90+30 o 60+0):"),
                _("Tempo di riflessione"),
                tc_val,
            )
            if dlg.ShowModal() == wx.ID_OK:
                val = dlg.GetValue().strip()
                from stats import (
                    classify_tournament_category,
                    get_initial_elo_for_tournament,
                    parse_time_control,
                )

                tc_parsed = parse_time_control(val)
                if tc_parsed:
                    old_tc = self.current_tournament.get("time_control", {})
                    if tc_parsed != old_tc:
                        self.current_tournament["time_control"] = tc_parsed
                        cat = classify_tournament_category(
                            tc_parsed.get("minutes", 60), tc_parsed.get("increment", 0)
                        )
                        self.current_tournament["tournament_category"] = cat

                        # Ricalcola l'Elo di partenza per tutti i giocatori iscritti se il torneo non è iniziato
                        if not self.current_tournament.get("rounds"):
                            for p in self.current_tournament.get("players", []):
                                p["initial_elo"] = get_initial_elo_for_tournament(
                                    p, cat
                                )
                        self.tree_ctrl.SetItemText(
                            item, _("Tempo riflessione: {}").format(tempo_da_mostrare(self.current_tournament))
                        )
                        self._save_state()
                    play_sound("conferma")
                else:
                    play_sound("errore")
                    dlg_err = AccessibleMsgDialog(
                        self,
                        _("Errore"),
                        _("Formato non valido. Usa minuti+incremento o solo minuti."),
                        settings=self.settings,
                    )
                    dlg_err.ShowModal()
                    dlg_err.Destroy()
            dlg.Destroy()
        elif field_active == "chief_arbiter":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il nome dell'Arbitro Capo:"),
                _("Arbitro Capo"),
                self.current_tournament["chief_arbiter"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                new_val = dlg.GetValue().strip()
                if new_val != self.current_tournament.get("chief_arbiter"):
                    self.current_tournament["chief_arbiter"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Arbitro Capo: {}").format(o_nd(new_val))
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "deputy_chief_arbiters":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci i collaboratori / vice arbitri (separati da virgola):"),
                _("Collaboratori / Vice Arbitri"),
                self.current_tournament.get("deputy_chief_arbiters", ""),
            )
            if dlg.ShowModal() == wx.ID_OK:
                new_val = dlg.GetValue().strip()
                if new_val != self.current_tournament.get("deputy_chief_arbiters"):
                    self.current_tournament["deputy_chief_arbiters"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Collaboratori: {}").format(new_val or _("Nessuno"))
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "federation_code":
            dlg = wx.TextEntryDialog(
                self,
                _("Inserisci il codice della federazione ospitante (es. ITA, FRA):"),
                _("Codice Federazione"),
                self.current_tournament["federation_code"],
            )
            if dlg.ShowModal() == wx.ID_OK:
                new_val = dlg.GetValue().strip().upper()
                if new_val != self.current_tournament.get("federation_code"):
                    self.current_tournament["federation_code"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Codice Federazione: {}").format(new_val)
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "color_board1":
            choices = [
                _("Bianco (scelto dall'arbitro)"),
                _("Nero (scelto dall'arbitro)"),
                _("Casuale (scelto da {app})").format(app="Tornello"),
            ]
            dlg = wx.SingleChoiceDialog(self, *self._domanda_del_colore(self.current_tournament), choices)
            curr_raw = self.current_tournament.get(
                "initial_board1_color_setting", "white1"
            )
            curr_idx = 0
            if curr_raw == "black1":
                curr_idx = 1
            elif curr_raw == "random":
                curr_idx = 2
            dlg.SetSelection(curr_idx)
            if dlg.ShowModal() == wx.ID_OK:
                sel = dlg.GetSelection()
                val_raw = "white1"
                if sel == 1:
                    val_raw = "black1"
                elif sel == 2:
                    val_raw = "random"
                sorteggiato = self.current_tournament.pop("initial_board1_color_drawn", False)
                if sorteggiato or val_raw != self.current_tournament.get(
                    "initial_board1_color_setting"
                ):
                    self.current_tournament["initial_board1_color_setting"] = val_raw
                    col_disp = choices[sel]
                    self.tree_ctrl.SetItemText(
                        item, self._voce_del_colore(self.current_tournament, col_disp)
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()
        elif field_active == "bye_value":
            choices = ["0.0", "0.5", "1.0"]
            dlg = wx.SingleChoiceDialog(
                self,
                _("Seleziona il valore del BYE secondo la regola FIDE:"),
                _("Valore del BYE"),
                choices,
            )
            curr_str = str(self.current_tournament.get("bye_value", 0.5))
            if curr_str in choices:
                dlg.SetSelection(choices.index(curr_str))
            if dlg.ShowModal() == wx.ID_OK:
                new_val = float(dlg.GetStringSelection())
                if new_val != float(self.current_tournament.get("bye_value", 0.5)):
                    self.current_tournament["bye_value"] = new_val
                    self.tree_ctrl.SetItemText(
                        item, _("Valore del BYE: {}").format(new_val)
                    )
                    self._save_state()
                play_sound("conferma")
            dlg.Destroy()

    def on_activate_match(self, match):
        if not self.current_tournament or not match:
            return

        # Find the actual match in the currently loaded tournament to avoid referencing stale objects
        match_id = match.get("id")
        round_num = match.get("round", 1)
        actual_match = None
        for r in self.current_tournament.get("rounds", []):
            if r.get("round") == round_num:
                for m in r.get("matches", []):
                    if m.get("id") == match_id:
                        actual_match = m
                        break
                break
        if not actual_match:
            actual_match = match

        a_squadre = e_a_squadre(self.current_tournament)
        if a_squadre and self._dove_si_gioca(actual_match)[1] is None:
            self._incontro_sparito({"filepath": self.active_filename, "round": round_num, "team_match": match.get("team_match_id")})
            return
        if a_squadre and self._posto_vuoto_spiegato(actual_match):
            return
        w_id = actual_match.get("white_player_id")
        b_id = actual_match.get("black_player_id")
        if not b_id or b_id == "BYE_PLAYER_ID":
            wx.MessageBox(
                _("La partita con BYE non richiede inserimento risultati."),
                _("Info"),
                wx.ICON_INFORMATION,
            )
            return

        players_dict = self.current_tournament.get("players_dict", {})
        w_p = players_dict.get(w_id, {})
        b_p = players_dict.get(b_id, {})

        w_name = f"{w_p.get('last_name', '')} {w_p.get('first_name', '')}".strip()
        b_name = f"{b_p.get('last_name', '')} {b_p.get('first_name', '')}".strip()

        board_num = self.get_board_num(actual_match, actual_match.get("round", 1))

        pgn_text = actual_match.get("pgn", "")
        # Dalla 12.2.0 la partita puo' avere un risultato di Orologic che
        # aspetta la conferma: la finestra lo dice, col suo PGN, e non sceglie
        # niente da se' (issue 115).
        proposta = ponte_orologic.proposta(self.active_filename, actual_match)
        incarico = ponte_orologic.STATO["incarico"] if proposta else None
        if proposta:
            pgn_text = proposta["pgn"]
            # Aperta con Invio non si riapre poi da se'.
            self._proposte_mostrate.add(incarico.id)

        # Determinazione se il turno è concluso o il torneo è closed/concluded
        torneo = self.current_tournament
        is_tournament_concluded = self.current_tournament.get("concluded", False)
        is_round_concluded = False
        round_obj = next(
            (
                r
                for r in self.current_tournament.get("rounds", [])
                if r.get("round") == round_num
            ),
            None,
        )
        if round_obj:
            all_done = True
            for m in round_obj.get("matches", []):
                if (
                    m.get("result") is None
                    and m.get("black_player_id") is not None
                    and m.get("black_player_id") != "BYE_PLAYER_ID"
                ):
                    all_done = False
                    break
            if all_done:
                is_round_concluded = True

        # In un girone il risultato di un ritirato si cambia annullando prima
        # il ritiro, che decide lui i forfait.
        girone = e_un_girone(torneo)
        con_un_ritirato = girone and bool(w_p.get("withdrawn") or b_p.get("withdrawn"))
        if a_squadre:
            con_un_ritirato = self._incontro_chiuso(round_obj, actual_match)
        disable_result_change = is_tournament_concluded or is_round_concluded or con_un_ritirato

        from gui.dialogs.result_dialog import ResultDialog

        dlg = ResultDialog(
            self,
            white_name=w_name,
            black_name=b_name,
            white_id=w_id,
            black_id=b_id,
            board_num=board_num,
            current_result=actual_match.get("result"),
            schedule_info=actual_match.get("schedule_info"),
            settings=self.settings,
            pgn_text=pgn_text,
            disable_result_change=disable_result_change,
            programmata=bool(
                actual_match.get("is_scheduled") and actual_match.get("schedule_info")
            ),
            turno=round_num,
            # Di una squadra si ritira la squadra, non il giocatore.
            **({"contesto": self._contesto_della_scacchiera(round_obj, actual_match), "con_ritiro": False} if a_squadre else {}),
            **({"proposta": proposta} if proposta else {}),
            **({"arbitrabile": True} if ponte_orologic.STATO["orologic"] and actual_match.get("result") is None else {}),
        )

        if dlg.ShowModal() == wx.ID_OK:
            from utils import format_date_locale

            forfait = None
            if dlg.selected_action == "schedule":
                old_sched = actual_match.get("schedule_info", {})
                if (
                    not actual_match.get("is_scheduled")
                    or old_sched != dlg.schedule_info
                ):
                    actual_match["is_scheduled"] = True
                    actual_match["schedule_info"] = dlg.schedule_info
                    self._save_state()
                    self.set_status(
                        _("Partita pianificata per il {date} alle {time}.").format(
                            date=format_date_locale(dlg.schedule_info["date"]),
                            time=dlg.schedule_info["time"],
                        )
                    )
                else:
                    self.set_status(_("Nessuna modifica alla pianificazione."))
            elif dlg.selected_action == "unschedule":
                # Dalla 10.15.0, dal pulsante Togli programmazione della
                # finestra di programmazione, dopo la sua domanda (issue 58).
                self._registra_programmazione_tolta(actual_match, round_num, board_num)
            elif dlg.selected_action == "orologic":
                self._arbitra_con_orologic(actual_match, round_obj)
            elif dlg.selected_action == "withdraw":
                # Dalla 10.13.1 anche questa strada passa dal controllo sul
                # ritiro, con l'avviso quando i giocatori non bastano.
                if self._conferma_ritiro(dlg.withdrawn_player_id, self.active_filename):
                    self.withdraw_player(dlg.withdrawn_player_id)
                    # Dalla 10.16.1 la partita ancora senza risultato puo'
                    # ricevere subito la vittoria a tavolino dell'avversario
                    # (issue 62): il risultato segue la strada di quello
                    # scelto nella finestra, qui sotto, con il PGN che la
                    # partita aveva.
                    # In un girone il ritiro ha gia' chiuso questa partita,
                    # con tutte le altre, e il cursore ci resta.
                    if girone:
                        self._tree_restore_target = {
                            "action": "activate_match",
                            "filepath": self.active_filename,
                            "match": actual_match,
                            "round": round_num,
                            "board_num": board_num,
                        }
                    else:
                        forfait = self._proponi_forfait_dopo_il_ritiro(
                            actual_match, dlg.withdrawn_player_id
                        )
                elif self._bivio_ha_cambiato_il_torneo(torneo, round_obj):
                    dlg.Destroy()
                    return
            if dlg.selected_action is None or forfait:
                res = forfait or dlg.get_selected_result()
                if res:
                    p_text = (
                        (actual_match.get("pgn") or "").strip()
                        if forfait
                        else dlg.txt_pgn.GetValue().strip()
                    )
                    old_res = actual_match.get("result")
                    old_pgn = actual_match.get("pgn", "").strip()
                    if res != old_res or p_text != old_pgn:
                        if p_text:
                            import io

                            import chess.pgn

                            pgn_io = io.StringIO(p_text)
                            try:
                                game = chess.pgn.read_game(pgn_io)
                                if game:
                                    game.headers["Event"] = self.current_tournament.get(
                                        "name", "Torneo"
                                    )
                                    game.headers["Site"] = self.current_tournament.get(
                                        "site", "N/D"
                                    )

                                    # Dalla 10.19.70 la data del PGN incollato
                                    # resta: l'inizio del turno vale solo
                                    # quando mancano anche UTCDate e la data
                                    # della programmazione.
                                    from tournament import data_della_partita_pgn

                                    r_num = actual_match.get("round", 1)
                                    game.headers["Date"] = data_della_partita_pgn(
                                        game.headers,
                                        actual_match,
                                        self.current_tournament,
                                    )
                                    game.headers["Round"] = str(r_num)

                                    # Players
                                    game.headers["White"] = ponte_orologic.nome_nel_pgn(w_p)
                                    game.headers["Black"] = ponte_orologic.nome_nel_pgn(b_p)

                                    # Result
                                    res_map = {
                                        "1-0": "1-0",
                                        "1-F": "1-0",
                                        "0-1": "0-1",
                                        "F-1": "0-1",
                                        "1/2-1/2": "1/2-1/2",
                                    }
                                    game.headers["Result"] = res_map.get(res, "*")

                                    # Elos. Dalla correzione della issue
                                    # 78 con elo_intero_da_scrivere:
                                    # interi come prima. Un Elo null e'
                                    # il trattino, -, che lo standard del
                                    # PGN (9.1.2) da' a un giocatore senza
                                    # Elo (decisione di Gabriele del 21
                                    # dicembre 2026), e dalla issue 97
                                    # anche a chi manca. Con un Elo
                                    # null int() si sarebbe fermato qui,
                                    # ma fino alla 10.19.73 un torneo
                                    # cosi' nella finestra non si apriva.
                                    # Dalla 12.2.0 la regola e' in
                                    # elo_nel_pgn, che serve anche a Orologic.
                                    game.headers["WhiteElo"] = ponte_orologic.elo_nel_pgn(w_p)
                                    game.headers["BlackElo"] = ponte_orologic.elo_nel_pgn(b_p)
                                    if a_squadre:
                                        for nome, valore in self._intestazioni_pgn_a_squadre(round_obj, actual_match).items():
                                            game.headers[nome] = valore

                                    # Il testo da tournament.py, lo stesso
                                    # con python-chess 1.11 e 2 (issue 95).
                                    from tournament import pgn_in_testo

                                    p_text = pgn_in_testo(game)
                            except Exception as e:
                                avvisi.da_dire(
                                    None,
                                    _("La partita in PGN non si è potuta leggere: {errore}. Resta scritta come l'hai incollata, senza i dati del torneo.").format(errore=e),
                                )

                        if p_text:
                            actual_match["pgn"] = p_text
                        else:
                            actual_match.pop("pgn", None)

                        ritirati_prima = sum(bool(p.get("withdrawn")) for p in torneo.get("players", []))
                        # Il risultato l'ha scelto l'arbitro, con la proposta
                        # davanti: un forfait nato da un ritiro invece no.
                        if incarico is not None and not forfait:
                            incarico.proposto = True
                        self.apply_match_result(
                            actual_match, res, is_pgn_only=disable_result_change
                        )
                        ritirato_adesso = girone and ritirati_prima < sum(bool(p.get("withdrawn")) for p in torneo.get("players", []))
                        # Dopo un forfait la domanda sul ritiro puo' arrivare
                        # al bivio, che riporta il torneo all'iscrizione o lo
                        # elimina: allora il risultato non va annunciato.
                        if self._bivio_ha_cambiato_il_torneo(torneo, round_obj):
                            dlg.Destroy()
                            return
                        if disable_result_change:
                            self.set_status(_("Partita aggiornata con PGN."))
                        else:
                            if forfait:
                                # Il ritiro e il risultato, tutti e due nella
                                # barra di stato.
                                self.set_status(
                                    _("{name} ritirato, risultato registrato: {res}.").format(
                                        name=self._nome_del_giocatore(dlg.withdrawn_player_id),
                                        res=res,
                                    )
                                )
                            elif a_squadre:
                                self.set_status(self._stato_dopo_il_risultato(round_obj, actual_match, res))
                            elif not ritirato_adesso:
                                self.set_status(
                                    _("Risultato registrato: {res}.").format(res=res)
                                )

                            # Ricalcola la posizione ottimale per il focus
                            if round_obj:
                                round_matches = round_obj.get("matches", [])
                                round_matches_sorted = sorted(
                                    round_matches, key=lambda x: x.get("id", 0)
                                )
                                remaining_unplayed = [
                                    m
                                    for m in round_matches_sorted
                                    if m.get("result") is None
                                    and m.get("black_player_id") is not None
                                ]

                                if remaining_unplayed:
                                    next_match = next(
                                        (
                                            m
                                            for m in remaining_unplayed
                                            if m.get("id", 0)
                                            > actual_match.get("id", 0)
                                        ),
                                        remaining_unplayed[0],
                                    )
                                    # Il numero della voce su cui torna il
                                    # cursore, come nell'albero, lo da'
                                    # numeri_delle_scacchiere di reports.
                                    from reports import numeri_delle_scacchiere

                                    board_num_next = numeri_delle_scacchiere(
                                        round_obj
                                    ).get(next_match.get("id"), 1)
                                    self._tree_restore_target = {
                                        "action": "activate_match",
                                        "filepath": self.active_filename,
                                        "match": next_match,
                                        "round": round_num,
                                        "board_num": board_num_next,
                                    }
                                elif e_un_girone(self.current_tournament):
                                    self._tree_restore_target = self._voce_dopo_un_turno_del_girone()
                                else:
                                    # Turno completato
                                    tot_rounds = self.current_tournament.get(
                                        "total_rounds", 5
                                    )
                                    last_r_num = len(
                                        self.current_tournament.get("rounds", [])
                                    )
                                    if round_num == last_r_num:
                                        if round_num < tot_rounds:
                                            self._tree_restore_target = {
                                                "action": "generate_next_round_action",
                                                "filepath": self.active_filename,
                                            }
                                        else:
                                            self._tree_restore_target = {
                                                "action": "finalize_tournament_action",
                                                "filepath": self.active_filename,
                                            }
                                    else:
                                        self._tree_restore_target = {
                                            "action": "show_round_report",
                                            "filepath": self.active_filename,
                                            "round": round_num,
                                        }
                    else:
                        self.set_status(_("Nessuna modifica apportata alla partita."))

            # Rebuild tree and refresh display
            self.populate_tree()
            self.show_match_detail_verbose(actual_match, round_num, board_num)

        dlg.Destroy()

    def _voce_dopo_un_turno_del_girone(self):
        """Dove va il cursore dell'albero quando in un girone si completa un
        turno, qualunque sia: sul turno corrente, il primo con partite da
        fare, o su Finalizza il torneo se non ne resta nessuno."""
        if all(turno_completo(r) for r in self.current_tournament.get("rounds", [])):
            return {"action": "finalize_tournament_action", "filepath": self.active_filename}
        return {"action": "show_round_report", "filepath": self.active_filename, "round": self.current_tournament.get("current_round", 1)}

    def apply_match_result(self, match, result_str, is_pgn_only=False):
        if is_pgn_only:
            # Il suono della conferma lo da' la finestra del risultato, che
            # e' la sola a chiamare questo ramo con Salva PGN, quando si
            # chiude: suonarlo anche qui lo faceva sentire due volte.
            self._save_state()
            return

        result_map = {
            "1-0": (1.0, 0.0),
            "0-1": (0.0, 1.0),
            "1/2-1/2": (0.5, 0.5),
            "1-F": (1.0, 0.0),
            "F-1": (0.0, 1.0),
            "0-0F": (0.0, 0.0),
        }
        w_score, b_score = result_map.get(result_str, (0.0, 0.0))
        senza_prima = self._squadre_gia_assenti(match) if e_a_squadre(self.current_tournament) else []

        curr_round = match.get("round", self.current_tournament.get("current_round", 1))
        wp_id = match.get("white_player_id")
        bp_id = match.get("black_player_id")

        players_dict = self.current_tournament.get("players_dict", {})
        wp = players_dict.get(wp_id)
        bp = players_dict.get(bp_id)

        if wp:
            wp["results_history"] = [
                h for h in wp.get("results_history", []) if h.get("round") != curr_round
            ]
        if bp:
            bp["results_history"] = [
                h for h in bp.get("results_history", []) if h.get("round") != curr_round
            ]

        from tournament import (
            _apply_match_result_to_players,
            aggiorna_il_girone,
            ricalcola_punti_tutti_giocatori,
        )

        _apply_match_result_to_players(
            self.current_tournament, match, result_str, w_score, b_score
        )
        ricalcola_punti_tutti_giocatori(self.current_tournament)
        aggiorna_il_girone(self.current_tournament)

        # Salva lo stato dopo aver applicato il risultato
        self._save_state()

        # Gestione suoni e completamento del turno: quello della partita, che
        # in uno svizzero e' il turno corrente e in un girone uno qualunque.
        girone = e_un_girone(self.current_tournament)
        curr_round_num = curr_round if girone else self.current_tournament.get("current_round", 1)
        if girone:
            from reports import aggiorna_i_dettagli_del_girone

            aggiorna_i_dettagli_del_girone(self.current_tournament, curr_round)
        round_data = next(
            (
                r
                for r in self.current_tournament.get("rounds", [])
                if r.get("round") == curr_round_num
            ),
            None,
        )
        if round_data and all(
            m.get("result") is not None for m in round_data.get("matches", [])
        ):
            # Turno concluso: salva il report dettagliato del turno e riproduci il suono conclusivo del turno
            if not girone:
                from reports import append_completed_round_to_history_file

                append_completed_round_to_history_file(
                    self.current_tournament, curr_round_num
                )
            from utils import accoda_suono

            # Dalla 10.29.4 in fila, dopo la conferma della finestra.
            accoda_suono("conclusione_turno", self.current_tournament)
        else:
            # Riproduci il suono specifico del risultato
            from utils import accoda_suono

            accoda_suono(f"risultato_{result_str}", self.current_tournament)

        if "F" in result_str and e_a_squadre(self.current_tournament):
            self._dopo_un_forfait_a_squadre(match, senza_prima)
        elif "F" in result_str:
            forfeiting_name = (
                f"{bp['first_name']} {bp['last_name']}"
                if result_str == "1-F"
                else (
                    f"{wp['first_name']} {wp['last_name']}"
                    if result_str == "F-1"
                    else None
                )
            )
            forfeiting_id = (
                bp_id
                if result_str == "1-F"
                else (wp_id if result_str == "F-1" else None)
            )

            # Dalla 10.16.1 la domanda non si fa a chi e' gia' ritirato, per
            # esempio dopo Ritira Giocatore della finestra del risultato, che
            # propone poi il forfait (issue 62): fino alla 10.16.0 chiedeva di
            # nuovo il ritiro, e Si' lo registrava una seconda volta.
            gia_ritirato = players_dict.get(forfeiting_id, {}).get("withdrawn")
            if forfeiting_name and not gia_ritirato and girone:
                # In un girone la domanda e' una sola, e dice gia' tutto.
                if self._conferma_ritiro(forfeiting_id, self.active_filename):
                    self.withdraw_player(forfeiting_id)
            elif forfeiting_name and not gia_ritirato:
                msg = _(
                    "Il giocatore {name} si ritira definitivamente dal torneo?"
                ).format(name=forfeiting_name)
                dlg = AccessibleMsgDialog(
                    self, _("Ritiro dopo Forfait"), msg, style=wx.YES_NO
                )
                risposta = dlg.ShowModal()
                dlg.Destroy()
                # Dalla 10.13.1 anche il ritiro dopo un forfait passa dal
                # controllo sul ritiro, con l'avviso quando i giocatori non
                # bastano.
                if risposta == wx.ID_YES and self._conferma_ritiro(
                    forfeiting_id, self.active_filename
                ):
                    self.withdraw_player(forfeiting_id)

    def _proponi_forfait_dopo_il_ritiro(self, partita, ritirato_id):
        """Dopo Ritira Giocatore della finestra del risultato, dalla 10.16.1
        (issue 62): se la partita non ha ancora un risultato, chiede se
        registrare la vittoria a tavolino dell'avversario, 1 - F o F - 1
        secondo chi si e' ritirato, con Si' predefinito come la domanda
        Ritiro dopo Forfait. Restituisce il risultato da registrare, o None:
        con No la partita resta senza risultato, come fino alla 10.16.0, e il
        turno non si chiude finche' non ne riceve uno. Non chiede niente se
        anche l'avversario e' ritirato: quale risultato dare lo decide
        l'arbitro, dalla finestra."""
        if partita.get("result") is not None:
            return None
        bianco = partita.get("white_player_id")
        nero = partita.get("black_player_id")
        if ritirato_id not in (bianco, nero) or not nero:
            return None
        avversario = nero if ritirato_id == bianco else bianco
        if self.current_tournament.get("players_dict", {}).get(avversario, {}).get("withdrawn"):
            return None
        risultato, etichetta = ("F-1", "F - 1") if ritirato_id == bianco else ("1-F", "1 - F")
        dlg = AccessibleMsgDialog(
            self,
            _("Forfait dopo il Ritiro"),
            _(
                "{name} è ritirato dal torneo, e questa partita non ha ancora un risultato. Vuoi registrare la vittoria a tavolino di {opponent}, {result}? Se rispondi di no la partita resta senza risultato, e il turno non si chiude finché non ne riceve uno."
            ).format(
                name=self._nome_del_giocatore(ritirato_id),
                opponent=self._nome_del_giocatore(avversario),
                result=etichetta,
            ),
            style=wx.YES_NO,
            settings=self.settings,
        )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        return risultato if risposta == wx.ID_YES else None

    def withdraw_player(self, player_id):
        if e_un_girone(self.current_tournament):
            self._ritira_dal_girone(player_id)
            return
        players_dict = self.current_tournament.get("players_dict", {})
        player = players_dict.get(player_id)
        if player:
            player["withdrawn"] = True
            self._save_state()
            p_name = f"{player.get('last_name')} {player.get('first_name')}"
            self.set_status(
                _("Giocatore '{name}' ritirato con successo.").format(name=p_name)
            )
            from utils import accoda_suono

            accoda_suono("ritiro_giocatore", self.current_tournament)

    def _ritira_dal_girone(self, player_id):
        """Il ritiro da un girone all'italiana, dalla 10.27.0 (issue 92): le
        partite che mancano diventano forfait, e i turni che cosi' si
        completano hanno il loro file dei dettagli."""
        from reports import aggiorna_i_dettagli_del_girone
        from tournament import ritira_dal_girone
        from utils import accoda_suono

        chiuse = ritira_dal_girone(self.current_tournament, player_id)
        self._save_state()
        aggiorna_i_dettagli_del_girone(self.current_tournament)
        self.set_status(
            _("{name} ritirato. Partite chiuse a forfait: {count}.").format(name=self._nome_del_giocatore(player_id), count=chiuse)
        )
        accoda_suono("ritiro_giocatore", self.current_tournament)

    def show_player_detail(self, player):
        self.main_text.Clear()
        p_name = f"{player.get('last_name', '')} {player.get('first_name', '')}".strip()
        report = _("Scheda Giocatore: {name}\n").format(name=p_name)
        report += _("ID: {id} | Sesso: {sex} | Nazione: {fed}\n").format(
            id=player.get("id"),
            sex=player.get("gender", "M"),
            fed=player.get("federation", "ITA"),
        )
        # I due Elo con elo_intero_da_scrivere, ? per un Elo null, dalla
        # correzione della issue 78, come nell'albero.
        report += _("ELO Iniziale: {init} | ELO Attuale: {curr}\n").format(
            init=elo_intero_da_scrivere(player.get("initial_elo")),
            curr=elo_intero_da_scrivere(player.get("current_elo", 1399)),
        )
        if player.get("withdrawn"):
            report += _("Stato: RITIRATO DAL TORNEO\n")

        report += _("Storico Partite nel Torneo:\n")
        history = player.get("results_history", [])
        for entry in history:
            opp_id = entry.get("opponent_id")
            opp_p = self.current_tournament.get("players_dict", {}).get(opp_id, {})
            opp_name = (
                f"{opp_p.get('last_name', '')} {opp_p.get('first_name', '')}".strip()
                if opp_id != "BYE_PLAYER_ID"
                else "BYE"
            )
            # Localizziamo anche BYE se necessario, ma opp_name "BYE" va bene, convertiamo l'opp_name a _("BYE")
            if opp_name == "BYE":
                opp_name = _("BYE")

            report += _(
                "  Turno {round}: vs {opp} ({color}) -> Risultato: {res} (Punti: {score})\n"
            ).format(
                round=entry.get("round"),
                opp=opp_name,
                color={"white": _("Bianco"), "black": _("Nero")}.get(entry.get("color"), _("N/D")),
                res=entry.get("result"),
                score=entry.get("score"),
            )

        self.append_log(report)
        self.set_status(_("Visualizzazione scheda di {name}.").format(name=p_name))

    def start_tournament_matchmaking(self):
        from abbinamento_squadre import sorteggia_il_colore
        from tournament import abbinamento_esaurito, generate_pairings_for_round

        if not self._torneo_puo_partire(self.current_tournament):
            return
        if e_un_girone(self.current_tournament):
            self._avvia_il_girone()
            return
        if e_a_squadre(self.current_tournament):
            self._avvia_lo_svizzero_a_squadre()
            return

        # Il colore casuale si sorteggia qui, e nel torneo resta quello uscito;
        # se il turno 1 non nasce torna casuale. Fino alla 12.0.5 quello scelto
        # dal ramo Dati non lo sorteggiava nessuno, e valeva sempre Nero (issue
        # 110); quello della procedura guidata si sorteggiava alla creazione.
        torneo = self.current_tournament
        a_sorteggio = torneo.get("initial_board1_color_setting") == "random"
        if a_sorteggio:
            sorteggia_il_colore(torneo)
        matches = generate_pairings_for_round(torneo)
        if matches is not None:
            self._registra_nuovo_turno(
                matches, 1, _("Torneo iniziato. Generati abbinamenti per il Turno 1.")
            )
        elif abbinamento_esaurito(torneo):
            self._proponi_abbinamento_manuale(1)
        else:
            self._avvisa_abbinamento_fallito(torneo)
        if a_sorteggio and not torneo.get("rounds"):
            torneo["initial_board1_color_setting"] = "random"
            del torneo["initial_board1_color_drawn"]

    def _avvia_il_girone(self):
        """L'avvio di un girone all'italiana (issue 92): la finestra del
        sorteggio, e alla conferma il calendario di tutti i turni, con il
        cursore sul turno 1. Annullando, il girone resta in preparazione."""
        from gui.dialogs.sorteggio_dialog import SorteggioDialog
        from tournament import registra_il_girone
        from utils import play_sound

        dlg = SorteggioDialog(self, self.current_tournament, self.settings)
        esito = dlg.ShowModal()
        numeri = dlg.numeri_confermati
        dlg.Destroy()
        if esito != wx.ID_OK or not numeri:
            self.set_status(_("Sorteggio annullato: il girone resta in preparazione."))
            return
        turni = registra_il_girone(self.current_tournament, numeri)
        self._save_state()
        play_sound("nuovo_turno", self.current_tournament)
        self._tree_restore_target = {"action": "show_round_report", "filepath": self.active_filename, "round": 1}
        self.populate_tree()
        self.show_current_round_report()
        self.set_status(_("Girone iniziato: creato il calendario di {turni} turni.").format(turni=len(turni)))

    def _registra_nuovo_turno(self, matches, numero, stato, manuale=False):
        """Registra il turno appena abbinato, salva e mostra il turno nuovo.
        Fino alla 10.11.0 le stesse righe stavano due volte, all'avvio del
        torneo e in generate_next_round; dalla 10.12.0 servono anche al turno
        composto a mano (issue 38), e il lavoro sui dati lo fa registra_turno,
        senza wx: il turno del motore resta registrato come prima. stato e' la
        frase della barra di stato."""
        from tournament import registra_turno, registra_turno_a_squadre
        from utils import play_sound

        # Il giocatore senza avversario prende i punti previsti dal torneo:
        # prima li assegnava solo il percorso testuale. Al giocatore ritirato
        # non va scritta alcuna voce di storico per i turni che non gioca.
        # Prima gliene veniva messa una di BYE con zero punti: nel file TRF
        # diventava il codice U, cioe' bye assegnato, che per bbpPairings vale
        # il punteggio del bye e non zero. Il totale dichiarato non tornava
        # piu' con i risultati e il motore rifiutava il file con "The score
        # for player N does not match the game results", bloccando la
        # generazione del turno successivo. Ci pensa gia' engine.py, che per i
        # ritirati riempie con il codice Z i turni non giocati.
        # In un torneo a squadre matches sono le coppie di squadre.
        registra = registra_turno_a_squadre if e_a_squadre(self.current_tournament) else registra_turno
        registra(self.current_tournament, matches, numero, manuale=manuale)
        self._save_state()

        play_sound("nuovo_turno", self.current_tournament)

        # Imposta il target per ripristinare il focus del cursore sul nuovo turno
        self._tree_restore_target = {
            "action": "show_round_report",
            "filepath": self.active_filename,
            "round": numero,
        }

        self.populate_tree()
        self.show_current_round_report()
        self.set_status(stato)

    def _proponi_abbinamento_manuale(self, numero):
        """bbpPairings ha risposto che nessun abbinamento del turno rispetta i
        criteri assoluti: con i giocatori rimasti le coppie ammesse sono
        esaurite. Il regolamento lascia la decisione all'arbitro capo
        (C.04.3, articolo 1.9.3), e dalla 10.12.0 Tornello propone di comporre
        il turno a mano (issue 38). Per gli altri errori resta l'avviso di
        _avvisa_abbinamento_fallito."""
        from utils import play_sound

        play_sound("errore", self.current_tournament)
        messaggio = _(
            "bbpPairings non ha trovato nessun abbinamento del turno {turno} che rispetti i criteri assoluti del sistema svizzero: con i giocatori rimasti, ogni combinazione ripeterebbe un incontro già giocato, darebbe un secondo bye a chi l'ha già avuto o farebbe incontrare due giocatori che devono avere lo stesso colore.\n\n"
            "In questo caso il regolamento FIDE (C.04.3, articolo 1.9.3) lascia la decisione all'arbitro capo. Puoi comporre a mano gli abbinamenti del turno {turno}: con non più di 16 giocatori attivi Tornello propone le coppie da cui partire, e segnala sempre gli incontri ripetuti, i bye e i colori fuori regola, che restano avvertimenti e non divieti. Prima di registrare il turno viene creata una copia di sicurezza, e nell'albero il turno si chiamerà Turno {turno}, abbinamenti manuali.\n\n"
            "Vuoi comporre a mano il turno {turno}? Se rispondi No il torneo resta com'è."
        ).format(turno=numero)
        if e_a_squadre(self.current_tournament):
            messaggio = self._domanda_della_composizione_a_squadre(numero)
        dlg = AccessibleMsgDialog(
            self,
            _("Nessun abbinamento valido"),
            messaggio,
            style=wx.YES_NO,
            settings=self.settings,
        )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        if risposta != wx.ID_YES:
            self.set_status(
                _("Turno {turno} non abbinato: il torneo resta com'era.").format(
                    turno=numero
                )
            )
            return

        from gui.dialogs.manual_pairing_dialog import ManualPairingDialog

        dlg = ManualPairingDialog(self, self.current_tournament, numero, self.settings)
        esito = dlg.ShowModal()
        coppie = dlg.coppie_confermate
        dlg.Destroy()
        if esito != wx.ID_OK or not coppie:
            self.set_status(
                _(
                    "Composizione manuale annullata: il turno {turno} non è stato registrato."
                ).format(turno=numero)
            )
            return
        self._registra_turno_manuale(coppie, numero)

    def _registra_turno_manuale(self, coppie, numero):
        """Registra le coppie confermate nella finestra di composizione. Prima
        fa la copia di sicurezza pre_turno_manuale; se non riesce, chiede se
        registrare lo stesso, con il No predefinito."""
        from turno_manuale import crea_partite_turno_manuale, valida_turno_manuale
        from turno_manuale_squadre import RegoleDelleSquadre
        from utils import create_backup, play_sound

        regole = RegoleDelleSquadre(self.current_tournament, numero) if e_a_squadre(self.current_tournament) else None
        errori, _avvertimenti = regole.valida_turno_manuale(coppie) if regole else valida_turno_manuale(self.current_tournament, coppie)
        if errori:
            play_sound("errore", self.current_tournament)
            self._dialogo_informativo(_("Turno non registrato"), "\n".join(errori))
            return
        if not create_backup(self.active_filename, "pre_turno_manuale"):
            dlg = AccessibleMsgDialog(
                self,
                _("Copia di sicurezza non riuscita"),
                _(
                    "Non è stato possibile creare la copia di sicurezza del torneo prima del turno composto a mano. Registrare lo stesso il turno {turno}? Il pulsante predefinito è No."
                ).format(turno=numero),
                style=wx.YES_NO,
                settings=self.settings,
                no_predefinito=True,
            )
            risposta = dlg.ShowModal()
            dlg.Destroy()
            if risposta != wx.ID_YES:
                return
        partite = regole.ordina_coppie(coppie) if regole else crea_partite_turno_manuale(self.current_tournament, coppie, numero)
        self._registra_nuovo_turno(
            partite,
            numero,
            _("Registrati gli abbinamenti composti a mano del Turno {num}.").format(
                num=numero
            ),
            manuale=True,
        )

    def _avvisa_abbinamento_fallito(self, torneo):
        """
        Spiega all'utente perche' gli abbinamenti non sono stati generati.

        Prima il fallimento arrivava come eccezione al gestore globale e
        l'utente vedeva il messaggio di errore imprevisto con il rimando a
        error.log, senza alcuna indicazione utile.
        """
        from tournament import motivo_ultimo_fallimento

        motivo = motivo_ultimo_fallimento(torneo)
        messaggio = _("Non è stato possibile generare gli abbinamenti del turno.")
        if motivo:
            messaggio += _("\n\nMotivo: {reason}").format(reason=motivo)
        messaggio += _(
            "\n\nIl torneo non è stato modificato. Se il problema dipende da un "
            "risultato inserito per errore nei turni precedenti, puoi correggerlo "
            "e riprovare, oppure tornare indietro con la Time Machine."
        )
        from utils import play_sound

        play_sound("errore", torneo)
        dlg = AccessibleMsgDialog(
            self, _("Abbinamenti non generati"), messaggio, settings=self.settings
        )
        dlg.ShowModal()
        dlg.Destroy()

    def generate_next_round(self):
        """Genera gli abbinamenti per il turno successivo se il turno corrente è concluso."""
        if not self.current_tournament:
            return

        rounds = self.current_tournament.get("rounds", [])
        curr_round = self.current_tournament.get("current_round", 1)
        tot_rounds = self.current_tournament.get("total_rounds", 5)

        # Un girone ha gia' tutti i suoi turni, e l'abbinatore svizzero ne
        # aggiungerebbe uno al calendario.
        if e_un_girone(self.current_tournament) or curr_round >= tot_rounds:
            wx.MessageBox(
                _("Il torneo ha già raggiunto il numero massimo di turni previsto."),
                _("Errore"),
                wx.ICON_ERROR,
            )
            return

        r_curr = next((r for r in rounds if r.get("round") == curr_round), None)
        if r_curr:
            for m in r_curr.get("matches", []):
                if m.get("result") is None and m.get("black_player_id") is not None:
                    wx.MessageBox(
                        _(
                            "Impossibile generare il turno successivo: ci sono ancora partite senza risultato nel turno corrente."
                        ),
                        _("Errore"),
                        wx.ICON_ERROR,
                    )
                    return

        next_round_num = curr_round + 1
        if e_a_squadre(self.current_tournament):
            self._abbina_le_squadre(next_round_num, _("Generati abbinamenti per il Turno {num}.").format(num=next_round_num))
            return

        from tournament import abbinamento_esaurito, generate_pairings_for_round

        self.current_tournament["current_round"] = next_round_num

        next_matches = generate_pairings_for_round(self.current_tournament)
        if next_matches is None:
            self.current_tournament["current_round"] = curr_round
            # Dalla 10.12.0 l'esaurimento delle coppie ha la sua strada, la
            # composizione manuale; gli altri errori restano un avviso.
            if abbinamento_esaurito(self.current_tournament):
                self._proponi_abbinamento_manuale(next_round_num)
            else:
                self._avvisa_abbinamento_fallito(self.current_tournament)
            return

        self._registra_nuovo_turno(
            next_matches,
            next_round_num,
            _("Generati abbinamenti per il Turno {num}.").format(num=next_round_num),
        )

    def on_export_ics(self, event):
        if not self.current_tournament:
            return
        from utils import play_sound

        # Controlla se ci sono partite pianificate
        has_scheduled = False
        for r in self.current_tournament.get("rounds", []):
            for m in r.get("matches", []):
                if m.get("is_scheduled") and m.get("schedule_info"):
                    sched = m["schedule_info"]
                    if sched.get("date") and sched.get("time"):
                        has_scheduled = True
                        break
            if has_scheduled:
                break

        if not has_scheduled:
            # Dalla 10.20.3 (issue 74) i due messaggi dell'esportazione sono
            # quelli accessibili delle altre finestre, con il loro suono.
            play_sound("errore", self.current_tournament)
            self._dialogo_informativo(_("Esporta Calendario"), _("Non ci sono partite pianificate in questo torneo."))
            return

        # Il nome ripulito, come quello degli altri report: cosi' il calendario
        # salvato con il nome proposto e' un file del torneo per
        # utils.file_del_torneo, e l'eliminazione e la finalizzazione lo
        # trovano. Fino alla 10.13.46 il nome del torneo entrava cosi' com'era,
        # con gli spazi, e il calendario non si riconosceva (issue 67).
        # Dalla 10.20.3 (issue 74) la finestra si apre nella cartella dei
        # report del torneo: l'eliminazione e la finalizzazione riconoscono il
        # calendario soltanto li'. Fino alla 10.20.2 Windows proponeva
        # l'ultima cartella usata, da un programma qualunque.
        from reports import cartella_dei_report
        from utils import sanitize_filename

        nome_ripulito = sanitize_filename(self.current_tournament.get("name", "Torneo_Senza_Nome"))
        default_filename = f"Tornello - {nome_ripulito} - Calendario.ics"
        dlg = wx.FileDialog(
            self,
            _("Salva file iCalendar (.ics)"),
            wildcard="iCalendar files (*.ics)|*.ics",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
            defaultDir=cartella_dei_report(self.current_tournament),
            defaultFile=default_filename,
        )

        if dlg.ShowModal() == wx.ID_OK:
            path = dlg.GetPath()
            from reports import generate_ics_content

            try:
                ics_content, partite_saltate = generate_ics_content(
                    self.current_tournament
                )
                # Le righe finiscono gia' con CR LF, come vuole RFC 5545:
                # newline="" le scrive come sono. Fino alla 10.13.26 il file
                # si apriva con newline="\r\n", che aggiungeva un secondo CR a
                # ogni riga.
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(ics_content)
                # Con una partita sola la frase va al singolare: fino alla
                # 10.13.27 diceva 1 partite pianificate non ci sono entrate.
                if len(partite_saltate) == 1:
                    self.set_status(
                        _("Calendario esportato in '{path}', ma una partita pianificata non c'è entrata: la sua data non è leggibile.").format(
                            path=os.path.basename(path)
                        )
                    )
                elif partite_saltate:
                    self.set_status(
                        _("Calendario esportato in '{path}', ma {n} partite pianificate non ci sono entrate: la loro data non è leggibile.").format(
                            path=os.path.basename(path), n=len(partite_saltate)
                        )
                    )
                else:
                    self.set_status(
                        _("Calendario esportato con successo in '{path}'.").format(
                            path=os.path.basename(path)
                        )
                    )
                play_sound("conferma")
            except Exception as e:
                play_sound("errore", self.current_tournament)
                self._dialogo_informativo(_("Errore"), _("Errore durante l'esportazione: {e}").format(e=_descrizione_del_motivo(e)))
        dlg.Destroy()

    def find_active_tree_item_by_action(self, action):
        action_map = {
            "show_data": getattr(self, "node_dati", None),
            "show_players": getattr(self, "node_partecipanti", None),
            "show_matches": getattr(self, "node_partite", None),
            "show_matches_unscheduled": getattr(self, "node_non_pianificate", None),
            "show_matches_scheduled": getattr(self, "node_pianificate", None),
            "show_matches_concluded": getattr(self, "node_concluse", None),
        }
        return action_map.get(action)
