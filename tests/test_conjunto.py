"""C3: setups do conjunto — núcleo (`conjunto.py`), tabela de potências e API."""

from pathlib import Path

import pytest

from tensorcad import conjunto as cj
from tensorcad.leitor_pdf import ler_pdf
from tensorcad.loader import carregar_diretorio, carregar_padroes, carregar_potencias
from tensorcad.raiacao import LinhaRaiacao
from tensorcad.web import api

DADOS = Path(__file__).resolve().parents[1] / "data"
PDF = Path(__file__).parent / "dados" / "raiacao_sintetica.pdf"
POLIAS = (125, 132, 140, 150, 160, 170, 180, 190, 200, 212, 224, 236, 250, 280)
POT = {(6, 30.0): "200L", (6, 22.0): "200L", (6, 45.0): "250S/M", (6, 7.5): "132M/L"}


def _p(**kw) -> cj.Parametros:
    base = dict(correia=5000.0, polia_maquina=355.0, rpm_motor=1200.0, polias_motor=POLIAS, polos=6)
    return cj.Parametros(**(base | kw))


def _ln(i, modelo, passagem, rpm, kw, rpm_m=False, kw_m=False) -> LinhaRaiacao:
    return LinhaRaiacao(i, modelo, passagem, rpm, kw, rpm_m, kw_m)


# ----------------------------------------------------------------- polia


def test_escolher_polia_menor_que_atinge() -> None:
    p = cj.escolher_polia(1200, 560, 355, POLIAS)
    assert p is not None and p.polia_motor == 170
    assert p.rpm_maquina == pytest.approx(574.65, abs=0.01)
    assert p.desvio == pytest.approx(574.65 / 560 - 1, abs=1e-4)


def test_escolher_polia_aceita_ate_2_por_cento_abaixo() -> None:
    # 620 rpm: polia 180 dá 608,5 (−1,86 %) → aceita em vez da 190
    p = cj.escolher_polia(1200, 620, 355, POLIAS)
    assert p is not None and p.polia_motor == 180 and p.desvio < 0
    # sem tolerância: 190
    p0 = cj.escolher_polia(1200, 620, 355, POLIAS, tolerancia=0)
    assert p0 is not None and p0.polia_motor == 190


def test_escolher_polia_nenhuma() -> None:
    assert cj.escolher_polia(1200, 5000, 355, POLIAS) is None


def test_carcaca_e_nome() -> None:
    assert cj.carcaca_por_potencia(45, 6, POT) == "250S/M"
    assert cj.carcaca_por_potencia(45, 4, POT) is None
    assert cj.carcaca_por_potencia(45, None, POT) is None
    assert cj.numero_carcaca("250S/M") == "250" and cj.numero_carcaca("90S") == "90"
    assert cj.nome_setup(["C1A gr."]) == "C1A-gr"
    assert cj.nome_setup(["C1A", "C2A"]) == "C1A+C2A"


# ----------------------------------------------------------------- montar

LINHAS = [
    _ln(1, "MDDQ", "T1", 620, 30, rpm_m=True),
    _ln(2, "MDDQ", "T2", 620, 22, rpm_m=True),
    _ln(3, "MDDQ", "C1A", 560, 45, rpm_m=True, kw_m=True),
    _ln(4, "MDDQ", "C2A", 560, 45, rpm_m=True, kw_m=True),
    _ln(5, "MJZI", "C6", None, None),
    _ln(6, "MDDP", "C7", 460, 7.5),
]
COM_CHAPA = frozenset({"160", "180", "200", "225", "250"})


def test_montar_regras_do_conjunto() -> None:
    r = cj.montar(LINHAS, _p(), POT, COM_CHAPA)
    s = {x.nome: x for x in r.setups}
    assert list(s) == ["T1", "T2", "C1A+C2A", "C7"]
    assert r.ignoradas == ("C6",) and r.avisos == ()
    # dois motores (kW diferentes): primeira linha no banco 2 com L + 1000
    assert (s["T1"].posicao, s["T1"].correia, s["T1"].correia_banco2) == ("banco2", 6000, None)
    assert (s["T2"].posicao, s["T2"].correia) == ("banco1", 5000)
    assert s["T1"].polia_motor == s["T2"].polia_motor == 180
    assert "motor do banco 2 (correia + 1000)" in s["T1"].avisos
    assert s["T1"].carcaca == "200L" and s["T1"].gerar
    # um motor (kW mesclado): um setup, banco 1 com L e banco 2 com L + 1000
    d = s["C1A+C2A"]
    assert (d.posicao, d.indices, d.correia, d.correia_banco2) == ("duplo", (3, 4), 5000, 6000)
    assert d.carcaca == "250S/M" and d.avisos == ()
    # simples: carcaça sem chapa vira aviso, não bloqueia
    c7 = s["C7"]
    assert (c7.posicao, c7.polia_motor, c7.carcaca) == ("simples", 140, "132M/L")
    assert c7.avisos == ("chapa da carcaça 132 a preencher",) and c7.gerar


def test_montar_ajustes_por_linha() -> None:
    aj = {1: cj.Ajuste(correia=6300), 3: cj.Ajuste(polia_motor=200), 6: cj.Ajuste(polia_motor=125)}
    r = cj.montar(LINHAS, _p(), POT, COM_CHAPA, aj)
    s = {x.nome: x for x in r.setups}
    assert s["T1"].correia == 6300 and s["T2"].correia == 5000
    d = s["C1A+C2A"]
    assert d.polia_motor == 200 and not d.polia_automatica
    c7 = s["C7"]
    assert c7.polia_motor == 125 and any("abaixo do limite" in a for a in c7.avisos)


def test_montar_sem_polia_e_acima_do_catalogo() -> None:
    linhas = [_ln(1, "MDDY", "X", 5000, 999)]
    s = cj.montar(linhas, _p(), POT, COM_CHAPA).setups[0]
    assert not s.gerar and s.polia_motor is None and s.carcaca is None
    assert any("nenhuma polia" in a for a in s.avisos)
    assert any("acima do catálogo" in a for a in s.avisos)


def test_carcaca_nunca_vazia_no_catalogo() -> None:
    tab = {(6, 30.0): "200L", (6, 37.0): "225S/M", (6, 45.0): "250S/M"}
    assert cj.carcaca_catalogo(37, 6, tab) == ("225S/M", None)
    assert cj.carcaca_catalogo(37, None, tab) == ("225S/M", None)  # sem polos: 6
    c, a = cj.carcaca_catalogo(40, 6, tab)  # fora do catálogo: próxima acima
    assert c == "250S/M" and a == "40 kW fora do catálogo: carcaça de 45 kW"
    c, a = cj.carcaca_catalogo(37, 4, tab)  # polos sem tabela: a de 6
    assert c == "225S/M" and "catálogo sem 4 polos" in a
    c, a = cj.carcaca_catalogo(50, 6, tab)
    assert c is None and "acima do catálogo" in a


def test_carcaca_trocada_na_linha() -> None:
    linhas = [_ln(1, "MDDY", "X", 560, 45)]
    s = cj.montar(linhas, _p(), POT, COM_CHAPA, {1: cj.Ajuste(carcaca="280S/M")}).setups[0]
    assert s.carcaca == "280S/M" and not s.carcaca_automatica


def test_rpm_por_frequencia() -> None:
    assert cj.rpm_sincrona(60, 6) == 1200 and cj.rpm_sincrona(50, 6) == 1000
    assert cj.rpms_motor(50, [900, 1200, 1800, 3600]) == [750, 1000, 1500, 3000]


def test_montar_duplo_sem_par_e_passagem_repetida() -> None:
    linhas = [_ln(1, "MDDQ", "A", 560, 45), _ln(2, "MDDY", "A", 560, 45)]
    r = cj.montar(linhas, _p(), POT, COM_CHAPA)
    assert [s.posicao for s in r.setups] == ["simples", "simples"]
    assert any("banco duplo sem par" in a for a in r.avisos)
    assert "passagem repetida no PDF: A" in r.avisos


def test_montar_par_com_uma_linha_sem_acionamento() -> None:
    linhas = [_ln(1, "MDDZ", "A", None, None), _ln(2, "MDDZ", "B", 560, 45)]
    r = cj.montar(linhas, _p(), POT, COM_CHAPA)
    assert [(s.nome, s.posicao, s.correia) for s in r.setups] == [("B", "banco1", 5000)]
    assert r.ignoradas == ("A",) and any("só uma linha" in a for a in r.avisos)


# ----------------------------------------------------------------- potências


def test_carregar_potencias_do_repositorio() -> None:
    t = carregar_potencias(DADOS / "padrao")
    assert t[(6, 45.0)] == "250S/M" and t[(6, 18.5)] == "180L" and t[(6, 7.5)] == "132M/L"


@pytest.mark.parametrize(
    ("linha", "trecho"),
    [("x;1;90S;a;", "inválidos"), ("6;1;;a;", "carcaça vazia"), ("6;45;250;a;", "repetida")],
)
def test_carregar_potencias_erros(tmp_path: Path, linha: str, trecho: str) -> None:
    (tmp_path / "motores_potencia.csv").write_text(
        "polos;potencia_kw;carcaca;origem;observacao\n6;45;250S/M;a;\n" + linha + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=trecho):
        carregar_potencias(tmp_path)


# ----------------------------------------------------------------- API


@pytest.fixture(scope="module")
def ctx() -> api.Contexto:
    return api.Contexto(
        carregar_diretorio(DADOS), carregar_padroes(DADOS / "padrao"), DADOS, DADOS / "padrao"
    )


@pytest.fixture(scope="module")
def leitura(ctx) -> dict:
    import base64

    b = base64.b64encode(PDF.read_bytes()).decode()
    return api.ler_pdf(ctx, {"nome": "s.pdf", "pdf_base64": b})


def test_api_conjunto_pdf_sintetico(ctx, leitura) -> None:
    r = api.conjunto(
        ctx,
        {
            "linhas": leitura["linhas"],
            "cabecalho": leitura["cabecalho"],
            "correia": 5000,
            "polia_maquina": 355,
        },
    )
    assert r["parametros"]["rpm_motor"] == 1200 and r["ignoradas"] == ["C6"]
    s = {x["nome"]: x for x in r["setups"]}
    assert list(s) == ["T1", "T2", "T3", "T4", "C1A+C2A", "C1B", "C2B", "C7"]
    assert [s[n]["posicao"] for n in ("T1", "T2", "C1A+C2A", "C1B", "C2B")] == [
        "banco2",
        "banco1",
        "duplo",
        "banco2",
        "banco1",
    ]
    t1 = s["T1"]["setup"]
    assert t1["correia"] == 6000 and t1["polia_motor"] == 180
    assert t1["conjunto"]["posicao"] == "banco2"
    assert t1["conjunto"]["observacao"] == "Moinho Teste" and t1["conjunto"]["carcaca"] == "200L"
    duplo = s["C1A+C2A"]["setup"]
    assert duplo["correia"] == 5000 and duplo["banco2"]["correia"] == 6000
    assert all(x["setup"] is not None for x in r["setups"])
    assert "chapa da carcaça 132 a preencher" in s["C7"]["avisos"]


def test_api_conjunto_ajustes_e_polia_maquina_manual(ctx, leitura) -> None:
    corpo = {
        "linhas": leitura["linhas"],
        "cabecalho": leitura["cabecalho"],
        "correia": 5000,
        "polia_maquina": 400,
        "ajustes": {"10": {"polia_motor": 160, "correia": 4800}},
    }
    r = api.conjunto(ctx, corpo)
    c7 = next(x for x in r["setups"] if x["nome"] == "C7")
    assert c7["polia_motor"] == 160 and c7["correia"] == 4800
    assert c7["setup"]["polia_maquina"] == 400  # fora da lista da máquina: aceita (manual)


def test_api_conjunto_polia_maquina_e_rpm_por_linha(ctx, leitura) -> None:
    """Polia da máquina e rpm do motor por linha; sem eles, 355 e o rpm do PDF."""
    base = {"linhas": leitura["linhas"], "cabecalho": leitura["cabecalho"], "correia": 5000}
    r0 = {x["nome"]: x for x in api.conjunto(ctx, base)["setups"]}
    assert r0["T1"]["polia_maquina"] == 355 and r0["T1"]["rpm_motor"] == 1200
    i_t1 = r0["T1"]["indices"][0]
    i_par = r0["C1A+C2A"]["indices"]
    ajustes = {
        str(i_t1): {"polia_maquina": 400, "rpm_motor": 1800},
        str(i_par[1]): {"polia_maquina": 450},  # par com um motor: vale para o setup
    }
    r = {x["nome"]: x for x in api.conjunto(ctx, base | {"ajustes": ajustes})["setups"]}
    t1 = r["T1"]
    assert t1["polia_maquina"] == 400 and t1["rpm_motor"] == 1800
    assert t1["setup"]["polia_maquina"] == 400 and t1["setup"]["rpm_motor"] == 1800
    # polia automática refeita com os novos D e rpm: rpm da máquina = rpm · d / D
    assert t1["rpm_maquina"] == pytest.approx(1800 * t1["polia_motor"] / 400)
    assert t1["polia_motor"] < r0["T1"]["polia_motor"]
    par = r["C1A+C2A"]
    assert par["polia_maquina"] == 450 and par["setup"]["banco2"]["polia_maquina"] == 450
    # as outras linhas seguem os padrões
    assert r["T2"]["polia_maquina"] == 355 and r["T2"]["rpm_motor"] == 1200


def test_api_conjunto_sem_hz_polos_no_pdf_usa_6_polos_60_hz(ctx, leitura) -> None:
    base = {"linhas": leitura["linhas"], "cabecalho": {}, "correia": 5000}
    r = api.conjunto(ctx, base)
    par = r["parametros"]
    assert (par["polos"], par["frequencia_hz"], par["rpm_motor"]) == (6, 60, 1200)
    assert par["rpms_motor"] == [900, 1200, 1800, 3600]
    assert all(x["setup"] is not None for x in r["setups"])
    assert all(x["carcaca"] for x in r["setups"])
    # 50 Hz: 1000 rpm e lista de 50 Hz; rpm de 60 Hz na linha passa a ser erro
    r50 = api.conjunto(ctx, base | {"frequencia_hz": 50})
    assert r50["parametros"]["rpm_motor"] == 1000
    assert r50["parametros"]["rpms_motor"] == [750, 1000, 1500, 3000]
    assert r50["setups"][0]["rpm_motor"] == 1000
    i = r["setups"][0]["indices"][0]
    with pytest.raises(api.ErroEntrada) as e:
        api.conjunto(ctx, base | {"frequencia_hz": 50, "ajustes": {str(i): {"rpm_motor": 1200}}})
    assert f"ajustes.{i}.rpm_motor" in e.value.erros


def test_api_conjunto_carcaca_por_linha(ctx, leitura) -> None:
    base = {"linhas": leitura["linhas"], "cabecalho": leitura["cabecalho"], "correia": 5000}
    i = api.conjunto(ctx, base)["setups"][0]["indices"][0]
    r = api.conjunto(ctx, base | {"ajustes": {str(i): {"carcaca": "280S/M"}}})
    s = r["setups"][0]
    assert s["carcaca"] == "280S/M" and s["carcaca_automatica"] is False
    assert s["setup"]["conjunto"]["carcaca"] == "280S/M"
    assert "280S/M" in r["parametros"]["carcacas"]
    with pytest.raises(api.ErroEntrada) as e:
        api.conjunto(ctx, base | {"ajustes": {str(i): {"carcaca": "999X"}}})
    assert f"ajustes.{i}.carcaca" in e.value.erros


@pytest.mark.parametrize(
    ("extra", "campo"),
    [
        ({"linhas": []}, "linhas"),
        ({"correia": -1}, "correia"),
        ({"polia_maquina": -5}, "polia_maquina"),
        ({"ajustes": {"1": {"polia_motor": 123}}}, "ajustes.1.polia_motor"),
        ({"ajustes": {"1": {"polia_maquina": 0}}}, "ajustes.1.polia_maquina"),
        ({"ajustes": {"1": {"rpm_motor": 1500}}}, "ajustes.1.rpm_motor"),
        ({"ajustes": [1]}, "ajustes"),
    ],
)
def test_api_conjunto_erros(ctx, leitura, extra, campo) -> None:
    corpo = {
        "linhas": leitura["linhas"],
        "cabecalho": leitura["cabecalho"],
        "correia": 5000,
        "polia_maquina": 355,
    } | extra
    with pytest.raises(api.ErroEntrada) as exc:
        api.conjunto(ctx, corpo)
    assert campo in exc.value.erros


def test_ler_pdf_e_montar_direto() -> None:
    t = ler_pdf(PDF)
    r = cj.montar(t.linhas, _p(), carregar_potencias(DADOS / "padrao"), COM_CHAPA)
    assert len(r.setups) == 8
