"""
Endpoints de processamento e listagem de desenhos.

Responsabilidade: orquestrar leitura do Excel + matching com os PDFs
e persistir o resultado. Nao le nem escreve arquivos PDF (isso e
services/pdf) e nao faz a leitura/matching em si (delega aos services
correspondentes) - apenas coordena e grava no banco.
"""
import smtplib
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from storage3.exceptions import StorageApiError

from app.core.config import get_settings
from app.db.session import get_db
from app.models.desenho import Desenho
from app.models.layout import Layout
from app.schemas.desenho import DesenhoRead
from app.schemas.email import EnviarEmailEntrada
from app.schemas.layout import LayoutEntrada, LayoutRead
from app.services.excel.excel_reader import PlanilhaInvalidaError, ler_planilha
from app.services.matching.drawing_matcher import associar
from app.services.pdf.pdf_writer import gravar_carimbo
from app.services.producao.agrupamento import mesclar_pdfs, montar_zip
from app.services.producao.cor_impressao import calcular_cor_impressao
from app.services.producao.email_sender import EmailNaoConfiguradoError, enviar_email_com_anexo
from app.stamp.schema import template_padrao
from app.storage import supabase_storage as storage

router = APIRouter()


def _excel_mais_recente() -> bytes:
    """Assume um unico fluxo de trabalho ativo por vez (ferramenta interna,
    sem conceito de usuario/sessao ainda) - por isso pega o ultimo enviado.
    """
    caminho = storage.mais_recente(get_settings().uploads_prefix_excel)
    if caminho is None:
        raise HTTPException(400, "Nenhuma planilha foi enviada ainda.")
    return storage.ler(caminho)


def _nomes_pdfs_enviados() -> list[str]:
    prefixo = get_settings().uploads_prefix_pdfs
    return [caminho.rsplit("/", 1)[-1] for caminho in storage.listar(prefixo)]


@router.post("/processar", summary="Casa o Excel mais recente com os PDFs enviados e persiste")
def processar_desenhos(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    conteudo_excel = _excel_mais_recente()

    try:
        registros = ler_planilha(conteudo_excel)
    except PlanilhaInvalidaError as erro:
        raise HTTPException(400, str(erro)) from erro

    resultados = associar(registros, _nomes_pdfs_enviados())

    # Atualiza por (codigo_interno, pedido) (upsert) em vez de apagar tudo
    # e recriar: isso preserva o id dos desenhos que continuam existindo,
    # e portanto o Layout (posicao do carimbo) salvo para eles - um
    # reprocessamento nao pode apagar silenciosamente um ajuste manual do
    # usuario. O par (codigo, pedido) e a chave, nao so o codigo, porque o
    # mesmo desenho pode ser reaproveitado em pedidos diferentes.
    existentes = {
        (desenho.codigo_interno, desenho.pedido): desenho for desenho in db.query(Desenho).all()
    }
    chaves_processadas: set[tuple[str, str | None]] = set()

    desenhos: list[Desenho] = []
    for resultado in resultados:
        codigo = resultado.registro.codigo_interno
        chave = (codigo, resultado.registro.pedido)
        chaves_processadas.add(chave)

        desenho = existentes.get(chave)
        if desenho is None:
            desenho = Desenho(codigo_interno=codigo)
            db.add(desenho)

        desenho.pedido = resultado.registro.pedido
        desenho.item = resultado.registro.item
        desenho.os = resultado.registro.os
        desenho.quantidade = resultado.registro.quantidade
        desenho.cliente = resultado.registro.cliente
        desenho.entrega = resultado.registro.entrega
        desenho.nome_arquivo_pdf = resultado.nome_pdf
        desenho.encontrado = resultado.encontrado
        desenhos.append(desenho)

    for chave, desenho in existentes.items():
        if chave not in chaves_processadas:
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
def obter_pdf(desenho_id: int, db: Session = Depends(get_db)) -> Response:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    try:
        conteudo = storage.ler(f"{get_settings().uploads_prefix_pdfs}/{desenho.nome_arquivo_pdf}")
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo PDF nao existe mais no storage.") from erro

    return Response(content=conteudo, media_type="application/pdf")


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
    layout.rotacao = entrada.rotacao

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


def _nome_arquivo_gerado(desenho: Desenho) -> str:
    """Nome do PDF carimbado em `generated/`, prefixado pelo id do
    desenho: o mesmo PDF de origem pode ser compartilhado por varios
    desenhos (mesmo codigo em pedidos diferentes), entao o nome do
    arquivo original sozinho nao e uma chave segura para o resultado
    carimbado de cada um.
    """
    return f"{desenho.id}_{desenho.nome_arquivo_pdf}"


def _carimbados_por_cor(db: Session, cor: str | None) -> list[tuple[str, bytes]]:
    """(nome, conteudo) dos PDFs ja carimbados (gerados) que casam com a
    cor de impressao pedida - ou de todos, se `cor` for None. So inclui
    arquivos que realmente existem no storage (um desenho marcado como
    carimbado cujo arquivo tenha sido apagado nao deve derrubar o
    agrupamento inteiro) e que ainda nao foram marcados como impressos -
    uma vez concluida a impressao do grupo, ele sai da fila (ver
    /desenhos/concluir-impressao).
    """
    prefixo = get_settings().generated_prefix
    desenhos = db.query(Desenho).filter(
        Desenho.carimbado.is_(True), Desenho.impresso.is_(False)
    ).all()

    arquivos: list[tuple[str, bytes]] = []
    for desenho in desenhos:
        if not desenho.nome_arquivo_pdf:
            continue
        if cor is not None and _cor_impressao(desenho) != cor:
            continue
        nome = _nome_arquivo_gerado(desenho)
        try:
            conteudo = storage.ler(f"{prefixo}/{nome}")
        except StorageApiError:
            continue
        arquivos.append((nome, conteudo))
    return arquivos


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


@router.post(
    "/{desenho_id}/preview",
    summary="Gera uma previa do carimbo na posicao informada - nunca grava/persiste nada",
)
def previsualizar_carimbo(
    desenho_id: int, entrada: LayoutEntrada, db: Session = Depends(get_db)
) -> Response:
    """Mesmo caminho de codigo do 'gravar' de verdade (mesmo
    `gravar_carimbo`, mesmo template, mesmos valores) - a previa fica
    fiel ao resultado final porque e literalmente o mesmo resultado,
    so que nunca salvo em storage/banco. Existe pra o usuario poder
    ajustar a caixa e ver como o carimbo fica antes de se comprometer
    com "Gravar carimbo".
    """
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    try:
        conteudo_entrada = storage.ler(
            f"{get_settings().uploads_prefix_pdfs}/{desenho.nome_arquivo_pdf}"
        )
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo PDF original nao existe mais no storage.") from erro

    posicao = {
        "pagina": entrada.pagina,
        "x": entrada.x,
        "y": entrada.y,
        "largura": entrada.largura,
        "altura": entrada.altura,
        "rotacao": entrada.rotacao,
    }
    conteudo_previa = gravar_carimbo(
        conteudo_entrada, template_padrao(), _valores_do_desenho(desenho), posicao
    )
    return Response(content=conteudo_previa, media_type="application/pdf")


@router.post("/{desenho_id}/gravar", summary="Grava o carimbo no PDF e salva em generated/")
def gravar_desenho(desenho_id: int, db: Session = Depends(get_db)) -> DesenhoRead:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    layout = db.query(Layout).filter(Layout.desenho_id == desenho_id).first()
    if layout is None:
        raise HTTPException(400, "Salve a posicao do carimbo antes de gravar.")

    settings = get_settings()
    try:
        conteudo_entrada = storage.ler(f"{settings.uploads_prefix_pdfs}/{desenho.nome_arquivo_pdf}")
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo PDF original nao existe mais no storage.") from erro

    posicao = {
        "pagina": layout.pagina,
        "x": layout.x,
        "y": layout.y,
        "largura": layout.largura,
        "altura": layout.altura,
        "rotacao": layout.rotacao,
    }

    conteudo_saida = gravar_carimbo(
        conteudo_entrada, template_padrao(), _valores_do_desenho(desenho), posicao
    )
    storage.salvar(
        f"{settings.generated_prefix}/{_nome_arquivo_gerado(desenho)}",
        conteudo_saida,
        content_type="application/pdf",
    )

    desenho.carimbado = True
    desenho.carimbado_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(desenho)
    return _para_leitura(desenho)


@router.get("/{desenho_id}/pdf-gerado", summary="Retorna os bytes do PDF ja carimbado")
def obter_pdf_gerado(desenho_id: int, db: Session = Depends(get_db)) -> Response:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or not desenho.carimbado or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Este desenho ainda nao foi carimbado.")

    try:
        conteudo = storage.ler(f"{get_settings().generated_prefix}/{_nome_arquivo_gerado(desenho)}")
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo gerado nao existe mais no storage.") from erro

    return Response(content=conteudo, media_type="application/pdf")


def _nome_arquivo_agrupado(cor: str | None, extensao: str) -> str:
    sufixo = f"_{cor.lower()}" if cor else "_todos"
    return f"desenhos_carimbados{sufixo}.{extensao}"


@router.get("/zip", summary="Baixa um ZIP com os desenhos carimbados, opcionalmente filtrando por cor")
def baixar_zip(cor: str | None = None, db: Session = Depends(get_db)) -> Response:
    arquivos = _carimbados_por_cor(db, cor)
    if not arquivos:
        raise HTTPException(404, "Nenhum desenho carimbado encontrado para esse filtro.")

    return Response(
        content=montar_zip(arquivos),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{_nome_arquivo_agrupado(cor, "zip")}"'},
    )


@router.get("/imprimir", summary="PDF unico com os desenhos carimbados mesclados, opcionalmente filtrando por cor")
def imprimir_agrupado(cor: str | None = None, db: Session = Depends(get_db)) -> Response:
    arquivos = _carimbados_por_cor(db, cor)
    if not arquivos:
        raise HTTPException(404, "Nenhum desenho carimbado encontrado para esse filtro.")

    return Response(
        content=mesclar_pdfs([conteudo for _, conteudo in arquivos]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{_nome_arquivo_agrupado(cor, "pdf")}"'},
    )


@router.post(
    "/concluir-impressao",
    summary="Marca como impresso o grupo de desenhos carimbados de uma cor (ou todos), tirando-o da fila",
)
def concluir_impressao(cor: str | None = None, db: Session = Depends(get_db)) -> dict[str, int]:
    """Acao explicita e separada de "Imprimir": so o clique nesta acao
    (depois da pessoa confirmar que a impressao realmente saiu) tira o
    grupo da fila de "aguardando impressao" - abrir a caixa de dialogo
    de impressao do navegador nao garante que a impressora funcionou.
    """
    desenhos = db.query(Desenho).filter(
        Desenho.carimbado.is_(True), Desenho.impresso.is_(False)
    ).all()
    agora = datetime.now(timezone.utc)

    quantidade = 0
    for desenho in desenhos:
        if cor is not None and _cor_impressao(desenho) != cor:
            continue
        desenho.impresso = True
        desenho.impresso_em = agora
        quantidade += 1

    if quantidade == 0:
        raise HTTPException(404, "Nenhum desenho aguardando impressao encontrado para esse filtro.")

    db.commit()
    return {"quantidade": quantidade}


@router.get("/destinatario-padrao", summary="Retorna o destinatario padrao configurado para envio por e-mail")
def obter_destinatario_padrao() -> dict[str, str]:
    return {"destinatario_padrao": get_settings().smtp_default_to}


@router.post("/enviar-email", summary="Envia por e-mail o ZIP dos desenhos carimbados, opcionalmente filtrando por cor")
def enviar_email_agrupado(
    cor: str | None = None,
    entrada: EnviarEmailEntrada | None = None,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    arquivos = _carimbados_por_cor(db, cor)
    if not arquivos:
        raise HTTPException(404, "Nenhum desenho carimbado encontrado para esse filtro.")

    destinatario = (entrada.destinatario if entrada else None) or settings.smtp_default_to
    if not destinatario:
        raise HTTPException(400, "Nenhum destinatario informado nem configurado como padrao.")

    sufixo_cor = f" — {cor}" if cor else ""
    try:
        enviar_email_com_anexo(
            settings=settings,
            destinatario=destinatario,
            assunto=f"Desenhos carimbados{sufixo_cor} ({len(arquivos)})",
            corpo=(
                f"Segue em anexo {len(arquivos)} desenho(s) carimbado(s){sufixo_cor}, "
                "enviado automaticamente pelo Editor Inteligente de Carimbos."
            ),
            anexo_nome=_nome_arquivo_agrupado(cor, "zip"),
            anexo_bytes=montar_zip(arquivos),
        )
    except EmailNaoConfiguradoError as erro:
        raise HTTPException(400, str(erro)) from erro
    except smtplib.SMTPException as erro:
        raise HTTPException(502, f"Falha ao enviar e-mail: {erro}") from erro

    return {"status": "enviado", "destinatario": destinatario}
