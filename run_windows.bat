@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0..\data\config.json" set "STUDYPIN_DATA=%~dp0..\data"
set "PY=.venv\Scripts\python.exe"
set "PYW=.venv\Scripts\pythonw.exe"

if exist ".venv\.installed" goto run

echo ==================================================
echo   StudyPin first-time setup (takes 1-2 minutes)
echo ==================================================
echo.

rem Find Python: py launcher, PATH, then common install folders
if not exist "%PY%" py -3 -m venv .venv >nul 2>&1
if not exist "%PY%" python -m venv .venv >nul 2>&1
if not exist "%PY%" (
  for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%USERPROFILE%\miniconda*" "%USERPROFILE%\anaconda3" "%ProgramData%\miniconda3" "%ProgramData%\anaconda3") do (
    if not exist "%PY%" if exist "%%~D\python.exe" "%%~D\python.exe" -m venv .venv >nul 2>&1
  )
)
if not exist "%PY%" (
  echo [ERROR] Python 3 was not found.
  echo Install Python from https://www.python.org/downloads/
  echo and check "Add python.exe to PATH" during setup. Then run this file again.
  echo.
  pause
  exit /b 1
)

"%PY%" -c "import sys; print('Using Python', sys.version.split()[0])"
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install "pypdfium2>=4.20" "pillow>=9.0"
if errorlevel 1 (
  echo.
  echo [ERROR] Could not install the required packages. Check your internet connection.
  pause
  exit /b 1
)
"%PY%" -c "import pypdfium2, PIL"
if errorlevel 1 (
  echo.
  echo [ERROR] The packages were installed but could not be loaded.
  echo Install Python from https://www.python.org/downloads/ , delete the .venv folder,
  echo and run this file again.
  pause
  exit /b 1
)
"%PY%" -m pip install "pywebview>=5.0"
if errorlevel 1 (
  echo.
  echo [NOTE] pywebview could not be installed. StudyPin will open in an Edge app window instead.
)
echo ok> ".venv\.installed"
echo.
echo Setup finished. Starting StudyPin...

:run
start "" "%PYW%" "%~dp0app.py"
endlocal
