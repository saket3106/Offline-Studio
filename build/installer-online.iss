; Offline Studio online setup (2026-12-15): a 2 MB program that opens at once, downloads the full installer with a
; progress bar, checks it, and runs it.
;
; Why: Windows scans a downloaded program completely before its first start. For the full installer (1.3 GB and more)
; that measured 16 s with nothing on screen (0.4 s once scanned), longer on a slower disk. Here the scan of the big
; file happens behind a "Checking" page. Everything is installed by the full installer itself, so upgrades, the
; Add/Remove Programs entry and in-app updates are the same whichever file was opened.
; Built by tools/build_installer.py after the full installer: /DAppVersion=<version> /DOutputDir=<folder>
;   /DFullHash=<sha256 of the full installer> /DFullSize=<bytes> [/DBaseUrl=<where the release files are>]

#ifndef AppVersion
  #error Pass /DAppVersion=<version>
#endif
#ifndef FullHash
  #error Pass /DFullHash=<sha256 of OfflineStudio-<version>-Setup-x64.exe>
#endif
#ifndef FullSize
  #error Pass /DFullSize=<bytes of the full installer>
#endif
#ifndef OutputDir
  #define OutputDir "..\..\Releases"
#endif
#ifndef BaseUrl
  #define BaseUrl "https://github.com/saket3106/Offline-Studio/releases/download/v" + AppVersion
#endif
#define FullName "OfflineStudio-" + AppVersion + "-Setup-x64.exe"

[Setup]
; Its own AppId and no uninstaller: the full installer it starts registers the app.
AppId=OfflineStudioOnlineSetup
AppName=Offline Studio
AppVersion={#AppVersion}
AppVerName=Offline Studio {#AppVersion}
AppPublisher=Offline Studio
AppPublisherURL=https://github.com/saket3106/Offline-Studio
DefaultDirName={localappdata}\Programs\OfflineStudio
Uninstallable=no
CreateUninstallRegKey=no
UpdateUninstallLogAppName=no
DisableWelcomePage=no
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
OutputBaseFilename=OfflineStudio-{#AppVersion}-Online-Setup
SetupIconFile=..\frontend-source\public\brand\offline-gpt.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no

[Messages]
WelcomeLabel1=Offline Studio {#AppVersion}
WelcomeLabel2=Setup downloads Offline Studio and then installs it. You can stop the download at any time.%n%nThe internet is needed for this step only. The app itself runs on this computer.
ButtonNext=&Download

[Code]
var
  Download: TDownloadWizardPage;
  Checking: TOutputMarqueeProgressWizardPage;
  Started: Boolean;

function Megabytes(Bytes: Int64): String;
begin
  Result := IntToStr(Bytes div 1048576) + ' MB';
end;

function OnProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  if ProgressMax > 0 then
    Download.SetText('Downloading Offline Studio', Megabytes(Progress) + ' of ' + Megabytes(ProgressMax) +
      ' (' + IntToStr(Progress * 100 div ProgressMax) + '%)');
  Result := True;
end;

procedure InitializeWizard;
begin
  Download := CreateDownloadPage('Downloading', 'Offline Studio is being downloaded. Keep this window open.', @OnProgress);
  Checking := CreateOutputMarqueeProgressPage('Almost ready', 'Windows checks the download before it opens. This can take a minute.');
end;

{ Space for the download and for the installed app (about 4 GB), on the drive each one uses. }
function EnoughSpace: Boolean;
var
  Free, Total: Int64;
begin
  Result := True;
  if GetSpaceOnDisk64(ExpandConstant('{tmp}'), Free, Total) and (Free < {#FullSize} + 4294967296) then
  begin
    SuppressibleMsgBox('Offline Studio needs about ' + Megabytes({#FullSize} + 4294967296) + ' of free space to install. This drive has ' +
      Megabytes(Free) + '.', mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

function FetchAndRun: Boolean;
var
  Code: Integer;
  Arguments: String;
begin
  Result := False;
  Download.Clear;
  Download.Add('{#BaseUrl}/{#FullName}', '{#FullName}', '{#FullHash}');
  Download.Show;
  try
    try
      Download.Download;
    except
      if not Download.AbortedByUser then
        SuppressibleMsgBox('The download did not finish.' + #13#10#13#10 + AddPeriod(GetExceptionMessage) + #13#10#13#10 +
          'Check the internet connection and choose Download to try again.', mbError, MB_OK, IDOK);
      Exit;
    end;
  finally
    Download.Hide;
  end;
  Checking.Show;
  try
    Checking.Animate;
    { The folder question, shortcuts and the Open button belong to the full installer. }
    Arguments := '';
    if WizardSilent then
      Arguments := '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + ExpandConstant('{param:dir|{localappdata}\Programs\OfflineStudio}') + '"';
    Result := Exec(ExpandConstant('{tmp}\{#FullName}'), Arguments, '', SW_SHOWNORMAL, ewWaitUntilTerminated, Code);
    if not Result then
      SuppressibleMsgBox('Setup could not be opened: ' + SysErrorMessage(Code), mbError, MB_OK, IDOK)
    else
      Started := True;
  finally
    Checking.Hide;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpWelcome then
    Result := EnoughSpace and FetchAndRun;
end;

{ The full installer has run: this program has nothing of its own to install, so it closes. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if Started and (CurPageID = wpInstalling) then
    WizardForm.Hide;
end;
