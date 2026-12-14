import array
import json
import math
import os
import re
import subprocess
import sys
import wave
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
PAUSE_BETWEEN_LINES = 0.10

HIGHLIGHT_RED = {
    "imposto", "impostos", "pecado", "seletivo", "2027", "taxa", "extra",
    "cerveja", "cervejinha", "refrigerante", "cigarros", "governo",
    "poluentes", "susto", "paga", "chora", "zero", "grátis", "caro", "cara",
    "subir", "fake", "news", "golpe", "salário", "boleto", "boletos",
    "aluguel", "carne", "picanha", "nota", "ipva", "jatinho", "iate",
    "lancha", "bilionário", "28", "100", "60", "dinheiro", "multa",
    "receita", "quebrar", "desconto", "remédio", "remédios", "pix",
    "uber", "ifood", "mei", "simples"
}

# Optional comic stamp slams per scene index (1-based)
SCENE_STAMPS = {
    1: {"text": "IMPOSTO ZERO!", "color": (46, 125, 50), "delay": 1.0},
    2: {"text": "IMPOSTO DO PECADO!", "color": (230, 57, 70), "delay": 4.2},
    3: {"text": "VALE EM 2027", "color": (230, 57, 70), "delay": 0.8},
    5: {"text": "TAXA EXTRA!", "color": (230, 57, 70), "delay": 5.5},
}

def get_font(size):
    candidates = [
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

def group_words(words, max_words=4):
    groups = []
    i = 0
    while i < len(words):
        chunk = words[i:i + max_words]
        if len(words) - (i + max_words) == 1:
            chunk = words[i:i + max_words + 1]
            i += max_words + 1
        else:
            i += max_words
        groups.append(chunk)
    return groups

def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def generate_sfx_track(out_wav, total_dur, sfx_events, sr=44100):
    """Synthesize subtle crisp comic SFX (pop/whoosh on cuts, thud on stamps) into a stereo WAV."""
    n_samples = int(math.ceil(total_dur * sr))
    buf = [0.0] * n_samples

    for ev_time, ev_type in sfx_events:
        start_i = int(ev_time * sr)
        if ev_type == "pop":
            dur_s = 0.12
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 28.0)
                freq = 320.0 + 480.0 * (1.0 - t / dur_s)
                buf[start_i + k] += 0.22 * env * math.sin(2.0 * math.pi * freq * t)
        elif ev_type == "thud":
            dur_s = 0.22
            length = int(dur_s * sr)
            for k in range(length):
                if start_i + k >= n_samples:
                    break
                t = k / sr
                env = math.exp(-t * 18.0)
                freq = 135.0 * math.exp(-t * 6.0) + 45.0
                buf[start_i + k] += 0.35 * env * math.sin(2.0 * math.pi * freq * t)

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

def draw_comic_stamp(overlay, text, color_rgb, t_since_slam, font_stamp, base_y=135):
    if t_since_slam < 0:
        return
    # Slam scale animation: starts huge (1.9x) and snaps down to 1.0x in 0.14s
    if t_since_slam < 0.14:
        p = t_since_slam / 0.14
        scale = 1.9 - 0.9 * (p * p)
        alpha = int(min(255, 120 + 135 * p))
    else:
        scale = 1.0
        alpha = 245

    tmp = Image.new("RGBA", (780, 180), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    tb = td.textbbox((0, 0), text, font=font_stamp)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 34, 22
    rx1 = (780 - (tw + pad_x * 2)) // 2
    ry1 = (180 - (th + pad_y * 2)) // 2
    rx2 = rx1 + tw + pad_x * 2
    ry2 = ry1 + th + pad_y * 2

    # White backing + thick colored stamp border
    td.rounded_rectangle([(rx1, ry1), (rx2, ry2)], radius=14, fill=(255, 255, 255, int(alpha * 0.92)), outline=color_rgb + (alpha,), width=10)
    td.text((rx1 + pad_x, ry1 + pad_y - 4), text, font=font_stamp, fill=color_rgb + (alpha,))

    rotated = tmp.rotate(-10, resample=Image.Resampling.BICUBIC, expand=True)
    if abs(scale - 1.0) > 0.01:
        nw = max(1, int(rotated.width * scale))
        nh = max(1, int(rotated.height * scale))
        rotated = rotated.resize((nw, nh), Image.Resampling.BILINEAR)

    px = (W - rotated.width) // 2
    py = base_y - (rotated.height - 180) // 2
    overlay.alpha_composite(rotated, (px, max(40, py)))

def draw_top_hook_banner(draw, text, font_hook):
    hook_text = text.upper()
    hb = draw.textbbox((0, 0), hook_text, font=font_hook)
    hw, hh = hb[2] - hb[0], hb[3] - hb[1]
    pad_x, pad_y = 32, 16
    box_w = min(W - 80, hw + pad_x * 2)
    bx1 = (W - box_w) // 2
    by1 = 115
    bx2 = bx1 + box_w
    by2 = by1 + hh + pad_y * 2
    draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=14, fill=(17, 17, 17, 230))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=14, fill=(255, 209, 0, 250), outline=(17, 17, 17, 255), width=5)
    tx = (W - hw) // 2
    draw.text((tx, by1 + pad_y - 2), hook_text, font=font_hook, fill=(17, 17, 17, 255))

def render_scene_frame(base_img, t_local, seg_dur, zoom_in, speaker, badge_color, chunk_words, active_word_idx, global_progress, stamp_cfg, font_sub, font_badge, font_wm, font_stamp, global_time=0.0, gancho_topo="", font_hook=None, highlight_red=None):
    progress = min(1.0, t_local / max(0.01, seg_dur))
    active_highlights = highlight_red if highlight_red is not None else HIGHLIGHT_RED

    # Punchy comic intro pop (first 0.18s) + gentle breathing/Ken Burns motion
    intro_boost = 0.04 * max(0.0, 1.0 - t_local / 0.18)
    breath = 0.008 * math.sin(t_local * 4.5)
    base_scale = (1.01 + 0.05 * progress) if zoom_in else (1.06 - 0.05 * progress)
    scale = base_scale + intro_boost + breath

    # Subtle screen shake right when a comic stamp slams!
    shake_x, shake_y = 0, 0
    if stamp_cfg:
        dt_slam = t_local - stamp_cfg["delay"]
        if 0.0 <= dt_slam <= 0.22:
            amp = 14.0 * (1.0 - dt_slam / 0.22)
            shake_x = int(amp * math.sin(dt_slam * 95.0))
            shake_y = int(amp * math.cos(dt_slam * 110.0))

    nw, nh = int(W * scale), int(H * scale)
    resized = base_img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = max(0, min(nw - W, (nw - W) // 2 + shake_x))
    top = max(0, min(nh - H, (nh - H) // 2 + shake_y))
    frame = resized.crop((left, top, left + W, top + H)).convert("RGBA")

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top progress bar
    draw.rectangle([(0, 0), (W, 12)], fill=(17, 17, 17, 200))
    draw.rectangle([(0, 0), (int(W * global_progress), 12)], fill=(255, 209, 0, 255))

    # Watermark pill top-left
    wm_text = "PAGA E NÃO CHORA"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
    wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]
    draw.rounded_rectangle([(36, 40), (36 + wm_w + 40, 40 + wm_h + 20)], radius=12, fill=(255, 209, 0, 235), outline=(17, 17, 17, 255), width=4)
    draw.text((56, 48), wm_text, font=font_wm, fill=(17, 17, 17, 255))

    show_hook_banner = bool(gancho_topo and font_hook is not None and global_time <= 2.5)
    if show_hook_banner:
        draw_top_hook_banner(draw, gancho_topo, font_hook)

    # Animated comic stamp if configured for this scene
    if stamp_cfg:
        stamp_base_y = 260 if show_hook_banner else 135
        draw_comic_stamp(overlay, stamp_cfg["text"], stamp_cfg["color"], t_local - stamp_cfg["delay"], font_stamp, base_y=stamp_base_y)

    # Speaker comic badge (positioned inside Reels/TikTok safe zone)
    badge_y = 1180
    sb_bbox = draw.textbbox((0, 0), speaker, font=font_badge)
    sb_w, sb_h = sb_bbox[2] - sb_bbox[0], sb_bbox[3] - sb_bbox[1]
    bx1 = (W - (sb_w + 48)) // 2
    by1 = badge_y
    bx2 = bx1 + sb_w + 48
    by2 = by1 + sb_h + 22
    draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=12, fill=(17, 17, 17, 230))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=12, fill=hex_to_rgb(badge_color) + (255,), outline=(17, 17, 17, 255), width=4)
    draw.text((bx1 + 24, by1 + 8), speaker, font=font_badge, fill=(255, 255, 255, 255))

    # Subtitles (positioned inside Reels/TikTok safe zone)
    if chunk_words:
        display_words = [w["word"].upper() for w in chunk_words]
        lines = []
        current_line, current_indices = [], []
        for idx, wd in enumerate(display_words):
            test = " ".join(current_line + [wd])
            tb = draw.textbbox((0, 0), test, font=font_sub)
            if (tb[2] - tb[0]) > (W - 140) and current_line:
                lines.append((current_line, current_indices))
                current_line, current_indices = [wd], [idx]
            else:
                current_line.append(wd)
                current_indices.append(idx)
        if current_line:
            lines.append((current_line, current_indices))

        y_cursor = 1275
        for line_words, line_indices in lines:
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
            y_cursor += 96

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

    # Top-left watermark pill
    wm_text = "PAGA E NÃO CHORA"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
    wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]
    draw.rounded_rectangle([(36, 40), (36 + wm_w + 40, 40 + wm_h + 20)], radius=12, fill=(255, 209, 0, 240), outline=(17, 17, 17, 255), width=4)
    draw.text((56, 48), wm_text, font=font_wm, fill=(17, 17, 17, 255))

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
    by1 = max(1240, min(1330, 1460 - box_h))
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

def main():
    ep_dir = sys.argv[1]
    cover_only = "--cover-only" in sys.argv[2:]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with open(os.path.join(ep_dir, "roteiro.json"), "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    cenas_dir = os.path.join(ep_dir, "cenas")
    font_wm = get_font(30)
    font_cover = get_font(52)

    # Always generate clean episode cover from cena_01.jpg
    first_cena_name = roteiro["falas"][0]["cena"] if roteiro.get("falas") else "cena_01.jpg"
    cover_src_path = os.path.join(cenas_dir, first_cena_name)
    cover_out_path = os.path.join(ep_dir, f"{roteiro['episodio']}_capa.jpg")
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
        generate_episode_cover(im_cov, extract_cover_headline(roteiro), cover_out_path, font_cover, font_wm)

    if cover_only:
        return

    gancho_topo = (roteiro.get("gancho_topo") or "").strip()
    ep_highlights = set(HIGHLIGHT_RED)
    for kw in roteiro.get("highlights_red", []):
        if isinstance(kw, str) and kw.strip():
            ep_highlights.add(re.sub(r"[^\wÀ-ÿ]", "", kw.strip().lower()))

    audios_dir = os.path.join(ep_dir, "audios_v2")
    out_video = os.path.join(ep_dir, f"{roteiro['episodio']}_v2_oficial.mp4")

    segments = []
    sfx_events = []
    t_cursor = 0.0
    for idx, fala in enumerate(roteiro["falas"], start=1):
        audio_path = os.path.join(audios_dir, f"fala_{idx:02d}.wav")
        meta_path = os.path.join(audios_dir, f"fala_{idx:02d}.json")
        dur = get_audio_duration(ffmpeg_exe, audio_path)
        with open(meta_path, "r", encoding="utf-8") as mf:
            words = json.load(mf)
        if idx > 1:
            sfx_events.append((t_cursor, "pop"))
        stamp_cfg = None
        if "carimbo" in fala and fala["carimbo"]:
            c = fala["carimbo"]
            stamp_cfg = {
                "text": c["texto"],
                "color": hex_to_rgb(c.get("cor", "#E63946")),
                "delay": float(c.get("atraso", 1.2)),
            }
        elif roteiro["episodio"] == "ep01_imposto_do_pecado":
            stamp_cfg = SCENE_STAMPS.get(idx)
        if stamp_cfg:
            sfx_events.append((t_cursor + stamp_cfg["delay"], "thud"))
        segments.append({
            "idx": idx,
            "cena": os.path.join(cenas_dir, fala["cena"]),
            "personagem": fala["personagem"],
            "cor_selo": fala["cor_selo"],
            "audio_path": audio_path,
            "seg_dur": dur + PAUSE_BETWEEN_LINES,
            "groups": group_words(words, max_words=3),
            "stamp_cfg": stamp_cfg,
        })
        t_cursor += dur + PAUSE_BETWEEN_LINES

    total_dur = t_cursor
    print(f"Total V2 duration: {total_dur:.2f}s ({len(segments)} falas)")

    # Generate SFX WAV
    sfx_wav = os.path.join(ep_dir, "sfx_v2.wav")
    generate_sfx_track(sfx_wav, total_dur, sfx_events)

    # Concatenate voices and mix with SFX
    audio_mix_path = os.path.join(ep_dir, "audio_final_v2.wav")
    inputs = []
    filter_parts = []
    concat_inputs = []
    for i, seg in enumerate(segments):
        inputs += ["-i", seg["audio_path"]]
        filter_parts.append(f"[{i}:a]apad=pad_dur={PAUSE_BETWEEN_LINES},atrim=0:{seg['seg_dur']:.4f},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo[a{i}]")
        concat_inputs.append(f"[a{i}]")
    sfx_idx = len(segments)
    inputs += ["-i", sfx_wav]
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bgm_path = os.path.join(repo_root, "identidade-visual", "bgm.mp3")
    if os.path.exists(bgm_path):
        bgm_idx = len(segments) + 1
        inputs += ["-stream_loop", "-1", "-i", bgm_path]
        mix_expr = f"[voices][{sfx_idx}:a][{bgm_idx}:a]amix=inputs=3:duration=first:weights=1.0 0.55 0.07[outa]"
    else:
        mix_expr = f"[voices][{sfx_idx}:a]amix=inputs=2:duration=first:weights=1.0 0.55[outa]"
    filter_str = (
        ";".join(filter_parts)
        + f";{''.join(concat_inputs)}concat=n={len(segments)}:v=0:a=1[voices]"
        + f";{mix_expr}"
    )

    subprocess.run(
        [ffmpeg_exe, "-y"] + inputs + ["-filter_complex", filter_str, "-map", "[outa]", "-ar", "44100", "-ac", "2", audio_mix_path],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )

    # Load images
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

    font_sub = get_font(74)
    font_badge = get_font(38)
    font_wm = get_font(30)
    font_stamp = get_font(58)
    font_hook = get_font(44)

    ff_cmd = [
        ffmpeg_exe, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", audio_mix_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        out_video,
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    total_frames = int(math.ceil(total_dur * FPS))
    frame_idx = 0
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
                font_hook=font_hook, highlight_red=ep_highlights,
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

if __name__ == "__main__":
    main()
