# Arquitetura — Editor Inteligente de Carimbos

Especificação de produto (o quê/por quê) em [`BRIEFING.md`](BRIEFING.md).
Este documento cobre apenas decisões técnicas (como).

## Visão geral

```
editor-carimbo/
├── backend/          # FastAPI + SQLAlchemy + PyMuPDF + OpenCV
├── frontend/         # React + TypeScript + Vite
├── docs/             # Documentação técnica
├── templates/        # Templates de carimbo salvos (JSON)
├── uploads/          # Excel e PDFs enviados pelo usuário (runtime)
└── generated/        # PDFs carimbados e ZIP finais (runtime)
```

## Backend (`backend/app`)

| Camada | Responsabilidade |
|---|---|
| `main.py` | Monta o app FastAPI, CORS, registra rotas. Sem lógica de negócio. |
| `core/config.py` | Única fonte de configuração (env vars). |
| `api/v1/` | Rotas HTTP, versionadas. Cada recurso = um router próprio. |
| `db/` | Engine e sessão SQLAlchemy. Único ponto de contato com o banco. |
| `storage/` | Cliente Supabase Storage. Único ponto de contato com armazenamento de arquivos. |
| `models/` | Entidades persistidas (SQLAlchemy). |
| `schemas/` | Contratos de entrada/saída da API (Pydantic). |
| `stamp/` | **Domínio do carimbo**: estrutura de campos, template, escalonamento. |
| `ficha/` | **Domínio da ficha de produção** (buchas/blanks, Etapa 11): enums, dimensões, notas. Sem `fitz`, sem ORM. Irmão de `stamp/`. |
| `services/excel/` | Leitura e validação da planilha Excel (recebe/retorna bytes). |
| `services/matching/` | Associação automática Excel ↔ PDF (por nome de arquivo, não path). |
| `services/pdf/` | Leitura (texto/preview) e escrita (gravação do carimbo e das marcações) em PDFs (bytes in/out). |
| `services/ficha/` | Parser da descrição de bucha no PDF do pedido + geração da ficha em PDF (PyMuPDF). Bytes/dados in/out. |
| `services/vision/` | Sugestão de posição via OpenCV — nunca escreve no PDF. |

**Por que essa separação:** cada camada tem um único motivo para mudar.
Trocar o banco não afeta `services/`. Trocar o algoritmo de visão
computacional não afeta `pdf/`. Isso é baixo acoplamento e alta coesão
na prática, não só em teoria.

## Frontend (`frontend/src`)

| Pasta | Responsabilidade |
|---|---|
| `pages/` | Telas completas (Home, futuramente Lista de Desenhos, Editor). |
| `components/` | Componentes reutilizáveis entre telas. |
| `services/api/` | Cliente HTTP centralizado — nenhum componente usa `fetch` direto. |
| `hooks/` | Lógica de estado reutilizável (ex: `useCarimboPosicao` numa etapa futura). |
| `types/` | Tipos espelhando os schemas do backend. |

## Decisões técnicas chave

1. **PostgreSQL (Supabase) via SQLAlchemy** (migrado de SQLite em
   2026-08-01): toda a persistência passa por `db/session.py`, então
   trocar de banco no futuro exige so trocar `DATABASE_URL`. Schema
   gerenciado por **Alembic** (`backend/alembic/`) - nunca criado/alterado
   pela aplicacao em runtime. Apos qualquer mudanca nos models, rode:
   ```bash
   cd backend
   alembic revision --autogenerate -m "descricao da mudanca"
   alembic upgrade head
   ```
2. **IA não escreve no PDF**: `services/vision` retorna apenas uma
   `RegiaoSugerida` (coordenadas). Quem grava é sempre `services/pdf`,
   após validação do usuário. Isso é um requisito de produto, refletido
   na arquitetura para que seja impossível violar por acidente.
3. **Carimbo é dado, não imagem**: `stamp/schema.py` define campos com
   coordenadas relativas (0.0–1.0), garantindo escalonamento proporcional
   quando o usuário redimensiona a caixa na interface.
4. **API versionada desde o início** (`/api/v1`): evita quebra de
   contrato quando novas features forem adicionadas.
5. **Arquivos no Supabase Storage, não em disco local** (migrado em
   2026-08-01): a hospedagem planejada do backend (Render, plano
   gratuito) não tem disco persistente - qualquer arquivo em disco seria
   perdido a cada reinicio/deploy. `services/excel`, `services/matching`,
   `services/pdf` e `services/producao/agrupamento` por isso trabalham
   com bytes (nunca `Path`/disco) - só `app/storage/supabase_storage.py`
   sabe onde os arquivos realmente moram. Trocar de provedor de storage
   no futuro exige mudar so esse arquivo.
6. **Marcações (grifo/rabisco) são dado vetorial, não pixel gravado**
   (adicionado em 2026-08-03): `models/marcacao.py` guarda pontos
   relativos (0.0-1.0) + tipo + espessura por marcação - um-para-muitos
   por desenho, ao contrário do `Layout` (um por desenho). Isso é o que
   permite editar/apagar uma marcação depois de criada, em vez de já
   nascer "queimada" no PDF. Cada marcação é salva na API assim que o
   traço é concluído (sem botão de salvar intermediário); o PDF final só
   é regravado quando o usuário aciona `POST /gravar-marcacoes`, ação
   **separada** de `POST /gravar` (o carimbo) - ambas regeneram o PDF de
   saída a partir do original, aplicando carimbo (se já gravado) e
   marcações (se existirem) juntos, então uma nunca apaga o resultado da
   outra. Espessura é guardada em pontos PDF (unidade física, não escala
   com o tamanho da página, ao contrário de x/y/largura/altura) - o
   frontend converte de pixels de tela pra pontos só na hora de
   salvar/exibir (`ViewerPage.tsx`), usando a escala de renderização do
   PDF.js como fator de conversão.
7. **Sugestão de posição não distingue tipo de conteúdo, só "tem tinta"
   ou "não tem"** (Etapa 8, adicionado em 2026-08-07): `services/vision`
   classifica cada pixel da página (renderizada em baixa resolução) como
   ocupado ou livre e busca o maior retângulo 100% livre via o algoritmo
   clássico do maior retângulo numa matriz binária - deliberadamente não
   tenta reconhecer "isso é uma cota" vs "isso é uma tabela", porque
   classificar conteúdo é frágil e desnecessário pro problema real.
   Prioridade invertida em relação à ordem do briefing: antes de rodar a
   visão computacional, o endpoint (`GET /sugestao-posicao`) procura se
   outro desenho com o mesmo `codigo_interno` já tem um layout salvo
   manualmente e reaproveita esse ajuste - só cai pra visão se não achar
   nenhum (ver Etapa 9 no roadmap). A sugestão só preenche o ponto de
   partida da caixa editável a primeira vez que o desenho é aberto
   (nunca sobrescreve um ajuste já salvo) - o usuário sempre pode
   mover/redimensionar ou ignorar, igual qualquer posição manual.

## Como rodar localmente

```bash
# Backend
cd backend
pip install -e . --break-system-packages   # ou: pip install -e .
# DATABASE_URL (Postgres/Supabase) e as demais variaveis ficam em .env,
# nunca commitado - ver .env.example.
alembic upgrade head   # so na primeira vez, ou apos schema novo
uvicorn app.main:app --reload

# Frontend (em outro terminal)
cd frontend
npm install
npm run dev
```

Backend em `http://localhost:8000` (docs em `/docs`).
Frontend em `http://localhost:5173`.

## Roadmap de etapas (conforme briefing do projeto)

- [x] **Etapa 1 — Arquitetura** (este documento)
- [x] Etapa 2 — Tela inicial (upload Excel + PDFs)
- [x] Etapa 3 — Persistência (model Desenho + matching real; `Layout` fica para a Etapa 5, quando a caixa editável existir)
- [x] Etapa 4 — Visualizador de PDF (PDF.js)
- [x] Etapa 5 — Caixa verde editável (mover/redimensionar) + model Layout
- [x] Etapa 6 — Gravação do carimbo (PyMuPDF)
- [x] Etapa 7 — Geração final: ZIP, impressão agrupada e envio por e-mail
  por cor (PCP), fila "aguardando impressão"/"impressos" com conclusão
  explícita (`services/producao/agrupamento.py`, `.../email_sender.py`,
  `.../cor_impressao.py`) - checkbox estava desatualizado, a etapa já
  estava pronta e em uso antes desta sessão
- [x] Etapa 8 — IA de sugestão de posição: `services/vision/stamp_position_suggester.py`
  acha a maior área 100% livre de tinta na página (algoritmo do maior
  retângulo numa matriz binária, via OpenCV + histograma) - só sugere,
  nunca escreve no PDF (decisão técnica 2). Incorpora também parte da
  Etapa 9: antes de rodar a visão, checa se outro desenho com o mesmo
  `codigo_interno` já tem um layout salvo manualmente e reaproveita esse
  ajuste primeiro - só cai pra visão computacional se não achar nenhum.
  Endpoint `GET /desenhos/{id}/sugestao-posicao`, chamado pelo frontend
  só quando o desenho ainda não tem layout salvo (nunca sobrescreve um
  ajuste existente).
- [x] Etapa 9 — Aprendizado de layout por desenho semelhante: a parte de
  "reaproveitar ajuste manual de um desenho igual" foi implementada
  junto da Etapa 8 (ver acima) - "semelhante" aqui significa mesmo
  `codigo_interno` (mesma peça/desenho reutilizada em pedidos
  diferentes, padrão real já visto nos dados do cliente), não
  similaridade visual entre desenhos diferentes.
- [x] Etapa 10 — Marcações manuais: grifar (reta) e rabiscar (traço
  livre), espessura ajustável, editáveis/apagáveis a qualquer momento,
  gravação separada da do carimbo (`model Marcacao`, ver decisão técnica
  6 acima). Não fazia parte do briefing original - adicionada a pedido do
  usuário em 2026-08-03.
- [x] Etapa 11 — Fichas de produção para buchas e blanks: peças
  cilíndricas (Ø externo × furo × comprimento) sem desenho técnico. O
  usuário envia o PDF de pedido do cliente (vários itens), o parser
  (`services/ficha/descricao_parser.py`, formatos `EXT/INT/COMP` e
  `D/d/L`) lê as linhas, o usuário confere/completa e vincula cada uma a
  um item da fila (a rastreabilidade sai da planilha do ERP). O sistema
  então **gera a ficha** (`services/ficha/ficha_generator.py` — desenho
  esquemático cotado, PyMuPDF), cria o `Layout` numa zona reservada da
  própria ficha e **grava o carimbo automaticamente** — a bucha nasce
  direto na fila "Aguardando impressão". A ficha carrega só o conteúdo de
  engenharia (código, descrição, cotas = medida final do cliente, notas
  de acabamento); cliente/OS/quantidade/entrega entram por cima via
  carimbo, como num desenho. `Desenho.tipo` (`"desenho"` | `"bucha"`)
  discrimina; `model EspecificacaoBucha` (um-para-um). Adicionada a
  pedido do usuário em 2026-09.
  - **Carimbo automático não viola a decisão técnica 2** ("a IA nunca
    escreve no PDF"): não há IA nem visão computacional envolvida — a
    zona do carimbo é definida por nós dentro da ficha, e a validação do
    usuário acontece no passo de conferência dos itens antes de gerar.
  - **A ficha nunca mostra medida com sobremetal calculada pelo sistema**
    — o sobremetal é regra da produção, combinada fora do sistema. A
    ficha traz sempre a cota final do cliente + uma nota genérica de
    acabamento.
  - OCR de PDF sem texto (ex: pedidos gerados por "Imprimir para PDF"
    com o texto vetorizado) foi **descartado no servidor**
    (`rapidocr-onnxruntime` conflita com `opencv-python-headless`;
    `pytesseract` exige binário de sistema no Render). Nesse caso a tela
    de cadastro abre a pré-visualização do PDF ao lado para digitação
    manual. OCR no navegador (tesseract.js) fica como evolução futura.
