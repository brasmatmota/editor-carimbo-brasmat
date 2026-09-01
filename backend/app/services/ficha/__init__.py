"""
Servicos da Ficha de Producao.

- `descricao_parser`: le o texto do PDF de pedido do cliente e extrai as
  linhas de bucha (diametros + comprimento + grade).
- `ficha_generator`: desenha a ficha em PDF (PyMuPDF) a partir de uma
  `EspecificacaoBucha`.

Nenhum destes fala com o banco - recebem/devolvem dados puros e bytes,
mesma convencao de `services/excel` e `services/pdf`.
"""
