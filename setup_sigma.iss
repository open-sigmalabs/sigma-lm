; Inno Setup script for the Sigma setup wizard.
; Build with build_setup.ps1, which passes the version and the numeric version:
;   ISCC.exe /DMyAppVersion=0.0.4-beta /DMyAppVersionNumeric=0.0.4.0 setup_sigma.iss
#ifndef MyAppVersion
  #define MyAppVersion "0.0.4-beta"
#endif
#ifndef MyAppVersionNumeric
  #define MyAppVersionNumeric "0.0.4.0"
#endif

#define MyAppName "Sigma"
#define MyAppPublisher "open-sigmalabs"
#define MyAppURL "https://github.com/open-sigmalabs/sigma-lm"
#define MyAppExeName "Sigma.exe"

[Setup]
AppId={{A7E3B9F4-6D2C-4C8E-9B1F-2F5D8C3E7A61}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Sigma-Setup-{#MyAppVersion}
SetupIconFile=logo.ico
WizardImageFile=assets\setup_wizard.bmp
WizardSmallImageFile=assets\setup_small.bmp
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
VersionInfoVersion={#MyAppVersionNumeric}
VersionInfoProductVersion={#MyAppVersionNumeric}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
AllowNoIcons=yes
DisableWelcomePage=no
LicenseFile=LICENSE
ShowLanguageDialog=auto

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
french.CreateStartMenuIcon=Créer un raccourci dans le menu Démarrer
english.CreateStartMenuIcon=Create a Start Menu shortcut
french.LaunchSigma=Lancer Sigma
english.LaunchSigma=Launch Sigma

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce
Name: "startmenuicon"; Description: "{cm:CreateStartMenuIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "dist\Sigma.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchSigma}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
