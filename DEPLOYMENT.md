# Deployment

Un solo servizio Docker Compose (`app`), nessuna GPU nel container, nessun servizio esterno.

## Installazione

**Windows (Docker Desktop) o Linux (Docker Engine + compose plugin):**

```bash
git clone <repo> agms && cd agms
cp .env.example .env
docker compose up -d --build
```

- Interfaccia e API: http://localhost:8080 (solo localhost; cambia la porta con `AGMS_PORT`).
- Stato: `docker compose ps` mostra `healthy` quando `/api/health` risponde.
- Log (JSON, una riga per evento): `docker compose logs -f app`.
- Linux: se `./data` non è del tuo utente imposta `AGMS_UID`/`AGMS_GID` in `.env` (`id -u`, `id -g`).

### Se il build fallisce con `CERTIFICATE_VERIFY_FAILED`
Una rete aziendale con proxy che intercetta TLS blocca `pip`/`npm` dentro il build. Soluzioni sicure: costruire da una rete senza proxy, oppure copiare il certificato radice aziendale nell'immagine e registrarlo (`update-ca-certificates`) prima di `pip install`. Non disattivare la verifica dei certificati.

## Dati e struttura delle cartelle

Tutto sta in `./data` (montata su `/data`), quindi un rebuild o un `docker compose down` non perde nulla:

```
data/db/agms.sqlite3                                   database (WAL)
data/media/artists/<artista>-<id>/batches/<b>/tracks/<t>/original.wav   audio originale, mai modificato
                                                    .../master.flac     versione masterizzata
data/media/artists/<artista>-<id>/releases/<r>/artwork.png
                                                    .../export/<Artista - Titolo>.zip
```

Il database contiene solo percorsi relativi, non audio.

## Aggiornamento

```bash
git pull
docker compose up -d --build
```

Le migrazioni del database (Alembic) vengono applicate da sole all'avvio. Fai un backup prima di aggiornare.

## Backup e ripristino

Backup (ferma l'app per qualche secondo, copia `data/`):

```bash
./scripts/backup.sh                         # Linux/macOS  -> backups/agms-<data>.tar.gz
.\scripts\backup.ps1                        # Windows      -> backups\agms-<data>.zip
```

Ripristino (la cartella `data` attuale viene rinominata, non cancellata):

```bash
./scripts/restore.sh backups/agms-XXXX.tar.gz
.\scripts\restore.ps1 backups\agms-XXXX.zip
```

Consiglio: copia la cartella `backups/` su un disco esterno o cloud personale. Gli audio originali sono la parte che pesa di più; i master e gli export si possono rigenerare dagli originali (Revisione → Riprocessa).

## Generazione: dove gira

Il container non contiene il modello. ACE-Step gira **sul PC con GPU** come processo normale (non in Docker, evita la configurazione GPU di Docker Desktop) e l'app lo raggiunge via `AGMS_ACESTEP_URL`:

- app e ACE-Step sulla stessa macchina Windows: `http://host.docker.internal:8001` (default).
- app su un VPS e GPU a casa: serve una rete privata (es. Tailscale, gratuito per uso personale) e `AGMS_ACESTEP_URL=http://<ip-tailscale>:8001`. Non esporre ACE-Step su Internet senza `--api-key`.

Un VPS senza GPU può ospitare l'interfaccia, ma non generare.

## VPS: note

- Il compose pubblica la porta solo su `127.0.0.1`. Per usarla da fuori metti davanti un reverse proxy con HTTPS e autenticazione (Caddy con `basicauth`, Nginx, Cloudflare Access) e proxy verso `127.0.0.1:8080`.
- Requisiti modesti: 1 vCPU / 2 GB RAM bastano per l'app; l'analisi audio è CPU e dura pochi secondi a brano. Spazio: circa 40-60 MB per brano (originale + master).
- Riavvio automatico: `restart: unless-stopped` già impostato.
