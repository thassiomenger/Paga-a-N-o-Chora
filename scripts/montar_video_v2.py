import array
import json
import math
import os
import random
import re
import subprocess
import sys
import wave
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
PAUSE_BETWEEN_LINES = 0.04
COVER_FLASH_FRAMES = 3  # 0.10s at 30fps so Frame 0 carries the cover headline
SUB_SHOT_SEC = 2.2
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLED_FONT = os.path.join(REPO_ROOT, "identidade-visual", "fontes", "CanalBold.ttf")

HIGHLIGHT_RED = {
    "imposto", "impostos", "pecado", "seletivo", "2027", "taxa", "extra",
    "cerveja", "cervejinha", "refrigerante", "cigarros", "governo",
    "poluentes", "susto", "paga", "chora", "zero", "grátis", "caro", "cara",
    "subir", "fake", "news", "salário", "boleto", "boletos",
    "aluguel", "carne", "picanha", "nota", "ipva", "jatinho", "iate",
    "lancha", "bilionário", "28", "100", "60", "40", "dinheiro", "multa",
    "receita", "quebrar", "desconto", "remédio", "remédios", "pix",
    "uber", "ifood", "mei", "simples"
}

# Optional comic stamp slams per scene index (1-based)
SCENE_STAMPS = {
    1: {"text": "IMPOSTO ZERO!", "color": (46, 125, 50), "delay": 1.8},
    2: {"text": "IMPOSTO DO PECADO!", "color": (230, 57, 70), "delay": 1.2},
    3: {"text": "VALE EM 2027", "color": (230, 57, 70), "delay": 0.8},
    5: {"text": "TAXA EXTRA!", "color": (230, 57, 70), "delay": 1.2},
}


def get_font(size):
    candidates = [
        BUNDLED_FONT,
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def get_audio_duration(ffmpeg_exe, path):
    cmd = [ffmpeg_exe, "-i", path]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s+(\d+):(\d+):(\d+\.\d+)", res.stderr)
    if not m:
        raise RuntimeError(f"Could not read duration for {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def group_words(words, max_words=2):
    """Group words into compact 2-word chunks (up to 3 very short words <= 16 chars) for safe-zone readability."""
    groups = []
    i = 0
    while i < len(words):
        chunk = words[i:i + max_words]
        if i + max_words < len(words):
            next_w = words[i + max_words]["word"]
            combined_len = sum(len(w["word"]) for w in chunk) + len(next_w) + len(chunk)
            if len(words) - (i + max_words) == 1 or (combined_len <= 16 and len(chunk) < 3):
                chunk = words[i:i + max_words + 1]
                i += max_words + 1
            else:
                i += max_words
        else:
            i += max_words
        groups.append(chunk)
    return groups


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def expand_highlight_tokens(raw_keywords):
    """Build normalized highlight token set splitting multi-word phrases and normalizing number words."""
    tokens = set(HIGHLIGHT_RED)
    num_aliases = {
        "quarenta": ["40", "40%"],
        "40": ["quarenta", "40%"],
        "40%": ["40", "quarenta"],
        "trinta": ["30", "30%"],
        "sessenta": ["60", "60%"],
        "cem": ["100"],
        "quinze": ["15", "15%"],
    }
    for kw in raw_keywords or []:
        if not isinstance(kw, str) or not kw.strip():
            continue
        raw = kw.strip().lower()
        clean_full = re.sub(r"[^\wÀ-ÿ]", "", raw)
        if clean_full:
            tokens.add(clean_full)
        for part in raw.split():
            clean_part = re.sub(r"[^\wÀ-ÿ]", "", part)
            if len(clean_part) >= 2:
                tokens.add(clean_part)
            for alias in num_aliases.get(clean_part, []):
                tokens.add(re.sub(r"[^\wÀ-ÿ]", "", alias))
    return tokens


def generate_sfx_track(out_wav, total_dur, sfx_events, sr=44100):
    """Synthesize crisp comic SFX (pop, whoosh, stamp, ding) into a stereo WAV."""
    n_samples = int(math.ceil(total_dur * sr))
    buf = [0.0] * n_samples
    rng = random.Random(101)

    for ev_time, ev_type in sfx_events:
        start_i = int(ev_time * sr)
        if ev_type == "pop":
            dur_s = 0.11
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = min(1.0, t / 0.004) * math.exp(-t * 30.0)
                freq = 300.0 + 460.0 * (1.0 - t / dur_s)
                buf[start_i + k] += 0.20 * env * math.sin(2.0 * math.pi * freq * t)
        elif ev_type == "whoosh":
            dur_s = 0.16
            length = int(dur_s * sr)
            lp = 0.0
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                p = t / dur_s
                env = math.sin(math.pi * p) ** 1.4
                alpha = 0.08 + 0.28 * math.sin(math.pi * p)
                lp = lp + alpha * (rng.uniform(-1.0, 1.0) - lp)
                buf[start_i + k] += 0.16 * env * lp
        elif ev_type in ("thud", "stamp"):
            dur_s = 0.24
            length = int(dur_s * sr)
            lp = 0.0
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = min(1.0, t / 0.003) * math.exp(-t * 17.0)
                freq = 140.0 * math.exp(-t * 7.5) + 46.0
                body = 0.34 * env * math.sin(2.0 * math.pi * freq * t)
                snap = 0.0
                if t < 0.045:
                    lp = lp + 0.45 * (rng.uniform(-1.0, 1.0) - lp)
                    snap = 0.18 * math.exp(-t * 70.0) * lp
                buf[start_i + k] += body + snap
        elif ev_type == "ding":
            dur_s = 0.28
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = min(1.0, t / 0.003) * math.exp(-t * 13.0)
                sig = 0.7 * math.sin(2.0 * math.pi * 1318.5 * t) + 0.3 * math.sin(2.0 * math.pi * 2637.0 * t)
                buf[start_i + k] += 0.13 * env * sig

    pcm = array.array("h")
    for s in buf:
        v = max(-0.92, min(0.92, s))
        iv = int(v * 32767)
        pcm.append(iv)
        pcm.append(iv)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def draw_comic_stamp(overlay, text, color_rgb, t_since_slam, font_stamp, center_y=225, min_y=115):
    if t_since_slam < 0:
        return
    if t_since_slam < 0.14:
        p = t_since_slam / 0.14
        scale = 1.85 - 0.85 * (p * p)
        alpha = int(min(255, 130 + 125 * p))
    else:
        scale = 1.0
        alpha = 248

    probe = ImageDraw.Draw(overlay)
    tb = probe.textbbox((0, 0), text, font=font_stamp)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 32, 20
    tmp_w = max(780, tw + pad_x * 2 + 60)
    tmp_h = max(180, th + pad_y * 2 + 40)

    tmp = Image.new("RGBA", (tmp_w, tmp_h), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    rx1 = (tmp_w - (tw + pad_x * 2)) // 2
    ry1 = (tmp_h - (th + pad_y * 2)) // 2
    rx2 = rx1 + tw + pad_x * 2
    ry2 = ry1 + th + pad_y * 2

    td.rounded_rectangle([(rx1, ry1), (rx2, ry2)], radius=14, fill=(255, 255, 255, int(alpha * 0.94)), outline=color_rgb + (alpha,), width=10)
    td.text((rx1 + pad_x, ry1 + pad_y - 4), text, font=font_stamp, fill=color_rgb + (alpha,))

    rotated = tmp.rotate(-10, resample=Image.Resampling.BICUBIC, expand=True)
    if abs(scale - 1.0) > 0.01:
        nw = max(1, int(rotated.width * scale))
        nh = max(1, int(rotated.height * scale))
        rotated = rotated.resize((nw, nh), Image.Resampling.BILINEAR)

    px = (W - rotated.width) // 2
    py = center_y - rotated.height // 2
    overlay.alpha_composite(rotated, (px, max(min_y, py)))


def draw_top_hook_banner(draw, text):
    hook_text = text.upper()
    font_size = 44
    font_hook = get_font(font_size)
    hb = draw.textbbox((0, 0), hook_text, font=font_hook)
    hw, hh = hb[2] - hb[0], hb[3] - hb[1]
    while hw > (W - 160) and font_size > 28:
        font_size -= 2
        font_hook = get_font(font_size)
        hb = draw.textbbox((0, 0), hook_text, font=font_hook)
        hw, hh = hb[2] - hb[0], hb[3] - hb[1]

    pad_x, pad_y = 30, 14
    box_w = min(W - 80, hw + pad_x * 2)
    bx1 = (W - box_w) // 2
    by1 = 215  # Safely below TikTok/Reels/Shorts top UI tabs
    bx2 = bx1 + box_w
    by2 = by1 + hh + pad_y * 2
    draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=14, fill=(17, 17, 17, 235))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=14, fill=(255, 209, 0, 252), outline=(17, 17, 17, 255), width=5)
    tx = (W - hw) // 2
    draw.text((tx, by1 + pad_y - 2), hook_text, font=font_hook, fill=(17, 17, 17, 255))


def render_scene_frame(base_img, t_local, seg_dur, zoom_in, speaker, badge_color, chunk_words, active_word_idx, global_progress, stamp_cfg, font_sub, font_badge, font_wm, font_stamp, global_time=0.0, gancho_topo="", highlight_red=None):
    active_highlights = highlight_red if highlight_red is not None else HIGHLIGHT_RED

    # Dynamic sub-shot pacing every SUB_SHOT_SEC (~2.2s): alternates wide gentle pan vs punch-in on expressions
    sub_idx = int(t_local // SUB_SHOT_SEC)
    sub_t = min(1.0, (t_local % SUB_SHOT_SEC) / SUB_SHOT_SEC)
    intro_boost = 0.03 * max(0.0, 1.0 - (t_local % SUB_SHOT_SEC) / 0.14)

    if sub_idx % 2 == 0:
        scale = (1.01 + 0.07 * sub_t if zoom_in else 1.08 - 0.06 * sub_t) + intro_boost
        pan_x = int((sub_t - 0.5) * 32 * (1 if zoom_in else -1))
        top_bias = 0.50
    else:
        # Punch-in closer to character face/upper frame
        scale = 1.16 + 0.06 * sub_t + intro_boost
        pan_x = int((sub_t - 0.5) * 20 * (-1 if zoom_in else 1))
        top_bias = 0.38

    shake_x, shake_y = 0, 0
    if stamp_cfg:
        dt_slam = t_local - stamp_cfg["delay"]
        if 0.0 <= dt_slam <= 0.22:
            amp = 14.0 * (1.0 - dt_slam / 0.22)
            shake_x = int(amp * math.sin(dt_slam * 95.0))
            shake_y = int(amp * math.cos(dt_slam * 110.0))

    nw, nh = int(W * scale), int(H * scale)
    resized = base_img.resize((nw, nh), Image.Resampling.BICUBIC)
    left = max(0, min(nw - W, (nw - W) // 2 + pan_x + shake_x))
    top = max(0, min(nh - H, int((nh - H) * top_bias) + shake_y))
    frame = resized.crop((left, top, left + W, top + H)).convert("RGBA")

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top progress bar
    draw.rectangle([(0, 0), (W, 10)], fill=(17, 17, 17, 200))
    draw.rectangle([(0, 0), (int(W * global_progress), 10)], fill=(255, 209, 0, 255))

    show_hook_banner = bool(gancho_topo and global_time <= 3.0)
    if show_hook_banner:
        draw_top_hook_banner(draw, gancho_topo)
    else:
        # Watermark pill safely below top notch/UI when hook banner is absent
        wm_text = "PAGA E NÃO CHORA"
        wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
        wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]
        draw.rounded_rectangle([(44, 150), (44 + wm_w + 36, 150 + wm_h + 18)], radius=12, fill=(255, 209, 0, 230), outline=(17, 17, 17, 255), width=4)
        draw.text((62, 157), wm_text, font=font_wm, fill=(17, 17, 17, 255))

    # Animated comic stamp positioned safely below hook banner and above eyes when banner is absent
    if stamp_cfg:
        stamp_center_y = 385 if show_hook_banner else 225
        stamp_min_y = 305 if show_hook_banner else 105
        draw_comic_stamp(overlay, stamp_cfg["text"], stamp_cfg["color"], t_local - stamp_cfg["delay"], font_stamp, center_y=stamp_center_y, min_y=stamp_min_y)

    # Speaker comic badge (moved up inside universal TikTok/Reels/Shorts safe zone)
    badge_y = 1030
    sb_bbox = draw.textbbox((0, 0), speaker, font=font_badge)
    sb_w, sb_h = sb_bbox[2] - sb_bbox[0], sb_bbox[3] - sb_bbox[1]
    bx1 = (W - (sb_w + 48)) // 2
    by1 = badge_y
    bx2 = bx1 + sb_w + 48
    by2 = by1 + sb_h + 20
    draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=12, fill=(17, 17, 17, 230))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=12, fill=hex_to_rgb(badge_color) + (255,), outline=(17, 17, 17, 255), width=4)
    draw.text((bx1 + 24, by1 + 8), speaker, font=font_badge, fill=(255, 255, 255, 255))

    # Subtitles (max width W - 260 = 820px, centered, staying safely above y=1320 and left of right buttons)
    if chunk_words:
        display_words = [w["word"].upper() for w in chunk_words]
        lines = []
        current_line, current_indices = [], []
        for idx, wd in enumerate(display_words):
            test = " ".join(current_line + [wd])
            tb = draw.textbbox((0, 0), test, font=font_sub)
            if (tb[2] - tb[0]) > (W - 260) and current_line:
                lines.append((current_line, current_indices))
                current_line, current_indices = [wd], [idx]
            else:
                current_line.append(wd)
                current_indices.append(idx)
        if current_line:
            lines.append((current_line, current_indices))

        y_cursor = 1115
        for line_words, line_indices in lines[:2]:
            full_line = " ".join(line_words)
            lb = draw.textbbox((0, 0), full_line, font=font_sub)
            x_cursor = (W - (lb[2] - lb[0])) // 2
            for wd, orig_idx in zip(line_words, line_indices):
                clean_wd = re.sub(r"[^\wÀ-ÿ]", "", wd.lower())
                if orig_idx == active_word_idx:
                    fill_color = (230, 57, 70, 255) if clean_wd in active_highlights else (255, 209, 0, 255)
                else:
                    fill_color = (255, 255, 255, 255)
                draw.text((x_cursor, y_cursor), wd, font=font_sub, fill=fill_color, stroke_width=8, stroke_fill=(17, 17, 17, 255))
                wb = draw.textbbox((0, 0), wd + " ", font=font_sub)
                x_cursor += (wb[2] - wb[0])
            y_cursor += 86

    return Image.alpha_composite(frame, overlay).convert("RGB")


def extract_cover_headline(roteiro):
    """Extract a complete, punchy uppercase headline (preferring gancho_topo or 1st hook clause)."""
    gancho = (roteiro.get("gancho_topo") or "").strip()
    if gancho:
        return gancho.upper()
    titulo = (roteiro.get("titulo") or "").strip()
    clauses = re.findall(r"[^?!:]+[?!:]?", titulo)
    clauses = [c.strip() for c in clauses if c.strip()]
    if clauses:
        first = clauses[0]
        if len(first.split()) <= 12:
            return first.upper()
        return " ".join(first.split()[:10]).upper()
    return titulo.upper()


def generate_episode_cover(base_img, headline, out_path, font_hook, font_wm):
    """Generate a clean vertical 9:16 cover image (<episodio>_capa.jpg) with title in the clean lower-center safe zone."""
    frame = base_img.copy().convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top-left watermark pill inside safe zone
    wm_text = "PAGA E NÃO CHORA"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
    wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]
    draw.rounded_rectangle([(44, 260), (44 + wm_w + 36, 260 + wm_h + 18)], radius=12, fill=(255, 209, 0, 240), outline=(17, 17, 17, 255), width=4)
    draw.text((62, 267), wm_text, font=font_wm, fill=(17, 17, 17, 255))

    # Wrap headline cleanly into up to 3 lines
    words = headline.split()
    lines = []
    cur = []
    for wd in words:
        test = " ".join(cur + [wd])
        tb = draw.textbbox((0, 0), test, font=font_hook)
        if (tb[2] - tb[0]) > (W - 180) and cur:
            lines.append(" ".join(cur))
            cur = [wd]
        else:
            cur.append(wd)
    if cur:
        lines.append(" ".join(cur))
    lines = lines[:3]

    line_heights = []
    max_lw = 0
    for ln in lines:
        lb = draw.textbbox((0, 0), ln, font=font_hook)
        max_lw = max(max_lw, lb[2] - lb[0])
        line_heights.append(lb[3] - lb[1])

    pad_x, pad_y = 42, 26
    line_gap = 14
    total_th = sum(line_heights) + line_gap * max(0, len(lines) - 1)
    box_w = min(W - 90, max_lw + pad_x * 2)
    box_h = total_th + pad_y * 2
    bx1 = (W - box_w) // 2
    # Position in clean lower-center zone: visible in 1:1, 4:5, and 9:16 grids without covering faces
    by1 = max(1160, min(1290, 1380 - box_h))
    bx2 = bx1 + box_w
    by2 = by1 + box_h

    draw.rounded_rectangle([(bx1 + 8, by1 + 8), (bx2 + 8, by2 + 8)], radius=20, fill=(17, 17, 17, 235))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=20, fill=(255, 209, 0, 252), outline=(17, 17, 17, 255), width=6)

    y_cur = by1 + pad_y - 4
    for ln, lh in zip(lines, line_heights):
        lb = draw.textbbox((0, 0), ln, font=font_hook)
        lw = lb[2] - lb[0]
        draw.text(((W - lw) // 2, y_cur), ln, font=font_hook, fill=(17, 17, 17, 255))
        y_cur += lh + line_gap

    out_rgb = Image.alpha_composite(frame, overlay).convert("RGB")
    out_rgb.save(out_path, format="JPEG", quality=93)
    print(f"Cover saved -> {out_path}")
    return out_rgb


def export_platform_variants(ffmpeg_exe, out_video):
    """Generate 3 distinct platform renders (_yt, _ig, _tt) to avoid cross-post duplicate/MD5/pHash penalties."""
    base = re.sub(r"_v2_oficial\.mp4$", "", out_video)
    if base == out_video:
        base = os.path.splitext(out_video)[0]
    yt_path = f"{base}_yt.mp4"
    ig_path = f"{base}_ig.mp4"
    tt_path = f"{base}_tt.mp4"

    # 1. YouTube Shorts: clean high-profile H.264, zero metadata, 48kHz (single loudnorm already applied in master)
    subprocess.run([
        ffmpeg_exe, "-y", "-i", out_video,
        "-map_metadata", "-1", "-fflags", "+bitexact",
        "-vf", "fps=30,scale=1080:1920:flags=lanczos,setsar=1,format=yuv420p",
        "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-crf", "19", "-g", "60", "-keyint_min", "60",
        "-c:a", "aac", "-ar", "48000", "-b:a", "192k", "-movflags", "+faststart",
        yt_path,
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    # 2. Instagram Reels: micro-crop 1060x1884 + slight contrast/sat + +0.6% tempo/pitch + 0.18s pad, <18MB (no 3rd recompress)
    subprocess.run([
        ffmpeg_exe, "-y", "-i", out_video,
        "-map_metadata", "-1", "-fflags", "+bitexact",
        "-vf", "setpts=PTS/1.006,crop=1060:1884:12:16,scale=1080:1920:flags=lanczos,eq=contrast=1.02:saturation=1.03,tpad=stop_mode=clone:stop_duration=0.18,fps=30,setsar=1,format=yuv420p",
        "-af", "aresample=48000,asetrate=48000*1.006,aresample=48000,apad=pad_dur=0.18",
        "-shortest",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-crf", "21", "-maxrate", "3500k", "-bufsize", "7000k", "-g", "60", "-keyint_min", "60",
        "-c:a", "aac", "-ar", "48000", "-b:a", "128k", "-movflags", "+faststart",
        ig_path,
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    # 3. TikTok: tiny 0.25deg rotation + opposite micro-crop 1056x1878 + -0.7% tempo/pitch + 0.32s pad
    subprocess.run([
        ffmpeg_exe, "-y", "-i", out_video,
        "-map_metadata", "-1", "-fflags", "+bitexact",
        "-vf", "setpts=PTS/0.993,rotate=0.00436:fillcolor=black:bilinear=1,crop=1056:1878:6:24,scale=1080:1920:flags=lanczos,eq=contrast=1.015:saturation=0.985,tpad=stop_mode=clone:stop_duration=0.32,fps=30,setsar=1,format=yuv420p",
        "-af", "aresample=48000,asetrate=48000*0.993,aresample=48000,apad=pad_dur=0.32",
        "-shortest",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-crf", "21", "-g", "45", "-keyint_min", "45",
        "-c:a", "aac", "-ar", "48000", "-b:a", "160k", "-movflags", "+faststart",
        tt_path,
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    print(f"Platform variants saved -> {yt_path}, {ig_path}, {tt_path}")


def main():
    ep_dir = sys.argv[1]
    cover_only = "--cover-only" in sys.argv[2:]
    skip_variants = "--no-variants" in sys.argv[2:]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with open(os.path.join(ep_dir, "roteiro.json"), "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    cenas_dir = os.path.join(ep_dir, "cenas")
    font_wm = get_font(28)
    font_cover = get_font(52)

    # Always generate clean episode cover from cena_01.jpg
    first_cena_name = roteiro["falas"][0]["cena"] if roteiro.get("falas") else "cena_01.jpg"
    cover_src_path = os.path.join(cenas_dir, first_cena_name)
    cover_out_path = os.path.join(ep_dir, f"{roteiro['episodio']}_capa.jpg")
    cover_rgb = None
    if os.path.exists(cover_src_path):
        im_cov = Image.open(cover_src_path).convert("RGB")
        im_ratio = im_cov.width / im_cov.height
        target_ratio = W / H
        if im_ratio > target_ratio:
            nh, nw = H, int(H * im_ratio)
        else:
            nw, nh = W, int(W / im_ratio)
        im_cov = im_cov.resize((nw, nh), Image.Resampling.LANCZOS)
        l, t = (nw - W) // 2, (nh - H) // 2
        im_cov = im_cov.crop((l, t, l + W, t + H))
        cover_rgb = generate_episode_cover(im_cov, extract_cover_headline(roteiro), cover_out_path, font_cover, font_wm)

    if cover_only:
        return

    gancho_topo = (roteiro.get("gancho_topo") or "").strip()
    ep_highlights = expand_highlight_tokens(roteiro.get("highlights_red", []))

    audios_dir = os.path.join(ep_dir, "audios_v2")
    out_video = os.path.join(ep_dir, f"{roteiro['episodio']}_v2_oficial.mp4")

    cover_intro_sec = (COVER_FLASH_FRAMES / FPS) if cover_rgb is not None else 0.0
    segments = []
    sfx_events = []
    t_cursor = cover_intro_sec
    for idx, fala in enumerate(roteiro["falas"], start=1):
        audio_path = os.path.join(audios_dir, f"fala_{idx:02d}.wav")
        meta_path = os.path.join(audios_dir, f"fala_{idx:02d}.json")
        dur = get_audio_duration(ffmpeg_exe, audio_path)
        with open(meta_path, "r", encoding="utf-8") as mf:
            words = json.load(mf)
        seg_dur = dur + PAUSE_BETWEEN_LINES

        if idx > 1:
            sfx_events.append((t_cursor, "pop"))
        # Add soft whoosh on sub-shot transitions inside long lines
        sub_t = SUB_SHOT_SEC
        while sub_t < dur - 0.35:
            sfx_events.append((t_cursor + sub_t, "whoosh"))
            sub_t += SUB_SHOT_SEC
        if re.search(r"(R\$|\d+\s*%|por cento)", fala.get("texto", ""), flags=re.IGNORECASE):
            sfx_events.append((t_cursor + min(0.6, dur * 0.4), "ding"))

        stamp_cfg = None
        if "carimbo" in fala and fala["carimbo"]:
            c = fala["carimbo"]
            delay_val = float(c.get("atraso", 1.2))
            if idx == 1 and gancho_topo and delay_val < 1.6:
                delay_val = 1.6  # Keep Cena 1 clean for gancho_topo in 0.0-1.6s, then slam as pattern interrupt
            stamp_cfg = {
                "text": c["texto"],
                "color": hex_to_rgb(c.get("cor", "#E63946")),
                "delay": delay_val,
            }
        elif roteiro["episodio"] == "ep01_imposto_do_pecado":
            stamp_cfg = SCENE_STAMPS.get(idx)
        if stamp_cfg:
            sfx_events.append((t_cursor + stamp_cfg["delay"], "stamp"))

        segments.append({
            "idx": idx,
            "cena": os.path.join(cenas_dir, fala["cena"]),
            "personagem": fala["personagem"],
            "cor_selo": fala["cor_selo"],
            "audio_path": audio_path,
            "seg_dur": seg_dur,
            "groups": group_words(words, max_words=2),
            "stamp_cfg": stamp_cfg,
        })
        t_cursor += seg_dur

    total_dur = t_cursor
    print(f"Total V2 duration: {total_dur:.2f}s ({len(segments)} falas)")

    sfx_wav = os.path.join(ep_dir, "sfx_v2.wav")
    generate_sfx_track(sfx_wav, total_dur, sfx_events)

    audio_mix_path = os.path.join(ep_dir, "audio_final_v2.wav")
    inputs = []
    filter_parts = []
    concat_inputs = []
    if cover_intro_sec > 0:
        filter_parts.append(f"anullsrc=r=48000:cl=stereo:d={cover_intro_sec:.4f}[a_intro]")
        concat_inputs.append("[a_intro]")
    for i, seg in enumerate(segments):
        inputs += ["-i", seg["audio_path"]]
        filter_parts.append(f"[{i}:a]apad=pad_dur={PAUSE_BETWEEN_LINES},atrim=0:{seg['seg_dur']:.4f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        concat_inputs.append(f"[a{i}]")
    sfx_idx = len(segments)
    inputs += ["-i", sfx_wav]
    bgm_path = os.path.join(REPO_ROOT, "identidade-visual", "bgm.mp3")
    if os.path.exists(bgm_path):
        bgm_idx = len(segments) + 1
        inputs += ["-stream_loop", "-1", "-i", bgm_path]
        mix_expr = (
            f"[voices][{sfx_idx}:a][{bgm_idx}:a]amix=inputs=3:duration=first:weights=1.0 0.45 0.14:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[outa]"
        )
    else:
        mix_expr = (
            f"[voices][{sfx_idx}:a]amix=inputs=2:duration=first:weights=1.0 0.45:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[outa]"
        )
    filter_str = (
        ";".join(filter_parts)
        + f";{''.join(concat_inputs)}concat=n={len(concat_inputs)}:v=0:a=1[voices]"
        + f";{mix_expr}"
    )

    subprocess.run(
        [ffmpeg_exe, "-y"] + inputs + ["-filter_complex", filter_str, "-map", "[outa]", "-ar", "48000", "-ac", "2", audio_mix_path],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )

    loaded_images = {}
    for seg in segments:
        p = seg["cena"]
        if p not in loaded_images:
            im = Image.open(p).convert("RGB")
            im_ratio = im.width / im.height
            target_ratio = W / H
            if im_ratio > target_ratio:
                nh, nw = H, int(H * im_ratio)
            else:
                nw, nh = W, int(W / im_ratio)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            l, t = (nw - W) // 2, (nh - H) // 2
            loaded_images[p] = im.crop((l, t, l + W, t + H))

    font_sub = get_font(68)
    font_badge = get_font(36)
    font_stamp = get_font(56)

    ff_cmd = [
        ffmpeg_exe, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", audio_mix_path,
        "-map_metadata", "-1", "-fflags", "+bitexact",
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        out_video,
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    total_frames = int(math.ceil(total_dur * FPS))
    frame_idx = 0

    if cover_rgb is not None:
        cover_bytes = cover_rgb.tobytes()
        for _ in range(COVER_FLASH_FRAMES):
            proc.stdin.write(cover_bytes)
            frame_idx += 1

    for seg_i, seg in enumerate(segments):
        seg_frames = int(round(seg["seg_dur"] * FPS))
        base_img = loaded_images[seg["cena"]]
        zoom_in = (seg_i % 2 == 0)
        groups = seg["groups"]

        for f_local in range(seg_frames):
            t_local = f_local / FPS
            global_progress = min(1.0, frame_idx / max(1, total_frames - 1))

            active_group = groups[-1] if groups else []
            active_word_idx = -1
            for g in groups:
                if t_local <= g[-1]["end"] + 0.12:
                    active_group = g
                    for wi, w in enumerate(g):
                        if w["start"] - 0.05 <= t_local <= w["end"] + 0.12:
                            active_word_idx = wi
                    break

            img = render_scene_frame(
                base_img=base_img, t_local=t_local, seg_dur=seg["seg_dur"],
                zoom_in=zoom_in, speaker=seg["personagem"], badge_color=seg["cor_selo"],
                chunk_words=active_group, active_word_idx=active_word_idx,
                global_progress=global_progress, stamp_cfg=seg["stamp_cfg"],
                font_sub=font_sub, font_badge=font_badge, font_wm=font_wm, font_stamp=font_stamp,
                global_time=frame_idx / FPS, gancho_topo=gancho_topo,
                highlight_red=ep_highlights,
            )
            proc.stdin.write(img.tobytes())
            frame_idx += 1

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        print(stderr_out)
        raise RuntimeError(f"ffmpeg failed with code {ret}")

    print(f"SUCCESS V2! Video rendered to: {out_video}")
    if not skip_variants:
        export_platform_variants(ffmpeg_exe, out_video)


if __name__ == "__main__":
    main()
