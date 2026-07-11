"""Testes do parser de planilha Excel."""
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services.excel.excel_reader import PlanilhaInvalidaError, ler_planilha


def _criar_planilha(tmp_path: Path, cabecalho: list[str], linhas: list[list[object]]) -> Path:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(cabecalho)
    for linha in linhas:
        planilha.append(linha)
    caminho = tmp_path / "planilha.xlsx"
    workbook.save(caminho)
    return caminho


def test_le_planilha_valida(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno", "Pedido", "Item", "OP", "Quantidade", "Cliente", "Entrega"],
        [["FE0G36455", "PED001", "1", "OP100", 10, "Cliente A", "2026-08-01"]],
    )

    registros = ler_planilha(caminho)

    assert len(registros) == 1
    assert registros[0].codigo_interno == "FE0G36455"
    assert registros[0].quantidade == 10.0


def test_ignora_linhas_totalmente_vazias(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno", "Cliente"],
        [["FE0G36455", "Cliente A"], [None, None], ["FE0G36456", "Cliente B"]],
    )

    registros = ler_planilha(caminho)

    assert len(registros) == 2


def test_planilha_sem_coluna_codigo_levanta_erro(tmp_path: Path) -> None:
    caminho = _criar_planilha(tmp_path, ["Pedido", "Cliente"], [["PED001", "Cliente A"]])

    with pytest.raises(PlanilhaInvalidaError):
        ler_planilha(caminho)


def test_celula_de_data_vira_data_sem_horario(tmp_path: Path) -> None:
    """Regressao: openpyxl le celula de data como datetime "a meia-noite" -
    sem tratamento, o carimbo mostraria "2026-07-31 00:00:00"."""
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno", "Entrega"],
        [["FE0G36455", datetime(2026, 7, 31)]],
    )

    registros = ler_planilha(caminho)

    assert registros[0].entrega == "2026-07-31"


def test_nao_deixa_arquivo_travado_apos_leitura(tmp_path: Path) -> None:
    """Regressao: workbook read_only nao fechado trava o arquivo no Windows."""
    caminho = _criar_planilha(tmp_path, ["Codigo Interno"], [["FE0G36455"]])

    ler_planilha(caminho)

    # Se o handle anterior nao foi fechado, sobrescrever o arquivo falha
    # com PermissionError no Windows.
    caminho.write_bytes(caminho.read_bytes())
