"""Rig 2D programmatic animation renderer (v3.1) for Paga e Não Chora — R$ 0,00 cost.

Design locked after creator visual review:
  - 100% locked still bodies (NO bounce, NO scale pump, NO tilt, NO idle sway)
  - ONLY crisp audio-driven lip-sync (closed <-> open from .wav RMS) + natural eye blinks
  - Grounded waist-up comic panel stage (y=0..1090, ZERO floating legs/feet)
  - Unified camera (background + characters composited FIRST so nobody slides/detaches)
  - Crisp comic divider bar + darkened blurred lower caption strip (y=1090..1920)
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
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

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

# Grounded comic-book panel geometry
STAGE_BOTTOM = 1090
COVER_STAGE_BOTTOM = 1190
WAIST_CROP_BOTTOM = 610  # Cropped cleanly at waist/hip line inside 720x960 sprite (zero floating shoes!)


def normalize_char_key(name: str) -> str:
    n = (name or "").upper()
    if "LEÃO" in n or "LEAO" in n:
        return "leao"
    if "ZÉ" in n or "ZE" in n:
        return "ze"
    if "JORGE" in n:
        return "jorge"
    return "leao"


def load_sprites(waist_crop: bool = True) -> dict[str, dict[str, Image.Image]]:
    sprites: dict[str, dict[str, Image.Image]] = {}
    for ckey in ("leao", "ze", "jorge"):
        sprites[ckey] = {}
        for st in ("closed", "open", "blink"):
            p = os.path.join(SPRITES_DIR, f"{ckey}_{st}.png")
            if not os.path.isfile(p):
                raise FileNotFoundError(f"Sprite ausente: {p}. Rode scripts/gerar_sprites_rig2d.py primeiro.")
            im = Image.open(p).convert("RGBA")
            if waist_crop:
                im = im.crop((0, 0, im.width, min(im.height, WAIST_CROP_BOTTOM)))
            sprites[ckey][st] = im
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

    smooth: list[float] = []
    for i in range(len(norm_vals)):
        lo = max(0, i - 1)
        hi = min(len(norm_vals), i + 2)
        smooth.append(sum(norm_vals[lo:hi]) / (hi - lo))
    return smooth


def mouth_state_for_frame(char_key: str, f_local: int, global_frame: int, rms_env: list[float], is_speaking: bool) -> str:
    """Select closed / open / blink frame using clear speech RMS + syllable flap + natural blink cycle."""
    period_frames = {"leao": 96, "ze": 82, "jorge": 110}.get(char_key, 90)
    offset_frames = {"leao": 14, "ze": 43, "jorge": 67}.get(char_key, 20)
    in_blink = ((global_frame + offset_frames) % period_frames) < 4

    if not is_speaking:
        return "blink" if in_blink else "closed"

    rms = rms_env[f_local] if f_local < len(rms_env) else 0.0
    if rms > 0.13:
        # Clean syllable closure on sustained speech peaks so mouth flaps rhythmically (body stays 100% locked!)
        if rms > 0.52 and (f_local // 3) % 4 == 3:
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


def prepare_sprite_variant(sprite_rgba: Image.Image, target_h: int, dim: float = 1.0, flip_x: bool = False) -> Image.Image:
    sp = sprite_rgba
    if flip_x:
        sp = sp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    ratio = target_h / sp.height
    nw = max(1, int(round(sp.width * ratio)))
    nh = max(1, int(round(sp.height * ratio)))
    sp = sp.resize((nw, nh), Image.Resampling.LANCZOS)
    if dim < 0.99:
        rgb = ImageEnhance.Brightness(sp.convert("RGB")).enhance(dim)
        r, g, b = rgb.split()
        sp = Image.merge("RGBA", (r, g, b, sp.split()[3]))
    return sp


def build_stage_panels(bg_img: Image.Image, stage_bottom: int = STAGE_BOTTOM) -> tuple[Image.Image, Image.Image]:
    """Build softly blurred upper comic stage + darkened blurred lower caption strip."""
    upper_crop = bg_img.crop((0, 0, W, stage_bottom)).filter(ImageFilter.GaussianBlur(radius=1.6))
    # Subtle soft depth tint so foreground comic characters pop cleanly inside the room
    upper_rgba = upper_crop.convert("RGBA")
    tint = Image.new("RGBA", (W, stage_bottom), (15, 23, 42, 24))
    upper_rgba.alpha_composite(tint)

    lower_h = H - stage_bottom
    lower_crop = bg_img.crop((0, stage_bottom, W, H)).filter(ImageFilter.GaussianBlur(radius=10.0)).convert("RGBA")
    dark = Image.new("RGBA", (W, lower_h), (12, 18, 32, 195))
    lower_crop.alpha_composite(dark)

    return upper_rgba, lower_crop.convert("RGB")


def draw_panel_divider(draw: ImageDraw.ImageDraw, y: int) -> None:
    """Draw a crisp comic-book panel border separating the grounded stage from the caption strip."""
    draw.rectangle([(0, y - 4), (W, y + 8)], fill=(17, 17, 17, 255))
    draw.rectangle([(0, y - 1), (W, y + 4)], fill=(255, 209, 0, 255))


def build_v3_cover_base(bg_img: Image.Image, sprites: dict[str, dict[str, Image.Image]], speaker_key: str, co_star_key: str | None) -> Image.Image:
    """Grounded waist-up comic panel cover matching Frame 1 geometry seamlessly."""
    upper_rgba, lower_rgb = build_stage_panels(bg_img, stage_bottom=COVER_STAGE_BOTTOM)

    if co_star_key and co_star_key != speaker_key:
        co_sp = prepare_sprite_variant(sprites[co_star_key]["closed"], target_h=685, dim=0.90, flip_x=(co_star_key == "leao"))
        upper_rgba.alpha_composite(co_sp, (775 - co_sp.width // 2, COVER_STAGE_BOTTOM - co_sp.height))

    sp = prepare_sprite_variant(sprites[speaker_key]["open"], target_h=770, dim=1.0, flip_x=False)
    upper_rgba.alpha_composite(sp, (305 - sp.width // 2, COVER_STAGE_BOTTOM - sp.height))

    canvas = Image.new("RGB", (W, H), (12, 18, 32))
    canvas.paste(upper_rgba.convert("RGB"), (0, 0))
    canvas.paste(lower_rgb, (0, COVER_STAGE_BOTTOM))

    draw = ImageDraw.Draw(canvas)
    draw_panel_divider(draw, COVER_STAGE_BOTTOM)
    return canvas


def main() -> None:
    ep_dir = os.path.abspath(sys.argv[1])
    skip_variants = "--no-variants" in sys.argv[2:]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with open(os.path.join(ep_dir, "roteiro.json"), "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    cenas_dir = os.path.join(ep_dir, "cenas")
    audios_dir = os.path.join(ep_dir, "audios_v2")
    font_wm = get_font(28)
    font_cover = get_font(52)

    gancho_topo = (roteiro.get("gancho_topo") or "").strip()
    ep_highlights = expand_highlight_tokens(roteiro.get("highlights_red", []))

    first_fala = roteiro["falas"][0]
    first_scene_name = first_fala.get("bg") or first_fala.get("cena", "bg_01.jpg")
    legacy_mode = not os.path.basename(first_scene_name).startswith("bg_")

    sprites = load_sprites(waist_crop=not legacy_mode)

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

        if re.search(r"(R\$\s*[\d.,]+|\d+\s*%)", fala.get("texto", ""), flags=re.IGNORECASE):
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
        })
        t_cursor += seg_dur

    total_dur = t_cursor
    print(f"Total V3.1 (Still Body + Lip-Sync + Waist-Up Stage) duration: {total_dur:.2f}s ({len(segments)} falas, legacy={legacy_mode})", flush=True)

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

    font_sub = get_font(68)
    font_badge = get_font(36)
    font_stamp = get_font(44)

    # Pre-scale sprites once per role (instant O(1) lookup per frame!)
    scaled_sp: dict[tuple[str, str, str], Image.Image] = {}
    for ckey in ("leao", "ze", "jorge"):
        for st in ("closed", "open", "blink"):
            scaled_sp[(ckey, st, "speaker_left")] = prepare_sprite_variant(
                sprites[ckey][st], target_h=710 if not legacy_mode else 460, dim=1.0, flip_x=False
            )
            scaled_sp[(ckey, st, "speaker_right")] = prepare_sprite_variant(
                sprites[ckey][st], target_h=710 if not legacy_mode else 460, dim=1.0, flip_x=(ckey == "leao")
            )
            scaled_sp[(ckey, st, "costar_left")] = prepare_sprite_variant(
                sprites[ckey][st], target_h=625, dim=0.84, flip_x=False
            )
            scaled_sp[(ckey, st, "costar_right")] = prepare_sprite_variant(
                sprites[ckey][st], target_h=625, dim=0.84, flip_x=(ckey == "leao")
            )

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

    # Cache pre-composited unified stage images per (seg_i, sp_state, co_state) so repeated lip-sync frames are instant!
    loaded_bgs = {seg["scene_path"]: fit_cover_bg(seg["scene_path"]) for seg in segments}

    for seg_i, seg in enumerate(segments):
        seg_frames = int(round(seg["seg_dur"] * FPS))
        bg_img = loaded_bgs[seg["scene_path"]]
        upper_bg, lower_rgb = build_stage_panels(bg_img, stage_bottom=STAGE_BOTTOM)
        groups = seg["groups"]
        sp_key = seg["speaker_key"]
        co_key = seg["co_star_key"]
        sp_side = seg["speaker_side"]
        co_side = "right" if sp_side == "left" else "left"
        sp_cx = 300 if sp_side == "left" else 780
        co_cx = 780 if sp_side == "left" else 300

        # Pre-composite all unique (sp_state, co_state) wide shots + medium close-ups for this segment!
        stage_cache: dict[tuple[str, str, bool], Image.Image] = {}

        def get_unified_stage(sp_st: str, co_st: str, punch_in: bool) -> Image.Image:
            ck = (sp_st, co_st, punch_in)
            if ck in stage_cache:
                return stage_cache[ck]

            if not legacy_mode:
                stage = upper_bg.copy()
                if co_key and co_key != sp_key:
                    co_img = scaled_sp[(co_key, co_st, f"costar_{co_side}")]
                    stage.alpha_composite(co_img, (co_cx - co_img.width // 2, STAGE_BOTTOM - co_img.height))
                sp_img = scaled_sp[(sp_key, sp_st, f"speaker_{sp_side}")]
                stage.alpha_composite(sp_img, (sp_cx - sp_img.width // 2, STAGE_BOTTOM - sp_img.height))
                stage_rgb = stage.convert("RGB")
            else:
                stage = bg_img.crop((0, 0, W, STAGE_BOTTOM)).convert("RGBA")
                sp_img = scaled_sp[(sp_key, sp_st, "speaker_right")]
                stage.alpha_composite(sp_img, (865 - sp_img.width // 2, STAGE_BOTTOM - sp_img.height))
                stage_rgb = stage.convert("RGB")

            if punch_in:
                # Unified medium close-up biased gently toward active speaker (background + characters move TOGETHER!)
                zoom = 1.10
                cw = int(round(W / zoom))
                ch = int(round(STAGE_BOTTOM / zoom))
                target_cx = int(sp_cx * 0.65 + (W / 2) * 0.35)
                x0 = max(0, min(W - cw, target_cx - cw // 2))
                y0 = max(0, min(STAGE_BOTTOM - ch, int((STAGE_BOTTOM - ch) * 0.62)))
                stage_rgb = stage_rgb.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, STAGE_BOTTOM), Image.Resampling.BILINEAR)

            stage_cache[ck] = stage_rgb
            return stage_rgb

        # Precompute speaker badge static dimensions
        badge_y = 1056 if not legacy_mode else 1030
        probe_d = ImageDraw.Draw(lower_rgb)
        sb_bbox = probe_d.textbbox((0, 0), seg["personagem"], font=font_badge)
        sb_w, sb_h = sb_bbox[2] - sb_bbox[0], sb_bbox[3] - sb_bbox[1]
        bx1 = (W - (sb_w + 48)) // 2
        by1 = badge_y
        bx2 = bx1 + sb_w + 48
        by2 = by1 + sb_h + 20

        wm_text = "PAGA E NÃO CHORA"
        wm_bbox = probe_d.textbbox((0, 0), wm_text, font=font_wm)
        wm_w, wm_h = wm_bbox[2] - wm_bbox[0], wm_bbox[3] - wm_bbox[1]

        for f_local in range(seg_frames):
            t_local = f_local / FPS
            global_time = frame_idx / FPS
            global_progress = min(1.0, frame_idx / max(1, total_frames - 1))

            sub_idx = int(t_local // SUB_SHOT_SEC)
            punch_in = (sub_idx % 2 == 1)

            sp_st = mouth_state_for_frame(sp_key, f_local, frame_idx, seg["rms_env"], is_speaking=True)
            co_st = mouth_state_for_frame(co_key, f_local, frame_idx, seg["rms_env"], is_speaking=False) if co_key else "closed"

            canvas = Image.new("RGB", (W, H), (12, 18, 32))
            canvas.paste(get_unified_stage(sp_st, co_st, punch_in), (0, 0))
            canvas.paste(lower_rgb, (0, STAGE_BOTTOM))

            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)

            # Crisp comic divider bar anchoring the waist-up characters into the frame
            draw_panel_divider(draw, STAGE_BOTTOM)

            # Top progress bar
            draw.rectangle([(0, 0), (W, 10)], fill=(17, 17, 17, 200))
            draw.rectangle([(0, 0), (int(W * global_progress), 10)], fill=(255, 209, 0, 255))

            show_hook_banner = bool(gancho_topo and global_time <= 3.0)
            if show_hook_banner:
                draw_top_hook_banner(draw, gancho_topo)
            else:
                draw.rounded_rectangle([(44, 150), (44 + wm_w + 36, 150 + wm_h + 18)], radius=12, fill=(255, 209, 0, 232), outline=(17, 17, 17, 255), width=4)
                draw.text((62, 157), wm_text, font=font_wm, fill=(17, 17, 17, 255))

            # Comic stamp cleanly ABOVE character heads
            if seg["stamp_cfg"]:
                sc = seg["stamp_cfg"]
                stamp_cy = 335 if show_hook_banner else 245
                stamp_min = 285 if show_hook_banner else 180
                draw_comic_stamp(overlay, sc["text"], sc["color"], t_local - sc["delay"], font_stamp, center_y=stamp_cy, min_y=stamp_min)

            # Speaker badge straddling comic panel divider
            draw.rounded_rectangle([(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)], radius=12, fill=(17, 17, 17, 230))
            draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=12, fill=hex_to_rgb(seg["cor_selo"]) + (255,), outline=(17, 17, 17, 255), width=4)
            draw.text((bx1 + 24, by1 + 8), seg["personagem"], font=font_badge, fill=(255, 255, 255, 255))

            # Active subtitle chunk
            active_group = groups[-1] if groups else []
            active_word_idx = -1
            for g in groups:
                if t_local <= g[-1]["end"] + 0.12:
                    active_group = g
                    for wi, w in enumerate(g):
                        if w["start"] - 0.05 <= t_local <= w["end"] + 0.12:
                            active_word_idx = wi
                    break

            if active_group:
                display_words = [w["word"].upper() for w in active_group]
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

                y_cursor = 1142
                for line_words, line_indices in lines[:2]:
                    full_line = " ".join(line_words)
                    lb = draw.textbbox((0, 0), full_line, font=font_sub)
                    x_cursor = (W - (lb[2] - lb[0])) // 2
                    for wd, orig_idx in zip(line_words, line_indices):
                        clean_wd = re.sub(r"[^\wÀ-ÿ]", "", wd.lower())
                        if orig_idx == active_word_idx:
                            fill_color = (230, 57, 70, 255) if clean_wd in ep_highlights else (255, 209, 0, 255)
                        else:
                            fill_color = (255, 255, 255, 255)
                        draw.text((x_cursor, y_cursor), wd, font=font_sub, fill=fill_color, stroke_width=8, stroke_fill=(17, 17, 17, 255))
                        wb = draw.textbbox((0, 0), wd + " ", font=font_sub)
                        x_cursor += (wb[2] - wb[0])
                    y_cursor += 86

            out_frame = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
            proc.stdin.write(out_frame.tobytes())
            frame_idx += 1

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        print(stderr_out)
        raise RuntimeError(f"ffmpeg failed with code {ret}")

    print(f"SUCCESS V3.1 (Locked Body + Lip-Sync + Grounded Waist-Up Stage)! Video rendered to: {out_video}", flush=True)
    if not skip_variants:
        export_platform_variants(ffmpeg_exe, out_video)


if __name__ == "__main__":
    main()
