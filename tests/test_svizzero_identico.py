"""I tornei svizzeri restano quelli della 10.21.2 (issue 92).

La tipologia del torneo, con i gironi all'italiana, non deve cambiare niente
in uno svizzero: ne' i file che scrive, ne' quello che la finestra mostra.
La prova crea uno svizzero dalla procedura guidata, lo fa abbinare dal vero
bbpPairings, ne inserisce i risultati, con un forfait, un ritiro, il bye e
una Time Machine, e lo finalizza. Poi confronta con le copie scritte dal
codice della 10.21.2, prima che la tipologia esistesse, i file del torneo e
dell'archivio, il database dei giocatori, l'albero, il pie' di pagina e i
suoni di ogni passo.

Gli svizzeri sono due: uno con gli spareggi predefiniti e uno con tutti i
criteri e i loro modificatori, perche' i gironi toccano anche i calcoli.

Le copie stanno in tests/attesi. Si riscrivono soltanto quando un cambiamento
degli svizzeri e' voluto, lanciando la prova con la variabile d'ambiente
TORNELLO_SCRIVI_ATTESI, e il confronto con git dice che cosa e' cambiato.
Delle date e delle ore del momento, delle cartelle temporanee e della
versione si tiene un segnaposto. La voce Tipologia dell'albero, che la
10.21.2 non aveva, resta fuori dal confronto; lo stesso la voce Squadre,
arrivata coi tornei a squadre.
"""

import json
import os
import re

import pytest
import test_canc_nell_albero as canc

principale = canc.principale
suoni = canc.suoni

ATTESI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attesi")

GIOCATORI = (
    ("ALF", "Alfieri", "Anna", 2010),
    ("BAR", "Barbieri", "Bruno", 1955),
    ("CAR", "Caruso", "Carla", 1902),
    ("DEL", "Delfini", "Dario", 1848),
    ("ESP", "Esposito", "Elena", 1799),
    ("FER", "Ferri", "Fabio", 1750),
    ("GAL", "Galli", "Giulia", 1701),
    ("LOM", "Lombardi", "Luca", 1655),
    ("MOR", "Moretti", "Marta", 1580),
)

TUTTI_I_CRITERI = [
    {"key": "DE", "modifiers": {}},
    {"key": "WIN", "modifiers": {}},
    {"key": "SB", "modifiers": {"cut1": True}},
    {"key": "SB", "modifiers": {}},
    {"key": "BH", "modifiers": {"median1": True}},
    {"key": "BH", "modifiers": {"median2": True}},
    {"key": "BH", "modifiers": {"cut2": True}},
    {"key": "FB", "modifiers": {"cut1": True}},
    {"key": "FB", "modifiers": {}},
    {"key": "AOB", "modifiers": {}},
    {"key": "PS", "modifiers": {"cut1": True}},
    {"key": "PS", "modifiers": {}},
    {"key": "WON", "modifiers": {}},
    {"key": "BPG", "modifiers": {}},
    {"key": "BWG", "modifiers": {}},
    {"key": "REP", "modifiers": {}},
    {"key": "STD", "modifiers": {}},
    {"key": "ARO", "modifiers": {"cut1": True}},
    {"key": "TPR", "modifiers": {}},
    {"key": "PTP", "modifiers": {}},
    {"key": "APRO", "modifiers": {}},
    {"key": "APPO", "modifiers": {}},
    {"key": "TPN", "modifiers": {}},
    {"key": "RTNG", "modifiers": {}},
]


def _avversari_in_fila(trovato):
    fila = sorted(re.findall(r'"[^"]*"', trovato[2]))
    return trovato[1] + ", ".join(fila) + trovato[3]


# Le due frasi del benvenuto che dalla 10.29.3 citano i gironi, com'erano
# (decisione di Gabriele del 22 dicembre 2026): il resto resta identico.
BENVENUTO = (
    ("svizzero/olandese e i gironi all'italiana.", "svizzero/olandese."),
    ("(annulla l'ultimo turno generato; in un girone riporta alla preparazione)", "(annulla l'ultimo turno generato)"),
)


def _con_i_segnaposto(testo, cartella):
    """Il testo senza cio' che cambia da un'esecuzione all'altra."""
    from version import __authors__, __date__, __version__

    # Dalla forma piu' lunga alla piu' corta, che e' un pezzo delle altre.
    for forma in (str(cartella).replace("\\", "\\\\"), str(cartella), str(cartella).replace("\\", "/"), os.path.basename(str(cartella))):
        testo = testo.replace(forma, "CARTELLA")
    testo = testo.replace(__version__, "VERSIONE").replace(__date__, "DATA_DELLA_VERSIONE").replace(__authors__, "AUTORI")
    for adesso, prima in BENVENUTO:
        testo = testo.replace(adesso, prima)
    testo = re.sub(r"(Data Report: ).*", r"\1ADESSO", testo)
    testo = re.sub(r"(La data del mio ultimo rilascio è )[^\r\n\"\\]*", r"\1DATA_DELLA_VERSIONE", testo)
    testo = re.sub(r"(e oggi ho ).*( e sar)", r"\1ADESSO\2", testo)
    testo = re.sub(r"(Report Database Giocatori Tornello - )[^\r\n]*", r"\1ADESSO", testo)
    # Gli avversari di un giocatore sono un insieme, e l'ordine in cui si
    # scrivono cambia a ogni esecuzione: qui si mettono in fila.
    testo = re.sub(r'("opponents": \[)([^\]]*)(\])', _avversari_in_fila, testo)
    return re.sub(r"(\d{8}|\d{4}-\d{2}-\d{2})[_ T]\d{2}[:.]?\d{2}([:.]?\d{2})?(\.\d+)?", "ADESSO", testo)


def _file_scritti(cartella):
    """Tutti i file che il torneo ha lasciato nella cartella del programma,
    con il contenuto. Delle copie di sicurezza bastano i nomi, e i file del
    motore e le impostazioni non c'entrano."""
    trovati = {}
    for radice, _cartelle, nomi in os.walk(cartella):
        for nome in sorted(nomi):
            percorso = os.path.join(radice, nome)
            relativo = _con_i_segnaposto(os.path.relpath(percorso, cartella).replace("\\", "/"), cartella)
            if relativo.startswith("backup/"):
                # Stanno nella cartella dell'anno e del mese in cui nascono, che
                # cambia: fino alla 12.0.0 le prove cadevano a ogni mese nuovo
                # (issue 108).
                relativo = re.sub(r"^backup/\d{4}/[^/]+/", "backup/MESE/", relativo)
                trovati.setdefault("backup", []).append(re.sub(r"ADESSO_\d+\.", "ADESSO.", re.sub(r"\d{6,}", "ADESSO", relativo)))
                continue
            with open(percorso, encoding="utf-8", newline="") as f:
                trovati[relativo] = _con_i_segnaposto(f.read(), cartella)
    if "backup" in trovati:
        trovati["backup"].sort()
    return trovati


def _voci_dell_albero(principale, genitore=None, livello=0):
    albero = principale.tree_ctrl
    genitore = principale.tree_root if genitore is None else genitore
    righe = []
    voce, cookie = albero.GetFirstChild(genitore)
    while voce.IsOk():
        testo = albero.GetItemText(voce)
        if not testo.startswith(("Tipologia: ", "Squadre: ")):
            righe.append(f"{livello} {testo}")
        righe += _voci_dell_albero(principale, voce, livello + 1)
        voce, cookie = albero.GetNextChild(genitore, cookie)
    return righe


class _Racconto:
    """Quello che la finestra mostra e suona a ogni passo."""

    def __init__(self, principale, suoni, domande, cartella):
        self.principale, self.suoni, self.domande, self.cartella = principale, suoni, domande, cartella
        self.passi = []

    def passo(self, nome, albero=True):
        from datetime import datetime

        from stats import indicatori_pie_di_pagina

        finestra = self.principale
        torneo = finestra.current_tournament
        passo = {
            "passo": nome,
            "stato": _con_i_segnaposto(finestra.status_text.GetValue(), self.cartella),
            "testo": _con_i_segnaposto(finestra.main_text.GetValue(), self.cartella).splitlines(),
            "suoni": list(self.suoni),
            "finestre": [[d.titolo, _con_i_segnaposto(d.testo, self.cartella), d.domanda, d.no_predefinito] for d in self.domande.aperte],
        }
        if torneo:
            passo["pie"] = repr(indicatori_pie_di_pagina(torneo, datetime(2026, 11, 8, 12, 0)))
        if albero:
            passo["albero"] = [_con_i_segnaposto(r, self.cartella) for r in _voci_dell_albero(finestra)]
        self.suoni.clear()
        self.domande.aperte.clear()
        self.passi.append(passo)


def _partite(torneo, numero):
    turno = next(t for t in torneo["rounds"] if t["round"] == numero)
    return [m for m in turno["matches"] if m.get("black_player_id")]


def _gioca(principale, monkeypatch, suoni, cartella, nome, spareggi):
    """Uno svizzero di nove giocatori e quattro turni, dalla creazione alla
    finalizzazione. Il forfait e il ritiro stanno nel turno 2, la Time
    Machine torna dal turno 3 al 2 e lo riabbina, il bye c'e' finche' i
    giocatori sono dispari."""
    import wx

    import finalizzazione
    import gui.main_frame as mf
    from config import PLAYER_DB_FILE

    domande = canc._Domande()
    monkeypatch.setattr(mf, "AccessibleMsgDialog", domande)
    monkeypatch.setattr(finalizzazione, "play_sound", lambda *a, **k: None)
    monkeypatch.setattr(wx, "MessageBox", lambda *a, **k: pytest.fail(f"MessageBox: {a}"))
    schede = [
        {
            "id": codice,
            "first_name": nome_proprio,
            "last_name": cognome,
            "current_elo": float(elo),
            "initial_elo": float(elo),
            "games_played": 40,
            "medals": {"gold": 0, "silver": 0, "bronze": 0, "wood": 0},
            "tournaments_played": [],
        }
        for codice, cognome, nome_proprio, elo in GIOCATORI
    ]
    with open(PLAYER_DB_FILE, "w", encoding="utf-8") as f:
        json.dump({"schema_version": 2, "players": schede}, f)

    racconto = _Racconto(principale, suoni, domande, cartella)
    principale.start_new_tournament_wizard()
    principale.creation_data.update(name=nome, start_date="2026-11-01", end_date="2026-11-28", rounds=4, chief_arbiter="Gabry")
    iscritti = [{"id": c, "first_name": n, "last_name": k, "current_elo": e} for c, k, n, e in GIOCATORI]
    principale.create_tournament_from_wizard(iscritti)
    if spareggi:
        principale.current_tournament["tiebreaks"] = json.loads(json.dumps(spareggi))
        principale._save_state()
    racconto.passo("creato")
    principale.start_tournament_matchmaking()
    racconto.passo("avviato")

    def risultati(numero, forfait=False):
        for scacchiera, partita in enumerate(_partite(principale.current_tournament, numero), 1):
            if partita.get("result"):
                continue
            risultato = ("1-0", "0-1", "1/2-1/2", "0-1")[(numero + scacchiera) % 4]
            principale.apply_match_result(partita, "1-F" if forfait and scacchiera == 2 else risultato)
        principale.populate_tree()
        principale.show_current_round_report()

    risultati(1)
    racconto.passo("risultati del turno 1")
    principale.generate_next_round()
    risultati(2, forfait=True)
    racconto.passo("risultati del turno 2, con un ritiro")
    principale.generate_next_round()
    prima = _partite(principale.current_tournament, 3)[0]
    principale.apply_match_result(prima, "1-0")
    canc._canc(principale, canc._voce(principale, action="show_round_report", filepath=principale.active_filename, round=3))
    racconto.passo("Time Machine dal turno 3")
    principale.generate_next_round()
    risultati(3)
    principale.generate_next_round()
    risultati(4)
    racconto.passo("risultati del turno 4")
    principale.show_standings_verbose()
    racconto.passo("classifica", albero=False)
    torneo_finale = _con_i_segnaposto(json.dumps(principale.current_tournament["rounds"], ensure_ascii=False), cartella)
    file_a_torneo_aperto = _file_scritti(cartella)
    principale.on_finalize_tournament(None)
    assert principale.current_tournament is None
    racconto.passo("finalizzato")
    return {
        "turni": torneo_finale,
        "file a torneo aperto": file_a_torneo_aperto,
        "file a torneo finalizzato": _file_scritti(cartella),
        "passi": racconto.passi,
    }


@pytest.mark.parametrize(("nome", "spareggi"), [("Svizzero uno", None), ("Svizzero due", TUTTI_I_CRITERI)])
def test_lo_svizzero_resta_quello_della_10_21_2(principale, suoni, monkeypatch, cestino_finto, tmp_path, nome, spareggi):
    ottenuto = _gioca(principale, monkeypatch, suoni, tmp_path, nome, spareggi)
    percorso = os.path.join(ATTESI, nome.lower().replace(" ", "_") + ".json")
    if os.environ.get("TORNELLO_SCRIVI_ATTESI"):
        os.makedirs(ATTESI, exist_ok=True)
        with open(percorso, "w", encoding="utf-8", newline="\n") as f:
            json.dump(ottenuto, f, ensure_ascii=False, indent=1)
        pytest.skip("attesi riscritti")
    with open(percorso, encoding="utf-8") as f:
        atteso = json.load(f)
    assert ottenuto["turni"] == atteso["turni"]
    for parte in ("file a torneo aperto", "file a torneo finalizzato"):
        assert sorted(ottenuto[parte]) == sorted(atteso[parte]), parte
        for file, contenuto in atteso[parte].items():
            assert ottenuto[parte][file] == contenuto, f"{parte}: {file}"
    assert [p["passo"] for p in ottenuto["passi"]] == [p["passo"] for p in atteso["passi"]]
    for passo, come_prima in zip(ottenuto["passi"], atteso["passi"], strict=True):
        for chiave, valore in come_prima.items():
            assert passo[chiave] == valore, f"{passo['passo']}: {chiave}"
