import base64
import io
import json
import os
import sys
import time
from PIL import Image
from google import genai

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
REF_IMAGE_PATH = os.path.join(BASE_DIR, "identidade-visual", "personagens_oficiais.jpg")


def load_api_key() -> str:
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("GEMINI_API_KEY not found in environment or .env")


def main() -> None:
    ep_dir = os.path.abspath(sys.argv[1])
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    cenas_dir = os.path.join(ep_dir, "cenas")
    os.makedirs(cenas_dir, exist_ok=True)

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    prompts = roteiro.get("prompts_cenas", [])
    if not prompts:
        raise RuntimeError("roteiro.json has no 'prompts_cenas'")

    with open(REF_IMAGE_PATH, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode("ascii")

    client = genai.Client(api_key=load_api_key(), http_options={"api_version": "v1beta"})

    style_prefix = (
        "2D hand-drawn editorial comic-book illustration, matching the exact thick black ink outlines, "
        "warm cel-shaded palette, and character designs shown in the reference image (Zé do Boleto in green polo, "
        "Leão Sincericida lion in dark-blue suit and tie, Seu Jorge older grocery store owner in green apron). "
        "Vertical 9:16 composition. Strictly NO text, NO letters, NO numbers, NO speech bubbles. "
        "Keep the bottom 25% visually clean/uncluttered. Scene: "
    )

    for idx, scene_prompt in enumerate(prompts, start=1):
        out_jpg = os.path.join(cenas_dir, f"cena_{idx:02d}.jpg")
        if os.path.exists(out_jpg):
            print(f"Scene {idx}/{len(prompts)} already exists -> {out_jpg}")
            continue

        last_err = None
        for attempt in range(2):
            try:
                interaction = client.interactions.create(
                    model="gemini-nano-banana-2.1",
                    input=[
                        {"type": "text", "text": style_prefix + scene_prompt},
                        {"type": "image", "data": ref_b64, "mime_type": "image/jpeg"},
                    ],
                    response_format={
                        "type": "image",
                        "aspect_ratio": "9:16",
                        "image_size": "1K",
                    },
                )
                img_bytes = base64.b64decode(interaction.output_image.data)
                im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                im.save(out_jpg, format="JPEG", quality=92)
                print(f"Scene {idx}/{len(prompts)} saved -> {out_jpg}")
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                print(f"Scene {idx} attempt {attempt + 1} failed: {exc}")
                time.sleep(8)
        if last_err is not None:
            raise last_err


if __name__ == "__main__":
    main()
