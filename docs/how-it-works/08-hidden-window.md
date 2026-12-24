# 8. The hidden window

[All guides](README.md) · Previous: [Meeting history](07-meeting-history.md) · Next: [Shortcuts](09-shortcuts.md)

**In short:** the app marks its floating window "do not capture". Windows still shows it on your monitor but leaves it out of the copy it gives to screen-sharing apps. No AI is used.

## Two pictures of one desktop

![Animated diagram: your monitor shows the slides and the assistant, the shared copy shows only the slides](diagrams/hidden-window.svg)

Each app draws only its own window. A part of Windows called the *Desktop Window Manager* puts all the windows together into one picture. It is like stacking clear sheets: for your monitor it uses every sheet, and for a screen share it leaves the marked one out. Guests see whatever is behind it, with no black box.

## Step by step

![Animated flowchart of the checks made when the assistant window appears](diagrams/hidden-window-flow.svg)

The app does this every time the window is shown, because Windows can replace the window behind the scenes and the mark is then lost.

## Inside the system

| Part | Detail |
|---|---|
| Windows function | `SetWindowDisplayAffinity` with the value `WDA_EXCLUDEFROMCAPTURE` |
| Double check | `GetWindowDisplayAffinity` reads the mark back |
| Windows version | Windows 10 version 2004 (build 19041) or later |
| Shortcut | **Ctrl+Alt+X** turns hiding on or off |

## What guests can still see

- **The main dashboard window.** Only the floating window is marked, so minimise the dashboard before you share.
- **Your mouse cursor**, even over the assistant.
- **Anything a phone camera or an HDMI capture card records.**

## Good to know

- This is a request to Windows, not a security feature. "Excluded" means Windows accepted the mark, not that every meeting app respects it.
- Always test first: join from your phone as a guest and look at the shared screen.
- Hiding the window doesn't change the rules of a meeting or interview. If AI help or recording isn't allowed there, it still isn't allowed.

**Code:** [app/win/capture.py](../../app/win/capture.py), used by [app/ui/overlay.py](../../app/ui/overlay.py)
