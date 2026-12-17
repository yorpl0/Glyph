# Windows desktop assistant research

12 December 2026 · Initial online review · No installations or local benchmarks

## Recommendation

Build a small Windows command handler with typed input and optional push-to-talk. Give it a registry of approved apps and actions. Use exact matches for familiar commands, then test a local classifier for varied wording. Keep the decision model interchangeable so the same test cases can run against hosted Jev.

The useful idea from [TypeSafe Jev](https://typesafe.ai/) is to ask a bounded question. Given “bring my music back up” and the available apps, should we focus Spotify, launch it, ask which music app, or do nothing? Let Windows code check what is already running and carry out the selected action. A model score alone cannot establish that the action succeeded.

## Projects worth reading

| Project | What to study | Limit |
|---|---|---|
| [Jev Voice Computer Use](https://github.com/Ayushmaniar/jev-voice-computer-use) · MIT | Closest Windows example. Push-to-talk, local transcription, accessible controls, repeated observation after each action. | Hosted decisions receive transcripts, control names, window titles and installed app names. Its automatic mode can send or submit without asking. |
| [jev-windows](https://github.com/Yzywil/jev-windows) · MIT | Builds complete candidate actions, checks the target is still current, and verifies outcomes independently. | Alpha with narrow task coverage. Use its verification design as a reference. |
| [Hey Jev](https://github.com/henryklunaris/hey-jev) | Voice launcher, app aliases, media controls and separation of questions from commands. | macOS-specific execution. |
| [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) · MIT | Existing bridge if an MCP client needs to operate Windows. | A standalone launcher can use a smaller set of direct Windows functions. |

## Model choices

- **Hosted baseline** — [TypeSafe Jev](https://typesafe.ai/) returns structured decisions with probabilities. I found [no public TypeSafe weights](https://jevhub.io/is-jev-open-source). For an initial comparison, send synthetic transcripts and short candidate lists only.
- **First local experiment** — [GLiNER2 base](https://huggingface.co/fastino/gliner2-base-v1) is an Apache-2.0 English model with 205 million parameters. It can classify intent and extract app names or search terms on CPU. Resolve those names against the local registry. Test negation and ambiguous targets explicitly. Its scores need independent testing before selecting a threshold.
- **Closer self-hosted alternative** — [OpenJev 2](https://huggingface.co/openjev/OpenJev-2) is an independent open-weight model that can choose among supplied options. Its published setup uses an 80 GB GPU and the weights have noncommercial terms. That setup is a reference configuration, not a minimum requirement.

## First prototype

1. Accept typed commands, then add [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for push-to-talk. Test the same commands through both inputs to isolate transcription errors.
2. Register a handful of apps with stable IDs, spoken aliases and launch targets. Map clear requests directly. Use the model for paraphrases. Include explicit clarify and no-action outcomes.
3. Launch or focus apps through Windows. Add [pywinauto](https://github.com/pywinauto/pywinauto) for window inspection and accessible controls. If an app exposes no identifiable control, stop and report that limitation.
4. Verify the intended window is in front before typing. For multi-step requests, check each result before proceeding. Ask before sending, deleting or closing unsaved work. Never execute arbitrary model-generated shell text.

| Test command | Expected behavior |
|---|---|
| Open Calculator | Launch once and verify its window. |
| Bring Calculator back | Focus the existing window. |
| Open my editor | Ask which one if several match and no default exists. |
| Don't open Spotify | No action. |
| Open Notepad and type “meeting at five” | Verify the target editor before inserting the text. Stop if focus changes. |
| Start work mode | Run only a predefined routine and report individual failures. |

Compare rules alone, rules plus GLiNER2, and rules plus Jev on the same held-out examples. Record correct final state, wrong actions, unnecessary clarifications and median and 95th-percentile response times. Include unavailable apps and background conversation. Treat any unintended send, deletion or typing into the wrong window as a release blocker.
