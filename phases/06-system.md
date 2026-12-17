# V1 phase 06 — Volume, brightness, media and power

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/actions/system.py`
- `tests/test_system.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement endpoint volume and mute with pycaw, monitor brightness with screen-brightness-control, media keys and a fixed map of power operations. Read levels back when possible. Accept only validated ranges. Handle missing endpoints and unsupported displays individually. Keep power calls behind an injectable adapter.

## Acceptance checks

- [x] Use fakes for all power operations.
- [x] Confirm 0 and 100, reject out-of-range and boolean values, handle no display and report unobservable media effects as unverified.
- [x] Never shut down, restart or sleep the test machine.

Run `python -m pytest -q tests/test_system.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/actions/system.py exports HANDLERS.
- Dependencies — pycaw and screen-brightness-control
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — Media and power report unverified dispatch. Device checks are simulated. Power actions were never invoked.
