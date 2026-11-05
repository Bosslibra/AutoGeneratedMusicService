# Piano di implementazione e stato

Aggiornato: 2026-11-05. Legenda: ✅ fatto e testato · ⚠️ fatto ma non verificato in reale · ⬜ non fatto.

## MVP

| Funzione | Stato | Note |
|---|---|---|
| Gestione artisti + preset riutilizzabili | ✅ | Test API |
| Interfaccia `MusicGenerationProvider` + registro | ✅ | |
| Provider DEMO | ✅ | Solo prova |
| Provider ACE-Step | ⚠️ | Scritto sulla doc ufficiale, mai eseguito: serve la GPU |
| Batch: pausa, ripresa, annulla, retry, backoff, idempotenza, recupero dopo crash | ✅ | Test automatici + prova con worker reale |
| Elaborazione audio (probe, loudness, picco, clipping, silenzio, stereo, click, fade, master) | ✅ | Test su segnali sintetici |
| QC con soglie configurabili e report per brano | ✅ | |
| Duplicati / similarità | ⚠️ | Funziona su segnali sintetici; soglie da calibrare con musica vera |
| Metadati (titoli, descrizioni, ordine suggerito) | ✅ | Da template, senza LLM |
| Revisione con tasti ← → e annulla | ✅ | Interfaccia compilata, non provata in browser durante lo sviluppo |
| Artwork: upload e validazione dimensioni/formato | ✅ | |
| Release automatiche, ordine, validazione | ✅ | |
| Export ZIP per distributore | ✅ | Struttura generica; non confrontata con i requisiti di un distributore reale |
| Pacchetto YouTube (video per brano + video release + testi) | ✅ | Upload manuale. Testato: durata, tracce audio/video, capitoli. Non provato su YouTube; i video lunghi (es. 1 ora) non sono stati misurati |
| Costi | ✅ | Generazione sempre 0; costo distributore inserito a mano |
| Docker (immagine unica, compose prod e dev, healthcheck, restart) | ⚠️ | I file compose sono validi, ma **l'immagine non è stata costruita con successo**: nella macchina di sviluppo `pip install` dentro Docker fallisce con `CERTIFICATE_VERIFY_FAILED` (probabile proxy aziendale che intercetta TLS). L'app invece è stata avviata e provata fuori da Docker. Da riprovare su una rete senza proxy, oppure aggiungendo il certificato aziendale all'immagine. |
| Backup/ripristino | ✅ | Script in `scripts/`; ripristino non provato in reale |
| Test unitari + integrazione | ✅ | 15 test backend |

## Non fatto (deciso di tagliare, si può aggiungere)
- ⬜ Import CSV di streaming/royalty e grafici (nessuna API ufficiale; non si mostrano cifre inventate).
- ⬜ Scheduling automatico (es. batch settimanale) ed email. Le notifiche sono solo il badge nella dashboard.
- ⬜ Confronto affiancato di due brani (si ascolta un brano alla volta).
- ⬜ Login. L'app è pensata per uso locale/localhost.
- ⬜ shadcn/ui: interfaccia in Tailwind semplice, senza libreria di componenti.
- ⬜ Calibrazione soglie di similarità e QC su musica reale.

## Prossimi passi (con la GPU)
1. Installare ACE-Step, avviare l'API server, impostare `AGMS_DEFAULT_PROVIDER=acestep`.
2. Generare 1-2 brani: misurare tempo/VRAM, verificare il formato delle risposte, ascoltare la qualità.
3. Se troppo lento o scadente: Piano B in `PROVIDERS.md`.
4. Un batch piccolo (5 brani) fino all'export; calibrare le soglie QC.
5. Leggere i termini di un distributore con piano gratuito e adattare il pacchetto se serve.
