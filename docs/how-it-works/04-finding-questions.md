# 4. Finding questions

[All guides](README.md) · Previous: [Speech to text](03-speech-to-text.md) · Next: [AI answers](05-ai-answers.md)

**In short:** every finished line goes through a short list of checks. This is ordinary code, not AI, so it is instant, free and works offline.

## The checks

![Animated flowchart of the checks that decide whether a line is a question](diagrams/question-detection-flow.svg)

## Examples

| Line | Question? | Why |
|---|---|---|
| How do you handle failed payments? | Yes | Ends in "?" and starts like a question |
| Explain how the cache works. | Yes | No "?", but "explain" asks for something |
| Can you hear me? | No | Meeting small talk |
| Why not? | No | Shorter than 3 words |
| I will send it tonight, okay? | No | The "?" belongs only to "okay" |
| We ship on Friday. | No | A statement |

## Why check for repeats and echoes?

- **Repeats:** the same question within 60 seconds is answered only once.
- **Echoes:** without headphones, your microphone hears the meeting too, so one question arrives as both "Meeting" and "You". If the second one comes within 4 seconds from the other side, it is ignored.

## Inside the system

| Part | Detail |
|---|---|
| Method | A list of phrases and one text pattern (a *regular expression*) |
| Languages | English patterns, and Telugu question words such as ఎందుకు (why) and ఎలా (how) |
| Whose questions | Settings → **Answer questions from**: "Meeting and me" or "Meeting only" |
| Automatic answers | Can be turned off. Questions are still listed, and you click one to answer it |

## Good to know

- Simple rules miss some questions, such as "I'd like to know your salary". Press **Ctrl+Alt+A** to answer the last thing said.
- You can also type your own question with **Ctrl+Alt+Q**. Typed questions skip all these checks.

**Code:** [app/ai/questions.py](../../app/ai/questions.py), with the repeat and echo checks in [app/ai/assistant.py](../../app/ai/assistant.py)
