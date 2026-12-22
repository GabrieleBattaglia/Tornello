"""Che cosa finisce nel pacchetto e nel repository (issue 89).

Alla compilazione della 10.19.66 nel pacchetto erano entrati i file di lavoro
del motore, con gli abbinamenti e i nomi di un torneo vero: tornello.spec
prendeva la cartella bbppairings intera."""

import os
import runpy
import shutil
import subprocess
import types

import pytest

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEL_MOTORE = {"bbpPairings.exe", "Apache-2.0.txt", "LICENSE-BBPpairings.txt", "README-BBPpairings.txt"}


@pytest.fixture
def analisi(monkeypatch):
    """Quello che tornello.spec chiede a PyInstaller, che qui non parte."""
    monkeypatch.chdir(RADICE)
    chiesto = {}

    def annota(script, **opzioni):
        chiesto.update(opzioni, script=script)
        return types.SimpleNamespace(pure=[], zipped_data=[], scripts=[], binaries=[], zipfiles=[], datas=[])

    finte = {nome: (lambda *_a, **_o: None) for nome in ("PYZ", "EXE", "COLLECT")}
    runpy.run_path(os.path.join(RADICE, "tornello.spec"), init_globals={"SPECPATH": RADICE, "Analysis": annota, **finte})
    return chiesto


class TestSpec:
    def test_del_motore_entrano_solo_l_eseguibile_e_le_licenze(self, analisi):
        dentro = {os.path.basename(sorgente) for sorgente, dove in analisi["datas"] if dove == "bbppairings"}
        assert dentro == DEL_MOTORE

    def test_ogni_voce_e_un_file_che_c_e(self, analisi):
        """Una cartella intera porta con se' tutto quello che ci si scrive."""
        mancanti = [sorgente for sorgente, _dove in analisi["datas"] if not os.path.isfile(os.path.join(RADICE, sorgente))]
        assert mancanti == []

    def test_ci_sono_i_quattro_cataloghi(self, analisi):
        lingue = {dove.replace("\\", "/") for sorgente, dove in analisi["datas"] if sorgente.endswith(".mo")}
        assert lingue == {f"locales/{lingua}/LC_MESSAGES" for lingua in ("en", "es", "fr", "pt")}

    def test_non_si_nominano_moduli_che_non_si_usano(self, analisi):
        assert analisi["hiddenimports"] == []


class TestArchivio:
    def test_i_file_del_motore_si_tolgono_da_dist(self, tmp_path, monkeypatch, capsys):
        monkeypatch.syspath_prepend(RADICE)
        import zip_maker

        cartella = tmp_path / "_internal" / "bbppairings"
        cartella.mkdir(parents=True)
        for nome in (*DEL_MOTORE, *zip_maker.FILE_DEL_MOTORE):
            (cartella / nome).write_text("x", encoding="utf-8")

        tolti = zip_maker.togli_i_file_del_motore(str(tmp_path))

        assert {percorso.name for percorso in cartella.iterdir()} == DEL_MOTORE
        assert tolti == list(zip_maker.FILE_DEL_MOTORE)
        detto = capsys.readouterr().out
        assert all(nome in detto for nome in tolti)
        assert zip_maker.togli_i_file_del_motore(str(tmp_path)) == []

    def test_si_tolgono_prima_di_comprimere(self, monkeypatch):
        monkeypatch.syspath_prepend(RADICE)
        import zip_maker

        fatti = []
        monkeypatch.setattr(zip_maker, "togli_i_file_del_motore", lambda dove: fatti.append(os.path.relpath(dove, RADICE)))
        monkeypatch.setattr(zip_maker, "crea_archivio_release", lambda nome, **_o: fatti.append(nome))

        assert zip_maker.main() == 0
        assert fatti == [os.path.join("dist", "tornello"), "Tornello"]


# Versionati malgrado .gitignore, in attesa della scelta di Gabriele nella
# issue 89: toglierli da git li cancella dalle altre macchine al primo pull.
IN_SOSPESO = {"Tornello - Players_DB.txt", "Tornello - Settings.json", "selected_language.json"}


def test_nessun_file_versionato_e_anche_escluso():
    """Una regola di .gitignore non vale per un file gia' versionato, e il
    file continua ad andare su GitHub senza che nessuno se ne accorga."""
    git = shutil.which("git")
    if not git:
        pytest.skip("git non c'e'")
    esito = subprocess.run([git, "-C", RADICE, "ls-files", "-ci", "--exclude-standard"], capture_output=True, timeout=30)
    if esito.returncode:
        pytest.skip("la cartella non e' un repository")
    assert set(esito.stdout.decode("utf-8").splitlines()) - IN_SOSPESO == set()


def test_unidecode_non_serve_piu():
    """Si importava e non si usava: PyInstaller lo segnalava fra i moduli
    mancanti."""
    with open(os.path.join(RADICE, "requirements.txt"), encoding="utf-8") as file:
        assert "unidecode" not in file.read()
    for cartella, _sotto, nomi in os.walk(os.path.join(RADICE, "src")):
        for nome in nomi:
            if nome.endswith(".py"):
                with open(os.path.join(cartella, nome), encoding="utf-8") as file:
                    assert "unidecode" not in file.read(), nome
