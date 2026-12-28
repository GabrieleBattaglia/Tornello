import builtins
from copy import deepcopy

import wx
from GBwx import STILE_ADATTABILE, adatta_finestra, pannello_scorrevole

from db_players import (
    MEDAGLIE_DI_SQUADRA,
    NASCITA_DI_COMODO,
    generate_player_id,
    load_players_db,
    save_players_db,
    togli_torneo_dallo_storico,
)
from gui.accessibility import NomeAccessibile
from gui.dialogs.accessible_msg_dialog import AccessibleMsgDialog
from gui.settings import apply_visual_settings
from utils import elo_da_scrivere, elo_intero_da_scrivere, elo_nei_conti, play_sound

_ = getattr(builtins, "_", lambda s: s)


def dice_se_non_salvato(finestra, salvato):
    """salvato e' la risposta di save_players_db, e torna com'e'. Se il
    database non si e' scritto, il suono dell'errore e un messaggio: fino alla
    12.3.0 lo diceva soltanto la finestra nera, e intanto qui si sentiva il
    suono di quando va bene (issue 100). Che la modifica non resti nemmeno in
    memoria e' compito di chi chiama."""
    if not salvato:
        play_sound("errore")
        dlg = AccessibleMsgDialog(
            finestra,
            _("Errore"),
            _(
                "Il database dei giocatori non si è potuto salvare, e le ultime modifiche non sono state fatte. Il motivo più comune è un file tenuto bloccato da un altro programma, per esempio Dropbox o l'antivirus: riprova più tardi."
            ),
            settings=finestra.settings,
        )
        dlg.ShowModal()
        dlg.Destroy()
    return salvato


# I campi della scheda, nell'ordine dell'albero, e quelli che sono numeri
# interi. Il valore che si scrive quando un campo manca dal database e' in
# VALORI_CHE_MANCANO; per gli altri campi e' vuoto.
ANAGRAFICA = (
    "last_name",
    "first_name",
    "sex",
    "birth_date",
    "federation",
    "club",
    "games_played",
    "games_played_rapid",
    "games_played_blitz",
    "experienced",
    "registration_date",
)
ELO_E_TITOLI = (
    "current_elo",
    "elo_rapid",
    "elo_blitz",
    "elo_club",
    "fide_title",
    "fide_id_num_str",
    "fide_k_factor",
    "fide_standard_games",
    "fide_rapid_k",
    "fide_rapid_games",
    "fide_blitz_k",
    "fide_blitz_games",
    "w_title",
    "o_title",
    "foa_title",
    "flag",
)
MEDAGLIE = ("gold", "silver", "bronze", "wood")
# Quelle dei tornei a squadre, nello stesso dizionario della scheda: la chiave
# c'e' soltanto quando la medaglia c'e' (issue 92).
DI_SQUADRA = tuple(MEDAGLIE_DI_SQUADRA.values())
ELO = ("current_elo", "elo_rapid", "elo_blitz", "elo_club")
FATTORI_K = ("fide_k_factor", "fide_rapid_k", "fide_blitz_k")
PARTITE = ("games_played", "games_played_rapid", "games_played_blitz", "fide_standard_games", "fide_rapid_games", "fide_blitz_games")
INTERI = ELO + FATTORI_K + PARTITE + MEDAGLIE + DI_SQUADRA
VALORI_CHE_MANCANO = {"current_elo": 1399, "elo_rapid": 0, "elo_blitz": 0, "elo_club": 0, "federation": "ITA", **dict.fromkeys(PARTITE + MEDAGLIE + DI_SQUADRA, 0)}


def nome_del_campo(campo):
    """Il nome di un campo, come lo dice la finestra della modifica."""
    return {
        "last_name": _("Cognome"),
        "first_name": _("Nome"),
        "sex": _("Sesso"),
        "birth_date": _("Anno Nascita"),
        "federation": _("Nazione (FED)"),
        "club": _("Club/Società"),
        "games_played": _("Partite Locali Giocate"),
        "games_played_rapid": _("Partite Locali Rapid"),
        "games_played_blitz": _("Partite Locali Blitz"),
        "experienced": _("Giocatore esperto"),
        "registration_date": _("Data Registrazione"),
        "current_elo": _("ELO Standard"),
        "elo_rapid": _("ELO Rapid"),
        "elo_blitz": _("ELO Blitz"),
        "elo_club": _("Elo Club"),
        "fide_title": _("Titolo FIDE"),
        "fide_id_num_str": _("ID FIDE"),
        "fide_k_factor": _("FIDE Standard K"),
        "fide_standard_games": _("Partite FIDE Standard"),
        "fide_rapid_k": _("FIDE Rapid K"),
        "fide_rapid_games": _("Partite FIDE Rapid"),
        "fide_blitz_k": _("FIDE Blitz K"),
        "fide_blitz_games": _("Partite FIDE Blitz"),
        "w_title": _("Titolo Femminile"),
        "o_title": _("Titolo Arbitro/Altro"),
        "foa_title": _("Titolo FOA"),
        "flag": _("Flag (Caratteristica)"),
        "gold": _("Ori (Oro)"),
        "silver": _("Argenti (Argento)"),
        "bronze": _("Bronzi (Bronzo)"),
        "wood": _("Legni (Medaglia di legno)"),
        "team_gold": _("Ori di squadra"),
        "team_silver": _("Argenti di squadra"),
        "team_bronze": _("Bronzi di squadra"),
        "team_wood": _("Legni di squadra"),
    }.get(campo, campo)


def _valore_nel_database(p, campo):
    """Il valore di un campo della scheda p com'e' nel database, le medaglie
    comprese; quando il campo manca, quello che l'albero scrive al suo
    posto."""
    dove = (p.get("medals") or {}) if campo in MEDAGLIE + DI_SQUADRA else p
    return dove.get(campo, VALORI_CHE_MANCANO.get(campo, ""))


def _voce_del_campo(p, campo):
    """La voce dell'albero di un campo della scheda p, per esempio ELO
    Standard: 1600. Dalla correzione delle issue 85 e 98 la scrivono sia
    l'apertura della scheda sia la modifica del campo: fino alla 10.20.0 la
    modifica la rifaceva con altre frasi, che nelle traduzioni erano diverse
    anche nel senso, e un Anno Nascita null si scriveva None."""
    valore = _valore_nel_database(p, campo)
    if campo == "sex":
        sesso = p.get("sex") or p.get("gender") or "M"
        valore = "W" if str(sesso).strip().lower() in ("w", "f") else "M"
    elif campo in ELO:
        # ? per un Elo null, dalla correzione della issue 79, come nella voce
        # dell'elenco dalla 10.19.65: fino alla 10.19.73 la scheda scriveva
        # ELO Standard: 1399 ed ELO Rapid: 0 anche per un Elo null.
        valore = elo_intero_da_scrivere(valore)
    elif campo == "birth_date":
        valore = valore or _("N/D")
    elif campo == "experienced":
        valore = _("Sì") if valore else _("No")
    elif valore is None:
        valore = 0 if campo in PARTITE + MEDAGLIE + DI_SQUADRA else ""
    elif campo in INTERI:
        valore = elo_da_scrivere(valore)
    modelli = {
        "last_name": _("Cognome: {}"),
        "first_name": _("Nome: {}"),
        "sex": _("Sesso: {}"),
        "birth_date": _("Anno Nascita: {}"),
        "federation": _("Nazione (FED): {}"),
        "club": _("Club/Società: {}"),
        "games_played": _("Partite Locali Giocate: {}"),
        # Dalla 10.13.54 le partite dei tornei rapid e blitz si contano anche
        # a parte: il fattore K di quella cadenza conta le sue trenta partite
        # da qui (issue 65). Le Partite Locali Giocate restano il totale.
        "games_played_rapid": _("Partite Locali Rapid: {}"),
        "games_played_blitz": _("Partite Locali Blitz: {}"),
        "experienced": _("Giocatore esperto: {}"),
        "registration_date": _("Data Registrazione: {}"),
        "current_elo": _("ELO Standard: {}"),
        "elo_rapid": _("ELO Rapid: {}"),
        "elo_blitz": _("ELO Blitz: {}"),
        "elo_club": _("Elo Club: {}"),
        "fide_title": _("Titolo FIDE: {}"),
        "fide_id_num_str": _("ID FIDE: {}"),
        "fide_k_factor": _("FIDE Standard K: {}"),
        "fide_standard_games": _("Partite FIDE Standard: {}"),
        "fide_rapid_k": _("FIDE Rapid K: {}"),
        "fide_rapid_games": _("Partite FIDE Rapid: {}"),
        "fide_blitz_k": _("FIDE Blitz K: {}"),
        "fide_blitz_games": _("Partite FIDE Blitz: {}"),
        "w_title": _("Titolo Femminile: {}"),
        "o_title": _("Titolo Arbitro/Altro: {}"),
        "foa_title": _("Titolo FOA: {}"),
        "flag": _("Flag (Caratteristica): {}"),
        "gold": _("Ori (Oro): {}"),
        "silver": _("Argenti (Argento): {}"),
        "bronze": _("Bronzi (Bronzo): {}"),
        "wood": _("Legni (Medaglia di legno): {}"),
        "team_gold": _("Ori di squadra: {}"),
        "team_silver": _("Argenti di squadra: {}"),
        "team_bronze": _("Bronzi di squadra: {}"),
        "team_wood": _("Legni di squadra: {}"),
    }
    return modelli[campo].format(valore)


def _voce_dell_elenco(p_id, p):
    """La voce del giocatore p, con l'identificativo p_id, nell'elenco dei
    giocatori: cognome e nome, Elo standard e rapid, identificativo. La
    scrivono il riempimento dell'elenco e la modifica di un campo. Dalla
    10.19.64 (decisione di Gabriele del 9 novembre 2026) i due Elo passano da
    elo_da_scrivere di utils, e sono interi: fino alla 10.19.63 uscivano come
    li tiene il database, che ha l'Elo rapid quasi sempre con il punto zero,
    per esempio Rap: 0.0, mentre la finestra dell'iscrizione scrive Rap: 0.
    Dalla correzione della issue 85 la voce passa dalla traduzione, con la
    frase della finestra dell'iscrizione."""
    nome = f"{p.get('last_name', '')} {p.get('first_name', '')}".strip()
    elo_std = elo_da_scrivere(p.get("current_elo", 1399))
    elo_rap = elo_da_scrivere(p.get("elo_rapid", 0))
    return _("{name} (Std: {elo_std}, Rap: {elo_rap} - ID: {id})").format(name=nome, elo_std=elo_std, elo_rap=elo_rap, id=p_id)


class PlayersDbDialog(wx.Dialog):
    """
    Finestra di dialogo per la gestione del Database Giocatori Locale.
    Usa un albero interattivo ed accessibile a destra e una lista con filtri a sinistra.
    """

    def __init__(self, parent, settings):
        title = _("Gestione Database Giocatori Locale")
        super().__init__(
            parent,
            title=title,
            style=STILE_ADATTABILE,
        )

        self.settings = settings
        self.players_db = load_players_db()
        self.selected_player_id = None

        self._init_ui()
        self.apply_theme()
        # Dalla 10.6.3 la misura la da' il contenuto, dentro lo schermo, e
        # quella che la finestra aveva al 100 per cento resta come minimo
        # (issue 49). Lista e albero si riempiono dopo: la loro misura minima
        # resta quella di adesso, come col Fit di prima, altrimenti il nome
        # piu' lungo allargherebbe il contenuto e il pannello mostrerebbe le
        # barre invece di lasciar scorrere la lista.
        for controllo in (self.list_players, self.tree_ctrl):
            controllo.SetMinSize(controllo.GetEffectiveMinSize())
        adatta_finestra(self, self.pannello, (565, 200))

        self.on_search_changed(None)

    def _init_ui(self):
        panel = self.pannello = pannello_scorrevole(self)
        main_hbox = wx.BoxSizer(wx.HORIZONTAL)

        # --- COLONNA SINISTRA: RICERCA E LISTA ---
        left_vbox = wx.BoxSizer(wx.VERTICAL)

        left_vbox.Add(wx.StaticText(panel, label=_("Filtra Giocatori:")), 0, wx.ALL, 5)
        self.search_input = wx.TextCtrl(panel)
        self.search_input.Bind(wx.EVT_TEXT, self.on_search_changed)
        left_vbox.Add(self.search_input, 0, wx.EXPAND | wx.ALL, 5)

        self.list_players = wx.ListBox(panel, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
        # Davanti alla lista c'e' il campo del filtro e non un'etichetta:
        # fino alla 10.13.30 lo screen reader la trovava senza nome. Le voci
        # tengono il loro testo.
        self.list_players.SetAccessible(NomeAccessibile(self.list_players, _("Elenco giocatori")))
        self.list_players.Bind(wx.EVT_LISTBOX, self.on_player_selected)
        left_vbox.Add(self.list_players, 1, wx.EXPAND | wx.ALL, 5)

        btn_add = wx.Button(panel, label=_("Aggiungi Nuovo Giocatore"))
        btn_add.Bind(wx.EVT_BUTTON, self.on_add_player)
        left_vbox.Add(btn_add, 0, wx.EXPAND | wx.ALL, 5)

        main_hbox.Add(left_vbox, 1, wx.EXPAND | wx.ALL, 5)

        # --- COLONNA DESTRA: ALBERO GESTIONE DATI ---
        right_vbox = wx.BoxSizer(wx.VERTICAL)
        right_vbox.Add(
            wx.StaticText(
                panel,
                label=_("Scheda ed Albero Dati (Invio = Modifica | Canc = Elimina):"),
            ),
            0,
            wx.ALL,
            5,
        )

        self.tree_ctrl = wx.TreeCtrl(panel, style=wx.TR_DEFAULT_STYLE | wx.TR_HIDE_ROOT)
        self.tree_ctrl.Bind(wx.EVT_TREE_ITEM_ACTIVATED, self.on_tree_item_activated)
        self.tree_ctrl.Bind(wx.EVT_KEY_DOWN, self.on_tree_key_down)
        right_vbox.Add(self.tree_ctrl, 1, wx.EXPAND | wx.ALL, 5)

        btn_close = wx.Button(panel, wx.ID_CANCEL, _("Chiudi"))
        right_vbox.Add(btn_close, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        main_hbox.Add(right_vbox, 2, wx.EXPAND | wx.ALL, 5)

        panel.SetSizer(main_hbox)

    def apply_theme(self):
        apply_visual_settings(self.search_input, self.settings)
        apply_visual_settings(self.list_players, self.settings)
        apply_visual_settings(self.tree_ctrl, self.settings)

    def on_search_changed(self, event):
        query = self.search_input.GetValue().strip().lower()
        search_terms = query.split()

        self.list_players.Clear()
        self.players_map = []

        matching = []
        for p_id, p in self.players_db.items():
            # Anche identificativo, ID FIDE e titolo, come faceva il programma
            # a parte del database, tolto con la 13.0.0 (issue 100).
            dove = " ".join(str(p.get(campo) or "") for campo in ("first_name", "last_name", "id", "fide_title", "fide_id_num_str")).lower()
            if all(t in dove for t in search_terms):
                matching.append((p_id, p))

        # Ordina per ELO decrescente. Dalla correzione della issue 79 l'Elo
        # passa da elo_nei_conti di utils: un Elo standard null, che un
        # database scritto a mano puo' avere, vale 1399, come un Elo che
        # manca, e la voce scrive Std: ?, come dalla 10.19.65. Fino alla
        # 10.19.73, e gia' nella 10.0.0, con almeno due giocatori sorted si
        # fermava con un TypeError, e la finestra non si apriva.
        matching_sorted = sorted(
            matching, key=lambda item: elo_nei_conti(item[1].get("current_elo")), reverse=True
        )

        for p_id, p in matching_sorted:
            self.list_players.Append(_voce_dell_elenco(p_id, p))
            self.players_map.append(p_id)

        if self.players_map:
            self.list_players.SetSelection(0)
            self.on_player_selected(None)
        else:
            self.tree_ctrl.DeleteAllItems()
            self.selected_player_id = None

    def on_player_selected(self, event):
        sel = self.list_players.GetSelection()
        if sel == wx.NOT_FOUND:
            self.tree_ctrl.DeleteAllItems()
            self.selected_player_id = None
            return

        self.selected_player_id = self.players_map[sel]
        self.populate_player_tree()

    def populate_player_tree(self):
        self.tree_ctrl.DeleteAllItems()
        if not self.selected_player_id:
            return

        p = self.players_db[self.selected_player_id]
        self.tree_root = self.tree_ctrl.AddRoot("Root")

        # Radice Visibile
        p_name = f"{p.get('last_name', '')} {p.get('first_name', '')}".strip() or _(
            "Senza Nome"
        )
        root_node = self.tree_ctrl.AppendItem(self.tree_root, p_name)
        self.tree_ctrl.SetItemData(root_node, {"type": "player_root"})

        # 1. Anagrafica
        node_bio = self.tree_ctrl.AppendItem(root_node, _("Anagrafica"))

        self._aggiungi_i_campi(node_bio, p, ANAGRAFICA)

        # 2. ELO
        node_elo = self.tree_ctrl.AppendItem(root_node, _("ELO e Titoli"))

        self._aggiungi_i_campi(node_elo, p, ELO_E_TITOLI)

        # 3. Storico Tornei
        node_hist = self.tree_ctrl.AppendItem(root_node, _("Storico Tornei"))
        history = p.get("tournaments_played", [])
        for idx, entry in enumerate(history):
            # Dalla correzione della issue 87 una data di fine null, o vuota,
            # si scrive N/D come una che manca: la voce diceva (None), in
            # inglese. Dalla correzione della issue 98 vale lo stesso
            # per una posizione vuota: la voce diceva Pos. /12.
            label = _("{}: Pos. {}/{} ({})").format(
                entry.get("tournament_name", _("Torneo")),
                entry.get("rank") or _("N/D"),
                entry.get("total_players", _("N/D")),
                entry.get("date_completed") or _("N/D"),
            )
            if "team" in entry:
                # Un torneo a squadre: la posizione e' della squadra.
                label = _("{torneo}: {squadra}, Pos. {posizione}/{totale} squadre ({data})").format(
                    torneo=entry.get("tournament_name", _("Torneo")),
                    squadra=entry["team"],
                    posizione=entry.get("team_rank") or _("N/D"),
                    totale=entry.get("total_teams", _("N/D")),
                    data=entry.get("date_completed") or _("N/D"),
                )
            item_h = self.tree_ctrl.AppendItem(node_hist, label)
            self.tree_ctrl.SetItemData(
                item_h, {"type": "history_record", "index": idx}
            )

        # 4. Medagliere
        node_med = self.tree_ctrl.AppendItem(root_node, _("Medagliere"))
        self._aggiungi_i_campi(node_med, p, MEDAGLIE)

        # 5. Medagliere di squadra, soltanto a chi ne ha
        if any((p.get("medals") or {}).get(campo) for campo in DI_SQUADRA):
            node_squadra = self.tree_ctrl.AppendItem(root_node, _("Medagliere di squadra"))
            self._aggiungi_i_campi(node_squadra, p, DI_SQUADRA)

        self.tree_ctrl.Expand(root_node)

    def _aggiungi_i_campi(self, ramo, p, campi):
        """Le voci dei campi della scheda p sotto un ramo dell'albero."""
        for campo in campi:
            voce = self.tree_ctrl.AppendItem(ramo, _voce_del_campo(p, campo))
            self.tree_ctrl.SetItemData(voce, {"type": "field", "key": campo})

    def on_tree_item_activated(self, event):
        """INVIO su un campo della scheda: lo si cambia in un campo di testo."""
        item = event.GetItem()
        data = self.tree_ctrl.GetItemData(item)
        if not data or data.get("type") != "field":
            return

        p = self.players_db[self.selected_player_id]
        campo = data["key"]
        if campo == "experienced":
            self._cambia_l_esperienza(item, p)
            return
        # Un valore null, che un database scritto a mano puo' avere, per
        # esempio un Elo, propone il campo vuoto, dalla correzione della
        # issue 79: fino alla 10.19.73 il campo proponeva None. Dalla
        # correzione della issue 81 un numero si propone senza il punto zero,
        # 1650 anche per 1650.0, e un campo che manca propone quello che dice
        # l'albero: fino alla 10.20.0 il campo proponeva 0.0, e poi lo
        # rifiutava.
        valore = _valore_nel_database(p, campo)
        proposto = "" if valore is None else str(elo_da_scrivere(valore))

        dlg = wx.TextEntryDialog(
            self,
            _("Modifica valore per '{field}':").format(field=nome_del_campo(campo)),
            _("Modifica Campo"),
            proposto,
        )
        confermato = dlg.ShowModal() == wx.ID_OK
        scritto = dlg.GetValue().strip() if confermato else ""
        dlg.Destroy()
        if not confermato:
            return

        if campo in INTERI:
            if scritto == proposto:
                # OK senza cambiare niente: il database resta com'e', anche
                # con un Elo null o con i decimali (issue 81).
                play_sound("timbratura")
                return
            if not scritto.isdecimal():
                play_sound("errore")
                dlg_err = AccessibleMsgDialog(
                    self,
                    _("Errore"),
                    _("Inserisci un valore numerico valido."),
                    settings=self.settings,
                )
                dlg_err.ShowModal()
                dlg_err.Destroy()
                return
            nuovo = int(scritto)
        else:
            nuovo = scritto

        prima = self._com_e_adesso(p)
        if campo in MEDAGLIE:
            if not p.get("medals"):
                p["medals"] = {}
            p["medals"][campo] = nuovo
        elif campo in DI_SQUADRA:
            # Il ramo c'e' soltanto con una medaglia, e quindi medals c'e'. A
            # zero la chiave se ne va, come nelle schede che non l'hanno mai
            # avuta.
            p["medals"][campo] = nuovo
            if not nuovo:
                del p["medals"][campo]
        elif campo == "sex":
            donna = nuovo.lower() in ("w", "f", "femmina")
            p["sex"], p["gender"] = ("w", "W") if donna else ("m", "M")
        else:
            p[campo] = nuovo

        if not self._salva_o_annulla(prima):
            return
        play_sound("timbratura")

        # La voce si riscrive sul posto, e il cursore dell'albero resta lì.
        self.tree_ctrl.SetItemText(item, _voce_del_campo(p, campo))
        # Se sono cambiati il nome o l'Elo, anche la radice dell'albero e la
        # voce dell'elenco.
        if campo in ("last_name", "first_name"):
            radice = self.tree_ctrl.GetFirstChild(self.tree_ctrl.GetRootItem())[0]
            if radice.IsOk():
                self.tree_ctrl.SetItemText(radice, f"{p.get('last_name', '')} {p.get('first_name', '')}".strip())
        if campo in ("last_name", "first_name", "current_elo", "elo_rapid"):
            sel = self.list_players.GetSelection()
            if sel != wx.NOT_FOUND:
                self.list_players.SetString(sel, _voce_dell_elenco(self.players_map[sel], p))

    def _com_e_adesso(self, scheda=None):
        """Il database com'e' prima di una modifica, con una copia della
        scheda che sta per cambiare."""
        return {chiave: deepcopy(valore) if valore is scheda else valore for chiave, valore in self.players_db.items()}

    def _salva_o_annulla(self, prima):
        """Salva la modifica appena fatta. Se il database non si scrive, un
        messaggio lo dice e si torna a prima, preso con _com_e_adesso: la
        finestra mostra sempre quello che c'e' sul disco, e riprovare e'
        rifare la stessa modifica."""
        if dice_se_non_salvato(self, save_players_db(self.players_db)):
            return True
        self.players_db.clear()
        self.players_db.update(prima)
        return False

    def _cambia_l_esperienza(self, voce, p):
        """INVIO su Giocatore esperto: si sceglie fra Sì e No, con quello di
        adesso già scelto. Chi e' esperto non ha il K 40 di chi ha meno di
        trenta partite (get_k_factor). Fino alla 12.3.0 lo cambiava soltanto
        il programma a parte del database (issue 100)."""
        dlg = wx.SingleChoiceDialog(
            self,
            _("Ha un'esperienza significativa di gioco da prima di entrare nel database? Un giocatore esperto non ha il fattore K 40 di chi ha meno di trenta partite."),
            _("Giocatore esperto"),
            [_("Sì"), _("No")],
        )
        dlg.SetSelection(0 if p.get("experienced") else 1)
        confermato = dlg.ShowModal() == wx.ID_OK
        esperto = dlg.GetSelection() == 0
        dlg.Destroy()
        if not confermato:
            return
        if esperto != bool(p.get("experienced")):
            prima = self._com_e_adesso(p)
            p["experienced"] = esperto
            if not self._salva_o_annulla(prima):
                return
            self.tree_ctrl.SetItemText(voce, _voce_del_campo(p, "experienced"))
        play_sound("timbratura")

    def on_tree_key_down(self, event):
        key_code = event.GetKeyCode()
        item = self.tree_ctrl.GetSelection()
        if not item or not self.selected_player_id:
            event.Skip()
            return

        data = self.tree_ctrl.GetItemData(item)
        if key_code == wx.WXK_DELETE and data:
            dtype = data.get("type")
            p = self.players_db[self.selected_player_id]

            if dtype == "player_root":
                # Elimina l'intero giocatore
                self.delete_player(self.selected_player_id)
            elif dtype == "history_record":
                # Rimuovi record dallo storico
                idx = data["index"]
                msg = _("Sei sicuro di voler rimuovere questo record dallo storico?")
                dlg = AccessibleMsgDialog(
                    self,
                    _("Conferma Rimozione"),
                    msg,
                    style=wx.YES_NO,
                    settings=self.settings,
                )
                if dlg.ShowModal() == wx.ID_YES:
                    # La voce se ne va con la sua medaglia: lo stesso lavoro
                    # dello storno di un torneo riaperto da una copia di
                    # sicurezza, scritto una volta sola in db_players.
                    prima = self._com_e_adesso(p)
                    togli_torneo_dallo_storico(p, idx)
                    if self._salva_o_annulla(prima):
                        self.populate_player_tree()
                dlg.Destroy()
            return

        event.Skip()

    def delete_player(self, player_id):
        p = self.players_db[player_id]
        name = f"{p.get('last_name')} {p.get('first_name')}"
        msg = _(
            "Sei sicuro di voler eliminare definitivamente il giocatore '{name}' dal database?"
        ).format(name=name)
        dlg = AccessibleMsgDialog(
            self,
            _("Conferma Eliminazione Giocatore"),
            msg,
            style=wx.YES_NO,
            settings=self.settings,
        )
        if dlg.ShowModal() == wx.ID_YES:
            prima = self._com_e_adesso()
            del self.players_db[player_id]
            if self._salva_o_annulla(prima):
                play_sound("rimozione_giocatore")
                self.on_search_changed(None)
        dlg.Destroy()

    def on_add_player(self, event):
        dlg_ln = wx.TextEntryDialog(self, _("Inserisci Cognome:"), _("Nuovo Giocatore"))
        if dlg_ln.ShowModal() != wx.ID_OK:
            dlg_ln.Destroy()
            return
        last_name = dlg_ln.GetValue().strip()
        dlg_ln.Destroy()

        dlg_fn = wx.TextEntryDialog(self, _("Inserisci Nome:"), _("Nuovo Giocatore"))
        if dlg_fn.ShowModal() != wx.ID_OK:
            dlg_fn.Destroy()
            return
        first_name = dlg_fn.GetValue().strip()
        dlg_fn.Destroy()

        if not last_name or not first_name:
            play_sound("errore")
            dlg_err = AccessibleMsgDialog(
                self,
                _("Errore"),
                _("Nome e Cognome sono obbligatori."),
                settings=self.settings,
            )
            dlg_err.ShowModal()
            dlg_err.Destroy()
            return

        new_id = generate_player_id(first_name, last_name, self.players_db)
        from datetime import datetime

        from config import DATE_FORMAT_ISO

        new_player = {
            "id": new_id,
            "first_name": first_name,
            "last_name": last_name,
            "current_elo": 1399,
            "registration_date": datetime.now().strftime(DATE_FORMAT_ISO),
            "birth_date": NASCITA_DI_COMODO,
            "sex": "m",
            "gender": "M",
            "federation": "ITA",
            "fide_title": "",
            "club": "",
            "games_played": 0,
            "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
            "tournaments_played": [],
            "fide_id_num_str": "",
            "results_history": [],
            "opponents": [],
        }

        prima = self._com_e_adesso()
        self.players_db[new_id] = new_player
        if not self._salva_o_annulla(prima):
            return
        play_sound("aggiunta_giocatore")

        self.search_input.SetValue("")  # Resetta ricerca per mostrare il nuovo
        self.on_search_changed(None)

        # Cerca ed evidenzia il nuovo giocatore aggiunto nella listbox
        for idx, p_id in enumerate(self.players_map):
            if p_id == new_id:
                self.list_players.SetSelection(idx)
                self.on_player_selected(None)
                break
