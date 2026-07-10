"""Testes do matching Excel x PDF (tolerancia a sufixo/prefixo do ERP)."""
from pathlib import Path

from app.services.excel.excel_reader import RegistroExcel
from app.services.matching.drawing_matcher import associar


def _registro(codigo: str) -> RegistroExcel:
    return RegistroExcel(codigo_interno=codigo)


def _criar_pdf(pasta: Path, nome: str) -> None:
    (pasta / nome).write_bytes(b"%PDF-1.4")


def test_casamento_exato(tmp_path: Path) -> None:
    _criar_pdf(tmp_path, "FE0G36455.pdf")

    resultado = associar([_registro("FE0G36455")], tmp_path)

    assert resultado[0].encontrado is True
    assert resultado[0].caminho_pdf.name == "FE0G36455.pdf"


def test_tolera_sufixo_de_revisao(tmp_path: Path) -> None:
    _criar_pdf(tmp_path, "CF072545.pdf")

    resultado = associar([_registro("CF072545 V")], tmp_path)

    assert resultado[0].encontrado is True
    assert resultado[0].caminho_pdf.name == "CF072545.pdf"


def test_tolera_prefixo_que_o_arquivo_omite(tmp_path: Path) -> None:
    _criar_pdf(tmp_path, "G02010.pdf")

    resultado = associar([_registro("FE0G02010 V")], tmp_path)

    assert resultado[0].encontrado is True
    assert resultado[0].caminho_pdf.name == "G02010.pdf"


def test_prefere_casamento_mais_especifico_entre_candidatos(tmp_path: Path) -> None:
    """Regressao: nao deve casar com um trecho curto se houver opcao melhor."""
    _criar_pdf(tmp_path, "010.pdf")
    _criar_pdf(tmp_path, "G02010.pdf")

    resultado = associar([_registro("FE0G02010")], tmp_path)

    assert resultado[0].caminho_pdf.name == "G02010.pdf"


def test_nao_casa_com_trecho_curto_demais(tmp_path: Path) -> None:
    _criar_pdf(tmp_path, "10.pdf")

    resultado = associar([_registro("FE0G02010")], tmp_path)

    assert resultado[0].encontrado is False


def test_nao_encontrado_quando_sem_pdf_correspondente(tmp_path: Path) -> None:
    resultado = associar([_registro("FE0G36456")], tmp_path)

    assert resultado[0].encontrado is False
    assert resultado[0].caminho_pdf is None
