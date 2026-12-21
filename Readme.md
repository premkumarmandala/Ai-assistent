# AI Meeting Assistant (Windows) — Phase 4

A personal assistant for Windows that sits beside Zoom, Google Meet and Microsoft Teams.
- **Capture exclusion:** the floating assistant window asks Windows to leave it out of screen captures. When you share your entire screen, participants should see what is behind it, not the assistant.
- **Live transcription (Phase 2):** the app transcribes your microphone ("You") and the meeting audio ("Meeting") on your own laptop.
- **AI answers (Phase 3):** questions asked in the meeting are detected, and a short answer you can say streams into the assistant. You choose the AI service: Google Gemini, OpenAI, Ollama (local) or any OpenAI-compatible service.
- **Knowledge base (Phase 4):** add your resume, project documents and slides (PDF, DOCX, PPTX). Answers use the passages that match each question and name the file and page they came from.

> **Capture exclusion is a request, not a guarantee.** It relies on the documented Windows API
> `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. It is not a security boundary.
> See [Known limitations](#known-limitations) and always verify in a test meeting first.

> **Only transcribe meetings you are allowed to record.** Meeting audio is captured from your speaker
> output (WASAPI loopback). The participants are not notified by this app.

| Phase | Status |
|---|---|
| 1. UI, floating assistant, shortcuts, capture exclusion | Done. Verified in Zoom by the user on 2026-12-21 |
| 2. Audio capture, voice detection, live transcription | **Done: waiting for your test** ([checklist](#phase-2-checklist-your-test)) |
| 3. AI answers, question detection, configurable AI services | Done. Verified by the user on 2026-12-21 (answers showing) |
| 4. Knowledge base: documents, local embeddings, search, source references | **Done: waiting for your test** ([checklist](#phase-4-checklist-your-test)) |
| 5–6. Meeting history, installer | Not started ([Roadmap](#roadmap)) |

**Privacy:**
- Audio never leaves the laptop. Transcription runs locally. After the one-time model download from Hugging Face it works offline.
- **With a cloud AI service (Gemini, OpenAI, custom), the recent meeting transcript, your "About me" notes and the document passages that match a question are sent to that service** to generate answers. Ollama runs on this computer and keeps everything local.
- Documents are read and indexed on the laptop by a local model. Whole documents are never uploaded.
- API keys are stored in **Windows Credential Manager**, never in the settings file, the log or the screen.

## Requirements
- Windows 10 version 2004 (build 19041) or later. Developed on Windows 11 build 26300.
- Python 3.12 (64-bit)
- Optional: an NVIDIA GPU for fast transcription. It was developed on an RTX 3050 Laptop with 4 GB. Without one, the app uses the CPU.
- About 4.5 GB of disk space on the project drive: about 2.5 GB of Python packages, 0.5–3 GB per speech model and 0.5 GB for the document search model.
- Memory: the document search model uses about 0.75 GB of RAM once you have documents.

## Install
```powershell
cd d:\Ai-assistent
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
```
`--no-cache-dir` keeps pip from filling up drive C:.

## Run
```powershell
.venv\Scripts\python.exe -m app.main      # with a console (log output visible)
.venv\Scripts\pythonw.exe -m app.main     # without a console window
```
- The dashboard and the floating assistant open together.
- Closing the dashboard keeps the app running in the system tray. Right-click the tray icon and choose **Quit** to exit.
- Only one copy can run at a time. Starting a second copy shows "already running".
- The **first** time you start listening, the speech model is downloaded to `d:\Ai-assistent\models`. large-v3-turbo is about 1.6 GB. Later starts take about 10 seconds to load it.

## Global shortcuts
| Shortcut | Action |
|---|---|
| Ctrl+Alt+L | Start listening, then pause or resume |
| Ctrl+Alt+H | Show / hide the assistant |
| Ctrl+Alt+P | Compact presentation mode (only AI suggestions) |
| Ctrl+Alt+D | Show the dashboard |
| Ctrl+Alt+X | Toggle capture exclusion (useful when testing in a live share) |
| Ctrl+Alt+A | Answer the last thing the meeting said (when a question was missed) |
| Ctrl+Alt+E | More detail on the last answer |
| Ctrl+Alt+T | Talking points for the current topic |

You can change them under **Settings → Global keyboard shortcuts**. Each one shows **Active** or **Not active**. A shortcut is not active when another app already uses it; hover over the status to see why.
On the development machine, Ctrl+Alt+M and Ctrl+Alt+S were already taken by other apps.

## Knowledge base (Phase 4)
### Add documents
1. Go to **Knowledge Base** and click **Add files...**. You can pick several files at once.
2. Wait for the progress bar. The **first time** it downloads the search model (about 490 MB, once). After that, a 100-page PDF takes about 10 seconds.
3. Each file shows ✓ with its number of passages, or ✗ with the reason it couldn't be read.
4. Type a question under **Try a search** to see which passages match.
   - The score shows how close the match is.
   - "used in answers" means the passage would be given to the AI.

Good documents to add: your resume, project and design documents, presentation slides (speaker notes are included), product FAQs.

### How it works
- **Reading:**
  - **PDF** text page by page.
  - **Word** text including tables.
  - **PowerPoint** slides in show order, with speaker notes.
  - **TXT / MD**.
- **Passages:** each document is split into passages of about 400 characters, keeping paragraphs whole.
- **Embeddings:**
  - Each passage is turned into a vector on this laptop by **multilingual-e5-small** (MIT licence, CPU).
  - It understands English and Telugu, so a Telugu question can find an English passage.
- **Search:**
  - When a question is answered, it is compared with every passage (exact cosine similarity, about 10 ms).
  - Up to **4 passages** that score at least **0.80** are given to the AI, numbered [1]–[4].
  - **Talking points** search for the current topic of the meeting.
- **Source references:**
  - The AI puts [n] after facts taken from a passage.
  - The assistant adds a line such as **Sources: [1] faq.pdf, page 2 · [2] pitch.pptx, slide 3**.
  - Only passages the answer actually cites are listed.
- **Managing documents:**
  - **Remove selected** deletes the document's text and vectors from the knowledge base. Your original file is never touched.
  - Adding a changed version of the same file replaces the old one. Adding an identical copy is refused.
- **Turning it off:** clear **Use these documents when answering questions** to answer without documents.

## AI answers (Phase 3)
### Set up an AI service
Go to **Settings → AI service**:
1. Pick a **Provider**.
2. Paste the **API key** and click **Save key**. Ollama needs no key.
3. Click **Test connection**. It should show "✓ Connected".
4. Click **Load models** and pick a model from the list.
5. Fill in **About me / meeting**, for example your role, the project and the technologies. This helps the AI answer as you.

| Provider | Get a key | Default model |
|---|---|---|
| Google Gemini (has a free tier) | https://aistudio.google.com/apikey | gemini-2.5-flash |
| OpenAI (paid) | https://platform.openai.com/api-keys | gpt-4o-mini |
| Ollama (local, free, no key) | Install from https://ollama.com/download, then `ollama pull llama3.2:3b` | llama3.2:3b |
| Custom (Groq, OpenRouter, LM Studio, …) | that service's website; enter its OpenAI-compatible base URL | type the model name |

- Each provider remembers its own base URL and model, so you can switch back and forth.
- Model names change often. If the default stops working, click **Load models**.
- Keys are only sent over `https://`. Plain `http://` is allowed only for this computer (`localhost`).
- To remove a key, click **Delete key**. You can also open Windows **Credential Manager → Windows Credentials** and remove the `AIMeetingAssistant` entries.

### How it works
- **Question detection** runs instantly on the laptop, with no AI call, on final **Meeting** lines. A line counts as a question if:
  - it ends in "?";
  - it starts like a question or request ("what / how / why / can you / could you / explain / tell me / walk me through…"); or
  - it contains a Telugu question word (ఏమిటి, ఎందుకు, ఎలా, ఎప్పుడు, ఎక్కడ, ఎవరు…).
  - The same question within 60 s is ignored. Your own ("You") lines are never answered.
- **Answers stream** into **AI Suggestions**:
  - **Short** (default): 2–4 points to say, ending with **"You could ask:"** follow-up questions.
  - Answers are in the question's language (English or Telugu). The AI is told to say when it is unsure rather than invent facts.
  - A newer question cancels the answer still being written.
- **Buttons** under the suggestions (also available as hotkeys):
  - **More detail** (Ctrl+Alt+E): a longer, structured answer, with an example or code for technical questions.
  - **Talking points** (Ctrl+Alt+T): 3–5 points on the current topic, plus questions you may be asked.
  - **Stop**: stops the current answer.
- **Clicking** a question in **Detected questions** answers it again.
- **Ctrl+Alt+A** answers the last Meeting line, even if it wasn't detected as a question.
- Turn off **Answer detected questions automatically** to answer only when you click or press a hotkey. **Answer length** sets the default format.
- **Conversation memory:**
  - The last ~2,500 words are sent word for word.
  - Older parts are folded into a short summary by the AI in the background, so long meetings stay within limits.
  - Memory lives in RAM only. **Live Assistant → New meeting** clears it; saving arrives in Phase 5.
- **Errors** are shown in the AI pill and the suggestions panel. Transcription keeps working whatever the AI error.
  - "API key rejected"
  - "rate limit / quota reached"
  - "model not found: use Load models"
  - "can't reach <host>"
- The AI calls retry twice on temporary errors and time out after 30 s.

## Live transcription (Phase 2)
- **Two separate streams:**
  - Your microphone appears as **You**.
  - The meeting audio appears as **Meeting**. It is everything playing on your speaker or headphones, captured with WASAPI loopback.
  - Either one can be switched off in Settings.
- **Voice activity detection:** Silero VAD v6 (the ONNX model bundled with faster-whisper, so PyTorch isn't needed) runs on every 32 ms of audio. Only speech is sent to the recogniser.
- **Streaming:**
  - While someone speaks, a grey preview line updates about every 1.5 s.
  - When they pause for about 0.7 s, the final line is added to the transcript.
  - Long monologues are split every 20 s.
- **Speech recognition:** Faster-Whisper.
  - Automatic model choice: **large-v3-turbo on the GPU**, falling back to **small on the CPU**.
  - You can also choose small, large-v3-turbo or large-v3 in Settings.
- **Languages:** Auto (English / Telugu), English or Telugu.
  - In Auto mode, each utterance is classified as English or Telugu only, so it is never mistaken for Hindi or Tamil.
  - Telugu appears in Telugu script.
- **Pause / Resume** (Ctrl+Alt+L or the Live Assistant page) releases the microphone and speaker capture. Windows' microphone indicator turns off.
- **Stop** also unloads the model and frees about 0.9 GB of GPU memory.
- **Device errors:**
  - Missing or unplugged devices and blocked microphone access appear in the status, with a hint about the Windows privacy setting.
  - The app retries every 3 seconds and recovers on its own when the device returns.
  - If transcription falls behind, it drops audio rather than using more and more memory, and suggests a smaller model.
- **Memory:** the overlay keeps the last 1,000 transcript lines. Saving transcripts arrives in Phase 5.

## Features (Phase 1)
- **Dashboard** with five sections: Dashboard, Live Assistant, Knowledge Base, Meeting History, Settings.
  Knowledge Base and Meeting History are placeholders until Phases 4 and 5.
- **Floating assistant:**
  - Frameless and always on top (optional), with no taskbar button.
  - Drag it by the header and resize it from the bottom-right corner.
  - Opacity is adjustable from 50 to 100%.
  - Position and size are remembered separately for full and compact view.
  - Status pills for assistant, audio and capture.
  - Showing it does not take keyboard focus away from the meeting app.
- **Capture exclusion:**
  - Applied every time the assistant is shown.
  - Confirmed by reading the setting back from Windows.
  - Unsupported Windows builds and API errors appear in the UI.
- **Self-test** (Dashboard → Run self-test): a magenta square flashes in the middle of the screen. It must appear in a screenshot taken before exclusion and be missing from one taken after.
- **Themes:** dark and light. **Background operation:** the app keeps running in the tray.

## Where things are stored
- Settings: `%APPDATA%\AIMeetingAssistant\settings.ini`
- Log: `%LOCALAPPDATA%\AIMeetingAssistant\app.log` (rotates at 1 MB, 3 backups). Transcript text is never logged.
- Speech models: `d:\Ai-assistent\models`
- API keys: Windows Credential Manager, under the `AIMeetingAssistant` entries. AI prompts and answers are never logged.
- Knowledge base: `%LOCALAPPDATA%\AIMeetingAssistant\knowledge.db` (SQLite: extracted text and vectors, not your files). Delete it to start over.
- Document search model: `d:\Ai-assistent\models` (multilingual-e5-small, about 490 MB)

## Project structure
```
app/
  main.py               entry point: app, tray, hotkey wiring, logging, single-instance lock
  settings.py           defaults + QSettings (INI) storage
  audio/                audio capture and speech recognition (no Qt UI code)
    capture.py          WASAPI mic + loopback streams, 16 kHz mono conversion, device listing
    vad.py              streaming Silero VAD + utterance segmenter
    transcriber.py      Faster-Whisper loading (GPU with CPU fallback, offline after download)
    pipeline.py         worker thread: capture -> VAD -> Whisper; pause/resume, device recovery
  ai/                   AI answers (no Qt UI code)
    providers.py        provider presets, keys in Credential Manager, OpenAI-compatible client, readable errors
    questions.py        question detection (English + Telugu)
    prompts.py          answer / detail / talking-points / summary prompts
    assistant.py        transcript -> questions -> (document search) -> streamed answers with sources; memory
  kb/                   knowledge base (no Qt UI code)
    documents.py        text from PDF (pypdf), DOCX / PPTX (standard library), TXT / MD; passage splitting
    embedder.py         multilingual-e5-small on the CPU (onnxruntime), offline after the first download
    store.py            SQLite documents + passages + vectors; add / remove / search
  win/                  Windows integration (ctypes, no pywin32)
    capture.py          Set/GetWindowDisplayAffinity, build check, error messages
    capture_selftest.py screenshot-based exclusion self-test
    hotkeys.py          RegisterHotKey + WM_HOTKEY native event filter, hotkey parser
  ui/                   PySide6 user interface
    theme.py            dark/light palettes + stylesheet
    overlay.py          floating assistant window
    dashboard.py        main window and the five sections
tests/
  test_capture.py  test_hotkeys.py            Phase 1
  test_vad.py  test_transcriber.py            Phase 2 units (real models)
  test_pipeline.py                            Phase 2 pipeline with fake devices
  test_audio_devices.py                       real mic / loopback hardware
  test_questions.py  test_ai_providers.py  test_assistant.py   Phase 3 (no real API key needed)
  fake_llm_server.py                          local OpenAI-compatible test server (streaming, errors)
  test_documents.py  test_knowledge_base.py   Phase 4 (real embedding model)
  data/kb_design.docx kb_faq.pdf kb_pitch.pptx   test documents made with Word / PowerPoint (fictional content)
  e2e_external.py                             external check against the running app
  data/speech_en.wav                          English test sentence (Windows text-to-speech)
```

## Tests
The tests need a real, unlocked Windows desktop. They do not work in headless CI.
```powershell
.venv\Scripts\python.exe -m pytest tests -v
$env:AUDIO_E2E="1"; .venv\Scripts\python.exe -m pytest tests\test_audio_devices.py -v   # plays a sentence aloud
```

### Phase 4 test results (2026-12-21)
**pytest: 116 passed, 1 skipped** (whole suite). These tests run the real embedding model and real Word, PDF and PowerPoint files, without a real AI service.

- **Reading documents:**
  - The Word text includes its table.
  - The PDF has page numbers.
  - PowerPoint slides come in show order, even when the slide files are numbered differently, and include their speaker notes.
  - TXT / MD (Telugu text too).
  - Readable errors for: an old .doc file, a damaged file, an empty file, a scanned PDF and a password-protected PDF.
  - Passages keep paragraphs whole and overlap where a long paragraph is split.
- **Search** (8 questions over the 3 test documents): every one found the right file and page / slide first.
  - This includes the Word table ("Who owns the ledger service?") and a **Telugu question finding the English PDF page**.
  - Clearly unrelated questions (the weather, "what's your name" in Telugu) found nothing.
  - **Measured scores:** related passages scored 0.80–0.90 and unrelated ones 0.75–0.83. That overlap is why the cut-off is lenient (0.80), why the AI is told to ignore passages that don't help, and why only cited passages are listed as sources.
  - **Passage size:** 400 characters matched best. 500, 600 and 1000 were also compared.
- **Managing documents:** removing a document also deletes its passages. An identical copy is refused, and a changed file replaces the old version. The knowledge base is kept between runs, and progress is reported while indexing.
- **Assistant:**
  - Matching passages are numbered in the prompt.
  - The Sources line lists only the cited passages and ignores numbers that aren't passages.
  - Talking points search for the current topic.
  - With documents turned off, or if the search fails, it still answers, just without documents.
  - An empty knowledge base never loads the model.
- **UI** (in-process, fake AI server, dark and light themes):
  - Add files ran in the background with progress. 3 files were added; a damaged one was reported with a reason.
  - Try a search showed scores and passages.
  - A live question was answered with "Sources: [1] kb_faq.pdf, page 2 · [2] kb_pitch.pptx, slide 3".
  - Remove selected worked.
- **Real app:** a separate copy (with temporary folders) started without errors and created its knowledge database.
- **Speed and memory:** the model loads in 2.4 s, searching takes about 10 ms, indexing about 20 ms per passage, and it uses about 0.75 GB of RAM.

### Phase 3 test results (2026-12-21)
**pytest: 84 passed, 1 skipped** (whole suite). The AI tests use a local fake OpenAI-compatible server, so **no real AI service has been tested yet**. That is your checklist below.

- **Question detection:** 23 cases. English and Telugu questions, requests ("tell me about…"), leading words ("So, could you…", "Okay, how would you…"), statements that start like questions ("What I did was…"), meeting small talk ("Can you hear me?", "Right?").
- **Providers:**
  - A key is saved to and read back from Credential Manager, then deleted. The key never appears in the settings file.
  - Plain http to a remote host is refused.
  - Load models and Test connection work.
  - A 429 is retried and then succeeds.
  - 401, 429, 404, 500 and an unreachable server give readable messages that never contain the key.
- **Assistant:**
  - A Meeting question leads to an automatic streamed answer.
  - Statements, previews, your own questions and repeats are ignored.
  - Stop cancels.
  - More detail and Talking points use their own prompts.
  - Ctrl+Alt+A answers the last line.
  - "Not set up" and API errors are reported.
  - Memory stays bounded, and the summary is created.
- **UI (in-process, fake server):**
  - The question appears in the list and the answer streams in as formatted text.
  - The More detail button sends a detailed request.
  - Test connection and Load models work from Settings.
  - New meeting clears everything.
  - Checked in dark and light themes.

### Phase 2 test results (2026-12-21, RTX 3050 4 GB, Python 3.12.10)
**pytest: 34 passed, 1 skipped.** The skipped test plays sound; it passed when run with `AUDIO_E2E=1`.

- **VAD:**
  - Streaming matches the library's one-shot output to within 0.001.
  - Speech is detected and silence is not.
  - Segmenter: a final after a pause; a short pause does not split; previews every 1.5 s; long speech split at the maximum length; short blips dropped; flush on pause.
- **Recognition** of the test sentence ("Hello everyone, thanks for joining the meeting. Can you explain how the payment service handles retries when the bank is down?"):
  - **GPU large-v3-turbo:** every word correct, 0.92 s for 8.4 s of audio (about 9× faster than real time).
  - **CPU small:** every word correct, 4.9 s for 8.4 s of audio.
  - English was detected automatically. Silence produced no made-up text.
- **Pipeline (fake device):**
  - Live previews, then two final utterances.
  - Pause closes the device and resume reopens it.
  - A failing device shows "(retrying)" and then recovers.
  - "No source selected" is reported before any model is loaded.
- **Real hardware:**
  - The microphone delivers 16 kHz mono.
  - An unknown device name gives a clear error.
  - The sentence played through the Realtek speakers was captured by loopback and transcribed word for word.
- **Real app:**
  - Ctrl+Alt+L starts, pauses and resumes listening (checked from a separate process).
  - In an in-process run, the overlay showed the grey preview and then both sentences.
  - Stop returns the audio pill to "off".
  - Starting a second copy is refused.
- **GPU memory:** 945 MB with large-v3-turbo loaded, back to about 80 MB after Stop.
- **No network requests** while loading a model that is already downloaded.
- **Not tested:** Telugu. Windows has no Telugu text-to-speech voice, so there was no test audio. See your checklist below.

### Phase 1 test results (2026-12-21)
- **pytest:** 17 passed. These cover the affinity round trip, the pixel self-test at full and 0.85 opacity, overlay re-apply, the hotkey parser, key delivery and conflicts.
- **External check:** 15/15. These cover hotkeys, plus a screenshot from a separate process with exclusion on and off.
- **Zoom (user):** with an entire-screen share, the assistant was not visible on the phone ✅.

### Phase 2 checklist (your test)
| # | Scenario | Result |
|---|---|---|
| 1 | Zoom meeting with headphones. Speak and check that **You:** lines are correct | Not tested |
| 2 | Someone else speaks (or play a YouTube video). Check that **Meeting:** lines are correct | Not tested |
| 3 | Telugu speech with Language = Auto. Check that it appears in Telugu script | Not tested |
| 4 | Ctrl+Alt+L pause. Windows mic indicator turns off, no new text. Resume works | Not tested |
| 5 | Unplug or switch the headset mid-meeting. You see an error, then it recovers (or switch device in Settings) | Not tested |
| 6 | Share the screen while transcribing. The assistant is still not visible on the phone | Not tested |

### Phase 4 checklist (your test)
| # | Scenario | Result |
|---|---|---|
| 1 | Knowledge Base → **Add files...** with your resume and one project PDF / DOCX / PPTX. Each shows ✓ with its passages | Not tested |
| 2 | **Try a search** with a question your documents answer. The right file and page / slide come first | Not tested |
| 3 | Play or ask a question about your documents with Ctrl+Alt+L on. The answer uses your facts and ends with **Sources:** | Not tested |
| 4 | Ask a general question (e.g. "What is Kubernetes?"). It answers normally, with no or few sources | Not tested |
| 5 | **Remove selected** a document. Its sources no longer appear | Not tested |
| 6 | Optional: a Telugu question about an English document finds the right passage | Not tested |

### Phase 3 checklist (your test)
| # | Scenario | Result |
|---|---|---|
| 1 | Settings → AI service: pick a provider, Save key, **Test connection** shows ✓, **Load models** lists models | Not tested |
| 2 | Play a YouTube interview (or join a meeting) and press Ctrl+Alt+L. Questions appear and answers stream in within a few seconds | Not tested |
| 3 | **More detail**, **Talking points**, **Stop** and Ctrl+Alt+A all work | Not tested |
| 4 | A Telugu question gets detected and answered in Telugu | Not tested |
| 5 | Switch to a second provider and back. Each keeps its own base URL and model | Not tested |
| 6 | Share the screen. The answers are still not visible on the phone | Not tested |

Phase 3 result (user, 2026-12-21): "it works, answers showing" ✅. Items 3–6 weren't reported individually.

## Known limitations
**Capture exclusion**
- It is **not a security boundary and not guaranteed**. It only applies to capture methods that respect it: GDI, DXGI Desktop Duplication and Windows Graphics Capture. It has no effect on:
  - phone cameras pointed at the screen;
  - HDMI or hardware capture cards;
  - some remote-desktop or VNC tools;
  - some virtual display drivers. This machine has a *MuMuPlayer Virtual Display Adapter*.
- Results can depend on the meeting app's capture mode and can change with app or driver updates.
- **What participants may still notice:**
  - Your mouse cursor is still captured.
  - Clicking into the assistant takes focus from the meeting window.

**Audio**
- **Use headphones.** With speakers, your microphone also hears the meeting, so meeting speech appears twice (as "You" too). There is no echo cancellation.
- **"Meeting" captures everything playing on the chosen output device,** including notifications and music. It cannot capture a single app.
- **The output device is fixed when listening starts.** If you switch it, for example by plugging in a headset, press **Stop**, then **Start**. "Windows default" then picks up the new device.
- **Telugu accuracy with Whisper is noticeably lower than English,** and mixed Telugu–English sentences may come out in either script. Try **large-v3** for Telugu; it is slower and a 3 GB download.
- **Speakers are not identified beyond You and Meeting.** Several remote people all appear as "Meeting".
- **The first start with a new model needs internet** and enough disk space on D:.

**AI answers**
- **Cloud services receive your meeting text.** Check that your company and the meeting participants allow this, or use Ollama.
- **Question detection is a simple rule check, not AI.** It can miss questions without a question word or "?", and it can flag rhetorical ones. Use Ctrl+Alt+A or click a question.
- **AI answers can be wrong.** Check them before you say them. Answers only know the transcript and your "About me" notes; document search arrives in Phase 4.
- **Transcription errors become AI errors.** A misheard question gets a wrong answer.
- **Free tiers have rate limits.** In a long meeting with automatic answers you may hit them; the app shows "rate limit / quota reached".
- **Local models need a fast PC.** Ollama on this 4 GB GPU shares memory with Whisper. A 3B model fits; bigger ones are slow.

**Knowledge base**
- **Scanned PDFs** (photos or images of text) and **password-protected files** can't be read, because there is no OCR. Old `.doc` / `.ppt` files must be saved as `.docx` / `.pptx` first. Excel isn't supported.
- **Search matches meaning, not exact words.** Rare names and codes (for example a ticket ID) may not be found. Check with **Try a search**.
- **Small talk can match loosely related passages.** The AI is told to ignore passages that don't help, and only cited passages appear under Sources. The AI may still cite a passage loosely.
- **Word documents have no page numbers** (Word decides pages when it displays the file), so their sources name the file only.
- **Images, charts and diagrams aren't read**, only their text. Headers and footers of Word files are skipped. Text boxes may appear twice.
- **Only the top 4 passages are used per question.** Questions that need a whole long document summarised are out of scope.
- **The search model uses about 0.75 GB of RAM** while the app runs with documents. It loads when listening starts or at the first search.

**General**
- Ctrl+Alt shortcuts can clash with AltGr keyboard layouts or other apps. Clashes are shown and can be rebound.
- Phase 1 also leaves out excluding the dashboard window from capture, position presets, a start-minimised option and click-through mode.

## Roadmap
1. ~~Desktop UI, floating assistant, shortcuts, capture-exclusion testing~~
2. ~~Audio capture (WASAPI), voice activity detection (Silero VAD), live transcription (Faster-Whisper; English and Telugu)~~ (waiting for your test)
3. ~~LLM integration and question detection (configurable OpenAI-compatible services; keys in Windows Credential Manager)~~
4. ~~Knowledge base: PDF, DOCX and PPTX, local embeddings, vector search with source references~~ (waiting for your test). SQLite with exact search is used instead of ChromaDB / FAISS: it gives the same results at this size with one less dependency, and FAISS can replace it if the knowledge base grows past about 200k passages.
5. Meeting summaries, decisions, action items, history, search and export
6. Optimisation and Windows installer (PyInstaller)
