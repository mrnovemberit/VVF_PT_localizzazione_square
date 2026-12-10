"""
Controlla che il Feature Layer sia stato creato come si deve, prima di
lanciare il sincronizzatore per davvero.

Verifica tre cose che, se sbagliate, non danno errore ma fanno perdere ore:

1. che tutti i campi esistano con il nome esatto — ArcGIS scarta in silenzio
   gli attributi che non trovano un campo corrispondente, quindi uno
   "Stato_Oracle" con la O maiuscola non protesta, resta solo sempre vuoto;
2. che i tipi siano quelli giusti e le stringhe abbastanza lunghe;
3. che la modifica sia abilitata, altrimenti applyEdits verrà respinto.

Uso:
    python verifica_campi.py                  (legge .env)
    python verifica_campi.py .env.charlie      (legge un file di configurazione diverso)
"""

import os
import sys

from arcgis_client import descrivi_layer
from sync_interventi import carica_env_locale

# Nome del campo -> (tipi ArcGIS ammessi, lunghezza minima per le stringhe)
CAMPI_ATTESI = {
    "Chiave": (("esriFieldTypeString",), 50),
    "Fase": (("esriFieldTypeString",), 30),
    "Numero": (("esriFieldTypeString",), 30),
    "Tipologia": (("esriFieldTypeString",), 120),
    "Dettaglio_tipologia": (("esriFieldTypeString",), 255),
    "Indirizzo": (("esriFieldTypeString",), 255),
    "Civico_km": (("esriFieldTypeString",), 30),
    "Comune": (("esriFieldTypeString",), 80),
    "Provincia": (("esriFieldTypeString",), 5),
    "Data_chiamata": (("esriFieldTypeDate",), None),
    "Ora_uscita": (("esriFieldTypeDate",), None),
    "Ora_arrivo": (("esriFieldTypeDate",), None),
    "Ora_partenza_luogo": (("esriFieldTypeDate",), None),
    "Ora_rientro": (("esriFieldTypeDate",), None),
    "Stato_oracle": (("esriFieldTypeString",), 10),
    "Squadre_mezzi": (("esriFieldTypeString",), 500),
    "Num_mezzi": (("esriFieldTypeInteger", "esriFieldTypeSmallInteger"), None),
    "Enti_intervenuti": (("esriFieldTypeString",), 10),
    "Priorita": (("esriFieldTypeInteger", "esriFieldTypeSmallInteger"), None),
    "Note": (("esriFieldTypeString",), 1000),
    "Zona_competenza": (("esriFieldTypeString",), 50),
    "Area_emergenza": (("esriFieldTypeString",), 10),
    "Minuti_apertura": (("esriFieldTypeInteger", "esriFieldTypeSmallInteger"), None),
    "Ultimo_agg": (("esriFieldTypeDate",), None),
    "Latitudine": (("esriFieldTypeDouble",), None),
    "Longitudine": (("esriFieldTypeDouble",), None),
    "Posizione_stimata": (("esriFieldTypeString",), 10),
}


# Layer facoltativo dei percorsi stradali (ARCGIS_PERCORSI_LAYER_URL), a linee.
CAMPI_PERCORSI = {
    "Chiave_percorso": (("esriFieldTypeString",), 100),
    "Chiave": (("esriFieldTypeString",), 50),
    "Sede": (("esriFieldTypeString",), 10),
    "Squadra_mezzo": (("esriFieldTypeString",), 100),
    "Durata_min": (("esriFieldTypeDouble",), None),
    "Distanza_km": (("esriFieldTypeDouble",), None),
    "Ora_uscita": (("esriFieldTypeDate",), None),
    "Ultimo_agg": (("esriFieldTypeDate",), None),
}


# Layer facoltativo delle possibili interruzioni (ARCGIS_INTERRUZIONI_LAYER_URL),
# a punti: vedi interruzioni.py.
CAMPI_INTERRUZIONI = {
    "Chiave_punto": (("esriFieldTypeString",), 150),
}

# Campi letti dal layer delle ordinanze (ARCGIS_ORDINANZE_LAYER_URL), in sola
# lettura: se qualcuno li rinomina, le chiusure non si troverebbero più.
CAMPI_ORDINANZE = {
    "Tipologia_Interruzione": (("esriFieldTypeString",), None),
    "Inizio": (("esriFieldTypeDate",), None),
    "Fine": (("esriFieldTypeDate",), None),
    "EditDate": (("esriFieldTypeDate",), None),
}


def verifica_layer_accessorio(layer_url, etichetta, geometria, campi, scrittura=True):
    """
    Stesso controllo del layer principale, per i layer facoltativi (percorsi,
    interruzioni, ordinanze). scrittura=False per un layer solo da leggere.
    """
    definizione = descrivi_layer(layer_url)
    sul_layer = {c["name"]: c for c in definizione.get("fields", [])}
    problemi = []

    print("\nLayer {}: {}".format(etichetta.lower(), definizione.get("name", "?")))
    print("Geometria: {}".format(definizione.get("geometryType", "?")))

    if definizione.get("geometryType") != geometria:
        problemi.append("{}: il layer non è di tipo {}".format(
            etichetta, {"esriGeometryPolyline": "Linea", "esriGeometryPoint": "Punto"}.get(geometria, geometria)))

    capacita = definizione.get("capabilities", "")
    for necessaria in (("Create", "Update", "Delete") if scrittura else ("Query",)):
        if necessaria not in capacita:
            problemi.append(
                "{}: manca '{}' fra le capacità ({})".format(
                    etichetta, necessaria, capacita or "nessuna"
                )
            )

    for nome, (tipi_ammessi, lunghezza_minima) in campi.items():
        campo = sul_layer.get(nome)
        if campo is None:
            simile = [n for n in sul_layer if n.lower() == nome.lower()]
            problemi.append(
                "{}: campo '{}' scritto come '{}', va rinominato".format(etichetta, nome, simile[0])
                if simile else "{}: campo '{}' mancante".format(etichetta, nome)
            )
        elif campo["type"] not in tipi_ammessi:
            problemi.append(
                "{}: campo '{}' di tipo {}, atteso {}".format(
                    etichetta, nome, campo["type"], " o ".join(tipi_ammessi)
                )
            )
        elif lunghezza_minima and (campo.get("length") or 0) < lunghezza_minima:
            problemi.append(
                "{}: campo '{}' lungo {}, servono almeno {} caratteri".format(
                    etichetta, nome, campo.get("length"), lunghezza_minima
                )
            )
    return problemi


def campi_prodotti_dal_codice():
    """
    I campi che il parser scrive davvero, letti dagli XML di esempio.
    Serve a non far divergere questo elenco dal codice: se un domani si
    aggiunge un campo al parser e non qui, il controllo lo segnala.
    """
    import parser_xml as px

    cartella = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esempi")
    campi = {campo for _, campo in px.SEQUENZA_ORARI}
    for feature in (
        px.leggi_chiamate(os.path.join(cartella, "chiamate_interventi.XML"))
        + px.leggi_interventi(os.path.join(cartella, "interventi.XML"))
    ):
        campi |= set(feature["attributes"])
    return campi


def main():
    nome_env = sys.argv[1] if len(sys.argv) > 1 else ".env"
    carica_env_locale(nome_env)

    layer_url = os.environ.get("ARCGIS_INTERVENTI_LAYER_URL", "").rstrip("/")
    if not layer_url:
        print("Manca ARCGIS_INTERVENTI_LAYER_URL (nel .env o nell'ambiente)")
        return 1

    definizione = descrivi_layer(layer_url)
    sul_layer = {c["name"]: c for c in definizione.get("fields", [])}
    problemi = []

    print("Layer: {}".format(definizione.get("name", "?")))
    print("Geometria: {}".format(definizione.get("geometryType", "?")))
    print("Campi trovati: {}\n".format(len(sul_layer)))

    if definizione.get("geometryType") != "esriGeometryPoint":
        problemi.append("Il layer non è di tipo Punto")

    capacita = definizione.get("capabilities", "")
    for necessaria in ("Create", "Update", "Delete"):
        if necessaria not in capacita:
            problemi.append(
                "Modifica non abilitata: manca '{}' fra le capacità ({}). "
                "Vai in Impostazioni dell'elemento e abilita la modifica.".format(
                    necessaria, capacita or "nessuna"
                )
            )

    for nome, (tipi_ammessi, lunghezza_minima) in CAMPI_ATTESI.items():
        campo = sul_layer.get(nome)
        if campo is None:
            # Nome sbagliato o solo maiuscole diverse? Meglio dirlo subito.
            simile = [n for n in sul_layer if n.lower() == nome.lower()]
            if simile:
                problemi.append(
                    "Campo '{}' scritto come '{}': i nomi fanno differenza fra "
                    "maiuscole e minuscole, va rinominato".format(nome, simile[0])
                )
            else:
                problemi.append("Campo '{}' mancante".format(nome))
            continue

        if campo["type"] not in tipi_ammessi:
            problemi.append(
                "Campo '{}' di tipo {}, atteso {}".format(
                    nome, campo["type"], " o ".join(tipi_ammessi)
                )
            )
        elif lunghezza_minima and (campo.get("length") or 0) < lunghezza_minima:
            problemi.append(
                "Campo '{}' lungo {}, servono almeno {} caratteri".format(
                    nome, campo.get("length"), lunghezza_minima
                )
            )

    try:
        mancanti_nel_controllo = campi_prodotti_dal_codice() - set(CAMPI_ATTESI)
    except FileNotFoundError:
        # La cartella esempi/ è comoda per collaudare in locale ma non
        # indispensabile: sul PC del comando può mancare, senza che questo
        # impedisca il controllo dei campi (che è la parte che conta qui).
        print("(cartella esempi/ non trovata, salto il confronto con il parser)\n")
        mancanti_nel_controllo = set()
    if mancanti_nel_controllo:
        problemi.append(
            "Il parser produce campi non previsti da questo controllo: {}. "
            "Vanno aggiunti sia al layer sia a CAMPI_ATTESI.".format(
                ", ".join(sorted(mancanti_nel_controllo))
            )
        )

    percorsi_url = os.environ.get("ARCGIS_PERCORSI_LAYER_URL", "").rstrip("/")
    if percorsi_url:
        problemi += verifica_layer_accessorio(
            percorsi_url, "Percorsi", "esriGeometryPolyline", CAMPI_PERCORSI)

    interruzioni_url = os.environ.get("ARCGIS_INTERRUZIONI_LAYER_URL", "").rstrip("/")
    if interruzioni_url:
        problemi += verifica_layer_accessorio(
            interruzioni_url, "Interruzioni", "esriGeometryPoint", CAMPI_INTERRUZIONI)

    ordinanze_url = os.environ.get("ARCGIS_ORDINANZE_LAYER_URL", "").rstrip("/")
    if ordinanze_url:
        problemi += verifica_layer_accessorio(
            ordinanze_url, "Ordinanze", "esriGeometryPolyline", CAMPI_ORDINANZE,
            scrittura=False)

    if problemi:
        print("Da sistemare:\n")
        for problema in problemi:
            print("  - {}".format(problema))
        return 1

    print("Tutto a posto: i {} campi ci sono con nome e tipo giusti, "
          "e la modifica è abilitata.".format(len(CAMPI_ATTESI)))
    print("Puoi lanciare: python sync_interventi.py --once")
    return 0


if __name__ == "__main__":
    sys.exit(main())
