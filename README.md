# Chrono-Lens

> Scatti una foto a un monumento di Roma, scegli un'epoca, vedi com'era **dalla stessa angolazione** e leggi cosa è cambiato.

Il piano completo (MVP, ruoli, timeline, pitch) è in [`docs/PIANO.md`](docs/PIANO.md).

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

Dal telefono: il pulsante "Scatta o carica una foto" apre la fotocamera nativa e funziona anche in HTTP. Per la fotocamera del browser serve HTTPS:

```bash
cloudflared tunnel --url http://localhost:8501
```

## Struttura: un file per persona

| File | Ruolo | Cosa fa |
|---|---|---|
| `brain.py` | **A** - Cervello | `analizza(foto, epoca) -> dict`: Claude riconosce il luogo e restituisce il contratto JSON |
| `images.py` | **B** - Immagini | `genera(foto, prompt) -> immagine`: ControlNet gratis via `gradio_client` (Hugging Face Spaces o Colab); `ridimensiona()` con Pillow |
| `app.py` | **C** - App | Streamlit: fotocamera, epoca, slider prima/dopo, spiegazione. Solo C lo modifica |
| `schede.json`, `cache/` | **D** - Contenuti | 5 monumenti x 3 epoche e i risultati migliori salvati per la demo |

Ognuno modifica solo il proprio file, così non ci sono conflitti di merge.

## Contratto JSON

Restituito da `brain.analizza()`; tutti lavorano contro questo formato:

```json
{
  "monumento_id": "pantheon",
  "luogo": "Pantheon",
  "riconosciuto": true,
  "epoca": "medioevo",
  "prompt_immagine": "medieval church Santa Maria ad Martyres, market stalls, ...",
  "cambiamenti": ["Le tegole in bronzo dorato sono state rimosse nel 663"],
  "spiegazione": "Nel XIII secolo il Pantheon era..."
}
```

## Cache delle immagini

`monumento_id` è sempre uno degli id di `schede.json` (oppure `"sconosciuto"`): usate quello, non `luogo`, per cercare file e schede.

Per la cache si salva una **coppia** con la stessa inquadratura (gli id sono in `schede.json`):

- `cache/<id_monumento>_<id_epoca>_oggi.jpg` – la foto di oggi
- `cache/<id_monumento>_<id_epoca>.jpg` – la ricostruzione storica

Esempio: `cache/pantheon_medioevo_oggi.jpg` + `cache/pantheon_medioevo.jpg`. Se la coppia esiste, l'app mostra quella al posto di generare, così la demo funziona anche se il servizio di immagini è lento o non risponde. Dopo una buona generazione, il pulsante "Salva in cache per la demo" crea la coppia: poi fate commit di `cache/`.

## Chiavi

Le chiavi stanno in `.env`, che è in `.gitignore`: **non vanno mai sul repository**. `.env.example` mostra quali servono.
