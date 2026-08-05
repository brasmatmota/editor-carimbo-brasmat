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
| `services/excel/` | Leitura e validação da planilha Excel (recebe/retorna bytes). |
| `services/matching/` | Associação automática Excel ↔ PDF (por nome de arquivo, não path). |
| `services/pdf/` | Leitura (preview) e escrita (gravação do carimbo e das marcações) em PDFs (bytes in/out). |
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
- [ ] Etapa 7 — Geração final (PDFs + ZIP)
- [ ] Etapa 8 — IA de sugestão de posição (OpenCV) — **por último**, conforme definido
- [ ] Etapa 9 — Aprendizado de layout por desenho semelhante
- [x] Etapa 10 — Marcações manuais: grifar (reta) e rabiscar (traço
  livre), espessura ajustável, editáveis/apagáveis a qualquer momento,
  gravação separada da do carimbo (`model Marcacao`, ver decisão técnica
  6 acima). Não fazia parte do briefing original - adicionada a pedido do
  usuário em 2026-08-03.
