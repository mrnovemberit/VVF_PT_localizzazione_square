# Diario di sessione

## 12/12/2026 — Interruzioni sui percorsi in servizio e squadre colorate per stato

Lavoro dal 09/12 (progettazione) al 12/12 (installazione in sala). Resta da
vedere un avviso vero su un intervento reale.

**Progettazione e dati (09-10/12)**

- Sorgente: servizio `ORDINANZE_STRADE` (stessa org): `/0` punti (232), `/1`
  linee (5040), `/2` poligoni (462), con nomi di campo diversi fra i layer. Si
  parte da `/1` con `Tipologia_Interruzione = 'Interruzione totale'`; punti e
  aree dopo (frane e crolli sono disegnati come linee). I campi personali
  (`Nominativo_Responsabile`, `telresp`, `Recapiti`) non si scaricano. Il
  layer è in 3857, le date sono inserite come mezzanotte locale.
- Problemi nei dati: chiusure aperte vecchissime (es. raccordo autostradale
  dal 2022), 134 record con Fine < Inizio, e 270 linee su 276 senza Inizio sono
  bozze vuote (la tipologia ha "Interruzione totale" come default).
- Regole decise con Massi:
  - senza Fine e con `EditDate` oltre 30 giorni → ignorata (per tenere viva
    una frana basta modificarla);
  - senza Inizio → ignorata. Cambiata dopo la prova sui dati veri: prima
    uscivano 129 punti su 38 percorsi, dopo 4, tutti sulla 5773 (via
    Montalbano);
  - Fine a mezzanotte = fine di quella giornata;
  - contatto solo se lo **sviluppo lungo la chiusura** dei campioni del
    percorso (ogni 5 m) entro 25 m è ≥ min(30 m, metà chiusura). Un incrocio
    perpendicolare vale ~0: misurati 0-19 m di sviluppo a 13-18 m di distanza
    sugli incroci, 78 m a ~1 m su un tratto percorso davvero. Il punto va dove
    il percorso entra; si segnano tutti i contatti;
  - ordinanze riscaricate ogni 15 min (riprova dopo 60 s se falliscono, tenendo
    l'ultima copia buona): le programmate arrivano una volta al giorno, frane e
    crolli vanno visti subito.
- Stima su 80 percorsi OSRM (4 sedi × 20 comuni): 17 con un avviso, contro 60
  senza le regole.

**Codice (`7b5eb59`)**

- `interruzioni.py` senza rete (where, date, geometria in un piano locale,
  impronta); `elabora_interruzioni` in `sync_interventi.py` a fine di ogni
  ciclo: riallinea `Interruzioni_percorsi_PT` (`guardia=False`, `conserva` dei
  percorsi non ricalcolati) e scrive solo se l'impronta cambia.
  `arcgis_client.query_linee`, `costruisci_standalone/exe`, `verifica_campi`
  (generico `verifica_layer_accessorio`), `LAYER_INTERVENTI.md` sez. 9,
  `prova_interruzioni.py`.
- Layer a punti con **un solo campo**, `Chiave_punto` =
  `<Chiave_percorso>|<OBJECTID chiusura>|<n>`: il resto è già sulla mappa
  (scelta di Massi). Evitato un conflitto di nomi (`_testo`) con `parser_xml`
  nel file unico dell'exe.
- Prove: `prova_interruzioni`, `prova_percorsi`, `prova_riallineamento` tutte
  OK; `verifica_campi .env.charlie` ok; exe `--once`: 17 chiusure candidate.

**Dashboard (11-12/12)**

- Etichetta Arcade dalla chiave: "VERIFICA INTERRUZIONE" a capo "PER ALFA1";
  elenco "VERIFICA INTERRUZIONE PER <squadra>"; indicatore INTERRUZIONI grigio
  a 0, arancione da 1; elenco percorsi "km · min · uscito da".
- Prove con una partenza fittizia (ALFA 1+APS → Lamporecchio, 14,1 km, 25 min)
  e il punto sulla 5773, messi e tolti più volte. L'exe di sala toglie il
  percorso fittizio al primo riallineamento, come previsto.

**Stato intervento sulle squadre (`aa2f1c6`)**

- Richiesta: nome della squadra giallo se assegnata, verde se sul posto.
- Prima prova: data expression Arcade in dashboard (`FeatureSetByPortalItem`
  sui due layer). Funziona, ma l'elenco perde il clic per agganciare la
  squadra (niente geometria). Due inciampi: `Filter` con `@soglia` sui 15
  minuti non restituiva nulla (fuso orario), risolto con `DateDiff` nel ciclo;
  righe ripetute, risolte deduplicando.
- Soluzione finale: campo `Stato_intervento` (Text 10) sul layer posizioni,
  scritto da `app.py` a ogni posizione (`stato_squadre.py`): `A`/`P`/vuoto da
  `Squadre_mezzi` + `Stato_oracle` degli interventi in corso, "ALFA 1" =
  "ALFA1", P vince su A, una lettura riusata per 20 s, lettura fallita = campo
  invariato. **Su Render e non nell'exe**: ogni layer ha un solo processo che
  lo scrive, e nessuna reinstallazione in sala. Variabile
  `ARCGIS_INTERVENTI_LAYER_URL` (layer charlie) aggiunta su Render.
- Verificato: `prova_stato_squadre.py` tutto ok; log Render "stato intervento
  -"; con l'intervento vero 5025 ALFA1 verde in dashboard, clic tornato.

**Installazione in sala (12/12)**

- Nuovo `sync_interventi.exe` (build del 10/12) sotto l'attività
  `Sync_interventi_arcgis`; il vecchio resta come `sync_interventi_vecchio.exe`.
  Log 13:08: "Ordinanze aggiornate: 13 chiusure candidate", "interruzioni:
  nessuna differenza da applicare".
- Riavvio automatico dell'attività praticamente sistemato, salvo alcune
  situazioni particolari (Massi).

## 11/12/2026 — Stato fermo/in movimento dalla velocità dell'app

Iniziata il 10/12 mattina col turno in servizio, finita l'11/12. Primo
servizio vero di ALFA1 e ALFA2 su Traccar Client.

**Analisi del turno (10/12, 11:07-11:14, polling del layer ogni 5 s)**

- ALFA1 in marcia (~7 km in 6 min): 10 aggiornamenti, gap mediano 37 s, max
  61 s. ALFA2 fermo: 8 aggiornamenti, gap mediano 49 s, max 105 s. Nessuno stop.
- `Moving_status` sbagliato in entrambi i sensi con la regola della sola
  distanza (soglia max(15 m, 2× precisione)):
  - ALFA1 "fermo" in marcia: tra le 11:09 e le 11:11 precisione 300-400 m
    (valori tondi: posizione da rete, GPS perso) → soglia 800 m, spostamenti
    veri di 445 e 748 m finiti "fermo"; `Direzione` rimasta bloccata a 164;
  - ALFA2 "in movimento" da fermo: salto GPS di 26 m con precisione 7 m.

**Cosa manda Traccar Client** (commit `b539e32`, log dei soli nomi dei campi,
mai valori)

- Da fermo: `accuracy, altitude, batt, charge, id, lat, lon, timestamp`.
- In marcia con GPS: in più `bearing` e `speed`. Agente HTTP `ktor-client`
  (versione recente dell'app). Il monitor di attesa movimento 21:03-00:03 del
  10/12 non ha visto uscite; la conferma è arrivata dal log di Massi l'11/12.
- Conclusione: `speed` e `bearing` assenti non sono un errore, vuol dire
  "fermo o senza fix GPS".

**Modifiche a `/posizione` (solo app; Telegram invariato)**

- `fddd62e` — `Moving_status` dalla velocità: `speed` (nodi × 1,852) ≥ 5 km/h
  = in movimento; senza `speed` distanza > max(50 m, 2× precisione) (minimo
  alzato da 15 a 50 m contro i salti GPS da fermo). Il log riporta velocità
  dell'app e velocità stimata da distanza/tempo (niente coordinate). Tolto il
  log diagnostico dei campi.
- `1504507` — `Batteria_pct` (Integer, da `batt`) e `In_carica` (Text sì/no, da
  `charge`; OwnTracks `batt`/`bs`).
- `60ef845` — `Velocita_kmh` (Integer), vuota quando l'app non manda `speed`.
- `8ac205a` — `Direzione` per le app: solo quella dell'ultimo invio e solo in
  movimento, altrimenti vuota (prima in marcia senza `bearing` restava quella
  dell'invio precedente).
- I tre campi nuovi li ha creati Massi su ArcGIS; verificati popolati alle
  10:28 dell'11/12 (ALFA1 98 % no, ALFA2 100 % sì). ArcGIS scarta in silenzio
  gli attributi senza campo, quindi il deploy non dipendeva dall'ordine.
- Ogni modifica provata a secco con layer finto in memoria (marcia, rallentamento,
  salto GPS, posizione da rete, valori sbagliati, Telegram, OwnTracks): 0 errori.

**Monitoraggio di verifica (11/12, 10:39-11:16, 82 aggiornamenti)**

- ALFA1 (manovre lente 5-30 km/h con soste): 61 aggiornamenti, gap mediano
  32 s, max 63 s. ALFA2 fermo sotto carica: 21, gap mediano ~106 s (più dei
  60 s impostati, come il 10/12; dentro il filtro di 15 min).
- Velocità app vs calcolata da spostamento: 17/19, 12/11, 10/10, 7/9, 10/12,
  2/2 km/h → **unità in nodi confermata**. Unico scarto 10/2 su un gap di 63 s
  con sosta (istantanea contro media).
- Direzione app vs rotta calcolata: scarto 6-35°, un 89° in curva: plausibile.
- `speed` assente in 5 punti su 13 in marcia anche con precisione 13-20 m (es.
  30 km/h calcolati alle 10:48:35): lo stato è stato giusto lo stesso grazie
  alla regola della distanza. Deciso di **non** riempire `Velocita_kmh` con la
  stima calcolata (campo ambiguo).
- Nessun falso "fermo" (≥ 15 km/h calcolati con precisione ≤ 30 m), nessun
  falso "in movimento" (≤ 2 km/h senza velocità app), nessuna direzione su
  mezzo fermo.
- Limite noto: a 5-10 km/h con soste lo stato può alternarsi tra un invio e
  l'altro (ogni invio è valutato da solo); in posizioni da rete (300-400 m)
  senza `speed` un mezzo in marcia risulta ancora "fermo".

**Decisione di Massi:** tenere semplice. Servono posizione e fermo/in movimento
per la grafica; velocità, direzione e batteria sono extra da usare
eventualmente nei popup, che definirà lui.

**Intervallo di invio lasciato a 30 s.** Valutato di scendere a 15 s in
Traccar Client (solo in marcia; da fermo resta 60): il segnaposto si
aggiornerebbe più spesso, ma servirebbe anche l'intervallo di aggiornamento
del layer nella webmap, e la regola di ripiego dei 50 m (quando manca `speed`)
darebbe "fermo" fino a ~12 km/h invece di ~6. Massi: "non è fondamentale il
real-time", resta 30 s.

## 10/12/2026 — Telefoni ALFA1 e ALFA2 su app Traccar, vecchi punti Telegram rimossi

Iniziata la sera del 09/12 e finita dopo mezzanotte. Collegati i due telefoni
reali (due Samsung Galaxy A33 5G) al canale `/posizione` e tolti i vecchi
punti Telegram di ALFA 1 e ALFA 2.

**Procedura per ogni telefono** (ripetibile, un passo alla volta)

- Token nuovo (`secrets.token_urlsafe(24)`), riga `NOME=token` aggiunta in coda a
  `DEVICE_TOKENS` su Render (virgola, niente spazi): il riavvio dura 1-2
  minuti, quindi non si fa durante un monitoraggio. Verificato il servizio con
  `/` (200) e `/posizione` senza token (401).
- Traccar Client: Device identifier = solo il token (senza `NOME=`), Server URL
  `https://vvf-pt-localizzazione-square.onrender.com/posizione`, precisione Alta,
  distanza disabilitata, intervallo 30, **invio da fermo 60**, buffering offline e
  wake lock accesi, "usa servizi di localizzazione di sistema" lasciato **spento**
  (default, come in tutti i test).
- Batteria Samsung: App → Traccar Client → Batteria "Senza restrizioni";
  Assistenza dispositivo → Batteria → Limiti di utilizzo in background,
  "Metti in stop le app non utilizzate" spento (o app in "mai in stop"); posizione
  "sempre" e precisa; "Mantieni aperta" nelle app recenti.

**ALFA2 (OBJECTID 14)**

- Primo upload: 401, cioè token diverso tra app e Render (copia/maiuscola
  automatica); corretto, poi 200. Il punto è arrivato sul layer in 25 s.
- "Invio posizione da fermo" era **disabilitato (0)**: con 0 da fermo il telefono
  non invia, e dopo 15 minuti l'operatore sparirebbe dalla mappa per il filtro su
  `Data_ora`. Impostato 60.
- Monitoraggio di un'ora, telefono fermo sul tavolo, schermo spento, senza
  caricabatterie (22:22-23:22): **30 aggiornamenti, gap mediano 105 s** (non 60:
  causa non verificata, forse Android che raggruppa gli invii), **nessuno stop**,
  `Moving_status` "fermo" 30 su 30, deriva GPS massima 36 m (fix a precisione
  100 m), `Direzione` 0 o bloccata a 304°. Il gap massimo di 674 s è un
  **artefatto**: 129 errori di lettura consecutivi del mio PC verso ArcGIS
  (23:00-23:10 circa), non un silenzio del telefono.
- "Geofence registered" nel registro dell'app: interpretato come rilevamento delle
  fermate (l'app piazza un perimetro e passa all'invio da fermo). Interpretazione
  mia, non verificata nelle pagine di Traccar.

**ALFA1 (OBJECTID 15)**

- Stesso modello, stessa procedura: in funzione in pochi minuti. Poi silenzio:
  ultimo aggiornamento 00:21:51, "geofence registered" alle 00:22:35, nessun invio
  per 11 minuti mentre ALFA2 continuava (esclusi server e rete). Causa: l'invio da
  fermo era rimasto a **0**. Impostato 60 e riavviato il servizio: 5 aggiornamenti,
  gap 102-109 s (mediano 104), "fermo" 5 su 5, deriva massima 9,2 m.

**Pulizia del layer**

- Vecchio ALFA 2 Telegram (OBJECTID 2, ID 648946058): era ancora aggiornato 24
  minuti prima, quindi condivisione Telegram attiva. Fermata sul telefono; controllo
  di 17 minuti (0 aggiornamenti, ultimo 44 min prima) e cancellazione solo dopo aver
  riverificato nome e ID. Se si cancella con la condivisione viva, la riga si ricrea
  al primo update.
- Vecchio ALFA 1 Telegram (OBJECTID 4, ID 648539617, fermo da 4 giorni): cancellato
  da Massi stesso. `TEST1` (OBJECTID 13) lasciato apposta.
- Layer ora: Funzionario di Guardia, Mike 1, SIERRA 1 (Telegram, fermi da
  settimane), TEST1, ALFA1, ALFA2.

**Altro**

- Commit `bc4fc7a` (`gunicorn.conf.py`: access log senza query string, quindi niente
  token né coordinate nei log di Render), fatto da un'altra chat, presente su main.
- Spiegato a Massi il significato dei campi del layer: `Moving_status` dalla sola
  distanza dal punto precedente (soglia max(15 m, 2× precisione)), `Direzione`
  scritta solo se l'app la manda (Traccar manda 0 da fermo), `LiveUntil` vuoto per
  le app, `Data_ora` = ora di arrivo al server.

**Aperto**

- Ritocchi proposti e non fatti: `Moving_status` dalla velocità dell'app e
  `Direzione` solo in movimento.
- Tre righe Telegram vecchie da sostituire quando i loro operatori passano all'app.
- Un turno intero in servizio coi due telefoni (batteria, copertura); Telegram resta
  disponibile come ripiego. Informativa agli operatori.

## 08/12/2026 — Posizioni da app Android dedicata: endpoint `/posizione` e primi test

Partita dall'idea di Massi di sostituire la condivisione live di Telegram (che
si disconnette) con una piccola APK. Rivista la decisione di agosto ("niente
APK", vedi memoria): un'app dedicata ha foreground service e può chiedere
l'esclusione dalla batteria, cosa che Telegram non fa; resta il rischio dei
produttori (Xiaomi), ma molto ridotto.

**Scelta dello strumento (solo documentazione letta, nessuna prova prima)**

- **Traccar Client** (app pronta, Android/iOS, APK diretto su GitHub) e il suo
  **SDK** (Kotlin Multiplatform: Android, iOS, Flutter, React Native) per una
  futura app nostra con server e ID cablati, header `Authorization`,
  notifica personalizzata. **OwnTracks** (HTTP, JSON, Basic auth) letto e
  confrontato: documentazione Android sulla batteria non trovata nelle pagine
  lette, in Move chiede un fix ogni 10 s.
- I 9,95 $/mese di Traccar sono solo il loro **server in hosting** (Tracking
  Account / Server); app e SDK non hanno prezzo sulle pagine lette, il
  software è dichiarato gratuito e open source. Licenza esatta non verificata.
- Scelto Traccar Client per il test (affidabilità in background documentata,
  stop detection, heartbeat, percorso verso l'SDK). Debolezza: l'app pronta non
  ha header, quindi il token sta nell'URL (si attenua non loggando la query).

**Implementazione** (commit `9b43bfb`, su main e su Render)

- `posizione_app.py` (nuovo, solo parsing e autenticazione, nessuna rete):
  `carica_token`, `riconosci_dispositivo` (confronto a tempo costante),
  `id_operatore`, `da_osmand`, `da_owntracks`, validazione di lat/lon/nan.
- `app.py`: route `/posizione` (GET e POST). Il token arriva come parametro
  `id` o `token`, password Basic o Bearer. Il nome del dispositivo viene dal
  token (tabella `DEVICE_TOKENS` su Render, `NOME=token,NOME2=token`, token di
  almeno 16 caratteri, né corti né duplicati), mai da ciò che dichiara il
  client. Se `DEVICE_TOKENS` è vuota risponde 404. Nei log mai coordinate né
  token. `MAX_CONTENT_LENGTH` 64 KB. Riusa `upsert_position`.
- **Errore trovato solo con la prova locale vera**: `OperatorID` sul layer è un
  **intero**, non testo (CLAUDE.md lo dava per Text). Il mio primo `app-ALFA1`
  non sarebbe stato accettato. Ora `id_operatore` ricava un intero **negativo**
  stabile dal nome (crc32), che non collide con gli ID Telegram (positivi).
- Collaudo a secco: 15 controlli (formati, 401/400, nome non falsificabile,
  token deboli rifiutati). Prova locale: server HTTP reale su 127.0.0.1:5055 con
  scrittura sul layer di produzione, un solo punto `PROVA`, spostato e poi
  cancellato.

**Test sul campo con un Redmi (`TEST1`)**

- Primo 404 dal telefono: nel campo Server URL c'era un carattere sbagliato.
  `/posizione` risponde 401, ma `/posizione/` (con slash) e `/Posizione`
  danno 404. Nota: il dominio è `...-localizzazione-square...` con la "q",
  non "squadre". Corretto l'URL, il registro dell'app è passato a 200.
- **Un'ora a schermo spento in tasca** (monitor ogni 5 s sul layer, 18:22-19:22):
  92 aggiornamenti, gap mediano 32 s, massimo 159 s (artefatto: 24 errori di
  lettura del mio PC nei primi minuti), 17 gap > 60 s (quasi tutti 64 s, un
  ciclo saltato), **0 gap > 300 s**, nessuno stop. Telegram: 7-15 minuti e un
  taglio di ~30. Gli ultimi ~22 minuti erano con il telefono fermo sul tavolo
  (dalle 19:00) e sono rimasti regolari (32 o 64 s).
- Test da fermo lungo (Doze), 90 minuti dalle 19:31: **interrotto**, Massi ha
  smontato da lavoro e ha spento il servizio. Dati parziali, nessun giudizio
  sul Doze oltre i primi ~30 minuti.
- Impostazioni usate: Device identifier = solo il token; intervallo 30 s;
  precisione High; buffering offline e wake lock attivi; su Xiaomi batteria
  "Nessuna restrizione", avvio automatico, scheda bloccata, posizione sempre
  e precisa.

**Limiti emersi (campi del layer, da codice)**

- `Moving_status` è calcolato dalla distanza dal punto precedente (soglia
  max(15 m, 2× accuratezza)), non dalla velocità del telefono: con aggiornamenti
  a 32 s da fermo ha dato "in movimento" per rumore GPS.
- `Direzione`: Traccar manda `bearing=0` anche da fermo (letto 358° da fermo),
  non affidabile.
- `LiveUntil` non è scritto per le app (nessuna sessione con scadenza);
  `Status` sempre "live"; `Data_ora` è l'ora di arrivo al server.

**Aperto**

- Test coi telefoni reali delle squadre (marche diverse) e nomi da assegnare;
  ogni modifica a `DEVICE_TOKENS` riavvia Render.
- Ritocchi proposti, non fatti: `Moving_status` dalla velocità, `Direzione`
  solo in movimento; cancellare il punto `TEST1` dal layer prima dei test.
- Informativa agli operatori / base formale per tracciare dipendenti.
- Valutare un'app nostra con l'SDK solo se Traccar Client non basta.

## 06/12/2026 — Percorsi installati in sala operativa

- Exe ricompilato (`costruisci_exe.py`, include `percorsi.py`, layer `Percorsi_interventi_PT` incorporato, `OSRM_URL` vuoto = server pubblico) e installato sul PC di sala operativa.
- Collaudo reale: percorso visto correttamente con un intervento vero; riavvio del PC e Attività pianificata ok; layer percorsi condiviso solo col comando.
- Decisione: OSRM pubblico anche in esercizio (solo coordinate, nessun dato personale); OSRM proprio rimandato.
- Aperto, non urgente: vestizione webmap dei percorsi e `sospeso` in legenda.

## 05/12/2026 — Percorsi stradali sede → intervento (OSRM), un percorso per partenza

Ripresa dopo lo stop del 18/11 (ultimi commit di allora: risposta del bot a
`/start` e testo di benvenuto, fino a oggi assenti da CLAUDE.md, ora
registrati). Massi ha chiesto una nuova feature: un Feature Layer con il
percorso stradale dalla caserma all'intervento assegnato. Prima di scrivere
codice si è discusso a lungo (su richiesta esplicita: "parliamone solamente").

**Decisioni prese in discussione**

- **Routing: OSRM** (scelta di Massi). Server pubblico `router.project-osrm.org`
  per le prove su `.env.charlie`; per la sala operativa OSRM proprio, perché
  il pubblico non ha garanzie di servizio e le coordinate degli interventi
  passano da un server di terzi. Test a mano nel browser prima di iniziare:
  risposta Ok, 19,6 km e 21 min per un tragitto Pistoia→Padule, con il punto
  di partenza (scelto a occhio da me) agganciato alla strada a 44 m — da cui la
  scelta di usare il punto esatto di uscita mezzi di ogni sede.
- **Sede dalla squadra**: i 4 prefissi radio ALFA, MIKE, DELTA, SIERRA
  corrispondono alle 4 sedi (confermato da Massi). Nell'XML la squadra è in
  `SQUADRA_MEZZO` come `SQUADRA+MEZZO` (es. `DELTA 1+APS MAN`); la sede è la
  prima parola. Coordinate dei 4 punti di uscita date da Massi (ALFA Pistoia
  43.92136, 10.92239; MIKE Montecatini 43.87050, 10.77847; DELTA Pescia
  43.89436, 10.68743; SIERRA San Marcello 44.04810, 10.80990): tutte agganciate
  alla strada a meno di 1,2 m (verificato con `nearest` di OSRM).
- **Percorso solo con posizione esatta**: mai per `Posizione_stimata` (il
  centroide del comune darebbe un tracciato fuorviante).
- **Da "per intervento" a "per partenza"**: all'inizio il percorso era previsto
  uno per intervento (poi uno per sede). Quando ho fatto notare che nei dati
  esiste lo stato per singola riga (squadra+mezzo, da `ORA_USCITA`,
  `ORA_ARRIVO`, `ORA_PARTENZA_LUOGO`, funzione `stato_operativo`), Massi ha
  scelto la regola più precisa: un percorso per ogni riga squadra+mezzo che ha
  `ORA_USCITA` e non ha `ORA_ARRIVO` né `ORA_PARTENZA_LUOGO`. Così un mezzo
  ancora in viaggio non perde il percorso quando un altro è già arrivato.
  Questa regola coincide con lo stato di riga "assegnato" del parser.

**Implementato** (commit `181ba4b`, locale, non pushato)

- `percorsi.py` (nuovo): tabella `SEDI`, `sede_di()`, `calcola_percorso()`
  (richiesta OSRM con `overview=full&geometries=geojson`, attesa minima 1,1 s,
  timeout 8 s; distingue `NoRoute` — non si riprova — da un errore da
  riprovare), `costruisci_percorsi()` con cache per (sede, lat, lon) e limite di
  10 calcoli per ciclo. `OSRM_URL` sovrascrive il server di default.
- `parser_xml.py`: `leggi_interventi(..., partenze_out=None)` riempie una lista
  con le righe in viaggio (chiave dell'intervento, posizione già risolta,
  flag di posizione stimata, `ora_uscita`). Nessun'altra modifica al comportamento.
- `sync_interventi.py`: `riallinea()` generalizzata (`campo_chiave`, `where`,
  `guardia`, `conserva`; default identici a prima), nuova `elabora_percorsi()`
  agganciata in `elabora()` dopo il riallineamento degli interventi. Niente
  guardia anti-svuotamento sui percorsi (un elenco vuoto è normale, e i
  percorsi sono ricalcolabili dalla cache). Un percorso non calcolabile (OSRM
  giù) non cancella quello già presente e viene riprovato al ciclo successivo
  anche se il file XML non è cambiato. Funzione spenta senza
  `ARCGIS_PERCORSI_LAYER_URL`.
- `verifica_campi.py` controlla anche il layer dei percorsi (geometria Linea, 8
  campi); `costruisci_standalone.py` e `costruisci_exe.py` includono
  `percorsi.py` e la nuova variabile; `.env.example` e `LAYER_INTERVENTI.md`
  (sezione 8, con la procedura di creazione del layer) aggiornati.
- Layer `Percorsi_interventi_PT` (Linea): `Chiave_percorso` (chiave di
  riallineamento, `<Chiave>|<SQUADRA+MEZZO>`), `Chiave`, `Sede`,
  `Squadra_mezzo`, `Durata_min`, `Distanza_km`, `Ora_uscita`, `Ultimo_agg`.
  Creato da Massi su ArcGIS.

**Collaudo**

- `prova_percorsi.py` (nuovo, ArcGIS e OSRM finti): 25 verifiche, tutte ok —
  sigla sede, uno per partenza in viaggio, mai per posizione stimata o sede
  ignota, due mezzi stessa sede = due feature ma una sola chiamata OSRM, sparisce
  all'arrivo e con elenco vuoto, OSRM giù poi su (anche a file invariato),
  percorso esistente non cancellato dopo perdita della cache, limite di 10
  calcoli per ciclo, parsing di una risposta OSRM e `NoRoute`. Il test
  esistente `prova_riallineamento.py` passa ancora; lo standalone si compila e
  gira in dry-run.
- OSRM pubblico chiamato davvero con 3 destinazioni: geometrie da 477 a 1284
  punti, 13–25 km, 18–34 min. Se la scrittura su ArcGIS si rivelasse lenta, si
  può passare a una geometria semplificata.
- Ciclo vero su `.env.charlie` con l'XML reale: 0 partenze in viaggio →
  "nessuna differenza", come atteso. Massi ha poi modificato l'XML a mano per
  mettere una riga in stato assegnato: 1 percorso scritto, visto sulla webmap
  (tracciato corretto sulle strade, SP26 e Pieve a Nievole); messo `ORA_ARRIVO`
  alla riga: `1 rimossi`. La regola è quindi verificata in entrambe le
  direzioni sul layer vero, ma non ancora con un intervento reale.
- Osservato nei log reali: alcuni `ORA_USCITA` arrivano con un suffisso `-s`
  (es. `00:52-s`), già ignorato dal parser. Non incide sui percorsi.

**Aperto**: vestizione webmap (valori unici su `Sede`, popup con durata e
distanza come stima senza traffico); rebuild dell'exe con percorsi prima di
portarlo in sala operativa; scelta e messa in opera di un OSRM proprio; prova
con un intervento reale; push del commit (e questo diario/CLAUDE.md, ancora da
committare).

## 08/09/2026 — Geocoding Nominatim per affinare le posizioni stimate, discussione su ridondanza multi-PC

Sessione breve, ripresa da quella del 03/09. Partita da una domanda esplorativa
di Massi: visto che il fallback su centroide del comune (Italia intera, aggiunto
il 03/09) funziona ma resta impreciso a livello di comune, si può ottenere una
posizione più precisa dall'indirizzo? Discusso il tradeoff ArcGIS World
Geocoding Service (a pagamento oltre la soglia gratuita, stesso ecosistema)
contro un'alternativa Python senza ArcGIS — scelto **Nominatim/OpenStreetMap**
(gratuito, nessuna chiave, compatibile con `requests` già in uso).

**Implementato in `sync_interventi.py`** (non in `parser_xml.py`, che resta
volutamente senza rete e collaudabile a secco):

- `_geocodifica(indirizzo, comune, provincia)`: `requests.get` verso
  `nominatim.openstreetmap.org/search`, `User-Agent` dedicato, timeout 5s.
  Rispetta il limite di Nominatim di 1 richiesta/secondo con un'attesa minima
  fra chiamate consecutive (stato in `_ultimo_geocoding_ts`, un modulo-level
  mutable list per evitare `global`). Qualunque eccezione o risultato vuoto
  ritorna `None` — non deve mai far fallire il ciclo.
- `affina_posizioni_stimate(feature)`: per ogni feature con
  `Posizione_stimata == "Sì"` (già sul centroide, calcolato da parser_xml.py),
  prova a sostituirlo con il punto trovato da Nominatim. Risultato (anche
  `None`, cioè un fallimento) tenuto in cache per `Chiave` in
  `_stato["geocoding_cache"]`: lo stesso indirizzo non viene ri-interrogato
  ad ogni ciclo mentre la chiamata resta in coda, e un indirizzo che oggi non
  si trova (es. i casi già visti di indirizzi scritti male) non viene
  ritentato inutilmente finché quella `Chiave` esiste.
- Agganciato in `elabora()` **solo nel ramo non-dry-run**, subito prima di
  `riallinea()`: il `--dry-run` resta senza rete per nessun motivo, come da
  principio esistente.
- **Nessuna dipendenza nuova** (solo `requests`, già presente), **nessun
  campo nuovo sul layer** (scrive sugli stessi `Latitudine`/`Longitudine`/
  geometria di sempre) — tenuto deliberatamente leggero su richiesta di
  Massi ("la gestione rimanga comunque leggera").

**Bug evitato in fase di test**: `prova_riallineamento.py` chiama
`sync.elabora(..., forza=True)` senza `dry_run=True` in tutti i test
esistenti — senza accorgimenti, l'aggancio in `elabora()` avrebbe fatto
**chiamate di rete vere a Nominatim durante ogni lancio della suite**,
rompendo il principio "niente rete nei test" (oltre a essere lento, per il
rate limit di 1/s). Risolto con uno stub, stesso stile del finto
`arcgis_client` già in uso: `sync._geocodifica = lambda *a, **k: None` subito
dopo l'import — i test restano sul centroide, esattamente come quando il
geocoding non trova nulla in produzione.

**Nuovo test 15** (ora 15/15 verdi): con `sync._geocodifica` sostituita da
una finta che ritorna un punto noto, verifica che (a) il punto sostituisca
il centroide e (b) un secondo giro sullo stesso indirizzo non richiami di
nuovo la funzione (cache per `Chiave` verificata con un contatore di
chiamate).

**Verificato dal vivo** contro `_charlie_test` con `--once` (rete vera,
Nominatim vero): confrontando le coordinate scritte con i valori grezzi di
`COMUNE_CENTROIDI`/dataset nazionale, diversi indirizzi reali sono stati
affinati (es. "Via del Pino, Pieve a Nievole" → 43.9046705,10.806137 invece
del centroide 43.8992,10.8078; "Piazza Vittorio Veneto, Larciano" →
43.8245481,10.8776346 invece di 43.8347,10.8656). Gli indirizzi illeggibili
già noti dal 21/08 (`"zoobivio montagnanatorbecchia (*)"`,
`"via bustichinivia della torretta (*)"`) sono ricaduti correttamente sul
fallback esistente (comando di Pistoia il primo, centroide di
Montecatini-Terme il secondo) — Nominatim non li trova, come atteso, e il
codice non si è rotto.

Rigenerati e riverificati `dist/sync_interventi.py` e `sync_interventi.exe`
con la modifica; exe ricopiato sulla chiavetta.

**Discussione su ridondanza multi-PC** (nessuna modifica al codice): Massi
ha chiesto se installare l'exe su più postazioni di sala operativa in
parallelo (non tutte sempre presidiate) per garantire che almeno una sia
attiva. Chiarito che sono due PC distinti, ognuno con una propria copia
locale degli XML scritti dal software di sala operativa SO115 (dati
equivalenti fra i due, non lo stesso file). Analisi: il rischio reale è una
corsa sulla stessa `Chiave` fra due scritture quasi simultanee, ma
`riallinea()` **si autocorregge già** al giro successivo (la guardia
doppioni, pensata per un altro scenario, copre anche questo) — quindi
nel caso peggiore un pin sfarfalla per un ciclo, non un dato corrotto in modo
permanente. Segnalato anche: il rate limit di Nominatim è rispettato per
processo, non in aggregato fra più macchine (rischio basso al loro volume,
ma non garantito), e i log restano locali a ciascun PC. Proposta
un'alternativa più diretta al problema di fondo — Attività pianificata
**"Indipendentemente dal fatto che l'utente esegua l'accesso"**, girando
come account SYSTEM per evitare di salvare una password, così un solo PC
sempre acceso basterebbe senza bisogno di nessun operatore loggato — ma
richiede diritti da amministratore che potrebbero non essere disponibili.
**Decisione di Massi**: per ora resta su un solo PC, valuta se tenere così
prima di eventualmente aggiungere il secondo.
 — Allineamento campi su charlie, file unico per la chiavetta, colore dashboard

Sessione partita dal ripopolare `Interventi_chiamate_PT_charlie_test` con i due
XML reali portati su chiavetta (`chiamate_interventi_test.XML` /
`interventi_test.XML`, la stessa notte di allerta meteo 20-21/08 già usata il
21/08 — confermato byte-per-byte identici a quelli già in `xml_locali/`).
Layer ripopolato: 57 feature (51 chiamate + 6 interventi). Confermato su dati
reali: `Stato_operativo`/`Tag`/`Zona_competenza` corretti, sotto-invii
`3171 /1`+`/2` uniti in un solo pin. **Non confermato con questi dati**:
nessuno dei 6 interventi aveva Note/Tag ereditati, perché le chiamate
d'origine erano già state promosse da Oracle prima che lo snapshot finisse
sulla chiavetta — limite del test statico (serve un ciclo continuo per
catturare una chiamata ancora in coda), non un bug: il test sintetico 10 di
`prova_riallineamento.py` (che riproduce esattamente quello scenario)
passava già prima di oggi.

**Quattro modifiche ai campi**, richieste da Massi dopo aver guardato il
layer ripopolato:

1. **Tolti `Stato_operativo` e `Tag`** (`parser_xml.py`): `Stato_operativo`
   era calcolato dagli orari (`ORA_USCITA`/`ORA_ARRIVO`/`ORA_PARTENZA_LUOGO`)
   ma duplicava `Stato_oracle` (il campo `STATUS` grezzo di Oracle, A/P/S).
   La funzione interna `stato_operativo()` resta (serve ancora per scegliere
   la riga "migliore" fra sotto-invii e per il filtro di `Squadre_mezzi`), è
   solo sparita dall'attributo scritto su ArcGIS. `Tag` è stato tolto insieme
   (redundante: era solo l'eco degli hashtag già visibili dentro `Note` —
   `estrai_tag()`/`_TAG_REGEX` rimossi, `note_da_chiamate()` ora traccia solo
   la nota). Massi ha cancellato entrambi i campi a mano da ArcGIS Online su
   `_charlie_test` (confermato con `verifica_campi.py`: 29 → 27 campi
   attesi/presenti).
2. **`Squadre_mezzi` raggruppato per squadra**: prima
   `"DELTA 1+APS MAN; DELTA 1+CA BOSCHI_3"` (nome squadra ripetuto), ora
   raggruppato in modo che la squadra compaia una sola volta.
3. **Chiave di corrispondenza per l'eredità di `Note` cambiata da COMUNE a
   INDIRIZZO**:
   `_chiave_nota()` usava `DATA_CHIAMATA+ORA_CHIAMATA+COMUNE` (gli unici tre
   campi con lo stesso nome in entrambi gli XML); ora usa INDIRIZZO al posto
   di COMUNE (più preciso), tenendo comunque la data per evitare falsi
   abbinamenti fra notti diverse. Scoperta rilevante nel farlo: il campo
   indirizzo ha **nomi di tag diversi nei due XML** (`LOC_IND` nelle
   chiamate, `INDIRIZZO` negli interventi) — non bastava cambiare il nome di
   un solo campo. Inoltre **~24% delle chiamate reali** (12 su 51 in questo
   dataset) hanno un suffisso `" (*)"` in `LOC_IND` che non compare mai in
   `INDIRIZZO` lato intervento (probabile annotazione Oracle su indirizzi
   corretti/verificati dal dispatcher): la chiave di corrispondenza ora
   normalizza togliendo quel suffisso, altrimenti quel 24% di chiamate non
   avrebbe mai trovato corrispondenza da promossa.
4. **Tabella di decodifica `COD_TIPOLOGIA`** aggiunta in `parser_xml.py`
   (dizionario fornito da Massi, ~140 voci), sullo stesso pattern già usato
   per `MAPPA_AREA_EMERGENZA`: le chiamate mostravano "Codice NN", ora la
   tipologia testuale come già succede per gli interventi.

Tutte e quattro verificate con `prova_riallineamento.py` (13/13 test) e un
giro reale su `_charlie_test`.

**Produzione**: controllato lo schema di `Interventi_chiamate2_PT` con le
credenziali già in `.env` — fermo al 21/08, mai allineato al ridisegno di
quella sessione (mancano `Zona_competenza`/`Area_emergenza`/
`Posizione_stimata`, c'è ancora `Stato_operativo`). Tentato un
`addToDefinition`/`deleteFromDefinition` via API per allinearlo: il
classificatore automatico ha bloccato un primo tentativo di test su un campo
fittizio direttamente in produzione (giustamente), e il tentativo vero e
proprio (anche ripetuto su `_charlie_test` per isolare il problema) ha dato
errore 400 generico ("Cannot perform query. Invalid query parameters.") sia
in produzione che su charlie — causa non diagnosticata. **Decisione di
Massi**: lasciare la produzione ferma così com'è, come backup; si lavora solo
su `.env.charlie` finché non si deciderà di sostituirla. Nessuna modifica
è stata applicata in produzione (verificato con `verifica_campi.py`: ancora
27 campi, `Stato_operativo` presente, invariato).

**File unico per la sala operativa**: creato `costruisci_standalone.py`, che
unisce `arcgis_client.py` + `parser_xml.py` + `sync_interventi.py` in un solo
`sync_interventi.py` (e adatta `verifica_campi.py` di conseguenza — importava
`descrivi_layer` da `arcgis_client`, che a quel punto non esiste più come
file a sé). Genera sempre in una cartella diversa da quella dei sorgenti
(rifiuta di scrivere nella root del repo, altrimenti sovrascriverebbe i
moduli). Output verificato **identico** (a parte i timestamp) a un dry-run
del sync modulare. Copiato su
`C:\Users\mnera\Desktop\VVF_sync_interventi_per_chiavetta`, che ora ha un
solo `sync_interventi.py` invece di tre file — testato da lì con un dry-run
reale, funziona. `dist/` (output di build) aggiunto a `.gitignore`.

**Colorazione righe per stato sulla dashboard ArcGIS**: nell'elemento Elenco,
la "Formattazione condizionale" (un pannello diverso dal Modello/HTML del
testo, con un proprio box Arcade che restituisce
`{textColor, backgroundColor, separatorColor, selectionColor,
selectionTextColor}`) inizialmente falliva con "Impossibile eseguire lo
script Arcade" su **qualunque** accesso a `$feature.NomeCampo` (isolato
provando sia `Stato_oracle` che `Numero`, campo sicuramente valido — stesso
errore su entrambi). Causa trovata da Massi con un esempio Esri funzionante:
in questo pannello va usato **`$datapoint`**, non `$feature`. Script finale
(P verde, A giallo, S arancione):
```javascript
var stato = Upper(Text($datapoint["Stato_oracle"]));
var textColor = "#FFFFFF";
if (stato == "P") { textColor = "#00CC44"; }
else if (stato == "A") { textColor = "#FFD500"; }
else if (stato == "S") { textColor = "#FF8C00"; }
return { textColor: textColor, backgroundColor: '', separatorColor: '',
         selectionColor: '#ff00a6', selectionTextColor: '#ff00a6' }
```
Confermato funzionante da Massi. Non abbiamo invece trovato un modo di far
comparire testo condizionale (es. un prefisso "Sosp.") dentro il Modello
del testo dell'Elenco: quel campo fa solo sostituzione di segnaposto
(`{field/...}`/`{expression/...}`), non esegue codice — per quello servirebbe
un'espressione Arcade separata (scheda Dati) richiamata con
`{expression/nome}`. Abbandonato su richiesta di Massi ("non è importante").

**Ripensato il file unico per la chiavetta: da script Python a `.exe`
autosufficiente.** Dopo aver preparato la cartella con `sync_interventi.py`
unico + `.env` da compilare a mano, Massi ha chiesto qualcosa di ancora più
semplice: un solo `.exe` da installare direttamente nella cartella degli XML
sul PC di sala operativa, senza `.env`, senza `pip install`, che si rilanci
da solo al riavvio. Creato **`costruisci_exe.py`** (nuovo, committato — non
contiene segreti, li legge da `.env.charlie` in fase di build, che resta mai
committato):

- Riusa `costruisci_sync()` di `costruisci_standalone.py` per il merge dei
  tre moduli, poi incorpora `ARCGIS_CLIENT_ID`/`_SECRET`/
  `ARCGIS_INTERVENTI_LAYER_URL`/`ARCGIS_ZONA_LAYER_URL` come
  `os.environ.setdefault(...)` (letti da `.env.charlie` al momento della
  build).
- **Bug trovato e corretto durante lo sviluppo**: `CARTELLA_SCRIPT =
  os.path.dirname(os.path.abspath(__file__))` in un `.exe` PyInstaller
  `--onefile` punta alla cartella temporanea di estrazione (`_MEIxxxxxx`,
  cancellata alla chiusura del processo) — non alla cartella reale
  dell'eseguibile. Usato lì sia per cercare `.env` sia (soprattutto) per
  la posizione del **file di log**: senza la correzione, il log sarebbe
  sparito ad ogni riavvio. Corretto con
  `os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else ...`,
  e riusato lo stesso `CARTELLA_SCRIPT` (ora corretto) come default di
  `XML_CARTELLA` — l'eseguibile usa la propria cartella come sorgente degli
  XML, zero configurazione.
- Compilato con PyInstaller (`--onefile --noconsole --collect-all tzdata`,
  quest'ultimo necessario perché altrimenti il fuso orario Europe/Rome non
  si carica in un `.exe` impacchettato). Output in `dist/` (già in
  `.gitignore`, sia il `.py` intermedio con le credenziali sia il `.exe`
  finale non vanno mai committati né condivisi fuori dal PC di destinazione).
- **Testato end-to-end**: copiato l'`.exe` da solo in una cartella con i due
  XML di prova, lanciato `--dry-run` (letti 51+6 feature senza toccare la
  rete), poi lasciato girare in continuo (`--intervallo 5`) per un ciclo
  reale — scrittura confermata su `_charlie_test` ("51 aggiornati, 0
  rimossi") e `sync_interventi.log` confermato nella cartella giusta (non in
  quella temporanea).
- Chiavetta risistemata: tolti tutti i file precedenti (script, `.env`,
  `avvia_sync.bat`, XML di test), ora contiene solo `sync_interventi.exe`.
- **Nota per il PC del comando**: un `.exe` PyInstaller può essere segnalato
  da Windows Defender/SmartScreen al primo avvio (falso positivo comune);
  se l'antivirus della rete lo blocca sul serio, va rivalutato (firma del
  codice, o tornare alla versione a più file).
- **Trovato un imprevisto non spiegato**: il file `dd.7z` che era nella
  cartella della chiavetta è sparito durante questa sessione — nessuno dei
  comandi eseguiti lo nominava esplicitamente. Segnalato a Massi, ancora da
  chiarire.

**Interventi di mutuo soccorso fuori provincia scomparivano dalla mappa**,
scoperto da Massi durante un test: `COMUNE_CENTROIDI` copre solo i ~20 comuni
della provincia di Pistoia, quindi un intervento fuori provincia senza
`COORD_X`/`COORD_Y` non trovava il comune e veniva scartato del tutto invece
di comparire con un centroide stimato — stesso meccanismo di fallback già
esistente, semplicemente troppo corto. Corretto in `parser_xml.py`:

- Aggiunto un dataset nazionale ISTAT (7904 comuni, comune+provincia →
  centroide WGS84; fonte
  [opendatasicilia/comuni-italiani](https://github.com/opendatasicilia/comuni-italiani),
  compattato come testo pipe-delimited in fondo al file, non come dizionario,
  per restare leggibile — usato come **secondo livello** di fallback, dopo
  `COMUNE_CENTROIDI` che resta il primo e invariato per non rischiare di
  sovrascrivere coordinate già validate sui comuni di Pistoia). Usa
  `SIGLA_PROVINCIA` dall'XML per evitare ambiguità fra comuni omonimi in
  province diverse (cerca comune+provincia, poi solo il nome come ultima
  risorsa).
- **Terzo livello, ultima spiaggia**: se anche il dataset nazionale non
  trova nulla (nome scritto male, comune non riconoscibile — es. il caso
  reale già visto il 21/08, `"zoobivio montagnanatorbecchia (*)"`), il pin
  finisce sul **comando di Pistoia** invece di sparire, sempre con
  `Posizione_stimata="Sì"`.
- Nuovo test 14 in `prova_riallineamento.py` (ora 14/14 verdi): Firenze fuori
  provincia trova il centroide vero, un comune inventato finisce sul comando
  di Pistoia.
- Rigenerati e riverificati sia `dist/sync_interventi.py` (file unico) sia
  `sync_interventi.exe` con questo parser molto più grande (+7904 righe di
  dati, `parser_xml.py` passa da 848 a 8812 righe): sintassi ok, dry-run
  reale invariato sui dati di Pistoia (nessuna regressione), exe ricompilato
  e ricopiato sulla chiavetta (12,5 MB, +100 KB circa per i dati aggiunti).

## 21/08/2026 — Ridisegno stato interventi (sospeso), Tag e Zone di competenza

Sessione lunga partita dall'analisi dei due XML reali di una notte di allerta
meteo (20-21/08, molte chiamate e interventi per alberi/tetti pericolanti),
proseguita con un ridisegno concordato con Massi dello stato operativo e due
funzionalità nuove (tag nelle note, zone di competenza). Tutto sviluppato e
provato su un layer sperimentale duplicato (`Interventi_chiamate_PT_charlie_test`,
raggiungibile con `--env-file .env.charlie`), **la produzione sul PC del
comando non è stata toccata**.

- **Due bug reali trovati sui dati veri** (eseguendo il parser, non a occhio):
  1. Gli interventi con più sotto-invii (`INTERVENTO="3171 /1"` e `"3171 /2"`,
     stesso evento fisico ma squadre uscite in momenti diversi) generavano
     **due pin sovrapposti con stati contraddittori** — es. `I-3171 /1`
     "sul posto" e `I-3171 /2` "in rientro" alle stesse identiche coordinate.
     Causa: il vecchio raggruppamento usava il numero letterale intero
     (incluso `/N`) invece del numero base.
  2. Chiamate/interventi senza `COORD_X`/`COORD_Y` venivano scartati del
     tutto (8/51 chiamate della notte, l'intervento 3172 — ancora attivo —
     invisibile). Causa: nessun fallback quando mancano le coordinate.
  - **Fix**: raggruppamento per numero base (`_numero_base`, toglie il
    suffisso `/N`) con stato aggregato sulla riga più "presente"
    (all'epoca `PRIORITA_STATO_OPERATIVO`, poi rifatto — vedi sotto); fallback
    sul centroide del Comune (`COMUNE_CENTROIDI`, coordinate approssimate dei
    20 comuni della provincia di Pistoia) con nuovo campo `Posizione_stimata`
    per segnalarlo sulla webmap. Verificato: da 36/44 a 51/51 chiamate
    caricate, intervento 3172 non più invisibile.
- **Layer sperimentale**: aggiunto `--env-file` a `sync_interventi.py` e
  `verifica_campi.py` (prima leggevano sempre e solo `.env`), per poter
  lavorare su una copia del layer di produzione senza rischi. Massi ha
  duplicato il layer su ArcGIS Online (`Interventi_chiamate_PT_charlie_test`)
  e creato `.env.charlie`.
- **Ridisegno di `Stato_operativo`**, su richiesta esplicita di Massi dopo
  aver discusso i valori plausibili dei campi (operatore VVF, non
  sviluppatore, ma con lettura diretta e competente dei dati Oracle):
  - **Scoperta verificata sui dati**: `STATUS` di Oracle (`A`/`P`/`S`) è un
    attributo dell'intero intervento (identico su tutte le righe/squadre
    dello stesso numero base — verificato su tutti i 6 interventi del
    campione, zero eccezioni), non della singola riga come temuto in un
    primo momento. Ipotesi di Massi confermata al 100%: `A`=assegnato,
    `P`=sul posto, `S`=sospeso.
  - **Un'ipotesi mia scartata da Massi**: avevo proposto che "sospeso" (tutte
    le squadre hanno fatto `ORA_PARTENZA_LUOGO`) dovesse comunque far
    sparire il pin dalla mappa, come faceva "in rientro" prima. Massi ha
    corretto: un intervento sospeso **deve restare visibile** finché non
    sparisce del tutto dal file Oracle — potrebbe essere riassegnato. Nessuna
    logica di cancellazione nuova serve: se ne occupa già il riallineamento
    esistente quando il numero intervento sparisce dall'XML.
  - **Terminologia "ufficiale" del comando**: `assegnato` (sostituisce
    "in uscita"), `sul posto` (invariato), `sospeso` (nuovo, sostituisce
    "in rientro"/"rientrato" che sono stati eliminati dal vocabolario).
  - **`Squadre_mezzi` ridefinito**: prima elencava tutti i mezzi mai
    assegnati (storico), ora solo quelli **attualmente presenti** (senza
    `ORA_PARTENZA_LUOGO`) — su richiesta esplicita "voglio sapere chi è
    effettivamente sull'intervento in quel dato momento". Vuoto quando
    l'intervento è sospeso, correttamente (nessuno è più lì).
  - Codice: `PRIORITA_RIGA` (sul posto=3, assegnato=2, in attesa=1,
    abbandonata=0) sostituisce la vecchia `PRIORITA_STATO_OPERATIVO`;
    `STATUS_ATTESO` per un log di controllo che confronta il nostro calcolo
    con `STATUS` di Oracle (zero discrepanze sui dati reali).
  - `prova_riallineamento.py`: il fixture `esempi/interventi.XML` aveva
    involontariamente `ORA_PARTENZA_LUOGO` già valorizzata dall'inizio per
    "3109 /1" (partiva già "sospeso"), sistemato per farlo partire attivo;
    riscritti gli scenari 3-4 per il nuovo modello (sospeso resta visibile,
    rimozione solo alla sparizione dal file, con la guardia anti-svuotamento
    già esistente che serve una seconda lettura vuota consecutiva).
- **Campo `Tag`**: estrazione di `#hashtag`/`@menzioni` dalle note
  (`_TAG_REGEX = r"[#@](\w+)"`, minuscolo, deduplicato, ordinato alfabetico).
  Trovato un tag reale già in uso spontaneo da un operatore ("#trid" sulla
  chiamata 2 di stanotte), a conferma che la convenzione è già nella pratica
  del comando.
  - **Vincolo scoperto e confermato da Massi**: `interventi.XML` non ha mai
    un campo nota — "le note sono presenti sulle chiamate ma sembrano
    sparire negli interventi". Note e Tag andrebbero perse quando una
    chiamata viene assegnata.
  - **Soluzione**: cache in memoria in `sync_interventi.py`
    (`_stato["note_cache"]`, popolata da `aggiorna_note_cache`/
    `note_da_chiamate` a ogni lettura delle chiamate, scade dopo 48h). Chiave
    di corrispondenza chiamata↔intervento: `_chiave_nota` basata su
    `DATA_CHIAMATA + ORA_CHIAMATA + COMUNE`, gli unici tre campi con lo
    stesso significato in entrambi gli XML — il numero non si può usare
    (`CHIAMATA` e `INTERVENTO` sono due numerazioni indipendenti, verificato:
    la chiamata 2 e l'intervento 3149 di stanotte non hanno alcuna
    relazione numerica).
  - Deliberatamente **non persistita su disco** (si perde se il processo si
    riavvia fra la chiamata e la promozione a intervento): stessa filosofia
    "niente storage esterno" già adottata per le posizioni Telegram, il
    rischio è ritenuto basso e la conseguenza minore (un campo vuoto, non un
    errore).
  - Verificato con un test end-to-end sintetico (test 10: chiamata con tag →
    sparisce → intervento corrispondente compare con nota e tag ereditati).
  - **Non ancora verificato in condizioni reali**: nessuna delle chiamate con
    tag della notte campione è diventata un intervento nel periodo osservato.
    Da testare alla prossima occasione con traffico reale — annotato come
    prossimo passo.
- **Campi `Zona_competenza` e `Area_emergenza`**: su richiesta di Massi di
  assegnare un'area di competenza (poligoni disegnati dal comando, non i
  confini comunali) a ogni chiamata/intervento.
  - Layer poligonale reale fornito da Massi
    (`COMPETENZE2024DEF_PT`, `services3.arcgis.com/MfVi0khS4tCyLmo3/...`):
    **8 poligoni per 5 zone** (San Marcello, Centrale, Montemurlo, Pescia,
    Montecatini — non 4 come stimato inizialmente da Massi a memoria), più un
    campo `COMANDO_COMPETENTE` (Pistoia/Lucca) ignorato su sua richiesta
    esplicita ("usa ZONA_COMPETENZA, ignora Lucca").
  - **Scoperta tecnica**: le geometrie sono in **Web Mercator** (EPSG
    3857/102100), non WGS84 come i punti di chiamate/interventi — serviva
    una conversione. Implementata a mano (`_da_web_mercator`, formula
    standard nota, nessuna libreria) invece di aggiungere una dipendenza
    pesante (pyproj/GDAL). Aggiunto un controllo automatico sulla proiezione
    dichiarata dalla risposta ArcGIS: se un domani il layer non fosse più
    Web Mercator, viene loggato un avviso invece di scrivere coordinate
    sbagliate in silenzio.
  - Punto-in-poligono con ray-casting/regola even-odd, puro Python
    (`_punto_in_poligono`, gestisce correttamente buchi e forme spezzate in
    più parti) — nessuna libreria GIS (shapely), performance irrilevanti a
    questa scala (poche decine di punti, poligoni fino a ~3200 vertici).
  - `Area_emergenza` traduce la zona nella sigla radio usata in sala
    (`MAPPA_AREA_EMERGENZA`): ALFA=Centrale+Montemurlo (due zone, stessa
    sigla, confermato non essere un errore), MIKE=Montecatini,
    DELTA=Pescia, SIERRA=San Marcello, FUORI ZONA=tutto il resto (incluse
    zone non ancora mappate, con log di avviso).
  - Verificato sui 6 interventi reali, risultati geograficamente plausibili:
    Montale→Montemurlo/ALFA, Pistoia→Centrale/ALFA, Pieve a
    Nievole/Montecatini-Terme→Montecatini/MIKE, Buggiano→Pescia/DELTA.
- **Test**: `prova_riallineamento.py` cresciuto da 7 a 11 scenari end-to-end
  (ArcGIS simulato in memoria, nessuna rete/credenziale), tutti passano dopo
  ogni modifica. Campi totali sul layer passati da 26 a 29
  (`Posizione_stimata`, `Tag`, `Zona_competenza`, `Area_emergenza` aggiunti
  in questa sessione, solo su `.env.charlie`).
- **Prossimo passo prioritario**: allineare la produzione sul PC del comando
  a tutta questa logica (oggi vive solo su `.env.charlie`), dopo aver
  verificato in condizioni reali il passaggio Note/Tag chiamata→intervento.

## 21/08/2026 — Installazione in produzione sul PC del comando, due bug reali scoperti e risolti

- **Autorizzazioni ottenute**: ok del comandante e del referente informatico. Discusso e
  scartato con l'utente il suggerimento dell'informatico di un server con Docker — non
  necessario per un loop di polling leggero (una chiamata HTTP ogni 20s), e avrebbe reso
  di rete l'accesso alla cartella XML invece che locale. Confermato l'uso del PC di sala
  operativa, sempre acceso e con accesso diretto alla cartella.
- **Trasferimento file**: chiavetta USB. Preparata `VVF_sync_interventi_per_chiavetta/`
  (Desktop) con i 6 file minimi (`sync_interventi.py`, `parser_xml.py`,
  `arcgis_client.py`, `verifica_campi.py`, `requirements-sync.txt`, `avvia_sync.bat`) —
  aggiornata ad ogni fix fatto durante l'installazione, così l'utente ha sempre ricopiato
  solo il singolo file cambiato.
- **Installazione sul PC di sala operativa** (`C:\VVF_sync_interventi`): Python 3.11.9 già
  presente (launcher `py` assente ma `python` funzionante, nessun problema — gli script
  usano sempre il percorso diretto, mai `py`), venv creato, `requirements-sync.txt`
  installato, `.env` con le 4 variabili copiate a mano dal `.env` del PC principale
  (deliberatamente non incollate in chat). Cartella XML reale:
  `C:\users\pianificazione\Temp\ONLINE`.
- **Bug scoperto durante l'installazione**: `verifica_campi.py` andava in
  `FileNotFoundError` senza la cartella `esempi/`, che invece la guida descriveva come
  "non indispensabile" — non era mai stata inclusa nel pacchetto minimo. Sistemato
  rendendo quel controllo opzionale con un avviso invece di un crash (commit `4de9668`).
- **`verifica_campi.py` → "Tutto a posto"**, poi primo `--dry-run` sui file XML **veri**
  del gestionale (non più solo gli esempi): qui sono emersi due bug reali, entrambi
  scoperti solo grazie ai dati di produzione, non riproducibili dai due esempi statici.
  - **Bug 1 (serio) — `CHIAMATA` non è un identificatore univoco.** Nei dati reali
    `C-27` compariva due volte con indirizzi completamente diversi (Via Vacchereccia a
    Massa e Cozzile del 20/08 21:11, e Via Gabbellini a Serravalle Pistoiese del 21/08
    01:51). L'utente ha spiegato la causa: il contatore del software Oracle riparte da 1
    ogni mezzanotte, e il file può contenere ancora chiamate del giorno prima rimaste
    aperte. Rischio concreto: due chiamate reali che si sovrascrivono a vicenda sul
    layer, o che il riallineamento ne cancelli una scambiandola per un doppione. Risolto
    aggiungendo la data alla `Chiave` (`C-<numero>-<GGMMAAAA>` /
    `I-<numero>-<GGMMAAAA>`, presa da `DATA_CHIAMATA`, stabile per tutta la vita del
    record anche se prosegue oltre mezzanotte) — commit `ab6be35`.
    `prova_riallineamento.py` aggiornato alle nuove chiavi, tutte e 8 le prove
    riconfermate. Verificato anche con un caso sintetico riproducente esattamente lo
    scenario delle due `C-27`.
  - **Bug 2 — suffisso su `ORA_USCITA`.** Il software scrive a volte `'05:49 -s'` invece
    di `'05:49'`. Il parsing con `split(":")` andava in `ValueError` sull'intero valore,
    e l'orario spariva silenziosamente dagli attributi — con effetto a cascata su
    `Stato_operativo` (calcolato dagli orari valorizzati: un intervento già uscito
    poteva risultare ancora "in attesa"). Confermato l'impatto reale: `I-3173 /1` prima
    del fix sarebbe risultato "in attesa" invece di "in uscita". Risolto con una regex
    che legge solo l'HH:MM iniziale e logga il suffisso a livello INFO per curiosità
    (non è chiaro cosa significhi "-s", ma non blocca più) — commit `73eb832`.
  - Non è chiaro il significato di `STATUS` = "P"/"S" oltre "A", ma non è bloccante:
    `Stato_operativo` non dipende da `STATUS`, solo dagli orari. Lasciato come
    osservazione loggata, non richiede azione.
  - Rimandati a un secondo momento, non bloccanti: log duplicato per interventi senza
    coordinate (cosmetico, non funzionale), decodifica di `COD_TIPOLOGIA`, geocodifica
    delle chiamate senza coordinate (14 su 30 nella prima estrazione reale — restano
    fuori mappa per design, non è un bug).
  - **Nota privacy confermata sul campo**: una chiamata reale aveva nel campo
    `NOTE_INTERVENTO` il nome di un residente ("Baldacci Alessandro è il residente...").
    Non più un'ipotesi teorica della guida — l'utente ha scelto di mantenere il layer
    privato con condivisione ristretta invece di togliere il campo `Note`.
- **Prima scrittura reale sul Feature Layer** `Interventi_chiamate_PT`: 30 chiamate + 7
  interventi (`python sync_interventi.py --once`), confermate visibili sulla webmap
  dall'utente. Le 3 feature di prova della sessione precedente (`C-14`, `I-3109 /1`,
  `I-3109 /2`) correttamente rimosse dal riallineamento.
- **Attività pianificata di Windows configurata**: "Sync Interventi VVF", trigger
  "All'accesso", azione `avvia_sync.bat`, riavvio automatico ogni 5 minuti in caso di
  fallimento. Verificata in tre modi indipendenti dopo l'avvio manuale di prova:
  processo `pythonw.exe` vivo, riga "Sorveglio ... ogni 20 secondi" presente nel log,
  e un ciclo reale a 13 minuti di distanza con `0 nuovi, 7 aggiornati, 0 rimossi` — prova
  che il polling stava davvero girando e non si era fermato dopo il primo giro. Spiegato
  all'utente perché `LastTaskResult: 0` e il processo ancora vivo non sono in
  contraddizione: `avvia_sync.bat` usa `start`, che stacca il processo Python dall'attività
  che l'ha lanciata.
- **Non ancora fatto**: riavvio del PC per confermare che l'attività riparte da sola senza
  intervento manuale (consigliato ma non urgente, l'utente può farlo con calma).
- **Aiuto fornito su PowerShell durante la sessione**: sbloccato un prompt `>>` dovuto a
  virgolette tipografiche incollate al posto di quelle dritte.

## 19/08/2026 — Feature Layer interventi da XML Oracle: parser, sync, primo test riuscito

- **Obiettivo della sessione**: un secondo Feature Layer ArcGIS per la
  dashboard, alimentato dagli XML che il software Oracle di gestione
  interventi del comando rigenera ad ogni modifica, per bypassare il dato
  del centro nazionale (interventi chiusi appesi, buchi temporali, probabili
  crash a monte).
- **Analisi degli XML di esempio** (`chiamate_interventi.XML`, `interventi.XML`,
  forniti dall'utente): encoding `iso-8859-1`, `COORD_X` = longitudine e
  `COORD_Y` = latitudine, decimali con virgola, campi nulli espressi come
  `<TAG NULL="TRUE"/>`, orari in tag separati senza data (tranne
  `DATA_CHIAMATA`), e soprattutto: `interventi.XML` ha **una riga per ogni
  coppia intervento × mezzo** (`3109 /1` compariva due volte, una per
  `DELTA 1+APS MAN` e una per `DELTA 1+CA BOSCHI_3`).
- **Decisione architetturale chiave: riallineamento, non inseguimento degli
  eventi.** Ogni XML è uno snapshot completo dello stato provinciale, non un
  flusso di eventi. Invece di ricostruire cosa è cambiato, ad ogni ciclo il
  layer viene portato a coincidere con la fotografia: `adds` per le chiavi
  nuove, `updates` per quelle esistenti, `deletes` per quelle sparite dal
  file. Questo rende strutturalmente impossibile ritrovarsi con interventi
  chiusi appesi sulla mappa, anche saltando dei cicli — è il difetto esatto
  del dato del centro nazionale che si voleva evitare.
- **Due protezioni aggiunte al riallineamento**, entrambe collaudate:
  - *Per fase, non globale*: i due XML sono file distinti, rigenerati in
    momenti diversi. Elaborando le chiamate si toccano solo le feature con
    `Fase='chiamata in attesa'`, mai quelle degli interventi.
  - *Guardia anti-svuotamento*: se un XML parsa a zero elementi mentre il
    layer ne aveva, serve una seconda lettura vuota **consecutiva** prima di
    cancellare. Un file troncato mentre Oracle lo sta riscrivendo (parsing
    fallito → un solo retry, poi si salta il ciclo) o un file assente non
    possono mai svuotare la mappa.
- **Dati personali esclusi in fase di parsing**, non con un filtro sulla
  mappa: `RICHIEDENTE`, `TELE_NUMERO`, `NOME`, `COGNOME`, `COGNOME_NOME`
  degli XML non vengono letti da `parser_xml.py`, quindi non possono finire
  sul layer per un errore di condivisione. Decisione presa dopo un primo
  giro in cui li avevo inclusi contando sulla privacy del layer — l'utente
  ha corretto l'approccio: un dato mai caricato è più sicuro di un dato
  filtrato. Restano indirizzo e note libere (operativamente necessari), per
  cui il layer va comunque tenuto privato.
- **File creati**:
  - `parser_xml.py` — parsing e normalizzazione, nessuna rete, collaudabile
    a secco. Aggrega le righe per `INTERVENTO`, deriva `Stato_operativo`
    (in attesa / in uscita / sul posto / in rientro) dagli orari valorizzati
    — campo che non esiste negli XML ma serve alla vestizione della mappa.
  - `arcgis_client.py` — token OAuth2 con cache, `query_features`,
    `apply_edits`, `descrivi_layer`. Estratto da `app.py` per essere
    condiviso fra i due flussi; `app.py` rifattorizzato di conseguenza
    (verificato che il comportamento verso ArcGIS resti identico: stessa
    URL, stessi nomi di campo, stessa logica — confrontato il diff con
    `origin/main` prima del push per escludere ripercussioni sul layer
    delle posizioni).
  - `sync_interventi.py` — ciclo di sorveglianza cartella, rilevazione
    modifiche per hash (non rielabora un file invariato), riallineamento,
    log su file con rotazione (necessario perché l'esecuzione finale userà
    `pythonw.exe`, senza console).
  - `verifica_campi.py` — legge la definizione del layer via
    `descrivi_layer` e segnala nomi di campo mancanti o con maiuscole
    sbagliate, tipi errati, stringhe troppo corte, modifica non abilitata.
    Nato dal fatto che ArcGIS scarta in silenzio gli attributi che non
    trovano un campo corrispondente — un typo su 25 campi creati a mano
    altrimenti passerebbe inosservato, con il campo semplicemente sempre
    vuoto sulla mappa.
  - `prova_riallineamento.py` — 8 prove su un `arcgis_client` simulato in
    memoria (nessuna rete, nessuna credenziale), su una copia usa e getta
    degli XML in `esempi/`: primo caricamento, intervento sparito dal file,
    intervento con `ORA_RIENTRO` valorizzata (con verifica esplicita della
    guardia anti-svuotamento quando è l'ultimo aperto), file troncato, file
    vuoto (prima e seconda lettura consecutiva), file assente. Tutte e 8
    superate.
  - `esempi/` — i due XML dell'utente, anonimizzati (nomi e cognomi
    sostituiti con segnaposto), usati dalle prove.
  - `avvia_sync.bat`, `requirements-sync.txt` (solo `requests` + `tzdata`,
    niente Flask/gunicorn sul PC del comando) — preparazione per
    l'installazione.
  - `LAYER_INTERVENTI.md` — guida completa: creazione del layer (25 campi,
    tipi, lunghezze), verifica automatica, installazione passo-passo sul PC
    del comando (Python "solo per l'utente corrente", niente privilegi di
    amministratore richiesti tecnicamente), configurazione dell'Attività
    pianificata di Windows.
- **Verifiche fatte sul codice, non solo sulla carta**: accenti iso-8859-1
  decodificati correttamente (`città`, `perché`, `più`), passaggio di
  mezzanotte gestito (un intervento uscito alle 23:50 e arrivato alle 00:10
  finisce sul giorno dopo, non 11 ore prima), coordinate nell'ordine giusto
  (verificate contro la posizione reale in provincia di Pistoia),
  aggregazione dei mezzi su `3109 /1` e `3109 /2` corretta.
- **Layer creato dall'utente su ArcGIS Online** con i 25 campi. Primo test
  di scrittura reale: `python sync_interventi.py --once --cartella esempi`
  ha scritto 3 feature (1 chiamata a Pistoia, 2 interventi a Buggiano),
  confermate visibili sulla webmap dall'utente ("Per ora è tutto
  operativo!!!").
- **Domanda dell'utente su dove installare i file**: chiarito che vanno in
  una cartella propria del progetto (es. `C:\VVF_sync_interventi\`), non
  dentro la cartella di Oracle — `XML_CARTELLA` nel `.env` punta *a* quella
  cartella, lo script la legge da fuori. Motivo: lo script non deve
  convivere con backup/permessi/antivirus del gestionale che non
  controlliamo, anche se in lettura.
- **Domanda dell'utente sul rischio di compromettere i file Oracle**:
  verificato nel codice (non a memoria) che nessuna riga in tutto il
  progetto apre un file XML in scrittura — `sync_interventi.py` li apre solo
  `"rb"` per l'hash, `parser_xml.py` usa `ET.parse()` in sola lettura.
  L'unica scrittura su disco di tutto il progetto è il file di log.
- **Rimandata l'installazione sul PC del comando a domani**: l'utente
  procurerà prima l'autorizzazione del referente informatico. Concordato che
  il `--dry-run` sui file XML veri (non solo gli esempi statici) sarà il
  momento per scoprire varianti non ancora viste — altri valori di `STATUS`,
  campi mancanti, formati diversi.
- **Push su GitHub e possibile confusione con il layer posizioni**: chiarito
  che no — `app.py` è cambiato solo nella forma (stesso URL, stessi campi,
  stessa logica OAuth/applyEdits, solo spostata in `arcgis_client.py`),
  `sync_interventi.py` non gira mai su Render (resta `gunicorn app:app`),
  nessuna variabile d'ambiente nuova richiesta su Render. L'unico effetto
  del push è il solito riavvio del servizio di qualche decina di secondi,
  già validato come accettabile.
- **Workflow di iterazione concordato per le prossime sessioni**: le
  modifiche all'elaborazione dei dati si fanno in `parser_xml.py`
  (nessuna rete), si verificano con `--dry-run --cartella esempi` e
  `prova_riallineamento.py`, si committano, e solo poi si copiano sul PC
  del comando. L'utente non sa ancora cosa cambierà esattamente — emergerà
  lavorandoci.
- **Lavoro sul branch `interventi-da-xml-oracle`**, non ancora mergiato su
  `main` all'inizio della sessione — il merge e il push avvengono in
  chiusura di sessione (vedi commit).
- **Incognite lasciate aperte, non bloccanti**: la tabella di decodifica di
  `COD_TIPOLOGIA` (le chiamate mostrano "Codice NN" invece del testo), e il
  vocabolario di `STATUS` (`A` = aperto è un'ipotesi verificata solo sui due
  esempi; lo script logga da sé ogni valore diverso che incontra sul campo).
