; Script de Inno Setup para Mi Organizador
#ifndef Version
  #define Version "1.0.0-beta.5"
#endif

[Setup]
AppId={{B7E4C2A1-5D3F-4A6B-9C1E-2F8A7D6E4B30}
AppName=Mi Organizador
AppVersion={#Version}
AppPublisher=Mi Organizador
DefaultDirName={autopf}\Mi Organizador
DefaultGroupName=Mi Organizador
OutputDir=Output
OutputBaseFilename=Instalar_MiOrganizador
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
UninstallDisplayIcon={app}\MiOrganizador.exe
UninstallDisplayName=Mi Organizador
CloseApplications=yes
#if FileExists("icono.ico")
SetupIconFile=icono.ico
#endif

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
spanish.BorrarDatos=Quieres borrar tambien tus datos (metas, rutinas, tareas, eventos y personalizacion)?%nSi eliges No, se conservan.
english.BorrarDatos=Do you also want to delete your data (goals, routines, tasks, events and settings)?%nIf you choose No, it is kept.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\MiOrganizador\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Mi Organizador"; Filename: "{app}\MiOrganizador.exe"
Name: "{group}\{cm:UninstallProgram,Mi Organizador}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Mi Organizador"; Filename: "{app}\MiOrganizador.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MiOrganizador.exe"; Description: "{cm:LaunchProgram,Mi Organizador}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\MiOrganizador.exe"; Flags: nowait; Check: WizardSilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox(CustomMessage('BorrarDatos'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\MiOrganizador'), True, True, True);
end;
