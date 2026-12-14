"""Coletor de séries diárias da Open-Meteo Archive API.

Baixa temperature_2m_max e precipitation_sum por dia para cada cidade de `cidades.py`
e salva o JSON cru em `data/raw/<cidade>.json`.

Regras de engenharia implementadas aqui:
- timeout por pedido, retry com backoff exponencial (máx. 3 tentativas);
- limite de frequência: pausa >= 1.0 s entre pedidos e teto de pedidos por rodada;
- cache idempotente: rodar de novo NÃO volta a baixar o que já existe (consulta
  repetida não fere os termos da fonte);
- header User-Agent com atribuição à fonte (termos exigem atribuição);
- log de cada pedido em `data/logs/coletor.jsonl` com ts/status/tentativas;
- degradação clara: se a fonte estiver fora do ar, usa o cache, marca
  "fonte_indisponivel" no resultado e não explode.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from cidades import CIDADES, arquivo_cidade

BASE = Path(__file__).resolve().parent
RAW_DIR = BASE / "data" / "raw"
LOG_DIR = BASE / "data" / "logs"
ARQUIVO_LOG = LOG_DIR / "coletor.jsonl"

# Janela da série e variáveis pedidas.
START = "2000-01-01"
END = "2025-12-31"
TIMEZONE = "America/Sao_Paulo"
VARIAVEIS = "temperature_2m_max,precipitation_sum"

# Fonte aberta, sem chave. Os termos (https://open-meteo.com/en/terms) exigem atribuição.
URL = "https://archive-api.open-meteo.com/v1/archive"
USER_AGENT = (
    "JASPEM-portfolio-clima/1.0 (projeto de portfólio de engenharia de dados; "
    "dados de Open-Meteo, https://open-meteo.com/)"
)

PAUSA_SEG = 2.0          # limite de frequência entre pedidos (>= 1.0 s exigido; a fonte dá 429 em rajadas)
MAX_PEDIDOS_RODADA = 50  # teto de pedidos por rodada
MAX_TENTATIVAS = 3       # tentativas com backoff exponencial
TIMEOUT = (15, 45)       # (conexão, leitura) em segundos


def _log(evento, **campos):
    """Registra um evento em data/logs/coletor.jsonl (uma linha JSON por pedido)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    registro = {"ts": datetime.now(timezone.utc).isoformat(), "evento": evento, **campos}
    with open(ARQUIVO_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def cache_valido(cidade):
    """Retorna o Path do cache se existe e tem estrutura de série diária; senão None."""
    arq = RAW_DIR / arquivo_cidade(cidade)
    if not arq.exists():
        return None
    try:
        doc = json.loads(arq.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if doc.get("resposta", {}).get("daily", {}).get("time"):
        return arq
    return None


def _pedir_api(cidade):
    """Um pedido à API com backoff exponencial. Retorna (doc, tentativas); doc None se falhou."""
    params = {
        "latitude": cidade["lat"],
        "longitude": cidade["lon"],
        "start_date": START,
        "end_date": END,
        "daily": VARIAVEIS,
        "timezone": TIMEZONE,
    }
    headers = {"User-Agent": USER_AGENT}
    ultima_erro = None
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            resp = requests.get(URL, params=params, headers=headers, timeout=TIMEOUT)
            resp.raise_for_status()
            doc = resp.json()
            if not doc.get("daily", {}).get("time"):
                raise ValueError("resposta sem série diária")
            _log("pedido", cidade=cidade["nome"], status=resp.status_code, tentativas=tentativa)
            return doc, tentativa
        except Exception as exc:  # rede, HTTP, JSON — todas as falhas de pedido são rejeitadas
            ultima_erro = str(exc)[:200]
            _log("pedido_falhou", cidade=cidade["nome"], tentativa=tentativa, erro=ultima_erro)
            if tentativa < MAX_TENTATIVAS:
                # 429 = rate limit da fonte: espera longa; demais erros: backoff exponencial clássico.
                eh_429 = isinstance(exc, requests.HTTPError) and getattr(exc.response, "status_code", 0) == 429
                tempo = 10 * tentativa if eh_429 else 2 ** (tentativa - 1)
                time.sleep(tempo)
    return None, MAX_TENTATIVAS


def coletar(force=False, limite=MAX_PEDIDOS_RODADA):
    """Roda a rodada de coleta com cache idempotente e limite de frequência.

    Retorna o resumo: pedidos feitos, novos, cache, lista de cidades sem dados e
    flag `fonte_indisponivel` quando a fonte falhou (degradação, não exceção).
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    resumo = {
        "pedidos": 0,
        "novos": 0,
        "cache": 0,
        "fonte_indisponivel": False,
        "sem_dados": [],
        "limites": {"pausa_seg": PAUSA_SEG, "max_pedidos_por_rodada": limite, "tentativas_max": MAX_TENTATIVAS},
    }
    for cidade in CIDADES:
        arq = cache_valido(cidade)
        if arq is not None and not force:
            resumo["cache"] += 1
            _log("cache_usado", cidade=cidade["nome"], arquivo=arq.name)
            continue
        if resumo["pedidos"] >= limite:
            resumo["limite_atingido"] = True
            _log("limite_atingido", rodada_pedidos=resumo["pedidos"])
            break
        doc, tentativas = _pedir_api(cidade)
        resumo["pedidos"] += 1
        if doc is None:
            resumo["fonte_indisponivel"] = True
            resumo["sem_dados"].append(cidade["nome"])
        else:
            documento = {
                "cidade": cidade["nome"],
                "uf": cidade["uf"],
                "regiao": cidade["regiao"],
                "lat": cidade["lat"],
                "lon": cidade["lon"],
                "coletado_em": datetime.now(timezone.utc).isoformat(),
                "fonte": {
                    "nome": "Open-Meteo Archive API",
                    "url": URL,
                    "atribuicao": "Dados de Open-Meteo, https://open-meteo.com/",
                },
                "resposta": doc,
            }
            destino = RAW_DIR / arquivo_cidade(cidade)
            destino.write_text(json.dumps(documento, ensure_ascii=False), encoding="utf-8")
            resumo["novos"] += 1
            _log("salvo", cidade=cidade["nome"], arquivo=destino.name, dias=len(doc["daily"]["time"]))
        # limite de frequência: pausa entre pedidos de rede
        time.sleep(PAUSA_SEG)
    _log("rodada", **{k: v for k, v in resumo.items() if k != "limites"})
    return resumo


if __name__ == "__main__":
    print(json.dumps(coletar(), ensure_ascii=False, indent=2))
