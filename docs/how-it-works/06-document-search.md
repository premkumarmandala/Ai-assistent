# 6. Document search: finding facts in your files

[All guides](README.md) · Previous: [AI answers](05-ai-answers.md) · Next: [Meeting history](07-meeting-history.md)

**In short:** your files are cut into small passages, and each gets numbers that describe its meaning. When a question comes, the app finds the passages with the closest meaning and gives them to the AI model.

## Searching by meaning, not by word

Normal search looks for the same letters. If your resume says "built a billing system" and the question is about "a payment project", normal search finds nothing. Meaning search does find it.

Imagine a map where texts with similar meanings are placed close together. The question gets its own place on the map, and the app takes the nearest passages.

![Animation: the question moves onto a map of passages and links to the four nearest](diagrams/meaning-map.svg)

A real map has 2 directions. This one has **384**, which nobody can picture, but "closer means more similar" works the same way. The list of 384 numbers is called an **embedding**.

## Adding a document

This happens once for each file.

![Animated steps for adding a document](diagrams/add-document-flow.svg)

## Answering a question

This happens for every question and takes a fraction of a second once the search model is loaded.

![Animated steps for finding matching passages](diagrams/search-document-flow.svg)

Giving an AI model your own facts before it answers is called *RAG*, short for retrieval-augmented generation. It is like an open-book exam: the model answers with the right page in front of it.

## Inside the system

| Part | Detail |
|---|---|
| Model | multilingual-e5-small. English and Telugu share the same map |
| Runs on | Your processor, not the GPU, which is left for speech to text |
| Files | PDF, Word (.docx), PowerPoint (.pptx), text and Markdown |
| Passage size | About 400 characters. Long paragraphs repeat about 80 characters between passages |
| Search | Compares the question with every passage and keeps the best 4 that score 0.80 or more |
| Stored in | `%LOCALAPPDATA%\AIMeetingAssistant\knowledge.db`, an SQLite database file |

## Good to know

- Scanned pages are pictures of text, so they can't be read.
- If you change a file, add it again. The new version replaces the old one.
- A listed source means the AI said it used that passage. Open the page if the fact is important.

**Code:** reading files in [app/kb/documents.py](../../app/kb/documents.py), the model in [app/kb/embedder.py](../../app/kb/embedder.py) and the search in [app/kb/store.py](../../app/kb/store.py)
