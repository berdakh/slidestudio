#ifndef AppVersion
  #error Pass /DAppVersion with the SlideStudio project version
#endif

[Setup]
AppId=io.github.berdakh.slidestudio
AppName=SlideStudio
AppVersion={#AppVersion}
AppPublisher=SlideStudio
DefaultDirName={localappdata}\Programs\SlideStudio
DefaultGroupName=SlideStudio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
UninstallDisplayIcon={app}\SlideStudio.exe
OutputDir=..\artifacts
OutputBaseFilename=SlideStudio-{#AppVersion}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[Files]
Source: "..\dist\SlideStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\Third-party notices\*"; DestDir: "{app}\Third-party notices"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\SlideStudio"; Filename: "{app}\SlideStudio.exe"

[Run]
Filename: "{app}\SlideStudio.exe"; Description: "Launch SlideStudio"; Flags: nowait postinstall skipifsilent
