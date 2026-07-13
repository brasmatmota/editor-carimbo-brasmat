---
name: inspect-erp-excel-sample
description: Dumps the real header row and data rows of a newly-shared .xlsx ERP export to a UTF-8 file for reliable inspection, then checks whether editor-carimbo's excel_reader.py column-alias list and Rastreio-parsing regex still recognize it. Make sure to use this skill whenever the user shares, mentions, or references a new spreadsheet or Excel file for this project - a pasted Windows path ending in .xlsx, an @-mention, phrases like "mais um exemplo", "essa planilha", "verifica esse arquivo", "outra planilha pra testar" - or whenever investigating why Cliente, Pedido, OS, or Quantidade came out empty or wrong after processing a real spreadsheet. This client's real ERP headers have already surprised us twice (not "OP" but "Nº Serviço"; not "Quantidade Solicitada" but "Qtde Solicitada"; Cliente/Pedido aren't even separate columns) - never assume a header matches without checking the actual file.
---

# Inspect a real ERP Excel sample (editor-carimbo)

The client's ERP export format is not fully known in advance and has
already changed our assumptions twice this project. Whenever a new real
`.xlsx` shows up, check it against the actual code before assuming anything
about its columns — don't guess from the filename or from what previous
samples looked like.

## Why dump to a file instead of printing

Printing accented column headers (Cód., Nº Serviço, Situação, etc.) directly
through the Bash tool on this Windows machine produces mojibake — the
underlying string is fine, only the terminal's display is broken. Always
write to a UTF-8 file and read it back with the Read tool, which renders it
correctly.

## Steps

1. Dump headers and rows:
   ```python
   from openpyxl import load_workbook
   import json

   wb = load_workbook(r"<path to the .xlsx>", read_only=True, data_only=True)
   ws = wb.active
   rows = list(ws.iter_rows(values_only=True))
   wb.close()

   with open(r"<scratchpad>/excel_dump.json", "w", encoding="utf-8") as f:
       json.dump(
           [[str(c) if c is not None else None for c in row] for row in rows],
           f, ensure_ascii=False, indent=2,
       )
   ```
   Run this with the backend venv's Python
   (`backend/.venv/Scripts/python.exe`), not a bare `python`/`py` call.

2. Read the dumped JSON file back with the Read tool (not `cat` via Bash) to
   see the real headers and values without encoding corruption.

3. Compare the headers against `_ALIAS_COLUNAS` in
   `backend/app/services/excel/excel_reader.py`. For each expected field
   (codigo_interno, pedido, item, os, quantidade, cliente, entrega), check
   whether the real header text is already in that field's alias list
   (case/accent-insensitive match via `_normalizar`, which just lowercases
   and strips — it does not remove accents or punctuation, so "Nº Serviço"
   and "N° Serviço" are genuinely different strings that both need to be
   listed).

4. If there's a "Rastreio" (or similarly-named free-text tracking) column,
   check its sample value against `_PADRAO_RASTREIO` in the same file. The
   confirmed real format is:
   ```
   Orc.<num> - <CLIENTE> - Ped:<pedido>/<item> - Qtde:<n> - ...
   ```
   If a sample doesn't match this shape, don't silently patch the regex to
   fit one example — flag the mismatch to the user and ask whether it's a
   one-off or the format has genuinely changed, since this field feeds
   directly into what gets printed on physical drawings.

5. Report back plainly: which headers were found, which ones map cleanly to
   existing aliases, which ones don't match anything yet (and would need a
   new alias added), and — if a Rastreio-style column is present — whether
   the client/pedido extraction pattern still holds for this sample.

## What NOT to do

Don't add a new alias or adjust the regex based on a single untested guess
about what a header "probably" means — confirm the actual extracted value
makes sense (e.g. run it through `ler_planilha` or at least trace the
matching logic by hand) before treating a fix as complete.
