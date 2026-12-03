"""C – App: epoca, foto, slider prima/dopo, spiegazione. Solo C modifica questo file.

Avvio:  streamlit run app.py
"""

import io
from pathlib import Path

import anthropic
import streamlit as st
from PIL import Image
from streamlit_image_comparison import image_comparison

import brain
import images

CACHE = Path(__file__).parent / "cache"
EPOCHE = {e["id"]: e for e in brain.SCHEDE["epoche"]}


# Streamlit riesegue lo script a ogni tocco: senza cache ogni tocco richiamerebbe Claude.
# Le eccezioni non vengono messe in cache, quindi dopo un errore si può riprovare.
@st.cache_data(show_spinner=False)
def analizza(foto_jpeg: bytes, epoca: str) -> dict:
    return brain.analizza(foto_jpeg, epoca)


@st.cache_data(show_spinner=False)
def genera(foto_jpeg: bytes, prompt: str) -> Image.Image:
    return images.genera(foto_jpeg, prompt)


def coppia_in_cache(monumento_id: str, epoca: str) -> tuple[Path, Path] | None:
    """Coppia salvata per la demo: stessa inquadratura, oggi e nell'epoca."""
    oggi = CACHE / f"{monumento_id}_{epoca}_oggi.jpg"
    storica = CACHE / f"{monumento_id}_{epoca}.jpg"
    return (oggi, storica) if oggi.exists() and storica.exists() else None


def messaggio_errore(errore: Exception) -> str:
    if isinstance(errore, anthropic.APIConnectionError):
        return "Connessione assente. Controlla la rete e riprova."
    if isinstance(errore, anthropic.RateLimitError):
        return "Troppe richieste in poco tempo. Riprova tra qualche secondo."
    if isinstance(errore, anthropic.APIStatusError):
        return "Il servizio di analisi non risponde al momento. Riprova tra poco."
    return "Non sono riuscito ad analizzare la foto. Riprova con un'altra foto."


st.set_page_config(page_title="Chrono-Lens", page_icon="🏛️")
st.title("🏛️ Chrono-Lens")
st.caption("Scegli un'epoca, fotografa un monumento di Roma e scopri com'era.")

# 1. Prima l'epoca, così l'analisi parte solo quando l'utente ha scelto
epoca_id = st.radio(
    "Epoca", list(EPOCHE), horizontal=True,
    format_func=lambda e: EPOCHE[e]["nome"],
)

# 2. Poi la foto. file_uploader sul telefono apre la fotocamera nativa (posteriore,
#    piena risoluzione, anche senza HTTPS); camera_input resta un'alternativa.
foto = st.file_uploader("Scatta o carica una foto", type=["jpg", "jpeg", "png"])
if st.toggle("Usa la fotocamera del browser"):
    foto = st.camera_input("Scatta una foto") or foto
if foto is None:
    st.stop()

foto_jpeg = images.ridimensiona(foto.getvalue())

with st.spinner("Riconosco il luogo..."):
    try:
        analisi = analizza(foto_jpeg, epoca_id)
    except Exception as errore:
        st.error(messaggio_errore(errore))
        st.stop()

if not analisi["riconosciuto"] or analisi["monumento_id"] == "sconosciuto":
    st.warning("Non riconosco questo luogo. Prova con uno dei 5 monumenti, inquadrandolo meglio.")
    st.stop()

st.subheader(f"{analisi['luogo']} – {EPOCHE[epoca_id]['nome']}")

# 3. Prima/dopo: una coppia salvata in cache (demo sicura) oppure la generazione live
prima, dopo = Image.open(io.BytesIO(foto_jpeg)), None
coppia = coppia_in_cache(analisi["monumento_id"], epoca_id)
if coppia:
    prima, dopo = Image.open(coppia[0]), Image.open(coppia[1])
    st.caption("Esempio salvato con la stessa inquadratura.")
else:
    with st.spinner("Viaggio nel tempo... (10-30 s)"):
        try:
            dopo = genera(foto_jpeg, analisi["prompt_immagine"])
        except Exception:
            st.info("L'immagine storica non è disponibile adesso. Ecco cosa è cambiato.")

if dopo is not None:
    dopo = dopo.convert("RGB").resize(prima.size)  # il cursore sovrappone immagini uguali
    image_comparison(
        img1=prima, img2=dopo,
        label1="Oggi", label2=EPOCHE[epoca_id]["nome"],
        width=360, make_responsive=True, in_memory=True,
    )
    if not coppia and st.button("💾 Salva in cache per la demo"):
        CACHE.mkdir(exist_ok=True)
        prima.save(CACHE / f"{analisi['monumento_id']}_{epoca_id}_oggi.jpg", quality=90)
        dopo.save(CACHE / f"{analisi['monumento_id']}_{epoca_id}.jpg", quality=90)
        st.success("Salvata. Ricordati di fare commit della cartella cache/.")

st.markdown("**Cosa è cambiato**")
st.markdown("\n".join(f"- {c}" for c in analisi["cambiamenti"]))
st.write(analisi["spiegazione"])
st.caption("Ricostruzione plausibile generata con AI, basata su schede storiche.")
