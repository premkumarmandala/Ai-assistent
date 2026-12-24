# How the AI Meeting Assistant works

These guides explain what happens inside the app, one feature at a time. You don't need to know anything about AI. Technical words are explained where they first appear, and again in the [word list](#word-list).

The app listens to a meeting, writes down what is said, notices questions, and shows you an answer you can say.

![Animated map of the whole app, from microphone and speaker sound to the answer on screen](diagrams/overview.svg)

Two sounds go in: your microphone and the meeting. They become text. If the text is a question, the app looks for facts in your documents and asks an AI model to write an answer. Your window shows the transcript and the answer, and both are saved.

## The guides

Read them in order the first time. Each one takes a few minutes.

| # | Guide | The question it answers |
|---|---|---|
| 1 | [Listening](01-listening.md) | How does sound get into the app? |
| 2 | [Voice detection](02-voice-detection.md) | How does it know when someone is talking? |
| 3 | [Speech to text](03-speech-to-text.md) | How does sound become written words? |
| 4 | [Finding questions](04-finding-questions.md) | How does it know a question was asked? |
| 5 | [AI answers](05-ai-answers.md) | How does an AI model write an answer? |
| 6 | [Document search](06-document-search.md) | How does it find facts in your files? |
| 7 | [Meeting history](07-meeting-history.md) | How are meetings saved and summarised? |
| 8 | [Hidden window](08-hidden-window.md) | Why don't guests see the assistant when you share your screen? |
| 9 | [Shortcuts](09-shortcuts.md) | How do the keys work while Zoom is in front? |

## What is an "AI model"?

A model is a file full of numbers, plus a recipe for using them. During training, a computer looked at a huge number of examples and adjusted those numbers until its guesses became good. The app doesn't train anything. It only uses finished models.

This app uses four, and each has one job:

| Model | Its job | Where it runs |
|---|---|---|
| Silero VAD | Sound in, "is this a voice?" out | Your PC |
| Whisper | Sound in, words out | Your PC |
| multilingual-e5-small | Text in, numbers that describe its meaning out | Your PC |
| A chat model you choose (Gemini, OpenAI, Ollama...) | A question and background in, an answer out | The company's servers, or your PC with Ollama |

Everything else, such as finding questions, is ordinary code that follows fixed rules.

## What leaves your PC?

| Data | Does it leave? |
|---|---|
| Sound | Never. It isn't saved either |
| Your documents | Only the few passages that match a question, and only with an online AI service |
| Transcript, notes and "About me" text | Sent to an online AI service to write answers and summaries. With Ollama on this PC, they stay here |
| Your AI service key | Kept in Windows Credential Manager. Sent only to that service |

## How it does several things at once

The app has several workers, called *threads*, that run side by side. Slow work never freezes the window.

| Worker | What it does |
|---|---|
| Window worker | Draws the windows, reacts to clicks and shortcuts, finds questions, saves lines |
| Sound workers | Collect sound and put it in a waiting line. They do nothing slow |
| Transcription worker | Takes sound from the waiting line, detects voices and writes text |
| Answer worker | One per answer: searches documents, asks the AI model and receives the reply |
| Summary worker | Writes meeting summaries in the background |

The workers pass messages to each other using *signals*, a feature of Qt, the toolkit that draws the windows. The connections are all made in [app/main.py](../../app/main.py).

## Word list

| Word | Meaning |
|---|---|
| **Attention** | The step where a model decides which other words matter for understanding this one |
| **Embedding** | A list of numbers that describes what a text means |
| **GPU** | The graphics chip. It does many small calculations at once, so models run faster on it |
| **Layer** | One round of calculation inside a model. Big models have dozens |
| **Loopback** | A copy of the sound your speaker is playing |
| **Model** | A file of trained numbers that turns an input into a guess |
| **Prompt** | The full message sent to an AI model: instructions, background and question |
| **Spectrogram** | A picture of sound: time across, pitch upwards, darkness for loudness |
| **Streaming** | Receiving an answer piece by piece instead of all at the end |
| **Token** | A word or a piece of a word. Models read and write tokens |
| **VAD** | Voice activity detection: "is someone speaking right now?" |

## About the diagrams

The pictures move by themselves in GitHub and in most editors' Markdown previews. If one stays still, open its `.svg` file from the [diagrams](diagrams/) folder in a web browser. The numbers in them are examples unless the text says otherwise.

To change a diagram, edit [make_diagrams.py](make_diagrams.py) and run:

```powershell
.venv\Scripts\python.exe docs\how-it-works\make_diagrams.py
```
