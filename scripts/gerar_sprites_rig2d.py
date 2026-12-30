"""Generate reusable transparent Rig 2D character sprites (closed, open, blink) for Paga e Não Chora.

Uses gemini-nano-banana-2.1 on pure flat magenta (#FF00FF) chroma-key (safe because Zé and Seu Jorge wear green),
then performs pure-Python Pillow BFS flood-fill removal + neighbor despill + uniform bottom-center alignment.
Outputs 9 RGBA PNGs (720x960) inside identidade-visual/sprites/ and a 3x3 contact sheet for visual QA.
"""

from __future__ import annotations

import base64
import io
import os
import sys
import time
from collections import deque
from pathlib import Path

from google import genai
from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from scripts.produzir_buffer_cloud import load_api_key

REF_IMAGE = BASE_DIR / "identidade-visual" / "personagens_oficiais.jpg"
SPRITES_DIR = BASE_DIR / "identidade-visual" / "sprites"
RAW_DIR = SPRITES_DIR / "_raw"
CONTACT_SHEET = Path("/Users/santiago/.gemini/antigravity/brain/4f2343a1-9042-4cfc-8e50-a0d5aefdb1f2/scratch/sprites_contact_sheet.png")

TARGET_W, TARGET_H = 720, 960

CHARACTERS = [
    {
        "key": "leao",
        "name": "Leão Sincericida",
        "desc": (
            "ONLY the character LEÃO SINCERICIDA (the smug charismatic lion wearing a dark-blue suit, red tie, "
            "white shirt, and small round glasses, holding a clipboard or gesturing with one paw) from the reference image. "
            "Show him standing facing three-quarters toward the viewer, from head to feet (full body centered with generous margin). "
            "Mouth CLOSED in a confident slight smirk, eyes OPEN and sharp."
        ),
    },
    {
        "key": "ze",
        "name": "Zé do Boleto",
        "desc": (
            "ONLY the character ZÉ DO BOLETO (the young messy-haired Brazilian man in a light-green t-shirt/polo, "
            "blue jeans, and flip-flops, holding a paper bill or gesturing expressively) from the reference image. "
            "Show him standing facing three-quarters toward the viewer, from head to feet (full body centered with generous margin). "
            "Mouth CLOSED in an expressive surprised/concerned look, eyes OPEN wide."
        ),
    },
    {
        "key": "jorge",
        "name": "Seu Jorge",
        "desc": (
            "ONLY the character SEU JORGE (the older mustached Brazilian grocery shop owner with a pencil behind his ear, "
            "striped polo shirt, and dark-green apron, holding a receipt/pen) from the reference image. "
            "Show him standing facing three-quarters toward the viewer, from head to feet (full body centered with generous margin). "
            "Mouth CLOSED in a nervous expressive look, eyes OPEN."
        ),
    },
]


def call_image_gen(client: genai.Client, prompt: str, ref_bytes: bytes, aspect: str = "3:4") -> bytes:
    ref_b64 = base64.b64encode(ref_bytes).decode("ascii")
    last_err = None
    for attempt in range(3):
        try:
            interaction = client.interactions.create(
                model="gemini-nano-banana-2.1",
                input=[
                    {"type": "text", "text": prompt},
                    {"type": "image", "data": ref_b64, "mime_type": "image/jpeg"},
                ],
                response_format={
                    "type": "image",
                    "aspect_ratio": aspect,
                    "image_size": "1K",
                },
            )
            return base64.b64decode(interaction.output_image.data)
        except Exception as exc:
            last_err = exc
            wait_s = 15 * (attempt + 1)
            print(f"  attempt {attempt + 1}/3 failed: {exc}; waiting {wait_s}s...", flush=True)
            time.sleep(wait_s)
    raise last_err or RuntimeError("Image generation failed")


def is_magenta_bg(r: int, g: int, b: int) -> bool:
    """Strict magenta detector safe for blue suits, green shirts, red ties, brown fur, and skin tones."""
    return r >= 145 and b >= 145 and g <= 135 and (r - g) >= 55 and (b - g) >= 55


def is_magenta_fringe(r: int, g: int, b: int) -> bool:
    """Looser detector for anti-aliased edge pixels touching removed magenta background."""
    return r >= 95 and b >= 95 and g <= 140 and (r - g) >= 28 and (b - g) >= 28


def chroma_key_magenta(im: Image.Image) -> Image.Image:
    """Remove connected #FF00FF background from border via BFS flood-fill + edge despill."""
    rgba = im.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    visited = bytearray(w * h)
    removed = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    def seed(x: int, y: int) -> None:
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, _ = px[x, y]
        if is_magenta_bg(r, g, b):
            visited[idx] = 1
            removed[idx] = 1
            q.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)

    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                idx = ny * w + nx
                if not visited[idx]:
                    r, g, b, _ = px[nx, ny]
                    if is_magenta_bg(r, g, b):
                        visited[idx] = 1
                        removed[idx] = 1
                        q.append((nx, ny))

    # Also remove isolated enclosed magenta gaps (e.g., between arm and torso / tail loop)
    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if not removed[idx]:
                r, g, b, _ = px[x, y]
                if r >= 185 and b >= 185 and g <= 90 and (r - g) >= 105 and (b - g) >= 105:
                    removed[idx] = 1

    # Clear background pixels
    for y in range(h):
        for x in range(w):
            if removed[y * w + x]:
                px[x, y] = (0, 0, 0, 0)

    # 2-pass edge cleanup + despill (kills pink halos on thick black comic ink outlines)
    for _pass in range(2):
        to_fade: list[tuple[int, int, int, int, int, int]] = []
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                if px[x, y][3] == 0:
                    continue
                touches_bg = (
                    px[x - 1, y][3] == 0
                    or px[x + 1, y][3] == 0
                    or px[x, y - 1][3] == 0
                    or px[x, y + 1][3] == 0
                )
                if not touches_bg:
                    continue
                r, g, b, a = px[x, y]
                if is_magenta_fringe(r, g, b):
                    # Darken/neutralize magenta bleed strongly toward ink edge
                    mag_strength = min(r - g, b - g)
                    if mag_strength >= 50:
                        to_fade.append((x, y, 0, 0, 0, 0))
                    else:
                        nr = min(r, max(g, (r + g) // 2))
                        nb = min(b, max(g, (b + g) // 2))
                        na = max(0, int(a * 0.45))
                        to_fade.append((x, y, nr, g, nb, na))
        for x, y, nr, ng, nb, na in to_fade:
            px[x, y] = (nr, ng, nb, na)

    return rgba


def align_character_states(states: dict[str, Image.Image]) -> dict[str, Image.Image]:
    """Crop all 3 states using their union alpha bbox and anchor bottom-center in TARGET_WxTARGET_H."""
    union_bbox = None
    for img in states.values():
        bbox = img.getbbox()
        if bbox is None:
            raise RuntimeError("Sprite ficou totalmente transparente após chroma-key!")
        if union_bbox is None:
            union_bbox = list(bbox)
        else:
            union_bbox[0] = min(union_bbox[0], bbox[0])
            union_bbox[1] = min(union_bbox[1], bbox[1])
            union_bbox[2] = max(union_bbox[2], bbox[2])
            union_bbox[3] = max(union_bbox[3], bbox[3])

    ux1, uy1, ux2, uy2 = union_bbox
    uw = max(1, ux2 - ux1)
    uh = max(1, uy2 - uy1)

    max_w = TARGET_W - 40
    max_h = TARGET_H - 36
    scale = min(max_w / uw, max_h / uh)
    nw = max(1, int(round(uw * scale)))
    nh = max(1, int(round(uh * scale)))
    paste_x = (TARGET_W - nw) // 2
    paste_y = TARGET_H - 12 - nh

    out: dict[str, Image.Image] = {}
    for st_name, img in states.items():
        cropped = img.crop((ux1, uy1, ux2, uy2)).resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (TARGET_W, TARGET_H), (0, 0, 0, 0))
        canvas.alpha_composite(cropped, (paste_x, paste_y))
        out[st_name] = canvas
    return out


def build_contact_sheet(all_sprites: dict[str, dict[str, Image.Image]], out_path: Path) -> None:
    cell_w, cell_h = 360, 480
    sheet = Image.new("RGB", (cell_w * 3, cell_h * 3), (18, 28, 48))
    draw = ImageDraw.Draw(sheet)

    # Dark-blue checkerboard makes any pink fringe or missing transparency scream immediately
    sq = 20
    for row_i, char_cfg in enumerate(CHARACTERS):
        ckey = char_cfg["key"]
        for col_i, st in enumerate(("closed", "open", "blink")):
            ox, oy = col_i * cell_w, row_i * cell_h
            for y in range(0, cell_h, sq):
                for x in range(0, cell_w, sq):
                    color = (26, 40, 68) if ((x // sq + y // sq) % 2 == 0) else (16, 26, 46)
                    draw.rectangle([(ox + x, oy + y), (ox + x + sq, oy + y + sq)], fill=color)
            sp = all_sprites[ckey][st].resize((cell_w, cell_h), Image.Resampling.LANCZOS)
            sheet.paste(sp, (ox, oy), sp)
            draw.rectangle([(ox, oy), (ox + cell_w - 1, oy + cell_h - 1)], outline=(245, 158, 11), width=2)
            draw.rectangle([(ox + 6, oy + 6), (ox + 165, oy + 32)], fill=(15, 23, 42))
            draw.text((ox + 14, oy + 12), f"{ckey}_{st}", fill=(252, 211, 77))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"Contact sheet saved -> {out_path}")


def main() -> None:
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    force_regen = "--force" in sys.argv[1:]
    only_chars = {a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--only=")}
    key_only = "--key-only" in sys.argv[1:]

    client = None if key_only else genai.Client(api_key=load_api_key(), http_options={"api_version": "v1beta"})
    ref_bytes = REF_IMAGE.read_bytes()

    all_sprites: dict[str, dict[str, Image.Image]] = {}

    for cfg in CHARACTERS:
        ckey = cfg["key"]
        raw_closed = RAW_DIR / f"{ckey}_closed.jpg"
        raw_open = RAW_DIR / f"{ckey}_open.jpg"
        raw_blink = RAW_DIR / f"{ckey}_blink.jpg"

        if not key_only and (not only_chars or ckey in only_chars):
            if force_regen or not raw_closed.exists():
                print(f"[{ckey}] Generating closed base sprite...", flush=True)
                p_closed = (
                    "2D hand-drawn editorial comic-book character sprite, EXACTLY matching the thick black ink outlines, "
                    "cel-shaded colors, proportions, and character design in the reference image. "
                    f"{cfg['desc']} "
                    "Isolated single character on a 100% solid flat pure neon magenta background (#FF00FF). "
                    "NO shadows on the floor, NO ground line, NO props on the floor, NO gradients, NO sparkles, NO text, NO borders."
                )
                raw_bytes = call_image_gen(client, p_closed, ref_bytes, aspect="3:4")
                Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(raw_closed, "JPEG", quality=95)
                print(f"  saved {raw_closed.name}", flush=True)
                time.sleep(6)

            closed_bytes = raw_closed.read_bytes()

            if force_regen or not raw_open.exists():
                print(f"[{ckey}] Generating open-mouth sprite...", flush=True)
                p_open = (
                    "EDIT this exact character sprite. Keep the EXACT same camera framing, body position, pose, hands, "
                    "clothes, outline thickness, lighting, colors, and 100% solid flat pure neon magenta background (#FF00FF). "
                    "Do NOT move or resize the body or head. Do NOT add shadows, floor, or text. "
                    "ONLY change the mouth: open the character's mouth wide and expressively as if speaking enthusiastically mid-sentence (showing a small bit of inside mouth/tongue/teeth in 2D comic style). Keep the eyes open exactly the same."
                )
                raw_bytes = call_image_gen(client, p_open, closed_bytes, aspect="3:4")
                Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(raw_open, "JPEG", quality=95)
                print(f"  saved {raw_open.name}", flush=True)
                time.sleep(6)

            if force_regen or not raw_blink.exists():
                print(f"[{ckey}] Generating blinking sprite...", flush=True)
                p_blink = (
                    "EDIT this exact character sprite. Keep the EXACT same camera framing, body position, pose, hands, "
                    "clothes, outline thickness, lighting, colors, and 100% solid flat pure neon magenta background (#FF00FF). "
                    "Do NOT move or resize the body or head. Do NOT add shadows, floor, or text. "
                    "ONLY close both eyes gently in a natural quick 2D comic blink (clean curved closed eyelid lines). Keep the mouth closed exactly the same."
                )
                raw_bytes = call_image_gen(client, p_blink, closed_bytes, aspect="3:4")
                Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(raw_blink, "JPEG", quality=95)
                print(f"  saved {raw_blink.name}", flush=True)
                time.sleep(6)

        print(f"[{ckey}] Chroma-keying & aligning 3 states...", flush=True)
        raw_imgs = {
            "closed": chroma_key_magenta(Image.open(raw_closed)),
            "open": chroma_key_magenta(Image.open(raw_open)),
            "blink": chroma_key_magenta(Image.open(raw_blink)),
        }
        aligned = align_character_states(raw_imgs)
        all_sprites[ckey] = aligned
        for st_name, sp_img in aligned.items():
            out_png = SPRITES_DIR / f"{ckey}_{st_name}.png"
            sp_img.save(out_png, format="PNG")
            print(f"  saved {out_png.name} ({out_png.stat().st_size} B)")

    build_contact_sheet(all_sprites, CONTACT_SHEET)
    print("ALL 9 RIG 2D SPRITES READY!")


if __name__ == "__main__":
    main()
