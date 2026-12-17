# V1 phase 01 — Shared types and test fixtures

**Status** · Implemented and tested with limitations below

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/contracts.py`
- `assistant/__init__.py`
- `pyproject.toml`
- `.gitignore`
- `tests/support.py`
- `tests/test_foundation.py`
- This handoff file for progress and verification notes.

**Real integration needs** · None. Publish contracts first so other agents can replace their test doubles.

## Implementation

Implement the plain data types and call signatures in the guide. Supply fake window, clock, stop flag and action handler factories in test support. Keep imports free of Windows, GUI, audio and network side effects. Configure pytest and ignore secrets, recordings and runtime data. Collect dependency requests from phase handoffs.

## Acceptance checks

- [x] Round-trip the example plan through JSON.
- [ ] Import on a machine without audio drivers, model weights or API keys.
- [x] Two requests never share mutable state.

Run `python -m pytest -q tests/test_foundation.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Owner — coordinator. Python 3.12.4, virtual environment, requirements.txt, pyproject.toml, contracts.py and test fixtures. The JSON and independent-state test passed. No API key was required.

See [verification results](../IMPLEMENTATION.md#verification) and [launch instructions](../README.md).

