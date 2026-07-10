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
| `models/` | Entidades persistidas (SQLAlchemy). |
| `schemas/` | Contratos de entrada/saída da API (Pydantic). |
| `stamp/` | **Domínio do carimbo**: estrutura de campos, template, escalonamento. |
| `services/excel/` | Leitura e validação da planilha Excel. |
| `services/matching/` | Associação automática Excel ↔ PDF. |
| `services/pdf/` | Leitura (preview) e escrita (gravação do carimbo) em PDFs. |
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

1. **SQLite → PostgreSQL sem reescrita**: toda a persistência passa por
   SQLAlchemy (`db/session.py`). Migrar é trocar `DATABASE_URL`.
2. **IA não escreve no PDF**: `services/vision` retorna apenas uma
   `RegiaoSugerida` (coordenadas). Quem grava é sempre `services/pdf`,
   após validação do usuário. Isso é um requisito de produto, refletido
   na arquitetura para que seja impossível violar por acidente.
3. **Carimbo é dado, não imagem**: `stamp/schema.py` define campos com
   coordenadas relativas (0.0–1.0), garantindo escalonamento proporcional
   quando o usuário redimensiona a caixa na interface.
4. **API versionada desde o início** (`/api/v1`): evita quebra de
   contrato quando novas features forem adicionadas.

## Como rodar localmente

```bash
# Backend
cd backend
pip install -e . --break-system-packages   # ou: pip install -e .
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
- [ ] Etapa 6 — Gravação do carimbo (PyMuPDF)
- [ ] Etapa 7 — Geração final (PDFs + ZIP)
- [ ] Etapa 8 — IA de sugestão de posição (OpenCV) — **por último**, conforme definido
- [ ] Etapa 9 — Aprendizado de layout por desenho semelhante
