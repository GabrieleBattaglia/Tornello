"""La composizione manuale di un turno a squadre (issue 92, tappa 14).

Sono le regole della finestra ManualPairingDialog quando a incontrarsi sono le
squadre: gli stessi nomi di turno_manuale.py, che resta quello dei giocatori.
Quando nessun abbinamento rispetta il C.04.6 decide l'arbitro capo, articolo
3.3.3.

Le differenze vengono dal regolamento. Gli avvertimenti sono due soli,
l'incontro ripetuto e il bye a chi non ne ha piu' diritto: a squadre le regole
dei tre colori di differenza e del terzo colore di fila non valgono mai
(C.04.6, articolo 0). I colori suggeriti sono quelli del motore,
svizzero_squadre.py, e sono quelli della prima scacchiera.

Le regole si preparano una volta sola, all'apertura della finestra, che non
cambia il torneo.
"""

from abbinamento_squadre import colore_iniziale, squadre_per_il_motore
from squadre import conti, impostazioni, nome_della_squadra, numero, primario_a_punti_partita
from svizzero_squadre import BIANCO, TIPO_A, colori_della_coppia, ordine_del_tavolo, preferenza
from turno_manuale import MASSIMO_PER_LA_PROPOSTA, Avvertimento, abbinamento_meno_costoso


class RegoleDelleSquadre:
    """Le regole per un torneo e per il turno da comporre. Le coppie sono
    coppie di identificativi, la squadra col Bianco in prima scacchiera e
    l'altra, o None per il riposo."""

    def __init__(self, torneo, turno):
        self.torneo = torneo
        self.turno = turno
        self.squadre = squadre_per_il_motore(torneo)
        self.storie = {chi: conto.storia for chi, conto in conti(torneo).items()}
        self.tipo = impostazioni(torneo)["color_preference"]
        self.ultimo_turno = turno >= int(torneo.get("total_rounds") or 0)
        self.attive = sorted(self.squadre, key=lambda chi: (-self.squadre[chi].primario, -self.squadre[chi].secondario, self.squadre[chi].numero))

    # Chi si abbina.

    def giocatori_da_abbinare(self, coppie):
        """Le squadre in gioco che non hanno ancora una coppia, dalla prima
        in classifica."""
        in_coppia = {chi for coppia in coppie for chi in coppia}
        return [chi for chi in self.attive if chi not in in_coppia]

    def avversari_possibili(self, coppie, scelta):
        """Le altre ancora da abbinare e, in fondo, None, il riposo, quando le
        squadre sono dispari e nessuna ce l'ha ancora."""
        avversarie = [chi for chi in self.giocatori_da_abbinare(coppie) if chi != scelta]
        if len(self.attive) % 2 and not any(nera is None for _bianca, nera in coppie):
            avversarie.append(None)
        return avversarie

    # I colori.

    def colore_suggerito(self, una, altra):
        """La coppia coi colori che darebbe il motore."""
        if altra is None:
            return una, None
        bianca, _nera = colori_della_coppia(self.squadre[una], self.squadre[altra], colore_iniziale(self.torneo), self.tipo, self.ultimo_turno)
        return (una, altra) if bianca is self.squadre[una] else (altra, una)

    def _scontente(self, bianca, nera):
        """Quante delle due non hanno il colore che preferiscono."""
        volute = (preferenza(self.squadre[chi], self.tipo, self.ultimo_turno)[0] for chi in (bianca, nera))
        return sum(voluto is not None and (voluto == BIANCO) != (posto == 0) for posto, voluto in enumerate(volute))

    # Gli avvertimenti.

    def avvertimenti_coppia(self, bianca, nera=None):
        """Gli avvertimenti di una coppia, o del bye se nera e' None, nella
        forma di turno_manuale."""
        if nera is None:
            if self.squadre[bianca].bye:
                return []
            vittoria = impostazioni(self.torneo)["win_points"]
            turni = [v.turno for v in self.storie[bianca] if v.avversario is None or (not v.giocato and v.punti_squadra == vittoria)]
            return [Avvertimento("bye_vietato", bianca, turni)]
        turni = [v.turno for v in self.storie[bianca] if v.giocato and v.avversario == nera]
        return [Avvertimento("ripetuta", None, turni)] if turni else []

    def _descritti(self, bianca, nera):
        frasi = []
        for tipo, chi, turni in self.avvertimenti_coppia(bianca, nera):
            elenco = ", ".join(str(t) for t in turni)
            if tipo == "ripetuta":
                frasi.append((_("già incontrate al turno {turno}") if len(turni) == 1 else _("già incontrate ai turni {turno}")).format(turno=elenco))
            else:
                frase = (
                    _("{nome} ha già avuto un bye o una vittoria a tavolino, al turno {turno}")
                    if len(turni) == 1
                    else _("{nome} ha già avuto un bye o una vittoria a tavolino, ai turni {turni}")
                )
                frasi.append(frase.format(nome=self.nome_del_giocatore(chi), turno=elenco, turni=elenco))
        return frasi

    def numero_avvertimenti(self, coppie):
        return sum(len(self.avvertimenti_coppia(bianca, nera)) for bianca, nera in coppie)

    # Le voci delle liste.

    def nome_del_giocatore(self, chi):
        return nome_della_squadra(self.torneo, chi)

    def _punti(self, chi):
        """Il punteggio primario, che decide gli abbinamenti, col suo
        nome."""
        frase = _("{punti} in punti partita") if primario_a_punti_partita(self.torneo) else _("{punti} in punti squadra")
        return frase.format(punti=numero(self.squadre[chi].primario))

    def voce_giocatore(self, chi):
        """Una squadra da abbinare: nome, punti, colori degli incontri giocati
        e preferenza."""
        la_squadra = self.squadre[chi]
        lettere = {BIANCO: _("B")}
        colori = " ".join(lettere.get(c, _("N")) for c in la_squadra.colori) or _("nessuno")
        testo = _("{nome}, {punti}, colori {colori}").format(nome=self.nome_del_giocatore(chi), punti=self._punti(chi), colori=colori)
        colore, forte = preferenza(la_squadra, self.tipo, self.ultimo_turno)
        if colore is None:
            return testo
        lettera = lettere.get(colore, _("N"))
        # Il tipo A ha una preferenza sola, e non dice quanto e' forte.
        if self.tipo == TIPO_A:
            return testo + _(", preferenza {colore}").format(colore=lettera)
        return testo + _(", preferenza {colore} {forza}").format(colore=lettera, forza=_("forte") if forte else _("lieve"))

    def voce_avversario(self, scelta, avversaria):
        """Un'avversaria possibile, con chi avrebbe il Bianco e gli
        avvertimenti della coppia; con None il riposo."""
        if avversaria is None:
            return ", ".join([_("Riposo (bye)"), *self._descritti(scelta, None)])
        bianca, nera = self.colore_suggerito(scelta, avversaria)
        testo = _("{nome}, {punti}, bianco a {bianco}").format(nome=self.nome_del_giocatore(avversaria), punti=self._punti(avversaria), bianco=self.nome_del_giocatore(bianca))
        return ", ".join([testo, *self._descritti(bianca, nera)])

    def _la_coppia(self, bianca, nera):
        if nera is None:
            return _("riposo di {nome}").format(nome=self.nome_del_giocatore(bianca))
        return _("{bianco} contro {nero}").format(bianco=self.nome_del_giocatore(bianca), nero=self.nome_del_giocatore(nera))

    def voce_coppia(self, posto, bianca, nera):
        if nera is None:
            testo = _("Incontro {numero}: {coppia}").format(numero=posto, coppia=self._la_coppia(bianca, nera))
        else:
            testo = _("Incontro {numero}: {bianco} ({b}) contro {nero} ({n})").format(
                numero=posto, bianco=self.nome_del_giocatore(bianca), b=_("B"), nero=self.nome_del_giocatore(nera), n=_("N")
            )
        return ", ".join([testo, *self._descritti(bianca, nera)])

    # Il turno.

    def ordina_coppie(self, coppie):
        """L'ordine dei tavoli, lo stesso del motore; il riposo in fondo."""

        def chiave(coppia):
            bianca, nera = coppia
            if nera is None or bianca is None:
                return (1,)
            return 0, *ordine_del_tavolo(self.squadre[bianca], self.squadre[nera])

        return sorted(coppie, key=chiave)

    def valida_turno_manuale(self, coppie):
        """Gli errori, che impediscono di registrare il turno, e gli
        avvertimenti, uno per incontro."""
        presenze = [chi for coppia in coppie for chi in coppia if chi is not None]
        errori = [_("{nome} non ha ancora una coppia.").format(nome=self.nome_del_giocatore(chi)) for chi in self.attive if chi not in presenze]
        errori += [_("{nome} compare in più di una coppia.").format(nome=self.nome_del_giocatore(chi)) for chi in self.attive if presenze.count(chi) > 1]
        errori += [_("{nome} non è fra le squadre da abbinare.").format(nome=self.nome_del_giocatore(chi)) for chi in dict.fromkeys(presenze) if chi not in self.squadre]
        riposi, atteso = sum(nera is None for _bianca, nera in coppie), len(self.attive) % 2
        if riposi != atteso:
            frase = (
                _("Squadre in gioco {attive}, un numero dispari: ne riposa una sola, e le coppie hanno {bye} bye.")
                if atteso
                else _("Squadre in gioco {attive}, un numero pari: non ne riposa nessuna, e le coppie hanno {bye} bye.")
            )
            errori.append(frase.format(attive=len(self.attive), bye=riposi))
        if errori:
            return errori, []
        avvertimenti = []
        for posto, (bianca, nera) in enumerate(self.ordina_coppie(coppie), 1):
            suoi = self._descritti(bianca, nera)
            if suoi:
                avvertimenti.append(_("Incontro {numero}, {coppia}: {avvertimenti}.").format(numero=posto, coppia=self._la_coppia(bianca, nera), avvertimenti=", ".join(suoi)))
        return errori, avvertimenti

    def proposta_abbinamento(self):
        """Le coppie da cui parte l'arbitro, le meno costose: prima meno
        incontri ripetuti, poi meno bye a chi non ne ha diritto, poi meno
        differenza di punteggio, e infine meno preferenze di colore non
        accontentate, che a squadre contano poco. None con troppe squadre."""
        if len(self.attive) > MASSIMO_PER_LA_PROPOSTA:
            return None

        def costo(una, altra):
            bianca, nera = coppia = self.colore_suggerito(una, altra)
            avvertimenti = self.avvertimenti_coppia(bianca, nera)
            ripetuti = sum(len(a.dettaglio) for a in avvertimenti if a.tipo == "ripetuta")
            vietati = sum(a.tipo == "bye_vietato" for a in avvertimenti)
            punti = self.squadre[bianca].primario
            minimo = min(s.primario for s in self.squadre.values())
            differenza = punti - minimo if nera is None else abs(punti - self.squadre[nera].primario)
            return (ripetuti, vietati, round(differenza * 100), 0 if nera is None else self._scontente(bianca, nera)), coppia

        return self.ordina_coppie(abbinamento_meno_costoso(self.attive, costo))

    # Le righe della finestra.

    def righe_della_situazione(self, coppie, turno):
        """Le righe del campo Situazione, ognuna entro i 40 caratteri."""
        incontri = sum(nera is not None for _bianca, nera in coppie)
        righe = [
            _("Turno {turno} di {totale}, a mano").format(turno=turno, totale=self.torneo.get("total_rounds", turno)),
            _("Squadre {attive}, da abbinare {resto}").format(attive=len(self.attive), resto=len(self.giocatori_da_abbinare(coppie))),
            _("Incontri {incontri}, bye {bye} di {atteso}").format(incontri=incontri, bye=len(coppie) - incontri, atteso=len(self.attive) % 2),
            _("Avvertimenti {numero}").format(numero=self.numero_avvertimenti(coppie)),
        ]
        if len(self.attive) > MASSIMO_PER_LA_PROPOSTA:
            righe.append(_("Proposta solo fino a {numero} squadre").format(numero=MASSIMO_PER_LA_PROPOSTA))
        return righe

    def righe_della_conferma(self, coppie, turno):
        """Il riepilogo prima di registrare il turno."""
        _errori, avvertimenti = self.valida_turno_manuale(coppie)
        incontri = sum(nera is not None for _bianca, nera in coppie)
        return [
            _("Registrare il turno {turno} composto a mano? Incontri: {incontri}.").format(turno=turno, incontri=incontri),
            _("Avvertimenti: {numero}.").format(numero=self.numero_avvertimenti(coppie)) if avvertimenti else _("Nessun avvertimento."),
            *avvertimenti,
            _("Prima di registrare il turno Tornello fa una copia di sicurezza del torneo. Il pulsante predefinito è No."),
        ]
