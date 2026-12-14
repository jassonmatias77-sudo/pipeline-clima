# Changelog

Todo as mudanças notáveis deste projeto são documentadas aqui neste arquivo,
no estilo [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).

## [1.0.0] - 2026-12-03

### Adicionado

- `coletor.py`: coleta de séries diárias (temperature_2m_max, precipitation_sum) da
  Open-Meteo Archive API para 30 cidades brasileiras (2000-01-01 a 2025-12-31,
  timezone America/Sao_Paulo), com cache idempotente, retry com backoff exponencial
  (máx. 3 tentativas), timeout, limite de frequência (pausa >= 1.0 s entre pedidos,
  teto de 50 pedidos por rodada), header User-Agent com atribuição, log JSONL de cada
  pedido e degradação graciosa quando a fonte está fora do ar.
- `cidades.py`: registro explícito de cidade -> UF -> região (5 regiões) com
  coordenadas reais verificadas; nome de arquivo estável via slug.
- `limpeza.py`: regras de rejeição com contagem e motivo — datas heterogêneas
  (ISO e DD/MM/AAAA; corrige quando possível), campos vazios/null, tmax fora de
  [-40, 55], precip fora de [0, 400] mm, cidade/coordenadas desconhecidas e
  duplicatas por (cidade, data) mantendo a primeira. Produz `data/rejeitos.csv`
  (com motivo) e `data/relatorio_limpeza.json` (contagens por motivo, total
  lido/aproveitado).
- `tabela.py`: `data/analise.csv` (limpo), `data/mensal.csv` (cidade/mês),
  `data/regional.csv` (região/ano) e `data/indicadores.json` (dias quentes por
  região, deltas de década em dias e %, precipitação média por região).
- `painel.py`: painel Streamlit que responde perguntas (dias quentes por região e
  período de crescimento, crescimento por década, precipitação por região/ano),
  com filtros de região e período, `st.metric`, gráficos altair/line_chart e a
  contagem explícita de rejeitos. Se `data/analise.csv` não existe, orienta o que
  rodar em vez de crashar.
- `pipeline.py`: CLI `python -m pipeline --construir` (coletor -> limpeza -> tabela,
  com relatório impresso) e `--forcar` para ignorar o cache.
- `testes/`: pytest cobrindo parsing de datas heterogêneas, rejeição de campos
  vazios, limites de tmax/precip, dedupe por (cidade, data), contagem de rejeitos
  coerente com `rejeitos.csv`, agregação mensal correta e o caso "fonte fora do ar"
  com o coletor mockado (sem rede nos testes).
- `README.md` com atribuição à fonte Open-Meteo, regras de limpeza, limites de
  frequência, decisões de engenharia e limitações.
- `requirements.txt` e `.gitignore`.

### Corrigido

- Limite de frequência do coletor: a pausa entre pedidos foi elevada de 1.0 s para
  **2.0 s** e o backoff para HTTP 429 passou a ser `10 s × tentativa`. Na primeira
  rodada de coleta real, 11 das 30 cidades falharam com 429; na segunda rodada o
  cache idempotente pulou as 19 já baixas e completou as 11 faltantes, sem pedidos
  repetidos. O README dizia ">= 1.0 s"; agora declara o valor medido.
- Dois testes de limpeza usavam a mesma data para linhas distintas, e o dedupe por
  (cidade, data) derrubava a segunda; passaram a usar datas distintas.
- `tabela.py`: `NameError` em `_por_decada` corrigido.
