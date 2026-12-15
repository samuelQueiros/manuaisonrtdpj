"""Caminhos e configurações. Dados e chave ficam fora do OneDrive.

No Windows os dados ficam em %LOCALAPPDATA%\\GeradorManuais. No contêiner (Docker/Portainer)
GM_PASTA_DADOS aponta para o volume, e as variáveis de ambiente valem mais que o arquivo .env.
"""
import json
import os
from pathlib import Path

PASTA_APP = Path(__file__).resolve().parent
PASTA_MODELO = PASTA_APP / "modelo"
PASTA_DADOS = Path(os.environ.get("GM_PASTA_DADOS")
                   or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "GeradorManuais")
PASTA_PROJETOS = PASTA_DADOS / "projetos"
ARQUIVO_ENV = PASTA_DADOS / ".env"

# Variáveis que podem vir do ambiente (ex.: definidas no Portainer).
CHAVES_ENV = ("ANTHROPIC_API_KEY", "MODELO_IA", "ESFORCO")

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
    for chave in CHAVES_ENV:
        if os.environ.get(chave, "").strip():
            valores[chave] = os.environ[chave].strip()
    return valores


def ler_modelo():
    return json.loads((PASTA_MODELO / "modelo.json").read_text(encoding="utf-8"))
