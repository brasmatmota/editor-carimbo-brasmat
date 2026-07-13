---
name: verify-carimbo-e2e
description: Runs the full stamp-generation pipeline end-to-end against the local editor-carimbo backend - upload Excel + PDF, process/match, save a layout, gravar the stamp, then extract the actual rendered PDF text - to prove a change really works instead of trusting automated unit tests alone. Make sure to use this skill whenever verifying a change to excel_reader.py, desenhos.py, pdf_writer.py, or stamp/schema.py before reporting it as fixed or working, whenever the user asks to test again, confirm something is working, or check that the stamp came out right, or right before telling the user a stamp/matching bug is resolved. This project has already shipped two bugs that passed every automated test but failed in real manual use - never skip this real check and call something done on test-suite results alone.
---

# Verify carimbo end-to-end (editor-carimbo)

Automated tests and simulated checks in this project have twice missed real
bugs that only showed up in actual use (a renderer-specific black-PDF issue,
and a stamp written to the wrong position because it read stale saved state
instead of what was on screen). This skill exists to close that gap by
actually driving the real pipeline against the real running backend, not by
asserting on isolated functions.

Requires the backend to be running on `http://localhost:8000` — use the
`restart-dev-servers` skill first if you're not sure it's up.

## Steps

1. **Build a tiny synthetic spreadsheet** (Python + openpyxl, in-memory,
   don't touch the user's real uploaded files) with a header row using
   real-world column names, not made-up generic ones — this project's ERP
   uses `Codigo Interno`, `Nº Serviço`, `Qtde Solicitada`, `Rastreio` (or a
   plain `Cliente`), `Data de Entrega`. Give it one data row with a code
   that won't collide with anything already uploaded (e.g. prefix it
   `TESTE-` or use a timestamp).

2. **Build a minimal 1-page PDF** with PyMuPDF:
   ```python
   import fitz
   doc = fitz.open()
   doc.new_page(width=800, height=600)
   pdf_bytes = doc.tobytes()
   doc.close()
   ```

3. **Upload both**:
   ```
   POST /api/v1/uploads/excel      (multipart field "arquivo")
   POST /api/v1/uploads/drawings   (multipart field "arquivos", filename matching the código)
   ```

4. **Process/match**: `POST /api/v1/desenhos/processar` — grab the returned
   `id` for the test código.

5. **Save a layout** (a reasonably sized box, not a sliver):
   ```
   PUT /api/v1/desenhos/{id}/layout
   {"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.3, "altura": 0.2}
   ```

6. **Gravar**: `POST /api/v1/desenhos/{id}/gravar`.

7. **Fetch and actually read the generated PDF** — this is the step that
   catches real bugs, don't skip it in favor of just checking HTTP 200:
   ```
   GET /api/v1/desenhos/{id}/pdf-gerado
   ```
   ```python
   import fitz
   documento = fitz.open(stream=response.content, filetype="pdf")
   texto = documento[0].get_text()
   ```
   Confirm the expected values actually appear in `texto` — check the
   current field order/labels in `backend/app/stamp/schema.py::template_padrao()`
   (as of this writing: OS, CÓD, PED, QTD, CLIENTE, DATA ENTREGA) rather
   than assuming last session's layout is still current.

## What to check beyond "it returned text"

- If you're testing an Excel-parsing change: does the specific real-world
  column name you were fixing actually get picked up (not just a generic
  alias)?
- If you're testing the stamp layout/rendering: did *every* field draw
  something, or did any come back blank? (A field silently failing to
  render — e.g. because the font didn't fit the row height — has happened
  before and produces no error, just missing text.)
- If you're testing position/layout persistence: reload/refetch the layout
  after saving and confirm it matches what was sent, don't just trust the
  PUT response.

## When browser-level verification is warranted instead

If the change is specifically about the editable green box, drag/resize
behavior, or how something *looks* in the PDF.js viewer, this API-level
check isn't enough — drive it through the actual frontend with the preview
tools (see the project's dev-environment notes on `preview_screenshot` being
unreliable; prefer `preview_eval` pixel/text checks there too).
