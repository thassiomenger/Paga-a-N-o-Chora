import array
import json
import math
import os
import re
import subprocess
import sys
import textwrap
import wave
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FPS = 24
PAUSE_BETWEEN_LINES = 0.08
VOICE_SPEED = 1.05

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BG_PAPER = (247, 243, 233)
INK = (24, 24, 27)
CARD_BG = (255, 255, 255)
MUTED = (90, 96, 106)
RED = (230, 57, 70)
GREEN = (46, 125, 50)
BLUE = (27, 59, 111)
AMBER = (217, 119, 6)
YELLOW_ACCENT = (250, 204, 21)


def get_font(size, bold=True):
    if bold:
        candidates = [
            os.path.join(REPO_ROOT, "identidade-visual", "fontes", "CanalBold.ttf"),
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Unicode.ttf",
            "/System/Library/Fonts/Supplemental/Impact.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial Unicode.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def get_impact_font(size):
    candidates = [
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def get_audio_duration(ffmpeg_exe, path):
    cmd = [ffmpeg_exe, "-i", path]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s+(\d+):(\d+):(\d+\.\d+)", res.stderr)
    if not m:
        raise RuntimeError(f"Could not read duration for {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def format_mmss(sec):
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}"


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    cur = []
    for w in words:
        test = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def draw_wrapped(draw, xy, text, font, fill, max_width, line_spacing=6):
    x, y = xy
    lines = wrap_text(draw, text, font, max_width)
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), "Ag", font=font)
        y += (bbox[3] - bbox[1]) + line_spacing
    return y


def draw_shadow_box(draw, box, radius=18, fill=CARD_BG, outline=INK, width=4, shadow_offset=8):
    x1, y1, x2, y2 = box
    draw.rounded_rectangle(
        [(x1 + shadow_offset, y1 + shadow_offset), (x2 + shadow_offset, y2 + shadow_offset)],
        radius=radius,
        fill=INK,
    )
    draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=radius, fill=fill, outline=outline, width=width)


def generate_sfx_track(out_wav, total_dur, sfx_events, sr=44100):
    n_samples = int(math.ceil(total_dur * sr))
    buf = [0.0] * n_samples

    for ev_time, ev_type in sfx_events:
        start_i = int(ev_time * sr)
        if ev_type == "pop":
            dur_s = 0.13
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 26.0)
                freq = 360.0 + 420.0 * (1.0 - t / dur_s)
                buf[start_i + k] += 0.22 * env * math.sin(2.0 * math.pi * freq * t)
        elif ev_type == "thud":
            dur_s = 0.24
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 16.0)
                freq = 140.0 * math.exp(-t * 6.5) + 45.0
                buf[start_i + k] += 0.34 * env * math.sin(2.0 * math.pi * freq * t)
        elif ev_type == "buzzer":
            dur_s = 0.22
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 12.0)
                s = math.sin(2.0 * math.pi * 190.0 * t) + 0.5 * math.sin(2.0 * math.pi * 285.0 * t)
                buf[start_i + k] += 0.18 * env * s
        elif ev_type == "chime":
            dur_s = 0.30
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 10.0)
                freq = 587.33 if t < 0.11 else 880.0
                buf[start_i + k] += 0.18 * env * math.sin(2.0 * math.pi * freq * t)

    pcm = array.array("h")
    for s in buf:
        v = max(-0.95, min(0.95, s))
        iv = int(v * 32767)
        pcm.append(iv)
        pcm.append(iv)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def draw_panel(draw, box, painel, fonts):
    x1, y1, x2, y2 = box
    draw_shadow_box(draw, box, radius=20, fill=CARD_BG, outline=INK, width=4, shadow_offset=8)

    pad = 36
    cx1, cy1, cx2, cy2 = x1 + pad, y1 + 30, x2 - pad, y2 - 28
    cw = cx2 - cx1

    tag = painel.get("tag", "")
    titulo = painel.get("titulo", "")

    y = cy1
    if tag:
        tb = draw.textbbox((0, 0), tag, font=fonts["tag"])
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        draw.rounded_rectangle([(cx1, y), (cx1 + tw + 28, y + th + 16)], radius=8, fill=YELLOW_ACCENT, outline=INK, width=3)
        draw.text((cx1 + 14, y + 6), tag, font=fonts["tag"], fill=INK)
        y += th + 30

    if titulo:
        y = draw_wrapped(draw, (cx1, y), titulo, fonts["h1"], INK, cw, line_spacing=6)
        y += 14

    tipo = painel.get("tipo", "destaque_misterio")

    if tipo == "contador_choque":
        num_box = (cx1, y, cx2, y + 230)
        draw.rounded_rectangle(num_box, radius=16, fill=(254, 242, 242), outline=RED, width=4)
        num_txt = painel.get("numero_destaque", "28%")
        nb = draw.textbbox((0, 0), num_txt, font=fonts["huge"])
        nw, nh = nb[2] - nb[0], nb[3] - nb[1]
        draw.text(((cx1 + cx2 - nw) // 2, y + 26), num_txt, font=fonts["huge"], fill=RED)
        leg = painel.get("legenda_numero", "")
        lb = draw.textbbox((0, 0), leg, font=fonts["body"])
        draw.text(((cx1 + cx2 - (lb[2] - lb[0])) // 2, y + 166), leg, font=fonts["body"], fill=INK)
        y += 260
        for item in painel.get("itens", []):
            draw.rounded_rectangle([(cx1, y), (cx2, y + 84)], radius=12, fill=(248, 250, 252), outline=INK, width=3)
            draw.text((cx1 + 22, y + 24), item["rotulo"], font=fonts["h3"], fill=INK)
            vb = draw.textbbox((0, 0), item["valor"], font=fonts["h3"])
            draw.text((cx2 - 22 - (vb[2] - vb[0]), y + 24), item["valor"], font=fonts["h3"], fill=RED)
            y += 102

    elif tipo == "lista_ranking":
        for item in painel.get("itens", []):
            cor = hex_to_rgb(item.get("cor", "#1B3B6F"))
            is_top1 = item["badge"] == "#1"
            bg = (254, 242, 242) if is_top1 else (248, 250, 252)
            draw.rounded_rectangle([(cx1, y), (cx2, y + 106)], radius=14, fill=bg, outline=INK, width=3)
            draw.rounded_rectangle([(cx1 + 16, y + 18), (cx1 + 102, y + 88)], radius=10, fill=cor, outline=INK, width=2)
            bb = draw.textbbox((0, 0), item["badge"], font=fonts["h2"])
            draw.text((cx1 + 59 - (bb[2] - bb[0]) // 2, y + 32), item["badge"], font=fonts["h2"], fill=(255, 255, 255))
            draw.text((cx1 + 124, y + 34), item["titulo"], font=fonts["h2"], fill=RED if is_top1 else INK)
            y += 124

    elif tipo == "destaque_misterio":
        sub = painel.get("subtitulo", "")
        if sub:
            y = draw_wrapped(draw, (cx1, y), sub, fonts["body"], MUTED, cw, line_spacing=6)
            y += 24
        cards = painel.get("cards", [])
        if cards:
            gap = 24
            card_w = (cw - gap) // 2
            card_h = 260
            for idx, c in enumerate(cards[:2]):
                kx1 = cx1 + idx * (card_w + gap)
                kx2 = kx1 + card_w
                cor = hex_to_rgb(c.get("cor", "#1B3B6F"))
                draw.rounded_rectangle([(kx1, y), (kx2, y + card_h)], radius=16, fill=(248, 250, 252), outline=cor, width=4)
                draw.rounded_rectangle([(kx1, y), (kx2, y + 58)], radius=12, fill=cor)
                tb = draw.textbbox((0, 0), c["titulo"], font=fonts["h3"])
                draw.text((kx1 + (card_w - (tb[2] - tb[0])) // 2, y + 14), c["titulo"], font=fonts["h3"], fill=(255, 255, 255))
                draw_wrapped(draw, (kx1 + 24, y + 95), c["valor"], fonts["big_val"], cor, card_w - 48, line_spacing=6)
            y += card_h + 32
        rodape = painel.get("rodape", "")
        if rodape:
            draw.rounded_rectangle([(cx1, cy2 - 110), (cx2, cy2)], radius=14, fill=(254, 249, 195), outline=INK, width=3)
            draw_wrapped(draw, (cx1 + 22, cy2 - 90), rodape, fonts["body_bold"], INK, cw - 44, line_spacing=6)

    elif tipo == "tabela_comparativa":
        cols = painel.get("colunas", [])
        rows = painel.get("linhas", [])
        n_cols = len(cols)
        col_w = cw // max(1, n_cols)
        # Header
        draw.rounded_rectangle([(cx1, y), (cx2, y + 66)], radius=10, fill=BLUE)
        for ci, cname in enumerate(cols):
            draw.text((cx1 + ci * col_w + 16, y + 18), cname, font=fonts["h3"], fill=(255, 255, 255))
        y += 74
        row_h = min(130, (cy2 - y - 20) // max(1, len(rows)))
        for ri, row in enumerate(rows):
            rbg = (248, 250, 252) if ri % 2 == 0 else (255, 255, 255)
            draw.rounded_rectangle([(cx1, y), (cx2, y + row_h - 10)], radius=8, fill=rbg, outline=(203, 213, 225), width=2)
            for ci, cell in enumerate(row):
                fill_c = INK
                upper = cell.upper()
                if "ZERO" in upper or "NÃO ENTRA" in upper or "ISENTO" in upper or "ELEGÍVEL" in upper or "100%" in upper:
                    fill_c = GREEN
                elif "ENTRA" in upper or "LIBERADO" in upper or "0%" in upper:
                    fill_c = RED
                draw_wrapped(draw, (cx1 + ci * col_w + 16, y + 18), cell, fonts["body_bold"] if ci == 0 else fonts["body"], fill_c, col_w - 28, line_spacing=4)
            y += row_h

    elif tipo == "barras_aliquota":
        sub = painel.get("subtitulo", "")
        if sub:
            y = draw_wrapped(draw, (cx1, y), sub, fonts["body"], MUTED, cw, line_spacing=6)
            y += 20
        for b in painel.get("barras", []):
            cor = hex_to_rgb(b.get("cor", "#1B3B6F"))
            draw.text((cx1, y), b["nome"], font=fonts["h3"], fill=INK)
            vb = draw.textbbox((0, 0), b["valor_txt"], font=fonts["h3"])
            draw.text((cx2 - (vb[2] - vb[0]), y), b["valor_txt"], font=fonts["h3"], fill=cor)
            y += 42
            bar_h = 44
            draw.rounded_rectangle([(cx1, y), (cx2, y + bar_h)], radius=10, fill=(226, 232, 240), outline=INK, width=2)
            fill_w = max(40, int(cw * (b.get("pct", 50) / 100.0)))
            draw.rounded_rectangle([(cx1, y), (cx1 + fill_w, y + bar_h)], radius=10, fill=cor, outline=INK, width=2)
            y += bar_h + 30
        rodape = painel.get("rodape", "")
        if rodape:
            draw.rounded_rectangle([(cx1, cy2 - 104), (cx2, cy2)], radius=14, fill=(241, 245, 249), outline=INK, width=2)
            draw_wrapped(draw, (cx1 + 20, cy2 - 86), rodape, fonts["body_bold"], INK, cw - 40, line_spacing=5)

    elif tipo == "checklist_card":
        itens = painel.get("itens", [])
        item_h = min(195, (cy2 - y) // max(1, len(itens)))
        for item in itens:
            cor = hex_to_rgb(item.get("cor", "#1B3B6F"))
            draw.rounded_rectangle([(cx1, y), (cx2, y + item_h - 16)], radius=14, fill=(248, 250, 252), outline=INK, width=3)
            # Icon circle
            ic_r = 28
            ic_cx, ic_cy = cx1 + 48, y + 48
            draw.ellipse([(ic_cx - ic_r, ic_cy - ic_r), (ic_cx + ic_r, ic_cy + ic_r)], fill=cor, outline=INK, width=3)
            ib = draw.textbbox((0, 0), item["icone"], font=fonts["h2"])
            draw.text((ic_cx - (ib[2] - ib[0]) // 2, ic_cy - (ib[3] - ib[1]) // 2 - 4), item["icone"], font=fonts["h2"], fill=(255, 255, 255))
            ty = draw_wrapped(draw, (cx1 + 96, y + 20), item["titulo"], fonts["h3"], cor, cw - 116, line_spacing=4)
            draw_wrapped(draw, (cx1 + 96, ty + 4), item["desc"], fonts["body"], INK, cw - 116, line_spacing=4)
            y += item_h

    elif tipo == "colunas_mercado":
        cols = painel.get("colunas", [])
        gap = 18
        col_w = (cw - gap * (len(cols) - 1)) // max(1, len(cols))
        col_h = cy2 - y - 10
        for idx, col in enumerate(cols):
            kx1 = cx1 + idx * (col_w + gap)
            kx2 = kx1 + col_w
            cor = hex_to_rgb(col.get("cor", "#1B3B6F"))
            draw.rounded_rectangle([(kx1, y), (kx2, y + col_h)], radius=14, fill=(248, 250, 252), outline=cor, width=4)
            draw.rounded_rectangle([(kx1, y), (kx2, y + 64)], radius=12, fill=cor)
            tb = draw.textbbox((0, 0), col["titulo"], font=fonts["h3"])
            draw.text((kx1 + (col_w - (tb[2] - tb[0])) // 2, y + 18), col["titulo"], font=fonts["h3"], fill=(255, 255, 255))
            iy = y + 86
            for it in col.get("itens", []):
                draw.ellipse([(kx1 + 18, iy + 10), (kx1 + 30, iy + 22)], fill=cor)
                iy = draw_wrapped(draw, (kx1 + 42, iy), it, fonts["body_bold"], INK, col_w - 56, line_spacing=4)
                iy += 16

    elif tipo == "linha_tempo":
        etapas = painel.get("etapas", [])
        step_h = min(200, (cy2 - y) // max(1, len(etapas)))
        line_x = cx1 + 90
        if len(etapas) > 1:
            draw.line([(line_x, y + 40), (line_x, y + (len(etapas) - 1) * step_h + 40)], fill=INK, width=6)
        for et in etapas:
            cor = hex_to_rgb(et.get("cor", "#1B3B6F"))
            draw.rounded_rectangle([(cx1 + 190, y), (cx2, y + step_h - 18)], radius=14, fill=(248, 250, 252), outline=INK, width=3)
            draw.rounded_rectangle([(cx1, y + 18), (cx1 + 178, y + 74)], radius=10, fill=cor, outline=INK, width=3)
            ab = draw.textbbox((0, 0), et["ano"], font=fonts["body_bold"])
            draw.text((cx1 + 89 - (ab[2] - ab[0]) // 2, y + 32), et["ano"], font=fonts["body_bold"], fill=(255, 255, 255))
            ty = draw_wrapped(draw, (cx1 + 212, y + 18), et["titulo"], fonts["h3"], cor, cw - 236, line_spacing=4)
            draw_wrapped(draw, (cx1 + 212, ty + 4), et["desc"], fonts["body"], INK, cw - 236, line_spacing=4)
            y += step_h

    elif tipo == "cupom_fiscal":
        gap = 28
        cw_half = (cw - gap) // 2
        ch = cy2 - y - 20
        # Antes
        draw.rounded_rectangle([(cx1, y), (cx1 + cw_half, y + ch)], radius=14, fill=(241, 245, 249), outline=(100, 116, 139), width=4)
        draw.rounded_rectangle([(cx1, y), (cx1 + cw_half, y + 64)], radius=12, fill=(100, 116, 139))
        t1 = painel.get("antes_titulo", "ANTES")
        b1 = draw.textbbox((0, 0), t1, font=fonts["h3"])
        draw.text((cx1 + (cw_half - (b1[2] - b1[0])) // 2, y + 18), t1, font=fonts["h3"], fill=(255, 255, 255))
        ly = y + 100
        for line in painel.get("antes_linhas", []):
            ly = draw_wrapped(draw, (cx1 + 24, ly), line, fonts["mono"], INK, cw_half - 48, line_spacing=8)
            ly += 22
        # Depois
        dx1 = cx1 + cw_half + gap
        draw.rounded_rectangle([(dx1, y), (dx1 + cw_half, y + ch)], radius=14, fill=(254, 242, 242), outline=RED, width=5)
        draw.rounded_rectangle([(dx1, y), (dx1 + cw_half, y + 64)], radius=12, fill=RED)
        t2 = painel.get("depois_titulo", "NOVO")
        b2 = draw.textbbox((0, 0), t2, font=fonts["h3"])
        draw.text((dx1 + (cw_half - (b2[2] - b2[0])) // 2, y + 18), t2, font=fonts["h3"], fill=(255, 255, 255))
        ly = y + 100
        for idx, line in enumerate(painel.get("depois_linhas", [])):
            c_txt = RED if idx == 1 else INK
            ly = draw_wrapped(draw, (dx1 + 24, ly), line, fonts["mono"], c_txt, cw_half - 48, line_spacing=8)
            ly += 22

    elif tipo == "cta_final":
        sub = painel.get("subtitulo", "")
        if sub:
            y = draw_wrapped(draw, (cx1, y), sub, fonts["h3"], BLUE, cw, line_spacing=6)
            y += 18
        for it in painel.get("itens", []):
            draw.rounded_rectangle([(cx1, y), (cx2, y + 70)], radius=12, fill=(254, 249, 195), outline=INK, width=3)
            draw.text((cx1 + 22, y + 18), it, font=fonts["body_bold"], fill=INK)
            y += 86
        # Clean End Screen zone reserved for YouTube End Screen card (bottom-right)
        es_x1 = cx2 - 500
        es_y1 = cy2 - 265
        draw.rounded_rectangle([(es_x1, es_y1), (cx2, cy2)], radius=16, fill=(241, 245, 249), outline=BLUE, width=3)
        av = painel.get("aviso_endscreen", "PRÓXIMO VÍDEO")
        ab = draw.textbbox((0, 0), av, font=fonts["h2"])
        draw.text((es_x1 + (500 - (ab[2] - ab[0])) // 2, es_y1 + 110), av, font=fonts["h2"], fill=BLUE)
        # Arrow down left side pointing to description
        draw.rounded_rectangle([(cx1, es_y1 + 30), (es_x1 - 28, cy2 - 30)], radius=16, fill=GREEN, outline=INK, width=4)
        draw_wrapped(draw, (cx1 + 28, es_y1 + 78), "LINKS NA DESCRIÇÃO E 1º COMENTÁRIO FIXADO", fonts["h2"], (255, 255, 255), (es_x1 - 28 - cx1) - 56, line_spacing=8)


def build_stamp_image(text, color_rgb, font_stamp):
    tmp = Image.new("RGBA", (620, 150), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    tb = td.textbbox((0, 0), text, font=font_stamp)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 26, 16
    rx1 = (620 - (tw + pad_x * 2)) // 2
    ry1 = (150 - (th + pad_y * 2)) // 2
    rx2 = rx1 + tw + pad_x * 2
    ry2 = ry1 + th + pad_y * 2
    alpha = 245
    td.rounded_rectangle([(rx1, ry1), (rx2, ry2)], radius=12, fill=(255, 255, 255, int(alpha * 0.94)), outline=color_rgb + (alpha,), width=8)
    td.text((rx1 + pad_x, ry1 + pad_y - 3), text, font=font_stamp, fill=color_rgb + (alpha,))
    return tmp.rotate(-8, resample=Image.Resampling.BICUBIC, expand=True)


def paste_comic_stamp_rgb(target_rgb, stamp_base, t_since_slam, center_x, base_y):
    if t_since_slam < 0 or stamp_base is None:
        return
    if t_since_slam < 0.14:
        p = t_since_slam / 0.14
        scale = 1.8 - 0.8 * (p * p)
        nw = max(1, int(stamp_base.width * scale))
        nh = max(1, int(stamp_base.height * scale))
        stamp = stamp_base.resize((nw, nh), Image.Resampling.BILINEAR)
    else:
        stamp = stamp_base

    px = max(8, center_x - stamp.width // 2)
    py = max(12, base_y - stamp.height // 2)
    target_rgb.paste(stamp, (px, py), stamp)


def gerar_thumbnail_16x9(ep_dir, roteiro):
    """Gera thumbnail 16:9 (1280x720) configurável via roteiro['thumbnail']."""
    cfg = roteiro.get("thumbnail", {})
    tw, th = 1280, 720
    thumb = Image.new("RGB", (tw, th), (253, 224, 71))
    draw = ImageDraw.Draw(thumb)

    # Diagonal comic split background
    draw.polygon([(0, 0), (680, 0), (580, th), (0, th)], fill=(27, 59, 111))
    draw.line([(680, 0), (580, th)], fill=INK, width=10)

    def resolve_img(rel_default):
        rel = cfg.get(rel_default[0], rel_default[1])
        p = rel if os.path.isabs(rel) else os.path.join(REPO_ROOT, rel)
        if not os.path.exists(p):
            p = os.path.join(ep_dir, rel)
        return p

    main_path = resolve_img(("img_principal", "episodios/ep06_imposto_na_nota_fiscal/cenas/cena_02.jpg"))
    sec_path = resolve_img(("img_secundaria", "episodios/ep07_maior_imposto_do_mundo/cenas/cena_02.jpg"))

    if os.path.exists(main_path):
        im_ze = Image.open(main_path).convert("RGB")
        cw_z, ch_z = im_ze.size
        crop_z = im_ze.crop((int(cw_z * 0.04), int(ch_z * 0.04), int(cw_z * 0.96), int(ch_z * 0.66)))
        crop_z = crop_z.resize((540, 620), Image.Resampling.LANCZOS)
        draw.rounded_rectangle([(28, 44), (584, 676)], radius=20, fill=INK)
        thumb.paste(crop_z, (36, 52))
        draw.rounded_rectangle([(36, 52), (576, 672)], radius=16, outline=INK, width=6)

    if os.path.exists(sec_path):
        im_l = Image.open(sec_path).convert("RGB")
        lw, lh = im_l.size
        crop_l = im_l.crop((int(lw * 0.1), int(lh * 0.12), int(lw * 0.9), int(lh * 0.65)))
        crop_l = crop_l.resize((220, 220), Image.Resampling.LANCZOS)
        draw.rounded_rectangle([(432, 30), (664, 262)], radius=18, fill=INK)
        thumb.paste(crop_l, (438, 36))
        draw.rounded_rectangle([(438, 36), (658, 256)], radius=14, outline=(255, 255, 255), width=5)

    # Right side: High-contrast headline
    f_huge = get_impact_font(124)
    f_sub = get_impact_font(68)
    f_badge = get_font(34, bold=True)

    topo_txt = cfg.get("topo", "REFORMA TRIBUTÁRIA 2027")
    linha1 = cfg.get("linha1", "28% NA")
    linha2 = cfg.get("linha2", "NOTA?!")
    selo_baixo = cfg.get("selo_baixo", "5 SUSTOS DE 2027")

    # Top pill
    draw.rounded_rectangle([(680, 56), (1220, 126)], radius=14, fill=INK)
    draw.text((712, 70), topo_txt, font=f_badge, fill=YELLOW_ACCENT)

    # Main shocking number with thick black stroke (auto-fit width, shifted right to clear diagonal)
    max_txt_w = tw - 690 - 32
    def fit_impact(txt, start_size=124):
        sz = start_size
        while sz >= 64:
            f = get_impact_font(sz)
            bb = draw.textbbox((0, 0), txt, font=f, stroke_width=8)
            if (bb[2] - bb[0]) <= max_txt_w:
                return f
            sz -= 6
        return get_impact_font(64)

    draw.text((690, 178), linha1, font=fit_impact(linha1, 124), fill=RED, stroke_width=8, stroke_fill=INK)
    draw.text((690, 318), linha2, font=fit_impact(linha2, 124), fill=(255, 255, 255), stroke_width=8, stroke_fill=INK)

    # Bottom stamp (auto-fit width inside 690..1240)
    draw.rounded_rectangle([(690, 504), (1240, 636)], radius=18, fill=RED, outline=INK, width=7)
    f_selo = fit_impact(selo_baixo, 66)
    sb_box = draw.textbbox((0, 0), selo_baixo, font=f_selo)
    sw = sb_box[2] - sb_box[0]
    sh = sb_box[3] - sb_box[1]
    draw.text((690 + (550 - sw) // 2, 504 + (132 - sh) // 2 - 4), selo_baixo, font=f_selo, fill=(255, 255, 255))

    out_thumb = os.path.join(ep_dir, "thumbnail_16x9.jpg")
    thumb.save(out_thumb, quality=94)
    print(f"Thumbnail 16:9 saved to: {out_thumb}")
    return out_thumb


def main():
    ep_dir = os.path.abspath(sys.argv[1])
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    audio_dir = os.path.join(ep_dir, "audios_v2")
    out_video = os.path.join(ep_dir, f"{os.path.basename(ep_dir)}_16x9.mp4")

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    voice_speed = float(roteiro.get("voice_speed", VOICE_SPEED))
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    segments = []
    sfx_events = []
    chapter_timestamps = []
    seen_chapters = set()
    t_cursor = 0.0

    for idx, fala in enumerate(roteiro["falas"], start=1):
        wav_path = os.path.join(audio_dir, f"fala_{idx:02d}.wav")
        if not os.path.exists(wav_path):
            raise FileNotFoundError(f"Missing audio file: {wav_path}")
        dur = get_audio_duration(ffmpeg_exe, wav_path)
        dur_scaled = dur / voice_speed
        seg_dur = dur_scaled + PAUSE_BETWEEN_LINES

        cap_key = fala.get("capitulo", f"seg_{idx}")
        if cap_key not in seen_chapters:
            seen_chapters.add(cap_key)
            chapter_timestamps.append({
                "capitulo": cap_key,
                "timestamp": format_mmss(t_cursor),
                "seconds": round(t_cursor, 2),
                "titulo": fala.get("titulo_capitulo", cap_key),
            })

        sfx_type = fala.get("sfx", "pop")
        if sfx_type:
            sfx_events.append((t_cursor, sfx_type))

        stamp_cfg = fala.get("carimbo")
        if stamp_cfg:
            atraso_scaled = float(stamp_cfg.get("atraso", 0.5)) / voice_speed
            sfx_events.append((t_cursor + atraso_scaled, "thud"))

        cena_rel = fala["cena"]
        cena_path = cena_rel if os.path.isabs(cena_rel) else os.path.join(REPO_ROOT, cena_rel)
        if not os.path.exists(cena_path):
            cena_path = os.path.join(ep_dir, cena_rel)
        if not os.path.exists(cena_path):
            raise FileNotFoundError(f"Missing scene image: {cena_rel}")

        segments.append({
            "idx": idx,
            "audio_path": wav_path,
            "seg_dur": seg_dur,
            "cena_path": cena_path,
            "personagem": fala["personagem"],
            "cor_selo": hex_to_rgb(fala.get("cor_selo", "#1B3B6F")),
            "capitulo": cap_key,
            "selo_topo": fala.get("selo_topo", ""),
            "stamp_cfg": stamp_cfg,
            "painel": fala.get("painel", {}),
        })
        t_cursor += seg_dur

    total_dur = t_cursor
    print(f"Total video duration: {format_mmss(total_dur)} ({total_dur:.2f}s) across {len(segments)} segments.")
    if total_dur < 495:
        print("AVISO: duracao abaixo de 8:15 (495s) — sem mid-roll no YouTube!")

    # Save real chapter timestamps
    ts_path = os.path.join(ep_dir, "timestamps_reais.json")
    with open(ts_path, "w", encoding="utf-8") as tf:
        json.dump({
            "total_duration": format_mmss(total_dur),
            "total_seconds": round(total_dur, 2),
            "capitulos": chapter_timestamps,
        }, tf, ensure_ascii=False, indent=2)
    print(f"Saved real timestamps to: {ts_path}")

    # Generate SFX and mix audio
    sfx_wav = os.path.join(ep_dir, "sfx_longo.wav")
    generate_sfx_track(sfx_wav, total_dur, sfx_events)

    audio_mix_path = os.path.join(ep_dir, "audio_final_16x9.wav")
    inputs = []
    filter_parts = []
    concat_inputs = []
    for i, seg in enumerate(segments):
        inputs += ["-i", seg["audio_path"]]
        filter_parts.append(
            f"[{i}:a]atempo={voice_speed},apad=pad_dur={PAUSE_BETWEEN_LINES},atrim=0:{seg['seg_dur']:.4f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a{i}]"
        )
        concat_inputs.append(f"[a{i}]")

    sfx_idx = len(segments)
    inputs += ["-i", sfx_wav]
    bgm_longo = os.path.join(REPO_ROOT, "identidade-visual", "bgm_longo.mp3")
    if os.path.exists(bgm_longo):
        bgm_idx = len(segments) + 1
        inputs += ["-stream_loop", "-1", "-i", bgm_longo]
        mix_expr = f"[voices][{sfx_idx}:a][{bgm_idx}:a]amix=inputs=3:duration=first:weights=1.0 0.50 0.06,loudnorm=I=-14:TP=-1.5:LRA=11[outa]"
    else:
        mix_expr = f"[voices][{sfx_idx}:a]amix=inputs=2:duration=first:weights=1.0 0.50,loudnorm=I=-14:TP=-1.5:LRA=11[outa]"

    filter_str = (
        ";".join(filter_parts)
        + f";{''.join(concat_inputs)}concat=n={len(segments)}:v=0:a=1[voices]"
        + f";{mix_expr}"
    )

    subprocess.run(
        [ffmpeg_exe, "-y"] + inputs + ["-filter_complex", filter_str, "-map", "[outa]", "-ar", "48000", "-ac", "2", audio_mix_path],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    print(f"Audio mixed: {audio_mix_path}")

    # Fonts
    fonts = {
        "brand": get_font(28, bold=True),
        "top_pill": get_font(26, bold=True),
        "tag": get_font(22, bold=True),
        "h1": get_font(42, bold=True),
        "h2": get_font(32, bold=True),
        "h3": get_font(27, bold=True),
        "body": get_font(23, bold=False),
        "body_bold": get_font(23, bold=True),
        "big_val": get_font(48, bold=True),
        "huge": get_impact_font(96),
        "mono": get_font(26, bold=True),
        "badge": get_font(30, bold=True),
        "footer": get_font(20, bold=False),
        "stamp": get_impact_font(46),
    }

    # Layout coordinates
    left_box = (48, 108, 688, 1012)   # 640 x 904
    lw = left_box[2] - left_box[0]
    lh = left_box[3] - left_box[1]
    right_box = (724, 108, 1872, 1012)  # 1148 x 904

    # Pre-load and fit scene images
    loaded_images = {}
    for seg in segments:
        p = seg["cena_path"]
        if p not in loaded_images:
            im = Image.open(p).convert("RGB")
            im_ratio = im.width / im.height
            target_ratio = lw / lh
            if im_ratio > target_ratio:
                nh, nw = lh, int(lh * im_ratio)
            else:
                nw, nh = lw, int(lw / im_ratio)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            l, t = (nw - lw) // 2, (nh - lh) // 2
            loaded_images[p] = im.crop((l, t, l + lw, t + lh))

    # Build static canvas per segment (background + header + right panel + footer + left shadow)
    disclaimer_txt = roteiro.get("disclaimer", "Conteúdo educativo (EC 132/2023 e LC 214/2025).")
    raw_pills = roteiro.get("cap_pills")
    if raw_pills:
        cap_pills = [(p["capitulo"], p["label"]) for p in raw_pills][:6]
    else:
        chap_keys = [c["capitulo"] for c in chapter_timestamps]
        if any(k in chap_keys for k in ("top5", "top4", "top3", "top2", "top1")):
            cap_pills = [("intro", "INÍCIO"), ("top5", "#5"), ("top4", "#4"), ("top3", "#3"), ("top2", "#2"), ("top1", "#1")]
        else:
            cap_pills = []
            for idx_c, ck in enumerate(chap_keys[:6]):
                cap_pills.append((ck, "INÍCIO" if idx_c == 0 else f"C{idx_c}"))

    ff_cmd = [
        ffmpeg_exe, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", audio_mix_path,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        out_video,
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    total_frames = int(math.ceil(total_dur * FPS))
    frame_idx = 0

    for seg_i, seg in enumerate(segments):
        # Pre-render static canvas for this segment
        static_bg = Image.new("RGB", (W, H), BG_PAPER)
        sd = ImageDraw.Draw(static_bg)

        # Subtle editorial grid dots
        for gx in range(24, W, 48):
            for gy in range(96, H - 48, 48):
                sd.point((gx, gy), fill=(224, 218, 204))

        # Top header bar
        sd.rectangle([(0, 0), (W, 84)], fill=INK)
        sd.rounded_rectangle([(32, 16), (344, 68)], radius=10, fill=YELLOW_ACCENT)
        sd.text((48, 26), "PAGA E NÃO CHORA", font=fonts["brand"], fill=INK)

        if seg["selo_topo"]:
            sd.rounded_rectangle([(364, 16), (920, 68)], radius=10, fill=seg["cor_selo"])
            sd.text((384, 27), seg["selo_topo"], font=fonts["top_pill"], fill=(255, 255, 255))

        # Chapter stepper pills on right of header
        px = 1360
        for ckey, clabel in cap_pills:
            active = ckey == seg["capitulo"]
            pfill = RED if active else (55, 65, 81)
            pw = 104 if ckey == "intro" else 68
            sd.rounded_rectangle([(px, 18), (px + pw, 66)], radius=8, fill=pfill)
            cb = sd.textbbox((0, 0), clabel, font=fonts["top_pill"])
            sd.text((px + (pw - (cb[2] - cb[0])) // 2, 27), clabel, font=fonts["top_pill"], fill=(255, 255, 255))
            px += pw + 10

        # Left column shadow backing
        sd.rounded_rectangle(
            [(left_box[0] + 8, left_box[1] + 8), (left_box[2] + 8, left_box[3] + 8)],
            radius=20,
            fill=INK,
        )

        # Right panel (infographic)
        draw_panel(sd, right_box, seg["painel"], fonts)

        # Footer
        sd.text((48, 1034), "@pagaenaochoraoficial", font=fonts["footer"], fill=INK)
        db = sd.textbbox((0, 0), disclaimer_txt, font=fonts["footer"])
        sd.text((W - 48 - (db[2] - db[0]), 1034), disclaimer_txt, font=fonts["footer"], fill=MUTED)

        # Scene animation frames
        seg_frames = int(round(seg["seg_dur"] * FPS))
        base_img = loaded_images[seg["cena_path"]]
        zoom_in = (seg_i % 2 == 0)
        stamp_base = None
        if seg["stamp_cfg"]:
            stamp_base = build_stamp_image(
                seg["stamp_cfg"]["texto"],
                hex_to_rgb(seg["stamp_cfg"]["cor"]),
                fonts["stamp"],
            )

        for f_local in range(seg_frames):
            t_local = f_local / FPS
            prog_local = min(1.0, t_local / max(0.1, seg["seg_dur"]))
            global_progress = min(1.0, frame_idx / max(1, total_frames - 1))

            frame = static_bg.copy()

            # Ken Burns on left scene
            scale = (1.0 + 0.05 * prog_local) if zoom_in else (1.05 - 0.05 * prog_local)
            cw = int(lw / scale)
            ch = int(lh / scale)
            cx0 = (lw - cw) // 2
            cy0 = (lh - ch) // 2
            cropped = base_img.crop((cx0, cy0, cx0 + cw, cy0 + ch)).resize((lw, lh), Image.Resampling.BILINEAR)
            frame.paste(cropped, (left_box[0], left_box[1]))

            fd = ImageDraw.Draw(frame)
            # Frame border + Speaker badge
            fd.rectangle([left_box[:2], left_box[2:]], outline=INK, width=6)
            sp = seg["personagem"]
            sb = fd.textbbox((0, 0), sp, font=fonts["badge"])
            sw = sb[2] - sb[0] + 36
            fd.rounded_rectangle(
                [(left_box[0] + 18, left_box[3] - 74), (left_box[0] + 18 + sw, left_box[3] - 18)],
                radius=10, fill=seg["cor_selo"], outline=(255, 255, 255), width=3,
            )
            fd.text((left_box[0] + 36, left_box[3] - 63), sp, font=fonts["badge"], fill=(255, 255, 255))

            # Global top progress line
            fd.rectangle([(0, 84), (int(W * global_progress), 90)], fill=RED)

            # Stamp overlay if active (fast RGB paste with alpha mask, no full-frame RGBA copy)
            if seg["stamp_cfg"]:
                t_since = t_local - (float(seg["stamp_cfg"].get("atraso", 0.5)) / voice_speed)
                if t_since >= 0:
                    paste_comic_stamp_rgb(
                        frame,
                        stamp_base,
                        t_since,
                        center_x=(left_box[0] + left_box[2]) // 2,
                        base_y=left_box[1] + 100,
                    )

            proc.stdin.write(frame.tobytes())
            frame_idx += 1

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        print(stderr_out)
        raise RuntimeError(f"ffmpeg failed with code {ret}")

    print(f"SUCCESS 16:9! Video rendered to: {out_video}")
    gerar_thumbnail_16x9(ep_dir, roteiro)


if __name__ == "__main__":
    main()
