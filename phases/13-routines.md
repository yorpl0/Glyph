# V2 phase 13 — Named routines and command chaining

**Status** · Implemented · tests passed

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/routines.py`
- `tests/test_routines.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 11. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Save a reviewed, validated plan by name in local JSON with schema version 1. Support list, lookup, update and deletion with explicit overwrite approval. Use atomic replacement. Return independent copies. Reject names shadowing reserved commands, nested routine calls, transient handles and unresolved references. Reuse the V1 parser for sequence authoring via injection.

## Acceptance checks

- [x] Save and replay coding mode without Jev.
- [x] Test duplicate names, interrupted writes, corrupt files, invalid later steps and a restart.
- [x] A stored close action still requires approval.

Run `python -m pytest -q tests/test_routines.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 19.

- Owner and status — Services agent, implemented · tests passed
- Files changed and public functions — `assistant/routines.py`, `tests/test_routines.py`. Routines(data_dir, validate), save, lookup, names and delete. Resolves saved input to the preceding explicit open, maximize or focus target.
- Dependency requests for phase 01 — Standard library plus the injected plan validator
- Commands run, outcomes and skipped checks — `.venv/Scripts/python.exe -m pytest -q tests/test_routines.py` in the combined services suite. 3 passed including a real runner with mock desktop handlers.
- Remaining risks and interface changes — No changes to integration signatures. Explicit replacement approval stays in the editor.
