"""
Sincronizacao leve de schema para SQLite em desenvolvimento.

`Base.metadata.create_all()` so cria tabelas que ainda nao existem - se
um model ganha uma coluna nova, uma tabela ja existente no banco fica
desatualizada e a aplicacao quebra em runtime ("no such column"). Esta
funcao cobre esse caso especifico (adicionar coluna faltante), que e o
mais comum enquanto o schema ainda muda a cada etapa do projeto.

Isto NAO substitui uma ferramenta de migracao real. No dia em que o
projeto precisar de algo mais que "adicionar coluna" (renomear, mudar
tipo, transformar dados) ou tiver dados de producao reais, trocar por
Alembic deixa de ser opcional.
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.db.base import Base


def sincronizar_colunas_faltantes(engine: Engine) -> None:
    inspetor = inspect(engine)
    tabelas_existentes = set(inspetor.get_table_names())

    with engine.begin() as conexao:
        for tabela in Base.metadata.sorted_tables:
            if tabela.name not in tabelas_existentes:
                continue  # tabela nova - create_all ja cuidou dela

            colunas_existentes = {coluna["name"] for coluna in inspetor.get_columns(tabela.name)}
            for coluna in tabela.columns:
                if coluna.name not in colunas_existentes:
                    tipo_sql = coluna.type.compile(engine.dialect)
                    conexao.execute(
                        text(f'ALTER TABLE "{tabela.name}" ADD COLUMN "{coluna.name}" {tipo_sql}')
                    )

                # ALTER TABLE ADD COLUMN deixa as linhas existentes com NULL
                # nessa coluna - o default do SQLAlchemy so vale para
                # INSERTs novos. Roda sempre (nao so quando acabou de
                # adicionar a coluna) para tambem corrigir bancos que já
                # ficaram com a coluna adicionada sem backfill antes desta
                # checagem existir.
                if not coluna.nullable and coluna.default is not None and coluna.default.is_scalar:
                    conexao.execute(
                        text(
                            f'UPDATE "{tabela.name}" SET "{coluna.name}" = :valor '
                            f'WHERE "{coluna.name}" IS NULL'
                        ),
                        {"valor": coluna.default.arg},
                    )
