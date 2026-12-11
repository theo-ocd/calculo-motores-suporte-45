"""Leitura do PDF da Tabela de Raiação (I/O). O cálculo fica em `raiacao` (puro).

PDF com texto: as palavras vêm do pdfplumber. PDF com o texto convertido em desenho
(impresso para PDF com as letras em curvas): as letras são reconhecidas pelo formato
(`glifos`, com as referências de `glifos_referencia.json`)."""

from __future__ import annotations

import io
import json
from functools import lru_cache
from pathlib import Path

from . import glifos
from .raiacao import ErroLeitura, Palavra, TabelaRaiacao, interpretar

REFERENCIAS = Path(__file__).with_name("glifos_referencia.json")
MIN_PECAS = 50  # menos que isso: não é texto desenhado
_MAIOR_PECA = 15.0  # pt: contornos maiores (logotipo, quadros) não são letras


@lru_cache(maxsize=1)
def modelo_glifos() -> glifos.Modelo:
    return glifos.Modelo.de_json(json.loads(REFERENCIAS.read_text(encoding="utf-8")))


def _pagina(origem: Path | bytes):
    import pdfplumber

    fonte = io.BytesIO(origem) if isinstance(origem, bytes) else origem
    try:
        pdf = pdfplumber.open(fonte)
    except Exception as e:  # PDF corrompido, protegido etc.
        raise ErroLeitura(f"não foi possível abrir o PDF: {e}") from e
    if not pdf.pages:
        pdf.close()
        raise ErroLeitura("PDF sem páginas")
    return pdf


def pecas_da_pagina(pagina) -> list[glifos.Peca]:
    """Contornos e retângulos preenchidos pequenos (candidatos a pedaços de letras)."""
    pecas: list[glifos.Peca] = []
    for c in pagina.curves:
        if c.get("fill") and c.get("path"):
            pecas += [glifos.peca(p) for p in glifos.achatar(c["path"])]
    for r in pagina.rects:
        if r.get("fill"):
            pecas.append(glifos.retangulo(r["x0"], r["top"], r["x1"], r["bottom"]))
    return [p for p in pecas if 0 < max(p.w, p.h) < _MAIOR_PECA]


def pecas_do_pdf(origem: Path | bytes) -> list[glifos.Peca]:
    with _pagina(origem) as pdf:
        return pecas_da_pagina(pdf.pages[0])


def anotacoes_da_pagina(pagina) -> list[Palavra]:
    """Comentários de texto (FreeText) colados sobre a página, com a sua caixa."""
    saida: list[Palavra] = []
    for a in pagina.annots or ():
        tipo = (a.get("data") or {}).get("Subtype", "")
        tipo = getattr(tipo, "name", tipo)  # PSLiteral do pdfminer
        if isinstance(tipo, bytes):
            tipo = tipo.decode("latin-1")
        texto = (a.get("contents") or "").strip()
        if tipo == "FreeText" and texto:
            saida.append(Palavra(texto, a["x0"], a["x1"], a["top"], a["bottom"]))
    return saida


def anotacoes_do_pdf(origem: Path | bytes) -> list[Palavra]:
    try:
        with _pagina(origem) as pdf:
            return anotacoes_da_pagina(pdf.pages[0])
    except ErroLeitura:
        raise
    except Exception:  # anotação malformada não impede a leitura da tabela
        return []


def palavras_do_pdf(origem: Path | bytes) -> list[Palavra]:
    """Palavras posicionadas da primeira página (o modelo tem uma página só)."""
    try:
        with _pagina(origem) as pdf:
            pg = pdf.pages[0]
            brutas = pg.extract_words()
            if brutas:
                return [
                    Palavra(
                        w["text"],
                        w["x0"],
                        w["x1"],
                        w["top"],
                        w["bottom"],
                        vertical=not w["upright"],
                    )
                    for w in brutas
                ]
            pecas = pecas_da_pagina(pg)
    except ErroLeitura:
        raise
    except Exception as e:
        raise ErroLeitura(f"não foi possível ler o PDF: {e}") from e
    if len(pecas) < MIN_PECAS:
        raise ErroLeitura("o PDF não tem texto (página escaneada ou vazia)")
    return glifos.reconhecer(pecas, modelo_glifos())


def ler_pdf(origem: Path | bytes) -> TabelaRaiacao:
    """Tabela de Raiação de um arquivo PDF (ou do conteúdo em bytes, vindo da interface)."""
    return interpretar(palavras_do_pdf(origem), anotacoes_do_pdf(origem))
