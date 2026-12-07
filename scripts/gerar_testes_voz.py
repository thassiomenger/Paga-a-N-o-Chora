import base64
import os
from google import genai

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
OUT_DIR = os.path.join(BASE_DIR, "testes-voz")
os.makedirs(OUT_DIR, exist_ok=True)

# Load API key from .env
api_key = None
with open(ENV_PATH, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line.startswith("GEMINI_API_KEY="):
            api_key = line.split("=", 1)[1].strip()
            break

if not api_key:
    raise RuntimeError("GEMINI_API_KEY not found in .env")

client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

SAMPLES = [
    # LEÃO SINCERICIDA (voz marcante, grave e irônica)
    {
        "file": "01_leao_opcaoA_grave_marcante.wav",
        "voice": "Charon",
        "style": "Deep, commanding, resonant Brazilian Portuguese male voice, confident, sarcastic and brutally honest, speaking with dramatic irony.",
        "text": "Calma lá, campeão. A picanha realmente escapou... mas a sua cerveja caiu na malha do Imposto do Pecado.",
    },
    {
        "file": "02_leao_opcaoB_imponente_debochado.wav",
        "voice": "Orus",
        "style": "Firm, charismatic, slightly smug Brazilian Portuguese male voice, sharp and ironic like a sharp TV host explaining a painful truth.",
        "text": "Calma lá, campeão. A picanha realmente escapou... mas a sua cerveja caiu na malha do Imposto do Pecado.",
    },
    # ZÉ DO BOLETO (voz meio triste, cansada e sofrida)
    {
        "file": "03_ze_opcaoA_triste_cansado.wav",
        "voice": "Puck",
        "style": "Melancholic, tired, slightly sad and defeated everyday Brazilian Portuguese male voice, speaking as if exhausted from paying bills every month.",
        "text": "Poxa... eu achei que o churrasco de domingo finalmente ia ficar barato. Quer dizer que vai ser só água da torneira mesmo?",
    },
    {
        "file": "04_ze_opcaoB_desanimado_sofrido.wav",
        "voice": "Enceladus",
        "style": "Soft, breathy, sad and discouraged everyday Brazilian Portuguese male voice, gentle sighing tone of someone who never catches a break.",
        "text": "Poxa... eu achei que o churrasco de domingo finalmente ia ficar barato. Quer dizer que vai ser só água da torneira mesmo?",
    },
    # SEU JORGE DO MERCADINHO (voz apavorada, nervosa, mais velha)
    {
        "file": "05_seujorge_opcaoA_apavorado_rouco.wav",
        "voice": "Algenib",
        "style": "Panicked, frantic, stressed older Brazilian Portuguese small grocery store owner voice, gravelly, fast-paced and anxious.",
        "text": "Pelo amor de Deus, moço! Eu nem entendi o imposto velho direito e já vai mudar a nota fiscal inteira em 2027?! Eu vou enfartar!",
    },
    {
        "file": "06_seujorge_opcaoB_desesperado_rapido.wav",
        "voice": "Fenrir",
        "style": "Very anxious, panicked, frantic Brazilian Portuguese male voice, speaking quickly in comic despair and stress.",
        "text": "Pelo amor de Deus, moço! Eu nem entendi o imposto velho direito e já vai mudar a nota fiscal inteira em 2027?! Eu vou enfartar!",
    },
]

for s in SAMPLES:
    out_path = os.path.join(OUT_DIR, s["file"])
    print(f"Generating {s['file']} ({s['voice']})...")
    interaction = client.interactions.create(
        model="gemini-3.8-flash-tts",
        input=[{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": s["text"],
                "annotations": [{
                    "type": "speech_metadata",
                    "style": s["style"],
                }],
            }],
        }],
        response_format={"type": "audio"},
        generation_config={
            "speech_config": [
                {"voice": s["voice"]},
            ]
        },
    )
    audio_bytes = base64.b64decode(interaction.output_audio.data)
    with open(out_path, "wb") as f:
        f.write(audio_bytes)
    print(f"  OK -> {out_path} ({len(audio_bytes)} bytes)")

print("ALL 6 VOICE SAMPLES GENERATED!")
