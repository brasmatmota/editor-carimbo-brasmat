"""
Conversao de desenhos em imagem (TIF) para PDF.

Parte dos desenhos de clientes vem escaneada em TIF. O resto do sistema
(visualizador, carimbo, impressao) so trabalha com PDF, entao a conversao
acontece uma vez, na entrada, e daqui pra frente o arquivo e um PDF comum.
"""
import fitz

EXTENSOES_IMAGEM = {".tif", ".tiff"}


def imagem_para_pdf(conteudo_imagem: bytes) -> bytes:
    """Uma pagina de PDF por quadro da imagem (TIF de varias paginas vira
    um PDF de varias paginas), no tamanho original da imagem."""
    with fitz.open(stream=conteudo_imagem, filetype="tiff") as imagem:
        with fitz.open("pdf", imagem.convert_to_pdf()) as documento:
            return documento.tobytes(garbage=3, deflate=True)
