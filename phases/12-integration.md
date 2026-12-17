# V1 phase 12 — V1 assembly and release checks

**Status** · Implemented and tested with limitations below

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/app.py`
- `assistant/__main__.py`
- `assistant/actions/__init__.py`
- `README.md`
- `tests/integration_v1/`
- This handoff file for progress and verification notes.

**Real integration needs** · 01–11. Prepare integration fixtures immediately. Wait for the listed handoffs before wiring production modules.

## Implementation

Compose Tk, one request queue and one worker. Register handlers, bind the target before overlay focus, transcribe on the worker and send the resulting text to the same router. Marshal events to Tk. Stop invalidates queued work and late responses. Keep typed mode usable when voice or Jev is unavailable. Document setup, optional dependencies and launch command.

## Acceptance checks

- [x] Run the V1 acceptance matrix in the guide.
- [x] Include a fake recognizer swap without router changes, a slow Jev reply after stop and a blocked microphone.
- [ ] Check a disposable Notepad window on Windows.
- [x] Report voice trial status separately from simulated tests.

Run `python -m pytest -q tests/integration_v1/` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Owner — coordinator. Assembled the command path in app.py and __main__.py. Both typed and simulated voice paths passed. Windows smoke tests used a disposable native Edit control instead of a personal Notepad session. Manual activation was sometimes needed. No paid calls, real microphone or power commands were tested.

See [verification results](../IMPLEMENTATION.md#verification) and [launch instructions](../README.md).

