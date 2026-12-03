"""B – Immagini: riempie cache/ con le coppie prima/dopo per la demo, senza passare dall'app.

Per ogni monumento prende una foto da una cartella (nomi tipo pantheon_1.jpg, piazza_navona_2.jpg),
chiede a Claude il prompt (brain.analizza) e genera l'immagine storica (images.genera).
Salva cache/<id>_<epoca>_oggi.jpg e cache/<id>_<epoca>.jpg, cioè quello che l'app cerca.

Uso:
    python genera_cache.py --foto foto/ --prova                  # mostra cosa farebbe, nessuna chiamata
    python genera_cache.py --foto foto/                          # tutte le coppie mancanti
    python genera_cache.py --foto foto/ --monumenti pantheon --epoche medioevo --rifai
    python genera_cache.py --foto foto/ --senza-claude           # prompt dalle schede, niente Claude
    python genera_cache.py --foto foto/ --scegli 2               # usa <id>_2.jpg invece della prima

Se la quota GPU gratuita di Hugging Face finisce lo script si ferma tenendo le coppie già salvate.
In quel caso: aspettare, mettere HF_TOKEN nel .env, oppure avviare colab/chrono_lens_colab.ipynb
e mettere nel .env IMAGES_SPACE=https://xxxx.gradio.live (il link stampato dal notebook).
Alla fine: git add cache/ && git commit && git push. I prompt usati finiscono in cache/prompt_usati.json.
"""

import argparse
import io
import json
import re
import sys
import time
from pathlib import Path

from PIL import Image

import images

CARTELLA = Path(__file__).parent
SCHEDE = json.loads((CARTELLA / "schede.json").read_text(encoding="utf-8"))
MONUMENTI = {m["id"]: m for m in SCHEDE["monumenti"]}
EPOCHE = {e["id"]: e for e in SCHEDE["epoche"]}
PRIMI = ["pantheon", "piazza_navona"]  # aprono la demo: si generano per primi
MAX_KB_CLAUDE = 45  # il proxy dell'hackathon rifiuta richieste sopra ~64 KB


def comprimi_per_claude(foto_jpeg: bytes, max_kb: int = MAX_KB_CLAUDE) -> bytes:
    """Riduce lato lungo e qualità finché il JPEG sta sotto max_kb."""
    img = Image.open(io.BytesIO(foto_jpeg)).convert("RGB")
    lato, qualita = 1024, 80
    while True:
        copia = img.copy()
        copia.thumbnail((lato, lato))
        out = io.BytesIO()
        copia.save(out, format="JPEG", quality=qualita)
        if out.tell() <= max_kb * 1024 or lato <= 256:
            return out.getvalue()
        qualita, lato = (qualita - 10, lato) if qualita > 50 else (80, int(lato * 0.8))


def prompt_da_schede(monumento_id: str, epoca: str) -> str:
    """Prompt di riserva costruito dalle schede (le descrizioni sono in italiano, FLUX le capisce)."""
    m, e = MONUMENTI[monumento_id], EPOCHE[epoca]
    return (f"The {m['nome']} in Rome as it looked in {e['periodo']} ({e['nome']}), "
            f"same viewpoint and framing as the photo. Historical details: {m[epoca]}")


def trova_foto(cartella: Path, scegli: int | None) -> dict[str, Path]:
    """{monumento_id: foto} dai file <id>_<n>.jpg; id sconosciuti saltati con un avviso."""
    trovate: dict[str, list[tuple[int, Path]]] = {}
    for f in sorted(cartella.iterdir()):
        nome = re.fullmatch(r"(.+)_(\d+)\.(jpe?g|png)", f.name, re.IGNORECASE)
        if not nome:
            continue
        if nome[1] not in MONUMENTI:
            print(f"⚠️  {f.name}: '{nome[1]}' non è in schede.json, salto")
            continue
        trovate.setdefault(nome[1], []).append((int(nome[2]), f))
    scelte = {}
    for mid, foto in trovate.items():
        foto.sort()
        adatte = [f for n, f in foto if scegli is None or n == scegli]
        if adatte:
            scelte[mid] = adatte[0]
        else:
            print(f"⚠️  {mid}: nessuna foto numero {scegli}, salto")
    return scelte


def ottieni_prompt(foto_jpeg: bytes, mid: str, epoca: str, senza_claude: bool) -> tuple[str, str]:
    """(prompt, fonte). Se Claude fallisce si ripiega sulle schede."""
    if not senza_claude:
        try:
            import brain  # importato qui: senza chiave/proxy lo script funziona lo stesso
            analisi = brain.analizza(comprimi_per_claude(foto_jpeg), epoca)
            if analisi["monumento_id"] != mid:
                print(f"   ℹ️  Claude ha riconosciuto '{analisi['monumento_id']}', uso comunque il suo prompt")
            return analisi["prompt_immagine"], "claude"
        except Exception as errore:
            print(f"   ⚠️  Claude non disponibile ({type(errore).__name__}: {errore}), uso le schede")
    return prompt_da_schede(mid, epoca), "schede"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Genera le coppie prima/dopo in cache/ per la demo.")
    p.add_argument("--foto", type=Path, required=True, help="cartella con foto <id>_<n>.jpg")
    p.add_argument("--monumenti", help="es. pantheon,piazza_navona (default: tutti)")
    p.add_argument("--epoche", help="es. medioevo,ottocento (default: tutte)")
    p.add_argument("--scegli", type=int, help="usa la foto <id>_N invece della prima")
    p.add_argument("--senza-claude", action="store_true", help="prompt dalle schede, niente Claude")
    p.add_argument("--rifai", action="store_true", help="rigenera anche le coppie già presenti")
    p.add_argument("--prova", action="store_true", help="mostra cosa farebbe, nessuna chiamata di rete")
    p.add_argument("--cache", type=Path, default=CARTELLA / "cache", help="cartella di destinazione")
    a = p.parse_args(argv)

    filtro_m = a.monumenti.split(",") if a.monumenti else list(MONUMENTI)
    filtro_e = a.epoche.split(",") if a.epoche else list(EPOCHE)
    for x in set(filtro_m) - set(MONUMENTI) | set(filtro_e) - set(EPOCHE):
        print(f"⚠️  '{x}' non è in schede.json, ignorato")
    foto = trova_foto(a.foto, a.scegli)
    ordine = PRIMI + [m for m in MONUMENTI if m not in PRIMI]
    coppie = [(m, e) for m in ordine if m in filtro_m and m in foto for e in EPOCHE if e in filtro_e]

    a.cache.mkdir(parents=True, exist_ok=True)
    file_prompt = a.cache / "prompt_usati.json"
    usati = json.loads(file_prompt.read_text(encoding="utf-8")) if file_prompt.exists() else {}
    fatte = saltate = fallite = 0
    quota_finita = False
    for mid, epoca in coppie:
        oggi, storica = a.cache / f"{mid}_{epoca}_oggi.jpg", a.cache / f"{mid}_{epoca}.jpg"
        if oggi.exists() and storica.exists() and not a.rifai:
            print(f"⏭️  {mid} / {epoca}: già in cache")
            saltate += 1
            continue
        if a.prova:
            print(f"🔎 {mid} / {epoca} ← {foto[mid].name}\n   {prompt_da_schede(mid, epoca)}")
            continue
        print(f"🎨 {mid} / {epoca} ← {foto[mid].name}")
        inizio = time.monotonic()
        try:
            foto_jpeg = images.ridimensiona(foto[mid].read_bytes())
            prompt, fonte = ottieni_prompt(foto_jpeg, mid, epoca, a.senza_claude)
            dopo = images.genera(foto_jpeg, prompt)
        except Exception as errore:
            if re.search(r"zerogpu|quota", str(errore), re.IGNORECASE):
                print("\n🛑 Quota GPU finita: riprova più tardi o usa il notebook Colab (IMAGES_SPACE=...)")
                quota_finita = True
                break
            print(f"   ❌ errore: {type(errore).__name__}: {errore}")
            fallite += 1
            continue
        prima = Image.open(io.BytesIO(foto_jpeg))
        prima.save(oggi, quality=90)
        dopo.convert("RGB").resize(prima.size).save(storica, quality=90)  # come fa app.py
        usati[f"{mid}_{epoca}"] = {"prompt": prompt, "fonte": fonte, "foto": foto[mid].name}
        file_prompt.write_text(json.dumps(usati, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"   ✅ {time.monotonic() - inizio:.0f} s → {oggi}, {storica}")
        fatte += 1

    if a.prova:
        print(f"\nProva: {len(coppie) - saltate} coppie da generare, {saltate} già in cache.")
        return 0
    print(f"\nGenerate: {fatte} · saltate: {saltate} · fallite: {fallite}")
    print("Ricordati: git add cache/ && git commit && git push")
    return 1 if quota_finita else 0


if __name__ == "__main__":
    sys.exit(main())
