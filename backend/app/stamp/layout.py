"""
Escalonamento do carimbo: estima quantas linhas usar dado o formato da
caixa.

E so um chute inicial - pura geometria, sem olhar pro texto de cada
campo (esse modulo nao sabe nada de fonte ou PDF). Quem de fato encaixa
os campos nas linhas e ajusta esse numero conforme o texto realmente
cabe (ou nao) e `app.services.pdf.pdf_writer`, que tem acesso as
metricas de fonte do PyMuPDF.

Ao redimensionar a caixa verde na interface, essa estimativa muda - uma
caixa alta e estreita tende a mais linhas, uma caixa larga e baixa
tende a menos - e e isso que da o pontape inicial para o carimbo se
reorganizar sozinho.
"""
import math


def estimar_linhas(quantidade_campos: int, largura_caixa: float, altura_caixa: float) -> int:
    """Numero inicial de linhas para organizar os campos, dado o formato
    da caixa - uma caixa proxima de quadrada tenta equilibrar linhas x
    colunas; uma caixa bem larga tende a poucas linhas (campos lado a
    lado); uma caixa bem alta tende a mais linhas (lista vertical).
    """
    if quantidade_campos <= 0:
        return 1

    aspecto = largura_caixa / altura_caixa if altura_caixa > 0 else 1.0
    colunas = round(math.sqrt(quantidade_campos * aspecto))
    colunas = max(1, min(quantidade_campos, colunas))
    return math.ceil(quantidade_campos / colunas)
