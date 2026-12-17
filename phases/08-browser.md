# V1 phase 08 — Websites, searches and tabs

**Status** · Implemented and unit-tested

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/actions/browser.py`
- `tests/test_browser.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01, 07. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Validate HTTP(S) destinations, encode query text and use the default browser. For new, next, previous and close tab, require a verified browser target and call the injected guarded shortcut function. Report dispatch separately from verified navigation. Exclude arbitrary page clicking and session takeover.

## Acceptance checks

- [x] Reject file, javascript and malformed URLs.
- [x] Preserve ampersands and Unicode searches.
- [x] With a fake non-browser window emit no keys.
- [ ] Test close-tab approval in integration.
- [x] Do not require Playwright for V1.

Run `python -m pytest -q tests/test_browser.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

- Owner — Windows actions agent
- Files and functions — assistant/actions/browser.py exports valid_url and HANDLERS.
- Dependencies — Windows URL association and phase 07
- Verification — Ran the pytest command above as part of a six-file suite with 33 passing checks. All device operations and external effects used fakes.
- Limits — Actual browsing was not invoked. URLs and hotkeys report unverified dispatch. Runner owns approval for closing tabs.
