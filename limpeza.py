"""Limpeza e regras de rejeição do pipeline de clima.

Lê os JSON crus de `data/raw/`, converte em linhas (cidade, uf, regiao, data, tmax_c,
precip_mm) e APLICA regras de rejeição com contagem e motivo:
- data inválida / formato heterogêneo: aceita ISO (AAAA-MM-DD) e DD/MM/AAAA
  (corrige quando possível; rejeita quando não);
- campos vazios/null;
- tmax fora de [-40, 55];
- precip < 0 ou > 400 mm;
- cidade/coordenadas desconhecidas (fora do registro cidades.py);
- duplicatas por (cidade, data): mantém a primeira.

Todas as linhas rejeitadas vão para `data/rejeitos.csv` com o motivo; as contagens
por motivo e o total lido/aproveitado vão para `data/relatorio_limpeza.json`.
"""

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from cidades import cidade_por_coordenadas, cidade_por_nome

BASE = Path(__file__).resolve().parent
RAW_DIR = BASE / "data" / "raw"
REJEITOS_CSV = BASE / "data" / "rejeitos.csv"
RELATORIO_JSON = BASE / "data" / "relatorio_limpeza.json"

# Limites físicos plausíveis para série diária de temperatura máxima e precipitação no Brasil.
TMAX_MIN, TMAX_MAX = -40.0, 55.0
PRECIP_MIN, PRECIP_MAX = 0.0, 400.0

# Códigos de motivo de rejeição (estáveis para contagem e para o painel).
M_DATA_INVALIDA = "data_invalida"
M_CAMPO_VAZIO = "campo_vazio"
M_TMAX_FORA = "tmax_fora_range"
M_PRECIP_FORA = "precip_fora_range"
M_CIDADE_DESCONHECIDA = "cidade_desconhecida"
M_DUPLICATA = "duplicata"

COLUNAS_REJEITO = ["arquivo", "cidade", "uf", "regiao", "data_original", "tmax_c", "precip_mm", "motivo"]


def parse_data(valor):
    """Converte texto de data heterogêneo em date.

    Aceita ISO (AAAA-MM-DD) e DD/MM/AAAA. Retorna (date, corrigido) — corrigido=True
    quando o formato foi heterogêneo e precisou de normalização — ou None quando
    não é possível corrigir.
    """
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    for fmt, corrigido in (("%Y-%m-%d", False), ("%d/%m/%Y", True)):
        try:
            return datetime.strptime(texto, fmt).date(), corrigido
        except ValueError:
            continue
    return None


def parse_numero(valor):
    """Converte campo numérico em float. Retorna None para vazio/null/não-numérico/NaN."""
    if valor is None:
        return None
    if isinstance(valor, str):
        texto = valor.strip()
        if texto == "" or texto.lower() in ("null", "none", "nan"):
            return None
        try:
            numero = float(texto.replace(",", "."))
        except ValueError:
            return None
    else:
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            return None
    if numero != numero:  # NaN: NaN != NaN
        return None
    return numero


def carregar_linhas(raw_dir=None):
    """Lê todos os JSON crus e devolve uma lista de linhas brutas (uma por dia)."""
    base = Path(raw_dir) if raw_dir else RAW_DIR
    linhas = []
    for arq in sorted(base.glob("*.json")):
        doc = json.loads(arq.read_text(encoding="utf-8"))
        daily = doc.get("resposta", {}).get("daily", {})
        tempos = daily.get("time", [])
        tmax = daily.get("temperature_2m_max", [])
        precip = daily.get("precipitation_sum", [])
        for i, t in enumerate(tempos):
            linhas.append({
                "arquivo": arq.name,
                "cidade": doc.get("cidade"),
                "lat": doc.get("lat"),
                "lon": doc.get("lon"),
                "data_original": t,
                "tmax_c": tmax[i] if i < len(tmax) else None,
                "precip_mm": precip[i] if i < len(precip) else None,
            })
    return linhas


def limpar(linhas, rejeitos_csv=None, relatorio_json=None):
    """Aplica todas as regras de rejeição e devolve (aprovadas, rejeitos, relatorio).

    Se `rejeitos_csv`/`relatorio_json` forem Path, grava os artefatos.
    """
    aprovadas = []
    rejeitos = []
    vistos = set()  # (cidade, data) para dedupe — primeira ocorrência fica
    datas_corrigidas = 0

    for linha in linhas:
        motivo = None

        # 1) cidade/coordenadas desconhecidas
        cidade = cidade_por_nome(linha.get("cidade"))
        if cidade is None:
            cidade = cidade_por_coordenadas(linha.get("lat"), linha.get("lon"))
        if cidade is None:
            motivo = M_CIDADE_DESCONHECIDA

        # 2) data inválida / formato heterogêneo
        d = None
        if motivo is None:
            d = parse_data(linha.get("data_original"))
            if d is None:
                motivo = M_DATA_INVALIDA

        # 3) campos vazios/null
        tmax = parse_numero(linha.get("tmax_c"))
        precip = parse_numero(linha.get("precip_mm"))
        if motivo is None:
            if tmax is None or precip is None:
                motivo = M_CAMPO_VAZIO

        # 4) limites de tmax e precip
        if motivo is None:
            if tmax < TMAX_MIN or tmax > TMAX_MAX:
                motivo = M_TMAX_FORA
            elif precip < PRECIP_MIN or precip > PRECIP_MAX:
                motivo = M_PRECIP_FORA

        # 5) duplicatas por (cidade, data): mantém a primeira
        if motivo is None:
            chave = (cidade["nome"], d[0])
            if chave in vistos:
                motivo = M_DUPLICATA

        if motivo is not None:
            rejeitos.append({
                "arquivo": linha.get("arquivo"),
                "cidade": linha.get("cidade"),
                "uf": cidade["uf"] if cidade else None,
                "regiao": cidade["regiao"] if cidade else None,
                "data_original": linha.get("data_original"),
                "tmax_c": linha.get("tmax_c"),
                "precip_mm": linha.get("precip_mm"),
                "motivo": motivo,
            })
            continue

        vistos.add((cidade["nome"], d[0]))
        if d[1]:  # data vinha em formato heterogêneo e foi corrigida
            datas_corrigidas += 1
        aprovadas.append({
            "cidade": cidade["nome"],
            "uf": cidade["uf"],
            "regiao": cidade["regiao"],
            "data": d[0],
            "tmax_c": tmax,
            "precip_mm": precip,
        })

    total_lido = len(linhas)
    por_motivo = Counter(r["motivo"] for r in rejeitos)
    relatorio = {
        "total_lido": total_lido,
        "aprovadas": len(aprovadas),
        "rejeitadas": len(rejeitos),
        "por_motivo": dict(por_motivo),
        "datas_corrigidas_formato_heterogeneo": datas_corrigidas,
        "regras": {
            "tmax_range": [TMAX_MIN, TMAX_MAX],
            "precip_range": [PRECIP_MIN, PRECIP_MAX],
            "dedupe": "por (cidade, data), mantendo a primeira",
            "data": ["ISO AAAA-MM-DD aceita", "DD/MM/AAAA corrigida", "demais rejeitadas"],
        },
    }

    if rejeitos_csv:
        destino = Path(rejeitos_csv)
        destino.parent.mkdir(parents=True, exist_ok=True)
        # CSV real com cabeçalho, uma linha por rejeito, com o motivo.
        with open(destino, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUNAS_REJEITO)
            w.writeheader()
            w.writerows(rejeitos)
    if relatorio_json:
        destino = Path(relatorio_json)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")

    return aprovadas, rejeitos, relatorio


if __name__ == "__main__":
    aprovadas, rejeitos, relatorio = limpar(
        carregar_linhas(),
        rejeitos_csv=REJEITOS_CSV,
        relatorio_json=RELATORIO_JSON,
    )
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))
