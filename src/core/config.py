"""
配置管理模块 - 使用单例模式管理全局配置

设计模式: Singleton + Builder
- Singleton: 确保配置全局唯一
- Builder: 支持链式配置构建
"""

import json
import os
import threading
from dataclasses import dataclass, field, asdict
from typing import Optional, List
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent

@dataclass
class TicketConfig:
    """票务配置"""
    target_url: str = ""  # 目标演出URL
    ticket_price: str = ""  # 目标票价（如 "580元"）
    ticket_count: int = 1  # 购票数量
    seat_preference: List[str] = field(default_factory=list)  # 座位偏好
    
    
@dataclass
class BrowserConfig:
    """浏览器配置"""
    headless: bool = False  # 是否无头模式
    slow_mo: int = 0  # 操作延迟(ms)，用于调试
    timeout: int = 30000  # 默认超时(ms)
    user_agent: str = ""  # 自定义UA
    proxy: str = ""  # 代理设置
    mobile_emulation: bool = True  # 是否模拟手机端（大麦必须用移动端购买）
    device: str = "iPhone 13 Pro"  # 模拟的设备类型
    use_persistent: bool = True  # 使用持久化浏览器（更难被检测）
    user_data_dir: str = ""  # Chrome用户数据目录（留空则自动创建）
    use_cdp: bool = False  # 使用CDP连接已打开的浏览器
    cdp_endpoint: str = "http://127.0.0.1:9222"  # CDP端点地址
    

@dataclass
class GrabConfig:
    """抢票策略配置"""
    max_retry: int = 100  # 最大重试次数
    retry_interval: float = 0.1  # 重试间隔(秒)
    pre_start_seconds: int = 60  # 提前开始时间(秒)
    auto_submit: bool = True  # 自动提交订单
    use_exponential_backoff: bool = True  # 使用指数退避
    max_backoff: float = 2.0  # 最大退避时间(秒)


@dataclass 
class AccountConfig:
    """账号配置"""
    phone: str = ""
    cookies_file: str = ""  # Cookie文件路径
    

class Config:
    """
    配置管理器 - 单例模式
    
    使用方法:
        config = Config.get_instance()
        config.ticket.target_url = "https://..."
        config.save()
    """
    
    _instance: Optional['Config'] = None
    _lock: threading.RLock = threading.RLock()  # 使用可重入锁避免死锁
    _config_path: Path = PROJECT_ROOT / "config" / "settings.json"
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                # Double-check locking
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self.ticket = TicketConfig()
        self.browser = BrowserConfig()
        self.grab = GrabConfig()
        self.account = AccountConfig()
        
        self._load()
        self._initialized = True
    
    @classmethod
    def get_instance(cls) -> 'Config':
        """获取配置单例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance
    
    @classmethod
    def set_config_path(cls, path: str):
        """设置配置文件路径"""
        cls._config_path = Path(path)
        
    def _load(self):
        """从文件加载配置"""
        if not self._config_path.exists():
            # 创建默认配置文件
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            self.save()
            return
            
        try:
            with open(self._config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            if 'ticket' in data:
                self.ticket = TicketConfig(**data['ticket'])
            if 'browser' in data:
                self.browser = BrowserConfig(**data['browser'])
            if 'grab' in data:
                self.grab = GrabConfig(**data['grab'])
            if 'account' in data:
                self.account = AccountConfig(**data['account'])
                
        except Exception as e:
            print(f"加载配置失败: {e}")
    
    def save(self):
        """保存配置到文件"""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            'ticket': asdict(self.ticket),
            'browser': asdict(self.browser),
            'grab': asdict(self.grab),
            'account': asdict(self.account),
        }
        
        with open(self._config_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def reset(self):
        """重置为默认配置"""
        self.ticket = TicketConfig()
        self.browser = BrowserConfig()
        self.grab = GrabConfig()
        self.account = AccountConfig()
        self.save()


class ConfigBuilder:
    """
    配置构建器 - Builder模式
    
    使用方法:
        config = (ConfigBuilder()
            .set_target_url("https://...")
            .set_ticket_price("580元")
            .set_ticket_count(2)
            .set_max_retry(200)
            .build())
    """
    
    def __init__(self):
        self._config = Config.get_instance()
    
    def set_target_url(self, url: str) -> 'ConfigBuilder':
        self._config.ticket.target_url = url
        return self
    
    def set_ticket_price(self, price: str) -> 'ConfigBuilder':
        self._config.ticket.ticket_price = price
        return self
    
    def set_ticket_count(self, count: int) -> 'ConfigBuilder':
        self._config.ticket.ticket_count = count
        return self
    
    def set_seat_preference(self, seats: List[str]) -> 'ConfigBuilder':
        self._config.ticket.seat_preference = seats
        return self
    
    def set_headless(self, headless: bool) -> 'ConfigBuilder':
        self._config.browser.headless = headless
        return self
    
    def set_proxy(self, proxy: str) -> 'ConfigBuilder':
        self._config.browser.proxy = proxy
        return self
    
    def set_max_retry(self, max_retry: int) -> 'ConfigBuilder':
        self._config.grab.max_retry = max_retry
        return self
    
    def set_retry_interval(self, interval: float) -> 'ConfigBuilder':
        self._config.grab.retry_interval = interval
        return self
    
    def set_pre_start(self, seconds: int) -> 'ConfigBuilder':
        self._config.grab.pre_start_seconds = seconds
        return self
    
    def set_account(self, phone: str, cookies_file: str = "") -> 'ConfigBuilder':
        self._config.account.phone = phone
        self._config.account.cookies_file = cookies_file
        return self
    
    def build(self) -> Config:
        self._config.save()
        return self._config
