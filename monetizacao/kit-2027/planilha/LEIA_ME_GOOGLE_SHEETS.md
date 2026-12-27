# Como montar a Planilha no Google Sheets (em 5 minutos)

Os 3 arquivos `.csv` desta pasta já estão com as **fórmulas prontas**. Quando você importa para o Google Sheets, ele converte tudo automaticamente para planilhas editáveis.

## Passo a passo

1. Acesse [sheets.google.com](https://sheets.google.com) e clique em **Planilha em branco**.
2. Dê o nome de: `Calculadora 2027 — Paga e Não Chora`.
3. **Importar a Aba 1:**
   - Vá em **Arquivo → Importar → Fazer upload**.
   - Escolha `aba1_raio_x_bolso_ze.csv`.
   - Em *Local de importação*, escolha **Substituir página atual**.
   - Em *Tipo de separador*, deixe **Detectar automaticamente** e marque **Converter texto em números, datas e fórmulas**.
   - **Atenção ao idioma (locale `pt-BR`):** os CSVs usam decimais/fórmulas em padrão internacional (`3.5%`, `0.95`, `=IF(...)`, `=SUM(...)`). Após importar, confira se nenhuma célula exibiu `#ERROR!` ou `#NOME?` — se acontecer, troque temporariamente **Arquivo → Configurações → Localidade** para *Estados Unidos*, confirme as fórmulas e só então volte para *Brasil* (ou substitua `3.5%` por `3,5%`).
   - Renomeie a aba embaixo para `1. Raio-X do Bolso (Zé)`.
4. **Importar a Aba 2:**
   - Vá em **Arquivo → Importar → Fazer upload** e escolha `aba2_calculadora_preco_seu_jorge.csv`.
   - Em *Local de importação*, escolha **Inserir novas páginas**.
   - Renomeie a aba para `2. Preço (Seu Jorge)`.
5. **Importar a Aba 3:**
   - Repita com `aba3_termometro_mei.csv` usando **Inserir novas páginas**.
   - Renomeie a aba para `3. Termômetro do MEI`.

## Toque visual rápido (para ficar com cara de produto pago)
- Pinte de **amarelo claro** apenas as células onde o cliente digita números:
  - Aba 1: células `B3` até `B8`
  - Aba 2: células `B2` até `B7`
  - Aba 3: células `B2` e `B5` até `B16`
- Formate as colunas de dinheiro como **Moeda (R$)** e as de percentual como **Porcentagem (%)**.
- Congele a primeira linha de título (`Ver → Congelar → 1 linha`).

## Como gerar o link mágico para o comprador (sem ele bagunçar a sua planilha original)
1. Clique no botão azul **Compartilhar** (canto superior direito).
2. Em *Acesso geral*, mude para **Qualquer pessoa com o link** (deixe como **Leitor**).
3. Clique em **Copiar link**. A URL termina com algo parecido com `/edit?usp=sharing`.
4. Troque tudo depois da última barra por `copy`, ficando assim:
   `https://docs.google.com/spreadsheets/d/SEU_ID_AQUI/copy`
5. Esse link `/copy` é o que você coloca na **Cakto**. Quando o cliente clicar, o Google pergunta *"Deseja fazer uma cópia?"* e cria uma planilha só dele!
