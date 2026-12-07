; Installeur GrabBox (Inno Setup 6). Compilé par build.ps1 : le dossier build\dist\GrabBox doit exister.
#define AppName "GrabBox"
#define AppVersion "1.1.0"

[Setup]
AppId={{B7E1C0D4-5A2F-4E3B-9C61-7D8A2F4E1B90}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Viisp
DefaultDirName={code:DefaultDir}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=GrabBox-Setup-{#AppVersion}
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\GrabBox.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le bureau"

[Files]
Source: "..\build\dist\GrabBox\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
; même identifiant que l'app (Viisp.GrabBox) : un seul bouton dans la barre des tâches
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\GrabBox.exe"; AppUserModelID: "Viisp.GrabBox"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\GrabBox.exe"; Tasks: desktopicon; AppUserModelID: "Viisp.GrabBox"

[Run]
Filename: "{app}\GrabBox.exe"; Description: "Lancer GrabBox"; Flags: nowait postinstall skipifsilent
; mise à jour automatique (autoupdate.py) : l'installeur discret rouvre l'app une fois fini
Filename: "{app}\GrabBox.exe"; Parameters: "{param:relaunch|}"; Flags: nowait; Check: IsUpdate

[Code]
// installer sur D (D:\Apps\<app>) quand ce disque existe, pour ne pas remplir C
function DefaultDir(Param: String): String;
begin
  if DirExists('D:\') then
    Result := 'D:\Apps\{#AppName}'
  else
    Result := ExpandConstant('{autopf}\{#AppName}');
end;

// /update=1 : installation lancée par l'app elle-même (mise à jour automatique)
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:update|0}') = '1';
end;
