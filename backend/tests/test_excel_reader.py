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

    registros = ler_planilha(caminho.read_bytes())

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

    registros = ler_planilha(caminho.read_bytes())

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

    registros = ler_planilha(caminho.read_bytes())

    assert registros[0].cliente == "METALAC"
    assert registros[0].pedido == "2607928"
    assert registros[0].item == "1"
    assert registros[1].cliente == "ACUMENT CONTAGEM"
    assert registros[1].pedido == "035705"
    assert registros[1].item == "1"


def test_rastreio_sem_item_embutido_no_ped(tmp_path: Path) -> None:
    """Regressao: nem toda planilha traz o "Ped:" no formato "pedido/item"
    - as vezes e so "Ped:pedido". `pedido` nao pode incluir a barra nesse
    caso (ver teste de duplicidade abaixo sobre por que isso importa)."""
    caminho = _criar_planilha(
        tmp_path,
        ["Código Interno", "Rastreio"],
        [["185573 V", "Orc.1 - CISER ARAQUARI - Ped:4500603602 - Qtde:1"]],
    )

    registros = ler_planilha(caminho.read_bytes())

    assert registros[0].pedido == "4500603602"
    assert registros[0].item is None


def test_pedido_do_rastreio_bate_com_pedido_de_coluna_separada(tmp_path: Path) -> None:
    """Regressao (bug real, 2026-08-20): a identidade de um Desenho e
    (codigo_interno, pedido) - ver models/desenho.py. Se a mesma ordem
    chegar uma vez com colunas "Pedido"/"Item" separadas e outra vez so
    via "Rastreio" (formato "Ped:pedido/item"), os dois caminhos tem que
    produzir o MESMO `pedido` (sem o item embutido), senao o upsert por
    chave composta nao reconhece que e a mesma ordem e cria uma linha
    duplicada em vez de atualizar a existente.
    """
    com_colunas_separadas = _criar_planilha(
        tmp_path,
        ["Código Interno", "Pedido", "Item"],
        [["185573 V", "4500603602", "10"]],
    )
    registro_colunas = ler_planilha(com_colunas_separadas.read_bytes())[0]

    # Sobrescreve o mesmo arquivo temporario com a variante "so Rastreio" -
    # os bytes da primeira planilha ja foram lidos acima, entao a ordem e segura.
    so_com_rastreio = _criar_planilha(
        tmp_path,
        ["Código Interno", "Rastreio"],
        [["185573 V", "Orc.1 - CISER ARAQUARI - Ped:4500603602/10 - Qtde:1"]],
    )
    registro_rastreio = ler_planilha(so_com_rastreio.read_bytes())[0]

    assert registro_colunas.pedido == registro_rastreio.pedido == "4500603602"
    assert registro_colunas.item == registro_rastreio.item == "10"


def test_coluna_pedido_de_verdade_tem_prioridade_sobre_rastreio(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path,
        ["Código Interno", "Pedido", "Rastreio"],
        [["FE0G36455", "PED-MANUAL", "Orc.1 - Cliente X - Ped:999/9 - Qtde:1"]],
    )

    registros = ler_planilha(caminho.read_bytes())

    assert registros[0].pedido == "PED-MANUAL"
    assert registros[0].cliente == "Cliente X"


def test_rastreio_fora_do_padrao_mantem_texto_bruto_como_cliente(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path, ["Código Interno", "Rastreio"], [["FE0G36455", "texto qualquer sem o padrao"]]
    )

    registros = ler_planilha(caminho.read_bytes())

    assert registros[0].cliente == "texto qualquer sem o padrao"
    assert registros[0].pedido is None


def test_ignora_linhas_totalmente_vazias(tmp_path: Path) -> None:
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno", "Cliente"],
        [["FE0G36455", "Cliente A"], [None, None], ["FE0G36456", "Cliente B"]],
    )

    registros = ler_planilha(caminho.read_bytes())

    assert len(registros) == 2


def test_planilha_sem_coluna_codigo_levanta_erro(tmp_path: Path) -> None:
    caminho = _criar_planilha(tmp_path, ["Pedido", "Cliente"], [["PED001", "Cliente A"]])

    with pytest.raises(PlanilhaInvalidaError):
        ler_planilha(caminho.read_bytes())


def test_celula_de_data_vira_data_sem_horario(tmp_path: Path) -> None:
    """Regressao: openpyxl le celula de data como datetime "a meia-noite" -
    sem tratamento, o carimbo mostraria "2026-07-31 00:00:00"."""
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno", "Entrega"],
        [["FE0G36455", datetime(2026, 7, 31)]],
    )

    registros = ler_planilha(caminho.read_bytes())

    assert registros[0].entrega == "2026-07-31"


def test_nao_deixa_arquivo_travado_apos_leitura(tmp_path: Path) -> None:
    """Regressao: workbook read_only nao fechado trava o arquivo no Windows."""
    caminho = _criar_planilha(tmp_path, ["Codigo Interno"], [["FE0G36455"]])

    ler_planilha(caminho.read_bytes())

    # Se o handle anterior nao foi fechado, sobrescrever o arquivo falha
    # com PermissionError no Windows.
    caminho.write_bytes(caminho.read_bytes())


def test_marca_codigos_de_industrializacao(tmp_path: Path) -> None:
    """Carimbo e so para venda: codigo terminado em " I" sai marcado (fica
    fora da fila, mas entra na conferencia com o pedido do cliente)."""
    caminho = _criar_planilha(
        tmp_path,
        ["Codigo Interno"],
        [["CFA03290 V"], ["CFA03290 I"], ["IXI"]],
    )

    marcacao = [(r.codigo_interno, r.industrializacao) for r in ler_planilha(caminho.read_bytes())]

    assert marcacao == [("CFA03290 V", False), ("CFA03290 I", True), ("IXI", False)]
