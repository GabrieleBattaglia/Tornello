# Prove delle copie di sicurezza dei tornei a squadre, tappa 11 della issue 92:
# riassunto, dettagli e confronto.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Prima di queste prove il confronto diceva che il calendario era cambiato
se cambiava una formazione, chiamava None un posto vuoto, e taceva su
penalita', ritiri e incontri a tavolino: rimettere la copia cambiava la
classifica senza dirlo."""

import copy
import json
from datetime import datetime

import pytest
from test_squadre import con_un_turno, gioca, giocatore, torneo_a_squadre

from gironi import SVIZZERO
from squadre import (
    aggiungi_la_penalita,
    aggiungi_la_squadra,
    assegna_a_tavolino,
    ritira_la_squadra,
    schiera,
    scrivi_il_risultato,
    squadra,
    togli_il_risultato,
    togli_la_squadra,
)

NIENTE = ["Turni, risultati, PGN, programmazioni, iscritti e ritiri restano gli stessi: cambiano solo altri dati del torneo."]


def _girone(numeri=None):
    """Quattro squadre, due scacchiere e una riserva, coi turni Alfa-Delta e
    Beta-Gamma, Delta-Gamma e Alfa-Beta, Beta-Delta e Gamma-Alfa."""
    from tournament import registra_il_girone

    torneo = torneo_a_squadre(4, 2, 3)
    registra_il_girone(torneo, numeri or {"S1": 1, "S2": 2, "S3": 3, "S4": 4})
    return torneo


def _cominciato():
    """Il girone col primo turno giocato, e la seconda scacchiera di
    Alfa-Beta, al turno 2, programmata."""
    torneo = _girone()
    turno = torneo["rounds"][0]
    for incontro in turno["team_matches"]:
        gioca(torneo, turno, incontro, ["1-0", "1/2-1/2"])
    turno["matches"][1]["pgn"] = "1. e4"
    torneo["rounds"][1]["matches"][3].update(is_scheduled=True, schedule_info={"date": "2026-12-10", "time": "21:00"})
    return torneo


def _sul_disco(torneo):
    """Il torneo come lo ha il file: senza la cache dei giocatori, e con le
    liste al posto degli insiemi."""
    return json.loads(json.dumps({k: v for k, v in torneo.items() if k != "players_dict"}, default=list))


def _righe(copia, attuale):
    from copie_di_sicurezza import confronta_torneo, righe_del_confronto_torneo

    return righe_del_confronto_torneo(confronta_torneo(_sul_disco(copia), _sul_disco(attuale)))


def _incontro(torneo, numero_turno, posto):
    turno = torneo["rounds"][numero_turno - 1]
    return turno, turno["team_matches"][posto - 1]


def _cambia_formazione(torneo):
    schiera(torneo, *_incontro(torneo, 2, 2), "S1", ["ALF01", "ALF03"])


def _manca_il_nero(torneo):
    schiera(torneo, *_incontro(torneo, 2, 2), "S1", ["ALF01", None])


def _manca_il_bianco(torneo):
    schiera(torneo, *_incontro(torneo, 2, 2), "S2", ["BET01", None])


def _un_altro_ha_giocato(torneo):
    """Al turno 1 la seconda scacchiera di Alfa l'ha giocata la riserva."""
    turno, incontro = _incontro(torneo, 1, 1)
    togli_il_risultato(torneo, turno["matches"][1])
    schiera(torneo, turno, incontro, "S1", ["ALF01", "ALF03"])
    scrivi_il_risultato(torneo, turno["matches"][1], "0-1")


def _tavolino(torneo):
    assegna_a_tavolino(torneo, *_incontro(torneo, 2, 1), "1-F")


def _tavolino_dopo_le_partite(torneo):
    assegna_a_tavolino(torneo, *_incontro(torneo, 1, 2), "F-1")


def _penalita(torneo):
    aggiungi_la_penalita(torneo, "S2", 1, "match", "telefono", 1)
    aggiungi_la_penalita(torneo, "S2", 1, "match", "telefono", 1)
    aggiungi_la_penalita(torneo, "S1", 0.5, "game", "ritardo", 2)


FORMAZIONE = ["Incontri che cambierebbero formazione: 1", "  T2, Alfa-Beta"]


class TestConfronto:
    @pytest.mark.parametrize(
        ("cambia", "se_e_oggi", "se_e_la_copia"),
        [
            # La programmazione della scacchiera resta, e non se ne parla.
            (_cambia_formazione, FORMAZIONE, FORMAZIONE),
            (
                _manca_il_nero,
                [*FORMAZIONE, "Risultati che si perderebbero: 1", "  T2, Beta2-posto vuoto: 1-F"],
                [*FORMAZIONE, "Risultati che tornerebbero: 1", "  T2, Beta2-posto vuoto: 1-F", "Programmazioni che si perderebbero: 1", "  T2, Beta2-Alfa2"],
            ),
            (
                _manca_il_bianco,
                [*FORMAZIONE, "Risultati che si perderebbero: 1", "  T2, posto vuoto-Alfa2: F-1"],
                [*FORMAZIONE, "Risultati che tornerebbero: 1", "  T2, posto vuoto-Alfa2: F-1", "Programmazioni che si perderebbero: 1", "  T2, Beta2-Alfa2"],
            ),
            (
                _un_altro_ha_giocato,
                [
                    "Incontri che cambierebbero formazione: 1",
                    "  T1, Alfa-Delta",
                    "Risultati che si perderebbero: 1",
                    "  T1, Delta2-Alfa3: 0-1",
                    "Risultati che tornerebbero: 1",
                    "  T1, Delta2-Alfa2: 1/2-1/2",
                ],
                [
                    "Incontri che cambierebbero formazione: 1",
                    "  T1, Alfa-Delta",
                    "Risultati che si perderebbero: 1",
                    "  T1, Delta2-Alfa2: 1/2-1/2",
                    "Risultati che tornerebbero: 1",
                    "  T1, Delta2-Alfa3: 0-1",
                    "PGN che si perderebbero: 1",
                    "  T1, Delta2-Alfa2",
                ],
            ),
            (
                _tavolino,
                ["Incontri a tavolino che si perderebbero: 1", "  T2, Delta-Gamma: 1-F", "Risultati che si perderebbero: 2", "  T2, Delta1-Gamma1: 1-F", "  T2, Gamma2-Delta2: F-1"],
                ["Incontri a tavolino che tornerebbero: 1", "  T2, Delta-Gamma: 1-F", "Risultati che tornerebbero: 2", "  T2, Delta1-Gamma1: 1-F", "  T2, Gamma2-Delta2: F-1"],
            ),
            # Le partite giocate restano, e cambia soltanto l'incontro.
            (
                _tavolino_dopo_le_partite,
                ["Incontri a tavolino che si perderebbero: 1", "  T1, Beta-Gamma: F-1"],
                ["Incontri a tavolino che tornerebbero: 1", "  T1, Beta-Gamma: F-1"],
            ),
            (
                _penalita,
                [
                    "Penalità che si perderebbero: 3",
                    "  Alfa: -0.5 in punti partita, turno 2: ritardo",
                    "  Beta: -1 in punti squadra, turno 1: telefono",
                    "  Beta: -1 in punti squadra, turno 1: telefono",
                ],
                [
                    "Penalità che tornerebbero: 3",
                    "  Alfa: -0.5 in punti partita, turno 2: ritardo",
                    "  Beta: -1 in punti squadra, turno 1: telefono",
                    "  Beta: -1 in punti squadra, turno 1: telefono",
                ],
            ),
        ],
    )
    def test_ogni_cambiamento_si_dice(self, cambia, se_e_oggi, se_e_la_copia):
        """se_e_oggi: il cambiamento c'e' oggi, e la copia non ce l'ha;
        se_e_la_copia: il contrario."""
        prima = _cominciato()
        dopo = copy.deepcopy(prima)
        cambia(dopo)
        assert _righe(prima, dopo) == se_e_oggi
        assert _righe(dopo, prima) == se_e_la_copia

    def test_due_penalita_uguali_si_contano(self):
        una, due = _cominciato(), _cominciato()
        for torneo, quante in ((una, 1), (due, 2)):
            for _volta in range(quante):
                aggiungi_la_penalita(torneo, "S2", 1, "match", "telefono", 1)
        assert _righe(una, due) == ["Penalità che si perderebbero: 1", "  Beta: -1 in punti squadra, turno 1: telefono"]
        assert _righe(due, una) == ["Penalità che tornerebbero: 1", "  Beta: -1 in punti squadra, turno 1: telefono"]

    def test_un_tavolino_rovesciato(self):
        uno, altro = _cominciato(), _cominciato()
        assegna_a_tavolino(uno, *_incontro(uno, 1, 2), "1-F")
        assegna_a_tavolino(altro, *_incontro(altro, 1, 2), "F-1")
        assert _righe(uno, altro) == ["Incontri a tavolino che cambierebbero: 1", "  T1, Beta-Gamma: F-1 diventa 1-F"]

    def test_il_ritiro_di_una_squadra(self):
        prima = _cominciato()
        dopo = copy.deepcopy(prima)
        ritira_la_squadra(dopo, "S4")
        assert _righe(prima, dopo)[:5] == ["Ritiri di squadra che si annullerebbero: 1", "  Delta", "Incontri a tavolino che si perderebbero: 2", "  T2, Delta-Gamma: F-1", "  T3, Beta-Delta: 1-F"]
        assert _righe(dopo, prima)[:2] == ["Ritiri di squadra che tornerebbero: 1", "  Delta"]

    def test_un_sorteggio_nuovo(self):
        """Con Alfa e Beta scambiate resta soltanto Delta-Gamma."""
        prima, dopo = _girone(), _girone({"S1": 2, "S2": 1, "S3": 3, "S4": 4})
        assert _righe(prima, dopo) == ["Incontri che cambierebbero squadre: 5"]

    def test_gli_stessi_incontri_in_un_altro_ordine(self):
        """Un turno rifatto con le stesse coppie, e numeri di partita nuovi,
        e' lo stesso turno."""
        uno, altro = torneo_a_squadre(4, 2, tipo=SVIZZERO), torneo_a_squadre(4, 2, tipo=SVIZZERO)
        altro["next_match_id"] = 21
        turno_uno, turno_altro = con_un_turno(uno, (("S1", "S2"), ("S3", "S4"))), con_un_turno(altro, (("S3", "S4"), ("S1", "S2")))
        gioca(uno, turno_uno, turno_uno["team_matches"][0], ["1-0", "0-1"])
        gioca(altro, turno_altro, turno_altro["team_matches"][1], ["1-0", "0-1"])
        assert _righe(uno, altro) == NIENTE
        gioca(uno, turno_uno, turno_uno["team_matches"][1], ["1-0", "0-1"])
        assert _righe(uno, altro) == ["Risultati che tornerebbero: 2", "  T1, Gamma1-Delta1: 1-0", "  T1, Delta2-Gamma2: 0-1"]

    def test_squadre_in_piu_e_in_meno(self):
        prima = torneo_a_squadre(3, 2)
        dopo = copy.deepcopy(prima)
        togli_la_squadra(dopo, "S3")
        assert _righe(prima, dopo) == ["Squadre che tornerebbero: 1", "  Gamma", "Iscritti che tornerebbero: 2", "  Gamma1 Nome1", "  Gamma2 Nome2"]
        assert _righe(dopo, prima)[:2] == ["Squadre che sparirebbero: 1", "  Gamma"]

    def test_l_identificativo_riusato(self):
        """Tolta Beta, la squadra nuova prende il suo S2: sono due squadre
        diverse. Una che ha cambiato nome, o tutti i giocatori, e' la stessa."""
        prima = torneo_a_squadre(2, 2)
        dopo = copy.deepcopy(prima)
        togli_la_squadra(dopo, "S2")
        assert aggiungi_la_squadra(dopo, "Omega", "", [giocatore("Omega", n) for n in (1, 2)])["id"] == "S2"
        assert _righe(prima, dopo)[:4] == ["Squadre che sparirebbero: 1", "  Omega", "Squadre che tornerebbero: 1", "  Beta"]
        rinominata = copy.deepcopy(prima)
        squadra(rinominata, "S2")["name"] = "Omega"
        assert _righe(prima, rinominata) == NIENTE

    def test_una_copia_di_quando_era_individuale(self):
        """Nessuna partita e' la stessa, e nessuna si confronta."""
        from test_copie_di_sicurezza import _partita, _torneo

        individuale = _torneo(turni=[{"round": 1, "matches": [_partita(1, 1, "G1", "G2", "1-0"), _partita(2, 1, "G3", None, "BYE")]}])
        righe = _righe(individuale, _cominciato())
        assert righe[:6] == ["Turni che si perderebbero: 2, 3", "Squadre che sparirebbero: 4", "  Alfa", "  Beta", "  Delta", "  Gamma"]
        assert "  T1, Cognome1-Cognome2: 1-0" in righe
        assert "Risultati che si perderebbero: 4" in righe
        assert not any("None" in riga for riga in righe + _righe(_cominciato(), individuale))

    def test_una_copia_uguale(self):
        assert _righe(_cominciato(), _cominciato()) == ["La copia è uguale allo stato attuale."]


class TestRiassunto:
    @staticmethod
    def _copia(tmp_path, torneo):
        from copie_di_sicurezza import descrivi_copia

        percorso = tmp_path / "Tornello - Squadre_chiusura_torneo_20261205_210000.json"
        percorso.write_text(json.dumps(_sul_disco(torneo)), encoding="utf-8")
        return descrivi_copia(str(percorso))

    def test_le_scacchiere_si_contano_tutte(self, tmp_path):
        """Anche quelle con un posto vuoto, che col Nero assente passavano per
        un bye."""
        from copie_di_sicurezza import contenuto_breve, dettagli_della_copia

        torneo = _cominciato()
        assert contenuto_breve(self._copia(tmp_path, torneo)) == "T1/3, 4/12 ris., 12 gioc., 4 squadre"
        _manca_il_nero(torneo)
        ritira_la_squadra(torneo, "S4")
        copia = self._copia(tmp_path, torneo)
        assert contenuto_breve(copia) == "T1/3, 9/12 ris., 12 gioc., 4 squadre, 1 rit."
        righe = dettagli_della_copia(copia, datetime(2026, 12, 6, 21, 0, 0))
        inizio = righe.index("Giocatori: 12")
        assert righe[inizio - 1 : inizio + 4] == ["Risultati: 9 su 12", "Giocatori: 12", "Squadre: 4", "Squadre ritirate: 1", "File:"]
        assert all(len(riga) <= 40 for riga in righe if riga != copia.nome)

    def test_in_preparazione(self, tmp_path):
        from copie_di_sicurezza import contenuto_breve

        for quante, attesa in ((1, "1 squadra"), (0, "0 squadre"), (3, "3 squadre")):
            torneo = torneo_a_squadre(quante, 2)
            assert contenuto_breve(self._copia(tmp_path, torneo)) == f"in preparazione, {2 * quante} gioc., {attesa}"

    def test_un_torneo_individuale_resta_com_era(self, tmp_path):
        from test_copie_di_sicurezza import _torneo

        from copie_di_sicurezza import contenuto_breve, dettagli_della_copia

        torneo = _torneo()
        torneo["players"][0]["withdrawn"] = True
        copia = self._copia(tmp_path, torneo)
        assert contenuto_breve(copia) == "in preparazione, 4 gioc., 1 rit."
        righe = dettagli_della_copia(copia, datetime(2026, 12, 6))
        assert "Ritirati: 1" in righe and not any(riga.startswith("Squadre") for riga in righe)

    @pytest.mark.parametrize("rovinate", [None, {}, ["S1"], [{"name": "Alfa"}]])
    def test_senza_le_squadre_non_si_rimette(self, tmp_path, rovinate):
        from copie_di_sicurezza import percorsi_del_programma, prepara_ripristino

        torneo = _cominciato()
        torneo["teams"] = rovinate
        percorso = tmp_path / "copia.json"
        percorso.write_text(json.dumps(_sul_disco(torneo)), encoding="utf-8")
        assert prepara_ripristino(str(percorso), percorsi_del_programma()).rifiuto == "La copia non ha l'elenco delle squadre."
