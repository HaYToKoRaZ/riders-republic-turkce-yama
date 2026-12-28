@echo off
chcp 65001 >nul
echo Riders Republic Turkce Yama Kuruluyor...
python "%~dp0install.py" %*
echo.
pause
