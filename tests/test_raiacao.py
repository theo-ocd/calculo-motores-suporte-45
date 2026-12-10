"""C1: leitura da Tabela de Raiação (PDF de motores e velocidades)."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from tensorcad.cli import app
from tensorcad.leitor_pdf import ler_pdf
from tensorcad.raiacao import ErroLeitura, Palavra, interpretar, numero

PDF = Path(__file__).parent / "dados" / "raiacao_sintetica.pdf"

# (modelo, passagem, rpm, kW, rpm_mesclado, kw_mesclado, duplo)
ESPERADO = [
    ("MDDQ", "T1", 620, 30, True, False, True),
    ("MDDQ", "T2", 620, 22, True, False, True),
    ("MDDY", "T3", 560, 22, False, False, False),
    ("MDDP", "T4", 560, 18.5, False, False, False),
    ("MDDQ", "C1A", 560, 45, True, True, True),
    ("MDDQ", "C2A", 560, 45, True, True, True),
    ("MDDZ", "C1B", 560, 15, False, False, True),
    ("MDDZ", "C2B", 560, 11, False, False, True),
    ("MJZIMG", "C6", None, None, False, False, False),
    ("MDDP", "C7", 460, 7.5, False, False, False),
]


def _resumo(t):
    return [
        (ln.modelo, ln.passagem, ln.rpm, ln.potencia_kw, ln.rpm_mesclado, ln.kw_mesclado, ln.duplo)
        for ln in t.linhas
    ]


def test_pdf_sintetico() -> None:
    t = ler_pdf(PDF)
    c = t.cabecalho
    assert (c.cliente, c.cidade, c.pais) == ("CLIENTE FICTICIO", "Cidade Teste", "Brasil")
    assert c.diagrama == "00000-PFD-0000"  # rótulo colado no valor
    assert (c.observacao, c.data, c.capacidade) == ("Moinho Teste", "01/01/2026", "100 t / 24h")
    assert (c.frequencia_hz, c.polos, c.rpm_sincrona) == (60, 6, 1200)
    assert _resumo(t) == ESPERADO
    assert [ln.indice for ln in t.linhas] == list(range(1, 11))
    assert [ln.tem_acionamento for ln in t.linhas].count(False) == 1  # MJZI MG
    assert t.avisos == ()


def test_pdf_em_bytes_igual_ao_arquivo() -> None:
    assert ler_pdf(PDF.read_bytes()) == ler_pdf(PDF)


def test_gerador_reproduz_o_pdf(tmp_path: Path) -> None:
    pytest.importorskip("reportlab")
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "gerador", PDF.with_name("gerar_raiacao_sintetica.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert ler_pdf(mod.gerar(tmp_path / "x.pdf")) == ler_pdf(PDF)


def test_pdf_invalido() -> None:
    with pytest.raises(ErroLeitura, match="não foi possível abrir"):
        ler_pdf(b"isto nao e um pdf")


def test_numero() -> None:
    assert numero("45,0") == 45.0 and numero(" 630 ") == 630.0 and numero("9.2") == 9.2
    assert numero("-") is None and numero("") is None and numero("x") is None


# ------------------------------------------------------------------ núcleo com palavras


def _vert(texto: str, x: float, base: float = 200.0) -> list[Palavra]:
    """Título vertical como sai do PDF: palavras invertidas, de baixo para cima."""
    out, top = [], base
    for w in texto.split():
        top -= 6 * len(w)
        out.append(Palavra(w[::-1], x, x + 6, top, top + 6 * len(w), vertical=True))
        top -= 4
    return out


def _h(texto: str, x: float, top: float) -> Palavra:
    return Palavra(texto, x, x + 5 * len(texto), top, top + 8)


def _titulos(com_hz: bool = True) -> list[Palavra]:
    ps = _vert("Modelo", 60) + _vert("Passagem", 150) + _vert("RPM", 660) + _vert("Motor / kW", 690)
    return ps + (_vert("60 Hz / 4 polos", 698, 140) if com_hz else [])


def test_colunas_obrigatorias() -> None:
    with pytest.raises(ErroLeitura, match="RPM, Motor / kW"):
        interpretar(_vert("Modelo", 60) + _vert("Passagem", 150))


def test_sem_linhas() -> None:
    with pytest.raises(ErroLeitura, match="nenhuma linha"):
        interpretar(_titulos())


def test_mesclado_rodape_e_aviso() -> None:
    ps = _titulos(com_hz=False)
    for i, (m, p) in enumerate((("MDDZ", "C1"), ("MDDZ", "C2"), ("MDDP", "C3"))):
        top = 220 + 12 * i
        ps += [_h(m, 55, top), _h(p, 148, top)]
    ps += [_h("560", 655, 226), _h("37,0", 687, 226)]  # centrado entre C1 e C2
    ps += [_h("5x0", 655, 244), _h("-", 690, 244)]  # ilegível / vazio
    ps += [_h("99", 690, 300)]  # longe das linhas (total de rodapé): ignorado
    t = interpretar(ps)
    assert [(ln.rpm, ln.potencia_kw, ln.rpm_mesclado) for ln in t.linhas] == [
        (560, 37, True),
        (560, 37, True),
        (None, None, False),
    ]
    assert t.cabecalho.polos is None
    assert any("Hz / polos" in a for a in t.avisos)
    assert any("C3" in a and "ilegível '5x0'" in a for a in t.avisos)


def test_legenda_encerra_a_tabela() -> None:
    ps = _titulos() + [_h("MDDY", 55, 220), _h("T1", 148, 220), _h("600", 655, 220)]
    ps += [Palavra("11,0", 687, 707, 220, 228)]
    ps += [_h("Posição:", 55, 260), _h("A", 148, 260)]
    t = interpretar(ps)
    assert [ln.passagem for ln in t.linhas] == ["T1"]
    assert t.cabecalho.rpm_sincrona == 1800


# ------------------------------------------------------------------ linha de comando


def test_cli_ler_pdf(tmp_path: Path) -> None:
    r = CliRunner().invoke(app, ["ler-pdf", str(PDF)])
    assert r.exit_code == 0, r.output
    assert "60 Hz / 6 polos (1200 rpm)" in r.output and "10 linha(s) lida(s)" in r.output
    assert "MDDQ" in r.output and "[mesclado]" in r.output
    ruim = tmp_path / "x.pdf"
    ruim.write_bytes(b"nada")
    r = CliRunner().invoke(app, ["ler-pdf", str(ruim)])
    assert r.exit_code == 1 and "Erro:" in r.output
