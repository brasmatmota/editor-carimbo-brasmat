"""
Script pontual: copia banco + arquivos de um projeto Supabase (origem,
backend/.env) para outro (destino, backend/.env.novo), preservando os ids -
os arquivos gerados em generated/{id}_{arquivo}.pdf dependem deles.

A origem e so lida, nunca alterada. O destino precisa ter o schema ja
aplicado (alembic) e estar vazio; para refazer a copia (ex.: copia final
antes da troca definitiva), use --substituir, que apaga o destino antes.

Uso: python scripts/copiar_supabase.py [--substituir]
"""
import mimetypes
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import MetaData, create_engine, func, select, text
from supabase import create_client

PASTA_BACKEND = Path(__file__).resolve().parent.parent

# Ordem respeita as chaves estrangeiras: desenhos antes de quem aponta pra ele.
TABELAS = ["desenhos", "layouts", "marcacoes", "recortes", "especificacoes_bucha"]

_TAMANHO_PAGINA = 100


def _config(nome_arquivo: str) -> dict:
    caminho = PASTA_BACKEND / nome_arquivo
    if not caminho.exists():
        sys.exit(f"Arquivo {caminho} nao encontrado.")
    valores = dotenv_values(caminho)
    faltando = [
        chave
        for chave in ("DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_KEY")
        if not valores.get(chave)
    ]
    if faltando:
        sys.exit(f"{nome_arquivo} sem: {', '.join(faltando)}")
    valores.setdefault("SUPABASE_STORAGE_BUCKET", "editor-carimbo")
    return valores


def _copiar_banco(origem_url: str, destino_url: str, substituir: bool) -> None:
    origem = create_engine(origem_url)
    destino = create_engine(destino_url)
    metadata = MetaData()
    metadata.reflect(bind=destino, only=TABELAS)

    with origem.connect() as leitura, destino.begin() as escrita:
        ja_tem = {
            tabela: escrita.execute(select(func.count()).select_from(metadata.tables[tabela])).scalar()
            for tabela in TABELAS
        }
        if any(ja_tem.values()):
            if not substituir:
                sys.exit(f"Destino ja tem dados {ja_tem} - use --substituir para apagar e copiar de novo.")
            escrita.execute(text(f"TRUNCATE {', '.join(TABELAS)} RESTART IDENTITY"))

        for nome in TABELAS:
            tabela = metadata.tables[nome]
            linhas = [dict(linha._mapping) for linha in leitura.execute(select(tabela))]
            if linhas:
                escrita.execute(tabela.insert(), linhas)
            # Sem reajustar a sequence, o proximo INSERT da aplicacao colidiria
            # com os ids copiados.
            escrita.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{nome}', 'id'), "
                    f"(SELECT COALESCE(MAX(id), 1) FROM {nome}))"
                )
            )
            print(f"  {nome}: {len(linhas)} linha(s)")


def _listar_arquivos(bucket, prefixo: str = "") -> list[str]:
    """Caminhos completos de todos os arquivos, descendo nas subpastas
    (objetos sem id sao pastas)."""
    caminhos: list[str] = []
    deslocamento = 0
    while True:
        pagina = bucket.list(prefixo, {"limit": _TAMANHO_PAGINA, "offset": deslocamento})
        for objeto in pagina:
            caminho = f"{prefixo}/{objeto['name']}" if prefixo else objeto["name"]
            if objeto.get("id"):
                caminhos.append(caminho)
            else:
                caminhos.extend(_listar_arquivos(bucket, caminho))
        if len(pagina) < _TAMANHO_PAGINA:
            return caminhos
        deslocamento += _TAMANHO_PAGINA


def _copiar_arquivos(origem_cfg: dict, destino_cfg: dict) -> None:
    origem = create_client(origem_cfg["SUPABASE_URL"], origem_cfg["SUPABASE_SERVICE_KEY"]).storage.from_(
        origem_cfg["SUPABASE_STORAGE_BUCKET"]
    )
    destino = create_client(destino_cfg["SUPABASE_URL"], destino_cfg["SUPABASE_SERVICE_KEY"]).storage.from_(
        destino_cfg["SUPABASE_STORAGE_BUCKET"]
    )
    caminhos = [c for c in _listar_arquivos(origem) if not c.endswith(".emptyFolderPlaceholder")]
    for numero, caminho in enumerate(caminhos, start=1):
        tipo = mimetypes.guess_type(caminho)[0] or "application/octet-stream"
        destino.upload(caminho, origem.download(caminho), {"upsert": "true", "content-type": tipo})
        if numero % 25 == 0:
            print(f"  {numero}/{len(caminhos)} arquivos...")
    print(f"  {len(caminhos)} arquivo(s) copiado(s)")


def main() -> None:
    substituir = "--substituir" in sys.argv
    origem = _config(".env")
    destino = _config(".env.novo")
    if origem["DATABASE_URL"] == destino["DATABASE_URL"] or origem["SUPABASE_URL"] == destino["SUPABASE_URL"]:
        sys.exit("Origem e destino sao o mesmo projeto - confira o .env.novo.")

    print(f"Origem:  {origem['SUPABASE_URL']}")
    print(f"Destino: {destino['SUPABASE_URL']}")
    print("Banco:")
    _copiar_banco(origem["DATABASE_URL"], destino["DATABASE_URL"], substituir)
    print("Arquivos:")
    _copiar_arquivos(origem, destino)
    print("Pronto.")


if __name__ == "__main__":
    main()
