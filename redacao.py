"""Tarjas nas imagens e máscara de dados pessoais no texto."""
import re

from PIL import Image, ImageDraw

PADROES = [
    ("[E-MAIL]", re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")),
    ("[CNPJ]", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")),
    ("[CPF]", re.compile(r"\b\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}\b")),
    ("[TELEFONE]", re.compile(r"(\+?55[\s-]?)?(\(\d{2}\)|\b\d{2})[\s-]?9?\d{4}[-\s]?\d{4}\b")),
]


def mascarar(texto):
    for rotulo, padrao in PADROES:
        texto = padrao.sub(rotulo, texto)
    return texto


def aplicar_tarjas(origem, destino, tarjas, recorte=None):
    """tarjas: lista de [x, y, largura, altura] em fração da imagem (0 a 1).

    Preenchimento sólido: diferente do desfoque, não dá para recuperar o conteúdo.
    A imagem é regravada sem metadados. recorte: mesma notação, aplicado depois das tarjas.
    """
    with Image.open(origem) as im:
        saida = im.convert("RGB")
    desenho = ImageDraw.Draw(saida)
    for x, y, w, h in tarjas:
        desenho.rectangle(
            [x * saida.width, y * saida.height,
             (x + w) * saida.width, (y + h) * saida.height],
            fill=(120, 124, 135),
        )
    if recorte:
        x, y, w, h = recorte
        saida = saida.crop((round(x * saida.width), round(y * saida.height),
                            round((x + w) * saida.width), round((y + h) * saida.height)))
    saida.save(destino, "JPEG", quality=88)
