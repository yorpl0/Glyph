# V1 phase 03 — Independent speech recognition experiment

**Status** · Implemented · synthetic test complete, personal benchmark pending

Read the [overall implementation guide](../IMPLEMENTATION.md) first. Its interface definitions, approval rules and release checks apply here.

## Ownership

- `assistant/speech.py`
- `docs/speech-evaluation.md`
- `tests/test_speech.py`
- This handoff file for progress and verification notes.

**Real integration needs** · 01. Start independently with fake collaborators. Use the listed phases for real integration. Do not edit another owner’s files.

## Implementation

Implement transcribe only. Accept in-memory audio and lazily reuse a faster-whisper model. Support CPU int8 and optional GPU, voice activity detection, empty audio and an optional vocabulary hint. No microphone, UI, Jev or action imports. Provide a standalone evaluation entry point with no execution path. Keep model and language configurable.

## Acceptance checks

- [x] Test silence, noise, missing model, cancellation and a fake engine.
- [ ] Compare small and large-v3-turbo on the same 50–100 consented commands when available.
- [ ] Include fifteen/fifty, VS Code, negations and mixed language if relevant.
- [x] Report exact app and number matches, median and p95 warm latency, cold start and device.
- [ ] Targets are 95% app accuracy and median under 500 ms.
- [x] Label unmeasured results pending.
- [x] Never commit voice samples.

Run `python -m pytest -q tests/test_speech.py` from the project root. Keep tests independent of live services and distinguish simulated checks from hardware observations.

## Handoff record

Update before returning to the coordinator. Pass exported signatures and outstanding integration checks to phase 12.

- Owner and status — Services agent, implemented · synthetic test complete, personal benchmark pending
- Files changed and public functions — `assistant/speech.py`, `tests/test_speech.py`. transcribe(pcm, stop) and the standalone WAV evaluator. See [measured results](../docs/speech-evaluation.md).
- Dependency requests for phase 01 — numpy, faster-whisper
- Commands run, outcomes and skipped checks — `.venv/Scripts/python.exe -m pytest -q tests/test_speech.py` in the combined services suite. 3 passed. SAPI small CPU smoke preserved meaning for 7/8 commands with defaults and 8/8 with an English vocabulary hint.
- Remaining risks and interface changes — Warm median exceeded 500 ms. Real speaker, microphone, multilingual, CUDA and large-v3-turbo comparisons pending.
