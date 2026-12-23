"""I tornei a squadre nella finestra principale. Issue 92, seconda parte.

SquadreFrame e' una parte di MainFrame, in un file suo: qui ci sono le voci,
i testi e le azioni dei soli tornei a squadre. In main_frame.py ci sono i bivi
che ci portano, e i tornei individuali non passano di qui.
"""

import builtins

import wx

from gironi import GIRONI, e_un_girone
from omonimi import _chiave_del_percorso
from report_squadre import voce_dell_incontro
from squadre import (
    MASSIMO_SCACCHIERE,
    MINIMO_SCACCHIERE,
    aggiungi_la_squadra,
    cambia_i_giocatori,
    cambia_la_modalita,
    chi_esce_con_le_squadre,
    chiavi_delle_impostazioni,
    conti,
    e_a_squadre,
    etichetta,
    giocatori_della_squadra,
    impostazioni,
    impostazioni_di_partenza,
    incontri,
    media_intera,
    nome_del_giocatore,
    numero,
    problemi_di_una_squadra,
    rating_della_squadra,
    squadra,
    squadra_del_giocatore,
    squadre,
    squadre_fuori_classifica,
    testo_del_bye,
    testo_della_penalita,
    togli_la_squadra,
    valore_seguente,
    valori_del_bye,
)
from utils import elo_intero_da_scrivere

_ = getattr(builtins, "_", lambda s: s)

# I campi delle impostazioni nelle voci dell'albero: team_ e la chiave.
PREFISSO = "team_"
CAMPO_SQUADRE = "teams"


class SquadreFrame:
    """Le voci e le azioni dei tornei a squadre."""

    # -----------------------------------------------------------------------
    # Le etichette che cambiano fra un torneo individuale e uno a squadre. I
    # dati sono il torneo, o creation_data della procedura guidata.
    # -----------------------------------------------------------------------

    @staticmethod
    def _voce_squadre(dati):
        return _("Squadre: {}").format(_("sì") if e_a_squadre(dati) else _("no"))

    @staticmethod
    def _voce_del_bye(dati):
        return _("Valore del BYE: {}").format(testo_del_bye(dati) if e_a_squadre(dati) else dati.get("bye_value", 0.5))

    @staticmethod
    def _voce_del_colore(dati, colore):
        frase = _("Colore alla squadra numero 1: {}") if e_a_squadre(dati) else _("Colore al giocatore più forte: {}")
        return frase.format(colore)

    @staticmethod
    def _nome_del_colore(valore, sorteggiato=False):
        """Il colore del piu' forte in prima scacchiera, e chi lo ha scelto:
        sorteggiato e' initial_board1_color_drawn del torneo."""
        if valore == "random":
            return _("Casuale (scelto da {app})").format(app="Tornello")
        if sorteggiato:
            return (_("Nero (sorteggiato da {app})") if valore == "black1" else _("Bianco (sorteggiato da {app})")).format(app="Tornello")
        return _("Nero (scelto dall'arbitro)") if valore == "black1" else _("Bianco (scelto dall'arbitro)")

    @staticmethod
    def _voce_dell_iscrizione(dati):
        return _("Crea il torneo e passa alle squadre") if e_a_squadre(dati) else _("Iscrizione Giocatori")

    @staticmethod
    def _domanda_del_colore(dati):
        """Il testo e il titolo della finestra che sceglie il colore."""
        if e_a_squadre(dati):
            return _("Colore in prima scacchiera, al turno 1, della squadra numero 1. Il regolamento FIDE lo vuole a sorteggio:"), _("Colore alla squadra numero 1")
        return _("Seleziona il colore per il giocatore più forte (scacchiera 1, turno 1):"), _("Colore al giocatore più forte")

    @staticmethod
    def _spiegazione_del_campo(campo, dati):
        """Il testo dell'area centrale per la voce Squadre, per quelle delle
        sue impostazioni e, in un torneo a squadre, per le voci che altrimenti
        parlerebbero dei giocatori; None per le altre."""
        if e_a_squadre(dati):
            girone = dati.get("tournament_type") in GIRONI
            cambiate = {
                "rounds": _(
                    "Numero turni\n\nNei gironi all'italiana i turni non si scelgono: li danno le squadre. Con un numero pari di squadre sono uno di meno delle squadre, con un numero dispari sono tanti quante le squadre, e nell'andata e ritorno raddoppiano."
                )
                if girone
                else None,
                "color_board1": _("Colore alla squadra numero 1\n\nPremi Invio su questa voce per scegliere il colore in prima scacchiera, al turno 1, della squadra numero 1. Il regolamento FIDE lo vuole a sorteggio: è la scelta Casuale."),
                "bye_value": _(
                    "Valore del BYE\n\nCon un numero dispari di squadre a ogni turno una riposa. Premi Invio su questa voce per cambiare quanto vale il riposo: niente, che è il valore di partenza dei gironi, come una patta, o come una vittoria su tutte le scacchiere."
                )
                if girone
                else _("Valore del BYE\n\nCon un numero dispari di squadre a ogni turno una resta senza avversaria. Premi Invio su questa voce per cambiare quanto prende: come per una patta, che è il valore di partenza, o come per una vittoria su tutte le scacchiere."),
                "wizard_next": _("Procedi\n\nPremi Invio su questa voce per creare il torneo. Le squadre si aggiungono dopo, dal loro ramo dell'albero."),
            }
            if cambiate.get(campo):
                return cambiate[campo]
        testi = {
            CAMPO_SQUADRE: _(
                "Squadre\n\nPremi Invio su questa voce per passare da no a sì. Con sì a incontrarsi sono le squadre, su più scacchiere, e la classifica è delle squadre. Vale per tutte e tre le tipologie."
            ),
            "boards": _("Scacchiere per incontro\n\nPremi Invio su questa voce per scrivere quante scacchiere ha ogni incontro, da 2 a 10. In lista ogni squadra può avere al massimo il doppio dei giocatori."),
            "board_order": _(
                "Ordine delle scacchiere\n\nPremi Invio su questa voce per cambiarlo. Fisso: i giocatori stanno sempre nell'ordine della lista, e a ogni turno si sceglie solo chi gioca. Libero: si sceglie anche su quale scacchiera."
            ),
            "win_points": _("Punti squadra\n\nPremi Invio su questa voce per cambiarli: 2-1-0 o 3-1-0, per la vittoria, la patta e la sconfitta della squadra."),
            "primary_score": _(
                "Punteggio primario\n\nPremi Invio su questa voce per cambiarlo. È quello che decide la classifica e gli abbinamenti: i punti squadra, oppure i punti partita, cioè la somma dei punti fatti sulle scacchiere. L'altro è il secondario."
            ),
            "color_preference": _(
                "Preferenze di colore\n\nPremi Invio su questa voce per cambiarle. Il tipo A del regolamento FIDE tiene conto del colore della squadra soltanto dopo due incontri uguali di fila, o con due di differenza; il tipo B ne tiene conto quasi sempre; con nessuna il colore non conta negli abbinamenti."
            ),
        }
        return testi.get((campo or "").removeprefix(PREFISSO))

    def _voce_di_un_campo_delle_squadre(self, campo):
        """La voce della procedura guidata di un campo delle squadre, o
        None."""
        return getattr(self, "tree_squadre", {}).get((campo or "").removeprefix(PREFISSO))

    # -----------------------------------------------------------------------
    # La procedura guidata
    # -----------------------------------------------------------------------

    def _metti_le_voci_delle_squadre(self):
        """La voce Squadre, subito dopo Tipologia, e quelle delle sue
        impostazioni."""
        self.tree_squadre = {CAMPO_SQUADRE: self.tree_ctrl.InsertItem(self.tree_root, self.tree_type, self._voce_squadre(self.creation_data))}
        self.tree_ctrl.SetItemData(self.tree_squadre[CAMPO_SQUADRE], {"field": CAMPO_SQUADRE})
        self._impostazioni_nella_procedura()

    def _impostazioni_nella_procedura(self):
        """Le voci delle impostazioni come le vogliono i dati di adesso:
        nascono con le squadre, se ne vanno senza, e le Preferenze di colore
        ci sono soltanto nello svizzero."""
        dati, voci = self.creation_data, self.tree_squadre
        volute = chiavi_delle_impostazioni(dati["tournament_type"] in GIRONI) if e_a_squadre(dati) else []
        for chiave in [c for c in voci if c != CAMPO_SQUADRE and c not in volute]:
            self.tree_ctrl.Delete(voci.pop(chiave))
        precedente = voci[CAMPO_SQUADRE]
        for chiave in volute:
            testo = etichetta(chiave, impostazioni(dati))
            if chiave in voci:
                self.tree_ctrl.SetItemText(voci[chiave], testo)
            else:
                voci[chiave] = self.tree_ctrl.InsertItem(self.tree_root, precedente, testo)
                self.tree_ctrl.SetItemData(voci[chiave], {"field": PREFISSO + chiave})
            precedente = voci[chiave]

    def _altre_voci_nella_procedura(self):
        """Le voci che cambiano nome con le squadre: turni, colore, Valore del
        BYE e l'ultima, che apre l'iscrizione o crea il torneo."""
        dati = self.creation_data
        self.tree_ctrl.SetItemText(self.tree_rounds, self._voce_dei_turni_nella_procedura())
        self.tree_ctrl.SetItemText(self.tree_bye, self._voce_del_bye(dati))
        if self.tree_col:
            self.tree_ctrl.SetItemText(self.tree_col, self._voce_del_colore(dati, self._nome_del_colore(dati["color_board1"])))
        voce, segno = self.tree_ctrl.GetFirstChild(self.tree_root)
        while voce.IsOk():
            if self.tree_ctrl.GetItemData(voce).get("action") == "wizard_next":
                self.tree_ctrl.SetItemText(voce, self._voce_dell_iscrizione(dati))
            voce, segno = self.tree_ctrl.GetNextChild(self.tree_root, segno)

    def _campo_delle_squadre_nella_procedura(self, item, field):
        """INVIO sulla voce Squadre, su una delle sue impostazioni o sul
        Valore del BYE di un torneo a squadre. Falso per gli altri campi."""
        from utils import play_sound

        dati = self.creation_data
        if field == CAMPO_SQUADRE:
            if e_a_squadre(dati):
                dati["squadre_da_parte"], dati["team_settings"] = dati["team_settings"], None
                self._bye_dei_giocatori(dati)
            else:
                dati["team_settings"] = dati.get("squadre_da_parte") or impostazioni_di_partenza()
                self._ammetti_il_bye(dati)
            self.tree_ctrl.SetItemText(item, self._voce_squadre(dati))
        else:
            cambiata = self._cambia_un_impostazione(dati, field, dati["tournament_type"] in GIRONI)
            if not cambiata:
                return cambiata is None
        play_sound("conferma")
        self._impostazioni_nella_procedura()
        self._altre_voci_nella_procedura()
        return True

    @staticmethod
    def _bye_ammesso(dati, valore):
        """Il Valore del BYE per un torneo a squadre: quello che c'e', o il
        primo ammesso, la patta, per uno svizzero che lo aveva a zero."""
        ammessi = valori_del_bye(dati.get("tournament_type") in GIRONI)
        return valore if valore in ammessi else ammessi[0]

    def _ammetti_il_bye(self, dati):
        """Nella procedura guidata, il Valore del BYE fra quelli delle
        squadre; quello di prima si ricorda per i giocatori."""
        ammesso = self._bye_ammesso(dati, dati["bye_value"])
        if ammesso != dati["bye_value"]:
            dati["bye_dei_giocatori"], dati["bye_value"] = dati["bye_value"], ammesso

    @staticmethod
    def _bye_dei_giocatori(dati):
        """Tornando ai giocatori lo svizzero riprende il Valore del BYE che
        le squadre non ammettevano, se nessuno ne ha scelto un altro; in un
        girone lo svizzero e' quello messo da parte."""
        if "bye_dei_giocatori" not in dati:
            return
        di_prima, patta = dati.pop("bye_dei_giocatori"), valori_del_bye(False)[0]
        if dati["tournament_type"] not in GIRONI:
            if dati["bye_value"] == patta:
                dati["bye_value"] = di_prima
        elif dati.get("bye_da_parte", {}).get(False) == patta:
            dati["bye_da_parte"][False] = di_prima

    def _cambia_un_impostazione(self, dati, field, girone):
        """Cambia nei dati, il torneo o creation_data, l'impostazione della
        voce field: le scacchiere si scrivono, le altre passano al valore
        seguente. Vero se il campo e' delle squadre ed e' cambiato; un campo
        delle squadre lasciato com'era risponde None, gli altri falso."""
        if not e_a_squadre(dati):
            return False
        if field == "bye_value":
            ammessi = valori_del_bye(girone)
            valore = self._bye_ammesso(dati, dati.get("bye_value", 0.5))
            dati["bye_value"] = ammessi[(ammessi.index(valore) + 1) % len(ammessi)]
            return True
        if not field.startswith(PREFISSO):
            return False
        chiave = field.removeprefix(PREFISSO)
        valori = impostazioni(dati)
        if chiave == "boards":
            nuovo = self._scacchiere_scritte(valori["boards"])
            if nuovo is None or nuovo == valori["boards"]:
                return None
        else:
            nuovo = valore_seguente(chiave, valori[chiave])
        dati["team_settings"] = {**valori, chiave: nuovo}
        return True

    def _scacchiere_scritte(self, attuali):
        """Chiede quante scacchiere ha un incontro; None se si annulla o se il
        numero non va bene, dopo il messaggio."""
        dlg = wx.TextEntryDialog(
            self,
            _("Scacchiere di ogni incontro, da {minimo} a {massimo}:").format(minimo=MINIMO_SCACCHIERE, massimo=MASSIMO_SCACCHIERE),
            _("Scacchiere per incontro"),
            str(attuali),
        )
        esito, testo = dlg.ShowModal(), dlg.GetValue().strip()
        dlg.Destroy()
        if esito != wx.ID_OK:
            return None
        try:
            numero = int(testo)
        except ValueError:
            numero = 0
        if not MINIMO_SCACCHIERE <= numero <= MASSIMO_SCACCHIERE:
            self._valore_rifiutato(_("Scrivi un numero intero da {minimo} a {massimo}.").format(minimo=MINIMO_SCACCHIERE, massimo=MASSIMO_SCACCHIERE))
            return None
        return numero

    # -----------------------------------------------------------------------
    # Il ramo Dati
    # -----------------------------------------------------------------------

    def _voci_delle_squadre_nei_dati(self, dati_node, data, filepath):
        """La voce Squadre e, col si', quelle delle sue impostazioni, sotto
        Tipologia nel ramo Dati. Un torneo individuale la ha soltanto in
        preparazione, finche' INVIO la puo' cambiare."""
        if not e_a_squadre(data) and (data.get("rounds") or data.get("concluded")):
            return
        voci = [(CAMPO_SQUADRE, self._voce_squadre(data))]
        if e_a_squadre(data):
            valori = impostazioni(data)
            voci += [(PREFISSO + chiave, etichetta(chiave, valori)) for chiave in chiavi_delle_impostazioni(e_un_girone(data))]
        for campo, testo in voci:
            voce = self.tree_ctrl.AppendItem(dati_node, testo)
            self.tree_ctrl.SetItemData(voce, {"action": "show_data", "filepath": filepath, "field_active": campo})

    @staticmethod
    def _campo_fermo_a_torneo_iniziato(field_active):
        return field_active == CAMPO_SQUADRE or field_active.startswith(PREFISSO)

    def _campo_delle_squadre_nei_dati(self, field_active):
        """INVIO nel ramo Dati di un torneo in preparazione, sulle voci delle
        squadre. Vero se il campo e' loro."""
        from utils import play_sound

        torneo = self.current_tournament
        if field_active == CAMPO_SQUADRE:
            if self._cambia_la_modalita():
                play_sound("conferma")
            return True
        cambiata = self._cambia_un_impostazione(torneo, field_active, e_un_girone(torneo))
        if cambiata is False:
            return False
        if cambiata:
            play_sound("conferma")
            self._ridisegna_i_dati(field_active)
        return True

    def _ridisegna_i_dati(self, field_active):
        """Salva il torneo e ridisegna l'albero, con il cursore sulla stessa
        voce del ramo Dati."""
        self._save_state()
        self._tree_restore_target = {"action": "show_data", "filepath": self.active_filename, "field_active": field_active}
        self.populate_tree()
        self.show_tournament_data_verbose()

    def _cambia_la_modalita(self):
        """Il torneo in preparazione passa da individuale a squadre, o torna
        individuale. Gli iscritti che non sono in una squadra uscirebbero dal
        torneo, e allora si chiede prima; tornando indietro, finche' il
        programma resta aperto, si ritrova quello che c'era."""
        torneo = self.current_tournament
        da_parte = self._impostazioni_da_parte.setdefault(self._chiave_del_torneo_aperto(), {})
        iscritti = 0 if e_a_squadre(torneo) else len(chi_esce_con_le_squadre(torneo, da_parte))
        if iscritti and not self._si_o_no(
            _("Squadre"),
            "\n\n".join(
                [
                    _("In un torneo a squadre i giocatori si iscrivono con la loro squadra. Iscritti che escono dal torneo: {quanti}. Se poi riporti Squadre a no, prima di chiudere il programma, li ritrovi.").format(quanti=iscritti),
                    _("Vuoi passare alle squadre?"),
                    _("Il pulsante predefinito è No."),
                ]
            ),
        ):
            return False
        cambia_la_modalita(torneo, da_parte)
        self._calendario_della_preparazione()
        self._ridisegna_i_dati(CAMPO_SQUADRE)
        return True

    def _chiave_del_torneo_aperto(self):
        return _chiave_del_percorso(self._file_del_torneo_aperto())

    def _righe_delle_squadre_nei_dati(self, torneo):
        """Le righe in piu' di INFORMAZIONI DETTAGLIATE per un torneo a
        squadre."""
        valori = impostazioni(torneo)
        voci = [etichetta(chiave, valori) for chiave in chiavi_delle_impostazioni(e_un_girone(torneo))]
        return [self._voce_squadre(torneo), *voci, _("Squadre iscritte: {count}").format(count=len(squadre(torneo)))]

    def _righe_della_squadra_del_giocatore(self, giocatore):
        """Le righe in piu' della scheda di un giocatore: la squadra, e il suo
        posto nella lista."""
        la_squadra = squadra_del_giocatore(self.current_tournament, giocatore.get("id"))
        if la_squadra is None:
            return []
        posto = la_squadra["players"].index(giocatore["id"]) + 1
        return [_("Squadra: {nome}, numero {posto} della lista").format(nome=la_squadra["name"], posto=posto)]

    # -----------------------------------------------------------------------
    # Il ramo delle squadre
    # -----------------------------------------------------------------------

    def _ramo_delle_squadre(self, t_node, data, filepath):
        """Al posto degli iscritti: le squadre, ognuna con i suoi giocatori in
        ordine di scacchiera."""
        ramo = self.tree_ctrl.AppendItem(t_node, f"{_('squadre')} ({len(squadre(data))})")
        self.tree_ctrl.SetItemData(ramo, {"action": "show_teams", "filepath": filepath})
        for la_squadra in squadre(data):
            voce = self.tree_ctrl.AppendItem(ramo, self._etichetta_della_squadra(data, la_squadra))
            self.tree_ctrl.SetItemData(voce, {"action": "show_team_detail", "filepath": filepath, "team_id": la_squadra.get("id")})
            for posto, giocatore in enumerate(giocatori_della_squadra(data, la_squadra), 1):
                testo = _("{posto}. {nome} (Elo: {elo}, Naz: {fed})").format(
                    posto=posto, nome=nome_del_giocatore(giocatore), elo=elo_intero_da_scrivere(giocatore.get("initial_elo")), fed=giocatore.get("federation", "ITA")
                )
                foglia = self.tree_ctrl.AppendItem(voce, testo)
                self.tree_ctrl.SetItemData(foglia, {"action": "show_player_detail", "filepath": filepath, "player": giocatore})
        if not data.get("rounds"):
            aggiungi = self.tree_ctrl.AppendItem(ramo, _("aggiungi squadra"))
            self.tree_ctrl.SetItemData(aggiungi, {"action": "add_team_action", "filepath": filepath})

    @staticmethod
    def _etichetta_della_squadra(torneo, la_squadra):
        """Il nome, quanti giocatori ha, e, finche' ne mancano, quanti ne
        servono."""
        quanti = len(giocatori_della_squadra(torneo, la_squadra))
        testo = _("{nome}, giocatori {quanti}, media Elo {media}").format(nome=la_squadra.get("name"), quanti=quanti, media=rating_della_squadra(torneo, la_squadra))
        tavoli = impostazioni(torneo)["boards"]
        if quanti < tavoli:
            testo += _(", ne servono almeno {minimo}").format(minimo=tavoli)
        if la_squadra.get("withdrawn"):
            testo += _(", ritirata")
        return testo

    def _mostra_la_voce_delle_squadre(self, data):
        """L'area centrale per le voci delle squadre. Vero se la voce e'
        loro."""
        azione = data.get("action")
        if azione == "show_teams":
            self.show_teams_verbose()
        elif azione == "show_team_detail":
            self.show_team_detail_verbose(data.get("team_id"))
        elif azione == "show_team_match":
            self.show_team_match_verbose(data)
        elif azione == "show_board_standings":
            self.show_board_standings_verbose()
        elif azione == "add_team_action":
            self.main_text.Clear()
            self.append_log(_("Aggiungi Squadra\n\nFai doppio clic o premi Invio su questa voce per scrivere il nome di una squadra nuova e sceglierne i giocatori."))
        else:
            return False
        return True

    def _invio_sulla_voce_delle_squadre(self, data):
        """INVIO sulle voci delle squadre. Vero se la voce e' loro."""
        azione = data.get("action")
        if azione == "add_team_action":
            self.on_aggiungi_squadra()
        elif azione == "show_team_detail":
            self.on_squadra(data.get("team_id"))
        elif azione == "show_team_match":
            self.on_incontro(data)
        else:
            return False
        return True

    def show_teams_verbose(self, coi_giocatori=False):
        """Le squadre iscritte, una riga per una, e quello che manca; con
        coi_giocatori, anche i giocatori di ognuna in ordine di scacchiera."""
        torneo = self.current_tournament
        if not torneo:
            return
        self.main_text.Clear()
        righe = [_("SQUADRE ISCRITTE ({count})").format(count=len(squadre(torneo)))]
        for posto, la_squadra in enumerate(squadre(torneo), 1):
            righe.append(f"{posto}. {self._etichetta_della_squadra(torneo, la_squadra)}")
            if coi_giocatori:
                righe += [
                    "    " + _("{numero}. {nome}, Elo {elo}").format(numero=n, nome=nome_del_giocatore(g), elo=elo_intero_da_scrivere(g.get("initial_elo")))
                    for n, g in enumerate(giocatori_della_squadra(torneo, la_squadra), 1)
                ]
        if not torneo.get("rounds"):
            righe.append(_("Con Invio su una squadra si aprono il suo nome, il capitano e i giocatori; con Canc si toglie dal torneo."))
        elif not torneo.get("concluded"):
            righe.append(
                _("Con Invio su una squadra si aprono i suoi dati e le penalità; con Canc si ritira, o si annulla il suo ritiro.")
                if e_un_girone(torneo)
                else _("Con Invio su una squadra si aprono i suoi dati e le penalità; con Canc si ritira.")
            )
        self.append_log("\n".join(righe))

    def show_team_detail_verbose(self, team_id):
        """La scheda di una squadra: capitano, media Elo e giocatori in ordine
        di scacchiera."""
        torneo = self.current_tournament
        la_squadra = squadra(torneo, team_id) if torneo else None
        if la_squadra is None:
            return
        self.main_text.Clear()
        self.append_log("\n".join(self._righe_della_squadra(torneo, la_squadra)))

    def _righe_della_squadra(self, torneo, la_squadra):
        giocatori = giocatori_della_squadra(torneo, la_squadra)
        tavoli = impostazioni(torneo)["boards"]
        righe = [
            _("SCHEDA DELLA SQUADRA {nome}").format(nome=la_squadra.get("name")),
            _("Capitano: {nome}").format(nome=la_squadra.get("captain") or _("Non impostato")),
            _("Scacchiere per incontro: {}").format(tavoli),
            _("Media Elo dei {quanti} più forti: {media}").format(quanti=min(tavoli, len(giocatori)), media=media_intera(torneo, la_squadra)),
        ]
        if torneo.get("rounds") and rating_della_squadra(torneo, la_squadra) != media_intera(torneo, la_squadra):
            righe.append(_("Media Elo alla partenza, quella di classifica e spareggi: {media}").format(media=rating_della_squadra(torneo, la_squadra)))
        righe.append(_("Giocatori in ordine di scacchiera:"))
        righe += [_("{numero}. {nome}, Elo {elo}").format(numero=posto, nome=nome_del_giocatore(g), elo=elo_intero_da_scrivere(g.get("initial_elo"))) for posto, g in enumerate(giocatori, 1)]
        righe += problemi_di_una_squadra(torneo, la_squadra)
        if torneo.get("rounds"):
            righe += self._righe_della_squadra_in_gara(torneo, la_squadra)
        return righe

    @staticmethod
    def _righe_della_squadra_in_gara(torneo, la_squadra):
        """Quello che la scheda di una squadra ha in piu' a torneo iniziato:
        punti, penalita' e incontri, dalla sua parte."""
        conto = conti(torneo)[la_squadra["id"]]
        righe = [_("Punti squadra: {punti}, punti partita: {partita}").format(punti=numero(conto.punti_squadra), partita=numero(conto.punti_partita))]
        if la_squadra["id"] in squadre_fuori_classifica(torneo):
            righe = [_("Ritirata e fuori classifica, con meno della metà degli incontri giocati.")]
        elif la_squadra.get("withdrawn"):
            righe.append(_("Ritirata dal torneo."))
        righe += [_("Penalità: {penalita}").format(penalita=testo_della_penalita(p)) for p in la_squadra.get("penalties") or []]
        righe.append(_("Incontri:"))
        for turno in torneo["rounds"]:
            for incontro in incontri(turno):
                if la_squadra["id"] in (incontro.get("white_team_id"), incontro.get("black_team_id")):
                    righe.append(_("Turno {round}, {incontro}").format(round=turno.get("round"), incontro=voce_dell_incontro(torneo, turno, incontro)))
        return righe

    def on_squadra(self, team_id):
        """INVIO su una squadra: in preparazione la sua finestra; a torneo
        iniziato si sceglie fra quella e le penalita'."""
        torneo = self.current_tournament
        la_squadra = squadra(torneo, team_id)
        if la_squadra is None:
            self._squadra_sparita()
            return
        if not torneo.get("rounds") or torneo.get("concluded"):
            self.on_modifica_squadra(team_id)
            return
        scelta = self._scelta(
            _("Squadra {nome}").format(nome=la_squadra["name"]),
            _("Che cosa vuoi aprire?"),
            [(_("Nome, capitano e giocatori"), "dati"), (_("Penalità"), "penalita")],
        )
        if scelta == "dati":
            self.on_modifica_squadra(team_id)
        elif scelta == "penalita":
            self.on_penalita(team_id)

    def on_aggiungi_squadra(self):
        """La finestra di una squadra nuova, e alla conferma la squadra nel
        torneo, con il cursore su aggiungi squadra, per la seguente."""
        torneo = self.current_tournament
        dati = self._finestra_della_squadra(None)
        if dati is None:
            return
        nuova = aggiungi_la_squadra(torneo, dati["name"], dati["captain"], dati["players"])
        self._dopo_le_squadre({"action": "add_team_action", "filepath": self.active_filename})
        self.set_status(_("Squadra {nome} aggiunta. Squadre iscritte: {quante}.").format(nome=nuova["name"], quante=len(squadre(torneo))))

    def on_modifica_squadra(self, team_id):
        """La stessa finestra, per una squadra che c'e' gia'. Di un torneo
        concluso non si cambia niente."""
        torneo = self.current_tournament
        la_squadra = squadra(torneo, team_id)
        if la_squadra is None:
            return
        if torneo.get("concluded"):
            self._valore_rifiutato(_("Il torneo {name} è concluso, e le sue squadre non si cambiano più.").format(name=torneo.get("name", "")))
            return
        dati = self._finestra_della_squadra(la_squadra)
        if dati is None:
            return
        nome_nuovo = la_squadra["name"] != dati["name"]
        la_squadra["name"], la_squadra["captain"] = dati["name"], dati["captain"]
        cambia_i_giocatori(torneo, la_squadra, dati["players"])
        bersaglio = {"action": "show_team_detail", "filepath": self.active_filename, "team_id": team_id}
        stato = _("Squadra {nome} salvata.").format(nome=la_squadra["name"])
        # A torneo iniziato il nome sta anche nei file dei turni e nei PGN.
        if torneo.get("rounds"):
            if nome_nuovo:
                self._nome_nuovo_nei_pgn(team_id)
            self._dopo_un_cambio(self._turni_completi(), bersaglio, stato)
            return
        self._dopo_le_squadre(bersaglio)
        self.set_status(stato)

    def _finestra_della_squadra(self, la_squadra):
        """I dati confermati nella finestra Squadra, o None. Come
        l'iscrizione dei giocatori, senza il database non si apre."""
        from gui.dialogs.squadra_dialog import SquadraDialog
        from utils import play_sound

        players_db = self._database_dei_giocatori()
        if players_db is None:
            return None
        play_sound("apertura", self.current_tournament)
        dlg = SquadraDialog(self, self.current_tournament, la_squadra, players_db, self.settings)
        esito = dlg.ShowModal()
        dati = dlg.dati_confermati
        dlg.Destroy()
        return dati if esito == wx.ID_OK else None

    def _dopo_le_squadre(self, bersaglio):
        """Dopo un cambio delle squadre: il calendario della preparazione, il
        file, l'albero con il cursore su bersaglio, e il suo testo."""
        from utils import play_sound

        self._calendario_della_preparazione()
        self._save_state()
        play_sound("conferma", self.current_tournament)
        self._tree_restore_target = bersaglio
        self.populate_tree()
        self._mostra_la_voce_delle_squadre(bersaglio)

    # -----------------------------------------------------------------------
    # CANC
    # -----------------------------------------------------------------------

    def _canc_sulla_voce_delle_squadre(self, dati):
        """CANC su una squadra o su uno dei suoi giocatori. Vero se la voce e'
        loro, anche quando poi non si fa niente."""
        torneo = self.current_tournament
        if not e_a_squadre(torneo) or dati.get("action") not in ("show_team_detail", "show_player_detail", "show_team_match"):
            return False
        if dati["action"] == "show_team_match":
            self._canc_sull_incontro(dati)
            return True
        if torneo.get("concluded"):
            self._canc_sul_torneo_concluso(_("Il torneo {name} è concluso, e le sue squadre non si tolgono e non si ritirano più.").format(name=torneo.get("name", "")))
        elif dati["action"] == "show_team_detail":
            self._canc_sulla_squadra(dati.get("team_id"))
        else:
            self._canc_sul_giocatore_della_squadra(dati.get("player") or {})
        return True

    def _canc_sulla_squadra(self, team_id):
        torneo = self.current_tournament
        la_squadra = squadra(torneo, team_id)
        if la_squadra is None:
            self._squadra_sparita()
            return
        if torneo.get("rounds"):
            self._ritiro_della_squadra(team_id)
            return
        nome = la_squadra["name"]
        quanti = len(la_squadra.get("players", []))
        if not self._si_o_no(_("Togli la squadra"), "\n\n".join([_("Vuoi togliere dal torneo la squadra {nome}? Giocatori che escono con lei: {quanti}.").format(nome=nome, quanti=quanti), _("Il pulsante predefinito è No.")])):
            return
        togli_la_squadra(torneo, team_id)
        self._dopo_le_squadre({"action": "show_teams", "filepath": self.active_filename})
        self.set_status(_("Squadra {nome} tolta. Squadre iscritte: {quante}.").format(nome=nome, quante=len(squadre(torneo))))

    def _canc_sul_giocatore_della_squadra(self, giocatore):
        torneo = self.current_tournament
        la_squadra = squadra_del_giocatore(torneo, giocatore.get("id"))
        if la_squadra is None:
            return
        nome = nome_del_giocatore(giocatore)
        if torneo.get("rounds"):
            self._canc_non_lavora_qui(_("Il torneo è iniziato, e {nome} resta nella lista di {squadra}. In un turno che non gioca è una riserva.").format(nome=nome, squadra=la_squadra["name"]), _("Giocatore non rimosso"))
            return
        if not self._si_o_no(_("Conferma Rimozione Giocatore"), "\n\n".join([_("Vuoi togliere {nome} dalla squadra {squadra}?").format(nome=nome, squadra=la_squadra["name"]), _("Il pulsante predefinito è No.")])):
            return
        cambia_i_giocatori(torneo, la_squadra, [g for g in giocatori_della_squadra(torneo, la_squadra) if g["id"] != giocatore["id"]])
        self._dopo_le_squadre({"action": "show_team_detail", "filepath": self.active_filename, "team_id": la_squadra["id"]})
        self.set_status(_("{nome} non è più nella squadra {squadra}.").format(nome=nome, squadra=la_squadra["name"]))
