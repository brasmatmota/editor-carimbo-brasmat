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
        ["Codigo Interno", "Pedido", "Item", "OS", "Quantidade", "Cliente", "Entrega"],
        [["FE0G36455", "PED001", "1", "OS100", 10, "Cliente A", "2026-08-01"]],
    )

    registros = ler_planilha(caminho)

    assert len(registros) == 1
    assert registros[0].codigo_interno == "FE0G36455"
    assert registros[0].quantidade == 10.0
    assert registros[0].os == "OS100"


def test_reconhece_nomes_reais_de_coluna_do_erp_do_cliente(tmp_path: Path) -> None:
    """Regressao: cabecalhos reais confirmados no export do cliente
    ("Nº Serviço", "Qtde Solicitada"), diferentes do que a nomenclatura
    generica ("OS", "Quantidade") sugeriria.
    """
    caminho = _criar_planilha(
        tmp_path,
        ["Código Interno", "Nº Serviço", "Qtde Solicitada", "Data de Entrega"],
        [["CF072545 V", "19688", 1, "2026-07-31"]],
    )

    registros = ler_planilha(caminho)

    assert registros[0].os == "19688"
    assert registros[0].quantidade == 1.0


def test_extrai_cliente_e_pedido_do_texto_composto_do_rastreio(tmp_path: Path) -> None:
    """A coluna "Rastreio" do ERP do cliente nao traz so o nome do
    cliente - e um texto livre com varios dados embutidos. Confirmado
    com duas planilhas reais de pedidos diferentes.
    """
    caminho = _criar_planilha(
        tmp_path,
        ["Código Interno", "Rastreio"],
        [
            [
                "CF072545 V",
                "Orc.5580 - METALAC  - Ped:2607928/1 - Qtde:1 - Prev. Entrega Orc: "
                "31/07/26 - Obs p/produção:  | ",
            ],
            [
                "FE0G36455 V",
                "Orc.5572 - ACUMENT CONTAGEM - Ped:035705/1 - Qtde:1 - Prev. Entrega "
                "Orc: 06/11/26 - Obs p/produção:  | ",
            ],
        ],
    )

    registros = ler_planilha(caminho)

    assert registros[0].cliente == "METALAC"
    assert registros[0].pedido == "2607928/1"
    assert registros[1].cliente == "ACUMENT CONTAGEM"
    assert registros[1].pedido == "035705/1"


def test_coluna_pedido_de_verdade_tem_prioridade_sobre_rastreio(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path,
        ["Código Interno", "Pedido", "Rastreio"],
        [["FE0G36455", "PED-MANUAL", "Orc.1 - Cliente X - Ped:999/9 - Qtde:1"]],
    )

    registros = ler_planilha(caminho)

    assert registros[0].pedido == "PED-MANUAL"
    assert registros[0].cliente == "Cliente X"


def test_rastreio_fora_do_padrao_mantem_texto_bruto_como_cliente(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path, ["Código Interno", "Rastreio"], [["FE0G36455", "texto qualquer sem o padrao"]]
    )

    registros = ler_planilha(caminho)

    assert registros[0].cliente == "texto qualquer sem o padrao"
    assert registros[0].pedido is None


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
