# 9. Keyboard shortcuts

[All guides](README.md) · Previous: [Hidden window](08-hidden-window.md)

**In short:** the app reserves a few key combinations with Windows. When you press one, Windows tells the app, even if Zoom is the window in front. No AI is used.

## Step by step

![Animated steps from pressing keys to the action running](diagrams/shortcuts-flow.svg)

It works like a hotel reception. The app says "if anyone rings bell 6, call me", and Windows makes the call. The app doesn't watch what you type: Windows tells it only about its own reserved combinations.

## The shortcuts

| Keys | Action |
|---|---|
| Ctrl+Alt+L | Start listening, then pause or resume |
| Ctrl+Alt+H | Show or hide the assistant |
| Ctrl+Alt+P | Small view with only the AI answers |
| Ctrl+Alt+D | Show the dashboard |
| Ctrl+Alt+X | Turn window hiding on or off |
| Ctrl+Alt+A | Answer the last thing said |
| Ctrl+Alt+E | More detail on the last answer |
| Ctrl+Alt+T | Talking points for the current topic |
| Ctrl+Alt+Q | Type a question |

You can change them in Settings → **Global keyboard shortcuts**.

## Inside the system

| Part | Detail |
|---|---|
| Reserving keys | The Windows function `RegisterHotKey` |
| The message | `WM_HOTKEY`, carrying the shortcut's number |
| Holding the keys down | Counts as one press (`MOD_NOREPEAT`) |
| Already taken | Only one app can reserve a combination. The other shows **Not active** |
| Quitting | All combinations are given back |

## Good to know

- Most shortcuts leave the meeting app active, so you can keep typing there. **Ctrl+Alt+Q** and **Ctrl+Alt+D** switch to this app on purpose.

**Code:** [app/win/hotkeys.py](../../app/win/hotkeys.py), with the list of actions in [app/main.py](../../app/main.py)
