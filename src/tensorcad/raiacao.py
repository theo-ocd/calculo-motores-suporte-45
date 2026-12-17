"""Leitura da "Tabela de Raiação" (PDF de motores e velocidades) — núcleo puro.

Recebe as palavras da página com a posição de cada uma (vindas de `leitor_pdf`) e devolve
a tabela tipada: cabeçalho (cliente, diagrama, observação, Hz e polos) e uma linha por
passagem com modelo, passagem, RPM exigida e potência do motor.

Regras (docs/setups_conjunto.md, C0):
- os títulos das colunas são verticais; a coluna de cada valor é a do título mais próximo;
- só Modelo, Passagem, RPM e Motor / kW são lidos; o resto da tabela é ignorado;
- um valor de RPM ou kW centrado entre duas linhas é uma célula mesclada (motor único do
  banco duplo) e vale para as duas, marcado como mesclado;
- nada é inventado: valor ilegível fica None e gera aviso.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

MODELOS_DUPLOS = frozenset({"MDDQ", "MDDZ"})  # MDDY e MDDP são bancos simples (C0)

ROTULOS_CABECALHO = {
    "cliente:": "cliente",
    "cidade:": "cidade",
    "país:": "pais",
    "capacidade:": "capacidade",
    "diagrama-no.:": "diagrama",
    "data:": "data",
    "observação:": "observacao",
}

_HZ_POLOS = re.compile(r"(\d{2})\s*hz\s*/\s*(\d{1,2})\s*polos", re.IGNORECASE)
_TOL_LINHA = 2.5  # mm de página (pt): palavras na mesma linha
_TOL_COLUNA = 4.0  # pt: palavras verticais do mesmo título
_VAO_TITULO = 12.0  # pt: vão vertical máximo entre palavras do mesmo título


class ErroLeitura(ValueError):
    """O PDF não tem o formato da Tabela de Raiação."""


@dataclass(frozen=True)
class Palavra:
    texto: str
    x0: float
    x1: float
    top: float
    bottom: float
    vertical: bool = False

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def yc(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass(frozen=True)
class Cabecalho:
    cliente: str | None = None
    cidade: str | None = None
    pais: str | None = None
    capacidade: str | None = None
    diagrama: str | None = None
    data: str | None = None
    observacao: str | None = None
    frequencia_hz: int | None = None
    polos: int | None = None

    @property
    def rpm_sincrona(self) -> float | None:
        """120·f/p (rotação síncrona, como na lista WEG da S0)."""
        if not self.frequencia_hz or not self.polos:
            return None
        return 120 * self.frequencia_hz / self.polos


@dataclass(frozen=True)
class LinhaRaiacao:
    indice: int  # ordem na tabela, a partir de 1
    modelo: str  # sem espaços (o PDF espaça as letras: "M D D Q")
    passagem: str
    rpm: float | None
    potencia_kw: float | None
    rpm_mesclado: bool = False
    kw_mesclado: bool = False

    @property
    def duplo(self) -> bool:
        return self.modelo.upper() in MODELOS_DUPLOS

    @property
    def tem_acionamento(self) -> bool:
        return self.rpm is not None and self.potencia_kw is not None


@dataclass(frozen=True)
class TabelaRaiacao:
    cabecalho: Cabecalho
    linhas: tuple[LinhaRaiacao, ...]
    avisos: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class _Coluna:
    titulo: str
    xc: float
    bottom: float


def numero(texto: str) -> float | None:
    """'45,0' → 45.0; '-', '' ou texto → None."""
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


def _agrupar(itens: Sequence[Palavra], chave, tol: float) -> list[list[Palavra]]:
    grupos: list[list[Palavra]] = []
    for p in sorted(itens, key=chave):
        if grupos and abs(chave(p) - chave(grupos[-1][-1])) <= tol:
            grupos[-1].append(p)
        else:
            grupos.append([p])
    return grupos


def _colunas(verticais: Sequence[Palavra]) -> list[_Coluna]:
    """Títulos verticais: cada grupo de palavras com o mesmo x é um título.

    O texto vertical sai das bibliotecas de PDF com as letras de cada palavra invertidas e as
    palavras de baixo para cima; aqui ele é remontado na ordem de leitura.
    """
    cols = []
    for g in _agrupar(verticais, lambda p: p.x0, _TOL_COLUNA):
        # mesmo x, mas longe na vertical (marca solta abaixo do título): título à parte
        partes: list[list[Palavra]] = []
        for p in sorted(g, key=lambda p: p.top):
            if partes and p.top - partes[-1][-1].bottom <= _VAO_TITULO:
                partes[-1].append(p)
            else:
                partes.append([p])
        for parte in partes:
            parte.sort(key=lambda p: -p.top)
            titulo = " ".join(p.texto[::-1] for p in parte)
            cols.append(
                _Coluna(titulo, statistics.fmean(p.xc for p in parte), max(p.bottom for p in parte))
            )
    return cols


def _norm(t: str) -> str:
    return " ".join(t.lower().split())


def _achar(cols: Sequence[_Coluna], teste) -> _Coluna | None:
    return next((c for c in cols if teste(_norm(c.titulo))), None)


def _linhas(palavras: Iterable[Palavra]) -> list[list[Palavra]]:
    return [
        sorted(g, key=lambda p: p.x0) for g in _agrupar(list(palavras), lambda p: p.top, _TOL_LINHA)
    ]


def _cabecalho(horizontais: Sequence[Palavra], cols: Sequence[_Coluna]) -> Cabecalho:
    campos: dict[str, str] = {}
    for linha in _linhas(horizontais):
        atual: str | None = None
        for p in linha:
            texto = p.texto
            # rótulo colado no valor ("Diagrama-No.:00000") quando o espaço é pequeno
            rot = next((r for r in ROTULOS_CABECALHO if texto.lower().startswith(r)), None)
            if rot:
                atual = ROTULOS_CABECALHO[rot]
                campos.setdefault(atual, "")
                texto = texto[len(rot) :]
            if atual and texto:
                campos[atual] = (campos[atual] + " " + texto).strip()
    hz = polos = None
    textos = [c.titulo for c in cols] + [
        " ".join(p.texto for p in ln) for ln in _linhas(horizontais)
    ]
    for t in textos:
        m = _HZ_POLOS.search(t)
        if m:
            hz, polos = int(m.group(1)), int(m.group(2))
            break
    return Cabecalho(**{k: (v or None) for k, v in campos.items()}, frequencia_hz=hz, polos=polos)


def interpretar(palavras: Sequence[Palavra], anotacoes: Sequence[Palavra] = ()) -> TabelaRaiacao:
    """Tabela de Raiação a partir das palavras posicionadas de uma página.

    `anotacoes`: comentários de texto colados sobre o PDF (ex. um "37" em vermelho sobre a
    potência). Não substituem o valor impresso; cada um sobre uma célula vira aviso."""
    verticais = [p for p in palavras if p.vertical]
    horizontais = [p for p in palavras if not p.vertical]
    todas = _colunas(verticais)
    col_modelo = _achar(todas, lambda t: t == "modelo")
    col_pass = _achar(todas, lambda t: t == "passagem")
    col_rpm = _achar(todas, lambda t: t == "rpm")
    col_kw = _achar(todas, lambda t: "kw" in t and "motor" in t)
    faltam = [
        n
        for n, c in (
            ("Modelo", col_modelo),
            ("Passagem", col_pass),
            ("RPM", col_rpm),
            ("Motor / kW", col_kw),
        )
        if c is None
    ]
    if faltam:
        raise ErroLeitura(
            "não parece uma Tabela de Raiação: coluna(s) "
            + ", ".join(faltam)
            + " não encontrada(s)"
        )
    assert col_modelo and col_pass and col_rpm and col_kw
    cab = _cabecalho(horizontais, todas)
    avisos: list[str] = []
    if cab.rpm_sincrona is None:
        avisos.append(
            "Hz / polos do motor não encontrados no PDF (ex.: '60 Hz / 6 polos'): "
            "usados 6 polos / 60 Hz (a frequência pode ser trocada na tela)"
        )

    # fim do cabeçalho: títulos das colunas lidas. Texto vertical abaixo dele não é título
    # (marcas soltas de um PDF com o texto em desenho, por exemplo)
    topo = max(c.bottom for c in (col_modelo, col_pass, col_rpm, col_kw))
    # colunas de dados: o subtítulo de Hz/polos não é coluna própria
    cols = sorted(
        (c for c in todas if not _HZ_POLOS.search(c.titulo) and c.bottom <= topo + _TOL_LINHA),
        key=lambda c: c.xc,
    )
    limites = [(a.xc + b.xc) / 2 for a, b in zip(cols, cols[1:], strict=False)]

    def coluna_de(p: Palavra) -> _Coluna:
        i = sum(1 for lim in limites if p.xc > lim)
        return cols[i]

    corpo = [p for p in horizontais if p.top > topo]
    # fim da tabela: primeira linha de legenda (ex. "Posição:") na coluna do modelo
    fim = min(
        (p.top for p in corpo if p.texto.endswith(":") and coluna_de(p) is col_modelo),
        default=float("inf"),
    )
    corpo = [p for p in corpo if p.top < fim - _TOL_LINHA]

    linhas_txt = [ln for ln in _linhas(corpo) if any(coluna_de(p) is col_pass for p in ln)]
    if not linhas_txt:
        raise ErroLeitura("nenhuma linha de passagem encontrada na tabela")
    centros = [statistics.fmean(p.yc for p in ln) for ln in linhas_txt]
    passo = statistics.median([b - a for a, b in zip(centros, centros[1:], strict=False)] or [10.0])

    def valores(col: _Coluna) -> dict[int, tuple[str, bool]]:
        """Texto do valor por linha; célula mesclada vale para as duas linhas vizinhas."""
        por_linha: dict[int, tuple[str, bool]] = {}
        for g in _linhas(p for p in corpo if coluna_de(p) is col):
            texto = " ".join(p.texto for p in g)
            yc = statistics.fmean(p.yc for p in g)
            dist = sorted((abs(yc - c), i) for i, c in enumerate(centros))
            if dist[0][0] > passo:  # longe de qualquer linha (ex. total de rodapé)
                continue
            mesclado = len(dist) > 1 and dist[1][0] - dist[0][0] <= 0.3 * passo
            alvo = [dist[0][1], dist[1][1]] if mesclado else [dist[0][1]]
            for i in alvo:
                por_linha.setdefault(i, (texto, mesclado))
        return por_linha

    v_rpm, v_kw = valores(col_rpm), valores(col_kw)
    linhas: list[LinhaRaiacao] = []
    for i, ln in enumerate(linhas_txt):
        modelo = " ".join(p.texto for p in ln if coluna_de(p) is col_modelo)
        passagem = " ".join(p.texto for p in ln if coluna_de(p) is col_pass)
        t_rpm, m_rpm = v_rpm.get(i, ("", False))
        t_kw, m_kw = v_kw.get(i, ("", False))
        rpm, kw = numero(t_rpm), numero(t_kw)
        for nome, txt, val in (("RPM", t_rpm, rpm), ("kW", t_kw, kw)):
            if val is None and txt not in ("", "-"):
                avisos.append(f"linha {i + 1} ({passagem}): {nome} ilegível '{txt}'")
        linhas.append(
            LinhaRaiacao(
                indice=i + 1,
                modelo="".join(modelo.split()),  # "M D D Q" → "MDDQ"
                passagem=passagem,
                rpm=rpm,
                potencia_kw=kw,
                rpm_mesclado=m_rpm,
                kw_mesclado=m_kw,
            )
        )
    for a in anotacoes:
        if not a.texto.strip() or not (topo < a.yc < fim):
            continue
        dist, i = min((abs(a.yc - c), i) for i, c in enumerate(centros))
        if dist > passo:
            continue
        col = coluna_de(a)
        impresso = " ".join(p.texto for p in linhas_txt[i] if coluna_de(p) is col)
        if col is col_rpm:
            impresso = v_rpm.get(i, ("", False))[0]
        elif col is col_kw:
            impresso = v_kw.get(i, ("", False))[0]
        avisos.append(
            f"linha {i + 1} ({linhas[i].passagem}): anotação '{a.texto.strip()}' sobre a coluna "
            f"{col.titulo}; o valor usado é o impresso ('{impresso or '-'}'), confira"
        )
    return TabelaRaiacao(cab, tuple(linhas), tuple(avisos))
