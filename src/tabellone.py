"""Il tabellone incrociato e le statistiche di un girone all'italiana (issue
92).

Il tabellone ha una riga per giocatore, nell'ordine dei numeri del sorteggio,
e una colonna per avversario. E' una griglia di caratteri allineati, fatta per
la barra braille: ogni riga sta in quaranta celle, e con piu' di otto
giocatori le colonne si dividono in blocchi. I nomi interi, i punti e i posti
stanno in un elenco che viene prima.
"""

from collections import Counter

from gironi import (
    ANDATA_E_RITORNO,
    andata_o_ritorno,
    fuori_classifica,
    nome_della_tipologia,
    punti_in_classifica,
    tipologia,
)
from squadre import e_a_squadre

# Le celle di una riga: il numero e il cognome, e poi le colonne.
CELLE_DEL_NOME = 16
CELLE_DEI_RISULTATI = 24

# I segni dei risultati, del Bianco e del Nero. La patta e la vittoria a
# forfait sono quelle del regolamento; la sconfitta a forfait ha la F dei
# risultati di Tornello, perche' il meno NVDA di solito non lo legge, e la
# partita da giocare l'asterisco del PGN.
SEGNI = {
    "1-0": ("1", "0"),
    "0-1": ("0", "1"),
    "1/2-1/2": ("=", "="),
    "1-F": ("+", "F"),
    "F-1": ("F", "+"),
    "0-0F": ("F", "F"),
}
DA_GIOCARE = "*"
LUI_STESSO = "X"


def _segni_delle_coppie(torneo):
    """Per ogni coppia, giocatore e avversario, i suoi segni in ordine di
    turno: uno nella sola andata, due nell'andata e ritorno."""
    segni = {}
    for turno in sorted(torneo.get("rounds", []), key=lambda t: t.get("round", 0)):
        for partita in turno.get("matches", []):
            bianco, nero = partita.get("white_player_id"), partita.get("black_player_id")
            if nero is None:
                continue
            del_bianco, del_nero = SEGNI.get(partita.get("result"), (DA_GIOCARE, DA_GIOCARE))
            segni[bianco, nero] = segni.get((bianco, nero), "") + del_bianco
            segni[nero, bianco] = segni.get((nero, bianco), "") + del_nero
    return segni


def _nome(giocatore):
    return f"{giocatore.get('last_name', '')} {giocatore.get('first_name', '')}".strip()


def _righe_dei_giocatori(torneo, giocatori, cifre):
    """L'elenco dei giocatori: numero, nome intero, punti e posto. Il posto e'
    quello della classifica, e non c'e' prima del primo risultato."""
    from reports import _ha_risultati_veri
    from turno_manuale import testo_punti

    fuori = fuori_classifica(torneo)
    col_posto = _ha_risultati_veri(giocatori)
    righe = []
    for giocatore in giocatori:
        parti = [f"{giocatore.get('draw_number'):>{cifre}} {_nome(giocatore)}"]
        if giocatore.get("id") in fuori:
            parti += [_("ritirato"), _("fuori classifica")]
        else:
            parti.append(testo_punti(punti_in_classifica(giocatore, fuori)))
            posto = giocatore.get("final_rank") if torneo.get("concluded") else giocatore.get("display_rank")
            if giocatore.get("withdrawn"):
                parti.append(_("ritirato"))
            elif col_posto and posto is not None:
                parti.append(_("posto {rank}").format(rank=posto))
        righe.append(", ".join(parti))
    return righe


def righe_del_tabellone(torneo):
    """Il tabellone di un girone, riga per riga, con la spiegazione dei segni.
    Vuoto se il calendario non c'e' ancora."""
    giocatori = [p for p in torneo.get("players", []) if p.get("draw_number")]
    if not torneo.get("rounds") or not giocatori:
        return []
    giocatori.sort(key=lambda p: p["draw_number"])
    cifre = max(2, len(str(giocatori[-1]["draw_number"])))
    righe = [
        _("Tabellone, {tipologia}").format(tipologia=nome_della_tipologia(tipologia(torneo))),
        _("Ogni riga ha i risultati di un giocatore contro i numeri scritti in alto, che sono quelli del sorteggio."),
        _("Segni: 1 vinta, = patta, 0 persa, + vinta a forfait, F persa a forfait, * da giocare, X il giocatore stesso."),
    ]
    if tipologia(torneo) == ANDATA_E_RITORNO:
        righe.append(_("Dei due segni il primo è dell'andata, il secondo del ritorno."))
    righe += _righe_dei_giocatori(torneo, giocatori, cifre)
    segni = _segni_delle_coppie(torneo)
    # Tre celle per colonna, e una in piu' dal numero 100.
    larghezza = cifre + 1
    per_blocco = CELLE_DEI_RISULTATI // larghezza
    for primo in range(0, len(giocatori), per_blocco):
        blocco = giocatori[primo : primo + per_blocco]
        righe.append(" " * CELLE_DEL_NOME + "".join(f"{g['draw_number']:>{larghezza}}" for g in blocco))
        for giocatore in giocatori:
            inizio = f"{giocatore['draw_number']:>{cifre}} {giocatore.get('last_name', '')}"[:CELLE_DEL_NOME].ljust(CELLE_DEL_NOME)
            celle = [LUI_STESSO if g is giocatore else segni.get((giocatore.get("id"), g.get("id")), "") for g in blocco]
            righe.append(inizio + "".join(cella.rjust(larghezza) for cella in celle))
    return righe


def righe_delle_statistiche(torneo):
    """I conti di un girone, uno per riga: partite concluse e da giocare,
    vittorie del Bianco e del Nero, patte e forfait. Il riposo non e' una
    partita. Le percentuali degli esiti sono sulle partite concluse, come nel
    pie' di pagina."""
    from stats import _percentuale

    if e_a_squadre(torneo):
        import report_squadre

        return report_squadre.righe_delle_statistiche(torneo)
    partite = [(t.get("round"), m) for t in torneo.get("rounds", []) for m in t.get("matches", []) if m.get("black_player_id") is not None]
    if not partite:
        return []
    esiti = Counter(m.get("result") for _numero, m in partite)
    da_giocare = esiti.pop(None, 0)
    concluse = len(partite) - da_giocare

    def quante(numero, totale=concluse):
        return f"{numero} ({_percentuale(numero, totale)})" if totale else str(numero)

    righe = [
        _("Statistiche del girone"),
        _("Partite in calendario: {count}").format(count=len(partite)),
        _("Concluse: {count}").format(count=quante(concluse, len(partite))),
        _("Da giocare: {count}").format(count=quante(da_giocare, len(partite))),
    ]
    if tipologia(torneo) == ANDATA_E_RITORNO and da_giocare:
        parti = Counter(andata_o_ritorno(torneo, numero) for numero, m in partite if m.get("result") is None)
        righe.append(
            _("Da giocare nell'andata: {andata}, nel ritorno: {ritorno}").format(andata=parti[_("andata")], ritorno=parti[_("ritorno")])
        )
    if concluse:
        righe += [
            _("Vittorie del Bianco: {count}").format(count=quante(esiti["1-0"])),
            _("Vittorie del Nero: {count}").format(count=quante(esiti["0-1"])),
            _("Patte: {count}").format(count=quante(esiti["1/2-1/2"])),
            _("Vinte a forfait: {count}").format(count=quante(esiti["1-F"] + esiti["F-1"])),
            _("Doppi forfait: {count}").format(count=quante(esiti["0-0F"])),
        ]
    return righe


def testo_del_tabellone(torneo):
    """Il tabellone e, sotto, le statistiche."""
    if e_a_squadre(torneo):
        import report_squadre

        return "\n".join(report_squadre.righe_del_tabellone(torneo) + report_squadre.righe_delle_statistiche(torneo))
    return "\n".join(righe_del_tabellone(torneo) + righe_delle_statistiche(torneo))
