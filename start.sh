#!/bin/bash
echo "========================================"
echo "  大麦网抢票助手 - 快速启动"
echo "========================================"
echo

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "[错误] 未找到Python，请先安装Python 3.9+"
    exit 1
fi

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "[信息] 首次运行，正在创建虚拟环境..."
    python3 -m venv venv
fi

# 激活虚拟环境
source venv/bin/activate

# 检查依赖
if ! pip show playwright &> /dev/null; then
    echo "[信息] 正在安装依赖..."
    pip install -r requirements.txt
    echo "[信息] 正在安装浏览器..."
    playwright install chromium
fi

# 启动程序
echo "[信息] 正在启动抢票助手..."
python main.py
