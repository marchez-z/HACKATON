# Chrono-Lens – Piano di progetto (hackathon 2h30)

> Scatti una foto a un monumento di Roma, scegli un'epoca, vedi com'era **dalla stessa angolazione** e leggi cosa è cambiato.

---

## 1. Problema, target, soluzione

**Problema:** in una città storica è difficile immaginare com'erano piazze, rovine ed edifici nei secoli passati. Le ricostruzioni 3D tradizionali sono costose, statiche e limitate a pochi punti fissi.

**Target:** turisti, studenti, guide turistiche, sovrintendenze archeologiche.

**Soluzione:** l'utente fotografa un monumento da qualsiasi angolazione e sceglie un'epoca. L'AI:
1. riconosce il luogo (Claude Vision);
2. genera la versione storica **mantenendo la prospettiva della foto** (Diffusion + ControlNet);
3. spiega le trasformazioni architettoniche, basandosi su schede storiche verificate.

### L'idea chiave
Non serve ricostruire la posa della camera né modelli 3D: **ControlNet (depth/canny) condiziona la generazione sulla geometria della foto stessa**, quindi la prospettiva è corretta "gratis".

---

## 2. MVP (cosa mostriamo in demo)

1. Pagina web da telefono → scatta foto
2. Scegli epoca: **Roma imperiale / Medioevo / Ottocento**
3. Claude riconosce il luogo e restituisce un JSON (prompt + cambiamenti + spiegazione)
4. ControlNet genera l'immagine storica
5. Slider **prima/dopo** + testo "cosa è cambiato"

**Fuori scope (va nel pitch come roadmap):** AR live, GPS, database storici reali, login, app nativa.

---

## 3. Budget e servizi

- **50 $ Claude API** → per l'analisi bastano e avanzano (~1–5 cent a chiamata).
- **Claude NON genera immagini.** Per le immagini, in ordine di preferenza:
  1. **fal.ai o Replicate** con 3–5 $ di credito → ControlNet vero, 10–20 s a immagine. *Scelta consigliata.*
  2. **GPU NVIDIA locale (≥8 GB)** con `diffusers` → gratis ma 20–30 min di setup.
  3. **Hugging Face Spaces** via `gradio_client` → gratis ma con code e instabile.
  4. Text-to-image gratuito (es. Pollinations) → perde la prospettiva, solo ultima spiaggia.

**Fallback garantito:** 3–5 coppie "foto oggi / ricostruzione" preparate a mano (incisioni di Piranesi, ricostruzioni esistenti con fonte). Claude riconosce e spiega dal vivo, l'immagine viene dalla cache.

---

## 4. Stack

| Layer | Scelta |
|---|---|
| Linguaggio | Python 3.11+ |
| UI | **Streamlit** + `streamlit-image-comparison` |
| Cervello | SDK `anthropic`, modello **`claude-sonnet-5-5`** (fallback: `claude-haiku-5-5` se lento) |
| Immagini | `fal-client` o `replicate` (ControlNet depth/canny) |
| Dati | `schede.json` + cartella `cache/` (niente DB) |
| Utility | `Pillow` (ridimensiona foto), `python-dotenv` |
| Repo | GitHub, un file per persona |

**Niente** FastAPI, React, database, Docker, login: in 2h30 sono solo punti di rottura.

### Struttura repo
```
chrono-lens/
├── app.py           # C – UI, incolla tutto
├── brain.py         # A – analizza(foto, epoca) -> dict
├── images.py        # B – genera(foto, prompt) -> immagine
├── schede.json      # D – 5 monumenti × 3 epoche
├── cache/           # D – risultati buoni salvati per la demo
├── requirements.txt
├── .env             # ANTHROPIC_API_KEY, FAL_KEY  (MAI su git)
└── .gitignore
```

### requirements.txt
```
streamlit
streamlit-image-comparison
anthropic
fal-client        # oppure: replicate
pillow
python-dotenv
```

### Flusso dati
```
foto (telefono)
  → app.py
  → brain.analizza(foto, epoca)    # Claude: luogo + prompt + spiegazione
  → images.genera(foto, prompt)    # ControlNet: stessa prospettiva, epoca diversa
  → slider prima/dopo + spiegazione
  (errore o troppo lento → cache/)
```

### ⚠️ Fotocamera da telefono = serve HTTPS
`st.camera_input` sul telefono funziona **solo in HTTPS**. Soluzioni:
1. **Tunnel cloudflared** (gratis, no account):
   ```bash
   cloudflared tunnel --url http://localhost:8501
   ```
   → apri l'URL `https://...` sul telefono.
2. **Streamlit Community Cloud** (deploy da GitHub, chiavi nei "Secrets").
3. Ripiego: `st.file_uploader` funziona anche in HTTP e sul telefono offre "Scatta foto".

**Da testare nei primi 15 minuti, non alla fine.**

---

## 5. Contratto JSON (da fissare nei primi 10 minuti)

Tutti lavorano in parallelo contro questo formato:

```json
{
  "luogo": "Pantheon",
  "riconosciuto": true,
  "epoca": "medioevo",
  "prompt_immagine": "medieval church Santa Maria ad Martyres, market stalls, houses leaning against the portico, ...",
  "cambiamenti": [
    "Le tegole in bronzo dorato sono state rimosse nel 663",
    "Il tempio è diventato una chiesa"
  ],
  "spiegazione": "Nel XIII secolo il Pantheon era..."
}
```

- **C** costruisce la UI subito con JSON e immagine finti.
- **A** e **B** sostituiscono i mock quando sono pronti.
- **D** consegna `schede.json`, che A inserisce nel prompt di Claude.

---

## 6. Team: 4 ruoli

| Persona | Ruolo | Consegna |
|---|---|---|
| **A – Cervello** | `brain.py`: prompt Claude con foto + scheda → JSON | JSON stabile su 3 foto |
| **B – Immagini** | `images.py`: ControlNet via fal/Replicate (o GPU/HF) | immagine generata + piano B funzionante |
| **C – App** | `app.py`: Streamlit, fotocamera, epoca, slider, spiegazione; collega A e B | app aperta dal telefono |
| **D – Contenuti & pitch** | schede storiche con fonti, foto test, cache risultati, slide e script demo | `schede.json` + pitch |

**Chi va dove:**
- A → chi ha già usato un'API LLM / è bravo coi prompt
- B → il più forte in Python o chi ha la GPU
- C → chi sa fare UI (anche solo Streamlit)
- D → chi parla meglio in pubblico / conosce la storia di Roma

---

## 7. Timeline (150 minuti)

| Tempo | A | B | C | D |
|---|---|---|---|---|
| 0–15 | *Tutti:* monumenti, contratto JSON, chiavi API, repo, test tunnel HTTPS | | | |
| 15–30 | prompt Claude, primo test | **test decisivo:** foto → immagine ControlNet | scheletro app con mock | scheda monumento 1, foto test |
| 30–60 | JSON stabile su 3 foto | tuning prompt di stile per epoca | slider, spinner, layout mobile | schede 2–5 |
| **60** | **Checkpoint: A+B+C collegati, flusso end-to-end funziona** | | | |
| 60–100 | spiegazioni migliori, caso "non riconosciuto" | geometria stabile, prova depth vs canny | rifinitura, galleria cache | slide, script, raccolta risultati migliori |
| **100** | **Feature freeze** | | | |
| 100–125 | *Tutti:* test con foto reali, salvare in cache i risultati buoni | | | |
| 125–150 | *Tutti:* prova demo ×2, piano B offline pronto | | | D guida il pitch |

### Regole d'ingaggio
- **Minuto 20:** B non ha un'immagine → passa subito al servizio successivo.
- **Minuto 45:** nessun generatore funziona → D attiva il fallback curato.
- **Solo C tocca `app.py`.** A e B consegnano funzioni, non toccano la UI.
- **Ognuno modifica solo il proprio file** → zero conflitti git.
- **Un solo canale** (WhatsApp/Discord) per chiavi, JSON, checkpoint.
- **Minuto 100: feature freeze.** Dopo si correggono solo cose rotte.

---

## 8. Contenuti: Roma

### Le 3 epoche (fisse per tutti i monumenti)
- **Roma imperiale** (circa II secolo d.C.)
- **Medioevo** (circa XIII secolo)
- **Ottocento** (circa 1850, prima dell'Unità)

### I 5 monumenti

| Monumento | Roma imperiale | Medioevo | Ottocento |
|---|---|---|---|
| **Colosseo** | intatto, statue negli archi, velario, travertino integro | fortezza dei Frangipane; crollo del lato sud col terremoto del 1349; usato come cava | vegetazione selvaggia; speroni di Stern (1807) e Valadier (anni '20) |
| **Pantheon** | tegole in bronzo dorato; piazza più bassa con scalinata davanti al portico | chiesa di S. Maria ad Martyres; tegole in bronzo rimosse nel 663; mercato e case addossate | ancora i due campanili seicenteschi ("orecchie d'asino", attribuiti a Bernini), rimossi nel 1883 |
| **Piazza Navona** | Stadio di Domiziano: gradinate e pista per gare atletiche | case costruite sopra le gradinate, la piazza segue la forma dello stadio | barocca, fontane del Bernini; "lago" d'agosto (piazza allagata, fino al 1866) |
| **Foro Romano** | templi, basiliche, archi integri, pavimento in marmo | "Campo Vaccino": pascolo per le mucche, rovine semisepolte | prime campagne di scavo, colonne che emergono dal terreno |
| **Castel Sant'Angelo** | Mausoleo di Adriano: rivestimento in marmo, giardino in cima, quadriga in bronzo | fortezza papale, Passetto di Borgo (1277) | prigione e caserma, angelo in bronzo in cima |

**Per la demo live:** Pantheon e Piazza Navona (prima/dopo spettacolare, storia raccontabile in 20 secondi). Il Colosseo è quello che tutti si aspettano: tenetelo, ma non come primo esempio.

> ⚠️ Fatti scritti a memoria: **D deve verificare date e dettagli** (663, 1349, 1883, 1866, Stern/Valadier) prima di metterli sulle slide.

### Fonti
- **Piranesi, *Vedute di Roma*** (1700) – incisioni di pubblico dominio, ottime per il fallback "Ottocento" e da citare nel pitch.
- **Plastico di Roma imperiale di Gismondi** (Museo della Civiltà Romana) – riferimento per l'epoca imperiale.
- **Wikimedia Commons** – foto attuali con licenza libera, se non siete fisicamente davanti ai monumenti.
- **Wikidata** – da citare come strada per scalare oltre i 5 monumenti.

---

## 9. Rischi e mitigazioni

| Rischio | Mitigazione |
|---|---|
| Latenza generazione (10–30 s) | in demo risultati pre-cachati, uno solo generato live |
| Wi-Fi o API giù in demo | galleria offline in `cache/` |
| Allucinazioni storiche | schede curate da D iniettate nel prompt; disclaimer "ricostruzione plausibile" |
| Fotocamera non va sul telefono | tunnel HTTPS testato al minuto 15; ripiego `file_uploader` |
| Nessun generatore funziona | fallback curato (Piranesi + ricostruzioni con fonte) dal minuto 45 |
| Chiavi API leakate | `.env` in `.gitignore`, mai chiavi nel codice |

---

## 10. Pitch

**One-liner:**
> "Roma ha 2.800 anni di strati sovrapposti. Chrono-Lens li rende visibili da qualsiasi angolazione, con un telefono."

**Struttura (3 minuti):**
1. Problema (20 s) – "Sei davanti al Pantheon: com'era nel Medioevo?"
2. Demo live (90 s) – foto → epoca → slider → spiegazione
3. Come funziona (30 s) – Claude riconosce, ControlNet mantiene la prospettiva, schede verificate garantiscono l'accuratezza
4. Roadmap (30 s) – AR live, GPS, integrazione con archivi delle sovrintendenze e Wikidata, tour per guide e scuole
5. Chiusura (10 s) – one-liner

---

## 11. Checklist pre-hackathon (se avete 10 minuti prima)

- [ ] Account e chiave Anthropic pronta (50 $ di credito)
- [ ] Account fal.ai o Replicate + 5 $ (consigliato)
- [ ] Python 3.11+ installato su tutti i portatili
- [ ] `cloudflared` scaricato su almeno un portatile
- [ ] Repo GitHub creato, tutti aggiunti come collaboratori
- [ ] Qualcuno ha una GPU NVIDIA? (piano B immagini)
- [ ] 2–3 foto per monumento scaricate da Wikimedia Commons
