@echo off
chcp 65001 >nul
echo ========================================
echo   大麦网抢票助手 - 快速启动
echo ========================================
echo.

:: 检查Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python 3.9+
    pause
    exit /b 1
)

:: 检查虚拟环境 (.venv 优先)
if exist ".venv" (
    set VENV_DIR=.venv
) else if exist "venv" (
    set VENV_DIR=venv
) else (
    echo [信息] 首次运行，正在创建虚拟环境...
    python -m venv .venv
    set VENV_DIR=.venv
)

:: 激活虚拟环境
call %VENV_DIR%\Scripts\activate.bat

:: 检查依赖
pip show playwright >nul 2>&1
if errorlevel 1 (
    echo [信息] 正在安装依赖...
    pip install -r requirements.txt
    echo [信息] 正在安装浏览器...
    playwright install chromium
)

:: 启动程序
echo [信息] 正在启动抢票助手...
python main.py

pause
