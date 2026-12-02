@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   正在启动「澳遗智游」...
echo.
python run.py
if errorlevel 1 (
  echo.
  echo   启动失败。请确认已安装 Python 3.10+，并把它加入 PATH。
  echo   也可以在这个文件夹里打开命令行，手动执行：python run.py
  echo.
  pause
)
