"""Gera tests/dados/raiacao_sintetica.pdf: Tabela de Raiação com dados fictícios.

Mesmo layout do PDF real (títulos verticais, cabeçalho com rótulos, legenda no rodapé), sem
dados de cliente. Cobre: banco simples (MDDY/MDDP), banco duplo (MDDQ/MDDZ) com RPM e kW em
célula mesclada, par duplo com kW separados e RPM mesclada, letras espaçadas no modelo
("M D D Q") e linha sem acionamento ("-").

Com `--curvas` gera também tests/dados/raiacao_sintetica_curvas.pdf: o mesmo conteúdo com
cada letra desenhada como contorno preenchido (sem texto no PDF), como sai de uma impressão
para PDF que converte o texto em curvas. Letras da Liberation Sans (métricas da Arial). Tem
ainda um comentário de texto (FreeText) "37" colado sobre o kW de T4.

Uso: python tests/dados/gerar_raiacao_sintetica.py [--curvas]
(precisa de reportlab; --curvas precisa também de fontTools e da Liberation Sans)
"""

from __future__ import annotations

import sys
from pathlib import Path

from reportlab.pdfgen import canvas

SAIDA = Path(__file__).with_name("raiacao_sintetica.pdf")
SAIDA_CURVAS = Path(__file__).with_name("raiacao_sintetica_curvas.pdf")
FONTE_CURVAS = Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")
TAMANHO = 8
W, H = 842, 595

# (modelo, passagem, rpm, kW); None = célula vazia; "M" = mesclada com a linha de baixo
LINHAS = [
    ("M D D Q", "T1", "M", "30,0"),
    ("M D D Q", "T2", None, "22,0"),
    ("MDDY", "T3", "560", "22,0"),
    ("MDDP", "T4", "560", "18,5"),
    ("M D D Q", "C1A", "M", "M"),
    ("M D D Q", "C2A", None, None),
    ("M D D Z", "C1B", "560", "15,0"),
    ("M D D Z", "C2B", "560", "11,0"),
    ("MJZI MG", "C6", "-", "-"),
    ("MDDP", "C7", "460", "7,5"),
]
MESCLA = {"T1": ("620", None), "C1A": ("560", "45,0")}  # valor centrado entre as duas linhas

COLUNAS = [  # (título vertical, x)
    ("Modelo", 70),
    ("Orden N°:", 115),
    ("Passagem", 155),
    ("Quantidade", 185),
    ("Comprimento", 212),
    ("Diametro", 242),
    ("Relação de trans.", 580),
    ("RPM", 663),
    ("Motor / kW", 692),
    ("Observações", 758),
]


class _Escrita:
    """Escreve texto no canvas: como texto (padrão) ou como contornos das letras."""

    def __init__(self, c: canvas.Canvas, curvas: bool) -> None:
        self.c = c
        self.fonte = None
        if curvas:
            from fontTools.ttLib import TTFont

            self.fonte = TTFont(str(FONTE_CURVAS))
            self.glifos = self.fonte.getGlyphSet()
            self.cmap = self.fonte.getBestCmap()
            self.escala = TAMANHO / self.fonte["head"].unitsPerEm
        else:
            c.setFont("Helvetica", TAMANHO)

    def texto(self, x: float, y: float, texto: str) -> None:
        if self.fonte is None:
            self.c.drawString(x, y, texto)
            return
        from fontTools.pens.basePen import BasePen

        c, k = self.c, self.escala

        class _Caneta(BasePen):
            def __init__(self, glifos, caminho, dx):
                super().__init__(glifos)
                self.p, self.dx = caminho, dx

            def _xy(self, pt):
                return x + (self.dx + pt[0]) * k, y + pt[1] * k

            def _moveTo(self, pt):
                self.p.moveTo(*self._xy(pt))

            def _lineTo(self, pt):
                self.p.lineTo(*self._xy(pt))

            def _curveToOne(self, a, b, d):
                self.p.curveTo(*self._xy(a), *self._xy(b), *self._xy(d))

            def _closePath(self):
                self.p.close()

        dx = 0.0
        for letra in texto:
            nome = self.cmap.get(ord(letra))
            if nome is None:
                continue
            g = self.glifos[nome]
            caminho = c.beginPath()
            g.draw(_Caneta(self.glifos, caminho, dx))
            c.drawPath(caminho, stroke=0, fill=1, fillMode=1)  # par-ímpar: furos vazados
            dx += g.width

    def vertical(self, x: float, y: float, texto: str) -> None:
        self.c.saveState()
        self.c.translate(x, y)
        self.c.rotate(90)
        self.texto(0, 0, texto)
        self.c.restoreState()


def gerar(saida: Path = SAIDA, curvas: bool = False) -> Path:
    c = canvas.Canvas(str(saida), pagesize=(W, H))
    e = _Escrita(c, curvas)
    e.texto(300, H - 93, "Tabela de Raiação")
    y = H - 124
    for x, t in (
        (57, "Cliente:"),
        (96, "CLIENTE FICTICIO"),
        (306, "Cidade:"),
        (362, "Cidade Teste"),
        (575, "País:"),
        (627, "Brasil"),
    ):
        e.texto(x, y, t)
    y = H - 149
    for x, t in (
        (57, "Capacidade:"),
        (149, "100 t / 24h"),
        (306, "Diagrama-No.:"),
        (360, "00000-PFD-0000"),
        (482, "Data:"),
        (512, "01/01/2026"),
        (568, "Observação:"),  # longe do subtítulo vertical "60 Hz / 6 polos"
        (632, "Moinho Teste"),
    ):
        e.texto(x, y, t)
    for t, x in COLUNAS:
        e.vertical(x, H - 230, t)
    e.vertical(701, H - 230 + 60, "60 Hz / 6 polos")  # subtítulo acima de Motor / kW
    passo = 11.2
    y0 = H - 245
    for i, (modelo, passagem, rpm, kw) in enumerate(LINHAS):
        y = y0 - i * passo
        e.texto(57, y, modelo)
        e.texto(151, y, passagem)
        e.texto(183, y, "2")
        e.texto(203, y, "1000")
        e.texto(236, y, "250")
        e.texto(566, y, "1 : 1,23")
        for txt, x in ((rpm, 657), (kw, 689)):
            if txt and txt != "M":
                e.texto(x, y, txt)
        if passagem in MESCLA:
            r, k = MESCLA[passagem]
            ym = y - passo / 2
            e.texto(657, ym, r)
            if k:
                e.texto(689, ym, k)
    e.texto(57, y0 - len(LINHAS) * passo - 20, "Posição:")
    e.texto(101, y0 - len(LINHAS) * passo - 20, "A = Corte / Corte")
    if curvas:  # comentário colado sobre o kW de T4 (como uma correção feita no leitor de PDF)
        yt4 = y0 - 3 * passo
        c.freeTextAnnotation("37", DA="/Helv 10 Tf 1 0 0 rg", Rect=(689, yt4 - 2, 705, yt4 + 9))
    c.save()
    return saida


if __name__ == "__main__":
    args = sys.argv[1:]
    print(gerar(SAIDA))
    if "--curvas" in args:
        print(gerar(SAIDA_CURVAS, curvas=True))
