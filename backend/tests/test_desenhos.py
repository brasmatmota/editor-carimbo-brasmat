"""Testes de integracao do processamento/listagem de desenhos."""
import io

from openpyxl import Workbook

from tests._auth import cliente_autenticado

client = cliente_autenticado()


def _planilha_bytes(codigos: list[str]) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente"])
    for codigo in codigos:
        planilha.append([codigo, "Cliente A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_processar_persiste_e_indica_pdf_nao_encontrado() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": (
                "planilha.xlsx",
                _planilha_bytes(["FE0G36455", "FE0G36456"]),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("FE0G36455.pdf", b"%PDF-1.4", "application/pdf"))],
    )

    response = client.post("/api/v1/desenhos/processar")

    assert response.status_code == 200
    corpo = {item["codigo_interno"]: item for item in response.json()}
    assert corpo["FE0G36455"]["encontrado"] is True
    assert corpo["FE0G36455"]["nome_arquivo_pdf"] == "FE0G36455.pdf"
    assert corpo["FE0G36456"]["encontrado"] is False
    assert corpo["FE0G36456"]["nome_arquivo_pdf"] is None


def test_reprocessar_adiciona_sem_remover_pedidos_anteriores() -> None:
    """/processar nunca apaga um desenho so porque ele nao aparece na
    planilha mais recente - cada upload so adiciona/atualiza os itens
    presentes nele. Mudanca deliberada de 2026-08-19 apos um
    quase-incidente: o comportamento antigo (substituir a fila inteira)
    apagava silenciosamente pedidos ja carimbados/impressos que nao
    estivessem na planilha do dia (ver docs/ARQUITETURA.md)."""
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p1.xlsx", _planilha_bytes(["A1"]), "application/octet-stream")},
    )
    client.post("/api/v1/desenhos/processar")

    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p2.xlsx", _planilha_bytes(["B2"]), "application/octet-stream")},
    )
    client.post("/api/v1/desenhos/processar")

    resposta = client.get("/api/v1/desenhos")
    codigos = {item["codigo_interno"] for item in resposta.json()}
    assert codigos == {"A1", "B2"}


def _enviar(codigos: list[str], pdfs: list[str]) -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(codigos), "application/octet-stream")},
    )
    if pdfs:
        client.post(
            "/api/v1/uploads/drawings",
            files=[("arquivos", (nome, b"%PDF-1.4", "application/pdf")) for nome in pdfs],
        )


def test_processar_so_casa_com_pdfs_desta_sessao() -> None:
    """Um PDF que ja esta no bucket (sessao antiga) NAO deve casar sozinho
    com um item novo da planilha - risco de imprimir desenho
    desatualizado (Vinicius, 2026-09-01). A tela manda a lista dos PDFs
    enviados agora; so esses contam."""
    _enviar(["FE0G36455"], ["FE0G36455.pdf"])  # PDF fica no "bucket"

    # planilha nova com o mesmo item, mas sem reenviar o PDF nesta sessao
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("nova.xlsx", _planilha_bytes(["FE0G99999"]), "application/octet-stream")},
    )
    # NAO reenvia o PDF; o de nome "FE0G99999.pdf" nem existe, mas
    # "FE0G36455.pdf" continua no bucket. Passa nomes_pdfs=[] (nada agora).
    corpo = {
        item["codigo_interno"]: item
        for item in client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []}).json()
    }
    assert corpo["FE0G99999"]["encontrado"] is False

    # agora com um PDF que casa, enviado nesta sessao
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("G99999.pdf", b"%PDF-1.4", "application/pdf"))],
    )
    corpo = {
        item["codigo_interno"]: item
        for item in client.post(
            "/api/v1/desenhos/processar", json={"nomes_pdfs": ["G99999.pdf"]}
        ).json()
    }
    assert corpo["FE0G99999"]["encontrado"] is True
    assert corpo["FE0G99999"]["nome_arquivo_pdf"] == "G99999.pdf"


def test_reprocessar_com_lista_vazia_preserva_casamento_antigo() -> None:
    """Item que JA foi casado numa sessao anterior nao pode ser desfeito
    so porque o PDF nao veio nesta rodada - o filtro so barra item NOVO."""
    _enviar(["FE0G36455"], ["FE0G36455.pdf"])
    antes = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": ["FE0G36455.pdf"]}).json()
    assert antes[0]["encontrado"] is True

    depois = {
        item["codigo_interno"]: item
        for item in client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []}).json()
    }
    assert depois["FE0G36455"]["encontrado"] is True
    assert depois["FE0G36455"]["nome_arquivo_pdf"] == "FE0G36455.pdf"


def test_processar_sem_corpo_ainda_casa_com_tudo() -> None:
    """Compatibilidade: sem `nomes_pdfs` no corpo, o comportamento antigo
    (casar com todos os PDFs do bucket) continua."""
    _enviar(["FE0G36455"], ["FE0G36455.pdf"])

    corpo = client.post("/api/v1/desenhos/processar").json()

    assert corpo[0]["encontrado"] is True


def test_processar_sem_excel_retorna_erro_claro() -> None:
    response = client.post("/api/v1/desenhos/processar")

    assert response.status_code == 400


def test_obter_pdf_retorna_bytes_do_arquivo() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(["FE0G36455"]), "application/octet-stream")},
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("FE0G36455.pdf", b"%PDF-1.4 conteudo", "application/pdf"))],
    )
    desenho = client.post("/api/v1/desenhos/processar").json()[0]

    resposta = client.get(f"/api/v1/desenhos/{desenho['id']}/pdf")

    assert resposta.status_code == 200
    assert resposta.content == b"%PDF-1.4 conteudo"
    assert resposta.headers["content-type"] == "application/pdf"


def test_obter_pdf_404_quando_desenho_nao_encontrado() -> None:
    response = client.get("/api/v1/desenhos/999/pdf")

    assert response.status_code == 404


def test_obter_pdf_404_quando_desenho_sem_pdf_associado() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(["SEM-PDF"]), "application/octet-stream")},
    )
    desenho = client.post("/api/v1/desenhos/processar").json()[0]

    response = client.get(f"/api/v1/desenhos/{desenho['id']}/pdf")

    assert response.status_code == 404


def test_apagar_desenho_remove_da_listagem_e_apaga_layout_e_marcacoes_junto() -> None:
    """Regressao: apagar um desenho com Layout/Marcacao ja salvos nao pode
    quebrar por FK, ja que a FK e deliberadamente nao-cascateada (ver
    apagar_desenho em desenhos.py)."""
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(["FE0G36455"]), "application/octet-stream")},
    )
    desenho_id = client.post("/api/v1/desenhos/processar").json()[0]["id"]
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.1, "y": 0.1, "largura": 0.3, "altura": 0.15},
    )
    client.post(
        f"/api/v1/desenhos/{desenho_id}/marcacoes",
        json={"pagina": 1, "tipo": "grifo", "pontos": [{"x": 0.1, "y": 0.1}, {"x": 0.2, "y": 0.1}]},
    )

    resposta = client.delete(f"/api/v1/desenhos/{desenho_id}")

    assert resposta.status_code == 204
    listagem = client.get("/api/v1/desenhos").json()
    assert all(item["id"] != desenho_id for item in listagem)


def test_apagar_desenho_404_quando_nao_encontrado() -> None:
    resposta = client.delete("/api/v1/desenhos/999")

    assert resposta.status_code == 404


def test_pdf_enviado_depois_casa_com_item_de_planilha_anterior() -> None:
    """A busca na pasta reenvia o desenho de um item antigo ao voltar a
    tela - ele precisa casar mesmo nao estando na planilha mais recente."""
    _enviar(["CFA00001 V"], [])
    client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []})
    _enviar(["CFA00002 V"], ["CFA00001.pdf"])

    fila = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": ["CFA00001.pdf"]}).json()

    antigo = next(item for item in fila if item["codigo_interno"] == "CFA00001 V")
    assert antigo["encontrado"] is True
    assert antigo["nome_arquivo_pdf"] == "CFA00001.pdf"


def test_excluir_lote_apaga_so_os_ids_pedidos() -> None:
    _enviar(["CFA00011", "CFA00012", "CFA00013"], [])
    fila = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []}).json()
    ids = {item["codigo_interno"]: item["id"] for item in fila}

    resposta = client.post(
        "/api/v1/desenhos/excluir-lote", json={"ids": [ids["CFA00011"], ids["CFA00012"], 999999]}
    )

    assert resposta.status_code == 204
    restantes = {item["codigo_interno"] for item in client.get("/api/v1/desenhos").json()}
    assert restantes == {"CFA00013"}


def _planilha_com_itens(linhas: list[tuple[str, str, str]]) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Pedido", "Item"])
    for linha in linhas:
        planilha.append(list(linha))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_mesmo_codigo_em_itens_diferentes_do_mesmo_pedido() -> None:
    """Regressao (planilha de 2026-11-10): CF086974 V nos itens 11 e 15 do
    pedido 2616295 derrubava o processamento da planilha inteira."""
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": (
                "p.xlsx",
                _planilha_com_itens([("CF086974 V", "2616295", "11"), ("CF086974 V", "2616295", "15")]),
                "application/octet-stream",
            )
        },
    )

    resposta = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []})

    assert resposta.status_code == 200
    assert sorted(item["item"] for item in resposta.json()) == ["11", "15"]

    # Reenviar a mesma planilha atualiza os dois, sem duplicar.
    assert len(client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []}).json()) == 2


def test_linha_repetida_na_planilha_nao_quebra() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": (
                "p.xlsx",
                _planilha_com_itens([("CF000001 V", "1", "1"), ("CF000001 V", "1", "1")]),
                "application/octet-stream",
            )
        },
    )

    resposta = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []})

    assert resposta.status_code == 200
    assert len(resposta.json()) == 1


def _pdf_valido() -> bytes:
    import fitz

    documento = fitz.open()
    documento.new_page(width=595, height=842)
    return documento.tobytes()


def test_sugestao_usa_o_ultimo_desenho_igual_carimbado() -> None:
    """"Quando vier outro igual, grava igual o ultimo carimbo feito": um
    layout so salvo (nunca gravado) de outro pedido nao passa na frente."""
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": (
                "p.xlsx",
                _planilha_com_itens([("CF555 V", "1", "1"), ("CF555 V", "2", "1"), ("CF555 V", "3", "1")]),
                "application/octet-stream",
            )
        },
    )
    client.post("/api/v1/uploads/drawings", files=[("arquivos", ("CF555.pdf", _pdf_valido(), "application/pdf"))])
    fila = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": ["CF555.pdf"]}).json()
    por_pedido = {item["pedido"]: item["id"] for item in fila}
    layout = {"pagina": 1, "y": 0.7, "largura": 0.3, "altura": 0.15}

    client.put(f"/api/v1/desenhos/{por_pedido['1']}/layout", json={**layout, "x": 0.1})
    assert client.post(f"/api/v1/desenhos/{por_pedido['1']}/gravar").status_code == 200
    # Salvo depois, mas nunca gravado:
    client.put(f"/api/v1/desenhos/{por_pedido['2']}/layout", json={**layout, "x": 0.5})

    sugestao = client.get(f"/api/v1/desenhos/{por_pedido['3']}/sugestao-posicao").json()

    assert sugestao["origem"] == "parecido"
    assert sugestao["x"] == 0.1


def test_fila_vem_por_entrega_mais_proxima_e_sem_data_no_fim() -> None:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Data de Entrega"])
    for codigo, entrega in [("A-SEM-DATA", None), ("B-DEZ", "2026-12-10"), ("C-NOV", "2026-11-20")]:
        planilha.append([codigo, entrega])
    buffer = io.BytesIO()
    workbook.save(buffer)
    client.post("/api/v1/uploads/excel", files={"arquivo": ("p.xlsx", buffer.getvalue(), "application/octet-stream")})

    processada = [item["codigo_interno"] for item in client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": []}).json()]
    listada = [item["codigo_interno"] for item in client.get("/api/v1/desenhos").json()]

    assert processada == listada == ["C-NOV", "B-DEZ", "A-SEM-DATA"]


def test_sugestao_usa_posicao_do_site_antigo_so_sem_carimbo_aqui() -> None:
    from app.db.session import get_db
    from app.main import app
    from app.models.posicao_conhecida import PosicaoConhecida

    # Sessao do mesmo banco em memoria que o conftest liga aos endpoints.
    gerador = app.dependency_overrides[get_db]()
    sessao = next(gerador)
    try:
        sessao.add(
            PosicaoConhecida(
                codigo_interno="CF777 V", pagina=1, x=0.42, y=0.7, largura=0.3, altura=0.15,
                rotacao=0.0, rotacao_desenho=0, alinhamento="esquerda", fundo_branco=False,
                posicao_rodape="automatico", origem="site-antigo",
            )
        )
        sessao.commit()
    finally:
        gerador.close()
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_com_itens([("CF777 V", "1", "1"), ("CF777 V", "2", "1")]), "application/octet-stream")},
    )
    client.post("/api/v1/uploads/drawings", files=[("arquivos", ("CF777.pdf", _pdf_valido(), "application/pdf"))])
    fila = client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": ["CF777.pdf"]}).json()
    primeiro, segundo = sorted(item["id"] for item in fila)

    sugestao = client.get(f"/api/v1/desenhos/{primeiro}/sugestao-posicao").json()
    assert (sugestao["origem"], sugestao["x"]) == ("historico", 0.42)

    # Depois de carimbado aqui, o carimbo daqui passa na frente do antigo.
    client.put(f"/api/v1/desenhos/{primeiro}/layout", json={"pagina": 1, "x": 0.1, "y": 0.7, "largura": 0.3, "altura": 0.15})
    client.post(f"/api/v1/desenhos/{primeiro}/gravar")
    sugestao = client.get(f"/api/v1/desenhos/{segundo}/sugestao-posicao").json()
    assert (sugestao["origem"], sugestao["x"]) == ("parecido", 0.1)


def _planilha_com_entrega(linhas: list[tuple[str, str, str, str, float]]) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Pedido", "Item", "Data de Entrega", "Qtde Solicitada"])
    for linha in linhas:
        planilha.append(list(linha))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _enviar_e_processar(conteudo: bytes, nomes_pdfs: list[str]) -> list[dict]:
    client.post("/api/v1/uploads/excel", files={"arquivo": ("p.xlsx", conteudo, "application/octet-stream")})
    return client.post("/api/v1/desenhos/processar", json={"nomes_pdfs": nomes_pdfs}).json()


def test_carimbado_e_impresso_volta_para_fila_quando_a_entrega_muda() -> None:
    """Regressao (2026-11-26): a entrega mudou depois de carimbado e impresso;
    a planilha nova atualizava a data em silencio e o item sumia da fila."""
    client.post("/api/v1/uploads/drawings", files=[("arquivos", ("CF888.pdf", _pdf_valido(), "application/pdf"))])
    fila = _enviar_e_processar(_planilha_com_entrega([("CF888 V", "1", "1", "2026-12-10", 2)]), ["CF888.pdf"])
    desenho_id = fila[0]["id"]
    client.put(f"/api/v1/desenhos/{desenho_id}/layout", json={"pagina": 1, "x": 0.1, "y": 0.7, "largura": 0.3, "altura": 0.15})
    client.post(f"/api/v1/desenhos/{desenho_id}/gravar")
    client.post(f"/api/v1/desenhos/{desenho_id}/concluir-impressao")

    # Mesma planilha de novo: nada muda.
    igual = _enviar_e_processar(_planilha_com_entrega([("CF888 V", "1", "1", "2026-12-10", 2)]), [])[0]
    assert (igual["carimbado"], igual["impresso"], igual["motivo_recarimbo"]) == (True, True, None)

    # Entrega nova: volta para carimbar e imprimir, com o motivo.
    mudou = _enviar_e_processar(_planilha_com_entrega([("CF888 V", "1", "1", "2026-12-20", 2)]), [])[0]
    assert (mudou["carimbado"], mudou["impresso"]) == (False, False)
    assert mudou["motivo_recarimbo"] == "entrega: 03/12/26 → 13/12/26"

    # Gravar de novo (layout ja salvo) resolve.
    regravado = client.post(f"/api/v1/desenhos/{desenho_id}/gravar").json()
    assert (regravado["carimbado"], regravado["motivo_recarimbo"]) == (True, None)
