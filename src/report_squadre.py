"""I testi dei tornei a squadre: classifica, turni, dettagli e tabellone
(issue 92, seconda parte).

Sono quelli che nei tornei individuali scrivono reports.py e tabellone.py,
che da li' rimandano qui: i nomi dei file, il piede e la testata restano gli
stessi. Le righe stanno in blocchi di 40 caratteri, per la barra braille.
"""

from collections import Counter

from gironi import (
    ANDATA_E_RITORNO,
    GIOCATE_SULLA_SCACCHIERA,
    andata_o_ritorno,
    e_un_girone,
    nome_della_tipologia,
    numeri_completi,
    tipologia,
    turno_completo,
)
from squadre import (
    chiavi_delle_impostazioni,
    classifica_delle_squadre,
    classifica_per_scacchiera,
    conti,
    e_il_riposo,
    etichetta,
    giocatori_della_squadra,
    impostazioni,
    incontri,
    incontro_della_partita,
    incontro_finito,
    nessun_risultato,
    nome_del_giocatore,
    nome_della_squadra,
    numero,
    numero_della_scacchiera,
    partite_dell_incontro,
    partite_fuori_classifica,
    posto_vuoto,
    primario_a_punti_partita,
    punti_partita,
    punti_squadra,
    rating_della_squadra,
    squadre,
    squadre_ai_colori,
    squadre_fuori_classifica,
    testo_del_bye,
    testo_della_penalita,
    valore_del_bye,
)
from utils import elo_da_scrivere, elo_intero_da_scrivere, format_date_locale
from version import VERSIONE

# Le celle del nome di una squadra, e di un giocatore, nelle tabelle.
CELLE_DEL_NOME = 24
CELLE_DEL_GIOCATORE = 26

# Il tabellone: le celle del numero e del nome, quelle di una colonna, e
# quante avversarie stanno in una riga di 40 celle.
CELLE_DEL_TABELLONE = 16
CELLE_DI_UNA_CASELLA = 6
CASELLE_PER_BLOCCO = 4

PIEDE = f"\n\nTornello ({VERSIONE})\n"


# ---------------------------------------------------------------------------
# Le frasi di un incontro e di una scacchiera, uguali nell'albero e nei report
# ---------------------------------------------------------------------------


def nome_dell_incontro(torneo, incontro):
    """Le due squadre, prima quella col Bianco in prima scacchiera."""
    return f"{nome_della_squadra(torneo, incontro['white_team_id'])} - {nome_della_squadra(torneo, incontro['black_team_id'])}"


def punteggio_dell_incontro(torneo, turno, incontro):
    """I punti partita di un incontro, dalla parte della squadra nominata per
    prima: 2.5 a 1.5; se non e' finito, anche quante scacchiere lo sono."""
    prima, seconda = punti_partita(torneo, turno, incontro)
    punti = _("{prima} a {seconda}").format(prima=numero(prima), seconda=numero(seconda))
    if incontro.get("awarded"):
        return _("{punti}, a tavolino").format(punti=punti)
    if incontro_finito(turno, incontro):
        return punti
    partite = partite_dell_incontro(turno, incontro)
    finite = sum(p.get("result") is not None for p in partite)
    if not finite:
        return _("da giocare")
    return _("{punti}, scacchiere {finite} di {tutte}").format(punti=punti, finite=finite, tutte=len(partite))


def voce_dell_incontro(torneo, turno, incontro):
    """Un incontro in una riga, come si legge nell'albero e nel resoconto."""
    if e_il_riposo(incontro):
        return _("Riposa {squadra}").format(squadra=nome_della_squadra(torneo, incontro["white_team_id"]))
    return _("Incontro {numero}: {squadre}, {punteggio}").format(numero=incontro["id"], squadre=nome_dell_incontro(torneo, incontro), punteggio=punteggio_dell_incontro(torneo, turno, incontro))


def riga_dell_incontro(torneo, turno, incontro):
    """voce_dell_incontro con i punti squadra, quando ci sono: per i
    report."""
    voce = voce_dell_incontro(torneo, turno, incontro)
    if squadre_fuori_classifica(torneo) & {incontro.get("white_team_id"), incontro.get("black_team_id")}:
        return _("{voce}, non conta per la classifica").format(voce=voce)
    if e_il_riposo(incontro):
        squadra, partita = valore_del_bye(torneo)
        # Il riposo di un girone vale a turno completo.
        if e_un_girone(torneo) and not turno_completo(turno):
            return voce
        return _("{voce}: punti squadra {squadra}, punti partita {partita}").format(voce=voce, squadra=squadra, partita=numero(partita))
    punti = punti_squadra(torneo, turno, incontro)
    if punti is None:
        return voce
    return _("{voce}, punti squadra {prima} a {seconda}").format(voce=voce, prima=punti[0], seconda=punti[1])


def nome_alla_scacchiera(torneo, player_id):
    """Il nome di chi gioca, o posto vuoto."""
    giocatore = (torneo.get("players_dict") or {p["id"]: p for p in torneo.get("players", [])}).get(player_id)
    return nome_del_giocatore(giocatore) if giocatore else _("posto vuoto")


def giocatori_di_una_scacchiera(torneo, partita):
    """I due nomi, il Bianco e il Nero."""
    return nome_alla_scacchiera(torneo, partita.get("white_player_id")), nome_alla_scacchiera(torneo, partita.get("black_player_id"))


# ---------------------------------------------------------------------------
# La classifica
# ---------------------------------------------------------------------------


def testo_della_classifica(torneo, final=False, players_db=None, con_tabellone=False):
    """La classifica delle squadre, quella che get_standings_text da' per i
    giocatori. Finche' non c'e' un risultato e' l'elenco delle squadre, coi
    loro giocatori. con_tabellone, per il file, ci mette in coda la classifica
    per scacchiera e, in un girone, il tabellone."""
    if not squadre(torneo):
        return _("Attenzione: Nessuna squadra per generare la classifica.")
    righe = _testata(torneo)
    if torneo.get("concluded"):
        final = True
    # Una penalita' data prima del primo risultato si legge nella classifica.
    iniziale = nessun_risultato(torneo) and not final and not _penalita(torneo)
    if iniziale:
        righe += _elenco_iniziale(torneo)
    else:
        righe += [_stato(torneo, final), *_tabella_delle_squadre(torneo), *_note_della_classifica(torneo)]
    if con_tabellone and torneo.get("rounds"):
        if not iniziale:
            righe += ["", *righe_per_scacchiera(torneo, players_db)]
        if e_un_girone(torneo):
            righe += ["", *righe_del_tabellone(torneo), *righe_delle_statistiche(torneo)]
    return "\n".join(righe) + "\n" + PIEDE


def _testata(torneo):
    """Le righe in cima alla classifica: quelle di ogni torneo, e poi le
    regole delle squadre."""
    from criteri_a_squadre import get_criterion_display_name
    from reports import criteri_di_spareggio, data_del_report, testata_della_classifica

    girone = e_un_girone(torneo)
    valori = impostazioni(torneo)
    return [
        *testata_della_classifica(torneo).splitlines(),
        _("Sistema di Abbinamento: {tipologia} a squadre, con le tabelle di Berger").format(tipologia=nome_della_tipologia(tipologia(torneo)))
        if girone
        else _("Sistema di Abbinamento: svizzero a squadre, con il motore di Tornello"),
        *(etichetta(chiave, valori) for chiave in chiavi_delle_impostazioni(girone)),
        _("Valore del BYE: {}").format(testo_del_bye(torneo)),
        _("Criteri di Spareggio: {tiebreaks}\n").format(tiebreaks="; ".join(get_criterion_display_name(c["key"], c["modifiers"]) for c in criteri_di_spareggio(torneo)) or _("nessuno")).rstrip("\n"),
        data_del_report().rstrip("\n"),
    ]


def _stato(torneo, final):
    """La riga che dice a che punto e' la classifica."""
    if final:
        return _("CLASSIFICA FINALE")
    corrente = torneo.get("current_round") or 1
    turno = next((t for t in torneo["rounds"] if t.get("round") == corrente), None)
    frase = _("Classifica Parziale - Dopo Turno {round_num}") if turno and turno_completo(turno) else _("Classifica Parziale - Durante Turno {round_num}")
    return frase.format(round_num=corrente)


def _elenco_iniziale(torneo):
    """Le squadre prima del turno 1, ognuna coi suoi giocatori in ordine di
    scacchiera. I numeri ci sono quando valgono: col calendario o col turno
    1, e in uno svizzero in preparazione se l'arbitro li ha gia' dati."""
    righe = [_("Elenco Iniziale delle Squadre (Prima del Turno 1)"), _("Num Squadra                  [ Elo] Gioc")]
    numeri = {s["id"]: s.get("draw_number") for s in squadre(torneo)}
    if not torneo.get("rounds") and (e_un_girone(torneo) or not numeri_completi(numeri)):
        numeri = {}
    for la_squadra in sorted(squadre(torneo), key=lambda s: numeri.get(s["id"]) or 0):
        giocatori = giocatori_della_squadra(torneo, la_squadra)
        righe.append(f"{numeri.get(la_squadra['id']) or '':>3} {_nome_ed_elo(torneo, la_squadra)} {len(giocatori):>4}{_nome_intero(la_squadra)}")
        if la_squadra.get("captain"):
            righe.append("    " + _("Capitano: {nome}").format(nome=la_squadra["captain"]))
        righe += [f"    {posto:>2}. {nome_del_giocatore(g)} ({elo_intero_da_scrivere(g.get('initial_elo'))})" for posto, g in enumerate(giocatori, 1)]
    return righe


def _nome_ed_elo(torneo, la_squadra):
    media = rating_della_squadra(torneo, la_squadra) or "?"
    return f"{la_squadra['name'][:CELLE_DEL_NOME]:<{CELLE_DEL_NOME}} [{media:>4}]"


def _nome_intero(la_squadra):
    """Il nome di una squadra in fondo alla sua riga, se all'inizio era
    tagliato: due squadre dello stesso circolo possono cambiare soltanto
    alla fine."""
    return f" {la_squadra['name']}" if len(la_squadra["name"]) > CELLE_DEL_NOME else ""


def _tabella_delle_squadre(torneo):
    """L'intestazione e una riga per squadra: posizione, numero, nome e media
    Elo nelle prime 40 celle, poi i due punteggi, prima il primario, e gli
    spareggi, ognuno largo quanto serve. Il punteggio secondario, MPvGP, ha
    gia' la sua colonna."""
    classifica = classifica_delle_squadre(torneo)
    # La prima cella di ogni colonna e' sempre uno spazio: due numeri non si
    # toccano mai, nemmeno quando uno e' piu' lungo della colonna.
    colonne = [(_("PSq"), 5, lambda r: numero(r.punti_squadra)), (_("PPar"), 6, lambda r: numero(r.punti_partita))]
    if primario_a_punti_partita(torneo):
        colonne.reverse()
    for sigla in classifica[0].valori if torneo.get("rounds") else ():
        if not sigla.startswith("MPvGP"):
            scritti = [_valore_scritto(riga.valori.get(sigla)) for riga in classifica]
            colonne.append((sigla, max(map(len, [sigla, *scritti])) + 1, lambda r, sigla=sigla: _valore_scritto(r.valori.get(sigla))))
    righe = [_("Pos Num Squadra                  [ Elo]") + " " + "".join(f" {titolo:>{celle - 1}}" for titolo, celle, _valore in colonne)]
    for riga in classifica:
        s = riga.squadra
        posizione = _("RIT") if riga.posizione == "RIT" else riga.posizione
        testo = f"{posizione:>3} {s.get('draw_number') or '':>3} {_nome_ed_elo(torneo, s)} "
        testo += "".join(f" {valore(riga):>{celle - 1}}" for _titolo, celle, valore in colonne)
        if s.get("withdrawn"):
            testo += f" [{_('RITIRATA')}]"
        righe.append(testo + _nome_intero(s))
    return righe


def _penalita(torneo, turni=None):
    """Le penalita' delle squadre, una per riga; turni dice di quali."""
    return [f"{s['name']}: {testo_della_penalita(p)}" for s in squadre(torneo) for p in s.get("penalties") or [] if turni is None or (p.get("round") or 0) in turni]


def _valore_scritto(valore):
    """Il valore di uno spareggio con al massimo due decimali, e senza quelli
    che sono zero; n.d. se manca."""
    if valore is None:
        return _("n.d.")
    return f"{valore:.2f}".rstrip("0").rstrip(".")


def _note_della_classifica(torneo):
    """Sotto la tabella: le penalita', e in un girone le squadre fuori
    classifica."""
    penalita = _penalita(torneo)
    righe = ["", _("Penalità"), *penalita] if penalita else []
    fuori = squadre_fuori_classifica(torneo)
    if fuori:
        nomi = ", ".join(s["name"] for s in squadre(torneo) if s["id"] in fuori)
        righe += [
            "",
            _(
                "Squadre ritirate fuori classifica, con meno della metà degli incontri giocati: {squadre}. Gli incontri con loro non danno punti e non entrano negli spareggi; le partite giocate valgono per l'Elo."
            ).format(squadre=nomi),
        ]
    return righe


def righe_per_scacchiera(torneo, players_db=None):
    """La classifica individuale di ogni scacchiera, dalla migliore
    percentuale. Performance e variazione Elo di un torneo concluso sono
    quelle salvate dalla finalizzazione."""
    from reports import aggiorna_i_numeri_in_corso
    from stats import calculate_performance_rating

    illeggibile = not torneo.get("concluded") and aggiorna_i_numeri_in_corso(torneo, players_db)

    senza_valore = partite_fuori_classifica(torneo)

    def performance(giocatore):
        """Nemmeno qui contano le partite con una squadra fuori
        classifica."""
        storia = giocatore.get("results_history") or []
        valide = [v for v in storia if (giocatore["id"], v.get("round")) not in senza_valore]
        if not any(v.get("result") in GIOCATE_SULLA_SCACCHIERA for v in valide):
            return None
        if len(valide) == len(storia):
            return giocatore.get("performance_rating")
        return calculate_performance_rating({**giocatore, "results_history": valide}, {p["id"]: p for p in torneo["players"]})

    righe = [_("Classifica per scacchiera"), _("Per percentuale di punti, poi per performance. n.c.: meno partite della metà dei turni, senza contare le sconfitte a forfait.")]
    classifica = classifica_per_scacchiera(torneo, performance)
    if not classifica:
        return [*righe, _("Ancora nessun risultato.")]
    for tavolo, voci in classifica.items():
        righe += [_("Scacchiera {}").format(tavolo), _(" Pos Cognome Nome               [ Elo]   Pti Gio      % Perf  Var Squadra")]
        for voce in voci:
            giocatore = voce.giocatore
            variazione = giocatore.get("elo_change")
            in_40_celle = f"{voce.posizione or _('n.c.'):>4} {nome_del_giocatore(giocatore)[:CELLE_DEL_GIOCATORE]:<{CELLE_DEL_GIOCATORE}} [{elo_da_scrivere(giocatore.get('initial_elo')):>4}]  "
            righe.append(
                in_40_celle
                + f"{numero(voce.punti):>4}{voce.partite:>4}{voce.percentuale:>6.1f}%"
                + f"{_('n.d.') if voce.performance is None else voce.performance:>5}{_('n.d.') if variazione is None else format(int(variazione), '+d'):>5} {voce.squadra.get('name', '')}"
            )
    if illeggibile:
        righe.append(_("Il database dei giocatori non si legge, e la variazione Elo non si può calcolare."))
    return righe


def testo_per_scacchiera(torneo):
    """La classifica per scacchiera da sola, per la sua voce dell'albero."""
    return "\n".join(righe_per_scacchiera(torneo))


# ---------------------------------------------------------------------------
# Il turno
# ---------------------------------------------------------------------------


def testo_del_turno(torneo, numero_turno, turno):
    """Il report di un turno, quello del file Turno corrente e della sua voce
    nell'albero: le partite programmate in ordine di data, poi gli incontri
    da finire e quelli conclusi, scacchiera per scacchiera."""
    from reports import testata_del_turno

    righe = [testata_del_turno(torneo, numero_turno, turno) + _regola_dei_colori(" ")]
    righe += _partite_programmate(torneo, turno)
    veri = [i for i in incontri(turno) if not e_il_riposo(i)]
    da_finire = [i for i in veri if not incontro_finito(turno, i)]
    conclusi = [i for i in veri if incontro_finito(turno, i)]
    for titolo, suoi in ((_(" Incontri da finire ({count}):"), da_finire), (_(" Incontri conclusi ({count}):"), conclusi)):
        righe.append(titolo.format(count=len(suoi)))
        for incontro in suoi:
            righe.append("  " + riga_dell_incontro(torneo, turno, incontro))
            righe += ["   " + _riga_della_scacchiera(torneo, partita) for partita in partite_dell_incontro(turno, incontro)]
    righe += [" " + riga_dell_incontro(torneo, turno, i) for i in incontri(turno) if e_il_riposo(i)]
    penalita = _penalita(torneo, (turno.get("round"),))
    if penalita:
        righe += [" " + _("Penalità di questo turno:"), *("  " + riga for riga in penalita)]
    return "\n".join(righe) + "\n" + PIEDE


def _regola_dei_colori(rientro):
    return rientro + _("Nelle scacchiere dispari ha il Bianco la squadra nominata per prima.")


def _riga_della_scacchiera(torneo, partita):
    """1. Rossi Mario (2066) - Bianchi Ugo (2100)  1-0"""
    giocatori = torneo.get("players_dict") or {}
    lati = []
    for chi in (partita.get("white_player_id"), partita.get("black_player_id")):
        nome = nome_alla_scacchiera(torneo, chi)
        lati.append(f"{nome} ({elo_intero_da_scrivere(giocatori[chi].get('initial_elo'))})" if chi in giocatori else nome)
    esito = partita.get("result") or (_("programmata") if partita.get("is_scheduled") else _("da programmare"))
    return f"{partita.get('board')}. {lati[0]} - {lati[1]}  {esito}"


def _partite_programmate(torneo, turno):
    """Le partite programmate e ancora da giocare, in ordine di giorno e
    ora."""
    programmate = [p for p in turno.get("matches", []) if p.get("result") is None and p.get("is_scheduled") and p.get("schedule_info")]
    if not programmate:
        return []
    programmate.sort(key=lambda p: (p["schedule_info"].get("date") or "", p["schedule_info"].get("time") or "", p.get("id") or 0))
    righe = [_(" Partite già pianificate, da giocare ({count}):\n").format(count=len(programmate)).rstrip("\n")]
    giorno = None
    for partita in programmate:
        quando = partita["schedule_info"]
        if quando.get("date") != giorno:
            giorno = quando.get("date")
            righe.append(f"  {format_date_locale(giorno)}")
        bianco, nero = giocatori_di_una_scacchiera(torneo, partita)
        righe.append(
            _("   {time} Scacchiera {board}, {white} vs {black}, Canale: {channel}, Arbitro: {arbiter}").format(
                time=quando.get("time", "HH:MM"), board=numero_della_scacchiera(partita), white=bianco, black=nero, channel=quando.get("channel") or _("N/D"), arbiter=quando.get("arbiter") or _("N/D")
            )
        )
    return righe


def righe_degli_incontri(torneo, turno):
    """Gli incontri di un turno, uno per riga, per il resoconto di Ctrl+U."""
    return [_("Incontri del turno {round}:").format(round=turno.get("round")), *("  " + riga_dell_incontro(torneo, turno, i) for i in incontri(turno))]


def righe_del_turno_concluso(torneo, turno):
    """Le righe del file dei dettagli di un turno completo, sotto la sua
    intestazione: gli incontri con le loro scacchiere, e i punti delle squadre
    alla fine del turno."""
    yield "\t" + _regola_dei_colori("") + "\n"
    for incontro in incontri(turno):
        yield "\t" + riga_dell_incontro(torneo, turno, incontro) + "\n"
        if e_il_riposo(incontro):
            continue
        # Le colonne sono quelle delle righe qui sotto.
        yield "\t" + _("Sc | Bianco                     [ Elo] - Nero                       [ Elo] | Risultato") + "\n"
        for partita in partite_dell_incontro(turno, incontro):
            lati = []
            for chi in (partita.get("white_player_id"), partita.get("black_player_id")):
                giocatore = (torneo.get("players_dict") or {}).get(chi)
                elo = elo_da_scrivere(giocatore.get("initial_elo")) if giocatore else ""
                lati.append(f"{nome_alla_scacchiera(torneo, chi)[:CELLE_DEL_GIOCATORE]:<{CELLE_DEL_GIOCATORE}} [{elo:>4}]")
            yield f"\t{partita.get('board'):<3}| {lati[0]} - {lati[1]} | {partita.get('result')}\n"
    yield "\t" + _("Punti alla fine del turno {round}").format(round=turno.get("round")) + "\n"
    yield "\t" + _("Num Squadra                   PSq  PPar") + "\n"
    fuori = squadre_fuori_classifica(torneo)
    conto = conti(torneo, turno.get("round"))
    for voce in sorted((v for v in conto.values() if v.id not in fuori), key=lambda v: (-v.primario, -v.secondario, v.squadra["name"].lower())):
        s = voce.squadra
        yield f"\t{s.get('draw_number') or '':>3} {s['name'][:CELLE_DEL_NOME]:<{CELLE_DEL_NOME}} {numero(voce.punti_squadra):>4} {numero(voce.punti_partita):>5}{_nome_intero(s)}\n"
    if fuori:
        yield "\t" + _("Fuori classifica: {squadre}. I loro incontri non danno punti.").format(squadre=", ".join(s["name"] for s in squadre(torneo) if s["id"] in fuori)) + "\n"
    penalita = _penalita(torneo, range(1, (turno.get("round") or 0) + 1))
    if penalita:
        yield "\t" + _("Penalità fino a questo turno:") + "\n"
        yield from (f"\t{riga}\n" for riga in penalita)


# ---------------------------------------------------------------------------
# Il tabellone e le statistiche di un girone
# ---------------------------------------------------------------------------


def _caselle(torneo, turni):
    """Per ogni coppia di squadre, squadra e avversaria, la sua casella: i
    punti squadra e i punti partita, uniti dalla barra."""
    caselle = {}
    for turno in turni:
        for incontro in incontri(turno):
            if e_il_riposo(incontro):
                continue
            uno, altro = incontro["white_team_id"], incontro["black_team_id"]
            squadra, partita = punti_squadra(torneo, turno, incontro), punti_partita(torneo, turno, incontro)
            for posto, coppia in enumerate(((uno, altro), (altro, uno))):
                if squadra is None:
                    caselle[coppia] = "*"
                    continue
                segno = ("+" if squadra[posto] else "F") if incontro.get("awarded") else ""
                caselle[coppia] = f"{squadra[posto]}/{numero(partita[posto])}{segno}"
    return caselle


def righe_del_tabellone(torneo):
    """Il tabellone di un girone a squadre: la spiegazione, l'elenco delle
    squadre con i punti e il posto, e la griglia, una riga per squadra e una
    colonna per avversaria, in blocchi di 40 celle. Nell'andata e ritorno le
    griglie sono due. Vuoto se il calendario non c'e' ancora."""
    ordinate = sorted((s for s in squadre(torneo) if s.get("draw_number")), key=lambda s: s["draw_number"])
    turni = torneo.get("rounds", [])
    if not turni or not ordinate:
        return []
    righe = [
        _("Tabellone, {tipologia}").format(tipologia=nome_della_tipologia(tipologia(torneo))),
        _("Ogni riga ha gli incontri di una squadra contro i numeri scritti in alto."),
        _("In ogni casella i punti squadra e, dopo la barra, i punti partita. Segni: + vinto a tavolino, F perso a tavolino, * da finire, X la squadra stessa."),
    ]
    righe += _elenco_del_tabellone(torneo, ordinate)
    if tipologia(torneo) != ANDATA_E_RITORNO:
        return righe + _griglia(ordinate, _caselle(torneo, turni))
    for titolo, parte in ((_("Andata"), _("andata")), (_("Ritorno"), _("ritorno"))):
        suoi = [t for t in turni if andata_o_ritorno(torneo, t.get("round")) == parte]
        righe += [titolo, *_griglia(ordinate, _caselle(torneo, suoi))]
    return righe


def _elenco_del_tabellone(torneo, ordinate):
    fuori = squadre_fuori_classifica(torneo)
    posti = {r.squadra["id"]: r for r in classifica_delle_squadre(torneo)}
    senza_posto = nessun_risultato(torneo) and not torneo.get("concluded") and not _penalita(torneo)
    righe = []
    for s in ordinate:
        riga = posti[s["id"]]
        parti = [f"{s['draw_number']:>2} {s['name']}"]
        if s["id"] in fuori:
            parti += [_("ritirata"), _("fuori classifica")]
        else:
            parti.append(_("punti squadra {squadra}, punti partita {partita}").format(squadra=numero(riga.punti_squadra), partita=numero(riga.punti_partita)))
            if s.get("withdrawn"):
                parti.append(_("ritirata"))
            elif not senza_posto:
                parti.append(_("posto {rank}").format(rank=riga.posizione))
        righe.append(", ".join(parti))
    return righe


def _griglia(ordinate, caselle):
    righe = []
    for primo in range(0, len(ordinate), CASELLE_PER_BLOCCO):
        blocco = ordinate[primo : primo + CASELLE_PER_BLOCCO]
        righe.append(" " * CELLE_DEL_TABELLONE + "".join(f"{s['draw_number']:>{CELLE_DI_UNA_CASELLA}}" for s in blocco))
        for s in ordinate:
            inizio = f"{s['draw_number']:>2} {s['name']}"[:CELLE_DEL_TABELLONE].ljust(CELLE_DEL_TABELLONE)
            righe.append(inizio + "".join(("X" if s is altra else caselle.get((s["id"], altra["id"]), "")).rjust(CELLE_DI_UNA_CASELLA) for altra in blocco))
    return righe


def righe_delle_statistiche(torneo):
    """I conti di un girone a squadre, uno per riga: prima gli incontri, poi
    le partite sulle scacchiere, posti vuoti compresi. Le percentuali degli
    esiti sono sugli incontri e sulle partite concluse."""
    from stats import _percentuale

    suoi = [(t, i) for t in torneo.get("rounds", []) for i in incontri(t) if not e_il_riposo(i)]
    if not suoi:
        return []
    finiti = [(t, i) for t, i in suoi if incontro_finito(t, i)]
    pari = sum(uno == altro and uno > 0 for uno, altro in (punti_squadra(torneo, t, i) for t, i in finiti))
    partite = [p for t, _i in {id(t): (t, i) for t, i in suoi}.values() for p in t.get("matches", [])]
    esiti = Counter(p.get("result") for p in partite)
    da_giocare = esiti.pop(None, 0)
    concluse = len(partite) - da_giocare

    def quanti(valore, totale):
        return f"{valore} ({_percentuale(valore, totale)})" if totale else str(valore)

    righe = [
        _("Statistiche del girone"),
        _("Incontri in calendario: {count}").format(count=len(suoi)),
        _("Incontri conclusi: {count}").format(count=quanti(len(finiti), len(suoi))),
        _("Incontri pareggiati: {count}").format(count=quanti(pari, len(finiti))),
        _("Incontri a tavolino: {count}").format(count=quanti(sum(bool(i.get("awarded")) for _t, i in finiti), len(finiti))),
        _("Partite in calendario: {count}").format(count=len(partite)),
        _("Concluse: {count}").format(count=quanti(concluse, len(partite))),
        _("Da giocare: {count}").format(count=quanti(da_giocare, len(partite))),
    ]
    if concluse:
        righe += [
            _("Vittorie del Bianco: {count}").format(count=quanti(esiti["1-0"], concluse)),
            _("Vittorie del Nero: {count}").format(count=quanti(esiti["0-1"], concluse)),
            _("Patte: {count}").format(count=quanti(esiti["1/2-1/2"], concluse)),
            _("Vinte a forfait: {count}").format(count=quanti(esiti["1-F"] + esiti["F-1"], concluse)),
            _("Doppi forfait: {count}").format(count=quanti(esiti["0-0F"], concluse)),
            _("Posti vuoti: {count}").format(count=quanti(sum(map(posto_vuoto, partite)), len(partite))),
        ]
    return righe


# ---------------------------------------------------------------------------
# Il calendario ics
# ---------------------------------------------------------------------------


def testi_del_calendario(torneo, turno, partita, arbitro):
    """Il titolo e la descrizione dell'evento di una partita: ogni giocatore
    con la sua squadra, perche' l'evento si legge da solo nel telefono di chi
    gioca. Nella descrizione gli a capo sono quelli veri."""
    incontro = incontro_della_partita(turno, partita)
    nomi = [
        f"{nome} ({nome_della_squadra(torneo, squadra)})"
        for nome, squadra in zip(giocatori_di_una_scacchiera(torneo, partita), squadre_ai_colori(incontro, partita), strict=True)
    ]
    titolo = _("Turno {turno} - Incontro {incontro} - Scacchiera {scacchiera}: {bianco} vs {nero}").format(
        turno=turno.get("round"), incontro=incontro["id"], scacchiera=partita.get("board"), bianco=nomi[0], nero=nomi[1]
    )
    descrizione = _("Torneo: {torneo}\nTurno: {turno}\nIncontro {incontro}: {squadre}\nScacchiera: {scacchiera}\nArbitro: {arbitro}").format(
        torneo=torneo.get("name", "Torneo"), turno=turno.get("round"), incontro=incontro["id"], squadre=nome_dell_incontro(torneo, incontro), scacchiera=partita.get("board"), arbitro=arbitro
    )
    return titolo, descrizione
