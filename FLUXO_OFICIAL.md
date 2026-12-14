# Fluxo Oficial de Operação — Paga e Não Chora

## 1. Regras de Ouro
* **Conta oficial de arquivos:** `pagaenaochoraoficial@gmail.com` (Google Drive)
* **Horário diário de postagem (horário de Brasília — 2 vídeos/dia):**
  * **YouTube Shorts:** **12h00** e **18h30**
  * **Instagram Reels e TikTok:** **12h00** e **20h00** (janela de maior atividade da audiência)
* **Ritmo de crescimento:** **2 vídeos por dia** (YouTube Shorts + Instagram Reels + TikTok)
* **Regra do Estoque (Buffer de 14 vídeos = 7 dias):**
  * **Manutenção diária:** A cada dia que 2 vídeos são publicados, o robô das 19h produz **2 vídeos novos**, mantendo **sempre 14 vídeos de reserva (7 dias)** no estoque.
* **Revisão humana obrigatória:** Nenhum vídeo é publicado sem antes passar pela pasta `01 - Em Revisao` e receber o seu "ok".

## 2. Estrutura de Pastas no Google Drive (`pagaenaochoraoficial@gmail.com`)
* `Paga e Nao Chora/`
  * `01 - Em Revisao/` → Vídeos recém-produzidos + arquivo `.txt` com título, descrição e hashtags.
  * `02 - Prontos para Postar/` → Vídeos aprovados aguardando na fila do Zapier.
  * `03 - Publicados/` → Vídeos que já foram ao ar nas 3 redes.

## 3. Linha de Produção por Episódio (~R$ 0,30/vídeo)
1. **Checagem legal obrigatória** (Emenda Constitucional 132/2023, Lei Complementar 214/2025 e normas vigentes de 2026/2027).
2. **Roteiro** de **50s a 58s** (Fase 1 de crescimento; subir para 62–66s quando o TikTok se aproximar de 10k seguidores) usando pelo menos 2 dos 3 personagens fixos (sem ultrapassar 2 falas seguidas apenas do Leão sem corte de reação):
   * **Gancho apelativo obrigatório (0–3s):** Os primeiros **2 a 3 segundos** precisam prender a atenção imediatamente com choque de realidade, indignação direta ("você paga X enquanto...") ou promessa/loop aberto + carimbo visual de impacto logo na Cena 1 (`atraso: 0.2`–`0.35`).
   * **CTA final binário:** fechar provocando resposta curta/debate ou envio por DM.
   * 🦁 **Leão Sincericida** (`Orus` — imponente e debochado)
   * 🧾 **Zé do Boleto** (`Puck` — indignado, expressivo e inconformado com os boletos)
   * 🛒 **Seu Jorge do Mercadinho** (`Algenib` — apavorado e rouco)
3. **6 cenas ilustradas** em quadrinhos editoriais 2D desenhados à mão (9:16).
4. **Montagem automática** (`montar_video_v2.py`) com legendas na *safe zone* do Reels/TikTok (`badge_y=1180`, `y_cursor=1275`, até 3 palavras por bloco), pausas curtas (`0.10s`), destaques dinâmicos em vermelho, faixa opcional de gancho no topo (`gancho_topo`), carimbos animados, efeitos sonoros, trilha sutil opcional (`identidade-visual/bgm.mp3`) e geração automática de capa limpa (`*_capa.jpg`).
5. **Metadados separados por rede** (`gerar_metadados.py`): gera blocos específicos para **YouTube Shorts** (com `#Shorts`), **Instagram Reels** (sem `#Shorts`, abrindo com pergunta/CTA) e **TikTok** (sem `#Shorts`, com termos de busca).
6. **Upload automático** para `01 - Em Revisao` no Google Drive do `pagaenaochoraoficial@gmail.com`.
