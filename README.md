# Pipeline de dados públicos — clima do Brasil

Projeto de portfólio de engenharia de dados/IA. Prova três capacidades:
**coleta** de uma fonte pública real com regras de respeito à fonte,
**organização** de dados imperfeitos com regras de rejeição auditáveis, e
**análise** que responde perguntas concretas num painel.

- Fonte: [Open-Meteo Archive API](https://open-meteo.com/) — Climate Data Store
  (ERA5, ERA5-Land, ECMWF). Sem chave, termos exigem **atribuição**:
  dados de Open-Meteo, https://open-meteo.com/. A atribuição aparece no User-Agent
  de cada pedido, no rodapé do painel e nos metadados de cada JSON cru.
- Series diárias `temperature_2m_max` e `precipitation_sum` de 30 cidades brasileiras
  (26 capitais, uma por estado, + 4 cidades do interior), de 2000-01-01 a 2025-12-31,
  timezone `America/Sao_Paulo`.

## Como rodar

```powershell
cd C:\JASPEM\portfolio\projeto_03_pipeline_clima
python -m pipeline --construir    # coletar -> limpar -> tabular, imprime o relatório
streamlit run painel.py           # painel de perguntas
python -m pytest testes -q        # testes
```

O coletor é idempotente: rodar `--construir` de novo NÃO volta a baixar o que já
está em `data/raw/`. Use `--forcar` para re-baixar tudo.

## Coleta e limites de frequência

- 30 cidades = ~30 pedidos por rodada; pausa de **2.0 s entre pedidos** e teto de
  **50 pedidos por rodada** (respeita os limites de uso da API gratuita). Medido na
  construção: com 1.0 s a fonte devolveu HTTP 429 em 11 cidades; com 2.0 s e backoff
  de 10 s×tentativa para 429, a segunda rodada completou sem pedidos repetidos.
- Cada pedido: timeout (15 s conexão / 45 s leitura), retry com **backoff exponencial**
  (máx. 3 tentativas: 1 s, 2 s), header `User-Agent` com atribuição.
- Cada pedido é registrado em `data/logs/coletor.jsonl` (ts, cidade, status, tentativas).
- **Cache idempotente**: `data/raw/<cidade>.json` existente e válido é reutilizado;
  consulta repetida não fere os termos.
- **Degradação graciosa**: se a fonte estiver fora do ar, o coletor usa o cache,
  marca `fonte_indisponivel` no resumo, registra `sem_dados` por cidade e não explode.

## Regras de limpeza (limpeza.py)

Cada linha (cidade, uf, regiao, data, tmax_c, precip_mm) passa por regras com
contagem e motivo; todas as rejeitadas vão para `data/rejeitos.csv` com o motivo,
e as contagens para `data/relatorio_limpeza.json`:

| Motivo | Regra |
|---|---|
| `cidade_desconhecida` | nome não está em `cidades.py` e coordenadas não batem (tol. 0.05°) |
| `data_invalida` | data não é ISO `AAAA-MM-DD` nem `DD/MM/AAAA` (ex.: `31/02/2024`) |
| `campo_vazio` | tmax/precip null, string vazia ou não numérico |
| `tmax_fora_range` | tmax fora de [-40, 55] °C |
| `precip_fora_range` | precip < 0 ou > 400 mm |
| `duplicata` | (cidade, data) repetida — **mantém a primeira** |

Formato heterogêneo `DD/MM/AAAA` é **corrigido** para ISO quando possível (contado
em `datas_corrigidas_formato_heterogeneo`); quando não é possível corrigir, rejeita.

## Artefatos gerados

- `data/raw/<cidade>.json` — JSON cru da fonte, com metadados de coleta;
- `data/rejeitos.csv` — todas as linhas rejeitadas com motivo;
- `data/relatorio_limpeza.json` — contagens por motivo, total lido/aproveitado;
- `data/analise.csv` — base limpa (uma linha por cidade-dia);
- `data/mensal.csv` — agregado cidade/mês (média tmax, dias>35 °C, soma precip, n_dias);
- `data/regional.csv` — agregado região/ano (dias quentes, precipitação média, n_cidades);
- `data/indicadores.json` — números-chave: dias quentes por região/decada, deltas.

## O painel responde perguntas

1. **Dias quentes (>35 °C) por região** — `st.metric` por região, gráfico de dias
   quentes por década e por ano, e o período de maior crescimento com delta em dias e %;
2. **Crescimento por década** — tabela com delta em dias e delta em %;
3. **Precipitação por região e ano** — gráfico altair.

Filtros na barra lateral: região, período (início/fim), cidades. O painel mostra
explicitamente quantas linhas foram rejeitadas e por quê (bar chart dos motivos +
amostra de `rejeitos.csv`). Se `data/analise.csv` não existe, o painel diz para rodar
`python -m pipeline --construir` — não crasha.

## Decisões de engenharia

- **Cache em JSON cru** preserva o dado da fonte como recebido; a limpeza lê só o
  cache, então a esteira é reproduzível offline.
- **Rejeição com motivo estável** (códigos fixos) deixa a contagem auditável:
  `total_lido = aprovadas + rejeitadas` e a soma por motivo bate com as linhas de
  `rejeitos.csv` (coberto por teste).
- **Dedupe "mantém a primeira"** é deterministic e simples de auditar.
- **Definição de dia quente (>35 °C)** fica num único lugar (`tabela.py`),
  não espalhada.
- **Limites físicos plausíveis** para o Brasil (tmax ≤ 55 °C, precip ≤ 400 mm/dia)
  em vez de regras arbitrárias.
- **Região/UF** é um registro explícito e pequeno (cidades.py), não inferido.

## Limitações (declaradas — isso é força, não fraqueza)

- A Open-Meteo Archive API usa reanálise de grade (ERA5 ~25 km), não estações
  meteorológicas; valores são aproximação de área, com viés conhecido em dias de
  convecção tropical.
- Período 2000-2025 limitado pela disponibilidade da reanálise.
- Precipitação de reanálise tem viés de magnitude em eventos extremos.
- 30 cidades cobrem capitais e 4 interiores; não é uma rede de estações.
- Deltas de década dependem da cobertura de dias de cada região.
- O painel mostra rejeitos agregados; o arquivo `rejeitos.csv` é a auditoria completa.
- Termos da fonte exigem atribuição em uso comercial; este projeto atribui.

## Licença e atribuição

Dados meteorológicos © Open-Meteo, https://open-meteo.com/ (usados por atribuição,
conforme os termos da fonte). Código deste projeto: uso livre como portfólio.
