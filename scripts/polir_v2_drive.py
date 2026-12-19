import os
import subprocess
import sys

import imageio_ffmpeg

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts.montar_video_v2 import export_platform_variants

BGM_PATH = os.path.join(BASE_DIR, "identidade-visual", "bgm.mp3")
DEFAULT_SLUGS = [
    "ep11_remedios_imposto_zero",
    "ep12_compras_internacionais_cbs",
    "ep13_saude_desconto_60",
    "ep14_profissionais_liberais_30",
    "ep15_escola_mensalidade_2027",
    "ep24_gasolina_combustivel_2027",
]


def upgrade_episode(ffmpeg_exe: str, slug: str) -> None:
    """Apply V2 pacing, background music, loudness, cover, and 3 platform variants at R$ 0,00."""
    ep_dir = os.path.join(BASE_DIR, "episodios", slug)
    raw_mp4 = os.path.join(ep_dir, f"{slug}_drive_raw.mp4")
    if not os.path.exists(raw_mp4):
        raise FileNotFoundError(f"Arquivo raw nao encontrado: {raw_mp4}")

    out_v2 = os.path.join(ep_dir, f"{slug}_v2_oficial.mp4")
    capa_jpg = os.path.join(ep_dir, f"{slug}_capa.jpg")

    print(f"=== Polindo V2: {slug} ===")
    filter_complex = (
        "[0:v]setpts=PTS/1.06,fps=30,scale=1080:1920:flags=lanczos,setsar=1,format=yuv420p[v];"
        "[0:a]atempo=1.06,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[voice];"
        "[1:a]volume=0.11,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[bgm];"
        "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    )

    subprocess.run([
        ffmpeg_exe, "-y",
        "-threads", "2",
        "-i", raw_mp4,
        "-stream_loop", "-1", "-i", BGM_PATH,
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-crf", "19",
        "-c:a", "aac", "-ar", "44100", "-b:a", "192k", "-movflags", "+faststart",
        out_v2,
    ], check=True)

    if not os.path.exists(capa_jpg):
        subprocess.run([
            ffmpeg_exe, "-y", "-ss", "1.2", "-i", out_v2,
            "-frames:v", "1", "-q:v", "2", capa_jpg,
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Capa gerada -> {capa_jpg}")

    export_platform_variants(ffmpeg_exe, out_v2)

    os.remove(raw_mp4)
    print(f"[OK] {slug} polido e variantes geradas (_yt, _ig, _tt). Raw removido.")


def main():
    slugs = sys.argv[1:] or DEFAULT_SLUGS
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    for slug in slugs:
        upgrade_episode(ffmpeg_exe, slug)


if __name__ == "__main__":
    main()
