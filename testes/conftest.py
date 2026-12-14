"""Testes do pipeline de clima. Conftest adiciona a raiz do projeto ao sys.path,
para que os módulos coletor/limpeza/tabela sejam importáveis dentro de testes/."""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
