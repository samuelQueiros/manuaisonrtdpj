"""Extrai as telas distintas do vídeo e transcreve a fala. Tudo roda na própria máquina."""
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

MAX_TELAS = 60


def _miniatura(caminho):
    with Image.open(caminho) as im:
        return im.convert("L").resize((160, 90))


def _diferenca(a, b):
    """Fração dos pixels que mudaram de forma perceptível."""
    hist = ImageChops.difference(a, b).histogram()
    return sum(hist[25:]) / (160 * 90)


def _escolher(minis, limiar):
    """Guarda o último quadro de cada trecho parecido (formulário já preenchido)."""
    escolhidos, ancora = [], 0
    for i in range(1, len(minis)):
        if _diferenca(minis[i], minis[ancora]) > limiar:
            escolhidos.append(i - 1)
            ancora = i
    escolhidos.append(len(minis) - 1)

    finais = [escolhidos[0]]
    for i in escolhidos[1:]:
        if _diferenca(minis[i], minis[finais[-1]]) > limiar / 2:
            finais.append(i)
        else:
            finais[-1] = i
    return finais


def extrair_telas(video, destino):
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video),
             "-vf", "fps=1,scale='min(1600,iw)':-2", "-q:v", "3",
             str(Path(tmp) / "%05d.jpg")],
            check=True,
        )
        quadros = sorted(Path(tmp).glob("*.jpg"))
        if not quadros:
            raise RuntimeError("Nenhuma imagem pôde ser extraída do vídeo.")
        minis = [_miniatura(q) for q in quadros]
        limiar = 0.04
        indices = _escolher(minis, limiar)
        while len(indices) > MAX_TELAS:
            limiar *= 1.3
            indices = _escolher(minis, limiar)

        telas = []
        for n, i in enumerate(indices, 1):
            nome = f"{n:03d}.jpg"
            (destino / nome).write_bytes(quadros[i].read_bytes())
            telas.append({"n": n, "arquivo": nome, "tempo": i, "usar": True, "tarjas": []})
    return telas


def _tem_audio(video):
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return bool(saida.stdout.strip())


def transcrever(video, modelo=None):
    if not _tem_audio(video):
        return []
    modelo = modelo or os.environ.get("WHISPER_MODELO", "small")
    import whisper  # importação lenta, só quando necessário

    resultado = whisper.load_model(modelo).transcribe(str(video), language="pt", fp16=False)
    return [
        {"inicio": int(s["start"]), "texto": s["text"].strip()}
        for s in resultado["segments"] if s["text"].strip()
    ]
