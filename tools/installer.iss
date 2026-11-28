; Inno Setup Skript: DartVisionTrainer-Setup.exe
; Voraussetzung: python tools/build_exe.py wurde erfolgreich ausgeführt
; Build:  ISCC.exe tools\installer.iss

#define MyAppName "DartVision NEO Trainer"
#define MyAppVersion "0.1.2"
#define MyAppPublisher "DartVision NEO Projekt"
#define MyAppExeName "DartVisionTrainer.exe"

[Setup]
AppId={{7E3C2B91-6D24-4B7A-9A55-2C4F8E1D9B603}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\DartVisionTrainer
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputBaseFilename=DartVisionTrainer-Setup
OutputDir=..\dist\installer
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; GroupDescription: "Zusätzlich:"

[Files]
Source: "..\dist\DartVisionTrainer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} jetzt starten"; Flags: nowait postinstall skipifsilent
