"""C5: saídas do conjunto — caso a partir de O2, banco duplo por caso na exportação e
aba CONJUNTO no .xlsx."""

import io
from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import load_workbook

from tensorcad import altura_conjunto as ac
from tensorcad import projeto as pj
from tensorcad.loader import carregar_diretorio, carregar_padroes
from tensorcad.planilha_projeto import (
    ABA_CONJUNTO,
    EntradaPlanilha,
    config_do_centro,
    gerar_projeto,
    ler_entradas,
)
from tensorcad.web import api

DADOS = Path(__file__).resolve().parents[1] / "data"
T1 = {"carcaca": "200", "motor_id": "IEC-200L-4P", "R_min": 2578.33, "R_max": 2668.33}


@pytest.fixture(scope="module")
def ctx() -> api.Contexto:
    return api.Contexto(
        carregar_diretorio(DADOS), carregar_padroes(DADOS / "padrao"), DADOS, DADOS / "padrao"
    )


# ----------------------------------------------------------------- caso a partir de O2


def test_config_do_centro() -> None:
    cfg = pj.ConfigProjeto(y_piso=767.0, x_tubo=465.0)
    assert config_do_centro(cfg, "O1") is cfg
    assert config_do_centro(cfg, "O2").y_piso == 767 + 540
    assert config_do_centro(cfg, "O2", 500).y_piso == 1267


def test_calcular_o2_igual_ao_da_altura_do_conjunto(ctx) -> None:
    r = api.calcular(ctx, {**T1, "centro": "O2"})
    assert r["centro"] == "O2" and r["status"] == "OK"
    o1 = api.calcular(ctx, T1)
    assert o1["cota_recomendada"] - r["cota_recomendada"] == pytest.approx(540, abs=0.5)
    # mesmo cálculo da C4 (piso 540 mais abaixo)
    motor = ctx.base.motores["IEC-200L-4P"]
    chapa, ranhuras = ctx.padroes.linhas["200"].como_padrao()
    e = pj.EntradaCaso(
        "T1",
        motor,
        chapa,
        {x.ranhura_n: x.como_ranhura(motor.carcaca) for x in ranhuras},
        2578.33,
        2668.33,
    )
    cfg = pj.ConfigProjeto(y_piso=ctx.y_piso, x_tubo=ctx.x_tubo)
    it = ac.item_45("T1", "banco2", e, cfg)
    assert it.altura_propria == pytest.approx(r["cota_recomendada"], abs=0.05)
    # desenho: o centro dos raios desenhado é O2
    ids = {p["id"]: p for p in r["desenho"]["primitivas"]}
    assert "O2" in ids and "O1" not in ids and "O2 —" in ids["O2"]["rotulo"]


def test_calcular_horizontal_o2(ctx) -> None:
    r = api.calcular_horizontal(ctx, {**T1, "centro": "O2", "comprimento_tubo": 1500})
    o1 = api.calcular_horizontal(ctx, {**T1, "comprimento_tubo": 1500})
    assert r["centro"] == "O2" and r["status"] == "OK"
    assert r["altura_recomendada"] != pytest.approx(o1["altura_recomendada"], abs=1)


@pytest.mark.parametrize(
    ("extra", "trecho"),
    [
        ({"centro": "O3"}, "use O1 ou O2"),
        (
            {"centro": "O2", "banco_duplo": {"ativo": True, "R2_min": 1, "R2_max": 2}},
            "não usa o tensionamento",
        ),
    ],
)
def test_centro_invalido(ctx, extra, trecho) -> None:
    with pytest.raises(api.ErroEntrada) as exc:
        api.calcular(ctx, {**T1, **extra})
    assert trecho in exc.value.erros["centro"]


# ----------------------------------------------------------------- exportação


CONJ = {
    "nome_arquivo": "x.pdf",
    "cabecalho": {"diagrama": "D-1", "observacao": "Moinho", "polos": 6, "frequencia_hz": 60},
    "parametros": {"correia": 5000, "polia_maquina": 355, "rpm_motor": 1200},
    "metodo": "45",
    "altura": 1617.3,
    "faixas": [[1612.0, 1622.2]],
    "folga_minima": 5.4,
    "mensagem": "altura única admissível em 1 faixa(s)",
    "setups": [
        {
            "caso_id": "T1-180-6000",
            "passagens": ["T1"],
            "posicao": "banco2",
            "desvio": -0.0186,
            "folga": 8.7,
            "limitante": False,
        },
        {
            "caso_id": "DUP-170-5000",
            "passagens": ["C1A", "C2A"],
            "posicao": "duplo",
            "folga": 5.4,
            "limitante": True,
        },
    ],
    "excluidos": [{"nome": "C7", "motivo": "chapa da carcaça 132 a preencher"}],
}


def _projeto(**extra):
    return {
        "formato": "tensorcad-projeto",
        "versao": 1,
        "nome": "CONJ",
        "cota": 1617.3,
        "banco_duplo": True,
        "casos": [
            {"caso_id": "T1-180-6000", **T1, "centro": "O2"},
            {"caso_id": "SIMPLES", "carcaca": "200", "R_min": 2085.61, "R_max": 2160.61},
            {
                "caso_id": "DUP-170-5000",
                "carcaca": "250",
                "R_min": 2085.61,
                "R_max": 2160.61,
                "R2_min": 2586.01,
                "R2_max": 2676.01,
            },
        ],
        **extra,
    }


def test_exportar_conjunto(ctx) -> None:
    b, nome = api.exportar(ctx, _projeto(conjunto=CONJ))
    wb = load_workbook(io.BytesIO(b))
    assert wb.sheetnames[:2] == ["PROJETO", ABA_CONJUNTO]
    # banco duplo do projeto ligado: só o caso com R2 é duplo; o simples não exige R2
    assert wb["T1-180-6000"]["A1"].value.endswith("a partir de O2")
    textos = [v for row in wb[ABA_CONJUNTO].iter_rows(values_only=True) for v in row if v]
    assert "Conjunto — D-1 · Moinho" in textos and "banco 2 (O2)" in textos
    assert "duplo (1 motor)" in textos and "C1A + C2A" in textos and -1.86 in textos
    assert "fora do cálculo: C7 — chapa da carcaça 132 a preencher" in textos


def test_exportar_conjunto_horizontal_com_folgas_em_mm(ctx) -> None:
    linhas = [
        {
            **CONJ["setups"][1],
            "g_0": 128.0,
            "g_3": 51.0,
            "folga_porca": 21.0,
            "tensao_porca": "3 %",
            "folga_x": 89.2,
            "tensao_x": "3 %",
            "folga": 0.35,
        }
    ]
    conj = {**CONJ, "metodo": "horizontal", "setups": linhas}
    b, _ = api.exportar(ctx, _projeto(conjunto=conj))
    linhas_ws = list(load_workbook(io.BytesIO(b))[ABA_CONJUNTO].iter_rows(values_only=True))
    cab = next(r for r in linhas_ws if r[0] == "caso")
    val = next(r for r in linhas_ws if r[0] == "DUP-170-5000")
    d = dict(zip(cab, val, strict=False))
    assert d["g 0 % (mm)"] == 128.0 and d["g 3 % (mm)"] == 51.0
    assert d["folga da porca (mm)"] == 21.0 and d["tensão que limita a porca"] == "3 %"
    assert d["folga em x (mm)"] == 89.2 and d["folga relativa (1 = meio do curso)"] == 0.35
    # 45°: sem colunas em mm do horizontal; folga já em mm
    b, _ = api.exportar(ctx, _projeto(conjunto=CONJ))
    cab45 = next(
        r
        for r in load_workbook(io.BytesIO(b))[ABA_CONJUNTO].iter_rows(values_only=True)
        if r[0] == "caso"
    )
    assert "folga na altura única (mm)" in cab45 and "g 0 % (mm)" not in cab45


def test_exportar_sem_conjunto_nao_cria_aba(ctx) -> None:
    b, _ = api.exportar(ctx, _projeto())
    assert ABA_CONJUNTO not in load_workbook(io.BytesIO(b)).sheetnames


def test_exportar_caso_com_nome_da_aba_conjunto(ctx) -> None:
    p = _projeto(conjunto=CONJ)
    p["casos"][1]["caso_id"] = "conjunto"
    with pytest.raises(api.ErroEntrada) as exc:
        api.exportar(ctx, p)
    assert "CONJUNTO" in exc.value.erros["casos"]


def test_planilha_guarda_o_centro(ctx, tmp_path: Path) -> None:
    cfg = pj.ConfigProjeto(nome="P", y_piso=ctx.y_piso, x_tubo=ctx.x_tubo)
    e = EntradaPlanilha("T1", "IEC-200L-4P", 2578.33, 2668.33, 1617.3, centro="O2")
    arq = gerar_projeto(
        tmp_path / "p.xlsx", cfg, [e, replace(e, caso_id="T2")], ctx.base, ctx.padroes
    )
    _, lidas = ler_entradas(arq)
    assert [x.centro for x in lidas] == ["O2", "O2"]
