"""Generate final ready-to-upload Cakto deliverables for Kit Sobrevivência 2027 (cost R$ 0,00).

Produces inside monetizacao/kit-2027/entregaveis/:
  1. Kit_Sobrevivencia_2027_Guia_Ilustrado.pdf
  2. Kit_Sobrevivencia_2027_Checklist_Blindagem.pdf (1 single A4 page)
  3. Calculadora_2027_Paga_e_Nao_Chora.xlsx (3 styled tabs with formulas)
"""

from __future__ import annotations

import base64
import html
import os
import re
import subprocess
import tempfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
KIT_DIR = ROOT / "monetizacao" / "kit-2027"
OUT_DIR = KIT_DIR / "entregaveis"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

ILLUSTRATIONS = {
    "capa": ROOT / "identidade-visual" / "personagens_oficiais.jpg",
    "avatar": ROOT / "identidade-visual" / "avatar_canal.jpg",
    "parte1": ROOT / "episodios" / "ep26_toffoli_homologa_marco_2027" / "cenas" / "cena_01.jpg",
    "parte2": ROOT / "episodios" / "ep02_cesta_basica_carne" / "cenas" / "cena_01.jpg",
    "parte3": ROOT / "episodios" / "ep12_mei_reforma_2027" / "cenas" / "cena_01.jpg",
    "parte4": ROOT / "episodios" / "ep12_mei_reforma_2027" / "cenas" / "cena_04.jpg",
    "parte5": ROOT / "episodios" / "ep06_imposto_na_nota_fiscal" / "cenas" / "cena_01.jpg",
}


def img_data_uri(path: Path) -> str:
    """Read a local image and return a base64 data URI for Chrome PDF rendering."""
    if not path.is_file():
        raise FileNotFoundError(f"Imagem ausente: {path}")
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def inline_md(text: str) -> str:
    """Convert minimal inline markdown (**bold**, *italic*, `code`) safely to HTML."""
    esc = html.escape(text)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*(.+?)\*", r"<em>\1</em>", esc)
    esc = re.sub(r"`(.+?)`", r"<code>\1</code>", esc)
    return esc


def char_class(speaker: str) -> str:
    s = speaker.lower()
    if "leão" in s or "leao" in s:
        return "char-leao"
    if "zé" in s or "ze" in s:
        return "char-ze"
    return "char-jorge"


def char_badge(speaker: str) -> str:
    s = speaker.lower()
    if "leão" in s or "leao" in s:
        return "🦁"
    if "zé" in s or "ze" in s:
        return "🧾"
    return "🛒"


SCENE_CAPTIONS = {
    "parte1": "Novo calendário da Reforma Tributária: fôlego em jan/fev e cobrança efetiva em 1º de março de 2027.",
    "parte2": "Zé do Boleto: o que alivia na Cesta Básica e o que aperta nas compras do mês.",
    "parte3": "Seu Jorge: novidades do Prospera MEI (R$ 110 mil) e cuidados no Simples Nacional.",
    "parte4": "Leão Sincericida e o Split Payment: por que separar conta PF e PJ virou regra de sobrevivência.",
    "parte5": "Os 7 erros mais comuns no mercadinho e no bolso antes da virada de 1º de março.",
}


def render_guia_body_html(md_text: str) -> str:
    """Convert 01_guia_ilustrado_2027.md into styled editorial comic HTML sections."""
    lines = md_text.splitlines()
    out: list[str] = []
    part_idx = 0
    in_ul = False
    in_quote = False
    quote_lines: list[str] = []
    skip_header = True  # Title/subtitle rendered on dedicated cover page
    in_intro_box = False

    def close_lists() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def flush_quote() -> None:
        nonlocal in_quote, quote_lines
        if in_quote:
            joined = "<br>".join(inline_md(q) for q in quote_lines)
            out.append(f'<div class="callout">{joined}</div>')
            in_quote = False
            quote_lines = []

    for raw in lines:
        line = raw.strip()

        if skip_header:
            if line.startswith("### Antes de começar"):
                skip_header = False
                in_intro_box = True
                out.append('<div class="intro-box"><h3 class="sub-title" style="margin-top:0;">Antes de começar: quem vai te guiar aqui</h3>')
            continue

        if not line:
            close_lists()
            flush_quote()
            continue

        if line == "---":
            close_lists()
            flush_quote()
            if in_intro_box:
                out.append("</div>")
                in_intro_box = False
            continue

        if line.startswith("[ILUSTRAÇÃO:"):
            close_lists()
            flush_quote()
            part_idx += 1
            key = f"parte{part_idx}"
            if key in ILLUSTRATIONS:
                uri = img_data_uri(ILLUSTRATIONS[key])
                cap = SCENE_CAPTIONS.get(key, "")
                out.append(
                    f'<figure class="scene-figure">'
                    f'<div class="scene-img-wrap"><img src="{uri}" alt="{html.escape(cap)}" /></div>'
                    f'<figcaption>{html.escape(cap)}</figcaption>'
                    f"</figure>"
                )
            continue

        if line.startswith(">"):
            close_lists()
            in_quote = True
            qtext = line.lstrip(">").strip()
            if qtext:
                quote_lines.append(qtext)
            continue
        else:
            flush_quote()

        if line.startswith("## "):
            close_lists()
            if in_intro_box:
                out.append("</div>")
                in_intro_box = False
            title = line[3:].strip()
            # Keep Parte 1 together with the compact intro card on Page 2
            if part_idx >= 1:
                out.append('<div class="part-break"></div>')
            out.append(f'<h2 class="part-title">{inline_md(title)}</h2>')
            continue

        if line.startswith("### "):
            close_lists()
            out.append(f'<h3 class="sub-title">{inline_md(line[4:].strip())}</h3>')
            continue

        # Character dialogue line: **Leão Sincericida:** "..."
        dlg = re.match(r"^\*\*([^*]+?):\*\*\s*(.+)$", line)
        if dlg and any(k in dlg.group(1).lower() for k in ("leão", "zé", "seu jorge", "dica do")):
            close_lists()
            speaker, speech = dlg.group(1).strip(), dlg.group(2).strip()
            cls = char_class(speaker)
            ico = char_badge(speaker)
            out.append(
                f'<div class="dialogue {cls}">'
                f'<div class="speaker">{ico} {html.escape(speaker)}</div>'
                f'<div class="speech">{inline_md(speech)}</div>'
                f"</div>"
            )
            continue

        # Unordered bullet (including 1-level indented sub-bullet)
        if raw.lstrip().startswith("- "):
            is_sub = raw.startswith("  ")
            if not in_ul:
                out.append('<ul class="styled-list">')
                in_ul = True
            cls = ' class="sub-item"' if is_sub else ""
            out.append(f"<li{cls}>{inline_md(raw.lstrip()[2:].strip())}</li>")
            continue

        # Ordered item rendered with explicit badge number so sub-bullets never reset numbering to 1.
        ol_m = re.match(r"^(\d+)\.\s+(.+)$", line)
        if ol_m:
            close_lists()
            num, txt = ol_m.group(1), ol_m.group(2).strip()
            out.append(
                f'<div class="num-item">'
                f'<span class="num-badge">{num}</span>'
                f'<div class="num-txt">{inline_md(txt)}</div>'
                f"</div>"
            )
            continue

        close_lists()
        if line.startswith("*Aviso importante:"):
            out.append(f'<div class="legal-note">{inline_md(line)}</div>')
        else:
            out.append(f"<p>{inline_md(line)}</p>")

    close_lists()
    flush_quote()
    if in_intro_box:
        out.append("</div>")
    return "\n".join(out)


def render_pdf_with_chrome(html_content: str, out_pdf: Path) -> None:
    """Write HTML to a temp file and print cleanly to PDF using local headless Google Chrome."""
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_content)
        tmp_html = Path(tf.name)
    try:
        cmd = [
            CHROME_BIN,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            f"file://{tmp_html}",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not out_pdf.is_file() or out_pdf.stat().st_size == 0:
            raise RuntimeError(f"Chrome PDF falhou ({res.returncode}): {res.stderr[:800]}")
    finally:
        tmp_html.unlink(missing_ok=True)


def build_guia_pdf() -> Path:
    md_path = KIT_DIR / "01_guia_ilustrado_2027.md"
    md_text = md_path.read_text(encoding="utf-8")
    if "[LINK_" in md_text:
        raise ValueError("01_guia_ilustrado_2027.md ainda contém placeholder [LINK_*]!")

    cover_uri = img_data_uri(ILLUSTRATIONS["capa"])
    body_html = render_guia_body_html(md_text)

    doc = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<title>Kit Sobrevivência Reforma Tributária 2027 — Paga e Não Chora</title>
<style>
  @page {{
    size: A4;
    margin: 10mm 12mm 13mm 12mm;
    @bottom-left {{
      content: "Paga e Não Chora · @pagaenaochoraoficial";
      font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
      font-size: 8pt;
      color: #6B7280;
    }}
    @bottom-right {{
      content: "Página " counter(page) " de " counter(pages);
      font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
      font-size: 8pt;
      font-weight: 700;
      color: #1B3B6F;
    }}
  }}
  @page :first {{
    margin: 0;
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    font-size: 9.0pt;
    line-height: 1.33;
    color: #18181B;
    background: #FFFFFF;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  /* COVER */
  .cover {{
    width: 210mm;
    height: 297mm;
    background: #F7F3E9;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: space-between;
    padding: 18mm 16mm 16mm 16mm;
    page-break-after: always;
    border: 8px solid #18181B;
  }}
  .brand-pill {{
    background: #FFD100;
    color: #18181B;
    font-weight: 900;
    font-size: 12pt;
    letter-spacing: 0.08em;
    padding: 7px 20px;
    border: 3px solid #18181B;
    border-radius: 999px;
    box-shadow: 4px 4px 0 #18181B;
  }}
  .cover-head {{ text-align: center; margin-top: 6mm; }}
  .cover-head h1 {{
    font-size: 30pt;
    line-height: 1.08;
    font-weight: 900;
    color: #1B3B6F;
    margin: 10px 0 10px 0;
    text-transform: uppercase;
  }}
  .cover-head .accent {{ color: #E63946; }}
  .cover-head p.subtitle {{
    font-size: 13pt;
    font-weight: 700;
    color: #18181B;
    margin: 0 auto;
    max-width: 155mm;
  }}
  .update-badge {{
    display: inline-block;
    margin-top: 12px;
    background: #E63946;
    color: #FFFFFF;
    font-weight: 800;
    font-size: 9.5pt;
    letter-spacing: 0.04em;
    padding: 6px 16px;
    border-radius: 8px;
    border: 2.5px solid #18181B;
  }}
  .cover-img-frame {{
    width: 162mm;
    border: 5px solid #18181B;
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 8px 8px 0 #18181B;
    background: #FFFFFF;
  }}
  .cover-img-frame img {{
    width: 100%;
    height: auto;
    display: block;
  }}
  .cover-footer {{
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: #1B3B6F;
    color: #FFFFFF;
    padding: 10px 18px;
    border-radius: 12px;
    border: 3px solid #18181B;
    font-size: 9.8pt;
    font-weight: 700;
  }}
  .cover-footer span.hl {{ color: #FFD100; }}

  /* CONTENT */
  .content {{ padding: 0; }}
  .part-break {{ break-before: page; page-break-before: always; }}
  h2.part-title {{
    background: #1B3B6F;
    color: #FFD100;
    font-size: 13.8pt;
    font-weight: 900;
    padding: 7px 14px;
    border-radius: 9px;
    border: 2.5px solid #18181B;
    box-shadow: 3px 3px 0 #18181B;
    margin: 0 0 8px 0;
    line-height: 1.18;
    break-after: avoid;
  }}
  h3.sub-title {{
    font-size: 10.6pt;
    font-weight: 900;
    color: #1B3B6F;
    border-left: 4px solid #FFD100;
    padding-left: 8px;
    margin: 9px 0 5px 0;
    break-after: avoid;
  }}
  p {{ margin: 0 0 5px 0; }}
  ul.styled-list {{
    margin: 2px 0 6px 0;
    padding-left: 18px;
  }}
  ul.styled-list li {{
    margin-bottom: 3px;
    break-inside: avoid;
  }}
  ul.styled-list li.sub-item {{
    margin-left: 26px;
    list-style-type: circle;
    font-size: 8.9pt;
    color: #27272A;
  }}
  .num-item {{
    display: flex;
    align-items: flex-start;
    gap: 8px;
    margin: 4px 0 3px 0;
    break-inside: avoid;
  }}
  .num-badge {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 19px;
    height: 19px;
    border-radius: 50%;
    background: #1B3B6F;
    color: #FFD100;
    font-weight: 900;
    font-size: 8.4pt;
    border: 1.5px solid #18181B;
    margin-top: 1px;
    flex-shrink: 0;
  }}
  .num-txt {{ flex: 1; font-size: 9.2pt; line-height: 1.35; }}
  .scene-figure {{
    margin: 6px auto 8px auto;
    text-align: center;
    break-inside: avoid;
  }}
  .scene-img-wrap {{
    width: 100%;
    max-width: 118mm;
    height: 45mm;
    margin: 0 auto;
    border: 3px solid #18181B;
    border-radius: 10px;
    overflow: hidden;
    box-shadow: 4px 4px 0 #18181B;
    background: #F7F3E9;
  }}
  .scene-img-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 22%;
    display: block;
  }}
  .scene-figure figcaption {{
    font-size: 7.7pt;
    color: #52525B;
    margin-top: 3px;
    font-style: italic;
  }}
  .dialogue {{
    border: 2px solid #18181B;
    border-radius: 8px;
    padding: 6px 10px;
    margin: 5px 0;
    break-inside: avoid;
    box-shadow: 2px 2px 0 #18181B;
  }}
  .dialogue .speaker {{
    font-size: 8.2pt;
    font-weight: 900;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 2px;
  }}
  .dialogue .speech {{ font-size: 9.1pt; line-height: 1.34; }}
  .char-leao {{ background: #EFF6FF; border-left: 6px solid #1B3B6F; }}
  .char-leao .speaker {{ color: #1B3B6F; }}
  .char-ze {{ background: #F0FDF4; border-left: 6px solid #2E7D32; }}
  .char-ze .speaker {{ color: #2E7D32; }}
  .char-jorge {{ background: #FFFBEB; border-left: 6px solid #D97706; }}
  .char-jorge .speaker {{ color: #B45309; }}
  .callout {{
    background: #FEF9C3;
    border: 2px solid #18181B;
    border-left: 6px solid #E63946;
    border-radius: 8px;
    padding: 7px 11px;
    margin: 6px 0;
    font-size: 8.9pt;
    line-height: 1.34;
    break-inside: avoid;
  }}
  .legal-note {{
    margin-top: 10px;
    padding: 8px 11px;
    background: #F4F4F5;
    border: 1.5px solid #D4D4D8;
    border-radius: 8px;
    font-size: 8pt;
    color: #52525B;
    break-inside: avoid;
  }}
  .intro-box {{
    background: #F7F3E9;
    border: 2.5px solid #18181B;
    border-radius: 10px;
    padding: 8px 12px;
    margin-bottom: 10px;
    box-shadow: 3px 3px 0 #18181B;
    font-size: 8.9pt;
  }}
  .intro-box ul.styled-list {{ margin-bottom: 0; }}
  code {{
    background: #F4F4F5;
    padding: 1px 4px;
    border-radius: 4px;
    font-size: 9.4pt;
  }}
</style>
</head>
<body>
  <section class="cover">
    <div class="brand-pill">PAGA E NÃO CHORA</div>
    <div class="cover-head">
      <h1>Kit Sobrevivência<br><span class="accent">Reforma Tributária 2027</span></h1>
      <p class="subtitle">Guia Curto Ilustrado: O Que Muda no Seu Bolso e no Seu MEI — Sem Juridiquês e Sem Enrolação</p>
      <div class="update-badge">ATUALIZADO: 1º DE MARÇO DE 2027 (STF) + MEI R$ 110 MIL (LC 238/2026)</div>
    </div>
    <div class="cover-img-frame">
      <img src="{cover_uri}" alt="Leão Sincericida, Zé do Boleto e Seu Jorge" />
    </div>
    <div class="cover-footer">
      <span>Leitura rápida para celular · 12 a 15 min</span>
      <span class="hl">@pagaenaochoraoficial</span>
    </div>
  </section>
  <main class="content">
    {body_html}
  </main>
</body>
</html>
"""
    out_pdf = OUT_DIR / "Kit_Sobrevivencia_2027_Guia_Ilustrado.pdf"
    render_pdf_with_chrome(doc, out_pdf)
    return out_pdf


def build_checklist_pdf() -> Path:
    md_path = KIT_DIR / "03_checklist_blindagem_2027.md"
    md_text = md_path.read_text(encoding="utf-8")
    if "[LINK_" in md_text:
        raise ValueError("03_checklist_blindagem_2027.md ainda contém placeholder [LINK_*]!")

    avatar_uri = img_data_uri(ILLUSTRATIONS["avatar"])

    lado_a: list[str] = []
    lado_b: list[str] = []
    cur: list[str] | None = None
    for raw in md_text.splitlines():
        line = raw.strip()
        if line.startswith("## Lado A"):
            cur = lado_a
            continue
        if line.startswith("## Lado B"):
            cur = lado_b
            continue
        if line.startswith("- [ ] ") and cur is not None:
            cur.append(line[6:].strip())

    def render_items(items: list[str]) -> str:
        chunks = []
        for it in items:
            chunks.append(
                f'<div class="check-row"><span class="box"></span>'
                f'<span class="txt">{inline_md(it)}</span></div>'
            )
        return "\n".join(chunks)

    doc = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<title>Checklist Blindagem 2027 — Paga e Não Chora</title>
<style>
  @page {{ size: A4; margin: 9mm 10mm 9mm 10mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    color: #18181B;
    background: #FFFFFF;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .page {{
    background: #F7F3E9;
    border: 4px solid #18181B;
    border-radius: 14px;
    padding: 10px 14px 10px 14px;
    height: 277mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .hdr {{
    display: flex;
    align-items: center;
    gap: 12px;
    background: #1B3B6F;
    color: #FFFFFF;
    border: 3px solid #18181B;
    border-radius: 10px;
    padding: 8px 12px;
    box-shadow: 3px 3px 0 #18181B;
  }}
  .hdr img {{
    width: 48px;
    height: 48px;
    border-radius: 50%;
    border: 2.5px solid #FFD100;
    object-fit: cover;
    flex-shrink: 0;
  }}
  .hdr-text h1 {{
    margin: 0;
    font-size: 16pt;
    font-weight: 900;
    color: #FFD100;
    line-height: 1.1;
  }}
  .hdr-text p {{
    margin: 2px 0 0 0;
    font-size: 8.8pt;
    color: #F4F4F5;
  }}
  .badge-right {{
    margin-left: auto;
    background: #E63946;
    color: #FFFFFF;
    font-weight: 900;
    font-size: 7.8pt;
    padding: 5px 9px;
    border-radius: 6px;
    border: 2px solid #18181B;
    text-align: center;
    line-height: 1.25;
  }}
  .card {{
    background: #FFFFFF;
    border: 2.5px solid #18181B;
    border-radius: 10px;
    padding: 8px 11px;
    box-shadow: 3px 3px 0 #18181B;
    margin-top: 8px;
  }}
  .card-title {{
    font-size: 10.6pt;
    font-weight: 900;
    padding: 4px 10px;
    border-radius: 6px;
    border: 2px solid #18181B;
    margin-bottom: 6px;
    display: inline-block;
  }}
  .lado-a .card-title {{ background: #DCFCE7; color: #166534; }}
  .lado-b .card-title {{ background: #FEF3C7; color: #92400E; }}
  .check-row {{
    display: flex;
    align-items: flex-start;
    gap: 8px;
    padding: 4.5px 0;
    border-bottom: 1px dashed #E4E4E7;
    font-size: 8.65pt;
    line-height: 1.33;
  }}
  .check-row:last-child {{ border-bottom: none; }}
  .box {{
    width: 13px;
    height: 13px;
    min-width: 13px;
    border: 2px solid #18181B;
    border-radius: 3px;
    margin-top: 2px;
    background: #FFF9C4;
  }}
  .ftr {{
    margin-top: 8px;
    background: #FFD100;
    border: 2.5px solid #18181B;
    border-radius: 8px;
    padding: 7px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 8.7pt;
    font-weight: 800;
    color: #18181B;
  }}
  .ftr small {{ font-weight: 600; font-size: 8pt; }}
</style>
</head>
<body>
  <div class="page">
    <div>
      <div class="hdr">
        <img src="{avatar_uri}" alt="Paga e Não Chora" />
        <div class="hdr-text">
          <h1>Checklist Blindagem 2027</h1>
          <p>1 página para imprimir ou salvar no celular · Faça 2 itens por dia nesta semana</p>
        </div>
        <div class="badge-right">PÓS-STF:<br>1º/MAR/2027</div>
      </div>

      <section class="card lado-a">
        <div class="card-title">🧾 Lado A — Pessoa Física, CLT e Família (Zé do Boleto)</div>
        {render_items(lado_a)}
      </section>

      <section class="card lado-b">
        <div class="card-title">🛒 Lado B — MEI, Autônomo e Pequeno Comércio (Seu Jorge)</div>
        {render_items(lado_b)}
      </section>
    </div>

    <div class="ftr">
      <span>🎯 Meta da semana: pelo menos 5 quadradinhos marcados! Quem se organiza antes paga menos susto depois.</span>
      <small>@pagaenaochoraoficial</small>
    </div>
  </div>
</body>
</html>
"""
    out_pdf = OUT_DIR / "Kit_Sobrevivencia_2027_Checklist_Blindagem.pdf"
    render_pdf_with_chrome(doc, out_pdf)
    return out_pdf


def build_calculadora_xlsx() -> Path:
    wb = Workbook()

    # Palette & reusable styles
    navy_fill = PatternFill("solid", fgColor="1B3B6F")
    sub_fill = PatternFill("solid", fgColor="FFD100")
    input_fill = PatternFill("solid", fgColor="FFF9C4")
    total_fill = PatternFill("solid", fgColor="E2E8F0")
    res_hdr_fill = PatternFill("solid", fgColor="2E7D32")
    soft_green = PatternFill("solid", fgColor="ECFDF5")
    soft_amber = PatternFill("solid", fgColor="FFFBEB")
    thin = Side(border_style="thin", color="18181B")
    med = Side(border_style="medium", color="18181B")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    border_hdr = Border(left=med, right=med, top=med, bottom=med)

    f_title = Font(name="Arial", size=13, bold=True, color="FFFFFF")
    f_hdr = Font(name="Arial", size=10, bold=True, color="18181B")
    f_hdr_w = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    f_body = Font(name="Arial", size=10, bold=False, color="18181B")
    f_bold = Font(name="Arial", size=10, bold=True, color="18181B")
    f_note = Font(name="Arial", size=9, italic=True, color="52525B")

    cur_fmt = '"R$" #,##0.00'
    pct_fmt = "0.0%"

    # ---------------- Tab 1: Raio-X do Bolso (Zé) ----------------
    ws1 = wb.active
    ws1.title = "1. Raio-X do Bolso (Zé)"
    ws1.merge_cells("A1:F1")
    ws1["A1"] = "RAIO-X DO BOLSO 2027 (ZÉ DO BOLETO) — PREENCHA SÓ AS CÉLULAS AMARELAS (COLUNA B)"
    ws1["A1"].fill = navy_fill
    ws1["A1"].font = f_title
    ws1["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[1].height = 28

    headers1 = [
        "Categoria de Gasto",
        "Gasto Mensal Atual (R$)",
        "Impacto Estimado 2027 (%)",
        "Diferença por Mês (R$)",
        "Novo Gasto Estimado (R$)",
        "Impacto no Ano (R$)",
    ]
    for col, h in enumerate(headers1, start=1):
        c = ws1.cell(row=2, column=col, value=h)
        c.fill = sub_fill
        c.font = f_hdr
        c.border = border_hdr
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws1.row_dimensions[2].height = 30

    rows1 = [
        ("Mercado - Cesta Básica (Arroz, Feijão, Carnes, Leite, Café, Ovos)", 800, 0.00),
        ("Mercado - Outros Itens e Industrializados", 450, 0.02),
        ("Bebidas Alcoólicas / Refrigerantes / Supérfluos", 200, 0.08),
        ("Serviços / Apps / Internet / Streaming / Academia", 300, 0.05),
        ("Luz / Água / Gás / Telefone", 380, 0.01),
        ("Lazer / Restaurantes / Lanches fora de casa", 350, 0.04),
    ]
    for idx, (cat, gasto, pct) in enumerate(rows1, start=3):
        ws1.cell(row=idx, column=1, value=cat).font = f_body
        ws1.cell(row=idx, column=1).border = border_cell

        cb = ws1.cell(row=idx, column=2, value=gasto)
        cb.fill = input_fill
        cb.font = f_bold
        cb.number_format = cur_fmt
        cb.border = border_cell

        cc = ws1.cell(row=idx, column=3, value=pct)
        cc.font = f_body
        cc.number_format = pct_fmt
        cc.alignment = Alignment(horizontal="center")
        cc.border = border_cell

        cd = ws1.cell(row=idx, column=4, value=f"=B{idx}*C{idx}")
        cd.font = f_body
        cd.number_format = cur_fmt
        cd.border = border_cell

        ce = ws1.cell(row=idx, column=5, value=f"=B{idx}+D{idx}")
        ce.font = f_bold
        ce.number_format = cur_fmt
        ce.border = border_cell

        cf = ws1.cell(row=idx, column=6, value=f"=D{idx}*12")
        cf.font = f_bold
        cf.number_format = cur_fmt
        cf.border = border_cell
        ws1.row_dimensions[idx].height = 22

    # Total row
    ws1.cell(row=9, column=1, value="TOTAL DO MÊS").font = f_bold
    for col in range(1, 7):
        cell = ws1.cell(row=9, column=col)
        cell.fill = total_fill
        cell.border = border_hdr
    ws1.cell(row=9, column=2, value="=SUM(B3:B8)").number_format = cur_fmt
    ws1.cell(row=9, column=2).font = f_bold
    ws1.cell(row=9, column=4, value="=SUM(D3:D8)").number_format = cur_fmt
    ws1.cell(row=9, column=4).font = f_bold
    ws1.cell(row=9, column=5, value="=SUM(E3:E8)").number_format = cur_fmt
    ws1.cell(row=9, column=5).font = f_bold
    ws1.cell(row=9, column=6, value="=SUM(F3:F8)").number_format = cur_fmt
    ws1.cell(row=9, column=6).font = f_bold
    ws1.row_dimensions[9].height = 24

    ws1.merge_cells("A11:F11")
    ws1["A11"] = (
        "Dica: os percentuais da coluna C são estimativas educativas para simulação rápida. "
        "Se tiver direito ao Cashback (CadÚnico), seu impacto em Luz/Água/Gás pode ficar negativo (economia). "
        "Vigência da CBS/IBS/Seletivo adiada pelo STF para 1º/03/2027."
    )
    ws1["A11"].font = f_note
    ws1["A11"].alignment = Alignment(wrap_text=True, vertical="center")
    ws1.row_dimensions[11].height = 34
    ws1.freeze_panes = "A3"
    for col, width in zip(range(1, 7), [54, 21, 21, 20, 22, 20]):
        ws1.column_dimensions[get_column_letter(col)].width = width

    # ---------------- Tab 2: Preço (Seu Jorge) ----------------
    ws2 = wb.create_sheet("2. Preço (Seu Jorge)")
    ws2.merge_cells("A1:C1")
    ws2["A1"] = "CALCULADORA DE PREÇO DO SEU JORGE (MEI / COMÉRCIO / SERVIÇO)"
    ws2["A1"].fill = navy_fill
    ws2["A1"].font = f_title
    ws2["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws2.row_dimensions[1].height = 28

    for col, h in enumerate(["Campo", "Valor", "Observação"], start=1):
        c = ws2.cell(row=2, column=col, value=h)
        c.fill = sub_fill
        c.font = f_hdr
        c.border = border_hdr
        c.alignment = Alignment(horizontal="center" if col == 2 else "left", vertical="center")
    ws2.row_dimensions[2].height = 24

    # Note: keep rows shifted cleanly so formulas remain crystal clear (inputs B3:B8, results B11:B14)
    inputs2 = [
        ("Custo do Produto ou Serviço (R$)", 45, cur_fmt, "Quanto você paga pela mercadoria ou material"),
        ("Custo Fixo Rateado por Venda (R$)", 10, cur_fmt, "Aluguel, luz e internet divididos pelas vendas do mês"),
        ("Taxa da Maquininha ou Pix (%)", 0.035, pct_fmt, "Coloque a taxa real que sua maquininha cobra"),
        ("Imposto / DAS Estimado sobre a Venda (%)", 0.05, pct_fmt, "No Simples use % real (ex: 4%–6%); no MEI o DAS é fixo mensal (~1,3% p/ R$ 6 mil/mês)"),
        ("Margem de Lucro Desejada (%)", 0.25, pct_fmt, "Quanto você quer que sobre livre de verdade"),
        ("Preço que Você Cobra Hoje (R$)", 85, cur_fmt, "Digite quanto você cobra hoje do cliente"),
    ]
    for i, (label, val, fmt, obs) in enumerate(inputs2, start=3):
        c1 = ws2.cell(row=i, column=1, value=label)
        c1.font = f_body
        c1.border = border_cell
        c2 = ws2.cell(row=i, column=2, value=val)
        c2.fill = input_fill
        c2.font = f_bold
        c2.number_format = fmt
        c2.border = border_cell
        c3 = ws2.cell(row=i, column=3, value=obs)
        c3.font = f_note
        c3.border = border_cell
        c3.alignment = Alignment(wrap_text=True, vertical="center")
        ws2.row_dimensions[i].height = 22

    ws2.merge_cells("A10:C10")
    ws2["A10"] = "RESULTADO AUTOMÁTICO (NÃO EDITAR)"
    ws2["A10"].fill = res_hdr_fill
    ws2["A10"].font = f_hdr_w
    ws2["A10"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws2["A10"].border = border_hdr
    ws2.row_dimensions[10].height = 24

    results2 = [
        (
            "Preço Mínimo Recomendado (R$)",
            '=IF((1-B5-B6-B7)<=0,"MARGEM INVIAVEL",(B3+B4)/(1-B5-B6-B7))',
            cur_fmt,
            "Abaixo disso você não atinge sua margem (trava automática contra soma >= 100%)",
        ),
        (
            "Lucro Líquido no Preço Recomendado (R$)",
            "=IF(ISNUMBER(B11),B11*(1-B5-B6)-B3-B4,0)",
            cur_fmt,
            "O que sobra limpo no seu bolso por venda",
        ),
        (
            "Lucro Líquido no Preço que Você Cobra Hoje (R$)",
            "=B8*(1-B5-B6)-B3-B4",
            cur_fmt,
            "O que realmente sobra hoje depois das taxas",
        ),
        (
            "Situação do Seu Preço Hoje",
            '=IF(ISNUMBER(B11),IF(B8<B11,"PREJUÍZO OU MARGEM BAIXA — REVISAR PREÇO","OK — PREÇO SAUDÁVEL"),"REVISAR MARGEM")',
            "@",
            "Alerta automático de comparação",
        ),
    ]
    for i, (label, formula, fmt, obs) in enumerate(results2, start=11):
        c1 = ws2.cell(row=i, column=1, value=label)
        c1.font = f_bold
        c1.fill = soft_green
        c1.border = border_cell
        c2 = ws2.cell(row=i, column=2, value=formula)
        c2.font = f_bold
        c2.fill = soft_amber if i == 14 else soft_green
        c2.number_format = fmt
        c2.border = border_cell
        c2.alignment = Alignment(horizontal="center" if i == 14 else "right", wrap_text=True, vertical="center")
        c3 = ws2.cell(row=i, column=3, value=obs)
        c3.font = f_note
        c3.border = border_cell
        c3.alignment = Alignment(wrap_text=True, vertical="center")
        ws2.row_dimensions[i].height = 28 if i == 14 else 24

    ws2.freeze_panes = "A3"
    ws2.column_dimensions["A"].width = 46
    ws2.column_dimensions["B"].width = 28
    ws2.column_dimensions["C"].width = 62

    # ---------------- Tab 3: Termômetro do MEI ----------------
    ws3 = wb.create_sheet("3. Termômetro do MEI")
    ws3.merge_cells("A1:C1")
    ws3["A1"] = "TERMÔMETRO DO MEI 2027 — CONTROLE DE FATURAMENTO ANUAL (LC 238/2026)"
    ws3["A1"].fill = navy_fill
    ws3["A1"].font = f_title
    ws3["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws3.row_dimensions[1].height = 28

    ws3.cell(row=2, column=1, value="Limite Anual do MEI 2027 (R$)").font = f_bold
    ws3.cell(row=2, column=1).border = border_cell
    ws3.cell(row=2, column=2, value=110000).number_format = cur_fmt
    ws3.cell(row=2, column=2).fill = input_fill
    ws3.cell(row=2, column=2).font = f_bold
    ws3.cell(row=2, column=2).border = border_cell
    ws3.cell(row=2, column=3, value="LC 238/2026 (Prospera MEI) — R$ 9.166,67/mês (proporcional se abrir no meio do ano)").font = f_note
    ws3.cell(row=2, column=3).border = border_cell
    ws3.row_dimensions[2].height = 24

    for col, h in enumerate(["Mês", "Faturamento Bruto do Mês (R$)", "% do Limite Anual"], start=1):
        c = ws3.cell(row=4, column=col, value=h)
        c.fill = sub_fill
        c.font = f_hdr
        c.border = border_hdr
        c.alignment = Alignment(horizontal="center" if col > 1 else "left", vertical="center")
    ws3.row_dimensions[4].height = 24

    months = [
        ("Janeiro", 5200),
        ("Fevereiro", 4800),
        ("Março", 6100),
        ("Abril", 5500),
        ("Maio", 6400),
        ("Junho", 5900),
        ("Julho", 0),
        ("Agosto", 0),
        ("Setembro", 0),
        ("Outubro", 0),
        ("Novembro", 0),
        ("Dezembro", 0),
    ]
    for idx, (mname, mval) in enumerate(months, start=5):
        ws3.cell(row=idx, column=1, value=mname).font = f_body
        ws3.cell(row=idx, column=1).border = border_cell
        cb = ws3.cell(row=idx, column=2, value=mval)
        cb.fill = input_fill
        cb.font = f_bold
        cb.number_format = cur_fmt
        cb.border = border_cell
        cc = ws3.cell(row=idx, column=3, value=f"=B{idx}/$B$2")
        cc.font = f_body
        cc.number_format = pct_fmt
        cc.alignment = Alignment(horizontal="center")
        cc.border = border_cell
        ws3.row_dimensions[idx].height = 20

    ws3.merge_cells("A18:C18")
    ws3["A18"] = "PAINEL RESUMO (NÃO EDITAR)"
    ws3["A18"].fill = res_hdr_fill
    ws3["A18"].font = f_hdr_w
    ws3["A18"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws3["A18"].border = border_hdr
    ws3.row_dimensions[18].height = 24

    summary3 = [
        ("Total Faturado no Ano (R$)", "=SUM(B5:B16)", cur_fmt, "Soma de tudo que entrou no CNPJ no ano"),
        ("Média Mensal (Meses Preenchidos)", '=AVERAGEIF(B5:B16,">0")', cur_fmt, "Média apenas dos meses com venda lançada"),
        ("% do Limite Anual Já Usado", "=B19/$B$2", pct_fmt, "Teto 2027 = R$ 110 mil; tolerância +20% até R$ 132 mil (fique atento acima de 75%)"),
        ("Quanto Ainda Falta para o Limite (R$)", "=B2-B19", cur_fmt, "Se ficar negativo você estourou o teto"),
        (
            "Status do Termômetro",
            '=IF(B21>=0.95,"RISCO DE ESTOURAR — FALE COM CONTADOR",IF(B21>=0.75,"ATENÇÃO — JÁ PASSOU DE 75% DO LIMITE","OK — DENTRO DA ZONA SEGURA"))',
            "@",
            "Alerta automático do Leão Sincericida",
        ),
    ]
    for i, (label, formula, fmt, obs) in enumerate(summary3, start=19):
        c1 = ws3.cell(row=i, column=1, value=label)
        c1.font = f_bold
        c1.fill = soft_green
        c1.border = border_cell
        c2 = ws3.cell(row=i, column=2, value=formula)
        c2.font = f_bold
        c2.fill = soft_amber if i == 23 else soft_green
        c2.number_format = fmt
        c2.border = border_cell
        c2.alignment = Alignment(horizontal="center" if i in (21, 23) else "right", wrap_text=True, vertical="center")
        c3 = ws3.cell(row=i, column=3, value=obs)
        c3.font = f_note
        c3.border = border_cell
        c3.alignment = Alignment(wrap_text=True, vertical="center")
        ws3.row_dimensions[i].height = 28 if i == 23 else 22

    ws3.freeze_panes = "A5"
    ws3.column_dimensions["A"].width = 40
    ws3.column_dimensions["B"].width = 30
    ws3.column_dimensions["C"].width = 62

    out_xlsx = OUT_DIR / "Calculadora_2027_Paga_e_Nao_Chora.xlsx"
    wb.save(out_xlsx)
    return out_xlsx


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    guia = build_guia_pdf()
    print(f"OK -> {guia.relative_to(ROOT)} ({guia.stat().st_size / 1024:.1f} KB)")
    if "--guia-only" not in os.sys.argv:
        chk = build_checklist_pdf()
        xlsx = build_calculadora_xlsx()
        for p in (chk, xlsx):
            print(f"OK -> {p.relative_to(ROOT)} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
