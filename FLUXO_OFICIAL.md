# Fluxo Oficial de Operação — Paga e Não Chora

## 1. Regras de Ouro
* **Conta oficial de arquivos:** `pagaenaochoraoficial@gmail.com` (Google Drive)
* **Horário diário de postagem (horário de Brasília):**
  * **Janela principal de pico (comprovada no Studio 19h–21h):** **19h30** (YouTube Shorts + Instagram Reels + TikTok)
  * **Janela secundária (quando em ritmo de 2 vídeos/dia):** **12h00**
* **Estratégia Fase 1 (Pré-Virada 2027):** **1 vídeo/dia nativo às 19h30** usando **3 arquivos distintos** (`*_yt.mp4`, `*_ig.mp4`, `*_tt.mp4`) com Buffer/Zapier pausados temporariamente para evitar trava de 1 post/dia, perda de Áudio em Alta e penalidade por arquivo duplicado.
* **Regra do Estoque (Buffer de 14 vídeos = 7 dias):**
  * **Manutenção:** O robô só contabiliza episódios `aprovado` ou `na_fila_buffer` (sem contar `em_revisao`).
* **Revisão humana obrigatória:** Nenhum vídeo é publicado sem antes passar pela pasta `01 - Em Revisao` e receber o seu "ok".

## 2. Estrutura de Pastas no Google Drive (`pagaenaochoraoficial@gmail.com`)
* `Paga e Nao Chora/`
  * `01 - Em Revisao/` → Vídeos recém-produzidos + arquivo `.txt` com título, descrição e hashtags.
  * `02 - Prontos para Postar/` → Vídeos aprovados aguardando na fila do Zapier.
  * `03 - Publicados/` → Vídeos que já foram ao ar nas 3 redes.

## 3. Linha de Produção por Episódio (~R$ 0,30/vídeo)
1. **Checagem legal obrigatória** (Emenda Constitucional 132/2023, Lei Complementar 214/2025 e normas vigentes de 2026/2027).
2. **Roteiro** de **35s a 46s** (~95 a 120 palavras na Fase 1 de crescimento; subir para 62–66s no TikTok apenas após atingir 10k seguidores) usando pelo menos 2 dos 3 personagens fixos (máximo 1–2 falas seguidas do mesmo personagem, título `<= 52` chars):
   * **Gancho apelativo obrigatório (0–3s):** Fala 1 curta (**<= 12 palavras / <= 3,5s**) prendendo a atenção imediatamente com choque direto no bolso (R$/%) + faixa `gancho_topo` visível (`0.0s–3.0s`) + carimbo a partir de `1.6s` na Cena 1 (`0.25s–0.35s` nas Cenas 2+).
   * **CTA final + DM:** fechar provocando resposta curta/debate ou envio específico por DM (`cta_dm`).
   * 🦁 **Leão Sincericida** (`Orus` — imponente e debochado)
   * 🧾 **Zé do Boleto** (`Puck` — indignado, expressivo e inconformado com os boletos)
   * 🛒 **Seu Jorge do Mercadinho** (`Algenib` — apavorado e rouco)
3. **6 cenas ilustradas** em quadrinhos editoriais 2D desenhados à mão (9:16).
4. **Montagem automática** (`montar_video_v2.py`) com fonte fixa (`identidade-visual/fontes/CanalBold.ttf`), cortes/movimento dinâmicos a cada `2.2s` (plano aberto + punch-in no rosto), Frame 0 com capa, legendas na *safe zone* universal (`badge_y=1030`, `y_cursor=1115`, largura `W-260`, até 2 palavras por bloco), pausas curtas (`0.04s`), trilha sonora (`identidade-visual/bgm.mp3`), SFX reais, normalização `-14 LUFS`, geração automática de capa limpa (`*_capa.jpg`) e **3 variantes anti-duplicidade** (`*_yt.mp4`, `*_ig.mp4`, `*_tt.mp4`).
5. **Metadados separados por rede** (`gerar_metadados.py`): gera blocos específicos para **YouTube Shorts** (com `#Shorts`), **Instagram Reels** (sem `#Shorts`, abrindo com pergunta/CTA) e **TikTok** (sem `#Shorts`, com termos de busca).
6. **Upload automático** para `01 - Em Revisao` no Google Drive do `pagaenaochoraoficial@gmail.com`.
