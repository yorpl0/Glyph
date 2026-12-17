# Spoken command map

Use one F8 recording for a sequence. The same phrases work in the command bar. The examples below show where a phrase starts and ends, what gets looked up, and what happens if the match is uncertain.

| Intent | Examples | How it resolves |
|---|---|---|
| Music | Play some Drake · Put on some Drake · I'd like to listen to Drake · Play One Dance by Drake | Spotify artist, title, or title and artist |
| Title containing action words | Play “Shut Up and Dance” then open Firefox | Quoted text is one title. Ordinary conjunctions inside titles are preserved. |
| Games | Play Rocket League · Launch Rocket League | Installed game name. Use open or launch for other applications. |
| Open | Open, launch, start, bring up, pull up, load, fire up, run, boot up | Installed app, game or user nickname. Saved routines retain priority. |
| Focus | Switch to, switch over to, focus on, go back to | One running window per app |
| Window size | Minimize, hide, minimise, maximize, maximise, make Firefox bigger | Existing windows |
| Close | Close, quit, exit, close down | Close windows normally with confirmation. Consecutive closes share a prompt. |
| Levels | Set volume to 30 percent · Turn the volume down to 25 · Set brightness to fifty | Absolute levels from zero to 100 |
| Search and dictation | Search for bread and butter · Type “open Firefox” | Literal text. Quote the text to continue with another command. |
| Connectors | and, then, and then, after that, followed by, also, commas, sentence breaks | Ordered steps. Use explicit connectors for ambiguous phrases. |
| Lists | Open Discord, Firefox and Spotify · Hide Firefox and Discord | A single verb carries across registered names. Open lists launch together. |
| Follow-ups within a command | Open Notepad then maximize it | The previous named window |
| Mixed requests | Play some Drake and then open Firefox and Discord, then set volume to 30 | Resolve the whole plan first. Wait for playback to start before launching apps. |
| Ambiguity | Open A or B · Don't open A · Open an unknown app | No arbitrary choice. Rephrase or confirm a proposed match. |

The runner verifies each step and stops if a result cannot be verified. Put web searches and YouTube requests last. Never rely on guessing which of several matching windows to close. A program that closes to the tray may keep running.

## Discovery

The catalog combines configured apps, Windows Start menu and desktop shortcuts, registered AppsFolder entries, App Paths, and Steam and Epic manifests. New names can trigger a local rescan before fuzzy matching. **Ctrl + Space → Balanced (or your current mode) → Refresh apps** forces a rescan. The target dropdown lists the available app IDs. Use a nickname for an awkward name.

Discovery is limited to launchable registrations. Shortcuts to scripts, arbitrary launch arguments, setup and removal tools, documents, and web links are not general app targets. Portable programs with no registration can be added through a direct executable shortcut in the Start menu. A launcher or hosted app may open successfully without exposing a verifiable window.
