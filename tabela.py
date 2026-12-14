"""Camada de análise do pipeline: gera os artefatos prontos para consumo.

Entrada: linhas aprovadas pela limpeza (cidade, uf, regiao, data, tmax_c, precip_mm).
Saída em `data/`:
- `analise.csv`    — base limpa, uma linha por (cidade, dia);
- `mensal.csv`     — agregado cidade/mês: média tmax, dias>35C, soma precip, n_dias;
- `regional.csv`   — agregado região/ano: dias quentes, precipitação média, n_cidades;
- `indicadores.json` — números-chave (dias quentes por região, deltas por década, precipitação).
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"

# Definição de "dia quente" usada em todo o pipeline.
LIMIAR_QUENTE = 35.0


def _decada(ano):
    return (ano // 10) * 10


def _prepara(df):
    """Colunas derivadas: ano, década e flag de dia quente."""
    df = df.copy()
    df["data"] = pd.to_datetime(df["data"])
    df["ano"] = df["data"].dt.year
    df["decada"] = df["ano"].map(_decada)
    df["dia_quente"] = df["tmax_c"] > LIMIAR_QUENTE
    return df


def construir(aprovadas, data_dir=None):
    """Gera analise.csv, mensal.csv, regional.csv e indicadores.json. Retorna o DataFrame."""
    base = Path(data_dir) if data_dir else DATA_DIR
    base.mkdir(parents=True, exist_ok=True)

    if not aprovadas:
        # Base vazia: escreve artefatos vazios e relatório neutro, sem crashar.
        vazio = pd.DataFrame(columns=["cidade", "uf", "regiao", "data", "tmax_c", "precip_mm"])
        vazio.to_csv(base / "analise.csv", index=False)
        pd.DataFrame(columns=["cidade", "uf", "regiao", "ano", "mes", "tmax_media",
                              "dias_gt35", "precip_sum", "n_dias"]).to_csv(base / "mensal.csv", index=False)
        pd.DataFrame(columns=["regiao", "ano", "dias_quentes", "precip_media", "n_cidades"]).to_csv(
            base / "regional.csv", index=False)
        (base / "indicadores.json").write_text(json.dumps(
            {"gerado_em": datetime.now().isoformat(timespec="seconds"), "linhas_limpas": 0,
             "dias_quentes_por_regiao": {}, "crescimento_por_decada": [],
             "maior_crescimento": None, "precipitacao_media_por_regiao": {}},
            ensure_ascii=False, indent=2), encoding="utf-8")
        return vazio

    df = _prepara(pd.DataFrame(aprovadas))

    # analise.csv: base limpa ordenada.
    analise = df[["cidade", "uf", "regiao", "data", "tmax_c", "precip_mm"]].sort_values(["cidade", "data"])
    analise.to_csv(base / "analise.csv", index=False)

    # mensal.csv: agregado cidade/mês.
    mensal = df.copy()
    mensal["mes"] = mensal["data"].dt.month
    mensal = (
        mensal.groupby(["cidade", "uf", "regiao", "ano", "mes"], as_index=False)
        .agg(tmax_media=("tmax_c", "mean"), dias_gt35=("dia_quente", "sum"),
             precip_sum=("precip_mm", "sum"), n_dias=("data", "count"))
    )
    mensal["tmax_media"] = mensal["tmax_media"].round(2)
    mensal.to_csv(base / "mensal.csv", index=False)

    # regional.csv: agregado região/ano.
    regional = (
        df.groupby(["regiao", "ano"], as_index=False)
        .agg(dias_quentes=("dia_quente", "sum"), precip_media=("precip_mm", "mean"),
             n_cidades=("cidade", "nunique"))
    )
    regional["precip_media"] = regional["precip_media"].round(2)
    regional.to_csv(base / "regional.csv", index=False)

    indicadores = _indicadores(df, base)
    (base / "indicadores.json").write_text(json.dumps(indicadores, ensure_ascii=False, indent=2), encoding="utf-8")
    return df


def _crescimento_por_decada(df):
    """Por região: dias quentes por década, delta em dias e em % vs década anterior."""
    por = df.groupby(["regiao", "decada"], as_index=False)["dia_quente"].sum().sort_values(["regiao", "decada"])
    linhas = []
    for regiao, sub in por.groupby("regiao", sort=True):
        anterior = None
        for r in sub.itertuples():
            dias = int(r.dia_quente)
            delta = dias - anterior if anterior is not None else None
            pct = round(delta / anterior * 100.0, 1) if (anterior not in (None, 0) and delta is not None) else None
            linhas.append({"regiao": regiao, "decada": int(r.decada), "dias_quentes": dias,
                           "delta_dias": delta, "delta_pct": pct})
            anterior = dias
    return linhas


def _por_decada(cres):
    """Converte a lista de crescimento em {regiao: {decada: dias_quentes}}."""
    por_decada = {}
    for entrada in cres:
        por_decada.setdefault(entrada["regiao"], {})[str(entrada["decada"])] = entrada["dias_quentes"]
    return por_decada


def _indicadores(df, base):
    rel_path = base / "relatorio_limpeza.json"
    rejeitos = json.loads(rel_path.read_text(encoding="utf-8")) if rel_path.exists() else {}
    dias_por_regiao = {k: int(v) for k, v in df.groupby("regiao")["dia_quente"].sum().items()}
    cres = _crescimento_por_decada(df)
    com_delta = [l for l in cres if l["delta_dias"] is not None]
    maior = max(com_delta, key=lambda l: l["delta_dias"]) if com_delta else None
    precip = {k: round(v, 2) for k, v in df.groupby("regiao")["precip_mm"].mean().items()}
    return {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "periodo": {"inicio": df["data"].min().date().isoformat(), "fim": df["data"].max().date().isoformat()},
        "linhas_limpas": int(len(df)),
        "cidades": int(df["cidade"].nunique()),
        "dias_quentes_por_regiao": dias_por_regiao,
        "dias_quentes_por_decada": _por_decada(cres),
        "crescimento_por_decada": cres,
        "maior_crescimento": maior,
        "precipitacao_media_por_regiao": precip,
        "rejeitos": rejeitos,
    }


if __name__ == "__main__":
    # Roda a camada de análise sobre a limpeza já executada.
    from limpeza import carregar_linhas, limpar

    aprovadas, _, relatorio = limpar(carregar_linhas())
    df = construir(aprovadas)
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))
