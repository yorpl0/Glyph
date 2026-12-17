# Glyph user guide

See [personal learning](../phases/24-learning.md) and [voice routines and triggers](../phases/25-automation.md) for improvement phases 9 and 10. Learning defaults to off. Try **when I say writing mode, open Notepad and Firefox**, then **every morning at nine run writing mode**.

See the [spoken command map](command-map.md) for ways to combine actions, music and app names. An unfamiliar app name triggers a local catalog refresh before the assistant considers a spelling suggestion. Try “Put on some Drake and then pull up Firefox and Discord” or “Open Notepad, then maximize it and set volume to thirty percent.”

Double-click **Start Assistant.cmd** in this folder. Complete the [setup](../README.md#quick-start) before the first launch. You can also launch from PowerShell with `.\.venv\Scripts\python.exe -m assistant`. Only one instance runs per Windows session. Close the command bar with its X to exit.

| Control | Effect |
|---|---|
| Ctrl + Space | Bring up the command bar from the target window. Also ends recording a demonstration. |
| Enter | Submit the typed command. |
| Hold F8 | Record a short command, then release to transcribe locally. |
| Esc | Hide the bar or decline an approval. |
| Ctrl + Alt + Esc | Stop remaining work. It cannot reverse a completed action. |

Say the verb once for an app list. “Open Discord, Firefox and Spotify” starts the missing apps together and requests focus on Spotify. “Open Discord, then open Firefox” waits for Discord first. Lists also work with launch, start, bring up, pull up, fire up, minimize, hide, maximize, focus, switch to, and close.

Hold F8 once for a whole sequence, such as “Open browser and Notepad, then set volume to thirty percent” or “Play Drake, then close Discord and Firefox.” Browser means Firefox. Consecutive window closes share one confirmation listing all the apps. Apps without a visible window are skipped. Multiple matching windows for one app stop the group before anything closes. Put YouTube and web searches last. The assistant checks the plan before starting and stops if a step fails or cannot be verified.

The assistant starts hidden. Hold **F8** to show a transparent, click-through Glyph near the bottom of the active screen. The eye reacts to the microphone, the knot indicates processing, and moving lines indicate execution. The animation fades on completion. Press **Ctrl + Space** for the full result, transcript editing, typed commands, settings, and routines. Approval prompts still require an explicit decision.

While running, the assistant registers F8 as a Windows hotkey. If another program already owns it, the keyboard listener remains available as a fallback. Successful commands show a brief status without reopening the bar. If Windows declines a switch, dependent steps stop. Select the desired window before issuing a fresh command.

## Try it

Try **open Firefox and VS Code side by side**, then **undo what you just did**. The [context and app command guide](../phases/23-context-and-apps.md) covers layouts, monitor moves, close exceptions, Spotify, Firefox, Discord, Steam and Downloads.

Use the [62-command offline test checklist](offline-checklist.md) for direct commands and the [hybrid test guide](../phases/20-hybrid.md) for natural requests.

Try **open Discord, Firefox and Spotify**, then **minimize the first two** in a separate recording. See [local planning, follow-ups and recovery](../phases/21-planning-memory-recovery.md) for examples and limits. Clearing history also resets follow-up memory.

Press **Ctrl + Space → History** for the last 10 voice and typed commands in this session. Select a row for the raw transcript, interpreted actions, results, and timings. **Edit** copies a command into an empty input. **Retry** submits the original text immediately through the normal checks. **Clear history** removes the list and latest transcript. This history can include dictated text and search terms. It is held in memory and resets on exit.

Voice timing starts when capture detects F8 release. Mic startup and audio length are shown separately. **To dispatch** ends when the plan reaches the runner. **Total** includes execution and time spent in approval dialogs. Approval time is also shown separately and excluded from planning and execution.

### Personal corrections and speed

In **Ctrl + Space → History**, select a voice result such as “opens 45” and choose **Teach**. Enter “Open Spotify” or, for a misheard music request, “Play Blinding Lights”. Saving executes nothing. Future whole-phrase voice matches run that app or song automatically. Case, spacing and trailing sentence punctuation are ignored. History retains both transcripts. Typed commands are unchanged.

Corrections are kept separately in `%LOCALAPPDATA%\DesktopAssistant\voice-corrections.json`. To remove one, use **Teach** and submit a blank replacement. The mode settings also let you forget all saved corrections. Clearing history keeps saved corrections.

**Performance** starts local Qwen after speech warmup, using more memory while idle. **Balanced** loads Qwen on demand. See [speech and latency checks](../phases/22-speech-latency.md).

### Voice calibration

Press **Ctrl + Space → Calibrate**. Hold F8, wait for the input indicator, read the selected line, and release. The next prompt is selected automatically. Pick any line again to replace it. **Compare** works after one clip. Use all 30 for a broader comparison. Commands in this panel never run. Audio stays in memory and is discarded when the panel closes or a cancelled inference finishes.

Whisper Small, installed Whisper English and Turbo models, and Parakeet each receive the same recordings. Parakeet uses CPU. Whisper uses CUDA when available outside Gaming mode. Plans compare local rules with the expected actions, without running the LLM, routines or desktop actions. Exact text ignores case and punctuation. Word error rate counts insertions, deletions and substitutions. GPU memory is a device-wide snapshot after warmup. The best plan match count ranks first, with median recognition time breaking ties. Review the transcripts, select a model and choose **Apply** to save your choice. Closing without applying keeps your current settings.

Choose your microphone in the bar. The selection is saved per user in microphone.txt alongside routines. Hold F8, wait for the listening meter, speak, then release. A flat meter means the selected input is quiet. If a Bluetooth device was connected after launch, restart the assistant to refresh the device list.

Start with **open Notepad**. From a blank document, press Ctrl + Space and enter **type "bread and butter"**. Check the window and the exact text in the approval dialog. Allow once or deny. Do not change windows while input is in progress.

| Task | Examples |
|---|---|
| Apps | open Calculator · switch to Notepad · maximize it · minimize Chrome · close Paint |
| Chaining | open Notepad and type "bread and butter" |
| Web | open https://example.org · search for black tea · new tab · next tab · previous tab · close tab |
| Input | move mouse to 500 300 · scroll down 3 · click · press ctrl+s |
| Sound and display | set volume to 25 · mute · unmute · set brightness to 60 · next track |
| Power | shutdown · restart · sleep. These affect the actual PC after approval. |

Media play/pause is a toggle. Browser tabs use supported browser shortcuts. Browser navigation, scrolling, shortcuts and some clicks may only report dispatch. A sequence stops on an unverified effect to prevent accidental repetition. Brightness depends on monitor support. The command language is English. Use explicit names if multiple targets are plausible. A clarification asks for a fresh command.

## Configuration

Click **Balanced** on the command bar to choose a mode, switch speech engines, save app nicknames or refresh installed applications and games. The button shows the selected mode. The assistant now uses templates, spelling suggestions and a local Qwen fallback with approval. No API key is needed. Music uses the installed Spotify desktop app. Explicit YouTube or video requests use the default browser. If the assistant cannot identify a matching Play button it leaves Spotify open for manual selection.

Try **open Epic Games**, **play some Drake**, **play more by him** or **put Discord away**. See the [mode and command guide](../phases/20-hybrid.md) for limitations and test steps. On a fresh machine, follow the [Qwen setup notes](../benchmarks/README.md) and run **python benchmarks/download_speech.py** for the optional Parakeet and Moonshine recognizers. Model weights are downloaded separately.

Whisper small warms up in the background on the GPU, with CPU fallback. Wait for **CUDA ready** before your first F8 test. The displayed milliseconds measure transcription only. Gaming mode uses the CPU. Open **Balanced** to add up to 240 characters of comma-separated names or song titles to the Whisper vocabulary. Hints can improve spelling but may introduce false matches. The original transcript remains visible.

On a new Windows NVIDIA installation, install the optional CUDA dependency with `python -m pip install nvidia-cublas-cu12==12.9.2.10` in the virtual environment. The [speech benchmark](speech-evaluation.md) covers the alternative models. To override the defaults in PowerShell, run in this folder with the app closed.

```powershell
$env:ASSISTANT_LANGUAGE = "en"
$env:ASSISTANT_HINT = "Notepad, Chrome, VS Code."
.\.venv\Scripts\python.exe -m assistant
```

See the [speech evaluation](speech-evaluation.md) for measured latency, GPU options and limitations. Recordings are held in memory. Voice errors can trigger an unintended low-risk command. Keep consequential actions under review.

The built-in registry includes Notepad, Calculator, Paint, Explorer, Chrome, Edge, Firefox, Brave, VS Code, Spotify, Discord and Steam. Matching Start Menu shortcuts are used where available. For missing entries after refreshing, create `%LOCALAPPDATA%\DesktopAssistant\apps.json` and restart. Only add trusted local executables. Example:

```json
{"notepad":{"aliases":["my editor"]},"editor":{"process":"editor.exe","exe":"C:\\Tools\\editor.exe","aliases":["work editor"]}}
```

## Automation and testing

- [Routines, triggers and demonstration recording](V2-usage.md)
- [Implementation status and phase handoffs](../IMPLEMENTATION.md)
- [Architecture and research](../V1-V2-architecture.md)

### Fresh checkout on Windows

Tested with Python 3.12.4 including Tk. Within a new checkout, run the following from PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m assistant
```

Allow the first model download on a fresh machine. For typed mode without the speech packages, install the base project instead with `.\.venv\Scripts\python.exe -m pip install .`. Microphone permissions, a compatible input device and interactive unlocked Windows are needed for voice. Run at normal user privileges.

Automated tests use fake actions. Optional desktop checks are `python -m tests.windows_smoke` and `python -m tests.windows_input` from the project environment. The latter briefly creates its own Windows edit control. Activate that test window if Windows prevents foreground access. Leave the keyboard and mouse idle until the test closes it.
