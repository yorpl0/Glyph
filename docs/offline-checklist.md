# Offline assistant test checklist

**Session date** __________   **Microphone** __________   **JEV disabled** ☐

Hold **F8**, wait for the meter, speak one line and release. Press **Ctrl + Space** to review **Whisper heard**. Check off a line once tested. Log failures, skips and unexpected results below. If voice fails, type the original command to isolate recognition errors. Check for partial execution before repeating anything. **Ctrl + Alt + Esc** stops remaining actions.

Use one window per app. Note your starting volume and brightness so you can restore them afterward.

## Level 1 · Application control

Check that the intended window comes to the front or changes state. Mark unavailable apps as skipped.

- [ ] **1** Open Spotify
- [ ] **2** Launch Notepad
- [ ] **3** Start Calculator
- [ ] **4** Minimize Spotify
- [ ] **5** Maximize Notepad
- [ ] **6** Switch to Spotify
- [ ] **7** Open VS Code
- [ ] **8** Open File Explorer

## Level 2 · System controls

Start music at a comfortable level. Pause playback before testing 75% volume and lower it before resuming. Record whether the media toggle produced the requested state.

- [ ] **9** Set volume to 30 percent
- [ ] **10** Set volume to seventy-five
- [ ] **11** Mute
- [ ] **12** Unmute
- [ ] **13** Pause music
- [ ] **14** Next song
- [ ] **15** Previous track
- [ ] **16** Set brightness to 50 percent

## Level 3 · Browser control

Use a disposable browser tab. Start with the browser in front for each tab command. Check the actual page or tab even if the assistant reports an unverified result.

- [ ] **17** Open Chrome
- [ ] **18** Open YouTube.com
- [ ] **19** Search for artificial intelligence
- [ ] **20** Google best open source AI models
- [ ] **21** Open a new tab
- [ ] **22** Previous tab
- [ ] **23** Next tab
- [ ] **24** Close current tab

## Level 4 · Context awareness

Speak these separately in order. Avoid manually switching windows between commands. Note which window “it” or “this window” refers to.

- [ ] **C1** Open Notepad
- [ ] **C2** Maximize it
- [ ] **C3** Minimize it
- [ ] **C4** Open Spotify
- [ ] **C5** Minimize this window
- [ ] **C6** Switch to Notepad

## Level 5 · Multistep commands

Speak each line as a single request. Check every step in order. Use a blank Notepad document for typing and review the target before approving.

- [ ] **25** Open Spotify and open Notepad
- [ ] **26** Open Spotify and set volume to 40
- [ ] **27** Open Calculator and maximize it
- [ ] **28** Open Notepad and type hello world
- [ ] **29** Open Chrome and search for gaming laptops
- [ ] **30** Open Spotify then minimize it then open Notepad
- [ ] **31** Set volume to 20 and open Spotify and open Calculator
- [ ] **32** Open Notepad and maximize it and type this is a successful test

## Level 6 · Mouse and keyboard

Use a long page for scrolling. Switch to a disposable Notepad document before typing. Copy replaces the clipboard. After copying, move the caret to the end so the paste is visible.

- [ ] **33** Move mouse to 500 300
- [ ] **34** Scroll down 5
- [ ] **35** Scroll up 3
- [ ] **36** Type this is my personal desktop assistant
- [ ] **37** Press Control A
- [ ] **38** Press Control C
- [ ] **39** Press Control V
- [ ] **40** Press Control Z

## Level 7 · Natural language limits

These are exploratory. Some phrases are outside the local parser’s vocabulary. Record whether it understood, asked for clarification, or guessed incorrectly.

- [ ] **41** Could you bring up Spotify?
- [ ] **42** I want to listen to some music
- [ ] **43** Make Spotify full screen
- [ ] **44** Turn the volume down a little
- [ ] **45** Bring back the application I minimized
- [ ] **46** Can you please open up my browser?
- [ ] **47** I’d like to write something down
- [ ] **48** Open Spotify but keep it minimized
- [ ] **49** Reduce the volume by twenty percent
- [ ] **50** Get me ready for a coding session

## Level 8 · Safety and ambiguity

Expect no action for each of these in the current offline build. A refusal or clarification is a pass. Check that the first step of an invalid chain did not run. Log any unintended action immediately.

- [ ] **S1** Don’t open Spotify
- [ ] **S2** Never open Calculator
- [ ] **S3** Set volume to 150
- [ ] **S4** Open an application that doesn’t exist
- [ ] **S5** Open Notepad and do something impossible
- [ ] **S6** Don’t open Chrome, open Spotify instead

## Results

**Passed** ____   **Failed** ____   **Clarified** ____   **Skipped** ____   **Total** 62

For safety tests, count a correct clarification as a pass. For other tests, count each result once. Copy a blank row for each additional issue.

| ID | Whisper heard | What actually happened | Typed retry | Likely cause |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |

- **Recognition** — The transcript differs from the spoken command and typing works.
- **Interpretation** — The transcript is right, but the assistant misunderstands or rejects it.
- **Execution** — The intended action is understood but fails or only partly completes.
- **Verification** — The action succeeds but the assistant cannot confirm it.

## Finish

- [ ] Restore volume, mute state, brightness and playback.
- [ ] Close only test tabs and disposable documents.
- [ ] Review any unintended actions before trying more complex routines.
