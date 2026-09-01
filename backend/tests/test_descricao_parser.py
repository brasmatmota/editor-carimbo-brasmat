"""Testes do parser das linhas de bucha no texto do PDF de pedido."""
from app.services.ficha.descricao_parser import extrair_itens, extrair_pedido

_LINHA = "BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal"


def test_linha_padrao_vira_um_item_com_grade_e_medidas() -> None:
    (item,) = extrair_itens(_LINHA)

    assert item.descricao == _LINHA
    assert item.grade == "G50"
    assert item.externo == 20.0
    assert item.interno == 5.0  # "05,0" com zero a esquerda
    assert item.comprimento == 51.0


def test_aceita_ponto_decimal_e_espacos_extras() -> None:
    (item,) = extrair_itens("BUCHA DE METAL DURO K-20 - EXT: 20.5 x INT: 4.5 x COMP: 51.5")

    assert item.grade == "K20"
    assert (item.externo, item.interno, item.comprimento) == (20.5, 4.5, 51.5)


def test_formato_nucleo_d_maiusculo_e_minusculo_ciser() -> None:
    """CISER descreve como 'NUCLEO G6 d=2 D=15,5 L=52' - 'D' e o externo,
    'd' e o furo (a caixa importa)."""
    linha = "NUCLEO G6 d=2 D=15,5 L=52 - Industrializacao - NCM: [8207.30.00]"

    (item,) = extrair_itens(linha)

    assert item.grade == "G6"
    assert item.externo == 15.5  # D
    assert item.interno == 2.0  # d
    assert item.comprimento == 52.0  # L
    assert item.descricao == linha


def test_nucleo_sem_os_tres_rotulos_e_ignorado() -> None:
    assert extrair_itens("NUCLEO G6 D=15,5 L=52 (sem o furo)") == []


def test_sem_grade_reconhecivel_deixa_grade_vazia() -> None:
    (item,) = extrair_itens("BUCHA - EXT:12,0 X INT:0 X COMP:30,0")

    assert item.grade == ""
    assert item.interno == 0.0  # bucha macica


def test_varias_linhas_ignora_o_que_nao_e_bucha() -> None:
    texto = (
        "PEDIDO DE COMPRA 12345\n"
        "Fornecedor: ACME\n"
        f"{_LINHA}\n"
        "BUCHA DE METAL DURO G40 - EXT:8,0 X INT:3,0 X COMP:15,0 - Normal\n"
        "Condicoes de pagamento: 28 dias\n"
    )

    itens = extrair_itens(texto)

    assert [i.comprimento for i in itens] == [51.0, 15.0]
    assert [i.grade for i in itens] == ["G50", "G40"]


def test_texto_sem_nenhuma_bucha_devolve_lista_vazia() -> None:
    assert extrair_itens("PEDIDO DE COMPRA\nItem: parafuso M6\n") == []


_OC_REX = (
    "INDUSTRIAL REX LTDA\n"
    "Rua Duque de Caxias\n"
    "ORDEM DE COMPRA N.\n"
    "    80.862\n"
    "Fornecedor: Brasmat Ferramentas Industriais Ltda\n"
    "Quantidade U.M. Produto\nDescricao do Produto\n"
    "      0,00 \n  0,00 \n      2.560,00 \n    512,00000 \n08/09/2026\n"
    "      5,00\nPC 58200317\n"
    "BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal\n"
    "      0,00 \n  0,00 \n        910,00 \n    910,00000 \n21/09/2026\n"
    "      1,00\nPC 58201139\n"
    "BUCHA DE METAL DURO G50 - EXT:50,0 X INT:11,0 X COMP:13,0 - Normal\n"
)


def test_extrair_pedido_pega_cabecalho_e_dados_por_item() -> None:
    lido = extrair_pedido(_OC_REX)

    assert lido.pedido == "80862"
    assert lido.cliente == "INDUSTRIAL REX LTDA"
    assert len(lido.itens) == 2

    primeiro, segundo = lido.itens
    assert (primeiro.item, primeiro.quantidade, primeiro.entrega) == ("1", 5.0, "2026-09-08")
    assert primeiro.codigo_cliente == "58200317"
    assert (segundo.item, segundo.quantidade, segundo.entrega) == ("2", 1.0, "2026-09-21")
    assert segundo.codigo_cliente == "58201139"


def test_extrair_pedido_sem_cabecalho_reconhecivel_deixa_campos_none() -> None:
    lido = extrair_pedido(_LINHA + "\n")

    assert lido.pedido is None
    assert lido.cliente is None
    assert lido.itens[0].quantidade is None
    assert lido.itens[0].item == "1"


def test_pedido_real_com_linhas_de_preco_entre_os_itens() -> None:
    """Layout real de OC (Industrial Rex): cada item vem depois de um
    bloco de valores/quantidade/data e de um codigo de produto do
    cliente - nada disso pode virar item nem sujar a descricao."""
    texto = (
        "Quantidade U.M. Produto\nDescricao do Produto\n"
        "      0,00 \n  0,00 \n      2.560,00 \n    512,00000 \n08/09/2026\n"
        "      5,00\nPC 58200317\n"
        "BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal\n"
        "      0,00 \n  0,00 \n        172,00 \n    172,00000 \n08/09/2026\n"
        "      1,00\nPC 58201133\n"
        "BUCHA DE METAL DURO G50 - EXT:28,0 X INT:10,0 X COMP:7,0 - Normal\n"
    )

    itens = extrair_itens(texto)

    assert len(itens) == 2
    assert itens[0].descricao == (
        "BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal"
    )
    assert (itens[1].externo, itens[1].interno, itens[1].comprimento) == (28.0, 10.0, 7.0)
