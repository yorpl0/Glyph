# Windows desktop assistant implementation plan

See [personal learning](phases/24-learning.md) and [voice routines and triggers](phases/25-automation.md) for improvement phases 9 and 10. Learning defaults to off. Try **when I say writing mode, open Notepad and Firefox**, then **every morning at nine run writing mode**.

**Start here.** Scope covers the agreed V1 desktop assistant and V2 intelligent automation. The original 19 phases have code and handoff records. [Phase 20](phases/20-hybrid.md) supersedes the earlier provider choices with local templates, Qwen, app discovery and media tools. See [verification](#verification) for the limits of the current build and [README](README.md) to run it. The [architecture review](V1-V2-architecture.md) and [research notes](desktop-assistant-research.md) explain the design choices. The smaller files below divide the original six responsibilities among agents within one Python application.

## Assigning work

Give each agent this guide and one linked handoff. Numbers identify ownership and release order. They do not impose a serial build. Agents can write fixtures and isolated modules immediately against the draft interfaces below. Phase 01 publishes the common types first. Use test doubles until real collaborators land.

| Wave | Agents that can work together | Exit |
|---|---|---|
| A | 01 publishes types. 02–11 and 13–18 can design tests with stubs. 12 and 19 can prepare their integration tests. | Contract imports and sample fixtures pass. |
| B | 02–11 and 13–18 implement in parallel. Use 07 before live browser and recorder tests, 05 before real grouped launches, 11 before routine validation and 13 before persistence integration. | Each owner reports isolated results and missing real dependencies. |
| C | 12 assembles V1 while V2 owners finish isolated work. | V1 acceptance recorded, including any unverified hardware checks. |
| D | 19 assembles V2 after V1 and 13–18. | Both suites and hand-operated checks reported. |

**To dispatch an agent**, send “Read IMPLEMENTATION.md and your assigned phase file. Implement only your owned files and tests. Use the documented contracts, record verification and unresolved issues in your phase file, then hand off.”

## Phase index

| Phase | Assignment | Real integration needs |
|---|---|---|
| V1 · 01 | [Shared types and test fixtures](phases/01-foundation.md) | None |
| V1 · 02 | [Command bar and feedback](phases/02-overlay.md) | 01 |
| V1 · 03 | [Independent speech recognition experiment](phases/03-speech.md) | 01 |
| V1 · 04 | [Microphone and global shortcuts](phases/04-capture.md) | 01 |
| V1 · 05 | [Application discovery and window control](phases/05-apps.md) | 01 |
| V1 · 06 | [Volume, brightness, media and power](phases/06-system.md) | 01 |
| V1 · 07 | [Mouse and keyboard actions](phases/07-input.md) | 01 |
| V1 · 08 | [Websites, searches and tabs](phases/08-browser.md) | 01, 07 |
| V1 · 09 | [Local commands and session context](phases/09-router.md) | 01 |
| V1 · 10 | [Bounded Jev decisions](phases/10-jev.md) | 01 |
| V1 · 11 | [Validation, approvals and execution](phases/11-runner.md) | 01 |
| V1 · 12 | [V1 assembly and release checks](phases/12-integration.md) | 01–11 |
| V2 · 13 | [Named routines and command chaining](phases/13-routines.md) | 01, 11 |
| V2 · 14 | [Conditional execution](phases/14-conditions.md) | 01, 11 |
| V2 · 15 | [Timers and scheduled commands](phases/15-schedules.md) | 01, 13 |
| V2 · 16 | [Application and file triggers](phases/16-events.md) | 01, 13 |
| V2 · 17 | [Independent application launches](phases/17-parallel.md) | 01, 05 |
| V2 · 18 | [Teach by demonstration](phases/18-recorder.md) | 01, 07, 13 |
| V2 · 19 | [V2 assembly and release checks](phases/19-release.md) | 12–18 |

## Shared rules

- Use Python 3.11 on Windows as the initial target. One Tkinter app, one command queue and one worker owning desktop operations. Callbacks enqueue work. Stop directly sets a threading.Event and invalidates the active request. Tk stays on the main thread.
- Only 01 edits shared contracts, project dependencies and test support. Request additions in the owning phase file. Only 12 wires V1. Only 19 rewires V2 after handoff. The coordinator maintains this guide and reconciles changes before integration. Agents update only their own phase notes. Never create placeholder production files for other agents.
- Each owner supplies deterministic pytest tests. Fake the desktop, network, model, microphone, clock and power adapter by default. Mark hardware checks separately. No real power transitions, external submissions or API spending during automated tests. Use temporary directories and disposable windows.
- Keep runtime files under %LOCALAPPDATA%/DesktopAssistant. Use TYPESAFE_API_KEY from the environment. Do not commit credentials, recordings, transcripts, personal paths or screenshots. Persist only reviewed configuration, routines and triggers.
- If the interface blocks work, document the precise change for 01 and proceed against a local test double. Avoid extra services, databases, plugin frameworks and independent model servers.

## Interfaces to freeze in phase 01

Use plain dataclasses, dictionaries and callables. Signatures below describe the shared boundary. Internal helpers stay private. Each phase file adds its specific behavior.

| Value | Representation |
|---|---|
| Audio | Mono 16 kHz signed 16-bit little-endian PCM bytes. Empty audio produces no command. |
| Target | Target(hwnd: int, pid: int, app: str). Runtime only. Verify identity and focused control before input. |
| Context | Context(request_id: str, source: str, active: Target or None, last: Target or None, stop: threading.Event). Sources are text, voice, routine, schedule, event. A fresh stop flag per run. |
| Step and Plan | Step is a flat JSON object with action and arguments. Plan is an object with steps, an ordered array of 1–20 steps, counting both conditional branches. |
| Decision | Decision(kind, plan=None, message="", options=()). Kinds are ready, clarify, unsupported, cancelled. Only ready may run. |
| Result | Result(status, message, target=None). Status is verified, unverified, failed, cancelled or denied. Return a list of results in dispatch order. Stop on the first non-verified result. |
| UI event | emit(request_id, state, message) with listening, interpreting, running, clarify, approval or done. Ignore stale events. approve(request_id, step_index, summary) returns bool, default deny on close, stop or timeout. |

### Calls between owners

- 02 provides Overlay(on_text, on_cancel, foreground), with show(), emit(...), approve(...) and mainloop(). on_text(text, active) submits a request. Approval waits only on the worker. Recheck target after the overlay returns focus.
- 04 provides Capture(on_audio, on_show, on_stop, on_listening) with start() and close(). on_audio(pcm) delivers bytes. 12 snapshots foreground on push-to-talk start. 03 provides transcribe(pcm, stop) returning str. No other phase imports an STT engine. To replace it, inject another callable with the same signature.
- 05 provides foreground(), targets(app), aliases(), launch(app) and ready(app). Return Target or None, list of Target, alias-to-list-of-IDs mapping, None on successful dispatch and bool respectively. 07 provides shortcut(keys, target, stop) returning Result.
- 09 provides route(text, ctx, aliases, lookup, choose) returning Decision. 10 provides choose(redacted_text, choices, stop) returning a supplied ID, clarify or unsupported. choices maps ID to safe description. 09 creates complete candidate steps locally. Never send literal dictation, URL parameters, full registries, raw window titles, audio or clipboard contents. A failed choice never dispatches.
- 11 provides validate(plan, handlers) raising ValueError on invalid plans and run(plan, ctx, handlers, approve, emit) returning list[Result]. Each action module exports HANDLERS mapping action names to handler(step, ctx) returning Result. Bind adapter dependencies at assembly or use private replaceable helpers. 11 owns argument validation and approval policy. 19 adds V2 validation hooks at integration.
- 13 provides save(name, plan), lookup(name) returning a plan copy or None, names() and delete(name). Store { "version": 1, "routines": { "coding mode": { "steps": [{"action":"open_app","app":"vscode"}] } } } with actual nonempty plans only. V1 lookup always returns None.
- 14 provides validate_condition(condition) and evaluate(condition) returning bool or raising on unknown state. 15 and 16 accept submit(name, source, trigger_id) returning bool and expose close(). 15 also exposes tick(now_utc). 16 exposes start(). 18 provides start(target), stop() returning a draft plan and discard(). Only 19 connects these to the UI.

### Action vocabulary

Only the following names and argument keys are valid. Optional target app defaults to the bound foreground target in interactive input. Require an explicit persistent app for saved input steps. Re-resolve after launch and fail on ambiguity. Never persist raw handles.

| Owner | Actions and fields |
|---|---|
| 05 | open_app, focus, minimize, maximize, close_app each take app (registered ID). |
| 06 | set_volume(value), set_brightness(value), mute(enabled), media(key), power(mode). Integers 0–100, boolean mute, media play_pause/next/previous, power shutdown/restart/sleep. |
| 07 | move(x,y), click(button, selector optional), scroll(amount), type_text(text), shortcut(keys). Optional app on each. Button left/right/middle. Selector uses control_type and auto_id or name. Keys are an approved string array. |
| 08 | open_url(url), search_web(query), tab(operation). Tab operations new/next/previous/close require a verified browser. |
| 14 | if(condition, then, else) with step arrays, one level only. Condition is {"kind":"app_running","app":"spotify"} or {"kind":"file_exists","path":"..."}. |
| 17 | launch_group(apps) with distinct registered IDs. Independent launches only. |

Example shared fixture for V1 and V2

```json
{"steps":[{"action":"open_app","app":"notepad"},{"action":"type_text","app":"notepad","text":"bread and butter"}]}
```

Confirm power, potentially destructive actions, closing apps or tabs, submissions, sensitive shortcuts and unclear click effects. Deny unknown operations and arbitrary shell commands. Never retry an uncertain effect. A scheduled or recorded action uses the same checks. Skip locked or busy desktop triggers with a visible reason. Suppress duplicate triggers. Stop cannot undo completed effects.

## Release checks

| Scope | Evidence required |
|---|---|
| V1 input and interpretation | Typed and push-to-talk commands reach the same router. Known phrases work offline. A fake speech replacement works. Silence does nothing. Negation, ambiguity and an unsupported second clause cause no partial execution. |
| V1 execution | Open Notepad and type “bread and butter” exactly once. Repeat with two windows and with focus stolen. Exercise all window operations, volume, brightness capability detection, media, mocked power, browser URLs/search/tabs, pointer, scrolling and shortcuts. |
| V1 interaction | “Minimize it” uses verified context or asks. The overlay reports progress, failure and cancellation. Denial, stop during a held key and late model output cannot cause further actions. |
| V2 routines | Save a chained routine, restart and run offline. Exercise both conditional branches and simultaneous application startup with deterministic final focus. |
| V2 triggers and teaching | Exercise a due and expired schedule, process transition, completed download, duplicate event, recorder review and replay after moving a window. Repeat V1 checks. |

Record actual commands, results, skips and unresolved failures. A mock pass is separate from a hardware pass. No release claim until its required checks are accounted for.

## Verification

12 December 2026 · Installed in the project .venv on Windows with Python 3.12.4. All 19 implementation phases have been integrated. Tests are scoped below.

| Check | Observed result |
|---|---|
| python -m pytest -q | 141 passed across unit and integration tests. Fake adapters cover consequential operations. |
| python -m pip check | No broken requirements. |
| python -m tests.windows_smoke | Real Tk bar, edited routine preview and save, negative command, main loop, timer and clean exit passed. Temporary runtime data and inactive hotkeys. |
| python -m tests.windows_input | Actual Windows Edit control received “bread and butter” exactly once after test approval. Readback verified it. Windows sometimes required explicit foreground activation. The test asserts ownership before sending input. |
| Speech | [Synthetic CPU trial](docs/speech-evaluation.md) reached 8/8 on familiar English examples with hints, warm median 1847 ms. Automatic language reached 7/8. The 500 ms latency goal is unmet. |
| Automation | Eight V2 integration tests used a simulated desktop. A local file watcher also detected one completed temporary-file rename. |

The app uses a small explicit app registry, configurable aliases and reviewed action lists. Jev is optional for constrained app paraphrases. The live paid provider, personal microphone, GPU speech, Notepad-specific session, full recorder replay, browser and monitor variations, and real power operations have not been verified. The implementation is ready for personal trial. It has no unattended Windows service or open-ended computer-use agent.
