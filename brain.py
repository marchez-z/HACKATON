"""A – Cervello: analizza(foto, epoca) -> dict secondo il contratto JSON (vedi README).

Test su una cartella di foto (punti 3 e 5):
    python brain.py foto_test            (epoca predefinita: medioevo)
    python brain.py foto_test ottocento
Nome file = risultato atteso: pantheon_1.jpg -> "pantheon", altro_palazzo.jpg -> "sconosciuto".
"""

import base64
import io
import json
import os
import sys
import time
from pathlib import Path
from typing import Literal

import anthropic
from dotenv import load_dotenv
from PIL import Image
from pydantic import BaseModel, ValidationError

# override=True: vince il .env del progetto. Serve perché alcuni ambienti (es. Claude Code)
# definiscono già CLAUDE_EFFORT e altrimenti cambierebbero in silenzio la configurazione.
load_dotenv(override=True)

# Il proxy dell'hackathon rifiuta richieste oltre ~64 KB (errore 413): la foto in base64
# deve stare sotto questo budget, insieme a istruzioni e schede. 512 px bastano per riconoscere.
MAX_FOTO_B64 = int(os.getenv("MAX_FOTO_KB", "40")) * 1024

# Se Sonnet è troppo lento: CLAUDE_MODEL=claude-haiku-5-5 nel file .env
MODELLO = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
# Riconoscere un monumento richiede poco ragionamento: "low" risponde prima di "high"
EFFORT = os.getenv("CLAUDE_EFFORT", "low")

SCHEDE = json.loads((Path(__file__).parent / "schede.json").read_text(encoding="utf-8"))
ID_MONUMENTI = tuple(m["id"] for m in SCHEDE["monumenti"]) + ("sconosciuto",)
ID_EPOCHE = tuple(e["id"] for e in SCHEDE["epoche"])
NOMI = {m["id"]: m["nome"] for m in SCHEDE["monumenti"]}

# Legge ANTHROPIC_AUTH_TOKEN e ANTHROPIC_BASE_URL (proxy dell'hackathon) dall'ambiente / .env.
# max_retries: l'SDK riprova da solo su 429 (rate limit), 5xx/529 e problemi di rete, con attesa crescente.
# timeout 20 s: una risposta normale arriva in ~5 s; nei test il proxy a volte resta appeso
# (60 s di attesa per nulla): meglio interrompere e riprovare subito.
client = anthropic.Anthropic(max_retries=3, timeout=20)


class Analisi(BaseModel):
    """Il contratto JSON condiviso da A, B e C."""
    monumento_id: Literal[ID_MONUMENTI]  # solo id di schede.json, oppure "sconosciuto"
    luogo: str
    riconosciuto: bool
    epoca: Literal[ID_EPOCHE]
    prompt_immagine: str  # in inglese, per il generatore di immagini (B)
    cambiamenti: list[str]
    spiegazione: str


ISTRUZIONI = """Sei una guida storica di Roma. Ricevi la foto di un monumento e un'epoca.
1. Riconosci il monumento tra quelli delle schede e restituisci il suo id in monumento_id.
   Se non è nessuno di questi: monumento_id="sconosciuto" e riconosciuto=false.
2. prompt_immagine: descrizione visiva IN INGLESE del luogo in quell'epoca, dalla stessa
   angolazione della foto, per un generatore di immagini con ControlNet.
   La geometria viene dalla foto: descrivi IN POSITIVO cosa c'è nella scena in quell'epoca
   (materiali e colori delle superfici, abiti delle persone, mezzi di trasporto, pavimentazione,
   vegetazione, luce). Massimo 60 parole. Non usare negazioni ("no ...", "without ..."):
   il generatore non le capisce e finirebbe per disegnare proprio quegli oggetti.
   Se nella foto c'è un'iscrizione antica autentica (es. sul fregio del Pantheon
   "M·AGRIPPA·L·F·COS·TERTIVM·FECIT"), riportane il testo esatto tra virgolette.
3. cambiamenti e spiegazione IN ITALIANO, basati SOLO sui fatti delle schede: non inventare date.

Schede storiche:
""" + json.dumps(SCHEDE, ensure_ascii=False, indent=1)


def comprimi_per_claude(foto_jpeg: bytes, max_b64: int = MAX_FOTO_B64) -> str:
    """Riduce la foto finché il base64 sta nel budget del proxy. Ritorna il base64."""
    img = Image.open(io.BytesIO(foto_jpeg)).convert("RGB")
    for lato in (768, 640, 512, 448, 384, 320, 256):
        for qualita in (80, 70, 60):
            copia = img.copy()
            copia.thumbnail((lato, lato))
            buf = io.BytesIO()
            copia.save(buf, format="JPEG", quality=qualita)
            dati = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
            if len(dati) <= max_b64:
                return dati
    return dati  # la più piccola possibile


def _chiama_claude(foto_b64: str, epoca: str):
    return client.messages.parse(
        model=MODELLO,
        max_tokens=4000,
        system=ISTRUZIONI,
        output_config={"effort": EFFORT},
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": foto_b64},
                },
                {"type": "text", "text": f"Epoca scelta: {epoca}"},
            ],
        }],
        output_format=Analisi,
    )


def analizza(foto_jpeg: bytes, epoca: str) -> dict:
    """foto_jpeg: foto già ridimensionata (images.ridimensiona). epoca: un id di schede.json.

    Solleva anthropic.APIError se rete/API falliscono (dopo i tentativi automatici dell'SDK),
    RuntimeError se Claude non dà una risposta valida. Per un testo leggibile: messaggio_errore().
    """
    if epoca not in ID_EPOCHE:
        raise ValueError(f"Epoca sconosciuta: {epoca!r} (valide: {', '.join(ID_EPOCHE)})")
    budget = MAX_FOTO_B64
    while True:
        try:
            response = _chiama_claude(comprimi_per_claude(foto_jpeg, budget), epoca)
            break
        except anthropic.APIStatusError as errore:
            # 413: richiesta troppo grande per il proxy -> riprova con una foto più leggera
            if errore.status_code == 413 and budget > 12 * 1024:
                budget //= 2
                continue
            raise
        except ValidationError as errore:
            raise RuntimeError(f"Risposta di Claude non conforme al contratto JSON: {errore}") from errore
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Nessuna risposta valida da Claude (stop_reason={response.stop_reason})")
    risultato = response.parsed_output.model_dump()
    # Nome sempre identico alla scheda ("Pantheon", non "Pantheon, Piazza della Rotonda, Roma")
    risultato["luogo"] = NOMI.get(risultato["monumento_id"], "Luogo non riconosciuto")
    risultato["riconosciuto"] = risultato["riconosciuto"] and risultato["monumento_id"] != "sconosciuto"
    return risultato


def messaggio_errore(errore: Exception) -> str:
    """Messaggio in italiano, comprensibile per l'utente, per un errore di analizza()."""
    if isinstance(errore, anthropic.APITimeoutError):
        return "Il servizio di analisi ci sta mettendo troppo. Riprova tra poco."
    if isinstance(errore, anthropic.APIConnectionError):
        return "Connessione assente. Controlla la rete e riprova."
    if isinstance(errore, anthropic.RateLimitError):
        return "Troppe richieste in poco tempo. Riprova tra qualche secondo."
    if isinstance(errore, anthropic.APIStatusError):
        if errore.status_code == 413:
            return "La foto è troppo pesante da inviare. Prova con una foto più piccola."
        if errore.status_code in (401, 403):
            return "Chiave del servizio di analisi non valida o scaduta (controlla il file .env)."
        if errore.status_code in (500, 502, 503, 504, 529):
            return "Il servizio di analisi è sovraccarico. Riprova tra poco."
        return f"Il servizio di analisi ha risposto con un errore ({errore.status_code}). Riprova tra poco."
    if isinstance(errore, ValueError):
        return str(errore)
    return "Non sono riuscito ad analizzare la foto. Riprova con un'altra foto."


def _test_cartella(cartella: Path, epoca: str):
    """Analizza tutte le foto della cartella e confronta l'id con il nome del file."""
    import images  # solo per ridimensiona(), come fa l'app

    foto = sorted(p for p in cartella.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    if not foto:
        sys.exit(f"Nessuna foto in {cartella}")
    giusti, tempi = 0, []
    print(f"Epoca: {epoca} | modello: {MODELLO} | effort: {EFFORT}\n")
    print(f"{'foto':32} {'atteso':18} {'risposta':18} {'tempo':>6}")
    for p in foto:
        atteso = next((i for i in ID_MONUMENTI if p.stem.lower().startswith(i)), "sconosciuto")
        t = time.time()
        try:
            r = analizza(images.ridimensiona(p.read_bytes()), epoca)
            risposta = r["monumento_id"]
        except Exception as errore:  # un errore su una foto non deve fermare il test
            risposta, r = f"ERRORE {type(errore).__name__}", None
            print(f"    !! {messaggio_errore(errore)} ({errore})")
        dt = time.time() - t
        tempi.append(dt)
        ok = risposta == atteso
        giusti += ok
        print(f"{p.name[:32]:32} {atteso:18} {risposta[:18]:18} {dt:5.1f}s {'✅' if ok else '❌'}")
        if r and not ok:
            print(f"    -> {r['spiegazione'][:120]}")
    print(f"\nCorretti: {giusti}/{len(foto)} | tempo medio {sum(tempi) / len(tempi):.1f}s | max {max(tempi):.1f}s")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    percorso = Path(sys.argv[1])
    epoca = sys.argv[2] if len(sys.argv) > 2 else "medioevo"
    if percorso.is_dir():
        _test_cartella(percorso, epoca)
    else:
        import images
        print(json.dumps(analizza(images.ridimensiona(percorso.read_bytes()), epoca), ensure_ascii=False, indent=2))
