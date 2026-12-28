@echo off
chcp 65001 >nul
echo Riders Republic Turkce Yama Kaldiriliyor (Orijinal Ingilizceye donuluyor)...
python "%~dp0tools\rr_anvil_loc\revert_forge.py"
echo.
pause
