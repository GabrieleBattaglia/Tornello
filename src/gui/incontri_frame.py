"""Gli incontri di un torneo a squadre nella finestra principale. Issue 92,
seconda parte.

IncontriFrame e' una parte di MainFrame, come SquadreFrame: qui ci sono i
turni con i loro incontri nell'albero, le formazioni, l'incontro a tavolino,
le penalita', il ritiro di una squadra e CANC. In main_frame.py ci sono i
bivi che ci portano, e i tornei individuali non passano di qui.
"""

import builtins

import wx

from gironi import GIOCATE_SULLA_SCACCHIERA, e_un_girone, numero_del_turno, resta_in_classifica
from gui.orologic_frame import col_segno_di_orologic
from report_squadre import (
    giocatori_di_una_scacchiera,
    nome_alla_scacchiera,
    nome_dell_incontro,
    testo_per_scacchiera,
    voce_dell_incontro,
)
from squadre import (
    TAVOLINO,
    annulla_il_ritiro_della_squadra,
    assegna_a_tavolino,
    e_il_riposo,
    fissa_i_numeri,
    giocati_e_previsti,
    incontri,
    incontri_della_squadra,
    incontro_della_partita,
    incontro_finito,
    nome_della_squadra,
    numero_della_scacchiera,
    partite_dell_incontro,
    posto_vuoto,
    punti_squadra,
    risultati_dell_arbitro,
    ritira_la_squadra,
    ritirate,
    scacchiere,
    schiera,
    squadra,
    squadre,
    squadre_ai_colori,
    squadre_fuori_classifica,
    squadre_senza_giocatori,
    testo_del_bye,
    testo_della_penalita,
    togli_il_tavolino,
    togli_la_squadra,
    valore_del_bye,
)
from utils import elo_intero_da_scrivere

_ = getattr(builtins, "_", lambda s: s)


class IncontriFrame:
    """I turni, gli incontri e le squadre di un torneo gia' iniziato."""

    # -----------------------------------------------------------------------
    # L'albero e l'area centrale
    # -----------------------------------------------------------------------

    def _ramo_del_turno_a_squadre(self, r_node, turno, data, filepath, players_dict):
        """Sotto un turno i suoi incontri, nell'ordine dei tavoli, e sotto
        ogni incontro le sue scacchiere. La squadra che riposa ha la sua voce,
        senza scacchiere."""
        dati = {**data, "players_dict": players_dict}
        for incontro in incontri(turno):
            voce = self.tree_ctrl.AppendItem(r_node, voce_dell_incontro(dati, turno, incontro))
            self.tree_ctrl.SetItemData(voce, {"action": "show_team_match", "filepath": filepath, "round": turno.get("round"), "team_match": incontro["id"]})
            for partita in partite_dell_incontro(turno, incontro):
                foglia = self.tree_ctrl.AppendItem(voce, col_segno_di_orologic(self._voce_della_scacchiera(dati, partita), filepath, partita))
                self.tree_ctrl.SetItemData(
                    foglia,
                    {"action": "activate_match", "filepath": filepath, "match": partita, "round": turno.get("round"), "board_num": numero_della_scacchiera(partita)},
                )

    @staticmethod
    def _voce_della_scacchiera(torneo, partita):
        """Una scacchiera nell'albero: i due giocatori, il Bianco per primo, e
        il risultato, oppure giorno, ora, sala e arbitro se e' programmata."""
        from stats import sala_e_arbitro_brevi
        from utils import format_date_locale

        bianco, nero = giocatori_di_una_scacchiera(torneo, partita)
        quando = partita.get("schedule_info")
        if partita.get("result") is None and partita.get("is_scheduled") and quando:
            sala, arbitro = sala_e_arbitro_brevi(quando)
            return _("Scacchiera {board}: {white} vs {black} ({date} {time}, sala {room}, arbitro {arbiter})").format(
                board=partita.get("board"), white=bianco, black=nero, date=format_date_locale(quando.get("date")), time=quando.get("time"), room=sala, arbiter=arbitro
            )
        testo = _("Scacchiera {}: {} vs {}").format(partita.get("board"), bianco, nero)
        return testo if partita.get("result") is None else f"{testo} [{partita['result']}]"

    def _incontro_della_voce(self, dati):
        """Il turno e l'incontro di una voce dell'albero, presi dal torneo
        aperto; None e None se la voce non e' sua, o l'incontro non c'e'
        piu'."""
        if not self.current_tournament or not self._e_il_torneo_aperto(dati.get("filepath")):
            return None, None
        turno = next((t for t in self.current_tournament.get("rounds", []) if t.get("round") == dati.get("round")), None)
        incontro = next((i for i in incontri(turno or {}) if i.get("id") == dati.get("team_match")), None)
        return (turno, incontro) if incontro else (None, None)

    def _incontro_sparito(self, dati, numero=None):
        """Vero, dopo il messaggio che lo dice, se la voce e' del torneo
        aperto ma l'incontro non c'e' piu': il file e' cambiato dopo che
        l'albero lo aveva letto, come per i turni della 10.19.44."""
        if not self._e_il_torneo_aperto(dati.get("filepath")):
            return False
        self._voce_che_non_c_e_piu(_("Incontro non trovato"), self._testo_dell_incontro_sparito(dati.get("round"), numero or dati.get("team_match")), {"action": "select_tournament", "filepath": self.active_filename})
        return True

    def _testo_dell_incontro_sparito(self, turno, numero):
        return _(
            "L'incontro {numero} del turno {round} non è più nel torneo {nome}: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo resta com'era, e l'albero mostra i suoi incontri aggiornati."
        ).format(numero=numero, round=turno, nome=self.current_tournament.get("name", ""), file=self.active_filename)

    def _squadra_sparita(self):
        """Lo stesso per la voce di una squadra."""
        self._voce_che_non_c_e_piu(
            _("Squadra non trovata"),
            _(
                "Questa squadra non è più nel torneo {nome}: forse il file {file} è cambiato dopo che l'albero lo aveva letto. Il torneo resta com'era, e l'albero mostra le sue squadre aggiornate."
            ).format(nome=self.current_tournament.get("name", ""), file=self.active_filename),
            {"action": "select_tournament", "filepath": self.active_filename},
        )

    def _dove_si_gioca(self, partita):
        """Il turno e l'incontro di una partita nel torneo aperto; None e
        None se non ci sono piu'."""
        turno = next((t for t in self.current_tournament.get("rounds", []) if t.get("round") == partita.get("round")), None)
        incontro = incontro_della_partita(turno, partita) if turno else None
        return (turno, incontro) if incontro else (None, None)

    def _dati_della_voce(self, turno, incontro):
        """I dati della voce di un incontro, per il cursore dell'albero."""
        return {"action": "show_team_match", "filepath": self.active_filename, "round": turno.get("round"), "team_match": incontro["id"]}

    def show_team_match_verbose(self, dati):
        """La scheda di un incontro: squadre, punteggio, scacchiere, e quello
        che si fa con INVIO e con CANC."""
        turno, incontro = self._incontro_della_voce(dati)
        if incontro is None:
            return
        torneo = self.current_tournament
        self.main_text.Clear()
        righe = [_("INCONTRO {numero} - TURNO {round}").format(numero=incontro["id"], round=turno.get("round")), voce_dell_incontro(torneo, turno, incontro)]
        if e_il_riposo(incontro):
            self.append_log("\n".join(righe))
            return
        punti = punti_squadra(torneo, turno, incontro)
        if squadre_fuori_classifica(torneo) & {incontro["white_team_id"], incontro["black_team_id"]}:
            righe.append(_("Non conta per la classifica: una squadra si è ritirata con meno della metà degli incontri giocati."))
        elif punti is not None:
            righe.append(_("Punti squadra: {prima} a {seconda}").format(prima=punti[0], seconda=punti[1]))
        if incontro.get("awarded_by_withdrawal"):
            righe.append(_("Assegnato a tavolino dal ritiro di una squadra."))
        elif incontro.get("awarded"):
            righe.append(_("Assegnato a tavolino dall'arbitro."))
        righe.append(_("Nelle scacchiere dispari ha il Bianco la squadra nominata per prima."))
        righe += [self._voce_della_scacchiera(torneo, partita) for partita in partite_dell_incontro(turno, incontro)]
        senza = squadre_senza_giocatori(torneo, turno, incontro)
        if senza:
            righe.append(_("Giocatori insufficienti, ne serve più della metà: {squadre}.").format(squadre=", ".join(nome_della_squadra(torneo, chi) for chi in senza)))
        motivo = self._perche_non_si_cambia(turno, incontro)
        if motivo:
            righe.append(motivo)
        if not torneo.get("concluded"):
            righe.append(_("INVIO apre le penalità.") if motivo else _("INVIO apre formazioni, tavolino e penalità."))
            if not motivo:
                righe.append(_("Per scrivere i risultati togli prima il tavolino, con CANC.") if incontro.get("awarded") else _("Il risultato si scrive su ogni scacchiera."))
        self.append_log("\n".join(righe))

    def show_board_standings_verbose(self):
        """La classifica individuale di ogni scacchiera."""
        self.main_text.Clear()
        self.append_log(testo_per_scacchiera(self.current_tournament))

    def _righe_dei_turni_a_squadre(self, torneo):
        """Le righe di REPORT TURNI DEL TORNEO: quanti incontri e quante
        scacchiere ha ogni turno, e quanti sono conclusi."""
        righe = []
        for turno in torneo.get("rounds", []):
            veri = [i for i in incontri(turno) if not e_il_riposo(i)]
            partite = turno.get("matches", [])
            righe.append(
                _("Turno {num}: incontri conclusi {finiti} di {quanti}, scacchiere {finite} di {tutte}").format(
                    num=numero_del_turno(torneo, turno.get("round")),
                    finiti=sum(incontro_finito(turno, i) for i in veri),
                    quanti=len(veri),
                    finite=sum(p.get("result") is not None for p in partite),
                    tutte=len(partite),
                )
            )
        return righe

    def _righe_della_scacchiera(self, partita, numero_turno):
        """La scheda di una scacchiera, al posto di quella di una partita: la
        riga in cima, l'incontro, chi gioca e per quale squadra, e perche' c'e'
        un forfait che l'arbitro non ha scritto."""
        torneo = self.current_tournament
        turno, incontro = self._dove_si_gioca(partita)
        if incontro is None:
            return [self._testo_dell_incontro_sparito(numero_turno, partita.get("team_match_id"))]
        righe = [
            _("DETTAGLIO PARTITA - TURNO {num}").format(num=numero_turno),
            voce_dell_incontro(torneo, turno, incontro),
            _("Scacchiera Numero: {board}").format(board=partita.get("board")),
        ]
        giocatori = torneo.get("players_dict", {})
        for frase, chi, la_squadra in zip(
            (_("Bianco: {name}, {team}"), _("Nero: {name}, {team}")), (partita.get("white_player_id"), partita.get("black_player_id")), squadre_ai_colori(incontro, partita), strict=True
        ):
            nome = nome_alla_scacchiera(torneo, chi)
            if chi in giocatori:
                nome += _(" (Elo: {elo}, Naz: {fed})").format(elo=elo_intero_da_scrivere(giocatori[chi].get("initial_elo")), fed=giocatori[chi].get("federation", "ITA"))
            righe.append(frase.format(name=nome, team=nome_della_squadra(torneo, la_squadra)))
        righe.append(_("Risultato Registrato: {res}").format(res=partita.get("result") or _("Non ancora disputata")))
        if posto_vuoto(partita):
            righe.append(_("Il forfait viene dal posto vuoto."))
            if not self._perche_non_si_cambia(turno, incontro):
                righe.append(_("Per far giocare qualcuno cambia la formazione, con INVIO sull'incontro."))
        elif partita.get("forfeit_by_award"):
            righe.append(_("Il forfait viene dall'incontro a tavolino."))
        elif partita.get("forfeit_by_withdrawal"):
            righe.append(_("Il forfait viene dal ritiro di una squadra."))
        return righe

    # -----------------------------------------------------------------------
    # INVIO su un incontro e su una squadra
    # -----------------------------------------------------------------------

    def _scelta(self, titolo, messaggio, voci):
        """Un elenco di voci, coppie di testo e valore, da cui sceglierne una.
        Restituisce il valore, o None se si annulla."""
        from utils import play_sound

        play_sound("apertura", self.current_tournament)
        dlg = wx.SingleChoiceDialog(self, messaggio, titolo, [testo for testo, _valore in voci])
        esito, indice = dlg.ShowModal(), dlg.GetSelection()
        dlg.Destroy()
        return voci[indice][1] if esito == wx.ID_OK and indice != wx.NOT_FOUND else None

    def _perche_non_si_cambia(self, turno, incontro):
        """Perche' le formazioni e il tavolino di un incontro sono fermi, o
        None: torneo concluso, turno seguente gia' abbinato, o in un girone
        una squadra ritirata."""
        torneo = self.current_tournament
        if torneo.get("concluded"):
            return _("Il torneo {name} è concluso, e i suoi incontri non si cambiano più.").format(name=torneo.get("name", ""))
        if not e_un_girone(torneo):
            if turno.get("round") != max(t.get("round", 0) for t in torneo["rounds"]):
                return _("Dopo il turno {round} è già stato abbinato il turno seguente, e i suoi incontri non si cambiano più. Per riaprirlo c'è la Time Machine, con CANC sulla voce del turno.").format(round=turno.get("round"))
            return None
        fuori = [nome_della_squadra(torneo, chi) for chi in (incontro["white_team_id"], incontro["black_team_id"]) if chi in ritirate(torneo)]
        if len(fuori) == 2:
            return _("{prima} e {seconda} sono ritirate, e i risultati dei loro incontri non si cambiano. Annulla prima i ritiri, con CANC sui loro nomi nel ramo squadre.").format(prima=fuori[0], seconda=fuori[1])
        if fuori:
            return _("{squadra} è ritirata, e i risultati dei suoi incontri non si cambiano. Annulla prima il ritiro, con CANC sul suo nome nel ramo squadre.").format(squadra=fuori[0])
        return None

    def on_incontro(self, dati):
        """INVIO su un incontro: le formazioni, il tavolino e le penalita'
        delle due squadre."""
        turno, incontro = self._incontro_della_voce(dati)
        if incontro is None:
            self._incontro_sparito(dati)
            return
        torneo = self.current_tournament
        if e_il_riposo(incontro):
            frase = _("{squadra} in questo turno riposa, e non c'è niente da registrare.").format(squadra=nome_della_squadra(torneo, incontro["white_team_id"]))
            if not any(valore_del_bye(torneo)):
                frase += " " + _("Il riposo non dà punti.")
            elif e_un_girone(torneo):
                frase += " " + _("Il riposo vale {valore}, quando il turno è completo.").format(valore=testo_del_bye(torneo))
            else:
                frase += " " + _("Il riposo vale {valore}.").format(valore=testo_del_bye(torneo))
            self._dialogo_informativo(_("Riposo"), frase)
            return
        if torneo.get("concluded"):
            self._valore_rifiutato(self._perche_non_si_cambia(turno, incontro))
            return
        prima, seconda = incontro["white_team_id"], incontro["black_team_id"]
        # Con una squadra ritirata restano soltanto le penalita', e il
        # messaggio sopra l'elenco dice perche'.
        motivo = self._perche_non_si_cambia(turno, incontro)
        voci = []
        if not motivo:
            voci = [(_("Formazione di {squadra}").format(squadra=nome_della_squadra(torneo, chi)), ("formazione", chi)) for chi in (prima, seconda)]
            voci.append((_("Incontro a tavolino"), ("tavolino", None)))
        voci += [(_("Penalità di {squadra}").format(squadra=nome_della_squadra(torneo, chi)), ("penalita", chi)) for chi in (prima, seconda)]
        scelta = self._scelta(_("Incontro {numero}, turno {round}").format(numero=incontro["id"], round=turno.get("round")), "\n".join([voce_dell_incontro(torneo, turno, incontro), *([motivo] if motivo else [])]), voci)
        if scelta is None:
            return
        azione, chi = scelta
        if azione == "penalita":
            self.on_penalita(chi, turno.get("round"), self._dati_della_voce(turno, incontro))
            return
        if azione == "formazione":
            self.on_formazione(turno, incontro, chi)
        else:
            self.on_tavolino(turno, incontro)

    def on_formazione(self, turno, incontro, team_id):
        """La finestra della formazione, e alla conferma la formazione in
        campo. Se una squadra resta con troppo pochi giocatori, propone
        l'incontro a tavolino."""
        from gui.dialogs.formazione_dialog import FormazioneDialog

        torneo = self.current_tournament
        dlg = FormazioneDialog(self, torneo, turno, incontro, team_id, self.settings)
        esito, nuova = dlg.ShowModal(), dlg.formazione_confermata
        cambiata = nuova != dlg.di_partenza
        dlg.Destroy()
        if esito != wx.ID_OK or nuova is None:
            return
        nome = nome_della_squadra(torneo, team_id)
        if not cambiata:
            self.set_status(_("Formazione di {squadra} lasciata com'era.").format(squadra=nome))
            return
        senza_prima = squadre_senza_giocatori(torneo, turno, incontro)
        completi = self._turni_completi()
        in_campo = _("Formazione di {squadra} in campo, e tavolino tolto.") if incontro.get("awarded") else _("Formazione di {squadra} in campo.")
        schiera(torneo, turno, incontro, team_id, nuova)
        self._dopo_un_cambio(completi, self._dati_della_voce(turno, incontro), in_campo.format(squadra=nome))
        self._proponi_il_tavolino(turno, incontro, senza_prima)

    def on_tavolino(self, turno, incontro):
        """L'incontro intero a tavolino, dopo una domanda che dice che cosa
        succede; oppure il tavolino tolto."""
        torneo = self.current_tournament
        prima, seconda = (nome_della_squadra(torneo, incontro[chi]) for chi in ("white_team_id", "black_team_id"))
        voci = [(_("Vince {squadra}").format(squadra=prima), TAVOLINO[0]), (_("Vince {squadra}").format(squadra=seconda), TAVOLINO[1]), (_("Perdono tutte e due"), TAVOLINO[2])]
        if incontro.get("awarded"):
            voci.append((_("Togli il tavolino"), "togli"))
        risultato = self._scelta(_("Incontro a tavolino"), voce_dell_incontro(torneo, turno, incontro), voci)
        if risultato == "togli":
            self._togli_il_tavolino(turno, incontro)
        elif risultato and self._si_o_no(_("Incontro a tavolino"), self._domanda_del_tavolino(turno, incontro, risultato)):
            self._assegna_a_tavolino(turno, incontro, risultato)

    def _domanda_del_tavolino(self, turno, incontro, risultato):
        """Che cosa succede assegnando un incontro a tavolino."""
        torneo = self.current_tournament
        nomi = [nome_della_squadra(torneo, incontro[chi]) for chi in ("white_team_id", "black_team_id")]
        tavoli = scacchiere(torneo)
        if risultato == TAVOLINO[2]:
            parti = [_("Vuoi dare perso a tavolino a tutte e due le squadre l'incontro {incontro}, 0 a 0 e senza punti squadra?").format(incontro=nome_dell_incontro(torneo, incontro))]
        else:
            vince, perde = nomi if risultato == TAVOLINO[0] else reversed(nomi)
            parti = [_("Vuoi assegnare a tavolino a {vince} l'incontro con {perde}? Vale la vittoria piena, {tavoli} a 0.").format(vince=vince, perde=perde, tavoli=tavoli)]
        risultati = risultati_dell_arbitro(turno, incontro)
        giocate = sum(p.get("result") in GIOCATE_SULLA_SCACCHIERA for p in partite_dell_incontro(turno, incontro))
        if risultati:
            parti.append(_("Scacchiere che hanno già un risultato: {count}. Restano come sono, ma non contano per il punteggio dell'incontro.").format(count=risultati))
        if giocate:
            parti.append(_("Partite giocate, che valgono per l'Elo: {count}.").format(count=giocate))
        parti.append(_("Si può togliere, con CANC sull'incontro."))
        parti.append(_("Il pulsante predefinito è No."))
        return "\n\n".join(parti)

    def _assegna_a_tavolino(self, turno, incontro, risultato):
        completi = self._turni_completi()
        assegna_a_tavolino(self.current_tournament, turno, incontro, risultato)
        self._dopo_un_cambio(completi, self._dati_della_voce(turno, incontro), voce_dell_incontro(self.current_tournament, turno, incontro), f"risultato_{risultato}")

    def _togli_il_tavolino(self, turno, incontro):
        completi = self._turni_completi()
        togli_il_tavolino(self.current_tournament, turno, incontro)
        self._dopo_un_cambio(completi, self._dati_della_voce(turno, incontro), _("Tavolino tolto: {incontro}").format(incontro=voce_dell_incontro(self.current_tournament, turno, incontro)), "cancellato")

    def _proponi_il_tavolino(self, turno, incontro, senza_prima):
        """Se per l'ultimo cambio una squadra non ha piu' della meta' dei
        giocatori, l'incontro non e' valido: propone la sconfitta a tavolino,
        e con No si gioca lo stesso (decisione di Gabriele del 22 dicembre
        2026). Non lo chiede di nuovo per una squadra che gia' prima non ci
        arrivava."""
        torneo = self.current_tournament
        senza = squadre_senza_giocatori(torneo, turno, incontro)
        if not set(senza) - set(senza_prima) or self._perche_non_si_cambia(turno, incontro):
            return
        prima = incontro["white_team_id"]
        risultato = TAVOLINO[2] if len(senza) == 2 else TAVOLINO[1] if senza[0] == prima else TAVOLINO[0]
        testo = _("Giocatori insufficienti: {squadre}. Per il regolamento FIDE (C.05, articolo 7.2) ne servono più della metà delle scacchiere, e chi non ci arriva è assente. Con No si gioca lo stesso.").format(
            squadre=", ".join(nome_della_squadra(torneo, chi) for chi in senza)
        )
        if self._si_o_no(_("Incontro non valido"), testo + "\n\n" + self._domanda_del_tavolino(turno, incontro, risultato)):
            self._assegna_a_tavolino(turno, incontro, risultato)

    def _squadre_gia_assenti(self, partita):
        """Le squadre che gia' prima di un risultato non hanno abbastanza
        giocatori."""
        return squadre_senza_giocatori(self.current_tournament, *self._dove_si_gioca(partita))

    def _dopo_un_forfait_a_squadre(self, partita, senza_prima):
        """Dopo un forfait su una scacchiera, al posto della domanda sul
        ritiro del giocatore: l'incontro e' ancora valido?"""
        self._proponi_il_tavolino(*self._dove_si_gioca(partita), senza_prima)

    def on_penalita(self, team_id, turno=None, bersaglio=None):
        """La finestra delle penalita' di una squadra."""
        from gui.dialogs.penalita_dialog import PenalitaDialog

        torneo = self.current_tournament
        la_squadra = squadra(torneo, team_id)
        dlg = PenalitaDialog(self, torneo, la_squadra, self.settings, turno)
        esito, penalita = dlg.ShowModal(), dlg.penalita_confermate
        dlg.Destroy()
        if esito != wx.ID_OK or penalita is None:
            return
        if penalita == (la_squadra.get("penalties") or []):
            self.set_status(_("Penalità di {squadra} lasciate com'erano.").format(squadra=la_squadra["name"]))
            return
        la_squadra["penalties"] = penalita
        if not penalita:
            del la_squadra["penalties"]
        self._dopo_un_cambio(self._turni_completi(), bersaglio or {"action": "show_team_detail", "filepath": self.active_filename, "team_id": team_id}, _("Penalità di {squadra}: {count}.").format(squadra=la_squadra["name"], count=len(penalita)))

    def _dopo_un_cambio(self, completi, bersaglio, stato, suono="conferma"):
        """Quello che segue ogni cambio degli incontri o delle squadre: i
        conti, il file, i dettagli dei turni completi, l'albero col cursore su
        bersaglio e il suo testo, la barra di stato e il suono; per ultimi i
        file dei turni riaperti. completi sono i turni completi di prima."""
        from tournament import aggiorna_dopo_le_squadre
        from utils import accoda_suono

        torneo = self.current_tournament
        aggiorna_dopo_le_squadre(torneo)
        salvato = self._save_state()
        self._scrivi_i_dettagli_a_squadre()
        self._tree_restore_target = bersaglio
        self.populate_tree()
        self._mostra_la_voce_delle_squadre(bersaglio)
        self.set_status(stato)
        accoda_suono(suono, torneo)
        if self._turni_completi() - completi:
            accoda_suono("conclusione_turno", torneo)
        self._dettagli_dei_turni_riaperti(completi, salvato)

    def _scrivi_i_dettagli_a_squadre(self):
        """I file dei dettagli dei turni completi: di tutti, perche' una
        penalita' o un ritiro cambiano anche i punti dei turni dopo."""
        from reports import aggiorna_i_dettagli_del_girone

        aggiorna_i_dettagli_del_girone(self.current_tournament)

    # -----------------------------------------------------------------------
    # La finestra del risultato
    # -----------------------------------------------------------------------

    def _posto_vuoto_spiegato(self, partita):
        """INVIO su una scacchiera a cui manca un giocatore: il forfait c'e'
        gia', e un messaggio dice come si cambia. Falso se ci sono tutti e
        due."""
        from utils import play_sound

        if not posto_vuoto(partita):
            return False
        torneo = self.current_tournament
        turno, incontro = self._dove_si_gioca(partita)
        bianca, nera = squadre_ai_colori(incontro, partita)
        senza = [nome_della_squadra(torneo, chi) for chi, giocatore in ((bianca, partita.get("white_player_id")), (nera, partita.get("black_player_id"))) if giocatore is None]
        play_sound("errore", torneo)
        frase = (
            _("Alla scacchiera {board} mancano tutti e due i giocatori, e il doppio forfait è già scritto.")
            if len(senza) == 2
            else _("Alla scacchiera {board} manca il giocatore di {squadra}, e il forfait è già scritto.")
        )
        consiglio = self._perche_non_si_cambia(turno, incontro) or _("Per far giocare qualcuno cambia la formazione, con INVIO sull'incontro.")
        self._dialogo_informativo(_("Posto vuoto"), frase.format(board=partita.get("board"), squadra=senza[0]) + " " + consiglio)
        return True

    def _incontro_chiuso(self, turno, partita):
        """Vero se il risultato di una scacchiera non si cambia da solo:
        incontro a tavolino, o in un girone una squadra ritirata."""
        incontro = incontro_della_partita(turno, partita)
        return bool(incontro.get("awarded")) or (e_un_girone(self.current_tournament) and bool({incontro["white_team_id"], incontro["black_team_id"]} & ritirate(self.current_tournament)))

    def _contesto_della_scacchiera(self, turno, partita):
        """La riga della finestra del risultato che dice di quale incontro e'
        la scacchiera, e con quale squadra gioca ognuno."""
        torneo = self.current_tournament
        incontro = incontro_della_partita(turno, partita)
        bianca, nera = squadre_ai_colori(incontro, partita)
        riga = _("Incontro {numero}, Bianco {white}, Nero {black}").format(numero=incontro["id"], white=nome_della_squadra(torneo, bianca), black=nome_della_squadra(torneo, nera))
        if not self._incontro_chiuso(turno, partita):
            return riga
        motivo = _("Incontro a tavolino") if incontro.get("awarded") and not incontro.get("awarded_by_withdrawal") else _("Squadra ritirata")
        return riga + "\n" + _("{motivo}: il risultato non si cambia, e si può solo salvare il PGN.").format(motivo=motivo)

    def _intestazioni_pgn_a_squadre(self, turno, partita):
        """Le intestazioni che il PGN di una scacchiera ha in piu'."""
        torneo = self.current_tournament
        bianca, nera = squadre_ai_colori(incontro_della_partita(turno, partita), partita)
        return {"Board": str(partita.get("board")), "WhiteTeam": nome_della_squadra(torneo, bianca), "BlackTeam": nome_della_squadra(torneo, nera)}

    def _nome_nuovo_nei_pgn(self, team_id):
        """Il nome di una squadra e' anche nei PGN delle sue partite, e nella
        raccolta: quando cambia si riscrivono. Un PGN che non si legge resta
        com'e'."""
        import io

        import chess.pgn

        from tournament import pgn_in_testo

        for turno, incontro in incontri_della_squadra(self.current_tournament, team_id):
            for partita in partite_dell_incontro(turno, incontro):
                partita_letta = chess.pgn.read_game(io.StringIO(partita.get("pgn") or ""))
                if partita_letta is not None:
                    for nome, valore in self._intestazioni_pgn_a_squadre(turno, partita).items():
                        partita_letta.headers[nome] = valore
                    partita["pgn"] = pgn_in_testo(partita_letta)

    def _stato_dopo_il_risultato(self, turno, partita, risultato):
        """La barra di stato dopo il risultato di una scacchiera: anche a che
        punto e' l'incontro."""
        incontro = incontro_della_partita(turno, partita)
        return _("Risultato registrato: {res}. {incontro}").format(res=risultato, incontro=voce_dell_incontro(self.current_tournament, turno, incontro))

    # -----------------------------------------------------------------------
    # Il ritiro di una squadra
    # -----------------------------------------------------------------------

    def _ritiro_della_squadra(self, team_id):
        """CANC su una squadra a torneo iniziato: il ritiro, dopo la sua
        domanda, o in un girone il suo annullamento."""
        if not e_un_girone(self.current_tournament):
            self._ritiro_dallo_svizzero(team_id)
        elif squadra(self.current_tournament, team_id).get("withdrawn"):
            self._annulla_il_ritiro_a_squadre(team_id)
        elif self._si_o_no(_("Ritiro dal torneo"), self._domanda_del_ritiro_a_squadre(team_id)):
            self._ritira_a_squadre(team_id)

    # -----------------------------------------------------------------------
    # Lo svizzero
    # -----------------------------------------------------------------------

    def _avvia_lo_svizzero_a_squadre(self):
        """L'avvio di uno svizzero a squadre: la finestra dei numeri, e alla
        conferma il colore iniziale, se e' a sorteggio, e il turno 1.
        Annullando, il torneo resta in preparazione."""
        from abbinamento_squadre import sorteggia_il_colore
        from gui.dialogs.numeri_squadre_dialog import NumeriSquadreDialog

        torneo = self.current_tournament
        dlg = NumeriSquadreDialog(self, torneo, self.settings)
        esito, numeri = dlg.ShowModal(), dlg.numeri_confermati
        dlg.Destroy()
        if esito != wx.ID_OK or not numeri:
            self.set_status(_("Avvio annullato: il torneo resta in preparazione."))
            return
        for ritirata in ritirate(torneo):
            togli_la_squadra(torneo, ritirata)
        fissa_i_numeri(torneo, numeri)
        sorteggia_il_colore(torneo)
        self._abbina_le_squadre(1, _("Torneo iniziato. Generati abbinamenti per il Turno 1."))

    def _abbina_le_squadre(self, numero, stato):
        """Il turno numero di uno svizzero a squadre, col motore di Tornello;
        se nessun abbinamento rispetta le regole, la composizione a mano."""
        from abbinamento_squadre import abbina_il_turno

        coppie = abbina_il_turno(self.current_tournament, numero)
        if coppie is None:
            self._proponi_abbinamento_manuale(numero)
        else:
            self._registra_nuovo_turno(coppie, numero, stato)

    @staticmethod
    def _domanda_della_composizione_a_squadre(numero):
        return _(
            "Nessun abbinamento del turno {turno} rispetta le regole dello svizzero a squadre: con le squadre rimaste, ogni combinazione ripeterebbe un incontro già giocato, o darebbe il bye a una squadra che ne ha già avuto uno o ha vinto a tavolino.\n\n"
            "In questo caso il regolamento FIDE (C.04.6, articolo 3.3.3) lascia la decisione all'arbitro capo. Puoi comporre a mano gli incontri del turno {turno}: con non più di 16 squadre in gioco Tornello propone le coppie da cui partire, e segnala sempre gli incontri ripetuti e i bye fuori regola, che restano avvertimenti e non divieti. Prima di registrare il turno viene creata una copia di sicurezza, e nell'albero il turno si chiamerà Turno {turno}, abbinamenti manuali.\n\n"
            "Vuoi comporre a mano il turno {turno}? Se rispondi No il torneo resta com'è."
        ).format(turno=numero)

    def _ritiro_dallo_svizzero(self, team_id):
        """CANC su una squadra di uno svizzero iniziato: dal turno dopo non si
        abbina piu'. Il suo incontro del turno in corso si finisce prima, o,
        se nessuno ha ancora giocato, si da' perso a tavolino insieme al
        ritiro. Il ritiro si annulla soltanto con la Time Machine, come per i
        giocatori."""
        from tournament import valuta_ritiro
        from utils import play_sound

        torneo = self.current_tournament
        nome = nome_della_squadra(torneo, team_id)
        if squadra(torneo, team_id).get("withdrawn"):
            play_sound("errore", torneo)
            self._dialogo_informativo(_("Squadra già ritirata"), _("{name} è già ritirata dal torneo. Il ritiro si annulla soltanto con la Time Machine, se la squadra era nel turno che si toglie.").format(name=nome))
            return
        turno = torneo["rounds"][-1]
        suo = next((i for i in incontri(turno) if team_id in (i.get("white_team_id"), i.get("black_team_id"))), None)
        aperto = suo is not None and not incontro_finito(turno, suo)
        if aperto and risultati_dell_arbitro(turno, suo):
            play_sound("errore", torneo)
            self._dialogo_informativo(
                _("Incontro ancora aperto"),
                _("{name} non ha finito il suo incontro del turno {round}. Registra prima i risultati che mancano, col forfait dove un giocatore non c'è, oppure assegna l'incontro a tavolino, con INVIO sull'incontro; poi ripeti CANC.").format(
                    name=nome, round=turno.get("round")
                ),
            )
            return
        esito, resterebbero, necessari, turni = valuta_ritiro(torneo, team_id)
        if esito == "bivio":
            self._bivio_torneo_non_proseguibile(self.active_filename, nome, resterebbero, necessari, turni)
            return
        parti = [_("Vuoi ritirare {name} dal torneo {tournament}? Dal prossimo turno non si abbina più, e i suoi risultati restano validi.").format(name=nome, tournament=torneo.get("name", _("Torneo Sconosciuto")))]
        if aperto:
            parti.append(_("Il suo incontro del turno {round} non è cominciato: insieme al ritiro lo perde a tavolino.").format(round=turno.get("round")))
        if esito == "avviso":
            parti.append(
                _(
                    "Resterebbero {resterebbero} squadre in gioco per i {turni} turni che mancano, e per non ripetere un incontro ne servirebbero almeno {necessari}: uno dei prossimi turni potrebbe non avere un abbinamento valido, e allora lo comporresti a mano."
                ).format(resterebbero=resterebbero, turni=turni, necessari=necessari)
            )
        parti.append(_("Il ritiro si annulla soltanto con la Time Machine."))
        parti.append(_("Il pulsante predefinito è No."))
        if not self._si_o_no(_("Ritiro dal torneo"), "\n\n".join(parti)):
            return
        completi = self._turni_completi()
        if aperto:
            assegna_a_tavolino(torneo, turno, suo, TAVOLINO[1] if suo["white_team_id"] == team_id else TAVOLINO[0])
        ritira_la_squadra(torneo, team_id)
        self._dopo_un_cambio(completi, {"action": "show_team_detail", "filepath": self.active_filename, "team_id": team_id}, _("{name} ritirata: dal prossimo turno non si abbina più.").format(name=nome), "ritiro_giocatore")

    def _che_cosa_perdono_le_squadre(self, nuovo):
        """Per la domanda della Time Machine di uno svizzero a squadre: le
        ritirate che tornano in gioco e le penalita' che se ne vanno coi loro
        turni. nuovo e' il torneo come sara' dopo; per gli altri tornei
        niente."""
        prima = squadre(self.current_tournament)
        dopo = {s["id"]: s for s in squadre(nuovo)}
        parti = []
        tornano = [s["name"] for s in prima if s.get("withdrawn") and not dopo.get(s["id"], s).get("withdrawn")]
        if tornano:
            parti.append(_("Tornano in gioco le squadre ritirate: {squadre}.").format(squadre=", ".join(tornano)))
        tolte = [f"{s['name']}: {testo_della_penalita(p)}" for s in prima for p in s.get("penalties") or [] if p not in (dopo.get(s["id"], s).get("penalties") or [])]
        if tolte:
            parti.append("\n".join([_("Spariscono le penalità date nei turni che si tolgono:"), *tolte]))
        return parti

    def _domanda_del_ritiro_a_squadre(self, team_id):
        """Che cosa succede ritirando una squadra da un girone, prima di farlo
        (C.05, articolo 6.6)."""
        torneo = self.current_tournament
        giocati, previsti = giocati_e_previsti(torneo, team_id)
        suoi = [(t, i) for t, i in incontri_della_squadra(torneo, team_id) if not incontro_finito(t, i)]
        cominciati = sum(risultati_dell_arbitro(t, i) > 0 for t, i in suoi)
        doppi = sum(bool(i.get("awarded_by_withdrawal")) for _t, i in incontri_della_squadra(torneo, team_id))
        a_meta = sum(any(p.get("forfeit_by_withdrawal") for p in partite_dell_incontro(t, i)) for t, i in incontri_della_squadra(torneo, team_id) if not i.get("awarded_by_withdrawal"))
        parti = [
            _("Vuoi ritirare {name} dal torneo {tournament}? Incontri giocati: {played} su {total}.").format(
                name=nome_della_squadra(torneo, team_id), tournament=torneo.get("name", _("Torneo Sconosciuto")), played=giocati, total=previsti
            ),
            _("È almeno la metà: i suoi risultati restano validi in classifica, e gli incontri a tavolino danno i punti alle avversarie.")
            if resta_in_classifica(giocati, previsti)
            else _("È meno della metà: esce dalla classifica, e i suoi incontri non danno punti a nessuna, nemmeno quelli già giocati, che restano validi per l'Elo."),
            _("Incontri ancora da giocare, che le avversarie vincono a tavolino: {count}.").format(count=len(suoi) - cominciati),
        ]
        if cominciati:
            parti.append(_("Incontri già cominciati, dove diventano forfait soltanto le scacchiere che mancano: {count}.").format(count=cominciati))
        if doppi:
            parti.append(_("Incontri con una squadra già ritirata, che perdono tutte e due: {count}.").format(count=doppi))
        if a_meta:
            parti.append(_("Incontri cominciati con una squadra già ritirata, dove le scacchiere che mancano le perdono tutte e due, e il risultato può cambiare: {count}.").format(count=a_meta))
        parti.append(_("Se è un errore, il ritiro si annulla con CANC sul suo nome, nel ramo squadre."))
        parti.append(_("Il pulsante predefinito è No."))
        return "\n\n".join(parti)

    def _ritira_a_squadre(self, team_id):
        torneo = self.current_tournament
        completi = self._turni_completi()
        chiusi = ritira_la_squadra(torneo, team_id)
        self._dopo_un_cambio(
            completi,
            {"action": "show_team_detail", "filepath": self.active_filename, "team_id": team_id},
            _("{name} ritirata. Incontri chiusi dal ritiro: {count}.").format(name=nome_della_squadra(torneo, team_id), count=chiusi),
            "ritiro_giocatore",
        )

    def _annulla_il_ritiro_a_squadre(self, team_id):
        torneo = self.current_tournament
        nome = nome_della_squadra(torneo, team_id)
        chiusi = sum(bool(i.get("awarded_by_withdrawal")) or any(p.get("forfeit_by_withdrawal") for p in partite_dell_incontro(t, i)) for t, i in incontri_della_squadra(torneo, team_id))
        parti = [
            _("{name} è ritirata dal torneo {tournament}. Vuoi annullare il ritiro?").format(name=nome, tournament=torneo.get("name", _("Torneo Sconosciuto"))),
            _(
                "Incontri chiusi dal ritiro: {count}. Tornano da giocare, tranne quelli con un'altra ritirata. I risultati che avevi registrato tu restano, e tutti i suoi incontri contano di nuovo in classifica."
            ).format(count=chiusi),
            _("Il pulsante predefinito è No."),
        ]
        if not self._si_o_no(_("Annulla ritiro"), "\n\n".join(parti)):
            return
        completi = self._turni_completi()
        annulla_il_ritiro_della_squadra(torneo, team_id)
        self._dopo_un_cambio(completi, {"action": "show_team_detail", "filepath": self.active_filename, "team_id": team_id}, _("Ritiro annullato: {name} è di nuovo nel torneo.").format(name=nome), "cancellato")

    # -----------------------------------------------------------------------
    # CANC e le domande che contano gli incontri
    # -----------------------------------------------------------------------

    def _canc_sull_incontro(self, dati):
        """CANC su un incontro: toglie il tavolino dato dall'arbitro, o, senza,
        i risultati delle sue scacchiere."""
        turno, incontro = self._incontro_della_voce(dati)
        if incontro is None and self._incontro_sparito(dati):
            return
        if incontro is None:
            self._canc_non_lavora_qui(_("L'incontro non è del torneo aperto: spostati prima sul suo torneo, nell'albero, poi ripeti l'operazione."), _("Torneo non aperto"))
            return
        torneo = self.current_tournament
        if e_il_riposo(incontro):
            self._canc_non_lavora_qui(_("Il riposo di {squadra} non è un risultato da togliere.").format(squadra=nome_della_squadra(torneo, incontro["white_team_id"])), _("Riposo"))
            return
        motivo = self._perche_non_si_cambia(turno, incontro)
        if motivo:
            self._canc_non_lavora_qui(motivo, _("Incontro non cambiato"))
            return
        quanti = risultati_dell_arbitro(turno, incontro)
        if incontro.get("awarded"):
            if self._si_o_no(_("Togli il tavolino"), "\n\n".join([_("Vuoi togliere il tavolino all'incontro {incontro}? Le scacchiere senza un risultato vero tornano da giocare.").format(incontro=nome_dell_incontro(torneo, incontro)), _("Il pulsante predefinito è No.")])):
                self._togli_il_tavolino(turno, incontro)
            return
        if not quanti:
            self._canc_non_lavora_qui(_("L'incontro non ha risultati da togliere."))
            return
        if self._si_o_no(
            _("Risultati dell'incontro"),
            "\n\n".join(
                [
                    _("Vuoi togliere i risultati dell'incontro {incontro}? Scacchiere: {count}. Tornano da giocare, con la loro programmazione e il loro PGN, e le formazioni restano.").format(incontro=nome_dell_incontro(torneo, incontro), count=quanti),
                    _("Il pulsante predefinito è No."),
                ]
            ),
        ):
            self._togli_i_risultati(turno, [incontro], self._dati_della_voce(turno, incontro))

    def _togli_i_risultati(self, turno, gli_incontri, bersaglio):
        """Toglie i tavolini dati dall'arbitro e i risultati delle scacchiere
        di questi incontri. Restano i forfait dei posti vuoti e quelli dei
        ritiri."""
        from tournament import cancella_risultato, motivo_per_tenere_il_risultato

        torneo = self.current_tournament
        completi = self._turni_completi()
        for incontro in gli_incontri:
            if incontro.get("awarded") and not incontro.get("awarded_by_withdrawal"):
                togli_il_tavolino(torneo, turno, incontro)
            for partita in partite_dell_incontro(turno, incontro):
                if motivo_per_tenere_il_risultato(torneo, turno.get("round"), partita) is None:
                    cancella_risultato(torneo, turno.get("round"), partita)
        self._dopo_un_cambio(completi, bersaglio, _("Risultati tolti dal turno {round}.").format(round=turno.get("round")), "cancellato")

    def _togli_i_risultati_del_turno_a_squadre(self, numero_turno):
        """CANC sul turno di un girone a squadre: i tavolini e i risultati di
        tutti i suoi incontri, dopo una domanda e una copia di sicurezza.
        Quelli con una squadra ritirata restano."""
        torneo = self.current_tournament
        turno = next(t for t in torneo["rounds"] if t.get("round") == numero_turno)
        veri = [i for i in incontri(turno) if not e_il_riposo(i)]
        fuori = ritirate(torneo)
        chiusi = [i for i in veri if fuori & {i["white_team_id"], i["black_team_id"]}]
        suoi = [i for i in veri if i not in chiusi and (i.get("awarded") or risultati_dell_arbitro(turno, i))]
        if not suoi:
            self._canc_non_lavora_qui(
                _("I risultati del turno {round} sono soltanto di incontri con una squadra ritirata, e CANC non li toglie.").format(round=numero_turno)
                if chiusi
                else _("Il turno {round} non ha risultati da togliere. Il calendario di un girone non si tocca: i suoi turni restano tutti.").format(round=numero_turno)
            )
            return
        parti = [
            _(
                "Vuoi togliere tutti i risultati del turno {round} del torneo {name}? Incontri: {incontri}, scacchiere con un risultato: {count}, incontri a tavolino: {tavolini}. Tornano da giocare, con le loro formazioni, la programmazione e il PGN, e i punti vengono ricalcolati. Gli altri turni restano come sono."
            ).format(
                round=numero_turno,
                name=torneo.get("name", _("Torneo Sconosciuto")),
                incontri=len(suoi),
                count=sum(risultati_dell_arbitro(turno, i) for i in suoi),
                tavolini=sum(bool(i.get("awarded")) for i in suoi),
            )
        ]
        if chiusi:
            parti.append(_("Restano gli incontri con una squadra ritirata: {count}.").format(count=len(chiusi)))
        parti += [_("Prima Tornello fa una copia di sicurezza."), _("Il pulsante predefinito è No.")]
        if self._si_o_no(_("Risultati del turno {round}").format(round=numero_turno), "\n\n".join(parti)) and self._copia_prima_di_togliere("pre_risultati_tolti"):
            self._togli_i_risultati(turno, suoi, {"action": "show_round_report", "filepath": self.active_filename, "round": numero_turno})
            self.show_single_round_report_verbose(numero_turno)

    def _perche_la_scacchiera_resta(self, motivo, partita, numero_turno):
        """Titolo e testo dei motivi che hanno soltanto le squadre, per CANC
        su una scacchiera; None per gli altri."""
        torneo = self.current_tournament
        turno = next(t for t in torneo["rounds"] if t.get("round") == numero_turno)
        incontro = incontro_della_partita(turno, partita)
        if motivo == "posto_vuoto":
            consiglio = self._perche_non_si_cambia(turno, incontro) or _("Per far giocare qualcuno cambia la formazione, con INVIO sull'incontro.")
            return _("Posto vuoto"), _("Il forfait della scacchiera {board} viene dal posto vuoto, e non si toglie da solo.").format(board=partita.get("board")) + " " + consiglio
        if motivo == "a_tavolino":
            return _("Incontro a tavolino"), _("L'incontro {incontro} è assegnato a tavolino. Togli prima il tavolino, con CANC sull'incontro.").format(incontro=nome_dell_incontro(torneo, incontro))
        if motivo == "squadra_ritirata":
            return _("Squadra ritirata"), self._perche_non_si_cambia(turno, incontro)
        return None

    def _righe_degli_incontri_che_mancano(self):
        """Le righe del messaggio di Finalizza quando in un girone mancano dei
        risultati: un incontro per riga, con le scacchiere da finire."""
        torneo = self.current_tournament
        mancano = [(t, i) for t in torneo.get("rounds", []) for i in incontri(t) if not incontro_finito(t, i)]
        righe = [
            _("Il torneo {name} non si può ancora finalizzare. Incontri da finire: {count}.").format(name=torneo.get("name", ""), count=len(mancano)),
            _("Una partita che non si gioca più si chiude con un forfait, con INVIO sulla scacchiera; un incontro intero si assegna a tavolino, con INVIO sull'incontro."),
        ]
        return righe + [_("Turno {round}, {incontro}").format(round=t.get("round"), incontro=voce_dell_incontro(torneo, t, i)) for t, i in mancano]

    def _domanda_del_ritorno_a_squadre(self):
        """La domanda di Ctrl+Z in un girone a squadre: che cosa sparisce e
        che cosa resta."""
        torneo = self.current_tournament
        turni = torneo.get("rounds", [])
        suoi = [(t, i) for t in turni for i in incontri(t)]
        parti = [
            _(
                "Vuoi riportare il torneo {name} alla preparazione? In un girone i turni nascono tutti insieme, e non se ne toglie uno solo. Spariscono il calendario, i numeri del sorteggio, le formazioni e tutti i risultati, con le programmazioni e i PGN delle partite. Scacchiere con un risultato: {count}. Incontri a tavolino: {tavolini}. Penalità: {penalita}. Partite con il PGN: {pgn}."
            ).format(
                name=torneo.get("name", _("Torneo Sconosciuto")),
                count=sum(risultati_dell_arbitro(t, i) for t, i in suoi),
                tavolini=sum(bool(i.get("awarded")) and not i.get("awarded_by_withdrawal") for _t, i in suoi),
                penalita=sum(len(s.get("penalties") or []) for s in squadre(torneo)),
                pgn=sum(bool(p.get("pgn")) for t in turni for p in t.get("matches", [])),
            ),
            _("Le squadre restano, comprese quelle ritirate: potrai cambiarle, e sorteggiare di nuovo."),
            _("Per correggere un risultato c'è invece CANC sulla sua partita, in qualunque turno."),
            _("Prima Tornello fa una copia di sicurezza."),
            _("Il pulsante predefinito è No."),
        ]
        return "\n\n".join(parti)
