# V2 phase 19 — V2 assembly and release checks

**Status** · Implemented and tested with limitations below

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/automation.py`
- `tests/integration_v2/`
- `docs/V2-usage.md`
- This handoff file for progress and verification notes.

**Real integration needs** · 12–18. Prepare integration fixtures immediately. Wait for the listed handoffs before wiring production modules.

## Implementation

Wire V2 to the existing app after V1 acceptance. Own the final edits to app.py, overlay.py, commands.py, runner.py and README.md only after their owners hand off. Provide minimal create, preview, save, run, disable and delete controls. Connect conditions, grouped launches, timers, events and recording. All entry points must use the same validation and approval path.

## Acceptance checks

- [x] Run every V2 scenario and repeat the V1 suite.
- [x] Include an overlapping trigger, locked desktop, expired timer, denied approval in a saved plan, cancellation during grouped launches and recorder replay after resizing.
- [x] Confirm scheduled runs never inherit interactive context.

Run `python -m pytest -q tests/integration_v2/` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Owner — coordinator. Integrated routines, schedules, triggers, conditional and grouped actions and the recorder. Eight integration scenarios passed with simulated desktop controls. Real routine preview and saving, timer startup and shutdown passed. Real recorder replay and broad hardware coverage remain pending.

See [verification results](../IMPLEMENTATION.md#verification) and [launch instructions](../README.md).

