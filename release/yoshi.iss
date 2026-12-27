; The installer of 電脳余師. Made by build.py. For the one who runs it only: no administrator is asked.
; PLaMo and Surya are not in it: they come from where their makers offer them, and only if they are ticked.
#define Version "1.0"
#ifndef Build
  #define Build "..\build"
#endif
#ifndef PFN
  #define PFN "https://huggingface.co/pfnet"
#endif
#ifndef Datalab
  #define Datalab "https://huggingface.co/datalab-to"
#endif
[Setup]
AppId={{6B0E2B0C-5B0B-4E0C-9E51-59A5C1A8F1E7}
AppName=電脳余師
AppVersion={#Version}
AppVerName=電脳余師 {#Version}
VersionInfoVersion=1.0.0.0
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
OutputBaseFilename=電脳余師-{#Version}-setup
Compression=lzma2/max
SolidCompression=yes
#endif
LZMANumBlockThreads=4
[Languages]
Name: ja; MessagesFile: "compiler:Languages\Japanese.isl"
[Types]
Name: usual; Description: "推奨構成（英語・ドイツ語）"
Name: small; Description: "最小構成（英語のみ）"
Name: custom; Description: "カスタム"; Flags: iscustom
[Components]
Name: main; Description: "電脳余師"; Types: usual small custom; Flags: fixed
Name: en; Description: "翻訳：英語（PLaMo 2B）"; Types: usual small custom; Flags: fixed
Name: de; Description: "翻訳：ドイツ語（PLaMo 8B）"; Types: usual
Name: names; Description: "人名の候補（約1.2GB）"; Types: usual; ExtraDiskSpaceRequired: 1300000000
Name: surya; Description: "文字認識（Surya、オプション）"
[Files]
Source: "{#Build}\app\*"; DestDir: "{app}"; Excludes: "__pycache__"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: main
Source: "{#PFN}/plamo-3-translate-2b-GGUF/resolve/main/plamo-3-translate-2b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-2b-Q4_K_M.gguf"; Hash: "1ffd9073afcc70e35ccc942428aa2b73d7aa2b9ea779bf504b775369e0276c13"; ExternalSize: 1807203040; Flags: external download ignoreversion; Components: en
Source: "{#PFN}/plamo-3-translate-8b-GGUF/resolve/main/plamo-3-translate-8b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-8b-Q4_K_M.gguf"; Hash: "94e5d3f91b421f7c8900ddaac27b11a19f7441426c954bbb25a2fd60a1640187"; ExternalSize: 5280445728; Flags: external download ignoreversion; Components: de
Source: "{#PFN}/plamo-3-translate-0.8b-GGUF/resolve/main/plamo-3-translate-0.8b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-0.8b-Q4_K_M.gguf"; Hash: "70891ec70dc7ab4205745a38307867c2881b99239f20327927633abfe4bc9ec6"; ExternalSize: 573126848; Flags: external download ignoreversion; Components: de
Source: "{#Datalab}/surya-ocr-2.5-gguf/resolve/main/surya-2.5-Q8_0.gguf"; DestDir: "{app}\models\surya"; DestName: "surya-2.5-Q8_0.gguf"; Hash: "5ab34c76845f66d2882ec5c89735894b700e0a7decd08898ab962b2afb9aca57"; ExternalSize: 628680096; Flags: external download ignoreversion; Components: surya
Source: "{#Datalab}/surya-ocr-2.5-gguf/resolve/main/surya-2.5-mmproj.gguf"; DestDir: "{app}\models\surya"; DestName: "surya-2.5-mmproj.gguf"; Hash: "f245dbf784cf73683a273a37fefae0d0d7983b083a5d2fecf9309476f861f659"; ExternalSize: 207345920; Flags: external download ignoreversion; Components: surya
[Tasks]
Name: desktop; Description: "デスクトップにショートカットを作成する"
[Icons]
Name: "{autoprograms}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"
Name: "{autodesktop}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"; Tasks: desktop
[Run]
Filename: "{app}\README.md"; Description: "READMEを開く"; Flags: postinstall shellexec skipifsilent unchecked
Filename: "{app}\電脳余師.exe"; Description: "電脳余師を開く"; Flags: postinstall nowait skipifsilent
[UninstallDelete]
Type: filesandordirs; Name: "{app}\viewer"
Type: filesandordirs; Name: "{app}\reader"
Type: filesandordirs; Name: "{app}\ner"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: files; Name: "{app}\余師で開く.xpi"
Type: dirifempty; Name: "{app}"
[Code]
var Terms: TInputOptionWizardPage;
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
procedure InitializeWizard;
begin
  Terms := CreateInputOptionPage(wpSelectComponents, 'モデルの利用条件', '翻訳と文字認識のモデルは、公式の配布元からダウンロードしてインストールします。',
    '学術目的や個人での利用は無料です。商用利用には別の条件があります。', False, False);
  Terms.Add('PLaMo（翻訳）の利用条件に同意する'); Terms.Add('Surya（文字認識）の利用条件に同意する');
  Link('PLaMoコミュニティライセンス', 1, Terms.SurfaceHeight - ScaleY(48)); Link('Surya（MODEL_LICENSE、英語）', 2, Terms.SurfaceHeight - ScaleY(24));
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
procedure CurStepChanged(Step: TSetupStep);
begin
  if Step <> ssPostInstall then exit;
  WizardForm.StatusLabel.Caption := 'Zotero用プラグインを作成しています…';
  if not Python('viewer', 'reader\zotero\build.py "' + ExpandConstant('{app}\余師で開く.xpi') + '"', SW_HIDE) then SuppressibleMsgBox('Zotero用プラグインを作成できませんでした。電脳余師はそのままお使いいただけます。', mbError, MB_OK, IDOK);
  if WizardIsComponentSelected('names') then begin
    WizardForm.StatusLabel.Caption := '人名の候補に必要な部品をインストールしています…';
    if not Python('ner', '-m pip install --disable-pip-version-check --no-warn-script-location --only-binary :all: -r ner\requirements.txt', SW_SHOWNORMAL) then SuppressibleMsgBox('人名の候補に必要な部品をインストールできませんでした。電脳余師はそのままお使いいただけます。', mbError, MB_OK, IDOK);
  end;
end;
