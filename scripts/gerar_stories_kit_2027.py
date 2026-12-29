"""Generate 3 Instagram Stories (1080x1920) and 1 Highlight cover (1080x1080) for Kit Sobrevivência 2027.

Matches the Paga e Não Chora visual identity (#0F172A navy, #F59E0B amber, #FAF6ED cream),
respecting Instagram Story top (220px) and bottom (260px) safe zones. Cost: R$ 0,00.
"""

from __future__ import annotations

import base64
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "monetizacao" / "kit-2027" / "entregaveis" / "stories"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

ALERT_IMG = ROOT / "episodios" / "ep26_toffoli_homologa_marco_2027" / "cenas" / "cena_01.jpg"
CHARS_IMG = ROOT / "identidade-visual" / "personagens_oficiais.jpg"
COVER_IMG = ROOT / "monetizacao" / "kit-2027" / "entregaveis" / "Kit_Sobrevivencia_2027_Capa_Cakto.jpg"
AVATAR_IMG = ROOT / "identidade-visual" / "avatar_canal.jpg"


def img_data_uri(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Imagem ausente: {path}")
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


BASE_STORY_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Arial Black", Arial, sans-serif;
    color: #F8FAFC;
  }
  .canvas {
    width: 1080px;
    height: 1920px;
    padding: 230px 64px 270px 64px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    align-items: center;
    background:
      radial-gradient(circle at 82% 16%, rgba(245, 158, 11, 0.22), transparent 44%),
      radial-gradient(circle at 14% 84%, rgba(245, 158, 11, 0.16), transparent 44%),
      linear-gradient(165deg, #0F172A 0%, #15213B 54%, #0B1120 100%);
    border: 10px solid #F59E0B;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: #F59E0B;
    color: #0F172A;
    font-weight: 900;
    font-size: 27px;
    letter-spacing: 0.9px;
    padding: 15px 34px;
    border-radius: 999px;
    border: 4px solid #0B1120;
    box-shadow: 0 6px 0 #0B1120;
    text-transform: uppercase;
    white-space: nowrap;
  }
  .bottom-cue {
    width: 100%;
    text-align: center;
    background: #1E293B;
    border: 4px solid #F59E0B;
    border-radius: 22px;
    padding: 24px 28px;
    font-size: 31px;
    font-weight: 900;
    color: #FCD34D;
    box-shadow: 0 8px 0 #0B1120;
    line-height: 1.25;
  }
  .progress {
    width: 100%;
    display: flex;
    justify-content: center;
    gap: 14px;
    margin-top: 18px;
  }
  .dot {
    width: 56px;
    height: 10px;
    border-radius: 999px;
    background: rgba(148, 163, 184, 0.35);
  }
  .dot.active {
    background: #F59E0B;
  }
"""


def build_story_1_html(alert_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
{BASE_STORY_CSS}
  .hero-wrap {{
    width: 100%;
    height: 690px;
    border-radius: 30px;
    border: 6px solid #F59E0B;
    box-shadow: 0 12px 0 #0B1120;
    overflow: hidden;
    background: #FAF6ED;
  }}
  .hero-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center top;
    display: block;
  }}
  .text-block {{
    width: 100%;
    text-align: center;
  }}
  .headline {{
    font-size: 68px;
    line-height: 1.02;
    font-weight: 900;
    color: #FFFFFF;
    text-transform: uppercase;
    letter-spacing: -1.4px;
    text-shadow: 0 6px 0 #0B1120;
  }}
  .headline span {{
    color: #F59E0B;
  }}
  .body-copy {{
    margin-top: 26px;
    font-size: 34px;
    line-height: 1.38;
    font-weight: 600;
    color: #E2E8F0;
    padding: 0 8px;
  }}
  .body-copy strong {{
    color: #FCD34D;
    font-weight: 800;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div style="text-align:center;">
      <div class="pill">PAGA E NÃO CHORA • ALERTA 2027</div>
      <div class="progress">
        <div class="dot active"></div><div class="dot"></div><div class="dot"></div>
      </div>
    </div>

    <div class="hero-wrap">
      <img src="{alert_uri}" alt="Alerta STF 1º de março de 2027">
    </div>

    <div class="text-block">
      <div class="headline">VOCÊ GANHOU <span>60 DIAS</span> DE FÔLEGO.</div>
      <div class="body-copy">
        O STF adiou a CBS e o Imposto do Pecado para <strong>1º de março de 2027</strong> — mas o Prospera MEI (teto <strong>R$ 110 mil</strong>) já vale em <strong>1º de janeiro</strong>.
      </div>
    </div>

    <div class="bottom-cue">Quem deixar pra última hora vai pagar mais caro 👉</div>
  </div>
</body>
</html>
"""


def build_story_2_html(chars_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
{BASE_STORY_CSS}
  .chars-wrap {{
    width: 100%;
    height: 360px;
    border-radius: 26px;
    border: 6px solid #F59E0B;
    box-shadow: 0 10px 0 #0B1120;
    overflow: hidden;
    background: #FAF6ED;
    padding: 10px 16px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .chars-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  }}
  .headline {{
    font-size: 56px;
    line-height: 1.05;
    font-weight: 900;
    color: #FFFFFF;
    text-transform: uppercase;
    text-align: center;
    letter-spacing: -1px;
    text-shadow: 0 5px 0 #0B1120;
  }}
  .headline span {{ color: #F59E0B; }}
  .cards {{
    width: 100%;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .card {{
    background: #1E293B;
    border: 4px solid #F59E0B;
    border-radius: 24px;
    padding: 26px 30px;
    box-shadow: 0 8px 0 #0B1120;
  }}
  .card-title {{
    font-size: 31px;
    font-weight: 900;
    color: #FCD34D;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }}
  .card-desc {{
    margin-top: 10px;
    font-size: 27px;
    line-height: 1.32;
    font-weight: 600;
    color: #E2E8F0;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div style="text-align:center;">
      <div class="pill">KIT SOBREVIVÊNCIA 2027</div>
      <div class="progress">
        <div class="dot"></div><div class="dot active"></div><div class="dot"></div>
      </div>
    </div>

    <div class="chars-wrap">
      <img src="{chars_uri}" alt="Zé do Boleto, Leão Sincericida e Seu Jorge">
    </div>

    <div class="headline">O QUE VEM NO <span>KIT COMPLETO</span></div>

    <div class="cards">
      <div class="card">
        <div class="card-title">1. Guia Ilustrado (PDF • 6 páginas)</div>
        <div class="card-desc">O que sobe/cai no bolso, Cesta Básica, Simples e Split Payment — sem juridiquês.</div>
      </div>
      <div class="card">
        <div class="card-title">2. Planilha Automática (Sheets + Excel)</div>
        <div class="card-desc">Raio-X do Bolso + Preço do Seu Jorge + Termômetro MEI (teto R$ 110 mil).</div>
      </div>
      <div class="card">
        <div class="card-title">3. Checklist Blindagem (1 página)</div>
        <div class="card-desc">Lista prática de marcar ✅ para CLT/PF e MEI/Comércio.</div>
      </div>
    </div>

    <div class="bottom-cue">Tudo pronto para usar em 15 minutos 👉</div>
  </div>
</body>
</html>
"""


def build_story_3_html(cover_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
{BASE_STORY_CSS}
  .cover-wrap {{
    width: 600px;
    height: 600px;
    border-radius: 30px;
    border: 6px solid #F59E0B;
    box-shadow: 0 14px 0 #0B1120;
    overflow: hidden;
    background: #0F172A;
  }}
  .cover-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .price-box {{
    width: 100%;
    background: #1E293B;
    border: 4px solid #F59E0B;
    border-radius: 28px;
    padding: 32px 28px;
    text-align: center;
    box-shadow: 0 10px 0 #0B1120;
  }}
  .old-price {{
    font-size: 32px;
    font-weight: 700;
    color: #94A3B8;
  }}
  .old-price s {{
    color: #F87171;
    font-weight: 800;
  }}
  .new-price {{
    margin-top: 8px;
    font-size: 86px;
    line-height: 1.0;
    font-weight: 900;
    color: #F59E0B;
    letter-spacing: -2px;
    text-shadow: 0 6px 0 #0B1120;
  }}
  .terms {{
    margin-top: 14px;
    font-size: 27px;
    font-weight: 700;
    color: #E2E8F0;
  }}
  .cta-pill {{
    width: 100%;
    text-align: center;
    background: #F59E0B;
    color: #0F172A;
    border: 5px solid #0B1120;
    border-radius: 26px;
    padding: 28px 26px;
    font-size: 38px;
    font-weight: 900;
    letter-spacing: 0.4px;
    text-transform: uppercase;
    box-shadow: 0 10px 0 #0B1120;
  }}
  .handle {{
    margin-top: 18px;
    font-size: 28px;
    font-weight: 800;
    color: #94A3B8;
    letter-spacing: 1px;
    text-align: center;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div style="text-align:center;">
      <div class="pill">ACESSO IMEDIATO • GARANTIA 7 DIAS</div>
      <div class="progress">
        <div class="dot"></div><div class="dot"></div><div class="dot active"></div>
      </div>
    </div>

    <div class="cover-wrap">
      <img src="{cover_uri}" alt="Capa Kit Sobrevivência Reforma Tributária 2027">
    </div>

    <div class="price-box">
      <div class="old-price">De <s>R$ 47,00</s> por apenas</div>
      <div class="new-price">R$ 29,90</div>
      <div class="terms">À vista no Pix ou cartão • Acesso vitalício</div>
    </div>

    <div style="width:100%;">
      <div class="cta-pill">👇 TOQUE NO LINK DA BIO 👇</div>
      <div class="handle">@PAGAENAOCHORAOFICIAL</div>
    </div>
  </div>
</body>
</html>
"""


def build_highlight_cover_html(avatar_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px;
    height: 1080px;
    overflow: hidden;
    background: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Arial Black", Arial, sans-serif;
  }}
  .canvas {{
    width: 1080px;
    height: 1080px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: radial-gradient(circle at center, #1E293B 0%, #0F172A 62%, #090D16 100%);
  }}
  .ring {{
    width: 780px;
    height: 780px;
    border-radius: 50%;
    border: 22px solid #F59E0B;
    box-shadow: 0 0 0 14px #0B1120;
    background: #0F172A;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 20px;
    padding: 40px;
  }}
  .avatar {{
    width: 300px;
    height: 300px;
    border-radius: 50%;
    border: 10px solid #F59E0B;
    overflow: hidden;
    background: #FAF6ED;
  }}
  .avatar img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .label-top {{
    font-size: 92px;
    line-height: 0.92;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: 2px;
    text-transform: uppercase;
  }}
  .label-year {{
    font-size: 108px;
    line-height: 0.9;
    font-weight: 900;
    color: #F59E0B;
    letter-spacing: 1px;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="ring">
      <div class="avatar">
        <img src="{avatar_uri}" alt="Leão Sincericida">
      </div>
      <div class="label-top">KIT</div>
      <div class="label-year">2027</div>
    </div>
  </div>
</body>
</html>
"""


def render_html_to_jpg(html_str: str, width: int, height: int, out_jpg: Path) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html_path = tmp / "art.html"
        png_path = tmp / "art.png"
        html_path.write_text(html_str, encoding="utf-8")

        cmd = [
            CHROME_BIN,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={width},{height}",
            f"--screenshot={png_path}",
            html_path.as_uri(),
        ]
        subprocess.run(cmd, check=True)

        img = Image.open(png_path).convert("RGB")
        if img.size != (width, height):
            img = img.crop((0, 0, width, height))
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_jpg, format="JPEG", quality=92, optimize=True)
        print(f"Generated {out_jpg.name}: {img.size}, {out_jpg.stat().st_size} bytes")


def main() -> None:
    alert_uri = img_data_uri(ALERT_IMG)
    chars_uri = img_data_uri(CHARS_IMG)
    cover_uri = img_data_uri(COVER_IMG)
    avatar_uri = img_data_uri(AVATAR_IMG)

    render_html_to_jpg(build_story_1_html(alert_uri), 1080, 1920, OUT_DIR / "Story_01_Alerta_Marco_2027.jpg")
    render_html_to_jpg(build_story_2_html(chars_uri), 1080, 1920, OUT_DIR / "Story_02_O_Que_Vem_No_Kit.jpg")
    render_html_to_jpg(build_story_3_html(cover_uri), 1080, 1920, OUT_DIR / "Story_03_Oferta_Link_Kit_2027.jpg")
    render_html_to_jpg(build_highlight_cover_html(avatar_uri), 1080, 1080, OUT_DIR / "Capa_Destaque_KIT_2027.jpg")


if __name__ == "__main__":
    main()
