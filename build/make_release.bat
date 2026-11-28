@echo off
REM ============================================================
REM  CZ-UPSCALER release build (one command):
REM    1. freeze the app  -> dist\CZUpscaler\
REM    2. compile installer -> build\release\CZ-UPSCALER-Setup-<ver>.exe
REM  Requires (one time): Inno Setup 6  https://jrsoftware.org/isdl.php
REM ============================================================
setlocal
cd /d "%~dp0.."

echo [1/3] Building CZUpscaler.exe ...
.venv\Scripts\pyinstaller.exe --noconfirm --clean --distpath dist --workpath build\work build\PhantomUpscale.spec
if errorlevel 1 (echo BUILD FAILED & exit /b 1)

echo [2/3] Trimming torch DLLs and download-only models ...
.venv\Scripts\python.exe tools\trim_torch_libs.py dist\CZUpscaler
if errorlevel 1 (echo TRIM FAILED & exit /b 1)

echo [3/3] Building installer ...
set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files\Inno Setup 6\ISCC.exe"
%ISCC% build\CZ-UPSCALER.iss
if errorlevel 1 (echo INSTALLER BUILD FAILED & exit /b 1)

echo.
echo ============================================================
for /f "tokens=2 delims==" %%v in ('findstr /c:"MyAppVersion" build\CZ-UPSCALER.iss') do set VER=%%v
set VER=%VER:"=%
echo  DONE: build\release\CZ-UPSCALER-Setup-%VER%.exe
echo ============================================================
