# Prove dell'italiana di andata e ritorno, tappa 7 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Un girone di andata e ritorno intero, da tre a otto giocatori: risultati in
ordine sparso, un ritiro a meta', gli spareggi e la finalizzazione. Punti e
spareggi si ricalcolano qui dalle partite, con conti scritti apposta e
indipendenti da quelli del programma. E i nomi dei turni, che dicono se sono
di andata o di ritorno."""

import glob
import os
import random

import pytest
from test_avvio_del_girone import _apri, _nel_file, _torneo, _voci_dei_turni
from test_canc_nell_albero import _domande
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_risultati_del_girone import _avviato, _dettagli, _partite
from test_ritiri_del_girone import PUNTI, _di, _punti_attesi

from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO, andata_o_ritorno, fuori_classifica, numero_del_turno, turni_del_ciclo


class TestNomiDeiTurni:
    @pytest.mark.parametrize("quanti", [3, 4, 7, 8])
    def test_meta_e_meta(self, quanti):
        torneo = _avviato(quanti, ANDATA_E_RITORNO)
        nomi = [andata_o_ritorno(torneo, t["round"]) for t in torneo["rounds"]]
        ciclo = turni_del_ciclo(quanti)
        assert nomi == ["andata"] * ciclo + ["ritorno"] * ciclo
        # Ogni coppia si incontra una volta per parte, a colori invertiti.
        per_parte = {
            parte: {(m["white_player_id"], m["black_player_id"]) for m in _partite(torneo) if andata_o_ritorno(torneo, m["round"]) == parte}
            for parte in ("andata", "ritorno")
        }
        assert per_parte["ritorno"] == {(nero, bianco) for bianco, nero in per_parte["andata"]}
        assert len(per_parte["andata"]) == quanti * (quanti - 1) // 2

    def test_negli_altri_tornei_niente(self):
        assert numero_del_turno(_avviato(4, ANDATA_E_RITORNO), 4) == "4, ritorno"
        assert numero_del_turno(_avviato(4), 3) == 3
        assert andata_o_ritorno(_torneo(4, SVIZZERO), 1) == andata_o_ritorno(_avviato(4), 1) == ""
        assert andata_o_ritorno(_avviato(4, ANDATA_E_RITORNO), None) == ""

    def test_nell_albero_e_nei_report(self, principale, suoni, tmp_path):  # noqa: F811
        """Il nome del turno, l'elenco dei turni, il report del turno e il
        file dei dettagli."""
        from reports import get_current_round_report_text

        _apri(principale, _avviato(4, ANDATA_E_RITORNO, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        assert _voci_dei_turni(principale) == [
            "Turno corrente (1/6), andata", "Turno 2, andata", "Turno 3, andata", "Turno 4, ritorno", "Turno 5, ritorno", "Turno 6, ritorno",
        ]
        for partita in _partite(torneo, 4) + _partite(torneo, 1):
            principale.apply_match_result(partita, "1-0")
        principale.populate_tree()
        assert _voci_dei_turni(principale)[:2] == ["Completati (2)", "Turno corrente (2/6), andata"]
        principale.show_rounds_report_verbose()
        righe = principale.main_text.GetValue().splitlines()
        assert "Turno 3, andata: 2 partite (0 concluse)" in righe and "Turno 4, ritorno: 2 partite (2 concluse)" in righe
        assert get_current_round_report_text(torneo, 5).splitlines()[0] == "Nome Torneo: Girone - Turno: 5, ritorno"
        dettagli = _dettagli(tmp_path)
        assert "\n\tGirone: andata\n" in dettagli[1] and "\n\tGirone: ritorno\n" in dettagli[4]

    def test_nella_sola_andata_i_nomi_di_prima(self, principale, suoni, tmp_path):  # noqa: F811
        from reports import get_current_round_report_text

        _apri(principale, _avviato(4, ANDATA, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        for partita in _partite(torneo, 1):
            principale.apply_match_result(partita, "1-0")
        assert get_current_round_report_text(torneo, 2).splitlines()[0] == "Nome Torneo: Girone - Turno: 2"
        assert "Girone: andata" not in _dettagli(tmp_path)[1]


def _classifica_attesa(torneo):
    """La classifica coi criteri predefiniti dei gironi, rifatta da capo:
    punti, scontro diretto, vittorie, Sonneborn-Berger, Koya. Restituisce le
    posizioni dei non ritirati. Il ritirato non ha posizione, ma il suo posto
    si conta."""
    fuori = fuori_classifica(torneo)
    chi = [p["id"] for p in torneo["players"] if p["id"] not in fuori]
    punti = _punti_attesi(torneo)
    incontri = {(a, b): [] for a in chi for b in chi if a != b}
    for partita in _partite(torneo):
        a, b = partita["white_player_id"], partita["black_player_id"]
        if a in chi and b in chi:
            per_a, per_b = PUNTI[partita["result"]]
            incontri[a, b].append(per_a)
            incontri[b, a].append(per_b)
    dispari = len(torneo["players"]) % 2
    massimo = 2 * (len(chi) - 1) + 2 * torneo["bye_value"] * dispari

    def diretto(gruppo):
        """Media delle due partite, e di nuovo fra chi resta pari."""
        if len(gruppo) == 1:
            return [gruppo]
        valore = {a: sum(sum(incontri[a, b]) / 2 for b in gruppo if b != a) for a in gruppo}
        parti = [[a for a in gruppo if valore[a] == v] for v in sorted(set(valore.values()), reverse=True)]
        return parti if len(parti) == 1 else [p for parte in parti for p in diretto(parte)]

    def con_un_numero(valore):
        return lambda gruppo: [[a for a in gruppo if valore[a] == v] for v in sorted({valore[a] for a in gruppo}, reverse=True)]

    ritirati = {p["id"] for p in torneo["players"] if p["withdrawn"]}
    vittorie = {a: sum(p == 1 for b in chi if b != a for p in incontri[a, b]) for a in chi}
    berger = {a: sum(p * punti[b] for b in chi if b != a for p in incontri[a, b]) for a in chi}
    koya = {a: sum(p for b in chi if b != a and punti[b] >= massimo / 2 for p in incontri[a, b]) for a in chi}
    gruppi = [chi]
    for criterio in (con_un_numero(punti), con_un_numero({a: a not in ritirati for a in chi}), diretto, *map(con_un_numero, (vittorie, berger, koya))):
        gruppi = [parte for gruppo in gruppi for parte in criterio(gruppo)]
    posizioni, prima = {}, 1
    for gruppo in gruppi:
        posizioni.update(dict.fromkeys((a for a in gruppo if a not in ritirati), prima))
        prima += len(gruppo)
    return posizioni


class TestGironeIntero:
    @pytest.mark.parametrize("ritiro", [None, "presto", "tardi"])
    @pytest.mark.parametrize("quanti", range(3, 9))
    def test_dal_calendario_all_archivio(self, principale, suoni, monkeypatch, cestino_finto, quanti, ritiro):  # noqa: F811
        import finalizzazione
        from db_players import load_players_db

        caso = random.Random(quanti * 10 + len(ritiro or ""))
        _apri(principale, _avviato(quanti, ANDATA_E_RITORNO, bye_value=caso.choice((0.0, 0.5, 1.0))))
        torneo = principale.current_tournament
        # Un numero di partite che sta sotto la meta', o sopra.
        chi = caso.choice(torneo["players"])["id"]
        partite = _partite(torneo)
        caso.shuffle(partite)
        if ritiro:
            sue = _di(torneo, chi)
            quante = len(sue) // 2 + (1 if ritiro == "tardi" else -1)
            prima = caso.sample(sue, quante)
            partite = prima + [m for m in partite if m not in sue]
            for partita in prima:
                principale.apply_match_result(partita, caso.choice(("1-0", "0-1", "1/2-1/2")))
            principale.withdraw_player(chi)
        for partita in partite:
            if partita["result"] is None:
                principale.apply_match_result(partita, caso.choice(("1-0", "0-1", "1/2-1/2")))
        assert fuori_classifica(torneo) == ({chi} if ritiro == "presto" else frozenset())
        attesi, attese = _punti_attesi(torneo), _classifica_attesa(torneo)
        _domande(monkeypatch)

        principale.on_finalize_tournament(None)

        assert principale.current_tournament is None
        (archiviato,) = glob.glob(os.path.join(finalizzazione.ARCHIVED_TOURNAMENTS_DIR, "**", "Tornello - Girone*.json"), recursive=True)
        finito = _nel_file(archiviato)
        assert {p["id"]: p["points"] for p in finito["players"]} == attesi
        posizioni = {p["id"]: p["final_rank"] for p in finito["players"]}
        if ritiro:
            assert posizioni.pop(chi) == "RIT"
        assert posizioni == attese
        database = load_players_db()
        sulla_scacchiera = {p["id"]: sum(m["result"] in ("1-0", "0-1", "1/2-1/2") for m in _di(finito, p["id"])) for p in finito["players"]}
        assert {p: database[p]["games_played"] for p in sulla_scacchiera} == sulla_scacchiera
        assert sum(database[p]["medals"]["gold"] for p in posizioni) == sum(r == 1 for r in posizioni.values())
