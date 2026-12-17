# V1 phase 07 — Mouse and keyboard actions

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/actions/input.py`
- `tests/test_input.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement movement, click, scroll, literal typing and approved shortcut chords. Resolve named UIA controls inside the bound window where available. Recheck the foreground window and focused control before input and during long typing. Use cancellable chunks. Release held keys and buttons in finally. Reject password and ambiguous targets.

## Acceptance checks

- [x] Fake focus theft before a click and midway through typing.
- [x] Check Unicode, braces and plus signs remain literal.
- [x] Reject off-screen coordinates, ambiguous controls and unknown shortcuts.
- [x] Cancel mid-chord and verify cleanup.

Run `python -m pytest -q tests/test_input.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/actions/input.py exports ALLOWED_SHORTCUTS, shortcut, resolve and HANDLERS.
- Dependencies — pywinauto, pywin32, pynput
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — UIA visibility depends on each application. A successful shortcut dispatch alone cannot verify its effect. Real input remains a manual check.
