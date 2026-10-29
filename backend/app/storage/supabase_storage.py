"""
Armazenamento de arquivos (planilhas, PDFs originais e carimbados) via
Supabase Storage.

Unico ponto de contato com o mecanismo de armazenamento - nenhum outro
modulo deve importar o cliente Supabase ou trabalhar com caminhos de
disco local para uploads/gerados. Trocar de provedor de storage no
futuro exige mudar so este arquivo (mesmo raciocinio de app/db/session.py
para o banco).

Adotado porque a hospedagem planejada para o backend (Render, plano
gratuito) nao tem disco persistente - qualquer arquivo salvo localmente
seria perdido a cada reinicio/deploy.
"""
import re
import unicodedata
from datetime import datetime
from functools import lru_cache

from supabase import Client, create_client

from app.core.config import get_settings


@lru_cache
def _cliente() -> Client:
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_key)


def _bucket():
    return _cliente().storage.from_(get_settings().supabase_storage_bucket)


# A API do Supabase Storage devolve no maximo 100 objetos por chamada de
# `list()` (padrao, ordenado por nome) e TRUNCA em silencio - sem
# paginar, arquivos "no fim da lista" somem do matching Excel x PDF e de
# `mais_recente`. Bug real: a partir de ~100 PDFs no bucket, uploads
# novos (nomes G*/H*, alfabeticamente tardios) nunca casavam.
_TAMANHO_PAGINA = 100


def _listar_tudo(prefixo: str) -> list[dict]:
    """Todos os objetos sob o prefixo, paginando ate a ultima pagina vir
    incompleta."""
    todos: list[dict] = []
    deslocamento = 0
    while True:
        pagina = _bucket().list(prefixo, {"limit": _TAMANHO_PAGINA, "offset": deslocamento})
        todos.extend(pagina)
        if len(pagina) < _TAMANHO_PAGINA:
            return todos
        deslocamento += _TAMANHO_PAGINA


# O Supabase Storage recusa chaves com acento ("InvalidKey" -> erro 500 no
# cadastro manual de "...conformação botão.pdf", 2026-10-29). Toda chave
# passa por aqui: quem chama continua usando o nome original (com acento)
# e salvar/ler/existe chegam no mesmo objeto.
_CARACTERES_PROIBIDOS = re.compile(r"[^A-Za-z0-9 !\-_.*'()&$@=;:+,?/]")


def _chave(caminho: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", caminho).encode("ascii", "ignore").decode("ascii")
    return _CARACTERES_PROIBIDOS.sub("_", sem_acento)


def salvar(caminho: str, conteudo: bytes, content_type: str = "application/octet-stream") -> None:
    """Grava (ou sobrescreve) um arquivo no bucket."""
    _bucket().upload(_chave(caminho), conteudo, {"upsert": "true", "content-type": content_type})


def ler(caminho: str) -> bytes:
    return _bucket().download(_chave(caminho))


def existe(caminho: str) -> bool:
    pasta, _, nome = _chave(caminho).rpartition("/")
    return any(arquivo["name"] == nome for arquivo in _listar_tudo(pasta))


def listar(prefixo: str) -> list[str]:
    """Nomes completos (com prefixo) dos arquivos sob essa pasta."""
    arquivos = _listar_tudo(prefixo)
    return [f"{prefixo}/{arquivo['name']}" for arquivo in arquivos if arquivo.get("id")]


def mais_recente(prefixo: str) -> str | None:
    """Caminho completo do arquivo modificado mais recentemente sob essa
    pasta, ou None se vazia - usado para achar "a ultima planilha
    enviada" sem depender de mtime de disco local.
    """
    arquivos = [arquivo for arquivo in _listar_tudo(prefixo) if arquivo.get("id")]
    if not arquivos:
        return None

    def _atualizado_em(arquivo: dict) -> datetime:
        return datetime.fromisoformat(arquivo["updated_at"])

    mais_novo = max(arquivos, key=_atualizado_em)
    return f"{prefixo}/{mais_novo['name']}"
