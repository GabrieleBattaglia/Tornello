# Prove che i gironi all'italiana individuali restano quelli della 11.0.0,
# scritte prima dei tornei a squadre.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6).

"""I gironi all'italiana individuali restano quelli della 11.0.0.

I tornei a squadre non devono cambiare niente in un girone individuale: ne' i
file che scrive, ne' quello che la finestra mostra, dice e suona. E' la prova
gemella di test_svizzero_identico.py, da cui vengono i giocatori, i segnaposto
e il racconto. I gironi sono due, dalla procedura guidata all'archivio:

- l'andata, con cinque giocatori e il riposo da mezzo punto: risultati in
  ordine sparso, un forfait, un ritiro annullato e uno che resta e finisce
  fuori classifica, CANC su una partita e su un turno;
- l'andata e ritorno, con quattro giocatori e tutti i criteri di spareggio
  dei gironi: programmazioni, un PGN, un doppio forfait, e la Time Machine,
  che riporta il girone alla preparazione per un sorteggio nuovo.

Risultati, programmazioni e CANC passano dalle voci dell'albero, come li da'
l'arbitro; il sorteggio ha numeri fissi, da una finestra finta. Di ogni passo
si confrontano la voce scelta, il testo, la barra di stato, il pie' di pagina,
le voci di menu accese, i suoni, le finestre e, quando cambia piu' di una
partita, l'albero intero. In piu' momenti il cursore passa su tutte le voci, e
si confronta quello che ognuna mostra. Dei file, tutti quelli scritti, a
torneo aperto e finalizzato.

Le copie stanno in tests/attesi, scritte dal codice del commit 29073f0. Si
riscrivono soltanto quando un cambiamento dei gironi e' voluto, con la
variabile d'ambiente TORNELLO_SCRIVI_ATTESI, come quelle degli svizzeri. Fuori
dal confronto resta la voce Squadre, che la 11.0.0 non aveva; la voce
Tipologia c'era, e si confronta.
"""

import json
import os
import re
from types import SimpleNamespace

import pytest
import test_svizzero_identico as svizzero
from test_avvio_del_girone import _SorteggioFinto

canc = svizzero.canc
principale = svizzero.principale
suoni = svizzero.suoni

# Gli spareggi dell'andata e ritorno: quelli dello svizzero, meno i tre che
# nei gironi non ci sono, piu' il Koya, che c'e' soltanto li'.
CRITERI_DEI_GIRONI = [
    *(c for c in svizzero.TUTTI_I_CRITERI if c["key"] not in ("BH", "FB", "AOB", "TPN", "RTNG")),
    {"key": "KS", "modifiers": {}},
    {"key": "KS", "modifiers": {"limit": 0.5}},
    {"key": "TPN", "modifiers": {}},
    {"key": "RTNG", "modifiers": {}},
]

PGN = '[Event "Altro"]\n[Date "2026.11.17"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *'
VOCI_DI_MENU = ("item_salva", "item_export_ics", "item_canc", "item_enroll", "item_players", "item_round", "item_standings", "item_rollback", "item_finalize")


def _voci(finestra, genitore=None, livello=0):
    """Le voci dell'albero sotto genitore, dall'alto, con livello e testo.
    Senza la voce Squadre, che la 11.0.0 non aveva."""
    albero = finestra.tree_ctrl
    genitore = finestra.tree_root if genitore is None else genitore
    voce, cookie = albero.GetFirstChild(genitore)
    while voce.IsOk():
        testo = albero.GetItemText(voce)
        if not testo.startswith("Squadre: "):
            yield livello, testo, voce
        yield from _voci(finestra, voce, livello + 1)
        voce, cookie = albero.GetNextChild(genitore, cookie)


def _file_scritti(cartella):
    """I file scritti. Le copie di sicurezza stanno nella cartella dell'anno e
    del mese in cui nascono, che cambia: ci va un segnaposto."""
    trovati = svizzero._file_scritti(cartella)
    trovati["backup"] = [re.sub(r"^backup/\d{4}/[^/]+/", "backup/MESE/", nome) for nome in trovati.get("backup", [])]
    return trovati


class _Racconto(svizzero._Racconto):
    """Il racconto degli svizzeri, con la voce Tipologia nell'albero, e in
    piu' la voce scelta, i menu e com'e' stata aperta la finestra del
    risultato."""

    def __init__(self, *argomenti):
        super().__init__(*argomenti)
        self.risultati_aperti = []

    def _pulito(self, testo):
        return svizzero._con_i_segnaposto(testo, self.cartella)

    def passo(self, nome, albero=True):
        super().passo(nome, albero=False)
        finestra, passo = self.principale, self.passi[-1]
        scelta = finestra.tree_ctrl.GetSelection()
        passo["voce scelta"] = self._pulito(finestra.tree_ctrl.GetItemText(scelta)) if scelta.IsOk() else None
        passo["menu accesi"] = [voce for voce in VOCI_DI_MENU if getattr(finestra, voce).IsEnabled()]
        passo["finestre del risultato"] = list(self.risultati_aperti)
        self.risultati_aperti.clear()
        if albero:
            passo["albero"] = [f"{livello} {self._pulito(testo)}" for livello, testo, _voce in _voci(finestra)]

    def giro(self, nome):
        """Il cursore su tutte le voci del torneo aperto, o della procedura
        guidata, una dopo l'altra, e il testo che ognuna mostra; un testo
        uguale a quello della voce prima non si riscrive."""
        finestra = self.principale
        torneo = None if finestra.creation_mode else canc._voce(finestra, action="select_tournament", filepath=finestra.active_filename)
        mostrati, ultimo = [], None
        for livello, testo, voce in _voci(finestra, torneo):
            finestra.tree_ctrl.SelectItem(voce)
            adesso = self._pulito(finestra.main_text.GetValue()).splitlines()
            mostrati.append([f"{livello} {self._pulito(testo)}", "come sopra" if adesso == ultimo else adesso])
            ultimo = adesso
        if torneo:
            finestra.tree_ctrl.SelectItem(torneo)
        self.passo(nome, albero=False)
        self.passi[-1]["giro"] = mostrati


class _Arbitro:
    """Chi conduce il torneo: ogni azione passa dalla voce dell'albero che
    userebbe lui, e le finestre che si aprono sono finte."""

    def __init__(self, principale, monkeypatch, suoni, cartella):
        import wx

        import gui.main_frame as mf
        import ui
        from gui.dialogs import result_dialog, sorteggio_dialog

        self.principale, self.cartella = principale, cartella
        self.domande = canc._Domande()
        self.racconto = _Racconto(principale, suoni, self.domande, cartella)
        self.risposta_del_risultato = {}
        monkeypatch.setattr(mf, "AccessibleMsgDialog", self.domande)
        monkeypatch.setattr(ui, "play_sound", lambda nome, *a, **k: suoni.append(nome))
        monkeypatch.setattr(wx, "MessageBox", lambda *a, **k: pytest.fail(f"MessageBox: {a}"))
        monkeypatch.setattr(sorteggio_dialog, "SorteggioDialog", _SorteggioFinto)
        monkeypatch.setattr(_SorteggioFinto, "risposta", None)
        monkeypatch.setattr(result_dialog, "ResultDialog", self._finestra_del_risultato)

    def _finestra_del_risultato(self, _parent, **aperta):
        """Al posto della finestra del risultato: annota come viene aperta, e
        risponde con quello che l'arbitro ha deciso."""
        import wx

        campi = ("turno", "board_num", "white_name", "black_name", "current_result", "programmata", "disable_result_change")
        self.racconto.risultati_aperti.append({campo: aperta[campo] for campo in campi})
        decisione = {"selected_action": None, "schedule_info": None, "risultato": None, "pgn": aperta["pgn_text"], **self.risposta_del_risultato}
        return SimpleNamespace(
            ShowModal=lambda: wx.ID_OK,
            Destroy=lambda: None,
            selected_action=decisione["selected_action"],
            schedule_info=decisione["schedule_info"],
            get_selected_result=lambda: decisione["risultato"],
            txt_pgn=SimpleNamespace(GetValue=lambda: decisione["pgn"]),
        )

    def invio(self, voce):
        self.principale.tree_ctrl.SelectItem(voce)
        self.principale.on_tree_item_activated(SimpleNamespace(GetItem=lambda: voce))

    def canc(self, voce, *risposte):
        self.domande.risposte.extend(risposte)
        canc._canc(self.principale, voce)

    def voce(self, azione, **dati):
        return canc._voce(self.principale, action=azione, filepath=self.principale.active_filename, **dati)

    def voce_della_partita(self, turno, scacchiera):
        partita = svizzero._partite(self.principale.current_tournament, turno)[scacchiera - 1]
        return self.voce("activate_match", round=turno, board_num=self.principale.get_board_num(partita, turno), match={"id": partita["id"]})

    def crea(self, nome, invii, quanti, bye):
        """Dalla procedura guidata: INVIO su Tipologia tante volte quante ne
        dice invii, e i primi quanti giocatori dell'elenco."""
        from config import PLAYER_DB_FILE

        giocatori = svizzero.GIOCATORI[:quanti]
        schede = [
            {
                "id": codice,
                "first_name": proprio,
                "last_name": cognome,
                "current_elo": float(elo),
                "initial_elo": float(elo),
                "games_played": 40,
                "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
                "tournaments_played": [],
            }
            for codice, cognome, proprio, elo in giocatori
        ]
        with open(PLAYER_DB_FILE, "w", encoding="utf-8") as f:
            json.dump({"schema_version": 2, "players": schede}, f)
        finestra = self.principale
        finestra.start_new_tournament_wizard()
        finestra.creation_data.update(name=nome, start_date="2026-11-01", end_date="2026-11-28", chief_arbiter="Gabry")
        finestra.populate_new_tournament_wizard_tree()
        for _volta in range(invii):
            self.invio(finestra.tree_type)
        self.racconto.passo("procedura guidata")
        self.racconto.giro("giro della procedura guidata")
        finestra.creation_data["bye_value"] = bye
        finestra.create_tournament_from_wizard([{"id": c, "first_name": n, "last_name": k, "current_elo": e} for c, k, n, e in giocatori])
        self.racconto.passo("creato")

    def avvia(self, **numeri):
        _SorteggioFinto.risposta = numeri
        self.invio(self.voce("start_tournament_matchmaking_action"))

    def risultato(self, turno, scacchiera, esito, *risposte, pgn=""):
        self.domande.risposte.extend(risposte)
        self.risposta_del_risultato = {"risultato": esito, "pgn": pgn}
        self.invio(self.voce_della_partita(turno, scacchiera))

    def programma(self, turno, scacchiera, giorno, ora):
        quando = {"date": giorno, "time": ora, "channel": "Sala Tre", "arbiter": "Gabry"}
        self.risposta_del_risultato = {"selected_action": "schedule", "schedule_info": quando}
        self.invio(self.voce_della_partita(turno, scacchiera))

    def guarda(self, nome, *azioni):
        """La voce dell'albero di ogni azione, e quello che mostra."""
        for azione in azioni:
            self.principale.tree_ctrl.SelectItem(self.voce(azione))
            self.racconto.passo(f"{nome}: {azione}", albero=False)

    def finalizza(self):
        """Quello che resta da confrontare, dopo la finalizzazione."""
        turni = svizzero._con_i_segnaposto(json.dumps(self.principale.current_tournament["rounds"], ensure_ascii=False), self.cartella)
        a_torneo_aperto = _file_scritti(self.cartella)
        self.invio(self.voce("finalize_tournament_action"))
        assert self.principale.current_tournament is None
        assert self.domande.risposte == [], "una domanda che doveva ricevere un No non e' arrivata"
        self.racconto.passo("finalizzato")
        return {
            "turni": turni,
            "file a torneo aperto": a_torneo_aperto,
            "file a torneo finalizzato": _file_scritti(self.cartella),
            "passi": self.racconto.passi,
        }


def _andata(arbitro):
    """Cinque giocatori. Alfieri si ritira con due partite giocate su quattro,
    che bastano per la classifica, e rientra; Delfini si ritira con una sola,
    ed esce dalla classifica. Alfieri ed Esposito finiscono pari in tutto."""
    import wx

    passo = arbitro.racconto.passo
    arbitro.crea("Girone uno", 1, 5, 0.5)
    arbitro.racconto.giro("giro in preparazione")
    arbitro.avvia(ALF=3, BAR=1, CAR=5, DEL=2, ESP=4)
    passo("avviato")
    arbitro.risultato(3, 2, "1-0")
    passo("una partita del turno 3")
    arbitro.risultato(3, 1, "1/2-1/2")
    passo("turno 3 completo")
    arbitro.risultato(1, 2, "0-1")
    arbitro.risultato(5, 2, "1-F", wx.ID_NO)
    passo("forfait nel turno 5, senza ritiro")
    arbitro.canc(arbitro.voce("show_player_detail", player={"id": "ALF"}), wx.ID_NO)
    passo("ritiro rifiutato")
    arbitro.canc(arbitro.voce("show_player_detail", player={"id": "ALF"}))
    passo("ritiro")
    arbitro.guarda("col ritirato", "show_standings", "show_crosstable")
    arbitro.canc(arbitro.voce("show_player_detail", player={"id": "ALF"}))
    passo("ritiro annullato")
    arbitro.risultato(1, 1, "1-0")
    arbitro.risultato(4, 1, "1/2-1/2")
    arbitro.racconto.giro("giro a girone iniziato")
    arbitro.canc(arbitro.voce_della_partita(3, 1))
    passo("CANC su una partita del turno 3")
    arbitro.canc(arbitro.voce("show_round_report", round=1))
    passo("CANC sul turno 1")
    arbitro.canc(arbitro.voce("show_round_report", round=2))
    passo("CANC su un turno senza risultati")
    arbitro.risultato(1, 1, "1-0")
    arbitro.canc(arbitro.voce("show_player_detail", player={"id": "DEL"}))
    passo("secondo ritiro")
    arbitro.principale.on_finalize_tournament(None)
    passo("finalizzazione con partite da fare")
    for turno, scacchiera, esito in ((2, 1, "0-1"), (1, 2, "1/2-1/2"), (3, 1, "1/2-1/2")):
        arbitro.risultato(turno, scacchiera, esito)
        passo(f"turno {turno}, scacchiera {scacchiera}: {esito}")


def _andata_e_ritorno(arbitro):
    """Quattro giocatori, due sorteggi. Il doppio forfait sta nel ritorno, e
    Alfieri e Barbieri finiscono pari di punti."""
    passo = arbitro.racconto.passo
    arbitro.crea("Girone due", 2, 4, 0.0)
    arbitro.principale.current_tournament["tiebreaks"] = json.loads(json.dumps(CRITERI_DEI_GIRONI))
    arbitro.principale._save_state()
    arbitro.avvia(ALF=1, BAR=2, CAR=3, DEL=4)
    passo("avviato")
    arbitro.programma(4, 1, "2026-11-20", "21:00")
    passo("partita programmata")
    arbitro.risultato(1, 1, "1-0")
    arbitro.principale.on_rollback_round(None)
    passo("tornato alla preparazione")
    arbitro.avvia(ALF=4, BAR=2, CAR=1, DEL=3)
    passo("avviato di nuovo")
    arbitro.programma(2, 1, "2026-11-09", "20:30")
    arbitro.programma(5, 2, "2026-11-24", "18:00")
    passo("due partite programmate")
    arbitro.canc(arbitro.voce_della_partita(5, 2))
    passo("programmazione tolta")
    arbitro.risultato(2, 1, "1/2-1/2", pgn=PGN)
    passo("la partita programmata, col PGN")
    for turno, scacchiera, esito in ((6, 2, "0-1"), (1, 1, "0-1"), (4, 2, "0-0F"), (1, 2, "1-0"), (3, 1, "1-0")):
        arbitro.risultato(turno, scacchiera, esito)
    passo("sei partite giocate")
    arbitro.racconto.giro("giro a girone iniziato")
    for turno, scacchiera, esito in ((5, 1, "1-0"), (5, 2, "0-1"), (2, 2, "1/2-1/2"), (4, 1, "1-0"), (3, 2, "0-1"), (6, 1, "0-1")):
        arbitro.risultato(turno, scacchiera, esito)
        passo(f"turno {turno}, scacchiera {scacchiera}: {esito}", albero=False)


@pytest.mark.parametrize(("gioca", "nome"), [(_andata, "girone_andata"), (_andata_e_ritorno, "girone_andata_e_ritorno")], ids=["andata", "andata e ritorno"])
def test_il_girone_resta_quello_della_11_0_0(principale, suoni, monkeypatch, cestino_finto, tmp_path, gioca, nome):
    arbitro = _Arbitro(principale, monkeypatch, suoni, tmp_path)
    gioca(arbitro)
    arbitro.guarda("alla fine", "show_standings", "show_crosstable")
    arbitro.racconto.giro("giro alla fine")
    ottenuto = arbitro.finalizza()

    percorso = os.path.join(svizzero.ATTESI, f"{nome}.json")
    if os.environ.get("TORNELLO_SCRIVI_ATTESI"):
        os.makedirs(svizzero.ATTESI, exist_ok=True)
        with open(percorso, "w", encoding="utf-8", newline="\n") as f:
            json.dump(ottenuto, f, ensure_ascii=False, indent=1)
        pytest.skip("attesi riscritti")
    with open(percorso, encoding="utf-8") as f:
        atteso = json.load(f)
    # I passi per primi: dicono dove comincia la differenza.
    assert [p["passo"] for p in ottenuto["passi"]] == [p["passo"] for p in atteso["passi"]]
    for passo, come_prima in zip(ottenuto["passi"], atteso["passi"], strict=True):
        for chiave, valore in come_prima.items():
            assert passo[chiave] == valore, f"{passo['passo']}: {chiave}"
    assert ottenuto["turni"] == atteso["turni"]
    for parte in ("file a torneo aperto", "file a torneo finalizzato"):
        assert sorted(ottenuto[parte]) == sorted(atteso[parte]), parte
        for file, contenuto in atteso[parte].items():
            assert ottenuto[parte][file] == contenuto, f"{parte}: {file}"
