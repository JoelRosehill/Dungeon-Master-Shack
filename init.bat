@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "VENV_DIR=%SCRIPT_DIR%.venv"
set "REQUIREMENTS_FILE=%SCRIPT_DIR%requirements.txt"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "ACTIVATE_BAT=%VENV_DIR%\Scripts\activate.bat"

where py >nul 2>&1
if errorlevel 1 (
    where python >nul 2>&1
    if errorlevel 1 (
        echo Python was not found in PATH.
        exit /b 1
    )
    set "PYTHON_CMD=python"
) else (
    set "PYTHON_CMD=py -3"
)

if not exist "%VENV_DIR%\Scripts\activate.bat" (
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 exit /b 1
)

"%VENV_PYTHON%" -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

"%VENV_PYTHON%" -m pip install -r "%REQUIREMENTS_FILE%"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

if "%~1"=="" (
    echo Virtual environment is ready at "%VENV_DIR%"
    echo Opening a shell with the environment activated. Exit that shell when finished.
    cmd /K "call \"%ACTIVATE_BAT%\" && cd /d \"%SCRIPT_DIR%\""
) else (
    call "%ACTIVATE_BAT%"
    if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%
    %*
)
