"""Gera tests/dados/raiacao_sintetica.pdf: Tabela de Raiação com dados fictícios.

Mesmo layout do PDF real (títulos verticais, cabeçalho com rótulos, legenda no rodapé), sem
dados de cliente. Cobre: banco simples (MDDY/MDDP), banco duplo (MDDQ/MDDZ) com RPM e kW em
célula mesclada, par duplo com kW separados e RPM mesclada, letras espaçadas no modelo
("M D D Q") e linha sem acionamento ("-").

Uso: python tests/dados/gerar_raiacao_sintetica.py  (precisa de reportlab)
"""

from __future__ import annotations

import sys
from pathlib import Path

from reportlab.pdfgen import canvas

SAIDA = Path(__file__).with_name("raiacao_sintetica.pdf")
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


def vertical(c: canvas.Canvas, x: float, y: float, texto: str) -> None:
    c.saveState()
    c.translate(x, y)
    c.rotate(90)
    c.drawString(0, 0, texto)
    c.restoreState()


def gerar(saida: Path = SAIDA) -> Path:
    c = canvas.Canvas(str(saida), pagesize=(W, H))
    c.setFont("Helvetica", 8)
    c.drawString(300, H - 93, "Tabela de Raiação")
    y = H - 124
    for x, t in (
        (57, "Cliente:"),
        (96, "CLIENTE FICTICIO"),
        (306, "Cidade:"),
        (362, "Cidade Teste"),
        (575, "País:"),
        (627, "Brasil"),
    ):
        c.drawString(x, y, t)
    y = H - 149
    for x, t in (
        (57, "Capacidade:"),
        (149, "100 t / 24h"),
        (306, "Diagrama-No.:"),
        (360, "00000-PFD-0000"),
        (489, "Data:"),
        (523, "01/01/2026"),
        (575, "Observação:"),
        (646, "Moinho Teste"),
    ):
        c.drawString(x, y, t)
    for t, x in COLUNAS:
        vertical(c, x, H - 230, t)
    vertical(c, 701, H - 230 + 60, "60 Hz / 6 polos")  # subtítulo acima de Motor / kW
    passo = 11.2
    y0 = H - 245
    for i, (modelo, passagem, rpm, kw) in enumerate(LINHAS):
        y = y0 - i * passo
        c.drawString(57, y, modelo)
        c.drawString(151, y, passagem)
        c.drawString(183, y, "2")
        c.drawString(203, y, "1000")
        c.drawString(236, y, "250")
        c.drawString(566, y, "1 : 1,23")
        for txt, x in ((rpm, 657), (kw, 689)):
            if txt and txt != "M":
                c.drawString(x, y, txt)
        if passagem in MESCLA:
            r, k = MESCLA[passagem]
            ym = y - passo / 2
            c.drawString(657, ym, r)
            if k:
                c.drawString(689, ym, k)
    c.drawString(57, y0 - len(LINHAS) * passo - 20, "Posição:")
    c.drawString(101, y0 - len(LINHAS) * passo - 20, "A = Corte / Corte")
    c.save()
    return saida


if __name__ == "__main__":
    print(gerar(Path(sys.argv[1]) if len(sys.argv) > 1 else SAIDA))
