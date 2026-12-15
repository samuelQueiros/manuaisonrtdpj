"""Monta o Word no padrão visual da ONRTDPJ e converte em PDF.

PDF: Microsoft Word no Windows; LibreOffice no Linux/contêiner (ou com GM_PDF=libreoffice).
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

import config

LARGURA = 170  # mm úteis
ALTURA_FIGURA = 95


def _rgb(hexa):
    return RGBColor.from_string(hexa)


def _el(nome, **atributos):
    el = OxmlElement(nome)
    for chave, valor in atributos.items():
        el.set(qn("w:" + chave), str(valor))
    return el


class Montador:
    def __init__(self):
        self.m = config.ler_modelo()
        self.cor = self.m["cores"]
        self.doc = Document()
        self.figura = 0
        self.passo = 0
        self._configurar()

    # ---------- base ----------
    def _configurar(self):
        normal = self.doc.styles["Normal"]
        normal.font.name = self.m["fonte"]
        normal.font.size = Pt(11)
        normal.font.color.rgb = _rgb(self.cor["principal"])
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15
        s = self.doc.sections[0]
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.left_margin = s.right_margin = Mm(20)
        s.top_margin, s.bottom_margin = Mm(18), Mm(22)
        s.different_first_page_header_footer = True
        self._rodape(s)

    def _rodape(self, secao):
        p = secao.footer.paragraphs[0]
        p.paragraph_format.tab_stops.add_tab_stop(Mm(LARGURA / 2), alignment=1)
        p.add_run().add_picture(str(config.PASTA_MODELO / "logo-rodape.png"), width=Mm(42))
        r = p.add_run("\t")
        campo = p.add_run()
        campo.font.size, campo.font.bold = Pt(9), True
        campo.font.color.rgb = _rgb(self.cor["legenda"])
        inicio, texto, fim = _el("w:fldChar", fldCharType="begin"), _el("w:instrText"), _el("w:fldChar", fldCharType="end")
        texto.text = "PAGE"
        for el in (inicio, texto, fim):
            campo._r.append(el)
        r.font.size = Pt(9)

    def texto(self, p, conteudo, tamanho=None, cor=None, negrito=False):
        """Escreve no parágrafo interpretando **negrito**."""
        for i, parte in enumerate(re.split(r"\*\*", conteudo)):
            if not parte:
                continue
            r = p.add_run(parte)
            r.bold = negrito or i % 2 == 1
            if tamanho:
                r.font.size = Pt(tamanho)
            if cor:
                r.font.color.rgb = _rgb(cor)
        return p

    def paragrafo(self, conteudo="", antes=0, depois=6, centro=False, junto=False, **estilo):
        p = self.doc.add_paragraph()
        f = p.paragraph_format
        f.space_before, f.space_after, f.keep_with_next = Pt(antes), Pt(depois), junto
        if centro:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return self.texto(p, conteudo, **estilo)

    # ---------- tabelas ----------
    def _tabela(self, linhas, colunas, larguras):
        t = self.doc.add_table(rows=linhas, cols=colunas)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for coluna, largura in zip(t.columns, larguras):
            coluna.width = Mm(largura)
            for celula in coluna.cells:
                celula.width = Mm(largura)
        return t

    def _celula(self, celula, fundo=None, bordas=None, margem=(90, 180)):
        pr = celula._tc.get_or_add_tcPr()
        borda = _el("w:tcBorders")
        for lado in ("top", "left", "bottom", "right"):
            if bordas and lado in bordas:
                cor, espessura = bordas[lado]
                borda.append(_el("w:" + lado, val="single", sz=espessura, color=cor))
            else:
                borda.append(_el("w:" + lado, val="nil"))
        pr.append(borda)
        if fundo:
            pr.append(_el("w:shd", val="clear", color="auto", fill=fundo))
        margens = _el("w:tcMar")
        for lado, valor in (("top", margem[0]), ("left", margem[1]), ("bottom", margem[0]), ("right", margem[1])):
            margens.append(_el("w:" + lado, w=valor, type="dxa"))
        pr.append(margens)
        p = celula.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        return p

    def _nao_dividir(self, linha, cabecalho=False):
        pr = linha._tr.get_or_add_trPr()
        pr.append(_el("w:cantSplit"))
        if cabecalho:
            pr.append(_el("w:tblHeader"))

    def tabela(self, cabecalho, linhas):
        n = max([len(cabecalho)] + [len(x) for x in linhas])
        if n == 0:
            return
        larguras = [60, 110] if n == 2 else [LARGURA / n] * n
        t = self._tabela(len(linhas) + 1, n, larguras)
        divisa = {"bottom": (self.cor["linha"], 6)}
        for i, valores in enumerate([cabecalho] + linhas):
            self._nao_dividir(t.rows[i], cabecalho=i == 0)
            for j in range(n):
                fundo = self.cor["principal"] if i == 0 else (self.cor["zebra"] if i % 2 == 0 else None)
                p = self._celula(t.cell(i, j), fundo=fundo, bordas=divisa)
                self.texto(p, valores[j] if j < len(valores) else "", tamanho=10,
                           cor="FFFFFF" if i == 0 else None, negrito=i == 0 or j == 0)
        self.paragrafo(depois=4)

    def caixa(self, conteudo, tipo):
        t = self._tabela(1, 1, [LARGURA])
        self._nao_dividir(t.rows[0])
        p = self._celula(t.cell(0, 0), fundo=self.cor[tipo + "_fundo"],
                         bordas={"left": (self.cor[tipo + "_borda"], 24)}, margem=(140, 200))
        self.texto(p, conteudo, negrito=True)
        self.paragrafo(depois=4)

    # ---------- blocos ----------
    def _bolinha(self, numero):
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([0, 0, 199, 199], fill="#" + self.cor["principal"])
        fonte = None
        # Calibri no Windows; Carlito (mesmas medidas) no Linux.
        for nome in ("calibrib.ttf", "Carlito-Bold.ttf",
                     "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf"):
            try:
                fonte = ImageFont.truetype(nome, 105)
                break
            except OSError:
                pass
        fonte = fonte or ImageFont.load_default(105)
        d.text((100, 100), str(numero), font=fonte, fill="white", anchor="mm")
        memoria = io.BytesIO()
        im.save(memoria, "PNG")
        memoria.seek(0)
        return memoria

    def bloco_passo(self, titulo, conteudo):
        self.passo += 1
        t = self._tabela(1, 2, [13, LARGURA - 13])
        self._nao_dividir(t.rows[0])
        p = self._celula(t.cell(0, 0), margem=(40, 0))
        p.add_run().add_picture(self._bolinha(self.passo), width=Mm(8.5))
        celula = t.cell(0, 1)
        p = self._celula(celula, margem=(40, 100))
        if titulo:
            self.texto(p, titulo, tamanho=13, negrito=True)
            p = celula.add_paragraph()
            p.paragraph_format.space_after = Pt(0)
        self.texto(p, conteudo)
        self.paragrafo(depois=2)

    def bloco_lista(self, itens, numerada):
        for i, item in enumerate(itens, 1):
            p = self.paragrafo(depois=3)
            f = p.paragraph_format
            f.left_indent, f.first_line_indent = Mm(7), Mm(-5)
            f.tab_stops.add_tab_stop(Mm(7))
            self.texto(p, (f"{i}.\t" if numerada else "•\t") + item)

    def bloco_figura(self, caminho, legenda):
        with Image.open(caminho) as im:
            proporcao = im.height / im.width
        largura = min(LARGURA, ALTURA_FIGURA / proporcao)
        p = self.paragrafo(antes=4, depois=3, centro=True, junto=True)
        p.paragraph_format.line_spacing = 1.0
        p.add_run().add_picture(str(caminho), width=Mm(largura))
        self.figura += 1
        self.paragrafo(f"Figura {self.figura} — {legenda}", depois=10, centro=True,
                       tamanho=9, cor=self.cor["legenda"], negrito=True)

    def bloco(self, b, imagens):
        tipo = b["tipo"]
        if tipo == "paragrafo":
            self.paragrafo(b["texto"])
        elif tipo == "subtitulo":
            self.paragrafo(b["texto"], antes=12, junto=True, tamanho=15, negrito=True)
        elif tipo == "passo":
            self.bloco_passo(b["titulo"], b["texto"])
        elif tipo in ("lista", "lista_numerada"):
            self.bloco_lista(b["itens"], tipo == "lista_numerada")
        elif tipo == "tabela":
            self.tabela(b["itens"], b["linhas"])
        elif tipo == "figura" and b["tela"] in imagens:
            self.bloco_figura(imagens[b["tela"]], b["legenda"])
        elif tipo in ("dica", "atencao"):
            self.caixa(b["texto"], tipo)

    # ---------- páginas ----------
    def kicker(self, conteudo, **kw):
        self.paragrafo(conteudo.upper(), depois=2, junto=True, tamanho=9,
                       cor=self.cor["destaque"], negrito=True, **kw)

    def titulo_secao(self, rotulo, titulo):
        self.kicker(rotulo, antes=18)
        self.paragrafo(titulo, depois=10, junto=True, tamanho=22, negrito=True)

    def capa(self, manual, sumario):
        p = self.paragrafo(antes=30, depois=14, centro=True)
        p.add_run().add_picture(str(config.PASTA_MODELO / "logo-capa.png"), height=Mm(50))
        self.paragrafo(self.m["organizacao"], depois=8, centro=True, tamanho=9,
                       cor=self.cor["destaque"], negrito=True)
        self.paragrafo(manual["titulo"], depois=8, centro=True, tamanho=30, negrito=True)
        self.paragrafo(manual["subtitulo"], depois=28, centro=True, tamanho=13, cor=self.cor["legenda"])
        self.kicker("Índice")
        for linha in sumario:
            self.paragrafo(linha, depois=5, negrito=True)
        self.doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)

    def contracapa(self, manual):
        s = self.doc.add_section(WD_SECTION.NEW_PAGE)
        s.different_first_page_header_footer = False
        s.footer.is_linked_to_previous = False
        p = self.paragrafo(antes=170, depois=20, centro=True)
        p.add_run().add_picture(str(config.PASTA_MODELO / "logo-contracapa.png"), width=Mm(125))
        self.paragrafo(manual["titulo"], centro=True, tamanho=20, negrito=True)
        self.paragrafo(manual["subtitulo"], centro=True, cor=self.cor["legenda"])


def montar_word(manual, imagens, destino):
    """imagens: {número da tela: caminho da imagem já tarjada}."""
    montador = Montador()
    secoes, principal, sub = [], 0, 0
    for s in manual["secoes"]:
        if s["nivel"] == 1 or principal == 0:
            principal, sub = principal + 1, 0
            numero = f"{principal}."
        else:
            sub += 1
            numero = f"{principal}.{sub}"
        secoes.append((numero, s))

    suporte = montador.m["suporte"]
    sumario = [f"{n} {s['nome_curto']}" for n, s in secoes if n.endswith(".")]
    sumario.append(f"{principal + 1}. Precisa de ajuda?")

    montador.capa(manual, sumario)
    for numero, s in secoes:
        montador.titulo_secao(f"{numero} {s['nome_curto']}", s["titulo"])
        for b in s["blocos"]:
            montador.bloco(b, imagens)

    montador.titulo_secao(f"{principal + 1}. Suporte", "Precisa de ajuda?")
    montador.paragrafo(suporte["texto"], junto=True)
    montador.tabela(["Canal", "Contato"], suporte["contatos"])
    montador.contracapa(manual)
    montador.doc.core_properties.author = montador.m["organizacao"]
    montador.doc.core_properties.title = manual["titulo"]
    montador.doc.save(destino)


def _usar_word():
    escolha = os.environ.get("GM_PDF", "").lower()
    if escolha in ("word", "libreoffice"):
        return escolha == "word"
    return os.name == "nt"


def converter_pdf(docx, pdf):
    docx, pdf = Path(docx).resolve(), Path(pdf).resolve()
    if _usar_word():
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(config.PASTA_APP / "word_para_pdf.ps1"), str(docx), str(pdf)],
            check=True, timeout=300,
        )
        return
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("LibreOffice não encontrado para gerar o PDF.")
    with tempfile.TemporaryDirectory() as tmp:
        # Perfil próprio a cada conversão: evita travas de um perfil compartilhado.
        perfil = Path(tmp, "perfil").as_uri()
        subprocess.run(
            [soffice, f"-env:UserInstallation={perfil}", "--headless", "--norestore",
             "--convert-to", "pdf", "--outdir", tmp, str(docx)],
            check=True, timeout=300, capture_output=True,
        )
        gerado = Path(tmp) / (docx.stem + ".pdf")
        if not gerado.exists():
            raise RuntimeError("O LibreOffice não gerou o PDF.")
        shutil.move(str(gerado), str(pdf))
