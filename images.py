"""B – Immagini: genera(foto, prompt) -> immagine, con la stessa prospettiva della foto.

Usa Spaces gratuiti di Hugging Face tramite gradio_client. La mappa di profondità della
foto guida la generazione, quindi l'inquadratura resta la stessa (stessa idea di ControlNet).
"""

import io
import os
import tempfile
import time

from dotenv import load_dotenv
from gradio_client import Client, handle_file
from PIL import Image, ImageOps

load_dotenv()

LATO_MASSIMO = 1024  # px: foto più piccole = invio più veloce
TIMEOUT = float(os.getenv("IMAGES_TIMEOUT", "120"))  # secondi per ogni Space, coda compresa
# Di fatto necessario: senza token la quota GPU gratuita finisce dopo 1 immagine.
# La quota è giornaliera e per account (~7 immagini): con più token separati da virgole
# (HF_TOKENS=hf_a,hf_b) quando uno finisce la quota si passa da solo al successivo.
TOKENS = [t.strip() for t in (os.getenv("HF_TOKENS") or os.getenv("HF_TOKEN") or "").split(",") if t.strip()]
_indice_token = 0


def _token() -> str | None:
    return TOKENS[_indice_token] if TOKENS else None

# FLUX ignora quasi sempre i "no ...": lo stile descrive in positivo ciò che deve esserci,
# per evitare anacronismi (auto, persone moderne). Resta generico apposta: pavimentazione,
# mezzi di trasporto e iscrizioni autentiche (tra virgolette) li descrive brain.py per ogni epoca.
STILE = (
    "photorealistic historical reconstruction, period-accurate architecture, "
    "only people in period clothing, natural daylight"
)
# Test sul Pantheon con token HF: 24 passi = 25 s, 16 passi = 14 s, qualità quasi uguale
PASSI = int(os.getenv("IMAGES_STEPS", "16"))

# In ordine di preferenza. Se uno è giù o fuori quota si passa al successivo.
SPACE_PRINCIPALE = os.getenv("IMAGES_SPACE", "black-forest-labs/FLUX.1-Depth-dev")
SPACE_RISERVA = "linoyts/refcontrol-flux2-klein-depth"

# Dopo un "quota finita" non si riprova per un po': altrimenti ogni foto fa aspettare
# l'utente fino a un minuto solo per ricevere lo stesso errore.
PAUSA_QUOTA = float(os.getenv("IMAGES_PAUSA_QUOTA", "600"))  # secondi
_quota_finita_fino = 0.0

_client: dict[str, Client] = {}


def ridimensiona(foto: bytes, lato_massimo: int = LATO_MASSIMO) -> bytes:
    """Ruota secondo l'EXIF, riduce il lato lungo e restituisce un JPEG."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(foto))).convert("RGB")
    img.thumbnail((lato_massimo, lato_massimo))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()


def _client_per(space: str) -> Client:
    """La connessione a uno Space richiede qualche secondo: la si crea una volta sola."""
    if space not in _client:
        _client[space] = Client(space, token=_token(), verbose=False)
    return _client[space]


def _dimensioni(img: Image.Image) -> tuple[int, int]:
    """Stesse proporzioni della foto, lato lungo 1024, multipli di 16 (richiesto da FLUX)."""
    scala = LATO_MASSIMO / max(img.size)
    return tuple(max(256, round(lato * scala / 16) * 16) for lato in img.size)


def _con_stile(prompt: str) -> str:
    return f"{prompt.strip().rstrip('.')}, {STILE}"


def _flux_depth(percorso_foto: str, prompt: str, larghezza: int, altezza: int) -> str:
    job = _client_per(SPACE_PRINCIPALE).submit(
        control_image=handle_file(percorso_foto),
        prompt=_con_stile(prompt),
        seed=0,
        randomize_seed=True,
        width=larghezza,
        height=altezza,
        guidance_scale=10,
        num_inference_steps=PASSI,
        api_name="/infer",
    )
    immagine, _seed = job.result(timeout=TIMEOUT)
    return immagine


def _refcontrol_depth(percorso_foto: str, prompt: str, larghezza: int, altezza: int) -> str:
    client = _client_per(SPACE_RISERVA)
    profondita = client.submit(photo=handle_file(percorso_foto), api_name="/make_depth").result(timeout=TIMEOUT)
    immagine, _profondita, _seed = client.submit(
        reference=handle_file(percorso_foto),
        depth_map=handle_file(profondita),
        prompt=_con_stile(prompt),
        randomize_seed=True,
        api_name="/generate",
    ).result(timeout=TIMEOUT)
    return immagine


def genera(foto_jpeg: bytes, prompt: str) -> Image.Image:
    """Genera la foto nell'epoca descritta da `prompt` (in inglese, da brain.analizza).

    Prova gli Space in ordine; se falliscono tutti solleva RuntimeError
    e app.py mostra solo la spiegazione (o la coppia in cache).
    """
    global _quota_finita_fino, _indice_token
    if time.monotonic() < _quota_finita_fino:
        attesa = int(_quota_finita_fino - time.monotonic())
        raise RuntimeError(f"Quota GPU finita (ZeroGPU): nuovo tentativo tra {attesa} s.")
    foto = Image.open(io.BytesIO(foto_jpeg))
    larghezza, altezza = _dimensioni(foto)
    with tempfile.TemporaryDirectory() as cartella:  # funziona anche su Windows
        percorso_foto = os.path.join(cartella, "foto.jpg")
        with open(percorso_foto, "wb") as f:
            f.write(foto_jpeg)
        while True:
            errori = []
            for nome, funzione in [(SPACE_PRINCIPALE, _flux_depth), (SPACE_RISERVA, _refcontrol_depth)]:
                try:
                    percorso = funzione(percorso_foto, prompt, larghezza, altezza)
                    return Image.open(percorso).convert("RGB")
                except Exception as errore:  # Space giù, coda piena, quota finita, timeout...
                    _client.pop(nome, None)
                    errori.append(f"{nome}: {type(errore).__name__}: {errore}")
            quota_finita = all("ZeroGPU" in e for e in errori)
            if not (quota_finita and _indice_token + 1 < len(TOKENS)):
                break
            _indice_token += 1  # quota di questo account finita: si prova col token successivo
            _client.clear()
    if quota_finita:
        _quota_finita_fino = time.monotonic() + PAUSA_QUOTA
        if TOKENS:
            motivo = (f"Quota GPU gratuita (ZeroGPU) finita su tutti i token ({len(TOKENS)}): "
                      "è giornaliera, riprova domani o aggiungi token in HF_TOKENS.")
        else:
            motivo = "Quota GPU gratuita (ZeroGPU) finita: metti HF_TOKEN (hf_...) nel file .env."
        raise RuntimeError(motivo + "\n" + "\n".join(errori))
    raise RuntimeError("Nessuno Space disponibile (giù, coda piena o timeout).\n" + "\n".join(errori))
