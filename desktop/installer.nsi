Unicode true
!include "x64.nsh"
!include "MUI2.nsh"
!define APP "JetBot Studio"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\JetBotStudio"
Name "${APP}"
OutFile "JetBot-Studio-1.0.0-Windows-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\JetBot Studio"
RequestExecutionLevel user
SetCompressor zlib
Icon "icon.ico"
UninstallIcon "icon.ico"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Thai"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "ต้องใช้ Windows 11 รุ่น 64 บิต"
    Abort
  ${EndIf}
FunctionEnd

Section
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "JetBot-Studio\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\JetBot Studio.lnk" "$INSTDIR\JetBot-Studio.exe"
  CreateShortcut "$SMPROGRAMS\JetBot Studio.lnk" "$INSTDIR\JetBot-Studio.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${STUDIO_VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\JetBot-Studio.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\JetBot Studio.lnk"
  Delete "$SMPROGRAMS\JetBot Studio.lnk"
  !include "remove-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
