"""Testes do caso "fonte fora do ar" com o coletor mockado — nenhuma rede é usada.

Coberto: degradação com cache, marcação de fonte_indisponivel, lista sem_dados,
log de tentativas por cidade e o limite de pedidos por rodada.
"""

import json

import coletor
from cidades import arquivo_cidade


def _setup(tmp_path, monkeypatch):
    """Aponta o coletor para dirs em tmp_path e anula pausas/backs (testes sem tempo de espera)."""
    raw = tmp_path / "raw"
    logs = tmp_path / "logs"
    raw.mkdir()
    logs.mkdir()
    monkeypatch.setattr(coletor, "RAW_DIR", raw)
    monkeypatch.setattr(coletor, "LOG_DIR", logs)
    monkeypatch.setattr(coletor, "ARQUIVO_LOG", logs / "coletor.jsonl")
    monkeypatch.setattr(coletor, "PAUSA_SEG", 0.0)
    monkeypatch.setattr(coletor.time, "sleep", lambda s: None)


def _sem_rede(monkeypatch):
    """requests.get passa a levantar ConnectionError: a fonte está fora do ar."""

    def falha(*a, **k):
        raise ConnectionError("fonte fora do ar (mock)")

    monkeypatch.setattr(coletor.requests, "get", falha)


def _escreve_cache(raw, cidade, dias=("2024-01-01", "2024-01-02")):
    doc = {
        "cidade": cidade["nome"],
        "uf": cidade["uf"],
        "regiao": cidade["regiao"],
        "lat": cidade["lat"],
        "lon": cidade["lon"],
        "resposta": {"daily": {
            "time": list(dias),
            "temperature_2m_max": [30.0, 36.0][:len(dias)],
            "precipitation_sum": [0.0, 12.0][:len(dias)],
        }},
    }
    (raw / arquivo_cidade(cidade)).write_text(json.dumps(doc), encoding="utf-8")


def _ler_log(tmp_path):
    linhas = (tmp_path / "logs" / "coletor.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(linha) for linha in linhas]


def test_cache_usado_quando_fora_do_ar(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    _sem_rede(monkeypatch)
    cidade = coletor.CIDADES[0]
    _escreve_cache(tmp_path / "raw", cidade)

    resumo = coletor.coletar()
    assert resumo["fonte_indisponivel"] is True
    assert resumo["cache"] == 1
    assert cidade["nome"] not in resumo["sem_dados"]

    # O cache não foi sobrescrito nem corrompido pela rodada falha.
    doc = json.loads((tmp_path / "raw" / arquivo_cidade(cidade)).read_text(encoding="utf-8"))
    assert doc["resposta"]["daily"]["time"] == ["2024-01-01", "2024-01-02"]


def test_sem_cache_marca_sem_dados_e_registra_tentativas(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    _sem_rede(monkeypatch)

    resumo = coletor.coletar()
    assert resumo["fonte_indisponivel"] is True
    assert resumo["novos"] == 0
    assert len(resumo["sem_dados"]) == len(coletor.CIDADES)

    # Log: cada cidade teve exatamente as 3 tentativas registradas, com ts.
    log = _ler_log(tmp_path)
    falhas = [e for e in log if e["evento"] == "pedido_falhou"]
    assert len(falhas) == 3 * len(coletor.CIDADES)
    for cidade in coletor.CIDADES:
        tentativas = sorted(e["tentativa"] for e in falhas if e["cidade"] == cidade["nome"])
        assert tentativas == [1, 2, 3]
        assert all("ts" in e for e in falhas if e["cidade"] == cidade["nome"])


def test_limite_de_pedidos_por_rodada(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    _sem_rede(monkeypatch)

    resumo = coletor.coletar(limite=2)
    assert resumo["pedidos"] == 2
    assert resumo.get("limite_atingido") is True
    assert len(resumo["sem_dados"]) == 2
