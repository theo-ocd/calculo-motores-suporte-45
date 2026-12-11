"""Texto desenhado (letras convertidas em curvas) → palavras posicionadas — núcleo puro.

Alguns PDFs da Tabela de Raiação são impressos para PDF com o texto convertido em
desenho: cada letra vira um contorno preenchido (curvas de Bézier e, nos traços e pontos,
retângulos). Não há texto para ler; este módulo reconhece cada letra pelo formato.

1. **Peças → letras:** o furo (miolo do "D") junta-se à menor peça que o contém; uma peça
   pequena (pingo do "i", til, acento, cedilha, ponto do ":") junta-se à mais próxima
   entre as que estão logo acima ou abaixo dela.
2. **Linhas e palavras:** letras vizinhas na mesma linha, ou na mesma coluna no texto
   girado 90° (títulos verticais, lidos de baixo para cima), com vão pequeno, formam uma
   palavra. A letra solta fica com a orientação que melhor reconhece.
3. **Formato:** cada letra vira uma imagem `N`×`N` normalizada pela sua caixa, mais a
   largura e a altura relativas à altura das maiúsculas da sua linha. A referência mais
   próxima (`Modelo`, gerado da fonte Liberation Sans, de medidas iguais às da Arial)
   dá a letra; a altura relativa separa "o" de "O" e "c" de "C".

O resultado tem o formato do `pdfplumber` (`raiacao.Palavra`), inclusive as palavras
verticais com as letras invertidas, e segue para `raiacao.interpretar` sem mudança.
Letra sem referência parecida vira "?": nada é inventado, o valor fica ilegível e o
leitor avisa.
"""

from __future__ import annotations

import base64
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .raiacao import Palavra

N = 16  # lado da imagem normalizada de cada letra
_SUPER = 4  # supersampling ao rasterizar
DIST_MAX = 0.30  # acima disso a letra é desconhecida ("?")
ESPACO = 0.40  # vão entre letras (× altura das maiúsculas) que separa palavras
ESPACO_NUMERO = 0.60  # idem entre algarismos (e vírgula) de um mesmo número
_NUMERICOS = frozenset("0123456789,.")
_ESPACO_SOLTA = 1.2  # letra solta: vão até a palavra vizinha (× maiúscula) para seguir a orientação
_PESO_TAMANHO = 0.25

Ponto = tuple[float, float]


@dataclass(frozen=True)
class Caixa:
    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def h(self) -> float:
        return self.bottom - self.top

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def yc(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass(frozen=True)
class Peca(Caixa):
    """Um contorno fechado (ou retângulo) preenchido, em coordenadas da página (y para
    baixo, como no pdfplumber)."""

    pontos: tuple[Ponto, ...] = ()


@dataclass(frozen=True)
class Glifo(Caixa):
    pecas: tuple[Peca, ...] = ()


@dataclass(frozen=True)
class Referencia:
    """Letra de referência, de pé: imagem N×N (0–1) e tamanho em alturas de maiúscula."""

    letra: str
    imagem: np.ndarray
    w: float
    h: float


@dataclass(frozen=True)
class Modelo:
    referencias: tuple[Referencia, ...]

    def suavizadas(self) -> list[tuple[Referencia, np.ndarray, np.ndarray]]:
        """(referência, imagem suavizada de pé, girada 90° anti-horário), calculadas uma
        vez por modelo."""
        cache = self.__dict__.get("_suave")
        if cache is None:
            cache = [
                (r, suavizar(r.imagem), suavizar(np.rot90(r.imagem))) for r in self.referencias
            ]
            object.__setattr__(self, "_suave", cache)
        return cache

    def para_json(self) -> dict:
        return {
            "formato": "tensorcad-glifos",
            "versao": 1,
            "n": N,
            "letras": [
                {
                    "letra": r.letra,
                    "w": round(r.w, 4),
                    "h": round(r.h, 4),
                    "imagem": base64.b64encode(
                        np.round(r.imagem * 255).astype(np.uint8).tobytes()
                    ).decode(),
                }
                for r in self.referencias
            ],
        }

    @staticmethod
    def de_json(d: dict) -> Modelo:
        if d.get("formato") != "tensorcad-glifos" or d.get("n") != N:
            raise ValueError("arquivo de letras de referência inválido")
        refs = []
        for x in d["letras"]:
            img = np.frombuffer(base64.b64decode(x["imagem"]), dtype=np.uint8)
            refs.append(Referencia(x["letra"], img.reshape(N, N) / 255.0, x["w"], x["h"]))
        return Modelo(tuple(refs))


# ----------------------------------------------------------------- caminhos


def achatar(caminho: Sequence[tuple]) -> list[list[Ponto]]:
    """Comandos de caminho do pdfplumber (m, l, c, v, y, h) → polígonos, um por
    subcaminho (Bézier amostrada)."""
    polis: list[list[Ponto]] = []
    pts: list[Ponto] = []
    atual: Ponto | None = None
    for seg in caminho:
        op = seg[0]
        if op == "m":
            if len(pts) >= 2:
                polis.append(pts)
            atual = (float(seg[1][0]), float(seg[1][1]))
            pts = [atual]
        elif op == "l":
            atual = (float(seg[1][0]), float(seg[1][1]))
            pts.append(atual)
        elif op in ("c", "v", "y") and atual is not None:
            if op == "c":
                c1, c2, fim = seg[1], seg[2], seg[3]
            elif op == "v":  # 1º controle = ponto atual
                c1, c2, fim = atual, seg[1], seg[2]
            else:  # "y": 2º controle = ponto final
                c1, c2, fim = seg[1], seg[2], seg[2]
            for k in range(1, 7):
                t = k / 6
                a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t**2, t**3
                pts.append(
                    (
                        a * atual[0] + b * c1[0] + c * c2[0] + d * fim[0],
                        a * atual[1] + b * c1[1] + c * c2[1] + d * fim[1],
                    )
                )
            atual = (float(fim[0]), float(fim[1]))
    if len(pts) >= 2:
        polis.append(pts)
    return polis


def peca(pontos: Sequence[Ponto]) -> Peca:
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    return Peca(min(xs), min(ys), max(xs), max(ys), tuple(pontos))


def retangulo(x0: float, top: float, x1: float, bottom: float) -> Peca:
    return Peca(x0, top, x1, bottom, ((x0, top), (x1, top), (x1, bottom), (x0, bottom)))


def glifo(pecas: Sequence[Peca]) -> Glifo:
    return Glifo(
        min(p.x0 for p in pecas),
        min(p.top for p in pecas),
        max(p.x1 for p in pecas),
        max(p.bottom for p in pecas),
        tuple(pecas),
    )


# ----------------------------------------------------------------- peças → letras


def _sobrepoe(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _contem(b: Caixa, a: Caixa, tol: float = 0.05) -> bool:
    return (
        a.x0 >= b.x0 - tol
        and a.x1 <= b.x1 + tol
        and a.top >= b.top - tol
        and a.bottom <= b.bottom + tol
    )


def _vao(a: Caixa, b: Caixa) -> float:
    dx = max(0.0, b.x0 - a.x1, a.x0 - b.x1)
    dy = max(0.0, b.top - a.bottom, a.top - b.bottom)
    return math.hypot(dx, dy)


def agrupar(pecas: Sequence[Peca]) -> list[Glifo]:
    """Junta as peças de cada letra: furos e peças pequenas acima/abaixo (pingo, acento,
    cedilha, ':')."""
    n = len(pecas)
    pai = list(range(n))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    ordem = sorted(range(n), key=lambda i: pecas[i].x0)
    xs = [pecas[i].x0 for i in ordem]
    maior = max((max(p.w, p.h) for p in pecas), default=0.0)

    def perto(i: int, raio: float) -> list[int]:
        import bisect

        a = pecas[i]
        lo = bisect.bisect_left(xs, a.x0 - maior - raio)
        hi = bisect.bisect_right(xs, a.x1 + raio)
        return [ordem[k] for k in range(lo, hi) if ordem[k] != i]

    furo = [False] * n
    for i, a in enumerate(pecas):  # furo → menor peça que o contém
        donos = [j for j in perto(i, 0.0) if _contem(pecas[j], a) and not _contem(a, pecas[j])]
        if donos:
            j = min(donos, key=lambda j: pecas[j].w * pecas[j].h)
            pai[raiz(i)] = raiz(j)
            furo[i] = True
    for i, a in enumerate(pecas):
        if furo[i]:
            continue
        tam = max(a.w, a.h)
        candidatas = []
        for j in perto(i, 2 * tam + 1):
            b = pecas[j]
            if furo[j]:
                continue
            if tam >= 0.7 * max(b.w, b.h):
                # do mesmo tamanho: só dois pontos pequenos empilhados (":")
                if tam > 1.2 or max(b.w, b.h) > 1.5 * tam + 0.3 or tam > 1.5 * min(b.w, b.h) + 0.3:
                    continue
                lim = 3.5 * tam
            else:
                lim = 0.6 * b.h
            empilhada = _sobrepoe(a.top, a.bottom, b.top, b.bottom) <= 0.3 * a.h
            alinhada = b.x0 - 0.25 * b.w <= a.xc <= b.x1 + 0.25 * b.w
            vao_y = max(a.top - b.bottom, b.top - a.bottom)
            if empilhada and alinhada and vao_y < lim:
                candidatas.append(j)
        if candidatas:
            j = min(candidatas, key=lambda j: _vao(a, pecas[j]))
            pai[raiz(i)] = raiz(j)
    # contorno que se sobrepõe a outro bem maior (cauda do "Q")
    for i, a in enumerate(pecas):
        if furo[i]:
            continue
        for j in perto(i, 0.0):
            b = pecas[j]
            if max(a.w, a.h) >= 0.7 * max(b.w, b.h) or furo[j]:
                continue
            ov = _sobrepoe(a.x0, a.x1, b.x0, b.x1) * _sobrepoe(a.top, a.bottom, b.top, b.bottom)
            if ov >= 0.5 * a.w * a.h:
                pai[raiz(i)] = raiz(j)
    # "=": dois traços horizontais iguais, um sobre o outro
    for i, a in enumerate(pecas):
        if a.w < 2.5 * a.h:
            continue
        for j in perto(i, a.w):
            b = pecas[j]
            if (
                j > i
                and b.w >= 2.5 * b.h
                and abs(a.w - b.w) <= 0.3 * max(a.w, b.w)
                and _sobrepoe(a.x0, a.x1, b.x0, b.x1) >= 0.7 * max(a.w, b.w)
                and 0 < max(a.top - b.bottom, b.top - a.bottom) < 0.8 * a.w
            ):
                pai[raiz(i)] = raiz(j)
    grupos: dict[int, list[Peca]] = {}
    for i in range(n):
        grupos.setdefault(raiz(i), []).append(pecas[i])
    return [glifo(ps) for ps in grupos.values()]


# ----------------------------------------------------------------- formato


def imagem(g: Glifo) -> np.ndarray:
    """Letra → imagem N×N (0–1), caixa encaixada no quadrado mantendo a proporção.
    Furos: as peças são combinadas em "ou exclusivo" (regra par-ímpar)."""
    from PIL import Image, ImageChops, ImageDraw

    lado = N * _SUPER
    esc = (lado - 2) / max(g.w, g.h, 1e-6)
    dx = (lado - g.w * esc) / 2
    dy = (lado - g.h * esc) / 2
    total = Image.new("1", (lado, lado), 0)
    for p in g.pecas:
        cam = Image.new("1", (lado, lado), 0)
        poli = [((x - g.x0) * esc + dx, (y - g.top) * esc + dy) for x, y in p.pontos]
        if len(poli) >= 3:
            ImageDraw.Draw(cam).polygon(poli, fill=1)
        else:
            ImageDraw.Draw(cam).rectangle([poli[0], poli[-1]], fill=1)
        total = ImageChops.logical_xor(total, cam)
    arr = np.asarray(total, dtype=np.float32)
    return arr.reshape(N, _SUPER, N, _SUPER).mean(axis=(1, 3))


def suavizar(img: np.ndarray) -> np.ndarray:
    """Desfoque leve (núcleo 1-2-1, duas passadas): tolera traço e posição um pouco
    diferentes entre a letra da página e a referência."""
    out = img
    for _ in range(2):
        p = np.pad(out, 1, mode="constant")
        out = (p[:-2, 1:-1] + 2 * p[1:-1, 1:-1] + p[2:, 1:-1]) / 4
        p = np.pad(out, 1, mode="constant")
        out = (p[1:-1, :-2] + 2 * p[1:-1, 1:-1] + p[1:-1, 2:]) / 4
    return out


def distancia(
    img: np.ndarray, w: float, h: float, r_img: np.ndarray, rw: float, rh: float
) -> float:
    """Diferença de formato (imagens já suavizadas) mais diferença de tamanho."""
    forma = float(np.abs(img - r_img).mean())
    tam = abs(math.log(max(w, 0.02) / max(rw, 0.02))) + abs(math.log(max(h, 0.02) / max(rh, 0.02)))
    return forma + _PESO_TAMANHO * tam / 2


def classificar(
    img: np.ndarray, w: float, h: float, modelo: Modelo, girada: bool
) -> tuple[str, float]:
    """Referência mais próxima: (letra, distância). w e h em alturas de maiúscula, como
    desenhados na página; girada = lida de baixo para cima (90° anti-horário)."""
    melhor = ("?", math.inf)
    img = suavizar(img)
    for r, pe, gir in modelo.suavizadas():
        d = distancia(img, w, h, gir, r.h, r.w) if girada else distancia(img, w, h, pe, r.w, r.h)
        if d < melhor[1]:
            melhor = (r.letra, d)
    return melhor


# ----------------------------------------------------------------- letras → palavras


def _maiuscula(ts: Sequence[float]) -> float:
    """Altura das maiúsculas de uma linha: mediana das letras altas."""
    m = max(ts)
    return statistics.median([t for t in ts if t >= 0.75 * m])


def _referencias(gs: Sequence[Glifo]) -> tuple[list[float], list[float]]:
    """Altura de maiúscula da linha de cada letra, de pé (linha) e girada (coluna)."""
    tipico = statistics.median([max(g.w, g.h) for g in gs])
    alcance = 25 * tipico
    pe: list[float] = []
    gir: list[float] = []
    por_x = sorted(range(len(gs)), key=lambda i: gs[i].xc)
    for g in gs:
        linha = [
            o.h
            for o in gs
            if abs(o.xc - g.xc) < alcance
            and _sobrepoe(o.top, o.bottom, g.top, g.bottom) > 0.3 * min(o.h, g.h)
        ]
        coluna = [
            gs[k].w
            for k in por_x
            if abs(gs[k].yc - g.yc) < alcance
            and _sobrepoe(gs[k].x0, gs[k].x1, g.x0, g.x1) > 0.3 * min(gs[k].w, g.w)
        ]
        # linha só com traços ou pontos (ex.: "-" em todas as células): tamanho da página
        r_pe = _maiuscula(linha) if linha else 0.0
        r_gir = _maiuscula(coluna) if coluna else 0.0
        pe.append(r_pe if r_pe >= 0.5 * tipico else tipico)
        gir.append(r_gir if r_gir >= 0.5 * tipico else tipico)
    return pe, gir


def _vizinhos(
    gs: Sequence[Glifo],
    ref_pe: Sequence[float],
    ref_gir: Sequence[float],
    numerico: Sequence[bool],
):
    """Vizinhas na mesma linha (de pé) e na mesma coluna (girada), com vão pequeno. Entre
    algarismos o vão aceito é maior: o "1" é estreito e número não tem espaço dentro."""
    hor: list[set[int]] = [set() for _ in gs]
    ver: list[set[int]] = [set() for _ in gs]
    ordem = sorted(range(len(gs)), key=lambda i: gs[i].x0)
    largura = max((g.w for g in gs), default=0.0)
    for k, i in enumerate(ordem):
        a = gs[i]
        for j in ordem[k + 1 :]:
            b = gs[j]
            if b.x0 > a.x1 + largura + 10:
                break
            vao_x = max(b.x0 - a.x1, a.x0 - b.x1)
            vao_y = max(b.top - a.bottom, a.top - b.bottom)
            esp = ESPACO_NUMERO if numerico[i] and numerico[j] else ESPACO
            lim_h = esp * max(ref_pe[i], ref_pe[j])
            lim_v = ESPACO * max(ref_gir[i], ref_gir[j])
            if (
                vao_x <= lim_h
                and vao_y < 0
                and _sobrepoe(a.top, a.bottom, b.top, b.bottom) > 0.25 * min(a.h, b.h)
            ):
                hor[i].add(j)
                hor[j].add(i)
            if (
                vao_y <= lim_v
                and vao_x < 0
                and _sobrepoe(a.x0, a.x1, b.x0, b.x1) > 0.25 * min(a.w, b.w)
            ):
                ver[i].add(j)
                ver[j].add(i)
    return hor, ver


def _componentes(viz: Sequence[set[int]]) -> list[list[int]]:
    visto = [False] * len(viz)
    out = []
    for i in range(len(viz)):
        if visto[i]:
            continue
        pilha, grupo = [i], []
        visto[i] = True
        while pilha:
            k = pilha.pop()
            grupo.append(k)
            for j in viz[k]:
                if not visto[j]:
                    visto[j] = True
                    pilha.append(j)
        out.append(grupo)
    return out


def reconhecer(pecas: Sequence[Peca], modelo: Modelo) -> list[Palavra]:
    """Palavras posicionadas a partir das peças desenhadas de uma página."""
    if not pecas:
        return []
    # traços finos e longos (linhas da tabela, quadros) não são letras
    tipico = statistics.median([max(p.w, p.h) for p in pecas])
    pecas = [
        p
        for p in pecas
        if not (max(p.w, p.h) > 1.8 * tipico and min(p.w, p.h) < 0.2 * max(p.w, p.h))
    ]
    if not pecas:
        return []
    gs = agrupar(pecas)
    ref_pe, ref_gir = _referencias(gs)
    imgs = [imagem(g) for g in gs]
    pe = [
        classificar(imgs[i], gs[i].w / ref_pe[i], gs[i].h / ref_pe[i], modelo, False)
        for i in range(len(gs))
    ]
    numerico = [nome in _NUMERICOS and d <= DIST_MAX for nome, d in pe]
    hor, ver = _vizinhos(gs, ref_pe, ref_gir, numerico)

    def de_pe(i: int) -> tuple[str, float]:
        return pe[i]

    def girada(i: int) -> tuple[str, float]:
        return classificar(imgs[i], gs[i].w / ref_gir[i], gs[i].h / ref_gir[i], modelo, True)

    # orientação: pela vizinhança; letra solta segue as palavras alinhadas com ela (ex. o "/"
    # de "Motor / kW" em título vertical); sem vizinhas, pelo formato
    gir = [False] * len(gs)
    soltas = []
    for i in range(len(gs)):
        if ver[i] and not hor[i]:
            gir[i] = True
        elif not hor[i] and not ver[i]:
            soltas.append(i)
    presas = [k for k in range(len(gs)) if hor[k] or ver[k]]
    for i in soltas:
        a = gs[i]
        em_coluna = em_linha = False
        for k in presas:
            b = gs[k]
            if gir[k] and _sobrepoe(a.x0, a.x1, b.x0, b.x1) > 0.25 * min(a.w, b.w):
                vao = max(b.top - a.bottom, a.top - b.bottom)
                em_coluna |= vao <= _ESPACO_SOLTA * ref_gir[i]
            elif not gir[k] and _sobrepoe(a.top, a.bottom, b.top, b.bottom) > 0.25 * min(a.h, b.h):
                vao = max(b.x0 - a.x1, a.x0 - b.x1)
                em_linha |= vao <= _ESPACO_SOLTA * ref_pe[i]
        if em_coluna != em_linha:
            gir[i] = em_coluna
        else:  # girada só se de pé não for reconhecível
            gir[i] = de_pe(i)[1] > DIST_MAX and girada(i)[1] <= DIST_MAX
    # palavras: vizinhas com a mesma orientação
    viz = [{j for j in (ver[i] if gir[i] else hor[i]) if gir[j] == gir[i]} for i in range(len(gs))]
    palavras: list[Palavra] = []
    for grupo in _componentes(viz):
        g0 = grupo[0]

        def letra(k: int, vertical: bool = gir[g0]) -> str:
            nome, d = girada(k) if vertical else de_pe(k)
            return nome if d <= DIST_MAX else "?"

        if gir[g0]:
            # de baixo para cima; como o pdfplumber, o texto vertical sai invertido
            grupo.sort(key=lambda k: -gs[k].bottom)
            texto = "".join(letra(k) for k in grupo)[::-1]
        else:
            grupo.sort(key=lambda k: gs[k].x0)
            texto = "".join(letra(k) for k in grupo)
        palavras.append(
            Palavra(
                texto,
                min(gs[k].x0 for k in grupo),
                max(gs[k].x1 for k in grupo),
                min(gs[k].top for k in grupo),
                max(gs[k].bottom for k in grupo),
                vertical=gir[g0],
            )
        )
    return palavras
