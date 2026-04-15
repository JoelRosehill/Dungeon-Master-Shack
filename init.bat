@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "VENV_DIR=%SCRIPT_DIR%.venv"
set "REQUIREMENTS_FILE=%SCRIPT_DIR%requirements.txt"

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

call "%VENV_DIR%\Scripts\activate.bat"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

python -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

python -m pip install -r "%REQUIREMENTS_FILE%"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

if "%~1"=="" (
    echo Virtual environment is ready at "%VENV_DIR%"
    echo Opening a shell with the environment activated. Exit that shell when finished.
    cmd /K
) else (
    %*
)
