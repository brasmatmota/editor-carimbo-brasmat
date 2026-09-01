"""Paginacao da listagem de storage.

Bug real (2026-09-01): a partir de ~100 arquivos no bucket, o `list()` do
Supabase devolve so os 100 primeiros (ordem alfabetica) e trunca em
silencio - PDFs de nome alfabeticamente tardio nunca casavam com o Excel
("PDF nao encontrado" mesmo com o arquivo la). `_listar_tudo` pagina ate
esgotar.

conftest.py troca as funcoes publicas de storage por um fake em memoria,
entao aqui testamos `_listar_tudo` direto, com `_bucket` apontando para um
fake que IMITA o teto de 100 do Supabase.
"""
from datetime import datetime

import app.storage.supabase_storage as storage


class BucketFake:
    def __init__(self, objetos: list[dict]) -> None:
        self._objetos = sorted(objetos, key=lambda o: o["name"])

    def list(self, _prefixo, opcoes=None):  # noqa: A003 - espelha supabase-py
        opcoes = opcoes or {}
        limite = min(opcoes.get("limit", 100), 100)
        inicio = opcoes.get("offset", 0)
        return self._objetos[inicio : inicio + limite]


def _objs(nomes: list[str]) -> list[dict]:
    return [{"name": n, "id": f"id-{n}", "updated_at": f"2026-09-01T10:00:{i % 60:02d}"} for i, n in enumerate(nomes)]


def test_listar_tudo_traz_paginas_alem_das_100_primeiras(monkeypatch) -> None:
    nomes = [f"{c}{i:04d}.pdf" for c in "ABCDEFGH" for i in range(30)]  # 240
    monkeypatch.setattr(storage, "_bucket", lambda: BucketFake(_objs(nomes)))

    todos = storage._listar_tudo("uploads/pdfs")

    assert [o["name"] for o in todos] == sorted(nomes)  # todos, na ordem


def test_listar_tudo_para_quando_a_ultima_pagina_vem_incompleta(monkeypatch) -> None:
    monkeypatch.setattr(storage, "_bucket", lambda: BucketFake(_objs(["a.pdf", "b.pdf"])))

    assert len(storage._listar_tudo("uploads/pdfs")) == 2


def test_arquivo_mais_novo_no_fim_da_lista_alfabetica_e_alcancado(monkeypatch) -> None:
    objs = _objs([f"A{i:04d}.xlsx" for i in range(120)])
    objs[-1]["updated_at"] = "2026-09-01T23:59:59"  # alfabeticamente ultimo E o mais novo
    monkeypatch.setattr(storage, "_bucket", lambda: BucketFake(objs))

    arquivos = storage._listar_tudo("uploads/excel")
    mais_novo = max(arquivos, key=lambda a: datetime.fromisoformat(a["updated_at"]))

    assert len(arquivos) == 120
    assert mais_novo["name"] == "A0119.xlsx"
