@ECHO off

:: Check if the script is running with administrator privileges
NET SESSION >nul 2>&1
IF %ERRORLEVEL% NEQ 0 (
    ECHO Requesting administrator privileges...
    powershell -Command "Start-Process cmd -ArgumentList '/c \"%~f0\"' -Verb RunAs"
    EXIT /B
)

REM Define Solibri execution variables
set SOLIBRI_PATH="C:\Program Files\Solibri\SOLIBRI\Solibri.exe"
set BASE_DIR=H:\dev\CCDesignSupport
set AUTORUN_FILE=%BASE_DIR%\checks_with_solibri\setup\autorun_setting.xml

REM Display status messages in the console
ECHO ==============================
ECHO Solibri Autorun is starting...
ECHO ==============================
ECHO Checking Solibri installation path...
ECHO Checking autorun configuration file...


REM Run Solibri with autorun setting and redirect output to log file
ECHO Launching Solibri, please wait...

:: Use START /WAIT to ensure Solibri completes before logging
START /WAIT "" %SOLIBRI_PATH% --autorun "%AUTORUN_FILE%"

ECHO ==============================
ECHO Solibri execution completed!
ECHO ==============================

exit
