# V1 phase 09 — Local commands and session context

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/commands.py`
- `tests/test_router.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Parse complete supported phrases, aliases and ordered clauses. Protect quoted text, URLs and search terms. Resolve it using verified session context and flag conflicting active windows. On uncertain supported phrasing pass sanitized alternatives to the injected chooser. Negative commands never become positive actions. Accept routine lookup through a callback.

## Acceptance checks

- [x] Cover all V1 action families.
- [x] Test ‘open Notepad and type “bread and butter”’, ‘do not open Chrome’, conflicting targets, missing numbers and unsupported second clauses.
- [x] No partial execution.
- [x] Known commands work with a failing chooser.

Run `python -m pytest -q tests/test_router.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 12.

- Owner and status — logic agent, handed off to integration
- Files changed and public functions — assistant/commands.py, tests/test_router.py — route(text, ctx, aliases, lookup, choose)
- Dependency requests for phase 01 — none
- Commands run, outcomes and skipped checks — `.\.venv\Scripts\python.exe -m pytest -q tests/test_conditions.py tests/test_runner.py tests/test_jev.py tests/test_router.py` passed all 75 logic tests. The combined 106-test run with apps, input, routines, system, browser and parallel launch tests passed.
- Remaining risks and interface changes — Known commands resolve offline. Unquoted dictation and searches consume the remainder. Quote them to append another step. App paraphrases use a closed intent vocabulary and a single masked app name. Verify recognition accuracy separately with real speakers.
