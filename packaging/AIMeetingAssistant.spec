# PyInstaller build of the app as a folder (dist\AIMeetingAssistant). Run packaging\build.ps1 rather than this
# directly: it also checks the result and makes the installer.
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = SPECPATH + "\\.."

a = Analysis(
    [ROOT + "\\app\\main.py"],
    pathex=[ROOT],
    # No hooks exist for these: the Silero VAD model file, and the DLLs CTranslate2 loads at run time (cuDNN, OpenMP)
    datas=collect_data_files("faster_whisper"),
    binaries=collect_dynamic_libs("ctranslate2"),
    hiddenimports=["keyring.backends.Windows"],
    excludes=[
        "tkinter", "pytest", "PIL", "IPython",
        # Without hf_xet, model downloads use plain HTTPS: smaller, and no multi-GB chunk cache on C:
        "hf_xet",
        # Not loaded for transcription (checked on the running app); saves 179 MB
        "nvidia.cuda_nvrtc",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="AIMeetingAssistant",
    icon=ROOT + "\\packaging\\icon.ico",
    console=False,  # a windowed app: no console window behind it
    upx=False,  # UPX-packed DLLs trip antivirus scanners and CUDA libraries
)
coll = COLLECT(exe, a.binaries, a.datas, name="AIMeetingAssistant", upx=False)
