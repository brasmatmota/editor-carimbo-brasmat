"""Testes do matching Excel x PDF (tolerancia a sufixo/prefixo do ERP)."""
from app.services.excel.excel_reader import RegistroExcel
from app.services.matching.drawing_matcher import associar, listar_candidatos


def _registro(codigo: str) -> RegistroExcel:
    return RegistroExcel(codigo_interno=codigo)


def test_casamento_exato() -> None:
    resultado = associar([_registro("FE0G36455")], ["FE0G36455.pdf"])

    assert resultado[0].encontrado is True
    assert resultado[0].nome_pdf == "FE0G36455.pdf"


def test_tolera_sufixo_de_revisao() -> None:
    resultado = associar([_registro("CF072545 V")], ["CF072545.pdf"])

    assert resultado[0].encontrado is True
    assert resultado[0].nome_pdf == "CF072545.pdf"


def test_tolera_prefixo_que_o_arquivo_omite() -> None:
    resultado = associar([_registro("FE0G02010 V")], ["G02010.pdf"])

    assert resultado[0].encontrado is True
    assert resultado[0].nome_pdf == "G02010.pdf"


def test_prefere_casamento_mais_especifico_entre_candidatos() -> None:
    """Regressao: nao deve casar com um trecho curto se houver opcao melhor."""
    resultado = associar([_registro("FE0G02010")], ["010.pdf", "G02010.pdf"])

    assert resultado[0].nome_pdf == "G02010.pdf"


def test_nao_casa_com_trecho_curto_demais() -> None:
    resultado = associar([_registro("FE0G02010")], ["10.pdf"])

    assert resultado[0].encontrado is False


def test_nao_encontrado_quando_sem_pdf_correspondente() -> None:
    resultado = associar([_registro("FE0G36456")], [])

    assert resultado[0].encontrado is False
    assert resultado[0].nome_pdf is None


def test_candidatos_traz_todos_os_arquivos_do_codigo() -> None:
    caminhos = ["2025/219219.pdf", "2026/219219.pdf", "2026/219219.tif", "2026/2192190.pdf"]

    resultado = listar_candidatos(["219219 V"], caminhos)

    assert resultado[0].codigo_normalizado == "219219"
    assert resultado[0].arquivos == ["2025/219219.pdf", "2026/219219.pdf", "2026/219219.tif"]


def test_candidatos_aceita_texto_extra_com_separador() -> None:
    caminhos = ["VENDA/CF116918 - Semi acabado.pdf", "VENDA/CF1169180.pdf"]

    resultado = listar_candidatos(["CF116918 V"], caminhos)

    assert resultado[0].arquivos == ["VENDA/CF116918 - Semi acabado.pdf"]


def test_candidatos_cai_para_prefixo_omitido_so_sem_nome_direto() -> None:
    resultado = listar_candidatos(["FE0G02010 V"], ["ACUMENT/G02010.pdf"])

    assert resultado[0].arquivos == ["ACUMENT/G02010.pdf"]


def test_candidatos_vazio_quando_nada_casa() -> None:
    assert listar_candidatos(["CFA99999 V"], ["X/CFA00001.pdf"])[0].arquivos == []
