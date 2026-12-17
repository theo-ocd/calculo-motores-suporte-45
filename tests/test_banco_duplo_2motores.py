"""Banco duplo com 2 motores: dois casos ligados (um a partir de O1, outro de O2), na
mesma altura (H no tubo 45°, altura do tubo no horizontal)."""

from pathlib import Path

import pytest

from tensorcad.loader import carregar_diretorio, carregar_padroes
from tensorcad.web import api

DADOS = Path(__file__).resolve().parents[1] / "data"

B1 = {"caso_id": "B1", "carcaca": "180", "R_min": 2086, "R_max": 2161, "centro": "O1"}
B2 = {"caso_id": "B2", "carcaca": "160", "R_min": 2586, "R_max": 2661, "centro": "O2"}
TH = {"comprimento_tubo": 1200, "invertido": False}


@pytest.fixture(scope="module")
def ctx() -> api.Contexto:
    return api.Contexto(
        carregar_diretorio(DADOS),
        carregar_padroes(DADOS / "padrao", estrito=False),
        DADOS,
        DADOS / "padrao",
    )


def test_par_45_usa_a_mesma_h_nos_dois_casos(ctx) -> None:
    a = api.calcular(ctx, {**B1, "par": B2})
    b = api.calcular(ctx, {**B2, "par": B1})
    pa, pb = a["altura_par"], b["altura_par"]
    assert pa["caso_par"] == "B2" and pb["caso_par"] == "B1"
    assert pa["altura"] == pytest.approx(pb["altura"], abs=1e-6)
    assert not pa["informada"]
    # o caso é calculado nessa H (como se informada), cada um a partir do seu centro
    assert a["cota_informada"] == pytest.approx(pa["altura"])
    assert b["cota_informada"] == pytest.approx(pa["altura"])
    assert a["centro"] == "O1" and b["centro"] == "O2"
    assert set(pa["folgas"]) == {"B1", "B2"}
    assert pa["folga_minima"] == pytest.approx(min(pa["folgas"].values()))


def test_par_45_com_h_informada_mantem_a_h(ctx) -> None:
    livre = api.calcular(ctx, {**B1, "par": B2})["altura_par"]["altura"]
    r = api.calcular(ctx, {**B1, "cota": round(livre) + 5, "par": B2})
    assert r["cota_informada"] == round(livre) + 5
    assert r["altura_par"]["informada"] and r["altura_par"]["altura"] == round(livre) + 5


def test_par_45_pode_ter_carcacas_diferentes(ctx) -> None:
    r = api.calcular(ctx, {**B1, "par": B2})
    assert r["motor"]["carcaca"].startswith("180")
    r2 = api.calcular(ctx, {**B2, "par": B1})
    assert r2["motor"]["carcaca"].startswith("160")


@pytest.mark.parametrize(
    ("corpo", "campo"),
    [
        ({**B1, "par": {**B2, "centro": "O1"}}, "par.centro"),
        ({**B1, "par": {**B2, "R_min": ""}}, "par.R_min"),
        ({**B1, "par": "x"}, "par"),
        (
            {**B1, "banco_duplo": {"ativo": True, "R2_min": 2586, "R2_max": 2661}, "par": B2},
            "par",
        ),
    ],
)
def test_par_erros(ctx, corpo, campo) -> None:
    with pytest.raises(api.ErroEntrada) as e:
        api.calcular(ctx, corpo)
    assert campo in e.value.erros


def test_sem_par_continua_igual(ctx) -> None:
    r = api.calcular(ctx, B1)
    assert r["altura_par"] is None and r["cota_informada"] is None


def test_par_horizontal_mesma_altura(ctx) -> None:
    a = api.calcular_horizontal(ctx, {**B1, **TH, "par": B2})
    b = api.calcular_horizontal(ctx, {**B2, **TH, "par": B1})
    assert a["altura_par"]["altura"] == pytest.approx(b["altura_par"]["altura"], abs=1e-6)
    assert a["altura_informada"] == pytest.approx(a["altura_par"]["altura"])
    assert set(a["altura_par"]["folgas"]) == {"B1", "B2"}
    with pytest.raises(api.ErroEntrada) as e:
        api.calcular_horizontal(ctx, {**B1, **TH, "par": {**B2, "centro": "O1"}})
    assert "par.centro" in e.value.erros


def test_exportar_par_mesma_h_e_nota(ctx) -> None:
    import io

    from openpyxl import load_workbook

    projeto = {
        "formato": api.FORMATO_PROJETO,
        "versao": api.VERSAO_PROJETO,
        "nome": "PAR",
        "banco_duplo": True,
        "casos": [{**B1, "par": "p1"}, {**B2, "par": "p1"}],
    }
    dados, _ = api.exportar(ctx, projeto)
    wb = load_workbook(io.BytesIO(dados))
    a1 = {ws.title: ws["A1"].value for ws in wb.worksheets}
    assert "mesma altura do caso B2" in a1["B1"]
    assert "mesma altura do caso B1" in a1["B2"] and "a partir de O2" in a1["B2"]
    h = api.calcular(ctx, {**B1, "par": B2})["altura_par"]["altura"]
    entradas = wb[[n for n in wb.sheetnames if "ntrada" in n][0]]
    linhas = [[c.value for c in row] for row in entradas.iter_rows()]
    cab = linhas[1]
    cotas = [ln[cab.index("cota_informada")] for ln in linhas[2:] if ln[0] in ("B1", "B2")]
    assert cotas == [pytest.approx(h), pytest.approx(h)]
    # com o switch do banco duplo desligado, o par não vale
    dados2, _ = api.exportar(ctx, {**projeto, "banco_duplo": False})
    wb2 = load_workbook(io.BytesIO(dados2))
    assert "mesma altura" not in wb2["B1"]["A1"].value


def _abas(ctx, projeto: dict) -> dict[str, list]:
    """Valores de cada aba da planilha exportada."""
    import io

    from openpyxl import load_workbook

    dados, _ = api.exportar(ctx, projeto)
    wb = load_workbook(io.BytesIO(dados))
    return {ws.title: [c.value for r in ws.iter_rows() for c in r] for ws in wb.worksheets}


def _tem_banco_duplo(valores: list) -> bool:
    return "Tensionamento para banco duplo" in valores


def test_exportar_banco_duplo_por_caso(ctx) -> None:
    """v0.8.59: o switch do banco duplo é do caso; o do projeto só vale para arquivos
    anteriores (casos sem o campo)."""
    base = {"formato": api.FORMATO_PROJETO, "versao": api.VERSAO_PROJETO, "nome": "PC"}
    r2 = {"R2_min": 2586, "R2_max": 2661}
    casos = [
        {**B1, "caso_id": "COM", **r2, "banco_duplo": True},
        {**B1, "caso_id": "SEM", **r2, "banco_duplo": False},
    ]
    for bd_projeto in (False, True):  # o caso manda, não o projeto
        abas = _abas(ctx, {**base, "banco_duplo": bd_projeto, "casos": casos})
        assert _tem_banco_duplo(abas["COM"]) and not _tem_banco_duplo(abas["SEM"])
    # arquivo anterior (sem o campo no caso): vale o switch do projeto
    antigos = [{k: v for k, v in c.items() if k != "banco_duplo"} for c in casos]
    abas = _abas(ctx, {**base, "banco_duplo": True, "casos": antigos})
    assert _tem_banco_duplo(abas["COM"]) and _tem_banco_duplo(abas["SEM"])
    abas = _abas(ctx, {**base, "banco_duplo": False, "casos": antigos})
    assert not _tem_banco_duplo(abas["COM"]) and not _tem_banco_duplo(abas["SEM"])


def test_exportar_par_com_um_motor_fica_separado(ctx) -> None:
    """Gêmeo com "1 motor": continua marcado com o `par`, mas fora do par."""
    base = {"formato": api.FORMATO_PROJETO, "versao": api.VERSAO_PROJETO, "nome": "P1"}
    par = {"par": "p1", "banco_duplo": True}

    def a1(dois: bool) -> dict:
        casos = [{**B1, **par, "dois_motores": dois}, {**B2, **par, "dois_motores": dois}]
        return {k: v[0] for k, v in _abas(ctx, {**base, "casos": casos}).items()}

    assert "mesma altura do caso B2" in a1(True)["B1"]
    um = a1(False)
    assert "mesma altura" not in um["B1"] and "mesma altura" not in um["B2"]
