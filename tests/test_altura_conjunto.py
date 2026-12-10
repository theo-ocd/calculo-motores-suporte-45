"""C4: altura única do conjunto — núcleo (`altura_conjunto.py`), escolha do motor e API."""

import base64
import math
from dataclasses import replace
from pathlib import Path

import pytest

from tensorcad import altura_conjunto as ac
from tensorcad import projeto as pj
from tensorcad import tubo_horizontal as th
from tensorcad.loader import carregar_diretorio, carregar_padroes
from tensorcad.web import api

DADOS = Path(__file__).resolve().parents[1] / "data"
PDF = Path(__file__).parent / "dados" / "raiacao_sintetica.pdf"


@pytest.fixture(scope="module")
def ctx() -> api.Contexto:
    return api.Contexto(
        carregar_diretorio(DADOS), carregar_padroes(DADOS / "padrao"), DADOS, DADOS / "padrao"
    )


def _entrada(ctx, num: str, r_min: float, r_max: float) -> pj.EntradaCaso:
    motor = api.motor_do_catalogo(ctx, num + "L" if num != "250" else "250M")
    assert not isinstance(motor, str)
    chapa, ranhuras = ctx.padroes.linhas[num].como_padrao()
    m = motor[1]
    return pj.EntradaCaso(
        "x", m, chapa, {r.ranhura_n: r.como_ranhura(m.carcaca) for r in ranhuras}, r_min, r_max
    )


# ----------------------------------------------------------------- núcleo


def _item(nome, f, dom=(0.0, 100.0)) -> ac.ItemConjunto:
    return ac.ItemConjunto(nome, "simples", f, dom, None)


def test_resolver_maximiza_a_menor_folga() -> None:
    # folgas em "tenda": a 10 − |H − 40| e b 10 − |H − 50| → melhor H = 45, folga 5
    r = ac.resolver(
        "45", [_item("a", lambda h: 10 - abs(h - 40)), _item("b", lambda h: 10 - abs(h - 50))]
    )
    assert r.ok and r.altura == pytest.approx(45, abs=1e-3)
    assert r.folga_minima == pytest.approx(5, abs=1e-3)
    assert len(r.faixas) == 1
    assert r.faixas[0] == pytest.approx((40, 50), abs=1e-3)
    assert all(s.limitante for s in r.por_setup)


def test_resolver_sem_faixa_indica_quem_impede() -> None:
    r = ac.resolver(
        "45", [_item("a", lambda h: 2 - abs(h - 20)), _item("b", lambda h: 2 - abs(h - 60))]
    )
    assert not r.ok and r.faixas == () and r.folga_minima < 0
    assert "faltam" in r.mensagem and "a (" in r.mensagem and "," in r.mensagem


def test_resolver_vazio_e_dominios_disjuntos() -> None:
    assert not ac.resolver("45", []).ok
    r = ac.resolver("45", [_item("a", lambda h: 1.0, (0, 10)), _item("b", lambda h: 1.0, (20, 30))])
    assert r.altura is None and "não têm altura em comum" in r.mensagem


def test_motor_sozinho_no_banco2_conta_a_partir_de_O2(ctx) -> None:
    """R de O2 com o piso 540 mais abaixo = mesmo cálculo com R a partir de O1 e piso deslocado."""
    cfg = pj.ConfigProjeto(y_piso=ctx.y_piso, x_tubo=ctx.x_tubo)
    e = _entrada(ctx, "200", 2578.33, 2668.33)
    b2 = ac.item_45("T1", "banco2", e, cfg)
    ref = ac.item_45("T1", "simples", e, replace(cfg, y_piso=cfg.y_piso + 540))
    assert b2.altura_propria == pytest.approx(ref.altura_propria)
    # a mesma correia (R maiores) a partir de O1 daria outra altura
    o1 = ac.item_45("T1", "simples", e, cfg)
    assert o1.altura_propria is None or abs(o1.altura_propria - b2.altura_propria) > 100


def test_item_horizontal_banco2_desloca_a_laje(ctx) -> None:
    m = api.motor_do_catalogo(ctx, "200L")[1]
    par = th.ParametrosTH(comprimento_tubo=1500, x_linha=ctx.x_tubo, y_laje=ctx.y_piso)
    e = th.EntradaTH("x", m, 2578.33, 2668.33)
    b2 = ac.item_horizontal("x", "banco2", e, par)
    ref = ac.item_horizontal("x", "simples", e, replace(par, y_laje=par.y_laje + 540))
    assert b2.altura_propria == pytest.approx(ref.altura_propria)


def test_item_horizontal_chapa_nao_cabe(ctx) -> None:
    m = api.motor_do_catalogo(ctx, "250M")[1]
    par = th.ParametrosTH(comprimento_tubo=100, x_linha=ctx.x_tubo, y_laje=ctx.y_piso)
    it = ac.item_horizontal("x", "simples", th.EntradaTH("x", m, 2085.6, 2160.6), par)
    assert it.altura_propria is None and it.folga(1500) == -math.inf


# ----------------------------------------------------------------- motor do catálogo


@pytest.mark.parametrize(
    ("catalogo", "esperado"),
    [
        ("250S/M", "IEC-250M-4P"),
        ("225S/M", "IEC-225M-4P"),
        ("160M", "IEC-160M-4P"),
        ("160L", "IEC-160L-4P"),
        ("200L", "IEC-200L-4P"),
    ],
)
def test_motor_do_catalogo_usa_o_maior(ctx, catalogo, esperado) -> None:
    r = api.motor_do_catalogo(ctx, catalogo)
    assert not isinstance(r, str) and r[1].motor_id == esperado


def test_motor_do_catalogo_sem_chapa(ctx) -> None:
    assert api.motor_do_catalogo(ctx, "132M/L") == "chapa da carcaça 132 a preencher"


# ----------------------------------------------------------------- API


@pytest.fixture(scope="module")
def setups(ctx) -> list[dict]:
    b = base64.b64encode(PDF.read_bytes()).decode()
    lido = api.ler_pdf(ctx, {"pdf_base64": b})
    r = api.conjunto(
        ctx,
        {
            "linhas": lido["linhas"],
            "cabecalho": lido["cabecalho"],
            "correia": 5000,
            "polia_maquina": 355,
        },
    )
    return [
        {
            "nome": s["nome"],
            "carcaca": s["carcaca"],
            "posicao": s["posicao"],
            "R_min": s["setup"]["R_min"],
            "R_max": s["setup"]["R_max"],
            "banco2": s["setup"]["banco2"] if s["posicao"] == "duplo" else None,
        }
        for s in r["setups"]
    ]


def test_api_altura_45(ctx, setups) -> None:
    r = api.altura_conjunto(ctx, {"metodo": "45", "setups": setups})
    assert r["unidade_folga"] == "mm" and r["excluidos"] == [
        {"nome": "C7", "motivo": "chapa da carcaça 132 a preencher"}
    ]
    s = {x["nome"]: x for x in r["setups"]}
    assert len(s) == 7 and s["C1A+C2A"]["motor_id"] == "IEC-250M-4P"
    # o par com um motor não cabe nem sozinho (curso entre os arcos): é ele quem impede
    assert not r["ok"] and s["C1A+C2A"]["limitante"] and s["C1A+C2A"]["folga_propria"] < 0
    assert r["folga_minima"] == pytest.approx(s["C1A+C2A"]["folga"])
    # sem ele, a altura única existe
    sem = [x for x in setups if x["nome"] != "C1A+C2A"]
    r2 = api.altura_conjunto(ctx, {"metodo": "45", "setups": sem})
    assert r2["ok"] and r2["faixas"] and r2["folga_minima"] > 0
    lo, hi = r2["faixas"][0]
    assert lo <= r2["altura"] <= hi


def test_api_altura_horizontal(ctx, setups) -> None:
    r = api.altura_conjunto(
        ctx, {"metodo": "horizontal", "setups": setups, "comprimento_tubo": 1500}
    )
    assert r["ok"] and r["unidade_folga"] == "relativa" and len(r["setups"]) == 7
    assert all(x["folga"] >= r["folga_minima"] - 1e-9 for x in r["setups"])
    # folgas em mm na altura única (só apresentação; a altura segue a folga relativa)
    s = {x["nome"]: x["detalhe_mm"] for x in r["setups"]}
    d = s["C1A+C2A"]
    assert d["g"] == [pytest.approx(128.0, abs=0.1), pytest.approx(51.0, abs=0.1)]
    assert d["folga_porca"] == pytest.approx(21.0, abs=0.1) and d["tensao_porca"] == "3 %"
    assert d["folga_x"] == pytest.approx(89.2, abs=0.1) and d["tensao_x"] == "3 %"
    assert d["meio_curso_g"] == pytest.approx(60.0)
    for x in r["setups"]:
        dm = x["detalhe_mm"]
        # folga relativa × meio curso ≈ menor folga em mm (g ou x)
        rel_mm = min(dm["folga_porca"] / dm["meio_curso_g"], dm["folga_x"] / dm["meio_curso_x"])
        assert rel_mm == pytest.approx(x["folga"], abs=1e-3)


def test_api_altura_45_sem_detalhe_mm(ctx, setups) -> None:
    r = api.altura_conjunto(ctx, {"metodo": "45", "setups": setups})
    assert all(x["detalhe_mm"] is None for x in r["setups"])


@pytest.mark.parametrize(
    ("corpo", "campo"),
    [
        ({"metodo": "x", "setups": [{}]}, "metodo"),
        ({"metodo": "45", "setups": []}, "setups"),
        ({"metodo": "horizontal", "setups": [{"R_min": 1, "R_max": 2}]}, "comprimento_tubo"),
        ({"metodo": "45", "setups": [{"R_min": -1, "R_max": 2}]}, "setups[0].R_min"),
        ({"metodo": "45", "setups": [5]}, "setups[0]"),
    ],
)
def test_api_altura_erros(ctx, corpo, campo) -> None:
    with pytest.raises(api.ErroEntrada) as exc:
        api.altura_conjunto(ctx, corpo)
    assert campo in exc.value.erros
