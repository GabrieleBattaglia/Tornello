"""I testi dei tornei a squadre: classifica, turni, dettagli e tabellone
(issue 92, seconda parte).

Sono quelli che nei tornei individuali scrive reports.py, che da li' rimanda
qui: i nomi dei file, il piede e la testata restano gli stessi. Le righe
stanno in blocchi di 40 caratteri, per la barra braille.
"""

from gironi import e_un_girone, nome_della_tipologia, tipologia
from squadre import (
    chiavi_delle_impostazioni,
    etichetta,
    giocatori_della_squadra,
    impostazioni,
    media_della_squadra,
    nome_del_giocatore,
    squadre,
    testo_del_bye,
)
from utils import elo_intero_da_scrivere
from version import VERSIONE

# Le celle del nome di una squadra nelle tabelle.
CELLE_DEL_NOME = 24


def testo_della_classifica(torneo, final=False, players_db=None, con_tabellone=False):
    """La classifica delle squadre, quella che get_standings_text da' per i
    giocatori. Prima del turno 1 e' l'elenco delle squadre, coi loro
    giocatori."""
    if not squadre(torneo):
        return _("Attenzione: Nessuna squadra per generare la classifica.")
    righe = [*_testata(torneo), *_elenco_iniziale(torneo)]
    return "\n".join(righe) + f"\n\n\nTornello ({VERSIONE})\n"


def _testata(torneo):
    """Le righe in cima alla classifica: quelle di ogni torneo, e poi le
    regole delle squadre."""
    from reports import data_del_report, testata_della_classifica

    girone = e_un_girone(torneo)
    valori = impostazioni(torneo)
    return [
        *testata_della_classifica(torneo).splitlines(),
        _("Sistema di Abbinamento: {tipologia} a squadre, con le tabelle di Berger").format(tipologia=nome_della_tipologia(tipologia(torneo)))
        if girone
        else _("Sistema di Abbinamento: svizzero a squadre, con il motore di Tornello"),
        *(etichetta(chiave, valori) for chiave in chiavi_delle_impostazioni(girone)),
        _("Valore del BYE: {}").format(testo_del_bye(torneo)),
        data_del_report().rstrip("\n"),
    ]


def _elenco_iniziale(torneo):
    """Le squadre prima del turno 1, ognuna coi suoi giocatori in ordine di
    scacchiera."""
    righe = [_("Elenco Iniziale delle Squadre (Prima del Turno 1)"), _("Num Squadra                  [ Elo] Gioc")]
    ordinate = sorted(squadre(torneo), key=lambda s: s.get("draw_number") or 0)
    for la_squadra in ordinate:
        giocatori = giocatori_della_squadra(torneo, la_squadra)
        media = round(media_della_squadra(torneo, la_squadra)) or "?"
        righe.append(f"{la_squadra.get('draw_number') or '':>3} {la_squadra['name'][:CELLE_DEL_NOME]:<{CELLE_DEL_NOME}} [{media:>4}] {len(giocatori):>4}")
        if la_squadra.get("captain"):
            righe.append("    " + _("Capitano: {nome}").format(nome=la_squadra["captain"]))
        righe += [f"    {posto:>2}. {nome_del_giocatore(g)} ({elo_intero_da_scrivere(g.get('initial_elo'))})" for posto, g in enumerate(giocatori, 1)]
    return righe
