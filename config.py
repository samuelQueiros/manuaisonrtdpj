"""Caminhos e configurações. Dados e chave ficam fora do OneDrive."""
import json
import os
from pathlib import Path

PASTA_APP = Path(__file__).resolve().parent
PASTA_MODELO = PASTA_APP / "modelo"
PASTA_DADOS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "GeradorManuais"
PASTA_PROJETOS = PASTA_DADOS / "projetos"
ARQUIVO_ENV = PASTA_DADOS / ".env"

ENV_EXEMPLO = """# Chave criada em console.anthropic.com (conta da empresa)
ANTHROPIC_API_KEY=
# claude-opus-5-5 (padrao) ou claude-sonnet-5-5 (mais barato)
MODELO_IA=claude-opus-5-5
# low, medium, high
ESFORCO=high
"""


def ler_env():
    PASTA_PROJETOS.mkdir(parents=True, exist_ok=True)
    if not ARQUIVO_ENV.exists():
        ARQUIVO_ENV.write_text(ENV_EXEMPLO, encoding="utf-8")
    valores = {"MODELO_IA": "claude-opus-5-5", "ESFORCO": "high"}
    for linha in ARQUIVO_ENV.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            valor = valor.strip().strip('"')
            if valor:
                valores[chave.strip()] = valor
    return valores


def ler_modelo():
    return json.loads((PASTA_MODELO / "modelo.json").read_text(encoding="utf-8"))
