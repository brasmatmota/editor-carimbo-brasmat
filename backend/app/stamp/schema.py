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

    Nao guarda posicao: a posicao de cada campo e calculada em tempo de
    desenho por `app.services.pdf.pdf_writer._organizar_em_colunas`, a
    partir do formato da caixa escolhida pelo usuario - e isso que
    permite ao carimbo se reorganizar sozinho (lista vertical numa caixa
    estreita, grade numa caixa larga) em vez de depender de uma grade
    fixa no template.
    """

    chave: str = Field(..., description="Identificador unico do campo, ex: 'codigo'")
    rotulo: str = Field(..., description="Texto exibido ao lado do valor, ex: 'Código:'")
    tipo: CampoTipo = CampoTipo.TEXTO
    tamanho_fonte_relativo: float = Field(
        default=0.55,
        description="Tamanho da fonte como fracao da altura da propria celula do campo",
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

    Apenas a ordem e o conteudo dos campos - a disposicao em si (quantas
    colunas/linhas) e decidida em tempo de desenho conforme o formato da
    caixa, ver `app.services.pdf.pdf_writer`. Sem campo de item separado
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

    return TemplateCarimbo(
        nome="padrao",
        campos=[CampoCarimbo(chave=chave, rotulo=rotulo) for chave, rotulo in campos_em_ordem],
    )
