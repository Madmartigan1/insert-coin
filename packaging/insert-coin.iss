; Insert Coin's Windows installer, made with Inno Setup 6 (https://jrsoftware.org/isinfo.php, Jordan Russell and
; Martijn Laan). Built by packaging/build-windows.sh, which assembles the program folder (Payload) and passes:
;   /DAppVersion=1.2.0  /DNumericVersion=1.2.0  /DPayload=<folder>
;
; Installed for the current user only (no administrator needed) in %LOCALAPPDATA%\Programs\Insert Coin.
; Insert Coin's own files (saves, settings, library, box art) live elsewhere, in %LOCALAPPDATA%\Insert Coin and
; %APPDATA%\Insert Coin, so uninstalling (or installing a newer version) never touches them; games are never touched.
; Uninstalling also removes the start-on-login value, if Insert Coin set one, and its folder from the user's PATH.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef NumericVersion
  #define NumericVersion "0.0.0"
#endif
#ifndef Payload
  #error Build with packaging/build-windows.sh (it passes /DPayload=<the program folder>)
#endif

[Setup]
AppId={{4D6F79F2-DE28-4E54-A0A8-96231DBCA92E}
AppName=Insert Coin
AppVersion={#AppVersion}
AppVerName=Insert Coin {#AppVersion}
AppPublisher=Aleksandar Kamber
AppPublisherURL=https://github.com/Madmartigan1/insert-coin
AppSupportURL=https://github.com/Madmartigan1/insert-coin/issues
AppUpdatesURL=https://github.com/Madmartigan1/insert-coin/releases
VersionInfoVersion={#NumericVersion}
PrivilegesRequired=lowest
DefaultDirName={autopf}\Insert Coin
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#Payload}\insert-coin.ico
UninstallDisplayIcon={app}\insert-coin.ico
UninstallDisplayName=Insert Coin
ChangesEnvironment=yes
CloseApplications=yes

[Messages]
ConfirmUninstall=Remove %1 from this computer?%n%nYour saves, settings, library and box art stay where they are (in your AppData folder), so a new install carries on where you left off. Your games are never touched.

[Tasks]
Name: "desktopicon"; Description: "Put Insert Coin on the desktop"; GroupDescription: "Shortcuts:"; Flags: unchecked

[InstallDelete]
; A newer version replaces the program folder whole: nothing left over from the old one
Type: filesandordirs; Name: "{app}\insert-coin"
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Insert Coin"; Filename: "{app}\python\pythonw.exe"; \
    Parameters: "-s -X utf8 ""{app}\insert-coin\insert_coin.py"""; WorkingDir: "{app}"; \
    IconFilename: "{app}\insert-coin.ico"; Comment: "Browse and play your retro games with a controller"
Name: "{autodesktop}\Insert Coin"; Filename: "{app}\python\pythonw.exe"; \
    Parameters: "-s -X utf8 ""{app}\insert-coin\insert_coin.py"""; WorkingDir: "{app}"; \
    IconFilename: "{app}\insert-coin.ico"; Comment: "Browse and play your retro games with a controller"; Tasks: desktopicon

[Registry]
; insert-coin in a terminal (new terminals see it)
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; \
    Check: NotOnPath(ExpandConstant('{app}'))
; Start on login is Insert Coin's own choice (insert-coin --autostart, or the setup's question): nothing is written
; here at install, but an uninstall takes the value away, so Windows doesn't try to start a removed program
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Insert Coin"; \
    Flags: uninsdeletevalue dontcreatekey
; The graphics chip Insert Coin asked Windows for (insertcoin/gpu.py; two-chip computers only): its values name this
; install's Python, so they go with it
Root: HKCU; Subkey: "Software\Microsoft\DirectX\UserGpuPreferences"; ValueType: none; ValueName: "{app}\python\python.exe"; \
    Flags: uninsdeletevalue dontcreatekey
Root: HKCU; Subkey: "Software\Microsoft\DirectX\UserGpuPreferences"; ValueType: none; ValueName: "{app}\python\pythonw.exe"; \
    Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-s -X utf8 ""{app}\insert-coin\insert_coin.py"""; \
    WorkingDir: "{app}"; Description: "Start Insert Coin"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Anything Python wrote in the program's own folders (Insert Coin's files are elsewhere and stay)
Type: filesandordirs; Name: "{app}\insert-coin"
Type: filesandordirs; Name: "{app}\python"
; Insert Coin's note that it asked Windows for a graphics chip (removed above), so a new install asks again
Type: files; Name: "{localappdata}\Insert Coin\gpu.json"

[Code]
function NotOnPath(Dir: string): Boolean;
var
  Paths: string;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) then
    Result := True
  else
    Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';') = 0;
end;

procedure TakeOffPath(Dir: string);
var
  Paths: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) then exit;
  Paths := ';' + Paths + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Paths));
  if P = 0 then exit;
  Delete(Paths, P, Length(Dir) + 1);
  Paths := Copy(Paths, 2, Length(Paths) - 2);
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Paths);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then TakeOffPath(ExpandConstant('{app}'));
end;
