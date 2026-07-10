"""
Endpoints de processamento e listagem de desenhos.

Responsabilidade: orquestrar leitura do Excel + matching com os PDFs
e persistir o resultado. Nao le nem escreve arquivos PDF (isso e
services/pdf) e nao faz a leitura/matching em si (delega aos services
correspondentes) - apenas coordena e grava no banco.
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.desenho import Desenho
from app.schemas.desenho import DesenhoRead
from app.services.excel.excel_reader import PlanilhaInvalidaError, ler_planilha
from app.services.matching.drawing_matcher import associar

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

    # Reprocessar substitui o resultado anterior - ainda nao ha historico
    # de versoes (nenhuma etapa atual depende disso).
    db.query(Desenho).delete()
    desenhos = [
        Desenho(
            codigo_interno=resultado.registro.codigo_interno,
            pedido=resultado.registro.pedido,
            item=resultado.registro.item,
            op=resultado.registro.op,
            quantidade=resultado.registro.quantidade,
            cliente=resultado.registro.cliente,
            entrega=resultado.registro.entrega,
            nome_arquivo_pdf=resultado.caminho_pdf.name if resultado.caminho_pdf else None,
            encontrado=resultado.encontrado,
        )
        for resultado in resultados
    ]
    db.add_all(desenhos)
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
