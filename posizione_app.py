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


def _normalizza(lat, lon, precisione, direzione):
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
    return {"lat": lat, "lon": lon, "precisione": precisione, "direzione": direzione}


def da_osmand(parametri) -> dict:
    """Formato di Traccar Client: lat, lon, accuracy, bearing (query o form)."""
    return _normalizza(parametri.get("lat"), parametri.get("lon"),
                       parametri.get("accuracy"), parametri.get("bearing"))


def da_owntracks(corpo: dict) -> dict | None:
    """
    Formato OwnTracks HTTP (JSON). Restituisce None per i messaggi che non
    sono posizioni (lwt, transition, ecc.): vanno accettati e ignorati.
    """
    if corpo.get("_type") != "location":
        return None
    return _normalizza(corpo.get("lat"), corpo.get("lon"),
                       corpo.get("acc"), corpo.get("cog"))
