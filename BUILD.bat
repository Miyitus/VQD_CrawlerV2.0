@echo off
setlocal enabledelayedexpansion
title VQD_CRAWLER Build

echo.
echo  VQD_CRAWLER - Vigipirate Quadcopter Drone
echo  Counter-Surveillance Image Archive
echo  github.com/Miyitus/VQD_CrawlerV2.0
echo.

REM =====================================================================
REM  LOCATE PYTHON (3.9 to 3.12 supported)
REM  Tries: py launcher, LOCALAPPDATA, ProgramFiles, PATH
REM =====================================================================
set PYTHON=

REM Priority 1: Windows py launcher (most reliable, works regardless of PATH)
for %%V in (3.12 3.11 3.10 3.9) do (
    py -%%V --version >nul 2>&1
    if not errorlevel 1 (
        set PYTHON=py -%%V
        goto :found
    )
)

REM Priority 2: Standard user install location
for %%V in (312 311 310 39) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        set PYTHON=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe
        goto :found
    )
)

REM Priority 3: System-wide install
for %%V in (312 311 310 39) do (
    if exist "C:\Python%%V\python.exe" (
        set PYTHON=C:\Python%%V\python.exe
        goto :found
    )
    if exist "C:\Program Files\Python%%V\python.exe" (
        set "PYTHON=C:\Program Files\Python%%V\python.exe"
        goto :found
    )
)

REM Priority 4: PATH fallback
python --version >nul 2>&1
if not errorlevel 1 (
    set PYTHON=python
    goto :found
)

echo [ERROR] Python 3.9 - 3.12 not found on this machine.
echo.
echo Install Python from: https://www.python.org/downloads/
echo Recommended version: Python 3.11.x (64-bit)
echo During install: check "Add Python to PATH"
echo.
pause
exit /b 1

:found
echo [OK] Found: %PYTHON%
%PYTHON% --version
echo.

REM =====================================================================
REM  CHECK PYTHON VERSION (3.13+ not supported by PyInstaller 5.x)
REM =====================================================================
for /f "tokens=2" %%V in ('%PYTHON% --version 2^>^&1') do set PYVER=%%V
echo Python version: %PYVER%
if "%PYVER:~0,4%"=="3.13" (
    echo [ERROR] Python 3.13+ is not supported.
    echo Install Python 3.11 from https://www.python.org/downloads/release/python-3119/
    pause
    exit /b 1
)
if "%PYVER:~0,4%"=="3.14" (
    echo [ERROR] Python 3.14+ is not supported.
    echo Install Python 3.11 from https://www.python.org/downloads/release/python-3119/
    pause
    exit /b 1
)
echo.

REM =====================================================================
REM  STEP 1 - Upgrade pip
REM =====================================================================
echo [1/5] Upgrading pip...
%PYTHON% -m pip install --upgrade pip --quiet
echo Done.
echo.

REM =====================================================================
REM  STEP 2 - Install all dependencies
REM =====================================================================
echo [2/5] Installing dependencies...
%PYTHON% -m pip install ^
    "pyinstaller==5.13.2" ^
    "packaging==23.1" "setuptools<81" ^
    requests ^
    beautifulsoup4 ^
    Pillow ^
    lxml ^
    icrawler ^
    charset-normalizer ^
    --upgrade --quiet
if errorlevel 1 (
    echo.
    echo [ERROR] Dependency install failed.
    echo Try one of these fixes:
    echo   1. Right-click BUILD.bat and select "Run as Administrator"
    echo   2. Run: %PYTHON% -m pip install --user requests beautifulsoup4 Pillow lxml icrawler
    echo.
    pause
    exit /b 1
)
echo Done.
echo.

REM =====================================================================
REM  STEP 3 - Verify PyInstaller version
REM =====================================================================
echo [3/5] Verifying PyInstaller...
for /f "tokens=*" %%V in ('%PYTHON% -c "import PyInstaller; print(PyInstaller.__version__)"') do set PIVER=%%V
echo PyInstaller: %PIVER%
if not "%PIVER%"=="5.13.2" (
    echo Forcing correct version...
    %PYTHON% -m pip install "pyinstaller==5.13.2" "packaging==23.1" "setuptools<81" --force-reinstall --quiet
)
echo Done.
echo.

REM =====================================================================
REM  STEP 4 - Clean previous build
REM =====================================================================
echo [4/5] Cleaning previous build...
taskkill /f /im VQD_CRAWLER.exe >nul 2>&1
timeout /t 1 /nobreak >nul
if exist dist\VQD_CRAWLER rmdir /s /q dist\VQD_CRAWLER
if exist build\VQD_CRAWLER rmdir /s /q build\VQD_CRAWLER
echo Done.
echo.

REM =====================================================================
REM  STEP 5 - Build
REM =====================================================================
echo [5/5] Building VQD_CRAWLER.exe...
echo This takes 2-4 minutes. Do not close this window.
echo.
%PYTHON% -m PyInstaller VQD_CRAWLER.spec --noconfirm --clean
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. Common causes:
    echo   1. Antivirus blocking PyInstaller
    echo      Solution: Disable antivirus temporarily, run again
    echo   2. Python version not supported (need 3.9 - 3.12)
    echo      Solution: Install Python 3.11 from python.org
    echo   3. VQD_CRAWLER.exe is already running
    echo      Solution: Close it and run BUILD.bat again
    echo.
    pause
    exit /b 1
)

REM Copy user-editable files next to the exe
if exist sources.json copy /y sources.json "dist\VQD_CRAWLER\sources.json" >nul
if exist VQD_CONFIG_EDITOR.html copy /y VQD_CONFIG_EDITOR.html "dist\VQD_CRAWLER\VQD_CONFIG_EDITOR.html" >nul

if not exist "dist\VQD_CRAWLER\VQD_CRAWLER.exe" (
    echo [ERROR] EXE not produced. Check output above.
    pause
    exit /b 1
)

echo.
echo =====================================================================
echo  BUILD COMPLETE
echo.
echo  Launch:  dist\VQD_CRAWLER\VQD_CRAWLER.exe
echo  Keywords: dist\VQD_CRAWLER\sources.json  (edit without rebuilding)
echo  Config:  dist\VQD_CRAWLER\VQD_CONFIG_EDITOR.html
echo.
echo  Distribute the entire dist\VQD_CRAWLER\ folder.
echo  Do not move VQD_CRAWLER.exe out of that folder.
echo =====================================================================
echo.
explorer "dist\VQD_CRAWLER"
pause
