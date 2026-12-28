"""Le sigle del pie' di pagina: quale sta sotto il cursore, e che cosa ne dice
il manuale (issue 118).

La sola fonte e' la sezione 2.3.1, che ha una voce per sigla, per esempio
"- GT, giorno del torneo: il tempo trascorso...": il nome si dice entrando
nella sigla, la spiegazione dopo un'attesa."""

import re
from typing import NamedTuple

from stats import CIFRE_DEL_VALORE, RIGHE_DEL_PIE_DI_PAGINA
from utils import sezione_del_manuale

# La sezione del manuale che spiega gli acronimi del pie' di pagina.
SEZIONE_DEGLI_ACRONIMI = "2.3.1"
SIGLE = tuple(sigla.upper() for riga in RIGHE_DEL_PIE_DI_PAGINA for sigla in riga)
# Come righe_pie_di_pagina: la sigla, uno spazio, il valore e uno spazio.
_INDICATORE = rf"(?:{'|'.join(SIGLE)}) .{{{CIFRE_DEL_VALORE}}} "
_LARGHEZZA = CIFRE_DEL_VALORE + 4
_RIGA_DI_INDICATORI = re.compile(f"(?:{_INDICATORE})+")
_VOCE_DEL_MANUALE = re.compile(r"- ([A-Z]{2}), ([^:]+): (.+)")


class Sigla(NamedTuple):
    nome: str
    spiegazione: str


def dal_manuale(testo):
    """Il nome e la spiegazione di ogni sigla, dal testo del manuale; vuoto se
    il manuale manca."""
    voci = map(_VOCE_DEL_MANUALE.fullmatch, (sezione_del_manuale(testo, SEZIONE_DEGLI_ACRONIMI) or "").splitlines())
    return {v[1]: Sigla(v[2], v[3][0].upper() + v[3][1:]) for v in voci if v}


def di_sigle(riga):
    """Vero per una riga di indicatori, falso per il messaggio di stato."""
    return _RIGA_DI_INDICATORI.fullmatch(riga) is not None


def sigla_alla_colonna(riga, colonna):
    """La sigla su cui sta il cursore, nella riga e alla colonna date, da zero;
    il cursore sta su un carattere quando gli sta davanti. None sullo spazio
    fra due indicatori, a fine riga e sul messaggio di stato."""
    if not di_sigle(riga) or not 0 <= colonna < len(riga):
        return None
    indicatore, posto = divmod(colonna, _LARGHEZZA)
    return None if posto == _LARGHEZZA - 1 else riga[indicatore * _LARGHEZZA :][:2]
