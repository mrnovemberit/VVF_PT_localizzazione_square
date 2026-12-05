# Progetto: Dashboard operativa VVF Pistoia su ArcGIS

## Scopo

Dashboard ArcGIS del comando provinciale, alimentata da due flussi
indipendenti e complementari:

1. **Posizioni delle partenze** — posizione GPS in tempo reale di 4-5
   operatori tramite la funzione "Posizione in tempo reale" di Telegram.
2. **Interventi e chiamate** — stato operativo provinciale letto dagli XML
   che il software Oracle del comando rigenera ad ogni modifica, invece che
   dal dato redistribuito dal centro nazionale (inaffidabile: interventi
   chiusi che restano appesi, buchi temporali, probabili crash a monte).

## Architettura — flusso 1: posizioni Telegram

```
Operatore --posizione live--> Bot Telegram --webhook HTTPS--> app.py (Flask)
  --OAuth2 + applyEdits--> Feature Layer ArcGIS Online --> Webmap
```

- Il bot Telegram è solo un "recapito": inoltra gli update a `app.py` via
  webhook, che distingue `message.location` (prima condivisione, con
  `live_period`) da `edited_message.location` (aggiornamenti successivi).
- Per ogni update, l'app cerca la feature per `OperatorID` (query diretta su
  ArcGIS, niente storage esterno) e fa `applyEdits` di add o update — un
  solo punto per operatore, che si sposta, non si accumula.
- Autenticazione OAuth2 **app authentication**, logica condivisa con il
  flusso 2 in `arcgis_client.py`.

## Architettura — flusso 2: interventi da XML Oracle

```
Software Oracle --2 XML rigenerati ad ogni modifica--> sync_interventi.py (polling)
  --parsing + riallineamento, OAuth2 + applyEdits--> Feature Layer Interventi_chiamate_PT
```

- Riallineamento e guardie: vedi **Decisioni prese** sotto.
- File: `parser_xml.py` (solo lettura e normalizzazione, nessuna rete,
  collaudabile a secco), `sync_interventi.py` (ciclo, riallineamento, log su
  file), `arcgis_client.py` (rete: token, query, applyEdits), `percorsi.py`
  (sedi e OSRM), `verifica_campi.py` (controlla i campi del layer).
  `costruisci_standalone.py` li unisce in un solo file; `costruisci_exe.py`
  incorpora le credenziali di `.env.charlie` e compila con PyInstaller un
  `sync_interventi.exe` autosufficiente: è quello che si installa in sala
  operativa.
- Vedi **`LAYER_INTERVENTI.md`** per creazione layer, campi, configurazione
  e installazione sul PC del comando.
- **Layer sperimentale `.env.charlie`**: `sync_interventi.py` e
  `verifica_campi.py` accettano `--env-file` per puntare a una copia del
  layer usata per provare modifiche senza toccare la produzione.
- **Percorsi stradali** (facoltativi, `ARCGIS_PERCORSI_LAYER_URL`): layer a
  linee `Percorsi_interventi_PT`, un percorso OSRM per ogni partenza (riga
  squadra+mezzo) con `ORA_USCITA` e senza `ORA_ARRIVO`/`ORA_PARTENZA_LUOGO`,
  dalla sede alla posizione dell'intervento. La sede è la prima parola della
  squadra: ALFA=Pistoia, MIKE=Montecatini, DELTA=Pescia, SIERRA=San Marcello
  (coordinate in `SEDI`, `percorsi.py`). Mai con `Posizione_stimata`.

## Stato attuale del progetto

- [x] Feature Layer, credenziali OAuth e bot Telegram creati; `app.py`
      testato end-to-end (locale con ngrok e produzione)
- [x] Filtro webmap "ultimi 5 minuti" su `Data_ora` per nascondere chi ha
      smesso di condividere
- [x] Deploy su Render, webhook definitivo registrato — live su
      `https://vvf-pt-localizzazione-square.onrender.com`
- [x] Il bot risponde a `/start` con le istruzioni per condividere la
      posizione (18/11/2026)
- [ ] Endpoint `/cleanup` per `Status` scaduti — scartato per ora a favore
      del filtro webmap, potrebbe servire in futuro
- [ ] Test con più operatori in contemporanea
- [ ] Verificare il cold start (mai osservato, servizio testato solo "caldo")
- [ ] Campo `Moving_status` (18/08/2026): creare il campo sul layer e il
      renderer "Valori unici" sulla webmap

### Flusso 2 — interventi da XML Oracle

Sviluppo attivo solo su `.env.charlie` (vedi **Decisioni prese**); la
produzione (`Interventi_chiamate2_PT`) resta ferma al 21/08/2026 come backup.

- [ ] `sync_interventi.exe` installato su un solo PC di sala operativa
      (08/09/2026, in osservazione); verificare che l'Attività pianificata
      lo rilanci da sola dopo un riavvio. Secondo PC (ridondanza) valutato
      ma rimandato, vedi diario 08/09
- [ ] Testare in condizioni reali il passaggio di `Note` da una chiamata
      vera al suo intervento quando Oracle la promuove nel corso della notte
- [ ] Vestizione **webmap** a valori unici su `Stato_oracle` — `sospeso` da
      aggiungere alla legenda esistente
- [ ] Percorsi: vestizione webmap (valori unici su `Sede`, linea sotto i pin,
      popup con `Durata_min`/`Distanza_km` come stima senza traffico)
- [ ] Percorsi in sala operativa: rebuild dell'exe (ora include
      `percorsi.py`) e OSRM proprio al posto del pubblico — vedi **Decisioni
      prese**. Ancora mai visto con un intervento vero (provato su XML
      modificato a mano il 05/12/2026)
- [ ] Log duplicato per interventi senza coordinate (cosmetico)

### Completato

- **Percorsi stradali sede→intervento** il 05/12/2026: layer a linee, uno
  per partenza in viaggio, calcolo OSRM; provato solo su `.env.charlie`
  (commit 181ba4b, non ancora pushato). Dettagli nel diario.
- **Geocoding Nominatim per affinare le posizioni stimate** il 08/09/2026:
  quando manca COORD_X/Y prova l'indirizzo prima del centroide del comune
  (gratuito, cache per `Chiave`). Dettagli nel diario.
- **Interventi fuori provincia non più scartati** il 03/09/2026: dataset
  ISTAT (7904 comuni) come fallback del comune. Dettagli nel diario.
- **Campi allineati su `_charlie_test`** il 03/09/2026: tolti
  `Stato_operativo` e `Tag`, `Squadre_mezzi` per squadra. Dettagli nel diario.
- **`sync_interventi.exe` autosufficiente** il 03/09/2026:
  `costruisci_exe.py`, testato end-to-end. Dettagli nel diario.

## Decisioni prese (e perché)

- **Niente database esterno per la mappa operatore→feature**: si interroga
  ArcGIS ad ogni update. Per 4-5 operatori è sufficiente ed evita il problema
  della persistenza (il filesystem di Render free non sopravvive ai riavvii).
- **Pulizia "scaduti" via filtro webmap** (`Data_ora` "ultimi 5 minuti"),
  non un cron job lato codice: zero manutenzione, più affidabile in caso di
  telefono senza segnale.
- **Render free accettato nonostante il cold start**: 30-60s di risveglio
  dopo 15 min di inattività, validato come accettabile per l'uso previsto.
- **Nomi campo sul layer**: `Data_ora`, non `Timestamp` (riservato in ArcGIS).
- **XML locali invece del dato del centro nazionale**: il software Oracle del
  comando scrive uno snapshot completo ad ogni modifica. Elimina i difetti
  del dato ridistribuito (interventi appesi, buchi temporali, crash a monte).
- **Riallineamento invece di inseguire gli eventi**: ogni XML è una
  fotografia completa, quindi si porta il layer a coincidere col file
  (`adds`/`updates`/`deletes`): saltando dei cicli il layer non diverge.
  Due guardie: riallineamento **per fase** (i due XML sono file distinti) e
  **seconda lettura vuota consecutiva** prima di cancellare tutto — un file
  troncato mentre Oracle lo riscrive non può svuotare la mappa.
- **Dati personali esclusi in fase di parsing, non filtrati sulla mappa**: un
  dato mai caricato non può essere esposto da un errore di condivisione.
- **Un solo layer per chiamate e interventi**, distinti dal campo `Fase`:
  la vestizione a valori unici e i filtri della webmap fanno il resto.
- **Repository GitHub privato**: `CLAUDE.md` contiene l'URL reale del
  Feature Layer ArcGIS (posizioni in tempo reale di operatori in intervento).
- **Produzione congelata come backup, si lavora solo su `.env.charlie`**
  (03/09/2026): meno rischio sul sistema che la sala operativa usa ogni notte.
- **Un `.exe` unico invece di script + `.env` + venv** (03/09/2026): un solo
  file da copiare nella cartella degli XML, senza installazione Python.
  Credenziali incorporate (lette da `.env.charlie` solo in build, mai
  committate): è un token di scrittura su un solo layer, macchina
  fisicamente controllata.
- **Percorso per partenza (squadra+mezzo), non per intervento**
  (05/12/2026): ogni mezzo perde il suo percorso quando arriva, così uno
  ancora in viaggio non lo perde perché un altro è già sul posto. Il
  percorso è accessorio: un errore OSRM non blocca mai il riallineamento
  degli interventi. **OSRM pubblico solo per le prove**: le coordinate degli
  interventi passano da un server di terzi, per l'esercizio serve OSRM proprio
  (`OSRM_URL`).

## Campi Feature Layer 1 (`Posizione_partenze_PT`)

| Campo | Tipo | Note |
|---|---|---|
| OperatorID | Text | ID Telegram dell'operatore (chiave di ricerca) |
| OperatorName | Text | Nome visualizzato |
| Data_ora | Date | Ultimo aggiornamento posizione (usato dal filtro webmap) |
| LiveUntil | Date | Scadenza prevista sessione live (calcolato da `live_period`, non ancora sfruttato attivamente) |
| Status | Text | Sempre "live" per ora (nessuna logica di scadenza lato codice) |
| Moving_status | Text | "in movimento" / "fermo" (soglia dinamica: 15m o 2× `Precisione_m` se più larga) |
| Direzione | Double | Gradi 0-360, da `heading` Telegram, solo se il telefono si muove |
| Precisione_m | Double | Raggio di incertezza GPS in metri (`horizontal_accuracy`) |
| Latitudine / Longitudine | Double | Duplicate rispetto a `geometry`, comode per lettura/export in tabella |

URL REST del layer (indice `/0` incluso, importante):
```
https://services3.arcgis.com/MfVi0khS4tCyLmo3/arcgis/rest/services/Posizione_partenze2_PT/FeatureServer/0
```

## Campi Feature Layer 2 (`Interventi_chiamate_PT`)

Elenco completo, tipi e lunghezze in `LAYER_INTERVENTI.md` (che descrive
anche il layer dei percorsi, sezione 8). Campi chiave: `Chiave`
(`C-<n>-<GGMMAAAA>` / `I-<n>-<GGMMAAAA>`: la data serve perché il numero
riparte da 1 ogni notte; per gli interventi `<n>` è il numero base senza
suffisso `/N`, quindi più squadre sullo stesso evento condividono un pin),
`Fase` (chiamata in attesa / intervento in corso), `Stato_oracle` (`STATUS`
di Oracle: A/P/S = assegnato/sul posto/sospeso, unico campo di stato, usato
per la vestizione; `sospeso` = nessuna squadra presente ma intervento ancora
nel file, resta sulla mappa), `Squadre_mezzi` (solo i mezzi presenti ora,
per squadra), `Posizione_stimata` (pin sul centroide del Comune se mancano
le coordinate), `Note` (per gli interventi ereditata dalla chiamata
d'origine tramite cache in memoria), `Zona_competenza`/`Area_emergenza`
(da un layer poligonale facoltativo, `ARCGIS_ZONA_LAYER_URL`). Dati personali
degli XML (`RICHIEDENTE`, `TELE_NUMERO`, `NOME`, `COGNOME`, `COGNOME_NOME`)
non letti dal parser.

## Stack tecnico

- Bot Telegram: `@Vvf_Pistoia_tracking_bot` — link di avvio per la squadra: `https://t.me/Vvf_Pistoia_tracking_bot?start=vvf` (il nome utente è pubblico, non è un segreto; il token resta in `.env`)
- Python 3, Flask, libreria `requests`; nessun framework ORM, chiamate REST
  dirette alle API ArcGIS
- Deploy: Render (piano free, servizio web), region Frankfurt — live su
  `https://vvf-pt-localizzazione-square.onrender.com`
- Repository: `https://github.com/mrnovemberit/VVF_PT_localizzazione_square`
  (privato)
- Test locale: `ngrok` per esporre temporaneamente il webhook
- `sync_interventi.py` gira invece sul PC del comando (Attività pianificata
  di Windows), non su Render: solo HTTPS in uscita, nessuna porta aperta

## Link Notion

- Pagina progetto: https://www.notion.so/VVF_PT-Localizzazione-squadre-3b5f8600d25180e3800cfa04b8b4087d
- Diario sessioni: https://app.notion.com/p/3b5f8600d2518152b176cc4a02c17aed

## Convenzioni

- Commenti e log in italiano (coerente con il resto del progetto)
- Variabili sensibili (token, secret) sempre da environment variable,
  mai hardcoded — vedi `.env.example`
- `.env` reale non va mai committato (già in `.gitignore`)

## Contesto sull'utente

Massi è un Vigile del Fuoco (Pistoia, Toscana), sviluppa questo progetto
da solo, non è uno sviluppatore professionista ma ha già esperienza
pratica con Python, Docker, Make.com, e altri progetti di automazione.
Preferisce spiegazioni chiare passo-passo con verifica tramite
screenshot quando lavora su interfacce web (ArcGIS, Render), e comandi
precisi e testati per PowerShell su Windows (non assumere sintassi
bash/Mac).
