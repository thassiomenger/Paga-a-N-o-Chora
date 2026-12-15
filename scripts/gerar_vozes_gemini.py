import base64
import json
import os
import re
import signal
import subprocess
import sys
import time
import imageio_ffmpeg
from google import genai

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")

# Elenco oficial aprovado pelo criador
VOZES_OFICIAIS = {
    "LEÃO SINCERICIDA": {
        "voice": "Orus",
        "style": "Firm, charismatic, slightly smug Brazilian Portuguese male voice, sharp and ironic like a sharp TV host explaining a painful truth with dark humor.",
    },
    "ZÉ DO BOLETO": {
        "voice": "Puck",
        "style": "Indignant, expressive, frustrated everyday Brazilian Portuguese male voice, punchy and energetic as if fed up with paying absurd bills and taxes every month.",
    },
    "SEU JORGE": {
        "voice": "Algenib",
        "style": "Panicked, frantic, stressed older Brazilian Portuguese small grocery store owner voice, gravelly, fast-paced and anxious.",
    },
}

def load_api_key():
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("GEMINI_API_KEY not found in environment or .env")

def get_audio_duration(ffmpeg_exe, path):
    cmd = [ffmpeg_exe, "-i", path]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s+(\d+):(\d+):(\d+\.\d+)", res.stderr)
    if not m:
        raise RuntimeError(f"Could not read duration for {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

def estimate_word_timings(text, total_dur):
    # Weight each word by character count + punctuation pause weight for crisp subtitle sync
    raw_words = [w for w in text.split() if w.strip()]
    weights = []
    for w in raw_words:
        base = max(2, len(re.sub(r"[^\wÀ-ÿ]", "", w)))
        if w.endswith(("...", "!", "?", ".")):
            base += 4.5
        elif w.endswith((",", ";", ":", "—")):
            base += 2.5
        weights.append(base)
    total_w = sum(weights)
    usable_dur = max(0.5, total_dur - 0.18)
    t = 0.08
    out = []
    for w, wt in zip(raw_words, weights):
        dur = usable_dur * (wt / total_w)
        out.append({
            "word": w,
            "start": round(t, 3),
            "end": round(t + dur, 3),
        })
        t += dur
    return out

def _alarm_handler(signum, frame):
    raise TimeoutError("Gemini TTS request timed out after 110s")


def main():
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, _alarm_handler)
    ep_dir = sys.argv[1]
    skip_existing = "--skip-existing" in sys.argv[2:]
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    audio_dir = os.path.join(ep_dir, "audios_v2")
    os.makedirs(audio_dir, exist_ok=True)

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    client = genai.Client(api_key=load_api_key(), http_options={"api_version": "v1beta", "timeout": 90000})
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    for idx, fala in enumerate(roteiro["falas"], start=1):
        personagem = fala["personagem"]
        cfg = VOZES_OFICIAIS.get(personagem, VOZES_OFICIAIS["LEÃO SINCERICIDA"])
        style = fala.get("style_override", cfg["style"])

        wav_path = os.path.join(audio_dir, f"fala_{idx:02d}.wav")
        meta_path = os.path.join(audio_dir, f"fala_{idx:02d}.json")

        if skip_existing and os.path.exists(wav_path) and os.path.getsize(wav_path) > 0 and os.path.exists(meta_path) and os.path.getsize(meta_path) > 0:
            print(f"Skipping existing fala_{idx:02d} -> {wav_path}", flush=True)
            continue

        print(f"Generating fala_{idx:02d} ({personagem} -> {cfg['voice']})...", flush=True)
        interaction = None
        last_err = None
        for attempt in range(4):
            try:
                if hasattr(signal, "SIGALRM"):
                    signal.alarm(110)
                interaction = client.interactions.create(
                    model="gemini-3.8-flash-tts",
                    input=[{
                        "type": "user_input",
                        "content": [{
                            "type": "text",
                            "text": fala["texto"],
                            "annotations": [{
                                "type": "speech_metadata",
                                "style": style,
                            }],
                        }],
                    }],
                    response_format={"type": "audio"},
                    generation_config={
                        "speech_config": [
                            {"voice": cfg["voice"]},
                        ]
                    },
                )
                if hasattr(signal, "SIGALRM"):
                    signal.alarm(0)
                last_err = None
                break
            except Exception as exc:
                if hasattr(signal, "SIGALRM"):
                    signal.alarm(0)
                last_err = exc
                print(f"  Attempt {attempt + 1}/4 failed for fala_{idx:02d}: {exc}", flush=True)
                time.sleep(15)
        if last_err is not None or interaction is None:
            raise last_err or RuntimeError(f"Failed generating fala_{idx:02d}")
        audio_bytes = base64.b64decode(interaction.output_audio.data)
        with open(wav_path, "wb") as wf:
            wf.write(audio_bytes)

        dur = get_audio_duration(ffmpeg_exe, wav_path)
        words = estimate_word_timings(fala["texto"], dur)
        with open(meta_path, "w", encoding="utf-8") as mf:
            json.dump(words, mf, ensure_ascii=False, indent=2)

        print(f"  OK {dur:.2f}s ({len(words)} palavras) -> {wav_path}", flush=True)
        time.sleep(3)

    print("ALL V2 GEMINI VOICES GENERATED!", flush=True)

if __name__ == "__main__":
    main()
