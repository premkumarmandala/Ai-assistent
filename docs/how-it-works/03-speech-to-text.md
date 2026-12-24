# 3. Speech to text: how sound becomes words

[All guides](README.md) · Previous: [Voice detection](02-voice-detection.md) · Next: [Finding questions](04-finding-questions.md)

**In short:** a model called Whisper turns the sound into a picture, studies the picture, and writes the words one piece at a time. It runs on your PC, so the sound never leaves it.

## Step by step

![Animated steps inside the speech model, from sound to a line of text](diagrams/speech-to-text-flow.svg)

Whisper has two halves:

- The **encoder** is the listener. It studies the sound and makes notes about what it heard.
- The **decoder** is the writer. It reads those notes and writes the text.

## The sound picture

The model doesn't look at the raw numbers. They are first turned into a picture of which pitches are loud at each moment.

![Animation: a sound picture appears from left to right, with dark patches for loud pitches](diagrams/sound-picture.svg)

During training, Whisper saw a huge number of these pictures together with the correct words. That is how it learned which patterns go with which words.

## Writing one piece at a time

The decoder never writes a whole sentence at once. It asks "what comes next?" again and again, using the sound *and* the words written so far.

![Animation: the sentence grows as the most likely next word is added each time](diagrams/speech-next-word.svg)

For the final text, the app doesn't follow only the single best guess. It keeps the **5** best sentences so far and picks the winner at the end. This is called *beam search*. Previews follow only one, because speed matters more there.

## Inside the system

| Part | Detail |
|---|---|
| Program | Faster-Whisper, a faster way to run OpenAI's Whisper models |
| With an NVIDIA GPU | Uses the `large-v3-turbo` model: 32 listening layers, 4 writing layers |
| Without one | Uses the `small` model on the processor: 12 listening layers, 12 writing layers, and a sound picture with 80 pitches instead of 128 |
| Saving memory | The model's numbers are stored in a smaller, rounded form (`int8`) |
| Preview | About every 1.5 seconds while someone talks. Skipped if the PC is falling behind |
| Automatic language | Chooses between English and Telugu only, because an open choice often guesses Hindi or Tamil |
| Internet | Needed once, to download the model. After that it works offline |

## Good to know

- Names, abbreviations and rare technical words are the most common mistakes. The model prefers words it saw often in training.
- When English and Telugu are mixed in one sentence, the whole sentence is treated as one language.
- Each sentence is written without looking at earlier ones. This stops one mistake from spreading to the next line.

**Code:** [app/audio/transcriber.py](../../app/audio/transcriber.py), called from [app/audio/pipeline.py](../../app/audio/pipeline.py)
