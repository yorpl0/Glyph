# Local speech evaluation

## GPU speech update · 15 December 2026

The GPU build uses Whisper small with English decoding, FP16, beam size 3, temperature zero, VAD and vocabulary hints. It initializes the model on synthetic silence without microphone access. The F8 recorder requests a 30 ms audio buffer and hands off the frozen clip before the device closes. The Windows driver decides the actual buffer size.

Two Windows voices produced the same 30 commands each. The first set helped tune hints. Comparisons ignore punctuation, case and spaces. The noisy variant uses simulated bandwidth reduction and seeded noise at 15 dB. Timings exclude the first clip and measure transcription, not opening a window or starting playback.

| Configuration | Clean matches | Noisy matches | Clean median | Clean p95 |
|---|---:|---:|---:|---:|
| Previous Whisper small CPU | 58/60 | — | 2420 ms | 2915 ms |
| Tuned Whisper small GPU | 60/60 | 55/60 | 85 ms | 106 ms |
| Tuned Whisper English GPU | 58/60 | 57/60 | 89 ms | 112 ms |
| Tuned Whisper Turbo GPU | 58/60 | 54/60 | 156 ms | 164 ms |

On 30 additional clips, CPU and tuned small both matched 30/30 clean. They matched 25/30 and 27/30 under simulated noise respectively. English matched 30/30 clean and 28/30 noisy. Keep small as the default for the clean music and app names. Try English if noise is the main problem. The real Tk worker took 120.5 ms median from submitting six synthetic clips to a simulated action or rejection. No personal audio was captured. Neither Bluetooth startup nor application latency was measured.

Run from the project root in the activated virtual environment. Add `--noisy` to the trial or generate and evaluate the separate set with `--extra`.

    python -m benchmarks.speech_latency generate
    python -m benchmarks.speech_latency small --device cuda --tuned
    python -m benchmarks.speech_latency small --device cpu --beam 1
    python -m tests.windows_voice_latency

Optional model files are read from .bench/whisper-en and .bench/whisper-turbo. To install them, use faster_whisper.utils.download_model with small.en and large-v3-turbo respectively and set output_dir to the corresponding folder.

The recognizer accepts 16 kHz mono signed 16-bit PCM bytes and returns text. This evaluation never executes commands. Microphone capture and command routing have separate tests.

## Synthetic smoke test · 12 December 2026

The Windows SAPI Microsoft David Desktop US English voice synthesized eight phrases directly to temporary WAV files via SpFileStream. No playback, microphone access or user recordings were involved. The system processed them locally with the cached small multilingual model, faster-whisper 1.2.1, CTranslate2 4.9.2, CPU int8, voice activity detection, beam size 1 and HF_HUB_OFFLINE=1. Each row starts a fresh Python process. Cold timing includes lazy imports and loading. Warm timings cover only seven calls and exclude synthesis.

| Configuration | Cold ms | Warm median ms | Warm p95 ms | App mentions | Numbers | Commands preserving meaning |
|---|---:|---:|---:|---:|---:|---:|
| Automatic language | 5,083 | 3,394 | 3,604 | 4/5 | 2/2 | 7/8 |
| English | 3,632 | 1,796 | 1,950 | 4/5 | 2/2 | 7/8 |
| English with vocabulary hint | 3,864 | 1,847 | 1,911 | 5/5 | 2/2 | 8/8 |

The hint was “Notepad, Chrome, VS Code.” It was chosen after seeing the recognition error and tested on the same samples. This measures feasibility only. The CPU results missed the 500 ms warm median target.

| Synthesized phrase | Automatic language output | English with hint |
|---|---|---|
| Open Notepad. | Open Notepad. | Open Notepad. |
| Open Google Chrome. | Open Google Chrome. | Open Google Chrome. |
| Minimize it. | minimize it | Minimize it. |
| Set volume to fifteen percent. | Set volume to 15%. | Set volume to 15%. |
| Set volume to fifty percent. | Set volume to 50%. | Set volume to 50%. |
| Open V S Code. | Open VS Code | Open VS Code. |
| Do not open Chrome. | Do not open crow. | Do not open Chrome. |
| Open Notepad and type bread and butter. | Open Notepad and type bread and butter. | Open Notepad and type bread and butter. |

Numbers and application names were manually scored against the intended names and digits. Command meaning ignores punctuation and capitalization. A negation must survive. This does not measure end-to-end desktop action accuracy.

## Run a private benchmark

Use 50–100 consented recordings outside the repository with a UTF-8 JSON manifest beside the WAV files. Include app aliases, number pairs, negative commands, noisy and silent clips, and any languages actually used. Keep one test set separate from vocabulary tuning.

```json
[
  {"file":"first.wav","app":"VS Code","expected":"Open VS Code."},
  {"file":"second.wav","number":"15","expected":"Set volume to 15%."},
  {"file":"silence.wav","expected":""}
]
```

```powershell
$env:ASSISTANT_LANGUAGE = "en"
$env:ASSISTANT_HINT = "Notepad, Chrome, VS Code."
.\.venv\Scripts\python.exe -m assistant.speech C:\Private\manifest.json --device cpu --models small large-v3-turbo
```

The updated app defaults to English and an application vocabulary hint. Explicit empty strings for ASSISTANT_LANGUAGE and ASSISTANT_HINT select automatic detection and no prompt respectively. ASSISTANT_MODEL defaults to small and ASSISTANT_DEVICE defaults to cpu in the desktop app. Use cuda only with compatible GPU runtime libraries. Uncached models require a download. Set HF_HUB_OFFLINE=1 to limit the benchmark to local models.

On 13 December 2026, a follow-up SAPI in-memory smoke test with the new defaults preserved all four test intents (open Spotify, open Notepad, set volume to forty five, do not open Spotify). No actions ran. The trial used synthetic audio only. This is a decoding configuration change, without training new weights.

The command reports matches as [correct, applicable] for word-boundary app and number matches and full transcript equality. Matching ignores case. The benchmark prints aggregate results only. Compare warm latency on identical data and manually inspect errors involving numbers or negations. Human voice, mixed-language, microphone, GPU, and large-v3-turbo results are pending. The target is at least 95% app matches and warm median below 500 ms.
