"""Teste basico para garantir que a aplicacao sobe e responde."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_root() -> None:
    response = client.get("/")
    assert response.status_code == 200


def test_erro_inesperado_devolve_detail_legivel() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    @app.get("/_teste_erro")
    def _quebra() -> None:
        raise ValueError("chave invalida")

    resposta = TestClient(app, raise_server_exceptions=False).get("/_teste_erro")

    assert resposta.status_code == 500
    assert resposta.json()["detail"] == "Erro no servidor (ValueError): chave invalida"


def test_erro_do_banco_mostra_so_o_resumo() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    @app.get("/_teste_erro_sql")
    def _quebra() -> None:
        raise RuntimeError("chave duplicada DETAIL: Key (x)=(1) [SQL: INSERT INTO desenhos ...] [parameters: {...}]")

    detalhe = TestClient(app, raise_server_exceptions=False).get("/_teste_erro_sql").json()["detail"]

    assert detalhe == "Erro no servidor (RuntimeError): chave duplicada DETAIL: Key (x)=(1)"
