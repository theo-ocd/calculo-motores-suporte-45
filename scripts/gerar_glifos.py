"""Gera `src/tensorcad/glifos_referencia.json`: letras de referência para ler PDFs com o
texto convertido em desenho (`tensorcad.glifos`).

As referências saem dos contornos da fonte Liberation Sans (licença SIL OFL; mesmas
medidas da Arial dos PDFs da Tabela de Raiação), normal e negrito. Onde a Liberation
difere da Arial (o "1" da Liberation tem pé), entram também letras de um PDF real em
Arial, só o formato (`--extra`; o PDF não vai para o repositório). Requer fontTools e a
fonte instalada:

    python scripts/gerar_glifos.py [--fontes PASTA] [--extra PDF "x,y,letra" ...]

Cada rótulo "x,y,letra[,maiuscula]" escolhe a letra desenhada mais próxima do ponto (pt da
página, y para baixo). Sem `maiuscula` (altura das maiúsculas da linha, em pt), a letra deve
ter essa altura (algarismos, maiúsculas sem cauda).
"""

from __future__ import annotations

import json
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

from tensorcad import glifos as gl

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "src" / "tensorcad" / "glifos_referencia.json"
PASTA = Path("/usr/share/fonts/truetype/liberation")
FONTES = ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf")
LETRAS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    ".,:;-/()%=+&'\"µ_[]*#?!"
    "áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ"
)


class _Contornos(BasePen):
    """Contornos de um glifo como polígonos (curvas amostradas), y para baixo."""

    def __init__(self, glyphset) -> None:
        super().__init__(glyphset)
        self.polis: list[list[tuple[float, float]]] = []
        self._atual: list[tuple[float, float]] = []

    def _p(self, pt) -> tuple[float, float]:
        return (float(pt[0]), -float(pt[1]))

    def _moveTo(self, pt) -> None:
        self._atual = [self._p(pt)]

    def _lineTo(self, pt) -> None:
        self._atual.append(self._p(pt))

    def _curveToOne(self, p1, p2, p3) -> None:
        p0 = self._atual[-1]
        a, b, c = self._p(p1), self._p(p2), self._p(p3)
        for k in range(1, 9):
            t = k / 8
            u = 1 - t
            self._atual.append(
                (
                    u**3 * p0[0] + 3 * u * u * t * a[0] + 3 * u * t * t * b[0] + t**3 * c[0],
                    u**3 * p0[1] + 3 * u * u * t * a[1] + 3 * u * t * t * b[1] + t**3 * c[1],
                )
            )

    def _qCurveToOne(self, p1, p2) -> None:
        p0 = self._atual[-1]
        a, b = self._p(p1), self._p(p2)
        for k in range(1, 9):
            t = k / 8
            u = 1 - t
            self._atual.append(
                (
                    u * u * p0[0] + 2 * u * t * a[0] + t * t * b[0],
                    u * u * p0[1] + 2 * u * t * a[1] + t * t * b[1],
                )
            )

    def _closePath(self) -> None:
        if len(self._atual) >= 3:
            self.polis.append(self._atual)
        self._atual = []

    _endPath = _closePath


def referencias(caminho: Path) -> list[gl.Referencia]:
    fonte = TTFont(caminho)
    gset = fonte.getGlyphSet()
    cmap = fonte.getBestCmap()
    cap = fonte["OS/2"].sCapHeight
    refs = []
    for ch in LETRAS:
        nome = cmap.get(ord(ch))
        if nome is None:
            continue
        pen = _Contornos(gset)
        gset[nome].draw(pen)
        if not pen.polis:
            continue
        g = gl.glifo([gl.peca(p) for p in pen.polis])
        refs.append(gl.Referencia(ch, gl.imagem(g), g.w / cap, g.h / cap))
    return refs


def extras(pdf: Path, rotulos: list[str]) -> list[gl.Referencia]:
    from tensorcad.leitor_pdf import pecas_do_pdf

    gs = gl.agrupar(pecas_do_pdf(pdf))
    refs = []
    for r in rotulos:
        x, y, letra, *cap = r.split(",")
        g = min(gs, key=lambda g: abs(g.xc - float(x)) + abs(g.yc - float(y)))
        c = float(cap[0]) if cap else g.h  # altura da maiúscula da linha (pt)
        print(f"  {letra!r}: letra em ({g.x0:.1f}, {g.top:.1f}), {g.w:.2f} × {g.h:.2f} pt")
        refs.append(gl.Referencia(letra, gl.imagem(g), g.w / c, g.h / c))
    return refs


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--fontes", type=Path, default=PASTA)
    ap.add_argument("--extra", nargs="+", metavar="PDF ROTULO")
    a = ap.parse_args()
    refs = [r for f in FONTES for r in referencias(a.fontes / f)]
    if a.extra:
        refs += extras(Path(a.extra[0]), a.extra[1:])
    modelo = gl.Modelo(tuple(refs))
    SAIDA.write_text(json.dumps(modelo.para_json(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(refs)} letras → {SAIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
