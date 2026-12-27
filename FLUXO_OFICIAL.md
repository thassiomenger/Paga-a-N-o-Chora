# Fluxo Oficial de Operação — Paga e Não Chora

## 1. Regras de Ouro
* **Conta oficial de arquivos:** `pagaenaochoraoficial@gmail.com` (Google Drive)
* **Horário diário de postagem (horário de Brasília):**
  * **Janela única diária (evita canibalização no Instagram):** **19h30** (YouTube Shorts + Instagram Reels + TikTok)
* **Estratégia Fase 1 (Pré-Virada 1º de Março de 2027):** **1 vídeo/dia nativo às 19h30** usando **3 arquivos distintos** (`*_yt.mp4`, `*_ig.mp4`, `*_tt.mp4`). Buffer/Zapier pausados até liberação; publicação diária do IG via GitHub Actions (`postar_instagram_diario.yml`).
* **Regra de Custo Zero (R$ 0,00):** **Zero** gastos com tráfego pago/impulsionamento, bancos pagos ou ferramentas pagas. Confirmar que a `GEMINI_API_KEY` opera em **Free Tier** sem faturamento ativo.
* **Regra do Estoque (Buffer de 14 vídeos = 7 dias):**
  * **Manutenção:** O robô só contabiliza episódios `aprovado` ou `na_fila_buffer` (sem contar `em_revisao`).
* **Revisão humana obrigatória:** Nenhum vídeo é publicado sem antes passar pela pasta `01 - Em Revisao` e receber o seu "ok".

## 2. Estrutura de Pastas no Google Drive (`pagaenaochoraoficial@gmail.com`)
* `Paga e Nao Chora/`
  * `01 - Em Revisao/` → Vídeos recém-produzidos + arquivo `.txt` com título, descrição e hashtags.
  * `02 - Prontos para Postar/` → Vídeos aprovados aguardando na fila do Zapier.
  * `03 - Publicados/` → Vídeos que já foram ao ar nas 3 redes.

## 3. Linha de Produção por Episódio (Custo R$ 0,00 — Free Tier)
1. **Checagem legal obrigatória** (EC 132/2023, LC 214/2025, LC 227/2026, **decisão STF de 21/12/2026 adiando CBS/IBS/Imposto Seletivo para 1º de março de 2027** — jan/fev mantêm regras atuais — e **LC 238/2026 Prospera MEI** em vigor em 1º/01/2027: teto R$ 110 mil, 2 empregados e perdão DAS-MEI).
2. **Roteiro** de **35s a 46s** (~95 a 120 palavras na Fase 1 de crescimento; subir para 62–66s no TikTok apenas após atingir 10k seguidores) usando pelo menos 2 dos 3 personagens fixos (máximo 1–2 falas seguidas do mesmo personagem, título `<= 52` chars):
   * **Gancho apelativo obrigatório (0–3s) + Frame 1 no mudo:** Fala 1 curta (**<= 10 palavras / <= 3,2s**) prendendo a atenção imediatamente com choque direto no bolso (R$/%) + faixa `gancho_topo` visível (`0.0s–3.0s`) + Cena 1 entendível **sem som** + carimbo a partir de `1.6s` na Cena 1 (`0.25s–0.35s` nas Cenas 2+).
   * **Alternância de abertura:** alternar quem abre o episódio (abrir ~1/3 com **Leão Sincericida** dando veredito seco, não sempre com Zé do Boleto).
   * **Regra comercial 70/30:** **70%** dos vídeos 100% orgânicos (links apenas na bio, descrição e comentário fixado); **30%** (pautas MEI/Pix/Comércio) com menção nativa rápida de 4–5s dentro dos 35–46s.
   * **CTA final + DM:** fechar provocando resposta curta/debate ou envio específico por DM (`cta_dm`).
   * **Vídeos Longos 16:9 (YouTube):** meta obrigatória **`>= 8:15`** (mid-roll + caminho viável para **8.000h/365d** pós-01/02/2027) com provas visuais reais (prints de lei, cupons e gráficos) para blindagem contra *Inauthentic Content*.
   * 🦁 **Leão Sincericida** (`Orus` — imponente e debochado)
   * 🧾 **Zé do Boleto** (`Puck` — indignado, expressivo e inconformado com os boletos)
   * 🛒 **Seu Jorge do Mercadinho** (`Algenib` — apavorado e rouco)
3. **6 cenas ilustradas** em quadrinhos editoriais 2D desenhados à mão (9:16).
4. **Montagem automática** (`montar_video_v2.py`) com fonte fixa (`identidade-visual/fontes/CanalBold.ttf`), cortes/movimento dinâmicos a cada `2.2s` (plano aberto + punch-in no rosto), Frame 0 com capa, legendas na *safe zone* universal (`badge_y=1030`, `y_cursor=1115`, largura `W-260`, até 2 palavras por bloco), pausas curtas (`0.04s`), trilha sonora (`identidade-visual/bgm.mp3`), SFX reais, normalização única `-14 LUFS` / `48 kHz`, geração automática de capa limpa (`*_capa.jpg`, selo em `y=260` dentro do crop 3:4 do IG) e **3 variantes anti-duplicidade** (`*_yt.mp4`, `*_ig.mp4` `<18 MB` sem 3ª recompressão, `*_tt.mp4`).
5. **Metadados separados por rede** (`gerar_metadados.py`): gera blocos específicos para **YouTube Shorts** (com `#Shorts`), **Instagram Reels** (sem `#Shorts`, abrindo com pergunta/CTA) e **TikTok** (sem `#Shorts`, com termos de busca).
6. **Upload automático** para `01 - Em Revisao` no Google Drive do `pagaenaochoraoficial@gmail.com`.
