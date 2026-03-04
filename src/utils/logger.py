"""
日志系统模块

设计模式:
- Singleton: 全局日志实例
- Observer: 日志事件订阅
"""

import logging
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable, List
from logging.handlers import RotatingFileHandler

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent

class LogLevel:
    """日志级别常量"""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    SUCCESS = 25  # 自定义级别


# 注册自定义日志级别
logging.addLevelName(LogLevel.SUCCESS, 'SUCCESS')


class Logger:
    """
    日志管理器 - 单例模式
    
    功能:
    - 控制台输出
    - 文件记录
    - 日志轮转
    - 回调通知
    """
    
    _instance: Optional['Logger'] = None
    _lock: threading.RLock = threading.RLock()  # 使用可重入锁避免死锁
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                # Double-check locking
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, name: str = "DamaiTicket", log_dir: str = None):
        if self._initialized:
            return
            
        self._name = name
        # 使用绝对路径
        if log_dir is None:
            self._log_dir = PROJECT_ROOT / "logs"
        else:
            self._log_dir = Path(log_dir)
            if not self._log_dir.is_absolute():
                self._log_dir = PROJECT_ROOT / self._log_dir
        self._log_dir.mkdir(parents=True, exist_ok=True)
        
        self._logger = logging.getLogger(name)
        self._logger.setLevel(logging.DEBUG)
        
        self._callbacks: List[Callable[[str, int], None]] = []
        
        self._setup_handlers()
        self._initialized = True
    
    @classmethod
    def get_instance(cls, name: str = "DamaiTicket") -> 'Logger':
        """获取日志单例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(name)
        return cls._instance
    
    def _setup_handlers(self):
        """配置日志处理器"""
        # 清除已有处理器
        self._logger.handlers.clear()
        
        # 日志格式
        formatter = logging.Formatter(
            '[%(asctime)s] [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)
        console_handler.setFormatter(ColoredFormatter())
        self._logger.addHandler(console_handler)
        
        # 文件处理器 - 带轮转
        log_file = self._log_dir / f"{self._name}_{datetime.now().strftime('%Y%m%d')}.log"
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        self._logger.addHandler(file_handler)
    
    def add_callback(self, callback: Callable[[str, int], None]):
        """添加日志回调"""
        if callback not in self._callbacks:
            self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[str, int], None]):
        """移除日志回调"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def _notify_callbacks(self, message: str, level: int):
        """通知所有回调"""
        for callback in self._callbacks:
            try:
                callback(message, level)
            except Exception:
                pass
    
    def debug(self, message: str):
        """调试日志"""
        self._logger.debug(message)
        self._notify_callbacks(message, LogLevel.DEBUG)
    
    def info(self, message: str):
        """信息日志"""
        self._logger.info(message)
        self._notify_callbacks(message, LogLevel.INFO)
    
    def warning(self, message: str):
        """警告日志"""
        self._logger.warning(message)
        self._notify_callbacks(message, LogLevel.WARNING)
    
    def error(self, message: str):
        """错误日志"""
        self._logger.error(message)
        self._notify_callbacks(message, LogLevel.ERROR)
    
    def success(self, message: str):
        """成功日志"""
        self._logger.log(LogLevel.SUCCESS, message)
        self._notify_callbacks(message, LogLevel.SUCCESS)
    
    def log(self, message: str, level: str = 'INFO'):
        """通用日志方法"""
        level_map = {
            'DEBUG': self.debug,
            'INFO': self.info,
            'WARN': self.warning,
            'WARNING': self.warning,
            'ERROR': self.error,
            'SUCCESS': self.success,
        }
        log_func = level_map.get(level.upper(), self.info)
        log_func(message)


class ColoredFormatter(logging.Formatter):
    """
    彩色日志格式化器
    
    为不同级别的日志添加颜色
    """
    
    # ANSI颜色码
    COLORS = {
        logging.DEBUG: '\033[36m',      # 青色
        logging.INFO: '\033[37m',       # 白色
        logging.WARNING: '\033[33m',    # 黄色
        logging.ERROR: '\033[31m',      # 红色
        LogLevel.SUCCESS: '\033[32m',   # 绿色
    }
    RESET = '\033[0m'
    
    def __init__(self):
        super().__init__(
            '[%(asctime)s] [%(levelname)s] %(message)s',
            datefmt='%H:%M:%S'
        )
    
    def format(self, record):
        color = self.COLORS.get(record.levelno, self.RESET)
        message = super().format(record)
        return f"{color}{message}{self.RESET}"


class LogBuffer:
    """
    日志缓冲区
    
    用于GUI显示，保存最近的日志记录
    """
    
    def __init__(self, max_size: int = 1000):
        self._buffer: List[tuple] = []
        self._max_size = max_size
    
    def append(self, message: str, level: int):
        """添加日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._buffer.append((timestamp, message, level))
        
        # 超过最大容量时移除旧日志
        if len(self._buffer) > self._max_size:
            self._buffer = self._buffer[-self._max_size:]
    
    def get_all(self) -> List[tuple]:
        """获取所有日志"""
        return self._buffer.copy()
    
    def get_recent(self, count: int = 100) -> List[tuple]:
        """获取最近的日志"""
        return self._buffer[-count:]
    
    def clear(self):
        """清空缓冲区"""
        self._buffer.clear()
    
    def __len__(self) -> int:
        return len(self._buffer)
