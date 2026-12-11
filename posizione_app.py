"""
Lettura e validazione delle posizioni inviate da app Android dedicate
(Traccar Client in formato OsmAnd, OwnTracks in modalità HTTP).

Solo parsing e autenticazione, nessuna rete: collaudabile a secco.
Le coordinate e i token non vanno mai scritti nei log.
"""

import hmac
import math
import zlib

LUNGHEZZA_MIN_TOKEN = 16


def carica_token(valore: str) -> dict:
    """
    Legge DEVICE_TOKENS ("ALFA1=token1,ALFA2=token2") e restituisce
    {token: nome_dispositivo}. Rifiuta token troppo corti o duplicati: un
    token debole o condiviso renderebbe inutile l'autenticazione.
    """
    risultato = {}
    for voce in (valore or "").split(","):
        voce = voce.strip()
        if not voce:
            continue
        nome, sep, token = voce.partition("=")
        nome, token = nome.strip(), token.strip()
        if not sep or not nome or not token:
            raise ValueError(f"Voce DEVICE_TOKENS non valida: «{nome or voce}»")
        if len(token) < LUNGHEZZA_MIN_TOKEN:
            raise ValueError(
                f"Token di {nome} troppo corto (minimo {LUNGHEZZA_MIN_TOKEN} caratteri)")
        if token in risultato:
            raise ValueError(f"Token duplicato per {nome}")
        risultato[token] = nome
    id_visti = {}
    for nome in risultato.values():
        altro = id_visti.setdefault(id_operatore(nome), nome)
        if altro != nome:
            raise ValueError(f"I nomi {altro} e {nome} danno lo stesso OperatorID")
    return risultato


def id_operatore(nome: str) -> int:
    """
    OperatorID sul layer è un intero (per Telegram è l'ID utente, sempre
    positivo). Per i telefoni con app dedicata ricaviamo dal nome un intero
    NEGATIVO e stabile: non può collidere con gli ID Telegram e lo stesso
    dispositivo cade sempre sulla stessa feature.
    """
    return -(zlib.crc32(nome.encode("utf-8")) % 2_000_000_000) - 1


def riconosci_dispositivo(token_noti: dict, candidati) -> str | None:
    """
    Confronta in tempo costante ogni segreto presentato con i token noti.
    Restituisce il nome del dispositivo, o None se nessuno corrisponde.
    Il nome arriva sempre dal token, mai da ciò che dichiara il client:
    un dispositivo non può spacciarsi per un altro.
    """
    trovato = None
    for presentato in candidati:
        if not presentato:
            continue
        for token, nome in token_noti.items():
            if hmac.compare_digest(presentato.encode(), token.encode()):
                trovato = nome
    return trovato


def _numero(valore):
    """Converte in float, None se assente o non finito."""
    if valore in (None, ""):
        return None
    try:
        n = float(str(valore).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


# Traccar Client (protocollo OsmAnd) manda `speed` in nodi
NODI_IN_KMH = 1.852


def _batteria(valore):
    """Percentuale di batteria 0-100 come intero, None se assente o assurda."""
    n = _numero(valore)
    return round(n) if n is not None and 0 <= n <= 100 else None


def _normalizza(lat, lon, precisione, direzione, velocita_kmh=None,
                batteria_pct=None, in_carica=None):
    lat, lon = _numero(lat), _numero(lon)
    if lat is None or lon is None:
        raise ValueError("coordinate mancanti o non numeriche")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinate fuori intervallo")
    precisione = _numero(precisione)
    if precisione is not None and precisione < 0:
        precisione = None
    direzione = _numero(direzione)
    if direzione is not None and not (0 <= direzione <= 360):
        direzione = None
    # Velocità assente = l'app non l'aveva (da fermo o senza fix GPS): resta None
    if velocita_kmh is not None and velocita_kmh < 0:
        velocita_kmh = None
    return {"lat": lat, "lon": lon, "precisione": precisione, "direzione": direzione,
            "velocita_kmh": velocita_kmh, "batteria_pct": _batteria(batteria_pct),
            "in_carica": in_carica}


def da_osmand(parametri) -> dict:
    """
    Formato di Traccar Client: lat, lon, accuracy, bearing, speed (query o
    form). `speed` (nodi) e `bearing` arrivano solo in movimento con fix GPS:
    da fermo o con posizione da rete l'app li omette (verificato 11/12/2026).
    """
    nodi = _numero(parametri.get("speed"))
    # `batt` = percentuale, `charge` = "true"/"false" (telefono sotto carica)
    carica = str(parametri.get("charge", "")).strip().lower()
    in_carica = True if carica in ("true", "1") else False if carica in ("false", "0") else None
    return _normalizza(parametri.get("lat"), parametri.get("lon"),
                       parametri.get("accuracy"), parametri.get("bearing"),
                       nodi * NODI_IN_KMH if nodi is not None else None,
                       parametri.get("batt"), in_carica)


def da_owntracks(corpo: dict) -> dict | None:
    """
    Formato OwnTracks HTTP (JSON). Restituisce None per i messaggi che non
    sono posizioni (lwt, transition, ecc.): vanno accettati e ignorati.
    """
    if corpo.get("_type") != "location":
        return None
    # OwnTracks: `vel` è già in km/h; `bs` stato batteria (2 = in carica,
    # 3 = carica completa e collegato, 1 = scollegato, 0 = sconosciuto)
    stato = corpo.get("bs")
    in_carica = True if stato in (2, 3) else False if stato == 1 else None
    return _normalizza(corpo.get("lat"), corpo.get("lon"),
                       corpo.get("acc"), corpo.get("cog"), _numero(corpo.get("vel")),
                       corpo.get("batt"), in_carica)
