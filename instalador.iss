; Script de Inno Setup para Mi Organizador
#ifndef Version
  #define Version "1.0.0-beta.3"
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

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "dist\MiOrganizador\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Mi Organizador"; Filename: "{app}\MiOrganizador.exe"
Name: "{group}\Desinstalar Mi Organizador"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Mi Organizador"; Filename: "{app}\MiOrganizador.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MiOrganizador.exe"; Description: "Abrir Mi Organizador"; Flags: nowait postinstall skipifsilent
Filename: "{app}\MiOrganizador.exe"; Flags: nowait; Check: WizardSilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox('Quieres borrar tambien tus datos (metas, rutinas, tareas, eventos y personalizacion)?' + #13#10 + 'Si eliges No, se conservan y los recuperas al volver a instalar.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\MiOrganizador'), True, True, True);
end;
