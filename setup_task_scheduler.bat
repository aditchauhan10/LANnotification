@echo off
REM ═══════════════════════════════════════════════════════════════
REM  LAN Notify Client — Windows Task Scheduler Setup
REM  Run this script as Administrator to configure auto-start.
REM ═══════════════════════════════════════════════════════════════

setlocal

set TASK_NAME=LANNotifyClient
set EXE_PATH=%~dp0client\dist\LANNotifyClient.exe

echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║  LAN Notify Client — Task Scheduler Setup               ║
echo ╚══════════════════════════════════════════════════════════╝
echo.

REM Check if running as admin
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] This script must be run as Administrator.
    echo Right-click and select "Run as administrator".
    pause
    exit /b 1
)

REM Check if EXE exists
if not exist "%EXE_PATH%" (
    echo [WARNING] EXE not found at: %EXE_PATH%
    echo You need to build the client first with PyInstaller.
    echo.
    set /p EXE_PATH="Enter the full path to LANNotifyClient.exe: "
)

echo Creating scheduled task: %TASK_NAME%
echo EXE Path: %EXE_PATH%
echo.

REM Delete existing task if present
schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1

REM Create the task:
REM - Trigger: On login of any user
REM - Delay: 10 seconds after login
REM - Run: Only when user is logged on (so it can show popups)
REM - No highest privileges needed (runs as current user)
schtasks /create ^
    /tn "%TASK_NAME%" ^
    /tr "\"%EXE_PATH%\"" ^
    /sc ONLOGON ^
    /delay 0000:10 ^
    /rl LIMITED ^
    /f

if %errorlevel% equ 0 (
    echo.
    echo [SUCCESS] Task "%TASK_NAME%" created successfully.
    echo The client will start automatically 10 seconds after user login.
    echo.
    echo To verify: Open Task Scheduler and check under Task Scheduler Library.
    echo To remove: schtasks /delete /tn "%TASK_NAME%" /f
) else (
    echo.
    echo [ERROR] Failed to create scheduled task.
    echo Try running this script as Administrator.
)

echo.
pause
