"""Le traduzioni dei quattro cataloghi, controllate dalla suite (issue 88 e 91).

Le traduzioni vecchie venivano da un traduttore automatico, che perdeva a capo
e spazi, traduceva i tasti da premere e metteva la stessa lettera a due voci di
un menu. Qui si controlla quello che si puo' misurare: la forma di ogni voce,
le lettere dei menu, i tasti che la console accetta davvero, le parole che non
devono tornare; le colonne delle tabelle stanno in test_colonne.py. Basta
Babel, che e' gia' in requirements.txt.
"""

import ast
import glob
import os
import re

import pytest
from babel.messages.extract import extract_from_file
from babel.messages.frontend import parse_mapping_cfg
from babel.messages.mofile import read_mo
from babel.messages.pofile import read_po
from babel.util import pathmatch

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINGUE = ("en", "es", "fr", "pt")
SEGNAPOSTO = re.compile(r"\{[^{}]*\}")
SCELTA = re.compile(r"&(\w)")
# L'ordinale si attacca al numero: 3e in francese, 3º in portoghese.
ORDINALE = "{rank}°"


def _leggi(percorso, come):
    with open(os.path.join(RADICE, *percorso.split("/")), "rb") as file:
        return come(file)


def _voci(catalogo):
    return {voce.id: voce.string for voce in catalogo if voce.id}


@pytest.fixture(scope="module")
def cataloghi():
    return {lingua: _leggi(f"locales/{lingua}/LC_MESSAGES/messages.po", read_po) for lingua in LINGUE}


@pytest.fixture(scope="module")
def tradotte(cataloghi):
    return {lingua: _voci(catalogo) for lingua, catalogo in cataloghi.items()}


def _ai_bordi(testo):
    """Gli spazi ai due bordi del testo e di ogni sua riga."""
    return testo[: len(testo) - len(testo.lstrip())], testo[len(testo.rstrip()) :], [riga != riga.rstrip(" ") for riga in testo.split("\n")]


def _forma(testo):
    return sorted(SEGNAPOSTO.findall(testo)), testo.count("\n"), testo.count("\t"), len(SCELTA.findall(testo)), _ai_bordi(testo)


@pytest.mark.parametrize("lingua", LINGUE)
class TestFormaDelleVoci:
    def test_segnaposto_a_capo_e_bordi_come_in_italiano(self, tradotte, lingua):
        rotte = [(it[:80], tr[:80]) for it, tr in tradotte[lingua].items() if _forma(it) != _forma(tr)]
        assert rotte == []

    def test_nessun_segnaposto_attaccato_a_una_parola(self, tradotte, lingua):
        """Il traduttore automatico scriveva 'Match scheduled for{date}at{time}.'"""

        def attaccati(testo):
            return len(re.findall(r"[^\W\d_]\{", testo)) + len(re.findall(r"\}[^\W\d_]", testo))

        rotte = [(it[:80], tr[:80]) for it, tr in tradotte[lingua].items() if it != ORDINALE and attaccati(tr) > attaccati(it)]
        assert rotte == []

    def test_nessuna_voce_vuota_ne_incerta_e_babel_non_trova_errori(self, cataloghi, lingua):
        catalogo = cataloghi[lingua]
        assert [voce.id for voce in catalogo if voce.id and (not voce.string or voce.fuzzy)] == []
        assert [(voce.id, errori) for voce, errori in catalogo.check()] == []

    def test_le_frasi_sono_quelle_del_modello(self, tradotte, lingua):
        modello = _voci(_leggi("locales/messages.pot", read_po))
        assert set(tradotte[lingua]) == set(modello)

    def test_il_mo_dice_quello_che_dice_il_po(self, tradotte, lingua):
        assert _voci(_leggi(f"locales/{lingua}/LC_MESSAGES/messages.mo", read_mo)) == tradotte[lingua]


def _menu_della_finestra():
    """I menu di _init_menubar, letti dal sorgente: {menu: [voci]}, e la barra
    coi nomi dei menu, nelle parole italiane."""
    with open(os.path.join(RADICE, "src", "gui", "main_frame.py"), encoding="utf-8") as file:
        albero = ast.parse(file.read())
    corpo = next(nodo for nodo in ast.walk(albero) if isinstance(nodo, ast.FunctionDef) and nodo.name == "_init_menubar")

    def frase(nodo):
        return next((n.args[0].value for n in ast.walk(nodo) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_"), None)

    menu, barra = {}, {}
    for chiamata in ast.walk(corpo):
        if not (isinstance(chiamata, ast.Call) and isinstance(chiamata.func, ast.Attribute)):
            continue
        if chiamata.func.attr in ("Append", "AppendCheckItem", "AppendRadioItem", "AppendSubMenu"):
            padre = ast.unparse(chiamata.func.value)
            testo = next((t for t in map(frase, chiamata.args) if t), None)
            if testo:
                menu.setdefault(padre, []).append(testo)
    for padre in list(menu):
        if "bar" in padre:
            barra = {padre: menu.pop(padre)}
    return menu, barra


class TestLettereDeiMenu:
    def test_i_menu_si_leggono(self):
        """Senza questa, un nome cambiato nel sorgente farebbe passare la
        prova delle lettere su un elenco vuoto."""
        menu, barra = _menu_della_finestra()
        assert len(next(iter(barra.values()))) >= 5
        assert len(menu) >= 5
        assert sum(map(len, menu.values())) >= 20

    @pytest.mark.parametrize("lingua", LINGUE)
    def test_ogni_lettera_apre_una_voce_sola(self, tradotte, lingua):
        """In inglese la P del menu Torneo aveva tre voci, e in francese la A
        della barra due menu: la lettera girava fra loro senza aprirne uno."""
        menu, barra = _menu_della_finestra()
        doppie = {}
        for nome, voci in (menu | barra).items():
            viste = {}
            for italiano in voci:
                testo = tradotte[lingua].get(italiano, italiano).split("\t")[0]
                lettera = SCELTA.search(testo)
                if lettera:
                    viste.setdefault(lettera.group(1).lower(), []).append(testo)
            doppie |= {(nome, lettera): testi for lettera, testi in viste.items() if len(testi) > 1 or not lettera.isascii()}
        assert doppie == {}


def _tasti_in_parentesi(testo):
    """I tasti che una frase dice di premere: (s/n), (m/w), (C)oncludere."""
    coppie = re.findall(r"\((\w)/(\w)\b", testo)
    singoli = re.findall(r"\((\w)\)", testo)
    return sorted(tasto.lower() for coppia in coppie for tasto in coppia), sorted({tasto.lower() for tasto in singoli})


@pytest.mark.parametrize("lingua", LINGUE)
class TestTastiDaPremere:
    """La console accetta s e n, m e w, si e cancella in tutte le lingue: la
    traduzione dice i tasti veri. Diceva y/n, o/n, yes, oui, borrar, e chi
    obbediva annullava l'operazione."""

    def test_le_lettere_sono_quelle_italiane(self, tradotte, lingua):
        # (F) (W) e simili, scritte da sole, sono segni e non tasti: contano
        # solo le lettere attaccate alla loro parola, come (C)oncludere.
        diverse = []
        for it, tr in tradotte[lingua].items():
            coppie, singoli = _tasti_in_parentesi(it)
            if not coppie and not re.search(r"\(\w\)\w", it):
                continue
            if (coppie, singoli) != _tasti_in_parentesi(tr):
                diverse.append((it[:90], tr[:90]))
        assert diverse == []

    @pytest.mark.parametrize("scritto", ["'si'", "'s'", "'n'", "'c'", "'m'", "'w'", "'t'", "'u'", "[cancella]", "'cancella'", "'fine'"])
    def test_quello_da_scrivere_non_si_traduce(self, tradotte, lingua, scritto):
        diverse = [(it[:90], tr[:90]) for it, tr in tradotte[lingua].items() if scritto in it and scritto not in tr]
        assert diverse == []

    def test_invio_ed_escape(self, tradotte, lingua):
        rotte = [tr[:90] for it, tr in tradotte[lingua].items() if re.search(r"INVIO|ESCAPE", it) and re.search(r"ENTRAR|ESCAPAR|ENTRER|ÉCHAPPER", tr)]
        assert rotte == []


VIETATE = {
    "en": ("flat rate", "Turnstile", "Referee", "Judge", "trash"),
    "es": ("tarifa plana", "orniquete", "TORNIQUETE", "reproductor", "Presione", "Ingrese", "sorteados"),
    "fr": ("AU REVOIR", "ourniquet", "TOURNIQUET", "lecteur", "forfaitaire"),
    "pt": ("TCHAU", "Tchau", "taxa fixa", "orniquete", "CATRACA", "atraca", "icheiro", "base de dados", "eciclagem", "Ambiente de trabalho"),
}


@pytest.mark.parametrize("lingua", LINGUE)
class TestParole:
    def test_le_parole_del_traduttore_automatico_non_tornano(self, tradotte, lingua):
        """BYE era diventato TCHAU, Tornello un tornello della metropolitana,
        il giocatore un lettore di dischi."""
        # Il lettore dello schermo invece in francese si chiama cosi'.
        testi = [re.sub(r"lecteurs? d['\u2019]écran", "", tr) for tr in tradotte[lingua].values()]
        trovate = [(parola, testo[:90]) for testo in testi for parola in VIETATE[lingua] if parola in testo]
        assert trovate == []

    def test_il_bye_sta_nella_sua_colonna(self, tradotte, lingua):
        assert tradotte[lingua]["bye"].lower() == "bye"


class TestFileEstratti:
    def test_il_modello_ha_le_frasi_del_programma(self):
        """Una frase nuova o cambiata nel codice, senza rifare il modello,
        resterebbe in italiano in ogni lingua senza che nessuno lo dica."""
        file = glob.glob(os.path.join(RADICE, "*.py")) + glob.glob(os.path.join(RADICE, "src", "**", "*.py"), recursive=True)
        nel_codice = {frase for nome in file for _riga, frase, _commenti, _contesto in extract_from_file("python", nome) if frase}
        assert nel_codice == set(_voci(_leggi("locales/messages.pot", read_po)))

    def test_babel_legge_il_programma_e_non_le_prove(self):
        """Con [python: **.py] entravano nei cataloghi anche le frasi delle
        prove e di scratch (issue 91)."""
        with open(os.path.join(RADICE, "babel.cfg"), encoding="utf-8") as file:
            metodi, _opzioni = parse_mapping_cfg(file)

        def si_legge(nome):
            return any(pathmatch(modello, nome) for modello, _metodo in metodi)

        assert all(map(si_legge, ("tornello.py", "Players_DB.py", "src/ui.py", "src/gui/main_frame.py", "src/gui/dialogs/visual_settings_dialog.py")))
        assert not any(map(si_legge, ("tests/test_stats.py", "scratch/x.py", "build/x.py", "dist/x.py")))
