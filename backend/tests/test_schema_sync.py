"""Testes da sincronizacao leve de colunas (app/db/schema_sync.py)."""
from sqlalchemy import create_engine, inspect, text

from app.db.schema_sync import sincronizar_colunas_faltantes


def test_adiciona_coluna_faltante_em_tabela_existente() -> None:
    engine = create_engine("sqlite:///:memory:")

    # Simula uma tabela "desenhos" criada por uma versao anterior do
    # model, sem a coluna "carimbado" que existe no model atual.
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "CREATE TABLE desenhos ("
                "id INTEGER PRIMARY KEY, "
                "codigo_interno VARCHAR, "
                "pedido VARCHAR, "
                "item VARCHAR, "
                "op VARCHAR, "
                "quantidade FLOAT, "
                "cliente VARCHAR, "
                "entrega VARCHAR, "
                "nome_arquivo_pdf VARCHAR, "
                "encontrado BOOLEAN, "
                "criado_em DATETIME"
                ")"
            )
        )

    with engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO desenhos (codigo_interno, encontrado) VALUES ('FE0G36455', 1)"
            )
        )

    sincronizar_colunas_faltantes(engine)

    colunas = {coluna["name"] for coluna in inspect(engine).get_columns("desenhos")}
    assert "carimbado" in colunas

    with engine.connect() as conexao:
        valor = conexao.execute(
            text("SELECT carimbado FROM desenhos WHERE codigo_interno = 'FE0G36455'")
        ).scalar_one()
    assert valor == 0  # backfill do default (False), nao NULL


def test_corrige_coluna_ja_adicionada_sem_backfill_anteriormente() -> None:
    """Regressao: uma tentativa anterior pode ter feito ADD COLUMN sem
    preencher o default nas linhas existentes - a sincronizacao deve
    corrigir isso tambem, nao so no momento em que adiciona a coluna.
    """
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "CREATE TABLE desenhos ("
                "id INTEGER PRIMARY KEY, "
                "codigo_interno VARCHAR, "
                "pedido VARCHAR, "
                "item VARCHAR, "
                "op VARCHAR, "
                "quantidade FLOAT, "
                "cliente VARCHAR, "
                "entrega VARCHAR, "
                "nome_arquivo_pdf VARCHAR, "
                "encontrado BOOLEAN, "
                "carimbado BOOLEAN, "  # coluna ja existe, mas com NULL
                "criado_em DATETIME"
                ")"
            )
        )
        conexao.execute(
            text("INSERT INTO desenhos (codigo_interno, encontrado) VALUES ('FE0G36455', 1)")
        )

    sincronizar_colunas_faltantes(engine)

    with engine.connect() as conexao:
        valor = conexao.execute(
            text("SELECT carimbado FROM desenhos WHERE codigo_interno = 'FE0G36455'")
        ).scalar_one()
    assert valor == 0


def test_nao_falha_quando_ja_esta_sincronizado() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conexao:
        conexao.execute(
            text("CREATE TABLE layouts (id INTEGER PRIMARY KEY, desenho_id INTEGER)")
        )

    sincronizar_colunas_faltantes(engine)
    sincronizar_colunas_faltantes(engine)  # rodar de novo nao deve dar erro

    colunas = {coluna["name"] for coluna in inspect(engine).get_columns("layouts")}
    assert "pagina" in colunas
