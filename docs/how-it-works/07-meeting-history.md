# 7. Meeting history and summaries

[All guides](README.md) · Previous: [Document search](06-document-search.md) · Next: [Hidden window](08-hidden-window.md)

**In short:** every finished line is saved on your PC straight away. When you stop, an AI model reads the transcript and writes the summary.

## Step by step

![Animated steps from the first spoken line to a saved summary](diagrams/meeting-history-flow.svg)

## How the summary is written

It uses the same AI service as the answers, with a different message. The app gives the model an empty form and asks it to fill it in:

- Title
- Summary
- Key discussion points
- Decisions
- Action items, with a person and date if they were said
- Open questions

It is told to include only what was actually said, and to write "None" where there is nothing. A fixed form makes every summary easy to scan.

## Inside the system

| Part | Detail |
|---|---|
| Stored in | `%LOCALAPPDATA%\AIMeetingAssistant\meetings.db`, an SQLite database file |
| Saved | Transcript lines, AI answers, your notes and the summary. Never the sound |
| Safe saving | Each line is written as one complete step, so a crash can't leave half a line |
| Very long meetings | Only the last 20,000 words (about 2.5 hours) are summarised. The full transcript is still saved |
| Export | PDF or Markdown |

## Good to know

- If the AI service fails, the meeting is still saved. Click **Summarize** later.
- Quitting the app in the middle of a meeting saves it without a summary.
- The files are not encrypted. Anyone who can use your Windows account can read them.
- You can turn off saving, or only the automatic summary, on the Meeting History page.

**Code:** [app/history/recorder.py](../../app/history/recorder.py) and [app/history/store.py](../../app/history/store.py)
