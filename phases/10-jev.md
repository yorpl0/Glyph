# V1 phase 10 — Bounded Jev decisions

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/jev.py`
- `tests/test_jev.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement choose against TypeSafe System One using a bounded HTTPS timeout and an environment key. Accept only redacted text and supplied candidate IDs including clarify and unsupported. Check response schema, choice membership, confidence and ambiguity. Keep thresholds configurable. Never interpret a returned sentence as an action. Document configuration in the handoff.

## Acceptance checks

- [x] Use mocked responses for invalid JSON, unknown IDs, low confidence, timeout, missing key, rate limiting and late cancellation.
- [x] Inspect the outgoing fixture for private literals.
- [x] No live billing or secrets required.

Run `python -m pytest -q tests/test_jev.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

13 December 2026 — Added masked in-app configuration, a model access check, Windows Credential Manager storage, and more supported app paraphrases. Automatic tests cover a simulated provider and credential store. The Windows setup dialog passed a desktop smoke test. Live API access still requires a user key.

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 12.

- Owner and status — logic agent, handed off to integration
- Files changed and public functions — assistant/jev.py, tests/test_jev.py — choose(redacted_text, choices, stop, *, post=None)
- Dependency requests for phase 01 — none
- Commands run, outcomes and skipped checks — `.\.venv\Scripts\python.exe -m pytest -q tests/test_conditions.py tests/test_runner.py tests/test_jev.py tests/test_router.py` passed all 75 logic tests. The combined 106-test run with apps, input, routines, system, browser and parallel launch tests passed.
- Remaining risks and interface changes — Set TYPESAFE_API_KEY outside the project to opt into live decisions. JEV_MODEL defaults to jev-latest, JEV_MIN_CONFIDENCE to 0.85 and JEV_MIN_MARGIN to 0.20. The API timeout is 5 seconds. Thresholds are provisional. No key, invalid output or uncertainty leads to clarification. Checked the request shape and model name against [jev-windows](https://github.com/Yzywil/jev-windows/blob/main/src/jev_windows/provider.py) and [Hey Jev](https://github.com/henryklunaris/hey-jev/blob/main/siri.py). No paid request was made.
