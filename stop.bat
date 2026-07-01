@echo off
echo Stopping FlashDB Viewer...
for /f "tokens=2" %%a in ('netstat -ano ^| findstr ":5000.*LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
    echo Killed PID %%a on port 5000
)
for /f "tokens=2" %%a in ('netstat -ano ^| findstr ":5001.*LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
    echo Killed PID %%a on port 5001
)
echo Done.
