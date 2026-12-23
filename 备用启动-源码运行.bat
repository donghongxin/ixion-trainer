@echo off
chcp 65001 >nul
rem 备用启动方式：直接用源码运行界面（需要本机 Python 3.12 + tkinter）
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if exist "%PY%" (
    start "" "%PY%" "%~dp0ixion_trainer.py"
) else (
    start "" pythonw "%~dp0ixion_trainer.py"
)
