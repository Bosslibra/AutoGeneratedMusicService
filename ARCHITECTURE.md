# Architettura

Principio: il sistema più piccolo che funziona. Un processo, un database file, una cartella di dati.

## Componenti

```
Browser ──► FastAPI (/api + frontend statico) ──► SQLite (data/db)
                 │                                   ▲
                 └─ Worker (thread nello stesso processo) ── legge la tabella `tracks` come coda
                         │
                         ├─ MusicGenerationProvider ──► ACE-Step (server locale) | DEMO
                         └─ audio.py (ffmpeg, pyloudnorm, librosa) ──► data/media
```

| Scelta | Motivo |
|---|---|
| **Coda = tabella `tracks`** | Lo stato del brano è la coda: persistente, ripristinabile, nessuna infrastruttura. Al riavvio i brani a metà tornano in coda. |
| **Worker = thread** | Un solo container. Concorrenza configurabile (`AGMS_WORKER_CONCURRENCY`, default 1 per una sola GPU). |
| **Stadi idempotenti** | Se l'audio originale esiste, la generazione viene saltata: un riavvio o un "riprocessa" non rigenera mai. |
| **SQLite (WAL) + SQLAlchemy + Alembic** | Nessun server di database. Il codice usa solo SQLAlchemy standard, quindi PostgreSQL resta possibile. |
| **Frontend servito dall'API** | Niente nginx né secondo container. |
| **Nessun login** | Uso locale, porta legata a localhost. Su un VPS va messo dietro un reverse proxy con auth. |

## Flusso di un brano

`queued → generating → generated → processing → awaiting_review → approved | rejected` (oppure `failed`)

1. **generate**: il provider scrive `original.*` (parametri e prompt esatti salvati nel brano).
2. **process**: ffprobe (formato, sample rate, bit depth), decodifica a 44.1 kHz stereo, metriche (LUFS, picco, clipping, silenzio, stereo, click, DC), impronta di similarità.
3. **QC**: soglie configurabili. Se fallisce → `rejected` automatico (mai pubblicabile, visibile nella sezione "bocciati" con il motivo).
4. **master** (solo se QC ok): gain verso il target LUFS del profilo, limitato a ±9 dB e al picco -1 dBFS, più fade; nessun limiter né compressore (dinamica preservata). Deterministico. L'originale non viene toccato.
5. **metadati**: titolo e descrizione da template (`MetadataGenerationProvider`), titoli unici per artista.
6. **revisione umana** → approvazione → il brano entra nella release bozza dell'artista.

Ogni passo è scritto nello storico del brano (`history`) e nel report QC.

## Release ed export

- Una release bozza per artista, creata alla prima approvazione. Tipo derivato dal numero di brani (1 singolo, 2-6 EP, 7+ album).
- Validazione prima dell'export: titoli, master presenti, artwork JPG/PNG letto davvero con Pillow: ritaglio automatico al centro in quadrato, minimo 1000 px, ingrandito a 3000x3000 nel pacchetto se più piccolo, dichiarazione AI.
- ZIP: `audio/NN - Titolo.wav` (16 bit/44.1 kHz), `artwork/cover.*`, `metadata/tracks.csv`, `metadata/release.json`, `tracklist.txt`, `RELEASE_INFO.md` (include checklist). Il file ZIP viene verificato dopo la scrittura.

## Pacchetto YouTube

`youtube.py`: un frame 1920x1080 (artwork quadrato centrato su nero) più l'audio master, codificato con ffmpeg su CPU (`libx264 -tune stillimage`, 2 fps, AAC 192k). Un video per brano e uno per l'intera release (master uniti con `acrossfade` di 2 s; i capitoli nella descrizione tengono conto della sovrapposizione). Nessuna API di YouTube. La durata è imposta con `-t`: con un'immagine in loop `-shortest` da solo allungava il video di circa 20 s.

## Estensibilità

- Nuovo generatore: una classe che implementa `MusicGenerationProvider` (`check`, `generate`) e `register()` in `providers/__init__.py`.
- Nuovo metodo di metadati (es. LLM locale): implementa `MetadataGenerationProvider`.

## Cosa è stato volutamente lasciato fuori

Scheduling automatico, notifiche email, grafici/analytics, confronto affiancato dei brani, login multiutente. Vedi `IMPLEMENTATION_PLAN.md`.
