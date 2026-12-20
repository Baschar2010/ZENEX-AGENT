; Inno Setup Script fuer ZENEX AGENT v1.1.0 (Windows 10/11, x64 / ARM64)
; Kompilieren mit: iscc installer\ZENEX-AGENT.iss

#define MyAppName "ZENEX AGENT"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Baschar2010"
#define MyAppURL "https://github.com/Baschar2010/ZENEX-AGENT"
#define MyAppExeName "Start ZENEX.cmd"

[Setup]
AppId={{7B2E4C91-3A5F-4D8E-9C1A-ZENEXAGENT110}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\ZENEX-AGENT
DefaultGroupName={#MyAppName}
LicenseFile=..\LICENSE
OutputDir=..\dist-installer
OutputBaseFilename=ZENEX-AGENT-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible arm64
ArchitecturesInstallIn64BitMode=x64compatible arm64
UninstallDisplayIcon={app}\assets\ultron-logo.png

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; GroupDescription: "Zusätzliche Verknüpfungen:"
Name: "downloadmodel"; Description: "Passendes kostenloses Hugging-Face-Modell automatisch herunterladen (empfohlen)"; GroupDescription: "Lokale KI:"

[Files]
Source: "..\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: ".git\*,.venv\*,frontend\node_modules\*,dist-installer\*,__pycache__\*,*.pyc"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} reparieren"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\zenex-setup.ps1"" -Mode repair -WithVoice -WithDesktop"
Name: "{group}\{#MyAppName} aktualisieren"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\zenex-setup.ps1"" -Mode update -WithVoice -WithDesktop"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\zenex-setup.ps1"" -Mode install -WithVoice -WithDesktop"; StatusMsg: "Richte Python, Abhängigkeiten und passendes lokales KI-Modell ein…"; Flags: runascurrentuser waituntilterminated; Tasks: downloadmodel
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\zenex-setup.ps1"" -Mode install -SkipModelDownload -WithVoice -WithDesktop"; StatusMsg: "Richte Python und Abhängigkeiten ein…"; Flags: runascurrentuser waituntilterminated; Tasks: not downloadmodel
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} jetzt starten"; Flags: nowait postinstall skipifsilent shellexec

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\zenex-setup.ps1"" -Mode uninstall"; RunOnceId: "ZenexUninstall"; Flags: runhidden
