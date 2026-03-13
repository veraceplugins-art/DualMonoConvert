@echo off
REM Build script — DualMonoConvert Windows
REM Generates: dist\DualMonoConvert_v1.2_Windows_Setup.exe
REM
REM Requirements:
REM   pip install pyinstaller PyQt6 numpy soundfile pydub audioop-lts
REM   Download and install Inno Setup: https://jrsoftware.org/isinfo.php

echo.
echo ====================================================
echo   DualMonoConvert — Windows Build v1.2
echo ====================================================

REM ===== CHECK PYINSTALLER =====
echo.
echo Checking dependencies...
where pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: pyinstaller not found. Run: pip install pyinstaller
    exit /b 1
)

REM ===== CHECK INNO SETUP =====
set INNO_PATH="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %INNO_PATH% (
    echo ERROR: Inno Setup not found at %INNO_PATH%
    echo Download from: https://jrsoftware.org/isinfo.php
    exit /b 1
)

echo All dependencies found.

REM ===== CLEAN =====
echo.
echo Cleaning previous build...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist __pycache__ rmdir /s /q __pycache__
echo Clean done.

REM ===== BUILD .exe =====
echo.
echo Building .exe with PyInstaller...
pyinstaller dualmonoconvert_windows.spec --noconfirm

if not exist "dist\DualMonoConvert.exe" (
    echo ERROR: Build failed - DualMonoConvert.exe not found in dist\
    exit /b 1
)
echo .exe built successfully.

REM ===== BUILD INSTALLER =====
echo.
echo Building installer with Inno Setup...
%INNO_PATH% installer_windows.iss

if not exist "dist\DualMonoConvert_v1.2_Windows_Setup.exe" (
    echo ERROR: Installer build failed.
    exit /b 1
)

echo.
echo ====================================================
echo BUILD COMPLETE!
echo   dist\DualMonoConvert_v1.2_Windows_Setup.exe
echo ====================================================
echo.
echo NOTE SMARTSCREEN:
echo   L'installer non e' firmato (no code signing certificate).
echo   Chi lo esegue vedra' "Windows protected your PC".
echo   Cliccare "More info" e poi "Run anyway".
echo.
