# Prove del tabellone e delle statistiche dei gironi, tappa 8 della issue 92.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).

"""Il tabellone incrociato di un girone e le sue statistiche: nell'albero, nel
file della classifica e nel resoconto del turno corrente. La griglia si rilegge
qui cella per cella, e si confronta con le partite."""

import random

import pytest
from test_avvio_del_girone import _apri, _figlie, _torneo
from test_numeri_nel_file import (  # noqa: F401 - fixture
    finestre,
    principale,
    suoni,
)
from test_risultati_del_girone import _avviato, _partite
from test_ritiri_del_girone import _di

from gironi import ANDATA, ANDATA_E_RITORNO, SVIZZERO
from tabellone import righe_del_tabellone, righe_delle_statistiche
from tabellone import testo_del_tabellone as tutto_il_tabellone

ESITI = ("1-0", "0-1", "1/2-1/2", "1-F", "F-1", "0-0F")
# I segni attesi, per chi ha il Bianco e per chi ha il Nero.
DEL_BIANCO = dict(zip((*ESITI, None), "10=+FF*", strict=True))
DEL_NERO = dict(zip((*ESITI, None), "01=F+F*", strict=True))


def _griglia(torneo):
    """Le celle della griglia, per coppia di numeri, e le sue righe. Le
    colonne si leggono dalla riga dei numeri, in fondo a ciascuno."""
    celle, righe, colonne = {}, [], {}
    quanti = len(torneo["players"])
    # Le righe che spiegano, poi l'elenco dei giocatori, poi i blocchi.
    dopo = righe_del_tabellone(torneo)[(4 if torneo["tournament_type"] == ANDATA_E_RITORNO else 3) + quanti :]
    for riga in dopo:
        righe.append(riga)
        if riga.startswith(" " * 16):
            colonne = {}
            for numero in riga.split():
                fine = riga.index(f" {numero}", max(colonne, default=0)) + 1 + len(numero)
                colonne[fine] = int(numero)
            continue
        chi, prima = int(riga[:3]), 16
        for fine, contro in colonne.items():
            assert (chi, contro) not in celle
            celle[chi, contro] = riga[prima:fine].strip()
            prima = fine
        assert prima == len(riga)
    return celle, righe


class TestGriglia:
    @pytest.mark.parametrize("tipo", [ANDATA, ANDATA_E_RITORNO])
    @pytest.mark.parametrize("quanti", [3, 8, 9, 14])
    def test_ogni_cella_dice_la_sua_partita(self, quanti, tipo):
        torneo = _avviato(quanti, tipo)
        caso = random.Random(quanti)
        for partita in _partite(torneo):
            partita["result"] = caso.choice((*ESITI, None))
        numeri = {p["id"]: p["draw_number"] for p in torneo["players"]}
        attese = {(n, n): "X" for n in numeri.values()}
        for partita in sorted(_partite(torneo), key=lambda m: m["round"]):
            bianco, nero = numeri[partita["white_player_id"]], numeri[partita["black_player_id"]]
            attese[bianco, nero] = attese.get((bianco, nero), "") + DEL_BIANCO[partita["result"]]
            attese[nero, bianco] = attese.get((nero, bianco), "") + DEL_NERO[partita["result"]]
        celle, righe = _griglia(torneo)
        assert celle == attese
        # Quaranta celle al massimo, e otto colonne per blocco.
        assert max(map(len, righe)) <= 40
        assert len(righe) == (quanti + 1) * -(-quanti // 8)
        assert not any("---" in r or "===" in r or not r.strip() for r in righe)

    def test_col_numero_cento(self):
        """Una cella in piu' per colonna, e ancora quaranta in tutto."""
        torneo = _avviato(100)
        celle, righe = _griglia(torneo)
        assert len(celle) == 100 * 100 and max(map(len, righe)) <= 40
        assert celle[100, 100] == "X" and celle[100, 1] == celle[1, 100] == "*"

    def test_i_segni_sono_spiegati(self):
        testo = "\n".join(righe_del_tabellone(_avviato(4, ANDATA_E_RITORNO)))
        for segno in "1=0+F*X":
            assert f" {segno} " in testo
        assert testo.startswith("Tabellone, italiana di andata e ritorno\n")
        assert "il primo è dell'andata, il secondo del ritorno." in testo
        assert "andata, il secondo" not in "\n".join(righe_del_tabellone(_avviato(4)))

    def test_senza_calendario_niente(self):
        assert tutto_il_tabellone(_torneo(5)) == ""


class TestElencoDeiGiocatori:
    def test_punti_posti_e_ritirati(self, principale, suoni):  # noqa: F811
        """I punti e i posti sono quelli della classifica; prima del primo
        risultato i posti non ci sono."""
        _apri(principale, _avviato(5, bye_value=0.5))
        torneo = principale.current_tournament
        per_numero = sorted(torneo["players"], key=lambda p: p["draw_number"])
        righe = righe_del_tabellone(torneo)[3:8]
        assert righe == [f"{p['draw_number']:>2} {p['last_name']} {p['first_name']}, 0 punti" for p in per_numero]
        chi = per_numero[2]
        principale.withdraw_player(chi["id"])
        for partita in _partite(torneo):
            if partita["result"] is None:
                principale.apply_match_result(partita, "1-0")
        righe = righe_del_tabellone(torneo)[3:8]
        assert righe[2] == f" 3 {chi['last_name']} {chi['first_name']}, ritirato, fuori classifica"
        for riga, giocatore in zip(righe, per_numero, strict=True):
            if giocatore is not chi:
                punti = giocatore["points"]
                parole = "1 punto" if punti == 1 else f"{punti:g} punti"
                assert riga.endswith(f"{giocatore['first_name']}, {parole}, posto {giocatore['display_rank']}")
        assert sorted(p["display_rank"] for p in per_numero if p is not chi)[0] == 1

    def test_un_ritirato_che_resta_in_classifica(self, principale, suoni):  # noqa: F811
        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        chi = next(p for p in torneo["players"] if p["draw_number"] == 1)
        for partita in _di(torneo, chi["id"])[:2]:
            principale.apply_match_result(partita, "1/2-1/2")
        principale.withdraw_player(chi["id"])
        assert righe_del_tabellone(torneo)[3] == f" 1 {chi['last_name']} {chi['first_name']}, 1 punto, ritirato"


class TestStatistiche:
    def test_i_conti(self):
        torneo = _avviato(5)
        partite = _partite(torneo)
        assert righe_delle_statistiche(torneo) == [
            "Statistiche del girone", "Partite in calendario: 10", "Concluse: 0 (0.0%)", "Da giocare: 10 (100.0%)",
        ]
        for partita, esito in zip(partite, ("1-0", "1-0", "0-1", "1/2-1/2", "1-F", "F-1", "0-0F", "1-0"), strict=False):
            partita["result"] = esito
        assert righe_delle_statistiche(torneo)[2:] == [
            "Concluse: 8 (80.0%)",
            "Da giocare: 2 (20.0%)",
            "Vittorie del Bianco: 3 (37.5%)",
            "Vittorie del Nero: 1 (12.5%)",
            "Patte: 1 (12.5%)",
            "Vinte a forfait: 2 (25.0%)",
            "Doppi forfait: 1 (12.5%)",
        ]
        assert righe_delle_statistiche(_torneo(5)) == []

    def test_andata_e_ritorno(self):
        torneo = _avviato(4, ANDATA_E_RITORNO)
        for partita in _partite(torneo, 1) + _partite(torneo, 2) + _partite(torneo, 6)[:1]:
            partita["result"] = "1-0"
        righe = righe_delle_statistiche(torneo)
        assert righe[4] == "Da giocare nell'andata: 2, nel ritorno: 5"
        for partita in _partite(torneo):
            partita["result"] = "1-0"
        righe = righe_delle_statistiche(torneo)
        assert "Da giocare: 0 (0.0%)" in righe and not any("nell'andata" in r for r in righe)


class TestDoveSiLegge:
    def test_la_voce_nell_albero(self, principale, suoni):  # noqa: F811
        """Dopo Classifica, e soltanto a calendario fatto."""
        _apri(principale, _avviato(4))
        torneo = principale.current_tournament
        principale.apply_match_result(_partite(torneo, 1)[0], "1-0")
        principale.populate_tree()
        voce = principale._find_matching_item(principale.tree_root, {"action": "show_crosstable", "filepath": principale.active_filename})
        albero = principale.tree_ctrl
        assert albero.GetItemText(voce) == "Tabellone" and albero.GetItemText(albero.GetPrevSibling(voce)) == "Classifica"
        albero.SelectItem(voce)
        assert principale.main_text.GetValue().strip() == tutto_il_tabellone(torneo)
        assert "Concluse: 1 (16.7%)" in principale.main_text.GetValue()

    @pytest.mark.parametrize(("tipo", "avviato"), [(ANDATA, False), (SVIZZERO, False), (SVIZZERO, True)])
    def test_dove_non_c_e(self, principale, suoni, tipo, avviato):  # noqa: F811
        torneo = _avviato(4) | {"tournament_type": tipo} if avviato else _torneo(4, tipo)
        _apri(principale, torneo)
        radice = principale._find_matching_item(principale.tree_root, {"action": "select_tournament", "filepath": principale.active_filename})
        voci = [principale.tree_ctrl.GetItemText(v) for v in _figlie(principale, radice)]
        assert "Classifica" in voci and "Tabellone" not in voci
        assert "Statistiche del girone" not in principale._resoconto_del_turno_corrente(principale.current_tournament)

    def test_nel_file_della_classifica_e_nel_resoconto(self, principale, suoni, tmp_path):  # noqa: F811
        _apri(principale, _avviato(4, custom_save_path=str(tmp_path)))
        torneo = principale.current_tournament
        for partita in _partite(torneo, 1):
            principale.apply_match_result(partita, "1/2-1/2")
        (file,) = tmp_path.glob("*Classifica.txt")
        testo = file.read_text(encoding="utf-8-sig")
        assert tutto_il_tabellone(torneo) in testo
        # La firma del programma resta l'ultima riga.
        assert testo.rstrip().splitlines()[-2].startswith("Tornello (")
        principale.show_standings_verbose()
        assert "Tabellone" not in principale.main_text.GetValue()
        principale.show_current_round_report()
        assert principale.main_text.GetValue().strip().endswith("\n".join(righe_delle_statistiche(torneo)))
