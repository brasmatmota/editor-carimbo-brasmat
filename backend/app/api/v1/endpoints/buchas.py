"""
Endpoints de Bucha/Blank: leitura do PDF de pedido, cadastro da
especificacao, geracao da ficha de producao e gravacao automatica do
carimbo.

Fluxo (ver docs/ARQUITETURA.md, Etapa 11):

1. `POST /buchas/interpretar-pedido` - le o PDF do cliente (varios itens),
   extrai as linhas de bucha; nada e persistido.
2. Usuario confere/completa cada item e vincula a um desenho da fila
   (que veio da planilha do ERP - a rastreabilidade sai de la).
3. `POST /buchas` - por item: grava a `EspecificacaoBucha`, marca o
   `Desenho` como `tipo="bucha"`, GERA a ficha (`services/ficha`), salva
   como o "PDF" do desenho, cria o `Layout` na zona reservada da ficha e
   GRAVA o carimbo - a bucha ja nasce na fila "Aguardando impressao".

A ficha carrega so o conteudo de engenharia (estavel); cliente/OS/
quantidade/entrega entram por cima via carimbo, igual num desenho tecnico
(`regravar_saida` + `_valores_do_desenho` em endpoints/desenhos.py).
"""
from datetime import datetime, timezone
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session
from storage3.exceptions import StorageApiError

from app.api.v1.endpoints.desenhos import para_leitura, regravar_saida
from app.core.config import get_settings
from app.db.session import get_db
from app.ficha.schema import Acabamento as AcabamentoDominio
from app.ficha.schema import Dimensoes
from app.ficha.schema import EspecificacaoBucha as EspecificacaoBuchaDominio
from app.ficha.schema import MedidasBase as MedidasBaseDominio
from app.models.desenho import Desenho
from app.models.especificacao_bucha import EspecificacaoBucha
from app.models.layout import Layout
from app.schemas.bucha import (
    CadastroBuchasEntrada,
    EspecificacaoBuchaEntrada,
    EspecificacaoBuchaRead,
    InterpretacaoPedido,
)
from app.schemas.desenho import DesenhoRead
from app.services.ficha.descricao_parser import extrair_pedido
from app.services.ficha.ficha_generator import gerar_ficha
from app.services.pdf.pdf_reader import contar_paginas, extrair_texto
from app.storage import supabase_storage as storage

router = APIRouter()

_EXTENSAO_PDF = ".pdf"


@router.post(
    "/interpretar-pedido",
    summary="Le o PDF de pedido do cliente e extrai as linhas de bucha - nao persiste nada",
)
async def interpretar_pedido(arquivo_pdf: UploadFile = File(...)) -> InterpretacaoPedido:
    nome = arquivo_pdf.filename or ""
    if PurePosixPath(nome).suffix.lower() != _EXTENSAO_PDF:
        raise HTTPException(400, "Envie um arquivo PDF.")

    conteudo = await arquivo_pdf.read()
    storage.salvar(
        f"{get_settings().uploads_prefix_pedidos_bucha}/{nome}",
        conteudo,
        content_type="application/pdf",
    )

    texto = extrair_texto(conteudo)
    lido = extrair_pedido(texto)
    return InterpretacaoPedido(
        pedido_pdf_nome=nome,
        paginas=contar_paginas(conteudo),
        tem_texto=bool(texto.strip()),
        pedido=lido.pedido,
        cliente=lido.cliente,
        itens=lido.itens,
    )


@router.get(
    "/pendentes",
    summary="Desenhos da fila ainda sem PDF - candidatos a virar bucha/blank",
)
def listar_pendentes(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    """Alimenta o seletor de vinculo na tela de revisao: itens que vieram
    da planilha mas nao casaram com nenhum PDF de desenho (e que ainda
    nao sao buchas)."""
    desenhos = (
        db.query(Desenho)
        .filter(Desenho.tipo != "bucha", Desenho.encontrado.is_(False))
        .order_by(Desenho.codigo_interno)
        .all()
    )
    return [para_leitura(desenho) for desenho in desenhos]


@router.get("/pedido-pdf/{nome}", summary="Bytes do PDF de pedido salvo (pre-visualizacao)")
def obter_pedido_pdf(nome: str) -> Response:
    try:
        conteudo = storage.ler(f"{get_settings().uploads_prefix_pedidos_bucha}/{nome}")
    except StorageApiError as erro:
        raise HTTPException(404, "PDF de pedido nao encontrado.") from erro
    return Response(content=conteudo, media_type="application/pdf")


@router.post("", summary="Cadastra as buchas: gera a ficha de cada uma e ja grava o carimbo")
def cadastrar_buchas(
    entrada: CadastroBuchasEntrada, db: Session = Depends(get_db)
) -> list[DesenhoRead]:
    desenhos: list[Desenho] = []
    for item in entrada.itens:
        desenho = _resolver_desenho(db, item)
        _aplicar_especificacao(db, desenho, item)
        desenhos.append(desenho)

    db.commit()
    for desenho in desenhos:
        db.refresh(desenho)
    return [para_leitura(desenho) for desenho in desenhos]


@router.get("/{desenho_id}", summary="Especificacao da bucha (para a tela de edicao)")
def obter_especificacao(desenho_id: int, db: Session = Depends(get_db)) -> EspecificacaoBuchaRead:
    spec = db.query(EspecificacaoBucha).filter(EspecificacaoBucha.desenho_id == desenho_id).first()
    if spec is None:
        raise HTTPException(404, "Este desenho nao e uma bucha ou nao tem especificacao.")
    return spec


@router.put(
    "/{desenho_id}",
    summary="Edita a especificacao: regera a ficha e regrava o carimbo",
)
def editar_especificacao(
    desenho_id: int, item: EspecificacaoBuchaEntrada, db: Session = Depends(get_db)
) -> DesenhoRead:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None:
        raise HTTPException(404, "Desenho nao encontrado.")
    if db.query(EspecificacaoBucha).filter(EspecificacaoBucha.desenho_id == desenho_id).first() is None:
        raise HTTPException(404, "Este desenho ainda nao foi cadastrado como bucha.")

    _aplicar_especificacao(db, desenho, item)
    db.commit()
    db.refresh(desenho)
    return para_leitura(desenho)


# --------------------------------------------------------------------------- #
def _resolver_desenho(db: Session, item: EspecificacaoBuchaEntrada) -> Desenho:
    """Acha (ou cria) o desenho que esta bucha enriquece. Dois caminhos:
    `desenho_id` (vinculo com a fila da planilha) ou upsert por
    (codigo_interno, pedido) - mesma chave e semantica de /desenhos/manual,
    pra funcionar mesmo sem planilha."""
    if item.desenho_id is not None:
        desenho = db.get(Desenho, item.desenho_id)
        if desenho is None:
            raise HTTPException(404, f"Item da fila {item.desenho_id} nao encontrado.")
        return desenho

    codigo = (item.codigo_interno or "").strip()
    if not codigo:  # ja barrado no schema, redundancia defensiva
        raise HTTPException(422, "Informe o código interno ou vincule a um item da fila.")
    consulta = db.query(Desenho).filter(Desenho.codigo_interno == codigo, Desenho.pedido == item.pedido)
    # Mesma chave da planilha (codigo, pedido, item); sem item informado,
    # vale o primeiro do pedido, como antes.
    if item.item is not None:
        consulta = consulta.filter(Desenho.item == item.item)
    desenho = consulta.first()
    if desenho is None:
        desenho = Desenho(codigo_interno=codigo)
        db.add(desenho)
    return desenho


def _aplicar_rastreabilidade(desenho: Desenho, item: EspecificacaoBuchaEntrada) -> None:
    """So sobrescreve um campo quando ele veio preenchido - assim vincular
    a um item da fila e completar so a OS nao apaga cliente/entrega que a
    planilha ja tinha. Strings vazias viram None."""
    def limpar(valor: str | None) -> str | None:
        return valor.strip() or None if valor is not None else None

    if item.pedido is not None:
        desenho.pedido = limpar(item.pedido)
    if item.item is not None:
        desenho.item = limpar(item.item)
    if item.os is not None:
        desenho.os = limpar(item.os)
    if item.cliente is not None:
        desenho.cliente = limpar(item.cliente)
    if item.entrega is not None:
        desenho.entrega = limpar(item.entrega)
    if item.quantidade is not None:
        desenho.quantidade = item.quantidade


def _dominio_da_entrada(item: EspecificacaoBuchaEntrada) -> EspecificacaoBuchaDominio:
    """Converte o corpo da API no modelo de dominio - e aqui que as
    regras (blank sempre medida acabada, diametros > 0) sao validadas."""
    return EspecificacaoBuchaDominio(
        descricao_cliente=item.descricao_cliente,
        grade=item.grade,
        acabamento=AcabamentoDominio(item.acabamento),
        medidas_base=MedidasBaseDominio(item.medidas_base),
        dimensoes=Dimensoes(
            externo=item.diametro_externo,
            interno=item.diametro_interno,
            comprimento=item.comprimento,
        ),
        observacoes=item.observacoes,
    )


def _aplicar_especificacao(db: Session, desenho: Desenho, item: EspecificacaoBuchaEntrada) -> None:
    """Grava/atualiza a especificacao, gera a ficha, cria o layout na zona
    reservada e grava o carimbo. Nao commita - quem chama decide."""
    dominio = _dominio_da_entrada(item)

    _aplicar_rastreabilidade(desenho, item)
    desenho.tipo = "bucha"
    desenho.encontrado = True
    # desenho pode ser novo (sem planilha) - precisa de id para o nome da
    # ficha e para as FKs de spec/layout.
    db.flush()

    spec = db.query(EspecificacaoBucha).filter(EspecificacaoBucha.desenho_id == desenho.id).first()
    if spec is None:
        spec = EspecificacaoBucha(desenho_id=desenho.id)
        db.add(spec)
    spec.descricao_cliente = dominio.descricao_cliente
    spec.grade = dominio.grade
    spec.acabamento = dominio.acabamento.value
    spec.medidas_base = dominio.medidas_base.value
    spec.diametro_externo = dominio.dimensoes.externo
    spec.diametro_interno = dominio.dimensoes.interno
    spec.comprimento = dominio.dimensoes.comprimento
    spec.pedido_pdf_nome = item.pedido_pdf_nome
    spec.observacoes = dominio.observacoes

    ficha_pdf, zona = gerar_ficha(dominio, desenho.codigo_interno)
    nome_ficha = f"ficha-{desenho.id}.pdf"
    storage.salvar(
        f"{get_settings().uploads_prefix_pdfs}/{nome_ficha}",
        ficha_pdf,
        content_type="application/pdf",
    )

    desenho.nome_arquivo_pdf = nome_ficha

    layout = db.query(Layout).filter(Layout.desenho_id == desenho.id).first()
    if layout is None:
        layout = Layout(desenho_id=desenho.id)
        db.add(layout)
    layout.pagina = 1
    layout.x, layout.y, layout.largura, layout.altura = zona.x, zona.y, zona.largura, zona.altura
    layout.rotacao = 0.0
    layout.alinhamento = "esquerda"
    # A ficha e branca: o fundo branco cobre a borda tracejada da zona
    # reservada, deixando so o carimbo.
    layout.fundo_branco = True
    layout.posicao_rodape = "automatico"

    db.flush()  # garante desenho.id/layout consistentes para regravar_saida

    regravar_saida(db, desenho, layout)
    desenho.carimbado = True
    desenho.carimbado_em = datetime.now(timezone.utc)
    desenho.motivo_recarimbo = None
