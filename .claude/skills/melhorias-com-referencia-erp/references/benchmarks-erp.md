# Catálogo de referência — ERPs e sistemas de chão de fábrica

Use este arquivo como ponto de partida da pesquisa. Ele diz **quais sistemas
olhar** e **o que cada um faz bem** para os problemas que o editor-carimbo
toca. Sempre confirme com `WebSearch`/`WebFetch` — módulos, telas e nomes
mudam; aqui está o mapa, não a verdade congelada.

## Índice

1. Sistemas de referência (o que cada um resolve bem)
2. Padrões por problema do editor-carimbo
3. Buscas sugeridas por tema
4. Vocabulário: como o mercado chama o que o Vinicius chama

---

## 1. Sistemas de referência

### Brasileiros (vocabulário e regras batem com a realidade do Vinicius)

| Sistema | Forte em | Por que olhar |
|---|---|---|
| **TOTVS Protheus** | PCP, ordem de produção, apontamento, chão de fábrica, impressão de OP em lote | É o ERP dominante em metalúrgica/usinagem no Brasil. O fluxo "OP → roteiro → apontamento → expedição" dele é a referência de vocabulário. |
| **Sankhya** | Rastreabilidade de OS, MRP, workflow configurável, painel de produção | Bom em "cada etapa da OS gera um evento rastreável" e em telas de acompanhamento em tempo real. |
| **Senior (Sapiens/Gestão)** | Manufatura discreta, roteiro, controle de qualidade | Referência de roteiro de fabricação e de ponto de controle por operação. |
| **Nomus ERP Indústria** | PCP para pequena/média indústria, ordem de produção, chão de fábrica simples | Escala parecida com a do Vinicius. Blog deles tem material didático sobre PCP e apontamento. |
| **Omie** | Ordem de produção enxuta, integração com pedido de venda, expedição | Bom exemplo de "ERP leve" — fluxo mínimo viável sem sobrecarga. |
| **Bling / Tiny** | Etiquetas, impressão em lote, expedição, separação de pedidos | Referência de **impressão em lote e separação** (picking) — muito relevante para a fila de impressão colorida do editor-carimbo. |

### Internacionais (referência de manufatura, apontamento e visualização)

| Sistema | Forte em | Por que olhar |
|---|---|---|
| **Odoo Manufacturing (MRP)** | Work orders, roteiro, batch transfers, "work center kanban", relatórios imprimíveis | Open source — dá pra ver a modelagem de dados real. Ótimo em "ordem de trabalho por centro de trabalho" e impressão de ordens em lote. |
| **Katana MRP** | Fila de produção visual (kanban), priorização por data de entrega, "make-to-order" | A tela de fila de produção deles é a referência de UX para "o que produzir agora, nesta ordem". |
| **MRPeasy** | PCP para pequena indústria, roteiro, agendamento, código de barras no apontamento | Escala do Vinicius. Bom em scheduling automático por prazo. |
| **Fulcrum** | MES moderno, redução de papel no chão de fábrica, digitalização de ordem | Referência de "eliminar o papel" — exatamente a missão do editor-carimbo. |
| **Tulip** | Apps de chão de fábrica, work instructions visuais, sem papel | Referência de instruções de trabalho visuais e de guiar o operador passo a passo. |
| **SAP (Business One / S/4HANA PP)** | Padrão-ouro de PCP, lote, rastreabilidade, mensagens de status | Pesado demais pra copiar, mas é o dicionário canônico de conceitos (batch, routing, work center, production order status). |

---

## 2. Padrões por problema do editor-carimbo

### Fila de impressão / agrupamento por cor (PCP)

O editor-carimbo já agrupa desenhos carimbados por cor de papel e joga numa
fila "Aguardando impressão" → "Impressos".

Padrões do mercado que valem importar:
- **Separação (picking) em onda / batch**: Bling e Tiny agrupam pedidos numa
  "onda de separação" e imprimem tudo de uma vez, com um documento-resumo na
  frente. Equivalente aqui: um índice/capa por lote de cor antes dos PDFs.
- **Priorização automática por data de entrega**: Katana e MRPeasy ordenam a
  fila sozinhos por prazo. O editor-carimbo tem a data (−7 dias) — a fila
  poderia já vir ordenada e sinalizar atrasado/hoje/esta semana.
- **Status como máquina de estados explícita**: SAP/Protheus nunca deixam o
  usuário adivinhar o próximo passo. Cada item tem um único "próximo botão".
- **Reimpressão rastreada**: ERPs registram quantas vezes uma OP foi
  impressa e quando. Útil se um desenho volta pra correção.

### Rastreabilidade (OS, pedido, cliente, item)

- O mercado trata isso como **eventos imutáveis** ligados à OS, não como
  campos que se sobrescrevem. O editor-carimbo já não apaga nada em
  `/processar` — o próximo passo natural é um histórico por desenho ("quando
  foi carimbado, por qual layout, quando impresso, reimpresso").
- **Chave composta**: o editor-carimbo usa (codigo_interno, pedido). Protheus
  e Sankhya usam OP + item + revisão. Se aparecer revisão de desenho como
  problema, essa é a referência.

### Roteiro de fabricação / ficha de produção (buchas e blanks)

A Etapa 11 gera uma ficha de produção para peças cilíndricas sem desenho.

- **Odoo/MRPeasy "routing"**: sequência de operações (tornear, retificar,
  furar) com tempo padrão por operação. A ficha da bucha poderia evoluir de
  "desenho esquemático cotado" para "esquema + roteiro de operações".
- **Work instructions visuais (Tulip/Fulcrum)**: a ficha como documento que
  guia o operador, não só cota a peça.
- **Sobremetal / stock allowance**: nenhum ERP sério calcula sobremetal e
  mostra pro cliente — é parâmetro de processo interno. O editor-carimbo já
  faz certo (mostra cota final + nota de acabamento). Não regredir nisso.

### Entrada de dados / redução de redigitação

- **OCR / leitura de documento do fornecedor**: NetSuite, SAP Ariba e vários
  ERPs BR leem PDF/XML de pedido e pré-preenchem. O editor-carimbo já
  parseia a descrição da bucha no PDF — o padrão do mercado é expandir isso
  (mais formatos, confiança por campo, o usuário só confirma).
- **Importação incremental**: o Vinicius sobe planilhas pequenas do dia. ERPs
  chamam isso de "carga incremental" e sempre fazem upsert, nunca replace —
  já corrigido aqui, manter como princípio.
- **Defaults aprendidos**: a posição do carimbo por peça semelhante já é
  reaproveitada. Katana reaproveita BOM/roteiro da última vez que a peça foi
  feita. Procurar o próximo campo que pode ser "lembrado".

### Geração e distribuição em lote (ZIP, e-mail, impressão)

- **Documento-capa / manifesto**: ERPs de expedição sempre põem uma folha de
  rosto no lote (o que tem dentro, quantos, para quem). O ZIP do
  editor-carimbo poderia trazer um índice.
- **Fila de impressão de rede**: sistemas de chão de fábrica mandam direto
  pra impressora certa por tipo de documento. Longo prazo, mas é a direção.

### Visualização / agir na própria tela

- Katana/Odoo: toda linha de uma lista tem ação inline (mudar prioridade,
  marcar pronto, imprimir) sem abrir a peça. Regra de UX: **se a tela mostra,
  a tela deixa agir**.

---

## 3. Buscas sugeridas por tema

Rode 2–4 destas, ajustando ao pedido real. Não faça uma busca genérica só.

- Impressão em lote: `"batch print" work order manufacturing ERP`,
  `TOTVS Protheus impressão ordem de produção lote`,
  `Bling impressão etiquetas em lote separação`
- Fila / priorização: `Katana production planning queue priority delivery date`,
  `MRPeasy production scheduling by due date`,
  `Odoo manufacturing work order kanban`
- Rastreabilidade: `Sankhya rastreabilidade ordem de serviço`,
  `production order status workflow SAP PP`,
  `manufacturing traceability event log best practice`
- Roteiro / ficha: `Odoo routing operations work center`,
  `Tulip digital work instructions shop floor`,
  `MRPeasy routing manufacturing operations`
- Entrada de dados: `ERP read supplier PDF purchase order OCR autofill`,
  `incremental import upsert ERP best practice`
- Redução de papel: `Fulcrum paperless shop floor MES`,
  `digitize production traveler manufacturing`

---

## 4. Vocabulário — o Vinicius × o mercado

| Vinicius diz | Mercado diz | Sistemas onde ver |
|---|---|---|
| desenho / matriz | drawing / tool / part | todos |
| carimbo | title block stamp / traveler header | Fulcrum, SAP |
| OS / Nº Serviço | production order / work order / OP | Protheus, Odoo, SAP |
| pedido | sales order | todos |
| fila "aguardando impressão" | print queue / release-to-shop | Protheus, Katana |
| cor do papel (PCP) | routing tag / priority color | (regra própria do chão dele — sem equivalente direto) |
| ficha de produção (bucha) | production traveler / routing sheet / job sheet | Odoo, MRPeasy, Fulcrum |
| peça semelhante (mesmo código) | revision / part master reuse | SAP, Sankhya |
| sobremetal | stock allowance / machining allowance | MRPeasy, SAP |
| cadastro manual de 1 item | quick create / ad-hoc order | Omie, Katana |

Usar o termo do mercado na pesquisa e o termo do Vinicius na resposta.
