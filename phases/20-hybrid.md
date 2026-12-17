# Phase 20 · Hybrid desktop assistant

The Windows build uses the existing parser first. Templates and RapidFuzz handle common paraphrases and typos. Only unresolved eligible clauses reach Qwen3 4B Q4_K_M through a private loopback llama.cpp server. A random key protects each session. No GPT, JEV or GLiNER calls are required. Earlier provider experiments remain available for regression testing.

The app checks Qwen’s action vocabulary, requires the target to occur in the request, resolves app names locally and asks for approval before the existing runner executes the plan. This is a review aid. It can misunderstand conditional wording or intent. Always check the proposed steps.

## Controls and test checklist

Click **Balanced** in the command bar to open settings. Its label follows the selected mode.

| Mode | Behaviour |
|---|---|
| Balanced | Load on demand, unload after five idle minutes or before directly launching an indexed game. Use CPU when an indexed game is the active target. |
| Gaming | Run on four CPU threads. Release after five idle minutes. |
| Lightweight | Direct commands, templates and suggested matches only. |
| Performance | Keep Qwen loaded after first use until the mode changes or the app exits. |

- [ ] Select your headset and hold F8. Check the transcript before correcting it with Edit.
- [ ] Try **open Epic Games**. To update the catalog, click **Refresh apps** in settings. The index checks Start menu and desktop shortcuts, packaged apps and Steam and Epic installation metadata. Shortcuts with arbitrary arguments are skipped. Some packaged apps and games may open without a verifiable window.
- [ ] Try **open Deadlock** only if installed. A missing title should prompt clarification. Automated tests use a sample manifest.
- [ ] Add a nickname by typing a phrase, choosing an app ID and saving. To remove it, select the phrase, clear its target and save. Settings persist under %LOCALAPPDATA%\DesktopAssistant\preferences.json.
- [ ] Try **open Spotifi** and deny the correction. **Opens 45** still requires approval for the known voice correction.
- [ ] Try **put Discord away**. Review the proposed minimize action. Qwen may take several seconds to start. Use Ctrl + Alt + Esc to cancel.
- [ ] Try **play some Drake**. Music uses the Spotify desktop app. **Play Strokes on Spotify** searches for Strokes and can match The Strokes. **Play music** resumes the current Spotify track. **Play more by him** repeats the last Spotify music query in this session and can replay the same track. **Search Spotify for Drake** opens results only. The assistant uses the English desktop client’s accessible search results and player controls. If no matching control is available, choose Play in Spotify. There is no YouTube fallback for music.
- [ ] Say **play God's Plan** or type **play "One Dance"**. Add **by Drake** to narrow a title by artist. The assistant prioritizes matching song rows, checks the active player and leaves unmatched searches open. Check the transcript if the wrong title appears.
- [ ] Try **search YouTube for guitar lessons** or **watch guitar lessons on YouTube**. The former opens results. The latter asks the browser to play the first result. If metadata lookup fails, the assistant opens search results. Browser autoplay settings, sign-in requirements and result quality affect playback.
- [ ] Give media requests separately. Music queries go to Spotify. Video requests go to YouTube. No audio is sent to an AI service.

## Verification

Run the unit suite and the optional Windows checks from the project environment. Close the live app before the startup smoke test. The hybrid smoke test needs the real model but simulates desktop actions.

    python -m pytest -q
    python -m tests.windows_smoke
    python -m tests.windows_hybrid

The speech comparison uses ten English commands read by two Windows voices. Scores ignore case, punctuation and spacing. These CPU tests measure synthetic speech, not performance with the user's microphone.

| Recognizer | Exact matches | Warm median |
|---|---:|---:|
| Whisper small with hints | 18/20 | 2375 ms |
| Parakeet TDT v3 int8 | 16/20 | 250 ms |
| Moonshine Base English int8 | 15/20 | 94 ms |

Run these commands to repeat the comparison. The speech download and Qwen installation are only needed on a fresh machine. See [Qwen setup](../benchmarks/README.md) for runtime paths.

    python benchmarks/download_speech.py
    python -m benchmarks.voice_trial generate
    python -m benchmarks.voice_trial small
    python -m benchmarks.voice_trial parakeet
    python -m benchmarks.voice_trial moonshine

The modules are assistant/discovery.py, hybrid.py, qwen.py, preferences.py, speech.py and actions/media.py. The direct parser, scheduler, capture and execution engine remain shared. No game frame rate test or live microphone trial is implied.
