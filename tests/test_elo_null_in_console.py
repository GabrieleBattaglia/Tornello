"""Un Elo null nella versione a riga di comando, dalla correzione della
issue 83 (decisione di Gabriele del 21 dicembre 2026).

Un file di torneo scritto a mano puo' avere l'Elo di partenza di un
iscritto null, "initial_elo": null; i file del programma non lo hanno.
Fino alla 10.19.73 la console, aprendo il torneo, lo cambiava in
models.Player.from_dict nell'Elo standard del giocatore nel torneo,
current_elo, o in 1399, lo scriveva cosi' nei suoi elenchi e nei report, lo
salvava nel file al posto del null, e la sua finalizzazione dava al
database un risultato diverso da quella della finestra: nel banco di
test_finalizzazione, con G2 a 1700, G1 1814 e G2 1686 invece di 1803 e
1697. Adesso la console tiene l'Elo null come la finestra: nei conti vale
1399, DEFAULT_ELO, per l'utente si scrive ?, e il file del torneo lo tiene
null. Dalla correzione della issue 97 vale lo stesso per una chiave che
manca; uno 0 e gli altri valori restano come prima.
Le prove guidano il controller vero, con le risposte a copione, nella
cartella temporanea della prova; il motore degli abbinamenti e' quello
vero, il cestino e' finto."""

import io
import json
import os
from contextlib import redirect_stdout

import pytest
import test_console as console
from test_console import Copione, _adattatore, _controller, _torneo_al_primo_turno

muto = console.muto


def _avvisi(testo):
    """Le righe con un avviso dei conti, Warning, o con un errore."""
    return [r for r in testo.splitlines() if "Warning" in r or "rrore" in r]


class TestIlModello:
    def test_l_elo_null_resta_null(self):
        """Player.from_dict tiene None per un Elo di partenza null, e to_dict
        lo scrive null: lo stesso il torneo intero, avanti e indietro. Fino
        alla 10.19.73 diventava 1700.0, l'Elo standard del giocatore."""
        from models import Player, Tournament

        giocatore = Player.from_dict({"id": "G2", "first_name": "Nome", "last_name": "Cognome", "initial_elo": None, "current_elo": 1700.0})

        assert giocatore.initial_elo is None
        assert giocatore.current_elo == 1700.0
        assert giocatore.to_dict()["initial_elo"] is None
        torneo = Tournament.from_dict({"name": "Null", "players": [giocatore.to_dict()]})
        assert json.loads(json.dumps(torneo.to_dict()))["players"][0]["initial_elo"] is None
        # Senza l'Elo standard, l'Elo standard resta 1399, come prima.
        senza = Player.from_dict({"id": "X", "initial_elo": None})
        assert (senza.initial_elo, senza.current_elo) == (None, 1399.0)

    def test_gli_altri_casi_come_prima(self):
        """Uno 0, un testo vuoto, un numero scritto come testo e un Elo
        standard null restano come prima: l'Elo di partenza che vale zero e'
        l'Elo standard. Una chiave che manca, dalla correzione della issue 97,
        e' un null: fino alla 10.20.0 prendeva l'Elo standard, o 1399, e la
        console lo scriveva nel file."""
        from models import Player

        casi = [
            ({"current_elo": 1700.0}, (None, 1700.0)),
            ({"initial_elo": 0, "current_elo": 1700.0}, (1700.0, 1700.0)),
            ({"initial_elo": "", "current_elo": 1700.0}, (1700.0, 1700.0)),
            ({}, (None, 1399.0)),
            ({"initial_elo": "1650"}, (1650.0, 1650.0)),
            ({"initial_elo": 1800.0, "current_elo": None}, (1800.0, 1800.0)),
        ]
        for dati, attesi in casi:
            giocatore = Player.from_dict({"id": "X", **dati})
            assert (giocatore.initial_elo, giocatore.current_elo) == attesi, dati


def test_la_finalizzazione_della_console_come_quella_della_finestra(tmp_path, monkeypatch):
    """Il banco di test_finalizzazione: G1, 1800, batte G2, con l'Elo di
    partenza null, che nel torneo e nel database ha l'Elo standard 1700; G3
    e G4 pattano. La console da' al database lo stesso risultato della
    finestra e del torneo con 1399 scritto per esteso: G1 arriva a 1803 con
    11 partite, G2 a 1697. Il torneo archiviato tiene l'Elo null, e nessun
    avviso esce. Fino alla 10.19.73 la console dava G1 1814 e G2 1686,
    come contro un 1700, e archiviava 1700.0."""
    import shutil

    from test_finalizzazione import (
        _cartella_archivio,
        _finalizza,
        _finalizza_in_console,
        _giocatori_del_db,
        _json_in_archivio,
        _leggi,
        _leggi_byte,
        _scrivi,
        prepara_il_banco,
    )

    banco = prepara_il_banco(tmp_path, monkeypatch)
    database_prima = _leggi_byte(banco.db)
    g2 = next(g for g in banco.torneo["players"] if g["id"] == "G2")
    assert g2["current_elo"] == 1700.0
    database, archiviati, avvisi = {}, {}, {}
    casi = (
        (1399.0, "console", _finalizza_in_console),
        (None, "finestra", _finalizza),
        (None, "console", _finalizza_in_console),
        # Senza la chiave, dalla correzione della issue 97.
        ("manca", "finestra", _finalizza),
        ("manca", "console", _finalizza_in_console),
    )
    for elo, come, finalizza in casi:
        with open(banco.db, "wb") as f:
            f.write(database_prima)
        if os.path.isdir(_cartella_archivio()):
            shutil.rmtree(_cartella_archivio())
        g2["initial_elo"] = elo
        if elo == "manca":
            del g2["initial_elo"]
        _scrivi(banco.file_torneo, banco.torneo)
        with redirect_stdout(io.StringIO()) as uscita:
            assert finalizza(banco) is True
        database[(elo, come)] = _giocatori_del_db(banco.db)
        archiviati[(elo, come)] = next(g for g in _leggi(_json_in_archivio())["players"] if g["id"] == "G2").get("initial_elo")
        avvisi[(elo, come)] = _avvisi(uscita.getvalue())

    g1, g2_dopo = database[(None, "console")]["G1"], database[(None, "console")]["G2"]
    assert (g1["current_elo"], g1["games_played"]) == (1803, 11)
    assert (g2_dopo["current_elo"], g2_dopo["games_played"]) == (1697, 11)
    assert database[(None, "console")] == database[(None, "finestra")]
    assert all(uno == database[(1399.0, "console")] for uno in database.values())
    assert archiviati == {(elo, come): elo if elo == 1399.0 else None for elo, come, _f in casi}
    # Nessun avviso, nemmeno quello di calculate_elo_change sull'Elo null
    # di G2, che la finestra scriveva fino alla 10.19.73.
    assert avvisi == {chiave: [] for chiave in database}


class TestIlTurnoInConsole:
    """Il turno 1 di Console_Prova, aperto dal suo file con l'Elo di
    partenza di G2 null, come lo apre la console: 1 sceglie la Scacchiera 1,
    1-0 la registra, e INVIO vuoto chiude l'inserimento; poi no a Vuoi
    continuare."""

    @pytest.mark.parametrize("manca", [False, True], ids=["null", "manca"])
    def test_l_elenco_i_report_e_il_file(self, monkeypatch, muto, capsys, cestino_finto, manca):
        """Senza la chiave, dalla correzione della issue 97, e' lo stesso, e
        il file salvato ha null."""
        import config
        from controller import TournamentController
        from tournament import load_tournament

        dati = _torneo_al_primo_turno().to_dict()
        g2 = next(g for g in dati["players"] if g["id"] == "G2")
        g2["initial_elo"] = None
        if manca:
            del g2["initial_elo"]
        percorso = config.user_data_path("Tornello - Console_Prova.json")
        with open(percorso, "w", encoding="utf-8") as f:
            json.dump(dati, f)
        copione = Copione(monkeypatch, tasti=["1", "1-0", ""], conferme=[True, False])
        adattatore = _adattatore(copione)
        guida = _controller(adattatore, TournamentController(adattatore)._torneo_dal_file(percorso))

        guida._main_loop()

        assert copione.tasti == [] and copione.conferme == []
        uscita = capsys.readouterr().out
        # Fino alla 10.19.73 [1700], l'Elo standard di G2.
        assert "    Sc. 2  (IDG:2) - NomeG4 CognomeG4     [1500] vs NomeG2 CognomeG2     [   ?]" in uscita.splitlines()
        assert _avvisi(uscita) == []
        salvato = load_tournament(percorso)
        assert [p["initial_elo"] for p in salvato["players"]] == [1800.0, None, 1600.0, 1500.0]
        assert {m["id"]: m["result"] for m in salvato["rounds"][0]["matches"]} == {1: "1-0", 2: None}
        report = {}
        for quale in ("Turno corrente", "Classifica"):
            with open(config.user_data_path(f"Tornello - Console_Prova - {quale}.txt"), encoding="utf-8-sig") as f:
                report[quale] = f.read().splitlines()
        assert [r for r in report["Turno corrente"] if "IDG:2" in r] == ["   IDG:2 NomeG4 CognomeG4 (1500) - NomeG2 CognomeG2 (?)"]
        # G2 parte quarto, con 1399, dopo G4, con 1500, ed e' quarto.
        assert [r[:50] for r in report["Classifica"] if "CognomeG2" in r] == ["  4 (+0)        CognomeG2, NomeG2           [   ?]"]
        assert cestino_finto.tentativi == []
