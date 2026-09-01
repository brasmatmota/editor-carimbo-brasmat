"""
Contratos de API do recurso Bucha/Blank.

O dominio (enums, notas, geometria da ficha) fica em `app/ficha/schema.py`;
aqui sao so os corpos de request/response. `ItemPedidoBucha` (linha lida
do PDF do pedido) e reexportado de `services/ficha/descricao_parser`.
"""
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ficha.schema import Acabamento, MedidasBase
from app.services.ficha.descricao_parser import ItemPedidoBucha

__all__ = [
    "ItemPedidoBucha",
    "InterpretacaoPedido",
    "EspecificacaoBuchaEntrada",
    "CadastroBuchasEntrada",
    "EspecificacaoBuchaRead",
]


class InterpretacaoPedido(BaseModel):
    """Resposta de POST /buchas/interpretar-pedido - o PDF ja foi salvo,
    nada foi persistido no banco."""

    pedido_pdf_nome: str
    paginas: int
    # False quando o PDF nao tem texto extraivel (ex: CISER, "Imprimir
    # para PDF" com texto vetorizado) - o frontend abre a pre-visualizacao
    # do PDF ao lado para digitacao manual.
    tem_texto: bool
    # Melhor esforco a partir do cabecalho do PDF (podem vir None):
    pedido: str | None = None
    cliente: str | None = None
    itens: list[ItemPedidoBucha]


class EspecificacaoBuchaEntrada(BaseModel):
    """Um item confirmado pelo usuario na tela de revisao.

    Duas formas de identificar o desenho: `desenho_id` (vincula a um item
    ja na fila, vindo da planilha do ERP) OU `codigo_interno` (+ `pedido`)
    para criar/atualizar direto, sem planilha - o mesmo upsert por
    (codigo_interno, pedido) do cadastro manual. Os campos de
    rastreabilidade (os, quantidade, cliente, entrega...) so sobrescrevem
    o desenho quando vem preenchidos - deixar em branco preserva o que a
    planilha ja tinha.
    """

    desenho_id: int | None = None
    codigo_interno: str | None = None
    pedido: str | None = None
    item: str | None = None
    os: str | None = None
    quantidade: float | None = None
    cliente: str | None = None
    entrega: str | None = None  # "AAAA-MM-DD"

    descricao_cliente: str
    grade: str = ""
    acabamento: Acabamento
    medidas_base: MedidasBase = MedidasBase.ACABADA
    diametro_externo: float = Field(..., gt=0)
    diametro_interno: float = Field(..., ge=0)  # 0 = bucha macica
    comprimento: float = Field(..., gt=0)
    pedido_pdf_nome: str | None = None
    observacoes: str | None = None

    @model_validator(mode="after")
    def _precisa_identificar_o_desenho(self) -> "EspecificacaoBuchaEntrada":
        if self.desenho_id is None and not (self.codigo_interno or "").strip():
            raise ValueError("Informe o código interno ou vincule a um item da fila.")
        return self


class CadastroBuchasEntrada(BaseModel):
    itens: list[EspecificacaoBuchaEntrada] = Field(..., min_length=1)


class EspecificacaoBuchaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    desenho_id: int
    descricao_cliente: str
    grade: str
    acabamento: str
    medidas_base: str
    diametro_externo: float
    diametro_interno: float
    comprimento: float
    pedido_pdf_nome: str | None
    observacoes: str | None
