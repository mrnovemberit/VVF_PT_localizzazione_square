"""
Prova a secco delle possibili interruzioni sui percorsi (interruzioni.py +
elabora_interruzioni di sync_interventi.py) con un finto ArcGIS in memoria:
nessuna rete, nessuna credenziale.

    python prova_interruzioni.py
"""
import os, sys, types, datetime as dt

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

# --- finto ArcGIS, un dizionario per layer_url -------------------------------
LAYERS = {}
_prossimo_oid = {}
query_ordinanze = []
ordinanze_rispondono = [True]
RISPOSTA_ORDINANZE = [{"spatialReference": {"wkid": 4326, "latestWkid": 4326}, "features": []}]

def _store(layer_url):
    return LAYERS.setdefault(layer_url, {})

def query_features(layer_url, where, out_fields):
    return [dict(a, OBJECTID=oid) for oid, a in _store(layer_url).items()]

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
    scritture.append((len(adds or []), len(updates or []), len(deletes or [])))
    return {"ok": True}

def query_linee(layer_url, where, out_fields):
    query_ordinanze.append(where)
    if not ordinanze_rispondono[0]:
        raise RuntimeError("rete giù (simulata)")
    return RISPOSTA_ORDINANZE[0]

scritture = []
finto = types.ModuleType("arcgis_client")
finto.query_features = query_features
finto.apply_edits = apply_edits
finto.query_linee = query_linee
sys.modules["arcgis_client"] = finto

import sync_interventi as sync
import interruzioni as itr

FALLIMENTI = 0

def verifica(descrizione, ottenuto, atteso):
    global FALLIMENTI
    ok = ottenuto == atteso
    print(f"[{'OK ' if ok else 'FALLITO'}] {descrizione}")
    if not ok:
        print(f"         ottenuto: {ottenuto!r}\n         atteso:   {atteso!r}")
        FALLIMENTI += 1

GIORNO = 24 * 3600 * 1000
ROMA = itr.FUSO_INTERRUZIONI

def ms(anno, mese, giorno, ora=0, minuto=0):
    return int(dt.datetime(anno, mese, giorno, ora, minuto, tzinfo=ROMA).timestamp() * 1000)

ADESSO = ms(2026, 12, 10, 15, 0)

# --- 1. Regole sulle date -----------------------------------------------------
def chiusura(inizio=None, fine=None, modifica=None):
    return {"inizio": inizio, "fine": fine, "modifica": modifica}

print("--- regole sulle date ---")
verifica("in corso (Inizio passato, Fine futura)",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), ms(2026, 12, 20)), ADESSO), True)
verifica("non ancora iniziata",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 11), ms(2026, 12, 20)), ADESSO), False)
verifica("finita ieri",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), ms(2026, 12, 9, 18)), ADESSO), False)
verifica("Fine = oggi a mezzanotte (data senza ora): vale fino a stasera",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), ms(2026, 12, 10)), ADESSO), True)
verifica("Fine = oggi alle 10 (ora vera): finita",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), ms(2026, 12, 10, 10)), ADESSO), False)
verifica("Fine = ieri a mezzanotte: finita (vale solo fino a fine di ieri)",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), ms(2026, 12, 9)), ADESSO), False)
verifica("senza Fine, modificata 10 giorni fa: attiva",
         itr.chiusura_attiva(chiusura(ms(2022, 5, 6), None, ADESSO - 10 * GIORNO), ADESSO), True)
verifica("senza Fine, modificata 40 giorni fa: ignorata",
         itr.chiusura_attiva(chiusura(ms(2026, 12, 1), None, ADESSO - 40 * GIORNO), ADESSO), False)
verifica("Inizio vuoto (linea lasciata vuota durante l'inserimento): ignorata",
         itr.chiusura_attiva(chiusura(None, None, ADESSO - GIORNO), ADESSO), False)
w = itr.where_ordinanze(ADESSO)
verifica("filtro di scaricamento: solo Interruzione totale, con margini",
         ("Tipologia_Interruzione='Interruzione totale'" in w,
          "Inizio <= TIMESTAMP '2026-12-11 14:00:00'" in w,
          "Fine >= TIMESTAMP '2026-12-09 14:00:00'" in w,
          "EditDate >= TIMESTAMP '2026-11-09 14:00:00'" in w),
         (True, True, True, True))

# --- 2. Geometria (metri attorno a un punto di Pistoia) ------------------------
print("--- geometria ---")
def gradi(x, y):
    return list(itr._a_gradi(x, y))

def chiusura_metri(id_, *punti, inizio=None, fine=None, modifica=None):
    return {"id": id_, "inizio": inizio or ADESSO - GIORNO, "fine": fine if fine is not None else ADESSO + GIORNO,
            "modifica": modifica, "linee": [list(punti)]}

def percorso_metri(*punti, chiave="I-1-10122026|ALFA 1+APS"):
    return {"attributes": {"Chiave_percorso": chiave, "Chiave": chiave.split("|")[0],
                           "Sede": "ALFA", "Squadra_mezzo": chiave.split("|")[1]},
            "geometry": {"paths": [[gradi(x, y) for x, y in punti]],
                         "spatialReference": {"wkid": 4326}}}

# Percorso dritto verso est, 2 km.
DRITTO = percorso_metri((0, 0), (2000, 0))

def contatti_su(percorso, c):
    """(Chiave_punto, km dalla sede) per ogni punto: i km dicono dove sta."""
    punti = itr.costruisci_punti([percorso], [c], ADESSO)
    linea = [itr._a_metri(*p) for p in percorso["geometry"]["paths"][0]]
    metri = [m for _, _, m in itr.contatti(itr._campiona(linea), c)] if punti else []
    return [(p["attributes"]["Chiave_punto"], round(m / 1000, 1)) for p, m in zip(punti, metri)]

verifica("percorso che corre 200 m sulla strada chiusa (linea a 10 m): 1 punto all'ingresso",
         contatti_su(DRITTO, chiusura_metri(7, (800, 10), (1000, 10))),
         [("I-1-10122026|ALFA 1+APS|7|1", 0.8)])
verifica("chiusura perpendicolare (cavalcavia / incrocio): nessun punto",
         contatti_su(DRITTO, chiusura_metri(8, (1000, -150), (1000, 150))), [])
verifica("chiusura su una strada parallela a 60 m: nessun punto",
         contatti_su(DRITTO, chiusura_metri(9, (800, 60), (1200, 60))), [])
verifica("chiusura corta (12 m) sul percorso: conta la metà della sua lunghezza",
         contatti_su(DRITTO, chiusura_metri(10, (500, 5), (512, 5))),
         [("I-1-10122026|ALFA 1+APS|10|1", 0.5)])
verifica("chiusura scaduta: nessun punto anche se sul percorso",
         contatti_su(DRITTO, chiusura_metri(11, (800, 10), (1000, 10), fine=ADESSO - 2 * GIORNO)), [])
ANDATA_RITORNO = percorso_metri((0, 0), (1000, 0), (1000, 300), (0, 300))
verifica("stessa chiusura incontrata due volte: due punti",
         contatti_su(ANDATA_RITORNO, chiusura_metri(12, (400, 0), (400, 300), (600, 300), (600, 0), (400, 0))),
         [("I-1-10122026|ALFA 1+APS|12|1", 0.4), ("I-1-10122026|ALFA 1+APS|12|2", 1.7)])
verifica("chiusura disegnata a tratti staccati di 15 m: resta un punto solo",
         contatti_su(DRITTO, {**chiusura_metri(13, (800, 8), (900, 8)),
                              "linee": [[(800, 8), (900, 8)], [(915, 8), (1000, 8)]]}),
         [("I-1-10122026|ALFA 1+APS|13|1", 0.8)])
p = itr.costruisci_punti([DRITTO], [chiusura_metri(7, (800, 10), (1000, 10))], ADESSO)[0]
verifica("il punto ha un solo campo, la chiave",
         p["attributes"], {"Chiave_punto": "I-1-10122026|ALFA 1+APS|7|1"})
verifica("il punto sta sul percorso (y = 0), in gradi WGS84",
         (round(itr._a_metri(p["geometry"]["x"], p["geometry"]["y"])[1], 1), p["geometry"]["spatialReference"]),
         (0.0, {"wkid": 4326}))

# --- 3. Conversione della risposta di ArcGIS ----------------------------------
print("--- risposta ArcGIS ---")
def feature_ordinanza(oid, *punti_metri, fine=None):
    return {"attributes": {"OBJECTID": oid, "Inizio": ADESSO - 5 * GIORNO, "Fine": fine or ADESSO + 5 * GIORNO,
                           "EditDate": ADESSO - GIORNO},
            "geometry": {"paths": [[gradi(x, y) for x, y in punti_metri]]}}

risposta = {"spatialReference": {"wkid": 4326, "latestWkid": 4326},
            "features": [feature_ordinanza(1, (800, 10), (1000, 10)),
                         {"attributes": {"OBJECTID": 2}, "geometry": None}]}
convertite = itr.chiusure_da_query(risposta)
verifica("chiusure convertite (quella senza geometria scartata)", [c["id"] for c in convertite], [1])
try:
    itr.chiusure_da_query({"spatialReference": {"wkid": 102100}, "features": []})
    verifica("proiezione sbagliata rifiutata", "nessun errore", "errore")
except ValueError:
    verifica("proiezione sbagliata rifiutata", True, True)

# --- 4. Ciclo in sync_interventi: scaricamento, impronta, copia di riserva ----
print("--- ciclo (finto ArcGIS) ---")
PUNTI = "https://finto/Interruzioni_percorsi_PT/FeatureServer/0"
ORDINANZE = "https://finto/ORDINANZE_STRADE/FeatureServer/1"
orologio = [ADESSO / 1000]
sync.time.time = lambda: orologio[0]

def punti_sul_layer():
    return sorted(a["Chiave_punto"] for a in _store(PUNTI).values())

RISPOSTA_ORDINANZE[0] = risposta
sync._stato["percorsi_feature"] = [DRITTO]
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("primo ciclo: ordinanze scaricate, 1 punto scritto",
         (len(query_ordinanze), punti_sul_layer()), (1, ["I-1-10122026|ALFA 1+APS|1|1"]))

orologio[0] += 20
n_scritture = len(scritture)
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("20 s dopo: nessuno scaricamento né scrittura (impronta uguale)",
         (len(query_ordinanze), len(scritture)), (1, n_scritture))

orologio[0] += 15 * 60
RISPOSTA_ORDINANZE[0] = {"spatialReference": {"wkid": 4326}, "features": [
    feature_ordinanza(1, (800, 10), (1000, 10)), feature_ordinanza(5, (1500, -5), (1700, -5))]}
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("dopo 15 minuti: riscaricate, la nuova chiusura (frana) compare",
         (len(query_ordinanze), punti_sul_layer()),
         (2, ["I-1-10122026|ALFA 1+APS|1|1", "I-1-10122026|ALFA 1+APS|5|1"]))

orologio[0] += 15 * 60
ordinanze_rispondono[0] = False
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("ordinanze irraggiungibili: si usa la copia precedente, punti intatti",
         punti_sul_layer(), ["I-1-10122026|ALFA 1+APS|1|1", "I-1-10122026|ALFA 1+APS|5|1"])
orologio[0] += 30
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("dopo un errore non si riprova a ogni ciclo (attesa 60 s)", len(query_ordinanze), 3)
orologio[0] += 60
ordinanze_rispondono[0] = True
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("passato un minuto si riprova", len(query_ordinanze), 4)

# Percorso non ricalcolato in questo ciclo (OSRM giù): i suoi punti restano.
sync._stato["percorsi_feature"] = []
sync._stato["percorsi_conservati"] = {"I-1-10122026|ALFA 1+APS"}
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("percorso conservato: i suoi punti non si cancellano",
         len(punti_sul_layer()), 2)

# Il mezzo arriva: niente più percorso, niente più punti.
sync._stato["percorsi_conservati"] = set()
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("mezzo arrivato: punti rimossi", punti_sul_layer(), [])

# Ordinanze mai scaricate (avvio con la rete giù): il layer non si tocca.
sync._stato.update(chiusure=None, ordinanze_prossimo_ms=0, interruzioni_impronta=None,
                   percorsi_feature=[DRITTO])
_store(PUNTI)[99] = {"Chiave_punto": "rimasto|1|1"}
ordinanze_rispondono[0] = False
sync.elabora_interruzioni(PUNTI, ORDINANZE)
verifica("nessuna copia delle ordinanze: punti lasciati come sono", punti_sul_layer(), ["rimasto|1|1"])

print(f"\n=== {'TUTTO OK' if not FALLIMENTI else str(FALLIMENTI) + ' PROVE FALLITE'} ===")
sys.exit(1 if FALLIMENTI else 0)
