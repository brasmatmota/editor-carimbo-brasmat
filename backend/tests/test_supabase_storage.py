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

# Capturadas na importacao, antes do conftest trocar pelo fake.
_salvar_real = storage.salvar
_ler_real = storage.ler


class BucketFake:
    def __init__(self, objetos: list[dict]) -> None:
        self._objetos = sorted(objetos, key=lambda o: o["name"])

    def list(self, _prefixo, opcoes=None):  # noqa: A003 - espelha supabase-py
        opcoes = opcoes or {}
        limite = min(opcoes.get("limit", 100), 100)
        inicio = opcoes.get("offset", 0)
        return self._objetos[inicio : inicio + limite]


class BucketGravador:
    """Guarda em memoria, pela chave exata recebida - como o Supabase."""

    def __init__(self) -> None:
        self.objetos: dict[str, bytes] = {}

    def upload(self, chave, conteudo, _opcoes=None):
        self.objetos[chave] = conteudo

    def download(self, chave):
        return self.objetos[chave]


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


# Bug real (2026-10-29): Supabase recusa chave com acento ("InvalidKey") e o
# cadastro manual de "...conformação botão.pdf" dava 500.


def test_chave_remove_acentos_e_mantem_pastas() -> None:
    chave = storage._chave("uploads/pdfs/01.01.03.0017_Matriz conformação botão.pdf")

    assert chave == "uploads/pdfs/01.01.03.0017_Matriz conformacao botao.pdf"


def test_chave_troca_caracteres_que_o_supabase_recusa() -> None:
    assert storage._chave("uploads/pdfs/peça#1 [rev]º.pdf") == "uploads/pdfs/peca_1 _rev_o.pdf"


def test_salvar_e_ler_com_nome_acentuado_chegam_no_mesmo_arquivo(monkeypatch) -> None:
    bucket = BucketGravador()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)

    _salvar_real("uploads/pdfs/conformação.pdf", b"%PDF")

    assert list(bucket.objetos) == ["uploads/pdfs/conformacao.pdf"]
    assert _ler_real("uploads/pdfs/conformação.pdf") == b"%PDF"
