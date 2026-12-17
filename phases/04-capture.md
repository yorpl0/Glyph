# V1 phase 04 — Microphone and global shortcuts

**Status** · Implemented · simulated checks passed

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/capture.py`
- `tests/test_capture.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Wire configurable push-to-talk, show-bar and emergency-stop shortcuts using pynput and sounddevice. Produce one audio buffer on release. Keep callbacks short, bound the recording duration and indicate recording. Invoke stop directly, even if the worker is busy. Inject all callbacks. No transcription or desktop actions.

## Acceptance checks

- [x] Fake repeated keydown and release, hotkey collision, absent mic, permission denial, shutdown while held and emergency stop during capture.
- [x] Verify one recording per press and no audio persisted.
- [x] Text and stop work without a microphone.

Run `python -m pytest -q tests/test_capture.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 12.

- Owner and status — Services agent, implemented · simulated checks passed
- Files changed and public functions — `assistant/capture.py`, `tests/test_capture.py`. Capture(on_audio, on_show, on_stop, on_listening, on_error), start(), cancel() and close(). Default F8, Ctrl+Space and Ctrl+Alt+Esc.
- Dependency requests for phase 01 — pynput, sounddevice
- Commands run, outcomes and skipped checks — `.venv/Scripts/python.exe -m pytest -q tests/test_capture.py` in the combined services suite. 6 passed. Also verified pynput key identities on Windows.
- Remaining risks and interface changes — Live microphone and system-wide shortcut testing pending. Interrupted or overlong recordings are discarded.
