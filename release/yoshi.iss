; The installer of 電脳余師. Made by build.py. For the one who runs it only: no administrator is asked.
; PLaMo and Surya are not in it: they come from where their makers offer them, and only if they are ticked.
#define Version "1.2"
#ifndef Build
  #define Build "..\build"
#endif
#ifndef From
  #define From ""
#endif
; what its reader takes in hand lies where files are looked for; {app} is in a hidden folder
#ifdef Trial
  #define Docs "{app}\Documents"
  #define Data "{app}\..\利用者\AppData\Local\Yoshi"
#else
  #define Docs "{userdocs}\電脳余師"
  #define Data "{localappdata}\Yoshi"
#endif
[Setup]
#ifdef Trial
; must not touch the one that is installed
AppId=yoshi-trial
AppMutex=yoshi.reader.18097
#else
AppId={{6B0E2B0C-5B0B-4E0C-9E51-59A5C1A8F1E7}
AppMutex=yoshi.reader
#endif
AppName=電脳余師
AppVersion={#Version}
AppVerName=電脳余師 {#Version}
VersionInfoVersion=1.2.0.0
PrivilegesRequired=lowest
DefaultDirName={autopf}\Yoshi
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
WizardStyle=modern
SetupIconFile=..\viewer\yoshi.ico
UninstallDisplayIcon={app}\電脳余師.exe
OutputDir={#Build}
#ifdef Trial
; quickly made, only to try the fetching of the models from a server on this computer
OutputBaseFilename=trial
Compression=none
SolidCompression=no
#else
OutputBaseFilename=denno-yoshi-{#Version}-setup
Compression=lzma2/max
SolidCompression=yes
#endif
LZMANumBlockThreads=4
[Languages]
Name: ja; MessagesFile: "compiler:Languages\Japanese.isl"
[Messages]
InstallingLabel=電脳余師 をインストールしています。みすず飴でも食べながらまったりお待ちください。
[Types]
Name: usual; Description: "推奨構成（英語・ドイツ語）"
Name: small; Description: "最小構成（英語のみ）"
Name: custom; Description: "カスタム"; Flags: iscustom
[Components]
Name: main; Description: "電脳余師"; Types: usual small custom; Flags: fixed
Name: en; Description: "翻訳：英語（PLaMo 2B）"; Types: usual small custom; Flags: fixed; ExtraDiskSpaceRequired: 1807203040
Name: de; Description: "翻訳：ドイツ語（PLaMo 8B）"; Types: usual; ExtraDiskSpaceRequired: 5853572576
Name: names; Description: "人名の候補（約1.2GB）"; Types: usual; ExtraDiskSpaceRequired: 1300000000
Name: surya; Description: "文字認識（Surya、オプション）"; ExtraDiskSpaceRequired: 836026016
[Files]
Source: "{#Build}\app\*"; DestDir: "{app}"; Excludes: "__pycache__"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: main
[Tasks]
Name: desktop; Description: "デスクトップにショートカットを作成する"
#ifndef Trial
[Icons]
Name: "{autoprograms}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"
Name: "{autodesktop}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"; Tasks: desktop
#endif
[Run]
Filename: "{app}\README.md"; Description: "READMEを開く"; Flags: postinstall shellexec skipifsilent unchecked
Filename: "{app}\電脳余師.exe"; Description: "電脳余師を開く"; Flags: postinstall nowait skipifsilent
[InstallDelete]
; parts that came along with PyMuPDF up to 1.1.1-dev9 and were not used
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\onnxruntime*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\networkx*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\tabulate*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\yaml"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\_yaml"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\pyyaml*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\google"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\protobuf*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\flatbuffers*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\psutil*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\packaging*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\pymupdf4llm*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\pymupdf_layout*"
Type: filesandordirs; Name: "{app}\viewer\.venv\Lib\site-packages\pymupdf\layout"
Type: files; Name: "{app}\viewer\.venv\Lib\site-packages\PySide6\opengl32sw.dll"
[UninstallDelete]
Type: filesandordirs; Name: "{app}\viewer"
Type: filesandordirs; Name: "{app}\reader"
Type: filesandordirs; Name: "{app}\ner"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: files; Name: "{app}\余師で開く.xpi"
Type: files; Name: "{#Docs}\余師で開く.xpi"
Type: dirifempty; Name: "{#Docs}"
Type: dirifempty; Name: "{app}"
[Code]
var Terms: TInputOptionWizardPage; Bar: TOutputProgressWizardPage; Halt: TNewButton;
procedure Open(Sender: TObject);
var E: Integer;
begin
  if TNewStaticText(Sender).Tag = 1 then ShellExec('open', 'https://plamo.preferredai.jp/info/plamo-community-license-ja', '', '', SW_SHOWNORMAL, ewNoWait, E)
  else ShellExec('open', 'https://github.com/datalab-to/surya/blob/master/MODEL_LICENSE', '', '', SW_SHOWNORMAL, ewNoWait, E);
end;
procedure Link(Caption: String; Number, Top: Integer);
var L: TNewStaticText;
begin
  L := TNewStaticText.Create(Terms); L.Parent := Terms.Surface; L.Caption := Caption; L.Tag := Number; L.Top := Top; L.Cursor := crHand; L.Font.Color := clBlue; L.Font.Style := [fsUnderline]; L.OnClick := @Open;
end;
function Chosen(Number: Integer): Boolean;  { PLaMo comes always, Surya if it was chosen }
begin Result := (Number = 0) or WizardIsComponentSelected('surya'); end;
procedure HaltClick(Sender: TObject);
begin Halt.Enabled := False; SaveStringToFile(ExpandConstant('{app}\models\stop'), 'stop', False); end;
procedure InitializeWizard;
begin
  Terms := CreateInputOptionPage(wpSelectComponents, 'モデルの利用条件', '翻訳と文字認識のモデルは、公式の配布元からダウンロードしてインストールします。',
    '学術目的や個人での利用は無料です。商用利用には別の条件があります。', False, False);
  Terms.Add('PLaMo（翻訳）の利用条件に同意する'); Terms.Add('Surya（文字認識）の利用条件に同意する');
  Link('PLaMoコミュニティライセンス', 1, Terms.SurfaceHeight - ScaleY(48)); Link('Surya（MODEL_LICENSE、英語）', 2, Terms.SurfaceHeight - ScaleY(24));
  Bar := CreateOutputProgressPage('モデルのダウンロード', '電脳余師 をインストールしています。みすず飴でも食べながらまったりお待ちください。');
  Halt := TNewButton.Create(Bar); Halt.Parent := Bar.Surface; Halt.Caption := 'ダウンロードを中止'; Halt.Width := ScaleX(150); Halt.Height := WizardForm.CancelButton.Height; Halt.Top := Bar.ProgressBar.Top + Bar.ProgressBar.Height + ScaleY(12); Halt.OnClick := @HaltClick;
end;
procedure CurPageChanged(Page: Integer);
var N: Integer;
begin
  if Page = Terms.ID then for N := 0 to 1 do begin Terms.CheckListBox.ItemEnabled[N] := Chosen(N); if not Chosen(N) then Terms.Values[N] := False; end;
end;
function NextButtonClick(Page: Integer): Boolean;
begin
  Result := True;
  if (Page = Terms.ID) and not WizardSilent and (not Terms.Values[0] or Chosen(1) and not Terms.Values[1]) then begin MsgBox('インストールを続けるには、利用条件への同意が必要です。', mbInformation, MB_OK); Result := False; end;
end;
function Python(Folder, What: String; Show: Integer): Boolean;
var E: Integer;
begin Result := Exec(ExpandConstant('{app}\' + Folder + '\.venv\Scripts\python.exe'), '-X utf8 ' + What, ExpandConstant('{app}'), Show, ewWaitUntilTerminated, E) and (E = 0); end;
procedure Show;
var S: AnsiString; T: String; K: Integer; Now, All: Longint;
begin  { fetch.py leaves "so far / in all" in MB there }
  Now := 0; All := 1; T := '';
  if LoadStringFromFile(ExpandConstant('{app}\models\said'), S) then begin
    T := Trim(String(S)); K := Pos(' / ', T);
    if K > 0 then begin Now := StrToIntDef(Copy(T, 1, K - 1), 0); All := StrToIntDef(Copy(T, K + 3, 20), 1); T := T + ' MB'; end;
  end;
  if T <> '' then Bar.SetText(T, '');
  Bar.SetProgress(Now, All);  { this also lets the button be pressed; a command that is waited for would not }
end;
procedure Models;
var E: Integer; What, Folder: String; S, S2: AnsiString; Again: Boolean;
begin
  What := ' 2b'; if WizardIsComponentSelected('de') then What := What + ' 8b'; if WizardIsComponentSelected('surya') then What := What + ' surya';
  if '{#From}' <> '' then What := What + ' --from {#From}';
  Folder := ExpandConstant('{app}\models\'); ForceDirectories(Folder); Bar.Show;
  try
    repeat
      Again := False; Halt.Enabled := True; DeleteFile(Folder + 'end'); DeleteFile(Folder + 'said'); DeleteFile(Folder + 'stop'); S := '1';
      if Exec(ExpandConstant('{cmd}'), '/d /c viewer\.venv\Scripts\python.exe -X utf8 fetch.py models' + What + ' > models\fetch.log 2>&1 && echo 0 > models\end || echo 1 > models\end', ExpandConstant('{app}'), SW_HIDE, ewNoWait, E) then
        while not (FileExists(Folder + 'end') and LoadStringFromFile(Folder + 'end', S) and (Trim(String(S)) <> '')) do begin Show; Sleep(150); end;
      if LoadStringFromFile(Folder + 'fetch.log', S2) then Log('fetch.py: ' + Trim(String(S)) + #13#10 + String(S2));
      if Trim(String(S)) <> '0' then Again := SuppressibleMsgBox('モデルをダウンロードできませんでした。', mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
    until not Again;
    DeleteFile(Folder + 'end'); DeleteFile(Folder + 'said'); DeleteFile(Folder + 'fetch.log');
  finally Bar.Hide; end;
end;
procedure Quiet;
var E: Integer; Here: String;
begin  { PLaMo goes on when the window is closed, and would keep its files. The window itself is never ended here: something may be typed in it }
  Here := ExpandConstant('{app}'); StringChangeEx(Here, #39, #39#39, True);
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -NonInteractive -Command "$a = ' + #39 + Here + '\' + #39 + '; Get-CimInstance Win32_Process | Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($a, 5) -and $_.Name -match ' + #39 + '^(python|llama-server)\.exe$' + #39 + ') -or ($_.Name -eq ' + #39 + 'cmd.exe' + #39 + ' -and $_.CommandLine -and $_.CommandLine.Contains($a + ' + #39 + 'start-plamo.cmd' + #39 + ')) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"', '', SW_HIDE, ewWaitUntilTerminated, E);
end;
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin Quiet; Result := ''; end;
var Whole: Boolean;
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then begin
    { asked nobody, as in a silent run, it is no }
    if DirExists(ExpandConstant('{#Data}')) then Whole := SuppressibleMsgBox('論文や訳、用語集のデータも削除しますか？' + #13#10#13#10 + '削除すると元に戻せません。「ドキュメント」の「余師の控え（インストール版）」は残ります。', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
    Quiet; Sleep(700);
  end;
  if (Step = usPostUninstall) and Whole then
    if not DelTree(ExpandConstant('{#Data}'), True, True, True) then SuppressibleMsgBox('削除できなかったデータがあります。' + #13#10 + ExpandConstant('{#Data}'), mbError, MB_OK, IDOK);
end;
procedure CurStepChanged(Step: TSetupStep);
begin
  if Step <> ssPostInstall then exit;
  Models;
  WizardForm.StatusLabel.Caption := 'Zotero用プラグインを作成しています…';
  if not Python('viewer', 'reader\zotero\build.py "' + ExpandConstant('{app}\余師で開く.xpi') + '"', SW_HIDE) then SuppressibleMsgBox('Zotero用プラグインを作成できませんでした。電脳余師はそのままお使いいただけます。', mbError, MB_OK, IDOK)
  else if ForceDirectories(ExpandConstant('{#Docs}')) then CopyFile(ExpandConstant('{app}\余師で開く.xpi'), ExpandConstant('{#Docs}\余師で開く.xpi'), False);
  if WizardIsComponentSelected('names') then begin
    WizardForm.StatusLabel.Caption := '人名の候補に必要な部品をインストールしています…';
    if not Python('ner', 'have.py ner\requirements.txt', SW_HIDE) and not Python('ner', '-m pip install --disable-pip-version-check --no-warn-script-location --only-binary :all: -r ner\requirements.txt', SW_SHOWNORMAL) then SuppressibleMsgBox('人名の候補に必要な部品をインストールできませんでした。電脳余師はそのままお使いいただけます。', mbError, MB_OK, IDOK);
  end;
end;
