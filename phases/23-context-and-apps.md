# Phases 7 and 8 · Context and app controls

Hold F8 for each request. Use Ctrl + Space → History to see the interpreted command and outcome. No browser extension, new model or API key is required.

## Phase 7 · Context and window layout

| Try saying | Behavior |
| --- | --- |
| Open Firefox and VS Code side by side | Launches or restores the pair and uses the first window's monitor. |
| Put Firefox and VS Code side by side | Arranges two existing windows, left to right. |
| Put them side by side | Uses the previous two-app group. |
| Move Firefox to monitor two | Moves the existing window to the second work area and keeps its size where possible. |
| Move that to my second monitor | Uses the last targeted window, falling back to the current window. “This” uses the current window. |
| Open Firefox but keep Discord in the background | Minimizes the existing Discord window, then opens Firefox. |
| Actually, do that with Steam instead | Applies the last verified single open, focus, minimize, maximize or close action to Steam. Closing requires approval. |
| Undo what you just did | Restores the last window layout, move, minimize or maximize if the windows are unchanged. Opening, closing, media and file actions cannot be reversed. |
| Close everything except Spotify | Proposes closing visible registered app windows besides Spotify. Review the listed names. No force quits or background process termination. |

The primary monitor is number one. Remaining displays are ordered by work area coordinates from left to right. This can differ from Windows Settings numbering. Layout commands require one matching window per app. The taskbar area is excluded. Some apps enforce a minimum size. Undo keeps one snapshot in memory and does not close apps launched for a layout.

The exception command requires visible excluded apps and a single window per app being closed. It ignores the assistant's own process. Multiple windows, replaced targets or more than 20 candidates require a narrower request. Only approve after checking the list.

## Phase 8 · App commands

| Try saying | Behavior |
| --- | --- |
| Play my Liked Songs and shuffle them | Opens Spotify's collection and looks for playlist playback and shuffle controls. |
| Find the tab where I was watching YouTube | Selects a unique matching Firefox tab by title. It cannot reconstruct closed tabs or viewing history. |
| Mute my microphone in Discord | Uses the Discord mic control. With Discord active, “mute my microphone” also works. Unmuting asks for approval. |
| Launch Deadlock through Steam | Checks for an installed Steam game in the local catalog. A game must be installed before launching. |
| Show my latest download | Requests selection of the newest completed file in Explorer using local creation time. |
| Open my most recently downloaded file | Asks before opening a text, PDF, common image, audio or video file. Other types are revealed in Explorer. |

The download picker ignores temporary and partial files and rechecks the selection after approval. Explorer selection is verified against the selected item. Opening a file in its default viewer remains unverified. Desktop app labels can vary by language and version. If verification fails, inspect the app before repeating the command.

## Verification

Run `python -m pytest` for regression tests and `python -m tests.speech_stress` for synthetic speech planning. `python -m tests.windows_stress` uses three disposable windows and moves focus. The Windows run covers real positioning and undo on one display. The second-display path has simulated coverage. See the live test notes below.

## Implementation references

- [PowerToys FancyZones](https://github.com/microsoft/PowerToys/blob/main/doc/devdocs/modules/fancyzones.md) informed monitor work areas and layout handling.
- [pywinauto UI Automation](https://github.com/pywinauto/pywinauto/blob/master/pywinauto/controls/uiawrapper.py) provides selection and state checks.
- [Spicetify Shuffle+](https://github.com/spicetify/cli/blob/main/Extensions/shuffle%2B.js) distinguishes collection playback from ordinary search. Glyph uses Spotify desktop controls.
- [Electron's Windows shell integration](https://github.com/electron/electron/blob/main/shell/common/platform_util_win.cc) informed Explorer selection.


## Live checks

Seven layouts passed on the installed Firefox, Discord, Steam and Spotify windows. Each split was measured and undone. Launching two apps for tiling no longer requires keyboard focus. Commands that send input still require the correct foreground window. Cold Steam startup now has a longer timeout. The game retest used a running Steam client.

| Request | Observed result |
| --- | --- |
| Place Firefox beside Spotify | Split verified |
| Tile Firefox and Steam horizontally | Split verified |
| Open Steam and Discord then put them side by side | Split verified |
| Take me to the Cobalt tab | Selected the unique disposable tab |
| Show the newest file in Downloads | Explorer selected the exact temporary file |
| Play my liked songs and shuffle them | Resumed paused playback and verified existing shuffle in the player bar |
| Launch an installed game through Steam | Game window appeared, focused and closed |

Steam launches require a valid license. Multi-monitor moves and enabling shuffle were tested with simulated controls. Discord's mute switch was tested outside calls and restored to its initial state.
