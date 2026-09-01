"""
Dominio da Ficha de Producao (buchas e blanks).

Irmao de `app/stamp/`: assim como o carimbo, a ficha e um dado
estruturado, nao uma imagem. Este pacote define apenas a ESTRUTURA
(o que a ficha contem e quais notas ela gera). Quem desenha a ficha no
PDF e `app/services/ficha/ficha_generator.py`; quem persiste e
`app/models/especificacao_bucha.py`. A ficha carrega so o conteudo de
engenharia (estavel); os dados do pedido (cliente, OS, entrega...) entram
por cima via o carimbo, exatamente como num desenho tecnico.
"""
