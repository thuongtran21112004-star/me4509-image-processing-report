@echo off
setlocal
call "%~dp0ME4509.cmd" --calib %*
exit /b %errorlevel%
