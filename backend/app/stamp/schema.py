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
        default=0.12,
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

    Layout em lista vertical (uma linha por campo, largura cheia) em vez
    de grade - sem linhas de marcacao em volta de cada campo, para a
    fonte poder ser maior e mais legivel. Sem campo de item separado
    (fica embutido no pedido, ex: "2607928/1") nem de observacoes
    (dispensado).
    """
    campos_em_ordem = [
        ("os", "OS"),
        ("codigo", "CÓD"),
        ("pedido", "PED"),
        ("quantidade", "QTD"),
        ("cliente", "CLIENTE"),
        ("entrega", "DATA ENTREGA"),
    ]
    altura_linha = 1.0 / len(campos_em_ordem)

    return TemplateCarimbo(
        nome="padrao",
        campos=[
            CampoCarimbo(
                chave=chave,
                rotulo=rotulo,
                x=0.0,
                y=indice * altura_linha,
                largura=1.0,
                altura=altura_linha,
            )
            for indice, (chave, rotulo) in enumerate(campos_em_ordem)
        ],
    )
