"""Rig 2D programmatic animation renderer (v3) for Paga e Não Chora — R$ 0,00 cost.

Upgrades static scenes to animated talking characters:
  - Audio-driven RMS lip-sync (pure stdlib wave + struct, no numpy/cv2 needed)
  - Automatic eye blinking + energetic speaker bounce/tilt + idle breathing co-star
  - Full 2D Stage mode (cenas/bg_01.jpg..bg_06.jpg) OR Legacy cutout mode (cenas/cena_01.jpg)
  - Reuses proven safe-zone subtitles, top hook banner, stamps, SFX, -14 LUFS 48kHz mix, and _yt/_ig/_tt exports
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import subprocess
import sys
import wave

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageEnhance

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts.montar_video_v2 import (
    COVER_FLASH_FRAMES,
    FPS,
    H,
    PAUSE_BETWEEN_LINES,
    REPO_ROOT,
    SUB_SHOT_SEC,
    W,
    draw_comic_stamp,
    draw_top_hook_banner,
    expand_highlight_tokens,
    export_platform_variants,
    extract_cover_headline,
    generate_episode_cover,
    generate_sfx_track,
    get_audio_duration,
    get_font,
    group_words,
    hex_to_rgb,
)

SPRITES_DIR = os.path.join(REPO_ROOT, "identidade-visual", "sprites")


def normalize_char_key(name: str) -> str:
    n = (name or "").upper()
    if "LEÃO" in n or "LEAO" in n:
        return "leao"
    if "ZÉ" in n or "ZE" in n:
        return "ze"
    if "JORGE" in n:
        return "jorge"
    return "leao"


def load_sprites() -> dict[str, dict[str, Image.Image]]:
    sprites: dict[str, dict[str, Image.Image]] = {}
    for ckey in ("leao", "ze", "jorge"):
        sprites[ckey] = {}
        for st in ("closed", "open", "blink"):
            p = os.path.join(SPRITES_DIR, f"{ckey}_{st}.png")
            if not os.path.isfile(p):
                raise FileNotFoundError(f"Sprite ausente: {p}. Rode scripts/gerar_sprites_rig2d.py primeiro.")
            sprites[ckey][st] = Image.open(p).convert("RGBA")
    return sprites


def compute_rms_envelope(wav_path: str, fps: int = FPS) -> list[float]:
    """Compute smoothed normalized RMS amplitude (0.0–1.0) per video frame using stdlib only."""
    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sw != 2 or nframes == 0:
        return [0.0]

    total_samples = nframes * nch
    samples = struct.unpack(f"<{total_samples}h", raw)
    # Mono stride
    mono = samples[::nch] if nch > 1 else samples

    step = max(1, int(round(sr / fps)))
    vals: list[float] = []
    for i in range(0, len(mono), step):
        chunk = mono[i:i + step]
        if not chunk:
            break
        acc = 0.0
        for s in chunk:
            acc += s * s
        rms = math.sqrt(acc / len(chunk)) / 32768.0
        vals.append(rms)

    if not vals:
        return [0.0]

    sorted_v = sorted(vals)
    p95 = sorted_v[min(len(sorted_v) - 1, int(len(sorted_v) * 0.95))]
    norm = max(0.03, p95)
    norm_vals = [min(1.0, v / norm) for v in vals]

    # 3-frame moving average for smooth cartoon motion
    smooth: list[float] = []
    for i in range(len(norm_vals)):
        lo = max(0, i - 1)
        hi = min(len(norm_vals), i + 2)
        smooth.append(sum(norm_vals[lo:hi]) / (hi - lo))
    return smooth


def mouth_state_for_frame(char_key: str, f_local: int, global_frame: int, rms_env: list[float], is_speaking: bool) -> str:
    """Select closed / open / blink frame using speech RMS + syllable flap + natural blink cycle."""
    # Independent deterministic blink period per character (2.7s–3.8s)
    period_frames = {"leao": 96, "ze": 82, "jorge": 110}.get(char_key, 90)
    offset_frames = {"leao": 14, "ze": 43, "jorge": 67}.get(char_key, 20)
    in_blink = ((global_frame + offset_frames) % period_frames) < 4

    if not is_speaking:
        return "blink" if in_blink else "closed"

    rms = rms_env[f_local] if f_local < len(rms_env) else 0.0
    if rms > 0.16:
        # Syllable flap on sustained loud vowel so mouth visibly animates instead of freezing open
        if rms > 0.65 and (f_local // 3) % 4 == 3:
            return "closed"
        return "open"
    return "blink" if in_blink else "closed"


def fit_cover_bg(path: str) -> Image.Image:
    im = Image.open(path).convert("RGB")
    im_ratio = im.width / im.height
    target_ratio = W / H
    if im_ratio > target_ratio:
        nh, nw = H, int(H * im_ratio)
    else:
        nw, nh = W, int(W / im_ratio)
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    l, t = (nw - W) // 2, (nh - H) // 2
    return im.crop((l, t, l + W, t + H))


SPRITE_CACHE: dict[tuple, Image.Image] = {}


def get_prepared_sprite(
    sprite_key: tuple[str, str],
    sprite_rgba: Image.Image,
    target_h: int,
    angle_deg: float = 0.0,
    dim: float = 1.0,
    flip_x: bool = False,
) -> Image.Image:
    """Cache resized/mirrored/dimmed/quantized-rotated sprites for 4x faster rendering on CPU."""
    q_h = int(round(target_h / 12.0)) * 12
    q_angle = round(angle_deg * 2.0) / 2.0
    if abs(q_angle) < 0.5:
        q_angle = 0.0
    q_dim = round(dim, 2)
    cache_key = (sprite_key, q_h, q_angle, q_dim, flip_x)
    cached = SPRITE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    sp = sprite_rgba
    if flip_x:
        sp = sp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    ratio = q_h / sp.height
    nw = max(1, int(round(sp.width * ratio)))
    nh = max(1, int(round(sp.height * ratio)))
    sp = sp.resize((nw, nh), Image.Resampling.BILINEAR)

    if q_dim < 0.99:
        rgb = ImageEnhance.Brightness(sp.convert("RGB")).enhance(q_dim)
        r, g, b = rgb.split()
        sp = Image.merge("RGBA", (r, g, b, sp.split()[3]))

    if abs(q_angle) >= 0.5:
        sp = sp.rotate(q_angle, resample=Image.Resampling.BICUBIC, expand=True)

    if len(SPRITE_CACHE) > 220:
        SPRITE_CACHE.clear()
    SPRITE_CACHE[cache_key] = sp
    return sp


def paste_sprite(
    canvas: Image.Image,
    sprite_key: tuple[str, str],
    sprite_rgba: Image.Image,
    target_h: int,
    center_x: int,
    bottom_y: int,
    angle_deg: float = 0.0,
    dim: float = 1.0,
    flip_x: bool = False,
) -> None:
    """Scale, optionally mirror/dim/tilt, and composite RGBA sprite anchored by bottom-center."""
    sp = get_prepared_sprite(sprite_key, sprite_rgba, target_h, angle_deg, dim, flip_x)
    px = center_x - sp.width // 2
    py = bottom_y - sp.height
    canvas.alpha_composite(sp, (px, py))


_GRADIENT_SCRIM: Image.Image | None = None


def get_bottom_scrim() -> Image.Image:
    """Smooth feathered gradient behind safe-zone captions (zero hard horizontal line)."""
    global _GRADIENT_SCRIM
    if _GRADIENT_SCRIM is not None:
        return _GRADIENT_SCRIM
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(920, 1460):
        t = (y - 920) / (1460 - 920)
        alpha = int(175 * math.sin(t * math.pi) ** 1.15)
        sd.line([(0, y), (W, y)], fill=(12, 18, 32, alpha))
    _GRADIENT_SCRIM = scrim
    return scrim


def render_v3_frame(
    bg_img: Image.Image,
    sprites: dict[str, dict[str, Image.Image]],
    legacy_mode: bool,
    speaker_key: str,
    co_star_key: str | None,
    speaker_side: str,
    t_local: float,
    f_local: int,
    global_frame: int,
    rms_env: list[float],
    zoom_in: bool,
    speaker_label: str,
    badge_color: str,
    chunk_words: list[dict],
    active_word_idx: int,
    global_progress: float,
    stamp_cfg: dict | None,
    font_sub,
    font_badge,
    font_wm,
    font_stamp,
    global_time: float,
    gancho_topo: str,
    highlight_red: set[str],
    money_pop: str | None = None,
) -> Image.Image:
    sub_idx = int(t_local // SUB_SHOT_SEC)
    sub_t = min(1.0, (t_local % SUB_SHOT_SEC) / SUB_SHOT_SEC)

    if sub_idx % 2 == 0:
        bg_scale = 1.02 + 0.05 * sub_t if zoom_in else 1.07 - 0.05 * sub_t
        pan_x = int((sub_t - 0.5) * 34 * (1 if zoom_in else -1))
    else:
        bg_scale = 1.09 + 0.04 * sub_t
        pan_x = int((sub_t - 0.5) * 26 * (-1 if zoom_in else 1))

    shake_x, shake_y = 0, 0
    if stamp_cfg:
        dt_slam = t_local - stamp_cfg["delay"]
        if 0.0 <= dt_slam <= 0.22:
            amp = 14.0 * (1.0 - dt_slam / 0.22)
            shake_x = int(amp * math.sin(dt_slam * 95.0))
            shake_y = int(amp * math.cos(dt_slam * 110.0))

    nw, nh = int(W * bg_scale), int(H * bg_scale)
    resized_bg = bg_img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = max(0, min(nw - W, (nw - W) // 2 + pan_x + shake_x))
    top = max(0, min(nh - H, (nh - H) // 2 + shake_y))
    frame = resized_bg.crop((left, top, left + W, top + H)).convert("RGBA")

    rms = rms_env[f_local] if f_local < len(rms_env) else 0.0

    # Grounded dual-character animated comic stage (big faces cleanly below stamp, legs grounded down behind captions)
    if not legacy_mode:
        left_x, right_x = 290, 790
        sp_x = left_x if speaker_side == "left" else right_x
        co_x = right_x if speaker_side == "left" else left_x

        if co_star_key and co_star_key != speaker_key:
            co_state = mouth_state_for_frame(co_star_key, f_local, global_frame, rms_env, is_speaking=False)
            idle_dy = int(round(5.0 * math.sin(global_time * 2.2)))
            paste_sprite(
                frame,
                (co_star_key, co_state),
                sprites[co_star_key][co_state],
                target_h=840,
                center_x=co_x + shake_x // 2,
                bottom_y=1355 + idle_dy + shake_y // 2,
                angle_deg=1.0 * math.sin(global_time * 1.4),
                dim=0.82,
                flip_x=(co_x > sp_x and co_star_key == "leao"),
            )

        sp_state = mouth_state_for_frame(speaker_key, f_local, global_frame, rms_env, is_speaking=True)
        bounce_dy = -int(round(20.0 * rms))
        talk_scale = 1.0 + 0.04 * rms
        talk_angle = (2.0 * rms * math.sin(global_time * 14.0)) if rms > 0.14 else 0.0
        punch_boost = 36 if (sub_idx % 2 == 1) else 0
        paste_sprite(
            frame,
            (speaker_key, sp_state),
            sprites[speaker_key][sp_state],
            target_h=int((960 + punch_boost) * talk_scale),
            center_x=sp_x + shake_x,
            bottom_y=1395 + bounce_dy + shake_y,
            angle_deg=talk_angle,
            dim=1.0,
            flip_x=(speaker_side == "right" and speaker_key == "leao"),
        )

        # Smooth feathered dark gradient behind subtitles (zero floating illusion, zero hard band)
        frame.alpha_composite(get_bottom_scrim())
    else:
        # Legacy compatibility mode: animate active character cutout cleanly in upper-right corner
        sp_state = mouth_state_for_frame(speaker_key, f_local, global_frame, rms_env, is_speaking=True)
        bounce_dy = -int(round(12.0 * rms))
        paste_sprite(
            frame,
            (speaker_key, sp_state),
            sprites[speaker_key][sp_state],
            target_h=int(470 * (1.0 + 0.03 * rms)),
            center_x=865,
            bottom_y=1030 + bounce_dy,
            angle_deg=1.6 * rms * math.sin(global_time * 13.0),
        )

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top progress bar
    draw.rectangle([(0, 0), (W, 10)], fill=(17, 17, 17, 200))
    draw.rectangle([(0, 0), (int(W * global_progress), 10)], fill=(255, 209, 0, 255))

    show_hook_banner = bool(gancho_topo and global_time <= 3.0)
    if show_hook_banner:
        draw_top_hook_banner(draw, gancho_topo)
    else:
        wm_text = "PAGA E NÃO CHORA"
        wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
        wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]
        draw.rounded_rectangle([(44, 150), (44 + wm_w + 36, 150 + wm_h + 18)], radius=12, fill=(255, 209, 0, 232), outline=(17, 17, 17, 255), width=4)
        draw.text((62, 157), wm_text, font=font_wm, fill=(17, 17, 17, 255))

    # Optional animated money/percent pop pill (when no stamp is slamming simultaneously)
    if money_pop and not stamp_cfg and 0.4 <= t_local <= 2.2:
        p = min(1.0, (t_local - 0.4) / 0.16)
        pop_y = int(310 - 18 * math.sin(p * math.pi * 0.5))
        fb = draw.textbbox((0, 0), money_pop, font=font_badge)
        fw, fh = fb[2] - fb[0], fb[3] - fb[1]
        mx1 = (W - (fw + 44)) // 2
        draw.rounded_rectangle([(mx1 + 4, pop_y + 4), (mx1 + fw + 48, pop_y + fh + 24)], radius=14, fill=(17, 17, 17, 230))
        draw.rounded_rectangle([(mx1, pop_y), (mx1 + fw + 44, pop_y + fh + 20)], radius=14, fill=(46, 125, 50, 248), outline=(17, 17, 17, 255), width=4)
        draw.text((mx1 + 22, pop_y + 8), money_pop, font=font_badge, fill=(255, 255, 255, 255))

    if stamp_cfg:
        # Positioned neatly above character heads (heads start around y=435)
        stamp_center_y = 355 if show_hook_banner else 270
        stamp_min_y = 295 if show_hook_banner else 190
        draw_comic_stamp(overlay, stamp_cfg["text"], stamp_cfg["color"], t_local - stamp_cfg["delay"], font_stamp, center_y=stamp_center_y, min_y=stamp_min_y)

    # Speaker comic badge (safe zone y=1030)
    badge_y = 1030
    sb_bbox = draw.textbbox((0, 0), speaker_label, font=font_badge)
    sb_w, sb_h = sb_bbox[2] - sb_bbox[0], sb_bbox[3] - sb_bbox[1]
    bx1 = (W - (sb_w + 48)) // 2
    by1 = badge_y
    bx2 = bx1 + sb_w + 48
    by2 = by1 + sb_h + 20
    draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=12, fill=(17, 17, 17, 230))
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=12, fill=hex_to_rgb(badge_color) + (255,), outline=(17, 17, 17, 255), width=4)
    draw.text((bx1 + 24, by1 + 8), speaker_label, font=font_badge, fill=(255, 255, 255, 255))

    # Subtitles (universal safe zone y=1115, max width W-260)
    if chunk_words:
        display_words = [w["word"].upper() for w in chunk_words]
        lines = []
        cur_line, cur_idx = [], []
        for idx, wd in enumerate(display_words):
            test = " ".join(cur_line + [wd])
            tb = draw.textbbox((0, 0), test, font=font_sub)
            if (tb[2] - tb[0]) > (W - 260) and cur_line:
                lines.append((cur_line, cur_idx))
                cur_line, cur_idx = [wd], [idx]
            else:
                cur_line.append(wd)
                cur_idx.append(idx)
        if cur_line:
            lines.append((cur_line, cur_idx))

        y_cursor = 1115
        for line_words, line_indices in lines[:2]:
            full_line = " ".join(line_words)
            lb = draw.textbbox((0, 0), full_line, font=font_sub)
            x_cursor = (W - (lb[2] - lb[0])) // 2
            for wd, orig_idx in zip(line_words, line_indices):
                clean_wd = re.sub(r"[^\wÀ-ÿ]", "", wd.lower())
                if orig_idx == active_word_idx:
                    fill_color = (230, 57, 70, 255) if clean_wd in highlight_red else (255, 209, 0, 255)
                else:
                    fill_color = (255, 255, 255, 255)
                draw.text((x_cursor, y_cursor), wd, font=font_sub, fill=fill_color, stroke_width=8, stroke_fill=(17, 17, 17, 255))
                wb = draw.textbbox((0, 0), wd + " ", font=font_sub)
                x_cursor += (wb[2] - wb[0])
            y_cursor += 86

    return Image.alpha_composite(frame, overlay).convert("RGB")


def build_v3_cover_base(bg_img: Image.Image, sprites: dict[str, dict[str, Image.Image]], speaker_key: str, co_star_key: str | None) -> Image.Image:
    """Composite vibrant background + expressive Rig 2D characters standing firmly on the floor."""
    base = bg_img.copy().convert("RGBA")
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    if co_star_key and co_star_key != speaker_key:
        sd.ellipse([(610, 1510), (920, 1585)], fill=(12, 16, 24, 125))
    sd.ellipse([(155, 1525), (505, 1610)], fill=(12, 16, 24, 145))
    base.alpha_composite(shadow)

    if co_star_key and co_star_key != speaker_key:
        paste_sprite(base, (co_star_key, "closed"), sprites[co_star_key]["closed"], target_h=920, center_x=765, bottom_y=1565, dim=0.96, flip_x=(co_star_key == "leao"))
    paste_sprite(base, (speaker_key, "open"), sprites[speaker_key]["open"], target_h=1060, center_x=325, bottom_y=1585, angle_deg=-1.5)
    return base.convert("RGB")


def main() -> None:
    ep_dir = os.path.abspath(sys.argv[1])
    skip_variants = "--no-variants" in sys.argv[2:]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with open(os.path.join(ep_dir, "roteiro.json"), "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    sprites = load_sprites()
    cenas_dir = os.path.join(ep_dir, "cenas")
    audios_dir = os.path.join(ep_dir, "audios_v2")
    font_wm = get_font(28)
    font_cover = get_font(52)

    gancho_topo = (roteiro.get("gancho_topo") or "").strip()
    ep_highlights = expand_highlight_tokens(roteiro.get("highlights_red", []))

    # Detect stage mode: clean bg_*.jpg vs legacy cena_*.jpg
    first_fala = roteiro["falas"][0]
    first_scene_name = first_fala.get("bg") or first_fala.get("cena", "bg_01.jpg")
    legacy_mode = not os.path.basename(first_scene_name).startswith("bg_")

    first_bg_path = os.path.join(cenas_dir, first_scene_name)
    first_bg = fit_cover_bg(first_bg_path)
    first_sp = normalize_char_key(first_fala["personagem"])
    first_co = normalize_char_key(first_fala.get("co_star", "")) if first_fala.get("co_star") else (
        "leao" if first_sp != "leao" else "ze"
    )
    cover_base = first_bg if legacy_mode else build_v3_cover_base(first_bg, sprites, first_sp, first_co)
    cover_out_path = os.path.join(ep_dir, f"{roteiro['episodio']}_capa.jpg")
    cover_rgb = generate_episode_cover(cover_base, extract_cover_headline(roteiro), cover_out_path, font_cover, font_wm)

    out_video = os.path.join(ep_dir, f"{roteiro['episodio']}_v2_oficial.mp4")
    cover_intro_sec = COVER_FLASH_FRAMES / FPS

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
        sub_t = SUB_SHOT_SEC
        while sub_t < dur - 0.35:
            sfx_events.append((t_cursor + sub_t, "whoosh"))
            sub_t += SUB_SHOT_SEC

        m_val = re.search(r"(R\$\s*[\d.,]+|\d+\s*%)", fala.get("texto", ""), flags=re.IGNORECASE)
        money_pop = m_val.group(1).upper() if m_val else None
        if money_pop:
            sfx_events.append((t_cursor + min(0.5, dur * 0.35), "ding"))

        stamp_cfg = None
        if fala.get("carimbo"):
            c = fala["carimbo"]
            delay_val = float(c.get("atraso", 1.2))
            if idx == 1 and gancho_topo and delay_val < 1.6:
                delay_val = 1.6
            stamp_cfg = {"text": c["texto"], "color": hex_to_rgb(c.get("cor", "#E63946")), "delay": delay_val}
            sfx_events.append((t_cursor + delay_val, "stamp"))

        sp_key = normalize_char_key(fala["personagem"])
        co_raw = fala.get("co_star")
        co_key = normalize_char_key(co_raw) if co_raw else ("leao" if sp_key != "leao" else "ze")
        scene_file = fala.get("bg") or fala.get("cena", f"bg_{idx:02d}.jpg")

        segments.append({
            "idx": idx,
            "scene_path": os.path.join(cenas_dir, scene_file),
            "personagem": fala["personagem"],
            "speaker_key": sp_key,
            "co_star_key": co_key,
            "speaker_side": "left" if (sp_key in ("ze", "jorge")) else "right",
            "cor_selo": fala["cor_selo"],
            "audio_path": audio_path,
            "rms_env": compute_rms_envelope(audio_path, FPS),
            "seg_dur": seg_dur,
            "groups": group_words(words, max_words=2),
            "stamp_cfg": stamp_cfg,
            "money_pop": money_pop,
        })
        t_cursor += seg_dur

    total_dur = t_cursor
    print(f"Total V3 Rig-2D duration: {total_dur:.2f}s ({len(segments)} falas, legacy={legacy_mode})", flush=True)

    sfx_wav = os.path.join(ep_dir, "sfx_v3.wav")
    generate_sfx_track(sfx_wav, total_dur, sfx_events)

    audio_mix_path = os.path.join(ep_dir, "audio_final_v3.wav")
    inputs = []
    filter_parts = []
    concat_inputs = []
    filter_parts.append(f"anullsrc=r=48000:cl=stereo:d={cover_intro_sec:.4f}[a_intro]")
    concat_inputs.append("[a_intro]")
    for i, seg in enumerate(segments):
        inputs += ["-i", seg["audio_path"]]
        filter_parts.append(
            f"[{i}:a]apad=pad_dur={PAUSE_BETWEEN_LINES},atrim=0:{seg['seg_dur']:.4f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a{i}]"
        )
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

    loaded_bgs = {seg["scene_path"]: fit_cover_bg(seg["scene_path"]) for seg in segments}
    font_sub = get_font(68)
    font_badge = get_font(36)
    font_stamp = get_font(44)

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

    cover_bytes = cover_rgb.tobytes()
    for _ in range(COVER_FLASH_FRAMES):
        proc.stdin.write(cover_bytes)
        frame_idx += 1

    for seg_i, seg in enumerate(segments):
        seg_frames = int(round(seg["seg_dur"] * FPS))
        bg_img = loaded_bgs[seg["scene_path"]]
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

            img = render_v3_frame(
                bg_img=bg_img,
                sprites=sprites,
                legacy_mode=legacy_mode,
                speaker_key=seg["speaker_key"],
                co_star_key=seg["co_star_key"],
                speaker_side=seg["speaker_side"],
                t_local=t_local,
                f_local=f_local,
                global_frame=frame_idx,
                rms_env=seg["rms_env"],
                zoom_in=zoom_in,
                speaker_label=seg["personagem"],
                badge_color=seg["cor_selo"],
                chunk_words=active_group,
                active_word_idx=active_word_idx,
                global_progress=global_progress,
                stamp_cfg=seg["stamp_cfg"],
                font_sub=font_sub,
                font_badge=font_badge,
                font_wm=font_wm,
                font_stamp=font_stamp,
                global_time=frame_idx / FPS,
                gancho_topo=gancho_topo,
                highlight_red=ep_highlights,
                money_pop=seg["money_pop"],
            )
            proc.stdin.write(img.tobytes())
            frame_idx += 1

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        print(stderr_out)
        raise RuntimeError(f"ffmpeg failed with code {ret}")

    print(f"SUCCESS V3 (Rig 2D)! Video rendered to: {out_video}", flush=True)
    if not skip_variants:
        export_platform_variants(ffmpeg_exe, out_video)


if __name__ == "__main__":
    main()
