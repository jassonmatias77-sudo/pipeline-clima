"""Testes das regras de rejeição da limpeza: campos vazios, limites, dedupe e contagem coerente."""

import csv
import json
from collections import Counter

from limpeza import (
    M_CAMPO_VAZIO,
    M_CIDADE_DESCONHECIDA,
    M_DATA_INVALIDA,
    M_DUPLICATA,
    M_PRECIP_FORA,
    M_TMAX_FORA,
    limpar,
)


def linha(cidade="São Paulo", data="2024-01-10", tmax=30.0, precip=10.0,
          lat=-23.550, lon=-46.633, arquivo="sao_paulo.json"):
    return {
        "arquivo": arquivo,
        "cidade": cidade,
        "lat": lat,
        "lon": lon,
        "data_original": data,
        "tmax_c": tmax,
        "precip_mm": precip,
    }


def test_rejeita_campos_vazios():
    linhas = [linha(tmax=None), linha(precip=""), linha(tmax="  "), linha(precip=None)]
    aprovadas, rejeitos, rel = limpar(linhas)
    assert aprovadas == []
    assert all(r["motivo"] == M_CAMPO_VAZIO for r in rejeitos)
    assert rel["por_motivo"][M_CAMPO_VAZIO] == 4


def test_limites_de_tmax():
    # Datas distintas para não acionar o dedupe; só as regras de limite em jogo.
    linhas = [
        linha(data="2024-01-01", tmax=60.0),
        linha(data="2024-01-02", tmax=-45.0),
        linha(data="2024-01-03", tmax=55.0),
        linha(data="2024-01-04", tmax=-40.0),
    ]
    aprovadas, rejeitos, rel = limpar(linhas)
    # 55 e -40 estão no limite (fechado) -> aprovadas; 60 e -45 rejeitadas.
    assert len(aprovadas) == 2
    assert all(r["motivo"] == M_TMAX_FORA for r in rejeitos)
    assert rel["por_motivo"][M_TMAX_FORA] == 2


def test_limites_de_precipitacao():
    linhas = [
        linha(data="2024-01-01", precip=-0.5),
        linha(data="2024-01-02", precip=401.0),
        linha(data="2024-01-03", precip=0.0),
        linha(data="2024-01-04", precip=400.0),
    ]
    aprovadas, rejeitos, rel = limpar(linhas)
    assert len(aprovadas) == 2  # 0 e 400 são limites fechados
    assert all(r["motivo"] == M_PRECIP_FORA for r in rejeitos)
    assert rel["por_motivo"][M_PRECIP_FORA] == 2


def test_dedupe_mantem_primeira():
    linhas = [linha(data="2024-01-10", tmax=30.0), linha(data="2024-01-10", tmax=32.0)]
    aprovadas, rejeitos, rel = limpar(linhas)
    assert len(aprovadas) == 1
    assert aprovadas[0]["tmax_c"] == 30.0  # a primeira fica
    assert rejeitos[0]["motivo"] == M_DUPLICATA


def test_cidade_desconhecida():
    linhas = [linha(cidade="Atlântida", lat=99.0, lon=99.0, arquivo="atlantida.json")]
    aprovadas, rejeitos, rel = limpar(linhas)
    assert aprovadas == []
    assert rejeitos[0]["motivo"] == M_CIDADE_DESCONHECIDA


def test_data_invalida_rejeitada_barras_validas_corrigidas():
    linhas = [linha(data="31/02/2024"), linha(data="10/01/2024", arquivo="s.csv")]
    aprovadas, rejeitos, rel = limpar(linhas)
    assert rel["por_motivo"].get(M_DATA_INVALIDA) == 1
    assert len(aprovadas) == 1
    assert rel["datas_corrigidas_formato_heterogeneo"] == 1
    assert aprovadas[0]["data"].isoformat() == "2024-01-10"


def test_contagem_coerente_com_rejeitos_csv(tmp_path):
    """total_lido == aprovadas + rejeitadas, e a soma por motivo bate com o CSV escrito."""
    linhas = [
        linha(),                                   # aprovada
        linha(data="2024-01-11", tmax=None),      # campo vazio
        linha(data="2024-01-12", tmax=60),        # tmax fora
        linha(data="2024-01-13", precip=401),      # precip fora
        linha(data="2024-01-10"),                  # duplicata de (São Paulo, 2024-01-10)
        linha(data="batman", arquivo="b.json"),    # data inválida
        linha(cidade="Nada", lat=123, lon=123, data="2024-02-01", arquivo="n.json"),  # cidade desconhecida
    ]
    rej = tmp_path / "rejeitos.csv"
    rel_p = tmp_path / "relatorio.json"
    aprovadas, rejeitos, rel = limpar(linhas, rejeitos_csv=rej, relatorio_json=rel_p)

    assert rel["total_lido"] == len(linhas)
    assert rel["total_lido"] == rel["aprovadas"] + rel["rejeitadas"]
    assert sum(rel["por_motivo"].values()) == rel["rejeitadas"]

    # Coerência com o CSV: contagem por motivo no CSV == contagem no relatório.
    with open(rej, "r", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == rel["rejeitadas"]
    assert Counter(r["motivo"] for r in csv_rows) == Counter(rel["por_motivo"])
    assert json.loads(rel_p.read_text(encoding="utf-8")) == rel
