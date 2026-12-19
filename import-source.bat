@echo off
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag the Java project folder or its ZIP onto this script.
  echo Or run: py -3 tools\import_java_sources.py --github
  pause
  exit /b 1
)
py -3 tools\import_java_sources.py "%~1"
pause
