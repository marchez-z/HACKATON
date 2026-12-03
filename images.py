"""B – Immagini: genera(foto, prompt) -> immagine, con la stessa prospettiva della foto."""

import io

from PIL import Image, ImageOps

LATO_MASSIMO = 1024  # px: foto più piccole = invio più veloce e meno costoso


def ridimensiona(foto: bytes, lato_massimo: int = LATO_MASSIMO) -> bytes:
    """Ruota secondo l'EXIF, riduce il lato lungo e restituisce un JPEG."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(foto))).convert("RGB")
    img.thumbnail((lato_massimo, lato_massimo))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()


def genera(foto_jpeg: bytes, prompt: str) -> Image.Image:
    """ControlNet (depth/canny) condizionato sulla foto + prompt_immagine di brain.analizza.

    Ordine dei servizi (docs/PIANO.md §3): fal.ai o Replicate -> diffusers su GPU locale
    -> gradio_client su Hugging Face. Minuto 20 senza immagine: passa al successivo.
    """
    raise NotImplementedError("TODO (B): collegare fal-client o replicate")
