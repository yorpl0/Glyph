# V1 phase 11 — Validation, approvals and execution

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/runner.py`
- `tests/test_runner.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement the only path to action dispatch. Preflight the entire plan, including both conditional branches, before the first side effect. Enforce argument types, target binding, limits and approvals. Resolve dynamic targets at the step, refresh after approval and stop on stale focus. Expose run with injected handlers. Use one desktop writer and track per-step results.

## Acceptance checks

- [x] Reject unknown actions and malformed later steps before running the first.
- [x] Simulate denied approval, stale handle, cancellation, timeout after dispatch and partial failure.
- [x] Never replay an uncertain effect.
- [x] Test stop between steps and late answers from old requests.

Run `python -m pytest -q tests/test_runner.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 12.

- Owner and status — logic agent, handed off to integration
- Files changed and public functions — assistant/runner.py, tests/test_runner.py — validate(plan, handlers), run(plan, ctx, handlers, approve, emit)
- Dependency requests for phase 01 — none
- Commands run, outcomes and skipped checks — `.\.venv\Scripts\python.exe -m pytest -q tests/test_conditions.py tests/test_runner.py tests/test_jev.py tests/test_router.py` passed all 75 logic tests. The combined 106-test run with apps, input, routines, system, browser and parallel launch tests passed.
- Remaining risks and interface changes — Real handlers and approval focus restoration need Windows integration checks. Typing, shortcuts, clicks, power and closing windows/tabs require approval. Any unverified result stops the rest of the plan.
