"""
Leitura do PDF de pedido do cliente: linhas de bucha/blank + os dados de
pedido que dao pra aproveitar (numero do pedido, cliente, e, por item,
quantidade, data de entrega, codigo do produto do cliente).

Cada cliente descreve a peca de um jeito, mas sempre numa linha unica com
tres medidas. Dois formatos ja vistos em pedidos reais:

    BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal
    NUCLEO G6 d=2 D=15,5 L=52 - Industrializacao - NCM: [8207.30.00]

Convencao das medidas:
    externo      = diametro externo   (EXT  / D)
    interno      = diametro do furo    (INT  / d)   -- 0 = peca macica
    comprimento  = comprimento         (COMP / L)

Tudo o que nao seja a linha da peca e "melhor esforco": os layouts de OC
variam demais entre clientes para garantir. O que nao casar volta como
None e o usuario completa/corrige na tela (fluxo por excecao). Nao valida
regra de negocio, nao grava nada - so le.
"""
import re

from pydantic import BaseModel


class ItemPedidoBucha(BaseModel):
    """Uma linha de peca lida do PDF do pedido, antes de o usuario
    confirmar/completar (acabamento, OS, etc.)."""

    descricao: str  # a linha inteira, literal - vai para a ficha sem alteracao
    item: str = ""  # sequencia da linha no pedido (1, 2, 3...)
    grade: str = ""
    externo: float
    interno: float
    comprimento: float
    # Melhor esforco (podem vir None):
    quantidade: float | None = None
    entrega: str | None = None  # ISO "AAAA-MM-DD"
    codigo_cliente: str | None = None  # codigo do produto no ERP do cliente


class PedidoLido(BaseModel):
    """Resultado da leitura de um PDF de pedido inteiro."""

    pedido: str | None = None  # numero da OC / pedido de compra
    cliente: str | None = None
    itens: list[ItemPedidoBucha] = []


_NUMERO = r"\d+(?:[.,]\d+)?"

# Formato "EXT / INT / COMP" (ex: Industrial Rex).
_PADRAO_EXT_INT_COMP = re.compile(
    rf"EXT\s*[:=]?\s*(?P<externo>{_NUMERO})\s*[X×]\s*"
    rf"INT\s*[:=]?\s*(?P<interno>{_NUMERO})\s*[X×]\s*"
    rf"COMP\s*[:=]?\s*(?P<comprimento>{_NUMERO})",
    re.IGNORECASE,
)

# Formato "D / d / L" (ex: CISER). A CAIXA IMPORTA ("D" externo, "d" furo)
# - por isso, sem re.IGNORECASE.
_PADRAO_D = re.compile(rf"\bD\s*=\s*(?P<externo>{_NUMERO})")
_PADRAO_d = re.compile(rf"\bd\s*=\s*(?P<interno>{_NUMERO})")
_PADRAO_L = re.compile(rf"\bL\s*=\s*(?P<comprimento>{_NUMERO})")

_PADRAO_GRADE = re.compile(r"(?:DURO|N[UÚ]CLEO)\s+(?P<grade>[A-Z]{1,3}\s*-?\s*\d{1,3})", re.IGNORECASE)

_PADRAO_DATA = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
# Quantidade: numero pequeno (ate 4 digitos inteiros), muitas vezes com
# ",00". NAO casa um codigo de produto (tipicamente 5+ digitos seguidos).
_PADRAO_QTD_LINHA = re.compile(r"^\s*(\d{1,4}(?:[.,]\d{1,3})?)\s*(?:PC|UN|PÇ|UND)?\s*$", re.IGNORECASE)
# Codigo do produto do cliente: "PC 58200317", "UN 191657" ou um codigo
# alfanumerico isolado com pelo menos um digito.
_PADRAO_CODIGO_LINHA = re.compile(r"^(?:PC|UN|PÇ|UND|PEÇA)\s+([A-Za-z0-9][A-Za-z0-9.\-/]{2,})\s*$", re.IGNORECASE)
_PADRAO_CODIGO_ISOLADO = re.compile(r"^(?=[A-Za-z0-9.\-/]*\d)[A-Za-z0-9.\-/]{5,}$")
# O numero pode estar na linha seguinte (whitespace no prefixo), mas o
# numero em si e contiguo (digitos e pontos) - sem \s dentro, senao ele
# emenda com a proxima linha (ex: uma data).
_PADRAO_NUM_PEDIDO = re.compile(
    r"(?:ORDEM|PEDIDO)\s+DE\s+COMPRA[^\d\n]{0,40}\s*(\d[\d.]{1,14}\d|\d)", re.IGNORECASE
)
_PADRAO_CLIENTE = re.compile(
    r"^([A-Za-zÀ-ú0-9][A-Za-zÀ-ú0-9 .,&/'\-]{3,58}?\s(?:LTDA|EIRELI|S/A|S\.?A\.?|EPP|ME))\b\.?$",
    re.IGNORECASE,
)


def _para_numero(texto: str) -> float:
    return float(texto.replace(",", "."))


def _medidas_da_linha(linha: str) -> tuple[float, float, float] | None:
    casamento = _PADRAO_EXT_INT_COMP.search(linha)
    if casamento is not None:
        return (
            _para_numero(casamento.group("externo")),
            _para_numero(casamento.group("interno")),
            _para_numero(casamento.group("comprimento")),
        )

    externo, interno, comprimento = _PADRAO_D.search(linha), _PADRAO_d.search(linha), _PADRAO_L.search(linha)
    if externo and interno and comprimento:
        return (
            _para_numero(externo.group("externo")),
            _para_numero(interno.group("interno")),
            _para_numero(comprimento.group("comprimento")),
        )
    return None


def _grade_da_linha(linha: str) -> str:
    encontrada = _PADRAO_GRADE.search(linha)
    return re.sub(r"[\s-]", "", encontrada.group("grade")).upper() if encontrada else ""


def _entrega_da_janela(janela: list[str]) -> str | None:
    """Ultima data dd/mm/aaaa que aparece nas linhas antes da peca."""
    for linha in reversed(janela):
        data = _PADRAO_DATA.search(linha)
        if data:
            dia, mes, ano = data.groups()
            return f"{ano}-{mes}-{dia}"
    return None


def _quantidade_da_janela(janela: list[str]) -> float | None:
    for linha in reversed(janela):
        casamento = _PADRAO_QTD_LINHA.match(linha)
        if casamento:
            return _para_numero(casamento.group(1))
    return None


def _codigo_cliente_da_janela(janela: list[str]) -> str | None:
    for linha in reversed(janela):
        casamento = _PADRAO_CODIGO_LINHA.match(linha)
        if casamento:
            return casamento.group(1)
        if _PADRAO_CODIGO_ISOLADO.match(linha) and not _PADRAO_QTD_LINHA.match(linha):
            return linha
    return None


def _numero_do_pedido(texto: str) -> str | None:
    casamento = _PADRAO_NUM_PEDIDO.search(texto)
    if casamento is None:
        return None
    return re.sub(r"[.\s]", "", casamento.group(1))


def _cliente_do_cabecalho(linhas: list[str]) -> str | None:
    for linha in linhas[:45]:
        casamento = _PADRAO_CLIENTE.match(linha)
        if casamento:
            return casamento.group(1).strip()
    return None


def extrair_pedido(texto: str) -> PedidoLido:
    """Le o PDF inteiro: numero do pedido, cliente e as linhas de peca
    (com quantidade/entrega/codigo do cliente quando dao pra achar)."""
    linhas = [linha.strip() for linha in texto.splitlines()]
    itens: list[ItemPedidoBucha] = []
    for indice, linha in enumerate(linhas):
        medidas = _medidas_da_linha(linha) if linha else None
        if medidas is None:
            continue
        janela = [linha_anterior for linha_anterior in linhas[max(0, indice - 4):indice] if linha_anterior]
        externo, interno, comprimento = medidas
        itens.append(
            ItemPedidoBucha(
                descricao=linha,
                item=str(len(itens) + 1),
                grade=_grade_da_linha(linha),
                externo=externo,
                interno=interno,
                comprimento=comprimento,
                quantidade=_quantidade_da_janela(janela),
                entrega=_entrega_da_janela(janela),
                codigo_cliente=_codigo_cliente_da_janela(janela),
            )
        )
    return PedidoLido(
        pedido=_numero_do_pedido(texto),
        cliente=_cliente_do_cabecalho(linhas),
        itens=itens,
    )


def extrair_itens(texto: str) -> list[ItemPedidoBucha]:
    """So as linhas de peca - atalho para quem nao precisa do cabecalho."""
    return extrair_pedido(texto).itens
