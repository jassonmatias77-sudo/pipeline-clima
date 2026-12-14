"""Painel Streamlit do pipeline de clima: responde perguntas, não enfeita.

Perguntas que o painel responde:
1) Quantos dias quentes (>35 °C) por região, e em que período eles cresceram;
2) Crescimento por década com delta em número de dias e em %;
3) Precipitação por região e ano.

Também mostra explicitamente quantas linhas foram rejeitadas na limpeza e por quê.
Se `data/analise.csv` não existir, o painel diz o que rodar — não crasha.
"""

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LIMIAR_QUENTE = 35.0

st.set_page_config(page_title="Clima do Brasil — Pipeline de dados públicos", layout="wide")
st.title("Pipeline de dados públicos — clima do Brasil")
st.caption("Fonte: Open-Meteo Archive API (https://open-meteo.com/) — dados por atribuição. Ver README.")

# Se a base limpa não existe, o painel orienta o usuário em vez de crashar.
ARQ = DATA / "analise.csv"
if not ARQ.exists():
    st.warning("A base limpa `data/analise.csv` ainda não existe.")
    st.code("python -m pipeline --construir")
    st.stop()

df = pd.read_csv(ARQ, parse_dates=["data"])
df["ano"] = df["data"].dt.year
df["decada"] = (df["ano"] // 10) * 10
df["dia_quente"] = df["tmax_c"] > LIMIAR_QUENTE

# --- filtros por região e período ---
st.sidebar.header("Filtros")
regioes = sorted(df["regiao"].unique())
sel_regiao = st.sidebar.multiselect("Região", regioes, default=regioes)
min_data = df["data"].min().date()
max_data = df["data"].max().date()
inicio = st.sidebar.date_input("Início do período", min_data, min_value=min_data, max_value=max_data)
fim = st.sidebar.date_input("Fim do período", max_data, min_value=min_data, max_value=max_data)
cidades_disp = sorted(df[df["regiao"].isin(sel_regiao)]["cidade"].unique())
sel_cidades = st.sidebar.multiselect("Cidades", cidades_disp, default=cidades_disp)

f = df[df["regiao"].isin(sel_regiao) & df["cidade"].isin(sel_cidades)]
f = f[(f["data"].dt.date >= inicio) & (f["data"].dt.date <= fim)]
st.sidebar.caption(f"{len(f):,} linhas filtradas de {len(df):,}")

if f.empty:
    st.info("Nenhuma linha no filtro atual. Amplie o período ou as regiões.")
    st.stop()

# --- pergunta 1: dias quentes por região e período de crescimento ---
st.subheader("1) Dias quentes (>35 °C) por região, e quando cresceram")
colunas = st.columns(max(len(sel_regiao), 1))
for col, regiao in zip(colunas, sel_regiao):
    col.metric(f"Dias quentes — {regiao}", int(f.loc[f["regiao"] == regiao, "dia_quente"].sum()))

decada_dias = f.groupby(["regiao", "decada"], as_index=False)["dia_quente"].sum()
linhas_delta = []
for regiao, sub in decada_dias.groupby("regiao", sort=True):
    anterior = None
    for r in sub.sort_values("decada").itertuples():
        dias = int(r.dia_quente)
        delta = dias - anterior if anterior is not None else None
        pct = round(delta / anterior * 100.0, 1) if (anterior not in (None, 0) and delta is not None) else None
        linhas_delta.append({"regiao": regiao, "decada": int(r.decada), "dias_quentes": dias,
                             "delta_dias": delta, "delta_pct": pct})
        anterior = dias
delta_df = pd.DataFrame(linhas_delta)

com_delta = delta_df.dropna(subset=["delta_dias"])
if not com_delta.empty:
    maior = com_delta.loc[com_delta["delta_dias"].idxmax()]
    st.metric(
        f"Maior salto: {maior['regiao']} — década de {int(maior['decada'])}",
        f"{int(maior['delta_dias']):+,} dias",
        f"{maior['delta_pct']:+.1f}%",
    )

st.line_chart(decada_dias.pivot(index="decada", columns="regiao", values="dia_quente"))

# --- pergunta 2: crescimento por década com delta em dias e % ---
st.subheader("2) Crescimento por década (delta em dias e %)")
st.dataframe(delta_df, use_container_width=True)
por_ano = f.groupby(["regiao", "ano"], as_index=False)["dia_quente"].sum()
st.line_chart(por_ano.pivot(index="ano", columns="regiao", values="dia_quente"))

# --- pergunta 3: precipitação por região e ano ---
st.subheader("3) Precipitação por região e ano")
prec = f.groupby(["regiao", "ano"], as_index=False).agg(
    precip_media=("precip_mm", "mean"), precip_soma=("precip_mm", "sum"))
prec["precip_media"] = prec["precip_media"].round(2)
prec["precip_soma"] = prec["precip_soma"].round(1)
chart = alt.Chart(prec).mark_line(point=True).encode(
    x=alt.X("ano:O", title="Ano"),
    y=alt.Y("precip_media:Q", title="Precipitação média por dia (mm)"),
    color="regiao:N",
    tooltip=["regiao", "ano", "precip_media", "precip_soma"],
)
st.altair_chart(chart, use_container_width=True)

# --- qualidade dos dados: o que foi rejeitado e por quê ---
st.subheader("Qualidade dos dados: linhas rejeitadas e motivos")
rel_path = DATA / "relatorio_limpeza.json"
if rel_path.exists():
    rel = json.loads(rel_path.read_text(encoding="utf-8"))
    c1, c2, c3 = st.columns(3)
    c1.metric("Linhas lidas", f"{rel['total_lido']:,}")
    c2.metric("Aprovadas", f"{rel['aprovadas']:,}")
    c3.metric("Rejeitadas", f"{rel['rejeitadas']:,}")
    motivos = pd.DataFrame({"motivo": list(rel["por_motivo"].keys()), "linhas": list(rel["por_motivo"].values())})
    if not motivos.empty:
        st.bar_chart(motivos.set_index("motivo"))
    arq_rej = DATA / "rejeitos.csv"
    if arq_rej.exists():
        st.caption("Amostra das linhas rejeitadas (ver data/rejeitos.csv):")
        st.dataframe(pd.read_csv(arq_rej).head(15), use_container_width=True)
else:
    st.info("Relatório de limpeza não encontrado. Rode `python -m pipeline --construir`.")
