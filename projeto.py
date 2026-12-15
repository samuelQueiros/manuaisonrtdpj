"""Etapas de um projeto de manual. Usado pelo comando (gerar.py) e, depois, pelo site."""
import json
import re
import shutil
import time
from pathlib import Path

import config
import documento
import ia
import redacao
import video


def ler(pasta, nome="projeto.json"):
    return json.loads((Path(pasta) / nome).read_text(encoding="utf-8"))


def gravar(pasta, dados, nome="projeto.json"):
    (Path(pasta) / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def criar_pasta(titulo):
    config.ler_env()
    base = re.sub(r"[^\w-]+", "-", titulo.lower()).strip("-")[:40] or "manual"
    pasta = config.PASTA_PROJETOS / f"{time.strftime('%Y%m%d-%H%M%S')}-{base}"
    pasta.mkdir(parents=True)
    return pasta


def preparar(caminho_video, titulo, publico="simples", avisar=print, pasta=None):
    """pasta: já criada por criar_pasta (o site faz isso para acompanhar o andamento)."""
    origem = Path(caminho_video)
    pasta = Path(pasta) if pasta else criar_pasta(titulo)
    copia = pasta / ("video" + origem.suffix.lower())
    if origem.resolve().parent == pasta.resolve():
        origem.replace(copia)  # o envio do site já está na pasta: só renomeia
    else:
        shutil.copy2(origem, copia)

    avisar("Extraindo as telas...")
    telas = video.extrair_telas(copia, pasta / "telas")
    avisar(f"{len(telas)} telas. Transcrevendo a fala (pode levar alguns minutos)...")
    transcricao = video.transcrever(copia)
    gravar(pasta, {"titulo": titulo, "publico": publico, "recorte": None,
                   "telas": telas, "transcricao": transcricao})
    return pasta


def preparar_envio(pasta):
    """Grava em envio/ exatamente o que sairá do computador."""
    pasta = Path(pasta)
    dados = ler(pasta)
    envio = pasta / "envio"
    shutil.rmtree(envio, ignore_errors=True)
    envio.mkdir()
    telas = [t for t in dados["telas"] if t["usar"] and (pasta / "telas" / t["arquivo"]).exists()]
    if not telas:
        raise RuntimeError("Nenhuma tela selecionada.")
    for t in telas:
        redacao.aplicar_tarjas(pasta / "telas" / t["arquivo"], envio / t["arquivo"],
                               t["tarjas"], dados.get("recorte"))
    transcricao = [{"inicio": s["inicio"], "texto": redacao.mascarar(s["texto"])}
                   for s in dados["transcricao"]]
    gravar(envio, transcricao, "transcricao.json")
    return dados, telas, transcricao


def gerar(pasta, avisar=print):
    pasta = Path(pasta)
    dados, telas, transcricao = preparar_envio(pasta)
    avisar(f"Enviando {len(telas)} telas à IA...")
    conteudo = ia.montar_conteudo(redacao.mascarar(dados["titulo"]), dados["publico"],
                                  telas, pasta / "envio", transcricao)
    manual, uso = ia.gerar_manual(conteudo)
    gravar(pasta, manual, "manual.json")
    gravar(pasta, uso, "uso.json")
    return manual, uso


def exportar(pasta, avisar=print):
    pasta = Path(pasta)
    manual = ler(pasta, "manual.json")
    # Somente imagens tarjadas entram no documento.
    imagens = {t["n"]: pasta / "envio" / t["arquivo"]
               for t in ler(pasta)["telas"] if (pasta / "envio" / t["arquivo"]).exists()}
    saida = pasta / "saida"
    saida.mkdir(exist_ok=True)
    nome = re.sub(r'[<>:"/\\|?*]+', "", manual["titulo"]).strip()[:80] or "Manual"
    docx, pdf = saida / f"{nome}.docx", saida / f"{nome}.pdf"
    avisar("Montando o Word...")
    documento.montar_word(manual, imagens, docx)
    avisar("Convertendo em PDF...")
    documento.converter_pdf(docx, pdf)
    return docx, pdf
