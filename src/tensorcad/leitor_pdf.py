"""Leitura do PDF da Tabela de Raiação (I/O). O cálculo fica em `raiacao` (puro)."""

from __future__ import annotations

from pathlib import Path

from .raiacao import ErroLeitura, Palavra, TabelaRaiacao, interpretar


def palavras_do_pdf(origem: Path | bytes) -> list[Palavra]:
    """Palavras posicionadas da primeira página (o modelo tem uma página só)."""
    import io

    import pdfplumber

    fonte = io.BytesIO(origem) if isinstance(origem, bytes) else origem
    try:
        with pdfplumber.open(fonte) as pdf:
            if not pdf.pages:
                raise ErroLeitura("PDF sem páginas")
            brutas = pdf.pages[0].extract_words()
    except ErroLeitura:
        raise
    except Exception as e:  # PDF corrompido, protegido etc.
        raise ErroLeitura(f"não foi possível abrir o PDF: {e}") from e
    return [
        Palavra(w["text"], w["x0"], w["x1"], w["top"], w["bottom"], vertical=not w["upright"])
        for w in brutas
    ]


def ler_pdf(origem: Path | bytes) -> TabelaRaiacao:
    """Tabela de Raiação de um arquivo PDF (ou do conteúdo em bytes, vindo da interface)."""
    return interpretar(palavras_do_pdf(origem))
