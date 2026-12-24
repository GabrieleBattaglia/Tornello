import json
import os

import wx

from config import user_data_path

SETTINGS_FILE = user_data_path("Tornello - Settings.json")


def _registra(messaggio):
    """Scrive in error.log un guasto che l'utente non vedrebbe altrimenti.

    La funzione vera sta in db_players, e si importa qui dentro e non in cima
    perche' quel modulo si porta dietro requests e mezzo programma: il costo si
    paga solo quando qualcosa e' andato storto davvero.
    """
    try:
        from db_players import _scrivi_log_errore

        _scrivi_log_errore(messaggio)
    except Exception:
        # Siamo gia' dentro la gestione di un guasto: se anche il log non si
        # scrive non c'e' altro da fare, e alzare qui nasconderebbe l'errore
        # vero.
        pass

DEFAULT_SETTINGS = {
    "font_size": 12,
    "dialog_font_size": 12,
    "volume": 50,
    "rgb_text": [0, 100, 0],  # Percentaggi (0-100)
    "dialog_rgb_text": [0, 100, 0],
    "rgb_back": [0, 0, 0],  # Percentaggi (0-100)
    "dialog_rgb_back": [0, 0, 0],
    "language": "it",
    "check_fide_at_startup": True,
    # Le misure della finestra principale in percentuale, o None per quelle di
    # fabbrica (issue 107, vedi gui/misure.py).
    "tree_width_percent": None,
    "status_height_percent": None,
}


def load_settings():
    """Carica le impostazioni globali dal file JSON.

    Se il file non si legge si riparte dai valori di fabbrica, che e' l'unica
    cosa sensata da fare: senza impostazioni il programma deve comunque
    partire. Ma il fatto viene scritto in error.log, perche' altrimenti
    nessuno saprebbe mai che corpo del carattere, colori, volume e lingua sono
    tornati quelli di fabbrica per un file corrotto, e alla prima modifica
    delle preferenze il file rovinato verrebbe sovrascritto senza rimedio.
    """
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                loaded = json.load(f)
                settings = DEFAULT_SETTINGS.copy()
                settings.update(loaded)
                return settings
        except (OSError, ValueError) as errore:
            _registra(f"Impostazioni illeggibili, si riparte dai valori di fabbrica: {errore}")
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    """Salva le impostazioni globali su file JSON.

    Risponde vero solo se sono riuscite tutte e due le scritture, quella delle
    impostazioni e quella della lingua: chi chiama deve poter dire la verita'
    all'utente invece di annunciare un salvataggio che non c'e' stato.
    """
    riuscito = True
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
    except OSError as errore:
        _registra(f"Impostazioni non salvate: {errore}")
        riuscito = False

    # Il volume dei suoni viene tenuto in memoria da utils per non rileggere il
    # file a ogni effetto: se qui e' cambiato, quella copia va buttata.
    try:
        from utils import invalida_volume_audio

        invalida_volume_audio()
    except ImportError:
        pass

    # Sincronizza selected_language.json con il codice lingua delle impostazioni
    try:
        lang_code = settings.get("language", "it")
        selected_lang_file = user_data_path("selected_language.json")
        data = {}
        if os.path.exists(selected_lang_file):
            try:
                with open(selected_lang_file, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                pass

        data["language_code"] = lang_code
        if "available_languages" not in data:
            data["available_languages"] = ["en", "es", "fr", "it", "pt"]

        with open(selected_lang_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except OSError as errore:
        # La lingua all'avvio la decide polipo leggendo questo file, non le
        # impostazioni: se la scrittura fallisce in silenzio, l'utente riavvia
        # come gli e' stato detto e ritrova la lingua di prima.
        _registra(f"Lingua non salvata in selected_language.json: {errore}")
        riuscito = False

    return riuscito


def salva_impostazione(chiave, valore):
    """Scrive nel file delle impostazioni una chiave sola, e lascia com'e'
    tutto il resto, selected_language.json compreso.
    Serve alle scritture che il programma fa da se', come il rinvio
    dell'avviso sulle copie di sicurezza vecchie (10.8.11). save_settings non
    va bene per loro: riallinea la lingua di avvio a settings["language"], e
    per chi non ha mai salvato le Preferenze quella lingua e' l'italiano dei
    valori di fabbrica, mentre polipo aveva avviato il programma nella lingua
    del sistema, scritta da config al primo avvio.
    Un file che c'e' ma non si legge non si tocca: riscrivendolo si
    perderebbero le impostazioni che contiene, e load_settings lo ha gia'
    annotato in error.log. Risponde vero se la chiave e' arrivata sul disco.
    """
    impostazioni = {}
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                impostazioni = json.load(f)
        except (OSError, ValueError) as errore:
            _registra(f"Impostazione {chiave} non salvata, file illeggibile: {errore}")
            return False
        if not isinstance(impostazioni, dict):
            _registra(f"Impostazione {chiave} non salvata, file senza un dizionario")
            return False
    impostazioni[chiave] = valore
    from utils import scrivi_json_atomico

    try:
        scrivi_json_atomico(SETTINGS_FILE, impostazioni, indent=4)
    except (OSError, TypeError, ValueError) as errore:
        _registra(f"Impostazione {chiave} non salvata: {errore}")
        return False
    return True


def pct_to_byte(pct):
    """Converte un valore percentuale (0-100) in byte (0-255)."""
    val = int((pct / 100) * 255)
    return max(0, min(255, val))


# Il contrasto minimo fra il testo e lo sfondo dei dialoghi perche' la
# finestra delle impostazioni li usi: 4,5 a 1, il livello AA delle linee
# guida WCAG 2 per il testo (criterio 1.4.3).
CONTRASTO_MINIMO_DEI_DIALOGHI = 4.5


def tema_dei_dialoghi(settings):
    """Il corpo del carattere e i colori del testo e dello sfondo dei
    dialoghi, in percentuali come nelle impostazioni: dove mancano, quelli
    della finestra principale, e poi quelli di serie."""
    fs = settings.get("dialog_font_size", settings.get("font_size", 12))
    rgb_text = settings.get("dialog_rgb_text", settings.get("rgb_text", [0, 100, 0]))
    rgb_back = settings.get("dialog_rgb_back", settings.get("rgb_back", [0, 0, 0]))
    return fs, rgb_text, rgb_back


def rapporto_di_contrasto(primo, secondo):
    """Il rapporto di contrasto fra due colori dati in percentuali, come lo
    misurano le linee guida WCAG 2: da 1, nessun contrasto, a 21, nero su
    bianco. I colori passano prima da pct_to_byte, come quando si danno."""

    def luminanza(percentuali):
        canali = []
        for pct in percentuali:
            valore = pct_to_byte(pct) / 255
            canali.append(valore / 12.92 if valore <= 0.03928 else ((valore + 0.055) / 1.055) ** 2.4)
        return 0.2126 * canali[0] + 0.7152 * canali[1] + 0.0722 * canali[2]

    chiara, scura = sorted((luminanza(primo), luminanza(secondo)), reverse=True)
    return (chiara + 0.05) / (scura + 0.05)


def dialoghi_leggibili(settings):
    """Vero se il testo dei dialoghi si legge sul loro sfondo, con almeno il
    contrasto minimo. Lo chiede la finestra delle impostazioni, da cui quei
    colori si correggono: con dei colori illeggibili, per esempio il testo
    uguale allo sfondo, resta in quelli di sistema."""
    _fs, rgb_text, rgb_back = tema_dei_dialoghi(settings)
    return rapporto_di_contrasto(rgb_text, rgb_back) >= CONTRASTO_MINIMO_DEI_DIALOGHI


def selezione_leggibile(albero):
    """La voce scelta di un albero coi colori della selezione di Windows,
    bianco su blu, o nero su grigio chiaro quando il fuoco e' altrove. wx da'
    agli alberi il tema di Esplora file, che sullo sfondo nero di Tornello
    scriveva la voce scelta in nero su blu scurissimo, contrasto 1,21 a 1, e
    senza il fuoco in nero su nero (issue 106). Vale per qualunque sfondo e
    per i temi ad alto contrasto, e NVDA legge le voci come prima."""
    if wx.Platform != "__WXMSW__":
        return
    import ctypes

    togli_il_tema = ctypes.WinDLL("uxtheme").SetWindowTheme
    togli_il_tema.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    togli_il_tema(albero.GetHandle(), "", "")


def apply_visual_settings(control, settings, force_dialog=False):
    """Applica font, colore di testo e colore di sfondo a un controllo wxPython per l'accessibilità."""
    # Rileva automaticamente se il controllo fa parte di una finestra di dialogo
    is_dialog = force_dialog
    if not is_dialog:
        p = control
        while p:
            if isinstance(p, wx.Dialog):
                is_dialog = True
                break
            p = p.GetParent()

    if is_dialog:
        fs, rgb_text, rgb_back = tema_dei_dialoghi(settings)
    else:
        fs = settings.get("font_size", 12)
        rgb_text = settings.get("rgb_text", [0, 100, 0])
        rgb_back = settings.get("rgb_back", [0, 0, 0])

    fg_col = wx.Colour(
        pct_to_byte(rgb_text[0]), pct_to_byte(rgb_text[1]), pct_to_byte(rgb_text[2])
    )
    bg_col = wx.Colour(
        pct_to_byte(rgb_back[0]), pct_to_byte(rgb_back[1]), pct_to_byte(rgb_back[2])
    )

    font = wx.Font(
        fs, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL
    )

    control.SetFont(font)
    control.SetForegroundColour(fg_col)
    control.SetBackgroundColour(bg_col)

    if isinstance(control, wx.TreeCtrl):
        selezione_leggibile(control)
    if isinstance(control, wx.TextCtrl):
        attr = wx.TextAttr(fg_col, bg_col, font)
        control.SetDefaultStyle(attr)
        if control.GetValue():
            control.SetStyle(0, control.GetLastPosition(), attr)

    control.Refresh()
    control.Update()


def applica_tema_a_tutti(finestra, settings, tranne=()):
    """Il tema a una finestra e a tutto quello che contiene, a ogni livello:
    il pannello che scorre, i riquadri e i loro controlli, le pagine di un
    Notebook, i pulsanti. Dalla 10.13.58 (issue 68) lo usano la finestra
    di programmazione, quella del risultato e le impostazioni: fino alla
    10.13.57 la programmazione dava il tema alla sola finestra, e i
    controlli restavano nel carattere di sistema con il testo nero, dipinto
    sullo sfondo dei dialoghi, che di serie e' nero anche lui; il risultato
    lasciava fuori il riquadro e i pulsanti Annulla e Conferma Risultato, le
    impostazioni davano il tema alla sola anteprima. Nominare i controlli uno
    per uno, come fanno le altre finestre, lascia indietro quelli che nascono
    dopo, come i trentuno giorni della programmazione.
    I controlli in tranne restano come sono, con quello che contengono:
    l'anteprima delle impostazioni, che mostra il tema della finestra
    principale. Le finestre di primo livello figlie, come un dialogo aperto
    da questa, non si toccano: hanno il loro tema."""
    apply_visual_settings(finestra, settings)
    for figlio in finestra.GetChildren():
        if figlio.IsTopLevel() or any(figlio is escluso for escluso in tranne):
            continue
        applica_tema_a_tutti(figlio, settings, tranne)
