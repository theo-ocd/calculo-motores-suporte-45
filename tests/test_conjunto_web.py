"""C2: botão "importar conjunto" — leitura do PDF pela API e pela página."""

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tensorcad.loader import carregar_diretorio, carregar_padroes
from tensorcad.web import api, servidor

DADOS = Path(__file__).resolve().parents[1] / "data"
PDF = Path(__file__).parent / "dados" / "raiacao_sintetica.pdf"


@pytest.fixture(scope="module")
def ctx() -> api.Contexto:
    return api.Contexto(
        carregar_diretorio(DADOS), carregar_padroes(DADOS / "padrao"), DADOS, DADOS / "padrao"
    )


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def test_api_ler_pdf(ctx) -> None:
    r = api.ler_pdf(ctx, {"nome": "x.pdf", "pdf_base64": _b64(PDF.read_bytes())})
    assert r["nome_arquivo"] == "x.pdf"
    assert r["cabecalho"]["rpm_sincrona"] == 1200 and r["cabecalho"]["polos"] == 6
    assert r["cabecalho"]["observacao"] == "Moinho Teste"
    assert len(r["linhas"]) == 10 and r["avisos"] == []
    t1 = r["linhas"][0]
    assert (t1["modelo"], t1["passagem"], t1["rpm"], t1["potencia_kw"]) == ("MDDQ", "T1", 620, 30)
    assert t1["duplo"] and t1["rpm_mesclado"] and not t1["kw_mesclado"]
    assert [ln["tem_acionamento"] for ln in r["linhas"]].count(False) == 1
    json.dumps(r)  # serializável


@pytest.mark.parametrize(
    ("corpo", "trecho"),
    [
        ({}, "envie o arquivo"),
        ({"pdf_base64": 5}, "envie o arquivo"),
        ({"pdf_base64": "@@@"}, "corrompido"),
        ({"pdf_base64": ""}, "vazio"),
        ({"pdf_base64": _b64(b"nao e pdf")}, "não foi possível abrir"),
    ],
)
def test_api_ler_pdf_erros(ctx, corpo, trecho) -> None:
    with pytest.raises(api.ErroEntrada) as exc:
        api.ler_pdf(ctx, corpo)
    assert trecho in exc.value.erros["pdf"]


def test_api_ler_pdf_nao_e_tabela(ctx, tmp_path: Path) -> None:
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(tmp_path / "a.pdf"))
    c.drawString(100, 700, "outro documento")
    c.save()
    with pytest.raises(api.ErroEntrada) as exc:
        api.ler_pdf(ctx, {"pdf_base64": _b64((tmp_path / "a.pdf").read_bytes())})
    assert "não parece uma Tabela de Raiação" in exc.value.erros["pdf"]


def test_rota_http_aceita_pdf_maior_que_o_limite_comum(ctx) -> None:
    srv = servidor.iniciar_em_thread(ctx)
    try:
        base = servidor.url_de(srv)
        # PDF válido + comentário no fim: corpo > 256 kB (limite das outras rotas)
        grande = PDF.read_bytes() + b"\n%" + b"x" * 300_000 + b"\n"
        corpo = json.dumps({"nome": "g.pdf", "pdf_base64": _b64(grande)}).encode()
        assert len(corpo) > servidor.LIMITE_CORPO
        req = urllib.request.Request(
            base + "api/ler_pdf", corpo, {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            assert len(json.load(r)["linhas"]) == 10
        req = urllib.request.Request(
            base + "api/setup", corpo, {"Content-Type": "application/json"}
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=20)
        assert exc.value.code == 413
    finally:
        srv.shutdown()
        srv.server_close()


def test_importar_conjunto_no_navegador(ctx) -> None:
    sync = pytest.importorskip("playwright.sync_api")
    srv = servidor.iniciar_em_thread(ctx)
    try:
        with sync.sync_playwright() as p:
            exe = os.environ.get("TENSORCAD_CHROMIUM")
            nav = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            try:
                pg = nav.new_page(viewport={"width": 1400, "height": 900})
                erros: list[str] = []
                pg.on("pageerror", lambda e: erros.append(str(e)))
                pg.goto(servidor.url_de(srv))
                pg.wait_for_selector("#conexao[data-estado='ok']", timeout=10_000)
                pg.click("#aba-setups")
                assert pg.locator("#conjunto").is_hidden()
                pg.click("#btn-conjunto")
                assert pg.locator("#conjunto").is_visible()
                # arquivo inválido: erro legível, sem tabela
                pg.set_input_files(
                    "#arquivo-conjunto",
                    files=[{"name": "ruim.pdf", "mimeType": "application/pdf", "buffer": b"x"}],
                )
                pg.wait_for_selector("#conjunto-erro:not([hidden])", timeout=10_000)
                assert "ruim.pdf" in pg.inner_text("#conjunto-erro")
                assert pg.locator("#conjunto-linhas tbody tr").count() == 0
                # PDF sintético
                pg.set_input_files("#arquivo-conjunto", str(PDF))
                pg.wait_for_selector("#conjunto-linhas tbody tr", timeout=10_000)
                assert pg.locator("#conjunto-erro").is_hidden()
                assert pg.locator("#conjunto-linhas tbody tr").count() == 10
                cab = pg.inner_text("#conjunto-cabecalho")
                assert "Moinho Teste" in cab and "60 Hz / 6 polos → 1.200 rpm" in cab
                assert pg.locator("#conjunto-linhas tr.par-duplo").count() == 6
                assert pg.locator("#conjunto-linhas tr.sem-acionamento").count() == 1
                assert "10 linha(s)" in pg.inner_text("#conjunto-arquivo")
                pg.keyboard.press("Escape")
                assert pg.locator("#conjunto").is_hidden()
                assert erros == []
            finally:
                nav.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_gerar_setups_do_conjunto_no_navegador(ctx) -> None:
    """C3: correia comum → setups calculados por linha → troca de polia → gerar e salvar."""
    sync = pytest.importorskip("playwright.sync_api")
    srv = servidor.iniciar_em_thread(ctx)
    try:
        with sync.sync_playwright() as p:
            exe = os.environ.get("TENSORCAD_CHROMIUM")
            nav = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            try:
                pg = nav.new_page(viewport={"width": 1500, "height": 900}, accept_downloads=True)
                erros: list[str] = []
                pg.on("pageerror", lambda e: erros.append(str(e)))
                pg.goto(servidor.url_de(srv))
                pg.wait_for_selector("#conexao[data-estado='ok']", timeout=10_000)
                pg.evaluate("localStorage.clear()")
                pg.reload()
                pg.wait_for_selector("#conexao[data-estado='ok']", timeout=10_000)
                pg.click("#aba-setups")
                pg.click("#btn-conjunto")
                pg.set_input_files("#arquivo-conjunto", str(PDF))
                pg.wait_for_selector("#conjunto-parametros:not([hidden])", timeout=10_000)
                # só a correia comum no formulário; polia da máquina e rpm vão por linha
                assert pg.locator("#conjunto-polia-maquina, #conjunto-rpm").count() == 0
                assert pg.locator("#btn-conjunto-gerar").is_disabled()
                pg.fill("#conjunto-correia", "5000")
                pg.wait_for_function(
                    "document.querySelector('#conjunto-resumo').textContent"
                    ".startsWith('8 de 8 setup(s) marcados')",
                    timeout=10_000,
                )
                t1 = pg.locator("#conjunto-linhas tr[data-indice='1']")
                POLIA_M = "select[aria-label^='polia do motor']"
                assert "180" in t1.locator(POLIA_M).inner_text()
                correia = t1.locator("input[aria-label^='correia']")
                assert correia.get_attribute("placeholder") == "6.000"
                pm = t1.locator("input[aria-label^='polia da máquina']")
                assert pm.get_attribute("placeholder") == "355"
                rpm = t1.locator("select[aria-label^='rpm do motor']")
                assert rpm.input_value() == "" and "PDF (1.200)" in rpm.inner_text()
                assert "banco 2" in t1.inner_text()
                # troca da polia da C7 (linha 10): recalcula
                c7 = pg.locator("#conjunto-linhas tr[data-indice='10']")
                c7.locator(POLIA_M).select_option("160")
                pg.wait_for_function(
                    "document.querySelector(\"#conjunto-linhas tr[data-indice='10']\")"
                    ".innerText.includes('540,8')",
                    timeout=10_000,
                )
                # polia da máquina e rpm só da C7: 1800 · 160 / 400 = 720,0
                c7.locator("input[aria-label^='polia da máquina']").fill("400")
                c7.locator("input[aria-label^='polia da máquina']").dispatch_event("change")
                pg.wait_for_function(
                    "document.querySelector(\"#conjunto-linhas tr[data-indice='10'] "
                    "input[aria-label^='polia da máquina']\").placeholder === '400'",
                    timeout=10_000,
                )
                c7.locator("select[aria-label^='rpm do motor']").select_option("1800")
                pg.wait_for_function(
                    "document.querySelector(\"#conjunto-linhas tr[data-indice='10']\")"
                    ".innerText.includes('720,0')",
                    timeout=10_000,
                )
                assert (
                    t1.locator("input[aria-label^='polia da máquina']").get_attribute("placeholder")
                    == "355"
                )
                # seleção: o par com um motor (linhas 5 e 6) sai junto; linha sem setup sem caixa
                assert (
                    pg.locator("#conjunto-linhas tr[data-indice='9'] input[type=checkbox]").count()
                    == 0
                )
                pg.uncheck("#conjunto-linhas tr[data-indice='5'] input[type=checkbox]")
                assert not pg.is_checked(
                    "#conjunto-linhas tr[data-indice='6'] input[type=checkbox]"
                )
                assert pg.inner_text("#conjunto-resumo").startswith("7 de 8")
                assert pg.evaluate("document.querySelector('#conjunto-todos').indeterminate")
                pg.click("#btn-conjunto-gerar")
                lib = pg.evaluate("JSON.parse(localStorage.getItem('tensorcad.setups.v1'))")
                nomes = [s["nome"] for s in lib["setups"]]
                assert len(nomes) == 7 and "C1A+C2A" not in nomes
                pg.click("#conjunto-todos")  # parcial → todos
                assert pg.inner_text("#conjunto-resumo").startswith("8 de 8")
                pg.uncheck("#conjunto-todos")
                assert pg.locator("#btn-conjunto-gerar").is_disabled()
                pg.check("#conjunto-todos")
                assert pg.inner_text("#conjunto-resumo").startswith("8 de 8")
                pg.click("#btn-conjunto-gerar")
                lib = pg.evaluate("JSON.parse(localStorage.getItem('tensorcad.setups.v1'))")
                nomes = [s["nome"] for s in lib["setups"]]
                assert len(nomes) == 8 and "C1A+C2A" in nomes
                c7s = next(s for s in lib["setups"] if s["nome"] == "C7")
                assert c7s["polia_motor"] == 160
                # gerar de novo substitui pelo nome, sem duplicar
                pg.click("#btn-conjunto-gerar")
                lib = pg.evaluate("JSON.parse(localStorage.getItem('tensorcad.setups.v1'))")
                assert len(lib["setups"]) == 8
                with pg.expect_download() as dl:
                    pg.click("#btn-conjunto-salvar")
                assert dl.value.suggested_filename.startswith("setups_")
                assert erros == []
            finally:
                nav.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_altura_unica_no_navegador(ctx) -> None:
    """C4: altura única dos setups marcados, 45° e horizontal."""
    sync = pytest.importorskip("playwright.sync_api")
    srv = servidor.iniciar_em_thread(ctx)
    try:
        with sync.sync_playwright() as p:
            exe = os.environ.get("TENSORCAD_CHROMIUM")
            nav = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            try:
                pg = nav.new_page(viewport={"width": 1500, "height": 1200})
                erros: list[str] = []
                pg.on("pageerror", lambda e: erros.append(str(e)))
                pg.goto(servidor.url_de(srv))
                pg.wait_for_selector("#conexao[data-estado='ok']", timeout=10_000)
                pg.click("#aba-setups")
                pg.click("#btn-conjunto")
                assert pg.locator("#conjunto-altura").is_hidden()
                pg.set_input_files("#arquivo-conjunto", str(PDF))
                pg.fill("#conjunto-correia", "5000")
                pg.wait_for_function(
                    "document.querySelector('#conjunto-resumo').textContent.startsWith('8 de 8')",
                    timeout=10_000,
                )
                assert pg.locator("#conjunto-altura").is_visible()
                assert pg.locator("#conjunto-comprimento").is_hidden()
                # 45°: o par C1A+C2A impede; C7 (chapa 132) fica de fora
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-tabela:not([hidden])", timeout=30_000)
                linhas = pg.locator("#conjunto-altura-tabela tbody tr")
                assert linhas.count() == 7
                assert "C1A+C2A" in pg.inner_text("#conjunto-altura-tabela tr.limitante")
                msg = pg.inner_text("#conjunto-altura-msg")
                assert msg.startswith("Melhor altura (não atende todos)") and "C7-140-5000" in msg
                # desmarcar o par: altura anterior some; recalcular dá altura única
                pg.uncheck("#conjunto-linhas tr[data-indice='5'] input[type=checkbox]")
                assert pg.locator("#conjunto-altura-tabela").is_hidden()
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-tabela:not([hidden])", timeout=30_000)
                assert pg.inner_text("#conjunto-altura-msg").startswith("Altura única: H =")
                assert linhas.count() == 6
                # horizontal: comprimento obrigatório
                pg.check("input[name='conjunto-metodo'][value='horizontal']")
                assert pg.locator("#conjunto-comprimento").is_visible()
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-form .campo.invalido", timeout=10_000)
                pg.fill("#conjunto-comprimento", "1500")
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-tabela:not([hidden])", timeout=30_000)
                assert pg.inner_text("#conjunto-altura-msg").startswith(
                    "Altura única: altura do tubo ="
                )
                # horizontal: folgas em mm na altura única, além da folga relativa
                cab = pg.locator("#conjunto-altura-tabela thead th").all_inner_texts()
                for titulo in (
                    "g 0 % / 3 % (mm)",
                    "folga da porca (mm)",
                    "folga em x (mm)",
                    "folga relativa",
                ):
                    assert titulo in cab
                assert "Folga no conjunto" not in cab
                celulas = linhas.first.locator("td").all_inner_texts()
                assert re.fullmatch(r"\d+,\d / \d+,\d", celulas[cab.index("g 0 % / 3 % (mm)")])
                assert re.fullmatch(
                    r"-?\d+,\d \((0|3) %\)", celulas[cab.index("folga da porca (mm)")]
                )
                assert pg.locator("#conjunto-altura-dica-h").is_visible()
                assert "relativa × 60 mm" in pg.inner_text("#conjunto-altura-dica-h")
                # de volta ao 45°: colunas antigas, sem a dica do horizontal
                pg.check("input[name='conjunto-metodo'][value='45']")
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-tabela:not([hidden])", timeout=30_000)
                cab = pg.locator("#conjunto-altura-tabela thead th").all_inner_texts()
                assert "Folga no conjunto" in cab and "folga da porca (mm)" not in cab
                assert pg.locator("#conjunto-altura-dica-h").is_hidden()
                assert erros == []
            finally:
                nav.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_levar_conjunto_para_o_layout(ctx) -> None:
    """C5: projeto novo com um caso por setup, a altura única e os casos de banco 2 em O2."""
    sync = pytest.importorskip("playwright.sync_api")
    srv = servidor.iniciar_em_thread(ctx)
    try:
        with sync.sync_playwright() as p:
            exe = os.environ.get("TENSORCAD_CHROMIUM")
            nav = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            try:
                pg = nav.new_page(viewport={"width": 1500, "height": 1100})
                erros: list[str] = []
                dialogos: list[str] = []
                pg.on("pageerror", lambda e: erros.append(str(e)))
                pg.on("dialog", lambda d: (dialogos.append(d.message), d.accept()))
                pg.goto(servidor.url_de(srv))
                pg.wait_for_selector("#conexao[data-estado='ok']", timeout=10_000)
                # projeto atual com um caso preenchido: pede confirmação para substituir
                pg.fill("#R_min", "2086")
                pg.fill("#R_max", "2161")
                pg.click("#aba-setups")
                pg.click("#btn-conjunto")
                pg.set_input_files("#arquivo-conjunto", str(PDF))
                pg.fill("#conjunto-correia", "5000")
                pg.wait_for_function(
                    "document.querySelector('#conjunto-resumo').textContent.startsWith('8 de 8')",
                    timeout=10_000,
                )
                assert pg.locator("#btn-conjunto-layout").is_disabled()
                pg.uncheck("#conjunto-linhas tr[data-indice='5'] input[type=checkbox]")
                pg.click("#btn-conjunto-altura")
                pg.wait_for_selector("#conjunto-altura-tabela:not([hidden])", timeout=30_000)
                pg.click("#btn-conjunto-layout")
                pg.wait_for_function("document.body.dataset.aba === 'layout'", timeout=10_000)
                assert len(dialogos) == 1 and "será substituído" in dialogos[0]
                assert pg.locator("#conjunto").is_hidden()
                assert pg.input_value("#nome-projeto") == "00000-PFD-0000_Moinho Teste"
                proj = pg.evaluate("Projeto.serializar()")
                assert proj["layout"] == "inclinado_45" and 1600 < proj["cota"] < 1640
                casos = {c["caso_id"]: c for c in proj["casos"]}
                assert list(casos) == [
                    "T1-180-6000",
                    "T2-180-5000",
                    "T3-170-5000",
                    "T4-170-5000",
                    "C1B-170-6000",
                    "C2B-170-5000",
                ]
                assert casos["T1-180-6000"]["centro"] == "O2"
                assert casos["T2-180-5000"]["centro"] == "O1"
                assert casos["T1-180-6000"]["motor_id"] == "IEC-200L-4P"
                assert casos["T1-180-6000"]["setup"]["sufixo"] == "-180-6000"
                assert proj["conjunto"]["metodo"] == "45" and len(proj["conjunto"]["setups"]) == 6
                # caso ativo (T1): aviso de O2 e cálculo pelo O2
                assert pg.locator("#info-centro").is_visible()
                pg.locator("#lista-casos li", has_text="T2-").first.click()
                pg.wait_for_function("document.querySelector('#info-centro').hidden")
                assert erros == []
            finally:
                nav.close()
    finally:
        srv.shutdown()
        srv.server_close()
