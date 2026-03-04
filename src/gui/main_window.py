"""
PyQt6 主窗口界面

设计模式:
- MVC: 视图层实现
- Observer: 状态更新订阅
"""

import asyncio
import sys
from typing import Optional
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QLineEdit, QPushButton, QTextEdit, QSpinBox,
    QGroupBox, QFormLayout, QComboBox, QCheckBox,
    QProgressBar, QStatusBar, QMessageBox, QTabWidget,
    QFrame, QSplitter
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QColor, QTextCharFormat, QIcon

from ..core.config import Config, ConfigBuilder
from ..core.ticket_grabber import TicketGrabber, GrabState, GrabResult
from ..core.browser_engine import BrowserEngine
from ..utils.logger import Logger, LogLevel, LogBuffer


class LoginThread(QThread):
    """
    Cookie验证线程 - 检测Cookie是否有效
    """
    
    log_message = pyqtSignal(str, str)  # message, level
    login_finished = pyqtSignal(bool, str)  # success, message
    
    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.browser: Optional[BrowserEngine] = None
        self._stop_requested = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
    
    def run(self):
        """线程执行"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        
        try:
            self.browser = BrowserEngine(self.config)
            loop.run_until_complete(self._check_cookie())
        except Exception as e:
            self.login_finished.emit(False, str(e))
        finally:
            if self.browser:
                loop.run_until_complete(self.browser.close())
            loop.close()
    
    async def _check_cookie(self):
        """检测Cookie是否有效"""
        self.log_message.emit("正在启动浏览器...", "INFO")
        await self.browser.start()
        
        # 访问"我的"页面来验证登录状态
        self.log_message.emit("正在验证Cookie...", "INFO")
        
        # 直接访问 mine.html，这是大麦移动端实际的个人中心页面
        test_url = "https://m.damai.cn/shows/mine.html"
        
        try:
            await self.browser._page.goto(test_url, wait_until='networkidle', timeout=15000)
        except Exception as e:
            self.log_message.emit(f"页面加载: {e}", "DEBUG")
        
        # 等待可能的重定向完成
        await asyncio.sleep(2)
        
        # 检查最终URL
        current_url = self.browser._page.url if self.browser._page else ""
        self.log_message.emit(f"当前URL: {current_url}", "INFO")
        
        # 判断登录状态
        # 如果跳转到登录页，说明Cookie无效
        login_indicators = ['passport.damai.cn', 'login.taobao', 'login.m.taobao', '/login']
        is_login_page = any(indicator in current_url.lower() for indicator in login_indicators)
        
        # 如果URL还是在mine.html或个人中心相关页面，说明登录成功
        success_indicators = ['mine.html', '/mine/', '/my/', 'user']
        is_success_page = any(indicator in current_url.lower() for indicator in success_indicators)
        
        if is_login_page:
            self.log_message.emit("Cookie无效或已过期！请重新获取Cookie", "ERROR")
            self.login_finished.emit(False, "Cookie无效或已过期，请在浏览器中重新登录大麦网，然后导出Cookie到cookies.json")
        elif is_success_page:
            self.log_message.emit("Cookie有效！登录状态正常", "SUCCESS")
            self.login_finished.emit(True, "Cookie验证成功，可以开始抢票")
        else:
            # URL不确定，尝试检查页面内容
            self.log_message.emit(f"URL不确定，检查页面内容...", "INFO")
            try:
                content = await self.browser._page.content()
                # 检查是否有登录按钮或登录提示
                if '立即登录' in content or '请登录' in content:
                    self.log_message.emit("检测到登录提示，Cookie无效", "ERROR")
                    self.login_finished.emit(False, "Cookie无效，请重新获取")
                else:
                    self.log_message.emit("Cookie可能有效", "SUCCESS")
                    self.login_finished.emit(True, "Cookie验证通过")
            except:
                self.log_message.emit("无法确定登录状态", "WARNING")
                self.login_finished.emit(False, "无法确定登录状态，请重试")
    
    def stop(self):
        """停止"""
        self._stop_requested = True


class GrabberThread(QThread):
    """
    抢票工作线程
    
    将异步抢票任务在独立线程中运行，避免阻塞UI
    """
    
    # 信号定义
    state_changed = pyqtSignal(object, object)  # old_state, new_state
    log_message = pyqtSignal(str, str)  # message, level
    progress_update = pyqtSignal(str)  # progress text
    finished_signal = pyqtSignal(object)  # GrabResult
    
    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.grabber: Optional[TicketGrabber] = None
        self._stop_requested = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        
    def run(self):
        """线程执行"""
        # 创建新的事件循环
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        
        try:
            self.grabber = TicketGrabber(self.config)
            
            # 订阅事件
            self.grabber.on('state_change', self._on_state_change)
            self.grabber.on('log', self._on_log)
            self.grabber.on('progress', self._on_progress)
            
            # 运行抢票
            result = loop.run_until_complete(self.grabber.start())
            self.finished_signal.emit(result)
            
        except Exception as e:
            result = GrabResult(False, str(e))
            self.finished_signal.emit(result)
            
        finally:
            # 清理
            if self.grabber:
                loop.run_until_complete(self.grabber.cleanup())
            loop.close()
    
    def stop(self):
        """请求停止"""
        self._stop_requested = True
        if self.grabber and self._loop and self._loop.is_running():
            # 使用工作线程的事件循环来调度停止任务
            self._loop.call_soon_threadsafe(
                lambda: asyncio.ensure_future(self.grabber.stop(), loop=self._loop)
            )
            
    def _on_state_change(self, old_state, new_state):
        self.state_changed.emit(old_state, new_state)
        
    def _on_log(self, message, level):
        self.log_message.emit(message, level)
        
    def _on_progress(self, text):
        self.progress_update.emit(text)


class MainWindow(QMainWindow):
    """
    主窗口类
    
    功能区域:
    1. 配置区 - 设置目标URL、票价、数量等
    2. 状态区 - 显示当前状态和进度
    3. 日志区 - 实时日志输出
    4. 控制区 - 开始/停止按钮
    """
    
    def __init__(self):
        super().__init__()
        
        self.config = Config.get_instance()
        self.logger = Logger.get_instance()
        self.log_buffer = LogBuffer()
        
        self.grabber_thread: Optional[GrabberThread] = None
        self.login_thread: Optional[LoginThread] = None
        
        self._init_ui()
        self._load_config()
        self._connect_signals()
        
    def _init_ui(self):
        """初始化UI"""
        self.setWindowTitle("大麦网抢票助手 v1.0")
        self.setMinimumSize(900, 700)
        self.setStyleSheet(self._get_stylesheet())
        
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # 标题
        title_label = QLabel("🎫 大麦网抢票助手")
        title_label.setObjectName("title")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)
        
        # 分割器 - 上下布局
        splitter = QSplitter(Qt.Orientation.Vertical)
        main_layout.addWidget(splitter, 1)
        
        # 上半部分 - 配置和状态
        top_widget = QWidget()
        top_layout = QHBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        
        # 配置区
        config_group = self._create_config_group()
        top_layout.addWidget(config_group, 2)
        
        # 状态区
        status_group = self._create_status_group()
        top_layout.addWidget(status_group, 1)
        
        splitter.addWidget(top_widget)
        
        # 下半部分 - 日志
        log_group = self._create_log_group()
        splitter.addWidget(log_group)
        
        # 设置分割比例
        splitter.setSizes([300, 400])
        
        # 控制按钮区
        control_layout = self._create_control_buttons()
        main_layout.addLayout(control_layout)
        
        # 状态栏
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("就绪")
        
    def _create_config_group(self) -> QGroupBox:
        """创建配置区域"""
        group = QGroupBox("抢票配置")
        layout = QFormLayout(group)
        layout.setSpacing(10)
        
        # 目标URL
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("请输入演出详情页URL")
        layout.addRow("演出链接:", self.url_input)
        
        # 票价选择
        self.price_input = QLineEdit()
        self.price_input.setPlaceholderText("如: 580元 (留空则自动选择)")
        layout.addRow("目标票价:", self.price_input)
        
        # 购票数量
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 6)
        self.count_spin.setValue(1)
        layout.addRow("购票数量:", self.count_spin)
        
        # 高级设置
        advanced_group = QGroupBox("高级设置")
        advanced_layout = QFormLayout(advanced_group)
        
        # 重试次数
        self.retry_spin = QSpinBox()
        self.retry_spin.setRange(1, 1000)
        self.retry_spin.setValue(100)
        advanced_layout.addRow("最大重试:", self.retry_spin)
        
        # 重试间隔
        self.interval_combo = QComboBox()
        self.interval_combo.addItems(["0.1秒(极速)", "0.3秒(快速)", "0.5秒(正常)", "1秒(稳定)"])
        self.interval_combo.setCurrentIndex(1)
        advanced_layout.addRow("重试间隔:", self.interval_combo)
        
        # 提前时间
        self.prestart_spin = QSpinBox()
        self.prestart_spin.setRange(0, 300)
        self.prestart_spin.setValue(60)
        self.prestart_spin.setSuffix(" 秒")
        advanced_layout.addRow("提前开始:", self.prestart_spin)
        
        # 自动提交
        self.auto_submit_check = QCheckBox("自动提交订单")
        self.auto_submit_check.setChecked(True)
        advanced_layout.addRow("", self.auto_submit_check)
        
        # 无头模式
        self.headless_check = QCheckBox("无头模式(不显示浏览器)")
        self.headless_check.setChecked(False)
        advanced_layout.addRow("", self.headless_check)
        
        layout.addRow(advanced_group)
        
        return group
    
    def _create_status_group(self) -> QGroupBox:
        """创建状态显示区域"""
        group = QGroupBox("运行状态")
        layout = QVBoxLayout(group)
        layout.setSpacing(15)
        
        # 当前状态
        self.state_label = QLabel("空闲")
        self.state_label.setObjectName("state_label")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.state_label)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # 不确定进度
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        # 进度文本
        self.progress_label = QLabel("")
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.progress_label)
        
        # 统计信息
        stats_layout = QFormLayout()
        
        self.retry_label = QLabel("0")
        stats_layout.addRow("重试次数:", self.retry_label)
        
        self.elapsed_label = QLabel("0秒")
        stats_layout.addRow("运行时间:", self.elapsed_label)
        
        layout.addLayout(stats_layout)
        layout.addStretch()
        
        return group
    
    def _create_log_group(self) -> QGroupBox:
        """创建日志显示区域"""
        group = QGroupBox("运行日志")
        layout = QVBoxLayout(group)
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_text)
        
        # 日志控制按钮
        btn_layout = QHBoxLayout()
        
        clear_btn = QPushButton("清空日志")
        clear_btn.clicked.connect(self._clear_log)
        btn_layout.addWidget(clear_btn)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        return group
    
    def _create_control_buttons(self) -> QHBoxLayout:
        """创建控制按钮"""
        layout = QHBoxLayout()
        
        # 保存配置
        self.save_btn = QPushButton("💾 保存配置")
        self.save_btn.clicked.connect(self._save_config)
        layout.addWidget(self.save_btn)
        
        layout.addStretch()
        
        # 验证Cookie
        self.login_btn = QPushButton("🔑 验证Cookie")
        self.login_btn.clicked.connect(self._test_login)
        layout.addWidget(self.login_btn)
        
        # 开始抢票
        self.start_btn = QPushButton("🚀 开始抢票")
        self.start_btn.setObjectName("start_btn")
        self.start_btn.clicked.connect(self._start_grabbing)
        layout.addWidget(self.start_btn)
        
        # 停止
        self.stop_btn = QPushButton("⏹ 停止")
        self.stop_btn.setObjectName("stop_btn")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_grabbing)
        layout.addWidget(self.stop_btn)
        
        return layout
    
    def _connect_signals(self):
        """连接信号"""
        # 日志回调
        self.logger.add_callback(self._on_log_callback)
        
        # 定时器 - 更新运行时间
        self.timer = QTimer()
        self.timer.timeout.connect(self._update_elapsed_time)
        self._start_time = None
        
    def _load_config(self):
        """加载配置到UI"""
        self.url_input.setText(self.config.ticket.target_url)
        self.price_input.setText(self.config.ticket.ticket_price)
        self.count_spin.setValue(self.config.ticket.ticket_count)
        self.retry_spin.setValue(self.config.grab.max_retry)
        self.prestart_spin.setValue(self.config.grab.pre_start_seconds)
        self.auto_submit_check.setChecked(self.config.grab.auto_submit)
        self.headless_check.setChecked(self.config.browser.headless)
        
        # 间隔选择
        interval = self.config.grab.retry_interval
        if interval <= 0.1:
            self.interval_combo.setCurrentIndex(0)
        elif interval <= 0.3:
            self.interval_combo.setCurrentIndex(1)
        elif interval <= 0.5:
            self.interval_combo.setCurrentIndex(2)
        else:
            self.interval_combo.setCurrentIndex(3)
    
    def _save_config(self):
        """保存配置"""
        interval_map = {0: 0.1, 1: 0.3, 2: 0.5, 3: 1.0}
        
        self.config.ticket.target_url = self.url_input.text().strip()
        self.config.ticket.ticket_price = self.price_input.text().strip()
        self.config.ticket.ticket_count = self.count_spin.value()
        self.config.grab.max_retry = self.retry_spin.value()
        self.config.grab.retry_interval = interval_map.get(self.interval_combo.currentIndex(), 0.3)
        self.config.grab.pre_start_seconds = self.prestart_spin.value()
        self.config.grab.auto_submit = self.auto_submit_check.isChecked()
        self.config.browser.headless = self.headless_check.isChecked()
        
        self.config.save()
        self.statusBar.showMessage("配置已保存", 3000)
        self._append_log("配置已保存", "SUCCESS")
    
    def _test_login(self):
        """验证Cookie是否有效"""
        self._save_config()
        self._append_log("正在验证Cookie...", "INFO")
        
        # 禁用按钮
        self.login_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.login_btn.setText("🔄 验证中...")
        
        # 创建并启动验证线程
        self.login_thread = LoginThread(self.config)
        self.login_thread.log_message.connect(self._on_thread_log)
        self.login_thread.login_finished.connect(self._on_login_finished)
        self.login_thread.start()
    
    def _on_login_finished(self, success: bool, message: str):
        """验证完成回调"""
        if success:
            self._append_log(message, "SUCCESS")
            QMessageBox.information(self, "验证成功", "Cookie有效，可以开始抢票！")
        else:
            self._append_log(f"验证失败: {message}", "ERROR")
            QMessageBox.warning(self, "验证失败", f"{message}\n\n请按以下步骤获取Cookie：\n1. 在浏览器中打开 m.damai.cn 并登录\n2. 按F12打开开发者工具\n3. 在Console中运行导出脚本\n4. 将Cookie粘贴到 config/cookies.json")
        
        # 恢复UI
        self._reset_login_btn()
    
    def _finish_login(self):
        """保留此方法以防旧代码调用"""
        self._reset_login_btn()
    
    def _reset_login_btn(self):
        """重置登录按钮"""
        self.login_btn.setText("🔑 验证Cookie")
        self.login_btn.setEnabled(True)
        self.start_btn.setEnabled(True)
        # 重新连接信号
        try:
            self.login_btn.clicked.disconnect()
        except:
            pass
        self.login_btn.clicked.connect(self._test_login)
        
    def _start_grabbing(self):
        """开始抢票"""
        # 验证配置
        if not self.url_input.text().strip():
            QMessageBox.warning(self, "提示", "请输入演出链接!")
            return
            
        self._save_config()
        
        # 禁用开始按钮
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.login_btn.setEnabled(False)
        
        # 重置UI
        self.retry_label.setText("0")
        self.progress_bar.setVisible(True)
        self._start_time = datetime.now()
        self.timer.start(1000)
        
        # 创建并启动工作线程
        self.grabber_thread = GrabberThread(self.config)
        self.grabber_thread.state_changed.connect(self._on_state_changed)
        self.grabber_thread.log_message.connect(self._on_thread_log)
        self.grabber_thread.progress_update.connect(self._on_progress_update)
        self.grabber_thread.finished_signal.connect(self._on_grab_finished)
        self.grabber_thread.start()
        
        self._append_log("抢票任务已启动", "INFO")
        
    def _stop_grabbing(self):
        """停止抢票"""
        if self.grabber_thread and self.grabber_thread.isRunning():
            self._append_log("正在停止...", "WARN")
            self.grabber_thread.stop()
            self.grabber_thread.wait(5000)
            
        self._reset_ui()
        
    def _reset_ui(self):
        """重置UI状态"""
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.login_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.timer.stop()
        self.state_label.setText("空闲")
        self.state_label.setStyleSheet("")
        
    def _on_state_changed(self, old_state, new_state):
        """状态变更回调"""
        state_names = {
            GrabState.IDLE: ("空闲", ""),
            GrabState.PREPARING: ("准备中", "color: #2196F3;"),
            GrabState.WAITING: ("等待开票", "color: #FF9800;"),
            GrabState.GRABBING: ("抢票中", "color: #4CAF50; font-weight: bold;"),
            GrabState.SELECTING: ("选座中", "color: #9C27B0;"),
            GrabState.SUBMITTING: ("提交订单", "color: #E91E63;"),
            GrabState.SUCCESS: ("成功!", "color: #4CAF50; font-weight: bold;"),
            GrabState.FAILED: ("失败", "color: #F44336;"),
            GrabState.STOPPED: ("已停止", "color: #9E9E9E;"),
        }
        
        name, style = state_names.get(new_state, ("未知", ""))
        self.state_label.setText(name)
        self.state_label.setStyleSheet(style)
        
    def _on_thread_log(self, message: str, level: str):
        """线程日志回调"""
        self._append_log(message, level)
        
    def _on_progress_update(self, text: str):
        """进度更新回调"""
        self.progress_label.setText(text)
        
        # 提取重试次数
        if "重试" in text or "/" in text:
            try:
                parts = text.split("/")
                if len(parts) >= 1:
                    current = parts[0].split("(")[-1] if "(" in parts[0] else parts[0]
                    self.retry_label.setText(current.strip())
            except:
                pass
        
    def _on_grab_finished(self, result: GrabResult):
        """抢票完成回调"""
        self._reset_ui()
        
        if result.success:
            self._append_log(f"🎉 {result.message}", "SUCCESS")
            QMessageBox.information(
                self, "抢票成功", 
                f"恭喜！抢票成功！\n\n{result.message}\n耗时: {result.elapsed_time:.2f}秒"
            )
        else:
            self._append_log(f"❌ {result.message}", "ERROR")
            if "取消" not in result.message:
                QMessageBox.warning(self, "抢票失败", f"抢票失败: {result.message}")
                
    def _on_log_callback(self, message: str, level: int):
        """日志系统回调"""
        level_map = {
            LogLevel.DEBUG: "DEBUG",
            LogLevel.INFO: "INFO",
            LogLevel.WARNING: "WARN",
            LogLevel.ERROR: "ERROR",
            LogLevel.SUCCESS: "SUCCESS",
        }
        self._append_log(message, level_map.get(level, "INFO"))
        
    def _append_log(self, message: str, level: str = "INFO"):
        """添加日志到UI"""
        # 颜色映射
        colors = {
            "DEBUG": "#9E9E9E",
            "INFO": "#FFFFFF",
            "WARN": "#FF9800",
            "WARNING": "#FF9800",
            "ERROR": "#F44336",
            "SUCCESS": "#4CAF50",
        }
        
        color = colors.get(level.upper(), "#FFFFFF")
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # 添加HTML格式的日志
        html = f'<span style="color: {color};">[{timestamp}] [{level}] {message}</span>'
        self.log_text.append(html)
        
        # 滚动到底部
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        
        # 保存到缓冲区
        self.log_buffer.append(message, LogLevel.INFO)
        
    def _clear_log(self):
        """清空日志"""
        self.log_text.clear()
        self.log_buffer.clear()
        
    def _update_elapsed_time(self):
        """更新运行时间显示"""
        if self._start_time:
            elapsed = (datetime.now() - self._start_time).total_seconds()
            self.elapsed_label.setText(f"{elapsed:.0f}秒")
            
    def _get_stylesheet(self) -> str:
        """获取样式表"""
        return """
            QMainWindow {
                background-color: #1e1e1e;
            }
            
            QGroupBox {
                font-weight: bold;
                border: 1px solid #3c3c3c;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                color: #e0e0e0;
            }
            
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            
            QLabel {
                color: #e0e0e0;
            }
            
            QLabel#title {
                font-size: 24px;
                font-weight: bold;
                color: #4CAF50;
                padding: 10px;
            }
            
            QLabel#state_label {
                font-size: 18px;
                font-weight: bold;
                padding: 10px;
                background-color: #2d2d2d;
                border-radius: 5px;
            }
            
            QLineEdit, QSpinBox, QComboBox {
                background-color: #2d2d2d;
                border: 1px solid #3c3c3c;
                border-radius: 3px;
                padding: 5px;
                color: #e0e0e0;
            }
            
            QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
                border-color: #4CAF50;
            }
            
            QTextEdit {
                background-color: #1a1a1a;
                border: 1px solid #3c3c3c;
                border-radius: 3px;
                color: #e0e0e0;
            }
            
            QPushButton {
                background-color: #3c3c3c;
                border: none;
                border-radius: 5px;
                padding: 8px 20px;
                color: #e0e0e0;
                font-weight: bold;
            }
            
            QPushButton:hover {
                background-color: #4c4c4c;
            }
            
            QPushButton:pressed {
                background-color: #2c2c2c;
            }
            
            QPushButton:disabled {
                background-color: #2d2d2d;
                color: #6c6c6c;
            }
            
            QPushButton#start_btn {
                background-color: #4CAF50;
                color: white;
            }
            
            QPushButton#start_btn:hover {
                background-color: #66BB6A;
            }
            
            QPushButton#stop_btn {
                background-color: #F44336;
                color: white;
            }
            
            QPushButton#stop_btn:hover {
                background-color: #EF5350;
            }
            
            QProgressBar {
                border: 1px solid #3c3c3c;
                border-radius: 3px;
                background-color: #2d2d2d;
                text-align: center;
            }
            
            QProgressBar::chunk {
                background-color: #4CAF50;
            }
            
            QCheckBox {
                color: #e0e0e0;
            }
            
            QCheckBox::indicator {
                width: 15px;
                height: 15px;
            }
            
            QStatusBar {
                background-color: #2d2d2d;
                color: #9e9e9e;
            }
            
            QSplitter::handle {
                background-color: #3c3c3c;
            }
        """
    
    def closeEvent(self, event):
        """窗口关闭事件"""
        if self.grabber_thread and self.grabber_thread.isRunning():
            reply = QMessageBox.question(
                self, "确认退出",
                "抢票任务正在进行中，确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                self._stop_grabbing()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()
