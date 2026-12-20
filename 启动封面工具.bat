@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYW=pythonw"
if exist "D:\tools\py\pythonw.exe" set "PYW=D:\tools\py\pythonw.exe"

start "" "%PYW%" -m vct %*
