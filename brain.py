"""A – Cervello: analizza(foto, epoca) -> dict secondo il contratto JSON (vedi README).

Test su una cartella di foto (punti 3 e 5):
    python brain.py C:\\Users\\vladt\\foto_test            (epoca predefinita: medioevo)
    python brain.py C:\\Users\\vladt\\foto_test ottocento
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
from pydantic import BaseModel

load_dotenv()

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

client = anthropic.Anthropic()  # legge ANTHROPIC_API_KEY dall'ambiente / .env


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


def comprimi_per_claude(foto_jpeg: bytes) -> str:
    """Riduce la foto finché il base64 sta nel budget del proxy. Ritorna il base64."""
    img = Image.open(io.BytesIO(foto_jpeg)).convert("RGB")
    for lato in (768, 640, 512, 448, 384):
        for qualita in (80, 70, 60):
            copia = img.copy()
            copia.thumbnail((lato, lato))
            buf = io.BytesIO()
            copia.save(buf, format="JPEG", quality=qualita)
            dati = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
            if len(dati) <= MAX_FOTO_B64:
                return dati
    return dati  # la più piccola possibile


def analizza(foto_jpeg: bytes, epoca: str) -> dict:
    """foto_jpeg: foto già ridimensionata (images.ridimensiona). epoca: un id di schede.json.

    Solleva anthropic.APIError se rete/API falliscono, RuntimeError se Claude non risponde.
    """
    response = client.messages.parse(
        model=MODELLO,
        max_tokens=4000,
        system=ISTRUZIONI,
        output_config={"effort": EFFORT},
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": comprimi_per_claude(foto_jpeg),
                    },
                },
                {"type": "text", "text": f"Epoca scelta: {epoca}"},
            ],
        }],
        output_format=Analisi,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Nessuna risposta valida da Claude (stop_reason={response.stop_reason})")
    risultato = response.parsed_output.model_dump()
    # Nome sempre identico alla scheda ("Pantheon", non "Pantheon, Piazza della Rotonda, Roma")
    risultato["luogo"] = NOMI.get(risultato["monumento_id"], "Luogo non riconosciuto")
    risultato["riconosciuto"] = risultato["riconosciuto"] and risultato["monumento_id"] != "sconosciuto"
    return risultato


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
