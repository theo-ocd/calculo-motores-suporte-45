"""Respostas JSON da interface web (funções sobre a base carregada, sem I/O de rede)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import tensorcad
from tensorcad import ajustes as ajustes_mod
from tensorcad import banco_duplo, correia, desenho, desenho_th
from tensorcad import tubo_horizontal as th
from tensorcad.loader import BaseDados, Padroes, carregar_parametros_th, carregar_transmissao
from tensorcad.models import Origem
from tensorcad.planilha_projeto import config_do_centro
from tensorcad.projeto import (
    X_TUBO_PADRAO,
    Y_PISO_PADRAO,
    ConfigProjeto,
    EntradaCaso,
    Posicao,
    ResultadoProjeto,
    resolver_caso,
)

FAIXA_CARCACAS = (160, 250)

# Status exibidos na interface
OK, PARCIAL, ERRO = "ok", "parcial", "erro"

CAMPOS_CHAPA = ajustes_mod.CAMPOS_CHAPA
CAMPOS_MOTOR = ajustes_mod.CAMPOS_MOTOR


class ErroEntrada(ValueError):
    """Entradas inválidas: {campo: mensagem}."""

    def __init__(self, erros: dict[str, str]) -> None:
        self.erros = erros
        super().__init__("; ".join(f"{k}: {v}" for k, v in erros.items()))


@dataclass
class Contexto:
    """Dados carregados pelo servidor. Distâncias ao centro dos raios são fixas."""

    base: BaseDados
    padroes: Padroes
    dir_dados: Path
    dir_padroes: Path
    faixa: tuple[int, int] = FAIXA_CARCACAS
    y_piso: float = Y_PISO_PADRAO
    x_tubo: float = X_TUBO_PADRAO
    dy_banco2: float = banco_duplo.DESLOCAMENTO_Y_PADRAO  # O2 acima de O (banco duplo)


def _numero(carcaca: str) -> int | None:
    m = re.match(r"\d+", carcaca)
    return int(m.group(0)) if m else None


def saude(ctx: Contexto) -> dict[str, Any]:
    return {
        "status": "ok",
        "versao": tensorcad.__version__,
        "dados": str(ctx.dir_dados),
        "padroes": str(ctx.dir_padroes),
        "avisos": len(ctx.base.avisos) + len(ctx.padroes.avisos),
        "erros_chapas": len(ctx.padroes.erros),
        "faixa": list(ctx.faixa),
        "fixos": {"y_piso": ctx.y_piso, "x_tubo": ctx.x_tubo, "dy_banco2": ctx.dy_banco2},
    }


def _status_chapa(ctx: Contexto, numero: int) -> tuple[str, str | None, str]:
    """(status, chapa_id, detalhe) com status ok | parcial | erro."""
    chave = str(numero)
    if chave in ctx.padroes.com_erro:
        return ERRO, None, "erro na tabela de chapas: " + "; ".join(ctx.padroes.com_erro[chave])
    chapa = ctx.padroes.chapa_para(chave)
    if chapa is None:
        if chave in ctx.padroes.a_preencher:
            return ERRO, None, "medidas da chapa a preencher"
        return ERRO, None, "carcaça ausente da tabela de chapas"
    rs = [r for r in ctx.padroes.ranhuras if r.chapa_id == chapa.chapa_id]
    faltam = []
    if chapa.origem is not Origem.MEDIDO:
        faltam.append(f"origem {chapa.origem.value}")
    if any(r.d_ini is None or r.d_fim is None for r in rs):
        faltam.append("comprimento das ranhuras / vão")
    if faltam:
        return PARCIAL, chapa.chapa_id, "pendente: " + ", ".join(faltam)
    return OK, chapa.chapa_id, "medidas completas"


def carcacas(ctx: Contexto) -> list[dict[str, Any]]:
    """Carcaças da faixa do projeto presentes na planilha (motores e/ou chapas)."""
    lo, hi = ctx.faixa
    motores: dict[int, list[dict[str, Any]]] = {}
    for m in ctx.base.motores.values():
        n = _numero(m.carcaca)
        if n is not None and lo <= n <= hi:
            motores.setdefault(n, []).append(
                {"motor_id": m.motor_id, "carcaca": m.carcaca, "H": m.H, "A": m.A, "K": m.K}
            )
    numeros = set(motores)
    for txt in [*ctx.padroes.a_preencher, *ctx.padroes.com_erro]:
        n = _numero(txt)
        if n is not None and lo <= n <= hi:
            numeros.add(n)
    for ch in ctx.padroes.chapas.values():
        for txt in ch.carcacas_compat:
            n = _numero(txt)
            if n is not None and lo <= n <= hi:
                numeros.add(n)
    out = []
    for n in sorted(numeros):
        status, chapa_id, detalhe = _status_chapa(ctx, n)
        lista = sorted(motores.get(n, []), key=lambda d: d["motor_id"])
        if status != ERRO and not lista:
            status, detalhe = ERRO, "nenhum motor cadastrado para a carcaça"
        linha = ctx.padroes.linhas.get(str(n)) if chapa_id else None
        out.append(
            {
                "carcaca": str(n),
                "status": status,
                "chapa": chapa_id,
                "detalhe": detalhe,
                "motores": lista,
                "calculavel": status != ERRO,
                # tubo horizontal: só depende de haver motor (não usa a chapa do 45°)
                "status_horizontal": OK if lista else ERRO,
                "detalhe_horizontal": (
                    f"{len(lista)} motor(es) no catálogo" if lista else "nenhum motor cadastrado"
                ),
                "calculavel_horizontal": bool(lista),
                "dimensoes_chapa": (
                    {c: getattr(linha, c) for c, _, _ in CAMPOS_CHAPA} if linha else None
                ),
            }
        )
    return out


def campos(_ctx: Contexto) -> dict[str, Any]:
    """Metadados dos campos editáveis (rótulos e unidades)."""

    def lista(cs: tuple[tuple[str, str, str], ...]) -> list[dict[str, str]]:
        return [{"campo": c, "rotulo": r, "unidade": u} for c, r, u in cs]

    return {"chapa": lista(CAMPOS_CHAPA), "motor": lista(CAMPOS_MOTOR)}


# --------------------------------------------------------------------------- cálculo


def _num(
    corpo: dict[str, Any],
    campo: str,
    erros: dict[str, str],
    *,
    obrigatorio: bool,
    positivo: bool = False,
) -> float | None:
    v = corpo.get(campo)
    if v is None or (isinstance(v, str) and not v.strip()):
        if obrigatorio:
            erros[campo] = "obrigatório"
        return None
    try:
        x = float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        erros[campo] = "número inválido"
        return None
    if not math.isfinite(x):
        erros[campo] = "número inválido"
        return None
    if positivo and x <= 0:
        erros[campo] = "deve ser maior que zero"
        return None
    return x


def _posicao(p: Posicao) -> dict[str, Any]:
    return {
        "R": p.R,
        "cota": p.cota,
        "status": p.status.value,
        "s": p.s,
        "d_motor": p.d_motor,
        "Cx": p.Cx,
        "Cy": p.Cy,
        "folga_neg": p.folga_neg,
        "folga_pos": p.folga_pos,
        "margem": p.margem,
        "mensagens": list(p.mensagens),
    }


def _par(par: tuple[Posicao, Posicao] | None) -> list[dict[str, Any]] | None:
    return None if par is None else [_posicao(p) for p in par]


def serializar(r: ResultadoProjeto) -> dict[str, Any]:
    e = r.entrada
    rs = e.ranhuras
    return {
        "caso_id": e.caso_id,
        "status": r.status.value,
        "mensagem": r.mensagem,
        "motor": {
            "motor_id": e.motor.motor_id,
            "carcaca": e.motor.carcaca,
            "H": e.motor.H,
            "A": e.motor.A,
            "K": e.motor.K,
        },
        "chapa": {
            "chapa_id": e.chapa.chapa_id,
            "origem": e.chapa.origem.value,
            "theta_deg": e.chapa.theta_deg,
            "comprimento": e.chapa.comprimento,
            "dx_L_tubo": e.chapa.dx_L,
            "dy_L_tubo": e.chapa.cota_L_tubo,
            "ranhura1_d_fim": -rs[1].u_ini if 1 in rs and rs[1].u_ini is not None else None,
            "ranhura2_d_ini": -rs[2].u_fim if 2 in rs and rs[2].u_fim is not None else None,
        },
        "h": r.h,
        "R_min": e.R_min,
        "R_max": e.R_max,
        "cota_informada": e.cota_informada,
        "faixas_cota": [list(f) for f in r.faixas_cota],
        "cota_recomendada": r.cota_recomendada,
        "margem_recomendada": r.margem_recomendada,
        "em_recomendada": _par(r.em_recomendada),
        "em_informada": _par(r.em_informada),
    }


def _ler_banco_duplo(
    ctx: Contexto, bruto: Any, erros: dict[str, str]
) -> banco_duplo.ConfigBancoDuplo | None:
    """{"ativo": bool, "R2_min", "R2_max"} (raios do banco 2); None se desligado."""
    if bruto is None:
        return None
    if not isinstance(bruto, dict):
        erros["banco_duplo"] = "esperado um objeto"
        return None
    if not bruto.get("ativo"):
        return None
    sub: dict[str, str] = {}
    r2_min = _num(bruto, "R2_min", sub, obrigatorio=True, positivo=True)
    r2_max = _num(bruto, "R2_max", sub, obrigatorio=True, positivo=True)
    if r2_min is not None and r2_max is not None and r2_min > r2_max:
        sub["R2_max"] = "R2_max deve ser maior ou igual a R2_min"
    erros.update({f"banco_duplo.{k}": v for k, v in sub.items()})
    if sub or r2_min is None or r2_max is None:
        return None
    return banco_duplo.ConfigBancoDuplo(r2_min, r2_max, ctx.dy_banco2)


def _banco_duplo(av: banco_duplo.AvaliacaoBancoDuplo) -> dict[str, Any]:
    return {
        "deslocamento_y": av.config.deslocamento_y,
        "R2_min": av.config.R2_min,
        "R2_max": av.config.R2_max,
        "H": av.H,
        "ok": av.ok,
        "avisos": list(av.avisos),
        "posicoes": [
            {
                "rotulo": q.rotulo,
                "R1": q.R1,
                "R2": q.R2,
                "dist_O2": q.dist_O2,
                "folga_R2": q.folga_R2,
                "d_R1": -q.s_R1,
                "d_R2": None if q.s_R2 is None else -q.s_R2,
                "curso": q.curso,
                "dentro": q.dentro,
            }
            for q in av.posicoes
        ],
    }


def _ler_centro(corpo: dict[str, Any], bd: Any, erros: dict[str, str]) -> str:
    """Centro dos raios R_min/R_max: "O1" (padrão) ou "O2" (motor sozinho no banco 2)."""
    centro = str(corpo.get("centro") or "O1")
    if centro not in ("O1", "O2"):
        erros["centro"] = "use O1 ou O2"
        return "O1"
    if centro == "O2" and bd is not None:
        erros["centro"] = "caso a partir de O2 não usa o tensionamento para banco duplo"
    return centro


def _rotular_o2(des: dict[str, Any] | None, dy: float) -> dict[str, Any] | None:
    """Desenho de um caso a partir de O2: o centro dos raios desenhado é O2."""
    if des:
        for prim in des.get("primitivas", []):
            if prim.get("id") == "O1":
                prim["id"] = "O2"
                prim["rotulo"] = f"O2 — centro dos raios (banco 2; O1 fica {dy:g} abaixo)"
    return des


def _entrada_45(
    ctx: Contexto, corpo: dict[str, Any], erros: dict[str, str], pre: str = ""
) -> tuple[EntradaCaso, ConfigProjeto, str, Any, Any, dict, dict] | None:
    """Entrada de um caso do tubo 45° (sem a cota): (entrada, cfg do centro, centro, banco
    duplo, linha da chapa, ajustes da chapa, ajustes do motor). Erros com o prefixo `pre`."""
    sub: dict[str, str] = {}
    carc = str(corpo.get("carcaca") or "").strip()
    info = {c["carcaca"]: c for c in carcacas(ctx)}.get(carc)
    if not carc:
        sub["carcaca"] = "obrigatório"
    elif info is None:
        sub["carcaca"] = f"carcaça {carc} fora da faixa ou ausente da planilha"
    elif not info["calculavel"]:
        sub["carcaca"] = info["detalhe"]
    r_min = _num(corpo, "R_min", sub, obrigatorio=True, positivo=True)
    r_max = _num(corpo, "R_max", sub, obrigatorio=True, positivo=True)
    if r_min is not None and r_max is not None and r_min > r_max:
        sub["R_max"] = "R_max deve ser maior ou igual a R_min"
    aj_chapa, aj_motor = ajustes_mod.ler(corpo.get("ajustes"), sub)
    bd = _ler_banco_duplo(ctx, corpo.get("banco_duplo"), sub)
    centro = _ler_centro(corpo, bd, sub)
    motor = None
    if info is not None and info["calculavel"]:
        ids = [m["motor_id"] for m in info["motores"]]
        motor_id = str(corpo.get("motor_id") or ids[0])
        if motor_id not in ids:
            sub["motor_id"] = f"motor {motor_id} não pertence à carcaça {carc}"
        else:
            motor = ctx.base.motores[motor_id]
    if not sub:
        assert motor is not None
        linha, motor = ajustes_mod.aplicar(ctx.padroes.linhas[carc], motor, aj_chapa, aj_motor, sub)
    erros.update({f"{pre}{k}": v for k, v in sub.items()})
    if sub:
        return None
    assert motor is not None and r_min is not None and r_max is not None
    chapa, ranhuras = linha.como_padrao()
    entrada = EntradaCaso(
        str(corpo.get("caso_id") or "caso"),
        motor,
        chapa,
        {r.ranhura_n: r.como_ranhura(motor.carcaca) for r in ranhuras},
        r_min,
        r_max,
    )
    cfg = config_do_centro(
        ConfigProjeto(y_piso=ctx.y_piso, x_tubo=ctx.x_tubo), centro, ctx.dy_banco2
    )
    return entrada, cfg, centro, bd, linha, aj_chapa, aj_motor


def _altura_par(res: Any, informada: float | None, par_id: str) -> dict[str, Any]:
    """H do par de casos (banco duplo com 2 motores): comum aos dois."""
    folgas = {f.nome: f.folga for f in res.por_setup}
    return {
        "caso_par": par_id,
        "altura": informada if informada is not None else res.altura,
        "informada": informada is not None,
        "ok": res.ok,
        "faixas": [list(f) for f in res.faixas],
        "folga_minima": res.folga_minima,
        "folgas": folgas,
        "mensagem": res.mensagem,
    }


def calcular(ctx: Contexto, corpo: dict[str, Any]) -> dict[str, Any]:
    """Entradas: carcaca, motor_id (opcional), R_min, R_max, cota (opcional), caso_id,
    centro (O1/O2), banco_duplo (opcional: ativo, R2_min, R2_max) e par (opcional).

    `par`: o outro caso do banco duplo com 2 motores (carcaca, motor_id, R_min, R_max,
    centro, ajustes, caso_id). Os dois ficam na mesma H: sem cota informada, a H que
    maximiza a menor folga dos dois (como a altura única do conjunto)."""
    from tensorcad import altura_conjunto as ac

    if not isinstance(corpo, dict):
        raise ErroEntrada({"(corpo)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    cota = _num(corpo, "cota", erros, obrigatorio=False)
    lido = _entrada_45(ctx, corpo, erros)
    par_bruto = corpo.get("par")
    lido_par = None
    if par_bruto is not None:
        if not isinstance(par_bruto, dict):
            erros["par"] = "esperado um objeto"
        elif lido is not None and lido[3] is not None:
            erros["par"] = "banco duplo com 2 motores não usa o motor único entre os arcos"
        else:
            lido_par = _entrada_45(ctx, {**par_bruto, "banco_duplo": None}, erros, "par.")
            if lido_par is not None and lido is not None and lido_par[2] == lido[2]:
                erros["par.centro"] = "os dois motores do par precisam de centros diferentes"
    if erros:
        raise ErroEntrada(erros)
    assert lido is not None
    entrada, cfg, centro, bd, linha, aj_chapa, aj_motor = lido
    altura_par = None
    if lido_par is not None:
        ent_p, cfg_p = lido_par[0], lido_par[1]
        res = ac.resolver(
            "45",
            [
                ac.item_45(entrada.caso_id, "simples", entrada, cfg),
                ac.item_45(ent_p.caso_id, "simples", ent_p, cfg_p),
            ],
        )
        altura_par = _altura_par(res, cota, ent_p.caso_id)
        if cota is None:
            cota = res.altura
    entrada = replace(entrada, cota_informada=cota)
    if bd is None:
        r, av = resolver_caso(entrada, cfg), None
    else:
        r, av = banco_duplo.resolver(bd, entrada, cfg)
    des = desenho.gerar(r, cfg, av)
    return {
        **serializar(r),
        "centro": centro,
        "banco_duplo": None if av is None else _banco_duplo(av),
        "altura_par": altura_par,
        "desenho": _rotular_o2(des, ctx.dy_banco2) if centro == "O2" else des,
        "ajustes_aplicados": {"chapa": aj_chapa, "motor": aj_motor},
        "dimensoes_chapa": {c: getattr(linha, c) for c, _, _ in CAMPOS_CHAPA},
    }


# --------------------------------------------------------------------------- tubo horizontal


def _posicao_th(p: th.PosicaoTH) -> dict[str, Any]:
    return {
        "R": p.R,
        "altura_tubo": p.altura_tubo,
        "status": p.status.value,
        "g": p.g,
        "x": p.x,
        "y_motor": p.y_motor,
        "folga_g": p.folga_g,
        "folga_x": p.folga_x,
        "folga_rel": p.folga_rel,
        "margem": p.margem,
        "R2": p.R2,
        "dist_O2": p.dist_O2,
        "folga_R2": p.folga_R2,
        "mensagens": list(p.mensagens),
    }


def _par_th(par: tuple[th.PosicaoTH, th.PosicaoTH] | None) -> list[dict[str, Any]] | None:
    return None if par is None else [_posicao_th(p) for p in par]


def _ler_g_manual(
    bruto: Any, altura: float | None, erros: dict[str, str]
) -> tuple[float | None, float | None] | None:
    """[g 0 %, g 3 %] (cada um número ou null). Só vale com a altura do tubo informada."""
    if bruto is None or (isinstance(bruto, list) and all(v in (None, "") for v in bruto)):
        return None
    if not isinstance(bruto, list) or len(bruto) != 2:
        erros["g_manual"] = "esperado [g 0 %, g 3 %]"
        return None
    if altura is None:
        erros["g_manual"] = "o ajuste manual de g exige a altura do tubo informada"
        return None
    sub: dict[str, str] = {}
    vals = tuple(_num({"g": v}, "g", sub, obrigatorio=False) for v in bruto)
    if sub:
        erros["g_manual"] = "g deve ser número"
        return None
    return vals[0], vals[1]


def _entrada_th(
    ctx: Contexto,
    corpo: dict[str, Any],
    erros: dict[str, str],
    comp: float | None,
    invertido: bool,
    pre: str = "",
) -> tuple[th.EntradaTH, th.ParametrosTH, str] | None:
    """Entrada de um caso do tubo horizontal (sem altura nem g manual): (entrada,
    parâmetros do centro, centro). Erros com o prefixo `pre`."""
    sub: dict[str, str] = {}
    carc = str(corpo.get("carcaca") or "").strip()
    info = {c["carcaca"]: c for c in carcacas(ctx)}.get(carc)
    if not carc:
        sub["carcaca"] = "obrigatório"
    elif info is None or not info["calculavel_horizontal"]:
        sub["carcaca"] = f"carcaça {carc} sem motor no catálogo"
    r_min = _num(corpo, "R_min", sub, obrigatorio=True, positivo=True)
    r_max = _num(corpo, "R_max", sub, obrigatorio=True, positivo=True)
    if r_min is not None and r_max is not None and r_min > r_max:
        sub["R_max"] = "R_max deve ser maior ou igual a R_min"
    bd = _ler_banco_duplo(ctx, corpo.get("banco_duplo"), sub)
    centro = _ler_centro(corpo, bd, sub)
    motor = None
    if info is not None and info["calculavel_horizontal"]:
        ids = [m["motor_id"] for m in info["motores"]]
        motor_id = str(corpo.get("motor_id") or ids[0])
        if motor_id not in ids:
            sub["motor_id"] = f"motor {motor_id} não pertence à carcaça {carc}"
        else:
            motor = ctx.base.motores[motor_id]
    erros.update({f"{pre}{k}": v for k, v in sub.items()})
    if sub or comp is None:
        return None
    assert motor is not None and r_min is not None and r_max is not None
    try:
        fixos = carregar_parametros_th(ctx.dir_padroes)
    except FileNotFoundError:
        fixos = {}
    par = th.ParametrosTH(
        comprimento_tubo=comp,
        invertido=invertido,
        x_linha=ctx.x_tubo,
        y_laje=ctx.y_piso + (ctx.dy_banco2 if centro == "O2" else 0.0),
        **fixos,
    )
    e = th.EntradaTH(str(corpo.get("caso_id") or "caso"), motor, r_min, r_max, None, bd, None)
    return e, par, centro


def calcular_horizontal(ctx: Contexto, corpo: dict[str, Any]) -> dict[str, Any]:
    """Layout tubo horizontal. Entradas: carcaca, motor_id (opcional), R_min, R_max,
    comprimento_tubo, altura_tubo (opcional), invertido, banco_duplo (opcional), caso_id,
    centro (O1/O2) e par (opcional: o outro caso do banco duplo com 2 motores, na mesma
    altura do tubo; ver `calcular`)."""
    from tensorcad import altura_conjunto as ac

    if not isinstance(corpo, dict):
        raise ErroEntrada({"(corpo)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    comp = _num(corpo, "comprimento_tubo", erros, obrigatorio=True, positivo=True)
    altura = _num(corpo, "altura_tubo", erros, obrigatorio=False)
    g_manual = _ler_g_manual(corpo.get("g_manual"), altura, erros)
    invertido = bool(corpo.get("invertido"))
    lido = _entrada_th(ctx, corpo, erros, comp, invertido)
    par_bruto = corpo.get("par")
    lido_par = None
    if par_bruto is not None:
        if not isinstance(par_bruto, dict):
            erros["par"] = "esperado um objeto"
        elif lido is not None and lido[0].banco2 is not None:
            erros["par"] = "banco duplo com 2 motores não usa o motor único entre os arcos"
        else:
            lido_par = _entrada_th(
                ctx, {**par_bruto, "banco_duplo": None}, erros, comp, invertido, "par."
            )
            if lido_par is not None and lido is not None and lido_par[2] == lido[2]:
                erros["par.centro"] = "os dois motores do par precisam de centros diferentes"
    if erros:
        raise ErroEntrada(erros)
    assert lido is not None
    e, par, centro = lido
    altura_par = None
    if lido_par is not None:
        e_p, par_p, _ = lido_par
        res = ac.resolver(
            "horizontal",
            [
                ac.item_horizontal(e.caso_id, "simples", e, par),
                ac.item_horizontal(e_p.caso_id, "simples", e_p, par_p),
            ],
        )
        altura_par = _altura_par(res, altura, e_p.caso_id)
        if altura is None:
            altura = res.altura
    e = replace(e, altura_informada=altura, g_manual=g_manual)
    motor, bd = e.motor, e.banco2
    r = th.resolver(par, e)
    return {
        "layout": "horizontal",
        "caso_id": e.caso_id,
        "status": r.status.value,
        "mensagem": r.mensagem,
        "motor": {"motor_id": motor.motor_id, "carcaca": motor.carcaca, "H": motor.H, "A": motor.A},
        "invertido": par.invertido,
        "comprimento_tubo": par.comprimento_tubo,
        "x_max": r.x_max,
        "R_min": e.R_min,
        "R_max": e.R_max,
        "altura_informada": altura,
        "g_manual": None if g_manual is None else list(g_manual),
        "faixas_altura": [list(f) for f in r.faixas_altura],
        "altura_recomendada": r.altura_recomendada,
        "margem_recomendada": r.margem_recomendada,
        "em_recomendada": _par_th(r.em_recomendada),
        "em_informada": _par_th(r.em_informada),
        "banco_duplo": None
        if bd is None
        else {"R2_min": bd.R2_min, "R2_max": bd.R2_max, "deslocamento_y": bd.deslocamento_y},
        "centro": centro,
        "altura_par": altura_par,
        "desenho": _rotular_o2(desenho_th.gerar(r), ctx.dy_banco2)
        if centro == "O2"
        else desenho_th.gerar(r),
    }


# --------------------------------------------------------------------------- setups (S2)

FORMATO_SETUPS = "tensorcad-setups"
VERSAO_SETUPS = 1
# padrão se a tabela não estiver disponível (data/padrao/transmissao.csv)
TRANSMISSAO_PADRAO = {
    "polia_maquina": [355.0],
    "polia_motor": [
        125.0,
        132.0,
        140.0,
        150.0,
        160.0,
        170.0,
        180.0,
        190.0,
        200.0,
        212.0,
        224.0,
        236.0,
        250.0,
        280.0,
    ],
    "rpm_motor": [900.0, 1200.0, 1800.0, 3600.0],
}


def transmissao(ctx: Contexto) -> dict[str, list[float]]:
    """Listas da tela de setups: polias da máquina e do motor e rpm do motor (WEG 60 Hz e,
    derivada dela, 50 Hz)."""
    from tensorcad.conjunto import rpms_motor

    try:
        listas = dict(carregar_transmissao(ctx.dir_padroes))
    except FileNotFoundError:
        listas = dict(TRANSMISSAO_PADRAO)
    listas["rpm_motor_50"] = rpms_motor(50, listas["rpm_motor"])
    return listas


def _rpm_valido(rpm: float, listas: dict[str, list[float]], hz: float | None = None) -> bool:
    """rpm na lista WEG da frequência (as duas, sem frequência)."""
    from tensorcad.conjunto import FREQUENCIAS, rpms_motor

    return any(
        abs(rpm - r) < 1e-6
        for f in ((hz,) if hz else FREQUENCIAS)
        for r in rpms_motor(f, listas["rpm_motor"])
    )


def _correia(
    bruto: dict[str, Any], listas: dict[str, list[float]], erros: dict[str, str], pre: str = ""
) -> correia.Correia | None:
    sub: dict[str, str] = {}
    D = _num(bruto, "polia_maquina", sub, obrigatorio=True, positivo=True)
    d = _num(bruto, "polia_motor", sub, obrigatorio=True, positivo=True)
    L = _num(bruto, "correia", sub, obrigatorio=True, positivo=True)
    if d is not None and d not in listas["polia_motor"]:
        sub["polia_motor"] = "fora da lista de polias do motor"
    c = None
    if not sub:
        assert D is not None and d is not None and L is not None
        c = correia.Correia(D, d, L)
        try:
            correia.distancia_eixos(c)
        except ValueError as exc:
            sub["correia"] = str(exc)
            c = None
    erros.update({f"{pre}{k}": v for k, v in sub.items()})
    return c


def setup(ctx: Contexto, corpo: dict[str, Any]) -> dict[str, Any]:
    """Valida e calcula um setup: R_min (0 %), R_info (2 %), R_max (3 %), rpm e sufixo.

    Entradas: id, nome, polia_maquina, polia_motor, correia, rpm_motor e, opcional,
    banco2 {polia_maquina, polia_motor, correia} (mesmo rpm do motor)."""
    if not isinstance(corpo, dict):
        raise ErroEntrada({"(corpo)": "esperado um objeto JSON"})
    listas = transmissao(ctx)
    erros: dict[str, str] = {}
    nome = str(corpo.get("nome") or "").strip()
    if not nome:
        erros["nome"] = "o setup precisa de um nome"
    rpm = _num(corpo, "rpm_motor", erros, obrigatorio=True, positivo=True)
    if rpm is not None and not _rpm_valido(rpm, listas):
        erros["rpm_motor"] = "fora da lista de rpm (WEG 60 Hz ou 50 Hz)"
    c1 = _correia(corpo, listas, erros)
    b2 = corpo.get("banco2")
    c2 = None
    if b2 is not None:
        if not isinstance(b2, dict):
            erros["banco2"] = "esperado um objeto"
        else:
            c2 = _correia(b2, listas, erros, "banco2.")
    if erros:
        raise ErroEntrada(erros)
    assert c1 is not None and rpm is not None
    r1 = correia.raios(c1)
    out: dict[str, Any] = {
        "id": str(corpo.get("id") or "").strip() or None,
        "nome": nome,
        "polia_maquina": c1.polia_maquina,
        "polia_motor": c1.polia_motor,
        "correia": c1.comprimento,
        "rpm_motor": rpm,
        "rpm_maquina": correia.rpm_maquina(rpm, c1),
        "sufixo": correia.sufixo(c1),
        "R_min": r1.R_min,
        "R_info": r1.R_info,
        "R_max": r1.R_max,
        "banco2": None,
    }
    if isinstance(corpo.get("conjunto"), dict):  # origem no PDF (setups em conjunto)
        out["conjunto"] = corpo["conjunto"]
    if c2 is not None:
        r2 = correia.raios(c2)
        out["banco2"] = {
            "polia_maquina": c2.polia_maquina,
            "polia_motor": c2.polia_motor,
            "correia": c2.comprimento,
            "rpm_maquina": correia.rpm_maquina(rpm, c2),
            "R2_min": r2.R_min,
            "R2_info": r2.R_info,
            "R2_max": r2.R_max,
        }
    return out


def biblioteca(ctx: Contexto, corpo: Any) -> dict[str, Any]:
    """Confere e recalcula uma biblioteca de setups (arquivo tensorcad-setups)."""
    if not isinstance(corpo, dict):
        raise ErroEntrada({"(biblioteca)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    if corpo.get("formato") != FORMATO_SETUPS:
        erros["formato"] = f"esperado '{FORMATO_SETUPS}'"
    if corpo.get("versao") != VERSAO_SETUPS:
        erros["versao"] = f"versão suportada: {VERSAO_SETUPS}"
    lista = corpo.get("setups")
    if not isinstance(lista, list):
        erros["setups"] = "esperada uma lista de setups"
    if erros:
        raise ErroEntrada(erros)
    out = []
    for i, s in enumerate(lista):
        try:
            out.append(setup(ctx, s))
        except ErroEntrada as exc:
            erros.update({f"setups[{i}].{k}": v for k, v in exc.erros.items()})
    nomes = [s["nome"].lower() for s in out]
    if not erros and len(set(nomes)) != len(nomes):
        erros["setups"] = "nomes de setup repetidos"
    if erros:
        raise ErroEntrada(erros)
    return {"formato": FORMATO_SETUPS, "versao": VERSAO_SETUPS, "setups": out}


# --------------------------------------------------------------------------- projeto (W4)

FORMATO_PROJETO = "tensorcad-projeto"
VERSAO_PROJETO = 1
# opções de layout do projeto (T1); arquivos sem o campo são do tubo inclinado 45°
LAYOUTS = ("inclinado_45", "horizontal")
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def validar_projeto(corpo: Any) -> dict[str, Any]:
    """Confere o envelope do projeto (.json): formato, versão e lista de casos."""
    if not isinstance(corpo, dict):
        raise ErroEntrada({"(projeto)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    if corpo.get("formato") != FORMATO_PROJETO:
        erros["formato"] = f"esperado '{FORMATO_PROJETO}'"
    if corpo.get("versao") != VERSAO_PROJETO:
        erros["versao"] = f"versão suportada: {VERSAO_PROJETO}"
    casos = corpo.get("casos")
    if not isinstance(casos, list) or not casos:
        erros["casos"] = "o projeto precisa de ao menos um caso"
    else:
        nomes = [str((c or {}).get("caso_id") or "").strip() for c in casos]
        if any(not n for n in nomes):
            erros["casos"] = "todo caso precisa de um nome"
        elif len({n.lower() for n in nomes}) != len(nomes):
            erros["casos"] = "nomes de caso repetidos"
    if corpo.get("layout", LAYOUTS[0]) not in LAYOUTS:
        erros["layout"] = f"opção de layout desconhecida (use {' ou '.join(LAYOUTS)})"
    horizontal = corpo.get("horizontal")
    if horizontal is not None and not isinstance(horizontal, dict):
        erros["horizontal"] = "esperado um objeto"
    if erros:
        raise ErroEntrada(erros)
    return corpo


def _setup_do_caso(
    ctx: Contexto, caso: dict[str, Any], erros: dict[str, str], onde: str
) -> dict[str, Any] | None:
    """Setup de origem do caso, recalculado (confere os dados gravados no projeto)."""
    st = caso.get("setup")
    if not st:
        return None
    try:
        return setup(ctx, st)
    except ErroEntrada as exc:
        erros.update({f"{onde}.setup.{k}": v for k, v in exc.erros.items()})
        return None


def _vazio(caso: Any) -> bool:
    """Caso sem R_min nem R_max: fica fora da exportação (ex.: caso-modelo de um layout)."""
    c = caso if isinstance(caso, dict) else {}
    return all(c.get(k) in (None, "") for k in ("R_min", "R_max"))


def _bd_ligado(projeto_bd: bool, caso: dict[str, Any]) -> bool:
    """Switch do banco duplo do caso (v0.8.59: por caso). Arquivo anterior, sem o campo no
    caso: vale o switch do projeto."""
    proprio = caso.get("banco_duplo")
    return proprio if isinstance(proprio, bool) else projeto_bd


def _bd_do_caso(projeto_bd: bool, caso: dict[str, Any]) -> dict[str, Any]:
    """Banco duplo do caso: com o switch do caso ligado, vale se o caso tem R2
    (mesma regra da tela; sem R2 é banco simples)."""
    ativo = _bd_ligado(projeto_bd, caso)
    tem_r2 = any(caso.get(k) not in (None, "") for k in ("R2_min", "R2_max"))
    return {"ativo": ativo and tem_r2, "R2_min": caso.get("R2_min"), "R2_max": caso.get("R2_max")}


def _par_do_caso(
    bd_ativo: bool, caso: dict[str, Any], casos: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """O outro caso do banco duplo com 2 motores (mesma marca `par`), com o switch do
    banco duplo do caso ligado e a opção "2 motores"; None se não há par ativo. O gêmeo
    continua marcado com "1 motor" (para religar sem criar outro), mas fica fora do par.
    Arquivo anterior, sem `dois_motores`: a marca `par` já significava par ligado."""
    marca = caso.get("par")
    if not marca or not _bd_ligado(bd_ativo, caso) or caso.get("dois_motores") is False:
        return None
    outro = next((c for c in casos if c is not caso and c.get("par") == marca), None)
    if outro is None or _vazio(outro):
        return None
    return {
        k: outro.get(k)
        for k in ("caso_id", "carcaca", "motor_id", "R_min", "R_max", "centro", "ajustes")
    }


def exportar(ctx: Contexto, corpo: Any) -> tuple[bytes, str]:
    """Planilha do projeto (.xlsx, uma aba por caso) a partir do projeto da interface.

    Exporta os casos dos dois layouts (tubo inclinado 45° e tubo horizontal); casos sem
    R_min e R_max são ignorados."""
    import io

    from tensorcad.planilha_projeto import EntradaHorizontal, EntradaPlanilha, gerar_projeto

    projeto = validar_projeto(corpo)
    erros: dict[str, str] = {}
    entradas = []
    bd_ativo = bool(projeto.get("banco_duplo"))
    for i, caso in enumerate(projeto["casos"]):
        if _vazio(caso):
            continue
        par = _par_do_caso(bd_ativo, caso, projeto["casos"])
        dados = {
            **caso,
            "cota": projeto.get("cota"),
            "banco_duplo": None if par else _bd_do_caso(bd_ativo, caso),
            "par": par,
        }
        try:
            r = calcular(ctx, dados)
        except ErroEntrada as exc:
            erros.update({f"casos[{i}].{k}": v for k, v in exc.erros.items()})
            continue
        aj = r["ajustes_aplicados"]
        st = _setup_do_caso(ctx, caso, erros, f"casos[{i}]")
        entradas.append(
            EntradaPlanilha(
                caso_id=str(caso["caso_id"]).strip(),
                motor_id=r["motor"]["motor_id"],
                R_min=r["R_min"],
                R_max=r["R_max"],
                cota_informada=r["cota_informada"],
                ajustes={k: v for k, v in aj.items() if v} or None,
                banco_duplo=None
                if r["banco_duplo"] is None
                else {
                    "R2_min": r["banco_duplo"]["R2_min"],
                    "R2_max": r["banco_duplo"]["R2_max"],
                    "deslocamento_y": r["banco_duplo"]["deslocamento_y"],
                },
                setup=st,
                centro=r["centro"],
                par=par["caso_id"] if par else None,
            )
        )
    horizontais = []
    h = projeto.get("horizontal") or {}
    for i, caso in enumerate(h.get("casos") or []):
        if _vazio(caso):
            continue
        par = _par_do_caso(bd_ativo, caso, h.get("casos") or [])
        dados = {
            **caso,
            "altura_tubo": h.get("altura_tubo"),
            "comprimento_tubo": h.get("comprimento_tubo"),
            "invertido": bool(h.get("invertido")),
            "banco_duplo": None if par else _bd_do_caso(bd_ativo, caso),
            "par": par,
        }
        try:
            r = calcular_horizontal(ctx, dados)
        except ErroEntrada as exc:
            erros.update({f"horizontal.casos[{i}].{k}": v for k, v in exc.erros.items()})
            continue
        horizontais.append(
            EntradaHorizontal(
                caso_id=str(caso["caso_id"]).strip(),
                motor_id=r["motor"]["motor_id"],
                R_min=r["R_min"],
                R_max=r["R_max"],
                comprimento_tubo=r["comprimento_tubo"],
                altura_informada=r["altura_informada"],
                invertido=r["invertido"],
                banco_duplo=r["banco_duplo"],
                g_manual=r["g_manual"],
                setup=_setup_do_caso(ctx, caso, erros, f"horizontal.casos[{i}]"),
                centro=r["centro"],
                par=par["caso_id"] if par else None,
            )
        )
    if not erros and not entradas and not horizontais:
        erros["casos"] = "nenhum caso preenchido (R_min e R_max) para exportar"
    nomes = [e.caso_id.lower() for e in [*entradas, *horizontais]]
    if not erros and len(set(nomes)) != len(nomes):
        erros["casos"] = "o mesmo nome de caso aparece nos dois layouts"
    if erros:
        raise ErroEntrada(erros)
    nome = str(projeto.get("nome") or "PROJETO").strip() or "PROJETO"
    cfg = ConfigProjeto(nome=nome, y_piso=ctx.y_piso, x_tubo=ctx.x_tubo)
    buf = io.BytesIO()
    try:
        fixos = carregar_parametros_th(ctx.dir_padroes)
    except FileNotFoundError:
        fixos = {}
    conj = projeto.get("conjunto") if isinstance(projeto.get("conjunto"), dict) else None
    try:
        gerar_projeto(buf, cfg, entradas, ctx.base, ctx.padroes, horizontais, fixos, conj)
    except ValueError as exc:
        raise ErroEntrada({"casos": str(exc)}) from exc
    arquivo = re.sub(r"[^\w\-. ]", "_", nome).strip() or "projeto"
    return buf.getvalue(), f"{arquivo}.xlsx"


# --------------------------------------------------------------------------- conjunto (C2)

LIMITE_PDF = 8 * 1024 * 1024  # bytes do PDF (o modelo tem ~20 kB)


def ler_pdf(ctx: Contexto, corpo: Any) -> dict[str, Any]:
    """Lê o PDF da Tabela de Raiação enviado pela página ({nome, pdf_base64})."""
    import base64
    import binascii

    from tensorcad.leitor_pdf import ler_pdf as ler
    from tensorcad.raiacao import ErroLeitura

    if not isinstance(corpo, dict) or not isinstance(corpo.get("pdf_base64"), str):
        raise ErroEntrada({"pdf": "envie o arquivo PDF"})
    try:
        conteudo = base64.b64decode(corpo["pdf_base64"], validate=True)
    except (binascii.Error, ValueError):
        raise ErroEntrada({"pdf": "arquivo corrompido no envio"}) from None
    if not conteudo:
        raise ErroEntrada({"pdf": "arquivo vazio"})
    if len(conteudo) > LIMITE_PDF:
        raise ErroEntrada({"pdf": f"arquivo maior que {LIMITE_PDF // (1024 * 1024)} MB"})
    try:
        t = ler(conteudo)
    except ErroLeitura as exc:
        raise ErroEntrada({"pdf": str(exc)}) from None
    c = t.cabecalho
    return {
        "nome_arquivo": str(corpo.get("nome") or ""),
        "cabecalho": {
            "cliente": c.cliente,
            "cidade": c.cidade,
            "pais": c.pais,
            "capacidade": c.capacidade,
            "diagrama": c.diagrama,
            "data": c.data,
            "observacao": c.observacao,
            "frequencia_hz": c.frequencia_hz,
            "polos": c.polos,
            "rpm_sincrona": c.rpm_sincrona,
        },
        "linhas": [
            {
                "indice": ln.indice,
                "modelo": ln.modelo,
                "passagem": ln.passagem,
                "rpm": ln.rpm,
                "potencia_kw": ln.potencia_kw,
                "duplo": ln.duplo,
                "rpm_mesclado": ln.rpm_mesclado,
                "kw_mesclado": ln.kw_mesclado,
                "tem_acionamento": ln.tem_acionamento,
            }
            for ln in t.linhas
        ],
        "avisos": list(t.avisos),
    }


def _linha_raiacao(d: Any, i: int):
    from tensorcad.raiacao import LinhaRaiacao

    if not isinstance(d, dict):
        raise ErroEntrada({f"linhas[{i}]": "esperado um objeto"})

    def num(k: str) -> float | None:
        v = d.get(k)
        return float(v) if isinstance(v, int | float) and math.isfinite(v) else None

    return LinhaRaiacao(
        indice=int(d.get("indice") or i + 1),
        modelo=str(d.get("modelo") or ""),
        passagem=str(d.get("passagem") or f"L{i + 1}"),
        rpm=num("rpm"),
        potencia_kw=num("potencia_kw"),
        rpm_mesclado=bool(d.get("rpm_mesclado")),
        kw_mesclado=bool(d.get("kw_mesclado")),
    )


def conjunto(ctx: Contexto, corpo: Any) -> dict[str, Any]:
    """Setups do conjunto (C3) a partir da leitura do PDF e dos parâmetros comuns.

    Entradas: linhas (de /api/ler_pdf), cabecalho, correia (comum) e ajustes por linha
    {indice: {correia, polia_motor, polia_maquina, rpm_motor}}. polia_maquina e rpm_motor
    no corpo são só os padrões das linhas (355 e o rpm do PDF)."""
    from tensorcad import conjunto as cj
    from tensorcad.loader import carregar_potencias

    if not isinstance(corpo, dict):
        raise ErroEntrada({"(corpo)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    linhas_brutas = corpo.get("linhas")
    if not isinstance(linhas_brutas, list) or not linhas_brutas:
        erros["linhas"] = "leia o PDF primeiro"
    cab = corpo.get("cabecalho") if isinstance(corpo.get("cabecalho"), dict) else {}
    L = _num(corpo, "correia", erros, obrigatorio=True, positivo=True)
    listas = transmissao(ctx)
    D = _num(corpo, "polia_maquina", erros, obrigatorio=False, positivo=True)
    if D is None and "polia_maquina" not in erros:
        D = float((listas.get("polia_maquina") or [355.0])[0])
    # motor: Hz/polos do PDF; sem eles, 6 polos / 60 Hz. A frequência pode vir da tela.
    polos = cab.get("polos") if isinstance(cab.get("polos"), int) and cab["polos"] > 0 else None
    polos = polos or cj.POLOS_PADRAO
    hz = _num(corpo, "frequencia_hz", erros, obrigatorio=False, positivo=True)
    if hz is None and "frequencia_hz" not in erros:
        f_pdf = cab.get("frequencia_hz")
        hz = float(f_pdf) if isinstance(f_pdf, int | float) and f_pdf > 0 else None
        hz = hz or float(cj.FREQUENCIA_PADRAO)
    if hz is not None and hz not in cj.FREQUENCIAS:
        erros["frequencia_hz"] = "use 60 ou 50 Hz"
    rpm = _num(corpo, "rpm_motor", erros, obrigatorio=False, positivo=True)
    if rpm is None and "rpm_motor" not in erros and hz:
        rpm = cj.rpm_sincrona(hz, polos)
    try:
        potencias = carregar_potencias(ctx.dir_padroes)
    except FileNotFoundError:
        potencias = {}
    catalogo = sorted(set(potencias.values()), key=lambda c: (int(cj.numero_carcaca(c)), c))
    ajustes: dict[int, cj.Ajuste] = {}
    brutos = corpo.get("ajustes") or {}
    if not isinstance(brutos, dict):
        erros["ajustes"] = "esperado um objeto"
        brutos = {}
    for k, v in brutos.items():
        if not isinstance(v, dict):
            continue
        sub: dict[str, str] = {}
        c = _num(v, "correia", sub, obrigatorio=False, positivo=True)
        d = _num(v, "polia_motor", sub, obrigatorio=False, positivo=True)
        if d is not None and d not in listas["polia_motor"]:
            sub["polia_motor"] = "fora da lista de polias do motor"
        dm = _num(v, "polia_maquina", sub, obrigatorio=False, positivo=True)
        rm = _num(v, "rpm_motor", sub, obrigatorio=False, positivo=True)
        if rm is not None and not _rpm_valido(rm, listas, hz):
            sub["rpm_motor"] = f"fora da lista de rpm (WEG {hz or 60:g} Hz)"
        carc = str(v.get("carcaca") or "").strip() or None
        if carc is not None and carc not in catalogo:
            sub["carcaca"] = "carcaça fora do catálogo WEG"
        erros.update({f"ajustes.{k}.{n}": m for n, m in sub.items()})
        try:
            ajustes[int(k)] = cj.Ajuste(c, d, dm, rm, carc)
        except ValueError:
            erros[f"ajustes.{k}"] = "linha inválida"
    if erros:
        raise ErroEntrada(erros)
    assert L is not None and D is not None
    linhas = [_linha_raiacao(d, i) for i, d in enumerate(linhas_brutas)]
    assert hz is not None
    p = cj.Parametros(L, D, rpm, tuple(listas["polia_motor"]), polos)
    com_chapa = frozenset(
        c for c, cc in ctx.padroes.linhas.items() if f"CH-{c}" in ctx.padroes.chapas
    )
    r = cj.montar(linhas, p, potencias, com_chapa, ajustes)
    origem = {k: cab.get(k) for k in ("diagrama", "observacao", "cliente", "data")}
    out = []
    for s in r.setups:
        item: dict[str, Any] = {
            "nome": s.nome,
            "posicao": s.posicao,
            "indices": list(s.indices),
            "passagens": list(s.passagens),
            "modelo": s.modelo,
            "rpm_exigida": s.rpm_exigida,
            "potencia_kw": s.potencia_kw,
            "polos": polos,
            "carcaca": s.carcaca,
            "carcaca_automatica": s.carcaca_automatica,
            "polia_maquina": s.polia_maquina,
            "rpm_motor": s.rpm_motor,
            "polia_motor": s.polia_motor,
            "polia_automatica": s.polia_automatica,
            "rpm_maquina": s.rpm_maquina,
            "desvio": s.desvio,
            "correia": s.correia,
            "correia_banco2": s.correia_banco2,
            "avisos": list(s.avisos),
            "setup": None,
        }
        if s.gerar:
            corpo_setup = {
                "nome": s.nome,
                "polia_maquina": s.polia_maquina,
                "polia_motor": s.polia_motor,
                "correia": s.correia,
                "rpm_motor": s.rpm_motor,
                "banco2": (
                    {
                        "polia_maquina": s.polia_maquina,
                        "polia_motor": s.polia_motor,
                        "correia": s.correia_banco2,
                    }
                    if s.correia_banco2 is not None
                    else None
                ),
                "conjunto": {
                    **origem,
                    "posicao": s.posicao,
                    "passagens": list(s.passagens),
                    "modelo": s.modelo,
                    "rpm_exigida": s.rpm_exigida,
                    "potencia_kw": s.potencia_kw,
                    "polos": polos,
                    "carcaca": s.carcaca,
                },
            }
            try:
                item["setup"] = setup(ctx, corpo_setup)
            except ErroEntrada as exc:
                item["avisos"].append("; ".join(f"{k}: {v}" for k, v in exc.erros.items()))
        out.append(item)
    return {
        "setups": out,
        "ignoradas": list(r.ignoradas),
        "avisos": list(r.avisos),
        "parametros": {
            "correia": L,
            "polia_maquina": D,
            "rpm_motor": rpm,
            "polos": polos,
            "frequencia_hz": hz,
            "rpms_motor": cj.rpms_motor(hz, listas["rpm_motor"]),
            "carcacas": catalogo,
        },
    }


# --------------------------------------------------------------------------- altura única (C4)

METODOS_ALTURA = ("45", "horizontal")


def motor_do_catalogo(ctx: Contexto, carcaca: str) -> tuple[str, Any] | str:
    """Carcaça do catálogo ("250S/M", "160M") → (número, motor da base) ou o motivo.

    Igual ao nome da base quando existe (160M → 160M); com mais de uma opção ("S/M"),
    o **maior** (maior B, ex. 250S/M → 250M; 225S/M → 225M) — resposta do usuário na C4.
    """
    from tensorcad.conjunto import numero_carcaca

    num = numero_carcaca(carcaca)
    info = {c["carcaca"]: c for c in carcacas(ctx)}.get(num)
    if info is None:
        return f"chapa da carcaça {num} a preencher"
    if not info["calculavel"]:
        return f"chapa da carcaça {num} a preencher ({info['detalhe']})"
    motores = [ctx.base.motores[m["motor_id"]] for m in info["motores"]]
    exato = [m for m in motores if m.carcaca == carcaca]
    if exato:
        return num, exato[0]
    letras = set(carcaca[len(num) :].replace("/", ""))
    candidatos = [m for m in motores if set(m.carcaca[len(num) :]) <= letras] or motores
    return num, max(candidatos, key=lambda m: (m.B, m.motor_id))


def altura_conjunto(ctx: Contexto, corpo: Any) -> dict[str, Any]:
    """Altura única do conjunto (C4).

    Entradas: metodo ("45" ou "horizontal"), setups [{nome, carcaca (do catálogo),
    posicao, R_min, R_max, banco2 {R2_min, R2_max} opcional}] e, no horizontal,
    comprimento_tubo e invertido."""
    from tensorcad import altura_conjunto as ac

    if not isinstance(corpo, dict):
        raise ErroEntrada({"(corpo)": "esperado um objeto JSON"})
    erros: dict[str, str] = {}
    metodo = str(corpo.get("metodo") or "")
    if metodo not in METODOS_ALTURA:
        erros["metodo"] = "escolha 45 ou horizontal"
    brutos = corpo.get("setups")
    if not isinstance(brutos, list) or not brutos:
        erros["setups"] = "nenhum setup marcado"
        brutos = []
    comp = None
    if metodo == "horizontal":
        comp = _num(corpo, "comprimento_tubo", erros, obrigatorio=True, positivo=True)
    lidos: list[tuple[str, str, str, float, float, banco_duplo.ConfigBancoDuplo | None]] = []
    for i, s in enumerate(brutos):
        if not isinstance(s, dict):
            erros[f"setups[{i}]"] = "esperado um objeto"
            continue
        sub: dict[str, str] = {}
        r_min = _num(s, "R_min", sub, obrigatorio=True, positivo=True)
        r_max = _num(s, "R_max", sub, obrigatorio=True, positivo=True)
        b2 = None
        if isinstance(s.get("banco2"), dict):
            r2a = _num(s["banco2"], "R2_min", sub, obrigatorio=True, positivo=True)
            r2b = _num(s["banco2"], "R2_max", sub, obrigatorio=True, positivo=True)
            if r2a is not None and r2b is not None:
                b2 = banco_duplo.ConfigBancoDuplo(r2a, r2b, ctx.dy_banco2)
        erros.update({f"setups[{i}].{k}": v for k, v in sub.items()})
        if not sub and r_min is not None and r_max is not None:
            lidos.append(
                (
                    str(s.get("nome") or f"setup {i + 1}"),
                    str(s.get("carcaca") or ""),
                    str(s.get("posicao") or "simples"),
                    r_min,
                    r_max,
                    b2,
                )
            )
    if erros:
        raise ErroEntrada(erros)

    cfg = ConfigProjeto(y_piso=ctx.y_piso, x_tubo=ctx.x_tubo)
    par = None
    if metodo == "horizontal":
        assert comp is not None
        try:
            fixos = carregar_parametros_th(ctx.dir_padroes)
        except FileNotFoundError:
            fixos = {}
        par = th.ParametrosTH(
            comprimento_tubo=comp,
            invertido=bool(corpo.get("invertido")),
            x_linha=ctx.x_tubo,
            y_laje=ctx.y_piso,
            **fixos,
        )
    itens = []
    excluidos = []
    motores: dict[str, str] = {}
    for nome, carc, posicao, r_min, r_max, b2 in lidos:
        achado = motor_do_catalogo(ctx, carc) if carc else "sem carcaça"
        if isinstance(achado, str):
            excluidos.append({"nome": nome, "motivo": achado})
            continue
        num, motor = achado
        motores[nome] = motor.motor_id
        if par is None:
            chapa, ranhuras = ctx.padroes.linhas[num].como_padrao()
            e = EntradaCaso(
                nome,
                motor,
                chapa,
                {r.ranhura_n: r.como_ranhura(motor.carcaca) for r in ranhuras},
                r_min,
                r_max,
            )
            itens.append(ac.item_45(nome, posicao, e, cfg, b2))
        else:
            e_th = th.EntradaTH(nome, motor, r_min, r_max, banco2=b2)
            itens.append(ac.item_horizontal(nome, posicao, e_th, par, ctx.dy_banco2))
    r = ac.resolver(metodo, itens)  # type: ignore[arg-type]
    return {
        "metodo": metodo,
        "altura": r.altura,
        "folga_minima": r.folga_minima,
        "unidade_folga": "mm" if metodo == "45" else "relativa",
        "faixas": [list(f) for f in r.faixas],
        "ok": r.ok,
        "mensagem": r.mensagem,
        "setups": [
            {
                "nome": s.nome,
                "posicao": s.posicao,
                "motor_id": motores.get(s.nome),
                "folga": s.folga,
                "altura_propria": s.altura_propria,
                "folga_propria": s.folga_propria,
                "limitante": s.limitante,
                "detalhe_mm": s.detalhe,
            }
            for s in r.por_setup
        ],
        "excluidos": excluidos,
    }
