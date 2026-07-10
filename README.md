# Editor Inteligente de Carimbos para Desenhos Técnicos

Automatiza o preenchimento de carimbos em desenhos técnicos (PDF),
substituindo o processo manual de impressão + carimbo físico + escrita
à mão. O sistema associa automaticamente uma planilha Excel do ERP a
arquivos PDF, sugere via visão computacional a melhor posição do
carimbo, e deixa o usuário validar/ajustar antes de gerar os PDFs finais.

Veja a arquitetura completa em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

## Stack

- **Backend:** Python + FastAPI + SQLAlchemy + PyMuPDF + OpenCV
- **Frontend:** React + TypeScript + Vite
- **Banco:** SQLite (dev) → PostgreSQL (produção, sem reescrita de código)

## Status

Etapa 1 de 9 concluída — arquitetura base criada e validada (backend e
frontend rodam e se comunicam). Veja o roadmap completo em `docs/ARQUITETURA.md`.
