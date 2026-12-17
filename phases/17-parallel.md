# V2 phase 17 — Independent application launches

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/actions/group.py`
- `tests/test_parallel.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 05. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement launch_group for distinct registered applications. Dispatch nonblocking launches without waiting for each startup. Then check readiness per app with a shared deadline. Use injected launch and observation functions. Serialize final focus through an explicit following action. No concurrent pointer, typing, browser or approval operations.

## Acceptance checks

- [x] Demonstrate with fakes that the second launch starts before the first is ready.
- [x] Verify duplicates, already-open apps, one timeout, partial results and cancellation.
- [x] A failed group blocks dependent focus or typing.

Run `python -m pytest -q tests/test_parallel.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/actions/group.py exports launch_group and HANDLERS.
- Dependencies — Phase 05
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — Process creation and readiness were simulated. Phase 11 stops follow-up actions on unsuccessful results.
