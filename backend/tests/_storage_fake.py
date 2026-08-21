"""Fake em memoria do app/storage/supabase_storage.py, usado nos testes.

Sem isso, os testes de integracao chamam o Supabase real (mesmo bucket
de producao - nao ha ambiente de storage separado, ver
.claude/skills/safe-prod-debugging) toda vez que um endpoint sob teste
grava/le um PDF ou planilha. `conftest.py` substitui as funcoes do
modulo `app.storage.supabase_storage` por estas antes de cada teste.
"""
from storage3.exceptions import StorageApiError


class StorageFake:
    def __init__(self) -> None:
        self._arquivos: dict[str, bytes] = {}
        self._ordem_insercao: dict[str, int] = {}
        self._proximo = 0

    def salvar(self, caminho: str, conteudo: bytes, content_type: str = "application/octet-stream") -> None:
        self._arquivos[caminho] = conteudo
        self._proximo += 1
        self._ordem_insercao[caminho] = self._proximo

    def ler(self, caminho: str) -> bytes:
        try:
            return self._arquivos[caminho]
        except KeyError:
            raise StorageApiError("Object not found", "not_found", 404) from None

    def existe(self, caminho: str) -> bool:
        return caminho in self._arquivos

    def listar(self, prefixo: str) -> list[str]:
        return [caminho for caminho in self._arquivos if caminho.startswith(f"{prefixo}/")]

    def mais_recente(self, prefixo: str) -> str | None:
        candidatos = self.listar(prefixo)
        if not candidatos:
            return None
        return max(candidatos, key=lambda caminho: self._ordem_insercao[caminho])
