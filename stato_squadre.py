"""
Stato dell'intervento su cui si trova ogni squadra, per colorare le squadre
in dashboard (campo `Stato_intervento` del layer delle posizioni).

Lo legge app.py dal layer degli interventi a ogni posizione ricevuta:
`Squadre_mezzi` dice chi è presente ("ALFA 1; APS 120 | DELTA 1; ABP"),
`Stato_oracle` lo stato dell'intervento (A = assegnato, P = sul posto).
La squadra si riconosce dal nome dell'operatore: "ALFA 1" = "ALFA1".

Nessuna dipendenza dalla rete qui dentro: la lettura del layer arriva come
funzione, così il modulo si prova a secco (prova_stato_squadre.py).
"""

import logging
import time

log = logging.getLogger("bridge")

FASE_INTERVENTO = "intervento in corso"
CAMPI_INTERVENTI = "Squadre_mezzi,Stato_oracle"

# Se una squadra compare su due interventi vince "sul posto"
PESO_STATO = {"P": 2, "A": 1}

# Una lettura del layer interventi vale per tutte le posizioni che arrivano
# in questo intervallo: con 4-5 telefoni ogni 30 s sono poche query al minuto
# invece di una per posizione. L'exe in sala aggiorna gli interventi ogni 20 s.
DURATA_CACHE_S = 20


def normalizza(nome) -> str:
    """'ALFA 1' / 'alfa1' / ' Alfa 1 ' -> 'ALFA1'."""
    return "".join(str(nome or "").split()).upper()


def where_interventi() -> str:
    return f"Fase='{FASE_INTERVENTO}'"


def stati_da_interventi(righe) -> dict:
    """Dalle righe del layer interventi: {squadra normalizzata: 'A' | 'P'}."""
    stati = {}
    for r in righe:
        stato = (r.get("Stato_oracle") or "").strip().upper()
        if stato not in PESO_STATO:
            continue
        for blocco in (r.get("Squadre_mezzi") or "").split("|"):
            squadra = normalizza(blocco.split(";")[0])
            if not squadra:
                continue
            if squadra not in stati or PESO_STATO[stato] > PESO_STATO[stati[squadra]]:
                stati[squadra] = stato
    return stati


class StatoSquadre:
    """
    Stato dell'intervento per nome operatore, con una lettura del layer
    interventi riusata per DURATA_CACHE_S secondi.

    `leggi()` restituisce le righe del layer (attributi). Se fallisce, lo
    stato è None, che per app.py vuol dire "non toccare il campo": meglio
    lasciare il colore di prima che spegnerlo per un errore di rete.
    """

    def __init__(self, leggi, durata_s=DURATA_CACHE_S, orologio=time.monotonic):
        self._leggi = leggi
        self._durata_s = durata_s
        self._orologio = orologio
        self._stati = None
        self._letto_alle = None

    def _aggiorna(self):
        adesso = self._orologio()
        if self._letto_alle is not None and adesso - self._letto_alle < self._durata_s:
            return
        try:
            self._stati = stati_da_interventi(self._leggi())
        except Exception as e:
            # Nessun dettaglio della richiesta nel log (l'URL porterebbe il token)
            log.warning("Stato squadre: lettura interventi non riuscita (%s)", type(e).__name__)
            self._stati = None
        self._letto_alle = adesso

    def stato(self, nome_operatore):
        """'A', 'P', '' (nessun intervento) o None (stato non disponibile)."""
        self._aggiorna()
        if self._stati is None:
            return None
        return self._stati.get(normalizza(nome_operatore), "")
