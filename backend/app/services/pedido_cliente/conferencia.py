"""
Conferencia do pedido do cliente com o que veio no relatorio do ERP.

Funcao pura: recebe os itens lidos do pedido e os itens do relatorio
daquele pedido (venda = fila de desenhos; industrializacao = linhas " I") e
diz, item a item, o que chegou, o que falta e o que diverge. A chave e o
NUMERO DO ITEM - o codigo nem sempre bate (cliente digita errado, codigo
de servico generico), entao ele so entra como conferencia extra.
"""
from dataclasses import dataclass, field

from app.services.matching.drawing_matcher import normalizar_codigo


@dataclass
class ItemRelatorio:
    item: str | None
    codigo_interno: str
    quantidade: float | None
    tipo: str  # "venda" | "industrializacao"


@dataclass
class ItemConferido:
    item: str
    codigo: str
    quantidade: float
    tipo: str
    # "ok" | "faltando"
    situacao: str
    divergencias: list[str] = field(default_factory=list)


@dataclass
class ResultadoConferencia:
    itens: list[ItemConferido]
    # Itens do relatorio com numero que o pedido do cliente nao tem.
    sobrando: list[str]

    @property
    def faltando_venda(self) -> int:
        return sum(1 for item in self.itens if item.situacao == "faltando" and item.tipo == "venda")

    @property
    def faltando_industrializacao(self) -> int:
        return sum(1 for item in self.itens if item.situacao == "faltando" and item.tipo == "industrializacao")

    @property
    def com_divergencia(self) -> int:
        return sum(1 for item in self.itens if item.divergencias)


def numero_item(item: str | None) -> int | None:
    """'00010' e '10' sao o mesmo item; texto que nao e numero fica de fora."""
    if item is None:
        return None
    digitos = item.strip().lstrip("0") or "0"
    return int(digitos) if digitos.isdigit() else None


def conferir(itens_pedido: list[dict], itens_relatorio: list[ItemRelatorio]) -> ResultadoConferencia:
    """`itens_pedido`: [{"item", "codigo", "quantidade", "tipo"}], como fica
    guardado em PedidoCliente.itens."""
    relatorio_por_item: dict[int, list[ItemRelatorio]] = {}
    for linha in itens_relatorio:
        numero = numero_item(linha.item)
        if numero is not None:
            relatorio_por_item.setdefault(numero, []).append(linha)

    conferidos: list[ItemConferido] = []
    numeros_do_pedido: set[int] = set()
    for item in itens_pedido:
        numero = numero_item(item["item"])
        numeros_do_pedido.add(numero)
        encontrados = relatorio_por_item.get(numero, [])
        conferido = ItemConferido(
            item=item["item"],
            codigo=item["codigo"],
            quantidade=item["quantidade"],
            tipo=item["tipo"],
            situacao="ok" if encontrados else "faltando",
        )
        if encontrados:
            conferido.divergencias = _divergencias(item, encontrados[0])
        conferidos.append(conferido)

    sobrando = sorted(
        str(numero) for numero in relatorio_por_item if numero not in numeros_do_pedido
    )
    return ResultadoConferencia(itens=conferidos, sobrando=sobrando)


def _divergencias(item: dict, linha: ItemRelatorio) -> list[str]:
    divergencias = []
    if normalizar_codigo(linha.codigo_interno) != normalizar_codigo(item["codigo"]):
        divergencias.append(f"código no relatório: {linha.codigo_interno}")
    if linha.quantidade is not None and abs(linha.quantidade - item["quantidade"]) > 1e-6:
        divergencias.append(f"quantidade no relatório: {linha.quantidade:g}")
    if linha.tipo != item["tipo"]:
        rotulo = "industrialização" if linha.tipo == "industrializacao" else "venda"
        divergencias.append(f"no relatório como {rotulo}")
    return divergencias
