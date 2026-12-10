"""Altura única do conjunto (C4) — funções puras.

Para os setups de um conjunto e um método (tubo 45° ou tubo horizontal), procura a altura
de fixação comum que **maximiza a menor folga entre todos** — o mesmo critério usado hoje
por caso, aplicado ao mínimo das folgas de todos os setups:

- tubo 45°: altura H do tubo (cota); folga em mm nas ranhuras (0 % e 3 %), e no motor
  único de banco duplo também o curso entre os arcos R1 e R2;
- tubo horizontal: altura do tubo; folga relativa de g e x (1 = meio dos dois cursos).

Faixa admissível = alturas em que **todos** têm folga ≥ 0. Sem faixa, a resposta mostra a
altura de menor prejuízo e, por setup, quanto falta.

Motor sozinho no banco 2 (par com dois motores): posicionado a partir de O2, que fica
`deslocamento_y` acima de O1 — equivale ao mesmo cálculo com a laje/piso
`deslocamento_y` mais abaixo do centro dos raios.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from tensorcad import banco_duplo as bd
from tensorcad import projeto as pj
from tensorcad import tubo_horizontal as th

Metodo = Literal["45", "horizontal"]
Funcao = Callable[[float], float]


@dataclass(frozen=True)
class ItemConjunto:
    """Um setup do conjunto já ligado ao motor e à chapa."""

    nome: str
    posicao: str  # simples, banco1, banco2 (motor sozinho no banco 2) ou duplo
    folga: Funcao  # folga do setup na altura (≥ 0 atende)
    dominio: tuple[float, float]  # alturas em que há solução geométrica
    altura_propria: float | None  # recomendada do setup sozinho (referência)
    folga_propria: float | None = None  # folga do setup sozinho na altura própria
    # detalhes em mm na altura (só apresentação; não entra no critério)
    detalhe: Callable[[float], dict[str, Any]] | None = None


@dataclass(frozen=True)
class FolgaSetup:
    nome: str
    posicao: str
    folga: float | None  # na altura do conjunto (None = sem solução nessa altura)
    altura_propria: float | None
    folga_propria: float | None  # < 0: o setup não cabe nem sozinho
    limitante: bool
    detalhe: dict[str, Any] | None = None  # mm na altura do conjunto (horizontal)


@dataclass(frozen=True)
class ResultadoAltura:
    metodo: Metodo
    altura: float | None
    folga_minima: float | None
    faixas: tuple[tuple[float, float], ...]
    por_setup: tuple[FolgaSetup, ...]
    ok: bool
    mensagem: str


# --------------------------------------------------------------------------- itens


def item_45(
    nome: str,
    posicao: str,
    e: pj.EntradaCaso,
    cfg: pj.ConfigProjeto,
    banco2: bd.ConfigBancoDuplo | None = None,
) -> ItemConjunto:
    """Setup no tubo 45°. `posicao == "banco2"`: R_min/R_max são raios a partir de O2.
    `banco2` (motor único de banco duplo): o curso entre os arcos entra na folga."""
    if posicao == "banco2":
        desloc = banco2.deslocamento_y if banco2 else bd.DESLOCAMENTO_Y_PADRAO
        cfg = replace(cfg, y_piso=cfg.y_piso + desloc)
        banco2 = None
    restricao = bd.curso_minimo(banco2, e, cfg) if banco2 is not None else None
    dom = pj._dominio(e, cfg)
    assert dom is not None
    otimo = pj.cota_max_margem(e, cfg, restricao=restricao)
    return ItemConjunto(
        nome,
        posicao,
        lambda H: pj._margem_conjunta(e, cfg, H, restricao),
        dom,
        None if otimo is None else otimo[0],
        None if otimo is None else otimo[1],
    )


def item_horizontal(
    nome: str,
    posicao: str,
    e: th.EntradaTH,
    par: th.ParametrosTH,
    deslocamento_y: float = bd.DESLOCAMENTO_Y_PADRAO,
) -> ItemConjunto:
    """Setup no tubo horizontal. `posicao == "banco2"`: raios a partir de O2 (laje
    `deslocamento_y` mais abaixo de O2 do que de O1)."""
    if posicao == "banco2":
        par = replace(par, y_laje=par.y_laje + deslocamento_y)
        e = replace(e, banco2=None)
    if th.x_max(par, e.motor) <= 0:
        return ItemConjunto(nome, posicao, lambda _a: -math.inf, (0.0, 0.0), None)
    lo, hi = th.dominio_altura(par, e)
    f = lambda a: th._avaliacao(par, e, a)  # noqa: E731
    alt, val = th._maximo(f, lo, hi)
    det = lambda a: detalhe_horizontal(par, e, a)  # noqa: E731
    if val == -math.inf:
        return ItemConjunto(nome, posicao, f, (lo, hi), None, None, det)
    return ItemConjunto(nome, posicao, f, (lo, hi), alt, val, det)


TENSOES = ("0 %", "3 %")


def detalhe_horizontal(par: th.ParametrosTH, e: th.EntradaTH, altura: float) -> dict[str, Any]:
    """Na altura dada, por tensão (0 % e 3 %): g e x em mm e as folgas em mm
    (porca: min(g − g_min, g_max − g); curso no tubo: min(x, x_max − x)), com a tensão
    que limita. Só apresentação: a altura continua escolhida pela folga relativa (P19)."""
    pos = [th.posicao(par, e.motor, R, altura, b2) for R, b2 in th._tensoes(e)]

    def menor(campo: str) -> tuple[float | None, str | None]:
        vals = [(getattr(p, campo), t) for p, t in zip(pos, TENSOES, strict=True)]
        vals = [(v, t) for v, t in vals if v is not None]
        return min(vals) if vals else (None, None)

    fg, tg = menor("folga_g")
    fx, tx = menor("folga_x")
    xm = th.x_max(par, e.motor)
    return {
        "g": [p.g for p in pos],
        "x": [p.x for p in pos],
        "folga_porca": fg,
        "tensao_porca": tg,
        "folga_x": fx,
        "tensao_x": tx,
        "x_max": xm,
        "meio_curso_g": (par.g_max - par.g_min) / 2,
        "meio_curso_x": xm / 2,
    }


# --------------------------------------------------------------------------- conjunto


def resolver(metodo: Metodo, itens: Sequence[ItemConjunto]) -> ResultadoAltura:
    """Altura comum que maximiza a menor folga entre todos os setups."""
    if not itens:
        return ResultadoAltura(metodo, None, None, (), (), False, "nenhum setup para calcular")
    lo = max(i.dominio[0] for i in itens)
    hi = min(i.dominio[1] for i in itens)

    def por_setup(altura: float | None, menor: float | None) -> tuple[FolgaSetup, ...]:
        out = []
        for i in itens:
            v = None if altura is None else i.folga(altura)
            v = None if v is None or v == -math.inf else v
            lim = v is not None and menor is not None and abs(v - menor) < 1e-6
            det = None if altura is None or i.detalhe is None or v is None else i.detalhe(altura)
            out.append(
                FolgaSetup(i.nome, i.posicao, v, i.altura_propria, i.folga_propria, lim, det)
            )
        return tuple(out)

    if lo >= hi:
        return ResultadoAltura(
            metodo,
            None,
            None,
            (),
            por_setup(None, None),
            False,
            "os setups não têm altura em comum com solução geométrica (raios muito "
            "diferentes): separe o conjunto ou revise as correias",
        )
    f = lambda a: min(i.folga(a) for i in itens)  # noqa: E731
    altura, menor = th._maximo(f, lo, hi)
    if menor == -math.inf:
        return ResultadoAltura(
            metodo,
            None,
            None,
            (),
            por_setup(None, None),
            False,
            "sem altura em comum com solução para todos os setups",
        )
    faixas = tuple(th._faixas(f, lo, hi))
    itens_folga = por_setup(altura, menor)
    if faixas:
        msg = f"altura única admissível em {len(faixas)} faixa(s)"
    else:
        faltam = ", ".join(
            f"{s.nome} ({f'{s.folga:.2f}'.replace('.', ',')})"
            for s in itens_folga
            if s.folga is not None and s.folga < 0
        )
        msg = f"nenhuma altura atende todos os setups; na melhor altura faltam: {faltam}"
    return ResultadoAltura(metodo, altura, menor, faixas, itens_folga, bool(faixas), msg)
