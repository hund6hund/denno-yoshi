; The installer of 電脳余師. Made by build.py. For the one who runs it only: no administrator is asked.
; PLaMo and Surya are not in it: they come from where their makers offer them, and only if they are ticked.
#define Version "1.0"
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
OutputDir=..\build
OutputBaseFilename=電脳余師-{#Version}-setup
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
[Languages]
Name: ja; MessagesFile: "compiler:Languages\Japanese.isl"
[Types]
Name: full; Description: "すべて"
Name: custom; Description: "選ぶ"; Flags: iscustom
[Components]
Name: main; Description: "電脳余師"; Types: full custom; Flags: fixed
Name: en; Description: "翻訳：英語（PLaMo 2B）"; Types: full; ExtraDiskSpaceRequired: 0
Name: de; Description: "翻訳：ドイツ語（PLaMo 8B）"; Types: full
Name: names; Description: "人名の候補（約1.2GB）"; Types: full; ExtraDiskSpaceRequired: 1300000000
Name: surya; Description: "文字認識（Surya）"; Types: full
[Files]
Source: "..\build\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: main
Source: "{#PFN}/plamo-3-translate-2b-GGUF/resolve/main/plamo-3-translate-2b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-2b-Q4_K_M.gguf"; Hash: "1ffd9073afcc70e35ccc942428aa2b73d7aa2b9ea779bf504b775369e0276c13"; ExternalSize: 1807203040; Flags: external download ignoreversion; Components: en
Source: "{#PFN}/plamo-3-translate-8b-GGUF/resolve/main/plamo-3-translate-8b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-8b-Q4_K_M.gguf"; Hash: "94e5d3f91b421f7c8900ddaac27b11a19f7441426c954bbb25a2fd60a1640187"; ExternalSize: 5280445728; Flags: external download ignoreversion; Components: de
Source: "{#PFN}/plamo-3-translate-0.8b-GGUF/resolve/main/plamo-3-translate-0.8b-Q4_K_M.gguf"; DestDir: "{app}\models"; DestName: "plamo-3-translate-0.8b-Q4_K_M.gguf"; Hash: "70891ec70dc7ab4205745a38307867c2881b99239f20327927633abfe4bc9ec6"; ExternalSize: 573126848; Flags: external download ignoreversion; Components: de
Source: "{#Datalab}/surya-ocr-2.5-gguf/resolve/main/surya-2.5-Q8_0.gguf"; DestDir: "{app}\models\surya"; DestName: "surya-2.5-Q8_0.gguf"; Hash: "5ab34c76845f66d2882ec5c89735894b700e0a7decd08898ab962b2afb9aca57"; ExternalSize: 628680096; Flags: external download ignoreversion; Components: surya
Source: "{#Datalab}/surya-ocr-2.5-gguf/resolve/main/surya-2.5-mmproj.gguf"; DestDir: "{app}\models\surya"; DestName: "surya-2.5-mmproj.gguf"; Hash: "f245dbf784cf73683a273a37fefae0d0d7983b083a5d2fecf9309476f861f659"; ExternalSize: 207345920; Flags: external download ignoreversion; Components: surya
[Icons]
Name: "{autoprograms}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"
Name: "{autodesktop}\電脳余師"; Filename: "{app}\電脳余師.exe"; AppUserModelID: "yoshi.reader"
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
function Models: Boolean;
begin Result := WizardIsComponentSelected('en') or WizardIsComponentSelected('de') or WizardIsComponentSelected('surya'); end;
procedure InitializeWizard;
begin
  Terms := CreateInputOptionPage(wpSelectComponents, 'モデルの利用条件', '翻訳と文字認識のモデルは、公式の配布元から落とします。',
    'どちらも、学術や個人の利用は無料です。営利の利用には別の条件があります。' + #13#10 + 'PLaMoの訳を論文や本の主な部分として公表するときは、PLaMoを使ったと謝辞などに書きます。', False, False);
  Terms.Add('利用条件に同意する');
  Link('PLaMoコミュニティライセンス', 1, Terms.SurfaceHeight - ScaleY(48)); Link('Surya（MODEL_LICENSE、英語）', 2, Terms.SurfaceHeight - ScaleY(24));
end;
function ShouldSkipPage(Page: Integer): Boolean;
begin Result := (Page = Terms.ID) and not Models; end;
function NextButtonClick(Page: Integer): Boolean;
begin
  Result := True;
  if (Page = Terms.ID) and not WizardSilent and not Terms.Values[0] then begin MsgBox('モデルを入れるには、利用条件への同意が要ります。', mbInformation, MB_OK); Result := False; end;
end;
function Python(Folder, What: String; Show: Integer): Boolean;
var E: Integer;
begin Result := Exec(ExpandConstant('{app}\' + Folder + '\.venv\Scripts\python.exe'), '-X utf8 ' + What, ExpandConstant('{app}'), Show, ewWaitUntilTerminated, E) and (E = 0); end;
procedure CurStepChanged(Step: TSetupStep);
begin
  if Step <> ssPostInstall then exit;
  WizardForm.StatusLabel.Caption := 'Zoteroのボタンを作っています…';
  if not Python('viewer', 'reader\zotero\build.py "' + ExpandConstant('{app}\余師で開く.xpi') + '"', SW_HIDE) then SuppressibleMsgBox('Zoteroのボタンを作れませんでした。電脳余師はそのまま使えます。', mbError, MB_OK, IDOK);
  if WizardIsComponentSelected('names') then begin
    WizardForm.StatusLabel.Caption := '人名の候補の部品を入れています…';
    if not Python('ner', '-m pip install --disable-pip-version-check --no-warn-script-location --only-binary :all: -r ner\requirements.txt', SW_SHOWNORMAL) then SuppressibleMsgBox('人名の候補の部品を入れられませんでした。電脳余師はそのまま使えます。', mbError, MB_OK, IDOK);
  end;
end;
