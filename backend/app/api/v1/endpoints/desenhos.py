"""
Endpoints de processamento e listagem de desenhos.

Responsabilidade: orquestrar leitura do Excel + matching com os PDFs
e persistir o resultado. Nao le nem escreve arquivos PDF (isso e
services/pdf) e nao faz a leitura/matching em si (delega aos services
correspondentes) - apenas coordena e grava no banco.
"""
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.desenho import Desenho
from app.models.layout import Layout
from app.schemas.desenho import DesenhoRead
from app.schemas.layout import LayoutEntrada, LayoutRead
from app.services.excel.excel_reader import PlanilhaInvalidaError, ler_planilha
from app.services.matching.drawing_matcher import associar
from app.services.pdf.pdf_writer import gravar_carimbo
from app.stamp.schema import template_padrao

router = APIRouter()


def _excel_mais_recente(pasta_excel: Path) -> Path:
    """Assume um unico fluxo de trabalho ativo por vez (ferramenta interna,
    sem conceito de usuario/sessao ainda) - por isso pega o ultimo enviado.
    """
    arquivos = [*pasta_excel.glob("*.xlsx"), *pasta_excel.glob("*.xlsm")]
    if not arquivos:
        raise HTTPException(400, "Nenhuma planilha foi enviada ainda.")
    return max(arquivos, key=lambda arquivo: arquivo.stat().st_mtime)


@router.post("/processar", summary="Casa o Excel mais recente com os PDFs enviados e persiste")
def processar_desenhos(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    settings = get_settings()
    caminho_excel = _excel_mais_recente(settings.uploads_dir / "excel")

    try:
        registros = ler_planilha(caminho_excel)
    except PlanilhaInvalidaError as erro:
        raise HTTPException(400, str(erro)) from erro

    resultados = associar(registros, settings.uploads_dir / "pdfs")

    # Atualiza por codigo_interno (upsert) em vez de apagar tudo e recriar:
    # isso preserva o id dos desenhos que continuam existindo, e portanto
    # o Layout (posicao do carimbo) salvo para eles - um reprocessamento
    # nao pode apagar silenciosamente um ajuste manual do usuario.
    existentes = {desenho.codigo_interno: desenho for desenho in db.query(Desenho).all()}
    codigos_processados: set[str] = set()

    desenhos: list[Desenho] = []
    for resultado in resultados:
        codigo = resultado.registro.codigo_interno
        codigos_processados.add(codigo)

        desenho = existentes.get(codigo)
        if desenho is None:
            desenho = Desenho(codigo_interno=codigo)
            db.add(desenho)

        desenho.pedido = resultado.registro.pedido
        desenho.item = resultado.registro.item
        desenho.os = resultado.registro.os
        desenho.quantidade = resultado.registro.quantidade
        desenho.cliente = resultado.registro.cliente
        desenho.entrega = resultado.registro.entrega
        desenho.nome_arquivo_pdf = resultado.caminho_pdf.name if resultado.caminho_pdf else None
        desenho.encontrado = resultado.encontrado
        desenhos.append(desenho)

    for codigo, desenho in existentes.items():
        if codigo not in codigos_processados:
            db.query(Layout).filter(Layout.desenho_id == desenho.id).delete()
            db.delete(desenho)

    db.commit()
    for desenho in desenhos:
        db.refresh(desenho)

    return desenhos


@router.get("", summary="Lista os desenhos ja processados")
def listar_desenhos(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    return db.query(Desenho).order_by(Desenho.codigo_interno).all()


@router.get("/{desenho_id}/pdf", summary="Retorna os bytes do PDF associado ao desenho")
def obter_pdf(desenho_id: int, db: Session = Depends(get_db)) -> FileResponse:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    caminho = get_settings().uploads_dir / "pdfs" / desenho.nome_arquivo_pdf
    if not caminho.is_file():
        raise HTTPException(404, "Arquivo PDF nao existe mais em disco.")

    return FileResponse(caminho, media_type="application/pdf")


@router.get("/{desenho_id}/layout", summary="Retorna o layout salvo do carimbo, se existir")
def obter_layout(desenho_id: int, db: Session = Depends(get_db)) -> LayoutRead | None:
    return db.query(Layout).filter(Layout.desenho_id == desenho_id).first()


@router.put("/{desenho_id}/layout", summary="Cria ou atualiza o layout do carimbo para o desenho")
def salvar_layout(
    desenho_id: int, entrada: LayoutEntrada, db: Session = Depends(get_db)
) -> LayoutRead:
    if db.get(Desenho, desenho_id) is None:
        raise HTTPException(404, "Desenho nao encontrado.")

    layout = db.query(Layout).filter(Layout.desenho_id == desenho_id).first()
    if layout is None:
        layout = Layout(desenho_id=desenho_id)
        db.add(layout)

    layout.pagina = entrada.pagina
    layout.x = entrada.x
    layout.y = entrada.y
    layout.largura = entrada.largura
    layout.altura = entrada.altura

    db.commit()
    db.refresh(layout)
    return layout


# O desenho deve mostrar a entrega com alguns dias de antecipacao (prazo
# interno de seguranca) em vez da data real combinada com o cliente.
_DIAS_ANTECIPACAO_ENTREGA = 7


def _formatar_pedido(desenho: Desenho) -> str:
    """Combina pedido + item num unico valor (ex: "2607928/1") - o
    carimbo nao tem mais uma caixa separada para o item.
    """
    if not desenho.pedido:
        return ""
    if desenho.item:
        return f"{desenho.pedido}/{desenho.item}"
    return desenho.pedido


def _formatar_quantidade(desenho: Desenho) -> str:
    if desenho.quantidade is None:
        return ""
    if desenho.quantidade == int(desenho.quantidade):
        return str(int(desenho.quantidade))
    return str(desenho.quantidade)


def _formatar_entrega(desenho: Desenho) -> str:
    """Antecipa a data em _DIAS_ANTECIPACAO_ENTREGA dias e formata no
    padrao brasileiro (DD/MM/AAAA)."""
    if not desenho.entrega:
        return ""
    try:
        data = datetime.strptime(desenho.entrega, "%Y-%m-%d").date()
    except ValueError:
        return desenho.entrega  # formato inesperado - mostra como veio, nao quebra a gravacao

    data_no_carimbo = data - timedelta(days=_DIAS_ANTECIPACAO_ENTREGA)
    return data_no_carimbo.strftime("%d/%m/%Y")


def _valores_do_desenho(desenho: Desenho) -> dict[str, str]:
    """Monta os valores do template a partir dos dados ja persistidos do desenho."""
    return {
        "codigo": desenho.codigo_interno,
        "pedido": _formatar_pedido(desenho),
        "os": desenho.os or "",
        "quantidade": _formatar_quantidade(desenho),
        "cliente": desenho.cliente or "",
        "entrega": _formatar_entrega(desenho),
    }


@router.post("/{desenho_id}/gravar", summary="Grava o carimbo no PDF e salva em generated/")
def gravar_desenho(desenho_id: int, db: Session = Depends(get_db)) -> DesenhoRead:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    layout = db.query(Layout).filter(Layout.desenho_id == desenho_id).first()
    if layout is None:
        raise HTTPException(400, "Salve a posicao do carimbo antes de gravar.")

    settings = get_settings()
    caminho_entrada = settings.uploads_dir / "pdfs" / desenho.nome_arquivo_pdf
    if not caminho_entrada.is_file():
        raise HTTPException(404, "Arquivo PDF original nao existe mais em disco.")

    caminho_saida = settings.generated_dir / desenho.nome_arquivo_pdf
    posicao = {
        "pagina": layout.pagina,
        "x": layout.x,
        "y": layout.y,
        "largura": layout.largura,
        "altura": layout.altura,
    }

    gravar_carimbo(
        caminho_entrada, caminho_saida, template_padrao(), _valores_do_desenho(desenho), posicao
    )

    desenho.carimbado = True
    db.commit()
    db.refresh(desenho)
    return desenho


@router.get("/{desenho_id}/pdf-gerado", summary="Retorna os bytes do PDF ja carimbado")
def obter_pdf_gerado(desenho_id: int, db: Session = Depends(get_db)) -> FileResponse:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or not desenho.carimbado or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Este desenho ainda nao foi carimbado.")

    caminho = get_settings().generated_dir / desenho.nome_arquivo_pdf
    if not caminho.is_file():
        raise HTTPException(404, "Arquivo gerado nao existe mais em disco.")

    return FileResponse(caminho, media_type="application/pdf")
