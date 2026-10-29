---
name: melhorias-com-referencia-erp
description: >-
  Planeje ou implemente evoluções do editor-carimbo usando benchmarks atuais
  de ERPs e sistemas de chão de fábrica (SAP, TOTVS Protheus, Sankhya, Senior,
  Odoo, Omie, Bling, Nomus, Katana, MRPeasy, Fulcrum, Tulip) pesquisados na
  web, não de memória, com viés de automação, redução de passos manuais e
  velocidade. Use SEMPRE que o Vinicius pedir uma funcionalidade nova, uma
  melhoria, uma ideia, "o que dá pra melhorar aqui", opinião sobre uma mudança
  de fluxo ou de tela, relatar uma fricção de uso ("é chato", "demora", "faço
  isso um por um"), ou perguntar como algo "deveria" funcionar — mesmo que não
  cite ERP nenhum. Use também antes de responder "não dá" ou "não vale a pena"
  a um pedido dele: cheque primeiro como o mercado resolve.
---

# Melhorias orientadas por ERPs de manufatura

Use esta skill quando o pedido envolver uma funcionalidade, fluxo, tela ou automação que aproxime o Editor de Carimbos de um ERP/MES de produção. O objetivo é reduzir trabalho manual e tempo de processamento, sem transformar o produto em um ERP genérico nem contrariar o escopo e as decisões registradas em `CLAUDE.md`, `docs/BRIEFING.md` e `docs/ARQUITETURA.md`.

## Antes de decidir

1. Leia a documentação do projeto relevante e inspecione o código que será afetado. Trate esse contexto como a fonte de verdade do produto.
2. Para padrões de ERP, integrações, requisitos fiscais/regulatórios ou capacidades que possam ter mudado, pesquise na web antes de recomendar. Priorize documentação oficial e atual dos fabricantes; consulte no mínimo duas fontes independentes quando a decisão for importante. Use `references/benchmarks-erp.md` como ponto de partida, não como prova de atualidade.
3. Diferencie claramente: fato confirmado por fonte, inferência para este projeto e ideia opcional. Inclua links curtos para as fontes que embasarem recomendações relevantes.

## Critérios de produto

Avalie cada proposta nesta ordem:

1. **Ganho operacional mensurável:** elimina digitação, cliques, conferências ou espera? Defina um indicador simples (por exemplo: taxa de associação automática, tempo por pedido, itens pendentes ou retrabalho).
2. **Confiabilidade e rastreabilidade:** preserve o arquivo original, registre origem/estado/usuário/data de alterações relevantes e deixe exceções explícitas em vez de escondê-las.
3. **Fluxo por exceção:** automatize o caminho previsível e direcione somente itens ambíguos, inválidos ou com falha para revisão humana. Nunca automatize silenciosamente uma decisão irreversível ou de baixa confiança.
4. **Aderência ao domínio:** priorize pedidos, itens, OP, desenho técnico, ficha de bucha/blank, impressão e expedição — não copie módulos financeiros, CRM ou estoque sem uma necessidade comprovada.
5. **Custo de complexidade:** prefira o menor incremento que gera valor agora e que continue compatível com a arquitetura. Evite criar um motor genérico antes de existir mais de um caso real.

## Padrões que vale buscar nos melhores ERPs

- **Status explícitos e transições válidas:** filas claras, contagens por estado, responsáveis e motivo de bloqueio. Nunca permita que a interface mostre "concluído" sem evidência da operação.
- **Documento mestre e rastreabilidade:** dados do Excel/ERP, PDF original, ficha gerada e PDF final devem manter vínculos entre si. Não duplique dados se puder referenciá-los.
- **Automação configurável e reversível:** sugestões, pré-preenchimento, associação e agrupamento devem mostrar o que será feito, permitir correção e registrar a regra aplicada.
- **Qualidade no ponto do fluxo:** validações devem ocorrer perto da ação que pode falhar (ex.: dados obrigatórios antes de gravar/imprimir), não em uma etapa final opaca.
- **Operação de chão de fábrica:** telas rápidas, poucas decisões por vez, filtros por prioridade/data/cor e feedback imediato. Projete para uso repetitivo, não para uma demonstração.
- **Integrações robustas:** contratos versionados, idempotência, validação de schema, tratamento de itens ausentes e observabilidade. O sistema deve poder reprocessar importações sem duplicar resultados.

## Ideias proativas, mas disciplinadas

Quando encontrar uma oportunidade real, proponha no máximo três ideias adicionais, cada uma contendo: problema observado, benefício, escopo mínimo, risco/limite e prioridade sugerida. Priorize ideias como fila de exceções, regras de associação reutilizáveis, pré-validação de importação, reprocessamento seguro, atalhos de operação e indicadores de gargalo.

Não implemente uma ideia extra sem autorização. Não apresente uma lista genérica de recursos de ERP.

## Como responder e executar

Para pedidos de análise ou planejamento, entregue uma recomendação direta: solução recomendada, motivo, impacto no fluxo, alternativa descartada e uma próxima ação objetiva. Para pedidos de implementação, declare brevemente os arquivos/contratos afetados, faça apenas o escopo autorizado e valide o fluxo real correspondente.

Mantenha a resposta curta por padrão. Dê detalhes de arquitetura e comparação somente quando eles mudarem a decisão. Se não houver acesso à web, declare que o benchmark não foi verificado nesta sessão em vez de inventar referências.

## Limites invioláveis deste projeto

- A sugestão de visão computacional apenas sugere a região; nunca grava PDF. A gravação é feita por `services/pdf` após a confirmação prevista no fluxo.
- PDFs originais e artefatos de produção não devem ser sobrescritos de forma destrutiva.
- Alterações de schema passam por models, migrations Alembic e validação; não crie ou altere tabelas em runtime.
- Serviços de Excel, matching, PDF e produção manipulam bytes; somente a camada de storage conhece o provedor/armazenamento físico.
- Dados de cliente, pedido, OP e documentos exigem acesso mínimo necessário. Não envie amostras reais a serviços externos sem autorização explícita.

## Referência de benchmark

Leia [benchmarks-erp.md](references/benchmarks-erp.md) ao comparar um fluxo de produção, qualidade, rastreabilidade, planejamento ou integração.
