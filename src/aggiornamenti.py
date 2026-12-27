"""L'aggiornamento automatico di Tornello. Issue 37.

Il giro intero lo conduce gestisci_aggiornamento di GBUtils: controllo della
release, proposta con le note, scaricamento e avvio dello script che
sostituisce l'installazione. La finestra, in MainFrame, le passa le sue
funzioni proponi e avanzamento; qui restano i dati di Tornello, cioe' da dove
si legge la release e con che nome firmare file temporanei e log.
"""

from config import _

# L'ultima release pubblicata su GitHub, da cui arrivano versione, note e
# archivio da scaricare.
API_RELEASE = "https://api.github.com/repos/GabrieleBattaglia/Tornello/releases/latest"

# Il nome con cui gestisci_aggiornamento firma archivio, cartella temporanea,
# script e righe del log: lo stesso delle versioni fino alla 10.6.5, cosi'
# gli avanzi di un aggiornamento vecchio si riconoscono.
NOME_APP = "tornello"

# Le frasi che gestisci_aggiornamento di GBUtils dice durante l'aggiornamento
# e passa alla traduzione. Stanno qui soltanto perche' pybabel le estragga nei
# cataloghi: babel.cfg guarda i sorgenti di Tornello e non la libreria. Devono
# restare identiche, carattere per carattere, a quelle scritte in GBUtils,
# altrimenti la traduzione non viene trovata e l'utente sente l'italiano: lo
# controlla tests/test_aggiornamento.py. Nasce dalla tupla di Orologic.
# Nessuna risposta. e' arrivata con la V1.3.0 di gestisci_aggiornamento, che
# la dice quando la sua domanda scade senza risposta: Tornello la domanda la
# fa sempre con la sua conferma o con la sua finestra, quindi oggi non la
# sente mai, ma la tupla resta completa.
# La riga dell'avanzamento, con la parola su, passa da traduci dalla V1.3.2 di
# gestisci_aggiornamento, GBUtils V294: prima restava in italiano.
FRASI_AGGIORNAMENTO_GBUTILS = (
    _("Controllo aggiornamenti."),
    _("Hai gia' l'ultima versione,"),
    _("Controllo non riuscito, si prosegue."),
    _("Disponibile la versione"),
    _("ma il pacchetto non e' ancora pronto."),
    _("Tu hai la"),
    _("Novita' di questa versione:"),
    _("Novita'"),
    _("Vuoi aggiornare adesso?"),
    _("Nessuna risposta."),
    _("Aggiornamento rimandato."),
    _("Scarico l'aggiornamento."),
    _("{percento}%, {fatti} MB su {tutti}."),
    _("Aggiornamento pronto, il programma si chiude per applicarlo."),
    _("Aggiornamento non riuscito, si prosegue con questa versione."),
)
