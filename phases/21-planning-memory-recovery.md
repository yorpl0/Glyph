# Local planning, follow-ups and recovery

Use F8 once per line or submit each command through Ctrl + Space. History shows the transcript, plan, results and timings.

## Phase 2 · Local planning

Direct commands and ordinary app lists still use the existing parser. In Balanced, Gaming or Performance mode, an unfamiliar window request involving two to four recognized apps can use local Qwen. Try this with Discord and Firefox running.

> Keep Discord out of sight with Firefox in front.

Review the proposed minimize and focus actions. Declining leaves both windows alone. The model can suggest opening, focusing, minimizing or maximizing each named app once. A missing or duplicate target invalidates the proposal. The assistant requires an identifiable window for each operation other than opening. Lightweight mode skips Qwen.

## Phase 3 · Session memory

| Say | Then try |
| --- | --- |
| Open Discord, Firefox and Spotify | Minimize the first two |
| Open Firefox | Go back to what I was doing |
| Close Discord | Bring it back |
| Set brightness to 30 | Actually make it fifty |
| Play some Drake | Actually play Hotline Bling instead |
| Turn it down a little | Volume up by 15 |

Relative volume commands read the current output level. The default change is ten percentage points. Explicit changes can be one to fifty points. The result stays within 0–100.

“Close everything I just opened” uses only newly visible, uniquely identified windows from the last verified launch batch. It excludes existing windows and requires approval. An app already running in the tray can still create a new visible window. “Close the first two” refers to list order and can include previously open apps.

Follow-ups work as separate requests. Clear history or restart to reset session memory. Saved routines, schedules and events do not update it.

## Phase 4 · Verification and recovery

A failed focus switch gets one more attempt if the original window still exists. A grouped launch shows available apps and reports missing ones. Explicit sequences stop on an unverified result. Glyph never automatically repeats a launch, close, click or typed input. Window identity uses the application, process ID and window handle. If a tracked window changed, name the app again.

## Implementation references

- [Home Assistant conversation state](https://github.com/home-assistant/core/blob/dev/homeassistant/components/conversation/chat_log.py) and [tool validation](https://github.com/home-assistant/core/blob/dev/homeassistant/helpers/llm.py) informed session scoping and constrained proposals.
- [browser-use action sequencing](https://github.com/browser-use/browser-use/blob/0.1.40/browser_use/agent/service.py#L592-L633) informed target checks between actions.
- [pywinauto timing helpers](https://github.com/pywinauto/pywinauto/blob/master/pywinauto/timings.py#L389) informed bounded retries.

Run `python -m pytest tests/test_session.py` for simulations and `python -m tests.windows_hybrid` for the local model and approval UI with simulated actions.

## Stress checks

Run these from the project virtual environment. Generated cases reuse templates and vary targets, ordering, list lengths and separators. They measure coverage of those combinations, not general speech accuracy.

| Command | Coverage |
| --- | --- |
| `python -m tests.stress_glyph` | 3,279 parser cases and 3,360 numbered follow-ups. Included in pytest. |
| `python -m tests.stress_glyph --model` | 104 local Qwen and rejection checks with the installed catalog and simulated windows. |
| `python -m tests.speech_stress` | 18 commands per installed SAPI voice. Compares the recognized plan against the typed plan without executing it. |
| `python -m tests.windows_stress` | Moves focus and manipulates three temporary Tk windows. Uses a simulated app registry and approval. |

Try “open Discord as well as Firefox”, “hide the first 2 apps” and “turn the volume down by twenty five”. Quote song titles containing “or” to distinguish them from alternative requests. Windows can refuse a background focus switch. Glyph reports the unverified result and stops dependent actions.
