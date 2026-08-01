"""
Script pontual (rodar uma unica vez): copia os dados do SQLite local
para o Postgres configurado em DATABASE_URL, preservando os ids -
necessario para manter as referencias de Layout.desenho_id e dos
arquivos ja gerados em generated/{id}_{arquivo}.pdf validas.

Uso: python scripts/migrar_sqlite_para_postgres.py
"""
import sqlite3
from pathlib import Path

from sqlalchemy import text

from app.db.session import engine

CAMINHO_SQLITE = Path(__file__).resolve().parent.parent / "editor_carimbo.db"

TABELAS = ["desenhos", "layouts"]

# SQLite guarda booleano como 0/1 (inteiro); Postgres exige um booleano de
# verdade - sem essa conversao, o INSERT falha com "is of type boolean
# but expression is of type integer".
COLUNAS_BOOLEANAS = {"encontrado", "carimbado", "impresso"}


def main() -> None:
    origem = sqlite3.connect(CAMINHO_SQLITE)
    origem.row_factory = sqlite3.Row

    with engine.begin() as destino:
        for tabela in TABELAS:
            linhas = origem.execute(f"SELECT * FROM {tabela}").fetchall()
            if not linhas:
                print(f"{tabela}: nada para copiar")
                continue

            colunas = linhas[0].keys()
            colunas_sql = ", ".join(colunas)
            marcadores = ", ".join(f":{coluna}" for coluna in colunas)
            for linha in linhas:
                valores = dict(linha)
                for coluna in COLUNAS_BOOLEANAS & set(valores):
                    valores[coluna] = bool(valores[coluna])
                destino.execute(
                    text(f"INSERT INTO {tabela} ({colunas_sql}) VALUES ({marcadores})"),
                    valores,
                )
            # Reajusta a sequence do id - sem isso, o proximo INSERT sem id
            # explicito (feito pela aplicacao) colidiria com os ids que
            # acabamos de inserir manualmente.
            destino.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{tabela}', 'id'), "
                    f"(SELECT COALESCE(MAX(id), 1) FROM {tabela}))"
                )
            )
            print(f"{tabela}: {len(linhas)} linha(s) copiada(s)")

    origem.close()


if __name__ == "__main__":
    main()
