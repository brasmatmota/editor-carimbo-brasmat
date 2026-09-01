"""Testes de integracao do fluxo de buchas/blanks (Etapa 11)."""
import io

import fitz
from openpyxl import Workbook

from tests._auth import cliente_autenticado

client = cliente_autenticado()

_LINHA_BUCHA = "BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal"
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _planilha(linhas: list[dict]) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente", "Quantidade", "Entrega", "Nº Serviço"])
    for linha in linhas:
        planilha.append(
            [linha["codigo"], linha.get("cliente", "REX"), linha.get("qtd", 5),
             linha.get("entrega", "2026-09-30"), linha.get("os", "1343")]
        )
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_pedido(linhas: list[str], *, com_texto: bool = True) -> bytes:
    documento = fitz.open()
    pagina = documento.new_page()
    if com_texto:
        y = 72
        for linha in linhas:
            pagina.insert_text((56, y), linha, fontsize=10)
            y += 22
    else:
        pagina.draw_rect(fitz.Rect(50, 50, 300, 120), fill=(0, 0, 0))
    dados = documento.tobytes()
    documento.close()
    return dados


def _texto_pdf_gerado(desenho_id: int) -> str:
    resposta = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado")
    assert resposta.status_code == 200, resposta.text
    documento = fitz.open(stream=resposta.content, filetype="pdf")
    try:
        return "\n".join(pagina.get_text() for pagina in documento)
    finally:
        documento.close()


def _fila_por_codigo() -> dict[str, dict]:
    return {item["codigo_interno"]: item for item in client.get("/api/v1/desenhos").json()}


def _processar(linhas: list[dict]) -> None:
    assert client.post(
        "/api/v1/uploads/excel", files={"arquivo": ("p.xlsx", _planilha(linhas), _XLSX)}
    ).status_code == 200
    assert client.post("/api/v1/desenhos/processar").status_code == 200


# --------------------------------------------------------------------------- #
def test_interpretar_pedido_com_texto_le_as_linhas() -> None:
    pdf = _pdf_pedido([
        _LINHA_BUCHA,
        "BUCHA DE METAL DURO G50 - EXT:28,0 X INT:10,0 X COMP:7,0 - Normal",
        "Condicoes de pagamento: 30/45/60",
    ])

    resposta = client.post(
        "/api/v1/buchas/interpretar-pedido",
        files={"arquivo_pdf": ("oc-80862.pdf", pdf, "application/pdf")},
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["tem_texto"] is True
    assert corpo["pedido_pdf_nome"] == "oc-80862.pdf"
    assert [i["comprimento"] for i in corpo["itens"]] == [51.0, 7.0]
    assert corpo["itens"][0]["grade"] == "G50"


def test_interpretar_pedido_sem_texto_sinaliza_para_entrada_manual() -> None:
    pdf = _pdf_pedido([], com_texto=False)

    corpo = client.post(
        "/api/v1/buchas/interpretar-pedido",
        files={"arquivo_pdf": ("ciser.pdf", pdf, "application/pdf")},
    ).json()

    assert corpo["tem_texto"] is False
    assert corpo["itens"] == []


def test_interpretar_pedido_recusa_nao_pdf() -> None:
    resposta = client.post(
        "/api/v1/buchas/interpretar-pedido",
        files={"arquivo_pdf": ("pedido.txt", b"nao sou pdf", "text/plain")},
    )
    assert resposta.status_code == 400


def test_pendentes_lista_so_itens_da_planilha_sem_pdf() -> None:
    _processar([{"codigo": "BUCHA-P1"}, {"codigo": "BUCHA-P2"}])

    codigos = {d["codigo_interno"] for d in client.get("/api/v1/buchas/pendentes").json()}

    assert {"BUCHA-P1", "BUCHA-P2"} <= codigos


def test_cadastrar_bucha_gera_ficha_layout_e_ja_carimba() -> None:
    _processar([{"codigo": "BUCHA-C1", "cliente": "METALAC", "os": "999"}])
    desenho_id = _fila_por_codigo()["BUCHA-C1"]["id"]

    resposta = client.post(
        "/api/v1/buchas",
        json={"itens": [{
            "desenho_id": desenho_id,
            "descricao_cliente": _LINHA_BUCHA,
            "grade": "G50",
            "acabamento": "bruto",
            "medidas_base": "acabada",
            "diametro_externo": 20.0,
            "diametro_interno": 5.0,
            "comprimento": 51.0,
            "pedido_pdf_nome": "oc-80862.pdf",
        }]},
    )

    assert resposta.status_code == 200, resposta.text
    (bucha,) = resposta.json()
    assert bucha["tipo"] == "bucha"
    assert bucha["carimbado"] is True
    assert bucha["encontrado"] is True
    assert bucha["nome_arquivo_pdf"] == f"ficha-{desenho_id}.pdf"

    # layout criado na zona reservada da ficha
    layout = client.get(f"/api/v1/desenhos/{desenho_id}/layout").json()
    assert layout is not None and 0 < layout["x"] < 1 and layout["fundo_branco"] is True

    texto = _texto_pdf_gerado(desenho_id)
    assert "BUCHA-C1" in texto           # codigo, no corpo da ficha
    assert "51,0" in texto               # cota
    assert "medida final" in texto       # nota padrao
    assert "METALAC" in texto            # rastreabilidade, via carimbo (planilha)


def test_reprocessar_planilha_nao_apaga_a_ficha_da_bucha() -> None:
    _processar([{"codigo": "BUCHA-R1", "cliente": "REX"}])
    desenho_id = _fila_por_codigo()["BUCHA-R1"]["id"]
    client.post("/api/v1/buchas", json={"itens": [{
        "desenho_id": desenho_id, "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
        "acabamento": "bruto", "medidas_base": "acabada",
        "diametro_externo": 20.0, "diametro_interno": 5.0, "comprimento": 51.0,
    }]})

    # nova planilha com o mesmo item, cliente diferente
    _processar([{"codigo": "BUCHA-R1", "cliente": "NOVA REX"}])

    bucha = _fila_por_codigo()["BUCHA-R1"]
    assert bucha["tipo"] == "bucha"
    assert bucha["nome_arquivo_pdf"] == f"ficha-{desenho_id}.pdf"
    assert bucha["carimbado"] is True
    assert bucha["cliente"] == "NOVA REX"  # rastreabilidade atualizou


def test_editar_especificacao_de_bruto_para_blank_regera_a_ficha() -> None:
    _processar([{"codigo": "BUCHA-E1"}])
    desenho_id = _fila_por_codigo()["BUCHA-E1"]["id"]
    base = {
        "desenho_id": desenho_id, "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
        "diametro_externo": 20.0, "diametro_interno": 5.0, "comprimento": 51.0,
    }
    client.post("/api/v1/buchas", json={"itens": [{**base, "acabamento": "bruto", "medidas_base": "acabada"}]})
    assert "EM BRUTO" in _texto_pdf_gerado(desenho_id)

    resposta = client.put(
        f"/api/v1/buchas/{desenho_id}",
        json={**base, "acabamento": "blank", "medidas_base": "acabada"},
    )

    assert resposta.status_code == 200, resposta.text
    assert client.get(f"/api/v1/buchas/{desenho_id}").json()["acabamento"] == "blank"
    assert "RETIFICADO" in _texto_pdf_gerado(desenho_id)


def test_apagar_desenho_bucha_remove_a_especificacao() -> None:
    _processar([{"codigo": "BUCHA-D1"}])
    desenho_id = _fila_por_codigo()["BUCHA-D1"]["id"]
    client.post("/api/v1/buchas", json={"itens": [{
        "desenho_id": desenho_id, "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
        "acabamento": "blank", "medidas_base": "acabada",
        "diametro_externo": 20.0, "diametro_interno": 5.0, "comprimento": 51.0,
    }]})
    assert client.get(f"/api/v1/buchas/{desenho_id}").status_code == 200

    assert client.delete(f"/api/v1/desenhos/{desenho_id}").status_code == 204
    assert client.get(f"/api/v1/buchas/{desenho_id}").status_code == 404


def test_cadastrar_bucha_sem_planilha_cria_o_desenho_direto() -> None:
    """Sem planilha do ERP (ERP fora do ar): o item traz codigo_interno +
    rastreabilidade e o backend cria o desenho, igual ao cadastro manual."""
    resposta = client.post(
        "/api/v1/buchas",
        json={"itens": [{
            "codigo_interno": "BUCHA-ADHOC-1",
            "pedido": "80862",
            "item": "1",
            "os": "OS-777",
            "quantidade": 5,
            "cliente": "INDUSTRIAL REX LTDA",
            "entrega": "2026-09-08",
            "descricao_cliente": _LINHA_BUCHA,
            "grade": "G50",
            "acabamento": "bruto",
            "medidas_base": "acabada",
            "diametro_externo": 20.0,
            "diametro_interno": 5.0,
            "comprimento": 51.0,
        }]},
    )

    assert resposta.status_code == 200, resposta.text
    (bucha,) = resposta.json()
    assert bucha["tipo"] == "bucha" and bucha["carimbado"] is True
    assert bucha["cliente"] == "INDUSTRIAL REX LTDA" and bucha["os"] == "OS-777"

    texto = _texto_pdf_gerado(bucha["id"])
    assert "OS-777" in texto and "INDUSTRIAL REX LTDA" in texto


def test_cadastrar_sem_id_nem_codigo_e_recusado() -> None:
    resposta = client.post(
        "/api/v1/buchas",
        json={"itens": [{
            "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
            "acabamento": "bruto", "medidas_base": "acabada",
            "diametro_externo": 20.0, "diametro_interno": 5.0, "comprimento": 51.0,
        }]},
    )
    assert resposta.status_code == 422


def test_vincular_a_fila_e_so_completar_a_os_nao_apaga_cliente_da_planilha() -> None:
    _processar([{"codigo": "BUCHA-OS1", "cliente": "REX DA PLANILHA"}])
    desenho_id = _fila_por_codigo()["BUCHA-OS1"]["id"]

    client.post("/api/v1/buchas", json={"itens": [{
        "desenho_id": desenho_id,
        "os": "OS-999",  # so a OS; cliente/entrega ficam em branco de proposito
        "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
        "acabamento": "bruto", "medidas_base": "acabada",
        "diametro_externo": 20.0, "diametro_interno": 5.0, "comprimento": 51.0,
    }]})

    bucha = _fila_por_codigo()["BUCHA-OS1"]
    assert bucha["os"] == "OS-999"
    assert bucha["cliente"] == "REX DA PLANILHA"  # preservado


def test_interpretar_pedido_devolve_cabecalho_quando_da() -> None:
    pdf = _pdf_pedido([
        "INDUSTRIAL REX LTDA",
        "ORDEM DE COMPRA N. 80.862",
        "08/09/2026",
        "5,00",
        "PC 58200317",
        _LINHA_BUCHA,
    ])
    corpo = client.post(
        "/api/v1/buchas/interpretar-pedido",
        files={"arquivo_pdf": ("oc.pdf", pdf, "application/pdf")},
    ).json()

    assert corpo["pedido"] == "80862"
    assert corpo["cliente"] == "INDUSTRIAL REX LTDA"
    assert corpo["itens"][0]["quantidade"] == 5.0
    assert corpo["itens"][0]["codigo_cliente"] == "58200317"


def test_cadastrar_bucha_recusa_diametro_externo_zero() -> None:
    _processar([{"codigo": "BUCHA-X1"}])
    desenho_id = _fila_por_codigo()["BUCHA-X1"]["id"]

    resposta = client.post("/api/v1/buchas", json={"itens": [{
        "desenho_id": desenho_id, "descricao_cliente": _LINHA_BUCHA, "grade": "G50",
        "acabamento": "bruto", "medidas_base": "acabada",
        "diametro_externo": 0.0, "diametro_interno": 5.0, "comprimento": 51.0,
    }]})

    assert resposta.status_code == 422
