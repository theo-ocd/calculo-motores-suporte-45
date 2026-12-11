"""PDF sem texto: letras desenhadas (contornos) reconhecidas pelo formato (`glifos`)."""

import json
from pathlib import Path

import numpy as np
import pdfplumber
import pytest

from tensorcad import glifos
from tensorcad.leitor_pdf import (
    REFERENCIAS,
    anotacoes_do_pdf,
    ler_pdf,
    modelo_glifos,
    palavras_do_pdf,
)
from tensorcad.raiacao import ErroLeitura, Palavra, interpretar

DADOS = Path(__file__).parent / "dados"
PDF = DADOS / "raiacao_sintetica.pdf"
CURVAS = DADOS / "raiacao_sintetica_curvas.pdf"


# ----------------------------------------------------------------- PDF inteiro


def test_pdf_em_curvas_nao_tem_texto() -> None:
    with pdfplumber.open(CURVAS) as pdf:
        pg = pdf.pages[0]
        assert pg.chars == [] and len(pg.curves) > 500


def test_pdf_em_curvas_le_a_mesma_tabela_do_pdf_com_texto() -> None:
    a, b = ler_pdf(PDF), ler_pdf(CURVAS)
    assert b.cabecalho == a.cabecalho
    assert b.linhas == a.linhas


def test_anotacao_sobre_celula_vira_aviso_sem_trocar_o_valor() -> None:
    t = ler_pdf(CURVAS)
    assert t.linhas[3].potencia_kw == 18.5  # o impresso, não o "37" da anotação
    assert t.avisos == (
        "linha 4 (T4): anotação '37' sobre a coluna Motor / kW; o valor usado é o impresso "
        "('18,5'), confira",
    )
    assert anotacoes_do_pdf(PDF) == []


def test_pdf_sem_texto_e_sem_desenho(tmp_path: Path) -> None:
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(tmp_path / "vazio.pdf"))
    c.rect(100, 100, 300, 200)  # só um quadro
    c.save()
    with pytest.raises(ErroLeitura, match="não tem texto"):
        ler_pdf(tmp_path / "vazio.pdf")


def test_gerador_reproduz_o_pdf_em_curvas(tmp_path: Path) -> None:
    pytest.importorskip("reportlab")
    pytest.importorskip("fontTools")
    import importlib.util

    spec = importlib.util.spec_from_file_location("gerador", DADOS / "gerar_raiacao_sintetica.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not mod.FONTE_CURVAS.exists():
        pytest.skip("Liberation Sans não instalada")
    assert ler_pdf(mod.gerar(tmp_path / "x.pdf", curvas=True)) == ler_pdf(CURVAS)


def test_palavras_verticais_saem_como_no_pdfplumber() -> None:
    """Texto vertical com as letras invertidas, como `extract_words` entrega."""
    texto = {w.texto for w in palavras_do_pdf(PDF) if w.vertical}
    curvas = {w.texto for w in palavras_do_pdf(CURVAS) if w.vertical}
    for t in ("oledoM", "megassaP", "MPR", "rotoM", "Wk", "zH", "solop"):
        assert t in texto and t in curvas


# ----------------------------------------------------------------- núcleo


def _ret(x0: float, top: float, x1: float, bottom: float) -> glifos.Peca:
    return glifos.retangulo(x0, top, x1, bottom)


def test_furo_vai_para_a_letra_que_o_contem() -> None:
    o = _ret(0, 0, 4, 6)
    furo = _ret(1, 1, 3, 5)
    ao_lado = _ret(5, 0, 9, 6)
    gs = glifos.agrupar([o, furo, ao_lado])
    assert sorted(len(g.pecas) for g in gs) == [1, 2]


def test_pingo_do_i_e_dois_pontos() -> None:
    haste = _ret(0, 2, 0.8, 7)
    pingo = _ret(0, 0, 0.8, 0.8)
    ponto_a = _ret(3, 3, 3.8, 3.8)
    ponto_b = _ret(3, 6.2, 3.8, 7)
    gs = glifos.agrupar([haste, pingo, ponto_a, ponto_b])
    assert len(gs) == 2 and all(len(g.pecas) == 2 for g in gs)


def test_sinal_de_igual_e_letras_separadas() -> None:
    barra_a = _ret(0, 2, 4, 2.6)
    barra_b = _ret(0, 4, 4, 4.6)
    letra = _ret(6, 0, 10, 6)
    gs = glifos.agrupar([barra_a, barra_b, letra])
    assert sorted(len(g.pecas) for g in gs) == [1, 2]


def test_modelo_json_ida_e_volta() -> None:
    m = modelo_glifos()
    d = json.loads(REFERENCIAS.read_text(encoding="utf-8"))
    assert len(m.referencias) == len(d["letras"]) > 100
    m2 = glifos.Modelo.de_json(m.para_json())
    for a, b in zip(m.referencias, m2.referencias, strict=True):
        assert a.letra == b.letra and np.allclose(a.imagem, b.imagem, atol=1 / 255)
    with pytest.raises(ValueError):
        glifos.Modelo.de_json({"formato": "outro"})


def test_letras_desenhadas_reconhecidas_de_pe_e_giradas() -> None:
    """Contornos de cada letra do PDF em curvas: o texto lido bate com o PDF de texto."""
    de_pe = {w.texto for w in palavras_do_pdf(CURVAS) if not w.vertical}
    for t in ("CLIENTE", "FICTICIO", "Cidade", "Brasil", "00000-PFD-0000", "01/01/2026"):
        assert t in de_pe
    for t in ("MDDP", "MDDY", "M", "D", "Q", "T1", "C1A", "620", "18,5", "11,0", "7,5"):
        assert t in de_pe


# ----------------------------------------------------------------- raiação


def test_texto_vertical_solto_abaixo_do_cabecalho_nao_vira_coluna() -> None:
    palavras = palavras_do_pdf(PDF)
    kw = next(w for w in palavras if w.texto == "18,5")
    lixo = Palavra("-", kw.x0, kw.x0 + 0.7, kw.top + 30, kw.top + 32, vertical=True)
    assert interpretar([*palavras, lixo]) == interpretar(palavras)


def test_anotacao_fora_da_tabela_e_ignorada() -> None:
    palavras = palavras_do_pdf(PDF)
    fora = Palavra("ok", 300, 310, 10, 20)
    assert interpretar(palavras, [fora]).avisos == ()
