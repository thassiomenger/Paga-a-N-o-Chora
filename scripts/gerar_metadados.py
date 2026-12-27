import glob
import json
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EPISODIOS_DIR = os.path.join(BASE_DIR, "episodios")


def parse_description_and_hashtags(raw_desc: str):
    """Separate body text from hashtags without forcing #Shorts into base tags."""
    raw_desc = (raw_desc or "").strip()
    lines = raw_desc.splitlines()
    body_lines = []
    found_tags = []

    for line in lines:
        stripped = line.strip()
        tags_in_line = re.findall(r"#\w+", stripped)
        if tags_in_line and re.sub(r"#\w+|\s+", "", stripped) == "":
            found_tags.extend(tags_in_line)
        else:
            body_lines.append(line)
            if tags_in_line:
                found_tags.extend(tags_in_line)

    body = "\n".join(body_lines).strip()
    seen = set()
    unique_tags = []
    for tag in found_tags:
        key = tag.lower()
        if key == "#shorts":
            continue
        if key not in seen:
            seen.add(key)
            unique_tags.append(tag)

    return body, unique_tags


def build_instagram_cta(roteiro: dict, titulo: str) -> str:
    """Return an engaging first-line question for Instagram Reels."""
    custom_cta = (roteiro.get("cta_comentario") or "").strip()
    if custom_cta:
        return custom_cta
    print(
        f"WARNING [{roteiro.get('episodio', titulo)}]: cta_comentario vazio — "
        "usando fallback baseado no titulo."
    )
    return f"{titulo} Qual a sua opinião sobre essa conta? Comenta aqui 👇"


def build_instagram_dm_cta(roteiro: dict) -> str:
    """Return a specific Direct-share trigger for Instagram Reels (Sends per Reach)."""
    custom_dm = (roteiro.get("cta_dm") or "").strip()
    if custom_dm:
        return custom_dm
    return "Envia no Direct pra quem precisa fazer essa conta antes de 1º de março!"


def build_tiktok_seo_paragraph(roteiro: dict, titulo: str, body: str = "") -> str:
    """Build a natural conversational Portuguese paragraph integrating body context and TikTok search keywords."""
    raw_kw = roteiro.get("palavras_busca_tiktok")
    kws = []
    if isinstance(raw_kw, list):
        kws = [str(k).strip() for k in raw_kw if str(k).strip()]
    elif isinstance(raw_kw, str) and raw_kw.strip():
        kws = [k.strip() for k in raw_kw.split("|") if k.strip()]
    if not kws:
        kws = ["Reforma Tributária 2027", "impostos no Brasil"]

    clean_body = " ".join((body or "").split()).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_body) if s.strip()]
    snippet = " ".join(sentences[:2]) if sentences else titulo

    kw_text = ", ".join(kws[:3])
    if "março" not in snippet.lower() and "marco" not in snippet.lower():
        date_note = "Com a virada adiada pelo STF para 1º de março de 2027, vale entender o impacto real no seu bolso."
    else:
        date_note = "Entenda na prática o impacto real no seu bolso."
    return f"{snippet} {date_note} (Busca: {kw_text})"


def generate_metadata_for_episode(ep_dir: str) -> str:
    """Generate <episodio>.txt from roteiro.json inside ep_dir with distinct per-platform blocks."""
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    if not os.path.exists(roteiro_path):
        raise FileNotFoundError(f"roteiro.json not found in {ep_dir}")

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    episodio = roteiro["episodio"]
    titulo = roteiro["titulo"].strip()
    if len(titulo) > 55:
        print(f"WARNING [{episodio}]: titulo com {len(titulo)} chars (>55); pode cortar no feed mobile.")
    if not (roteiro.get("gancho_topo") or "").strip():
        print(f"WARNING [{episodio}]: gancho_topo vazio — adicione manchete curta de 2 a 4 palavras para capa e topo.")
    fonte_legal = roteiro.get("fonte_legal", "").strip()
    raw_desc = roteiro.get("descricao", "").strip()

    body, base_tags = parse_description_and_hashtags(raw_desc)
    if not body:
        body = titulo

    yt_tags_list = list(base_tags[:4]) + ["#Shorts"]
    yt_tags = " ".join(yt_tags_list)
    ig_tt_tags = " ".join(base_tags[:5]) if base_tags else "#ReformaTributaria2027 #Impostos #EconomiaBrasil #PagaENaoChora"

    yt_block = f"{titulo}\n\n{body}\n\n{yt_tags}".strip()

    ig_cta = build_instagram_cta(roteiro, titulo)
    ig_dm = build_instagram_dm_cta(roteiro)
    ig_block = f"{ig_cta}\n\n{ig_dm}\n\n{ig_tt_tags}".strip()

    tt_seo = build_tiktok_seo_paragraph(roteiro, titulo, body)
    tt_block = f"{titulo}\n\n{tt_seo}\n\nSalva esse vídeo pra conferir antes de 1º de março! {ig_tt_tags}".strip()

    video_filename = f"{episodio}_v2_oficial.mp4"

    content = (
        f"TÍTULO:\n{titulo}\n\n"
        f"DESCRIÇÃO:\n{body}\n\n"
        f"HASHTAGS (YouTube Shorts):\n{yt_tags}\n\n"
        f"YOUTUBE SHORTS:\n{yt_block}\n\n"
        f"INSTAGRAM REELS:\n{ig_block}\n\n"
        f"TIKTOK:\n{tt_block}\n\n"
        f"FONTE LEGAL:\n{fonte_legal}\n\n"
        f"ARQUIVO DE VÍDEO:\n{video_filename}\n"
        f"VARIANTES POR REDE:\n{episodio}_yt.mp4 | {episodio}_ig.mp4 | {episodio}_tt.mp4\n"
    )

    out_path = os.path.join(ep_dir, f"{episodio}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)

    return out_path


def main():
    args = sys.argv[1:]
    if not args:
        print("Uso: python scripts/gerar_metadados.py --all | <pasta_episodio> [...]")
        sys.exit(1)

    if "--all" in args:
        ep_dirs = sorted(
            p for p in glob.glob(os.path.join(EPISODIOS_DIR, "ep*")) if os.path.isdir(p)
        )
    else:
        ep_dirs = args

    for ep_dir in ep_dirs:
        out_path = generate_metadata_for_episode(ep_dir)
        print(f"OK -> {out_path} ({os.path.getsize(out_path)} bytes)")


if __name__ == "__main__":
    main()
