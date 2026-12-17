# Windows assistant | V1 and V2 architecture decision

12 December 2026 · Source review and design only. No installation, desktop tests or API calls to Jev. Source links point to the branches reviewed and may change.

## Decision

One Python desktop application per signed-in Windows session. One small Tkinter overlay, one command queue, one worker that owns desktop actions. Use local matching for known phrases and hosted Jev for uncertain wording. Use the same ordered list of actions for a one-off request, saved routine, scheduled run or recorded demonstration.

The first end-to-end test is “Open Notepad and type ‘bread and butter’.” It tests sequencing, literal text, focus, feedback and cancellation. Repeat with Notepad already open, with two documents, and while switching to a different window. No wrong-window typing is acceptable.

## V1 — how one request works

1. Capture the previous foreground window **before** the command bar takes focus. Keyboard shortcut opens the bar. Push-to-talk records only while held using sounddevice. Transcribe locally with faster-whisper and send the same plain text as typed input. Show listening, interpreting, running, clarification and result states. Keep blocking calls off the [Tk event loop](https://docs.python.org/3/library/tkinter.html#threading-model).
2. Resolve explicit commands and aliases locally. Match the complete phrase. Never search for an action substring in “don't open Chrome.” Protect quoted text, URLs and search terms before splitting clauses. Treat everything after unquoted “type” as literal, or ask if ambiguous.
3. For unclear wording, offer Jev a short list of supported actions or targets plus clarify and unsupported. Use the [TypeSafe API](https://api.typesafe.ai/docs) for choices, including multiple questions in one call when independent. Extract numbers, URLs and literal text locally. Send placeholders for private text and only relevant aliases. No screenshots, audio, clipboard, full app list or raw window titles. Keep the API key outside configuration files. On timeout, continue supporting explicit local commands.
4. Validate every step before starting. Each action is a name and checked arguments. A small Python dictionary maps names to functions and approval requirements. Resolve “it” from the last verified target in the current session, ask on conflict with the active window. Scheduled runs cannot inherit conversational context.
5. Run in order. Resolve the intended window, wait for readiness, check focus immediately before input and stop on changes. Verify the expected result when observable. Distinguish success, dispatched but unverified, failure and cancellation. If a later step depends on an unverified outcome, stop. Report any completed steps. No automatic repeat after uncertain effects.
6. Keep emergency stop independent of the queue. Set a shared cancellation flag, discard pending steps, release held keys and ignore late model replies. Use short interruptible waits and bounded network calls. Stop cannot reverse an action already dispatched. Require explicit approval for power changes, potential data loss, submissions and sensitive shortcuts. Never force-close unsaved work.

### Small implementation surface

| File | Responsibility |
|---|---|
| app.py | Tkinter overlay, hotkeys, status, queue and cancellation |
| voice.py | Push-to-talk audio and transcription |
| commands.py | Exact phrases, app aliases, Jev choices, validation and session context |
| runner.py | Ordered steps, approvals, waits, checks and results |
| actions.py | Windows operations, browser shortcuts, pointer and keyboard |
| routines.py (V2) | Load saved lists, check triggers and submit through the existing queue |

Use pywinauto and Win32 for windows, launch or focus, minimize, maximize, switch and graceful close. Use pynput for pointer movement, clicks, scroll, shortcuts and literal typing. Prefer named controls over coordinates. Use pycaw for sound, media keys for playback, screen-brightness-control where supported, and fixed Windows power operations. Never run a shell string from a transcript or model.

Open validated HTTP(S) URLs and encoded search queries through Python webbrowser. Restrict tab hotkeys to a verified browser window. Opening a search and controlling the result page are different tasks. For “play the first result,” use a dedicated Playwright session and a tested site-specific locator when that workflow is added. Do not assume control of existing personal tabs.

## V2 — intelligent automation

Example of a saved routine. The trigger only submits work. It never controls the desktop itself.

```json
{
  "name": "coding mode",
  "steps": [
    {"action": "launch_group", "apps": ["vscode", "spotify"]},
    {"action": "focus", "app": "vscode"}
  ]
}
```

| Capability | Minimal implementation |
|---|---|
| Custom commands and chaining | Preview and save an already validated sequence under a name in a local JSON file. Replay without Jev. |
| Conditions | Allow a small set of predicates such as app_running and file_exists. Check at execution time. No arbitrary expressions. |
| Scheduled commands | Save a due time and routine name. Check due times with the existing UI timer. Skip expired runs after sleep or restart and show missed runs. |
| Event triggers | Start with process transitions and selected-folder changes. Use watchdog for files. A file creation alone does not prove a finished download. Check a final rename and stable size for supported browsers. |
| Parallel execution | Start independent applications without waiting between launches, then check readiness individually. Set final focus explicitly. Never interleave keyboard or mouse steps. |
| Teach by demonstration | Start and stop recording explicitly in a selected window. Capture identifiable control clicks and shortcuts, collapse repeated events, ask for text parameters, preview and save. Skip password fields and unsupported controls. No background typing log. |

Prevent overlapping runs and duplicate triggers. When the desktop is locked or a triggered action needs approval, defer for review or expire it. A saved routine cannot bypass confirmation. For V2 the app must be open. No Windows service or unattended login.

## Source review

The following are source-level references for design decisions, not a list of packages to install. Use released public APIs and pin versions after a Windows smoke test.

| Project and implementation | What carries over |
|---|---|
| [Hey Jev](https://github.com/henryklunaris/hey-jev/blob/main/siri.py#L500-L546) | decide routes unclear requests and split_actions asks about first and second actions. Keep clarification. Avoid its fallback to a partial command if splitting fails. |
| [Jev Voice Computer Use](https://github.com/Ayushmaniar/jev-voice-computer-use/blob/main/voice_control/goal.py#L652-L756) | The loop checks cancellation, silent clicks and repeated actions. Adopt stop checks. Skip repeated inference for a known sequence. |
| [Jev Voice dictation](https://github.com/Ayushmaniar/jev-voice-computer-use/blob/main/voice_control/core.py#L480-L505) | Keep literal dictation separate from commands. Quoted words like “and then” must survive parsing. |
| [jev-windows runner](https://github.com/Yzywil/jev-windows/blob/main/src/jev_windows/runner.py#L146-L172) | Re-observe after approval and report unknown if readback fails. Never blindly repeat a click or typed text. |
| [jev-windows provider](https://github.com/Yzywil/jev-windows/blob/main/src/jev_windows/provider.py#L68-L87) | Reject answers outside the supplied choices. Confidence is distinct from a choice probability. |
| [Microsoft UFO](https://github.com/microsoft/UFO/blob/main/ufo/agents/processors/app_agent_processor.py#L86-L111) | Observe, decide, act, update context. Reuse that order without screenshot capture, multiple agents or strategy classes. |
| [Windows-MCP](https://github.com/CursorTouch/Windows-MCP/blob/main/src/windows_mcp/tools/app.py#L42-L65) | Separate executable and arguments, launch without a shell. Use this pattern for known executables. Skip the MCP server. |
| [Flow Launcher](https://github.com/Flow-Launcher/Flow.Launcher/blob/dev/Plugins/Flow.Launcher.Plugin.Program/Programs/Win32.cs#L493-L516) | Deduplicate Start Menu entries. Start with selected shortcuts and explicit aliases. Add packaged app IDs for Store apps. |
| [pywinauto](https://github.com/pywinauto/pywinauto/blob/master/pywinauto/base_application.py#L338-L403) | Wait on window state with a timeout. Use accessible identifiers and scope every lookup to the target window. |
| [pynput](https://github.com/moses-palmer/pynput/blob/master/lib/pynput/keyboard/__init__.py#L178-L249) | Press and release state supports push-to-talk and a stop chord. Callbacks only set flags or enqueue events. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py#L780-L830) | Reuse one model for short recordings. Enable voice activity detection and discard silence. Test CPU first, GPU only if needed. |
| [pycaw](https://github.com/AndreMiras/pycaw/blob/main/pycaw/utils.py#L65-L104) | Use the Windows endpoint volume interface to read and set volume and mute. |
| [screen-brightness-control](https://github.com/Crozzers/screen_brightness_control/blob/main/screen_brightness_control/windows.py#L199-L245) | WMI and VCP cover different displays. Check support before offering brightness and report unavailable monitors. |
| [Playwright](https://github.com/microsoft/playwright-python/blob/main/playwright/_impl/locator.py#L210-L228) | Strict locator targeting helps with page controls. Add only for workflows needing web content in a managed browser session. |
| [Home Assistant](https://github.com/home-assistant/core/blob/dev/homeassistant/helpers/script.py#L968-L988) | Explicit parallel groups collect branch results. Borrow the concept for independent launches. Keep desktop input sequential. |
| [APScheduler](https://github.com/agronholm/apscheduler/blob/master/src/apscheduler/_schedulers/async_.py#L312-L343) | A late job needs an expiry policy. Keep simple timers in the app. Consider this library for calendars and recurring schedules. |
| [watchdog](https://github.com/gorakhargosh/watchdog/blob/master/src/watchdog/observers/api.py#L60-L72) | The queue suppresses consecutive identical events. Also deduplicate by routine and path since one file can produce different events. |
| [Pywinauto Recorder](https://github.com/beuaaa/pywinauto_recorder/blob/master/pywinauto_recorder/recorder.py#L261-L292) | Compress recorded input into meaningful operations. Save reviewed action data instead of generating executable Python. |
| [GLiNER2](https://github.com/fastino-ai/GLiNER2/blob/main/gliner2/inference/runtime.py#L2293-L2343) | Local classification is an alternative if offline paraphrases become a requirement. Leave it out while using Jev. |

[Microsoft Power Automate recorder](https://learn.microsoft.com/en-us/power-automate/desktop-flows/recording-flow) also illustrates converting demonstrations into editable actions. The recorder should come last because it depends on reliable target identification and replay.

## Build order and acceptance

1. Typed commands, app switching and verified Notepad typing. Test ambiguity, negation, focus loss and emergency stop.
2. Add push-to-talk, Jev and remaining V1 operations. Test silence, offline mode, malformed choices, unsupported monitors, confirmation denial and interrupted sequences.
3. Save and replay routines. Verify identical behavior for direct and saved actions, including required approvals. Add conditions, timers, events and grouped launches. Test duplicate events and resume from sleep.
4. Add guided recording and targeted browser workflows. Replay after moving or resizing the window. If a control disappears or matches twice, stop and identify the failed step.

Defer a database, general-purpose agent loop, local decision model, plugin system, web server and screenshot analysis until a concrete workflow requires them.
