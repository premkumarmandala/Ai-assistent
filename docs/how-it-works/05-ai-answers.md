# 5. AI answers: how an AI model writes a reply

[All guides](README.md) · Previous: [Finding questions](04-finding-questions.md) · Next: [Document search](06-document-search.md)

**In short:** the app sends the question, with useful background, to an AI model. The model writes the answer one small piece at a time, and you see it as it is written.

## What the app does

![Animated steps from a detected question to an answer on screen](diagrams/ai-answer-flow.svg)

The model knows nothing about you or this meeting. Everything it needs has to be in the message, which is called the **prompt**. The app puts these parts in it:

1. **Rules:** sound natural, be short, never invent facts about the user.
2. **About me:** the text you wrote in Settings.
3. **Summary** of the earlier part of the meeting.
4. **Recent transcript:** the latest conversation, word for word.
5. **Passages** from your documents that match the question.
6. **The question.**

## What the AI model does

![Animated steps inside a language model, from tokens to the next word](diagrams/language-model-flow.svg)

An AI chat model is, at heart, a very good next-word guesser. Your phone's keyboard also suggests the next word, but it looks at only a few words. This kind of model looks at the whole message.

### Attention: which words matter?

![Animation: lines of different thickness link the word "it" to the earlier words](diagrams/attention.svg)

This is the idea that made modern AI models work so well. Every word can look back at the earlier words and take meaning from the ones that matter.

### Writing the answer

![Animation: the answer grows as one of the likely next words is added each time](diagrams/answer-next-word.svg)

The model doesn't always pick the top word. It sometimes picks another likely one, so the same question can get slightly different answers.

This also explains why AI can be **wrong but sound sure**. It writes what is *likely*, and it doesn't look facts up. Putting your real documents in the message makes the true answer the likely one.

## Remembering a long meeting

Sending two hours of talk with every question would be slow and costly. So the app does this:

1. It keeps the recent conversation word for word.
2. When that grows past about 4,000 words, it takes the oldest 1,500.
3. The AI folds them into a short summary (it is asked for under 200 words).
4. Every prompt then has the summary *and* the recent words.

## Inside the system

| Part | Detail |
|---|---|
| Services | Google Gemini, OpenAI, Ollama, or any service that uses the same format as OpenAI |
| Short answer | 2 to 4 points, under 70 words, plus 2 questions you could ask |
| More detail | **Ctrl+Alt+E** asks again for up to 250 words |
| Typed questions | The last 3 typed questions and answers are included, so follow-ups make sense |
| New question while answering | The old answer is cancelled |
| Faster start | Gemini models "think" before replying. The app turns this off or down |
| Connection problems | Tried again twice, then shown as a plain message |

## Good to know

- Check numbers and names before you say them out loud.
- With an online service, the prompt leaves your PC. With Ollama on this PC, it doesn't.

**Code:** [app/ai/assistant.py](../../app/ai/assistant.py), the prompt texts in [app/ai/prompts.py](../../app/ai/prompts.py) and the services in [app/ai/providers.py](../../app/ai/providers.py)
