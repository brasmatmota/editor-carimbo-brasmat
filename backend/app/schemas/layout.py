"""Contratos de API para o recurso Layout (espelha app/models/layout.py)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LayoutEntrada(BaseModel):
    """Corpo enviado pelo frontend ao salvar a posicao da caixa do carimbo."""

    pagina: int = 1
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    largura: float = Field(..., gt=0.0, le=1.0)
    altura: float = Field(..., gt=0.0, le=1.0)
    rotacao: float = 0.0
    # Rotacao do DESENHO inteiro (0/90/180/270, horario) - "Girar" estilo
    # Editor de Fotos do Windows. Aplicada antes de tudo, na view e na
    # gravacao. Ver models/layout.py.
    rotacao_desenho: Literal[0, 90, 180, 270] = 0
    alinhamento: Literal["esquerda", "centro", "direita"] = "esquerda"
    fundo_branco: bool = False
    # Posicao da legenda "Impresso em": "automatico" (padrao, decide
    # sozinho), esquerda/direita (parede inteira) ou um dos 4 cantos -
    # cada uma x dentro/fora (ver POSICOES_RODAPE em
    # app/services/pdf/pdf_writer.py) - o frontend navega entre elas com
    # botoes "Anterior"/"Proximo" em vez de um botao por posicao.
    posicao_rodape: Literal[
        "automatico",
        "esquerda_dentro", "esquerda_fora",
        "direita_dentro", "direita_fora",
        "cima_esquerda_dentro", "cima_esquerda_fora",
        "cima_direita_dentro", "cima_direita_fora",
        "baixo_esquerda_dentro", "baixo_esquerda_fora",
        "baixo_direita_dentro", "baixo_direita_fora",
    ] = "automatico"


class LayoutRead(LayoutEntrada):
    model_config = ConfigDict(from_attributes=True)

    id: int
    desenho_id: int


class SugestaoPosicao(LayoutEntrada):
    """Sugestao de posicao inicial pro carimbo (GET /sugestao-posicao) -
    mesmos campos de LayoutEntrada (nunca e persistida, so preenche o
    ponto de partida da caixa editavel) mais a origem da sugestao, pra
    interface explicar pro usuario de onde ela veio."""

    # "historico" = posicao do site antigo (ver models/posicao_conhecida.py).
    origem: Literal["parecido", "historico", "visao"]
