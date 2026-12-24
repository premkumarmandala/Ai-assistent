# AI Meeting Assistant (Windows) 1.0 — Phase 6

A personal assistant for Windows that sits beside Zoom, Google Meet and Microsoft Teams.
- **Capture exclusion:** the floating assistant window asks Windows to leave it out of screen captures. When you share your entire screen, participants should see what is behind it, not the assistant.
- **Live transcription (Phase 2):** the app transcribes your microphone ("You") and the meeting audio ("Meeting") on your own laptop.
- **AI answers (Phase 3):** questions asked in the meeting are detected, and a short answer you can say streams into the assistant. You choose the AI service: Google Gemini, OpenAI, Ollama (local) or any OpenAI-compatible service.
- **Knowledge base (Phase 4):** add your resume, project documents and slides (PDF, DOCX, PPTX). Answers use the passages that match each question and name the file and page they came from.
- **Meeting history (Phase 5):** each meeting is saved as it happens. When it ends, the AI writes a summary with key points, decisions and action items. You can search past meetings and export them as PDF or Markdown.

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
| 4. Knowledge base: documents, local embeddings, search, source references | Done. Verified by the user on 2026-12-21 (sources showing) |
| 5. Meeting history: summaries, decisions, action items, Q&A, search, export | Done. Verified by the user on 2026-12-21 (summary showing) |
| 6. Testing, optimisation, Windows installer | **Done: waiting for your test** ([checklist](#phase-6-checklist-your-test)) |

**Privacy:**
- Audio never leaves the laptop. Transcription runs locally. After the one-time model download from Hugging Face it works offline.
- **With a cloud AI service (Gemini, OpenAI, custom), the recent meeting transcript, your "About me" notes and the document passages that match a question are sent to that service** to generate answers. Ollama runs on this computer and keeps everything local.
- Documents are read and indexed on the laptop by a local model. Whole documents are never uploaded.
- **When a meeting ends, its whole transcript and your notes are sent to the AI service to write the summary** (turn this off on the Meeting History page). Meetings are saved on this laptop only, unencrypted.
- API keys are stored in **Windows Credential Manager**, never in the settings file, the log or the screen.

**How it works inside:** [illustrated guides for each feature](docs/how-it-works/README.md), written for readers who don't know AI.

## Requirements
- Windows 10 version 2004 (build 19041) or later, 64-bit. Developed on Windows 11 build 26300.
- Optional: an NVIDIA GPU for fast transcription. It was developed on an RTX 3050 Laptop with 4 GB. Without one, the app uses the CPU.
- Disk space, on the drive you install to: about 1.5 GB for the app, plus 2.1 GB of models downloaded on first use (large-v3-turbo 1.6 GB, document search 0.5 GB; large-v3 is another 3 GB if you pick it).
- Memory: see [Performance](#performance-measured-2026-12-21). An 8 GB laptop works; close other heavy apps during meetings.

## Install (Windows installer)
1. Run `AIMeetingAssistant-Setup-1.0.0.exe`. No administrator rights are needed: it installs for your Windows account only.
2. **"Windows protected your PC"** may appear, because the installer isn't code-signed. Click **More info → Run anyway**. Only do this for an installer you built yourself or got from someone you trust.
3. **Choose the folder.** The models are downloaded into it later, so pick a drive with at least 4 GB free, for example `D:\AI Meeting Assistant`.
4. Finish. The app starts, and a Start menu entry **AI Meeting Assistant** is added (a desktop shortcut is optional).
5. The first **Start listening** downloads the speech model (1.6 GB, a few minutes). The first document you add downloads the search model (0.5 GB).

**Uninstall:** Windows Settings → Apps → Installed apps → **AI Meeting Assistant** → Uninstall. It removes the program and its downloaded models. Your settings, meeting history and knowledge base stay in `%APPDATA%\AIMeetingAssistant` and `%LOCALAPPDATA%\AIMeetingAssistant`: delete those folders to remove them too. API keys stay in Windows Credential Manager (delete them in Settings → AI service first, or in Credential Manager).

To install a newer version, run its installer: it replaces the program and keeps your data and models. Quit the app first (the installer asks you to if it's running).

## Build the installer (developers)
Needs the source setup below, plus PyInstaller and [Inno Setup 6](https://jrsoftware.org/isinfo.php):
```powershell
cd d:\Ai-assistent
.venv\Scripts\python.exe -m pip install --no-cache-dir pyinstaller
winget install JRSoftware.InnoSetup
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```
- `build.ps1` builds the app folder with PyInstaller, runs the built app's **self-check**, then makes the installer with Inno Setup. It stops if any step fails.
- Output: `dist\AIMeetingAssistant\` (the app, runs without installing) and `dist\AIMeetingAssistant-Setup-1.0.0.exe`.
- Build caches and temporary files go to `.build-tmp\` on the project drive, not drive C:.
- **Self-check:** `AIMeetingAssistant.exe --self-check report.txt` loads every part of the app without showing windows, opening the microphone or sending anything, and writes a PASS/FAIL report. It covers Qt and PDF export, the capture-exclusion API, audio devices, voice detection, CTranslate2 and cuBLAS on the GPU, document reading and search, the AI client, HTTPS certificates, Credential Manager and SQLite. If models are already downloaded, it also loads the speech and search models and runs each once. Useful when something doesn't work on another PC.
- The version is `APP_VERSION` in `app/settings.py`.

## Run from source (developers)
Python 3.12 (64-bit) and about 2.5 GB for the Python packages.
```powershell
cd d:\Ai-assistent
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
```
`--no-cache-dir` keeps pip from filling up drive C:.

```powershell
.venv\Scripts\python.exe -m app.main      # with a console (log output visible)
.venv\Scripts\pythonw.exe -m app.main     # without a console window
```
- The dashboard and the floating assistant open together.
- Closing the dashboard keeps the app running in the system tray. Right-click the tray icon and choose **Quit** to exit.
- Only one copy can run at a time. Starting a second copy shows "already running".
- The **first** time you start listening, the speech model is downloaded to the `models` folder next to the program (`d:\Ai-assistent\models` from source, the install folder when installed). large-v3-turbo is about 1.6 GB. Later starts take about 10 seconds to load it.

## Global shortcuts
| Shortcut | Action |
|---|---|
| Ctrl+Alt+L | Start listening, then pause or resume |
| Ctrl+Alt+H | Show / hide the assistant |
| Ctrl+Alt+P | Compact presentation mode (only AI suggestions) |
| Ctrl+Alt+D | Show the dashboard |
| Ctrl+Alt+X | Toggle capture exclusion (useful when testing in a live share) |
| Ctrl+Alt+A | Answer the last thing said (when a question was missed) |
| Ctrl+Alt+E | More detail on the last answer |
| Ctrl+Alt+T | Talking points for the current topic |
| Ctrl+Alt+Q | Type a question (puts the cursor in the chat box) |

You can change them under **Settings → Global keyboard shortcuts**. Each one shows **Active** or **Not active**. A shortcut is not active when another app already uses it; hover over the status to see why.
On the development machine, Ctrl+Alt+M and Ctrl+Alt+S were already taken by other apps.

## Meeting history (Phase 5)
### Use it
1. Start listening as usual (**Start listening** or Ctrl+Alt+L). The meeting is saved line by line from the first thing said. **Pause** keeps the same meeting.
2. Type anything you want to keep in the assistant's **Important notes** box. The notes are saved with the meeting.
3. When the meeting is over, click **Stop** on the Live Assistant page, or **End meeting** in the tray menu.
   - The assistant shows **Meeting saved** and clears itself for the next meeting.
   - The AI writes the summary in the background (a few seconds).
   - **New meeting** saves the current one and keeps listening, for back-to-back meetings.
4. Open **Meeting History**. The newest meeting is selected and shows:
   - title, date and length;
   - **Summary**, **Key discussion points**, **Decisions**, **Action items** (as checkboxes) and **Open questions**;
   - **Questions and AI answers**: every question the assistant answered, with its answer and sources;
   - **My notes** and the full **Transcript** with times.
5. **Search** looks through titles, summaries, notes, transcripts, questions and answers (English or Telugu) and highlights the first match.
6. **Export...** saves the selected meeting as **PDF** or **Markdown**. **Summarize** writes or rewrites the summary, for example after an AI error or a quit. **Delete** removes meetings for good (asks first).

### How it works
- **Saving:** each finished transcript line is written to SQLite at once, so a crash or power cut loses at most the line being spoken. Nothing is saved until something is said.
- **The summary** is one request to the AI service set up in Settings. It gets the transcript and your notes, not the AI answers, and it is told to report only what was said.
  - Meetings over about 20,000 words (about 2.5 hours) are summarised from their last 20,000 words.
  - If the AI service fails or isn't set up, the meeting is still saved: click **Summarize** later.
- **Quitting the app mid-meeting** saves it without a summary (there is no time to wait for the AI).
- **Turning it off:** clear **Save meetings to this computer** (nothing is saved) or **Write a summary with the AI when a meeting ends** (no transcript is sent for summaries).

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
- **Question detection** runs instantly on the laptop, with no AI call, on final lines from the meeting and from you. **Settings → AI service → Answer questions from** can be set to **Meeting only**. A line counts as a question if:
  - it ends in "?";
  - it starts like a question or request ("what / how / why / can you / could you / explain / tell me / walk me through…"); or
  - it contains a Telugu question word (ఏమిటి, ఎందుకు, ఎలా, ఎప్పుడు, ఎక్కడ, ఎవరు…).
  - A "?" that belongs to a tag ("…, right?", "…, okay?", "…, huh?") doesn't count.
  - The same question within 60 s is ignored, and so is the same question heard by the microphone through your speakers within 4 s (answered once, not twice).
- **Answers stream** into **AI Suggestions**:
  - **Short** (default): 2–4 points to say, ending with **"You could ask:"** follow-up questions.
  - Answers are in the question's language (English or Telugu). The AI is told to say when it is unsure rather than invent facts.
  - A newer question cancels the answer still being written.
- **Buttons** under the suggestions (also available as hotkeys):
  - **More detail** (Ctrl+Alt+E): a longer, structured answer, with an example or code for technical questions.
  - **Talking points** (Ctrl+Alt+T): 3–5 points on the current topic, plus questions you may be asked.
  - **Stop**: stops the current answer.
- **Chat box:** type a question under AI Suggestions and press Enter (or press Ctrl+Alt+Q to jump there). It's answered with the meeting transcript and your documents. Follow-ups such as "give an example" work: the last 3 typed questions and the start of their answers (400 characters each) are sent along, so they cost only a few hundred tokens. Typed questions and answers are saved with the meeting.
- **Clicking** a question in **Detected questions** answers it again.
- **Ctrl+Alt+A** answers the last line said, even if it wasn't detected as a question.
- **Speed:** Gemini "thinks" before answering (about 3 s per answer measured with 2.5 Flash). The app turns that off for Gemini 2.5 Flash and lowers it for other Gemini models, which also saves tokens. If a model refuses the setting, the question is asked again without it.
- Turn off **Answer detected questions automatically** to answer only when you click or press a hotkey. **Answer length** sets the default format.
- **Conversation memory:**
  - The last ~2,500 words are sent word for word.
  - Older parts are folded into a short summary by the AI in the background, so long meetings stay within limits.
  - This memory is cleared when the meeting ends. The meeting itself is saved to Meeting History (Phase 5).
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
- **Memory:** the overlay keeps the last 1,000 transcript lines. Meeting History keeps all of them.

## Features (Phase 1)
- **Dashboard** with five sections: Dashboard, Live Assistant, Knowledge Base, Meeting History, Settings.
  Knowledge Base and Meeting History are placeholders until Phases 4 and 5.
- **Floating assistant:**
  - Frameless and always on top (optional), with no taskbar button.
  - Drag it by the header and resize it from the bottom-right corner, or pick a size under **Settings → Appearance → Assistant size** (Small 340×560, Medium 400×680, Large 520×820, Extra large 640×960). The size keeps the window's top-right corner and stays on the screen.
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

## Performance (measured 2026-12-21)
On the development laptop: 12 logical CPUs, 7.7 GB RAM, RTX 3050 Laptop GPU with 4 GB.

| What | Measured |
|---|---|
| Start of the installed app to window up and ready | 4.9 s (first start after installing) |
| Idle, not listening | 199 MB RAM |
| Loading the speech model when listening starts | 12.7 s (large-v3-turbo on the GPU, first time in a session) |
| Listening on the GPU | about 950 MB GPU memory, 570 MB RAM |
| Transcribing an 8.4-second sentence on the GPU | 0.57 s (about 15× faster than real time); Auto language adds 0.4 s |
| Listening on the CPU (no NVIDIA GPU, small model) | about 310 MB RAM for the model |
| Document search model, once you have documents | about 0.75 GB RAM; a search takes about 10 ms |
| **15-minute meeting**, microphone and meeting audio both talking | kept up with real time; 312 lines, all saved; **no memory growth** (same baseline at the start and the end) |
| Installer / installed size | 520 MB / 1.08 GB (736 MB of it is NVIDIA's cuBLAS, for GPU transcription) |

**What was optimised:**
- The build leaves out what the app never loads: NVRTC (179 MB, checked against the running app), the `hf_xet` download accelerator and test-only packages.
- The rest measured fine, so no code was changed for speed. The `openai` package (1.1 s of the 2 s startup) still loads at start, so your first answer isn't delayed instead.
- Memory stays bounded however long the meeting runs: the overlay keeps 1,000 lines, the AI memory about 4,000 words, and the history is on disk.

## Where things are stored
- Settings: `%APPDATA%\AIMeetingAssistant\settings.ini`
- Log: `%LOCALAPPDATA%\AIMeetingAssistant\app.log` (rotates at 1 MB, 3 backups). Transcript text is never logged.
- Speech and document-search models: the `models` folder next to the program (`d:\Ai-assistent\models` from source; the install folder when installed)
- Self-check report: `%LOCALAPPDATA%\AIMeetingAssistant\self-check.txt` unless you give another path
- API keys: Windows Credential Manager, under the `AIMeetingAssistant` entries. AI prompts and answers are never logged.
- Knowledge base: `%LOCALAPPDATA%\AIMeetingAssistant\knowledge.db` (SQLite: extracted text and vectors, not your files). Delete it to start over.
- Meeting history: `%LOCALAPPDATA%\AIMeetingAssistant\meetings.db` (SQLite: transcripts, AI answers, notes, summaries; unencrypted). Delete it to erase all history.

## Project structure
```
app/
  main.py               entry point: app, tray, hotkey wiring, logging, single-instance lock
  settings.py           defaults + QSettings (INI) storage, version, folders
  selfcheck.py          --self-check: loads every part of the app and writes a PASS/FAIL report
  audio/                audio capture and speech recognition (no Qt UI code)
    capture.py          WASAPI mic + loopback streams, 16 kHz mono conversion, device listing
    vad.py              streaming Silero VAD + utterance segmenter
    transcriber.py      Faster-Whisper loading (GPU with CPU fallback, offline after download)
    pipeline.py         worker thread: capture -> VAD -> Whisper; pause/resume, device recovery
  ai/                   AI answers (no Qt UI code)
    providers.py        provider presets, keys in Credential Manager, OpenAI-compatible client, readable errors
    questions.py        question detection (English + Telugu)
    prompts.py          answer / detail / talking-points / summary / meeting-notes prompts
    assistant.py        transcript -> questions -> (document search) -> streamed answers with sources; memory;
                        meeting notes (summary, decisions, action items) for a finished meeting
  kb/                   knowledge base (no Qt UI code)
    documents.py        text from PDF (pypdf), DOCX / PPTX (standard library), TXT / MD; passage splitting
    embedder.py         multilingual-e5-small on the CPU (onnxruntime), offline after the first download
    store.py            SQLite documents + passages + vectors; add / remove / search
  history/              meeting history
    store.py            SQLite meetings + lines + answers; search; Markdown / PDF export
    recorder.py         saves the live meeting, ends it, asks the AI for the summary
  win/                  Windows integration (ctypes, no pywin32)
    capture.py          Set/GetWindowDisplayAffinity, build check, error messages
    capture_selftest.py screenshot-based exclusion self-test
    hotkeys.py          RegisterHotKey + WM_HOTKEY native event filter, hotkey parser
  ui/                   PySide6 user interface
    theme.py            dark/light palettes + stylesheet
    overlay.py          floating assistant window
    dashboard.py        main window and the five sections
packaging/
  AIMeetingAssistant.spec   PyInstaller build (app folder)
  installer.iss             Inno Setup installer (per-user, no admin)
  build.ps1                 build -> self-check -> installer
  test_installer.ps1        installer round trip: install -> self-check -> start -> uninstall
  icon.ico                  program icon
tests/
  test_capture.py  test_hotkeys.py            Phase 1
  test_vad.py  test_transcriber.py            Phase 2 units (real models)
  test_pipeline.py                            Phase 2 pipeline with fake devices
  test_audio_devices.py                       real mic / loopback hardware
  test_questions.py  test_ai_providers.py  test_assistant.py   Phase 3 (no real API key needed)
  fake_llm_server.py                          local OpenAI-compatible test server (streaming, errors)
  test_documents.py  test_knowledge_base.py   Phase 4 (real embedding model)
  data/kb_design.docx kb_faq.pdf kb_pitch.pptx   test documents made with Word / PowerPoint (fictional content)
  test_history.py                             Phase 5 (fake AI server, no real API key)
  test_selfcheck.py                           Phase 6: the build's self-check also passes from source
  test_soak.py                                Phase 6: long meeting, memory and speed (opt-in: SOAK_MINUTES)
  e2e_external.py                             external check against the running app
  data/speech_en.wav                          English test sentence (Windows text-to-speech)
```

## Tests
The tests need a real, unlocked Windows desktop. They do not work in headless CI.
```powershell
.venv\Scripts\python.exe -m pytest tests -v
$env:AUDIO_E2E="1"; .venv\Scripts\python.exe -m pytest tests\test_audio_devices.py -v   # plays a sentence aloud
$env:SOAK_MINUTES="15"; .venv\Scripts\python.exe -m pytest tests\test_soak.py -s       # a 15-minute meeting
.venv\Scripts\python.exe -m app.main --self-check report.txt                            # or the built exe
```

### Phase 6 test results (2026-12-21)
**pytest: 126 passed, 2 skipped** (the skips are the opt-in sound and soak tests).
- The first full run had 3 failures from desktop interference: the capture probe square was covered, and a hotkey press was disturbed. Both passed on rerun, and so did the second full run. The Phase 1 code wasn't changed.
- **Soak test, 15 minutes on the GPU:** both sources talking. It kept up with real time, and every line reached the overlay. Memory moved between the same few levels throughout (2.24–2.63 GB committed), with the same baseline at the start and the end. The AI memory stayed under 4,000 words.
  - The run failed its own memory check, which compared two single samples taken at different moments. The check now compares baselines.
  - **Rerun with the fixed check (2026-12-23), 10 minutes on the GPU: passed.** Memory baseline 2,466 → 2,467 MB (+1 MB), 206 lines, all saved, no falling behind.
- **Rebuilt installer (2026-12-23):** build self-check all PASS; installer round trip passed again: GPU transcription in the installed app, uninstall refused while running, clean uninstall. Test suite: 126 passed, 2 skipped.
- **Built app self-check** (in `build.ps1`): all PASS. That includes the capture-exclusion API, audio devices, voice detection, CTranslate2 with cuBLAS on the GPU, PDF export, HTTPS certificates and Credential Manager.
- **Installer round trip** (silent install into a test folder on D:):
  - installed in 70 s, with a Start menu entry and an uninstall entry;
  - the **installed** app's self-check with models present: large-v3-turbo **transcribed on the GPU**, and the search model embedded a question;
  - real start: ready in 4.9 s, capture exclusion "Excluded (API confirmed)";
  - uninstalling **while the app runs is refused**;
  - after quitting, uninstall removed the program, the downloaded models, the Start menu entry and the uninstall entry.
- **Bugs found and fixed while testing the build:**
  - **Model downloads crashed without a console.** Download progress bars write to `stderr`, which doesn't exist in the built app or under `pythonw`, so adding the first document would have crashed with `AttributeError`. Reproduced; fixed by pointing missing streams at `nul`; regression test added.
  - **GPU libraries not found in the built app.** cuBLAS sits in a different place in the built app, so transcription would have quietly fallen back to the CPU. Fixed; the self-check now loads cuBLAS by name, the way CTranslate2 does.

### Phase 5 test results (2026-12-21)
**pytest: 123 passed, 1 skipped** (whole suite). The AI side used the local fake AI server, not a real provider.

- **Saving:** lines, answers and notes are saved and survive reopening the database. Previews and empty lines are not saved. Nothing is saved when saving is turned off. Deleting a meeting deletes its lines and answers.
- **Meetings:** created by the first line; Stop ends it and the next line starts a new one. Notes alone are still saved. Deleting the meeting in progress makes the next line start a new one. Meeting ids are never reused, so a late summary can't land on another meeting.
- **Summary:** the AI's title replaces the default one; the summary keeps its sections and action-item checkboxes. The prompt holds the transcript and notes but not the AI answers. AI not set up or key rejected: a readable "summary failed" message and the meeting stays saved. A meeting over 20,000 words is cut from the start.
- **Search:** title, summary, notes, transcript, questions and answers; any letter case; Telugu; `%` and `_` are searched literally.
- **Export:** Markdown equals the History view. The PDF has the title, sections, notes and transcript, and was rendered back to an image to check it: **Telugu is drawn correctly**.
- **UI walk-through, dark and light themes:** a meeting played through the real signals, then Stop:
  - the assistant showed "Meeting saved" and cleared;
  - the summary appeared in History with the AI's title;
  - search found and highlighted the match;
  - export to PDF and delete worked.
- **Real app start** from empty folders: no errors, `meetings.db` created.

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

### Phase 6 checklist (your test)
| # | Scenario | Result |
|---|---|---|
| 1 | Quit the running app (tray → Quit). Run `dist\AIMeetingAssistant-Setup-1.0.0.exe`, pick a folder on D:, finish. The app starts by itself | Not tested |
| 2 | Start menu → **AI Meeting Assistant** opens it. Your settings, AI key, documents and meeting history are already there (they're shared with the source version) | Not tested |
| 3 | **Start listening.** The first time it downloads the speech model (a few minutes), then transcribes as before on the GPU | Not tested |
| 4 | **Try a search** on the Knowledge Base page (the first time downloads the search model), then a question with Sources, then **Stop** and check the summary | Not tested |
| 5 | Zoom with an entire-screen share: the assistant of the **installed** app is still not visible on the phone | Not tested |
| 6 | Settings → Apps → **AI Meeting Assistant** → Uninstall. The install folder is gone; running the source version still shows your history | Not tested |

### Phase 5 checklist (your test)
| # | Scenario | Result |
|---|---|---|
| 1 | Start listening, play a YouTube interview or join a meeting for 3–5 minutes, type a note, then click **Stop**. The assistant says **Meeting saved** | Not tested |
| 2 | **Meeting History** shows the meeting. Within a few seconds the summary appears, with a title, decisions and action items that match what was said | Not tested |
| 3 | The meeting shows the answered questions, your note and the full transcript | Not tested |
| 4 | **Search** for a word that was said. The meeting is found and the word highlighted | Not tested |
| 5 | **Export...** as PDF and open it. It looks right (Telugu too, if you used it) | Not tested |
| 6 | **Delete** a test meeting. It disappears | Not tested |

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

Phase 4 result (user, 2026-12-21): "it works, sources showing" ✅. Items weren't reported individually.

Phase 5 result (user, 2026-12-21): "it works, summary showing" ✅. Items weren't reported individually.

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
- **AI answers can be wrong.** Check them before you say them. Answers only know the transcript, your "About me" notes and the matching document passages.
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

**Meeting history**
- **Summaries can be wrong or miss things,** like the answers. Action items and decisions come from the transcript, so transcription errors carry over. Check them before you send them to anyone.
- **Meetings are stored unencrypted** in `meetings.db`. Anyone who can sign in to your Windows account can read them.
- **Pause doesn't end a meeting.** If you only pause at the end, the next meeting continues the same record: click **Stop** (or tray → **End meeting**) between meetings.
- **Quitting during a meeting saves it without a summary,** and the last sentence being spoken may be lost. Click **Summarize** in Meeting History.
- **Meetings over about 2.5 hours are summarised from their end only.** The full transcript is still saved.
- **Ollama:** small local models may not fit a long transcript in their context window and summarise only part of it.
- **Telugu in exported PDFs** displays correctly, but copying or searching Telugu text inside the PDF may not work (the glyphs are drawn, not mapped back to letters). The Markdown export keeps the text.
- **Search is plain text matching,** not meaning: it finds the words you type. Titles can't be renamed yet.

**Installer and performance**
- **The installer and app aren't code-signed.** Windows SmartScreen warns on first run, and some antivirus tools flag PyInstaller apps by mistake. Code signing needs a paid certificate.
- **Models aren't in the installer** (it would be 2–5 GB bigger). The first start needs internet once to download them.
- **The default install folder is on drive C:** (`%LOCALAPPDATA%\Programs`). If C: is short of space, pick another drive on the folder page.
- **The speech engine reserves about 2.4 GB of virtual memory** (CTranslate2) while it actually uses about 0.6 GB of RAM. The reservation counts against Windows' commit limit (RAM + page file): if C: is full and the page file can't grow, Windows may warn about low memory.
- **Only Windows 10 2004+ 64-bit.** The installer refuses older versions, because capture exclusion needs them.

**General**
- Ctrl+Alt shortcuts can clash with AltGr keyboard layouts or other apps. Clashes are shown and can be rebound.
- Phase 1 also leaves out excluding the dashboard window from capture, position presets, a start-minimised option and click-through mode.

## Roadmap
1. ~~Desktop UI, floating assistant, shortcuts, capture-exclusion testing~~
2. ~~Audio capture (WASAPI), voice activity detection (Silero VAD), live transcription (Faster-Whisper; English and Telugu)~~ (waiting for your test)
3. ~~LLM integration and question detection (configurable OpenAI-compatible services; keys in Windows Credential Manager)~~
4. ~~Knowledge base: PDF, DOCX and PPTX, local embeddings, vector search with source references~~ SQLite with exact search is used instead of ChromaDB / FAISS: it gives the same results at this size with one less dependency, and FAISS can replace it if the knowledge base grows past about 200k passages.
5. ~~Meeting summaries, decisions, action items, history, search and export~~
6. ~~Testing, optimisation and Windows installer (PyInstaller + Inno Setup)~~ (waiting for your test)

**Spec stack notes:**
- **FastAPI is not used.** Nothing needs a web server: the UI, audio, AI and storage all run in one desktop process and talk through Qt signals. A local server would only add an open port. It becomes useful if you later want a browser or phone companion.
- **SQLite instead of ChromaDB / FAISS** for document search (see Phase 4): same results at this size, one less dependency.
- **Inno Setup** makes the installer around the PyInstaller build, because PyInstaller alone makes a folder, not an installer.
