#ifndef AppVersion
#define AppVersion "2026.12.6.3"
#endif
[Setup]
AppId={{19A1687E-469E-48AC-B55A-9B03C63892B8}
AppName=Microsoft Rewards 助手
AppVersion={#AppVersion}
AppPublisher=zp
DefaultDirName={localappdata}\Programs\Microsoft-Rewards-Assistant
DefaultGroupName=Microsoft Rewards 助手
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\build_out
OutputBaseFilename=Microsoft-Rewards-Assistant-{#AppVersion}-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\Microsoft Rewards 助手.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "..\build_out\Microsoft Rewards 助手-{#AppVersion}-win-x64\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Microsoft Rewards 助手"; Filename: "{app}\Microsoft Rewards 助手.exe"
Name: "{autodesktop}\Microsoft Rewards 助手"; Filename: "{app}\Microsoft Rewards 助手.exe"
