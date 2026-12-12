; The Windows setup program of GridHorizon (Inno Setup 6). Built by release/build.py, which
; passes Version, Numbers, Source, Out, OutputName and Icon.
#define Name "GridHorizon"

[Setup]
; never change the AppId: Windows recognises an update of an installed copy by it
AppId={{7C1F3E52-9B0D-4A86-A5E4-2D6B8F40C9A1}
AppName={#Name}
AppVersion={#Version}
VersionInfoVersion={#Numbers}
DefaultDirName={autopf}\{#Name}
DisableProgramGroupPage=yes
; for the person who runs it only: no administrator rights, no question of Windows about them
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Out}
OutputBaseFilename={#OutputName}
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\{#Name}.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; libraries of an older version must not stay behind; loaded maps and plans lie elsewhere
Type: filesandordirs; Name: "{app}\_internal"
; the browser shortcut had a German name up to now
Type: files; Name: "{autoprograms}\{#Name} (im Browser).lnk"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"
Name: "{autoprograms}\{#Name} (in browser)"; Filename: "{app}\{#Name}.exe"; Parameters: "--browser"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Name}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Name}.exe"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent
