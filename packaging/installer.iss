; Inno Setup script for the AI Meeting Assistant installer. Run packaging\build.ps1, which builds
; dist\AIMeetingAssistant first and passes the version.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{4100A2F8-D9FD-4657-9E50-1F1A85674E5D}
AppName=AI Meeting Assistant
AppVersion={#AppVersion}
AppVerName=AI Meeting Assistant {#AppVersion}
; Per-user install: no administrator prompt, and the models folder inside the install folder stays writable
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\AI Meeting Assistant
DisableDirPage=no
DisableProgramGroupPage=yes
; Speech and search models (about 2.5 GB with the defaults) are downloaded into the install folder later
ExtraDiskSpaceRequired=2500000000
; WDA_EXCLUDEFROMCAPTURE needs Windows 10 version 2004 or later
MinVersion=10.0.19041
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=AIMeetingAssistantRunning
; The app started from the last wizard page inherits Setup's RedirectionGuard, which blocks the symbolic links in the
; downloaded models folder ("Unable to open file 'model.bin'"). It guards against privilege escalation, and this
; per-user installer never elevates.
RedirectionGuard=no
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\AIMeetingAssistant.exe
UninstallDisplayName=AI Meeting Assistant
OutputDir=..\dist
OutputBaseFilename=AIMeetingAssistant-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Messages]
SelectDirBrowseLabel=To continue, click Next. To use a different folder, click Browse.%n%nThe speech and document-search models (2.5 GB or more) are downloaded into this folder on first use, so pick a drive with room for them.

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\AIMeetingAssistant\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\AI Meeting Assistant"; Filename: "{app}\AIMeetingAssistant.exe"
Name: "{autodesktop}\AI Meeting Assistant"; Filename: "{app}\AIMeetingAssistant.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AIMeetingAssistant.exe"; Description: "Start AI Meeting Assistant"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; The downloaded models. Settings, meeting history and the knowledge base (in %APPDATA% / %LOCALAPPDATA%) are kept.
Type: filesandordirs; Name: "{app}\models"
