; Bộ cài Windows, dựng bằng Inno Setup 6. Chạy qua: python tasks.py package
; Cài im lặng:        FocusCam-x.y.z-windows-x64.exe /VERYSILENT /ALLUSERS
; Gỡ im lặng:         unins000.exe /VERYSILENT            (giữ dữ liệu)
;                     unins000.exe /VERYSILENT /DELETEDATA (xóa dữ liệu của người đang chạy)
[Setup]
AppId={{6F0B6B1D-5E0C-4B0E-9C55-0B7C7F3E2A41}
AppName=FocusCam
AppVersion={#AppVersion}
AppPublisher=FocusCam
DefaultDirName={autopf}\FocusCam
DisableProgramGroupPage=yes
; Mặc định cài cho một người, không cần quyền quản trị. IT thêm /ALLUSERS.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=FocusCam-{#AppVersion}-windows-x64
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
UninstallDisplayIcon={app}\FocusCam.exe
#ifdef Signed
SignTool=focuscam
SignedUninstaller=yes
#endif

[Files]
Source: "..\dist\FocusCam\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\FocusCam"; Filename: "{app}\FocusCam.exe"

[Run]
Filename: "{app}\FocusCam.exe"; Description: "Mở FocusCam"; Flags: nowait postinstall skipifsilent

[Code]
var
  Backup: String;
  Done, Failed: Boolean;

procedure Restore;
begin
  if DirExists(Backup) then
  begin
    DelTree(ExpandConstant('{app}'), True, True, True);
    RenameFile(Backup, ExpandConstant('{app}'));
  end;
end;

{ Giữ nguyên bản cũ cho tới khi bản mới tự chạy được. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  App: String;
  Tries: Integer;
begin
  Result := '';
  App := ExpandConstant('{app}');
  if not FileExists(App + '\FocusCam.exe') then
    Exit;
  Backup := App + '.cu';
  DelTree(Backup, True, True, True);
  { Khi cập nhật, ứng dụng vừa mở bộ cài này và đang thoát: chờ tối đa 30 giây. }
  for Tries := 1 to 30 do
  begin
    if RenameFile(App, Backup) then
      Exit;
    Sleep(1000);
  end;
  Backup := '';
  Result := 'Hãy đóng FocusCam rồi chạy lại bộ cài.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  Failed := not Exec(ExpandConstant('{app}\FocusCam.exe'), '--self-test', '',
    SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0);
  Done := True;
  if not Failed then
    DelTree(Backup, True, True, True)
  else if DirExists(Backup) then
  begin
    Restore;
    SuppressibleMsgBox('Bản mới không chạy được trên máy này. Đã quay lại bản cũ.',
      mbError, MB_OK, IDOK);
  end
  else
    SuppressibleMsgBox('FocusCam đã cài nhưng chưa tự kiểm tra được. Xem SUPPORT.md.',
      mbError, MB_OK, IDOK);
end;

{ Bộ cài bị hủy hoặc lỗi giữa chừng. }
procedure DeinitializeSetup;
begin
  if not Done and (Backup <> '') then
    Restore;
end;

{ Mã 10 cho IT biết bản mới không chạy được. }
function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if Failed then
    Result := 10;
end;

function WantsDeletion: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/DELETEDATA') = 0 then
      Result := True;
  if not Result and not UninstallSilent then
    Result := MsgBox('Xóa cả nhật ký, báo cáo và bản ghi FocusCam đã lưu trên máy này?'
      + #13#10 + 'Dữ liệu đã xóa thì không lấy lại được.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and WantsDeletion then
    Exec(ExpandConstant('{app}\FocusCam.exe'), '--delete-data', '', SW_HIDE,
      ewWaitUntilTerminated, Code);
end;
