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
import stato_squadre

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

# Stato "in movimento" per le app: da questa velocità in su (km/h), quando
# l'app la manda; altrimenti uno spostamento oltre questa distanza minima (m)
SOGLIA_VELOCITA_KMH = 5.0
SOGLIA_DISTANZA_APP_M = 50.0

# Layer degli interventi (lo stesso che scrive sync_interventi in sala
# operativa), solo in lettura: da lì lo stato dell'intervento su cui si trova
# la squadra, scritto in `Stato_intervento` per colorarla in dashboard.
# Facoltativo: se non impostato il campo non si tocca.
ARCGIS_INTERVENTI_LAYER_URL = os.environ.get("ARCGIS_INTERVENTI_LAYER_URL", "").rstrip("/")
STATO_SQUADRE = stato_squadre.StatoSquadre(
    lambda: query_features(ARCGIS_INTERVENTI_LAYER_URL,
                           where=stato_squadre.where_interventi(),
                           out_fields=stato_squadre.CAMPI_INTERVENTI)
) if ARCGIS_INTERVENTI_LAYER_URL else None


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
        out_fields="OBJECTID,Latitudine,Longitudine,Data_ora",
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
                     live_period=None, heading=None, horizontal_accuracy=None,
                     da_app=False, velocita_kmh=None, batteria_pct=None, in_carica=None):
    """
    Crea o aggiorna la posizione dell'operatore sul Feature Layer.

    `da_app` = posizione da app dedicata (Traccar/OwnTracks): lì lo stato si
    ricava dalla velocità misurata dal telefono quando c'è, e la Direzione si
    scrive solo in movimento. Telegram (da_app=False) resta con la regola
    della sola distanza.
    """
    now_ms = int(time.time() * 1000)
    live_until_ms = now_ms + (live_period * 1000) if live_period else None

    existing = find_existing_feature(operator_id)

    distanza = None
    if existing and existing.get("Latitudine") is not None and existing.get("Longitudine") is not None:
        distanza = distanza_metri(existing["Latitudine"], existing["Longitudine"], lat, lon)

    if da_app and velocita_kmh is not None:
        # La velocità del GPS non risente dei salti di posizione: è il dato
        # più affidabile per dire se il mezzo si muove
        moving_status = "in movimento" if velocita_kmh >= SOGLIA_VELOCITA_KMH else "fermo"
        regola = f"velocità {velocita_kmh:.0f} km/h"
    elif distanza is not None:
        # Soglia dinamica: un minimo fisso, o il doppio della precisione se più
        # larga (evita falsi "in movimento" per il solo rumore del GPS). Per le
        # app il minimo è più alto: senza velocità l'app è quasi sempre ferma,
        # e un salto di 20-30 m con buona precisione non è una partenza.
        minimo = SOGLIA_DISTANZA_APP_M if da_app else 15.0
        soglia = max(minimo, 2 * horizontal_accuracy) if horizontal_accuracy else minimo
        moving_status = "in movimento" if distanza > soglia else "fermo"
        regola = f"soglia {soglia:.1f}m"
    else:
        # Prima posizione ricevuta, non c'è ancora un punto precedente da confrontare
        moving_status = "fermo"
        regola = "prima posizione"

    # Velocità stimata da distanza e tempo: solo nel log, per controllare che
    # l'unità di `speed` dell'app sia quella attesa (nodi). Nessuna coordinata.
    stima = ""
    if distanza is not None and existing.get("Data_ora"):
        secondi = (now_ms - existing["Data_ora"]) / 1000
        if secondi > 0:
            stima = f", stimata {distanza / secondi * 3.6:.0f} km/h su {secondi:.0f}s"
    log.info("Operatore %s: distanza %s, %s%s -> %s", operator_id,
             f"{distanza:.1f}m" if distanza is not None else "-", regola, stima, moving_status)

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
    if da_app:
        # Solo la direzione appena ricevuta, e solo in movimento: senza
        # `bearing` (o da fermo) il campo si svuota, mai un valore vecchio
        attributes["Direzione"] = heading if moving_status == "in movimento" else None
    elif heading is not None:
        attributes["Direzione"] = heading
    if da_app:
        # Velocità misurata dal telefono, in km/h. Senza `speed` (da fermo o
        # senza fix GPS) si svuota: meglio un campo vuoto che la velocità
        # dell'ultima marcia rimasta sul punto di un mezzo ormai fermo.
        attributes["Velocita_kmh"] = round(velocita_kmh) if velocita_kmh is not None else None
    if horizontal_accuracy is not None:
        attributes["Precisione_m"] = horizontal_accuracy
    # Batteria del telefono (solo app). Se i campi non esistono sul layer,
    # ArcGIS scarta questi attributi in silenzio: nessun errore.
    if batteria_pct is not None:
        attributes["Batteria_pct"] = batteria_pct
    if in_carica is not None:
        attributes["In_carica"] = "sì" if in_carica else "no"
    if STATO_SQUADRE is not None:
        # "A" assegnato, "P" sul posto, vuoto se la squadra non è su un
        # intervento. Se la lettura degli interventi fallisce il campo resta
        # com'era (None = non scriverlo).
        stato = STATO_SQUADRE.stato(operator_name)
        if stato is not None:
            attributes["Stato_intervento"] = stato or None
            log.info("Operatore %s: stato intervento %s", operator_id, stato or "-")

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
                         horizontal_accuracy=dati["precisione"],
                         da_app=True, velocita_kmh=dati["velocita_kmh"],
                         batteria_pct=dati["batteria_pct"], in_carica=dati["in_carica"])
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