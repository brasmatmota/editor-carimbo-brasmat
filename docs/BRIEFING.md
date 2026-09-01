# Briefing do Projeto — Editor Inteligente de Carimbos para Desenhos Técnicos

Especificação original do produto, escrita pelo usuário. Este documento
descreve **o quê** e **por quê**; decisões técnicas de como isso foi
traduzido em arquitetura estão em [`ARQUITETURA.md`](ARQUITETURA.md).

## Papel

Você será o desenvolvedor principal (Tech Lead) deste projeto. Sua
responsabilidade não é apenas escrever código — é projetar e desenvolver um
software profissional, escalável, organizado e de fácil manutenção. Não é
apenas um script, é um produto. Decisões devem considerar arquitetura,
experiência do usuário, desempenho e evolução futura. Explique rapidamente
o motivo das decisões importantes. Mantenha o código limpo e modular, sem
duplicação, com boas práticas de engenharia de software.

## Objetivo

Desenvolver uma aplicação web que automatize o preenchimento ("carimbo") de
desenhos técnicos em PDF.

Hoje o processo é manual: o usuário recebe uma planilha Excel exportada do
ERP e diversos PDFs dos desenhos técnicos; imprime os desenhos, faz um
carimbo manual e escreve as informações à mão. O objetivo é eliminar
completamente esse processo.

## Fluxo esperado

1. O usuário acessa o sistema.
2. Faz upload do Excel.
3. Faz upload de vários PDFs.
4. O sistema lê o Excel.
5. Relaciona automaticamente cada linha do Excel ao PDF correspondente.
6. O usuário abre um desenho.
7. O sistema analisa o PDF.
8. Sugere automaticamente a melhor posição para o carimbo através de uma
   caixa verde translúcida.
9. O usuário pode aceitar, mover, redimensionar ou cancelar.
10. Após confirmar, o sistema grava o carimbo.
11. No final, gera todos os PDFs carimbados.

## Filosofia do projeto

A IA **não** escreve no PDF. Ela apenas responde "na minha opinião, esta é
a melhor região para colocar o carimbo". Quem escreve no PDF é o sistema,
sempre depois de validação do usuário.

## Sugestão de posição (visão computacional)

Deve analisar: moldura do desenho, quadro de legenda (title block), áreas
ocupadas, desenhos, cotas e tabelas — depois localizar a maior região livre
disponível, apresentada ao usuário.

Não usar IA generativa para isso. Solução baseada em OpenCV e algoritmos
determinísticos.

## Interface

Interface extremamente limpa.

- **Tela inicial:** upload de Excel, upload de PDFs.
- **Após processamento:** lista dos desenhos encontrados.
- **Ao abrir um desenho:** visualizador de PDF, com uma caixa verde
  translúcida indicando a posição sugerida do carimbo. A caixa deve poder
  mover, redimensionar, manter proporção e exibir alças de edição —
  comportamento semelhante a PowerPoint/Canva.

## O carimbo

Não é uma imagem — é um componente, composto por linhas, textos, campos,
bordas, fonte, margens e espaçamentos, tudo escalável (ao aumentar o
tamanho, tudo aumenta proporcionalmente).

**Campos iniciais:** Código, Pedido, Item, OP, Quantidade, Cliente, Entrega,
Observações. Devem ser fáceis de adicionar no futuro.

## Banco de dados

Inicialmente SQLite. Arquitetura preparada para PostgreSQL no futuro.

## Tecnologia

- **Frontend:** React, TypeScript, Vite
- **Backend:** Python, FastAPI
- **Manipulação de PDF:** PyMuPDF
- **Visualização:** PDF.js
- **Visão computacional:** OpenCV

## Estrutura esperada

```
/editor-carimbo
  /frontend
  /backend
  /docs
  /templates
  /layouts
  /uploads
  /generated
```

## Aprendizado

O sistema deve aprender: quando o usuário mover o carimbo manualmente, o
layout deve ser salvo. No futuro, desenhos semelhantes devem utilizar
automaticamente esse layout. A arquitetura deve estar preparada para isso
desde já.

## Associação Excel x PDF

Automática, por código (ex.: "Código Interno" `FE0G36455` no Excel ↔
`FE0G36455.pdf`). Caso não encontre o arquivo correspondente, informar ao
usuário.

## Geração final

Ao finalizar: gerar PDFs individuais atualizados e um ZIP contendo todos
os PDFs.

## Qualidade esperada

Código de nível profissional, arquitetura modular, componentes
reutilizáveis, código documentado, baixo acoplamento, alta coesão,
separação entre interface, regras de negócio e processamento.

## Ordem de desenvolvimento

Por etapas — nunca tudo de uma vez. Em cada etapa: explicar rapidamente o
que será feito, implementar, validar, só depois avançar.

1. Arquitetura do projeto.
2. Tela inicial.
3. Upload (Excel + PDFs).
4. Visualizador de PDF.
5. Caixa verde editável.
6. IA de sugestão de posição — **somente depois de todo o fluxo básico
   estar funcionando.**

## Roadmap detalhado

Ver [`ARQUITETURA.md`](ARQUITETURA.md#roadmap-de-etapas-conforme-briefing-do-projeto)
para o desdobramento em etapas técnicas e o status atual de cada uma.

## Adendo — buchas e blanks (Etapa 11, 2026-09)

Além das matrizes com desenho técnico, a empresa também vende **buchas de
metal duro** e **blanks** (peças cilíndricas: Ø externo × furo ×
comprimento), que não têm desenho. Para esses, o sistema **gera uma ficha
de produção** no lugar do desenho, a partir do PDF de pedido do cliente
mais os poucos dados que não constam nele (em bruto ou blank; se as
medidas já vêm com sobremetal), e grava o carimbo automaticamente. Regras
e decisões técnicas em [`ARQUITETURA.md`](ARQUITETURA.md), Etapa 11.
