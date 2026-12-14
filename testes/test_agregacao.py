"""Testes de agregação (tabela.py) sobre fixtures pequenas, sem rede e sem downloads."""

import json

import pandas as pd

from tabela import construir


def aprovada(cidade, uf, regiao, data, tmax, precip):
    """Linha no formato aprovado pela limpeza: dict com data em date."""
    from datetime import date

    y, m, d = map(int, data.split("-"))
    return {"cidade": cidade, "uf": uf, "regiao": regiao, "data": date(y, m, d),
            "tmax_c": tmax, "precip_mm": precip}


def test_agregacao_mensal_correta(tmp_path):
    linhas = [
        aprovada("São Paulo", "SP", "Sudeste", "2024-01-01", 36.0, 0.0),   # dia quente
        aprovada("São Paulo", "SP", "Sudeste", "2024-01-02", 30.0, 10.0),
        aprovada("Campinas", "SP", "Sudeste", "2024-01-01", 37.0, 5.0),    # dia quente
    ]
    df = construir(linhas, data_dir=tmp_path)

    mensal = pd.read_csv(tmp_path / "mensal.csv")
    sp = mensal[(mensal.cidade == "São Paulo") & (mensal.mes == 1)].iloc[0]
    assert sp["tmax_media"] == 33.0
    assert sp["dias_gt35"] == 1
    assert sp["precip_sum"] == 10.0
    assert sp["n_dias"] == 2

    cp = mensal[(mensal.cidade == "Campinas") & (mensal.mes == 1)].iloc[0]
    assert cp["tmax_media"] == 37.0
    assert cp["dias_gt35"] == 1
    assert cp["precip_sum"] == 5.0

    regional = pd.read_csv(tmp_path / "regional.csv")
    se = regional[(regional.regiao == "Sudeste") & (regional.ano == 2024)].iloc[0]
    assert se["dias_quentes"] == 2
    assert se["precip_media"] == 5.0  # (0 + 10 + 5) / 3
    assert se["n_cidades"] == 2

    ind = json.loads((tmp_path / "indicadores.json").read_text(encoding="utf-8"))
    assert ind["dias_quentes_por_regiao"]["Sudeste"] == 2
    assert ind["linhas_limpas"] == 3


def test_analise_contem_todas_as_linhas(tmp_path):
    linhas = [
        aprovada("Curitiba", "PR", "Sul", "2020-06-01", 25.0, 50.0),
        aprovada("Curitiba", "PR", "Sul", "2020-06-02", 35.5, 0.0),
    ]
    construir(linhas, data_dir=tmp_path)
    analise = pd.read_csv(tmp_path / "analise.csv", parse_dates=["data"])
    assert len(analise) == 2
    # Curitiba 2020-06-02 (35.5 °C) é o único dia quente.
    assert (analise["tmax_c"] > 35).sum() == 1


def test_base_vazia_nao_crasha(tmp_path):
    df = construir([], data_dir=tmp_path)
    assert len(df) == 0
    ind = json.loads((tmp_path / "indicadores.json").read_text(encoding="utf-8"))
    assert ind["linhas_limpas"] == 0
    assert ind["dias_quentes_por_regiao"] == {}
