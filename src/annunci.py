"""Le frasi che Tornello dice allo screen reader, alla voce e al display
braille, con GBsintesi di GBUtils (issue 118).

Viene da annunci.py di MESS, con la sola parte del testo breve: va subito,
senza interrompere quello che la voce sta dicendo. Dove va e con quale sintesi
lo dicono le impostazioni, come in MeTeOra e in MESS. Il braille ce l'hanno
soltanto NVDA e JAWS: con la voce di Windows scelta per la sintesi, il display
riceve la frase dallo screen reader attivo."""

from GBsintesi import AUTOMATICA, CON_IL_BRAILLE, DESTINAZIONI, USCITE, Sintesi

SPENTI = "spenti"
DOVE = (*DESTINAZIONI, SPENTI)
SINTESI = (AUTOMATICA, *USCITE)
DI_PARTENZA = {"annunci_dove": "entrambi", "annunci_sintesi": AUTOMATICA}

# Aperta alla prima frase, e poi sempre la stessa.
_voce = Sintesi()


def scelte(impostazioni):
    """Dove vanno gli annunci e con quale sintesi. Un valore che non si
    conosce, in un file scritto a mano, vale quello di partenza."""
    dove, sintesi = (impostazioni.get(chiave) for chiave in DI_PARTENZA)
    return dove if dove in DOVE else DI_PARTENZA["annunci_dove"], sintesi if sintesi in SINTESI else DI_PARTENZA["annunci_sintesi"]


def breve(testo, impostazioni):
    dove, sintesi = scelte(impostazioni)
    if dove in ("entrambi", "sintesi"):
        _voce.dici(testo, sintesi, "sintesi")
    if dove in ("entrambi", "braille"):
        _voce.dici(testo, sintesi if sintesi in CON_IL_BRAILLE else AUTOMATICA, "braille")
