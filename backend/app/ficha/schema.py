"""
Modelo de dominio da Ficha de Producao para buchas e blanks.

Uma "bucha" e uma peca cilindrica de metal duro definida por tres
medidas: diametro externo, diametro do furo e comprimento. Nao ha
desenho tecnico do cliente - a ficha de producao entra no lugar dele.

Regras de produto refletidas aqui:

- As cotas da ficha sao SEMPRE a medida final solicitada pelo cliente.
  A ficha nunca mostra uma medida "com sobremetal" calculada pelo
  sistema - o sobremetal e aplicado pela producao, a partir de uma regra
  interna combinada fora do sistema. Por isso este modulo NAO tem
  nenhuma aritmetica de sobremetal.
- Excecao: quando o proprio cliente ja informa as medidas com sobremetal
  (`MedidasBase.COM_SOBREMETAL`), a ficha mostra exatamente o que ele
  mandou, apenas com uma nota avisando disso.
- Toda ficha leva a nota de acabamento (o que sera fornecido: retificado
  ou em bruto).

Este modulo nao conhece `fitz` nem SQLAlchemy.
"""
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class Acabamento(str, Enum):
    """Como a peca sera fornecida."""

    BRUTO = "bruto"  # material em bruto, com sobremetal (regra da producao)
    BLANK = "blank"  # retificado, sem sobremetal, esquadro/concentricidade conforme norma


class MedidasBase(str, Enum):
    """O que os numeros informados pelo cliente representam."""

    ACABADA = "acabada"  # medida final desejada
    COM_SOBREMETAL = "com_sobremetal"  # o cliente ja mandou as medidas com sobremetal


class Dimensoes(BaseModel):
    """Diametros e comprimento da bucha, em milimetros - exatamente como
    vao aparecer cotados na ficha (sem nenhum calculo)."""

    externo: float = Field(..., gt=0, description="Diametro externo (mm)")
    interno: float = Field(..., ge=0, description="Diametro do furo (mm); 0 = bucha macica")
    comprimento: float = Field(..., gt=0, description="Comprimento (mm)")

    @property
    def macica(self) -> bool:
        return self.interno == 0


# Linhas de nota - texto fixo, um lugar so, para a ficha e (no futuro) a
# tela de conferencia usarem a mesma redacao.
_NOTA_COTA_FINAL = "As cotas indicadas são a medida final solicitada pelo cliente."
_NOTA_COTA_COM_SOBREMETAL = (
    "As cotas indicadas foram informadas pelo cliente e já incluem sobremetal."
)
_NOTA_ACABAMENTO_BLANK = (
    "Acabamento: RETIFICADO (blank). Esquadro e concentricidade conforme norma."
)
_NOTA_ACABAMENTO_BRUTO = (
    "Acabamento: EM BRUTO. Sobremetal aplicado pela produção conforme regra interna."
)
_NOTA_ACABAMENTO_BRUTO_COM_SOBREMETAL = "Acabamento: EM BRUTO."


class EspecificacaoBucha(BaseModel):
    """Tudo que define uma ficha de bucha/blank - o conteudo de
    engenharia, estavel entre pedidos. Os dados do pedido (cliente, OS,
    quantidade, entrega) NAO ficam aqui: entram por cima, via carimbo."""

    descricao_cliente: str = Field(..., description="Descricao do item como veio no pedido, literal")
    grade: str = Field(default="", description="Classe do metal duro, ex: 'G50'")
    acabamento: Acabamento
    medidas_base: MedidasBase = MedidasBase.ACABADA
    dimensoes: Dimensoes
    observacoes: str | None = None

    @model_validator(mode="after")
    def _blank_sempre_medida_acabada(self) -> "EspecificacaoBucha":
        """Blank e sempre fornecido na medida final - a distincao
        acabada/com-sobremetal so faz sentido para fornecimento em bruto."""
        if self.acabamento is Acabamento.BLANK:
            self.medidas_base = MedidasBase.ACABADA
        return self

    def notas_producao(self) -> list[str]:
        """Notas que vao impressas na ficha, derivadas do acabamento e do
        que as medidas do cliente representam."""
        notas: list[str] = []
        if self.acabamento is Acabamento.BLANK:
            notas.append(_NOTA_COTA_FINAL)
            notas.append(_NOTA_ACABAMENTO_BLANK)
        elif self.medidas_base is MedidasBase.COM_SOBREMETAL:
            notas.append(_NOTA_COTA_COM_SOBREMETAL)
            notas.append(_NOTA_ACABAMENTO_BRUTO_COM_SOBREMETAL)
        else:
            notas.append(_NOTA_COTA_FINAL)
            notas.append(_NOTA_ACABAMENTO_BRUTO)
        if self.grade:
            notas.append(f"Material: metal duro {self.grade}.")
        return notas

    def nota_furo(self) -> str | None:
        """Aviso extra quando a bucha é maciça (sem furo)."""
        return "Bucha maciça (sem furo)." if self.dimensoes.macica else None

    def selo_acabamento(self) -> str:
        """Rotulo curto do acabamento, para o cabecalho da ficha."""
        return "BLANK - RETIFICADO" if self.acabamento is Acabamento.BLANK else "EM BRUTO"


class ZonaCarimbo(BaseModel):
    """Retangulo (relativo a pagina, 0.0-1.0) que a ficha reserva para o
    carimbo. O gerador da ficha devolve isto para o endpoint transformar
    num Layout - assim quem decide onde o carimbo vai e a propria ficha,
    nao o usuario nem a visao computacional."""

    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    largura: float = Field(..., gt=0.0, le=1.0)
    altura: float = Field(..., gt=0.0, le=1.0)


# --- Geometria da folha (A4 paisagem), em pontos PDF (72 DPI) ---------------
FICHA_LARGURA_PT = 842.0
FICHA_ALTURA_PT = 595.0

# Retangulo reservado ao carimbo: canto superior direito, proporcao
# parecida com a do template do carimbo (bem mais largo que alto).
CARIMBO_X0_PT = 556.0
CARIMBO_Y0_PT = 64.0
CARIMBO_LARGURA_PT = 262.0
CARIMBO_ALTURA_PT = 66.0


def zona_carimbo_padrao() -> ZonaCarimbo:
    """Zona do carimbo do renderizador inicial (desenho cotado)."""
    return ZonaCarimbo(
        x=CARIMBO_X0_PT / FICHA_LARGURA_PT,
        y=CARIMBO_Y0_PT / FICHA_ALTURA_PT,
        largura=CARIMBO_LARGURA_PT / FICHA_LARGURA_PT,
        altura=CARIMBO_ALTURA_PT / FICHA_ALTURA_PT,
    )
