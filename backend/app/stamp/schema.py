"""
Modelo de dominio do Carimbo.

O carimbo NAO e uma imagem: e um componente estruturado, composto por
campos com posicao relativa, fonte e espacamento proporcionais ao
tamanho do template. Isso permite que, ao redimensionar a caixa de
posicionamento na interface, todo o conteudo escale proporcionalmente.

Este modulo define apenas a ESTRUTURA (schema). A logica de:
- desenhar o carimbo no PDF -> app/services/pdf
- sugerir a posicao ideal   -> app/services/vision
- persistir templates       -> app/models (a ser criado na etapa de BD)

fica em modulos separados, mantendo baixo acoplamento.
"""
from enum import Enum

from pydantic import BaseModel, Field


class CampoTipo(str, Enum):
    """Tipo de dado esperado em um campo do carimbo."""

    TEXTO = "texto"
    NUMERO = "numero"
    DATA = "data"


class CampoCarimbo(BaseModel):
    """Definicao de um unico campo dentro do template do carimbo.

    As coordenadas (x, y, largura, altura) sao relativas ao tamanho
    do carimbo (0.0 a 1.0), nao pixels absolutos - e isso que garante
    o escalonamento proporcional quando o usuario redimensiona a caixa.
    """

    chave: str = Field(..., description="Identificador unico do campo, ex: 'codigo'")
    rotulo: str = Field(..., description="Texto exibido ao lado do valor, ex: 'Código:'")
    tipo: CampoTipo = CampoTipo.TEXTO
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    largura: float = Field(..., gt=0.0, le=1.0)
    altura: float = Field(..., gt=0.0, le=1.0)
    tamanho_fonte_relativo: float = Field(
        default=0.08,
        description="Tamanho da fonte como fracao da altura do carimbo",
    )


class TemplateCarimbo(BaseModel):
    """Template completo do carimbo: dimensoes base e lista de campos.

    Campos do template padrao: codigo, pedido (ja inclui o item, ex:
    "2607928/1"), os, quantidade, cliente, entrega. Novos campos devem
    ser adicionados aqui, sem necessidade de alterar a logica de
    renderizacao.
    """

    nome: str
    largura_base_mm: float = 180.0
    altura_base_mm: float = 40.0
    campos: list[CampoCarimbo] = Field(default_factory=list)


def template_padrao() -> TemplateCarimbo:
    """Retorna o template inicial com os campos definidos com o cliente.

    Layout de 2 linhas: codigo/pedido/os/quantidade em cima, cliente e
    entrega embaixo. Sem campo de item separado (fica embutido no
    pedido, ex: "2607928/1") nem de observacoes (dispensado).
    """
    return TemplateCarimbo(
        nome="padrao",
        campos=[
            CampoCarimbo(chave="codigo", rotulo="Código", x=0.0, y=0.0, largura=0.3, altura=0.5),
            CampoCarimbo(chave="pedido", rotulo="Pedido", x=0.3, y=0.0, largura=0.35, altura=0.5),
            CampoCarimbo(chave="os", rotulo="OS", x=0.65, y=0.0, largura=0.15, altura=0.5),
            CampoCarimbo(
                chave="quantidade", rotulo="Qtd", x=0.8, y=0.0, largura=0.2, altura=0.5
            ),
            CampoCarimbo(chave="cliente", rotulo="Cliente", x=0.0, y=0.5, largura=0.6, altura=0.5),
            CampoCarimbo(
                chave="entrega", rotulo="Entrega", x=0.6, y=0.5, largura=0.4, altura=0.5
            ),
        ],
    )
