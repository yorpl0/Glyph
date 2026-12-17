# Phases 5 and 6 · Speech and response time

## Voice

F8 still opens the microphone on demand. Glyph prefers the last successful input backend within this process, rechecks the device name and requests shared-mode WASAPI conversion for mismatched sample rates. If the selected input disappears, Glyph asks for reconnection. Connect Bluetooth before launching Glyph. A mic selected after startup may require a restart.

Use **Ctrl + Space → Calibrate** to compare matching plans and transcription speed on your recordings. Audio stays in memory. For persistent misrecognitions, **History → Teach** stores a single approved app launch or music request for an exact voice phrase. Corrections are separate from command history. Removing all corrections is available in mode settings.

## Timing

History measures dispatch from the first observed key release, excluding review time. Microphone startup, decoding, execution and total time appear separately. Voice jobs go straight to the worker queue. Typed jobs still wait for the UI to restore focus. The overlay polls faster while visible and uses a smooth fade.

Grouped launches share a live window scan per polling round. Window checks start at 25 ms and back off to 100 ms. Focus still requires verification. A failed switch can get one retry on the same window. Background activation remains subject to Windows restrictions. Performance mode starts Qwen during warmup. Other modes keep their existing resource policy.

## Windows verification

- `python -m tests.windows_voice_latency` used simulated microphone frames, the release handler, Tk, real GPU Whisper and simulated desktop actions. Five warm direct commands took 93–141 ms from synthetic release to dispatch, with a 94 ms median. A sixth negative command was rejected.
- `python -m tests.speech_stress` produced 36/36 matching plans or rejections across two synthesized voices.
- `python -m benchmarks.speech_latency small --device cuda --tuned --noisy` matched 59/60 normalized transcripts. The same run with `english` matched 56/60. Both preserved the tested negations. These are synthetic narrowband clips with added noise.
- `python -m tests.windows_calibration` compared four installed engines on five identical clips each. No live recordings were used.
- One preloaded Qwen two-window proposal took 662 ms following a six-second startup allowance. This is separate from direct command dispatch.
- `python -m tests.windows_stress` exercised disposable windows. The initial background switch was refused in one run. Five cycles and grouped close passed once a test window was active.

No live Bluetooth startup or real Spotify playback time is included.

## Open-source references

- [Handy microphone modes](https://github.com/cjpais/Handy/blob/main/src-tauri/src/managers/audio.rs) and [custom vocabulary](https://github.com/cjpais/Handy/blob/main/src-tauri/src/managers/transcription.rs)
- [faster-whisper transcription and prompt options](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py)
- [sounddevice WASAPI settings](https://python-sounddevice.readthedocs.io/en/latest/api/platform-specific-settings.html)
- [llama.cpp server warmup](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
