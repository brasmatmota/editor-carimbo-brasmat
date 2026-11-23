"""
Leitura do pedido de compra do cliente (PDF) - so os itens: numero do item,
codigo, quantidade e se e venda ou industrializacao.

Hoje so a Metalac: e o unico dos clientes frequentes cujo pedido tem texto
de verdade. Acument, FEY e Metaltork mandam imagem (ou texto convertido em
curvas) e precisariam de OCR - ver docs/ARQUITETURA.md quando entrar.
Trabalha com bytes, como o resto de services/.
"""
import re
from dataclasses import dataclass

import fitz


class PedidoNaoReconhecidoError(Exception):
    """PDF que nao e de um cliente/layout que o leitor conhece."""


@dataclass
class ItemPedido:
    item: str
    codigo: str
    quantidade: float
    # "venda" ou "industrializacao" - o que se espera no relatorio do ERP
    # (codigo terminado em " V" ou " I").
    tipo: str


@dataclass
class PedidoLido:
    numero: str
    cliente: str
    itens: list[ItemPedido]


# Metalac: relatorio do ERP deles em Courier (largura fixa) com duas camadas
# sobrepostas - em cada posicao, uma tem a letra e a outra um espaco. Lido
# como grade de caracteres em vez de texto corrido, que sairia duplicado.
_METALAC_NUMERO = re.compile(r"N.mero do pedido\.*:\s*(\d+)")
_METALAC_ITEM = re.compile(
    r"^\s*(?P<item>\d+)\|(?P<codigo>\S+)\s+(?P<descricao>.*?)\s*\|\s*(?P<quantidade>[\d.]+,\d+)\|"
    r"\s*\d{1,2}/\d{2}/\d{2}\|"
)
# Item de mao de obra (industrializacao): o codigo do item e generico
# (ex: "DD595") e o codigo da peca vem na descricao, "MO-CF097167-OF2621928-...".
_METALAC_MAO_DE_OBRA = re.compile(r"^MO-(?P<codigo>[A-Z0-9]+)-")


def _linhas_em_grade(pagina: fitz.Page) -> list[str]:
    """Remonta cada linha posicionando os caracteres na coluna que ocupam
    (largura fixa); onde as duas camadas divergem, vale a letra."""
    linhas: dict[int, dict[int, str]] = {}
    for bloco in pagina.get_text("rawdict")["blocks"]:
        for linha in bloco.get("lines", []):
            for trecho in linha["spans"]:
                for caractere in trecho["chars"]:
                    x0, y0, x1, y1 = caractere["bbox"]
                    largura = (x1 - x0) or 1.0
                    colunas = linhas.setdefault(round((y0 + y1) / 6), {})
                    coluna = round(x0 / largura)
                    if caractere["c"] != " " or coluna not in colunas:
                        colunas[coluna] = caractere["c"]
    return [
        "".join(colunas.get(indice, " ") for indice in range(max(colunas) + 1)).rstrip()
        for _, colunas in sorted(linhas.items())
        if colunas
    ]


def _numero_br(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", "."))


def _ler_metalac(documento: fitz.Document) -> PedidoLido:
    numero = None
    itens: dict[str, ItemPedido] = {}
    for pagina in documento:
        for linha in _linhas_em_grade(pagina):
            if numero is None and (achado := _METALAC_NUMERO.search(linha)):
                numero = achado.group(1)
            achado = _METALAC_ITEM.match(linha)
            if not achado:
                continue
            descricao = achado.group("descricao").strip()
            mao_de_obra = _METALAC_MAO_DE_OBRA.match(descricao)
            itens[achado.group("item")] = ItemPedido(
                item=achado.group("item"),
                codigo=mao_de_obra.group("codigo") if mao_de_obra else achado.group("codigo"),
                quantidade=_numero_br(achado.group("quantidade")),
                tipo="industrializacao" if mao_de_obra else "venda",
            )
    if numero is None or not itens:
        raise PedidoNaoReconhecidoError("Pedido da Metalac sem número ou sem itens legíveis.")
    return PedidoLido(numero=numero, cliente="METALAC", itens=list(itens.values()))


def ler_pedido(conteudo_pdf: bytes) -> PedidoLido:
    """Identifica o cliente pelo texto do PDF e extrai os itens."""
    try:
        documento = fitz.open(stream=conteudo_pdf, filetype="pdf")
    except Exception as erro:  # PyMuPDF levanta tipos variados para arquivo invalido
        raise PedidoNaoReconhecidoError("O arquivo não é um PDF válido.") from erro
    with documento:
        texto = "".join(pagina.get_text() for pagina in documento)
        if not texto.strip():
            raise PedidoNaoReconhecidoError(
                "Este PDF não tem texto (é imagem ou texto convertido em desenho). "
                "Por enquanto só o pedido da Metalac é lido automaticamente."
            )
        if "METALAC" in texto.upper() and "Pedido de Compra" in texto:
            return _ler_metalac(documento)
    raise PedidoNaoReconhecidoError("Layout de pedido não reconhecido. Por enquanto só o da Metalac é lido.")
