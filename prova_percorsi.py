"""
Prova a secco dei percorsi stradali (percorsi.py + fase percorsi di
sync_interventi.py) con un finto ArcGIS e un finto OSRM in memoria: nessuna
rete, nessuna credenziale.

    python prova_percorsi.py
"""
import os, sys, shutil, tempfile, types

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

# --- finto ArcGIS, un dizionario per layer_url -------------------------------
LAYERS = {}
_prossimo_oid = {}

def _store(layer_url):
    return LAYERS.setdefault(layer_url, {})

def query_features(layer_url, where, out_fields):
    righe = [dict(a, OBJECTID=oid) for oid, a in _store(layer_url).items()]
    if where == "1=1":
        return righe
    fase = where.split("'")[1]
    return [r for r in righe if r.get("Fase") == fase]

def apply_edits(layer_url, adds=None, updates=None, deletes=None):
    store = _store(layer_url)
    prossimo = _prossimo_oid.get(layer_url, 1)
    for f in adds or []:
        store[prossimo] = dict(f["attributes"], _geom=f.get("geometry"))
        prossimo += 1
    for f in updates or []:
        store[f["attributes"]["OBJECTID"]] = dict(f["attributes"], _geom=f.get("geometry"))
    for oid in deletes or []:
        store.pop(oid, None)
    _prossimo_oid[layer_url] = prossimo
    return {"ok": True}

finto = types.ModuleType("arcgis_client")
finto.query_features = query_features
finto.apply_edits = apply_edits
sys.modules["arcgis_client"] = finto

import sync_interventi as sync
import percorsi

sync._geocodifica = lambda *a, **k: None

# --- finto OSRM: registra le chiamate, si può far "cadere" -------------------
chiamate_osrm = []
osrm_attivo = [True]

def osrm_finto(sede, lat, lon):
    chiamate_osrm.append((sede, round(lat, 4), round(lon, 4)))
    if not osrm_attivo[0]:
        return None
    return {
        "paths": [[[percorsi.SEDI[sede]["lon"], percorsi.SEDI[sede]["lat"]], [lon, lat]]],
        "durata_s": 1200.0,
        "distanza_m": 15000.0,
    }

percorsi.calcola_percorso = osrm_finto
percorsi.OSRM_INTERVALLO_MINIMO_S = 0  # nessuna attesa nei test

FALLIMENTI = 0

def verifica(descrizione, ottenuto, atteso):
    global FALLIMENTI
    ok = ottenuto == atteso
    print(f"[{'OK ' if ok else 'FALLITO'}] {descrizione}")
    if not ok:
        print(f"         ottenuto: {ottenuto!r}\n         atteso:   {atteso!r}")
        FALLIMENTI += 1

# --- XML sintetico ------------------------------------------------------------
def riga(num, mezzo, uscita="10:05", arrivo=None, partenza=None, xy=("10,9", "43,9"), comune="Pistoia"):
    def ora(tag, v):
        return f"<{tag}>{v}</{tag}>" if v else f'<{tag} NULL="TRUE"/>'
    cx = f"<COORD_X>{xy[0]}</COORD_X><COORD_Y>{xy[1]}</COORD_Y>" if xy else \
         '<COORD_X NULL="TRUE"/><COORD_Y NULL="TRUE"/>'
    return f"""
 <intervento num="{num}">
  <INTERVENTO>{num}</INTERVENTO>
  <DATA_CHIAMATA>19/08/2026</DATA_CHIAMATA>
  <ORA_CHIAMATA>10:00</ORA_CHIAMATA>
  {ora("ORA_USCITA", uscita)}
  {ora("ORA_ARRIVO", arrivo)}
  {ora("ORA_PARTENZA_LUOGO", partenza)}
  <ORA_RIENTRO NULL="TRUE"/>
  {cx}
  <TIPOLOGIA>Prova</TIPOLOGIA>
  <COMUNE>{comune}</COMUNE>
  <SIGLA_PROVINCIA>PT</SIGLA_PROVINCIA>
  <STATUS>A</STATUS>
  <ENTI_INTERVENUTI>N</ENTI_INTERVENUTI>
  <INDIRIZZO>Via Prova {num}</INDIRIZZO>
  <CIV_KM NULL="TRUE"/>
  <SQUADRA_MEZZO>{mezzo}</SQUADRA_MEZZO>
 </intervento>"""

def scrivi(righe):
    with open(INTERVENTI, "w", encoding="iso-8859-1") as f:
        f.write("<?xml version = '1.0' encoding = 'iso-8859-1'?>\n<ROWSET>"
                + "".join(righe) + "\n</ROWSET>")

def chiavi_percorsi():
    return sorted(a["Chiave_percorso"] for a in _store(PERCORSI).values())

CARTELLA = tempfile.mkdtemp(prefix="xml_percorsi_")
INTERVENTI = os.path.join(CARTELLA, "interventi.XML")
INT, PERCORSI = "http://finto/interventi", "http://finto/percorsi"
D = "19082026"

def ciclo(**kw):
    sync.elabora(CARTELLA, INT, percorsi_url=PERCORSI, **kw)

print("\n--- 0. Sigla della sede dal nome della squadra ---")
verifica("DELTA 1+APS MAN -> DELTA", percorsi.sede_di("DELTA 1+APS MAN"), "DELTA")
verifica("alfa 2+CA -> ALFA (maiuscole indifferenti)", percorsi.sede_di("alfa 2+CA"), "ALFA")
verifica("SIERRA1+X -> SIERRA (numero attaccato)", percorsi.sede_di("SIERRA1+X"), "SIERRA")
verifica("ZULU 1+X -> sede sconosciuta", percorsi.sede_di("ZULU 1+X"), None)
verifica("squadra vuota -> None", percorsi.sede_di(None), None)

print("\n--- 1. Un percorso per ogni squadra in viaggio ---")
scrivi([
    riga("9101 /1", "ALFA 1+APS"),                                   # in viaggio
    riga("9101 /2", "MIKE 3+APS", uscita="10:06"),                   # in viaggio, altra sede
    riga("9101 /3", "DELTA 2+CA", arrivo="10:20"),                   # già arrivato
    riga("9102", "ALFA 2+APS", xy=None),                             # posizione stimata
    riga("9103", "ZULU 1+X"),                                        # sede sconosciuta
    riga("9104", "SIERRA 1+AB", partenza="11:00", arrivo="10:30"),   # già ripartito
])
ciclo(forza=True)
verifica("solo le due partenze in viaggio su posizione esatta e sede nota",
         chiavi_percorsi(), [f"I-9101-{D}|ALFA 1", f"I-9101-{D}|MIKE 3"])
a = next(a for a in _store(PERCORSI).values() if a["Sede"] == "ALFA")
verifica("durata e distanza scritte", (a["Durata_min"], a["Distanza_km"]), (20.0, 15.0))
verifica("geometria a linea in WGS84", sorted(a["_geom"]), ["paths", "spatialReference"])
verifica("l'intervento resta comunque sul layer principale (nulla di cambiato)",
         sorted(x["Chiave"] for x in _store(INT).values()),
         sorted(f"I-{n}-{D}" for n in (9101, 9102, 9103, 9104)))

print("\n--- 2. Cache: stesso giro, nessuna nuova chiamata a OSRM ---")
n = len(chiamate_osrm)
ciclo(forza=True)
verifica("nessuna chiamata in più", len(chiamate_osrm), n)

print("\n--- 3. Una squadra arriva sul posto: il suo percorso sparisce, l'altro resta ---")
scrivi([
    riga("9101 /1", "ALFA 1+APS", arrivo="10:25"),
    riga("9101 /2", "MIKE 3+APS", uscita="10:06"),
])
ciclo(forza=True)
verifica("resta solo MIKE", chiavi_percorsi(), [f"I-9101-{D}|MIKE 3"])

print("\n--- 4. Squadra con due mezzi in convoglio: un percorso solo, una chiamata a OSRM ---")
scrivi([
    riga("9201 /1", "DELTA 1+APS MAN", xy=("10,7", "43,95")),
    riga("9201 /2", "DELTA 1+CA BOSCHI_3", uscita="10:07", xy=("10,7", "43,95")),
    riga("9201 /3", "DELTA 1+APS MAN", xy=("10,7", "43,95")),  # riga ripetuta (sotto-invio): non raddoppia
    riga("9201 /4", "DELTA 2+AS", xy=("10,7", "43,95")),        # altra squadra, stessa sede
])
n = len(chiamate_osrm)
ciclo(forza=True)
verifica("un percorso per squadra, non per mezzo",
         chiavi_percorsi(), [f"I-9201-{D}|DELTA 1", f"I-9201-{D}|DELTA 2"])
d1 = next(a for a in _store(PERCORSI).values() if a["Chiave_percorso"].endswith("DELTA 1"))
verifica("Squadra_mezzo con tutti i mezzi della squadra",
         d1["Squadra_mezzo"], "DELTA 1; APS MAN + CA BOSCHI_3")
uscita_squadra = d1["Ora_uscita"]
verifica("una sola chiamata a OSRM per la coppia sede-destinazione", len(chiamate_osrm) - n, 1)

print("\n--- 4b. Arriva un mezzo su due: il percorso resta con l'altro ---")
scrivi([
    riga("9201 /1", "DELTA 1+APS MAN", arrivo="10:20", xy=("10,7", "43,95")),
    riga("9201 /2", "DELTA 1+CA BOSCHI_3", uscita="10:07", xy=("10,7", "43,95")),
])
ciclo(forza=True)
verifica("resta il percorso della squadra", chiavi_percorsi(), [f"I-9201-{D}|DELTA 1"])
d1 = next(iter(_store(PERCORSI).values()))
verifica("solo il mezzo ancora in viaggio", d1["Squadra_mezzo"], "DELTA 1; CA BOSCHI_3")
verifica("prima l'uscita era quella del primo mezzo (10:05 < 10:07)",
         uscita_squadra is not None and uscita_squadra < d1["Ora_uscita"], True)

print("\n--- 5. Nessuno più in viaggio: i percorsi spariscono (anche con elenco vuoto) ---")
scrivi([riga("9201 /1", "DELTA 1+APS MAN", arrivo="10:30", xy=("10,7", "43,95"))])
ciclo(forza=True)
verifica("layer percorsi vuoto", chiavi_percorsi(), [])

print("\n--- 6. OSRM giù: l'intervento resta, il percorso si riprova da solo ---")
osrm_attivo[0] = False
scrivi([riga("9301", "ALFA 1+APS", xy=("10,95", "43,92"))])
ciclo(forza=True)
verifica("nessun percorso, ma l'intervento è sul layer principale",
         (chiavi_percorsi(), f"I-9301-{D}" in {x["Chiave"] for x in _store(INT).values()}),
         ([], True))
osrm_attivo[0] = True
n = len(chiamate_osrm)
ciclo()  # file NON cambiato, forza=False: deve riprovare comunque
verifica("OSRM torna su: al ciclo dopo il percorso compare anche a file invariato",
         chiavi_percorsi(), [f"I-9301-{D}|ALFA 1"])
n2 = len(chiamate_osrm)
ciclo()
verifica("poi basta: file invariato e niente da riprovare, nessuna chiamata", len(chiamate_osrm), n2)

print("\n--- 7. Un percorso già presente non viene cancellato se OSRM cade (cache persa) ---")
percorsi_cache = sync._stato["percorsi_cache"]
percorsi_cache.clear()          # come dopo un riavvio del processo
osrm_attivo[0] = False
ciclo(forza=True)
verifica("il percorso esistente resta", chiavi_percorsi(), [f"I-9301-{D}|ALFA 1"])
osrm_attivo[0] = True

print("\n--- 8. Limite di calcoli per ciclo ---")
scrivi([riga(f"94{i:02d}", "ALFA 1+APS", xy=(f"10,{80 + i}", "43,9")) for i in range(14)])
percorsi_cache.clear()
n = len(chiamate_osrm)
ciclo(forza=True)
verifica(f"al massimo {percorsi.MAX_CALCOLI_PER_CICLO} calcoli nel primo ciclo",
         len(chiamate_osrm) - n, percorsi.MAX_CALCOLI_PER_CICLO)
verifica("restano da riprovare", sync._stato["percorsi_da_riprovare"], True)
ciclo()
verifica("al ciclo dopo li completa tutti", len(chiavi_percorsi()), 14)
verifica("e non resta più nulla da riprovare", sync._stato["percorsi_da_riprovare"], False)

print("\n--- 9. Risposta OSRM vera (parsing di calcola_percorso, requests finto) ---")
import importlib
importlib.reload(percorsi)  # ripristina il vero calcola_percorso
percorsi.OSRM_INTERVALLO_MINIMO_S = 0

class Risposta:
    def __init__(self, dati, codice=200):
        self._dati, self.status_code = dati, codice
    def json(self): return self._dati
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError("HTTP {}".format(self.status_code))

url_chiamati = []
def get_finto(url, params=None, headers=None, timeout=None):
    url_chiamati.append((url, params))
    return risposta_corrente[0]

risposta_corrente = [Risposta({
    "code": "Ok",
    "routes": [{"distance": 19557.8, "duration": 1274.6,
                "geometry": {"type": "LineString",
                             "coordinates": [[10.9224, 43.9214], [10.85, 43.9], [10.80, 43.85]]}}],
})]
percorsi.requests.get = get_finto
r = percorsi.calcola_percorso("ALFA", 43.85, 10.80)
verifica("parsing: distanza, durata, punti",
         (r["distanza_m"], r["durata_s"], len(r["paths"][0])), (19557.8, 1274.6, 3))
verifica("OSRM vuole lon,lat: la partenza è ALFA", "10.922393270950609,43.92135895054656;10.8,43.85" in url_chiamati[0][0], True)
verifica("richiede geometria completa in GeoJSON", url_chiamati[0][1], {"overview": "full", "geometries": "geojson"})
risposta_corrente[0] = Risposta({"code": "NoRoute"}, 400)
verifica("NoRoute -> nessun percorso, non un errore da riprovare",
         percorsi.calcola_percorso("ALFA", 43.85, 10.80), percorsi.NESSUN_PERCORSO)
risposta_corrente[0] = Risposta({}, 503)
verifica("errore HTTP -> None (da riprovare)", percorsi.calcola_percorso("ALFA", 43.85, 10.80), None)

shutil.rmtree(CARTELLA, ignore_errors=True)
print(f"\n=== {'TUTTO OK' if not FALLIMENTI else str(FALLIMENTI) + ' PROVE FALLITE'} ===")
sys.exit(1 if FALLIMENTI else 0)
