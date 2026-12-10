import shutil
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def data_dir() -> Path:
    return DATA


@pytest.fixture
def copia_data(tmp_path: Path) -> Path:
    destino = tmp_path / "data"
    shutil.copytree(DATA, destino)
    return destino


def copiar_com_chapa_pendente(destino: Path, *carcacas: str) -> Path:
    """Cópia de data/ com as chapas das carcaças dadas voltando a "a preencher".

    Desde que todas as chapas do catálogo foram medidas, os testes do caminho
    "chapa a preencher" precisam de uma tabela com uma linha pendente.
    """
    shutil.copytree(DATA, destino)
    csv = destino / "padrao" / "chapas_carcaca.csv"
    linhas = csv.read_text(encoding="utf-8").splitlines()
    novas = [
        f"{ln.split(';', 1)[0]};;;;;;;;;;;TODO;aguardando print da chapa"
        if ln.split(";", 1)[0] in carcacas
        else ln
        for ln in linhas
    ]
    csv.write_text("\n".join(novas) + "\n", encoding="utf-8")
    return destino


@pytest.fixture
def dados_200_pendente(tmp_path: Path) -> Path:
    return copiar_com_chapa_pendente(tmp_path / "data", "200")
