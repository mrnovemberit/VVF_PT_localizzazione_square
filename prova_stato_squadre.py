"""
Prova a secco dello stato intervento delle squadre (stato_squadre.py e il suo
uso in app.py) con un finto ArcGIS in memoria: nessuna rete, nessuna
credenziale.

    python prova_stato_squadre.py
"""
import os, sys, types

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

import stato_squadre as ss

errori = []

def controlla(descrizione, ottenuto, atteso):
    esito = "ok" if ottenuto == atteso else "ERRORE"
    if ottenuto != atteso:
        errori.append(descrizione)
    print(f"[{esito}] {descrizione}: {ottenuto!r}" + ("" if ottenuto == atteso else f" (atteso {atteso!r})"))


# --- regole pure --------------------------------------------------------------
controlla("normalizza 'ALFA 1'", ss.normalizza("ALFA 1"), "ALFA1")
controlla("normalizza ' alfa  1 '", ss.normalizza(" alfa  1 "), "ALFA1")
controlla("normalizza None", ss.normalizza(None), "")

righe = [
    {"Squadre_mezzi": "ALFA 1; APS 120", "Stato_oracle": "A"},
    {"Squadre_mezzi": "DELTA 1; APS MAN + CA BOSCHI_3 | ALFA 2; ABP", "Stato_oracle": "P"},
    {"Squadre_mezzi": "SIERRA 1; APS", "Stato_oracle": "S"},      # sospeso: ignorato
    {"Squadre_mezzi": None, "Stato_oracle": "A"},                 # senza squadre
    {"Squadre_mezzi": "MIKE 1; APS", "Stato_oracle": None},       # senza stato
    {"Squadre_mezzi": "ALFA 10; AS", "Stato_oracle": "A"},        # ALFA10 non è ALFA1
]
stati = ss.stati_da_interventi(righe)
controlla("stati letti", stati, {"ALFA1": "A", "DELTA1": "P", "ALFA2": "P", "ALFA10": "A"})

doppio = ss.stati_da_interventi([
    {"Squadre_mezzi": "ALFA 1; APS", "Stato_oracle": "P"},
    {"Squadre_mezzi": "ALFA 1; AS", "Stato_oracle": "A"},
])
controlla("su due interventi vince sul posto", doppio, {"ALFA1": "P"})

# --- cache e errori -------------------------------------------------------------
letture = []
tempo = [1000.0]
dati = [righe]

def leggi():
    letture.append(tempo[0])
    if dati[0] is None:
        raise ConnectionError("rete giù")
    return dati[0]

st = ss.StatoSquadre(leggi, durata_s=20, orologio=lambda: tempo[0])
controlla("ALFA1 assegnato", st.stato("ALFA1"), "A")
controlla("ALFA2 sul posto", st.stato("ALFA2"), "P")
controlla("TEST1 senza intervento", st.stato("TEST1"), "")
controlla("una sola lettura per più posizioni", len(letture), 1)

tempo[0] += 21
dati[0] = [{"Squadre_mezzi": "ALFA 1; APS 120", "Stato_oracle": "P"}]
controlla("dopo 20 s rilegge: ALFA1 sul posto", st.stato("ALFA1"), "P")
controlla("ALFA2 non più su interventi", st.stato("ALFA2"), "")

tempo[0] += 21
dati[0] = None
controlla("lettura fallita: stato non disponibile", st.stato("ALFA1"), None)
tempo[0] += 5
controlla("niente nuova lettura prima di 20 s", len(letture), 3)
tempo[0] += 16
dati[0] = righe
controlla("dopo l'errore riprova", st.stato("ALFA1"), "A")


# --- app.py con un finto ArcGIS ------------------------------------------------
POS = "https://finto/Posizione_partenze2_PT/FeatureServer/0"
INT = "https://finto/Interventi/FeatureServer/0"
LAYERS = {POS: {}, INT: {}}
query_fatte = []

def query_features(layer_url, where, out_fields):
    query_fatte.append((layer_url, where))
    righe = [dict(a, OBJECTID=oid) for oid, a in LAYERS[layer_url].items()]
    if layer_url == INT:
        return [r for r in righe if r.get("Fase") == "intervento in corso"]
    oper = int(where.split("'")[1])
    return [r for r in righe if r.get("OperatorID") == oper]

def apply_edits(layer_url, adds=None, updates=None, deletes=None):
    store = LAYERS[layer_url]
    for f in adds or []:
        store[len(store) + 1] = dict(f["attributes"])
    for f in updates or []:
        store[f["attributes"]["OBJECTID"]].update(f["attributes"])
    return {"ok": True}

finto = types.ModuleType("arcgis_client")
finto.query_features = query_features
finto.apply_edits = apply_edits
sys.modules["arcgis_client"] = finto

os.environ.update({
    "TELEGRAM_BOT_TOKEN": "finto", "ARCGIS_CLIENT_ID": "finto", "ARCGIS_CLIENT_SECRET": "finto",
    "ARCGIS_FEATURE_LAYER_URL": POS, "ARCGIS_INTERVENTI_LAYER_URL": INT, "DEVICE_TOKENS": "",
})
import app

LAYERS[INT][1] = {"Fase": "intervento in corso", "Squadre_mezzi": "ALFA 1; APS 120", "Stato_oracle": "A"}
LAYERS[INT][2] = {"Fase": "chiamata in attesa", "Squadre_mezzi": None, "Stato_oracle": None}

app.upsert_position(-1, "ALFA1", 43.93, 10.91, da_app=True)
app.upsert_position(-2, "ALFA2", 43.93, 10.92, da_app=True)
pos = {a["OperatorName"]: a for a in LAYERS[POS].values()}
controlla("app: ALFA1 scritto assegnato", pos["ALFA1"].get("Stato_intervento"), "A")
controlla("app: ALFA2 scritto vuoto", "Stato_intervento" in pos["ALFA2"] and pos["ALFA2"]["Stato_intervento"], None)
controlla("app: query interventi con filtro sulla fase",
          [w for u, w in query_fatte if u == INT], ["Fase='intervento in corso'"])

# Lettura interventi rotta: il campo resta com'era
app.STATO_SQUADRE._letto_alle = None
app.STATO_SQUADRE._leggi = lambda: (_ for _ in ()).throw(RuntimeError("Errore query ArcGIS"))
app.upsert_position(-1, "ALFA1", 43.94, 10.91, da_app=True)
pos = {a["OperatorName"]: a for a in LAYERS[POS].values()}
controlla("app: con errore ALFA1 resta assegnato", pos["ALFA1"].get("Stato_intervento"), "A")
controlla("app: con errore la posizione si aggiorna lo stesso", pos["ALFA1"]["Latitudine"], 43.94)

# Senza la variabile d'ambiente il campo non si tocca
app.STATO_SQUADRE = None
LAYERS[POS][1].pop("Stato_intervento")
app.upsert_position(-1, "ALFA1", 43.95, 10.91, da_app=True)
controlla("app: funzione spenta, campo non scritto", "Stato_intervento" in LAYERS[POS][1], False)

print()
print("TUTTO OK" if not errori else f"{len(errori)} ERRORI: {errori}")
sys.exit(1 if errori else 0)
