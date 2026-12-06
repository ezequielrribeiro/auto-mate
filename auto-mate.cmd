@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%src;%PYTHONPATH%"
if exist "%ROOT%packs" set "AUTOMATE_PACKS=%ROOT%packs"

if exist "%ROOT%.venv\Scripts\python.exe" (
  "%ROOT%.venv\Scripts\python.exe" -m automate %*
) else (
  where py >nul 2>nul
  if %ERRORLEVEL%==0 (
    py -3 -m automate %*
  ) else (
    python -m automate %*
  )
)
exit /b %ERRORLEVEL%
