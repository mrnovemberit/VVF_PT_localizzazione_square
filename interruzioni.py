"""
Possibili interruzioni sui percorsi: dove un percorso sede -> intervento (vedi
percorsi.py) passa su una strada chiusa da ordinanza, un punto sul layer
"Interruzioni_percorsi_PT" con l'avviso "Possibile interruzione sul percorso".

Le chiusure vengono dal layer a linee delle ordinanze (ORDINANZE_STRADE/1),
compilato dal personale: una volta al giorno quelle programmate, subito quelle
improvvise (frane, crolli). Per questo sync_interventi.py lo riscarica ogni
AGGIORNAMENTO_MIN minuti, tiene l'ultima copia buona e qui si applicano le
regole sulle date ad ogni ciclo (una chiusura che scatta a mezzanotte entra
puntuale anche con una copia di qualche minuto prima).

Regole (decise il 10/12/2026):
- solo Tipologia_Interruzione = "Interruzione totale";
- attiva se Inizio <= adesso <= Fine. Senza Inizio non vale: sono quasi
  tutte linee vuote (niente comune, indirizzo, ordinanza) lasciate durante
  l'inserimento, con la tipologia di default "Interruzione totale" — il
  11/12/2026 erano 270 su 276, e contandole quasi ogni percorso di ALFA
  avrebbe avuto un avviso fasullo;
- una Fine a mezzanotte (data inserita senza ora) vale fino a fine giornata;
- senza Fine: attiva solo se modificata (EditDate) negli ultimi 30 giorni:
  il layer ha chiusure senza Fine dimenticate da anni, mentre per tenere
  attiva una frana lunga al personale basta ritoccarla;
- c'è "contatto" solo se il percorso corre sulla strada chiusa per almeno
  30 m (o metà della chiusura, se più corta) entro 25 m dalla linea: un
  semplice incrocio (cavalcavia, strada tagliata a un incrocio) non conta.
  Lo sviluppo si misura lungo la chiusura, così un attraversamento
  perpendicolare vale circa zero anche se il percorso le passa vicino;
- un punto per ogni contatto, dove il percorso entra nel tratto chiuso.

Il punto ha un solo campo, la chiave di riallineamento (vedi
costruisci_punti). Dell'ordinanza si scaricano solo geometria e date:
indirizzo, nominativi, recapiti e note restano dove sono, sulla linea
dell'ordinanza che la webmap mostra nello stesso punto.

Nessuna rete qui dentro: lo scaricamento è in sync_interventi.py, così tutto
il resto si collauda a secco (prova_interruzioni.py).
"""

import json
import math
import logging
import datetime as dt

log = logging.getLogger("interruzioni")

try:
    from zoneinfo import ZoneInfo
    FUSO_INTERRUZIONI = ZoneInfo("Europe/Rome")
except Exception:  # Python senza tzdata: si usa il fuso del PC (che è in Italia)
    FUSO_INTERRUZIONI = None

TIPOLOGIA_CHIUSURA = "Interruzione totale"

# Ogni quanto riscaricare le ordinanze (minuti) e dopo quanto riprovare se lo
# scaricamento fallisce (secondi): intanto si usa l'ultima copia buona.
AGGIORNAMENTO_MIN = 15
RIPROVA_DOPO_ERRORE_S = 60

GIORNI_SENZA_FINE = 30
TOLLERANZA_M = 25
SVILUPPO_MINIMO_M = 30
# Distanza fra i punti con cui si scorre il percorso, e massimo tratto "lontano"
# che non separa due contatti (una linea disegnata a mano che si discosta un
# attimo dalla strada non deve dare due avvisi).
PASSO_CAMPIONE_M = 5
UNIONE_CONTATTI_M = 20

CAMPI_ORDINANZE = "OBJECTID,Inizio,Fine,EditDate"

_GIORNO_MS = 24 * 3600 * 1000

# Proiezione locale piana (metri) centrata sulla provincia: su distanze di
# qualche decina di km l'errore è trascurabile rispetto alla tolleranza.
_LAT_RIF = 43.9
_LON_RIF = 10.9
_M_PER_GRADO_LAT = 110574.0
_M_PER_GRADO_LON = math.cos(math.radians(_LAT_RIF)) * 111320.0


def _a_metri(lon, lat):
    return ((lon - _LON_RIF) * _M_PER_GRADO_LON, (lat - _LAT_RIF) * _M_PER_GRADO_LAT)


def _a_gradi(x, y):
    return (x / _M_PER_GRADO_LON + _LON_RIF, y / _M_PER_GRADO_LAT + _LAT_RIF)


def _timestamp_arcgis(ms):
    """Data per una clausola where di ArcGIS Online (che ragiona in UTC)."""
    momento = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc)
    return "TIMESTAMP '{}'".format(momento.strftime("%Y-%m-%d %H:%M:%S"))


def where_ordinanze(adesso_ms):
    """
    Filtro per lo scaricamento: un po' più largo delle regole, che vengono
    riapplicate esattamente ad ogni ciclo con chiusura_attiva(). Un giorno di
    margine su Inizio e Fine copre la regola della mezzanotte e le chiusure
    che scattano prima del prossimo scaricamento.
    """
    return (
        "Tipologia_Interruzione='{tip}'"
        " AND Inizio <= {domani}"
        " AND (Fine >= {ieri} OR (Fine IS NULL AND EditDate >= {mese}))"
    ).format(
        tip=TIPOLOGIA_CHIUSURA,
        domani=_timestamp_arcgis(adesso_ms + _GIORNO_MS),
        ieri=_timestamp_arcgis(adesso_ms - _GIORNO_MS),
        mese=_timestamp_arcgis(adesso_ms - (GIORNI_SENZA_FINE + 1) * _GIORNO_MS),
    )


def chiusure_da_query(risposta):
    """
    Converte la risposta della query (outSR=4326) in una lista di chiusure:
    {"id", "inizio", "fine", "modifica", "linee": [[(x, y), ...]] in metri}.
    Scarta le linee senza geometria.
    """
    sr = risposta.get("spatialReference") or {}
    if (sr.get("latestWkid") or sr.get("wkid")) not in (4326, None):
        raise ValueError("Ordinanze in proiezione {} invece di 4326".format(sr))

    chiusure = []
    for feature in risposta.get("features", []):
        a = feature.get("attributes", {})
        paths = (feature.get("geometry") or {}).get("paths") or []
        linee = [[_a_metri(p[0], p[1]) for p in path] for path in paths if len(path) >= 2]
        if not linee:
            continue
        chiusure.append({
            "id": a.get("OBJECTID"),
            "inizio": a.get("Inizio"),
            "fine": a.get("Fine"),
            "modifica": a.get("EditDate"),
            "linee": linee,
        })
    return chiusure


def fine_effettiva(fine_ms):
    """
    Una Fine esattamente a mezzanotte (ora italiana) è una data inserita senza
    ora: "fino al 10/12" vuol dire fino alla fine del 10/12, non all'inizio.
    """
    momento = dt.datetime.fromtimestamp(fine_ms / 1000, FUSO_INTERRUZIONI)
    if (momento.hour, momento.minute, momento.second) == (0, 0, 0):
        return fine_ms + _GIORNO_MS
    return fine_ms


def chiusura_attiva(chiusura, adesso_ms):
    if chiusura["inizio"] is None or chiusura["inizio"] > adesso_ms:
        return False
    if chiusura["fine"] is not None:
        return fine_effettiva(chiusura["fine"]) >= adesso_ms
    modifica = chiusura["modifica"]
    return modifica is not None and modifica >= adesso_ms - GIORNI_SENZA_FINE * _GIORNO_MS


# ---------------------------------------------------------------------------
# Geometria
# ---------------------------------------------------------------------------
def _campiona(linea):
    """Punti del percorso ogni PASSO_CAMPIONE_M metri: [(x, y, metri dalla sede)]."""
    campioni, percorsi_m = [], 0.0
    for (ax, ay), (bx, by) in zip(linea, linea[1:]):
        lung = math.hypot(bx - ax, by - ay)
        n = max(1, int(lung // PASSO_CAMPIONE_M))
        for k in range(n):
            t = k / n
            campioni.append((ax + (bx - ax) * t, ay + (by - ay) * t, percorsi_m + lung * t))
        percorsi_m += lung
    if linea:
        campioni.append((linea[-1][0], linea[-1][1], percorsi_m))
    return campioni


def _segmenti(linee):
    """Segmenti della chiusura con la loro progressiva lungo la chiusura."""
    segmenti, progressiva = [], 0.0
    for linea in linee:
        for a, b in zip(linea, linea[1:]):
            lung = math.hypot(b[0] - a[0], b[1] - a[1])
            segmenti.append((a, b, lung, progressiva))
            progressiva += lung
    return segmenti, progressiva


def _proietta(x, y, segmenti):
    """(distanza dalla chiusura, progressiva del punto più vicino, interno?)."""
    migliore = (float("inf"), 0.0, False)
    for (ax, ay), (bx, by), lung, prog in segmenti:
        if lung == 0:
            t = 0.0
        else:
            t = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / (lung * lung)
            t = max(0.0, min(1.0, t))
        d = math.hypot(x - (ax + t * (bx - ax)), y - (ay + t * (by - ay)))
        if d < migliore[0]:
            migliore = (d, prog + t * lung, 0.0 < t < 1.0)
    return migliore


def _riquadro(punti, margine):
    xs = [p[0] for p in punti]
    ys = [p[1] for p in punti]
    return (min(xs) - margine, min(ys) - margine, max(xs) + margine, max(ys) + margine)


def _si_toccano(r1, r2):
    return not (r1[2] < r2[0] or r2[2] < r1[0] or r1[3] < r2[1] or r2[3] < r1[1])


def contatti(campioni, chiusura):
    """
    Dove il percorso (già campionato) corre sulla chiusura: lista di
    (lon, lat, metri dalla sede), uno per contatto, nel punto di ingresso.
    """
    segmenti, lunghezza = _segmenti(chiusura["linee"])
    riquadro = chiusura.get("_riquadro") or _riquadro(
        [p for linea in chiusura["linee"] for p in linea], TOLLERANZA_M)
    minimo = min(SVILUPPO_MINIMO_M, lunghezza / 2)

    vicini = []  # (indice campione, progressiva sulla chiusura, interno?)
    for i, (x, y, _) in enumerate(campioni):
        if not (riquadro[0] <= x <= riquadro[2] and riquadro[1] <= y <= riquadro[3]):
            continue
        d, prog, interno = _proietta(x, y, segmenti)
        if d <= TOLLERANZA_M:
            vicini.append((i, prog, interno))

    # Tratti di percorso consecutivi vicini alla chiusura (con un po' di
    # tolleranza sui buchi): ognuno è un contatto candidato.
    gruppi = []
    for v in vicini:
        if gruppi and campioni[v[0]][2] - campioni[gruppi[-1][-1][0]][2] <= PASSO_CAMPIONE_M + UNIONE_CONTATTI_M:
            gruppi[-1].append(v)
        else:
            gruppi.append([v])

    trovati = []
    for gruppo in gruppi:
        progressive = [g[1] for g in gruppo]
        if max(progressive) - min(progressive) < minimo:
            continue  # solo un incrocio, non un tratto percorso sulla strada chiusa
        ingresso = next((g for g in gruppo if g[2]), gruppo[0])
        x, y, metri = campioni[ingresso[0]]
        lon, lat = _a_gradi(x, y)
        trovati.append((lon, lat, metri))
    return trovati


# ---------------------------------------------------------------------------
# Feature per il layer dei punti
# ---------------------------------------------------------------------------
def costruisci_punti(percorsi_feature, chiusure, adesso_ms):
    """
    Un punto per ogni contatto fra un percorso (feature del layer dei percorsi,
    come le produce percorsi.costruisci_percorsi) e una chiusura attiva.

    Il punto ha un solo attributo, Chiave_punto, che serve al riallineamento:
    "<Chiave_percorso>|<OBJECTID dell'ordinanza>|<n>". Tutto il resto è già
    sulla mappa nello stesso punto (squadra sul percorso, via e date sulla
    linea dell'ordinanza), e "Possibile interruzione sul percorso" è il
    titolo fisso del popup, impostato nella webmap.
    """
    attive = [c for c in chiusure if chiusura_attiva(c, adesso_ms)]
    if not attive:
        return []
    for c in attive:
        if "_riquadro" not in c:
            c["_riquadro"] = _riquadro([p for linea in c["linee"] for p in linea], TOLLERANZA_M)

    punti = []
    for percorso in percorsi_feature:
        a = percorso["attributes"]
        for path in percorso["geometry"]["paths"]:
            linea = [_a_metri(p[0], p[1]) for p in path]
            if len(linea) < 2:
                continue
            riquadro_percorso = _riquadro(linea, 0)
            campioni = None
            for c in attive:
                if not _si_toccano(riquadro_percorso, c["_riquadro"]):
                    continue
                if campioni is None:
                    campioni = _campiona(linea)
                for n, (lon, lat, _metri) in enumerate(contatti(campioni, c), start=1):
                    punti.append({
                        "attributes": {
                            "Chiave_punto": "{}|{}|{}".format(a["Chiave_percorso"], c["id"], n),
                        },
                        "geometry": {
                            "x": round(lon, 7), "y": round(lat, 7),
                            "spatialReference": {"wkid": 4326},
                        },
                    })
    return punti


def impronta_punti(punti, chiavi_percorso_conservate):
    """
    Impronta di ciò che andrebbe scritto: se non cambia da un ciclo
    all'altro non si interroga nemmeno ArcGIS.
    """
    essenziale = sorted(
        (p["attributes"]["Chiave_punto"], p["geometry"]["x"], p["geometry"]["y"])
        for p in punti
    )
    return json.dumps([essenziale, sorted(chiavi_percorso_conservate)])


class ChiaviDaConservare:
    """
    Per riallinea(..., conserva=...): un punto non si cancella se il suo
    percorso è fra quelli che in questo ciclo non si sono potuti ricalcolare
    (OSRM giù, limite per ciclo) e quindi restano sulla mappa così come sono.
    """

    def __init__(self, chiavi_percorso):
        self.chiavi_percorso = set(chiavi_percorso)

    def __contains__(self, chiave_punto):
        return str(chiave_punto).rsplit("|", 2)[0] in self.chiavi_percorso
