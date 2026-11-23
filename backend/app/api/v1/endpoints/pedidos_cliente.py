"""
Pedido de compra do cliente: anexar o PDF e conferir item a item com o que
veio no relatorio do ERP (ver services/pedido_cliente).

A conferencia e sempre calculada na hora: se o relatorio com o item que
faltava chegar depois, o alerta some sozinho.
"""
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.desenho import Desenho
from app.models.item_industrializacao import ItemIndustrializacao
from app.models.pedido_cliente import PedidoCliente
from app.schemas.pedido_cliente import ConferenciaRead, ErroAnexo, ItemConferidoRead, ResultadoAnexos
from app.services.pedido_cliente.conferencia import ItemRelatorio, conferir
from app.services.pedido_cliente.leitor import PedidoNaoReconhecidoError, ler_pedido
from app.storage import supabase_storage as storage

router = APIRouter()


def _mesmo_pedido(a: str | None, b: str) -> bool:
    """'044785' e '44785' sao o mesmo pedido."""
    return a is not None and a.strip().lstrip("0") == b.strip().lstrip("0")


def _itens_do_relatorio(db: Session, numero: str) -> list[ItemRelatorio]:
    venda = [
        ItemRelatorio(desenho.item, desenho.codigo_interno, desenho.quantidade, "venda")
        for desenho in db.query(Desenho).filter(Desenho.pedido.is_not(None)).all()
        if _mesmo_pedido(desenho.pedido, numero)
    ]
    industrializacao = [
        ItemRelatorio(linha.item, linha.codigo_interno, linha.quantidade, "industrializacao")
        for linha in db.query(ItemIndustrializacao).filter(ItemIndustrializacao.pedido.is_not(None)).all()
        if _mesmo_pedido(linha.pedido, numero)
    ]
    return venda + industrializacao


def _conferencia(db: Session, pedido: PedidoCliente) -> ConferenciaRead:
    resultado = conferir(pedido.itens, _itens_do_relatorio(db, pedido.numero))
    return ConferenciaRead(
        id=pedido.id,
        numero=pedido.numero,
        cliente=pedido.cliente,
        nome_arquivo=pedido.nome_arquivo,
        enviado_em=pedido.enviado_em,
        total_itens=len(resultado.itens),
        faltando_venda=resultado.faltando_venda,
        faltando_industrializacao=resultado.faltando_industrializacao,
        com_divergencia=resultado.com_divergencia,
        sobrando=resultado.sobrando,
        itens=[ItemConferidoRead(**vars(item)) for item in resultado.itens],
    )


@router.post("", summary="Anexa um ou mais pedidos de compra do cliente (PDF) e confere")
async def anexar_pedidos(arquivos: list[UploadFile], db: Session = Depends(get_db)) -> ResultadoAnexos:
    """Um PDF ilegivel nao impede os outros: cada um volta com a sua
    conferencia ou com o motivo de nao ter sido lido."""
    prefixo = get_settings().uploads_prefix_pedidos_cliente
    pedidos: list[PedidoCliente] = []
    erros: list[ErroAnexo] = []

    for arquivo in arquivos:
        nome = PurePosixPath(arquivo.filename or "pedido.pdf").name
        conteudo = await arquivo.read()
        try:
            lido = ler_pedido(conteudo)
        except PedidoNaoReconhecidoError as erro:
            erros.append(ErroAnexo(arquivo=nome, mensagem=str(erro)))
            continue

        # PDF original guardado como veio (rastreabilidade); anexar de novo
        # o mesmo pedido substitui o anterior.
        storage.salvar(f"{prefixo}/{lido.numero}.pdf", conteudo, content_type="application/pdf")
        pedido = db.query(PedidoCliente).filter(PedidoCliente.numero == lido.numero).first()
        if pedido is None:
            pedido = PedidoCliente(numero=lido.numero)
            db.add(pedido)
        pedido.cliente = lido.cliente
        pedido.nome_arquivo = nome
        pedido.itens = [vars(item) for item in lido.itens]
        pedidos.append(pedido)

    db.commit()
    return ResultadoAnexos(conferencias=[_conferencia(db, pedido) for pedido in pedidos], erros=erros)


@router.get("/conferencia", summary="Conferencia de todos os pedidos do cliente anexados")
def listar_conferencias(db: Session = Depends(get_db)) -> list[ConferenciaRead]:
    conferencias = [_conferencia(db, pedido) for pedido in db.query(PedidoCliente).all()]
    # Problema primeiro (venda faltando e o que para a producao), depois o
    # anexado mais recente.
    return sorted(
        conferencias,
        key=lambda c: (-c.faltando_venda, -(c.faltando_industrializacao + c.com_divergencia), -c.enviado_em.timestamp()),
    )


@router.delete("/{pedido_id}", status_code=204, summary="Remove um pedido do cliente anexado por engano")
def remover_pedido(pedido_id: int, db: Session = Depends(get_db)) -> None:
    pedido = db.get(PedidoCliente, pedido_id)
    if pedido is None:
        raise HTTPException(404, "Pedido do cliente não encontrado.")
    db.delete(pedido)
    db.commit()
