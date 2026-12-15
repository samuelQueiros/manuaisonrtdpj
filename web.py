"""Etapa 2: site para gerar manuais pelo navegador.

  uvicorn web:app --host 0.0.0.0 --port 8000      (um único processo: a fila é interna)

Acesso protegido por usuário e senha (APP_USUARIO / APP_SENHA). Os vídeos são processados um
de cada vez, em segundo plano, e o andamento fica em estado.json dentro da pasta do projeto.
"""
import json
import os
import queue
import re
import secrets
import shutil
import threading
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

import anthropic
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
import projeto

PASTA_WEB = config.PASTA_APP / "web"
EXTENSOES_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
LIMITE_VIDEO = int(os.environ.get("LIMITE_VIDEO_MB", "2048")) * 1024 * 1024
ID_VALIDO = re.compile(r"^[\w-]+$")
TELA_VALIDA = re.compile(r"^\d{3}\.jpg$")

USUARIO = os.environ.get("APP_USUARIO", "admin")
SENHA = os.environ.get("APP_SENHA", "")
if not SENHA:
    raise RuntimeError("Defina a variável de ambiente APP_SENHA antes de iniciar o site.")

seguranca = HTTPBasic(realm="Gerador de Manuais")


def autenticar(cred: HTTPBasicCredentials = Depends(seguranca)):
    ok_usuario = secrets.compare_digest(cred.username.encode(), USUARIO.encode())
    ok_senha = secrets.compare_digest(cred.password.encode(), SENHA.encode())
    if not (ok_usuario and ok_senha):
        raise HTTPException(401, "Usuário ou senha incorretos.",
                            headers={"WWW-Authenticate": 'Basic realm="Gerador de Manuais"'})
    return cred.username


# ---------------- estado e fila ----------------

def _estado(pasta):
    arq = Path(pasta) / "estado.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    return {"etapa": "revisao" if (Path(pasta) / "projeto.json").exists() else "erro",
            "mensagem": "", "erro": None}


def _gravar_estado(pasta, etapa, mensagem="", erro=None):
    dados = {"etapa": etapa, "mensagem": mensagem, "erro": erro}
    tmp = Path(pasta) / "estado.json.tmp"
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(Path(pasta) / "estado.json")


def _mensagem_erro(erro):
    if isinstance(erro, anthropic.AuthenticationError):
        return "Chave de API inválida. Confira ANTHROPIC_API_KEY."
    if isinstance(erro, anthropic.RateLimitError):
        return "Limite de uso da API atingido. Tente novamente em alguns minutos."
    if isinstance(erro, anthropic.APIStatusError):
        return f"A API respondeu com erro {erro.status_code}: {erro.message}"
    if isinstance(erro, anthropic.APIConnectionError):
        return "Sem conexão com a API. Verifique a internet do servidor."
    if isinstance(erro, RuntimeError):
        return str(erro)
    return f"Erro inesperado: {erro}"


fila: "queue.Queue[tuple]" = queue.Queue()


def _trabalhador():
    while True:
        tarefa, pasta, args = fila.get()
        try:
            avisar = lambda m, p=pasta, e=tarefa: _gravar_estado(p, e, m)
            if tarefa == "preparando":
                video, titulo, publico = args
                projeto.preparar(video, titulo, publico, avisar=avisar, pasta=pasta)
            elif tarefa == "gerando":
                avisar("Enviando as telas à IA...")
                projeto.gerar(pasta, avisar=avisar)
                projeto.exportar(pasta, avisar=avisar)
            elif tarefa == "exportando":
                projeto.exportar(pasta, avisar=avisar)
            _gravar_estado(pasta, "concluido" if tarefa != "preparando" else "revisao")
        except Exception as erro:  # o erro vai para a tela; o detalhe, para o log
            traceback.print_exc()
            anterior = "revisao" if (Path(pasta) / "projeto.json").exists() else "falhou"
            _gravar_estado(pasta, anterior, erro=_mensagem_erro(erro))
        finally:
            fila.task_done()


def _enfileirar(tarefa, pasta, args=()):
    posicao = fila.qsize()
    _gravar_estado(pasta, tarefa, "Na fila..." if posicao else "Iniciando...")
    fila.put((tarefa, pasta, args))


@asynccontextmanager
async def _ciclo(_app):
    _iniciar()
    yield


def _iniciar():
    config.ler_env()
    # Tarefas interrompidas por um reinício do contêiner voltam como erro.
    for pasta in config.PASTA_PROJETOS.iterdir():
        if pasta.is_dir() and _estado(pasta)["etapa"] in ("preparando", "gerando", "exportando"):
            volta = "revisao" if (pasta / "projeto.json").exists() else "falhou"
            _gravar_estado(pasta, volta, erro="O servidor reiniciou durante a tarefa. Tente de novo.")
    threading.Thread(target=_trabalhador, daemon=True).start()


app = FastAPI(title="Gerador de Manuais", docs_url=None, redoc_url=None, openapi_url=None,
              lifespan=_ciclo)


# ---------------- utilitários ----------------

def _pasta(id_projeto):
    if not ID_VALIDO.match(id_projeto):
        raise HTTPException(404, "Projeto não encontrado.")
    pasta = config.PASTA_PROJETOS / id_projeto
    if not pasta.is_dir():
        raise HTTPException(404, "Projeto não encontrado.")
    return pasta


def _livre(pasta):
    if _estado(pasta)["etapa"] in ("preparando", "gerando", "exportando"):
        raise HTTPException(409, "Aguarde a tarefa em andamento terminar.")


def _ler_json(pasta, nome):
    arq = Path(pasta) / nome
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


# ---------------- páginas ----------------

@app.get("/saude", include_in_schema=False)
def saude():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def inicio(_=Depends(autenticar)):
    return (PASTA_WEB / "index.html").read_text(encoding="utf-8")


app.mount("/estatico", StaticFiles(directory=PASTA_WEB), name="estatico")


# ---------------- API ----------------

@app.get("/api/projetos")
def listar(_=Depends(autenticar)):
    itens = []
    for pasta in sorted(config.PASTA_PROJETOS.iterdir(), reverse=True):
        if not pasta.is_dir():
            continue
        dados = _ler_json(pasta, "projeto.json") or {}
        meta = _ler_json(pasta, "meta.json") or {}
        itens.append({"id": pasta.name, "titulo": dados.get("titulo") or meta.get("titulo", pasta.name),
                      "estado": _estado(pasta)})
    return itens


@app.post("/api/projetos")
def criar(video: UploadFile = File(...), titulo: str = Form(...),
          publico: str = Form("simples"), _=Depends(autenticar)):
    titulo = titulo.strip()
    if not titulo:
        raise HTTPException(400, "Informe o título.")
    if publico not in ("simples", "tecnico"):
        raise HTTPException(400, "Público inválido.")
    extensao = Path(video.filename or "").suffix.lower()
    if extensao not in EXTENSOES_VIDEO:
        raise HTTPException(400, "Envie um vídeo (.mp4, .mov, .mkv, .webm ou .avi).")

    pasta = projeto.criar_pasta(titulo)
    projeto.gravar(pasta, {"titulo": titulo, "publico": publico}, "meta.json")
    _gravar_estado(pasta, "preparando", "Recebendo o vídeo...")
    destino = pasta / ("envio-original" + extensao)
    tamanho = 0
    try:
        with destino.open("wb") as saida:
            while bloco := video.file.read(1024 * 1024):
                tamanho += len(bloco)
                if tamanho > LIMITE_VIDEO:
                    raise HTTPException(413, f"Vídeo maior que {LIMITE_VIDEO // 2**20} MB.")
                saida.write(bloco)
    except BaseException:
        shutil.rmtree(pasta, ignore_errors=True)
        raise
    _enfileirar("preparando", pasta, (destino, titulo, publico))
    return {"id": pasta.name}


@app.get("/api/projetos/{id_projeto}")
def detalhar(id_projeto: str, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    saida = pasta / "saida"
    return {
        "id": id_projeto,
        "estado": _estado(pasta),
        "projeto": _ler_json(pasta, "projeto.json"),
        "meta": _ler_json(pasta, "meta.json"),
        "manual": _ler_json(pasta, "manual.json"),
        "uso": _ler_json(pasta, "uso.json"),
        "arquivos": sorted(a.name for a in saida.iterdir() if a.suffix in (".docx", ".pdf"))
                    if saida.is_dir() else [],
        "envio": sorted(a.name for a in (pasta / "envio").glob("*.jpg"))
                 if (pasta / "envio").is_dir() else [],
    }


class Retangulo(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)

    def lista(self):
        return [round(v, 4) for v in (self.x, self.y, min(self.w, 1 - self.x), min(self.h, 1 - self.y))]


class TelaRevisada(BaseModel):
    n: int
    usar: bool
    tarjas: List[Retangulo]


class Fala(BaseModel):
    inicio: int
    texto: str


class Revisao(BaseModel):
    titulo: str
    publico: str
    recorte: Optional[Retangulo]
    telas: List[TelaRevisada]
    transcricao: List[Fala]


@app.put("/api/projetos/{id_projeto}")
def salvar(id_projeto: str, revisao: Revisao, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    _livre(pasta)
    dados = _ler_json(pasta, "projeto.json")
    if not dados:
        raise HTTPException(409, "O projeto ainda não foi preparado.")
    if revisao.publico not in ("simples", "tecnico") or not revisao.titulo.strip():
        raise HTTPException(400, "Título ou público inválido.")
    por_numero = {t.n: t for t in revisao.telas}
    for tela in dados["telas"]:
        if tela["n"] in por_numero:
            tela["usar"] = por_numero[tela["n"]].usar
            tela["tarjas"] = [r.lista() for r in por_numero[tela["n"]].tarjas]
    dados["titulo"] = revisao.titulo.strip()
    dados["publico"] = revisao.publico
    dados["recorte"] = revisao.recorte.lista() if revisao.recorte else None
    dados["transcricao"] = [{"inicio": f.inicio, "texto": f.texto.strip()}
                            for f in revisao.transcricao if f.texto.strip()]
    projeto.gravar(pasta, dados)
    return {"ok": True}


@app.post("/api/projetos/{id_projeto}/conferir")
def conferir(id_projeto: str, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    _livre(pasta)
    try:
        _, telas, transcricao = projeto.preparar_envio(pasta)
    except RuntimeError as erro:
        raise HTTPException(400, str(erro))
    return {"telas": [t["arquivo"] for t in telas], "transcricao": transcricao}


class Confirmacao(BaseModel):
    revisei_as_telas: bool


@app.post("/api/projetos/{id_projeto}/gerar")
def gerar(id_projeto: str, confirmacao: Confirmacao, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    _livre(pasta)
    if not confirmacao.revisei_as_telas:
        raise HTTPException(400, "Confirme que revisou as telas e a transcrição.")
    if not (pasta / "projeto.json").exists():
        raise HTTPException(409, "O projeto ainda não foi preparado.")
    _enfileirar("gerando", pasta)
    return {"ok": True}


@app.post("/api/projetos/{id_projeto}/exportar")
def exportar(id_projeto: str, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    _livre(pasta)
    if not (pasta / "manual.json").exists():
        raise HTTPException(409, "Gere o manual primeiro.")
    _enfileirar("exportando", pasta)
    return {"ok": True}


@app.get("/api/projetos/{id_projeto}/manual.json")
def baixar_manual_json(id_projeto: str, _=Depends(autenticar)):
    arq = _pasta(id_projeto) / "manual.json"
    if not arq.exists():
        raise HTTPException(404, "Manual ainda não gerado.")
    return FileResponse(arq, filename="manual.json")


@app.put("/api/projetos/{id_projeto}/manual.json")
def enviar_manual_json(id_projeto: str, arquivo: UploadFile = File(...), _=Depends(autenticar)):
    """Troca o manual.json por uma versão editada (depois, use 'Refazer Word e PDF')."""
    pasta = _pasta(id_projeto)
    _livre(pasta)
    import ia
    try:
        manual = ia.Manual.model_validate_json(arquivo.file.read())
    except Exception as erro:
        raise HTTPException(400, f"manual.json inválido: {erro}")
    projeto.gravar(pasta, manual.model_dump(), "manual.json")
    return {"ok": True}


@app.get("/api/projetos/{id_projeto}/telas/{arquivo}")
def ver_tela(id_projeto: str, arquivo: str, _=Depends(autenticar)):
    return _imagem(_pasta(id_projeto) / "telas", arquivo)


@app.get("/api/projetos/{id_projeto}/envio/{arquivo}")
def ver_envio(id_projeto: str, arquivo: str, _=Depends(autenticar)):
    return _imagem(_pasta(id_projeto) / "envio", arquivo)


def _imagem(pasta, arquivo):
    if not TELA_VALIDA.match(arquivo) or not (pasta / arquivo).exists():
        raise HTTPException(404, "Imagem não encontrada.")
    return FileResponse(pasta / arquivo, media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


@app.get("/api/projetos/{id_projeto}/saida/{nome}")
def baixar(id_projeto: str, nome: str, _=Depends(autenticar)):
    saida = _pasta(id_projeto) / "saida"
    arquivos = {a.name: a for a in saida.iterdir()} if saida.is_dir() else {}
    if nome not in arquivos or arquivos[nome].suffix not in (".docx", ".pdf"):
        raise HTTPException(404, "Arquivo não encontrado.")
    return FileResponse(arquivos[nome], filename=nome)


@app.delete("/api/projetos/{id_projeto}")
def excluir(id_projeto: str, _=Depends(autenticar)):
    pasta = _pasta(id_projeto)
    _livre(pasta)
    shutil.rmtree(pasta)
    return {"ok": True}
