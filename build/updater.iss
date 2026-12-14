; Offline Studio updater (2026-12-15). Applies an in-app update: the app downloads only the files that changed into
; UserData\updates\<version>\files, checks every one against the release's file list, then starts this program and closes:
;
;   OfflineStudio-<version>-Updater.exe /SILENT /SUPPRESSMSGBOXES /NOCANCEL /DIR=<install folder> /FROM=<files folder>
;       /LIST=<list file> /RESULT=<result file> /WAITPID=<the app's process id> [/RELAUNCH=1]
;
; The list file has one line per file, relative to the install folder: "+<path>" puts the new file in place, "-<path>"
; removes an old page file (Application\ui only, like the installer's [InstallDelete]). The updater waits for the app to
; exit, moves each old file into <install folder>\.update-backup-<version>, moves the new one in, and removes the backup
; when every file is in place. If any file cannot be replaced, every old file goes back, so the app is never left half
; updated. It writes "ok" or "failed: <reason>" to the result file (the app shows it) and reopens the app.
; Built by tools/build_installer.py next to the installer: /DAppVersion=<version> /DOutputDir=<folder>

#ifndef AppVersion
  #error Pass /DAppVersion=<version>, for example /DAppVersion=1.5.0
#endif
#ifndef OutputDir
  #define OutputDir "..\..\Releases"
#endif

[Setup]
; Its own AppId and no uninstaller: it changes files of the installed app and records nothing of its own.
AppId=OfflineStudioUpdater
AppName=Offline Studio
AppVersion={#AppVersion}
AppVerName=Offline Studio {#AppVersion} update
AppPublisher=Offline Studio
DefaultDirName={localappdata}\Programs\OfflineStudio
Uninstallable=no
CreateUninstallRegKey=no
UpdateUninstallLogAppName=no
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
DirExistsWarning=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=OfflineStudio-{#AppVersion}-Updater
SetupIconFile=..\frontend-source\public\brand\offline-gpt.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no

[Messages]
WizardInstalling=Updating Offline Studio
InstallingLabel=Offline Studio is being updated to {#AppVersion}. It opens again in a moment.

[Code]
const
  SYNCHRONIZE = $00100000;
  WAIT_TIMEOUT = $00000102;
  WAIT_MS = 300000;  { the app normally exits within ~5 s (it stops its model servers first) }
  APP_KEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{820AD2CC-67E7-4CAB-9B2D-84FE3C4BF669}_is1';

function OpenProcess(Access: DWORD; Inherit: BOOL; Pid: DWORD): THandle; external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Handle: THandle; Milliseconds: DWORD): DWORD; external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): BOOL; external 'CloseHandle@kernel32.dll stdcall';

var
  Ready: Boolean;     { the request is complete and the app has exited }
  Root, From, Backup: String;
  Backed, Placed: TArrayOfString;
  BackedCount, PlacedCount: Integer;

function Param(Name: String): String;
begin
  Result := ExpandConstant('{param:' + Name + '|}');
end;

procedure Report(Text: String);
begin
  if Param('result') <> '' then
    SaveStringToFile(Param('result'), Text, False);
  Log(Text);
end;

{ Only paths the installer itself installs; removals only inside Application\ui (content-hashed page files). }
function SafePath(Rel: String; ForRemoval: Boolean): Boolean;
var
  L: String;
begin
  L := Lowercase(Rel);
  Result := (Rel <> '') and (Pos('..', Rel) = 0) and (Pos(':', Rel) = 0) and (Pos('\\', Rel) = 0) and (Rel[1] <> '\');
  if not Result then
    Exit;
  if ForRemoval then
    Result := Copy(L, 1, 15) = 'application\ui\'
  else
    Result := (Copy(L, 1, 12) = 'application\') or (Copy(L, 1, 15) = 'models\engines\') or (Copy(L, 1, 11) = 'models\ocr\') or
      (L = 'models\readme.txt') or (L = 'start here.txt');
end;

function WaitForApp: Boolean;
var
  Pid: Integer;
  Handle: THandle;
begin
  Result := True;
  Pid := StrToIntDef(Param('waitpid'), 0);
  if Pid <= 0 then
    Exit;
  Handle := OpenProcess(SYNCHRONIZE, False, Pid);
  if Handle = 0 then
    Exit;  { already gone }
  Result := WaitForSingleObject(Handle, WAIT_MS) <> WAIT_TIMEOUT;
  CloseHandle(Handle);
end;

function InitializeSetup: Boolean;
begin
  Result := False;
  Root := RemoveBackslash(Param('dir'));
  From := RemoveBackslash(Param('from'));
  if (Root = '') or (From = '') or (Param('list') = '') or not FileExists(Root + '\Application\Offline Studio.exe') then
  begin
    Report('failed: The update was started without its files.');
    Exit;
  end;
  if not WaitForApp then
  begin
    Report('failed: Offline Studio did not close, so nothing was changed.');
    Exit;
  end;
  Backup := Root + '\.update-backup-{#AppVersion}';
  Ready := True;
  Result := True;
end;

procedure Remember(var Items: TArrayOfString; var Count: Integer; Rel: String);
begin
  if Count >= GetArrayLength(Items) then
    SetArrayLength(Items, Count * 2 + 16);
  Items[Count] := Rel;
  Count := Count + 1;
end;

{ Put every old file back (the new ones go back to the download folder, so trying again needs no new download).
  True when all of them are back. }
function RollBack: Boolean;
var
  I: Integer;
begin
  Result := True;
  for I := PlacedCount - 1 downto 0 do
    if not RenameFile(Root + '\' + Placed[I], From + '\' + Placed[I]) then
      DeleteFile(Root + '\' + Placed[I]);
  for I := BackedCount - 1 downto 0 do
    if not RenameFile(Backup + '\' + Backed[I], Root + '\' + Backed[I]) then
      Result := False;
end;

function MoveAside(Rel: String): Boolean;
begin
  Result := True;
  if not FileExists(Root + '\' + Rel) then
    Exit;
  ForceDirectories(ExtractFileDir(Backup + '\' + Rel));
  Result := RenameFile(Root + '\' + Rel, Backup + '\' + Rel);
  if Result then
    Remember(Backed, BackedCount, Rel);
end;

function Apply(var Problem: String): Boolean;
var
  Lines: TArrayOfString;
  I: Integer;
  Line, Rel: String;
begin
  Result := False;
  if not LoadStringsFromFile(Param('list'), Lines) or (GetArrayLength(Lines) = 0) then
  begin
    Problem := 'The list of changed files could not be read.';
    Exit;
  end;
  if DirExists(Backup) then
    DelTree(Backup, True, True, True);
  WizardForm.ProgressGauge.Min := 0;
  WizardForm.ProgressGauge.Max := GetArrayLength(Lines);
  for I := 0 to GetArrayLength(Lines) - 1 do
  begin
    Line := Lines[I];
    if Line = '' then
      Continue;
    Rel := Copy(Line, 2, Length(Line) - 1);
    StringChangeEx(Rel, '/', '\', True);
    WizardForm.ProgressGauge.Position := I;
    WizardForm.FilenameLabel.Caption := Rel;
    if (Line[1] = '-') and SafePath(Rel, True) then
      MoveAside(Rel)  { a page file that could not be moved is only left behind }
    else if (Line[1] = '+') and SafePath(Rel, False) then
    begin
      if not FileExists(From + '\' + Rel) then
      begin
        Problem := 'A downloaded file is missing: ' + Rel;
        Exit;
      end;
      if not MoveAside(Rel) then
      begin
        Problem := 'A file is in use and could not be replaced: ' + Rel + '. Close other programs that use Offline Studio and try again.';
        Exit;
      end;
      ForceDirectories(ExtractFileDir(Root + '\' + Rel));
      if not RenameFile(From + '\' + Rel, Root + '\' + Rel) and not FileCopy(From + '\' + Rel, Root + '\' + Rel, True) then
      begin
        Problem := 'A new file could not be written: ' + Rel + '. Check the free space on the drive.';
        Exit;
      end;
      Remember(Placed, PlacedCount, Rel);
    end
    else
    begin
      Problem := 'The list of changed files names a file outside the app: ' + Rel + '.';
      Exit;
    end;
  end;
  WizardForm.ProgressGauge.Position := WizardForm.ProgressGauge.Max;
  Result := True;
end;

{ Add/Remove Programs shows the new version, only for the copy installed in this folder. }
procedure RecordVersion;
var
  Path: String;
begin
  if RegQueryStringValue(HKCU, APP_KEY, 'Inno Setup: App Path', Path) and (CompareText(RemoveBackslash(Path), Root) = 0) then
    RegWriteStringValue(HKCU, APP_KEY, 'DisplayVersion', '{#AppVersion}');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Problem: String;
begin
  if (CurStep <> ssInstall) or not Ready then
    Exit;
  Problem := '';
  if Apply(Problem) then
  begin
    DelTree(Backup, True, True, True);
    RecordVersion;
    Report('ok');
  end
  else if RollBack then
  begin
    DelTree(Backup, True, True, True);
    Report('failed: ' + Problem + ' Your current version was kept.');
  end
  else
    Report('failed: ' + Problem + ' Some files could not be put back; install the full version from the release page. The old files are in ' + Backup + '.');
end;

procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if Ready and (Param('relaunch') = '1') then
    Exec(Root + '\Application\Offline Studio.exe', '', Root + '\Application', SW_SHOWNORMAL, ewNoWait, Code);
end;
