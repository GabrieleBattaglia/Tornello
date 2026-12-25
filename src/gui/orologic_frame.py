# Tornello, la finestra principale: arbitrare una partita con Orologic.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
# 25/12/2026: nasce con la 12.2.0, issue 115.

"""Il comando «Arbitra con Orologic», l'attesa e il ritorno del risultato
(issue 115). I file, il lancio e i controlli stanno in ponte_orologic.py; qui
c'e' quello che l'arbitro vede e sente.

L'attesa la fa un timer che nasce spento: si accende con un incarico e si
ferma quando e' finito. All'arrivo del risultato Tornello suona e segna la
partita nell'albero; poi, appena e' davanti e libero, apre da se' la finestra
del risultato, una volta sola. Con un'altra finestra aperta non interrompe: la
partita resta segnata, e la proposta torna con Invio sulla sua voce. Il
risultato non si registra mai da solo."""

import builtins
import os

import wx

import ponte_orologic as ponte
from gironi import e_un_girone
from gui.settings import _registra, salva_impostazione
from squadre import e_a_squadre, posto_vuoto

_ = getattr(builtins, "_", lambda s: s)

# Ogni quanto si guarda la cartella di scambio, e solo con un incarico.
INTERVALLO_DI_OROLOGIC_MS = 1000
# Le chiavi delle impostazioni di questo computer: dov'e' Orologic, e il
# Python che fa girare i suoi sorgenti quando Tornello e' compilato.
CHIAVE_DEL_PERCORSO = "orologic_path"
CHIAVE_DEL_PYTHON = "orologic_python"


def _i_due_segni():
    """Le parole davanti alla voce di una partita nell'albero: in testa,
    perche' si sentano e stiano sul display braille per prime."""
    return {"presa": _("In Orologic, {voce}"), "attesa": _("In Orologic, {voce}"), "esito": _("Risultato da Orologic, {voce}")}


def col_segno_di_orologic(voce, percorso, partita):
    """La voce di una partita nell'albero, col segno se e' in Orologic o se
    il suo risultato aspetta la conferma; se no com'e'."""
    incarico = ponte.STATO["incarico"]
    if incarico is None or not ponte.e_la_partita(incarico, percorso, partita):
        return voce
    forma = _i_due_segni().get(incarico.stato)
    return forma.format(voce=voce) if forma else voce


class OrologicFrame:
    """Le partite arbitrate con Orologic, nella finestra principale."""

    def _prepara_orologic(self):
        """Dal costruttore: dove sta Orologic, e il timer, ancora spento."""
        # Le proposte per cui la finestra si e' gia' aperta da se', o ha
        # rinunciato ad aprirsi: una volta sola, o chiudendola con Esc si
        # riaprirebbe subito, all'infinito.
        self._proposte_mostrate = set()
        self._guasto_di_orologic = False
        self._timer_orologic = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self._guarda_orologic, self._timer_orologic)
        self.Bind(wx.EVT_ACTIVATE, self._all_attivazione)
        self._cerca_orologic()

    def _cerca_orologic(self):
        ponte.STATO["orologic"] = ponte.trova(self.settings.get(CHIAVE_DEL_PERCORSO))

    def _ricorda_di_orologic(self, chiave, valore):
        """In memoria e sul disco: le Preferenze riscrivono il file intero
        dalle impostazioni in memoria."""
        self.settings[chiave] = valore
        salva_impostazione(chiave, valore)

    # I comandi.

    def on_indica_orologic(self, event):
        """Dov'e' Orologic, quando Tornello non lo trova da se': si indica una
        volta, e questo computer se lo ricorda."""
        attuale = ponte.STATO["orologic"]
        dlg = wx.FileDialog(
            self,
            _("Indica dov'è Orologic: orologic.exe, oppure orologic.py"),
            defaultDir=os.path.dirname(attuale) if attuale else "",
            wildcard="Orologic (orologic.exe, orologic.py)|orologic.exe;orologic.py",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        scelto = dlg.GetPath() if dlg.ShowModal() == wx.ID_OK else None
        dlg.Destroy()
        if scelto is None:
            return
        if not ponte.e_orologic(scelto):
            self._valore_rifiutato(_("Il file deve chiamarsi orologic.exe oppure orologic.py."))
            return
        self._ricorda_di_orologic(CHIAVE_DEL_PERCORSO, scelto)
        self._cerca_orologic()
        self.update_menu_states()
        self.set_status(_("Orologic: {percorso}").format(percorso=scelto))

    def on_arbitra_con_orologic(self, event):
        """La voce del menu Torneo, sulla partita scelta nell'albero."""
        voce = self.tree_ctrl.GetSelection()
        dati = self.tree_ctrl.GetItemData(voce) if voce and voce.IsOk() else None
        partita, turno = self._partita_della_voce(dati) if isinstance(dati, dict) and dati.get("action") == "activate_match" else (None, None)
        if partita is None:
            self._dialogo_informativo(_("Arbitra con Orologic"), _("Scegli prima nell'albero la partita da arbitrare, fra quelle da giocare."))
            return
        self._arbitra_con_orologic(partita, turno)

    def _perche_non_si_arbitra(self, partita, turno):
        """Il motivo per cui la partita non si puo' arbitrare, o None."""
        torneo = self.current_tournament
        if self.creation_mode:
            return _("Finisci prima di creare il torneo nuovo.")
        if torneo.get("concluded"):
            return _("Il torneo è concluso.")
        if partita.get("result") is not None:
            return _("La partita ha già un risultato.")
        if not partita.get("white_player_id") or partita.get("black_player_id") in (None, "BYE_PLAYER_ID") or posto_vuoto(partita):
            return _("Alla scacchiera manca un giocatore.")
        if e_a_squadre(torneo):
            chiusa = self._incontro_chiuso(turno, partita)
        else:
            giocatori = torneo.get("players_dict", {})
            chiusa = e_un_girone(torneo) and any(giocatori.get(partita.get(chiave), {}).get("withdrawn") for chiave in ("white_player_id", "black_player_id"))
        if chiusa:
            return _("Il risultato di questa partita non si può cambiare.")
        if ponte.cadenza_letta(torneo) is None:
            return _("Il tempo di riflessione del torneo non è scritto come minuti e incremento, per esempio 45+15, oppure Orologic non ha un orologio così lungo: la partita si arbitra aprendo Orologic a mano.")
        # Un torneo che non si salva non e' il momento di mandarlo altrove: il
        # risultato non si potrebbe registrare.
        if self._ha_modifiche_soltanto_in_memoria() and not self._save_state():
            return _("Il torneo non si è salvato: prima va risolto quello.")
        return None

    def _si_lascia_l_incarico(self):
        """C'e' gia' un incarico: vero se si puo' darne un altro. Uno per
        volta (decisione 11.15)."""
        incarico = ponte.STATO["incarico"]
        if incarico is None:
            return True
        incarico.aggiorna()
        chi = self._partita_a_parole(incarico)
        if incarico.stato == "presa":
            self._dialogo_informativo(_("Arbitra con Orologic"), _("In Orologic c'è già una partita: {partita}. Finiscila, o chiudi Orologic, e riprova.").format(partita=chi))
            return False
        if incarico.stato == "esito":
            domanda = _("C'è un risultato di Orologic che aspetta la tua conferma: {partita}, {risultato}.\n\nVuoi scartarlo e arbitrare un'altra partita? Il PGN resta in Orologic.\n\nIl pulsante predefinito è No.")
            if not self._si_o_no(_("Arbitra con Orologic"), domanda.format(partita=chi, risultato=incarico.esito.get("risultato"))):
                return False
        elif incarico.stato == "attesa":
            domanda = _("Orologic non ha ancora risposto per questa partita: {partita}.\n\nVuoi lasciarla perdere e provare di nuovo?\n\nIl pulsante predefinito è No.")
            if not self._si_o_no(_("Arbitra con Orologic"), domanda.format(partita=chi)):
                return False
        self._finisci_l_incarico(annulla=True)
        return True

    def _arbitra_con_orologic(self, partita, turno):
        """Da' la partita a Orologic: a quello aperto, se ascolta, se no ne
        apre uno. Mai due insieme, perche' scriverebbero lo stesso database
        (decisione 11.4)."""
        titolo = _("Arbitra con Orologic")
        motivo = self._perche_non_si_arbitra(partita, turno)
        if motivo:
            self._dialogo_informativo(titolo, motivo)
            return
        if not self._si_lascia_l_incarico():
            return
        self._cerca_orologic()
        orologic = ponte.STATO["orologic"]
        if orologic is None:
            self.update_menu_states()
            self._dialogo_informativo(titolo, _("Orologic non è più dov'era. Indica dov'è dal menu Strumenti."))
            return
        versione = ponte.versione(orologic)
        if versione is not None and versione < ponte.OROLOGIC_MINIMO:
            self._dialogo_informativo(titolo, _("Questo Orologic è troppo vecchio: serve almeno la versione {versione}.").format(versione=".".join(map(str, ponte.OROLOGIC_MINIMO))))
            return
        numero = partita.get("round", 1)
        contesto = self._contesto_della_scacchiera(turno, partita) if e_a_squadre(self.current_tournament) else ""
        dati = ponte.componi(self.current_tournament, self.active_filename, partita, self.get_board_num(partita, numero), contesto)
        incarico = None
        try:
            incarico = ponte.Incarico.nuovo(dati)
            problema = self._consegna_a_orologic(incarico, orologic)
        except OSError as errore:
            problema = _("Orologic non si apre: {errore}").format(errore=errore)
        if problema:
            if incarico is not None:
                self._scrivi_senza_cadere(incarico.concludi)
            self._dialogo_informativo(titolo, problema)
            return
        incarico.stato = "attesa"
        ponte.STATO["incarico"] = incarico
        self._rifai_il_segno()
        from utils import play_sound

        play_sound("orologic_parte", self.current_tournament)
        self.set_status(_("Partita mandata a Orologic: {partita}.").format(partita=self._partita_a_parole(incarico)))
        self._timer_orologic.Start(INTERVALLO_DI_OROLOGIC_MS)

    def _consegna_a_orologic(self, incarico, orologic):
        """Manda la partita all'Orologic aperto, o ne lancia uno: il problema
        a parole, o None. OSError se il lancio non riesce."""
        if ponte.manda(incarico.percorso):
            return None
        if ponte.orologic_aperto():
            return _("C'è un Orologic aperto che non risponde: chiudilo e riprova.")
        python = None
        if orologic.lower().endswith(".py"):
            with wx.BusyCursor():
                python = ponte.interprete(self.settings.get(CHIAVE_DEL_PYTHON))
            if python is None:
                return _("Per aprire il sorgente di Orologic serve un Python con le sue librerie, e su questo computer non l'ho trovato. Indica orologic.exe dal menu Strumenti.")
            if python != self.settings.get(CHIAVE_DEL_PYTHON) and ponte.e_compilato():
                self._ricorda_di_orologic(CHIAVE_DEL_PYTHON, python)
        incarico.processo = ponte.lancia(orologic, incarico.percorso, python)
        return None

    # L'attesa.

    def _guarda_orologic(self, event=None):
        """Il timer. Un guasto si scrive in error.log una volta sola: a ogni
        scatto aprirebbe la finestra dell'errore imprevisto."""
        try:
            self._guarda_orologic_adesso()
        except Exception as errore:  # noqa: BLE001 - un guasto dell'attesa non deve fermare Tornello
            if not self._guasto_di_orologic:
                self._guasto_di_orologic = True
                _registra(f"Attesa di Orologic: {errore}")

    def _guarda_orologic_adesso(self):
        incarico = ponte.STATO["incarico"]
        if incarico is None:
            self._timer_orologic.Stop()
            return
        prima = incarico.stato
        stato = incarico.aggiorna()
        if stato == "esito":
            if prima != "esito":
                self._e_arrivato_l_esito(incarico)
            elif not self._incarico_registrato(incarico):
                self._forse_apri_la_proposta(incarico)
        elif stato == "presa":
            if prima != "presa":
                self._orologic_ha_la_partita(incarico)
        elif stato != "attesa":
            self._niente_esito(incarico)

    def _orologic_ha_la_partita(self, incarico):
        """La presa in carico: il primo piano passa a Orologic, se e' ancora
        di Tornello, anche quando l'arbitro ha premuto un tasto mentre
        Orologic si apriva."""
        if self.IsActive() and self._finestra_libera():
            ponte.porta_davanti(incarico.finestra_di_orologic())
        self.set_status(_("La partita è in Orologic: {partita}.").format(partita=self._partita_a_parole(incarico)))
        self._rifai_il_segno()

    def _niente_esito(self, incarico):
        """La partita torna senza risultato: resta da giocare, e si puo'
        rimandare. Quello che l'arbitro ha scelto in Orologic non chiede
        altro; il resto si dice."""
        motivo, chi = incarico.motivo, self._partita_a_parole(incarico)
        if incarico.stato == "caduto":
            avviso = _("Orologic si è chiuso senza dire com'è finita la partita: {partita}. In Tornello resta da giocare; se l'hai giocata, il PGN è nella cartella pgn di Orologic.")
        elif incarico.stato == "muto":
            avviso = _("Orologic non ha risposto, e la partita resta da giocare: {partita}. Serve Orologic {versione}, o una versione più recente.")
        elif motivo == "occupato":
            avviso = _("Orologic è occupato: riportalo al menu principale e riprova. La partita: {partita}.")
        elif motivo == "non_valido":
            avviso = _("Orologic non ha capito la partita: {partita}. Aggiorna i due programmi.")
        else:
            avviso = None
        self._finisci_l_incarico()
        if avviso is None:
            self.set_status(_("Orologic non ha mandato nessun risultato, e la partita resta da giocare: {partita}.").format(partita=chi))
            return
        testo = avviso.format(partita=chi, versione=".".join(map(str, ponte.OROLOGIC_MINIMO)))
        self._quando_libera(self._dialogo_informativo, _("Arbitra con Orologic"), testo)

    def _e_arrivato_l_esito(self, incarico):
        """Prima la ricevuta, che Orologic aspetta; poi i controlli, il suono
        e il segno nell'albero. La finestra si apre in
        _forse_apri_la_proposta."""
        self._scrivi_senza_cadere(incarico.ricevi, int(self.GetHandle()))
        chi = self._partita_a_parole(incarico)
        # La partita puo' avere gia' un risultato: quello della sessione di
        # prima, o uno messo a mano mentre si giocava.
        if self._incarico_registrato(incarico):
            return
        if ponte.che_cosa_non_torna(incarico) is not None:
            self._finisci_l_incarico()
            testo = _("Il risultato mandato da Orologic non torna, e non te lo propongo: {partita}. Il PGN è nella cartella pgn di Orologic, e lo puoi incollare nella finestra del risultato.")
            self._quando_libera(self._dialogo_informativo, _("Risultato da Orologic"), testo.format(partita=chi))
            return
        from utils import accoda_suono

        accoda_suono("orologic_risultato", self.current_tournament)
        self.set_status(_("È arrivato un risultato da Orologic: {partita}, {risultato}.").format(partita=chi, risultato=incarico.esito["risultato"]))
        if not self._torneo_dell_incarico(incarico):
            # Aprendo poi il torneo la partita e' segnata: passandoci con le
            # frecce non deve aprirsi niente.
            self._proposte_mostrate.add(incarico.id)
            testo = _("Orologic ha mandato il risultato di una partita di un altro torneo: {partita}. Apri quel torneo: nell'albero la partita è segnata, e con INVIO lo confermi.")
            self._quando_libera(self._dialogo_informativo, _("Risultato da Orologic"), testo.format(partita=chi))
            return
        self._rifai_il_segno()
        if not self._finestra_libera() or self.creation_mode:
            self._proposte_mostrate.add(incarico.id)
            return
        self._forse_apri_la_proposta(incarico)

    def _forse_apri_la_proposta(self, incarico):
        """La finestra del risultato si apre da se' appena si e' in Tornello,
        una volta sola per proposta."""
        if incarico.id in self._proposte_mostrate or not self.IsActive() or self.IsIconized():
            return
        partita = self._partita_dell_incarico(incarico)
        if partita is None:
            return
        self._proposte_mostrate.add(incarico.id)
        if self._finestra_libera() and not self.creation_mode:
            self.on_activate_match(partita)
            self._guarda_orologic()

    def _all_attivazione(self, event):
        """Si torna in Tornello, per esempio da Orologic: il risultato si
        guarda subito, senza aspettare il timer. Durante l'evento wx non ha
        ancora rimesso il fuoco, e la finestra non si apre qui dentro."""
        event.Skip()
        if event.GetActive() and ponte.STATO["incarico"] is not None:
            wx.CallAfter(self._guarda_se_c_e_ancora)

    def _guarda_se_c_e_ancora(self):
        if self and not self.IsBeingDeleted():
            self._guarda_orologic()

    def _orologic_all_avvio(self):
        """L'ultimo controllo dell'avvio: un incarico rimasto dalla volta
        prima (decisione 11.11)."""
        ponte.riordina()
        rimasti = ponte.pendenti()
        # Uno per volta: di piu' ce ne sono solo se due Tornello erano aperti.
        for vecchio in rimasti[1:]:
            if vecchio.aggiorna() not in ("esito", "presa"):
                self._scrivi_senza_cadere(vecchio.concludi)
        if not rimasti:
            return
        incarico = ponte.STATO["incarico"] = rimasti[0]
        self._guarda_orologic()
        if incarico.stato in ("presa", "attesa") and ponte.STATO["incarico"] is incarico:
            testo = _("In Orologic è ancora aperta una partita del torneo: {partita}. Quando finisce, il risultato arriva qui.")
            self._quando_libera(self._dialogo_informativo, _("Arbitra con Orologic"), testo.format(partita=self._partita_a_parole(incarico)))
        if ponte.STATO["incarico"] is not None:
            self._timer_orologic.Start(INTERVALLO_DI_OROLOGIC_MS)

    # La partita dell'incarico.

    def _torneo_dell_incarico(self, incarico):
        return bool(self.current_tournament) and ponte.e_il_torneo(incarico, self.active_filename, self.current_tournament)

    def _voce_dell_incarico(self, incarico):
        """La partita del torneo aperto con quel turno e quell'id, o None. Si
        cerca ogni volta: il torneo in memoria cambia a ogni apertura."""
        if not self._torneo_dell_incarico(incarico):
            return None
        dati = {"filepath": self.active_filename, "round": incarico.partita.get("turno"), "match": {"id": incarico.partita.get("id")}}
        return self._partita_della_voce(dati)[0]

    def _partita_dell_incarico(self, incarico):
        """Come _voce_dell_incarico, ma solo se i giocatori sono quelli e il
        risultato non c'e' ancora."""
        partita = self._voce_dell_incarico(incarico)
        return partita if partita is not None and ponte.e_la_partita(incarico, self.active_filename, partita) else None

    def _incarico_registrato(self, incarico):
        """Finisce l'incarico, e torna vero, se la partita ha un risultato
        salvato davvero, da qualunque strada sia arrivato, o se nel torneo non
        c'e' piu' con quei giocatori. Con un altro torneo aperto non si sa, e
        si aspetta."""
        if not self._torneo_dell_incarico(incarico) or self._partita_dell_incarico(incarico) is not None:
            return False
        partita = self._voce_dell_incarico(incarico)
        coi_suoi = partita is not None and ponte.e_la_partita(incarico, self.active_filename, {**partita, "result": None})
        if coi_suoi and self._ha_modifiche_soltanto_in_memoria():
            return False
        chi = self._partita_a_parole(incarico)
        self._finisci_l_incarico()
        if not coi_suoi:
            testo = _("Nel torneo non c'è più la partita arbitrata con Orologic: {partita}. Il risultato non si registra; il PGN è nella cartella pgn di Orologic.")
            self._quando_libera(self._dialogo_informativo, _("Risultato da Orologic"), testo.format(partita=chi))
        return True

    def _finisci_l_incarico(self, annulla=False):
        incarico, ponte.STATO["incarico"] = ponte.STATO["incarico"], None
        self._timer_orologic.Stop()
        if incarico is not None:
            self._scrivi_senza_cadere(incarico.annulla if annulla else incarico.concludi)
            self._rifai_il_segno(incarico)

    @staticmethod
    def _scrivi_senza_cadere(scrivi, *argomenti):
        """Una scrittura nella cartella di scambio che non riesce va in
        error.log: l'arbitro non ci puo' fare niente, e il risultato e' gia'
        al sicuro in Orologic."""
        try:
            scrivi(*argomenti)
        except OSError as errore:
            _registra(f"Cartella di scambio con Orologic: {errore}")

    @staticmethod
    def _partita_a_parole(incarico):
        return _("turno {turno}, scacchiera {scacchiera}, {bianco} contro {nero}").format(
            turno=incarico.tag.get("Round"), scacchiera=incarico.scacchiera, bianco=incarico.tag.get("White"), nero=incarico.tag.get("Black")
        )

    def _rifai_il_segno(self, incarico=None):
        """Cambia il solo testo della voce della partita, senza rifare
        l'albero: il cursore resta dov'e', e chi sta leggendo altro non sente
        niente."""
        incarico = incarico or ponte.STATO["incarico"]
        radice = getattr(self, "tree_root", None)
        if incarico is None or radice is None or self.creation_mode:
            return
        partita = self._voce_dell_incarico(incarico)
        if partita is None:
            return
        turno = incarico.partita.get("turno")
        voce = self._find_matching_item(
            radice,
            {"action": "activate_match", "filepath": self.active_filename, "match": partita, "round": turno, "board_num": self.get_board_num(partita, turno)},
        )
        if not voce or not voce.IsOk():
            return
        testo = self.tree_ctrl.GetItemText(voce)
        for forma in _i_due_segni().values():
            prefisso = forma.split("{voce}")[0]
            if testo.startswith(prefisso):
                testo = testo[len(prefisso):]
        nuovo = col_segno_di_orologic(testo, self.active_filename, partita)
        if nuovo != self.tree_ctrl.GetItemText(voce):
            self.tree_ctrl.SetItemText(voce, nuovo)
