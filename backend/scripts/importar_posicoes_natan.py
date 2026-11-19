"""
Copia as posicoes de carimbo do site antigo (banco do Natan) para a tabela
posicoes_conhecidas deste banco - a ultima posicao CARIMBADA de cada codigo.

- Origem (backend/.env, banco do Natan): so leitura, em transacao read-only.
- Destino (backend/.env.novo por padrao): so insere; codigo que ja existe
  na tabela fica como esta (rodar de novo nao duplica nem sobrescreve).
- Sem --gravar, so mostra o que faria.

Uso (de dentro de backend/):
    python scripts/importar_posicoes_natan.py            # simula
    python scripts/importar_posicoes_natan.py --gravar   # grava
"""
import argparse
from pathlib import Path

import psycopg
from dotenv import dotenv_values

PASTA_BACKEND = Path(__file__).resolve().parent.parent

# A ultima posicao carimbada de cada codigo. Pedido sem data de carimbo vai
# para o fim, para nao passar na frente de um carimbo datado.
_CONSULTA_ORIGEM = """
    select distinct on (d.codigo_interno)
        d.codigo_interno, l.pagina, l.x, l.y, l.largura, l.altura, l.rotacao,
        l.rotacao_desenho, l.alinhamento, l.fundo_branco, l.posicao_rodape, d.carimbado_em
    from layouts l
    join desenhos d on d.id = l.desenho_id
    where d.carimbado
    order by d.codigo_interno, d.carimbado_em desc nulls last, l.atualizado_em desc
"""

_INSERCAO_DESTINO = """
    insert into posicoes_conhecidas (
        codigo_interno, pagina, x, y, largura, altura, rotacao, rotacao_desenho,
        alinhamento, fundo_branco, posicao_rodape, carimbado_em, origem
    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'site-antigo')
    on conflict (codigo_interno) do nothing
"""


def _url(arquivo_env: str) -> str:
    url = dotenv_values(PASTA_BACKEND / arquivo_env).get("DATABASE_URL")
    if not url:
        raise SystemExit(f"DATABASE_URL nao encontrado em {arquivo_env}")
    return url


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumentos.add_argument("--origem", default=".env", help="arquivo .env do banco do Natan (so leitura)")
    argumentos.add_argument("--destino", default=".env.novo", help="arquivo .env do banco que recebe as posicoes")
    argumentos.add_argument("--gravar", action="store_true", help="grava de verdade (sem isso, so simula)")
    opcoes = argumentos.parse_args()

    url_origem, url_destino = _url(opcoes.origem), _url(opcoes.destino)
    if url_origem == url_destino:
        raise SystemExit("Origem e destino sao o mesmo banco - nada a fazer.")

    with psycopg.connect(url_origem, connect_timeout=15) as origem:
        origem.read_only = True
        posicoes = origem.execute(_CONSULTA_ORIGEM).fetchall()

    with psycopg.connect(url_destino, connect_timeout=15) as destino:
        existentes = {linha[0] for linha in destino.execute("select codigo_interno from posicoes_conhecidas")}
        novas = [posicao for posicao in posicoes if posicao[0] not in existentes]
        print(f"Posicoes no site antigo: {len(posicoes)} codigos")
        print(f"Ja existentes no destino (ficam como estao): {len(posicoes) - len(novas)}")
        print(f"A inserir: {len(novas)}")
        if not opcoes.gravar:
            print("Simulacao - nada foi gravado. Rode com --gravar para gravar.")
            return
        with destino.cursor() as cursor:
            cursor.executemany(_INSERCAO_DESTINO, novas)
        destino.commit()
        total = destino.execute("select count(*) from posicoes_conhecidas").fetchone()[0]
        print(f"Gravado. posicoes_conhecidas agora tem {total} codigos.")


if __name__ == "__main__":
    main()
