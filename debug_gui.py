#!/usr/bin/env python3
"""GUI启动诊断脚本"""

import sys
import traceback

def main():
    print("=" * 50)
    print("GUI 启动诊断")
    print("=" * 50)
    
    # Step 1: 导入
    print("\n[1/6] 导入 PyQt6...")
    try:
        from PyQt6.QtWidgets import QApplication
        print("      OK")
    except Exception as e:
        print(f"      FAILED: {e}")
        return
    
    # Step 2: 导入 Config
    print("[2/6] 导入 Config...")
    try:
        from src.core.config import Config
        print("      OK")
    except Exception as e:
        print(f"      FAILED: {e}")
        traceback.print_exc()
        return
        
    # Step 3: 初始化 Config
    print("[3/6] 初始化 Config...")
    try:
        config = Config.get_instance()
        print(f"      OK - mobile_emulation={config.browser.mobile_emulation}")
    except Exception as e:
        print(f"      FAILED: {e}")
        traceback.print_exc()
        return
    
    # Step 4: 导入 MainWindow
    print("[4/6] 导入 MainWindow...")
    try:
        from src.gui.main_window import MainWindow
        print("      OK")
    except Exception as e:
        print(f"      FAILED: {e}")
        traceback.print_exc()
        return
    
    # Step 5: 创建 QApplication
    print("[5/6] 创建 QApplication...")
    try:
        app = QApplication(sys.argv)
        print("      OK")
    except Exception as e:
        print(f"      FAILED: {e}")
        traceback.print_exc()
        return
    
    # Step 6: 创建 MainWindow
    print("[6/6] 创建 MainWindow...")
    try:
        window = MainWindow()
        print("      OK")
    except Exception as e:
        print(f"      FAILED: {e}")
        traceback.print_exc()
        return
    
    print("\n" + "=" * 50)
    print("所有检查通过! 正在显示窗口...")
    print("=" * 50)
    
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
