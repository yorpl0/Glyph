# Improvement phase 10 · Voice routines and triggers

Use F8 or Ctrl + Space. Check the proposed steps and confirm to save. Creation does not execute the actions. The ordinary runner still asks before closing windows.

| Say | Effect |
|---|---|
| When I say gaming mode, launch Steam, close Firefox and lower the volume | Save a routine. Say **gaming mode** to run it. Volume goes down ten points if earlier steps succeed. |
| Change routine gaming mode to open Steam and Discord | Replace the plan for every trigger that uses it |
| Remember that writing mode means open Notepad and Firefox | Create a named app group |
| Every morning at nine run writing mode | Attach a daily trigger in Windows local time |
| Move automation writing mode to 10:30 | Change its daily time |
| Whenever my headphones connect, open Spotify | Create **headphones connected** |
| When I launch Firefox, open Notepad | Create **on firefox** |
| When I launch a game, minimize everything else | Create **on game launch** and minimize registered non-game windows only while a recognized game is visible |
| Pause automation headphones connected | Disable this trigger |
| Enable automation headphones connected | Re-enable it and take a fresh baseline |
| Remove automation headphones connected | Remove the trigger and keep the routine |

Use **Ctrl + Space → Routines** to inspect, edit or remove saved plans and rules. Select a rule there if multiple triggers share a routine. The editor accepts Daily with HH:MM, App with a registered ID or * for games, and Headphones with a blank value. Choose a name distinct from built-in commands.

The voice compiler uses the local lightweight planner and rejects guesses and unsupported actions. Use explicit app, window, music, volume or brightness steps. No raw scripts or nested routine execution.

Glyph must be running. Daily rules attempt once on the matching local minute, persist the date before submission and skip missed times. Locked or busy desktops can skip triggers. App events during a personal command wait for it to finish and are discarded on cancellation. Watchers poll about once per second only for enabled trigger types. App visibility means a registered top-level window exists, including minimized windows. Short transitions can be missed. Headphone detection covers active Windows playback endpoints named headphones, headset, buds or AirPods. It can include virtual devices and is not paired to a specific model.

The event watcher uses previous and current states like [Home Assistant](https://github.com/home-assistant/core/blob/dev/homeassistant/components/homeassistant/triggers/state.py) and enumerates playback endpoints with [pycaw](https://github.com/AndreMiras/pycaw/blob/main/pycaw/utils.py). Startup seeds the current state. No additional service is required.

Run `.venv\Scripts\python.exe -m pytest tests/test_personal_automation.py` and `.venv\Scripts\python.exe -m tests.windows_smoke`. The latter uses a temporary profile, real Tk approval dialogs and a real endpoint scan. It does not reconnect hardware or launch a game.
