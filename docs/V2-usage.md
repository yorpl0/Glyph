# Routines and automation

Open **Routines**. Use a distinctive name like “writing mode”. Enter “open Notepad and type \"Draft\"” and click **Preview**. Inspect the steps before saving. Edit the displayed JSON for finer control. The preview uses local phrases only. **Run saved** executes the stored version. You can also type or say “writing mode” or “run writing mode”.

The editor can load a condition example and a parallel launch example. Each replaces the current draft. A routine can have at most 20 steps including both branches and cannot call another routine. Use explicit app IDs in saved input steps or precede them with an unambiguous open or focus action.

```json
{
  "steps": [
    {"action":"launch_group","apps":["notepad","calculator"]},
    {"action":"focus","app":"notepad"},
    {"action":"type_text","app":"notepad","text":"Draft"}
  ]
}
```

Parallel groups start apps independently and wait for all windows. Only one action may control input at a time. A condition checks for an open application window or a local file at execution time. Nested conditions are unsupported. See the [action vocabulary](../IMPLEMENTATION.md#action-vocabulary).

## Triggers

Choose a saved routine, a trigger type and a value. Click **Add**, review, then close the routine editor to enable runs. Leave the assistant running and desktop unlocked.

- **Timer** accepts a delay like 5m, 2h or 30s, or a local timestamp such as 2027-01-05 16:30. One-shot timers survive restarts. Runs over 60 seconds late expire. Remove a timer to cancel it.
- **Process** expects an executable name like notepad.exe. The watcher detects a transition from absent to present after baseline sampling. Very short processes may be missed.
- **Download** expects an existing absolute folder path. A temporary file with a supported suffix (.part, .tmp, .download or .crdownload) must be renamed within the folder and stabilize. Direct writes and downloads using other patterns may not trigger.

Select a trigger to disable or remove it. Busy or locked sessions skip triggers. Scheduled or event runs have no prior conversation or foreground target. Open or focus the desired app explicitly. Approvals expire after 60 seconds. “Submitted” means accepted by the queue. Check action results in the bar.

## Record a demonstration

1. Focus one supported window, press Ctrl + Space, choose **Routines** and **Record**, then approve recording.
2. Demonstrate identifiable controls, scrolling and supported Ctrl shortcuts. Raw typing is excluded. Unsupported controls and focus changes can pause recording.
3. Press Ctrl + Space to finish. Review the draft and add any literal text steps manually. Name and save it. Closing the editor without saving discards the draft.
4. Replay with the same application in front, or prepend a focus action. If the target cannot be verified the routine stops.

Data lives in local JSON files under %LOCALAPPDATA%/DesktopAssistant. Saved text is readable there. Avoid including passwords or confidential data. Deleting a routine through the editor also removes its triggers.
