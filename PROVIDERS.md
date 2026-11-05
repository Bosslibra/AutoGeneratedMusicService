# Provider di generazione musicale

Requisito del progetto: **costo zero**, quindi nessuna API a pagamento. Ricerca fatta a novembre 2026 su fonti web in gran parte secondarie (blog): **prima di un uso commerciale vanno riletti i termini ufficiali**.

## In uso

### ACE-Step 1.5 - locale, gratuito (provider `acestep`)
- **Licenza**: MIT secondo la model card; uso commerciale dichiarato. Da riconfermare sul repository ufficiale prima di pubblicare.
- **API**: server REST locale `python -m acestep.api_server` (porta 8001): `POST /release_task` → `POST /query_result` → `GET /v1/audio`. Durata 10-600 s. Nessun campo per negative prompt; gli strumentali si ottengono con `lyrics: "[Instrumental]"`.
- **Hardware**: le fonti riportano da <4 a ~10 GB di VRAM, senza dati ufficiali. La GTX 1070 (8 GB, architettura Pascal senza bf16) è al limite: **tempi e qualità sono sconosciuti**.
- **Stato implementazione**: `providers/acestep.py` è scritto sulla documentazione ufficiale dell'API ma **mai eseguito contro un server reale** (`verified = False`). L'app lo mostra come "non ancora verificato".
- **Da fare con la GPU**: installare ACE-Step, generare 1-2 brani da 2 minuti, annotare tempo/VRAM, controllare che i campi di risposta (`file`, `status`, formato di `result`) coincidano con il codice, ascoltare la qualità.

### DEMO (provider `demo`)
Pad sintetico di prova (max 40 s). Serve solo a provare la pipeline; è etichettato "DEMO" in interfaccia. Disattivabile con `AGMS_DEMO_PROVIDER_ENABLED=false`.

## Esclusi

| Provider | Motivo |
|---|---|
| Suno | Nessuna API ufficiale pubblica. Le API non ufficiali violano i termini. |
| Udio | Nessuna API. Download disabilitati durante il passaggio a una piattaforma con licenza. |
| MusicGen / AudioCraft | Pesi con licenza CC-BY-NC (non commerciale) e richiedono GPU. |
| Stable Audio 2.5 API, Eleven Music API | Ufficiali e con licenza commerciale, ma a pagamento (prezzi contrastanti nelle fonti). Possibili come provider futuri se il progetto fruttasse. |
| Stable Audio Open | Licenza da verificare (fonti discordanti), modello orientato a clip brevi. |

## Piano B se la GTX 1070 non basta
1. Generare di notte con durata/qualità ridotte (costo zero, solo tempo).
2. Un modello più piccolo (es. Stable Audio Open Small), se la licenza lo permette.
3. Musica procedurale (MIDI generato con regole + soundfont gratuiti): nessun dubbio di licenza, meno "AI".
Solo il provider cambia; il resto dell'app resta invariato.

## Rischi di piattaforma (non tecnici)
- Deezer rileva e declassa i contenuti AI; TIDAL (da giugno 2026) blocca i royalty per tracce interamente AI rilevate; Bandcamp le vieta; Spotify introduce la disclosure AI e filtra lo spam (fonti secondarie).
- Mitigazioni nell'app: **limite settimanale** per artista (default 20), dichiarazione AI obbligatoria in ogni release/export, controllo di duplicati, approvazione umana obbligatoria.
- La licenza dell'AI non garantisce l'accettazione da parte di un distributore: controlla la sua policy sui contenuti AI prima di caricare.

## Similarità / duplicati
Impronta euristica (chroma + MFCC + contrasto spettrale, distanza → punteggio 0-1). Copie identiche ≈ 1.0. **Le soglie (0.93 avviso, 0.985 scarto) non sono calibrate su musica reale**: vanno riviste dopo i primi batch veri (`AGMS_QC_SIMILARITY_*`).
