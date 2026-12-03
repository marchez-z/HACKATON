# Chrono-Lens

> Scatti una foto a un monumento di Roma, scegli un'epoca, vedi com'era **dalla stessa angolazione** e leggi cosa è cambiato.

| Oggi | Roma imperiale (ricostruzione AI) |
|---|---|
| ![Pantheon oggi](cache/pantheon_imperiale_oggi.jpg) | ![Pantheon in età imperiale](cache/pantheon_imperiale.jpg) |

*Stessa foto, stessa prospettiva: la ricostruzione segue la geometria della foto originale. Crediti delle foto in [`cache/CREDITI.md`](cache/CREDITI.md).*

## Il problema

Davanti a un monumento di Roma è difficile immaginare com'era secoli fa. Le ricostruzioni 3D esistenti sono costose, statiche e limitate a pochi punti di vista fissi. Chrono-Lens funziona **da qualsiasi angolazione**, con un telefono.

**Per chi:** turisti, studenti, guide turistiche, scuole.

## Come funziona

```
📱 foto + epoca
   │
   ▼
🧠 Claude (visione) ── riconosce il monumento tra quelli schedati
   │                   scrive la spiegazione usando SOLO schede storiche verificate
   │                   scrive la descrizione visiva dell'epoca per il generatore
   ▼
🎨 FLUX.1 Depth ────── estrae la mappa di profondità della foto e ridisegna la scena
   │                   nell'epoca scelta: la prospettiva resta identica, senza modelli 3D
   ▼
↔️ slider prima/dopo + "cosa è cambiato" + racconto storico
```

- **Riconoscimento affidabile:** Claude risponde con un output strutturato (Pydantic) e l'id del monumento è vincolato alla lista delle schede, oppure `"sconosciuto"`. Non può inventare un luogo.
- **Niente date inventate:** cambiamenti e spiegazione si basano solo su [`schede.json`](schede.json).
- **Demo robusta:** le ricostruzioni migliori sono salvate in [`cache/`](cache) a coppie con la stessa inquadratura; se il generatore è lento o non risponde, l'app usa quelle.

## Risultati

| Test | Risultato |
|---|---|
| Riconoscimento su 15 foto Wikimedia Commons (3 per monumento, [`foto_test/`](foto_test)) | **15/15 corrette** |
| Riconoscimento su 18 foto con casi difficili e 2 palazzi non romani | **18/18 corrette**, palazzi scartati come "sconosciuto" |
| Tempo di analisi di Claude | **~4,5 s** in media |
| Tempo di generazione dell'immagine (Hugging Face, gratuito) | ~15–25 s |

Il test si ripete con `python brain.py foto_test medioevo`.

**Copertura:** 5 monumenti (Colosseo, Pantheon, Piazza Navona, Foro Romano, Castel Sant'Angelo) × 3 epoche (Roma imperiale, Medioevo, Ottocento).

**Limite noto:** la ricostruzione segue la geometria della foto di oggi, quindi cambia materiali, persone, vegetazione e luce, ma non può togliere edifici aggiunti dopo né ricostruire parti crollate. Per questo il testo storico accompagna sempre l'immagine.

## Prossimi passi

Realtà aumentata dal vivo, GPS per il riconoscimento immediato, estensione a migliaia di monumenti tramite Wikidata, incisioni di Piranesi come riferimento di stile, percorsi per guide e scuole.

## Tecnologie

Claude Sonnet 5.5 (visione + output strutturato) · FLUX.1-Depth-dev su Hugging Face Spaces (`gradio_client`) · Python · Streamlit · streamlit-image-comparison · Pillow · Pydantic

---

## Avvio rapido

Serve Python 3.11 o superiore.

**Mac / Linux**
```bash
python3 -m venv .venv && source .venv/bin/activate   # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
cp .env.example .env        # poi inserisci le chiavi in .env
streamlit run app.py
```

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # poi inserisci le chiavi in .env
streamlit run app.py
```

**Chiavi** (in `.env`, che è in `.gitignore` e non va mai sul repository):
- **Claude:** con la chiave dell'hackathon (`hk_...`) compilate `ANTHROPIC_AUTH_TOKEN` e `ANTHROPIC_BASE_URL`. Con una chiave Anthropic personale (`sk-ant-...`) usate solo `ANTHROPIC_API_KEY`. I dettagli sono in [`.env.example`](.env.example).
- **Immagini:** `HF_TOKEN`, token gratuito di Hugging Face.

Dal telefono: il pulsante "Scatta o carica una foto" apre la fotocamera nativa e funziona anche in HTTP. Per la fotocamera del browser serve HTTPS:

```bash
cloudflared tunnel --url http://localhost:8501
```

## Struttura del codice

| File | Cosa fa |
|---|---|
| `brain.py` | `analizza(foto, epoca) -> dict`: Claude riconosce il luogo e restituisce il contratto JSON. `python brain.py <cartella>` testa il riconoscimento su tutte le foto |
| `images.py` | `genera(foto, prompt) -> immagine`: FLUX.1 Depth gratis via `gradio_client` (Hugging Face Spaces, con uno Space di riserva); `ridimensiona()` con Pillow |
| `app.py` | Streamlit: foto, epoca, slider prima/dopo, spiegazione |
| `schede.json` | 5 monumenti × 3 epoche: i fatti storici che Claude può usare |
| `cache/` | ricostruzioni salvate per la demo, con [crediti](cache/CREDITI.md) |
| `genera_cache.py` | genera le coppie per la cache da riga di comando |
| `colab/` | notebook alternativo con GPU di Colab e prompt negativo |
| `foto_test/` | foto di prova da Wikimedia Commons, con [fonti e licenze](foto_test/FONTI.md) |
| `docs/PIANO.md` | piano del progetto (ruoli, timeline, pitch) |

## Contratto JSON

Restituito da `brain.analizza()`:

```json
{
  "monumento_id": "pantheon",
  "luogo": "Pantheon",
  "riconosciuto": true,
  "epoca": "medioevo",
  "prompt_immagine": "Medieval Rome, 13th century, Pantheon portico: weathered grey granite columns, ...",
  "cambiamenti": ["Le tegole in bronzo dorato sono state rimosse nel 663"],
  "spiegazione": "Nel XIII secolo il Pantheon era..."
}
```

`monumento_id` è sempre uno degli id di `schede.json` (oppure `"sconosciuto"`): si usa quello, non `luogo`, per cercare file e schede.

## Cache delle immagini

Si salva una **coppia** con la stessa inquadratura:

- `cache/<id_monumento>_<id_epoca>_oggi.jpg`: la foto di oggi
- `cache/<id_monumento>_<id_epoca>.jpg`: la ricostruzione storica

Se la coppia esiste, l'app mostra quella invece di generare, così la demo funziona anche se il servizio di immagini è lento o non risponde. Dopo una buona generazione, il pulsante "Salva in cache per la demo" crea la coppia (poi va fatto commit di `cache/`).

## Note tecniche

- Il proxy dell'hackathon rifiuta richieste oltre ~64 KB (errore 413): `brain.py` riduce automaticamente la foto inviata a Claude (~512 px, bastano per riconoscere il monumento), mentre generatore e app usano la foto a piena risoluzione.
- FLUX non ha prompt negativo: le descrizioni sono scritte in positivo (materiali, abiti, mezzi, luce) e le iscrizioni autentiche vengono riportate col testo esatto.
