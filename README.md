# Chrono-Lens

> Scatti una foto a un monumento di Roma, scegli un'epoca, vedi com'era **dalla stessa angolazione** e leggi cosa è cambiato.

Il piano completo (MVP, ruoli, timeline, pitch) è in [`docs/PIANO.md`](docs/PIANO.md).

## Avvio rapido

```bash
python3 -m venv .venv && source .venv/bin/activate   # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
cp .env.example .env        # poi inserisci le chiavi in .env
streamlit run app.py
```

Serve Python 3.11 o superiore. Per usare la fotocamera dal telefono serve HTTPS:

```bash
cloudflared tunnel --url http://localhost:8501
```

## Struttura: un file per persona

| File | Ruolo | Cosa fa |
|---|---|---|
| `brain.py` | **A** - Cervello | `analizza(foto, epoca) -> dict`: Claude riconosce il luogo e restituisce il contratto JSON |
| `images.py` | **B** - Immagini | `genera(foto, prompt) -> immagine`: ControlNet via fal.ai o Replicate; `ridimensiona()` con Pillow |
| `app.py` | **C** - App | Streamlit: fotocamera, epoca, slider prima/dopo, spiegazione. Solo C lo modifica |
| `schede.json`, `cache/` | **D** - Contenuti | 5 monumenti x 3 epoche e i risultati migliori salvati per la demo |

Ognuno modifica solo il proprio file, così non ci sono conflitti di merge.

## Contratto JSON

Restituito da `brain.analizza()`; tutti lavorano contro questo formato:

```json
{
  "luogo": "Pantheon",
  "riconosciuto": true,
  "epoca": "medioevo",
  "prompt_immagine": "medieval church Santa Maria ad Martyres, market stalls, ...",
  "cambiamenti": ["Le tegole in bronzo dorato sono state rimosse nel 663"],
  "spiegazione": "Nel XIII secolo il Pantheon era..."
}
```

## Cache delle immagini

Le immagini pronte vanno in `cache/<id_monumento>_<id_epoca>.jpg` (es. `cache/pantheon_medioevo.jpg`, gli id sono in `schede.json`). L'app le usa al posto di generarle, così la demo funziona anche se il servizio di immagini è lento o non risponde.

## Chiavi

Le chiavi stanno in `.env`, che è in `.gitignore`: **non vanno mai sul repository**. `.env.example` mostra quali servono.
