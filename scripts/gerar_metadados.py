import glob
import json
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EPISODIOS_DIR = os.path.join(BASE_DIR, "episodios")


def parse_description_and_hashtags(raw_desc: str):
    """Separate body text from hashtags and ensure #Shorts is present."""
    raw_desc = (raw_desc or "").strip()
    lines = raw_desc.splitlines()
    body_lines = []
    found_tags = []

    for line in lines:
        stripped = line.strip()
        tags_in_line = re.findall(r"#\w+", stripped)
        # If a line consists solely of hashtags, keep it out of body_lines
        if tags_in_line and re.sub(r"#\w+|\s+", "", stripped) == "":
            found_tags.extend(tags_in_line)
        else:
            body_lines.append(line)
            if tags_in_line:
                found_tags.extend(tags_in_line)

    body = "\n".join(body_lines).strip()
    # Deduplicate hashtags preserving order
    seen = set()
    unique_tags = []
    for tag in found_tags:
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            unique_tags.append(tag)

    if "#shorts" not in seen:
        unique_tags.append("#Shorts")

    return body, " ".join(unique_tags)


def generate_metadata_for_episode(ep_dir: str) -> str:
    """Generate <episodio>.txt from roteiro.json inside ep_dir."""
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    if not os.path.exists(roteiro_path):
        raise FileNotFoundError(f"roteiro.json not found in {ep_dir}")

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    episodio = roteiro["episodio"]
    titulo = roteiro["titulo"].strip()
    fonte_legal = roteiro.get("fonte_legal", "").strip()
    raw_desc = roteiro.get("descricao", "").strip()

    body, hashtags = parse_description_and_hashtags(raw_desc)
    if not body:
        body = titulo

    legenda_completa = f"{titulo}\n\n{body}\n\n{hashtags}".strip()
    video_filename = f"{episodio}_v2_oficial.mp4"

    content = (
        f"TÍTULO:\n{titulo}\n\n"
        f"DESCRIÇÃO:\n{body}\n\n"
        f"HASHTAGS:\n{hashtags}\n\n"
        f"LEGENDA COMPLETA (Instagram / TikTok):\n{legenda_completa}\n\n"
        f"FONTE LEGAL:\n{fonte_legal}\n\n"
        f"ARQUIVO DE VÍDEO:\n{video_filename}\n"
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
