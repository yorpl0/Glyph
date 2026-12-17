# Glyph

A Windows desktop assistant for voice and keyboard. Hold **F8**, say *“Open Firefox and VS Code side by side”*, then release. A small floating overlay shows when Glyph is listening, planning and running your command. It fades when the work is done.

Glyph understands English commands, runs speech recognition locally and needs no paid API key. Press **Ctrl + Space** to type commands instead.

## Quick start

Use an interactive Windows desktop with 64-bit Python 3.12 including Tk. Copy the HTTPS clone URL from the repository’s **Code** menu and replace `<repository-url>` below. Run these commands in PowerShell.

```powershell
git clone <repository-url> Glyph
cd Glyph
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install ".[voice]"
.\.venv\Scripts\python.exe -m assistant
```

For keyboard-only use, install `.` instead of `".[voice]"`. The first voice startup needs internet access to download Whisper Small. For subsequent launches, double-click **Start Assistant.cmd**. Glyph starts hidden.

1. Press **Ctrl + Space**, type `open Notepad` and press **Enter**.
2. Reopen the bar, select your microphone and wait for the speech engine to be ready.
3. Hold **F8**, wait for the meter, say *“Maximize Notepad”* and release.
4. Open **History** to compare the transcript, planned actions, results and timings.

**Esc** dismisses the bar or declines a prompt. **Ctrl + Alt + Esc** stops remaining steps. It cannot reverse completed actions.

## What you can say

| Goal | Example |
| --- | --- |
| Launch an app group | Open Discord, Firefox and Spotify |
| Refer to the previous group | Minimize the first two |
| Arrange windows | Put Firefox and VS Code side by side |
| Restore the last layout | Undo what you just did |
| Chain actions | Play some Drake, then open Firefox and set volume to thirty percent |
| Control Spotify | Play my Liked Songs and shuffle them |
| Find a Firefox tab | Find the tab where I was watching YouTube |
| Control Discord | Mute my microphone in Discord |
| Launch an installed game | Launch We Were Here through Steam |
| Find a file | Show my latest download |
| Enter text | Open Notepad and type "Draft for Friday" |

Glyph discovers applications through Windows registrations, shortcuts and Steam and Epic libraries. “Browser” means Firefox. Integrations require the relevant apps and, where applicable, a signed-in account. Music playback and web services still use the internet.

## Build a routine

Say each line separately. Review the proposed changes before confirming.

> When I say writing mode, open Notepad and Firefox.

> Every morning at nine, run writing mode.

> Change routine writing mode to open Notepad and Calculator.

> Pause automation writing mode.

You can also trigger routines when headphones connect, an app or game starts, or a download finishes. **Ctrl + Space → Routines** lets you inspect steps, set timers, add conditions and record supported interactions. Leave Glyph running with the desktop unlocked. Busy or locked sessions can skip triggers.

## Configuration

Open **Ctrl + Space** and select the current mode button. Start with **Lightweight** if you have no local language model installed.

| Mode | Behavior |
| --- | --- |
| Lightweight | Uses the command parser alone |
| Balanced | Loads optional Qwen on demand and releases it after idle time |
| Performance | Preloads Qwen to reduce latency |
| Gaming | Uses CPU processing to keep GPU resources available |

For optional local reasoning, follow the [llama.cpp and Qwen setup](benchmarks/README.md). Glyph looks for `.bench/llama/llama-server.exe` and `.bench/qwen4.gguf`. The model proposes a limited set of desktop actions for review. Direct commands work without it.

### If speech recognition is inaccurate

- Check the input meter and selected microphone. Restart Glyph after connecting a Bluetooth headset if it is missing from the list.
- Use **History → Edit** to correct a transcript or **Teach** to save an exact app or music correction such as “opens 45” → “open Spotify”.
- Add frequently misheard names to the Whisper vocabulary. Use **Calibrate** to compare installed recognizers on the same recordings without executing commands.
- Install optional Parakeet and Moonshine weights with `.\.venv\Scripts\python.exe benchmarks/download_speech.py`. See [speech evaluation](docs/speech-evaluation.md) for model and hardware notes.

## Privacy and safeguards

**Learning is off by default.** Say *“Enable learning”* to remember frequent app groups, music requests and selected context across restarts. Glyph can suggest corrections and routines after repeated successful requests. Say *“Forget learned preferences”* to erase learned counts and context. Separately approved routines and corrections remain.

Audio stays in memory. History holds the last ten commands for the session. Settings, routines, triggers, approved corrections and optional learned data live under `%LOCALAPPDATA%\DesktopAssistant` in readable files. Avoid saving passwords or sensitive text in routines.

Review prompts carefully, especially before closing windows, typing, unmuting Discord or changing power state. Speech can be misheard. Sequences stop when a step fails or its result cannot be verified. Windows focus restrictions, ambiguous windows and app UI changes can interrupt execution.

## Development

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[voice,test]"
.\.venv\Scripts\python.exe -m pytest -q
```

The automated suite uses test doubles for desktop actions. `.\.venv\Scripts\python.exe -m tests.windows_smoke` runs an optional Windows UI check with a temporary profile. Review live test scripts before running them because they can move windows or affect playback.

| Directory | Contents |
| --- | --- |
| `assistant/` | Overlay, speech, planning, action handlers, learning and automation |
| `tests/` | Regression tests and opt-in Windows checks |
| `benchmarks/` | Speech and model experiments, download scripts and results |
| `docs/` and `phases/` | User guides, design notes and implementation handoffs |

Virtual environments, downloaded models and recordings are excluded from Git.

[User guide](docs/user-guide.md) · [Command map](docs/command-map.md) · [Routines and recording](docs/V2-usage.md) · [Learning](phases/24-learning.md) · [Voice triggers](phases/25-automation.md) · [Architecture](V1-V2-architecture.md) · [Implementation notes](IMPLEMENTATION.md)
