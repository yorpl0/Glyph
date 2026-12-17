# V2 phase 15 — Timers and scheduled commands

**Status** · Implemented · tests passed

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/schedules.py`
- `tests/test_schedules.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 13. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Persist one-shot due times with routine IDs in schedules.json. Accept relative delays and explicit local times, store UTC, show the resolved local time for review. Provide a nonblocking tick(now) for the UI timer. Submit a run once through an injected callback. Record missed or uncertain runs without silently retrying them.

## Acceptance checks

- [x] Use a fake clock for cancellation, restart, duplicate ticks, sleep across due time, invalid dates and missing routines.
- [x] Default late allowance is 60 seconds.
- [x] Never silently replay expired power actions.

Run `python -m pytest -q tests/test_schedules.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 19.

- Owner and status — Services agent, implemented · tests passed
- Files changed and public functions — `assistant/schedules.py`, `tests/test_schedules.py`. Schedules(data_dir, submit), add, list, remove, tick and close. resolve(when) accepts relative delays, ISO timestamps and datetime objects.
- Dependency requests for phase 01 — Standard library
- Commands run, outcomes and skipped checks — `.venv/Scripts/python.exe -m pytest -q tests/test_schedules.py` in the combined services suite. 2 passed with an injected UTC clock and fake submission.
- Remaining risks and interface changes — App must remain open. A submitted job records admission, not proof that the action completed.
