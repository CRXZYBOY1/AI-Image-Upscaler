; CZ-UPSCALER installer script (Inno Setup 6)
; Compile with:  ISCC.exe build\CZ-UPSCALER.iss   (from the project root)
; Output: build\release\CZ-UPSCALER-Setup-1.0.0.exe
; Requires the exe build first:
;   .venv\Scripts\pyinstaller.exe --noconfirm --clean --distpath dist --workpath build\work build\PhantomUpscale.spec

#define MyAppName "CZ-UPSCALER"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "CZPrint"
#define MyAppExe "CZUpscaler.exe"

[Setup]
AppId={{7E4F9C12-8A31-4B7D-9C55-A3FF65C21000}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\{#MyAppName}
; per-user install: no admin password needed on shop machines
PrivilegesRequired=lowest
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=release
OutputBaseFilename=CZ-UPSCALER-Setup-{#MyAppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; show the branded welcome banner (modern style hides it by default)
DisableWelcomePage=no
ArchitecturesInstallIn64BitMode=x64compatible
; ---- branding ------------------------------------------------------------
; 2x bitmaps stay crisp on 125-150% DPI
WizardImageFile=installer\wizard_banner.bmp
WizardSmallImageFile=installer\wizard_small.bmp
LicenseFile=installer\license.rtf

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\CZUpscaler\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "installer\NOTICES.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
; PyInstaller onedir puts datas under _internal\ — point the shortcut icon there
; (a wrong path silently yields a blank white icon on the desktop)
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\_internal\assets\app_icon.ico"; Tasks: desktopicon
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\_internal\assets\app_icon.ico"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Run]
; postinstall launch runs after silent auto-update installs too (no skipifsilent)
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall

[CustomMessages]
LaunchProgram=เปิดโปรแกรม [name] หลังติดตั้งเสร็จ
AdditionalIcons=ทางลัดเพิ่มเติม:
CreateDesktopIcon=สร้างทางลัดบน&เดสก์ท็อป

[Messages]
; Thai text for the key wizard steps (Inno's Thai.isl is an unofficial add-on;
; these overrides keep the essential strings Thai without extra files)
WizardLicense=ข้อตกลงการใช้งาน
WizardSelectDir=เลือกตำแหน่งที่จะติดตั้ง
WizardSelectTasks=ทางลัดเพิ่มเติม
WizardReady=พร้อมติดตั้ง
WizardInstalling=กำลังติดตั้ง
WelcomeLabel1=ยินดีต้อนรับสู่ตัวติดตั้ง [name]
WelcomeLabel2=ยินดีต้อนรับสู่การติดตั้ง CZ-UPSCALER — สตูดิโอพิมพ์มืออาชีพ%n%nโปรแกรมจะติดตั้งลงเครื่องของคุณ พร้อมโมเดล AI ที่ใช้งานเชิงพาณิชย์ได้ ไม่ต้องใช้รหัสแอดมิน
FinishedLabelNoIcons=ติดตั้ง CZ-UPSCALER เสร็จสิ้นแล้ว%n%nขอให้งานพิมพ์สวย ๆ ครับ
FinishedLabel=ติดตั้ง CZ-UPSCALER เสร็จสิ้นแล้ว%n%nขอให้งานพิมพ์สวย ๆ ครับ
SelectDirDesc=จะติดตั้ง CZ-UPSCALER ไว้ที่ไหน?
SelectDirLabel3=ตั้งค่าจะติดตั้ง CZ-UPSCALER ลงในโฟลเดอร์ต่อไปนี้
SelectDirBrowseLabel=กด "ถัดไป" เพื่อไปต่อ หรือกด "เรียกดู..." เพื่อเลือกโฟลเดอร์อื่น
DiskSpaceMBLabel=ต้องใช้พื้นที่ว่างอย่างน้อย [mb] MB
LicenseLabel=โปรดอ่านข้อตกลงการใช้งานที่สำคัญต่อไปนี้
LicenseLabel3=โปรดอ่านข้อตกลงการใช้งานและไลเซนส์ก่อนดำเนินการต่อ
LicenseAccepted=ฉันยอมรับข้อตกลง
LicenseNotAccepted=ฉันไม่ยอมรับ
ReadyLabel2a=ทุกอย่างพร้อมแล้ว กด "ติดตั้ง" เพื่อเริ่มได้เลย
SelectTasksDesc=เลือกทางลัดที่ต้องการ
SelectTasksLabel2=เลือกทางลัดที่ต้องการให้ตัวติดตั้งสร้างให้ระหว่างติดตั้ง [name] แล้วกด "ถัดไป"
ReadyLabel1=โปรแกรมพร้อมเริ่มติดตั้ง [name] ลงเครื่องของคุณแล้ว
PreparingDesc=กำลังเตรียมติดตั้ง [name]...
InstallingLabel=กรุณารอสักครู่ กำลังติดตั้ง [name]...
FinishedHeadingLabel=เสร็จสิ้นการติดตั้ง [name]
ButtonBrowse=เรีย&กดู...
ButtonFinish=&เสร็จสิ้น
ClickFinish=กด "เสร็จสิ้น" เพื่อปิดตัวติดตั้ง
ClickNext=กด "ถัดไป" เพื่อไปต่อ หรือกด "ยกเลิก" เพื่อออก
ButtonInstall=&ติดตั้ง
ButtonBack=< &ย้อนกลับ
ButtonNext=&ถัดไป >
ButtonCancel=ยกเลิก
