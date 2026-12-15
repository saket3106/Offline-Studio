; Offline Studio installer (Phase 6, 2026-12-01). Built by tools/build_installer.py, which stages the same files as the
; portable zip (tools/make_release_zip.py --stage) and passes:
;   /DAppVersion=1.2.0  /DSourceDir=<staged OfflineStudio folder>  /DOutputDir=<folder>  [/DCompression=lzma2/max]
;
; Layout under {app} (default %LOCALAPPDATA%\Programs\OfflineStudio, no administrator prompt):
;   Application\   program files: replaced on every upgrade
;   Models\        Engines\, OCR\ and the two speech models in Whisper\ ship here; downloaded models are the user's and are never replaced or uninstalled
;   UserData\      chats, settings, images, logs, diagnostics: never written by setup, never uninstalled
; The app keeps its data in UserData whenever that folder sits beside Application (integrated_runtime.default_data_dir).

#ifndef AppVersion
  #error Pass /DAppVersion=<version>, for example /DAppVersion=1.2.0
#endif
#ifndef SourceDir
  #error Pass /DSourceDir=<staged OfflineStudio folder> (tools/build_installer.py does this)
#endif
#ifndef OutputDir
  #define OutputDir "..\..\Releases"
#endif
#ifndef Compression
  #define Compression "lzma2/normal"
#endif
#define AppExe "Application\Offline Studio.exe"

[Setup]
; Never change AppId: upgrades and the Add/Remove Programs entry are matched by it.
AppId={{820AD2CC-67E7-4CAB-9B2D-84FE3C4BF669}
AppName=Offline Studio
AppVersion={#AppVersion}
AppVerName=Offline Studio {#AppVersion}
AppPublisher=Offline Studio
AppPublisherURL=https://github.com/saket3106/Offline-Studio
AppSupportURL=https://github.com/saket3106/Offline-Studio/issues
AppUpdatesURL=https://github.com/saket3106/Offline-Studio/releases
DefaultDirName={localappdata}\Programs\OfflineStudio
UsePreviousAppDir=yes
DefaultGroupName=Offline Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=OfflineStudio-{#AppVersion}-Setup-x64
SetupIconFile=..\frontend-source\public\brand\offline-gpt.ico
UninstallDisplayName=Offline Studio
UninstallDisplayIcon={app}\{#AppExe}
Compression={#Compression}
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
DiskSpanning=no
; Close a running Offline Studio before files are replaced. The app closes itself on WM_ENDSESSION (saves, stops its
; engines); "force" lets the Restart Manager end what has no window to ask (QtWebEngine helpers) if anything is left.
CloseApplications=force
RestartApplications=no
WizardStyle=modern
ChangesAssociations=no
ChangesEnvironment=no

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Dirs]
; The app uses UserData only when it exists, so it is created here, and never removed by the uninstaller.
Name: "{app}\UserData"; Flags: uninsneveruninstall; Check: not LegacyDataInApplication
Name: "{app}\Models\Chat"; Flags: uninsneveruninstall
Name: "{app}\Models\Vision"; Flags: uninsneveruninstall
Name: "{app}\Models\Image"; Flags: uninsneveruninstall
Name: "{app}\Models\Whisper"; Flags: uninsneveruninstall
Name: "{app}\Application\kokoro\cache"

[InstallDelete]
; The page bundle has content-hashed file names; drop the previous version's so they do not pile up.
Type: filesandordirs; Name: "{app}\Application\ui"

[Files]
Source: "{#SourceDir}\Application\*"; DestDir: "{app}\Application"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceDir}\Models\Engines\*"; DestDir: "{app}\Models\Engines"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceDir}\Models\OCR\*"; DestDir: "{app}\Models\OCR"; Flags: ignoreversion
; Speech models are already packed data, so they are stored as they are. A copy that is there already is kept.
Source: "{#SourceDir}\Models\Whisper\*"; DestDir: "{app}\Models\Whisper"; Flags: onlyifdoesntexist nocompression
Source: "{#SourceDir}\Models\README.txt"; DestDir: "{app}\Models"; Flags: ignoreversion
Source: "{#SourceDir}\START HERE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Offline Studio"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}\Application"
Name: "{autodesktop}\Offline Studio"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}\Application"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open Offline Studio"; WorkingDir: "{app}\Application"; Flags: nowait postinstall skipifsilent
; In-app update with the full installer (app_update.py): /SILENT /WAITPID=<app pid> /RELAUNCH=1 reopens the app afterwards.
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}\Application"; Flags: nowait; Check: RelaunchAfterUpdate

[UninstallDelete]
; Spoken replies cached by the app inside Application (not user data).
Type: filesandordirs; Name: "{app}\Application\kokoro\cache"

[Code]
const
  SYNCHRONIZE = $00100000;
  WAIT_TIMEOUT = $00000102;

function OpenProcess(Access: DWORD; Inherit: BOOL; Pid: DWORD): THandle; external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Handle: THandle; Milliseconds: DWORD): DWORD; external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): BOOL; external 'CloseHandle@kernel32.dll stdcall';

{ /WAITPID=<id>: the app started this installer and is closing; wait up to 5 minutes for it to exit (it saves and
  stops its model servers first). Setup stops, changing nothing, if it is still running then. }
function InitializeSetup: Boolean;
var
  Pid: Integer;
  Handle: THandle;
begin
  Result := True;
  Pid := StrToIntDef(ExpandConstant('{param:waitpid|0}'), 0);
  if Pid <= 0 then
    Exit;
  Handle := OpenProcess(SYNCHRONIZE, False, Pid);
  if Handle = 0 then
    Exit;
  Result := WaitForSingleObject(Handle, 300000) <> WAIT_TIMEOUT;
  CloseHandle(Handle);
end;

function RelaunchAfterUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:relaunch|0}') = '1');
end;

{ An older portable copy unzipped here kept chats inside Application. Creating UserData would make the app open an
  empty data folder, so leave the old layout alone in that case. }
function LegacyDataInApplication: Boolean;
begin
  Result := (not DirExists(ExpandConstant('{app}\UserData'))) and
    (FileExists(ExpandConstant('{app}\Application\offline_gpt_config.json')) or
     FileExists(ExpandConstant('{app}\Application\offline_gpt.sqlite3')));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  Folder := ExpandConstant('{app}');
  { In-app updates add program files this uninstaller did not record; Application holds only program files, unless an
    older portable copy kept chats there (then it is left alone). }
  if not FileExists(Folder + '\Application\offline_gpt_config.json') and not FileExists(Folder + '\Application\offline_gpt.sqlite3') then
    DelTree(Folder + '\Application', True, True, True);
  { Keep data by default: a silent uninstall never asks and never deletes, and the question defaults to No. }
  if UninstallSilent then
    Exit;
  if not DirExists(Folder + '\UserData') then
    Exit;
  if MsgBox('Offline Studio was removed.' + #13#10#13#10 +
            'Also delete your chats, settings and downloaded models?' + #13#10 +
            '(' + Folder + '\UserData and ' + Folder + '\Models)' + #13#10#13#10 +
            'Choose No to keep them for a later install.',
            mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
  begin
    DelTree(Folder + '\UserData', True, True, True);
    DelTree(Folder + '\Models', True, True, True);
    RemoveDir(Folder);
  end;
end;
