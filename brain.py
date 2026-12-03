"""A – Cervello: analizza(foto, epoca) -> dict secondo il contratto JSON (docs/PIANO.md §5)."""

import base64
import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

# Se Sonnet è troppo lento: CLAUDE_MODEL=claude-haiku-5-5 nel file .env
MODELLO = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
SCHEDE = json.loads((Path(__file__).parent / "schede.json").read_text(encoding="utf-8"))

client = anthropic.Anthropic()  # legge ANTHROPIC_API_KEY dall'ambiente / .env


class Analisi(BaseModel):
    """Il contratto JSON condiviso da A, B e C."""
    luogo: str
    riconosciuto: bool
    epoca: str
    prompt_immagine: str  # in inglese, per il generatore di immagini (B)
    cambiamenti: list[str]
    spiegazione: str


ISTRUZIONI = """Sei una guida storica di Roma. Ricevi la foto di un monumento e un'epoca.
1. Riconosci il monumento tra quelli delle schede. Se non è nessuno di questi, riconosciuto=false.
2. prompt_immagine: descrizione visiva IN INGLESE del luogo in quell'epoca, dalla stessa
   angolazione della foto, per un generatore di immagini con ControlNet.
3. cambiamenti e spiegazione IN ITALIANO, basati SOLO sui fatti delle schede: non inventare date.

Schede storiche:
""" + json.dumps(SCHEDE, ensure_ascii=False, indent=1)


def analizza(foto_jpeg: bytes, epoca: str) -> dict:
    """foto_jpeg: foto già ridimensionata (images.ridimensiona). epoca: imperiale | medioevo | ottocento."""
    response = client.messages.parse(
        model=MODELLO,
        max_tokens=4000,
        system=ISTRUZIONI,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": base64.standard_b64encode(foto_jpeg).decode("utf-8"),
                    },
                },
                {"type": "text", "text": f"Epoca scelta: {epoca}"},
            ],
        }],
        output_format=Analisi,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Nessuna risposta valida da Claude (stop_reason={response.stop_reason})")
    return response.parsed_output.model_dump()
