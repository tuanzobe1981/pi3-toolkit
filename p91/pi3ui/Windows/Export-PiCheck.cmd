@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -File "%~dp0Export-PiCheck.ps1"
set "ReportExit=%ERRORLEVEL%"
if not "%ReportExit%"=="0" echo Chua tao duoc tep. Neu chinh sach chan script, hay lien he quan tri vien.
pause
exit /b %ReportExit%
