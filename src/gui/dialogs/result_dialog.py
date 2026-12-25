import builtins
import datetime

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from gironi import e_un_girone
from gui.settings import applica_tema_a_tutti
from utils import format_date_locale

_ = getattr(builtins, "_", lambda s: s)

# Dalla 10.6.3 le finestre prendono la misura dal contenuto, dentro lo
# schermo, e scorrono se non ci stanno (issue 49): con i caratteri di Windows
# al 150 per cento, o con quelli dei dialoghi grandi, i pulsanti finivano
# fuori. Queste sono le misure che le due finestre avevano al 100 per cento,
# e restano come minimo. La programmazione cresce in altezza con i giorni
# proposti: il minimo e' quello dei quattro giorni che propone sempre.
MISURA_PROGRAMMAZIONE = (242, 435)
MISURA_RISULTATO = (457, 547)


def frecce_in_tondo(riquadro, pulsanti):
    """Le frecce nel gruppo di pulsanti di scelta di un riquadro: portano
    alla voce precedente o alla seguente e la scelgono, e dall'ultima tornano
    alla prima, e viceversa.

    Dalla 10.6.4 i pulsanti sono figli del loro riquadro (issue 49), e wxMSW
    tratta allora le frecce come il tabulatore: dal primo risultato la
    freccia su finiva su Conferma Risultato, dal primo giorno della
    programmazione su Conferma, e dall'ultima voce la freccia giu' usciva
    dal gruppo. Fino alla 10.6.3 giravano in tondo, e dalla 10.13.40 lo
    rifanno. wx trasforma le frecce in un evento di navigazione, che arriva
    per primo al riquadro: e' li' che si intercettano, e il tabulatore
    prosegue per la sua strada. La scelta viene prima del fuoco, cosi' lo
    screen reader dice la voce gia' selezionata. Contano soltanto gli
    eventi nati dal riquadro, come quelli delle frecce: quello che wxMSW
    manda quando si spegne il controllo con il fuoco nasce dal controllo, e
    non deve scegliere la voce seguente."""

    def alla_freccia(event):
        if event.GetEventObject() is not riquadro or event.IsFromTab() or event.IsWindowChange():
            event.Skip()
            return
        fuoco = wx.Window.FindFocus()
        attivi = [p for p in pulsanti if p.IsEnabled()]
        posizione = next((i for i, p in enumerate(attivi) if p is fuoco), None)
        if posizione is None:
            event.Skip()
            return
        passo = 1 if event.GetDirection() else -1
        arrivo = attivi[(posizione + passo) % len(attivi)]
        arrivo.SetValue(True)
        arrivo.SetFocus()

    riquadro.Bind(wx.EVT_NAVIGATION_KEY, alla_freccia)


def domanda_togli_programmazione(scacchiera, bianco, nero, programmazione):
    """La domanda che precede la programmazione tolta, la stessa dal
    pulsante Togli programmazione e da CANC nell'albero, dalla 10.15.0
    (issue 58): nomina la scacchiera, i giocatori, giorno e ora, e dice che
    il pulsante predefinito e' No."""
    programmazione = programmazione or {}
    return (
        _(
            "Vuoi togliere la programmazione della scacchiera {board}, {white} contro {black}, per {date} alle {time}? La partita resta da giocare, senza giorno, ora, sala e arbitro."
        ).format(
            board=scacchiera,
            white=bianco,
            black=nero,
            date=format_date_locale(programmazione.get("date")),
            time=programmazione.get("time"),
        )
        + "\n\n"
        + _("Il pulsante predefinito è No.")
    )


def giorni_del_turno_di_un_girone(torneo, turno, oggi):
    """I giorni proposti per programmare una partita di un girone
    all'italiana, e quello gia' scelto. Le partite si programmano in tutti i
    turni (issue 92), e una partita si puo' rinviare o anticipare: i giorni
    sono quelli del turno, trentuno al massimo, con i tre dopo la sua fine, e
    i primi da oggi, fino a tre giorni dopo la fine del torneo, che riempiono
    i posti fino a trentuno. Se il turno i posti li prende quasi tutti, i
    giorni prima del suo inizio sono lo stesso dieci: quelli del turno non si
    tolgono mai. Per un turno lontano restano quindi due gruppi, i prossimi
    giorni e quelli del turno; se fra i due ne mancano cinque o meno, ci sono
    anche quelli. Il giorno scelto e' il primo del turno, o oggi se il turno
    e' gia' cominciato. None se il turno non ha date."""
    periodo = next((rd for rd in torneo.get("round_dates", []) if rd.get("round") == turno), None)
    try:
        inizio = datetime.date.fromisoformat(periodo["start_date"])
        fine = datetime.date.fromisoformat(periodo["end_date"])
    except (KeyError, TypeError, ValueError):
        return None
    try:
        fine_del_torneo = datetime.date.fromisoformat(torneo["end_date"])
    except (KeyError, TypeError, ValueError):
        fine_del_torneo = fine

    def da(primo, fino):
        """Trentuno giorni al massimo da primo, fino a tre dopo fino. Con le
        differenze e non con le somme: una fine al 9999-12-31, piu' tre
        giorni, fermerebbe datetime (issue 76)."""
        fino = max(fino, oggi)
        ultimo = fino + min(datetime.timedelta(days=3), datetime.date.max - fino)
        return [primo + datetime.timedelta(days=n) for n in range(min((ultimo - primo).days, 30) + 1)]

    del_turno = da(max(inizio, oggi), fine) if fine >= oggi else []
    prima_del_turno = max((inizio - oggi).days, 0)
    posti = max(31 - len(del_turno), min(prima_del_turno, 10))
    if 0 < prima_del_turno - posti <= 5:
        posti = prima_del_turno
    prossimi = [giorno for giorno in da(oggi, max(fine, fine_del_torneo)) if giorno not in del_turno]
    return sorted(del_turno + prossimi[:posti]), del_turno[0] if del_turno else oggi


class ScheduleDialog(wx.Dialog):
    """
    Finestra di dialogo modale per la pianificazione dettagliata di una partita.
    Permette di selezionare una data da una lista di radio button (da oggi a 3 giorni dopo la scadenza del turno),
    l'ora e i minuti con step da 5, l'indirizzo della sala o l'URL dell'incontro, e il nome dell'arbitro designato.
    Dalla 10.15.0, per una partita gia' programmata, il pulsante Togli
    programmazione la toglie, dopo una domanda con No predefinito, e chiude
    la finestra con wx.ID_DELETE (issue 58): la toglie poi chi ha aperto la
    finestra. scacchiera, bianco e nero servono alla domanda. turno e' il
    turno della partita, che in un girone all'italiana puo' non essere quello
    corrente.
    """

    def __init__(self, parent, schedule_info, settings, tournament_data, programmata=False, scacchiera=None, bianco="", nero="", turno=None):
        super().__init__(
            parent,
            title=_("Pianificazione Partita"),
            style=STILE_ADATTABILE,
        )
        self.settings = settings
        self.schedule_info = schedule_info or {}
        self.tournament_data = tournament_data or {}
        self.programmata = programmata
        self.scacchiera = scacchiera
        self.bianco = bianco
        self.nero = nero
        self.turno = turno
        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, MISURA_PROGRAMMAZIONE)

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # 1. Calcolo intervallo date (da oggi fino a scadenza turno + 3 giorni)
        from datetime import date

        today = date.today()

        current_round_num = self.tournament_data.get("current_round", 1)
        round_dates_info = self.tournament_data.get("round_dates", [])
        current_round_period_info = next(
            (rd for rd in round_dates_info if rd.get("round") == current_round_num),
            None,
        )

        end_date = None
        if current_round_period_info and current_round_period_info.get("end_date"):
            try:
                end_date = datetime.datetime.strptime(
                    current_round_period_info.get("end_date"), "%Y-%m-%d"
                ).date()
            except ValueError:
                pass

        if not end_date and self.tournament_data.get("end_date"):
            try:
                end_date = datetime.datetime.strptime(
                    self.tournament_data.get("end_date"), "%Y-%m-%d"
                ).date()
            except ValueError:
                pass

        if not end_date:
            end_date = today + datetime.timedelta(days=7)

        # Dalla correzione della issue 76 il tetto dei trenta giorni da oggi
        # vale prima di sommare i tre giorni alla fine del turno: con la fine
        # al 9999-12-31, l'ultimo giorno che datetime sa scrivere, tre giorni
        # dopo non ci sono, e fino alla 10.19.73 la finestra andava in
        # OverflowError. I giorni proposti sono quelli di prima.
        limit_date = min(end_date, today + datetime.timedelta(days=27))
        limit_date = limit_date + datetime.timedelta(days=3)
        limit_date = max(limit_date, today + datetime.timedelta(days=3))

        dates_list = []
        curr = today
        while curr <= limit_date:
            dates_list.append(curr)
            curr += datetime.timedelta(days=1)

        gia_scelto = today
        if e_un_girone(self.tournament_data):
            del_girone = giorni_del_turno_di_un_girone(self.tournament_data, self.turno or current_round_num, today)
            if del_girone:
                dates_list, gia_scelto = del_girone

        # Box di selezione giorno. Dalla 10.6.4 i controlli dei tre riquadri
        # sono figli del riquadro e non del pannello, come vuole wxPython: e'
        # da li' che lo screen reader ricava il nome del gruppo, e all'apertura
        # non compare piu' un avviso per controllo (issue 49). Ogni riquadro
        # nasce subito prima dei suoi controlli, quindi l'ordine del tasto Tab
        # resta quello di prima, e i pulsanti dei giorni restano un gruppo solo
        # perche' sono tutti figli dello stesso riquadro.
        sb_date = wx.StaticBox(panel, label=_("Seleziona Giorno"))
        sbs_date = wx.StaticBoxSizer(sb_date, wx.VERTICAL)

        self.radio_buttons = []
        first = True

        curr_date_str = self.schedule_info.get("date")
        curr_date = None
        if curr_date_str:
            try:
                curr_date = datetime.datetime.strptime(curr_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass
        # Una programmazione vecchia, di un giorno che non si propone piu',
        # lascia la scelta di partenza. Fino alla 12.0.4 valeva soltanto nei
        # gironi: in uno svizzero nessun giorno era scelto, e confermando la
        # partita passava a oggi senza dirlo (issue 104).
        if curr_date not in dates_list:
            curr_date = None

        for d in dates_list:
            style = wx.RB_GROUP if first else 0
            lbl = format_date_locale(d)
            rb = wx.RadioButton(sb_date, label=lbl, style=style)
            rb.Bind(wx.EVT_SET_FOCUS, self.on_rb_focus)

            if curr_date:
                rb.SetValue(d == curr_date)
            else:
                rb.SetValue(d == gia_scelto)

            sbs_date.Add(rb, 0, wx.ALL | wx.EXPAND, 4)
            self.radio_buttons.append((d, rb))
            first = False

        frecce_in_tondo(sb_date, [rb for _d, rb in self.radio_buttons])
        vbox.Add(sbs_date, 0, wx.EXPAND | wx.ALL, 15)

        # 2. Selezione Ora e Minuti
        sb_time = wx.StaticBox(panel, label=_("Seleziona Ora"))
        sbs_time = wx.StaticBoxSizer(sb_time, wx.HORIZONTAL)

        lbl_hour = wx.StaticText(sb_time, label=_("Ora:"))
        self.choice_hour = wx.Choice(sb_time, choices=[f"{h:02d}" for h in range(24)])
        self.choice_hour.Bind(wx.EVT_SET_FOCUS, self.on_choice_focus)
        self.choice_hour.Bind(wx.EVT_CHOICE, self.on_choice_changed)

        lbl_min = wx.StaticText(sb_time, label=_("Minuto:"))
        self.choice_min = wx.Choice(
            sb_time, choices=[f"{m:02d}" for m in range(0, 60, 5)]
        )
        self.choice_min.Bind(wx.EVT_SET_FOCUS, self.on_choice_focus)
        self.choice_min.Bind(wx.EVT_CHOICE, self.on_choice_changed)

        curr_time_str = self.schedule_info.get("time", "15:00")
        c_hour, c_min = "15", "00"
        if ":" in curr_time_str:
            parts = curr_time_str.split(":")
            if len(parts) == 2:
                c_hour, c_min = parts[0], parts[1]
                try:
                    m_val = int(c_min)
                    m_val = 5 * round(m_val / 5)
                    if m_val >= 60:
                        m_val = 55
                    c_min = f"{m_val:02d}"
                except ValueError:
                    pass

        self.choice_hour.SetStringSelection(c_hour)
        self.choice_min.SetStringSelection(c_min)

        sbs_time.Add(lbl_hour, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sbs_time.Add(self.choice_hour, 1, wx.RIGHT, 15)
        sbs_time.Add(lbl_min, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sbs_time.Add(self.choice_min, 1)

        vbox.Add(sbs_time, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # 3. Campi Sala/URL e Arbitro
        sb_details = wx.StaticBox(panel, label=_("Dettagli Sede e Arbitro"))
        sbs_details = wx.StaticBoxSizer(sb_details, wx.VERTICAL)

        lbl_room = wx.StaticText(sb_details, label=_("Sala / URL:"))
        self.txt_room = wx.TextCtrl(sb_details)
        self.txt_room.SetValue(self.schedule_info.get("channel", ""))
        self.txt_room.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)

        # Dalla 10.2.0 chi programma dice se l'arbitro serve. La casella viene
        # prima del campo nell'ordine di tabulazione, ed e' creata prima della
        # sua etichetta, cosi' il campo tiene la propria; attiva, spegne il
        # campo. Le programmazioni vecchie con scritto Non necessario la
        # trovano gia' attiva.
        from stats import arbitro_non_necessario

        non_serve = arbitro_non_necessario(self.schedule_info)
        self.chk_no_arbiter = wx.CheckBox(sb_details, label=_("Arbitro non necessario"))
        self.chk_no_arbiter.SetValue(non_serve)
        self.chk_no_arbiter.Bind(wx.EVT_CHECKBOX, self.on_no_arbiter)
        self.chk_no_arbiter.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)

        lbl_arbiter = wx.StaticText(sb_details, label=_("Arbitro designato:"))
        self.txt_arbiter = wx.TextCtrl(sb_details)
        self.txt_arbiter.SetValue(
            "" if non_serve else self.schedule_info.get("arbiter", "")
        )
        self.txt_arbiter.Enable(not non_serve)
        self.txt_arbiter.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)

        sbs_details.Add(lbl_room, 0, wx.TOP | wx.BOTTOM, 2)
        sbs_details.Add(self.txt_room, 0, wx.EXPAND | wx.BOTTOM, 8)
        sbs_details.Add(self.chk_no_arbiter, 0, wx.BOTTOM, 8)
        sbs_details.Add(lbl_arbiter, 0, wx.TOP | wx.BOTTOM, 2)
        sbs_details.Add(self.txt_arbiter, 0, wx.EXPAND)

        vbox.Add(sbs_details, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # Pulsanti OK e Annulla. Dalla 10.15.0 prima di Annulla c'e' Togli
        # programmazione, acceso solo per una partita gia' programmata e mai
        # predefinito (issue 58): nato prima di Annulla, nel tasto Tab viene
        # subito dopo i dettagli. Come Annulla e Conferma, non suona quando
        # ci si arriva.
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_togli = wx.Button(panel, label=_("Togli programmazione"))
        self.btn_togli.Bind(wx.EVT_BUTTON, self.on_togli)
        self.btn_togli.Enable(bool(self.programmata))
        btn_cancel = wx.Button(panel, wx.ID_CANCEL, _("Annulla"))
        btn_ok = wx.Button(panel, wx.ID_OK, _("Conferma"))
        btn_ok.SetDefault()

        btn_sizer.Add(self.btn_togli, 0, wx.RIGHT, 10)
        btn_sizer.Add(btn_cancel, 0, wx.RIGHT, 10)
        btn_sizer.Add(btn_ok, 0)
        vbox.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        panel.SetSizer(vbox)

        # Associazione tasti
        panel.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.txt_room.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.chk_no_arbiter.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.txt_arbiter.Bind(wx.EVT_KEY_DOWN, self.on_key_down)

    def on_no_arbiter(self, event):
        self.txt_arbiter.Enable(not self.chk_no_arbiter.GetValue())
        event.Skip()

    def on_togli(self, event):
        """Togli programmazione: con Si' la finestra si chiude con
        wx.ID_DELETE, con No resta aperta com'era. Suoni non ne fa: la
        programmazione tolta la suona chi la toglie."""
        if not self.programmata:
            return
        from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog

        dlg = AccessibleMsgDialog(
            self,
            _("Togli programmazione"),
            domanda_togli_programmazione(self.scacchiera, self.bianco, self.nero, self.schedule_info),
            style=wx.YES_NO,
            settings=self.settings,
            no_predefinito=True,
        )
        risposta = dlg.ShowModal()
        dlg.Destroy()
        if risposta == wx.ID_YES:
            self.EndModal(wx.ID_DELETE)

    def apply_theme(self):
        # Dalla 10.13.58 il tema arriva a tutti i controlli, riquadri e
        # pulsanti compresi (issue 68): fino alla 10.13.57 lo riceveva la sola
        # finestra, e i giorni restavano neri sullo sfondo dei dialoghi.
        applica_tema_a_tutti(self, self.settings)

    # Issue 48, la campanella era troppo invadente. Dalla 10.3.0 le scelte
    # hanno un bip la cui altezza dice la posizione della voce, un semitono
    # per voce; dalla 10.3.1 i controlli hanno una sinusoide brevissima.

    def on_rb_focus(self, event):
        rb = event.GetEventObject()
        rb.SetValue(True)
        from utils import bip_di_scelta

        indice = next(
            (i for i, (_d, r) in enumerate(self.radio_buttons) if r is rb), 0
        )
        bip_di_scelta(indice, len(self.radio_buttons), self.tournament_data)
        event.Skip()

    def on_choice_focus(self, event):
        self._bip_della_scelta(event.GetEventObject())
        event.Skip()

    def on_choice_changed(self, event):
        self._bip_della_scelta(event.GetEventObject())
        event.Skip()

    def _bip_della_scelta(self, scelta):
        from utils import bip_di_scelta

        indice = scelta.GetSelection()
        if indice != wx.NOT_FOUND:
            bip_di_scelta(indice, scelta.GetCount(), self.tournament_data)

    def on_control_focus(self, event):
        from utils import play_sound

        play_sound("controllo_programmazione", self.tournament_data)
        event.Skip()

    # Gli esiti, conferma e annullamento, non li suona questa finestra ma
    # on_schedule della ResultDialog, che la apre: dalla 10.6.2 non c'e' piu'
    # un EndModal che suonava l'annullamento una seconda volta.

    def on_key_down(self, event):
        key = event.GetKeyCode()
        if key == wx.WXK_RETURN or key == wx.WXK_NUMPAD_ENTER:
            self.EndModal(wx.ID_OK)
        elif key == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
        else:
            event.Skip()

    def get_schedule_info(self):
        selected_date = None
        for d, rb in self.radio_buttons:
            if rb.GetValue():
                selected_date = d.strftime("%Y-%m-%d")
                break
        if not selected_date:
            import datetime

            selected_date = datetime.date.today().strftime("%Y-%m-%d")

        selected_time = f"{self.choice_hour.GetStringSelection()}:{self.choice_min.GetStringSelection()}"
        non_serve = self.chk_no_arbiter.GetValue()
        # Con la casella attiva il campo porta la dicitura, cosi' resoconti,
        # albero e console, che leggono solo il campo, dicono Non necessario;
        # l'indicatore e' quello che conta per l'AR del pie' di pagina.
        return {
            "date": selected_date,
            "time": selected_time,
            "channel": self.txt_room.GetValue().strip(),
            "arbiter": _("Non necessario")
            if non_serve
            else self.txt_arbiter.GetValue().strip(),
            "arbiter_not_needed": non_serve,
        }


class ResultDialog(wx.Dialog):
    """
    Finestra di dialogo modale per inserire o variare il risultato di una partita.
    Presenta opzioni radio verticali ampie e ben spaziate personalizzate con i nomi dei giocatori.
    Navigando con Tab o Frecce, la selezione del risultato si attiva automaticamente.
    Invio conferma direttamente la scelta, Esc annulla tutto.
    """

    def __init__(
        self,
        parent,
        white_name,
        black_name,
        white_id,
        black_id,
        board_num,
        current_result,
        schedule_info,
        settings,
        pgn_text="",
        disable_result_change=False,
        programmata=False,
        turno=None,
        contesto="",
        con_ritiro=True,
        proposta=None,
        arbitrabile=False,
    ):
        """programmata dice se la partita ha gia' una programmazione: dalla
        10.15.0 la finestra di programmazione accende allora il pulsante
        Togli programmazione (issue 58). turno e' il turno della partita, da
        cui la finestra di programmazione prende i giorni da proporre.
        contesto e' una riga in piu' sopra i giocatori, che in un torneo a
        squadre dice l'incontro; senza con_ritiro il pulsante Ritira
        Giocatore non c'e', perche' li' si ritira la squadra (issue 92).
        Dalla 12.2.0 proposta e' il risultato mandato da Orologic, come lo da'
        ponte_orologic.proposta: la finestra lo dice nel titolo e in un testo
        in cima, che ha il fuoco all'apertura, ma non sceglie nessuna voce, e
        una partita tornata senza mosse offre solo i tre forfait. arbitrabile
        accende il pulsante Arbitra con Orologic (issue 115)."""
        title = _("Risultato Scacchiera {num}").format(num=board_num)
        if proposta:
            # Senza mosse non si propone nessun vincitore (decisione 11.8 della
            # issue 115). Il titolo e' la prima cosa che si sente: dice anche
            # se alla domanda di Orologic non c'era stata risposta.
            if proposta["senza_mosse"] and proposta["confermato"]:
                title = _("Risultato Scacchiera {num}, da Orologic senza mosse")
            elif proposta["senza_mosse"]:
                title = _("Risultato Scacchiera {num}, da Orologic senza mosse, non confermato")
            elif proposta["confermato"]:
                title = _("Risultato Scacchiera {num}, Orologic propone {risultato}")
            else:
                title = _("Risultato Scacchiera {num}, Orologic propone {risultato}, non confermato")
            title = title.format(num=board_num, risultato=proposta["risultato"])
        super().__init__(
            parent,
            title=title,
            style=STILE_ADATTABILE,
        )

        self.settings = settings
        self.white_name = white_name
        self.black_name = black_name
        self.white_id = white_id
        self.black_id = black_id
        self.board_num = board_num
        self.current_result = current_result
        self.schedule_info = schedule_info or {}
        self.pgn_text = pgn_text or ""
        self.disable_result_change = disable_result_change
        self.programmata = programmata
        self.turno = turno
        self.contesto = contesto
        self.con_ritiro = con_ritiro
        self.proposta = proposta
        self.arbitrabile = arbitrabile

        # None (risultato), "schedule", "unschedule" dalla 10.15.0,
        # "withdraw", "orologic" dalla 12.2.0
        self.selected_action = None
        self.withdrawn_player_id = None

        self._init_ui()
        self.apply_theme()
        adatta_finestra(self, self.pannello, MISURA_RISULTATO)

        # Il suono dell'apertura, dalla 10.6.1 al posto della campanella
        # (issue 51). Se il focus arriva poi su un risultato, subito dopo si
        # sente anche il suo arpeggio.
        from utils import play_sound

        play_sound("apertura_risultati")

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # --- DETTAGLI PARTITA ---
        sched_lbl = ""
        if self.schedule_info.get("date") and self.schedule_info.get("time"):
            d_formatted = format_date_locale(self.schedule_info["date"])
            sched_lbl = _("\nPianificata per: {date} alle {time}").format(
                date=d_formatted, time=self.schedule_info["time"]
            )
            if self.schedule_info.get("channel"):
                sched_lbl += _(" | Sala/URL: {}").format(self.schedule_info["channel"])
            if self.schedule_info.get("arbiter"):
                sched_lbl += _(" | Arbitro: {}").format(self.schedule_info["arbiter"])

        match_info = (
            (f"{self.contesto}\n" if self.contesto else "")
            + _("Scacchiera {}:\n").format(self.board_num)
            + f"  {_('Bianco')}: {self.white_name}\n"
            f"  {_('Nero')}: {self.black_name}{sched_lbl}\n"
        )
        # Il nome di una squadra, o l'indirizzo della sala, possono avere la e
        # commerciale, che in un'etichetta segna la lettera di scelta rapida.
        self.lbl_info = wx.StaticText(panel, label=wx.Control.EscapeMnemonics(match_info))
        vbox.Add(self.lbl_info, 0, wx.ALL | wx.EXPAND, 15)
        self.txt_proposta = None
        if self.proposta:
            self._testo_della_proposta(panel, vbox)

        # --- OPZIONI RISULTATO (Nomi dei giocatori anziché generici) ---
        sb_options = wx.StaticBox(panel, label=_("Seleziona Risultato"))
        sbs_options = wx.StaticBoxSizer(sb_options, wx.VERTICAL)

        self.options = [
            ("1-0", _("1 - 0 (Vince {})").format(self.white_name)),
            ("0-1", _("0 - 1 (Vince {})").format(self.black_name)),
            ("1/2-1/2", _("1/2 - 1/2 (Patta)")),
            (
                "1-F",
                # "Forfait X / Assenza Y" non diceva a chi si riferisse cosa,
                # perche' forfait e assenza sono la stessa cosa detta in due modi.
                _("1 - F (vince {} a tavolino, non si è presentato {})").format(
                    self.white_name, self.black_name
                ),
            ),
            (
                "F-1",
                _("F - 1 (vince {} a tavolino, non si è presentato {})").format(
                    self.black_name, self.white_name
                ),
            ),
            ("0-0F", _("0 - 0F (non si è presentato nessuno dei due)")),
        ]
        if self.txt_proposta is not None:
            self.txt_proposta.ChangeValue(self._parole_della_proposta(dict(self.options)))
        # Una partita tornata da Orologic senza mosse e' un forfait: le
        # vittorie giocate cambierebbero Elo e spareggi (decisione 11.8 della
        # issue 115).
        if self.proposta and self.proposta["senza_mosse"]:
            self.options = [voce for voce in self.options if "F" in voce[0]]

        # Dalla 10.6.4 i pulsanti sono figli del riquadro, come vuole
        # wxPython, e lo screen reader ne ricava il nome del gruppo (issue
        # 49). Tutti e sei hanno lo stesso genitore, quindi restano un gruppo
        # solo, con un solo risultato scelto alla volta.
        self.radio_buttons = []
        first = True
        for val, desc in self.options:
            style = wx.RB_GROUP if first else 0
            rb = wx.RadioButton(sb_options, label=desc, style=style)
            rb.SetValue(val == self.current_result)
            sbs_options.Add(rb, 0, wx.ALL | wx.EXPAND, 6)

            # Associazione eventi per spostamento facilitato e suono
            rb.Bind(wx.EVT_SET_FOCUS, self.on_rb_focus)
            rb.Bind(wx.EVT_KEY_DOWN, self.on_key_down)

            self.radio_buttons.append((val, rb))
            first = False

        frecce_in_tondo(sb_options, [rb for _val, rb in self.radio_buttons])
        vbox.Add(sbs_options, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)

        # --- CAMPO PGN ---
        self.lbl_pgn = wx.StaticText(
            panel, label=_("Incolla qui il pgn della partita (opzionale):")
        )
        self.txt_pgn = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE, size=self.FromDIP(wx.Size(-1, 100))
        )
        self.txt_pgn.SetValue(self.pgn_text)
        self.txt_pgn.Bind(wx.EVT_TEXT, self.on_pgn_changed)

        self.lbl_validation_error = wx.StaticText(panel, label="")
        self.lbl_validation_error.SetForegroundColour(wx.Colour(200, 0, 0))

        vbox.Add(self.lbl_pgn, 0, wx.LEFT | wx.RIGHT | wx.TOP, 15)
        vbox.Add(self.txt_pgn, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)
        vbox.Add(self.lbl_validation_error, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # --- AZIONI DI PIANIFICAZIONE E RITIRO ---
        hbox_actions = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_schedule = wx.Button(panel, label=_("Pianifica Partita..."))
        self.btn_schedule.Bind(wx.EVT_BUTTON, self.on_schedule)
        self.btn_schedule.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)

        self.btn_withdraw = wx.Button(panel, label=_("Ritira Giocatore..."))
        self.btn_withdraw.Bind(wx.EVT_BUTTON, self.on_withdraw)
        self.btn_withdraw.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)
        self.btn_withdraw.Show(self.con_ritiro)

        hbox_actions.Add(self.btn_schedule, 1, wx.EXPAND | wx.RIGHT, 10)
        hbox_actions.Add(self.btn_withdraw, 1, wx.EXPAND)

        vbox.Add(hbox_actions, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # Dalla 12.2.0, su una riga sua (issue 115).
        self.btn_orologic = wx.Button(panel, label=_("Arbitra con Orologic"))
        self.btn_orologic.Bind(wx.EVT_BUTTON, self.on_orologic)
        self.btn_orologic.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)
        self.btn_orologic.Enable(bool(self.arbitrabile and not self.proposta))
        vbox.Add(self.btn_orologic, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # --- BOTTONI OK / ANNULLA ---
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        btn_cancel = wx.Button(panel, wx.ID_CANCEL, _("Annulla"))
        btn_cancel.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)

        ok_label = (
            _("Salva PGN") if self.disable_result_change else _("Conferma Risultato")
        )
        self.btn_ok = wx.Button(panel, wx.ID_OK, ok_label)
        self.btn_ok.SetDefault()
        self.btn_ok.Bind(wx.EVT_SET_FOCUS, self.on_control_focus)
        self.btn_ok.Bind(wx.EVT_BUTTON, self.on_conferma)

        btn_sizer.Add(btn_cancel, 0, wx.RIGHT, 10)
        btn_sizer.Add(self.btn_ok, 0)

        vbox.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        if self.disable_result_change:
            for val, rb in self.radio_buttons:
                rb.Enable(False)
            self.btn_schedule.Enable(False)
            self.btn_withdraw.Enable(False)
            self.btn_orologic.Enable(False)

        panel.SetSizer(vbox)

        # Bind generali keydown
        panel.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.btn_schedule.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.btn_withdraw.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.btn_orologic.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.btn_ok.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        btn_cancel.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)

    def _testo_della_proposta(self, panel, vbox):
        """Il risultato di Orologic in un campo in sola lettura, il primo della
        finestra: all'apertura si sente la prima riga, le altre si leggono con
        le frecce, e una freccia premuta mentre la finestra si apre da se' non
        sceglie un risultato, come farebbe col fuoco sulle voci."""
        etichetta = wx.StaticText(panel, label=_("Proposta di Orologic:"))
        self.txt_proposta = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=self.FromDIP(wx.Size(-1, 70)))
        self.txt_proposta.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        vbox.Add(etichetta, 0, wx.LEFT | wx.RIGHT, 15)
        vbox.Add(self.txt_proposta, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

    def _parole_della_proposta(self, voci):
        """Una frase per riga, dalla piu' importante."""
        senza_mosse = self.proposta["senza_mosse"]
        righe = [_("La partita è tornata senza nessuna mossa: è un forfait.") if senza_mosse else voci[self.proposta["risultato"]]]
        if not self.proposta["confermato"]:
            righe.append(_("Orologic si è chiuso prima della tua risposta alla domanda se salvare in Tornello."))
        righe.append(_("Scegli qui sotto chi non si è presentato.") if senza_mosse else _("Scegli il risultato qui sotto e conferma. Il PGN è già nel suo campo."))
        return "\n".join(righe)

    def on_orologic(self, event):
        """La partita si arbitra con Orologic: la manda la finestra
        principale, a questa finestra chiusa."""
        self.selected_action = "orologic"
        self.EndModal(wx.ID_OK)

    def on_char_hook(self, event):
        """INVIO con la conferma spenta, cioe' con un PGN non valido, fa
        suonare l'errore e lascia la finestra aperta, dalla 10.8.4. Il gancio
        arriva prima di ogni altro trattamento del tasto: senza, INVIO su una
        voce del risultato finiva a Windows, che con il pulsante predefinito
        spento lo scartava in silenzio, e on_key_down non lo vedeva. Sui
        pulsanti INVIO resta loro e li preme, come prima; nel campo del PGN va
        a capo.
        Dalla 10.13.51 lo stesso vale senza un risultato scelto (issue 63):
        fino alla 10.13.50 Windows passava INVIO al pulsante predefinito,
        Conferma Risultato, e lo premeva, e la finestra si chiudeva con il
        suono della conferma senza registrare niente, perdendo anche il PGN
        appena incollato. La regola di on_key_down, che conferma solo con un
        risultato scelto, non entrava mai in gioco. Su Conferma Risultato il
        tasto resta al pulsante, e lo ferma on_conferma."""
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and (
            not self.btn_ok.IsEnabled() or self.get_selected_result() is None
        ):
            fuoco = self.FindFocus()
            if fuoco != self.txt_pgn and not isinstance(fuoco, wx.Button):
                from utils import play_sound

                play_sound("errore")
                return
        event.Skip()

    def on_conferma(self, event):
        """Conferma Risultato senza un risultato scelto, premuto in qualunque
        modo, con INVIO, con la barra spaziatrice o con il mouse, fa suonare
        l'errore e lascia la finestra aperta, dalla 10.13.51 (issue 63):
        chiudendosi, la finestra direbbe confermato un risultato che non c'e'.
        Con un risultato scelto la conferma prosegue verso la chiusura
        normale di wx, come prima."""
        if self.get_selected_result() is None:
            from utils import play_sound

            play_sound("errore")
            return
        event.Skip()

    def apply_theme(self):
        # Dalla 10.13.58 il tema arriva a tutti i controlli (issue 68): fino
        # alla 10.13.57 il riquadro Seleziona Risultato e i pulsanti Annulla
        # e Conferma Risultato restavano nel carattere e nei colori di sistema.
        applica_tema_a_tutti(self, self.settings)

    def get_selected_result(self):
        """Restituisce la stringa del risultato selezionato (es. '1-0', '1/2-1/2', etc.)."""
        for val, rb in self.radio_buttons:
            if rb.GetValue():
                return val
        return None

    def on_rb_focus(self, event):
        # Il solo passaggio del focus non sceglie piu' il risultato: con il
        # tabulatore si finiva per selezionare l'opzione su cui si atterrava, e
        # un Invio dato subito dopo la registrava. La scelta si fa con le
        # frecce, come in ogni gruppo di pulsanti di scelta, oppure con la
        # barra spaziatrice.
        rb = event.GetEventObject()
        for val, button in self.radio_buttons:
            if button == rb:
                from utils import play_sound

                play_sound(f"risultato_{val}")
                break
        event.Skip()

    # Issue 51, la campanella era troppo aggressiva anche qui. Dalla 10.6.1 i
    # quattro pulsanti, Pianifica, Ritira, Annulla e Conferma, hanno un suono
    # breve tutto loro, diverso da quello dell'apertura.

    def on_control_focus(self, event):
        from utils import play_sound

        play_sound("controllo_risultati")
        event.Skip()

    def on_key_down(self, event):
        key = event.GetKeyCode()
        if event.GetEventObject() == self.txt_pgn:
            event.Skip()
            return

        if key == wx.WXK_RETURN or key == wx.WXK_NUMPAD_ENTER:
            # Con la conferma spenta, cioe' con un PGN non valido, Invio non
            # registra niente: suona l'errore e la finestra resta aperta.
            # Fino alla 10.8.3 qui si confermava senza guardare il pulsante.
            # Di solito il tasto lo ferma prima on_char_hook; questo controllo
            # vale per quando arriva lo stesso. Dalla 10.8.4 decide il
            # pulsante, che on_pgn_changed accende e spegne.
            if not self.btn_ok.IsEnabled():
                from utils import play_sound

                play_sound("errore")
                return
            # Invio dentro il gruppo delle opzioni non conferma piu' da solo:
            # insieme alla selezione automatica sul focus bastavano un
            # tabulatore e un Invio per registrare un risultato non voluto.
            # Serve una scelta esplicita, con le frecce o con la barra. Senza,
            # dalla 10.13.51 il tasto lo fermano prima on_char_hook e, sul
            # pulsante, on_conferma.
            if any(button.GetValue() for _val, button in self.radio_buttons):
                self.EndModal(wx.ID_OK)
            else:
                event.Skip()
        elif key == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
        else:
            event.Skip()

    def _esito_del_pgn(self, testo, colore=None):
        """Scrive sotto il campo l'esito della verifica del PGN.
        Dalla 10.6.3 il pannello scorre (issue 49): un messaggio piu' largo
        della finestra ne allarga il contenuto, e FitInside aggiorna lo
        scorrimento perche' lo si possa leggere per intero.
        """
        self.lbl_validation_error.SetLabel(testo)
        if colore is not None:
            self.lbl_validation_error.SetForegroundColour(colore)
        self.pannello.FitInside()

    def on_pgn_changed(self, event):
        val = self.txt_pgn.GetValue().strip()
        if not val:
            self._esito_del_pgn("")
            self.btn_ok.Enable(True)
            return

        import io

        import chess.pgn

        pgn_io = io.StringIO(val)
        try:
            game = chess.pgn.read_game(pgn_io)
            if game is None:
                self._esito_del_pgn(
                    _("Formato PGN non valido: nessun dato letto."),
                    wx.Colour(200, 0, 0),
                )
                self.btn_ok.Enable(False)
                return
            if game.errors:
                err_msg = str(game.errors[0])
                self._esito_del_pgn(
                    _("Formato PGN non valido: {err}").format(err=err_msg),
                    wx.Colour(200, 0, 0),
                )
                self.btn_ok.Enable(False)
                return

            has_moves = any(True for _ in game.mainline_moves())
            has_brackets = "[" in val and "]" in val
            if not has_moves and not has_brackets:
                self._esito_del_pgn(
                    _("Formato PGN non valido: testo non riconosciuto come PGN."),
                    wx.Colour(200, 0, 0),
                )
                self.btn_ok.Enable(False)
                return

            self._esito_del_pgn(_("Formato PGN valido."), wx.Colour(0, 150, 0))
            self.btn_ok.Enable(True)
        except Exception as e:
            self._esito_del_pgn(
                _("Errore validazione PGN: {err}").format(err=str(e)),
                wx.Colour(200, 0, 0),
            )
            self.btn_ok.Enable(False)

    def on_schedule(self, event):
        # Premendo Pianifica non suona niente: la finestra di programmazione,
        # appena riceve il focus, suona gia' il bip del giorno, e fino alla
        # 10.6.0 la campanella gli finiva sopra (issue 51). Gli esiti li suona
        # questo metodo: la partita pianificata o, dalla 10.6.2, l'annullamento,
        # che prima suonava anche la ScheduleDialog e si sentiva due volte.
        # Chiusa la programmazione, Windows riattiva questa finestra e rimette
        # il fuoco su btn_schedule: on_control_focus suona il tocco del
        # pulsante insieme all'esito. Lo stesso succede in on_withdraw, con il
        # fuoco su btn_withdraw. Il manuale lo dice nella 6.2.1 e nella 7.2.
        from utils import play_sound

        parent_frame = self.GetParent()
        t_data = getattr(parent_frame, "current_tournament", {})

        # Dalla 10.15.0 la programmazione tolta chiude anche questa finestra,
        # senza suoni: il suo lo suona la finestra principale, che la toglie
        # (issue 58).
        dlg = ScheduleDialog(
            self,
            self.schedule_info,
            self.settings,
            t_data,
            programmata=self.programmata,
            scacchiera=self.board_num,
            bianco=self.white_name,
            nero=self.black_name,
            turno=self.turno,
        )
        esito = dlg.ShowModal()
        if esito == wx.ID_OK:
            self.schedule_info = dlg.get_schedule_info()
            self.selected_action = "schedule"
            play_sound("pianifica_crea")
            self.EndModal(wx.ID_OK)
        elif esito == wx.ID_DELETE:
            self.selected_action = "unschedule"
            self.EndModal(wx.ID_OK)
        else:
            play_sound("cancellato")
        dlg.Destroy()

    def on_withdraw(self, event):
        choices = [
            f"{self.white_name} (ID: {self.white_id})",
            f"{self.black_name} (ID: {self.black_id})",
        ]
        dlg = wx.SingleChoiceDialog(
            self,
            _("Seleziona il giocatore da ritirare definitivamente dal torneo:"),
            _("Ritiro Giocatore"),
            choices,
        )
        if dlg.ShowModal() == wx.ID_OK:
            sel = dlg.GetSelection()
            self.withdrawn_player_id = self.white_id if sel == 0 else self.black_id
            self.selected_action = "withdraw"
            self.EndModal(wx.ID_OK)
        dlg.Destroy()

    def ShowModal(self):
        """Il suono dell'esito si sente quando la finestra si chiude, in
        qualunque modo, una volta sola: la conferma con Conferma Risultato o
        con INVIO, l'annullamento con Annulla, ESC o la chiusura della
        finestra. Fino alla 10.13.23 lo suonava un EndModal ridefinito qui,
        che pero' chiamava soltanto il codice Python di questa finestra: la
        chiusura normale di wx, cioe' il pulsante predefinito per INVIO, il
        gestore di ESC e i pulsanti Annulla e Conferma, passa dall'EndModal
        del C++, e la finestra si chiudeva in silenzio. ShowModal invece
        ritorna in ogni caso, con il pulsante della chiusura.
        Dopo una programmazione confermata o la scelta del giocatore da
        ritirare non si sente la conferma: la partita pianificata ha il suo
        suono, che suona on_schedule, e il ritiro prosegue con le sue domande.
        Lo stesso dalla 10.15.0 dopo la programmazione tolta, che ha il suo
        suono nella finestra principale.
        L'annullamento della programmazione lo suona on_schedule, e la
        finestra resta aperta."""
        esito = super().ShowModal()
        from utils import play_sound

        if esito == wx.ID_OK:
            if not self.selected_action:
                play_sound("conferma")
        else:
            play_sound("cancellato")
        return esito
