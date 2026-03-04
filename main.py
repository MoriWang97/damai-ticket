#!/usr/bin/env python3
"""
大麦网抢票助手 - 主入口

启动方式:
    python main.py          # GUI模式
    python main.py --cli    # 命令行模式
"""

import sys
import os
import argparse
import asyncio

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_gui():
    """启动GUI界面"""
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QIcon
    from src.gui import MainWindow
    
    app = QApplication(sys.argv)
    app.setApplicationName("大麦网抢票助手")
    app.setApplicationVersion("1.0.0")
    
    # 设置应用图标（如果有的话）
    # app.setWindowIcon(QIcon("assets/icon.png"))
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


def run_cli(url: str, price: str = "", count: int = 1):
    """命令行模式运行"""
    from src.core import Config, ConfigBuilder, TicketGrabber
    from src.utils import Logger
    
    logger = Logger.get_instance()
    
    # 构建配置
    config = (ConfigBuilder()
        .set_target_url(url)
        .set_ticket_price(price)
        .set_ticket_count(count)
        .set_headless(False)
        .build())
    
    # 运行抢票
    async def main():
        grabber = TicketGrabber(config)
        
        def on_log(msg, level):
            print(msg)
            
        grabber.on('log', on_log)
        
        try:
            result = await grabber.start()
            if result.success:
                print(f"\n✅ 抢票成功: {result.message}")
            else:
                print(f"\n❌ 抢票失败: {result.message}")
        finally:
            await grabber.cleanup()
    
    asyncio.run(main())


def main():
    parser = argparse.ArgumentParser(
        description="大麦网抢票助手",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                           # 启动GUI界面
  python main.py --cli --url "https://..."  # 命令行模式
        """
    )
    
    parser.add_argument(
        "--cli", 
        action="store_true",
        help="使用命令行模式（默认GUI模式）"
    )
    parser.add_argument(
        "--url", 
        type=str,
        help="演出详情页URL (命令行模式必需)"
    )
    parser.add_argument(
        "--price",
        type=str,
        default="",
        help="目标票价，如 '580元'"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="购票数量 (默认1)"
    )
    
    args = parser.parse_args()
    
    if args.cli:
        if not args.url:
            parser.error("命令行模式必须指定 --url 参数")
        run_cli(args.url, args.price, args.count)
    else:
        run_gui()


if __name__ == "__main__":
    main()
