# PENDING — read this first, then continue

**2026-12-23: steps 1–4 are done** (installer rebuilt, round trip passed, soak passed, 126 tests passed). Remaining: steps 5–7.

Last updated 2026-12-21 18:47. Work was stopped on request in the middle of Phase 6 (the last phase in the spec).

## Where things stand
- **Phases 1, 3, 4 and 5 are verified by the user.** Phase 2 (live transcription) works in practice, because Phases 3–5 depend on it, but its checklist in `Readme.md` was never reported.
- **Phase 6 (testing, optimisation, Windows installer): the code is done and tested.** The steps below were interrupted.
- **The user hasn't been given the Phase 6 test steps yet.**

## Next steps, in order
1. **Rebuild the installer.** The last build was stopped while Inno Setup was writing the installer, and that broken file was deleted. `dist\AIMeetingAssistant\` itself is complete and passed its self-check.
   ```powershell
   cd d:\Ai-assistent
   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
   ```
   Expect: "All checks passed." and `dist\AIMeetingAssistant-Setup-1.0.0.exe` of about 520 MB, in about 4 minutes.
2. **Installer round trip** (it passed at 18:33 on the first build; rerun it because the build changed since):
   ```powershell
   powershell -ExecutionPolicy Bypass -File packaging\test_installer.ps1
   ```
   Expect:
   - install exit 0;
   - self-check all PASS, including "large-v3-turbo transcribed on the GPU";
   - "uninstall while running: exit 1";
   - the last line: folder / models / start menu / uninstall entry all `False`.
3. **Full soak rerun** with the fixed memory check (it compares baselines). It runs 10 minutes on the GPU:
   ```powershell
   $env:SOAK_MINUTES="10"; .venv\Scripts\python.exe -m pytest tests\test_soak.py -s
   ```
   Then replace the "A full rerun is still pending" line under "Phase 6 test results" in `Readme.md` with the result.
   - The stopped rerun showed memory flat at 2,469 MB and 112 lines at 5.5 minutes.
   - The first 15-minute run never fell behind, with the same 2,243 MB baseline at the start and the end.
4. **Full test suite:** `.venv\Scripts\python.exe -m pytest tests -q`. Last result: 126 passed, 2 skipped. The capture-probe and hotkey tests can fail when the desktop is busy; rerun them before suspecting the code.
5. **Send the user the Phase 6 message.** They want short numbered steps with exact commands:
   - Quit the running app (tray → Quit).
   - Run `dist\AIMeetingAssistant-Setup-1.0.0.exe`. If SmartScreen appears: More info → Run anyway.
   - Choose a folder on **D:** (C: is full).
   - Then the "Phase 6 checklist (your test)" in `Readme.md`.
   - Tell them: settings, AI key, documents and history are shared with the source version. The first Start listening downloads the speech model (1.6 GB); the first search downloads the search model (0.5 GB).
6. **Ask the user about 4 crash dumps** (about 1 GB on C:): `%LOCALAPPDATA%\CrashDumps\python.exe*.dmp`, from 12:29 and 12:37 on 2026-12-21. Phase 2 tests made them. They were asked once with no answer yet: **don't delete them without a yes.**
7. **Wait for the user's Phase 6 checklist result** before calling the project finished.

## What Phase 6 changed
- `app/selfcheck.py` (new): `AIMeetingAssistant.exe --self-check [report.txt]` loads every part of the app without windows, microphone or network, and writes PASS/FAIL.
- `app/main.py`:
  - `--self-check` dispatch;
  - the `AIMeetingAssistantRunning` mutex (the installer's AppMutex);
  - a missing stdout/stderr goes to `nul` (fixes a crash in model downloads in the built app and under pythonw);
  - `make_icon(size)`.
- `app/settings.py`: `APP_VERSION = "1.0.0"`; `MODELS_DIR` is next to the exe in the built app.
- `app/audio/transcriber.py`: the cuBLAS DLL path in the built app (`sys._MEIPASS\nvidia\cublas\bin`).
- `app/ui/dashboard.py`: the sidebar shows "Version 1.0.0".
- `packaging/`: `AIMeetingAssistant.spec`, `installer.iss` (per-user, no admin), `build.ps1`, `test_installer.ps1`, `icon.ico`.
- `tests/test_selfcheck.py`; `tests/test_soak.py` (opt-in with `SOAK_MINUTES`).
- `Readme.md`:
  - Install (installer), Build, Run from source, Performance (measured);
  - Phase 6 results and checklist, installer limitations;
  - spec notes: FastAPI is not used (no server needed); SQLite instead of ChromaDB / FAISS.

## Measured numbers (for the final message)
- **Installer and start:** installer 520 MB, installed 1.08 GB (736 MB of it is cuBLAS). Install takes 70 s; the app is ready 4.9 s after launch and idles at 199 MB RAM.
- **GPU transcription:** large-v3-turbo loads in 12.7 s and uses about 950 MB of GPU memory and 570 MB of RAM. An 8.4 s sentence takes 0.57 s.
- **Long meeting:** 15 minutes with both sources and no memory growth.

## Rules and gotchas
- Wait for the user's verification before moving on. Give short numbered steps with exact commands.
- **C: is nearly full (about 1 GB free).** `build.ps1` keeps TEMP and the PyInstaller cache in `.build-tmp\` on D:. Use `pip install --no-cache-dir`.
- **Tests and test launches must set `ai/provider`** to an unconfigured provider or the fake server. The default (gemini) picks up the user's real key from Credential Manager.
- **The user runs their own app** (`python -m app.main` from the IDE terminal). Never stop it: it holds the single-instance lock and the hotkeys, and uses the GPU while listening.
- **Tools installed on 2026-12-21:**
  - PyInstaller 6.22.3, in `.venv`.
  - Inno Setup 6.7.3, per-user at `D:\Tools\Inno Setup 6`. `build.ps1` finds it through the registry.
- **Safe to delete:** `.build-tmp\` (build caches) and `dist\` (build output).
