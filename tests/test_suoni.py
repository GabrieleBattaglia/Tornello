"""I suoni della finestra dei risultati. Issue 51.

Fino alla 10.6.0 la finestra suonava la campanella, il preset notifica, in
tre momenti: all'apertura, a ogni arrivo del focus sui quattro pulsanti
Pianifica, Ritira, Annulla e Conferma, e premendo Pianifica, proprio mentre
la finestra di programmazione suonava il bip del giorno. Dalla 10.6.1 ci sono
due eventi suoi, uno per l'apertura e uno per i pulsanti, con due preset che
Tornello non usa per nient'altro: una regola del parco vuole un suono per
ogni evento. Dalla 10.6.2 l'annullamento della programmazione suona una
volta sola, e non piu' due; dalla 10.13.24 conferma e annullamento della
finestra del risultato si sentono in ogni modo di chiusura. Dalla 10.10.0 anche il ripristino riuscito di
una copia di sicurezza ha il suo evento, con le stesse regole (issue 39), e
dalla 10.12.0 la finestra della composizione manuale del turno ne ha tre, per
la coppia aggiunta, la coppia con avvertimenti e la coppia tolta, piu' due
per Inverti colori, senza e con avvertimenti, e dalla 10.13.0 altri due per
Proposta automatica (issue 38). Dalla 10.13.42 la coppia con avvertimenti
lascia il posto all'avvertimento, che segue il suono dell'azione. Dalla
10.13.62 la campanella non suona piu' in nessun punto di Tornello: l'avvio
della procedura di un torneo nuovo, l'avviso degli omonimi ambigui della
sincronizzazione e il suono di prova del volume hanno ciascuno il suo evento,
e nessun preset serve due eventi in tutto il programma (issue 57). Dalla
10.19.10 le due voci del PUB nel menu Aiuto hanno i loro eventi, con i preset
di MESS e di MeTeOra (issue 70); dove suonano lo prova test_pub.py.
Niente suona davvero: la collezione dei preset si legge come json, i
sorgenti come testo, e dove servono le finestre vere play_sound e' sostituita
da una finta che annota gli eventi.
"""

import json
import os
import re
from functools import cache
from types import SimpleNamespace

import pytest

RADICE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CARTELLA_SRC = os.path.join(RADICE, "src")
FINESTRA_DEI_RISULTATI = os.path.join(CARTELLA_SRC, "gui", "dialogs", "result_dialog.py")

# I due eventi nati con la 10.6.1, quello del ripristino, nato con la
# 10.10.0, i sette della composizione manuale del turno, nati con la
# 10.12.0 e la 10.13.0, i tre che con la 10.13.62 lasciano la campanella e
# i due delle voci del PUB, nati con la 10.19.10.
EVENTI_NUOVI = (
    "apertura_risultati",
    "controllo_risultati",
    "ripristino",
    "coppia_aggiunta",
    "avvertimento",
    "coppia_tolta",
    "coppia_invertita",
    "coppia_invertita_avvertimento",
    "proposta_coppie",
    "proposta_coppie_avvertimento",
    "nuovo_torneo",
    "omonimi_ambigui",
    "prova_volume",
    "pub_entra",
    "pub_aiuto",
    # La finestra del sorteggio di un girone, dalla 10.24.0 (issue 92).
    "sorteggio",
    "numero_del_sorteggio",
    "numeri_tolti",
    # Le partite arbitrate con Orologic, dalla 12.2.0 (issue 115).
    "orologic_parte",
    "orologic_risultato",
)
# Dove suonano i tre eventi della 10.13.62, che fino alla 10.13.61 suonavano
# la campanella (issue 57).
AL_POSTO_DELLA_CAMPANELLA = {
    "nuovo_torneo": os.path.join("gui", "main_frame.py"),
    "omonimi_ambigui": os.path.join("gui", "dialogs", "sync_database_dialog.py"),
    "prova_volume": os.path.join("gui", "dialogs", "visual_settings_dialog.py"),
}
CAMPANELLA = "notifica"

# Le chiamate con il nome scritto per intero, play_sound("...") oppure
# Acusticator.play("..."), e dalla 10.13.42 self._suona("..."), che nella
# composizione manuale annulla l'avvertimento in attesa e poi chiama
# play_sound. Le f-string, come risultato_{val}, restano fuori: prima delle
# virgolette hanno la f.
CHIAMATA_LETTERALE = re.compile(r"""(?:play_sound|Acusticator\.play|_suona)\(\s*["']([^"']+)["']""")


def _leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        return f.read()


@cache
def chiamate_letterali():
    """Ogni nome passato per intero a un suono sotto src, con il file che lo
    chiama, come coppie (nome, file relativo)."""
    trovate = []
    for radice, _cartelle, files in os.walk(CARTELLA_SRC):
        for nome in files:
            if nome.endswith(".py"):
                percorso = os.path.join(radice, nome)
                relativo = os.path.relpath(percorso, CARTELLA_SRC)
                trovate += [(n, relativo) for n in CHIAMATA_LETTERALE.findall(_leggi(percorso))]
    return tuple(trovate)


@cache
def collezione():
    """La collezione dei preset di GBUtils, letta come json e senza suonare
    niente. Se GBUtils non c'e', le prove che la chiedono vengono saltate."""
    GBUtils = pytest.importorskip("GBUtils")
    percorso = os.path.join(os.path.dirname(os.path.abspath(GBUtils.__file__)), "Acu_Collection.json")
    return json.loads(_leggi(percorso))


def impronta(preset):
    """Cio' che si sente di un preset: score, forma d'onda e inviluppo. Nome e
    descrizione non contano, e due preset con la stessa impronta sono lo
    stesso suono."""
    return json.dumps([preset.get("score"), preset.get("kind", 1), preset.get("adsr")])


class TestEventiNuovi:
    def test_i_due_eventi_esistono(self):
        from utils import EVENTI

        for evento in EVENTI_NUOVI:
            assert evento in EVENTI, f"manca l'evento {evento}"

    def test_i_preset_sono_diversi_fra_loro(self):
        from utils import EVENTI

        preset = [EVENTI[evento] for evento in EVENTI_NUOVI]
        assert len(set(preset)) == len(preset)

    def test_la_finestra_delle_copie_suona_il_ripristino(self):
        nomi = {n for n, file in chiamate_letterali() if file == os.path.join("gui", "dialogs", "backup_cleanup_dialog.py")}
        assert "ripristino" in nomi

    @pytest.mark.parametrize("evento", EVENTI_NUOVI)
    def test_nessun_altro_evento_usa_il_preset(self, evento):
        from utils import EVENTI

        preset = EVENTI[evento]
        altri = sorted(e for e, p in EVENTI.items() if p == preset and e != evento)
        assert altri == [], f"{preset} suona anche per {altri}"

    @pytest.mark.parametrize("evento", EVENTI_NUOVI)
    def test_nessuna_chiamata_diretta_usa_il_preset(self, evento):
        # Ogni nome si traduce come fa play_sound: se e' un evento vale il suo
        # preset, altrimenti e' gia' il nome di un preset.
        from utils import EVENTI

        preset = EVENTI[evento]
        estranee = sorted(
            f"{nome} in {file}"
            for nome, file in chiamate_letterali()
            if EVENTI.get(nome, nome) == preset and nome != evento
        )
        assert estranee == [], f"{preset} suona anche da {estranee}"

    @pytest.mark.parametrize("evento", EVENTI_NUOVI)
    def test_il_preset_esiste_nella_collezione(self, evento):
        from utils import EVENTI

        preset = collezione().get(EVENTI[evento])
        assert preset is not None, f"{EVENTI[evento]} non e' nella collezione"
        assert preset.get("score"), f"{EVENTI[evento]} non ha note"

    @pytest.mark.parametrize("evento", EVENTI_NUOVI)
    def test_nessun_altro_suono_di_tornello_e_identico(self, evento):
        # Un preset con un altro nome ma lo stesso suono non sarebbe originale.
        from utils import EVENTI

        dati = collezione()
        preset = EVENTI[evento]
        usati = set(EVENTI.values()) | {EVENTI.get(n, n) for n, _file in chiamate_letterali()}
        uguali = sorted(
            nome
            for nome in usati - {preset}
            if nome in dati and impronta(dati[nome]) == impronta(dati[preset])
        )
        assert uguali == [], f"{preset} suona come {uguali}"

    def test_le_chiamate_letterali_si_trovano(self):
        # La prova qui sopra vale solo se la ricerca trova davvero le chiamate:
        # fra quelle dirette c'e' per esempio apertura, in main_frame.
        nomi = {n for n, _file in chiamate_letterali()}
        assert {"apertura", "cancellato", "apertura_risultati", "controllo_risultati"} <= nomi
        assert not any(n.startswith("risultato_") for n in nomi)

    @pytest.mark.parametrize("evento", EVENTI_NUOVI)
    def test_il_preset_non_e_un_onda_quadra(self, evento):
        # Gabriele trova aggressiva l'onda quadra, il kind 2 di Acusticator.
        from utils import EVENTI

        assert collezione()[EVENTI[evento]].get("kind", 1) != 2


class TestNessunPresetPerDueEventi:
    """Dalla 10.13.62 la regola vale per tutto Tornello, e non solo per gli
    eventi nuovi: ogni preset che il programma suona lo raggiunge con un nome
    solo, la chiave di EVENTI o il nome del preset nelle chiamate dirette, e
    lo stesso nome si puo' chiamare da piu' punti, come errore o conferma.
    Fino alla 10.13.61 la campanella suonava per l'avvio della procedura di un
    torneo nuovo, per gli omonimi ambigui della sincronizzazione e per la
    prova del volume, e la rimozione di un giocatore dal database chiamava
    per nome il preset dell'evento rimozione_giocatore (issue 57)."""

    def test_nessun_preset_serve_due_eventi(self):
        from utils import EVENTI

        nomi = set(EVENTI) | {n for n, _file in chiamate_letterali()}
        per_preset = {}
        for nome in nomi:
            per_preset.setdefault(EVENTI.get(nome, nome), set()).add(nome)
        doppi = {preset: sorted(chi) for preset, chi in per_preset.items() if len(chi) > 1}
        assert doppi == {}, f"preset che servono piu' eventi: {doppi}"

    def test_la_campanella_non_suona_piu(self):
        from utils import EVENTI

        assert CAMPANELLA not in EVENTI
        assert CAMPANELLA not in EVENTI.values()
        chiamate = sorted(file for n, file in chiamate_letterali() if EVENTI.get(n, n) == CAMPANELLA)
        assert chiamate == []

    @pytest.mark.parametrize(("evento", "file"), sorted(AL_POSTO_DELLA_CAMPANELLA.items()))
    def test_ogni_evento_suona_dove_suonava_la_campanella(self, evento, file):
        chi = sorted(f for n, f in chiamate_letterali() if n == evento)
        assert chi == [file]


class TestAlPostoDellaCampanella:
    """I tre eventi della 10.13.62 nei loro punti, con play_sound sostituita
    da una finta che annota (issue 57). La prova del volume si prova in
    test_comandi_delle_finestre.py, con la finestra delle impostazioni vera."""

    def test_la_procedura_di_un_torneo_nuovo(self, app_grafica, suoni):
        import gui.main_frame as mf

        alberi = []
        # Dalla 10.19.21 la procedura guidata chiede prima se si puo'
        # lasciare il torneo aperto: qui non ce n'e' uno.
        finta = SimpleNamespace(
            populate_new_tournament_wizard_tree=lambda: alberi.append(suoni[:]),
            _si_puo_lasciare_il_torneo=lambda: True,
            update_menu_states=lambda: None,
        )
        mf.MainFrame.start_new_tournament_wizard(finta)
        assert suoni == ["nuovo_torneo"]
        # Il suono arriva prima dell'albero della procedura.
        assert alberi == [["nuovo_torneo"]]
        assert finta.creation_mode

    def test_gli_omonimi_ambigui_della_sincronizzazione_in_blocco(self, app_grafica, suoni, monkeypatch):
        import wx

        from gui.dialogs import sync_database_dialog as modulo

        class Avanzamento:
            def __init__(self, *a, **k):
                pass

            def Update(self, *a, **k):
                return True, False

            def Destroy(self):
                pass

        messaggi = []

        class Messaggio:
            def __init__(self, genitore, titolo, testo, *a, **k):
                messaggi.append((titolo, suoni[:]))

            def ShowModal(self):
                return wx.ID_OK

            def Destroy(self):
                pass

        monkeypatch.setattr(modulo, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        monkeypatch.setattr(modulo.wx, "ProgressDialog", Avanzamento)
        monkeypatch.setattr(modulo, "AccessibleMsgDialog", Messaggio)
        monkeypatch.setattr(modulo, "save_players_db", lambda db: None)
        dialogo = modulo.SyncDatabaseDialog(None, {})
        risolti = []
        try:
            dialogo._resolve_ambiguous_changes = risolti.append
            dialogo.changes = [
                {"is_ambiguous": True, "player_id": "R1", "local_player": {"last_name": "Rossi", "first_name": "Mario"}},
            ]
            suoni.clear()
            dialogo.on_bulk_sync(None)
        finally:
            dialogo.Destroy()
        # Il suono degli omonimi arriva con il messaggio che li conta, prima
        # della risoluzione uno per uno.
        assert suoni == ["fide_attesa", "omonimi_ambigui"]
        assert messaggi == [("Risoluzione Omonimi", ["fide_attesa", "omonimi_ambigui"])]
        assert len(risolti) == 1


class TestSuoniInFila:
    """Dalla 10.13.42 l'avvertimento segue il suono dell'azione: suona_in_fila
    fa partire il primo suono subito e gli altri da un timer, ciascuno alla
    fine del precedente. Il timer qui e' finto, e niente suona."""

    @pytest.mark.parametrize("evento", ["avvertimento", "coppia_aggiunta", "proposta_coppie_avvertimento"])
    def test_la_durata_e_quella_delle_note_della_collezione(self, evento):
        from utils import EVENTI, durata_del_suono

        preset = collezione().get(EVENTI[evento])
        assert durata_del_suono(evento) == pytest.approx(sum(nota[1] for nota in preset["score"]))

    def test_un_preset_che_non_esiste_dura_zero(self):
        from utils import durata_del_suono

        assert durata_del_suono("preset_che_non_esiste_davvero") == 0.0

    def test_il_primo_subito_gli_altri_uno_dopo_l_altro(self, monkeypatch):
        import threading

        import utils

        suonati, timer = [], []

        class TimerFinto:
            def __init__(self, ritardo, funzione, args=()):
                self.voce = [ritardo, funzione, args, None]
                self.daemon = False
                timer.append(self)

            def start(self):
                self.voce[3] = self.daemon

        monkeypatch.setattr(utils, "play_sound", lambda evento, *a, **k: suonati.append(evento))
        monkeypatch.setattr(utils, "durata_del_suono", {"azione": 0.3, "avvertimento": 0.2, "terzo": 0.1}.get)
        monkeypatch.setattr(threading, "Timer", TimerFinto)

        restituiti = utils.suona_in_fila(["azione", "avvertimento", "terzo"], {"base_volume": 0.4}, pausa=0.05)

        assert suonati == ["azione"]
        assert [(round(t.voce[0], 6), t.voce[2]) for t in timer] == [
            (0.35, ("avvertimento", {"base_volume": 0.4})),
            (0.6, ("terzo", {"base_volume": 0.4})),
        ]
        assert all(t.voce[1] is utils.play_sound for t in timer)
        # Partiti, e da thread che non tengono aperto il programma.
        assert [t.voce[3] for t in timer] == [True, True]
        # I timer tornano a chi chiama, che puo' annullarli.
        assert restituiti == timer


class TestSuoniAccodati:
    """Dalla 10.29.4 il suono del risultato, del turno concluso e del ritiro
    aspettano la fine di quello che sta suonando, di solito la conferma della
    finestra del risultato. Il timer e l'orologio qui sono finti."""

    @pytest.fixture
    def fila(self, monkeypatch):
        import threading
        import time
        import types

        import GBUtils

        import utils

        stato = types.SimpleNamespace(ora=100.0, partiti=[], timer=[])

        class TimerFinto:
            def __init__(self, ritardo, funzione, args=()):
                self.ritardo, self.funzione, self.args = ritardo, funzione, args
                self.daemon = self.avviato = False
                stato.timer.append(self)

            def start(self):
                self.avviato = self.daemon

        monkeypatch.setattr(threading, "Timer", TimerFinto)
        monkeypatch.setattr(time, "monotonic", lambda: stato.ora)
        monkeypatch.setattr(GBUtils.Acusticator, "play", lambda nome, **k: stato.partiti.append(nome) or True)
        monkeypatch.setattr(utils, "_fine_dei_suoni", 0.0)
        return stato

    def test_senza_altri_suoni_parte_subito(self, fila):
        import utils

        assert utils.accoda_suono("risultato_1-0") is None
        assert fila.partiti == ["tornello_risultato_1_0"]
        assert fila.timer == []

    def test_dopo_la_conferma_uno_alla_volta(self, fila):
        import utils

        torneo = {"base_volume": 0.4}
        utils.play_sound("conferma", torneo)
        primo = utils.accoda_suono("risultato_1-F", torneo)
        secondo = utils.accoda_suono("ritiro_giocatore", torneo)

        assert fila.partiti == ["roger_cw_conferma"]
        assert fila.timer == [primo, secondo]
        assert all(t.avviato and t.funzione is utils.play_sound for t in fila.timer)
        assert [t.args for t in fila.timer] == [("risultato_1-F", torneo), ("ritiro_giocatore", torneo)]
        conferma, risultato = (utils.durata_del_suono(e) for e in ("conferma", "risultato_1-F"))
        assert primo.ritardo == pytest.approx(conferma + 0.06)
        assert secondo.ritardo == pytest.approx(primo.ritardo + risultato + 0.06)

    def test_finito_il_suono_di_prima_parte_subito(self, fila):
        import utils

        utils.play_sound("conferma")
        fila.ora += 1
        assert utils.accoda_suono("risultato_0-1") is None
        assert fila.partiti == ["roger_cw_conferma", "tornello_risultato_0_1"]

    def test_col_volume_a_zero_nessuno_aspetta(self, fila):
        import utils

        muto = {"base_volume": 0}
        utils.play_sound("conferma", muto)
        assert utils.accoda_suono("risultato_1-0", muto) is None
        assert fila.partiti == []
        assert fila.timer == []


class TestFinestraDeiRisultati:
    def test_la_campanella_non_suona_piu(self):
        testo = _leggi(FINESTRA_DEI_RISULTATI)
        assert not re.search(r"""play_sound\(\s*["']notifica["']""", testo)

    def test_la_finestra_usa_i_due_eventi(self):
        nomi = {n for n, file in chiamate_letterali() if file == os.path.relpath(FINESTRA_DEI_RISULTATI, CARTELLA_SRC)}
        assert {"apertura_risultati", "controllo_risultati"} <= nomi


@pytest.fixture
def suoni(monkeypatch):
    """Sostituisce play_sound e bip_di_scelta con due finte che annotano,
    e rende innocuo EndModal: le finestre di queste prove non sono mai
    mostrate, e wx rifiuterebbe di chiuderne una che non e' modale. Lo si
    sostituisce su wx.Dialog, cosi' un EndModal scritto in una delle due
    finestre resta quello vero e viene provato."""
    import wx

    import utils

    registro = []
    monkeypatch.setattr(utils, "play_sound", lambda evento, *a, **k: registro.append(evento))
    monkeypatch.setattr(utils, "bip_di_scelta", lambda *a, **k: registro.append("bip"))
    monkeypatch.setattr(wx.Dialog, "EndModal", lambda self, codice: registro.append(f"fine {codice}"))
    return registro


def _finestra_dei_risultati():
    from gui.dialogs.result_dialog import ResultDialog

    return ResultDialog(None, "Bianchi Luca", "Russo Marco", 1, 2, 3, None, {}, {})


def _tasto(codice):
    """Un evento di tastiera finto, quanto basta a on_key_down."""
    return SimpleNamespace(GetKeyCode=lambda: codice, Skip=lambda: None)


class TestSuoniDelleFinestre:
    def test_apertura_e_pulsanti(self, app_grafica, suoni):
        dialogo = _finestra_dei_risultati()
        try:
            assert suoni == ["apertura_risultati"]
            suoni.clear()
            dialogo.on_control_focus(SimpleNamespace(Skip=lambda: None))
            assert suoni == ["controllo_risultati"]
        finally:
            dialogo.Destroy()

    def test_pianifica_e_esc_suonano_solo_l_annullamento(self, app_grafica, suoni, monkeypatch):
        # ESC nella finestra di programmazione passa da on_key_down, come
        # quando la si usa davvero; fino alla 10.6.1 l'annullamento suonava
        # due volte, una in EndModal della ScheduleDialog e una in on_schedule.
        import wx

        from gui.dialogs import result_dialog

        def mostra_e_annulla(finestra):
            finestra.on_key_down(_tasto(wx.WXK_ESCAPE))
            return wx.ID_CANCEL

        monkeypatch.setattr(result_dialog.ScheduleDialog, "ShowModal", mostra_e_annulla)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            dialogo.on_schedule(None)
            assert [s for s in suoni if not s.startswith("fine")] == ["cancellato"]
            assert dialogo.selected_action is None
        finally:
            dialogo.Destroy()

    def test_pianifica_e_invio_suonano_solo_la_partita_pianificata(self, app_grafica, suoni, monkeypatch):
        import wx

        from gui.dialogs import result_dialog

        def mostra_e_conferma(finestra):
            finestra.on_key_down(_tasto(wx.WXK_RETURN))
            return wx.ID_OK

        monkeypatch.setattr(result_dialog.ScheduleDialog, "ShowModal", mostra_e_conferma)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            dialogo.on_schedule(None)
            assert [s for s in suoni if not s.startswith("fine")] == ["pianifica_crea"]
            assert dialogo.selected_action == "schedule"
        finally:
            dialogo.Destroy()


def _esiti(suoni):
    """I suoni senza le chiusure annotate dalla fixture."""
    return [s for s in suoni if not s.startswith("fine")]


class TestSuonoDellaChiusura:
    """Dalla 10.13.24 la finestra del risultato suona l'esito in ogni modo di
    chiusura, una volta sola. Fino alla 10.13.23 lo suonava un EndModal
    ridefinito, che la chiusura normale di wx non chiama: INVIO sul pulsante
    predefinito, ESC, Annulla e Conferma Risultato chiudevano in silenzio.
    Qui ShowModal di wx.Dialog e' sostituito da una finta che fa quello che
    farebbe l'utente, e risponde con il pulsante della chiusura, come wx."""

    @pytest.mark.parametrize(("pulsante", "atteso"), [("ID_OK", ["conferma"]), ("ID_CANCEL", ["cancellato"])])
    def test_la_chiusura_normale_di_wx(self, app_grafica, suoni, monkeypatch, pulsante, atteso):
        # Conferma Risultato, o INVIO sul pulsante predefinito; Annulla, ESC
        # o la chiusura della finestra: wx chiude da se', con EndModal del
        # C++, e ShowModal ritorna con il pulsante.
        import wx

        monkeypatch.setattr(wx.Dialog, "ShowModal", lambda finestra: getattr(wx, pulsante))
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            assert dialogo.ShowModal() == getattr(wx, pulsante)
            assert _esiti(suoni) == atteso
        finally:
            dialogo.Destroy()

    @pytest.mark.parametrize(("tasto", "atteso"), [("WXK_RETURN", ["conferma"]), ("WXK_ESCAPE", ["cancellato"])])
    def test_i_tasti_che_passano_da_on_key_down_suonano_una_volta(self, app_grafica, suoni, monkeypatch, tasto, atteso):
        import wx

        def premi_e_chiudi(finestra):
            voce = finestra.radio_buttons[0][1]
            voce.SetValue(True)
            finestra.on_key_down(SimpleNamespace(GetKeyCode=lambda: getattr(wx, tasto), GetEventObject=lambda: voce, Skip=lambda: None))
            chiusure = [s for s in suoni if s.startswith("fine")]
            assert len(chiusure) == 1
            return int(chiusure[0].split()[1])

        monkeypatch.setattr(wx.Dialog, "ShowModal", premi_e_chiudi)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            dialogo.ShowModal()
            assert _esiti(suoni) == atteso
        finally:
            dialogo.Destroy()

    def test_la_programmazione_confermata_suona_solo_la_partita_pianificata(self, app_grafica, suoni, monkeypatch):
        import wx

        from gui.dialogs import result_dialog

        monkeypatch.setattr(result_dialog.ScheduleDialog, "ShowModal", lambda finestra: wx.ID_OK)

        def pianifica(finestra):
            finestra.on_schedule(None)
            return wx.ID_OK

        monkeypatch.setattr(wx.Dialog, "ShowModal", pianifica)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            assert dialogo.ShowModal() == wx.ID_OK
            assert _esiti(suoni) == ["pianifica_crea"]
        finally:
            dialogo.Destroy()

    def test_la_programmazione_annullata_suona_una_volta_e_la_finestra_resta(self, app_grafica, suoni, monkeypatch):
        # L'annullamento della programmazione lo suona on_schedule, come
        # dalla 10.6.2; poi il risultato confermato suona la conferma.
        import wx

        from gui.dialogs import result_dialog

        monkeypatch.setattr(result_dialog.ScheduleDialog, "ShowModal", lambda finestra: wx.ID_CANCEL)

        def annulla_e_conferma(finestra):
            finestra.on_schedule(None)
            assert _esiti(suoni) == ["cancellato"]
            assert not [s for s in suoni if s.startswith("fine")]
            return wx.ID_OK

        monkeypatch.setattr(wx.Dialog, "ShowModal", annulla_e_conferma)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            dialogo.ShowModal()
            assert _esiti(suoni) == ["cancellato", "conferma"]
        finally:
            dialogo.Destroy()

    def test_il_ritiro_non_suona_la_conferma(self, app_grafica, suoni, monkeypatch):
        import wx

        monkeypatch.setattr(wx.SingleChoiceDialog, "ShowModal", lambda finestra: wx.ID_OK)
        monkeypatch.setattr(wx.SingleChoiceDialog, "GetSelection", lambda finestra: 1)

        def ritira(finestra):
            finestra.on_withdraw(None)
            return wx.ID_OK

        monkeypatch.setattr(wx.Dialog, "ShowModal", ritira)
        dialogo = _finestra_dei_risultati()
        try:
            suoni.clear()
            dialogo.ShowModal()
            assert _esiti(suoni) == []
            assert dialogo.selected_action == "withdraw"
            assert dialogo.withdrawn_player_id == 2
        finally:
            dialogo.Destroy()

    def test_salva_pgn_suona_la_conferma_una_volta(self, app_grafica, suoni, monkeypatch):
        # Con il turno concluso il pulsante e' Salva PGN, e la partita passa
        # da apply_match_result con is_pgn_only: fino alla correzione della
        # 10.13.24 quel ramo suonava la conferma una seconda volta, sopra
        # quella della finestra.
        import wx

        import gui.main_frame as mf

        partita = {"id": 1, "round": 1, "white_player_id": "A1", "black_player_id": "A2", "result": "1-0"}
        torneo = {
            "name": "Prova",
            "total_rounds": 5,
            "current_round": 1,
            "players_dict": {
                "A1": {"id": "A1", "first_name": "Luca", "last_name": "Bianchi"},
                "A2": {"id": "A2", "first_name": "Marco", "last_name": "Russo"},
            },
            "rounds": [{"round": 1, "matches": [partita]}],
        }
        salvataggi, stati = [], []

        class Telaio(wx.Frame):
            # Un wx.Frame mai mostrato: la finestra del risultato vuole un
            # genitore vero.
            on_activate_match = mf.MainFrame.on_activate_match
            apply_match_result = mf.MainFrame.apply_match_result
            get_board_num = mf.MainFrame.get_board_num
            _bivio_ha_cambiato_il_torneo = mf.MainFrame._bivio_ha_cambiato_il_torneo

            def __init__(self):
                super().__init__(None)
                self.current_tournament = torneo
                self.active_filename = "prova.json"
                self.settings = {}

            def _save_state(self):
                salvataggi.append(True)

            def set_status(self, testo):
                stati.append(testo)

            def populate_tree(self):
                pass

            def show_match_detail_verbose(self, *a, **k):
                pass

        def scrivi_il_pgn_e_salva(finestra):
            assert finestra.btn_ok.GetLabel() == "Salva PGN"
            finestra.txt_pgn.SetValue("1. e4 e5 *")
            return wx.ID_OK

        monkeypatch.setattr(wx.Dialog, "ShowModal", scrivi_il_pgn_e_salva)
        telaio = Telaio()
        try:
            suoni.clear()
            telaio.on_activate_match(partita)
        finally:
            telaio.Destroy()
        assert _esiti(suoni) == ["apertura_risultati", "conferma"]
        assert salvataggi == [True]
        assert stati == ["Partita aggiornata con PGN."]
        assert "1. e4 e5" in partita["pgn"]
        assert partita["result"] == "1-0"

    def test_endmodal_non_suona_piu(self, app_grafica, suoni):
        # Il suono sta in ShowModal: un EndModal che suonasse di nuovo lo
        # farebbe sentire due volte con INVIO e con ESC.
        from gui.dialogs.result_dialog import ResultDialog

        assert "EndModal" not in ResultDialog.__dict__


def test_le_prove_tacciono(monkeypatch):
    """Issue 72: nessuna strada dei suoni di Tornello arriva al mixer, e le
    funzioni rispondono come se il suono fosse partito. Il mixer finto cade
    se qualcuno lo chiama."""
    import GBUtils

    import utils

    chiamate = []
    monkeypatch.setattr(GBUtils, "_mixer_condiviso", lambda *a, **k: chiamate.append(True))

    assert utils.play_sound("conferma") is True
    assert not utils.play_sound("un_preset_che_non_esiste")
    utils.bip_di_scelta(3, 24)
    GBUtils.Acusticator(["c4", 0.01, 0, 0.1])
    for timer in utils.suona_in_fila(["apertura", "conferma"]):
        timer.join(5)
        assert not timer.is_alive()

    assert chiamate == []
