#define AppName "Frosty Control"
#define AppVersion "1.0.0"
#define AppPublisher "mihrom2015-lab"
#define AppExeName "FrostyControl.exe"

[Setup]
AppId={{A7BE4CE7-2232-4210-B8E0-71A95A61A6D2}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Frosty Control
DefaultGroupName=Frosty Control
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile=LICENSE
OutputDir=dist
OutputBaseFilename=FrostyControl-Setup
SetupIconFile=frosty.ico
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Frosty Control"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\Frosty Control"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,Frosty Control}"; Flags: postinstall nowait skipifsilent