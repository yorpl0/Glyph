# V2 phase 14 — Conditional execution

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/conditions.py`
- `tests/test_conditions.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 11. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Provide validation and evaluation for app_running and file_exists only. Use injected registry and filesystem checks. Select one branch at execution time, preserving order. Validate both branches even if one is inactive. Disallow nested conditions initially. No expression evaluation.

## Acceptance checks

- [x] Test running, stopped, missing, inaccessible and unknown predicates.
- [x] A failed observation must not select the false branch.
- [x] Check that state changing between save and run is observed.

Run `python -m pytest -q tests/test_conditions.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 19.

- Owner and status — logic agent, handed off to integration
- Files changed and public functions — assistant/conditions.py, tests/test_conditions.py — validate_condition(condition), evaluate(condition, *, running=None, is_file=None)
- Dependency requests for phase 01 — none
- Commands run, outcomes and skipped checks — `.\.venv\Scripts\python.exe -m pytest -q tests/test_conditions.py tests/test_runner.py tests/test_jev.py tests/test_router.py` passed all 75 logic tests. The combined 106-test run with apps, input, routines, system, browser and parallel launch tests passed.
- Remaining risks and interface changes — App running means a visible application window matching the registry. File checks require an absolute local path. Access errors stop execution.
