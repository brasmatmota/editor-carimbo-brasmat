"""
Endpoints de processamento e listagem de desenhos.

Responsabilidade: orquestrar leitura do Excel + matching com os PDFs
e persistir o resultado. Nao le nem escreve arquivos PDF (isso e
services/pdf) e nao faz a leitura/matching em si (delega aos services
correspondentes) - apenas coordena e grava no banco.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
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
from app.services.producao.agrupamento import mesclar_pdfs, montar_zip
from app.services.producao.cor_impressao import calcular_cor_impressao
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

    return [_para_leitura(desenho) for desenho in desenhos]


@router.get("", summary="Lista os desenhos ja processados")
def listar_desenhos(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    desenhos = db.query(Desenho).order_by(Desenho.codigo_interno).all()
    return [_para_leitura(desenho) for desenho in desenhos]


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


def _data_entrega_no_carimbo(desenho: Desenho) -> date | None:
    """Data de entrega com a antecipacao de seguranca ja aplicada -
    a mesma data que sai impressa no campo "DATA ENTREGA" do carimbo.
    Reaproveitada tambem pela cor de impressao (PCP), para a cor do
    papel sempre bater com a data que a producao le no desenho.
    """
    if not desenho.entrega:
        return None
    try:
        data = datetime.strptime(desenho.entrega, "%Y-%m-%d").date()
    except ValueError:
        return None  # formato inesperado - _formatar_entrega mostra o valor cru, sem quebrar a gravacao

    return data - timedelta(days=_DIAS_ANTECIPACAO_ENTREGA)


def _formatar_entrega(desenho: Desenho) -> str:
    """Formata a data de entrega (ja antecipada) no padrao brasileiro
    (DD/MM/AAAA) para exibicao no carimbo."""
    data_no_carimbo = _data_entrega_no_carimbo(desenho)
    if data_no_carimbo is not None:
        return data_no_carimbo.strftime("%d/%m/%Y")
    return desenho.entrega or ""


def _cor_impressao(desenho: Desenho) -> str | None:
    data_no_carimbo = _data_entrega_no_carimbo(desenho)
    if data_no_carimbo is None:
        return None
    return calcular_cor_impressao(data_no_carimbo).value


def _para_leitura(desenho: Desenho) -> DesenhoRead:
    leitura = DesenhoRead.model_validate(desenho)
    leitura.cor_impressao = _cor_impressao(desenho)
    return leitura


def _caminhos_carimbados_por_cor(db: Session, cor: str | None) -> list[Path]:
    """Caminhos dos PDFs ja carimbados (gerados) que casam com a cor de
    impressao pedida - ou de todos, se `cor` for None. So inclui
    arquivos que realmente existem em disco (um desenho marcado como
    carimbado cujo arquivo tenha sido apagado nao deve derrubar o
    agrupamento inteiro).
    """
    settings = get_settings()
    desenhos = db.query(Desenho).filter(Desenho.carimbado.is_(True)).all()

    caminhos: list[Path] = []
    for desenho in desenhos:
        if not desenho.nome_arquivo_pdf:
            continue
        if cor is not None and _cor_impressao(desenho) != cor:
            continue
        caminho = settings.generated_dir / desenho.nome_arquivo_pdf
        if caminho.is_file():
            caminhos.append(caminho)
    return caminhos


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
    return _para_leitura(desenho)


@router.get("/{desenho_id}/pdf-gerado", summary="Retorna os bytes do PDF ja carimbado")
def obter_pdf_gerado(desenho_id: int, db: Session = Depends(get_db)) -> FileResponse:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or not desenho.carimbado or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Este desenho ainda nao foi carimbado.")

    caminho = get_settings().generated_dir / desenho.nome_arquivo_pdf
    if not caminho.is_file():
        raise HTTPException(404, "Arquivo gerado nao existe mais em disco.")

    return FileResponse(caminho, media_type="application/pdf")


def _nome_arquivo_agrupado(cor: str | None, extensao: str) -> str:
    sufixo = f"_{cor.lower()}" if cor else "_todos"
    return f"desenhos_carimbados{sufixo}.{extensao}"


@router.get("/zip", summary="Baixa um ZIP com os desenhos carimbados, opcionalmente filtrando por cor")
def baixar_zip(cor: str | None = None, db: Session = Depends(get_db)) -> Response:
    caminhos = _caminhos_carimbados_por_cor(db, cor)
    if not caminhos:
        raise HTTPException(404, "Nenhum desenho carimbado encontrado para esse filtro.")

    return Response(
        content=montar_zip(caminhos),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{_nome_arquivo_agrupado(cor, "zip")}"'},
    )


@router.get("/imprimir", summary="PDF unico com os desenhos carimbados mesclados, opcionalmente filtrando por cor")
def imprimir_agrupado(cor: str | None = None, db: Session = Depends(get_db)) -> Response:
    caminhos = _caminhos_carimbados_por_cor(db, cor)
    if not caminhos:
        raise HTTPException(404, "Nenhum desenho carimbado encontrado para esse filtro.")

    return Response(
        content=mesclar_pdfs(caminhos),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{_nome_arquivo_agrupado(cor, "pdf")}"'},
    )
