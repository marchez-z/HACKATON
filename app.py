"""C – App: fotocamera, epoca, slider prima/dopo, spiegazione. Solo C modifica questo file.

Avvio:  streamlit run app.py
Telefono (serve HTTPS):  cloudflared tunnel --url http://localhost:8501
"""

import io
from pathlib import Path

import streamlit as st
from PIL import Image
from streamlit_image_comparison import image_comparison

import brain
import images

CACHE = Path(__file__).parent / "cache"
EPOCHE = {e["id"]: e for e in brain.SCHEDE["epoche"]}

st.set_page_config(page_title="Chrono-Lens", page_icon="🏛️")
st.title("🏛️ Chrono-Lens")
st.caption("Fotografa un monumento di Roma, scegli un'epoca e scopri com'era.")

foto = st.camera_input("Scatta una foto")
if foto is None:  # ripiego: funziona anche senza HTTPS, sul telefono offre "Scatta foto"
    foto = st.file_uploader("...oppure carica una foto", type=["jpg", "jpeg", "png"])
if foto is None:
    st.stop()

epoca_id = st.radio(
    "Epoca", list(EPOCHE), horizontal=True,
    format_func=lambda e: f"{EPOCHE[e]['nome']} ({EPOCHE[e]['periodo']})",
)
foto_jpeg = images.ridimensiona(foto.getvalue())

with st.spinner("Riconosco il luogo..."):
    analisi = brain.analizza(foto_jpeg, epoca_id)

if not analisi["riconosciuto"]:
    st.warning("Non riconosco questo luogo. Prova con uno dei 5 monumenti, inquadrandolo meglio.")
    st.stop()

st.subheader(f"{analisi['luogo']} – {EPOCHE[epoca_id]['nome']}")

# Prima la cache (demo sicura), poi la generazione live
id_luogo = next((m["id"] for m in brain.SCHEDE["monumenti"] if m["nome"] == analisi["luogo"]), None)
in_cache = CACHE / f"{id_luogo}_{epoca_id}.jpg"
dopo = None
if in_cache.exists():
    dopo = Image.open(in_cache)
else:
    with st.spinner("Viaggio nel tempo... (10-30 s)"):
        try:
            dopo = images.genera(foto_jpeg, analisi["prompt_immagine"])
        except Exception as errore:
            st.info(f"Immagine storica non disponibile ({errore}).")

if dopo is not None:
    image_comparison(
        img1=Image.open(io.BytesIO(foto_jpeg)), img2=dopo,
        label1="Oggi", label2=EPOCHE[epoca_id]["nome"],
    )

st.markdown("**Cosa è cambiato**")
st.markdown("\n".join(f"- {c}" for c in analisi["cambiamenti"]))
st.write(analisi["spiegazione"])
st.caption("Ricostruzione plausibile generata con AI, basata su schede storiche.")
