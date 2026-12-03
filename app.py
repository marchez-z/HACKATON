"""C – App: epoca, foto o esempio, testo subito, immagine dopo. Solo C modifica questo file.

Avvio:  streamlit run app.py
"""

import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import streamlit as st
from PIL import Image
import base64
import streamlit.components.v1 as components

import brain
import images

CACHE = Path(__file__).parent / "cache"
EPOCHE = {e["id"]: e for e in brain.SCHEDE["epoche"]}
SCHEDE = {m["id"]: m for m in brain.SCHEDE["monumenti"]}

ICONE = {"imperiale": "🏛️", "medioevo": "🏰", "ottocento": "🎩"}
ANNI_FA = {"imperiale": 1900, "medioevo": 800, "ottocento": 175}
# Affidabilità di default per epoca (docs/PIANO.md); D può sovrascriverla nella scheda
# con "confidenza": {"<epoca>": "alta" | "media" | "bassa"}
AFFIDABILITA = {"imperiale": "media", "medioevo": "bassa", "ottocento": "alta"}
BADGE = {
    "alta": "🟢 **Affidabilità alta**: esistono foto e incisioni d'epoca",
    "media": "🟡 **Affidabilità media**: scavi e ricostruzioni accademiche, alcuni dettagli sono ipotesi",
    "bassa": "🔴 **Affidabilità bassa**: poche fonti visive, molto è dedotto",
}
SECONDI_ATTESI = 60  # la generazione misurata dal team richiede circa 50 s


# Streamlit riesegue lo script a ogni tocco: senza cache ogni tocco richiamerebbe Claude.
# Le eccezioni non vengono messe in cache, quindi dopo un errore si può riprovare.
@st.cache_data(show_spinner=False)
def analizza(foto_jpeg: bytes, epoca: str) -> dict:
    return brain.analizza(foto_jpeg, epoca)


def confronto(prima: Image.Image, dopo: Image.Image, etichetta1: str, etichetta2: str) -> None:
    """Cursore prima/dopo senza librerie esterne: niente CDN, funziona anche offline."""
    def b64(img: Image.Image) -> str:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()
    w, h = prima.size
    # L'iframe ha un'altezza fissa: la si calcola sulla larghezza tipica del dispositivo,
    # così l'immagine riempie il riquadro senza bande vuote sopra e sotto.
    agente = (st.context.headers.get("User-Agent") or "").lower()
    larghezza = 345 if ("mobi" in agente or "android" in agente) else 690
    altezza = round(larghezza * h / w)
    stile_img = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover"
    stile_et = ("position:absolute;top:10px;padding:3px 9px;border-radius:999px;background:#000b;"
                "color:#fff;font:600 13px system-ui,sans-serif;pointer-events:none")
    components.html(f"""
<style>html,body{{margin:0;background:transparent}}</style>
<div id="box" style="position:relative;height:{altezza}px;overflow:hidden;border-radius:12px;touch-action:pan-y;user-select:none">
  <img src="data:image/jpeg;base64,{b64(dopo)}" style="{stile_img}" alt="{etichetta2}">
  <img id="oggi" src="data:image/jpeg;base64,{b64(prima)}" style="{stile_img};clip-path:inset(0 50% 0 0)" alt="{etichetta1}">
  <div id="linea" style="position:absolute;top:0;bottom:0;left:50%;width:3px;margin-left:-1.5px;background:#fff;box-shadow:0 0 8px #0009;pointer-events:none">
    <div style="position:absolute;top:50%;left:50%;width:40px;height:40px;margin:-20px 0 0 -20px;border-radius:50%;background:#fff;box-shadow:0 2px 10px #0007;display:flex;align-items:center;justify-content:center;font:700 16px system-ui;color:#333">⇔</div>
  </div>
  <span style="{stile_et};left:10px">{etichetta1}</span>
  <span style="{stile_et};right:10px">{etichetta2}</span>
  <input id="cursore" type="range" min="0" max="100" value="50" aria-label="Confronta {etichetta1} e {etichetta2}"
    style="position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:ew-resize">
</div>
<script>
  const c = document.getElementById("cursore");
  c.addEventListener("input", () => {{
    document.getElementById("oggi").style.clipPath = `inset(0 ${{100 - c.value}}% 0 0)`;
    document.getElementById("linea").style.left = c.value + "%";
  }});
  // Sul telefono il risultato finisce sotto lo schermo: ci si porta lì quando compare
  try {{
    const f = window.frameElement;
    if (f && f.getBoundingClientRect().top > window.parent.innerHeight * 0.6)
      f.scrollIntoView({{behavior: "smooth", block: "center"}});
  }} catch (e) {{}}
</script>""", height=altezza + 2)
    st.caption("↔️ Trascina il cursore per confrontare oggi e il passato.")


def coppia_in_cache(monumento_id: str, epoca: str) -> tuple[Path, Path] | None:
    """Coppia salvata per la demo: stessa inquadratura, oggi e nell'epoca."""
    oggi = CACHE / f"{monumento_id}_{epoca}_oggi.jpg"
    storica = CACHE / f"{monumento_id}_{epoca}.jpg"
    return (oggi, storica) if oggi.exists() and storica.exists() else None


def esempi_disponibili(epoca: str) -> list[str]:
    """Monumenti con una coppia in cache per questa epoca (idea 1: demo senza scattare)."""
    suffisso = f"_{epoca}_oggi.jpg"
    ids = [p.name.removesuffix(suffisso) for p in sorted(CACHE.glob(f"*{suffisso}"))]
    return [m for m in ids if m in SCHEDE and coppia_in_cache(m, epoca)]


def analisi_salvata(monumento_id: str, epoca: str) -> dict | None:
    """Testo salvato insieme alla coppia: così gli esempi funzionano anche senza rete."""
    percorso = CACHE / f"{monumento_id}_{epoca}.json"
    return json.loads(percorso.read_text(encoding="utf-8")) if percorso.exists() else None


def genera_con_attesa(foto_jpeg: bytes, prompt: str, monumento_id: str, epoca: str) -> Image.Image:
    """Genera l'immagine in un thread e intanto anima l'attesa (idea 3). Solleva se B fallisce.

    Anche il fallimento resta in memoria per la sessione: un tocco qualsiasi non rifà
    l'attesa (fino a 2 minuti); si riprova solo col pulsante "Riprova".
    """
    memo = st.session_state.setdefault("immagini", {})  # cache per sessione: niente doppie attese
    chiave = (hash(foto_jpeg), prompt)
    if chiave in memo:
        if isinstance(memo[chiave], Exception):
            raise memo[chiave]
        return memo[chiave]

    nome = SCHEDE[monumento_id]["nome"]
    messaggi = [
        f"⏳ Riavvolgo circa {ANNI_FA.get(epoca, 'molti')} anni...",
        f"🧱 Ricostruisco {nome} pietra su pietra...",
        "📐 Mantengo la tua stessa angolazione...",
        "🎨 Dipingo la luce dell'epoca...",
    ]
    curiosita = [
        f"Nel periodo «{EPOCHE[e]['nome']}»: {SCHEDE[monumento_id][e]}"
        for e in EPOCHE if e != epoca and SCHEDE[monumento_id].get(e)
    ]
    barra, riquadro = st.progress(0.0, text=messaggi[0]), st.empty()
    with ThreadPoolExecutor(max_workers=1) as pool:
        futuro = pool.submit(images.genera, foto_jpeg, prompt)
        inizio = time.monotonic()
        while not futuro.done():
            passo = int((time.monotonic() - inizio) // 6)
            barra.progress(min((time.monotonic() - inizio) / SECONDI_ATTESI, 0.95), text=messaggi[passo % len(messaggi)])
            if curiosita:
                riquadro.info(f"💡 **Lo sapevi?** {curiosita[passo // 2 % len(curiosita)]}")
            time.sleep(0.5)
    barra.empty()
    riquadro.empty()
    try:
        memo[chiave] = futuro.result()
    except Exception as errore:
        memo[chiave] = errore
        raise
    return memo[chiave]


st.set_page_config(page_title="Chrono-Lens", page_icon="🏛️")
st.title("🏛️ Chrono-Lens")
st.caption("Scegli un'epoca, fotografa un monumento di Roma e scopri com'era.")

# 1. Prima l'epoca (idea 4: pulsanti grandi con icona), così l'analisi parte solo dopo la scelta
def _tieni_epoca() -> None:
    """Toccare l'epoca già scelta la deselezionerebbe e svuoterebbe la pagina: la si tiene."""
    if st.session_state["epoca"] is None:
        st.session_state["epoca"] = st.session_state.get("ultima_epoca", next(iter(EPOCHE)))
    st.session_state["ultima_epoca"] = st.session_state["epoca"]


epoca_id = st.segmented_control(
    "Epoca", list(EPOCHE), default=next(iter(EPOCHE)), key="epoca", on_change=_tieni_epoca,
    # Senza emoji i tre pulsanti stanno su una riga a 375 px; l'icona resta nel titolo del risultato
    format_func=lambda e: EPOCHE[e]["nome"], width="stretch",
) or st.session_state.get("ultima_epoca", next(iter(EPOCHE)))

# 2. Poi la foto. file_uploader sul telefono apre la fotocamera nativa (posteriore,
#    piena risoluzione, anche senza HTTPS); camera_input resta un'alternativa.
foto = st.file_uploader("📷 Scatta o carica una foto", type=["jpg", "jpeg", "png"])
with st.expander("Altre opzioni: fotocamera del browser"):
    st.caption("Serve una connessione HTTPS. Sul telefono il pulsante qui sopra apre già la fotocamera.")
    if st.toggle("Usa la fotocamera del browser"):
        foto = st.camera_input("Scatta una foto") or foto

# Idea 1: senza foto si può provare un esempio già pronto (immediato, funziona anche offline)
esempio = None
if foto is None and (disponibili := esempi_disponibili(epoca_id)):
    esempio = st.pills(
        "…oppure prova un esempio", disponibili,
        format_func=lambda m: SCHEDE[m]["nome"],
    )
if foto is None and esempio is None:
    st.stop()

if esempio:
    foto_jpeg = images.ridimensiona(coppia_in_cache(esempio, epoca_id)[0].read_bytes())
    analisi = analisi_salvata(esempio, epoca_id)
else:
    foto_jpeg = images.ridimensiona(foto.getvalue())
    analisi = None

if analisi is None:
    # Claude risponde in circa 15-40 s: il contatore mostra che l'app sta lavorando
    with st.spinner("🔍 Riconosco il luogo e preparo il racconto (di solito 15-40 s)...", show_time=True):
        try:
            analisi = analizza(foto_jpeg, epoca_id)
        except Exception as errore:
            print(f"Analisi fallita: {errore!r}")  # dettagli solo nel terminale
            st.error(brain.messaggio_errore(errore))
            st.stop()

if not analisi["riconosciuto"] or analisi["monumento_id"] not in SCHEDE:
    nomi = ", ".join(m["nome"] for m in SCHEDE.values())
    st.warning(f"Non riconosco questo luogo. Inquadra uno di questi monumenti: {nomi}.")
    st.stop()

monumento_id = analisi["monumento_id"]
scheda = SCHEDE[monumento_id]

st.subheader(f"{analisi['luogo']} · {ICONE.get(epoca_id, '')} {EPOCHE[epoca_id]['nome']}")

# Idea 5: quanto è affidabile questa ricostruzione
livello = scheda.get("confidenza", {}).get(epoca_id) or AFFIDABILITA.get(epoca_id)
if livello in BADGE:
    st.caption(BADGE[livello])

# Idea 2: lo spazio dell'immagine sta sopra, ma si riempie per ultimo.
# Il testo di Claude arriva in pochi secondi, l'immagine in circa un minuto.
spazio_immagine = st.container()

with st.container(border=True):
    st.markdown("**Cosa è cambiato**")
    st.markdown("\n".join(f"- {c}" for c in analisi["cambiamenti"]))
    st.write(analisi["spiegazione"])

# Scheda del monumento: testo verificato da schede.json, non generato (zero attesa, zero errori)
if descrizione := scheda.get("descrizione"):
    with st.container(border=True):
        st.markdown(f"**Il monumento: {scheda['nome']}**")
        st.write(descrizione)

if fonti := scheda.get("fonti"):
    with st.expander("Fonti"):
        st.markdown("\n".join(f"- {f}" for f in fonti))

st.caption("Ricostruzione plausibile generata con AI, basata su schede storiche.")

with spazio_immagine:
    prima, dopo = Image.open(io.BytesIO(foto_jpeg)), None
    coppia = coppia_in_cache(monumento_id, epoca_id)
    if coppia:
        prima, dopo = Image.open(coppia[0]), Image.open(coppia[1])
        if not esempio:
            st.caption("Ricostruzione già pronta di questo monumento: l'inquadratura è quella "
                       "dell'esempio salvato, non della tua foto.")
    else:
        try:
            dopo = genera_con_attesa(foto_jpeg, analisi["prompt_immagine"], monumento_id, epoca_id)
        except Exception as errore:
            print(f"Generazione immagine fallita: {errore}")  # dettagli solo nel terminale
            st.info("L'immagine storica non è disponibile adesso (servizio gratuito occupato o quota "
                    "giornaliera finita). Qui sotto trovi cosa è cambiato.")
            if st.button("🔄 Riprova l'immagine"):
                st.session_state["immagini"].pop((hash(foto_jpeg), analisi["prompt_immagine"]), None)
                st.rerun()

    if dopo is not None:
        dopo = dopo.convert("RGB").resize(prima.size)  # il cursore sovrappone immagini uguali
        confronto(prima, dopo, "Oggi", EPOCHE[epoca_id]["nome"])
        if not coppia and st.button("💾 Salva in cache per la demo"):
            CACHE.mkdir(exist_ok=True)
            prima.save(CACHE / f"{monumento_id}_{epoca_id}_oggi.jpg", quality=90)
            dopo.save(CACHE / f"{monumento_id}_{epoca_id}.jpg", quality=90)
            (CACHE / f"{monumento_id}_{epoca_id}.json").write_text(
                json.dumps(analisi, ensure_ascii=False, indent=1), encoding="utf-8")
            st.success("Salvata. Ricordati di fare commit della cartella cache/.")
