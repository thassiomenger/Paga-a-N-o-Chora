import argparse
import base64
import datetime
import io
import json
import os
import re
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

from PIL import Image
from google import genai

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
FILA_PATH = os.path.join(BASE_DIR, "fila_publicacao.json")
CONFIG_PATH = os.path.join(BASE_DIR, "config_automacao.json")
REF_IMAGE_PATH = os.path.join(BASE_DIR, "identidade-visual", "personagens_oficiais.jpg")

ACTIVE_BUFFER_STATUSES = {"na_fila_buffer", "aprovado", "agendado_nativo"}


def load_api_key() -> str:
    """Return GEMINI_API_KEY from environment or local .env file."""
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GEMINI_API_KEY="):
                    return line.split("=", 1)[1].strip()
    raise RuntimeError("GEMINI_API_KEY not found in environment or .env")


def count_future_episodes(fila: dict, today_str: str, horarios_padrao: list[str]) -> tuple[int, int, str, str]:
    """Count future active episodes and compute (future_count, next_ep_num, next_date_str, next_horario)."""
    episodios = fila.get("episodios", [])
    future_count = 0
    max_num = 0
    last_date = datetime.date.fromisoformat(today_str)
    counts_by_date: dict[str, int] = {}
    used_times_by_date: dict[str, set[str]] = {}

    for ep in episodios:
        m = re.match(r"ep(\d+)_", ep.get("episodio", ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
        status = str(ep.get("status", ""))
        if status.startswith("pausado"):
            continue
        ep_date_str = ep.get("data_publicacao", "")
        if status in ACTIVE_BUFFER_STATUSES and ep_date_str > today_str:
            future_count += 1
        if ep_date_str:
            counts_by_date[ep_date_str] = counts_by_date.get(ep_date_str, 0) + 1
            used_times_by_date.setdefault(ep_date_str, set()).add(ep.get("horario", ""))
            d = datetime.date.fromisoformat(ep_date_str)
            if d > last_date:
                last_date = d

    last_date_str = last_date.isoformat()
    used_times = used_times_by_date.get(last_date_str, set())
    max_used = max((h for h in used_times if h), default="")
    available_on_last = [h for h in horarios_padrao if h > max_used]
    if last_date_str > today_str and available_on_last:
        next_date_str = last_date_str
        next_horario = available_on_last[0]
    else:
        next_date_str = (last_date + datetime.timedelta(days=1)).isoformat()
        next_horario = horarios_padrao[0]

    return future_count, max_num + 1, next_date_str, next_horario


def strip_json_fences(raw: str) -> str:
    """Remove optional markdown code fences around JSON output."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_script_and_prompts(client: genai.Client, fila: dict, next_ep_num: int) -> dict:
    """Fact-check current Brazilian tax reform rules and generate episode script + 6 scene prompts."""
    covered = [f"- {e['episodio']}: {e['titulo']}" for e in fila.get("episodios", [])]
    ep_prefix = f"ep{next_ep_num:02d}_"

    prompt = (
        "Você é o roteirista-chefe e pesquisador jurídico do canal brasileiro 'Paga e Não Chora' "
        "(humor ácido sobre impostos e Reforma Tributária do Brasil em vídeos curtos 9:16 de 35 a 46 segundos — Fase 1 de crescimento).\n\n"
        f"Episódios já produzidos (NÃO repita nenhum destes temas):\n{chr(10).join(covered)}\n\n"
        "TAREFA:\n"
        "1. Use o Google Search para escolher UM tema inédito, muito relevante para o bolso do brasileiro comum "
        "na Reforma Tributária do Brasil (EC 132/2023, LC 214/2025, LC 227/2026, decisão do STF de 21/12/2026 nas ADIs 8.053 e 8.071 "
        "adiando CBS, IBS e Imposto Seletivo para 1º de março de 2027 — em janeiro e fevereiro seguem PIS/Cofins/IPI normais —, "
        "e LC 238/2026 Prospera MEI em vigor em 1º/01/2027: teto R$ 110 mil em 2027, R$ 140 mil em 2028, até 2 empregados e perdão de débitos DAS-MEI).\n"
        "2. Cheque os fatos legais reais antes de escrever (NUNCA afirme que CBS ou Imposto Seletivo começam em janeiro de 2027).\n"
        "3. Crie o roteiro completo com duração falada entre 35 e 46 segundos (~95 a 120 palavras no total, 6 falas curtas e ágeis cobrindo cena_01.jpg a cena_06.jpg).\n"
        "4. REGRA OBRIGATÓRIA DE GANCHO APELATIVO E FRAME 1 NO MUDO: A fala 1 (cena_01.jpg) deve ter NO MÁXIMO 10 palavras (<= 3,2s) "
        "e prender quem está rolando o feed logo no início com choque direto no bolso (R$ ou %). "
        "A Cena 1 precisa fazer sentido instantâneo mesmo SEM SOM (ex.: objeto/contraste visual absurdo no centro da tela). "
        "Use 'style_override' expressivo/indignado e 'carimbo' com 'atraso' entre 0.25 e 0.35 (a montagem ajusta Cena 1 para não tapar o gancho_topo).\n"
        "5. ALTERNÂNCIA DE PERSONAGEM DE ABERTURA: use pelo menos 2 dos 3 personagens oficiais (máximo 1 a 2 falas seguidas do mesmo personagem), "
        "alternando quem abre o episódio (abra ~1/3 dos episódios com 'LEÃO SINCERICIDA' dando veredito seco, e não sempre com 'ZÉ DO BOLETO'). "
        "Título curto com <= 52 caracteres, e feche com pergunta curta binária + 'cta_dm' específico para envio por Direct no Instagram:\n"
        "   - 'LEÃO SINCERICIDA' (cor_selo '#1B3B6F')\n"
        "   - 'ZÉ DO BOLETO' (cor_selo '#2E7D32')\n"
        "   - 'SEU JORGE' (cor_selo '#D97706')\n"
        "6. Crie 'prompts_cenas': exatamente 6 prompts em inglês para ilustrações em quadrinhos editoriais 2D "
        "verticais (9:16), contorno de nanquim preto forte, cores vibrantes, SEM nenhum texto/letra/balão na imagem "
        "e deixando os 30% inferiores da imagem limpos para legendas.\n\n"
        "Responda SOMENTE com um objeto JSON válido (sem markdown nem explicações fora do JSON) neste formato:\n"
        "{\n"
        f'  "slug": "{ep_prefix}tema_em_snake_case",\n'
        '  "titulo": "Título curto <= 52 chars",\n'
        '  "gancho_topo": "FRASE CURTA DE 2 A 4 PALAVRAS!",\n'
        '  "highlights_red": ["palavra1", "palavra2", "palavra3", "palavra4", "palavra5"],\n'
        '  "cta_comentario": "Pergunta curta e binária para a 1ª linha do Instagram Reels? Comenta aqui 👇",\n'
        '  "cta_dm": "Envia no Direct pra quem precisa ver isso antes de 1º de março!",\n'
        '  "palavras_busca_tiktok": ["reforma tributaria 2027", "termo especifico do tema", "impostos 2027"],\n'
        '  "descricao": "Descrição curta de 2 frases.\\n\\n#ReformaTributaria #Impostos #PagaENaoChora",\n'
        '  "fonte_legal": "EC 132/2023 e LC 214/2025 (...)",\n'
        '  "falas": [\n'
        '    {\n'
        '      "cena": "cena_01.jpg",\n'
        '      "personagem": "ZÉ DO BOLETO",\n'
        '      "cor_selo": "#2E7D32",\n'
        '      "style_override": "Shocked, indignant, energetic Brazilian Portuguese male voice...",\n'
        '      "carimbo": {"texto": "CARIMBO CURTO!", "cor": "#E63946", "atraso": 0.25},\n'
        '      "texto": "..."\n'
        '    }\n'
        '  ],\n'
        '  "prompts_cenas": ["prompt cena 1...", "prompt cena 2...", "prompt cena 3...", "prompt cena 4...", "prompt cena 5...", "prompt cena 6..."]\n'
        "}"
    )

    interaction = None
    last_err = None
    for attempt in range(3):
        try:
            interaction = client.interactions.create(
                model="gemini-4-hydrogen",
                input=prompt,
                tools=[{"type": "google_search"}],
            )
            last_err = None
            break
        except Exception as exc:
            last_err = exc
            wait_s = 15 * (attempt + 1)
            print(f"Script generation attempt {attempt + 1}/3 failed: {exc}; retrying in {wait_s}s...", flush=True)
            time.sleep(wait_s)
    if last_err is not None or interaction is None:
        raise last_err or RuntimeError("Script generation failed")
    data = json.loads(strip_json_fences(interaction.output_text))
    if not data["slug"].startswith(ep_prefix):
        data["slug"] = ep_prefix + re.sub(r"^ep\d+_", "", data["slug"])
    if len(data.get("prompts_cenas", [])) != 6:
        raise RuntimeError(f"Expected 6 scene prompts, got {len(data.get('prompts_cenas', []))}")
    return data


def generate_scenes(client: genai.Client, prompts_cenas: list[str], cenas_dir: str) -> None:
    """Generate 6 vertical 9:16 comic scenes referencing personagens_oficiais.jpg."""
    os.makedirs(cenas_dir, exist_ok=True)
    with open(REF_IMAGE_PATH, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode("ascii")

    style_prefix = (
        "2D hand-drawn editorial comic-book illustration, matching the exact thick black ink outlines, "
        "warm cel-shaded palette, and character designs shown in the reference image (Zé do Boleto in green polo, "
        "Leão Sincericida lion in dark-blue suit and tie, Seu Jorge grocery owner in apron). "
        "Vertical 9:16 composition. Strictly NO text, NO letters, NO numbers, NO speech bubbles. "
        "Keep the bottom 30% visually clean/uncluttered for subtitles. Scene: "
    )

    for idx, scene_prompt in enumerate(prompts_cenas, start=1):
        out_jpg = os.path.join(cenas_dir, f"cena_{idx:02d}.jpg")
        last_err = None
        for attempt in range(2):
            try:
                interaction = client.interactions.create(
                    model="gemini-nano-banana-2.1",
                    input=[
                        {"type": "text", "text": style_prefix + scene_prompt},
                        {"type": "image", "data": ref_b64, "mime_type": "image/jpeg"},
                    ],
                    response_format={
                        "type": "image",
                        "aspect_ratio": "9:16",
                        "image_size": "1K",
                    },
                )
                img_bytes = base64.b64decode(interaction.output_image.data)
                im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                im.save(out_jpg, format="JPEG", quality=92)
                print(f"Scene {idx}/6 saved -> {out_jpg}")
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                print(f"Scene {idx} attempt {attempt + 1} failed: {exc}")
                time.sleep(10)
        if last_err is not None:
            raise last_err


SECTION_RE = re.compile(
    r"^(TÍTULO|DESCRIÇÃO|HASHTAGS \(YouTube Shorts\)|YOUTUBE SHORTS|INSTAGRAM REELS|TIKTOK|FONTE LEGAL|ARQUIVO DE VÍDEO|VARIANTES POR REDE):\s*$",
    re.MULTILINE,
)


def load_google_credentials():
    """Load and refresh Google OAuth credentials from GDRIVE_TOKEN_JSON or local token_gdrive.json."""
    token_raw = os.environ.get("GDRIVE_TOKEN_JSON", "").strip()
    local_token_path = os.path.join(BASE_DIR, "token_gdrive.json")
    used_local_file = False
    if not token_raw and os.path.exists(local_token_path):
        with open(local_token_path, "r", encoding="utf-8") as f:
            token_raw = f.read().strip()
        used_local_file = True
    if not token_raw:
        return None

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_info(json.loads(token_raw))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        if used_local_file:
            with open(local_token_path, "w", encoding="utf-8") as wf:
                wf.write(creds.to_json())
    return creds


def parse_metadata_txt(txt_path: str) -> dict[str, str]:
    """Parse per-platform metadata sections from <episodio>.txt."""
    if not txt_path or not os.path.isfile(txt_path):
        return {}
    with open(txt_path, "r", encoding="utf-8") as f:
        content = f.read()
    matches = list(SECTION_RE.finditer(content))
    sections: dict[str, str] = {}
    for i, m in enumerate(matches):
        key = m.group(1)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        sections[key] = content[start:end].strip()
    return sections


def upload_to_drive(files: list[tuple[str, str]], folder_id: str) -> dict[str, str]:
    """Upload files to Google Drive using OAuth credentials."""
    creds = load_google_credentials()
    if creds is None:
        print("WARNING: GDRIVE_TOKEN_JSON not set; skipping Google Drive upload.")
        return {}

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    service = build("drive", "v3", credentials=creds)
    uploaded_ids: dict[str, str] = {}
    for local_path, mime_type in files:
        meta = {"name": os.path.basename(local_path), "parents": [folder_id]}
        media = MediaFileUpload(local_path, mimetype=mime_type, resumable=True)
        uploaded = service.files().create(body=meta, media_body=media, fields="id, name").execute()
        uploaded_ids[uploaded["name"]] = uploaded["id"]
        print(f"Uploaded to Drive ({folder_id}): {uploaded['name']} -> ID {uploaded['id']}")
    return uploaded_ids


def append_to_google_sheet(spreadsheet_id: str, entry: dict, txt_path: str) -> bool:
    """Append a single newly produced episode row to Página1!A:N if not already present."""
    if not spreadsheet_id:
        print("WARNING: fila_spreadsheet_id not configured; skipping Google Sheets append.")
        return False

    creds = load_google_credentials()
    if creds is None:
        print("WARNING: Google credentials not set; skipping Google Sheets append.")
        return False

    try:
        from googleapiclient.discovery import build

        service = build("sheets", "v4", credentials=creds)
        existing = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range="Página1!A:A")
            .execute()
        )
        existing_eps = {row[0] for row in existing.get("values", []) if row}
        slug = entry["episodio"]
        if slug in existing_eps:
            print(f"Google Sheets already contains {slug}; skipping append.")
            return True

        sec = parse_metadata_txt(txt_path)
        ig_caption = re.sub(r"\s*#Shorts\b", "", sec.get("INSTAGRAM REELS", ""), flags=re.IGNORECASE).strip()
        tt_caption = re.sub(r"\s*#Shorts\b", "", sec.get("TIKTOK", ""), flags=re.IGNORECASE).strip()

        row = [
            slug,
            f"{entry.get('data_publicacao', '')} {entry.get('horario', '')}".strip(),
            sec.get("TÍTULO") or entry.get("titulo", ""),
            sec.get("DESCRIÇÃO", ""),
            sec.get("HASHTAGS (YouTube Shorts)", ""),
            sec.get("YOUTUBE SHORTS", ""),
            entry.get("video_url", ""),
            entry.get("drive_file_id", ""),
            "",
            "",
            "",
            entry.get("status", "em_revisao"),
            ig_caption,
            tt_caption,
        ]
        (
            service.spreadsheets()
            .values()
            .append(
                spreadsheetId=spreadsheet_id,
                range="Página1!A:N",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": [row]},
            )
            .execute()
        )
        print(f"Appended to Google Sheets ({spreadsheet_id}): {slug}")
        return True
    except Exception as exc:
        print(f"WARNING: Google Sheets append failed for {entry.get('episodio')}: {exc}")
        return False


def run_step(script_rel: str, ep_dir: str) -> None:
    """Run an existing pipeline script using the current Python interpreter."""
    cmd = [sys.executable, os.path.join(BASE_DIR, script_rel), ep_dir]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cloud daily buffer producer for Paga e Não Chora")
    parser.add_argument("--dry-run", action="store_true", help="Check buffer count without calling APIs")
    parser.add_argument("--force", action="store_true", help="Produce up to --max-per-run episodes even if buffer >= minimum")
    parser.add_argument("--max-per-run", type=int, default=2, help="Max episodes to produce per run (default: 2)")
    args = parser.parse_args()

    with open(FILA_PATH, "r", encoding="utf-8") as f:
        fila = json.load(f)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    tz_name = fila.get("fuso_horario", "America/Sao_Paulo")
    today_str = datetime.datetime.now(ZoneInfo(tz_name)).date().isoformat()
    buffer_min = int(fila.get("buffer_minimo", 14))
    horarios_padrao = fila.get("horarios_padrao") or [fila.get("horario_padrao", "18:30")]

    future_count, next_ep_num, next_date_str, next_horario = count_future_episodes(fila, today_str, horarios_padrao)
    print(f"Today ({tz_name}): {today_str} | Future buffer: {future_count}/{buffer_min}")

    if future_count >= buffer_min and not args.force:
        print("Buffer is full. Nothing to produce today.")
        return

    needed = max(1, args.max_per_run) if args.force else min(max(1, args.max_per_run), buffer_min - future_count)

    if args.dry_run:
        sim_fila = json.loads(json.dumps(fila))
        for _ in range(needed):
            _, ep_n, dt_s, hr_s = count_future_episodes(sim_fila, today_str, horarios_padrao)
            print(f"[DRY RUN] Would produce ep{ep_n:02d}_* scheduled for {dt_s} {hr_s}.")
            sim_fila["episodios"].append({
                "episodio": f"ep{ep_n:02d}_sim",
                "data_publicacao": dt_s,
                "horario": hr_s,
                "status": "em_revisao",
            })
        return

    client = genai.Client(api_key=load_api_key(), http_options={"api_version": "v1beta"})
    em_revisao_id = config["google_drive"]["em_revisao_id"]
    spreadsheet_id = config.get("google_sheets", {}).get("fila_spreadsheet_id", "")

    for _ in range(needed):
        future_count, next_ep_num, next_date_str, next_horario = count_future_episodes(fila, today_str, horarios_padrao)
        plan_data = generate_script_and_prompts(client, fila, next_ep_num)

        slug = plan_data["slug"]
        ep_dir = os.path.join(BASE_DIR, "episodios", slug)
        os.makedirs(ep_dir, exist_ok=True)

        roteiro = {
            "episodio": slug,
            "titulo": plan_data["titulo"],
            "gancho_topo": plan_data.get("gancho_topo", ""),
            "highlights_red": plan_data.get("highlights_red", []),
            "cta_comentario": plan_data.get("cta_comentario", ""),
            "cta_dm": plan_data.get("cta_dm", ""),
            "palavras_busca_tiktok": plan_data.get("palavras_busca_tiktok", []),
            "descricao": plan_data["descricao"],
            "fonte_legal": plan_data["fonte_legal"],
            "falas": plan_data["falas"],
        }
        roteiro_path = os.path.join(ep_dir, "roteiro.json")
        with open(roteiro_path, "w", encoding="utf-8") as f:
            json.dump(roteiro, f, ensure_ascii=False, indent=2)
        print(f"Script saved -> {roteiro_path}")

        generate_scenes(client, plan_data["prompts_cenas"], os.path.join(ep_dir, "cenas"))
        run_step(os.path.join("scripts", "gerar_vozes_gemini.py"), ep_dir)
        run_step(os.path.join("scripts", "montar_video_v2.py"), ep_dir)
        run_step(os.path.join("scripts", "gerar_metadados.py"), ep_dir)

        txt_path = os.path.join(ep_dir, f"{slug}.txt")
        mp4_path = os.path.join(ep_dir, f"{slug}_v2_oficial.mp4")
        ig_mp4_path = os.path.join(ep_dir, f"{slug}_ig.mp4")
        capa_path = os.path.join(ep_dir, f"{slug}_capa.jpg")
        if not os.path.isfile(mp4_path) or not os.path.isfile(txt_path):
            raise RuntimeError(f"Expected outputs missing: {mp4_path} / {txt_path}")

        upload_files = [(txt_path, "text/plain"), (mp4_path, "video/mp4")]
        if os.path.isfile(ig_mp4_path):
            upload_files.append((ig_mp4_path, "video/mp4"))
        if os.path.isfile(capa_path):
            upload_files.append((capa_path, "image/jpeg"))
        uploaded_ids = upload_to_drive(upload_files, em_revisao_id)

        entry = {
            "episodio": slug,
            "data_publicacao": next_date_str,
            "horario": next_horario,
            "status": "em_revisao",
            "titulo": plan_data["titulo"],
            "video_local": f"episodios/{slug}/{slug}_v2_oficial.mp4",
            "capa_local": f"episodios/{slug}/{slug}_capa.jpg",
            "metadados_txt": f"episodios/{slug}/{slug}.txt",
            "publicado_em": {"youtube": False, "instagram": False, "tiktok": False},
        }
        mp4_id = uploaded_ids.get(os.path.basename(mp4_path))
        if mp4_id:
            entry["drive_file_id"] = mp4_id
            entry["video_url"] = f"https://drive.google.com/uc?export=download&id={mp4_id}"
        ig_mp4_id = uploaded_ids.get(os.path.basename(ig_mp4_path))
        if ig_mp4_id:
            entry["ig_drive_file_id"] = ig_mp4_id
        fila["episodios"].append(entry)
        with open(FILA_PATH, "w", encoding="utf-8") as f:
            json.dump(fila, f, ensure_ascii=False, indent=2)
        append_to_google_sheet(spreadsheet_id, entry, txt_path)
        print(f"DONE! {slug} produced for {next_date_str} {next_horario} and added to fila_publicacao.json.")


if __name__ == "__main__":
    main()
