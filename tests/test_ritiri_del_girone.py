# Prove dei ritiri da un girone all'italiana, tappa 6 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Il ritiro da un girone segue il C.05 dell'Handbook FIDE, articolo 6.6: le
partite che mancano le vincono a forfait gli avversari, e sotto la meta' delle
partite giocate il giocatore esce dalla classifica con tutti i suoi risultati,
che restano validi per l'Elo. Contano soltanto le partite finite sulla
scacchiera, e il ritiro si puo' annullare (decisioni di Gabriele del 22
dicembre 2026). Prima i dati, poi la finestra principale vera, mai mostrata."""

import copy
import glob
import os
import random

import pytest
from test_avvio_del_girone import _apri, _nel_file
from test_canc_nell_albero import _canc, _domande
from test_canc_nell_albero import _voce as _voce_con
from test_correzioni_del_girone import (  # noqa: F401 - fixture
    _scelta,
    _senza_numeri,
    _voce_del_turno,
    _voce_della_partita,
    momenti,
    report,
)
from test_numeri_delle_scacchiere import _finestra_del_risultato
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_risultati_del_girone import _avviato, _dettagli, _gioca, _partite, _punti

from gironi import ANDATA, ANDATA_E_RITORNO, fuori_classifica, giocate_e_previste, turno_completo

PUNTI = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5), "1-F": (1.0, 0.0), "F-1": (0.0, 1.0), "0-0F": (0.0, 0.0)}


def _pronto(quanti, tipo=ANDATA, **altro):
    """Un girone avviato, da usare senza la finestra."""
    torneo = _avviato(quanti, tipo, **altro)
    torneo["players_dict"] = {p["id"]: p for p in torneo["players"]}
    return torneo


def _registra(torneo, partita, risultato):
    from tournament import _apply_match_result_to_players, aggiorna_il_girone

    _apply_match_result_to_players(torneo, partita, risultato, *PUNTI[risultato])
    aggiorna_il_girone(torneo)


def _di(torneo, chi):
    return [m for m in _partite(torneo) if chi in (m["white_player_id"], m["black_player_id"])]


def _fra(torneo, uno, altro):
    return next(m for m in _di(torneo, uno) if altro in (m["white_player_id"], m["black_player_id"]))


def _risultato(torneo, uno, altro, punti):
    """Fra uno e altro, coi colori del calendario; punti sono quelli di uno."""
    partita = _fra(torneo, uno, altro)
    if punti == 0.5:
        _registra(torneo, partita, "1/2-1/2")
    else:
        _registra(torneo, partita, "1-0" if (partita["white_player_id"] == uno) == (punti == 1) else "0-1")


def _punti_attesi(torneo):
    """Contati qui dalle partite: con chi e' fuori classifica niente punti, e
    il riposo coi suoi punti nei turni completi."""
    ritirati = {p["id"] for p in torneo["players"] if p["withdrawn"]}
    fuori = set()
    for chi in ritirati:
        partite = _di(torneo, chi)
        if 2 * sum(m["result"] in ("1-0", "0-1", "1/2-1/2") for m in partite) < len(partite):
            fuori.add(chi)
    attesi = {p["id"]: 0.0 for p in torneo["players"]}
    for turno in torneo["rounds"]:
        for partita in turno["matches"]:
            bianco, nero = partita["white_player_id"], partita["black_player_id"]
            if nero is None:
                if turno_completo(turno) and bianco not in fuori:
                    attesi[bianco] += torneo["bye_value"]
            elif partita["result"] and not fuori & {bianco, nero}:
                per_il_bianco, per_il_nero = PUNTI[partita["result"]]
                attesi[bianco] += per_il_bianco
                attesi[nero] += per_il_nero
    return attesi


class TestSoglia:
    @pytest.mark.parametrize(
        ("quanti", "tipo", "giocate", "resta"),
        [
            (5, ANDATA, 0, False),
            (5, ANDATA, 1, False),
            (5, ANDATA, 2, True),
            (6, ANDATA, 2, False),
            (6, ANDATA, 3, True),
            (4, ANDATA_E_RITORNO, 2, False),
            (4, ANDATA_E_RITORNO, 3, True),
        ],
    )
    def test_la_meta_delle_partite(self, quanti, tipo, giocate, resta):
        """Prima del turno 1, appena sotto, alla meta' esatta e appena
        sopra."""
        from tournament import ritira_dal_girone

        torneo = _pronto(quanti, tipo, bye_value=1.0)
        chi = torneo["players"][0]["id"]
        for partita in _di(torneo, chi)[:giocate]:
            _registra(torneo, partita, "1-0")
        mancano = len(_di(torneo, chi)) - giocate

        assert ritira_dal_girone(torneo, chi) == mancano

        assert giocate_e_previste(torneo, chi) == (giocate, giocate + mancano)
        assert fuori_classifica(torneo) == (frozenset() if resta else {chi})
        assert all(m["result"] for m in _di(torneo, chi))
        assert sum(bool(m.get("forfeit_by_withdrawal")) for m in _partite(torneo)) == mancano
        assert _punti(torneo) == _punti_attesi(torneo)

    @pytest.mark.parametrize("forfait", ["1-F", "F-1", "0-0F"])
    def test_i_forfait_di_prima_non_contano(self, forfait):
        """Due partite chiuse su quattro, ma una sola sulla scacchiera."""
        from tournament import ritira_dal_girone

        torneo = _pronto(5)
        chi = torneo["players"][0]["id"]
        _registra(torneo, _di(torneo, chi)[0], "1-0")
        _registra(torneo, _di(torneo, chi)[1], forfait)
        assert ritira_dal_girone(torneo, chi) == 2
        assert giocate_e_previste(torneo, chi) == (1, 4) and fuori_classifica(torneo) == {chi}

    def test_chi_vince(self):
        """Il forfait lo da' chi si ritira, bianco o nero che sia; il punto
        c'e' solo se resta in classifica."""
        from tournament import ritira_dal_girone

        torneo = _pronto(5)
        chi = torneo["players"][0]["id"]
        for partita in _di(torneo, chi)[:2]:
            _registra(torneo, partita, "1/2-1/2")
        ritira_dal_girone(torneo, chi)
        for partita in _di(torneo, chi)[2:]:
            assert partita["result"] == ("F-1" if partita["white_player_id"] == chi else "1-F")
        punti = _punti(torneo)
        assert punti.pop(chi) == 1.0 and sorted(punti.values()) == [0.5, 0.5, 1.0, 1.0]

    def test_in_uno_svizzero_nessuno_e_fuori(self):
        torneo = _pronto(4)
        torneo["players"][0]["withdrawn"] = True
        assert fuori_classifica(torneo) == {torneo["players"][0]["id"]}
        assert fuori_classifica({**torneo, "tournament_type": "swiss"}) == frozenset()


class TestPiuRitirati:
    def test_fra_due_ritirati_e_doppio_forfait(self):
        from tournament import annulla_il_ritiro, ritira_dal_girone

        torneo = _pronto(4)
        primo, secondo = (p["id"] for p in torneo["players"][:2])
        fra_loro = _fra(torneo, primo, secondo)
        ritira_dal_girone(torneo, primo)
        assert fra_loro["result"] in ("1-F", "F-1")
        # Le due partite sue ancora da giocare, e quella col primo che cambia.
        assert ritira_dal_girone(torneo, secondo) == 3
        assert fra_loro["result"] == "0-0F" and fra_loro["forfeit_by_withdrawal"]
        # Il primo rientra: la partita col secondo la vince lui.
        annulla_il_ritiro(torneo, primo)
        assert fra_loro["result"] == ("1-F" if fra_loro["white_player_id"] == primo else "F-1")
        assert [m["result"] for m in _di(torneo, primo) if m is not fra_loro] == [None, None]

    @pytest.mark.parametrize(("quanti", "tipo", "riposo"), [(5, ANDATA, 1.0), (6, ANDATA, 0.0), (4, ANDATA_E_RITORNO, 0.0), (5, ANDATA_E_RITORNO, 0.5)])
    def test_conta_lo_stato_e_non_la_strada(self, quanti, tipo, riposo):
        """Ritiri e annullamenti a caso: alla fine il torneo e' quello che si
        ha registrando i risultati e poi i soli ritiri rimasti."""
        from tournament import annulla_il_ritiro, ritira_dal_girone

        caso = random.Random(6)
        for _giro in range(12):
            base = _pronto(quanti, tipo, bye_value=riposo)
            for partita in _partite(base):
                if caso.random() < 0.5:
                    _registra(base, partita, caso.choice(list(PUNTI)))
            torneo = copy.deepcopy(base)
            ritirati = set()
            for _passo in range(8):
                chi = caso.choice(torneo["players"])["id"]
                (annulla_il_ritiro if chi in ritirati else ritira_dal_girone)(torneo, chi)
                ritirati ^= {chi}
                assert _punti(torneo) == _punti_attesi(torneo)
            for chi in sorted(ritirati):
                ritira_dal_girone(base, chi)
            assert _senza_numeri(torneo) == _senza_numeri(base)

    def test_l_annullamento_rimette_tutto(self):
        """Risultati, programmazione e PGN sono quelli di prima del ritiro; il
        forfait che aveva dato l'arbitro resta."""
        from tournament import annulla_il_ritiro, ritira_dal_girone

        torneo = _pronto(5, bye_value=1.0)
        chi = torneo["players"][2]["id"]
        prima, seconda, terza, _quarta = _di(torneo, chi)
        _registra(torneo, prima, "1-0")
        _registra(torneo, seconda, "F-1")
        terza.update(is_scheduled=True, schedule_info={"date": "2026-12-09", "time": "21:00"})
        com_era = _senza_numeri(torneo)
        ritira_dal_girone(torneo, chi)
        assert terza["result"] and not terza["is_scheduled"]
        assert annulla_il_ritiro(torneo, chi) == 2
        assert _senza_numeri(torneo) == com_era
        assert not torneo["players_dict"][chi]["withdrawn"] and torneo["players_dict"][chi]["final_rank"] is None


class TestClassifica:
    @pytest.fixture
    def quattro(self):
        """A batte B, B batte C, C patta con A; D ha battuto A e si ritira:
        una partita su tre."""
        from tournament import ritira_dal_girone

        torneo = _pronto(4)
        a, b, c, d = (p["id"] for p in torneo["players"])
        _risultato(torneo, a, b, 1)
        _risultato(torneo, b, c, 1)
        _risultato(torneo, c, a, 0.5)
        _risultato(torneo, d, a, 1)
        assert _punti(torneo) == {a: 1.5, b: 1.0, c: 0.5, d: 1.0}
        ritira_dal_girone(torneo, d)
        return torneo, a, b, c, d

    def test_calcolata_a_mano(self, quattro):
        """Senza D: SB di A e' 1 per il punto di B piu' mezzo per la meta' di
        C; il massimo e' 2, e il Koya conta chi ha almeno un punto."""
        from spareggi_gironi import classifica_del_girone

        torneo, a, b, c, d = quattro
        assert _punti(torneo) == {a: 1.5, b: 1.0, c: 0.5, d: 0.0}
        gruppi, valori = classifica_del_girone(torneo, [{"key": k} for k in ("DE", "WIN", "SB", "KS")])
        assert [[g["id"] for g in gruppo] for gruppo in gruppi] == [[a], [b], [c], [d]]
        assert valori == {a: [0, 1, 1.25, 1], b: [0, 1, 0.5, 0], c: [0, 0, 0.75, 0.5], d: [0, 0, 0, 0]}

    def test_valore_di_un_giocatore_solo(self, quattro):
        from spareggi_gironi import valore_dello_spareggio

        torneo, a, _b, _c, d = quattro
        assert valore_dello_spareggio(a, torneo, "SB") == 1.25
        assert valore_dello_spareggio(d, torneo, "SB") == 0.0 == valore_dello_spareggio(d, torneo, "DE")

    def test_nel_file(self, quattro):
        """In fondo, senza posizione e senza spareggi, con una riga che dice
        perche'; gli altri numerati di seguito."""
        from reports import get_standings_text

        torneo, *_chi = quattro
        righe = get_standings_text(torneo).splitlines()
        nomi = [p["last_name"] for p in torneo["players"]]
        posti = [r for r in righe if any(f"{n}, " in r for n in nomi)]
        assert [next(n for n in nomi if n in r) for r in posti] == nomi
        assert [r.split()[0] for r in posti] == ["1", "2", "3", "RIT"]
        assert posti[3].endswith("[RITIRATO]") and "  0.0 " in posti[3]
        nota = f"Ritirati fuori classifica, con meno della metà delle partite giocate: {nomi[3]} {torneo['players'][3]['first_name']}. Le partite con loro"
        assert sum(r.startswith(nota) for r in righe) == 1

    def test_dalla_meta_in_su_resta_al_suo_posto(self, quattro):
        """Con due partite su tre D tiene i suoi punti e il suo posto, da
        ritirato, e la riga dei fuori classifica non c'e'."""
        from reports import get_standings_text
        from tournament import annulla_il_ritiro, ritira_dal_girone

        torneo, a, b, c, d = quattro
        annulla_il_ritiro(torneo, d)
        _risultato(torneo, d, b, 1)
        ritira_dal_girone(torneo, d)
        assert _punti(torneo) == {a: 1.5, b: 1.0, c: 1.5, d: 2.0}
        testo = get_standings_text(torneo)
        assert "fuori classifica" not in testo
        prima = next(r for r in testo.splitlines() if "[RITIRATO]" in r)
        assert prima.split()[0] == "RIT" and testo.index(prima) < testo.index(torneo["players"][0]["last_name"] + ",")

    def test_l_elo_non_cambia(self, quattro):
        """Per l'Elo contano le stesse partite di prima del ritiro."""
        from stats import calculate_elo_change, calculate_performance_rating
        from tournament import annulla_il_ritiro

        torneo, *chi = quattro

        def numeri():
            tutti = torneo["players_dict"]
            return [(calculate_elo_change({**tutti[p], "k_factor": 20}, tutti), calculate_performance_rating(tutti[p], tutti)) for p in chi]

        col_ritiro = numeri()
        annulla_il_ritiro(torneo, chi[3])
        assert numeri() == col_ritiro and col_ritiro[3][0] > 0

    @pytest.mark.parametrize("quanti", [5, 6])
    def test_il_massimo_dei_punti(self, quanti):
        """Con dispari iscritti il riposo resta a tutti, anche fuori uno; con
        pari nessuno lo ha, anche se in classifica restano in dispari."""
        from spareggi_gironi import punti_possibili, torneo_della_classifica
        from tournament import ritira_dal_girone

        torneo = _pronto(quanti, bye_value=1.0)
        assert punti_possibili(torneo) == 5
        ritira_dal_girone(torneo, torneo["players"][0]["id"])
        assert punti_possibili(torneo_della_classifica(torneo)) == 4

    def test_la_copia_non_tocca_il_torneo(self, quattro):
        from spareggi_gironi import torneo_della_classifica

        torneo, *_chi = quattro
        prima = copy.deepcopy(torneo)
        ridotto = torneo_della_classifica(torneo)
        assert len(ridotto["players"]) == 3 and torneo == prima
        assert torneo_della_classifica(ridotto) is ridotto


class TestFormaDelFile:
    def test_il_segno_solo_dove_serve(self):
        from models import Match

        partita = {"id": 1, "round": 1, "white_player_id": "A", "black_player_id": "B", "result": "1-F", "is_scheduled": False}
        assert Match.from_dict(partita).to_dict() == partita
        segnata = {**partita, "forfeit_by_withdrawal": True}
        assert Match.from_dict(segnata).to_dict() == segnata


def _voce_del_giocatore(principale, chi):  # noqa: F811
    return _voce_con(principale, action="show_player_detail", filepath=principale.active_filename, player={"id": chi})


class TestCancSulGiocatore:
    def test_ritira_e_annulla(self, principale, suoni, monkeypatch, cestino_finto, report):  # noqa: F811
        """La domanda dice tutto prima; dopo, i turni completati dai forfait
        hanno il file dei dettagli, e l'annullamento li rimanda nel
        cestino."""
        percorso = _apri(principale, _avviato(5, bye_value=1.0, custom_save_path=str(report)))
        torneo = principale.current_tournament
        chi = torneo["players"][0]["id"]
        _gioca(principale, [m for m in _partite(torneo) if m not in _di(torneo, chi)[1:]])
        prima, dettagli = _senza_numeri(torneo), _dettagli(report)
        principale.populate_tree()
        domande = _domande(monkeypatch)
        suoni.clear()

        _canc(principale, _voce_del_giocatore(principale, chi))

        (domanda,) = domande.aperte
        assert domanda.titolo == "Ritiro dal torneo" and domanda.domanda and domanda.no_predefinito
        assert domanda.testo.split("\n\n") == [
            "Vuoi ritirare Alfieri Nome0 dal torneo Girone? Partite giocate sulla scacchiera: 1 su 4.",
            "È meno della metà: esce dalla classifica, e le sue partite non danno punti a nessuno, nemmeno quelle già giocate, che restano valide per l'Elo.",
            "Partite ancora da giocare, che gli avversari vincono a forfait: 3.",
            "Se è un errore, il ritiro si annulla con CANC sul suo nome, fra gli iscritti.",
            "Il pulsante predefinito è No.",
        ]
        assert principale.last_status_msg == "Alfieri Nome0 ritirato. Partite chiuse a forfait: 3."
        assert suoni == ["ritiro_giocatore"]
        assert _punti(torneo) == _punti_attesi(torneo)
        assert sorted(_dettagli(report)) == [1, 2, 3, 4, 5]
        nel_file = _nel_file(percorso)
        assert sum(m.get("forfeit_by_withdrawal", False) for m in _partite(nel_file)) == 3 and _punti(nel_file) == _punti(torneo)
        assert "Stato: Ritirato dal torneo e fuori classifica" in _scheda(principale, chi)
        assert _scelta(principale)["action"] == "show_players"

        domande = _domande(monkeypatch)
        suoni.clear()
        _canc(principale, _voce_del_giocatore(principale, chi))

        (domanda,) = domande.aperte
        assert domanda.titolo == "Annulla ritiro" and domanda.domanda and domanda.no_predefinito
        assert domanda.testo.startswith("Alfieri Nome0 è ritirato dal torneo Girone. Vuoi annullare il ritiro?\n\nPartite chiuse dal ritiro: 3.")
        assert principale.last_status_msg == "Ritiro annullato: Alfieri Nome0 è di nuovo nel torneo."
        assert suoni == ["cancellato"]
        assert _senza_numeri(torneo) == prima == _senza_numeri(_nel_file(percorso))
        assert _dettagli(report) == dettagli
        assert "Stato: Attivo nel torneo" in _scheda(principale, chi)

    def test_con_no_non_cambia_niente(self, principale, suoni, monkeypatch):  # noqa: F811
        import wx

        percorso = _apri(principale, _avviato(4))
        chi = principale.current_tournament["players"][1]["id"]
        prima = _nel_file(percorso)
        _domande(monkeypatch, wx.ID_NO)
        _canc(principale, _voce_del_giocatore(principale, chi))
        assert _nel_file(percorso) == prima
        principale.withdraw_player(chi)
        ritirato = _nel_file(percorso)
        _domande(monkeypatch, wx.ID_NO)
        principale.populate_tree()
        _canc(principale, _voce_del_giocatore(principale, chi))
        assert _nel_file(percorso) == ritirato and principale.current_tournament["players"][1]["withdrawn"]

    def test_la_domanda_dalla_meta_in_su_e_col_secondo_ritirato(self, principale, suoni, monkeypatch):  # noqa: F811
        _apri(principale, _avviato(5))
        torneo = principale.current_tournament
        primo, secondo = (p["id"] for p in torneo["players"][:2])
        _gioca(principale, [m for m in _di(torneo, secondo) if m is not _fra(torneo, primo, secondo)])
        principale.withdraw_player(primo)
        testo = principale._domanda_del_ritiro_dal_girone(secondo)
        assert "3 su 4.\n\nÈ almeno la metà: i suoi risultati restano validi in classifica, e i forfait danno il punto agli avversari." in testo
        assert "vincono a forfait: 0." in testo
        assert "Partite con chi si è già ritirato, che diventano un doppio forfait: 1." in testo


def _scheda(principale, chi):  # noqa: F811
    principale.show_player_detail_verbose(principale.current_tournament["players_dict"][chi])
    return principale.main_text.GetValue()


class TestCancSullePartite:
    def test_la_partita_di_un_ritirato_resta(self, principale, suoni, monkeypatch, momenti, cestino_finto):  # noqa: F811
        """Ne' da sola ne' col suo turno; il messaggio dice la strada."""
        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        chi = torneo["players"][0]["id"]
        _gioca(principale, _partite(torneo, 1))
        principale.withdraw_player(chi)
        principale.populate_tree()
        partita = next(m for m in _partite(torneo, 1) if m in _di(torneo, chi))
        domande = _domande(monkeypatch)
        _canc(principale, _voce_della_partita(principale, 1, partita))
        assert domande.aperte[0].titolo == "Giocatore ritirato" and not domande.aperte[0].domanda
        assert "perché Alfieri Nome0 è ritirato dal torneo. Per correggerlo annulla prima il ritiro" in domande.aperte[0].testo
        assert "Time Machine" not in domande.aperte[0].testo

        domande = _domande(monkeypatch)
        _canc(principale, _voce_del_turno(principale, 1))
        assert "Risultati da togliere: 1." in domande.aperte[0].testo
        assert "Restano i risultati delle partite con un giocatore ritirato: 1." in domande.aperte[0].testo
        assert sum(m["result"] is not None for m in _partite(torneo, 1)) == 1 and partita["result"]

        domande = _domande(monkeypatch)
        _canc(principale, _voce_del_turno(principale, 2))
        assert "sono soltanto di partite con un giocatore ritirato" in domande.aperte[0].testo

    def test_la_preparazione_dimentica_i_ritiri(self, principale, suoni, monkeypatch, momenti):  # noqa: F811
        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        principale.withdraw_player(torneo["players"][0]["id"])
        principale.populate_tree()
        _domande(monkeypatch)
        principale.on_rollback_round(None)
        torneo = principale.current_tournament
        assert torneo["rounds"] == [] and len(torneo["players"]) == 4 and not any(p["withdrawn"] for p in torneo["players"])


class TestFinestraDelRisultato:
    def test_ritira_giocatore(self, principale, suoni, monkeypatch):  # noqa: F811
        """Una domanda sola; la partita aperta l'ha gia' chiusa il ritiro, il
        cursore ci resta, e la barra di stato dice il ritiro."""
        import wx

        from gui.dialogs import result_dialog

        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        partita = _partite(torneo, 2)[0]
        chi = partita["black_player_id"]
        _finestra_del_risultato(monkeypatch, wx.ID_OK)
        apri = result_dialog.ResultDialog.__init__

        def con_il_ritiro(finestra, *a, **k):
            apri(finestra, *a, **k)
            finestra.selected_action, finestra.withdrawn_player_id = "withdraw", chi

        monkeypatch.setattr(result_dialog.ResultDialog, "__init__", con_il_ritiro)
        domande = _domande(monkeypatch)
        suoni.clear()
        principale.on_activate_match(partita)
        assert [d.titolo for d in domande.aperte] == ["Ritiro dal torneo"]
        assert partita["result"] == "1-F" and partita["forfeit_by_withdrawal"]
        assert suoni == ["ritiro_giocatore"]
        assert principale.last_status_msg.endswith("ritirato. Partite chiuse a forfait: 3.")
        assert _scelta(principale)["match"]["id"] == partita["id"]

    def test_dopo_un_forfait_una_domanda_sola(self, principale, suoni, monkeypatch):  # noqa: F811
        """Con Si' chi ha dato il forfait si ritira, e quel forfait resta
        dell'arbitro: annullando il ritiro non torna da giocare."""
        import wx

        from tournament import annulla_il_ritiro

        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        partita = _partite(torneo, 1)[0]
        chi = partita["white_player_id"]
        _finestra_del_risultato(monkeypatch, wx.ID_OK, "F-1")
        domande = _domande(monkeypatch)
        principale.on_activate_match(partita)
        assert [d.titolo for d in domande.aperte] == ["Ritiro dal torneo"]
        assert "Partite giocate sulla scacchiera: 0 su 3." in domande.aperte[0].testo and domande.aperte[0].no_predefinito
        assert torneo["players_dict"][chi]["withdrawn"] and "forfeit_by_withdrawal" not in partita
        assert principale.last_status_msg.endswith("ritirato. Partite chiuse a forfait: 2.")
        annulla_il_ritiro(torneo, chi)
        assert partita["result"] == "F-1" and sum(m["result"] is not None for m in _partite(torneo)) == 1

    def test_dopo_un_forfait_con_no(self, principale, suoni, monkeypatch):  # noqa: F811
        import wx

        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        _finestra_del_risultato(monkeypatch, wx.ID_OK, "F-1")
        _domande(monkeypatch, wx.ID_NO)
        principale.on_activate_match(_partite(torneo, 1)[0])
        assert not any(p["withdrawn"] for p in torneo["players"])
        assert principale.last_status_msg == "Risultato registrato: F-1."

    def test_il_risultato_di_un_ritirato_non_si_cambia(self, principale, suoni, monkeypatch):  # noqa: F811
        """Nel turno ancora aperto si cambiano le altre partite."""
        import wx

        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        chi = torneo["players"][0]["id"]
        principale.withdraw_player(chi)
        aperte = _finestra_del_risultato(monkeypatch, wx.ID_CANCEL)
        for partita in _partite(torneo, 1):
            principale.on_activate_match(partita)
        assert [a["disable_result_change"] for a in aperte] == [m in _di(torneo, chi) for m in _partite(torneo, 1)]


class TestFinalizza:
    @pytest.mark.parametrize("giocate", [1, 3])
    def test_con_un_ritirato(self, principale, suoni, monkeypatch, cestino_finto, giocate):  # noqa: F811
        """Fuori classifica o no: posizioni, storico e partite per l'Elo."""
        import finalizzazione
        from db_players import load_players_db

        _apri(principale, _avviato(6))
        torneo = principale.current_tournament
        chi = torneo["players"][2]["id"]
        _gioca(principale, _di(torneo, chi)[:giocate])
        principale.withdraw_player(chi)
        _gioca(principale, [m for m in _partite(torneo) if m["result"] is None])
        punti = _punti(torneo)
        assert punti == _punti_attesi(torneo)
        _domande(monkeypatch)

        principale.on_finalize_tournament(None)

        assert principale.current_tournament is None
        (archiviato,) = glob.glob(os.path.join(finalizzazione.ARCHIVED_TOURNAMENTS_DIR, "**", "Tornello - Girone*.json"), recursive=True)
        finito = _nel_file(archiviato)
        assert _punti(finito) == punti
        posizioni = {p["id"]: p["final_rank"] for p in finito["players"]}
        assert posizioni.pop(chi) == "RIT" and min(posizioni.values()) == 1
        database = load_players_db()
        assert database[chi]["games_played"] == giocate
        assert sum(database[p]["games_played"] for p in posizioni) == 5 * 4 + giocate
        (classifica,) = glob.glob(os.path.join(finalizzazione.ARCHIVED_TOURNAMENTS_DIR, "**", "*Classifica*.txt"), recursive=True)
        with open(classifica, encoding="utf-8-sig") as file:
            testo = file.read()
        assert ("fuori classifica" in testo) == (giocate == 1)
        assert "non erano salvat" not in testo
