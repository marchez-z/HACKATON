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
In quel caso: aspettare domani (quota giornaliera), mettere più token nel .env (HF_TOKENS=hf_a,hf_b),
oppure avviare colab/chrono_lens_colab.ipynb
e mettere nel .env IMAGES_SPACE=https://xxxx.gradio.live (il link stampato dal notebook).
Con ogni coppia salva anche cache/<id>_<epoca>.json (l'analisi di Claude): la modalità esempi
dell'app lo usa per mostrare il testo senza rete. Per le coppie già presenti:
    python genera_cache.py --foto foto/ --solo-testi             # solo i .json, niente GPU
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


def salva_analisi(cache: Path, mid: str, epoca: str, analisi: dict) -> Path:
    """Il testo che l'app mostra per l'esempio in cache, così funziona anche senza rete."""
    percorso = cache / f"{mid}_{epoca}.json"
    percorso.write_text(json.dumps(analisi, ensure_ascii=False, indent=2), encoding="utf-8")
    return percorso


def ottieni_prompt(foto_jpeg: bytes, mid: str, epoca: str, senza_claude: bool) -> tuple[str, str, dict | None]:
    """(prompt, fonte, analisi di Claude o None). Se Claude fallisce si ripiega sulle schede."""
    if not senza_claude:
        try:
            import brain  # importato qui: senza chiave/proxy lo script funziona lo stesso
            # brain.analizza comprime già la foto per il proxy dell'hackathon (limite ~64 KB)
            analisi = brain.analizza(foto_jpeg, epoca)
            if analisi["monumento_id"] == "sconosciuto":
                print("   ⚠️  Claude non riconosce il monumento, uso le schede")
                return prompt_da_schede(mid, epoca), "schede", None
            if analisi["monumento_id"] != mid:
                print(f"   ℹ️  Claude ha riconosciuto '{analisi['monumento_id']}', uso comunque il suo prompt")
                return analisi["prompt_immagine"], "claude", None  # testo di un altro monumento: non salvarlo
            return analisi["prompt_immagine"], "claude", analisi
        except Exception as errore:
            print(f"   ⚠️  Claude non disponibile ({type(errore).__name__}: {errore}), uso le schede")
    return prompt_da_schede(mid, epoca), "schede", None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Genera le coppie prima/dopo in cache/ per la demo.")
    p.add_argument("--foto", type=Path, required=True, help="cartella con foto <id>_<n>.jpg")
    p.add_argument("--monumenti", help="es. pantheon,piazza_navona (default: tutti)")
    p.add_argument("--epoche", help="es. medioevo,ottocento (default: tutte)")
    p.add_argument("--scegli", type=int, help="usa la foto <id>_N invece della prima")
    p.add_argument("--senza-claude", action="store_true", help="prompt dalle schede, niente Claude")
    p.add_argument("--rifai", action="store_true", help="rigenera anche le coppie già presenti")
    p.add_argument("--prova", action="store_true", help="mostra cosa farebbe, nessuna chiamata di rete")
    p.add_argument("--solo-testi", action="store_true",
                   help="per le coppie già in cache scrive solo <id>_<epoca>.json con Claude, niente GPU")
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
    if a.solo_testi:
        return solo_testi(a.cache, coppie, a.rifai)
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
            prompt, fonte, analisi = ottieni_prompt(foto_jpeg, mid, epoca, a.senza_claude)
            dopo = images.genera(foto_jpeg, prompt)
        except Exception as errore:
            if re.search(r"zerogpu|quota", str(errore), re.IGNORECASE):
                print(f"\n🛑 {str(errore).splitlines()[0]}\n"
                      "   Le coppie già salvate restano. Riprova domani o usa il notebook Colab (IMAGES_SPACE=...)")
                quota_finita = True
                break
            print(f"   ❌ errore: {type(errore).__name__}: {errore}")
            fallite += 1
            continue
        prima = Image.open(io.BytesIO(foto_jpeg))
        prima.save(oggi, quality=90)
        dopo.convert("RGB").resize(prima.size).save(storica, quality=90)  # come fa app.py
        if analisi:
            salva_analisi(a.cache, mid, epoca, analisi)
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


def solo_testi(cache: Path, coppie: list[tuple[str, str]], rifai: bool) -> int:
    """Scrive <id>_<epoca>.json per le coppie già in cache, analizzando la foto _oggi salvata."""
    import brain
    fatti = 0
    for mid, epoca in coppie:
        oggi = cache / f"{mid}_{epoca}_oggi.jpg"
        if not (oggi.exists() and (cache / f"{mid}_{epoca}.jpg").exists()):
            continue
        if (cache / f"{mid}_{epoca}.json").exists() and not rifai:
            print(f"⏭️  {mid} / {epoca}: testo già in cache")
            continue
        try:
            analisi = brain.analizza(oggi.read_bytes(), epoca)
        except Exception as errore:
            print(f"   ❌ {mid} / {epoca}: {type(errore).__name__}: {errore}")
            continue
        if analisi["monumento_id"] != mid:
            print(f"   ❌ {mid} / {epoca}: Claude ha riconosciuto '{analisi['monumento_id']}', non salvo")
            continue
        print(f"📝 {mid} / {epoca} → {salva_analisi(cache, mid, epoca, analisi)}")
        fatti += 1
    print(f"\nTesti scritti: {fatti}. Ricordati: git add cache/ && git commit && git push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
