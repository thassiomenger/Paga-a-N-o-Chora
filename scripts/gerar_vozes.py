import asyncio
import json
import os
import sys
import edge_tts

async def gerar_audio_fala(fala, idx, out_dir):
    mp3_path = os.path.join(out_dir, f"fala_{idx:02d}.mp3")
    meta_path = os.path.join(out_dir, f"fala_{idx:02d}.json")

    communicate = edge_tts.Communicate(
        text=fala["texto"],
        voice=fala["voz"],
        rate=fala.get("rate", "+0%"),
        pitch=fala.get("pitch", "+0Hz"),
        boundary="WordBoundary",
    )

    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                words.append({
                    "word": chunk["text"],
                    "start": round(start_s, 3),
                    "end": round(start_s + dur_s, 3),
                })

    with open(meta_path, "w", encoding="utf-8") as mf:
        json.dump(words, mf, ensure_ascii=False, indent=2)

    print(f"OK fala_{idx:02d}: {len(words)} palavras -> {mp3_path}")

async def main():
    ep_dir = sys.argv[1]
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    audio_dir = os.path.join(ep_dir, "audios")
    os.makedirs(audio_dir, exist_ok=True)

    with open(roteiro_path, "r", encoding="utf-8") as f:
        roteiro = json.load(f)

    for idx, fala in enumerate(roteiro["falas"], start=1):
        await gerar_audio_fala(fala, idx, audio_dir)

if __name__ == "__main__":
    asyncio.run(main())
