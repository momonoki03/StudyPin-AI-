@echo off
rem Runs StudyPin with a console window so you can see errors.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run run_windows.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py %*
echo.
echo Log file: %USERPROFILE%\.studypin\studypin.log
pause
