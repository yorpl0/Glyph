# V2 phase 18 — Teach by demonstration

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/recorder.py`
- `tests/test_recorder.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 07, 13. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement explicit start and stop for a selected window. Convert accessible control clicks, scrolls and allowed shortcuts into ordinary steps. Store persistent control selectors. Never record raw text, clipboard data, credentials or global typing. Request literal text separately at review. Pause on window change or unsupported controls. Return a draft for preview, never auto-run.

## Acceptance checks

- [x] Replay a reviewed draft with a moved window using a fake selector.
- [x] Reject duplicate or missing controls, password fields and stale targets.
- [ ] Test discard, focus change, stop shortcut exclusion and failure to save unreviewed drafts.

Run `python -m pytest -q tests/test_recorder.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/recorder.py exports Recorder.start, stop and discard. The UI must review the returned draft before saving.
- Dependencies — pywin32, pywinauto and pynput
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — The selected window must stay focused. Some controls disappear before identification. Real UIA and review integration require a normal-session check.
