# Gerador de Manuais (site) — imagem para Docker / Portainer.
FROM python:3.12-slim-bookworm

ARG WHISPER_MODELO=small

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GM_PASTA_DADOS=/dados \
    GM_PDF=libreoffice \
    WHISPER_MODELO=${WHISPER_MODELO} \
    XDG_CACHE_HOME=/opt/cache \
    HOME=/tmp

# ffmpeg: telas e áudio. LibreOffice: Word -> PDF. Carlito: fonte com as medidas da Calibri.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ffmpeg libreoffice-writer-nogui fonts-crosextra-carlito fonts-dejavu-core fontconfig \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# torch só para CPU (bem menor que a versão com CUDA).
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch
COPY requirements.txt .
RUN pip install -r requirements.txt

# Baixa o modelo de transcrição na construção, para o contêiner funcionar sem baixar nada depois.
RUN python -c "import os, whisper; whisper.load_model(os.environ['WHISPER_MODELO'])" \
 && chmod -R a+rX /opt/cache

COPY . .

RUN useradd --create-home --uid 1000 gerador \
 && mkdir -p /dados && chown gerador:gerador /dados
USER gerador

VOLUME ["/dados"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=4)"

# Um único processo: a fila de trabalho fica na memória do site.
CMD ["uvicorn", "web:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
