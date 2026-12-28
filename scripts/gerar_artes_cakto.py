"""Generate Cakto product cover (1000x1000) and checkout banner (1200x400) for Kit Sobrevivência 2027.

Uses headless Google Chrome to render crisp HTML/CSS comic cards with the official
channel characters, then converts PNG screenshots to high-quality JPEG via Pillow.
Cost: R$ 0,00.
"""

from __future__ import annotations

import base64
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "monetizacao" / "kit-2027" / "entregaveis"
HERO_IMG = ROOT / "identidade-visual" / "personagens_oficiais.jpg"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def img_data_uri(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Imagem ausente: {path}")
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_cover_html(hero_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1000px;
    height: 1000px;
    overflow: hidden;
    background: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Arial Black", Arial, sans-serif;
    color: #F8FAFC;
  }}
  .canvas {{
    position: relative;
    width: 1000px;
    height: 1000px;
    padding: 36px 40px 34px 40px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    background:
      radial-gradient(circle at 82% 14%, rgba(245, 158, 11, 0.22), transparent 44%),
      radial-gradient(circle at 12% 88%, rgba(245, 158, 11, 0.14), transparent 42%),
      linear-gradient(160deg, #0F172A 0%, #162038 55%, #0B1120 100%);
    border: 8px solid #F59E0B;
  }}
  .top-bar {{
    display: flex;
    justify-content: center;
    align-items: center;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: #F59E0B;
    color: #0F172A;
    font-weight: 900;
    font-size: 20px;
    letter-spacing: 0.9px;
    padding: 11px 26px;
    border-radius: 999px;
    border: 4px solid #0B1120;
    box-shadow: 0 5px 0 #0B1120;
    text-transform: uppercase;
  }}
  .hero-frame {{
    width: 100%;
    height: 492px;
    margin-top: 20px;
    border-radius: 22px;
    border: 5px solid #F59E0B;
    box-shadow: 0 10px 0 #0B1120;
    overflow: hidden;
    position: relative;
    background: #FAF6ED;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 10px 14px;
  }}
  .hero-frame img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    object-position: center;
    display: block;
  }}
  .title-block {{
    text-align: center;
    margin-top: 22px;
  }}
  .headline-top {{
    font-size: 76px;
    line-height: 0.95;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: -1.5px;
    text-transform: uppercase;
    text-shadow: 0 5px 0 #0B1120;
  }}
  .headline-sub {{
    margin-top: 10px;
    font-size: 46px;
    line-height: 1.02;
    font-weight: 900;
    color: #F59E0B;
    letter-spacing: -0.6px;
    text-transform: uppercase;
    text-shadow: 0 4px 0 #0B1120;
  }}
  .subtitle {{
    margin-top: 12px;
    font-size: 23px;
    font-weight: 600;
    color: #CBD5E1;
    letter-spacing: 0.2px;
  }}
  .badges {{
    margin-top: 16px;
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 14px;
  }}
  .badge {{
    background: #1E293B;
    border: 3px solid #F59E0B;
    border-radius: 14px;
    padding: 18px 10px;
    text-align: center;
    box-shadow: 0 5px 0 #0B1120;
  }}
  .badge .label {{
    font-size: 19px;
    font-weight: 900;
    color: #F8FAFC;
    line-height: 1.2;
    text-transform: uppercase;
  }}
  .badge .sub {{
    margin-top: 5px;
    font-size: 15px;
    font-weight: 700;
    color: #FCD34D;
  }}
  .footer {{
    margin-top: 18px;
    text-align: center;
    font-size: 17px;
    font-weight: 800;
    color: #94A3B8;
    letter-spacing: 0.8px;
    text-transform: uppercase;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div>
      <div class="top-bar">
        <div class="pill">PAGA E NÃO CHORA • ATUALIZADO 1º MAR/2027</div>
      </div>

      <div class="hero-frame">
        <img src="{hero_uri}" alt="Leão Sincericida, Zé do Boleto e Seu Jorge">
      </div>

      <div class="title-block">
        <div class="headline-top">KIT SOBREVIVÊNCIA</div>
        <div class="headline-sub">REFORMA TRIBUTÁRIA 2027</div>
        <div class="subtitle">Pós-STF e Prospera MEI explicados sem juridiquês</div>
      </div>
    </div>

    <div>
      <div class="badges">
        <div class="badge">
          <div class="label">GUIA ILUSTRADO</div>
          <div class="sub">PDF • 6 PÁGINAS</div>
        </div>
        <div class="badge">
          <div class="label">PLANILHA MEI</div>
          <div class="sub">TETO R$ 110 MIL</div>
        </div>
        <div class="badge">
          <div class="label">CHECKLIST</div>
          <div class="sub">1 PÁGINA • PF + PJ</div>
        </div>
      </div>
      <div class="footer">ACESSO IMEDIATO • GARANTIA 7 DIAS • @PAGAENAOCHORAOFICIAL</div>
    </div>
  </div>
</body>
</html>
"""


def build_banner_html(hero_uri: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1200px;
    height: 400px;
    overflow: hidden;
    background: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Arial Black", Arial, sans-serif;
    color: #F8FAFC;
  }}
  .banner {{
    width: 1200px;
    height: 400px;
    display: grid;
    grid-template-columns: 540px 1fr;
    gap: 32px;
    align-items: center;
    padding: 26px 36px 26px 26px;
    background:
      radial-gradient(circle at 86% 22%, rgba(245, 158, 11, 0.22), transparent 46%),
      linear-gradient(120deg, #0B1120 0%, #0F172A 50%, #162038 100%);
    border: 6px solid #F59E0B;
  }}
  .hero-frame {{
    width: 100%;
    height: 336px;
    border-radius: 18px;
    border: 4px solid #F59E0B;
    box-shadow: 0 8px 0 #090D16;
    overflow: hidden;
    background: #FAF6ED;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 8px 10px;
  }}
  .hero-frame img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    object-position: center;
    display: block;
  }}
  .copy {{
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 16px;
  }}
  .brand {{
    display: inline-block;
    align-self: flex-start;
    font-size: 16px;
    font-weight: 900;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: #FCD34D;
  }}
  .title {{
    font-size: 56px;
    line-height: 0.98;
    font-weight: 900;
    letter-spacing: -1.2px;
    color: #FFFFFF;
    text-transform: uppercase;
    text-shadow: 0 4px 0 #090D16;
  }}
  .title span {{
    color: #F59E0B;
  }}
  .subtitle {{
    font-size: 22px;
    line-height: 1.3;
    font-weight: 600;
    color: #E2E8F0;
  }}
  .pill {{
    display: inline-flex;
    align-self: flex-start;
    background: #F59E0B;
    color: #0F172A;
    font-size: 14px;
    font-weight: 900;
    letter-spacing: 0.4px;
    text-transform: uppercase;
    padding: 11px 20px;
    white-space: nowrap;
    border-radius: 999px;
    border: 3px solid #090D16;
    box-shadow: 0 4px 0 #090D16;
  }}
</style>
</head>
<body>
  <div class="banner">
    <div class="hero-frame">
      <img src="{hero_uri}" alt="Leão Sincericida, Zé do Boleto e Seu Jorge">
    </div>
    <div class="copy">
      <div class="brand">PAGA E NÃO CHORA • REFORMA TRIBUTÁRIA</div>
      <div class="title">KIT SOBREVIVÊNCIA <span>2027</span></div>
      <div class="subtitle">Guia Ilustrado + Planilha Google Sheets<br>(MEI R$ 110 mil) + Checklist Blindagem</div>
      <div class="pill">ACESSO IMEDIATO • GARANTIA 7 DIAS • ATUALIZADO PÓS-STF</div>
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
    hero_uri = img_data_uri(HERO_IMG)
    render_html_to_jpg(
        build_cover_html(hero_uri),
        1000,
        1000,
        OUT_DIR / "Kit_Sobrevivencia_2027_Capa_Cakto.jpg",
    )
    render_html_to_jpg(
        build_banner_html(hero_uri),
        1200,
        400,
        OUT_DIR / "Kit_Sobrevivencia_2027_Banner_Cakto.jpg",
    )


if __name__ == "__main__":
    main()
