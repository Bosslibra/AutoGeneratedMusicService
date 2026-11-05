# AGMS - produzione musicale AI a costo zero

Applicazione per generare musica strumentale con un modello locale, controllarne la qualità, approvarla con pochi click e preparare pacchetti pronti per il caricamento su un distributore (DistroKid, RouteNote, ecc.).

- **Costo zero**: nessuna API a pagamento. Generazione con ACE-Step (locale, licenza MIT), metadati da template.
- **Un solo container**: API + interfaccia + worker.
- **Dati fuori dal container**: tutto in `./data` (database SQLite + audio).

> **Stato onesto**: tutta la pipeline è testata end-to-end con il provider **DEMO** (toni sintetici, non musica). Il provider **ACE-Step è scritto ma NON ancora testato** contro un server reale, perché la macchina di sviluppo non ha la GPU. Vedi `PROVIDERS.md`.

## Avvio rapido (Windows con Docker Desktop, oppure Linux)

```bash
cp .env.example .env          # (Windows: copy .env.example .env)
docker compose up -d --build
```

Apri http://localhost:8080

Prima uscita: crea un artista, premi **Genera**, attendi, vai in **Revisione**.

## Flusso d'uso (pochi click)

1. **Artisti** → *Genera N brani* → *Avvia* (2 click; il preset predefinito è già pronto).
2. Lascia lavorare. Il badge rosso su **Revisione** indica i brani pronti.
3. **Revisione**: ascolto automatico, tasto **→** approva, **←** scarta, **spazio** play/pausa. I brani bocciati dai controlli tecnici non compaiono.
4. I brani approvati finiscono da soli in una **release bozza** (titolo e descrizione già generati).
5. **Release**: trascina l'artwork (JPG/PNG, anche non quadrato: viene ritagliato al centro; minimo 1000 px, sotto i 3000 px viene ingrandito all'export) → **Esporta pacchetto ZIP**.
5b. **Video YouTube (ZIP)**: crea un video per ogni brano più un video dell'intera release (artwork fisso + audio, con crossfade di 2 s e capitoli nella descrizione) e un file `YOUTUBE.md` con titoli, descrizioni e tag da incollare. Il caricamento su YouTube è manuale (nessuna API, nessun account da collegare).
6. Carica lo ZIP sul distributore (manuale: nessuna API pubblica di upload) e, se vuoi, segna la release come pubblicata.

## Usare ACE-Step (quando hai la GPU)

1. Sul PC con GPU installa ACE-Step 1.5 e avvia `python -m acestep.api_server` (porta 8001).
2. In `.env`: `AGMS_DEFAULT_PROVIDER=acestep` e, se l'app gira su un altro host, `AGMS_ACESTEP_URL=http://<ip-pc-gpu>:8001`.
3. `docker compose up -d`. Impostazioni → Provider mostra se il server è raggiungibile.
4. Genera 1-2 brani per misurare tempo e qualità prima di lanciare un batch. Dopo il primo brano la conferma mostra il tempo stimato.

## Sviluppo

```bash
docker compose -f compose.dev.yml up --build     # hot reload: backend :8080, frontend :5173
```

Senza Docker:

```bash
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Linux: .venv/bin/pip
.venv/Scripts/python -m pytest                    # test
.venv/Scripts/python -m uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

Serve FFmpeg nel PATH. Documentazione API: http://localhost:8080/api/docs

## Documenti

- `ARCHITECTURE.md` - decisioni e struttura
- `PROVIDERS.md` - provider, licenze, rischi, cosa è verificato
- `DEPLOYMENT.md` - installazione, aggiornamento, backup/restore, VPS
- `IMPLEMENTATION_PLAN.md` - stato di avanzamento e cose mancanti

## Sicurezza

L'app non ha login: di default ascolta solo su `127.0.0.1`. Su un VPS mettila dietro un reverse proxy con autenticazione (vedi `DEPLOYMENT.md`). I file caricati sono validati (artwork: formato e dimensioni reali), l'accesso ai file è limitato alla cartella media, e le chiavi API (se usate) non vengono scritte nei log.
