[Setup]
AppId=belgame_the_forest
AppName=Беларусіфікатар для гульні "The Forest"
AppVersion=1.0
DefaultDirName={pf}
UsePreviousAppDir=yes
AppendDefaultDirName=no
DisableDirPage=auto
OutputBaseFilename=Беларусіфікатар_The_Forest
DirExistsWarning=no
LicenseFile=LICENSE.txt

[Languages]
Name: "be"; MessagesFile: "Belarusian.isl"

[Files]
Source: "lang\беларуская (Belarusian).json"; DestDir: "{app}\lang"; Flags: ignoreversion recursesubdirs

[Run]
Filename: "{app}\TheForest.exe"; Description: "Запусціць гульню"; Flags: postinstall nowait skipifsilent unchecked