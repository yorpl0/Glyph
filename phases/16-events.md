# V2 phase 16 — Application and file triggers

**Status** · Implemented · tests and Windows file smoke passed

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/events.py`
- `tests/test_events.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 13. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Watch selected process transitions with psutil and chosen directories with watchdog. Store reviewed rules in events.json. Trigger on a change after establishing a baseline. Filter temporary files and require stable completion signals for supported download patterns. Coalesce duplicates and prevent a routine from triggering itself.

## Acceptance checks

- [x] Simulate an already running process, restart, multiple file events, temporary download rename, unstable size and deleted rule.
- [x] Verify one submission per qualifying transition, no UI calls and clean watcher shutdown.

Run `python -m pytest -q tests/test_events.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 19.

- Owner and status — Services agent, implemented · tests and windows file smoke passed
- Files changed and public functions — `assistant/events.py`, `tests/test_events.py`. Events(data_dir, submit), add, list, remove, set_enabled, start and close. Process-start and temporary download rename rules run on a background thread.
- Dependency requests for phase 01 — psutil, watchdog
- Commands run, outcomes and skipped checks — `.venv/Scripts/python.exe -m pytest -q tests/test_events.py` in the combined services suite. 3 passed. A real Windows watchdog observer received exactly one test event after a temporary .crdownload file was renamed and stabilized.
- Remaining risks and interface changes — Detects sampled process transitions. A process lasting under the one-second interval may be missed. Downloads require a same-folder rename from a supported temporary extension.
