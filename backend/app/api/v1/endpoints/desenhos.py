"""
Endpoints de processamento e listagem de desenhos.

Responsabilidade: orquestrar leitura do Excel + matching com os PDFs
e persistir o resultado. Nao le nem escreve arquivos PDF (isso e
services/pdf) e nao faz a leitura/matching em si (delega aos services
correspondentes) - apenas coordena e grava no banco.
"""
import smtplib
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session
from storage3.exceptions import StorageApiError

from app.core.config import get_settings
from app.db.session import get_db
from app.models.desenho import Desenho
from app.models.especificacao_bucha import EspecificacaoBucha
from app.models.item_industrializacao import ItemIndustrializacao
from app.models.layout import Layout
from app.models.marcacao import Marcacao
from app.models.posicao_conhecida import PosicaoConhecida
from app.models.recorte import Recorte
from app.schemas.desenho import (
    CandidatosEntrada,
    CandidatosRead,
    DesenhoRead,
    ExcluirLoteEntrada,
    ProcessarEntrada,
)
from app.schemas.email import EnviarEmailEntrada
from app.schemas.layout import LayoutEntrada, LayoutRead, SugestaoPosicao
from app.schemas.marcacao import MarcacaoEntrada, MarcacaoRead
from app.schemas.recorte import RecorteEntrada, RecorteRead
from app.services.excel.excel_reader import PlanilhaInvalidaError, RegistroExcel, ler_planilha
from app.services.matching.drawing_matcher import associar, listar_candidatos
from app.services.pdf.pdf_writer import (
    MarcacaoDesenho,
    RecorteDesenho,
    aplicar_recortes,
    girar_paginas,
    gravar_carimbo,
    gravar_marcacoes,
)
from app.services.producao.agrupamento import mesclar_pdfs, montar_zip
from app.services.producao.cor_impressao import calcular_cor_impressao
from app.services.producao.email_sender import EmailNaoConfiguradoError, enviar_email_com_anexo
from app.services.vision.stamp_position_suggester import sugerir_posicao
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


@router.post("/candidatos", summary="Lista os arquivos da pasta de desenhos que podem ser de cada codigo")
def candidatos_na_pasta(entrada: CandidatosEntrada) -> list[CandidatosRead]:
    """Usa as mesmas regras de nome do matching (ver services/matching),
    para a busca na pasta e o casamento final nunca divergirem."""
    return [
        CandidatosRead(
            codigo_interno=item.codigo_interno,
            codigo_normalizado=item.codigo_normalizado,
            arquivos=item.arquivos,
        )
        for item in listar_candidatos(entrada.codigos, entrada.caminhos)
    ]


@router.post("/processar", summary="Casa o Excel mais recente com os PDFs enviados nesta sessao e persiste")
def processar_desenhos(
    entrada: ProcessarEntrada | None = None, db: Session = Depends(get_db)
) -> list[DesenhoRead]:
    conteudo_excel = _excel_mais_recente()

    try:
        todos = ler_planilha(conteudo_excel)
    except PlanilhaInvalidaError as erro:
        raise HTTPException(400, str(erro)) from erro
    registros = [registro for registro in todos if not registro.industrializacao]
    _registrar_industrializacao(db, [registro for registro in todos if registro.industrializacao])

    # So casa com os PDFs enviados NESTA sessao (a tela manda a lista).
    # Sem esse filtro, um item novo da planilha pegava sozinho um PDF que
    # ja estava no bucket de uma sessao antiga - risco de imprimir um
    # desenho desatualizado (Vinicius, 2026-09-01). None = sem filtro.
    nomes_pdfs = _nomes_pdfs_enviados()
    if entrada is not None and entrada.nomes_pdfs is not None:
        permitidos = set(entrada.nomes_pdfs)
        nomes_pdfs = [nome for nome in nomes_pdfs if nome in permitidos]

    resultados = associar(registros, nomes_pdfs)

    # Upsert por (codigo_interno, pedido) - preserva o id dos desenhos que
    # ja existiam (e portanto o Layout/marcacoes ja associados a eles).
    # Cada planilha enviada so ADICIONA ou ATUALIZA os itens que aparecem
    # nela - NUNCA apaga um desenho so porque ele nao esta nesta planilha
    # (decisao do Vinicius, 2026-08-17, apos um quase-incidente: o
    # comportamento antigo tratava cada planilha como uma substituicao
    # completa da fila inteira, entao enviar uma planilha so com pedidos
    # NOVOS - o jeito real como isso e usado - apagava silenciosamente
    # todos os pedidos antigos que nao estavam nela, mesmo ja carimbados/
    # impressos). Se um dia for preciso limpar desenhos antigos, isso
    # deve ser uma acao explicita e separada, nunca um efeito colateral
    # de processar uma planilha.
    existentes = {_chave(desenho): desenho for desenho in db.query(Desenho).all()}

    for resultado in resultados:
        codigo = resultado.registro.codigo_interno
        chave = (codigo, resultado.registro.pedido, resultado.registro.item)

        desenho = existentes.get(chave)
        if desenho is None:
            desenho = Desenho(codigo_interno=codigo)
            db.add(desenho)
            # Linha repetida na mesma planilha atualiza este mesmo desenho
            # em vez de tentar inserir outro com a mesma chave.
            existentes[chave] = desenho

        # Buchas ficam de fora: a ficha delas e regerada pela tela de
        # especificacao (endpoints/buchas.py), nao por "Gravar carimbo".
        valores_carimbados = (
            _valores_do_desenho(desenho) if desenho.carimbado and desenho.tipo != "bucha" else None
        )
        desenho.pedido = resultado.registro.pedido
        desenho.item = resultado.registro.item
        desenho.os = resultado.registro.os
        desenho.quantidade = resultado.registro.quantidade
        desenho.cliente = resultado.registro.cliente
        desenho.entrega = resultado.registro.entrega
        if valores_carimbados is not None:
            _pedir_recarimbo_se_mudou(desenho, valores_carimbados)

        # Buchas nao participam do matching por nome de arquivo: a ficha
        # ja foi gerada e o carimbo ja foi gravado no cadastro (ver
        # endpoints/buchas.py). A planilha so atualiza a rastreabilidade
        # acima - mexer em nome_arquivo_pdf/encontrado aqui apagaria a
        # ficha da fila.
        if desenho.tipo != "bucha":
            if resultado.encontrado:
                desenho.nome_arquivo_pdf = resultado.nome_pdf
                desenho.encontrado = True
            elif desenho.nome_arquivo_pdf is None:
                desenho.encontrado = False
            # else: ja tinha um PDF casado de antes (sessao anterior) -
            # preserva. O filtro de PDFs desta sessao (acima) so deve
            # impedir item NOVO de pegar PDF velho, nunca desfazer um
            # casamento que ja foi trabalhado/carimbado.

    chaves_desta_planilha = {
        (r.registro.codigo_interno, r.registro.pedido, r.registro.item) for r in resultados
    }
    _associar_pendentes_de_planilhas_anteriores(
        db,
        [desenho for chave, desenho in existentes.items() if chave not in chaves_desta_planilha],
        nomes_pdfs,
    )

    db.commit()

    # Devolve a fila INTEIRA (nao so os itens desta planilha) - a tela
    # inicial usa essa resposta pra substituir a lista exibida, entao
    # devolver so o lote de agora faria os desenhos de planilhas
    # anteriores sumirem da tela ate a proxima recarga da pagina.
    return [para_leitura(desenho) for desenho in _fila_por_entrega(db)]


# Rotulos do motivo de recarimbo - mesmos campos que vao no carimbo
# (ver _valores_do_desenho e app/stamp/schema.py).
_ROTULOS_CARIMBO = {
    "entrega": "entrega",
    "quantidade": "quantidade",
    "os": "OS",
    "pedido": "pedido",
    "cliente": "cliente",
}


def _pedir_recarimbo_se_mudou(desenho: Desenho, valores_carimbados: dict[str, str]) -> None:
    """Desenho ja carimbado (e talvez impresso) cujo dado do carimbo mudou
    na planilha nova: o PDF gravado e o papel ficaram com o valor antigo.
    Volta para a fila de carimbo e de impressao, com o motivo - o layout
    fica, entao recarimbar e so aprovar (Vinicius, 2026-11-26: entrega
    mudou depois de impresso e o item sumia da fila)."""
    valores_novos = _valores_do_desenho(desenho)
    mudancas = [
        f"{rotulo}: {valores_carimbados[campo] or '—'} → {valores_novos[campo] or '—'}"
        for campo, rotulo in _ROTULOS_CARIMBO.items()
        if valores_carimbados[campo] != valores_novos[campo]
    ]
    if not mudancas:
        return
    desenho.carimbado = False
    desenho.carimbado_em = None
    desenho.impresso = False
    desenho.impresso_em = None
    desenho.motivo_recarimbo = "; ".join(mudancas)


def _registrar_industrializacao(db: Session, registros: list[RegistroExcel]) -> None:
    """Guarda as linhas " I" (fora da fila de carimbo) para a conferencia
    com o pedido do cliente. Mesmo upsert da fila: reenviar a planilha
    atualiza, nunca duplica nem apaga."""
    existentes = {
        (item.codigo_interno, item.pedido, item.item): item for item in db.query(ItemIndustrializacao).all()
    }
    for registro in registros:
        chave = (registro.codigo_interno, registro.pedido, registro.item)
        item = existentes.get(chave)
        if item is None:
            item = ItemIndustrializacao(codigo_interno=registro.codigo_interno, pedido=registro.pedido, item=registro.item)
            db.add(item)
            existentes[chave] = item
        item.quantidade = registro.quantidade
        item.cliente = registro.cliente


def _fila_por_entrega(db: Session) -> list[Desenho]:
    """Entrega mais proxima primeiro - a ordem da fila e a ordem do
    "carimbar um por um" e da revisao em grade, entao o urgente sai antes
    (Vinicius: "cai o pedido e o quanto antes o desenho estiver pronto").
    `entrega` e texto AAAA-MM-DD, que ordena certo como string; sem data
    vai para o fim."""
    return (
        db.query(Desenho)
        .order_by(Desenho.entrega.is_(None), Desenho.entrega, Desenho.codigo_interno, Desenho.id)
        .all()
    )


def _chave(desenho: Desenho) -> tuple[str, str | None, str | None]:
    """Identidade de um desenho na fila: o mesmo codigo pode estar em
    itens diferentes do mesmo pedido."""
    return (desenho.codigo_interno, desenho.pedido, desenho.item)


def _associar_pendentes_de_planilhas_anteriores(db: Session, desenhos: list[Desenho], nomes_pdfs: list[str]) -> None:
    """Itens de planilhas antigas que ainda estao sem PDF tambem casam com
    os PDFs enviados agora - a busca na pasta reenvia o desenho deles ao
    voltar a tela, mas eles nao estao na planilha mais recente."""
    sem_pdf = [d for d in desenhos if d.tipo != "bucha" and d.nome_arquivo_pdf is None]
    resultados = associar([RegistroExcel(codigo_interno=d.codigo_interno) for d in sem_pdf], nomes_pdfs)
    for desenho, resultado in zip(sem_pdf, resultados):
        if resultado.encontrado:
            desenho.nome_arquivo_pdf = resultado.nome_pdf
            desenho.encontrado = True


_EXTENSAO_PDF = ".pdf"


@router.post(
    "/manual",
    summary="Cadastra um unico desenho manualmente (sem planilha), com o PDF anexado na mesma acao",
)
async def cadastrar_manual(
    codigo_interno: str = Form(...),
    pedido: str | None = Form(None),
    item: str | None = Form(None),
    os: str | None = Form(None),
    quantidade: float | None = Form(None),
    cliente: str | None = Form(None),
    entrega: str | None = Form(None),
    arquivo_pdf: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> DesenhoRead:
    """Alternativa a /processar pra quando so um item precisa ser
    cadastrado - nao compensa montar uma planilha inteira so pra isso.

    Mesma chave de identidade (codigo_interno, pedido, item) do fluxo via
    planilha (ver processar_desenhos): se ja existir um desenho com essa
    combinacao, atualiza os dados e troca o PDF em vez de criar um
    duplicado - preserva o id e portanto o Layout/marcacoes ja
    associados a ele. `entrega` no formato "AAAA-MM-DD" (o mesmo que
    `ler_planilha` produz a partir do Excel, e que um <input type="date">
    do HTML ja manda pronto).
    """
    codigo_interno = codigo_interno.strip()
    if not codigo_interno:
        raise HTTPException(400, "Código interno é obrigatório.")

    nome_pdf = arquivo_pdf.filename or ""
    if PurePosixPath(nome_pdf).suffix.lower() != _EXTENSAO_PDF:
        raise HTTPException(400, "Envie um arquivo PDF.")

    conteudo_pdf = await arquivo_pdf.read()
    storage.salvar(
        f"{get_settings().uploads_prefix_pdfs}/{nome_pdf}", conteudo_pdf, content_type="application/pdf"
    )

    desenho = (
        db.query(Desenho)
        .filter(Desenho.codigo_interno == codigo_interno, Desenho.pedido == pedido, Desenho.item == item)
        .first()
    )
    if desenho is None:
        desenho = Desenho(codigo_interno=codigo_interno)
        db.add(desenho)

    desenho.pedido = pedido
    desenho.item = item
    desenho.os = os
    desenho.quantidade = quantidade
    desenho.cliente = cliente
    desenho.entrega = entrega
    desenho.nome_arquivo_pdf = nome_pdf
    desenho.encontrado = True

    db.commit()
    db.refresh(desenho)
    return para_leitura(desenho)


@router.get("", summary="Lista os desenhos ja processados")
def listar_desenhos(db: Session = Depends(get_db)) -> list[DesenhoRead]:
    return [para_leitura(desenho) for desenho in _fila_por_entrega(db)]


@router.delete("/{desenho_id}", status_code=204, summary="Apaga um desenho e tudo que depende dele")
def apagar_desenho(desenho_id: int, db: Session = Depends(get_db)) -> None:
    """Acao explicita e separada, nunca um efeito colateral de processar
    planilha (ver o comentario sobre o quase-incidente em
    `processar_desenhos`) - existe pra corrigir cadastros errados (ex: um
    item lancado manualmente que reapareceu duplicado numa planilha, com
    um `pedido` extraido de forma diferente - ver excel_reader.py).

    Apaga Marcacao, Recorte e Layout primeiro: nao ha `ondelete=CASCADE`
    nas FKs (deliberado - ver a mesma nota acima sobre o incidente de
    2026-08-19, onde uma FK nao-cascateada por acaso impediu um delete em
    massa acidental), entao apagar o Desenho direto violaria a constraint.

    NAO apaga o PDF original no storage (`uploads/pdfs/...`): o mesmo
    arquivo pode ser compartilhado por outros desenhos com o mesmo
    codigo_interno em pedidos diferentes (ver models/desenho.py). O PDF
    ja carimbado/gerado (`generated/{id}_...`, se existir) fica orfao no
    storage - aceitavel por ora, ja que e so espaco em disco e nao afeta
    nenhuma funcionalidade; limpa-lo exigiria checar carimbado/
    marcacoes_gravadas e tratar falha do storage sem abortar o delete do
    registro, o que nao vale a complexidade para este caso de uso.
    """
    desenho = db.get(Desenho, desenho_id)
    if desenho is None:
        raise HTTPException(404, "Desenho nao encontrado.")

    _apagar_com_dependentes(db, desenho)
    db.commit()


@router.post("/excluir-lote", status_code=204, summary="Apaga varios desenhos de uma vez")
def apagar_desenhos_em_lote(entrada: ExcluirLoteEntrada, db: Session = Depends(get_db)) -> None:
    """Mesma regra de apagar_desenho, para varios ids numa transacao so
    (ex: desfazer uma planilha enviada por engano). Ids que nao existem
    mais sao ignorados - outra aba pode ter apagado antes."""
    for desenho in db.query(Desenho).filter(Desenho.id.in_(entrada.ids)).all():
        _apagar_com_dependentes(db, desenho)
    db.commit()


def _apagar_com_dependentes(db: Session, desenho: Desenho) -> None:
    db.query(Marcacao).filter(Marcacao.desenho_id == desenho.id).delete()
    db.query(Recorte).filter(Recorte.desenho_id == desenho.id).delete()
    db.query(Layout).filter(Layout.desenho_id == desenho.id).delete()
    db.query(EspecificacaoBucha).filter(EspecificacaoBucha.desenho_id == desenho.id).delete()
    db.delete(desenho)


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
    layout.rotacao_desenho = entrada.rotacao_desenho
    layout.alinhamento = entrada.alinhamento
    layout.fundo_branco = entrada.fundo_branco
    layout.posicao_rodape = entrada.posicao_rodape

    db.commit()
    db.refresh(layout)
    return layout


@router.get(
    "/{desenho_id}/sugestao-posicao",
    summary="Sugere uma posicao inicial pro carimbo - nunca grava nada, so devolve uma sugestao",
)
def sugerir_posicao_carimbo(desenho_id: int, db: Session = Depends(get_db)) -> SugestaoPosicao | None:
    """So chamada pelo frontend quando o desenho AINDA NAO tem layout
    salvo (ver ViewerPage.tsx) - nunca sobrescreve um ajuste manual ja
    feito. Prioridade:

    1. Reaproveita o layout de outro desenho com o MESMO codigo_interno -
       a mesma peca/desenho, reutilizada num pedido diferente (padrao ja
       visto nos dados reais: o mesmo PDF aparece em varios pedidos). Se
       o usuario ja ajustou manualmente uma vez, todo desenho igual
       nasce com esse ajuste.
    2. Sem nenhum igual aqui, a posicao com que o codigo foi carimbado
       no site antigo (models/posicao_conhecida.py), se houver.
    3. Senao, tenta achar a maior area livre
       de tinta na primeira pagina via visao computacional
       (services/vision) - IA que so sugere, nunca escreve no PDF.
    4. Se nada servir (desenho sem PDF, area livre pequena demais),
       devolve None - o frontend cai no padrao de sempre.
    """
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    # O ultimo CARIMBADO vem primeiro (pedido do Vinicius, 2026-11-19: "quando
    # vier outro igual, grava igual o ultimo carimbo feito") - uma posicao
    # so salva, nunca gravada, pode ter ficado pela metade. Sem nenhum
    # carimbado, vale o layout salvo mais recente, como antes.
    layout_parecido = (
        db.query(Layout)
        .join(Desenho, Layout.desenho_id == Desenho.id)
        .filter(Desenho.codigo_interno == desenho.codigo_interno, Desenho.id != desenho_id)
        .order_by(
            Desenho.carimbado.desc(),
            Desenho.carimbado_em.desc().nulls_last(),
            Layout.atualizado_em.desc(),
        )
        .first()
    )
    if layout_parecido is not None:
        return SugestaoPosicao(
            origem="parecido",
            pagina=layout_parecido.pagina,
            x=layout_parecido.x,
            y=layout_parecido.y,
            largura=layout_parecido.largura,
            altura=layout_parecido.altura,
            rotacao=layout_parecido.rotacao,
            rotacao_desenho=layout_parecido.rotacao_desenho,
            alinhamento=layout_parecido.alinhamento,
            fundo_branco=layout_parecido.fundo_branco,
            posicao_rodape=layout_parecido.posicao_rodape,
        )

    # Codigo nunca carimbado aqui, mas carimbado no site antigo.
    conhecida = db.get(PosicaoConhecida, desenho.codigo_interno)
    if conhecida is not None:
        return SugestaoPosicao(
            origem="historico",
            pagina=conhecida.pagina,
            x=conhecida.x,
            y=conhecida.y,
            largura=conhecida.largura,
            altura=conhecida.altura,
            rotacao=conhecida.rotacao,
            rotacao_desenho=conhecida.rotacao_desenho,
            alinhamento=conhecida.alinhamento,
            fundo_branco=conhecida.fundo_branco,
            posicao_rodape=conhecida.posicao_rodape,
        )

    try:
        conteudo = storage.ler(f"{get_settings().uploads_prefix_pdfs}/{desenho.nome_arquivo_pdf}")
    except StorageApiError:
        return None

    regiao = sugerir_posicao(conteudo, numero_pagina=1)
    if regiao is None:
        return None

    return SugestaoPosicao(
        origem="visao",
        pagina=1,
        x=regiao.x,
        y=regiao.y,
        largura=regiao.largura,
        altura=regiao.altura,
        rotacao=0.0,
        rotacao_desenho=0,
        alinhamento="esquerda",
        # A sugestao da visao normalmente cai numa area com linha de
        # moldura/borda por baixo (que ela ignora de proposito) - ja vem
        # com fundo branco pra cobri-la, como o Vinicius faz na mao.
        fundo_branco=True,
        posicao_rodape="automatico",
    )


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
    com ano abreviado (DD/MM/AA, ex: "04/09/26") para exibicao no
    carimbo - ganha espaco/legibilidade (pedido do Vinicius, 2026-08-13),
    regra que vale pra qualquer ano, nao so 2026."""
    data_no_carimbo = _data_entrega_no_carimbo(desenho)
    if data_no_carimbo is not None:
        return data_no_carimbo.strftime("%d/%m/%y")
    return desenho.entrega or ""


def _cor_impressao(desenho: Desenho) -> str | None:
    data_no_carimbo = _data_entrega_no_carimbo(desenho)
    if data_no_carimbo is None:
        return None
    return calcular_cor_impressao(data_no_carimbo).value


def para_leitura(desenho: Desenho) -> DesenhoRead:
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


def _marcacoes_do_desenho(db: Session, desenho_id: int) -> list[MarcacaoDesenho]:
    marcacoes = db.query(Marcacao).filter(Marcacao.desenho_id == desenho_id).all()
    return [
        MarcacaoDesenho(
            pagina=marcacao.pagina, tipo=marcacao.tipo, pontos=marcacao.pontos, espessura=marcacao.espessura
        )
        for marcacao in marcacoes
    ]


def _recortes_do_desenho(db: Session, desenho_id: int) -> list[RecorteDesenho]:
    recortes = db.query(Recorte).filter(Recorte.desenho_id == desenho_id).order_by(Recorte.id).all()
    return [
        RecorteDesenho(
            pagina=recorte.pagina,
            origem_x=recorte.origem_x,
            origem_y=recorte.origem_y,
            origem_largura=recorte.origem_largura,
            origem_altura=recorte.origem_altura,
            destino_x=recorte.destino_x,
            destino_y=recorte.destino_y,
            apagar_origem=recorte.apagar_origem,
        )
        for recorte in recortes
    ]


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


def _posicao_do_layout(layout: "Layout | LayoutEntrada") -> dict[str, float | str]:
    """Converte o Layout (ou LayoutEntrada) no dict de posicao que
    `pdf_writer.gravar_carimbo` espera - mesma montagem usada por
    preview, gravar e gravar-marcacoes (e por endpoints/buchas.py)."""
    return {
        "pagina": layout.pagina,
        "x": layout.x,
        "y": layout.y,
        "largura": layout.largura,
        "altura": layout.altura,
        "rotacao": layout.rotacao,
        "alinhamento": layout.alinhamento,
        "fundo_branco": layout.fundo_branco,
        "posicao_rodape": layout.posicao_rodape,
    }


def regravar_saida(db: Session, desenho: Desenho, layout: Layout | None) -> None:
    """Regenera o PDF de saida (`generated/`) a partir do ORIGINAL:
    recortes -> carimbo (se `layout`) -> marcacoes, na ordem em que cada
    camada e desenhada (recorte edita o desenho; carimbo e marcacoes sao
    camadas por cima). Nao mexe em flags nem commita - quem chama decide.
    Reaproveitado por `gravar_desenho`, `gravar_marcacoes_desenho` e
    endpoints/buchas.py."""
    settings = get_settings()
    try:
        conteudo = storage.ler(f"{settings.uploads_prefix_pdfs}/{desenho.nome_arquivo_pdf}")
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo PDF original nao existe mais no storage.") from erro

    # Rotacao do desenho: vem do Layout (independe de o carimbo ja ter
    # sido confirmado - `layout` param pode ser None numa gravacao so de
    # marcacoes). Aplicada ANTES de tudo, igual a view do frontend.
    linha_layout = db.query(Layout).filter(Layout.desenho_id == desenho.id).first()
    conteudo = girar_paginas(conteudo, linha_layout.rotacao_desenho if linha_layout else 0)

    conteudo = aplicar_recortes(conteudo, _recortes_do_desenho(db, desenho.id))
    if layout is not None:
        conteudo = gravar_carimbo(
            conteudo, template_padrao(), _valores_do_desenho(desenho), _posicao_do_layout(layout)
        )
    conteudo = gravar_marcacoes(conteudo, _marcacoes_do_desenho(db, desenho.id))
    storage.salvar(
        f"{settings.generated_prefix}/{_nome_arquivo_gerado(desenho)}",
        conteudo,
        content_type="application/pdf",
    )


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

    # Mesma ordem da gravacao de verdade: girar o desenho -> recortes ->
    # carimbo (recortes ja confirmados entram na previa tambem, pro
    # usuario ver o espaco que o recorte abriu).
    conteudo_girado = girar_paginas(conteudo_entrada, entrada.rotacao_desenho)
    conteudo_com_recortes = aplicar_recortes(conteudo_girado, _recortes_do_desenho(db, desenho_id))
    conteudo_previa = gravar_carimbo(
        conteudo_com_recortes, template_padrao(), _valores_do_desenho(desenho), _posicao_do_layout(entrada)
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

    # Regrava sempre a partir do PDF original (nunca do ultimo gerado) e
    # reaplica recortes e marcacoes existentes junto com o carimbo - assim
    # "Gravar carimbo" nunca apaga o que ja foi confirmado nessas outras
    # camadas (ver /gravar-marcacoes, que faz o mesmo na direcao oposta).
    regravar_saida(db, desenho, layout)

    desenho.carimbado = True
    desenho.carimbado_em = datetime.now(timezone.utc)
    desenho.motivo_recarimbo = None
    db.commit()
    db.refresh(desenho)
    return para_leitura(desenho)


@router.get("/{desenho_id}/pdf-gerado", summary="Retorna os bytes do PDF ja carimbado e/ou marcado")
def obter_pdf_gerado(desenho_id: int, db: Session = Depends(get_db)) -> Response:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")
    if not (desenho.carimbado or desenho.marcacoes_gravadas):
        raise HTTPException(404, "Este desenho ainda nao foi carimbado nem tem marcacoes gravadas.")

    try:
        conteudo = storage.ler(f"{get_settings().generated_prefix}/{_nome_arquivo_gerado(desenho)}")
    except StorageApiError as erro:
        raise HTTPException(404, "Arquivo gerado nao existe mais no storage.") from erro

    return Response(content=conteudo, media_type="application/pdf")


@router.get("/{desenho_id}/marcacoes", summary="Lista as marcacoes (grifos/rabiscos) do desenho")
def listar_marcacoes(desenho_id: int, db: Session = Depends(get_db)) -> list[MarcacaoRead]:
    return db.query(Marcacao).filter(Marcacao.desenho_id == desenho_id).order_by(Marcacao.id).all()


@router.post("/{desenho_id}/marcacoes", summary="Cria uma nova marcacao (grifo ou rabisco)")
def criar_marcacao(
    desenho_id: int, entrada: MarcacaoEntrada, db: Session = Depends(get_db)
) -> MarcacaoRead:
    if db.get(Desenho, desenho_id) is None:
        raise HTTPException(404, "Desenho nao encontrado.")

    marcacao = Marcacao(
        desenho_id=desenho_id,
        pagina=entrada.pagina,
        tipo=entrada.tipo,
        pontos=[ponto.model_dump() for ponto in entrada.pontos],
        espessura=entrada.espessura,
    )
    db.add(marcacao)
    db.commit()
    db.refresh(marcacao)
    return marcacao


@router.put("/{desenho_id}/marcacoes/{marcacao_id}", summary="Edita uma marcacao existente")
def editar_marcacao(
    desenho_id: int, marcacao_id: int, entrada: MarcacaoEntrada, db: Session = Depends(get_db)
) -> MarcacaoRead:
    marcacao = (
        db.query(Marcacao)
        .filter(Marcacao.id == marcacao_id, Marcacao.desenho_id == desenho_id)
        .first()
    )
    if marcacao is None:
        raise HTTPException(404, "Marcacao nao encontrada.")

    marcacao.pagina = entrada.pagina
    marcacao.tipo = entrada.tipo
    marcacao.pontos = [ponto.model_dump() for ponto in entrada.pontos]
    marcacao.espessura = entrada.espessura

    db.commit()
    db.refresh(marcacao)
    return marcacao


@router.delete("/{desenho_id}/marcacoes/{marcacao_id}", status_code=204, summary="Apaga uma marcacao")
def apagar_marcacao(desenho_id: int, marcacao_id: int, db: Session = Depends(get_db)) -> None:
    marcacao = (
        db.query(Marcacao)
        .filter(Marcacao.id == marcacao_id, Marcacao.desenho_id == desenho_id)
        .first()
    )
    if marcacao is None:
        raise HTTPException(404, "Marcacao nao encontrada.")

    db.delete(marcacao)
    db.commit()


@router.get("/{desenho_id}/recortes", summary="Lista os recortes (copiar/mover area) do desenho")
def listar_recortes(desenho_id: int, db: Session = Depends(get_db)) -> list[RecorteRead]:
    return db.query(Recorte).filter(Recorte.desenho_id == desenho_id).order_by(Recorte.id).all()


@router.post("/{desenho_id}/recortes", summary="Cria um novo recorte (copiar ou recortar uma area)")
def criar_recorte(desenho_id: int, entrada: RecorteEntrada, db: Session = Depends(get_db)) -> RecorteRead:
    if db.get(Desenho, desenho_id) is None:
        raise HTTPException(404, "Desenho nao encontrado.")

    recorte = Recorte(desenho_id=desenho_id, **entrada.model_dump())
    db.add(recorte)
    db.commit()
    db.refresh(recorte)
    return recorte


@router.put("/{desenho_id}/recortes/{recorte_id}", summary="Edita um recorte existente (reposicionar)")
def editar_recorte(
    desenho_id: int, recorte_id: int, entrada: RecorteEntrada, db: Session = Depends(get_db)
) -> RecorteRead:
    recorte = (
        db.query(Recorte).filter(Recorte.id == recorte_id, Recorte.desenho_id == desenho_id).first()
    )
    if recorte is None:
        raise HTTPException(404, "Recorte nao encontrado.")

    for campo, valor in entrada.model_dump().items():
        setattr(recorte, campo, valor)

    db.commit()
    db.refresh(recorte)
    return recorte


@router.delete("/{desenho_id}/recortes/{recorte_id}", status_code=204, summary="Apaga um recorte")
def apagar_recorte(desenho_id: int, recorte_id: int, db: Session = Depends(get_db)) -> None:
    recorte = (
        db.query(Recorte).filter(Recorte.id == recorte_id, Recorte.desenho_id == desenho_id).first()
    )
    if recorte is None:
        raise HTTPException(404, "Recorte nao encontrado.")

    db.delete(recorte)
    db.commit()


@router.post(
    "/{desenho_id}/gravar-marcacoes",
    summary="Grava as marcacoes (grifos/rabiscos) no PDF e salva em generated/",
)
def gravar_marcacoes_desenho(desenho_id: int, db: Session = Depends(get_db)) -> DesenhoRead:
    desenho = db.get(Desenho, desenho_id)
    if desenho is None or desenho.nome_arquivo_pdf is None:
        raise HTTPException(404, "Desenho nao encontrado ou sem PDF associado.")

    marcacoes = _marcacoes_do_desenho(db, desenho_id)
    if not marcacoes:
        raise HTTPException(400, "Desenhe ao menos uma marcacao antes de gravar.")

    # So reaplica o carimbo se ele ja tiver sido gravado explicitamente
    # antes (nao basta existir um Layout salvo - salvar posicao e uma
    # acao diferente de confirmar a gravacao, ver /gravar). Assim
    # "Gravar marcacoes" nunca grava um carimbo que o usuario ainda nao
    # confirmou. `regravar_saida` ja reaplica recortes e marcacoes.
    layout = db.query(Layout).filter(Layout.desenho_id == desenho_id).first()
    regravar_saida(db, desenho, layout if desenho.carimbado else None)

    desenho.marcacoes_gravadas = True
    desenho.marcacoes_gravadas_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(desenho)
    return para_leitura(desenho)


@router.post(
    "/{desenho_id}/concluir-impressao",
    summary="Marca so este desenho como impresso, tirando-o da fila de impressao agrupada",
)
def concluir_impressao_individual(desenho_id: int, db: Session = Depends(get_db)) -> DesenhoRead:
    """Equivalente a `/desenhos/concluir-impressao` (em lote, por cor),
    mas pra quando o usuario imprime um desenho avulso direto da tela
    dele (ViewerPage) em vez de pela fila agrupada (ImprimirPage) - so
    marca ESTE desenho, nunca o grupo inteiro da mesma cor.
    """
    desenho = db.get(Desenho, desenho_id)
    if desenho is None:
        raise HTTPException(404, "Desenho nao encontrado.")
    if not desenho.carimbado:
        raise HTTPException(400, "Este desenho ainda nao foi carimbado.")

    desenho.impresso = True
    desenho.impresso_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(desenho)
    return para_leitura(desenho)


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
