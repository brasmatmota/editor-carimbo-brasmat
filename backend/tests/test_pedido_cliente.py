"""Leitura do pedido do cliente (Metalac) e conferencia com o relatorio.

O PDF de teste imita o da Metalac: Courier, duas camadas iguais
sobrepostas (o que fazia o texto corrido sair duplicado) e itens de mao de
obra com o codigo da peca na descricao. Pedidos reais nao vao para o
repositorio (tem precos e dados do cliente)."""
import fitz
import pytest

from app.services.pedido_cliente.conferencia import ItemRelatorio, conferir
from app.services.pedido_cliente.leitor import PedidoNaoReconhecidoError, ler_pedido

_LINHAS_METALAC = [
    "METALAC SPS IND. COM. LTDA.        Data: 10/11/26",
    "Pedido de Compra",
    "Número do pedido...: 2616295  Transp...:",
    "Lin|Cód. do produto Descrição               |..Quantidade|Entrega |",
    "  1|CF115181        011Z-INSERTO            |       1,000|10/12/26|   3.880,00 PC|",
    "  2|CF055876        038Z-MAT.DE RED.        |       2,000|14/12/26|   2.450,00 PC|",
    " 19|DD595           MO-CF097167-OF2621928-R$|       1,000| 1/05/27|   2.770,00 UN|",
]


def _pdf_metalac(linhas: list[str] = _LINHAS_METALAC) -> bytes:
    documento = fitz.open()
    pagina = documento.new_page(width=950, height=792)
    for indice, linha in enumerate(linhas):
        for _camada in range(2):  # duas camadas, como no PDF real
            pagina.insert_text((0, 20 + indice * 12), linha, fontname="cour", fontsize=12)
    return documento.tobytes()


def test_le_itens_de_venda_e_de_mao_de_obra_da_metalac() -> None:
    pedido = ler_pedido(_pdf_metalac())

    assert (pedido.numero, pedido.cliente) == ("2616295", "METALAC")
    assert [(i.item, i.codigo, i.quantidade, i.tipo) for i in pedido.itens] == [
        ("1", "CF115181", 1.0, "venda"),
        ("2", "CF055876", 2.0, "venda"),
        ("19", "CF097167", 1.0, "industrializacao"),
    ]


def test_pdf_sem_texto_explica_o_motivo() -> None:
    documento = fitz.open()
    documento.new_page()
    with pytest.raises(PedidoNaoReconhecidoError, match="não tem texto"):
        ler_pedido(documento.tobytes())


def test_layout_desconhecido_e_recusado() -> None:
    documento = fitz.open()
    documento.new_page().insert_text((50, 50), "PEDIDO DE COMPRA Nº 044785 ACUMENT")
    with pytest.raises(PedidoNaoReconhecidoError, match="não reconhecido"):
        ler_pedido(documento.tobytes())


def _item(item: str, codigo: str, quantidade: float = 1.0, tipo: str = "venda") -> dict:
    return {"item": item, "codigo": codigo, "quantidade": quantidade, "tipo": tipo}


def test_item_do_pedido_que_nao_veio_no_relatorio_fica_faltando() -> None:
    """O caso real: pedido com venda 1 a 6, relatorio so com 1 a 5."""
    pedido = [_item(str(n), f"CF00000{n}") for n in range(1, 7)] + [_item("7", "CF000007", tipo="industrializacao")]
    relatorio = [ItemRelatorio(str(n), f"CF00000{n} V", 1.0, "venda") for n in range(1, 6)]
    relatorio.append(ItemRelatorio("7", "CF000007 I", 1.0, "industrializacao"))

    resultado = conferir(pedido, relatorio)

    assert [(i.item, i.situacao) for i in resultado.itens if i.situacao != "ok"] == [("6", "faltando")]
    assert (resultado.faltando_venda, resultado.faltando_industrializacao) == (1, 0)


def test_item_00010_e_10_sao_o_mesmo_e_divergencias_aparecem() -> None:
    resultado = conferir(
        [_item("00010", "F0EH08242", 2.0)],
        [ItemRelatorio("10", "FE0H08242 V", 3.0, "venda")],
    )

    item = resultado.itens[0]
    assert item.situacao == "ok"
    assert item.divergencias == ["código no relatório: FE0H08242 V", "quantidade no relatório: 3"]


def test_item_do_relatorio_que_o_pedido_nao_tem_aparece_como_sobrando() -> None:
    resultado = conferir([_item("1", "CF1")], [ItemRelatorio("1", "CF1 V", 1.0, "venda"), ItemRelatorio("9", "CF9 V", 1.0, "venda")])

    assert resultado.sobrando == ["9"]


def test_anexar_pedido_confere_com_venda_e_industrializacao_do_relatorio() -> None:
    """Fluxo completo do caso real: relatorio com venda 1 e industrializacao
    19, mas sem o item 2 de venda - que o pedido do cliente tem."""
    import io

    from openpyxl import Workbook

    from tests._auth import cliente_autenticado

    client = cliente_autenticado()
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Pedido", "Item", "Qtde Solicitada"])
    planilha.append(["CF115181 V", "2616295", "1", 1])
    planilha.append(["CF097167 I", "2616295", "19", 1])
    buffer = io.BytesIO()
    workbook.save(buffer)
    resposta_excel = client.post("/api/v1/uploads/excel", files={"arquivo": ("r.xlsx", buffer.getvalue(), "application/octet-stream")})
    assert [r["codigo_interno"] for r in resposta_excel.json()] == ["CF115181 V"]  # industrializacao fora da fila
    client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []})

    documento_ilegivel = fitz.open()
    documento_ilegivel.new_page()
    resposta = client.post(
        "/api/v1/pedidos-cliente",
        files=[
            ("arquivos", ("2616295.pdf", _pdf_metalac(), "application/pdf")),
            ("arquivos", ("044719.pdf", documento_ilegivel.tobytes(), "application/pdf")),
        ],
    ).json()

    assert [e["arquivo"] for e in resposta["erros"]] == ["044719.pdf"]
    conferencia = resposta["conferencias"][0]
    assert (conferencia["numero"], conferencia["faltando_venda"], conferencia["faltando_industrializacao"]) == ("2616295", 1, 0)
    assert [i["item"] for i in conferencia["itens"] if i["situacao"] == "faltando"] == ["2"]
    assert client.get("/api/v1/pedidos-cliente/conferencia").json()[0]["faltando_venda"] == 1
