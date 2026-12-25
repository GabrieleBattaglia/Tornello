"""Arbitra con Orologic nella finestra principale vera, mai mostrata: il
comando, l'attesa, il risultato che torna e i modi di non arrivarci (issue
115). Orologic e' finto: le sue risposte sono i file che scriverebbe."""

import json
import os
import pathlib
from types import SimpleNamespace

import pytest
from test_canc_nell_albero import (  # noqa: F401 - fixture
    _apri,
    _dal_file,
    _domande,
    _partita,
    _torneo,
    _voce_della_partita,
    principale,
    suoni,
)

import ponte_orologic as ponte

PGN = '[Event "Canc"]\n[Site "?"]\n[Date "2026.11.06"]\n[Round "2"]\n[White "Russo, Marco"]\n[Black "Ferrari, Elena"]\n[Result "0-1"]\n[TimeControl "2700+15"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n'
SCACCHIERA = "Scacchiera 2: Russo Marco vs Ferrari Elena"


def _con_la_cadenza(**cambi):
    torneo = _torneo()
    torneo.update(tournament_id="CANC", time_control={"minutes": 45, "increment": 15, "pgn_value": "2700+15"}, **cambi)
    return torneo


class Banco:
    """La finestra principale con un torneo aperto, e un Orologic finto."""

    def __init__(self, principale, monkeypatch):  # noqa: F811
        import gui.main_frame as mf
        from gui import orologic_frame

        self.finestra = principale
        self.monkeypatch = monkeypatch
        self.mandati, self.lanciati, self.davanti = [], [], []
        self.informativi = []
        self.accettata, self.aperto = True, False
        self.attiva = True
        monkeypatch.setattr(ponte, "trova", lambda *_a, **_k: r"E:\orologic\orologic.exe")
        monkeypatch.setattr(ponte, "versione", lambda *_a, **_k: None)
        monkeypatch.setattr(ponte, "manda", lambda percorso: self.mandati.append(percorso) or self.accettata)
        monkeypatch.setattr(ponte, "orologic_aperto", lambda: self.aperto)
        monkeypatch.setattr(ponte, "lancia", lambda *argomenti: self.lanciati.append(argomenti) or SimpleNamespace(poll=lambda: None))
        monkeypatch.setattr(ponte, "porta_davanti", lambda maniglia: self.davanti.append(maniglia) or True)
        monkeypatch.setattr(mf.MainFrame, "IsActive", lambda _s: self.attiva)
        monkeypatch.setattr(mf.MainFrame, "_dialogo_informativo", lambda _s, titolo, testo: self.informativi.append((titolo, testo)))
        self.accodati = []
        monkeypatch.setattr("utils.accoda_suono", lambda evento, *_a, **_k: self.accodati.append(evento))
        self.ruoli = orologic_frame
        principale._cerca_orologic()

    def apre(self, torneo=None):
        self.percorso = _apri(self.finestra, torneo or _con_la_cadenza())
        return self.percorso

    @property
    def partita(self):
        return _partita(self.finestra.current_tournament, 5)

    def arbitra(self):
        """Il comando del menu, con la partita 5 scelta nell'albero."""
        self.finestra.tree_ctrl.SelectItem(_voce_della_partita(self.finestra, self.percorso, 2, 2, 5))
        self.finestra.on_arbitra_con_orologic(None)
        return ponte.STATO["incarico"]

    def risponde(self, incarico, tipo, **altri):
        dati = {"formato": 1, "tipo": tipo, "id": incarico.id, "partita": incarico.partita, **altri}
        pathlib.Path(incarico.file(tipo)).write_text(json.dumps(dati), encoding="utf-8")

    def presa(self, incarico):
        self.aperto = True
        self.risponde(incarico, "presa", processo=os.getpid(), finestra=77)

    def esito(self, incarico, risultato="0-1", pgn=PGN, semimosse=4, confermato=True):
        self.risponde(incarico, "esito", risultato=risultato, pgn=pgn.replace("0-1", risultato), semimosse=semimosse, confermato=confermato)

    def scatta(self):
        self.finestra._guarda_orologic()
        assert self.finestra._guasto_di_orologic is False

    def voce(self):
        return self.finestra.tree_ctrl.GetItemText(_voce_della_partita(self.finestra, self.percorso, 2, 2, 5))

    def risultato_finto(self, scelta=None):
        """Al posto della finestra del risultato: annota come si apre, e
        conferma la scelta o si chiude con Esc."""
        import wx

        from gui.dialogs import result_dialog

        aperte = []

        class Finta:
            def __init__(self, _genitore, **aperta):
                aperte.append(aperta)
                self.selected_action = None
                self.txt_pgn = SimpleNamespace(GetValue=lambda: aperta["pgn_text"])

            def ShowModal(self):
                return wx.ID_CANCEL if scelta is None else wx.ID_OK

            def get_selected_result(self):
                return scelta

            def Destroy(self):
                pass

        self.monkeypatch.setattr(result_dialog, "ResultDialog", Finta)
        return aperte


@pytest.fixture
def banco(principale, monkeypatch):  # noqa: F811
    yield Banco(principale, monkeypatch)
    principale._timer_orologic.Stop()


class TestIlComando:
    def test_l_orologic_aperto_riceve_la_partita(self, banco, suoni):  # noqa: F811
        banco.apre()
        incarico = banco.arbitra()
        assert banco.informativi == []
        assert banco.mandati == [incarico.percorso] and banco.lanciati == []
        assert incarico.tag["White"] == "Russo, Marco" and incarico.scacchiera == "2"
        assert incarico.dati["cadenza"] == {"minuti": 45, "incremento": 15}
        assert incarico.partita["torneo_id"] == "CANC" and incarico.partita["file"] == "Tornello - Canc.json"
        assert "orologic_parte" in suoni
        assert banco.finestra._timer_orologic.IsRunning()
        assert banco.voce().startswith(f"In Orologic, {SCACCHIERA}")
        assert "Partita mandata a Orologic: turno 2, scacchiera 2, Russo, Marco contro Ferrari, Elena." in banco.finestra.last_status_msg

    def test_senza_un_orologic_aperto_se_ne_lancia_uno(self, banco):
        banco.accettata = False
        banco.apre()
        incarico = banco.arbitra()
        assert banco.lanciati == [(r"E:\orologic\orologic.exe", incarico.percorso, None)]

    def test_mai_un_secondo_orologic(self, banco):
        """Uno vecchio, o col terminale: il mutex c'e' e nessuno risponde."""
        banco.accettata, banco.aperto = False, True
        banco.apre()
        assert banco.arbitra() is None
        assert banco.lanciati == []
        assert "chiudilo e riprova" in banco.informativi[0][1]
        assert ponte.pendenti() == []

    def test_un_lancio_che_non_riesce_si_dice(self, banco, monkeypatch):
        def non_parte(*_argomenti):
            raise OSError(2, "Impossibile trovare il file")

        monkeypatch.setattr(ponte, "lancia", non_parte)
        banco.accettata = False
        banco.apre()
        assert banco.arbitra() is None
        assert "Orologic non si apre" in banco.informativi[0][1]
        assert ponte.pendenti() == [] and not banco.finestra._timer_orologic.IsRunning()

    def test_un_orologic_vecchio_non_si_apre(self, banco, monkeypatch):
        monkeypatch.setattr(ponte, "versione", lambda *_a: (9, 25, 1))
        banco.apre()
        assert banco.arbitra() is None
        assert "9.26.0" in banco.informativi[0][1] and banco.mandati == []

    @pytest.mark.parametrize(("cambia", "parola"), [
        (lambda t: t.update(time_control="Standard 40+20"), "minuti e incremento"),
        (lambda t: _partita(t, 5).update(result="1-0"), "già un risultato"),
    ])
    def test_le_partite_che_non_si_arbitrano(self, banco, cambia, parola):
        torneo = _con_la_cadenza()
        cambia(torneo)
        banco.apre(torneo)
        banco.finestra._arbitra_con_orologic(banco.partita, banco.finestra.current_tournament["rounds"][1])
        assert parola in banco.informativi[0][1] and banco.mandati == []

    def test_su_una_voce_che_non_e_una_partita(self, banco):
        banco.apre()
        banco.finestra.tree_ctrl.SelectItem(banco.finestra._find_matching_item(banco.finestra.tree_root, {"action": "show_round_report", "filepath": banco.percorso, "round": 2}))
        banco.finestra.on_arbitra_con_orologic(None)
        assert "Scegli prima nell'albero" in banco.informativi[0][1]

    def test_la_voce_del_menu_e_accesa_solo_se_orologic_c_e(self, banco, monkeypatch):
        banco.apre()
        assert banco.finestra.item_orologic.IsEnabled()
        monkeypatch.setattr(ponte, "trova", lambda *_a, **_k: None)
        banco.finestra._cerca_orologic()
        banco.finestra.update_menu_states()
        assert not banco.finestra.item_orologic.IsEnabled()
        assert banco.finestra.item_dove_orologic.IsEnabled()

    def test_il_pulsante_della_finestra_del_risultato(self, banco, monkeypatch):
        import wx

        from gui.dialogs import result_dialog

        aperte = banco.risultato_finto("x")
        monkeypatch.setattr(result_dialog.ResultDialog, "ShowModal", lambda s: setattr(s, "selected_action", "orologic") or wx.ID_OK)
        banco.apre()
        banco.finestra.on_activate_match(banco.partita)
        assert aperte[0]["arbitrabile"] is True and "proposta" not in aperte[0]
        assert len(banco.mandati) == 1 and banco.partita["result"] is None


class TestUnaPerVolta:
    def test_con_una_partita_in_orologic(self, banco):
        banco.apre()
        primo = banco.arbitra()
        banco.presa(primo)
        assert banco.arbitra() is primo
        assert "c'è già una partita" in banco.informativi[0][1] and len(banco.mandati) == 1

    def test_un_si_a_una_domanda_ormai_vecchia_non_annulla(self, banco, monkeypatch):
        """Mentre l'arbitro la legge, Orologic prende la partita."""
        banco.apre()
        primo = banco.arbitra()
        chieste = []
        monkeypatch.setattr(banco.finestra, "_si_o_no", lambda _titolo, testo: chieste.append(testo) or banco.presa(primo) or True)
        assert banco.arbitra() is primo
        assert "non ha ancora risposto" in chieste[0] and len(chieste) == 1
        assert "c'è già una partita" in banco.informativi[0][1]
        assert not os.path.exists(primo.file("annullato")) and len(banco.mandati) == 1

    def test_un_no_a_una_domanda_ormai_vecchia_porta_davanti_orologic(self, banco, monkeypatch):
        """Il timer, con la domanda aperta, non l'aveva potuto fare."""
        banco.apre()
        primo = banco.arbitra()
        monkeypatch.setattr(banco.finestra, "_si_o_no", lambda *_a: bool(banco.presa(primo)))
        monkeypatch.setattr(banco.finestra, "IsActive", lambda: True)
        davanti = []
        monkeypatch.setattr(ponte, "porta_davanti", davanti.append)
        assert banco.arbitra() is primo
        assert davanti == [77] and banco.informativi == []
        assert not os.path.exists(primo.file("annullato"))

    def test_un_risultato_in_attesa_si_scarta_solo_con_si(self, banco, monkeypatch):
        import wx

        banco.risultato_finto()
        banco.apre()
        primo = banco.arbitra()
        banco.esito(primo)
        domande = _domande(monkeypatch, wx.ID_NO, wx.ID_YES)
        assert banco.arbitra() is primo
        assert domande.aperte[0].no_predefinito is True and "0-1" in domande.aperte[0].testo
        secondo = banco.arbitra()
        assert secondo is not primo and os.path.exists(primo.file("annullato"))
        assert ponte.pendenti()[0].id == secondo.id


class TestLAttesa:
    def test_la_presa_in_carico_passa_il_primo_piano(self, banco):
        banco.apre()
        incarico = banco.arbitra()
        banco.scatta()
        assert banco.davanti == []
        banco.presa(incarico)
        banco.scatta()
        banco.scatta()
        assert banco.davanti == [77]

    def test_chi_e_gia_altrove_non_perde_il_primo_piano(self, banco):
        banco.apre()
        incarico = banco.arbitra()
        banco.attiva = False
        banco.presa(incarico)
        banco.scatta()
        assert banco.davanti == []

    @pytest.mark.parametrize(("motivo", "parola"), [("occupato", "occupato"), ("non_valido", "Aggiorna i due programmi")])
    def test_i_rifiuti_si_dicono(self, banco, motivo, parola):
        banco.apre()
        incarico = banco.arbitra()
        banco.risponde(incarico, "chiuso", motivo=motivo)
        banco.scatta()
        assert parola in banco.informativi[0][1]
        assert ponte.STATO["incarico"] is None and not banco.finestra._timer_orologic.IsRunning()
        assert banco.voce().startswith(SCACCHIERA)
        assert banco.partita["result"] is None and ponte.pendenti() == []

    @pytest.mark.parametrize("motivo", ["rinuncia", "interrotta", "non_salvata", "senza_risultato"])
    def test_quello_che_l_arbitro_ha_scelto_in_orologic_non_chiede_altro(self, banco, motivo):
        banco.apre()
        incarico = banco.arbitra()
        banco.risponde(incarico, "chiuso", motivo=motivo)
        banco.scatta()
        assert banco.informativi == []
        assert "resta da giocare" in banco.finestra.last_status_msg
        # Si puo' rimandare subito.
        assert banco.arbitra() is not None

    def test_un_orologic_caduto_si_dice(self, banco, monkeypatch):
        import GBUtils

        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        monkeypatch.setattr(GBUtils.IstanzaUnica, "aspetta_l_uscita", classmethod(lambda _c, _pid, _s=None: True))
        banco.scatta()
        assert "senza dire com'è finita" in banco.informativi[0][1]
        assert ponte.STATO["incarico"] is None

    def test_un_orologic_che_non_risponde_non_trova_piu_l_incarico(self, banco, monkeypatch):
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(ponte, "ATTESA_DELLA_PRESA", 0)
        banco.scatta()
        assert "non ha risposto" in banco.informativi[0][1] and "9.26.0" in banco.informativi[0][1]
        assert os.path.exists(incarico.file("annullato"))

    def test_un_guasto_si_scrive_una_volta_sola(self, banco, monkeypatch):
        scritti = []
        monkeypatch.setattr(banco.ruoli, "_registra", scritti.append)
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(incarico, "aggiorna", lambda: 1 / 0)
        banco.finestra._guarda_orologic()
        banco.finestra._guarda_orologic()
        assert len(scritti) == 1


class TestIlRisultatoCheTorna:
    def test_dalla_partita_al_risultato_registrato(self, banco):
        """La finestra si apre da se', col PGN e la proposta e niente di
        scelto; la conferma registra per la strada di sempre, e l'incarico
        finisce."""
        aperte = banco.risultato_finto("0-1")
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        banco.scatta()
        banco.esito(incarico)
        banco.scatta()
        assert ponte.leggi_json(incarico.file("ricevuto"))["finestra"] == banco.finestra.GetHandle()
        assert banco.accodati[0] == "orologic_risultato"
        assert len(aperte) == 1
        assert aperte[0]["proposta"] == {"risultato": "0-1", "pgn": PGN, "senza_mosse": False, "confermato": True}
        assert aperte[0]["pgn_text"] == PGN and aperte[0]["current_result"] is None
        salvata = _partita(_dal_file(banco.percorso), 5)
        assert salvata["result"] == "0-1"
        assert "Qh4#" in salvata["pgn"] and '[TimeControl "2700+15"]' in salvata["pgn"] and '[Date "2026.11.06"]' in salvata["pgn"]
        assert ponte.STATO["incarico"] is None and ponte.pendenti() == []
        assert not banco.finestra._timer_orologic.IsRunning()

    def test_esc_non_la_brucia_e_non_la_riapre_da_sola(self, banco):
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico)
        for _volta in range(4):
            banco.scatta()
        assert len(aperte) == 1
        assert banco.voce().startswith(f"Risultato da Orologic, {SCACCHIERA}")
        # Con Invio sulla partita segnata torna.
        banco.finestra.on_activate_match(banco.partita)
        assert len(aperte) == 2 and aperte[1]["proposta"]["risultato"] == "0-1"
        assert ponte.STATO["incarico"] is incarico

    def test_dietro_un_altro_programma_aspetta_il_ritorno(self, banco):
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.attiva = False
        banco.esito(incarico)
        banco.scatta()
        assert aperte == [] and banco.voce().startswith("Risultato da Orologic")
        banco.attiva = True
        banco.finestra._guarda_se_c_e_ancora()
        assert len(aperte) == 1

    def test_con_un_altra_finestra_aperta_non_interrompe(self, banco, monkeypatch):
        """Suona e segna la partita; chiusa l'altra finestra non si apre
        niente da se'."""
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(banco.finestra, "_finestra_libera", lambda: False)
        banco.esito(incarico)
        banco.scatta()
        assert banco.accodati == ["orologic_risultato"] and banco.voce().startswith("Risultato da Orologic")
        monkeypatch.setattr(banco.finestra, "_finestra_libera", lambda: True)
        banco.scatta()
        assert aperte == []
        banco.finestra.on_activate_match(banco.partita)
        assert len(aperte) == 1

    def test_con_un_menu_aperto_aspetta_che_si_chiuda(self, banco, monkeypatch):
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(ponte, "menu_aperto", lambda: True)
        banco.esito(incarico)
        banco.scatta()
        assert aperte == []
        monkeypatch.setattr(ponte, "menu_aperto", lambda: False)
        banco.scatta()
        assert len(aperte) == 1

    def test_con_un_altro_torneo_aperto(self, banco):
        """Si dice, e aprendo il torneo giusto la partita e' segnata, senza
        finestre che si aprono passandoci con le frecce."""
        aperte = banco.risultato_finto()
        giusto = banco.apre()
        incarico = banco.arbitra()
        from config import user_data_path

        altro = user_data_path("Tornello - Altro.json")
        with open(altro, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in _con_la_cadenza(name="Altro").items() if k != "players_dict"} | {"tournament_id": "ALTRO"}, f)
        banco.finestra.load_tournament(altro)
        banco.esito(incarico)
        banco.scatta()
        assert "partita del torneo Canc" in banco.informativi[0][1] and aperte == []
        banco.finestra.load_tournament(giusto)
        banco.scatta()
        assert aperte == [] and banco.voce().startswith("Risultato da Orologic")

    @pytest.mark.parametrize(("a_mano", "pgn", "si_dice"), [("1-0", PGN, True), ("0-1", None, True), ("1-F", None, True), ("0-1", PGN, False)])
    def test_il_risultato_messo_a_mano_nel_frattempo(self, banco, a_mano, pgn, si_dice):
        """Un ritiro, un tavolino, un risultato scritto a mano: resta quello
        di Tornello, ma quello di Orologic non si perde in silenzio."""
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        if pgn:
            banco.partita["pgn"] = pgn
        if a_mano == "1-F":
            # Come lo scrive un tavolino: dalla finestra chiederebbe il ritiro.
            banco.partita["result"] = a_mano
        else:
            banco.finestra.apply_match_result(banco.partita, a_mano)
        banco.esito(incarico)
        banco.scatta()
        assert aperte == [] and ponte.STATO["incarico"] is None
        assert banco.partita["result"] == a_mano
        assert len(banco.informativi) == si_dice
        if si_dice:
            assert "Orologic manda 0-1" in banco.informativi[0][1] and f"resta {a_mano}" in banco.informativi[0][1]

    def test_un_risultato_diverso_scelto_sapendolo_non_si_commenta(self, banco):
        """L'arbitro ha davanti la proposta e ne registra un altro."""
        banco.risultato_finto("1/2-1/2")
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico)
        banco.scatta()
        assert banco.partita["result"] == "1/2-1/2" and banco.informativi == []
        assert ponte.pendenti() == []

    def test_dopo_un_esc_il_ritiro_non_cancella_in_silenzio(self, banco):
        """La proposta vista e chiusa con Esc non e' una scelta."""
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico)
        banco.scatta()
        assert len(aperte) == 1
        banco.partita["result"] = "F-1"
        banco.scatta()
        assert "Orologic manda 0-1" in banco.informativi[0][1] and "resta F-1" in banco.informativi[0][1]

    def test_senza_mosse_e_gia_a_tavolino_non_si_annuncia_un_vincitore(self, banco):
        banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.partita["result"] = "1-F"
        banco.esito(incarico, risultato="0-1", pgn=PGN.replace("1. f3 e5 2. g4 Qh4# ", ""), semimosse=0)
        banco.scatta()
        assert banco.informativi == [] and ponte.STATO["incarico"] is None
        assert "senza mosse" in banco.finestra.last_status_msg

    def test_l_attesa_scaduta_con_la_domanda_aperta(self, banco, monkeypatch):
        """Dopo il si' il messaggio del vecchio incarico non arriva sopra la
        partita nuova, e Orologic viene davanti."""
        libera = [True]
        monkeypatch.setattr(banco.finestra, "_finestra_libera", lambda: libera[0])
        banco.apre()
        primo = banco.arbitra()

        def _domanda(_titolo, _testo):
            libera[0] = False
            monkeypatch.setattr(ponte, "ATTESA_DELLA_PRESA", 0)
            banco.scatta()
            monkeypatch.setattr(ponte, "ATTESA_DELLA_PRESA", 60)
            libera[0] = True
            return True

        monkeypatch.setattr(banco.finestra, "_si_o_no", _domanda)
        secondo = banco.arbitra()
        assert secondo is not primo and banco.informativi == []
        banco.presa(secondo)
        banco.scatta()
        assert banco.davanti == [77] and banco.informativi == []

    def test_il_torneo_eliminato_o_finalizzato(self, banco):
        """L'incarico si annulla, e Orologic lo dice a chi arbitra; se no
        tornerebbe a ogni avvio."""
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        os.rename(banco.percorso, banco.percorso + ".via")
        banco.scatta()
        # Per un giro solo puo' essere un programma che lo sta riscrivendo.
        assert banco.informativi == [] and ponte.STATO["incarico"] is incarico
        banco.scatta()
        assert "Il torneo Canc non è più fra quelli in corso" in banco.informativi[0][1]
        assert os.path.exists(incarico.file("annullato")) and ponte.pendenti() == []

    def test_la_chiusura_che_non_si_scrive_non_ricomincia_da_capo(self, banco, monkeypatch):
        """A disco pieno l'incarico finito resta fra i pendenti: il messaggio
        esce una volta, e il timer si ferma."""
        banco.apre()
        incarico = banco.arbitra()

        def _disco_pieno(*_argomenti):
            raise OSError("disco pieno")

        monkeypatch.setattr(incarico, "concludi", _disco_pieno)
        banco.risponde(incarico, "chiuso", motivo="occupato")
        for _giro in range(3):
            banco.scatta()
        assert len(banco.informativi) == 1 and "occupato" in banco.informativi[0][1]
        assert ponte.STATO["incarico"] is None and not banco.finestra._timer_orologic.IsRunning()

    def test_un_altro_tornello_ha_gia_registrato(self, banco):
        """Con due Tornello aperti, riproporre qui coprirebbe quello che
        l'altro ha salvato."""
        aperte = banco.risultato_finto("0-1")
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico)
        incarico.concludi()
        banco.scatta()
        assert aperte == [] and "un altro Tornello" in banco.informativi[0][1]
        assert ponte.STATO["incarico"] is None and banco.partita["result"] is None

    def test_un_errore_mentre_si_registra_si_sente(self, banco, monkeypatch):
        """Non finisce in silenzio nel registro dell'attesa."""
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(banco.finestra, "on_activate_match", lambda _partita: 1 / 0)
        banco.esito(incarico)
        with pytest.raises(ZeroDivisionError):
            banco.finestra._guarda_orologic()

    def test_chi_legge_la_barra_di_stato_non_se_la_vede_cambiare(self, banco, monkeypatch):
        banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        scritto = banco.finestra.status_text.GetValue()
        monkeypatch.setattr(banco.finestra.status_text, "HasFocus", lambda: True)
        banco.presa(incarico)
        banco.scatta()
        assert banco.finestra.status_text.GetValue() == scritto
        assert "La partita è in Orologic" in banco.finestra.last_status_msg

    def test_senza_mosse_non_si_annuncia_un_vincitore(self, banco):
        banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico, risultato="1-0", pgn=PGN.replace("1. f3 e5 2. g4 Qh4# ", ""), semimosse=0)
        banco.scatta()
        assert "senza mosse" in banco.finestra.last_status_msg and "1-0" not in banco.finestra.last_status_msg

    def test_la_partita_non_c_e_piu(self, banco):
        """Dopo la Time Machine lo stesso turno e lo stesso id possono avere
        un'altra coppia."""
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.partita["white_player_id"] = "BIA"
        banco.esito(incarico)
        banco.scatta()
        assert aperte == [] and "non c'è più la partita" in banco.informativi[0][1]
        assert ponte.pendenti() == []

    def test_un_esito_che_non_torna_non_si_propone(self, banco):
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico, semimosse=40)
        banco.scatta()
        assert aperte == [] and "non torna" in banco.informativi[0][1]
        assert os.path.exists(incarico.file("ricevuto"))

    def test_un_salvataggio_mancato_non_consuma_la_proposta(self, banco, monkeypatch):
        banco.risultato_finto("0-1")
        banco.apre()
        incarico = banco.arbitra()
        monkeypatch.setattr(banco.finestra, "_ha_modifiche_soltanto_in_memoria", lambda: True)
        banco.esito(incarico)
        banco.scatta()
        assert banco.partita["result"] == "0-1"
        assert ponte.STATO["incarico"] is incarico and len(ponte.pendenti()) == 1
        monkeypatch.setattr(banco.finestra, "_ha_modifiche_soltanto_in_memoria", lambda: False)
        banco.scatta()
        assert ponte.pendenti() == []


class TestLaRiapertura:
    def _riapre(self, banco):
        """Come se Tornello si fosse chiuso e riaperto."""
        ponte.STATO["incarico"] = None
        banco.finestra._timer_orologic.Stop()
        banco.finestra._proposte_mostrate.clear()
        banco.finestra._ritrova_l_incarico()
        banco.finestra.populate_tree()

    def test_prima_che_l_avvio_finisca_la_partita_e_gia_segnata(self, banco):
        """E il comando lo sa: non ne manda un'altra sopra il risultato."""
        aperte = banco.risultato_finto()
        banco.apre()
        banco.esito(banco.arbitra())
        self._riapre(banco)
        assert banco.voce().startswith("Risultato da Orologic") and aperte == [] and banco.informativi == []
        banco.finestra._orologic_all_avvio()
        assert len(aperte) == 1

    def test_un_risultato_arrivato_a_tornello_chiuso(self, banco):
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.esito(incarico, confermato=False)
        self._riapre(banco)
        banco.finestra._orologic_all_avvio()
        assert len(aperte) == 1 and aperte[0]["proposta"]["confermato"] is False
        assert banco.finestra._timer_orologic.IsRunning()

    def test_una_partita_ancora_in_orologic(self, banco):
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        self._riapre(banco)
        banco.finestra._orologic_all_avvio()
        assert "ancora aperta una partita del torneo Canc" in banco.informativi[0][1]
        assert ponte.STATO["incarico"].id == incarico.id

    def test_aperta_con_invio_prima_della_fine_dell_avvio_non_si_riapre(self, banco):
        aperte = banco.risultato_finto()
        banco.apre()
        banco.esito(banco.arbitra())
        self._riapre(banco)
        banco.finestra.on_activate_match(banco.partita)
        banco.finestra._orologic_all_avvio()
        banco.scatta()
        assert len(aperte) == 1

    def test_confermata_prima_della_fine_dell_avvio_non_si_chiede_di_scartarla(self, banco, monkeypatch):
        banco.risultato_finto("0-1")
        banco.apre()
        banco.esito(banco.arbitra())
        self._riapre(banco)
        banco.finestra.on_activate_match(banco.partita)
        monkeypatch.setattr(banco.finestra, "_si_o_no", lambda *_a: pytest.fail("nessuna domanda"))
        assert banco.finestra._si_lascia_l_incarico() is True
        assert ponte.pendenti() == [] and banco.informativi == []

    def test_la_ricevuta_parte_anche_con_una_domanda_dell_avvio_aperta(self, banco):
        """Quella sul database FIDE puo' restare aperta per minuti."""
        aperte = banco.risultato_finto()
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        self._riapre(banco)
        assert banco.finestra._timer_orologic.IsRunning()
        banco.esito(incarico)
        banco.accodati.clear()
        banco.scatta()
        assert os.path.exists(incarico.file("ricevuto"))
        assert aperte == [] and banco.accodati == [] and banco.informativi == []
        banco.finestra._orologic_all_avvio()
        assert len(aperte) == 1

    def test_la_partita_ancora_in_orologic_non_gli_da_il_primo_piano(self, banco, monkeypatch):
        """E se il risultato arriva mentre il messaggio e' aperto, la finestra
        della proposta si apre appena si chiude."""
        aperte = banco.risultato_finto()
        libera = [True]
        monkeypatch.setattr(banco.finestra, "_finestra_libera", lambda: libera[0])
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        self._riapre(banco)

        def _messaggio(_titolo, testo):
            assert "ancora aperta" in testo and banco.davanti == []
            libera[0] = False
            banco.esito(incarico)
            banco.scatta()
            assert aperte == []
            libera[0] = True

        monkeypatch.setattr(banco.finestra, "_dialogo_informativo", _messaggio)
        banco.finestra._orologic_all_avvio()
        assert len(aperte) == 1

    def test_all_avvio_col_torneo_sparito_un_messaggio_solo(self, banco):
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        self._riapre(banco)
        os.rename(banco.percorso, banco.percorso + ".via")
        banco.finestra._orologic_all_avvio()
        assert banco.informativi == []
        banco.scatta()
        assert len(banco.informativi) == 1 and "non è più fra quelli in corso" in banco.informativi[0][1]

    def test_un_incarico_mai_preso_non_e_una_partita_aperta(self, banco):
        banco.apre()
        banco.arbitra()
        self._riapre(banco)
        banco.finestra._orologic_all_avvio()
        assert banco.informativi == [] and banco.finestra._timer_orologic.IsRunning()

    def test_una_partita_mandata_prima_che_l_avvio_finisca(self, banco):
        """Trovato col pacchetto compilato: il controllo degli aggiornamenti
        chiede alla rete, e l'arbitro era gia' in Orologic."""
        banco.apre()
        incarico = banco.arbitra()
        banco.presa(incarico)
        banco.finestra._orologic_all_avvio()
        assert ponte.STATO["incarico"] is incarico and banco.informativi == []

    def test_senza_incarichi_non_succede_niente(self, banco):
        banco.apre()
        banco.finestra._orologic_all_avvio()
        assert banco.informativi == [] and not banco.finestra._timer_orologic.IsRunning()
        assert not os.path.exists(ponte.cartella())


class TestDoveSta:
    def _sceglie(self, monkeypatch, percorso):
        import wx

        class Finta:
            def __init__(self, *_a, **_k):
                pass

            def ShowModal(self):
                return wx.ID_OK if percorso else wx.ID_CANCEL

            def GetPath(self):
                return percorso

            def Destroy(self):
                pass

        monkeypatch.setattr(wx, "FileDialog", Finta)

    def test_si_indica_una_volta_e_questo_computer_se_lo_ricorda(self, banco, monkeypatch, tmp_path):
        from gui import settings

        scelto = tmp_path / "orologic.py"
        scelto.write_text("", encoding="utf-8")
        self._sceglie(monkeypatch, str(scelto))
        chieste = []
        monkeypatch.setattr(ponte, "trova", lambda ricordato=None, **_k: chieste.append(ricordato) or ricordato)
        banco.apre()
        banco.finestra.on_indica_orologic(None)
        assert chieste[-1] == str(scelto) and banco.finestra.item_orologic.IsEnabled()
        assert settings.load_settings()["orologic_path"] == str(scelto)
        # Le Preferenze riscrivono il file da quello che e' in memoria.
        assert banco.finestra.settings["orologic_path"] == str(scelto)

    def test_un_altro_programma_si_rifiuta(self, banco, monkeypatch, tmp_path):
        altro = tmp_path / "altro.exe"
        altro.write_text("", encoding="utf-8")
        self._sceglie(monkeypatch, str(altro))
        rifiuti = []
        monkeypatch.setattr(banco.finestra, "_valore_rifiutato", rifiuti.append)
        banco.finestra.on_indica_orologic(None)
        assert len(rifiuti) == 1 and "orologic_path" not in banco.finestra.settings


class TestLaFinestraDelRisultato:
    """La finestra vera, costruita e mai mostrata."""

    def _dialogo(self, principale, **aperta):  # noqa: F811
        from gui.dialogs.result_dialog import ResultDialog

        return ResultDialog(principale, "Russo Marco", "Ferrari Elena", "RUS", "FER", 2, None, None, principale.settings, **aperta)

    def _proposta(self, **cambi):
        return {"risultato": "0-1", "pgn": PGN, "senza_mosse": False, "confermato": True, **cambi}

    def test_dice_la_proposta_e_non_sceglie_niente(self, principale):  # noqa: F811
        dlg = self._dialogo(principale, pgn_text=PGN, proposta=self._proposta())
        try:
            assert dlg.GetTitle() == "Risultato Scacchiera 2, Orologic propone 0-1"
            righe = dlg.txt_proposta.GetValue().splitlines()
            assert righe[0] == "0 - 1 (Vince Ferrari Elena)" and len(righe) == 2
            assert dlg.get_selected_result() is None
            assert [val for val, _rb in dlg.radio_buttons] == ["1-0", "0-1", "1/2-1/2", "1-F", "F-1", "0-0F"]
            assert dlg.txt_pgn.GetValue().replace("\r\n", "\n") == PGN
            assert not dlg.btn_orologic.IsEnabled()
            # Il primo controllo che prende il fuoco e' il testo, dove una
            # freccia non sceglie un risultato.
            primo = next(f for f in dlg.pannello.GetChildren() if f.AcceptsFocus())
            assert primo is dlg.txt_proposta
        finally:
            dlg.Destroy()

    def test_senza_mosse_e_senza_risposta_il_titolo_dice_tutt_e_due(self, principale):  # noqa: F811
        dlg = self._dialogo(principale, proposta=self._proposta(risultato="0-1", pgn="", senza_mosse=True, confermato=False))
        try:
            assert dlg.GetTitle() == "Risultato Scacchiera 2, da Orologic senza mosse, non confermato"
        finally:
            dlg.Destroy()

    def test_senza_mosse_solo_i_tre_forfait(self, principale):  # noqa: F811
        dlg = self._dialogo(principale, proposta=self._proposta(risultato="1-0", pgn="", senza_mosse=True))
        try:
            assert [val for val, _rb in dlg.radio_buttons] == ["1-F", "F-1", "0-0F"]
            assert dlg.get_selected_result() is None
            # Nessun vincitore, nemmeno nel titolo.
            assert dlg.GetTitle() == "Risultato Scacchiera 2, da Orologic senza mosse"
            assert "senza nessuna mossa" in dlg.txt_proposta.GetValue() and "1-0" not in dlg.txt_proposta.GetValue()
        finally:
            dlg.Destroy()

    def test_una_proposta_non_confermata_lo_dice(self, principale):  # noqa: F811
        dlg = self._dialogo(principale, proposta=self._proposta(confermato=False))
        try:
            assert "si è chiuso prima della tua risposta" in dlg.txt_proposta.GetValue()
            assert dlg.GetTitle().endswith("Orologic propone 0-1, non confermato")
        finally:
            dlg.Destroy()

    @pytest.mark.parametrize(("aperta", "acceso"), [({}, False), ({"arbitrabile": True}, True), ({"arbitrabile": True, "disable_result_change": True}, False)])
    def test_il_pulsante_di_orologic(self, principale, aperta, acceso):  # noqa: F811
        import wx

        dlg = self._dialogo(principale, **aperta)
        try:
            assert dlg.btn_orologic.IsEnabled() is acceso
            assert dlg.txt_proposta is None and dlg.GetTitle() == "Risultato Scacchiera 2"
            chiuse = []
            dlg.EndModal = chiuse.append
            dlg.on_orologic(None)
            assert dlg.selected_action == "orologic" and chiuse == [wx.ID_OK]
        finally:
            dlg.Destroy()
