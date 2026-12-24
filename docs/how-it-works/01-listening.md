# 1. Listening: how sound gets into the app

[All guides](README.md) · Next: [Voice detection](02-voice-detection.md)

**In short:** the app takes two sounds, your microphone and whatever your speaker plays, and turns both into simple lists of numbers. No AI is used yet.

## Sound is a list of numbers

Sound is air moving back and forth. A microphone measures the position of that movement thousands of times a second, and each measurement is one number.

![Animation: a line sweeps over a sound wave, with one dot for each measurement](diagrams/sound-to-numbers.svg)

## Step by step

![Animated steps from sound waves to a queue of clean numbers](diagrams/audio-capture-flow.svg)

## Why two separate sounds?

- **Microphone** is labelled **You**.
- **Speaker sound** is labelled **Meeting**. Windows can give an app a copy of what the speaker is playing. This is called *loopback*, and it works with Zoom, Meet and Teams without a plug-in.

Keeping them apart is how the app knows which side spoke. It can't tell two people in the meeting apart: both are "Meeting".

## Inside the system

| Part | Detail |
|---|---|
| Windows feature | WASAPI, the Windows sound system, through the PyAudioWPatch library |
| Size of each piece | 0.1 seconds |
| Final format | 16,000 numbers a second, one channel |
| Waiting line | Holds about 30 seconds of sound. If the PC falls that far behind, new sound is skipped and the status says so |
| Unplugged device | Noticed automatically. The app tries to reopen it every 3 seconds |
| Pause | Closes the microphone and the speaker copy completely |

## Good to know

- "Meeting" is *everything* the speaker plays, including music and notification sounds.
- Without headphones, your microphone also hears the speaker. The same words can then appear twice.
- Only transcribe meetings you are allowed to record. The app doesn't notify the other people.

**Code:** [app/audio/capture.py](../../app/audio/capture.py), and the waiting line in [app/audio/pipeline.py](../../app/audio/pipeline.py)
