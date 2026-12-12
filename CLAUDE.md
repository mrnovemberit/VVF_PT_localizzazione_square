# Progetto: Dashboard operativa VVF Pistoia su ArcGIS

## Scopo

Dashboard ArcGIS del comando provinciale, alimentata da flussi
indipendenti e complementari:

1. **Posizioni delle partenze** — GPS in tempo reale di 4-5 operatori, da
   due canali verso lo stesso layer: "Posizione in tempo reale" di Telegram
   o app Android dedicata (Traccar Client).
2. **Interventi e chiamate** — stato operativo provinciale letto dagli XML
   che il software Oracle del comando rigenera ad ogni modifica, invece che
   dal dato del centro nazionale (inaffidabile: interventi appesi, buchi).

## Architettura — flusso 1: posizioni

```
Telegram: Operatore --live--> Bot --webhook HTTPS--> app.py (Flask)
App:      Traccar Client --HTTPS GET/POST--> app.py /posizione
app.py --OAuth2 + applyEdits--> Feature Layer ArcGIS Online --> Webmap
```

- **Telegram**: il bot è solo un "recapito" verso `/telegram-webhook`
  (`message.location` = prima condivisione, `edited_message` = aggiornamenti).
- **App Android** (dal 08/12/2026): `/posizione` accetta Traccar Client
  (OsmAnd) e OwnTracks (JSON); parsing in `posizione_app.py`. Token per
  telefono in `DEVICE_TOKENS` su Render (`NOME=token,NOME2=token`, nome dal
  token, vuota = 404). Server URL `.../posizione` senza `/` finale. Mai
  coordinate né token nei log (`gunicorn.conf.py` toglie la query).
  `Moving_status` lo calcola il server, vedi tabella campi.
- **Checklist nuovo telefono** (Traccar Client): Device identifier = solo
  token, precisione Alta, distanza disabilitata, intervallo 30, **invio da
  fermo 60** (a 0 da fermo non invia e dopo 15 min sparisce dalla mappa),
  buffering e wake lock accesi. Batteria Samsung "Senza restrizioni" e stop app
  non usate spento; Redmi avvio automatico e scheda bloccata.
- `upsert_position` cerca la feature per `OperatorID` e fa `applyEdits`: un
  punto per operatore, che si sposta. `OperatorID` è un **intero**: ID
  Telegram (positivo) o intero negativo derivato dal nome (crc32) per le app.

## Architettura — flusso 2: interventi da XML Oracle

```
Software Oracle --2 XML rigenerati ad ogni modifica--> sync_interventi.py (polling)
  --parsing + riallineamento, OAuth2 + applyEdits--> Feature Layer Interventi_chiamate_PT
```

- File: `parser_xml.py` (solo parsing, collaudabile a secco),
  `sync_interventi.py` (ciclo e riallineamento), `arcgis_client.py` (rete),
  `percorsi.py`, `verifica_campi.py`. `costruisci_exe.py` compila il
  `sync_interventi.exe` autosufficiente (credenziali di `.env.charlie`
  incorporate) che si installa in sala operativa.
- **`LAYER_INTERVENTI.md`**: creazione layer, campi, configurazione e
  installazione sul PC del comando (anche il layer dei percorsi, sez. 8).
- **Percorsi stradali** (facoltativi, `ARCGIS_PERCORSI_LAYER_URL`): layer a
  linee `Percorsi_interventi_PT`, un percorso OSRM per partenza dalla sede
  (prima parola della squadra: ALFA=Pistoia, MIKE=Montecatini, DELTA=Pescia,
  SIERRA=San Marcello, `SEDI` in `percorsi.py`). Mai con `Posizione_stimata`.
- **Possibili interruzioni** (facoltative, `ARCGIS_INTERRUZIONI_LAYER_URL` +
  `ARCGIS_ORDINANZE_LAYER_URL`): punti `Interruzioni_percorsi_PT` dove un
  percorso corre su un'"Interruzione totale" di `ORDINANZE_STRADE/1`. Regole
  in `interruzioni.py` e `LAYER_INTERVENTI.md` sez. 9.

## Stato attuale del progetto

Telegram e filtro webmap "ultimi 15 minuti" su `Data_ora` funzionano da
tempo su Render (`https://vvf-pt-localizzazione-square.onrender.com`).

### Flusso 1 — posizioni

- [ ] **Un turno intero in servizio** con `ALFA1` e `ALFA2` (batteria,
      copertura); Telegram resta come ripiego. Poi sostituire le righe
      Telegram vecchie (Funzionario di Guardia, Mike 1, SIERRA 1) con app e
      token (ogni modifica a `DEVICE_TOKENS` riavvia Render). `TEST1` resta.
      Informativa agli operatori (dati personali)
- [ ] Cold start di Render con aggiornamenti ogni 30 s; renderer "Valori
      unici" su `Moving_status` nella webmap

### Flusso 2 — interventi da XML Oracle

- [ ] `sync_interventi.exe` su un solo PC di sala operativa (08/09/2026, in
      osservazione): verificare che l'Attività pianificata riparta dopo un
      riavvio; secondo PC (ridondanza) rimandato
- [ ] Testare il passaggio di `Note` da chiamata a intervento (promozione
      notturna di Oracle)
- [ ] Vestizione **webmap**: valori unici su `Stato_oracle` (`sospeso` da
      aggiungere) e sui percorsi (`Sede`, linea sotto i pin, popup con
      `Durata_min`/`Distanza_km`); log duplicato senza coordinate (cosmetico)

### Completato

- **Stato fermo/in movimento dalla velocità dell'app** l'11/12/2026: verificato
  in servizio, campi `Velocita_kmh`, `Batteria_pct`, `In_carica`. Dettagli nel diario.
- **ALFA1 e ALFA2 su app Traccar** il 10/12/2026: due Samsung A33 5G, vecchi
  punti Telegram rimossi; da fermo gap mediano ~105 s, nessuno stop.
- **Endpoint `/posizione`** il 08/12/2026: token per telefono, prova con un
  Redmi (un'ora a schermo spento, gap mediano 32 s; Telegram: 7-15 min).
- **Percorsi stradali sede→intervento** il 05/12/2026; exe in sala operativa
  dal 06/12, visto funzionare con un intervento vero (`.env.charlie`).

## Decisioni prese (e perché)

- **Niente database esterno** per la mappa operatore→feature: si interroga
  ArcGIS ad ogni update (il filesystem di Render free non sopravvive ai
  riavvii). Pulizia "scaduti" via filtro webmap su `Data_ora`, non un cron.
  Render free accettato nonostante il cold start (30-60 s). Nomi campo:
  `Data_ora`, non `Timestamp` (riservato).
- **App Android dedicata invece di Telegram** (08/12/2026, rivede la decisione
  di agosto): foreground service e esclusione batteria reggono molto meglio.
  Costo zero (i 9,95 $/mese di Traccar sono solo il loro server). Traccar
  Client, SDK se serve un'app nostra; OwnTracks come alternativa. **Token per
  telefono**: nome dal token, revoca togliendo la voce, ≥ 16 caratteri.
- **XML locali invece del dato nazionale**, con **riallineamento** invece di
  inseguire gli eventi: il layer si porta a coincidere col file
  (`adds`/`updates`/`deletes`). Guardie: riallineamento **per fase** e
  **seconda lettura vuota consecutiva** prima di cancellare tutto (un file
  troncato mentre Oracle lo riscrive non può svuotare la mappa).
- **Dati personali esclusi in fase di parsing**, non filtrati sulla mappa.
  **Un solo layer** per chiamate e interventi (campo `Fase`).
- **Produzione (`Interventi_chiamate2_PT`) congelata al 21/08/2026 come
  backup, si lavora solo su `.env.charlie`** (`--env-file`: copia del layer per
  le prove). **`.exe` unico** invece di script + `.env` + venv: credenziali
  incorporate solo in build, token di scrittura su un solo layer, macchina
  fisicamente controllata.
- **Percorso per partenza (squadra+mezzo), non per intervento**
  (05/12/2026): ogni mezzo perde il suo percorso all'arrivo; un errore OSRM
  non blocca il riallineamento. **OSRM pubblico accettato** (06/12/2026):
  passano solo coordinate; se serve, `OSRM_URL`.

## Campi Feature Layer 1 (`Posizione_partenze2_PT`)

| Campo | Tipo | Note |
|---|---|---|
| OperatorID | Integer | ID Telegram, o intero negativo per le app (chiave di ricerca) |
| OperatorName | Text | Nome visualizzato |
| Data_ora | Date | Ora di **arrivo al server** (usata dal filtro webmap) |
| LiveUntil | Text | Da `live_period` Telegram; vuoto per le app |
| Status | Text | Sempre "live" |
| Moving_status | Text | "in movimento" / "fermo". App: `speed` ≥ 5 km/h se c'è (Traccar la manda solo in marcia con GPS), altrimenti distanza > max(50 m, 2× `Precisione_m`). Telegram: distanza > max(15 m, 2× `Precisione_m`) |
| Direzione | Double | Gradi 0-360, scritta solo se arriva; per le app solo quella dell'ultimo invio e solo in movimento, altrimenti vuota |
| Precisione_m | Double | Raggio di incertezza GPS in metri |
| Latitudine / Longitudine | Double | Duplicate di `geometry`, comode per export |
| Velocita_kmh | Integer | Velocità del GPS (solo app: `speed` in nodi × 1,852); vuota se l'app non la manda |
| Batteria_pct | Integer | Batteria del telefono 0-100 (solo app: `batt`); vuoto per Telegram |
| In_carica | Text | "sì" / "no" (solo app: `charge` Traccar, `bs` OwnTracks) |
| Stato_intervento | Text | `A` / `P` / vuoto: stato (`Stato_oracle`) dell'intervento in corso che ha la squadra in `Squadre_mezzi` ("ALFA 1" = `OperatorName` "ALFA1"; P vince su A). Lo scrive `app.py` a ogni posizione se c'è `ARCGIS_INTERVENTI_LAYER_URL` su Render (`stato_squadre.py`, lettura riusata 20 s); lettura fallita = campo invariato. Colora l'elenco squadre della dashboard |

URL REST del layer (indice `/0` incluso, importante):
```
https://services3.arcgis.com/MfVi0khS4tCyLmo3/arcgis/rest/services/Posizione_partenze2_PT/FeatureServer/0
```

## Campi Feature Layer 2 (`Interventi_chiamate_PT`)

Elenco completo in `LAYER_INTERVENTI.md`. Da ricordare: `Chiave`
(`C-<n>-<GGMMAAAA>` / `I-<n>-<GGMMAAAA>`, il numero riparte da 1 ogni notte; più
squadre sullo stesso intervento condividono un pin), `Fase` (chiamata /
intervento), `Stato_oracle` (A/P/S; `sospeso` = nessuna squadra presente ma
ancora nel file), `Posizione_stimata` (centroide del Comune se mancano le
coordinate). Dati personali degli XML (`RICHIEDENTE`, `TELE_NUMERO`, `NOME`,
`COGNOME`, `COGNOME_NOME`) non letti dal parser.

## Stack tecnico

- Bot Telegram `@Vvf_Pistoia_tracking_bot`, avvio:
  `https://t.me/Vvf_Pistoia_tracking_bot?start=vvf` (token solo in `.env`)
- Python 3, Flask, `requests`; Render (free), region Frankfurt; test locale con
  `ngrok` (Telegram) o richieste dirette (`/posizione`)
- Repository privato `https://github.com/mrnovemberit/VVF_PT_localizzazione_square`
  (questo file contiene l'URL reale del layer)
- `sync_interventi.py` gira sul PC del comando (Attività pianificata di
  Windows), non su Render: solo HTTPS in uscita

## Link Notion

- Pagina progetto: https://www.notion.so/VVF_PT-Localizzazione-squadre-3b5f8600d25180e3800cfa04b8b4087d
- Diario sessioni: https://app.notion.com/p/3b5f8600d2518152b176cc4a02c17aed

## Convenzioni

- Commenti e log in italiano
- Variabili sensibili (token, secret) sempre da environment variable, mai
  hardcoded — vedi `.env.example`; `.env` mai committato

## Contesto sull'utente

Massi è un Vigile del Fuoco (Pistoia, Toscana), sviluppa questo progetto
da solo, non è uno sviluppatore professionista ma ha già esperienza
pratica con Python, Docker, Make.com, e altri progetti di automazione.
Preferisce spiegazioni chiare passo-passo con verifica tramite
screenshot quando lavora su interfacce web (ArcGIS, Render), e comandi
precisi e testati per PowerShell su Windows (non assumere sintassi
bash/Mac).
