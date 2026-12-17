# V1 phase 05 — Application discovery and window control

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/actions/apps.py`
- `tests/test_apps.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Build a curated registry from Start Menu shortcuts, configured aliases and packaged app IDs. Resolve ambiguous names explicitly. Provide foreground() and targets(app) for other phases. Use pywinauto or Win32 for open-or-focus, switch, minimize, maximize and graceful close. Wait for a bounded observable result. Never force-close or take executable paths from model text.

## Acceptance checks

- [x] Fake missing apps, duplicate aliases, two Notepad windows and slow launch.
- [x] Reopening a running singleton focuses it.
- [x] Verify handle and process identity.
- [x] Leave save prompts intact.
- [ ] Smoke-test only disposable windows.

Run `python -m pytest -q tests/test_apps.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/actions/apps.py exports foreground, targets, ready, aliases, registered, launch, restore, is_unlocked and HANDLERS.
- Dependencies — pywin32 and psutil
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — Only registered app shortcuts are indexed. Multiple windows can require manual disambiguation. Pending normal-session foreground and save-prompt smoke checks.
