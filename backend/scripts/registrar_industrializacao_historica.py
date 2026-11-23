"""
Registra os itens de industrializacao (" I") de todos os relatorios do ERP ja
enviados - antes da conferencia com o pedido do cliente, essas linhas eram
descartadas na leitura, entao pedidos antigos acusariam "faltando" a toa.

- Le os .xlsx guardados no storage (so leitura).
- Grava em itens_industrializacao: so insere; linha que ja existe fica.
- Sem --gravar, so mostra o que faria.

Uso (de dentro de backend/, com as variaveis do banco/storage de destino):
    python scripts/registrar_industrializacao_historica.py --env .env.novo
    python scripts/registrar_industrializacao_historica.py --env .env.novo --gravar
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import dotenv_values

PASTA_BACKEND = Path(__file__).resolve().parent.parent
_VARIAVEIS = ("DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_KEY", "SUPABASE_STORAGE_BUCKET")


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumentos.add_argument("--env", required=True, help="arquivo .env do banco/storage de destino")
    argumentos.add_argument("--gravar", action="store_true", help="grava de verdade (sem isso, so simula)")
    opcoes = argumentos.parse_args()

    # Variaveis antes dos imports do app: get_settings() le o ambiente.
    for chave, valor in dotenv_values(PASTA_BACKEND / opcoes.env).items():
        if chave in _VARIAVEIS and valor:
            os.environ[chave] = valor
    os.environ.setdefault("AUTH_USERNAME", "script")
    os.environ.setdefault("AUTH_JWT_SECRET", "script")
    sys.path.insert(0, str(PASTA_BACKEND))

    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.models.item_industrializacao import ItemIndustrializacao
    from app.services.excel.excel_reader import PlanilhaInvalidaError, ler_planilha
    from app.storage import supabase_storage as storage

    # Se o mesmo item aparece em varios relatorios, fica o primeiro lido -
    # para a conferencia basta saber que ele veio (o script so insere).
    caminhos = sorted(storage.listar(get_settings().uploads_prefix_excel))
    encontrados: dict[tuple, object] = {}
    for caminho in caminhos:
        try:
            registros = ler_planilha(storage.ler(caminho))
        except PlanilhaInvalidaError as erro:
            print(f"  ignorado {caminho}: {erro}")
            continue
        for registro in registros:
            if registro.industrializacao:
                encontrados.setdefault((registro.codigo_interno, registro.pedido, registro.item), registro)

    with SessionLocal() as db:
        existentes = {(i.codigo_interno, i.pedido, i.item) for i in db.query(ItemIndustrializacao).all()}
        novos = [registro for chave, registro in encontrados.items() if chave not in existentes]
        print(f"Relatorios lidos: {len(caminhos)}")
        print(f"Itens de industrializacao encontrados: {len(encontrados)}; ja registrados: {len(encontrados) - len(novos)}")
        print(f"A inserir: {len(novos)}")
        if not opcoes.gravar:
            print("Simulacao - nada foi gravado. Rode com --gravar para gravar.")
            return
        for registro in novos:
            db.add(
                ItemIndustrializacao(
                    codigo_interno=registro.codigo_interno,
                    pedido=registro.pedido,
                    item=registro.item,
                    quantidade=registro.quantidade,
                    cliente=registro.cliente,
                )
            )
        db.commit()
        print(f"Gravado. itens_industrializacao agora tem {db.query(ItemIndustrializacao).count()} linhas.")


if __name__ == "__main__":
    main()
