"""Setups em conjunto (C3) — funções puras.

A partir da Tabela de Raiação lida (`raiacao`), monta um setup por motor:

- **Polia do motor:** a menor da lista com rpm da máquina ≥ (1 − 2 %) · RPM exigida
  (`rpm_maquina = rpm_motor · d / D`). Pode ser trocada por linha, assim como a polia da
  máquina D e o rpm do motor (padrões: 355 e o rpm do PDF).
- **Carcaça:** pela potência e pelos polos (`motores_potencia.csv`, catálogo WEG W22). Nunca
  fica vazia: potência fora do catálogo usa a da próxima potência acima; polos sem tabela
  usam a de 6 polos (ambos com aviso). Pode ser trocada por linha.
- **Motor:** sem Hz/polos no PDF, 6 polos e 60 Hz (1.200 rpm); 50 Hz é opção.
- **Banco simples** (MDDY, MDDP…): uma linha = um setup, correia comum L.
- **Banco duplo** (MDDQ/MDDZ), duas linhas seguidas do mesmo modelo:
  - kW em célula mesclada = **um motor**: um setup só, banco 1 com a segunda linha (L) e
    banco 2 com a primeira (L + 1000), mesma polia;
  - kW diferentes = **dois motores**: um setup por linha; a primeira linha fica com a
    correia L + 1000 (posição do banco 2) e a segunda com L.
- Linhas sem acionamento não geram setup.

Polia que não se acha vira aviso no setup; carcaça só fica vazia acima do catálogo.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from .raiacao import LinhaRaiacao

TOLERANCIA_RPM = 0.02  # rotação até 2 % abaixo da exigida é aceita (C0)
POLOS_PADRAO = 6  # PDF sem polos (pedido do usuário)
FREQUENCIA_PADRAO = 60  # Hz; 50 Hz é opção na tela
FREQUENCIAS = (60, 50)
ACRESCIMO_BANCO2 = 1000.0  # correia do banco 2 = L + 1000 (C0)

Posicao = Literal["simples", "banco1", "banco2", "duplo"]


@dataclass(frozen=True)
class Polia:
    polia_motor: float
    rpm_maquina: float
    desvio: float  # (rpm_maquina / rpm_exigida) − 1


@dataclass(frozen=True)
class Parametros:
    correia: float  # L comum ao conjunto
    polia_maquina: float  # padrão das linhas sem polia da máquina própria
    rpm_motor: float | None  # padrão (do PDF); None = cada linha informa
    polias_motor: tuple[float, ...]
    polos: int | None
    tolerancia: float = TOLERANCIA_RPM
    acrescimo_banco2: float = ACRESCIMO_BANCO2


@dataclass(frozen=True)
class Ajuste:
    """Troca feita pelo usuário numa linha do PDF."""

    correia: float | None = None
    polia_motor: float | None = None
    polia_maquina: float | None = None
    rpm_motor: float | None = None
    carcaca: str | None = None  # como no catálogo, ex. "225S/M"


@dataclass(frozen=True)
class SetupConjunto:
    nome: str
    posicao: Posicao
    indices: tuple[int, ...]  # linhas do PDF (1 ou 2)
    passagens: tuple[str, ...]
    modelo: str
    rpm_exigida: float
    potencia_kw: float
    carcaca: str | None  # como no catálogo, ex. "250S/M"
    carcaca_automatica: bool
    polia_maquina: float
    rpm_motor: float | None
    polia_motor: float | None
    polia_automatica: bool
    rpm_maquina: float | None
    desvio: float | None
    correia: float  # banco 1 (ou a única correia)
    correia_banco2: float | None  # só no duplo com um motor
    avisos: tuple[str, ...] = field(default_factory=tuple)

    @property
    def gerar(self) -> bool:
        """Dá para gerar o setup (falta a polia: não)."""
        return self.polia_motor is not None


@dataclass(frozen=True)
class ResultadoConjunto:
    setups: tuple[SetupConjunto, ...]
    ignoradas: tuple[str, ...]  # passagens sem acionamento
    avisos: tuple[str, ...]


def rpm_maquina(rpm_motor: float, polia_motor: float, polia_maquina: float) -> float:
    return rpm_motor * polia_motor / polia_maquina


def escolher_polia(
    rpm_motor: float,
    rpm_exigida: float,
    polia_maquina: float,
    polias: Sequence[float],
    tolerancia: float = TOLERANCIA_RPM,
) -> Polia | None:
    """Menor polia do motor com rpm da máquina ≥ (1 − tolerância) · rpm exigida."""
    minimo = (1 - tolerancia) * rpm_exigida
    for d in sorted(polias):
        r = rpm_maquina(rpm_motor, d, polia_maquina)
        if r >= minimo - 1e-9:
            return Polia(d, r, r / rpm_exigida - 1)
    return None


def polia_fixa(rpm_motor: float, rpm_exigida: float, polia_maquina: float, d: float) -> Polia:
    r = rpm_maquina(rpm_motor, d, polia_maquina)
    return Polia(d, r, r / rpm_exigida - 1)


def carcaca_por_potencia(
    potencia_kw: float, polos: int | None, tabela: Mapping[tuple[int, float], str]
) -> str | None:
    """Carcaça do catálogo para a potência e os polos (igualdade com 0,01 kW)."""
    if polos is None:
        return None
    for (p, kw), carc in tabela.items():
        if p == polos and abs(kw - potencia_kw) < 0.01:
            return carc
    return None


def rpm_sincrona(frequencia_hz: float, polos: int) -> float:
    return 120 * frequencia_hz / polos


def rpms_motor(frequencia_hz: float, rpms_60: Sequence[float]) -> list[float]:
    """Lista de rpm do motor na frequência: a de 60 Hz (dados) vezes f/60."""
    return [round(r * frequencia_hz / 60, 6) for r in rpms_60]


def carcaca_catalogo(
    potencia_kw: float, polos: int | None, tabela: Mapping[tuple[int, float], str]
) -> tuple[str | None, str | None]:
    """(carcaça, aviso). Sem polos: 6. Polos sem tabela: a de 6 polos. Potência fora do
    catálogo: a da próxima potência acima. Só fica vazia acima da maior potência."""
    polos = polos or POLOS_PADRAO
    avisos: list[str] = []
    linhas = sorted((kw, c) for (p, kw), c in tabela.items() if p == polos)
    if not linhas:
        linhas = sorted((kw, c) for (p, kw), c in tabela.items() if p == POLOS_PADRAO)
        avisos.append(f"catálogo sem {polos} polos: usada a carcaça de {POLOS_PADRAO} polos")
    acima = [(kw, c) for kw, c in linhas if kw >= potencia_kw - 0.01]
    if not acima:
        maior = linhas[-1][0] if linhas else 0
        avisos.append(f"{potencia_kw:g} kW acima do catálogo ({maior:g} kW): escolha a carcaça")
        return None, "; ".join(avisos)
    kw, carc = acima[0]
    if abs(kw - potencia_kw) >= 0.01:
        avisos.append(f"{potencia_kw:g} kW fora do catálogo: carcaça de {kw:g} kW")
    return carc, "; ".join(avisos) or None


def numero_carcaca(carcaca: str) -> str:
    """'250S/M' → '250'; '90S' → '90'."""
    m = re.match(r"\d+", carcaca)
    return m.group(0) if m else carcaca


def nome_setup(passagens: Sequence[str]) -> str:
    """Nome a partir das passagens: 'C1A gr.' → 'C1A-gr'; par → 'C1A+C2A'."""

    def limpo(p: str) -> str:
        return "-".join(t.strip(".") for t in p.split() if t.strip("."))

    return "+".join(limpo(p) for p in passagens)


def _pares(linhas: Sequence[LinhaRaiacao]) -> list[tuple[LinhaRaiacao, ...]]:
    """Agrupa as linhas: par de banco duplo (duas seguidas, mesmo modelo) ou linha única."""
    grupos: list[tuple[LinhaRaiacao, ...]] = []
    i = 0
    while i < len(linhas):
        a = linhas[i]
        b = linhas[i + 1] if i + 1 < len(linhas) else None
        if a.duplo and b is not None and b.duplo and b.modelo == a.modelo:
            grupos.append((a, b))
            i += 2
        else:
            grupos.append((a,))
            i += 1
    return grupos


def montar(
    linhas: Sequence[LinhaRaiacao],
    p: Parametros,
    potencias: Mapping[tuple[int, float], str],
    carcacas_com_chapa: frozenset[str],
    ajustes: Mapping[int, Ajuste] | None = None,
) -> ResultadoConjunto:
    """Setups do conjunto a partir das linhas do PDF e dos parâmetros comuns."""
    ajustes = ajustes or {}
    setups: list[SetupConjunto] = []
    ignoradas: list[str] = []
    avisos: list[str] = []

    def aj(ln: LinhaRaiacao) -> Ajuste:
        return ajustes.get(ln.indice, Ajuste())

    def correia_de(ln: LinhaRaiacao, padrao: float) -> float:
        c = aj(ln).correia
        return c if c is not None else padrao

    def novo(
        grupo: tuple[LinhaRaiacao, ...], posicao: Posicao, correia1: float, correia2: float | None
    ) -> SetupConjunto:
        base = grupo[0]
        msgs: list[str] = []
        rpm_ex = max(ln.rpm or 0.0 for ln in grupo)
        kw = max(ln.potencia_kw or 0.0 for ln in grupo)
        if len({ln.rpm for ln in grupo}) > 1:
            msgs.append("RPM diferentes no par: usada a maior")
        escolhida = next((aj(ln).polia_motor for ln in grupo if aj(ln).polia_motor), None)
        # par com um motor: a polia da máquina e o rpm valem para as duas linhas
        D = next((aj(ln).polia_maquina for ln in grupo if aj(ln).polia_maquina), p.polia_maquina)
        rpm_m = next((aj(ln).rpm_motor for ln in grupo if aj(ln).rpm_motor), p.rpm_motor)
        pol: Polia | None = None
        if rpm_m is None:
            msgs.append("rpm do motor não lido no PDF: escolha na linha")
        elif escolhida is not None:
            pol = polia_fixa(rpm_m, rpm_ex, D, escolhida)
            if pol.desvio < -p.tolerancia - 1e-9:
                msgs.append(
                    f"polia {escolhida:g}: rpm da máquina {pol.rpm_maquina:.1f} abaixo do "
                    f"limite de {p.tolerancia:.0%} (exigida {rpm_ex:g})"
                )
        else:
            pol = escolher_polia(rpm_m, rpm_ex, D, p.polias_motor, p.tolerancia)
            if pol is None:
                msgs.append(
                    f"nenhuma polia do motor atinge {rpm_ex:g} rpm com {rpm_m:g} rpm "
                    f"no motor e polia da máquina {D:g}"
                )
        manual = next((aj(ln).carcaca for ln in grupo if aj(ln).carcaca), None)
        if manual:
            carc = manual
        else:
            carc, aviso_carc = carcaca_catalogo(kw, p.polos, potencias)
            if aviso_carc:
                msgs.append(aviso_carc)
        if carc is not None and numero_carcaca(carc) not in carcacas_com_chapa:
            msgs.append(f"chapa da carcaça {numero_carcaca(carc)} a preencher")
        if posicao == "banco2":
            msgs.append("motor do banco 2 (correia + 1000)")
        return SetupConjunto(
            nome=nome_setup([ln.passagem for ln in grupo]),
            posicao=posicao,
            indices=tuple(ln.indice for ln in grupo),
            passagens=tuple(ln.passagem for ln in grupo),
            modelo=base.modelo,
            rpm_exigida=rpm_ex,
            potencia_kw=kw,
            carcaca=carc,
            carcaca_automatica=manual is None,
            polia_maquina=D,
            rpm_motor=rpm_m,
            polia_motor=pol.polia_motor if pol else None,
            polia_automatica=escolhida is None,
            rpm_maquina=pol.rpm_maquina if pol else None,
            desvio=pol.desvio if pol else None,
            correia=correia1,
            correia_banco2=correia2,
            avisos=tuple(msgs),
        )

    L, L2 = p.correia, p.correia + p.acrescimo_banco2
    for grupo in _pares(linhas):
        ativos = [ln for ln in grupo if ln.tem_acionamento]
        for ln in grupo:
            if not ln.tem_acionamento:
                ignoradas.append(ln.passagem)
        if not ativos:
            continue
        if len(grupo) == 1:
            ln = grupo[0]
            if ln.duplo:
                avisos.append(f"{ln.passagem}: banco duplo sem par; tratado como simples")
            setups.append(novo(grupo, "simples", correia_de(ln, L), None))
            continue
        a, b = grupo
        if len(ativos) == 1:
            avisos.append(f"{a.passagem}/{b.passagem}: só uma linha do par tem acionamento")
            ln = ativos[0]
            pos: Posicao = "banco2" if ln is a else "banco1"
            setups.append(novo((ln,), pos, correia_de(ln, L2 if ln is a else L), None))
        elif a.kw_mesclado and b.kw_mesclado:  # um motor para os dois bancos
            setups.append(novo((a, b), "duplo", correia_de(b, L), correia_de(a, L2)))
        else:  # dois motores
            setups.append(novo((a,), "banco2", correia_de(a, L2), None))
            setups.append(novo((b,), "banco1", correia_de(b, L), None))
    nomes = [s.nome for s in setups]
    for n in sorted({n for n in nomes if nomes.count(n) > 1}):
        avisos.append(f"passagem repetida no PDF: {n}")
    return ResultadoConjunto(tuple(setups), tuple(ignoradas), tuple(avisos))
