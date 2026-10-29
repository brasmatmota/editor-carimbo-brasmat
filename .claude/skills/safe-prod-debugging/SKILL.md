---
name: safe-prod-debugging
description: Rules for investigating bugs, reproducing errors, or running any diagnostic script against editor-carimbo's data. This project has ONE shared Supabase database/storage between local dev and production - there is no separate staging environment - so a script run "locally" to reproduce a production bug is not a safe sandbox, it's a real write against Vinicius's live orders. Make sure to use this skill whenever about to write a Python/curl script to reproduce a reported bug, whenever about to call any endpoint that creates/updates/deletes rows (POST /desenhos/processar, PUT /layout, PUT/DELETE /marcacoes, etc.) for "testing" or "diagnostic" purposes, or whenever investigating a production error report from the user. This has already caused real data loss once (see incident below) - don't skip the snapshot step because the action "is just a test."
---

# Safe production debugging (editor-carimbo)

## Why this exists

On 2026-08-04, while diagnosing a production 500 error, a "diagnostic
reproduction" of `/desenhos/processar`'s logic was run directly against the
shared database to see the real traceback. It didn't just diagnose - it
committed for real, and the endpoint's own cleanup logic (delete anything not
in the current batch) wiped 26 real, already-stamped Metalac orders. They
were recovered by cross-referencing the original Excel row order against
timestamps on the already-generated PDFs still sitting in storage - but that
was luck (both happened to still exist), not something to rely on again. A
second, smaller version of the same mistake happened minutes later: a curl
PUT built to reproduce a layout-save error was fired with throwaway test
coordinates against a desenho whose GET response, sitting right there in the
same terminal output, showed it already had a real saved position.

The common thread in both: **treating "I'm just reproducing this to see the
error" as different from "I'm performing the real action."** In a codebase
with a single shared database, they're the same thing. There's no
local-vs-production wall to catch you.

## Before running anything that writes

Ask this first: **does this script/curl call create, update, or delete a
row, or mirror logic that does?** If yes, it's a real action, no matter how
diagnostic the framing feels. Two ways to make it safe:

**Option A - use data that can't collide with anything real.** Prefer this
whenever the bug isn't tied to a *specific* real record. A `codigo_interno`
like `TESTE-<timestamp>`, a throwaway in-memory PDF/Excel - see how
`verify-carimbo-e2e` does this for exactly this reason. If it can't collide,
it can't destroy anything.

**Option B - if it has to touch a real record (the bug only reproduces with
that specific data), snapshot first.** Before the mutating call:
1. `GET` (or query) the current state and actually look at it, not just
   capture it blindly - if the response is already a real, filled-in value
   (a real x/y position, a real client name), that's your signal this row
   matters to someone.
2. Only then run the write.
3. Restore the original values immediately after, in the same breath as
   running the test - not "I'll clean up later." Verify the restore with
   another `GET` before moving on.

## Read the full code path before running it, especially cleanup/delete logic

The Metalac incident happened because the upsert loop's delete-what's-not-
in-this-batch branch was technically understood in isolation, but its
consequence for the CURRENT real state of the database wasn't traced through
before hitting enter. Before running any endpoint logic that reconciles a
set (upsert + delete stragglers, "sync" operations, anything with a
`for existing in db.query(...): if not in new_set: delete`), explicitly ask:
*what does the currently-existing data look like, and which of it does this
delete?* If the answer isn't obviously "nothing important," stop and
snapshot (see Option B) before running it for real.

## After any diagnostic mutation, verify and say so

Don't just move on once the immediate question is answered. Re-fetch the
data you touched (or its neighbors) and confirm it looks like it should.
Report to the user what you touched and what you confirmed - even if nothing
went wrong, this is the kind of thing worth being transparent about
proactively, not just when asked. If something *did* go wrong, say so
immediately and clearly (what happened, what's recoverable, what you're
doing about it) rather than quietly patching it and moving on.
