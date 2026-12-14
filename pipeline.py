"""CLI do pipeline: python -m pipeline --construir

Executa a esteira completa — coletar -> limpar -> tabular — e imprime o relatório.
"""

import argparse
import json
import sys

from coletor import coletar
from limpeza import REJEITOS_CSV, RELATORIO_JSON, carregar_linhas, limpar
from tabela import construir


def construir_pipeline(force=False):
    """Roda a esteira completa e retorna (resumo_coleta, relatorio_limpeza, indicadores)."""
    resumo = coletar(force=force)
    print("[coletor] " + json.dumps(resumo, ensure_ascii=False))
    linhas = carregar_linhas()
    aprovadas, rejeitos, relatorio = limpar(linhas, rejeitos_csv=REJEITOS_CSV, relatorio_json=RELATORIO_JSON)
    df = construir(aprovadas)
    # Lê os indicadores gerados pelo tabela.py para o print final.
    from pathlib import Path

    ind_path = Path(__file__).resolve().parent / "data" / "indicadores.json"
    indicadores = json.loads(ind_path.read_text(encoding="utf-8")) if ind_path.exists() else {}
    print("[relatorio_limpeza] " + json.dumps(relatorio, ensure_ascii=False, indent=2))
    print("[indicadores] dias_quentes_por_regiao: " + json.dumps(
        indicadores.get("dias_quentes_por_regiao", {}), ensure_ascii=False))
    print("[indicadores] maior_crescimento: " + json.dumps(
        indicadores.get("maior_crescimento"), ensure_ascii=False))
    return resumo, relatorio, indicadores


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="pipeline",
        description="Pipeline de dados públicos de clima do Brasil (Open-Meteo Archive API).")
    parser.add_argument("--construir", action="store_true",
                        help="Roda coletor -> limpeza -> tabela e imprime o relatório.")
    parser.add_argument("--forcar", action="store_true",
                        help="Ignora o cache do coletor e volta a baixar tudo (respeita os limites de frequência).")
    args = parser.parse_args(argv)
    if args.construir:
        construir_pipeline(force=args.forcar)
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
