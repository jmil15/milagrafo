; The installer. Made by packaging/build.py, which first puts the program in build/app/Milagrafo.
; To try the installer beside a Milagrafo in use: ISCC /DApp="Milagrafo Test" /DId=MilagrafoTest Milagrafo.iss
#ifndef App
  #define App "Milagrafo"
  #define Id "{{7C5B0E0B-53A5-4B6E-9B7E-2F0C1D9A4E61}"
  #define Mutex "Milagrafo-single"
#else
  #define Mutex "Milagrafo-test"
#endif

[Setup]
AppId={#Id}
AppName={#App}
AppVersion=1.0.0
AppPublisher=Milagrafo
VersionInfoVersion=1.0.0
DefaultDirName={localappdata}\Programs\{#App}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex={#Mutex}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\Milagrafo.exe
OutputDir=..\dist
OutputBaseFilename={#StringChange(App, ' ', '-')}-Setup
Compression=lzma2/normal
WizardStyle=modern

[Tasks]
Name: autostart; Description: "Start Milagrafo with Windows"

[InstallDelete]
; Program files of an older version. Settings are elsewhere, in %APPDATA%\Milagrafo.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\app\Milagrafo\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; The model hardly gets smaller, so it is stored as it is: quicker to install.
Source: "..\models\cohere-nano\*"; DestDir: "{app}\models\cohere-nano"; Flags: recursesubdirs ignoreversion nocompression

[Icons]
Name: "{userprograms}\{#App}"; Filename: "{app}\Milagrafo.exe"

[Registry]
; The same value as the program's own menu writes, so its tick is right.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#App}"; ValueData: """{app}\Milagrafo.exe"""; Tasks: autostart

[Run]
Filename: "{app}\Milagrafo.exe"; Description: "Start Milagrafo"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Value: String;
begin
  { Only our own entry: a copy run from source has another value under the same name. }
  if Step = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#App}', Value) then
      if CompareText(Value, '"' + ExpandConstant('{app}\Milagrafo.exe') + '"') = 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#App}');
end;
