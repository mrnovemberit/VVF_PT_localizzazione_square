"""
Ponte Telegram -> ArcGIS Feature Layer
Riceve le posizioni live condivise via bot Telegram e le scrive
sul Feature Layer ArcGIS Online tramite l'endpoint REST applyEdits.
"""

import os
import time
import math
import logging
import requests
from flask import Flask, request, jsonify

from arcgis_client import query_features, apply_edits
import posizione_app

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bridge")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # le posizioni sono pochi byte

# ---------------------------------------------------------------------------
# Configurazione (letta da variabili d'ambiente, mai hardcoded nel codice)
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ARCGIS_FEATURE_LAYER_URL = os.environ["ARCGIS_FEATURE_LAYER_URL"].rstrip("/")
# Es: https://services.arcgis.com/XXXX/arcgis/rest/services/Posizione_partenze2_PT/FeatureServer/0

# Le credenziali OAuth le legge arcgis_client al momento del bisogno; qui
# controlliamo solo che siano impostate, così un errore di configurazione
# emerge all'avvio del servizio e non al primo update ricevuto.
for _chiave in ("ARCGIS_CLIENT_ID", "ARCGIS_CLIENT_SECRET"):
    if not os.environ.get(_chiave):
        raise RuntimeError(f"Variabile d'ambiente mancante: {_chiave}")

# Un token segreto a tua scelta, usato per verificare che le richieste al
# webhook arrivino davvero da Telegram e non da terzi (vedi setWebhook più sotto)
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")

# Token dei telefoni con app dedicata (Traccar Client / OwnTracks), formato
# "ALFA1=token1,ALFA2=token2". Se vuoto l'endpoint /posizione resta spento.
TOKEN_DISPOSITIVI = posizione_app.carica_token(os.environ.get("DEVICE_TOKENS", ""))


# ---------------------------------------------------------------------------
# Operazioni sul Feature Layer
# ---------------------------------------------------------------------------
def find_existing_feature(operator_id: str):
    """
    Cerca se esiste già una feature per questo operatore, e in tal caso
    restituisce anche la sua ultima posizione nota (serve per calcolare
    lo spostamento rispetto al nuovo update). Interroghiamo direttamente
    ArcGIS ad ogni update (niente storage esterno da mantenere) - per il
    volume di richieste di questo progetto è pienamente sufficiente.
    """
    trovate = query_features(
        ARCGIS_FEATURE_LAYER_URL,
        where=f"OperatorID='{operator_id}'",
        out_fields="OBJECTID,Latitudine,Longitudine",
    )
    return trovate[0] if trovate else None


def distanza_metri(lat1, lon1, lat2, lon2):
    """Distanza approssimata in metri tra due coordinate (formula di Haversine)."""
    raggio_terra = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * raggio_terra * math.asin(math.sqrt(a))


def upsert_position(operator_id: str, operator_name: str, lat: float, lon: float,
                     live_period=None, heading=None, horizontal_accuracy=None):
    """Crea o aggiorna la posizione dell'operatore sul Feature Layer."""
    now_ms = int(time.time() * 1000)
    live_until_ms = now_ms + (live_period * 1000) if live_period else None

    existing = find_existing_feature(operator_id)

    # Soglia dinamica: almeno 15m, o il doppio della precisione GPS se questa
    # è più larga (evita falsi "in movimento" per il solo rumore del GPS)
    if existing and existing.get("Latitudine") is not None and existing.get("Longitudine") is not None:
        soglia = max(15.0, 2 * horizontal_accuracy) if horizontal_accuracy else 15.0
        distanza = distanza_metri(existing["Latitudine"], existing["Longitudine"], lat, lon)
        moving_status = "in movimento" if distanza > soglia else "fermo"
        log.info("Operatore %s: distanza %.1fm, soglia %.1fm -> %s",
                  operator_id, distanza, soglia, moving_status)
    else:
        # Prima posizione ricevuta, non c'è ancora un punto precedente da confrontare
        moving_status = "fermo"

    attributes = {
        "OperatorID": operator_id,
        "OperatorName": operator_name,
        "Data_ora": now_ms,
        "Status": "live",
        "Moving_status": moving_status,
        "Latitudine": lat,
        "Longitudine": lon,
    }
    if live_until_ms:
        attributes["LiveUntil"] = live_until_ms
    if heading is not None:
        attributes["Direzione"] = heading
    if horizontal_accuracy is not None:
        attributes["Precisione_m"] = horizontal_accuracy

    geometry = {"x": lon, "y": lat, "spatialReference": {"wkid": 4326}}

    feature = {"attributes": attributes, "geometry": geometry}
    if existing:
        feature["attributes"]["OBJECTID"] = existing["OBJECTID"]
        result = apply_edits(ARCGIS_FEATURE_LAYER_URL, updates=[feature])
    else:
        result = apply_edits(ARCGIS_FEATURE_LAYER_URL, adds=[feature])

    log.info("Risultato applyEdits per %s: %s", operator_id, result)
    return result


# ---------------------------------------------------------------------------
# Risposte del bot
# ---------------------------------------------------------------------------
MESSAGGIO_BENVENUTO = (
    "Benvenuto nel Tracciatore di posizione per SO di VVF Pistoia.\n\n"
    "1. Tocca la graffetta (📎) in questa chat\n"
    "2. Scegli «Posizione»\n"
    "3. Tocca «Posizione in tempo reale...»\n"
    "4. Selezione «Fino a disattivazione»\n"
    "5. Clicca su «Condividi»\n\n\n"
    "Per interrompere, in questa chat tocca «Interrompi condivisione»"
)


def invia_messaggio(chat_id, testo):
    """Manda un messaggio dal bot. Un errore qui non deve mai bloccare il webhook."""
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data={"chat_id": chat_id, "text": testo},
            timeout=10,
        )
        resp.raise_for_status()
    except Exception:
        log.exception("Impossibile inviare il messaggio di benvenuto")


# ---------------------------------------------------------------------------
# Webhook Telegram
# ---------------------------------------------------------------------------
@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    # Verifica che la richiesta arrivi davvero da Telegram (header segreto
    # impostato in fase di setWebhook, vedi setup_webhook.py)
    if WEBHOOK_SECRET:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if header_secret != WEBHOOK_SECRET:
            log.warning("Richiesta webhook con secret non valido, ignorata")
            return jsonify({"ok": False}), 403

    update = request.get_json(silent=True) or {}
    log.info("Update ricevuto: %s", update)

    message = update.get("message") or update.get("edited_message")
    if not message:
        return jsonify({"ok": True})  # update non rilevante, ignoralo

    # Primo avvio della chat (link t.me/...?start=vvf o pulsante Avvia):
    # rispondiamo con le istruzioni per condividere la posizione
    testo = message.get("text", "")
    if testo.startswith("/start") and message.get("chat", {}).get("id"):
        invia_messaggio(message["chat"]["id"], MESSAGGIO_BENVENUTO)
        return jsonify({"ok": True})

    location = message.get("location")
    if not location:
        return jsonify({"ok": True})  # non è un update di posizione

    from_user = message.get("from", {})
    operator_id = str(from_user.get("id", "unknown"))
    operator_name = from_user.get("first_name", "Operatore")
    if from_user.get("last_name"):
        operator_name += f" {from_user['last_name']}"

    lat = location["latitude"]
    lon = location["longitude"]
    live_period = location.get("live_period")  # presente solo nel primo messaggio
    heading = location.get("heading")
    horizontal_accuracy = location.get("horizontal_accuracy")

    try:
        upsert_position(operator_id, operator_name, lat, lon, live_period,
                         heading, horizontal_accuracy)
    except Exception:
        log.exception("Errore scrivendo su ArcGIS")
        return jsonify({"ok": False}), 500

    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Posizioni da app Android dedicata (alternativa a Telegram)
# ---------------------------------------------------------------------------
@app.route("/posizione", methods=["GET", "POST"])
def posizione():
    """
    Accetta Traccar Client (OsmAnd: lat, lon, accuracy, bearing) e OwnTracks
    in modalità HTTP (JSON). Il token può arrivare come password Basic,
    Bearer, parametro `token` o `id` (il "device identifier" di Traccar).
    Il nome del dispositivo si ricava dal token. Mai loggare token o coordinate.
    """
    if not TOKEN_DISPOSITIVI:
        return jsonify({"ok": False}), 404

    corpo = request.get_json(silent=True) if request.is_json else None
    candidati = [request.args.get("token"), request.args.get("id"),
                 request.form.get("token"), request.form.get("id")]
    auth = request.authorization
    if auth:
        candidati += [auth.password, auth.username]
    intestazione = request.headers.get("Authorization", "")
    if intestazione.lower().startswith("bearer "):
        candidati.append(intestazione[7:].strip())

    nome = posizione_app.riconosci_dispositivo(TOKEN_DISPOSITIVI, candidati)
    if not nome:
        log.warning("/posizione: token non valido, richiesta rifiutata")
        return jsonify({"ok": False}), 401

    # Diagnostica: solo i NOMI dei campi ricevuti, mai i valori (token e
    # coordinate restano fuori dai log). Serve a vedere se l'app manda `speed`.
    campi = set(request.values.keys())
    if isinstance(corpo, dict):
        campi |= {f"json.{k}" for k in corpo.keys()}
    log.info("/posizione da %s, campi ricevuti: %s", nome, ", ".join(sorted(campi)))

    try:
        if isinstance(corpo, dict) and "_type" in corpo:
            dati = posizione_app.da_owntracks(corpo)
            if dati is None:  # non è una posizione (lwt, transition...)
                return jsonify([])
            risposta_ok = jsonify([])  # OwnTracks si aspetta un array JSON
        else:
            dati = posizione_app.da_osmand(request.values)
            risposta_ok = jsonify({"ok": True})
    except ValueError as e:
        log.warning("/posizione da %s: dati non validi (%s)", nome, e)
        return jsonify({"ok": False}), 400

    try:
        # OperatorID intero negativo, distinto da quello Telegram: durante il
        # confronto tra i due canali ogni operatore compare con due punti
        upsert_position(posizione_app.id_operatore(nome), nome, dati["lat"], dati["lon"],
                         heading=dati["direzione"],
                         horizontal_accuracy=dati["precisione"])
    except Exception:
        log.exception("Errore scrivendo su ArcGIS (app %s)", nome)
        return jsonify({"ok": False}), 500

    log.info("/posizione: aggiornamento da %s", nome)
    return risposta_ok


@app.route("/", methods=["GET"])
def health_check():
    """Endpoint di verifica - utile anche per 'svegliare' il servizio su Render."""
    return jsonify({"status": "ok", "service": "telegram-arcgis-bridge"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)