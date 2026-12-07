import json
import math
import os
import re
import subprocess
import sys
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
PAUSE_BETWEEN_LINES = 0.35

HIGHLIGHT_RED = {
    "imposto", "pecado", "seletivo", "2027", "taxa", "extra",
    "cerveja", "cervejinha", "refrigerante", "cigarros", "governo",
    "poluentes", "susto", "paga", "chora"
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
        r"C:\Windows\Fonts\segoeui.ttf",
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
    hrs, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return hrs * 3600 + mins * 60 + secs

def group_words(words, max_words=4):
    groups = []
    i = 0
    while i < len(words):
        chunk = words[i:i + max_words]
        # Avoid breaking right before a tiny trailing word if possible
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

def draw_stroked_text(draw, xy, text, font, fill, stroke_fill=(17, 17, 17), stroke_width=6):
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)

def render_scene_frame(base_img, progress, zoom_in, speaker, badge_color, chunk_words, active_word_idx, global_progress, font_sub, font_badge, font_wm):
    # Subtle Ken Burns zoom (1.00 -> 1.06 or 1.06 -> 1.00)
    scale = (1.0 + 0.06 * progress) if zoom_in else (1.06 - 0.06 * progress)
    nw, nh = int(W * scale), int(H * scale)
    resized = base_img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = (nw - W) // 2
    top = (nh - H) // 2
    frame = resized.crop((left, top, left + W, top + H)).convert("RGBA")

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top progress bar (warning yellow on dark track)
    draw.rectangle([(0, 0), (W, 12)], fill=(17, 17, 17, 200))
    draw.rectangle([(0, 0), (int(W * global_progress), 12)], fill=(255, 209, 0, 255))

    # Small comic watermark pill top-left
    wm_text = "PAGA E NÃO CHORA"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=font_wm)
    wm_w = wm_bbox[2] - wm_bbox[0]
    wm_h = wm_bbox[3] - wm_bbox[1]
    pad_x, pad_y = 20, 10
    draw.rounded_rectangle(
        [(36, 40), (36 + wm_w + pad_x * 2, 40 + wm_h + pad_y * 2)],
        radius=12,
        fill=(255, 209, 0, 235),
        outline=(17, 17, 17, 255),
        width=4,
    )
    draw.text((36 + pad_x, 40 + pad_y - 2), wm_text, font=font_wm, fill=(17, 17, 17, 255))

    # Speaker comic badge above subtitles (lower third safe zone)
    badge_y = 1365
    sb_bbox = draw.textbbox((0, 0), speaker, font=font_badge)
    sb_w = sb_bbox[2] - sb_bbox[0]
    sb_h = sb_bbox[3] - sb_bbox[1]
    bx1 = (W - (sb_w + 48)) // 2
    by1 = badge_y
    bx2 = bx1 + sb_w + 48
    by2 = by1 + sb_h + 22
    draw.rounded_rectangle(
        [(bx1 + 5, by1 + 5), (bx2 + 5, by2 + 5)],
        radius=12,
        fill=(17, 17, 17, 230),
    )
    draw.rounded_rectangle(
        [(bx1, by1), (bx2, by2)],
        radius=12,
        fill=hex_to_rgb(badge_color) + (255,),
        outline=(17, 17, 17, 255),
        width=4,
    )
    draw.text((bx1 + 24, by1 + 8), speaker, font=font_badge, fill=(255, 255, 255, 255))

    # Subtitles (centered in lower third, y ~ 1465..1680, safely above TikTok/Reels bottom UI)
    if chunk_words:
        # Wrap into 1 or 2 lines cleanly
        display_words = [w["word"].upper() for w in chunk_words]
        lines = []
        current_line = []
        current_indices = []
        for idx, wd in enumerate(display_words):
            test = " ".join(current_line + [wd])
            tb = draw.textbbox((0, 0), test, font=font_sub)
            if (tb[2] - tb[0]) > (W - 140) and current_line:
                lines.append((current_line, current_indices))
                current_line = [wd]
                current_indices = [idx]
            else:
                current_line.append(wd)
                current_indices.append(idx)
        if current_line:
            lines.append((current_line, current_indices))

        y_cursor = 1460
        for line_words, line_indices in lines:
            full_line = " ".join(line_words)
            lb = draw.textbbox((0, 0), full_line, font=font_sub)
            line_w = lb[2] - lb[0]
            x_cursor = (W - line_w) // 2

            for wd, orig_idx in zip(line_words, line_indices):
                clean_wd = re.sub(r"[^\wÀ-ÿ]", "", wd.lower())
                if orig_idx == active_word_idx:
                    fill_color = (230, 57, 70, 255) if clean_wd in HIGHLIGHT_RED else (255, 209, 0, 255)
                else:
                    fill_color = (255, 255, 255, 255)

                draw_stroked_text(
                    draw,
                    (x_cursor, y_cursor),
                    wd,
                    font=font_sub,
                    fill=fill_color,
                    stroke_fill=(17, 17, 17, 255),
                    stroke_width=8,
                )
                wb = draw.textbbox((0, 0), wd + " ", font=font_sub)
                x_cursor += (wb[2] - wb[0])
            y_cursor += 96

    combined = Image.alpha_composite(frame, overlay).convert("RGB")
    return combined

def main():
    ep_dir = sys.argv[1]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with open(os.path.join(ep_dir, "roteiro.json"), "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    cenas_dir = os.path.join(ep_dir, "cenas")
    audios_dir = os.path.join(ep_dir, "audios")
    out_video = os.path.join(ep_dir, f"{roteiro['episodio']}.mp4")

    # Build timeline
    segments = []
    t_cursor = 0.0
    for idx, fala in enumerate(roteiro["falas"], start=1):
        audio_path = os.path.join(audios_dir, f"fala_{idx:02d}.mp3")
        meta_path = os.path.join(audios_dir, f"fala_{idx:02d}.json")
        dur = get_audio_duration(ffmpeg_exe, audio_path)
        with open(meta_path, "r", encoding="utf-8") as mf:
            words = json.load(mf)
        segments.append({
            "idx": idx,
            "cena": os.path.join(cenas_dir, fala["cena"]),
            "personagem": fala["personagem"],
            "cor_selo": fala["cor_selo"],
            "audio_path": audio_path,
            "audio_dur": dur,
            "seg_dur": dur + PAUSE_BETWEEN_LINES,
            "start": t_cursor,
            "words": words,
            "groups": group_words(words, max_words=4),
        })
        t_cursor += dur + PAUSE_BETWEEN_LINES

    total_dur = t_cursor
    print(f"Total video duration: {total_dur:.2f}s ({len(segments)} falas)")

    # Concatenate audio with exact pauses using ffmpeg filter_complex
    audio_mix_path = os.path.join(ep_dir, "naracao_completa.wav")
    inputs = []
    filter_parts = []
    concat_inputs = []
    for i, seg in enumerate(segments):
        inputs += ["-i", seg["audio_path"]]
        filter_parts.append(
            f"[{i}:a]apad=pad_dur={PAUSE_BETWEEN_LINES},atrim=0:{seg['seg_dur']:.4f},asetpts=PTS-STARTPTS[a{i}]"
        )
        concat_inputs.append(f"[a{i}]")
    filter_str = ";".join(filter_parts) + f";{''.join(concat_inputs)}concat=n={len(segments)}:v=0:a=1[outa]"

    subprocess.run(
        [ffmpeg_exe, "-y"] + inputs + ["-filter_complex", filter_str, "-map", "[outa]", "-ar", "44100", "-ac", "2", audio_mix_path],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    print(f"Audio track mixed: {audio_mix_path}")

    # Load and fit scene images to 1080x1920
    loaded_images = {}
    for seg in segments:
        p = seg["cena"]
        if p not in loaded_images:
            im = Image.open(p).convert("RGB")
            # Cover fit to 1080x1920
            im_ratio = im.width / im.height
            target_ratio = W / H
            if im_ratio > target_ratio:
                nh = H
                nw = int(H * im_ratio)
            else:
                nw = W
                nh = int(W / im_ratio)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            l = (nw - W) // 2
            t = (nh - H) // 2
            loaded_images[p] = im.crop((l, t, l + W, t + H))

    font_sub = get_font(74)
    font_badge = get_font(38)
    font_wm = get_font(30)

    # Stream raw RGB frames directly into ffmpeg
    ff_cmd = [
        ffmpeg_exe,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{W}x{H}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", audio_mix_path,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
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
            progress = min(1.0, f_local / max(1, seg_frames - 1))
            global_progress = min(1.0, frame_idx / max(1, total_frames - 1))

            # Find active subtitle group & word
            active_group = groups[-1] if groups else []
            active_word_idx = -1
            for g in groups:
                g_start = g[0]["start"]
                g_end = g[-1]["end"]
                if t_local <= g_end + 0.12:
                    active_group = g
                    for wi, w in enumerate(g):
                        if w["start"] - 0.05 <= t_local <= w["end"] + 0.12:
                            active_word_idx = wi
                    break

            img = render_scene_frame(
                base_img=base_img,
                progress=progress,
                zoom_in=zoom_in,
                speaker=seg["personagem"],
                badge_color=seg["cor_selo"],
                chunk_words=active_group,
                active_word_idx=active_word_idx,
                global_progress=global_progress,
                font_sub=font_sub,
                font_badge=font_badge,
                font_wm=font_wm,
            )
            proc.stdin.write(img.tobytes())
            frame_idx += 1

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        print(stderr_out)
        raise RuntimeError(f"ffmpeg failed with code {ret}")

    print(f"SUCCESS! Video rendered to: {out_video}")

if __name__ == "__main__":
    main()
