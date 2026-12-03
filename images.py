"""B – Immagini: genera(foto, prompt) -> immagine, con la stessa prospettiva della foto."""

import io

from PIL import Image, ImageOps

LATO_MASSIMO = 1024  # px: foto più piccole = invio più veloce


def ridimensiona(foto: bytes, lato_massimo: int = LATO_MASSIMO) -> bytes:
    """Ruota secondo l'EXIF, riduce il lato lungo e restituisce un JPEG."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(foto))).convert("RGB")
    img.thumbnail((lato_massimo, lato_massimo))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()


def genera(foto_jpeg: bytes, prompt: str) -> Image.Image:
    """ControlNet (depth/canny) condizionato sulla foto + prompt_immagine di brain.analizza.

    Solo servizi gratuiti, con gradio_client:
      - uno Space ControlNet su Hugging Face:  Client("utente/nome-space", hf_token=...)
      - oppure un notebook Colab che espone un'app Gradio:  Client("https://xxxx.gradio.live")
    Minuto 20 senza immagine: passa all'altra opzione.
    Deve restituire un'immagine PIL; app.py la allinea alle dimensioni della foto.
    """
    raise NotImplementedError("TODO (B): collegare gradio_client (HF Spaces o Colab)")
