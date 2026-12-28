import builtins
import os

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

import annunci
from config import resource_path
from gui.accessibility import NomeAccessibile, NomeAccessibileTesto
from gui.misure import ALBERO_MASSIMO, ALBERO_MINIMO, BARRA_MASSIMA, Misure
from gui.settings import applica_tema_a_tutti, apply_visual_settings, dialoghi_leggibili
from utils import invalida_volume_audio, play_sound
from version import __version__

_ = getattr(builtins, "_", lambda s: s)


class VisualSettingsDialog(wx.Dialog):
    """
    Finestra di dialogo per la gestione delle impostazioni Audio, Video e Lingua.
    Suddivisa in Tab (wx.Notebook) con anteprima in tempo reale e accessibilità garantita.
    Dalla 12.1.0 la scheda Disposizione ha la larghezza dell'albero e
    l'altezza della barra di stato (issue 107): misure sono quelle della
    finestra principale, in percentuale.
    """

    def __init__(self, parent, current_settings, misure=None):
        title = _("Impostazioni (Audio/Video/Lingua)")
        # Dalla 10.6.3 la finestra si ridimensiona e prende la misura dal
        # contenuto, dentro lo schermo; quella che aveva al 100 per cento
        # resta come minimo (issue 49). Progettata alta 750 pixel e senza
        # bordo ridimensionabile, al 150 per cento poteva uscire dallo schermo.
        super().__init__(parent, title=title, style=STILE_ADATTABILE)

        self.settings = current_settings.copy()
        self.misure = misure or Misure()
        # Vero dopo Ripristina le due misure o Reset Default: chi ha aperto la
        # finestra rimette a posto l'albero anche se il valore salvato era
        # gia' quello di fabbrica.
        self.misure_ripristinate = False
        # Per le due misure, la chiave dell'impostazione con quello che vale
        # se il campo non si tocca: il valore salvato, che puo' avere un
        # decimale, o None, quella di fabbrica, che non e' una percentuale.
        self._misure_salvate = {chiave: self.settings.get(chiave) for chiave in ("tree_width_percent", "status_height_percent")}
        # Il volume da rimettere nel file se la finestra si annulla: il
        # cursore lo scrive a ogni scatto (10.13.26).
        self.volume_di_partenza = self.settings.get("volume", 50)
        self._volume_scritto = False

        # Valori di default
        self.default_rgb_text = [0, 100, 0]  # Verde brillante
        self.default_dialog_rgb_text = [0, 100, 0]
        self.default_rgb_back = [0, 0, 0]  # Nero
        self.default_dialog_rgb_back = [0, 0, 0]
        self.default_size = 12
        self.default_dialog_size = 12
        self.default_volume = 50
        self.default_lang = "it"

        # Scansione dinamica delle lingue disponibili
        self.lang_codes = ["it"]
        locales_dir = resource_path("locales")
        if os.path.exists(locales_dir):
            for item in os.listdir(locales_dir):
                item_path = os.path.join(locales_dir, item)
                if os.path.isdir(item_path):
                    mo_file = os.path.join(item_path, "LC_MESSAGES", "messages.mo")
                    if os.path.exists(mo_file):
                        self.lang_codes.append(item)

        self.LANG_NAMES = {
            "it": "Italiano",
            "en": "English",
            "es": "Español",
            "fr": "Français",
            "pt": "Português",
            "de": "Deutsch",
            "ru": "Русский",
            "zh": "中文",
        }

        self.lang_choices = [
            self.LANG_NAMES.get(code, code.upper()) for code in self.lang_codes
        ]

        self._init_ui()
        # Dalla 10.13.58 la finestra ha il tema dei dialoghi, come le altre
        # (issue 68): fino alla 10.13.57 lo riceveva soltanto l'anteprima, che
        # resta fuori perche' mostra il carattere e i colori della finestra
        # principale. Il tema e' quello delle impostazioni in vigore, e non
        # segue i valori che si stanno scegliendo: li mostra l'anteprima. Si
        # da' prima di adattare la finestra, che cresce con il carattere.
        # Con un contrasto fra il testo e lo sfondo dei dialoghi sotto il
        # minimo la finestra resta nel carattere e nei colori di sistema,
        # come fino alla 10.13.57: e' quella da cui si correggono, e deve
        # restare leggibile. Prima della revisione della 10.13.58 il tema
        # arrivava anche li', e con il testo uguale allo sfondo la finestra
        # per rimediare era illeggibile come le altre.
        if dialoghi_leggibili(self.settings):
            applica_tema_a_tutti(self, self.settings, tranne=(self.preview_text,))
        self._update_preview()
        adatta_finestra(self, self.pannello, (326, 544))

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        main_vbox = wx.BoxSizer(wx.VERTICAL)

        # Dalla 10.6.4 i controlli di ogni riquadro sono figli del riquadro e
        # non del pannello o della pagina, come vuole wxPython: e' da li' che
        # lo screen reader ricava il nome del gruppo (issue 49). Ogni riquadro
        # nasce subito prima dei suoi controlli, quindi l'ordine del tasto Tab
        # resta quello di prima. L'anteprima e la lingua non hanno
        # un'etichetta davanti, e senza NomeAccessibile lo screen reader le
        # leggerebbe senza nome: prima lo prendevano dal riquadro. L'anteprima
        # e' un TextCtrl ricco, e vuole NomeAccessibileTesto.

        # --- ANTEPRIMA (Sempre visibile in alto) ---
        preview_label = _("Anteprima Visuale")
        sb_preview = wx.StaticBox(panel, label=preview_label)
        sb_sizer = wx.StaticBoxSizer(sb_preview, wx.VERTICAL)

        preview_val = (
            _("Tornello v{}").format(__version__)
            + "\n> "
            + _("Sistema pronto ed accessibile.")
        )
        self.preview_text = wx.TextCtrl(
            sb_preview,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2,
            size=self.FromDIP(wx.Size(-1, 80)),
        )
        self.preview_text.SetValue(preview_val)
        self.preview_text.SetAccessible(
            NomeAccessibileTesto(self.preview_text, preview_label)
        )
        sb_sizer.Add(self.preview_text, 1, wx.EXPAND | wx.ALL, 5)
        main_vbox.Add(sb_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # --- NOTEBOOK PER I TABS ---
        self.notebook = wx.Notebook(panel)

        # 1. TAB: AUDIO E LINGUA
        tab_audio = wx.Panel(self.notebook)
        vbox_audio = wx.BoxSizer(wx.VERTICAL)

        lang_label = _("Lingua (Language)")
        sb_lang = wx.StaticBox(tab_audio, label=lang_label)
        sbs_lang = wx.StaticBoxSizer(sb_lang, wx.VERTICAL)
        self.choice_lang = wx.Choice(sb_lang, choices=self.lang_choices)
        self.choice_lang.SetAccessible(NomeAccessibile(self.choice_lang, lang_label))
        current_lang = self.settings.get("language", "it")
        if current_lang in self.lang_codes:
            self.choice_lang.SetSelection(self.lang_codes.index(current_lang))
        else:
            self.choice_lang.SetSelection(0)
        sbs_lang.Add(self.choice_lang, 0, wx.EXPAND | wx.ALL, 5)
        vbox_audio.Add(sbs_lang, 0, wx.EXPAND | wx.ALL, 10)

        sb_audio = wx.StaticBox(tab_audio, label=_("Audio"))
        sbs_audio = wx.StaticBoxSizer(sb_audio, wx.VERTICAL)
        hbox_vol = wx.BoxSizer(wx.HORIZONTAL)
        hbox_vol.Add(
            wx.StaticText(sb_audio, label=_("Volume Master (%):")),
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            10,
        )
        self.slider_vol = wx.Slider(
            sb_audio,
            value=self.settings.get("volume", 50),
            minValue=0,
            maxValue=100,
            style=wx.SL_HORIZONTAL | wx.SL_LABELS,
        )
        self.slider_vol.Bind(wx.EVT_SLIDER, self.on_volume_change)
        hbox_vol.Add(self.slider_vol, 1, wx.EXPAND)
        sbs_audio.Add(hbox_vol, 1, wx.EXPAND | wx.ALL, 5)
        vbox_audio.Add(sbs_audio, 0, wx.EXPAND | wx.ALL, 10)

        # Sezione Database FIDE
        sb_fide = wx.StaticBox(tab_audio, label=_("Database FIDE"))
        sbs_fide = wx.StaticBoxSizer(sb_fide, wx.VERTICAL)
        self.chk_fide = wx.CheckBox(
            sb_fide, label=_("Controlla presenza database FIDE all'avvio")
        )
        self.chk_fide.SetValue(self.settings.get("check_fide_at_startup", True))
        sbs_fide.Add(self.chk_fide, 0, wx.ALL | wx.EXPAND, 5)
        vbox_audio.Add(sbs_fide, 0, wx.EXPAND | wx.ALL, 10)

        tab_audio.SetSizer(vbox_audio)
        self.notebook.AddPage(tab_audio, _("Audio e Lingua"))

        # 2. TAB: CARATTERI
        tab_font = wx.Panel(self.notebook)
        vbox_font = wx.BoxSizer(wx.VERTICAL)

        sb_font_main = wx.StaticBox(tab_font, label=_("Caratteri finestra principale"))
        sbs_font_main = wx.StaticBoxSizer(sb_font_main, wx.VERTICAL)
        hbox_fm = wx.BoxSizer(wx.HORIZONTAL)
        hbox_fm.Add(
            wx.StaticText(sb_font_main, label=_("Dimensione (pt):")),
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            10,
        )
        self.spin_size = wx.SpinCtrl(
            sb_font_main, min=8, max=72, initial=self.settings.get("font_size", 12)
        )
        self.spin_size.Bind(wx.EVT_SPINCTRL, self.on_change)
        self.spin_size.Bind(wx.EVT_TEXT, self.on_change)
        hbox_fm.Add(self.spin_size, 1, wx.EXPAND)
        sbs_font_main.Add(hbox_fm, 0, wx.EXPAND | wx.ALL, 5)
        vbox_font.Add(sbs_font_main, 0, wx.EXPAND | wx.ALL, 10)

        sb_font_dlg = wx.StaticBox(tab_font, label=_("Caratteri finestre di dialogo"))
        sbs_font_dlg = wx.StaticBoxSizer(sb_font_dlg, wx.VERTICAL)
        hbox_fd = wx.BoxSizer(wx.HORIZONTAL)
        hbox_fd.Add(
            wx.StaticText(sb_font_dlg, label=_("Dimensione (pt):")),
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            10,
        )
        self.spin_dialog_size = wx.SpinCtrl(
            sb_font_dlg, min=8, max=72, initial=self.settings.get("dialog_font_size", 12)
        )
        self.spin_dialog_size.Bind(wx.EVT_SPINCTRL, self.on_change)
        self.spin_dialog_size.Bind(wx.EVT_TEXT, self.on_change)
        hbox_fd.Add(self.spin_dialog_size, 1, wx.EXPAND)
        sbs_font_dlg.Add(hbox_fd, 0, wx.EXPAND | wx.ALL, 5)
        vbox_font.Add(sbs_font_dlg, 0, wx.EXPAND | wx.ALL, 10)

        tab_font.SetSizer(vbox_font)
        self.notebook.AddPage(tab_font, _("Caratteri"))

        red_label = _("Rosso (%):")
        green_label = _("Verde (%):")
        blue_label = _("Blu (%):")

        # 3. TAB: COLORI DI PRIMO PIANO
        tab_fg = wx.Panel(self.notebook)
        vbox_fg = wx.BoxSizer(wx.VERTICAL)

        sb_fg_main = wx.StaticBox(tab_fg, label=_("Colore testo finestra principale"))
        sbs_fg_main = wx.StaticBoxSizer(sb_fg_main, wx.VERTICAL)
        grid_fg_m = wx.FlexGridSizer(rows=3, cols=2, vgap=10, hgap=10)
        curr_text = self.settings.get("rgb_text", [0, 100, 0])

        grid_fg_m.Add(
            wx.StaticText(sb_fg_main, label=red_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_tr = wx.SpinCtrl(sb_fg_main, min=0, max=100, initial=curr_text[0])
        self.spin_tr.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_m.Add(self.spin_tr, 1, wx.EXPAND)

        grid_fg_m.Add(
            wx.StaticText(sb_fg_main, label=green_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_tg = wx.SpinCtrl(sb_fg_main, min=0, max=100, initial=curr_text[1])
        self.spin_tg.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_m.Add(self.spin_tg, 1, wx.EXPAND)

        grid_fg_m.Add(
            wx.StaticText(sb_fg_main, label=blue_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_tb = wx.SpinCtrl(sb_fg_main, min=0, max=100, initial=curr_text[2])
        self.spin_tb.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_m.Add(self.spin_tb, 1, wx.EXPAND)

        grid_fg_m.AddGrowableCol(1)
        sbs_fg_main.Add(grid_fg_m, 1, wx.EXPAND | wx.ALL, 5)
        vbox_fg.Add(sbs_fg_main, 0, wx.EXPAND | wx.ALL, 10)

        sb_fg_dlg = wx.StaticBox(tab_fg, label=_("Colore testo finestre di dialogo"))
        sbs_fg_dlg = wx.StaticBoxSizer(sb_fg_dlg, wx.VERTICAL)
        grid_fg_d = wx.FlexGridSizer(rows=3, cols=2, vgap=10, hgap=10)
        curr_dlg_text = self.settings.get("dialog_rgb_text", [0, 100, 0])

        grid_fg_d.Add(
            wx.StaticText(sb_fg_dlg, label=red_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_tr = wx.SpinCtrl(
            sb_fg_dlg, min=0, max=100, initial=curr_dlg_text[0]
        )
        self.spin_dialog_tr.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_d.Add(self.spin_dialog_tr, 1, wx.EXPAND)

        grid_fg_d.Add(
            wx.StaticText(sb_fg_dlg, label=green_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_tg = wx.SpinCtrl(
            sb_fg_dlg, min=0, max=100, initial=curr_dlg_text[1]
        )
        self.spin_dialog_tg.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_d.Add(self.spin_dialog_tg, 1, wx.EXPAND)

        grid_fg_d.Add(
            wx.StaticText(sb_fg_dlg, label=blue_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_tb = wx.SpinCtrl(
            sb_fg_dlg, min=0, max=100, initial=curr_dlg_text[2]
        )
        self.spin_dialog_tb.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_fg_d.Add(self.spin_dialog_tb, 1, wx.EXPAND)

        grid_fg_d.AddGrowableCol(1)
        sbs_fg_dlg.Add(grid_fg_d, 1, wx.EXPAND | wx.ALL, 5)
        vbox_fg.Add(sbs_fg_dlg, 0, wx.EXPAND | wx.ALL, 10)

        tab_fg.SetSizer(vbox_fg)
        self.notebook.AddPage(tab_fg, _("Colori di primo piano"))

        # 4. TAB: COLORI DI SFONDO
        tab_bg = wx.Panel(self.notebook)
        vbox_bg = wx.BoxSizer(wx.VERTICAL)

        sb_bg_main = wx.StaticBox(tab_bg, label=_("Colore sfondo finestra principale"))
        sbs_bg_main = wx.StaticBoxSizer(sb_bg_main, wx.VERTICAL)
        grid_bg_m = wx.FlexGridSizer(rows=3, cols=2, vgap=10, hgap=10)
        curr_back = self.settings.get("rgb_back", [0, 0, 0])

        grid_bg_m.Add(
            wx.StaticText(sb_bg_main, label=red_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_br = wx.SpinCtrl(sb_bg_main, min=0, max=100, initial=curr_back[0])
        self.spin_br.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_m.Add(self.spin_br, 1, wx.EXPAND)

        grid_bg_m.Add(
            wx.StaticText(sb_bg_main, label=green_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_bg = wx.SpinCtrl(sb_bg_main, min=0, max=100, initial=curr_back[1])
        self.spin_bg.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_m.Add(self.spin_bg, 1, wx.EXPAND)

        grid_bg_m.Add(
            wx.StaticText(sb_bg_main, label=blue_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_bb = wx.SpinCtrl(sb_bg_main, min=0, max=100, initial=curr_back[2])
        self.spin_bb.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_m.Add(self.spin_bb, 1, wx.EXPAND)

        grid_bg_m.AddGrowableCol(1)
        sbs_bg_main.Add(grid_bg_m, 1, wx.EXPAND | wx.ALL, 5)
        vbox_bg.Add(sbs_bg_main, 0, wx.EXPAND | wx.ALL, 10)

        sb_bg_dlg = wx.StaticBox(tab_bg, label=_("Colore sfondo finestre di dialogo"))
        sbs_bg_dlg = wx.StaticBoxSizer(sb_bg_dlg, wx.VERTICAL)
        grid_bg_d = wx.FlexGridSizer(rows=3, cols=2, vgap=10, hgap=10)
        curr_dlg_back = self.settings.get("dialog_rgb_back", [0, 0, 0])

        grid_bg_d.Add(
            wx.StaticText(sb_bg_dlg, label=red_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_br = wx.SpinCtrl(
            sb_bg_dlg, min=0, max=100, initial=curr_dlg_back[0]
        )
        self.spin_dialog_br.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_d.Add(self.spin_dialog_br, 1, wx.EXPAND)

        grid_bg_d.Add(
            wx.StaticText(sb_bg_dlg, label=green_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_bg = wx.SpinCtrl(
            sb_bg_dlg, min=0, max=100, initial=curr_dlg_back[1]
        )
        self.spin_dialog_bg.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_d.Add(self.spin_dialog_bg, 1, wx.EXPAND)

        grid_bg_d.Add(
            wx.StaticText(sb_bg_dlg, label=blue_label), 0, wx.ALIGN_CENTER_VERTICAL
        )
        self.spin_dialog_bb = wx.SpinCtrl(
            sb_bg_dlg, min=0, max=100, initial=curr_dlg_back[2]
        )
        self.spin_dialog_bb.Bind(wx.EVT_SPINCTRL, self.on_change)
        grid_bg_d.Add(self.spin_dialog_bb, 1, wx.EXPAND)

        grid_bg_d.AddGrowableCol(1)
        sbs_bg_dlg.Add(grid_bg_d, 1, wx.EXPAND | wx.ALL, 5)
        vbox_bg.Add(sbs_bg_dlg, 0, wx.EXPAND | wx.ALL, 10)

        tab_bg.SetSizer(vbox_bg)
        self.notebook.AddPage(tab_bg, _("Colori di sfondo"))

        # 5. TAB: DISPOSIZIONE
        tab_misure = wx.Panel(self.notebook)
        vbox_misure = wx.BoxSizer(wx.VERTICAL)
        sb_misure = wx.StaticBox(tab_misure, label=_("Misure della finestra principale"))
        sbs_misure = wx.StaticBoxSizer(sb_misure, wx.VERTICAL)
        # I limiti stanno nell'etichetta, perche' un numero fuori dai limiti
        # il campo lo cambia da se' nel piu' vicino.
        sbs_misure.Add(
            wx.StaticText(
                sb_misure,
                label=_("Larghezza del Centro comandi, in percentuale della finestra, da {minimo} a {massimo}:").format(
                    minimo=ALBERO_MINIMO, massimo=ALBERO_MASSIMO
                ),
            ),
            0,
            wx.LEFT | wx.RIGHT | wx.TOP,
            5,
        )
        self.spin_albero = wx.SpinCtrl(sb_misure, min=ALBERO_MINIMO, max=ALBERO_MASSIMO, initial=self.misure.albero)
        sbs_misure.Add(self.spin_albero, 0, wx.EXPAND | wx.ALL, 5)
        sbs_misure.Add(
            wx.StaticText(
                sb_misure,
                label=_("Altezza della barra di stato, in percentuale della finestra, da {minimo} a {massimo}:").format(
                    minimo=self.misure.barra_minima, massimo=BARRA_MASSIMA
                ),
            ),
            0,
            wx.LEFT | wx.RIGHT | wx.TOP,
            5,
        )
        self.spin_barra = wx.SpinCtrl(sb_misure, min=self.misure.barra_minima, max=BARRA_MASSIMA, initial=self.misure.barra)
        sbs_misure.Add(self.spin_barra, 0, wx.EXPAND | wx.ALL, 5)
        # Il numero mostrato in ogni campo: finche' e' quello, vale il valore
        # salvato.
        self._mostrate = {"tree_width_percent": self.spin_albero.GetValue(), "status_height_percent": self.spin_barra.GetValue()}
        btn_misure = wx.Button(sb_misure, label=_("Ripristina le due misure"))
        btn_misure.Bind(wx.EVT_BUTTON, self.on_reset_misure)
        sbs_misure.Add(btn_misure, 0, wx.ALL, 5)
        vbox_misure.Add(sbs_misure, 0, wx.EXPAND | wx.ALL, 10)
        tab_misure.SetSizer(vbox_misure)
        self.notebook.AddPage(tab_misure, _("Disposizione"))

        # 6. TAB: ANNUNCI (issue 118)
        tab_annunci = wx.Panel(self.notebook)
        vbox_annunci = wx.BoxSizer(wx.VERTICAL)
        sb_annunci = wx.StaticBox(tab_annunci, label=_("Spiegazioni delle sigle del piè di pagina"))
        sbs_annunci = wx.StaticBoxSizer(sb_annunci, wx.VERTICAL)
        dove = {
            "entrambi": _("Alla sintesi e al braille"),
            "sintesi": _("Solo alla sintesi"),
            "braille": _("Solo al braille"),
            annunci.SPENTI: _("Da nessuna parte"),
        }
        sintesi = {
            annunci.AUTOMATICA: _("Automatica, lo screen reader attivo o la voce di Windows"),
            "nvda": "NVDA",
            "jaws": "JAWS",
            "sapi5": _("La voce di Windows, SAPI5"),
        }
        sbs_annunci.Add(wx.StaticText(sb_annunci, label=_("Dove vanno gli annunci:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 5)
        self.choice_dove = wx.Choice(sb_annunci, choices=[dove[chiave] for chiave in annunci.DOVE])
        sbs_annunci.Add(self.choice_dove, 0, wx.EXPAND | wx.ALL, 5)
        sbs_annunci.Add(wx.StaticText(sb_annunci, label=_("Sintesi:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 5)
        self.choice_sintesi = wx.Choice(sb_annunci, choices=[sintesi[chiave] for chiave in annunci.SINTESI])
        sbs_annunci.Add(self.choice_sintesi, 0, wx.EXPAND | wx.ALL, 5)
        self._mostra_gli_annunci(self.settings)
        vbox_annunci.Add(sbs_annunci, 0, wx.EXPAND | wx.ALL, 10)
        tab_annunci.SetSizer(vbox_annunci)
        self.notebook.AddPage(tab_annunci, _("Annunci"))

        main_vbox.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 10)

        # --- BOTTONI ---
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        btn_reset = wx.Button(panel, label=_("Reset Default"))
        btn_reset.Bind(wx.EVT_BUTTON, self.on_reset)
        btn_sizer.Add(btn_reset, 0, wx.RIGHT, 10)

        btn_sizer.AddStretchSpacer()

        btn_cancel = wx.Button(panel, wx.ID_CANCEL, _("Annulla"))
        btn_ok = wx.Button(panel, wx.ID_OK, _("OK"))
        btn_ok.SetDefault()

        btn_sizer.Add(btn_cancel, 0, wx.RIGHT, 10)
        btn_sizer.Add(btn_ok, 0)

        main_vbox.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(main_vbox)

    def _mostra_gli_annunci(self, impostazioni):
        dove, sintesi = annunci.scelte(impostazioni)
        self.choice_dove.SetSelection(annunci.DOVE.index(dove))
        self.choice_sintesi.SetSelection(annunci.SINTESI.index(sintesi))

    def on_change(self, event):
        self._update_preview()

    def on_volume_change(self, event):
        self._scrivi_volume(self.slider_vol.GetValue())
        # Il suono di prova deve farsi sentire al volume appena scelto: dalla
        # 10.13.62 una nota tenuta, e non piu' la campanella (issue 57).
        play_sound("prova_volume")

    def _scrivi_volume(self, val):
        """Scrive il volume nel file delle impostazioni, lasciando com'e' il
        resto, e fa rileggere ai suoni il volume nuovo."""
        import json

        from config import user_data_path

        self._volume_scritto = True
        settings_path = user_data_path("Tornello - Settings.json")
        try:
            temp_settings = {}
            if os.path.exists(settings_path):
                with open(settings_path, encoding="utf-8") as f:
                    temp_settings = json.load(f)
            temp_settings["volume"] = val
            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(temp_settings, f, indent=4)
        except (OSError, ValueError) as errore:
            # Il suono di prova legge il volume dal file appena scritto: se la
            # scrittura non riesce si sente il volume vecchio mentre il cursore
            # dice il nuovo, e chi giudica a orecchio viene ingannato. Qui non
            # si puo' aprire una finestra, perche' succede a ogni scatto del
            # cursore: resta il log.
            from gui.settings import _registra

            _registra(f"Volume non salvato: {errore}")
        invalida_volume_audio()

    def rimetti_il_volume(self):
        """Annullando la finestra, con Annulla, ESC o la chiusura, il file
        torna al volume di prima, se il cursore o Reset Default lo avevano
        cambiato. Fino alla 10.13.25 il volume nuovo restava nel file, e i
        suoni lo usavano, mentre il resto delle impostazioni tornava com'era."""
        if self._volume_scritto:
            self._scrivi_volume(self.volume_di_partenza)

    def on_reset(self, event):
        self.spin_size.SetValue(self.default_size)
        self.spin_dialog_size.SetValue(self.default_dialog_size)
        self.slider_vol.SetValue(self.default_volume)
        self.chk_fide.SetValue(True)
        if "it" in self.lang_codes:
            self.choice_lang.SetSelection(self.lang_codes.index("it"))
        else:
            self.choice_lang.SetSelection(0)

        self.spin_tr.SetValue(self.default_rgb_text[0])
        self.spin_tg.SetValue(self.default_rgb_text[1])
        self.spin_tb.SetValue(self.default_rgb_text[2])

        self.spin_dialog_tr.SetValue(self.default_dialog_rgb_text[0])
        self.spin_dialog_tg.SetValue(self.default_dialog_rgb_text[1])
        self.spin_dialog_tb.SetValue(self.default_dialog_rgb_text[2])

        self.spin_br.SetValue(self.default_rgb_back[0])
        self.spin_bg.SetValue(self.default_rgb_back[1])
        self.spin_bb.SetValue(self.default_rgb_back[2])

        self.spin_dialog_br.SetValue(self.default_dialog_rgb_back[0])
        self.spin_dialog_bg.SetValue(self.default_dialog_rgb_back[1])
        self.spin_dialog_bb.SetValue(self.default_dialog_rgb_back[2])

        self._ripristina_le_misure()
        self._mostra_gli_annunci(annunci.DI_PARTENZA)
        self.on_volume_change(None)
        self._update_preview()

    def _ripristina_le_misure(self):
        """Le due misure di fabbrica. I campi ne mostrano la percentuale su
        questa finestra, ma si salva che sono quelle di fabbrica."""
        self.misure_ripristinate = True
        self._misure_salvate = dict.fromkeys(self._misure_salvate)
        self.spin_albero.SetValue(self.misure.albero_di_fabbrica)
        self.spin_barra.SetValue(self.misure.barra_di_fabbrica)
        self._mostrate = {"tree_width_percent": self.spin_albero.GetValue(), "status_height_percent": self.spin_barra.GetValue()}

    def on_reset_misure(self, event):
        """Il pulsante della scheda Disposizione: solo le due misure, mentre
        Reset Default riporta tutto. Il fuoco va sul primo campo, e lo screen
        reader ne legge il valore: se no non si sentirebbe niente."""
        self._ripristina_le_misure()
        self.spin_albero.SetFocus()

    def _misura_scelta(self, chiave, campo):
        return self._misure_salvate[chiave] if campo.GetValue() == self._mostrate[chiave] else campo.GetValue()

    def _get_current_values(self):
        size = self.spin_size.GetValue()
        dialog_size = self.spin_dialog_size.GetValue()
        vol = self.slider_vol.GetValue()

        tr = self.spin_tr.GetValue()
        tg = self.spin_tg.GetValue()
        tb = self.spin_tb.GetValue()

        dialog_tr = self.spin_dialog_tr.GetValue()
        dialog_tg = self.spin_dialog_tg.GetValue()
        dialog_tb = self.spin_dialog_tb.GetValue()

        br = self.spin_br.GetValue()
        bg = self.spin_bg.GetValue()
        bb = self.spin_bb.GetValue()

        dialog_br = self.spin_dialog_br.GetValue()
        dialog_bg = self.spin_dialog_bg.GetValue()
        dialog_bb = self.spin_dialog_bb.GetValue()

        return (
            size,
            dialog_size,
            vol,
            [tr, tg, tb],
            [dialog_tr, dialog_tg, dialog_tb],
            [br, bg, bb],
            [dialog_br, dialog_bg, dialog_bb],
        )

    def _update_preview(self):
        (
            size,
            dialog_size,
            vol,
            text_rgb,
            dialog_text_rgb,
            back_rgb,
            dialog_back_rgb,
        ) = self._get_current_values()

        # L'anteprima sta in un dialogo, ma mostra la finestra principale:
        # senza le chiavi dei dialoghi apply_visual_settings ripiega su
        # quelle della principale, i valori appena scelti.
        temp_settings = {"font_size": size, "rgb_text": text_rgb, "rgb_back": back_rgb}
        apply_visual_settings(self.preview_text, temp_settings)

    def get_settings(self):
        (
            size,
            dialog_size,
            vol,
            text_rgb,
            dialog_text_rgb,
            back_rgb,
            dialog_back_rgb,
        ) = self._get_current_values()

        lang_idx = self.choice_lang.GetSelection()
        if lang_idx != wx.NOT_FOUND and lang_idx < len(self.lang_codes):
            lang_val = self.lang_codes[lang_idx]
        else:
            lang_val = "it"

        return {
            "font_size": size,
            "dialog_font_size": dialog_size,
            "volume": vol,
            "rgb_text": text_rgb,
            "dialog_rgb_text": dialog_text_rgb,
            "rgb_back": back_rgb,
            "dialog_rgb_back": dialog_back_rgb,
            "language": lang_val,
            "check_fide_at_startup": self.chk_fide.GetValue(),
            "tree_width_percent": self._misura_scelta("tree_width_percent", self.spin_albero),
            "status_height_percent": self._misura_scelta("status_height_percent", self.spin_barra),
            "annunci_dove": annunci.DOVE[self.choice_dove.GetSelection()],
            "annunci_sintesi": annunci.SINTESI[self.choice_sintesi.GetSelection()],
        }
