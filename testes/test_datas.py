"""Testes de parsing de datas heterogêneas: ISO aceito, DD/MM/AAAA corrigido, inválidas rejeitadas."""

from datetime import date

from limpeza import parse_data


def test_iso_aceito_sem_correcao():
    d, corrigido = parse_data("2024-02-29")
    assert d == date(2024, 2, 29)
    assert corrigido is False


def test_barras_corrigido_para_iso():
    d, corrigido = parse_data("15/01/2024")
    assert d == date(2024, 1, 15)
    assert corrigido is True  # formato heterogêneo corrigido


def test_formatos_invalidos_rejeitados():
    assert parse_data("2024-13-01") is None  # mês inválido
    assert parse_data("31/02/2024") is None  # dia inválido
    assert parse_data("2024-02-30") is None  # dia inválido
    assert parse_data("abc") is None
    assert parse_data("") is None
    assert parse_data(None) is None
    assert parse_data("2024/01/15") is None  # não é ISO nem DD/MM/AAAA
