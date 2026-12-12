"""
Percorsi stradali dalla sede del comando alle partenze "in viaggio".

Le partenze sono le righe squadra+mezzo di un intervento che hanno
ORA_USCITA ma non ancora ORA_ARRIVO né ORA_PARTENZA_LUOGO (vedi
parser_xml.leggi_interventi, parametro partenze_out). Si raggruppano per
squadra: i mezzi di una squadra viaggiano in convoglio, quindi un solo
percorso per squadra e intervento, dalla sede al luogo, scritto su un layer a
linee. Il percorso resta finché almeno un mezzo della squadra è in viaggio e
sparisce da solo, col normale riallineamento, quando sono arrivati tutti.

Il calcolo usa OSRM (profilo auto, dati OpenStreetMap). Di default il server
pubblico di dimostrazione: va bene per provare, non per l'esercizio (nessuna
garanzia di servizio, e le coordinate degli interventi passano per un server
di terzi). Per un server proprio basta impostare OSRM_URL.

Il percorso è accessorio: se OSRM non risponde non deve mai disturbare il
riallineamento degli interventi. Qui non si solleva nulla verso l'esterno: un
calcolo fallito lascia il percorso mancante e lo si riprova al ciclo dopo.

Non fa rete tranne in calcola_percorso(), così il resto si collauda a secco.
"""

import os
import re
import time
import logging

import requests

log = logging.getLogger("percorsi")

# Punto di uscita dei mezzi sulla strada pubblica, per ogni sede. La sigla è
# la prima parola del nome della squadra (es. "DELTA 1" -> "DELTA").
SEDI = {
    "ALFA": {"nome": "Pistoia", "lat": 43.92135895054656, "lon": 10.922393270950609},
    "MIKE": {"nome": "Montecatini", "lat": 43.8705045961718, "lon": 10.778465222606856},
    "DELTA": {"nome": "Pescia", "lat": 43.89435975617197, "lon": 10.687431157441601},
    "SIERRA": {"nome": "San Marcello", "lat": 44.0480963874864, "lon": 10.809897281328372},
}

OSRM_URL_DEFAULT = "https://router.project-osrm.org"
OSRM_TIMEOUT = 8
# Il server pubblico chiede al massimo circa una richiesta al secondo.
OSRM_INTERVALLO_MINIMO_S = 1.1
OSRM_USER_AGENT = "VVF-PT-sync-interventi/1.0 (uso interno comando VVF Pistoia)"

# Quanti percorsi nuovi calcolare al massimo in un solo ciclo: all'avvio, con
# molte partenze già in viaggio, il resto slitta ai cicli successivi invece di
# bloccare il sincronizzatore per decine di secondi.
MAX_CALCOLI_PER_CICLO = 10

# Per quanto tempo si tiene in memoria un percorso non più richiesto.
CACHE_MAX_ORE = 24

# Risposta di OSRM "nessuna strada fra i due punti": non si riprova.
NESSUN_PERCORSO = False

_ultimo_osrm_ts = [0.0]


def sede_di(squadra_mezzo):
    """
    Sigla della sede ("ALFA", ...) ricavata da "SQUADRA+MEZZO", o None se la
    squadra non è fra quelle note (es. altro comando): in quel caso non si
    calcola nessun percorso.
    """
    squadra = (squadra_mezzo or "").partition("+")[0].strip()
    primo = squadra.split()[0] if squadra.split() else ""
    prefisso = re.match(r"[A-Za-z]+", primo)
    if not prefisso:
        return None
    sigla = prefisso.group(0).upper()
    return sigla if sigla in SEDI else None


def squadra_di(squadra_mezzo):
    """'SIERRA 1+APS 150' -> 'SIERRA 1' (la parte prima del '+')."""
    return (squadra_mezzo or "").partition("+")[0].strip()


def raggruppa_per_squadra(partenze):
    """
    Una voce per (intervento, squadra) dalle partenze dei singoli mezzi.

    "squadra_mezzo" diventa "SQUADRA; MEZZO1 + MEZZO2" (lo stesso formato di
    Squadre_mezzi degli interventi), con i soli mezzi ancora in viaggio;
    "ora_uscita" è la prima uscita della squadra. Ordine di prima comparsa.
    """
    gruppi = {}
    for p in partenze:
        squadra = squadra_di(p["squadra_mezzo"])
        g = gruppi.get((p["chiave"], squadra))
        if g is None:
            g = gruppi[(p["chiave"], squadra)] = dict(p, squadra=squadra, mezzi=[])
        mezzo = (p["squadra_mezzo"] or "").partition("+")[2].strip()
        if mezzo and mezzo not in g["mezzi"]:
            g["mezzi"].append(mezzo)
        uscite = [u for u in (g.get("ora_uscita"), p.get("ora_uscita")) if u is not None]
        g["ora_uscita"] = min(uscite) if uscite else None
    for g in gruppi.values():
        g["squadra_mezzo"] = "{}; {}".format(g["squadra"], " + ".join(g["mezzi"])) \
            if g["mezzi"] else g["squadra"]
    return list(gruppi.values())


def calcola_percorso(sede, lat, lon):
    """
    Percorso stradale dalla sede al punto (lat, lon).

    Restituisce un dizionario {"paths": [...], "durata_s": ..., "distanza_m":
    ...} (paths già nel formato ArcGIS, coordinate [lon, lat]), NESSUN_PERCORSO
    se OSRM risponde che non c'è strada, oppure None per un errore (rete,
    timeout, risposta anomala) da riprovare.
    """
    attesa = OSRM_INTERVALLO_MINIMO_S - (time.time() - _ultimo_osrm_ts[0])
    if attesa > 0:
        time.sleep(attesa)
    _ultimo_osrm_ts[0] = time.time()

    base = os.environ.get("OSRM_URL", "").strip().rstrip("/") or OSRM_URL_DEFAULT
    partenza = SEDI[sede]
    url = "{}/route/v1/driving/{},{};{},{}".format(
        base, partenza["lon"], partenza["lat"], lon, lat
    )
    try:
        risposta = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            headers={"User-Agent": OSRM_USER_AGENT},
            timeout=OSRM_TIMEOUT,
        )
        if risposta.status_code == 400:
            dati = risposta.json()
        else:
            risposta.raise_for_status()
            dati = risposta.json()
    except Exception as errore:
        log.warning("OSRM non raggiungibile per %s -> (%s, %s): %s", sede, lat, lon, errore)
        return None

    codice = dati.get("code")
    if codice == "NoRoute":
        log.warning("OSRM: nessun percorso da %s a (%s, %s)", sede, lat, lon)
        return NESSUN_PERCORSO
    if codice != "Ok" or not dati.get("routes"):
        log.warning("OSRM ha risposto '%s' per %s -> (%s, %s)", codice, sede, lat, lon)
        return None

    percorso = dati["routes"][0]
    coordinate = percorso.get("geometry", {}).get("coordinates") or []
    if len(coordinate) < 2:
        log.warning("OSRM: geometria vuota per %s -> (%s, %s)", sede, lat, lon)
        return None
    return {
        "paths": [[[float(x), float(y)] for x, y in coordinate]],
        "durata_s": float(percorso["duration"]),
        "distanza_m": float(percorso["distance"]),
    }


def _chiave_cache(sede, lat, lon):
    return (sede, round(lat, 5), round(lon, 5))


def costruisci_percorsi(partenze, cache, adesso_ms, calcola=None, max_calcoli=MAX_CALCOLI_PER_CICLO):
    """
    Trasforma le partenze in viaggio nelle feature del layer dei percorsi.

    Restituisce (feature, da_conservare, incompleto):
    - feature: una per squadra in viaggio (vedi raggruppa_per_squadra), con
      geometria a linea; Chiave_percorso = "<Chiave>|<SQUADRA>";
    - da_conservare: Chiave_percorso delle squadre valide il cui percorso non
      si è potuto calcolare adesso (errore di rete, o oltre il limite per
      ciclo): il riallineamento non deve cancellarne uno già presente;
    - incompleto: True se resta qualcosa da riprovare al prossimo ciclo.

    cache: dizionario tenuto da sync_interventi.py fra un ciclo e l'altro,
    {(sede, lat, lon): {"percorso": ..., "visto_ms": ...}}. Il percorso dipende
    solo da sede e destinazione, quindi lo condividono tutti i mezzi della
    stessa sede diretti allo stesso intervento.

    Mai un percorso per una posizione solo stimata (centroide del Comune): il
    tracciato sarebbe fuorviante. Mai per una squadra di sede sconosciuta.
    """
    calcola = calcola or calcola_percorso
    feature, da_conservare = [], set()
    incompleto = False
    calcoli = 0

    for p in raggruppa_per_squadra(partenze):
        if p["stimata"] or p["lat"] is None or p["lon"] is None:
            continue
        sede = sede_di(p["squadra"])
        if sede is None:
            log.info("Squadra '%s' senza sede nota, nessun percorso", p["squadra_mezzo"])
            continue

        chiave_percorso = "{}|{}".format(p["chiave"], p["squadra"])
        k = _chiave_cache(sede, p["lat"], p["lon"])

        voce = cache.get(k)
        if voce is None:
            if calcoli >= max_calcoli:
                da_conservare.add(chiave_percorso)
                incompleto = True
                continue
            calcoli += 1
            risultato = calcola(sede, p["lat"], p["lon"])
            if risultato is None:
                da_conservare.add(chiave_percorso)
                incompleto = True
                continue
            voce = cache[k] = {"percorso": risultato, "visto_ms": adesso_ms}
        voce["visto_ms"] = adesso_ms

        percorso = voce["percorso"]
        if percorso is NESSUN_PERCORSO:
            continue

        feature.append({
            "attributes": {
                "Chiave_percorso": chiave_percorso,
                "Chiave": p["chiave"],
                "Sede": sede,
                "Squadra_mezzo": p["squadra_mezzo"],
                "Durata_min": round(percorso["durata_s"] / 60, 1),
                "Distanza_km": round(percorso["distanza_m"] / 1000, 1),
                "Ora_uscita": p.get("ora_uscita"),
                "Ultimo_agg": adesso_ms,
            },
            "geometry": {
                "paths": percorso["paths"],
                "spatialReference": {"wkid": 4326},
            },
        })

    soglia = adesso_ms - CACHE_MAX_ORE * 3600 * 1000
    for k in [k for k, v in cache.items() if v["visto_ms"] < soglia]:
        del cache[k]

    return feature, da_conservare, incompleto
