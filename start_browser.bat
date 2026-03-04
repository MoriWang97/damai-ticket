@echo off
chcp 65001
echo ========================================
echo   大麦抢票助手 - 启动调试浏览器
echo ========================================
echo.
echo 步骤说明：
echo 1. 此脚本会启动Edge浏览器（带调试端口）
echo 2. 请在打开的浏览器中登录大麦网(m.damai.cn)
echo 3. 登录成功后,运行抢票助手即可
echo.
echo 注意：请先关闭所有Edge浏览器窗口！
echo.
pause

echo 正在启动Edge浏览器...

:: 尝试启动Edge
start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="%TEMP%\EdgeDebug" "https://m.damai.cn"

if errorlevel 1 (
    start "" "C:\Program Files\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="%TEMP%\EdgeDebug" "https://m.damai.cn"
)

echo.
echo Edge已启动！
echo.
echo 请在浏览器中：
echo   1. 打开 https://m.damai.cn
echo   2. 点击"我的" 进行登录
echo   3. 登录成功后，运行 start.bat 启动抢票助手
echo.
echo 调试端口: 9222
echo.
pause
