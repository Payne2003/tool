; Inno Setup 6: tạo HanaFlow-Setup-<version>.exe từ dist\HanaFlow.
; Cài vào %LOCALAPPDATA%\Programs\HanaFlow (không cần quyền Admin).
; Dữ liệu lưu riêng tại %LOCALAPPDATA%\HanaFlow\data nên cập nhật đè không mất cấu hình hay ngách quảng bá.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{9E4B1D7C-8A25-4F3E-B612-5C8D3E1A4F90}
AppName=HanaFlow Studio
AppVersion={#AppVersion}
AppPublisher=HanaFlow
DefaultDirName={localappdata}\Programs\HanaFlow
DefaultGroupName=HanaFlow Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=HanaFlow-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayName=HanaFlow Studio
UninstallDisplayIcon={app}\HanaFlow.exe
SetupIconFile=hanaflow.ico

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng HanaFlow ngoài Desktop"; GroupDescription: "Biểu tượng:"

[Files]
Source: "..\dist\HanaFlow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Dọn thư viện cũ trước khi chép bản mới (không đụng tới %LOCALAPPDATA%\HanaFlow\data).
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\HanaFlow Studio"; Filename: "{app}\HanaFlow.exe"
Name: "{autodesktop}\HanaFlow Studio"; Filename: "{app}\HanaFlow.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HanaFlow.exe"; Description: "Mở HanaFlow Studio"; Flags: nowait postinstall skipifsilent
; Tự cập nhật trong app: chạy im lặng với /RELAUNCH=1 rồi tự mở lại app sau khi chép đè xong.
Filename: "{app}\HanaFlow.exe"; Flags: nowait; Check: ShouldRelaunch

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
