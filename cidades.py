"""Registro explícito de cidades brasileiras: cidade -> UF -> região, com coordenadas reais.

Este módulo é a fonte única de verdade do pipeline: nomes, UFs, regiões,
coordenadas (centro urbano, graus decimais) e nomes de arquivo do cache.
As coordenadas foram verificadas em fontes públicas de geografia.
"""

import re

REGIOES = ("Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul")

# 30 cidades: as 26 capitais (uma por estado, incluindo DF) + 4 grandes cidades do interior.
CIDADES = [
    {"nome": "Rio Branco", "uf": "AC", "regiao": "Norte", "lat": -9.975, "lon": -168.750},
    {"nome": "Manaus", "uf": "AM", "regiao": "Norte", "lat": -3.119, "lon": -60.009},
    {"nome": "Macapá", "uf": "AP", "regiao": "Norte", "lat": 0.039, "lon": -51.066},
    {"nome": "Belém", "uf": "PA", "regiao": "Norte", "lat": -1.455, "lon": -48.492},
    {"nome": "Porto Velho", "uf": "RO", "regiao": "Norte", "lat": -8.761, "lon": -63.899},
    {"nome": "Boa Vista", "uf": "RR", "regiao": "Norte", "lat": 2.827, "lon": -60.700},
    {"nome": "Maceió", "uf": "AL", "regiao": "Nordeste", "lat": -9.666, "lon": -36.650},
    {"nome": "Salvador", "uf": "BA", "regiao": "Nordeste", "lat": -12.978, "lon": -38.507},
    {"nome": "Fortaleza", "uf": "CE", "regiao": "Nordeste", "lat": -3.717, "lon": -38.543},
    {"nome": "São Luís", "uf": "MA", "regiao": "Nordeste", "lat": -2.524, "lon": -44.288},
    {"nome": "João Pessoa", "uf": "PB", "regiao": "Nordeste", "lat": -7.116, "lon": -34.854},
    {"nome": "Recife", "uf": "PE", "regiao": "Nordeste", "lat": -8.052, "lon": -34.881},
    {"nome": "Teresina", "uf": "PI", "regiao": "Nordeste", "lat": -5.095, "lon": -42.801},
    {"nome": "Natal", "uf": "RN", "regiao": "Nordeste", "lat": -5.795, "lon": -35.208},
    {"nome": "Aracaju", "uf": "SE", "regiao": "Nordeste", "lat": -10.911, "lon": -37.142},
    {"nome": "Brasília", "uf": "DF", "regiao": "Centro-Oeste", "lat": -15.793, "lon": -47.882},
    {"nome": "Goiânia", "uf": "GO", "regiao": "Centro-Oeste", "lat": -16.687, "lon": -49.267},
    {"nome": "Campo Grande", "uf": "MS", "regiao": "Centro-Oeste", "lat": -20.443, "lon": -54.536},
    {"nome": "Cuiabá", "uf": "MT", "regiao": "Centro-Oeste", "lat": -15.600, "lon": -56.095},
    {"nome": "Sinop", "uf": "MT", "regiao": "Centro-Oeste", "lat": -11.780, "lon": -55.154},
    {"nome": "Vitória", "uf": "ES", "regiao": "Sudeste", "lat": -20.324, "lon": -40.342},
    {"nome": "Belo Horizonte", "uf": "MG", "regiao": "Sudeste", "lat": -19.916, "lon": -43.941},
    {"nome": "Uberlândia", "uf": "MG", "regiao": "Sudeste", "lat": -18.919, "lon": -48.276},
    {"nome": "Rio de Janeiro", "uf": "RJ", "regiao": "Sudeste", "lat": -22.906, "lon": -43.176},
    {"nome": "São Paulo", "uf": "SP", "regiao": "Sudeste", "lat": -23.550, "lon": -46.633},
    {"nome": "Campinas", "uf": "SP", "regiao": "Sudeste", "lat": -22.906, "lon": -47.070},
    {"nome": "Curitiba", "uf": "PR", "regiao": "Sul", "lat": -25.431, "lon": -49.268},
    {"nome": "Londrina", "uf": "PR", "regiao": "Sul", "lat": -23.304, "lon": -51.614},
    {"nome": "Florianópolis", "uf": "SC", "regiao": "Sul", "lat": -27.594, "lon": -48.548},
    {"nome": "Porto Alegre", "uf": "RS", "regiao": "Sul", "lat": -30.034, "lon": -51.218},
]

# Índice por nome exato para lookup O(1) na limpeza.
_POR_NOME = {c["nome"]: c for c in CIDADES}

# Tolerância de coordenadas para recuperar cidade de um JSON cru cujo nome não bate
# com o registro (ex.: cache antigo com grafia divergente).
_TOL_COORD = 0.05


def cidade_por_nome(nome):
    """Retorna o registro da cidade pelo nome exato, ou None se desconhecida."""
    return _POR_NOME.get(nome)


def cidade_por_coordenadas(lat, lon, tol=_TOL_COORD):
    """Recupera a cidade mais próxima das coordenadas, dentro da tolerância."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    for c in CIDADES:
        if abs(c["lat"] - la) <= tol and abs(c["lon"] - lo) <= tol:
            return c
    return None


def slug(nome):
    """Nome de arquivo estável, sem acentos e espaços: 'São Paulo' -> 'sao_paulo'."""
    t = nome.lower()
    t = re.sub(r"[áàâã]", "a", t)
    t = re.sub(r"[éèê]", "e", t)
    t = re.sub(r"[íì]", "i", t)
    t = re.sub(r"[óòô]", "o", t)
    t = re.sub(r"[úù]", "u", t)
    t = t.replace("ç", "c")
    t = re.sub(r"[^a-z0-9]+", "_", t)
    return t.strip("_")


def arquivo_cidade(cidade):
    """Nome do arquivo JSON cru do cache para esta cidade."""
    return f"{slug(cidade['nome'])}.json"
