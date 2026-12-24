# 2. Voice detection: is someone talking?

[All guides](README.md) · Previous: [Listening](01-listening.md) · Next: [Speech to text](03-speech-to-text.md)

**In short:** a very small AI model scores every tiny slice of sound: voice or not? Simple rules then use the scores to cut the sound into sentences.

## Why it is needed

Turning speech into text is heavy work. Doing it on silence wastes power, and speech models sometimes invent words when nobody is talking. So the app first finds the parts with a voice.

## How one slice is scored

![Animated steps: a slice of sound goes through the voice model and gets one score](diagrams/voice-detection-flow.svg)

Think of a friend with their eyes closed who keeps saying how sure they are that someone is speaking: "10%... 15%... 93%... 90%...".

## How scores become sentences

![Animation: bars show the voice score over time; the green area is collected as one sentence](diagrams/voice-detection-timeline.svg)

There are two lines, not one. A voice must reach **0.50** to start a sentence but only needs **0.35** to keep it going. Without this gap, a word that gets quieter could cut the sentence in half.

The green area starts a little *before* the first tall bar. The app always keeps the last 0.3 seconds, so the first sound of a word isn't lost.

![Animated flowchart of the rules checked for every slice](diagrams/voice-detection-rules.svg)

A **preview** is quick, rough text shown while the person is still talking. The **final** text replaces it when the sentence ends.

## Inside the system

| Part | Detail |
|---|---|
| Model | Silero VAD, run with ONNX Runtime (a program that runs trained models) |
| Slice | 512 numbers, or 32 thousandths of a second |
| Model memory | 256 numbers carried from slice to slice. This design is called an LSTM |
| Sentence ends after | About 0.7 seconds without a voice |
| Longest sentence | 20 seconds |
| Too short to keep | Less than about 0.2 seconds of voice, such as a cough or a click |
| Separate detectors | One for the microphone and one for the meeting, so they don't mix |

## Good to know

- Final text always arrives at least 0.7 seconds after a person stops, because the app has to be sure they have finished.
- If someone pauses to think in the middle of a sentence, it can be split into two lines.

**Code:** [app/audio/vad.py](../../app/audio/vad.py)
