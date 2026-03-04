"""
浏览器引擎模块 - Playwright自动化核心

设计模式: 
- Facade: 简化Playwright复杂API
- Strategy: 支持不同浏览器策略
"""

import asyncio
import json
import random
from pathlib import Path
from typing import Optional, Callable, Any
from datetime import datetime

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright

from .config import Config

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent

class BrowserEngine:
    """
    浏览器引擎 - Facade模式封装Playwright
    
    功能:
    - 启动/关闭浏览器
    - Cookie管理(保存/加载)  
    - 反检测措施
    - 页面操作封装
    """
    
    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.get_instance()
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._log_callback: Optional[Callable[[str], None]] = None
        self._is_cdp_mode: bool = False  # 是否是CDP连接模式
        
    def set_log_callback(self, callback: Callable[[str], None]):
        """设置日志回调"""
        self._log_callback = callback
        
    def _log(self, message: str):
        """输出日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{timestamp}] {message}"
        print(log_msg)
        if self._log_callback:
            self._log_callback(log_msg)
    
    async def start(self) -> Page:
        """
        启动浏览器
        
        反检测措施:
        1. 使用持久化浏览器上下文（更真实）
        2. 设置真实的viewport和user-agent
        3. 注入脚本隐藏自动化特征
        """
        self._log("正在启动浏览器...")
        
        self._playwright = await async_playwright().start()
        
        # ===== CDP模式：连接到已运行的浏览器 =====
        if self.config.browser.use_cdp:
            return await self._start_cdp_mode()
        
        # 启动参数 - 最大化窗口，禁用自动化标识
        launch_args = [
            '--disable-blink-features=AutomationControlled',
            '--disable-infobars',
            '--start-maximized',
            '--no-sandbox',
            '--disable-web-security',
            '--disable-features=IsolateOrigins,site-per-process',
            '--disable-dev-shm-usage',
            '--disable-setuid-sandbox',
            '--ignore-certificate-errors',
        ]
        
        # 使用持久化浏览器（更难被检测）
        if self.config.browser.use_persistent:
            # 确定用户数据目录
            if self.config.browser.user_data_dir:
                user_data_dir = Path(self.config.browser.user_data_dir)
            else:
                user_data_dir = PROJECT_ROOT / "browser_data"
            
            user_data_dir.mkdir(parents=True, exist_ok=True)
            self._log(f"使用持久化浏览器: {user_data_dir}")
            
            # 构建上下文选项
            context_options = {
                'locale': 'zh-CN',
                'timezone_id': 'Asia/Shanghai',
                'permissions': ['geolocation'],
                'args': launch_args,
                'headless': self.config.browser.headless,
                'slow_mo': self.config.browser.slow_mo,
            }
            
            # 移动端模拟
            if self.config.browser.mobile_emulation:
                device_name = self.config.browser.device or 'iPhone 13 Pro'
                if device_name in self._playwright.devices:
                    device_config = self._playwright.devices[device_name].copy()
                    # 移除不兼容 launch_persistent_context 的参数
                    invalid_keys = ['default_browser_type']
                    for key in invalid_keys:
                        device_config.pop(key, None)
                    context_options.update(device_config)
                    self._log(f"已启用移动端模拟: {device_name}")
                else:
                    context_options['viewport'] = {'width': 390, 'height': 844}
                    context_options['user_agent'] = (
                        'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) '
                        'AppleWebKit/605.1.15 (KHTML, like Gecko) '
                        'Version/16.0 Mobile/15E148 Safari/604.1'
                    )
                    context_options['is_mobile'] = True
                    context_options['has_touch'] = True
                    context_options['device_scale_factor'] = 3
            else:
                context_options['viewport'] = {'width': 1920, 'height': 1080}
            
            # 自定义UA
            if self.config.browser.user_agent:
                context_options['user_agent'] = self.config.browser.user_agent
            
            # 代理
            if self.config.browser.proxy:
                context_options['proxy'] = {'server': self.config.browser.proxy}
            
            # 使用持久化上下文启动（优先使用Edge，其次Chrome，最后Chromium）
            browser_started = False
            for channel in ['msedge', 'chrome', None]:
                try:
                    channel_name = channel or 'Chromium'
                    self._log(f"尝试使用 {channel_name}...")
                    
                    launch_options = {**context_options}
                    if channel:
                        launch_options['channel'] = channel
                    
                    self._context = await self._playwright.chromium.launch_persistent_context(
                        str(user_data_dir),
                        **launch_options
                    )
                    self._log(f"使用 {channel_name} 浏览器")
                    browser_started = True
                    break
                except Exception as e:
                    self._log(f"{channel_name} 启动失败: {e}")
                    continue
            
            if not browser_started:
                raise RuntimeError("无法启动任何浏览器")
                
            self._browser = None  # 持久化模式下没有单独的browser对象
            
            # 注入反检测脚本
            await self._inject_stealth_scripts()
            
            # 先获取或创建页面
            if self._context.pages:
                self._page = self._context.pages[0]
            else:
                self._page = await self._context.new_page()
            
            # 然后加载Cookie（需要先有页面）
            await self._load_cookies()
            
            self._page.set_default_timeout(self.config.browser.timeout)
            self._log("浏览器启动成功（持久化模式）")
            return self._page
        
        # 非持久化模式（原来的逻辑）
        self._browser = await self._playwright.chromium.launch(
            headless=self.config.browser.headless,
            args=launch_args,
            slow_mo=self.config.browser.slow_mo,
        )
        
        # 创建上下文 - 模拟真实浏览器环境
        context_options = {
            'locale': 'zh-CN',
            'timezone_id': 'Asia/Shanghai',
            'permissions': ['geolocation'],
        }
        
        # 移动端模拟（大麦必须用移动端购买）
        if self.config.browser.mobile_emulation:
            device_name = self.config.browser.device or 'iPhone 13 Pro'
            if device_name in self._playwright.devices:
                device_config = self._playwright.devices[device_name]
                context_options.update(device_config)
                self._log(f"已启用移动端模拟: {device_name}")
            else:
                # 默认iPhone配置
                context_options['viewport'] = {'width': 390, 'height': 844}
                context_options['user_agent'] = (
                    'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) '
                    'AppleWebKit/605.1.15 (KHTML, like Gecko) '
                    'Version/16.0 Mobile/15E148 Safari/604.1'
                )
                context_options['is_mobile'] = True
                context_options['has_touch'] = True
                context_options['device_scale_factor'] = 3
                self._log(f"使用默认移动端配置 (设备 {device_name} 未找到)")
        else:
            # PC端配置
            context_options['viewport'] = {'width': 1920, 'height': 1080}
        
        # 设置自定义UA（覆盖设备默认UA）
        if self.config.browser.user_agent:
            context_options['user_agent'] = self.config.browser.user_agent
        elif not self.config.browser.mobile_emulation:
            # PC端使用真实Chrome UA
            context_options['user_agent'] = (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/120.0.0.0 Safari/537.36'
            )
        
        # 代理设置
        if self.config.browser.proxy:
            context_options['proxy'] = {'server': self.config.browser.proxy}
        
        self._context = await self._browser.new_context(**context_options)
        
        # 注入反检测脚本
        await self._inject_stealth_scripts()
        
        # 先创建页面
        self._page = await self._context.new_page()
        
        # 然后加载Cookie（需要先有页面访问域名）
        await self._load_cookies()
        
        # 设置默认超时
        self._page.set_default_timeout(self.config.browser.timeout)
        
        self._log("浏览器启动成功")
        return self._page
    
    async def _start_cdp_mode(self) -> Page:
        """
        CDP模式：连接到已运行的浏览器
        
        使用方法：
        1. 先启动Edge/Chrome带调试端口：
           msedge.exe --remote-debugging-port=9222
        2. 在浏览器中登录大麦网
        3. 程序会连接到这个浏览器实例
        """
        self._is_cdp_mode = True  # 标记为CDP模式
        endpoint = self.config.browser.cdp_endpoint
        self._log(f"正在连接到浏览器: {endpoint}")
        
        try:
            # 连接到已运行的浏览器
            self._browser = await self._playwright.chromium.connect_over_cdp(endpoint)
            self._log("成功连接到浏览器")
            
            # 获取默认上下文
            contexts = self._browser.contexts
            if contexts:
                self._context = contexts[0]
                self._log(f"找到 {len(contexts)} 个浏览器上下文")
            else:
                self._context = await self._browser.new_context()
                self._log("创建新的浏览器上下文")
            
            # 获取或创建页面
            pages = self._context.pages
            if pages:
                # 尝试找到大麦相关的页面
                for page in pages:
                    if 'damai' in page.url.lower():
                        self._page = page
                        self._log(f"找到大麦页面: {page.url}")
                        break
                if not self._page:
                    self._page = pages[0]
                    self._log(f"使用现有页面: {self._page.url}")
            else:
                self._page = await self._context.new_page()
                self._log("创建新页面")
            
            self._page.set_default_timeout(self.config.browser.timeout)
            self._log("CDP模式启动成功")
            return self._page
            
        except Exception as e:
            self._log(f"CDP连接失败: {e}")
            self._log("请确保已用以下命令启动浏览器：")
            self._log("  Edge: msedge.exe --remote-debugging-port=9222")
            self._log("  Chrome: chrome.exe --remote-debugging-port=9222")
            raise RuntimeError(f"无法连接到浏览器: {e}")
    
    async def _inject_stealth_scripts(self):
        """
        注入反检测脚本
        
        隐藏webdriver等自动化特征
        """
        stealth_js = """
        // 覆盖 navigator.webdriver
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined,
            configurable: true
        });
        
        // 删除 webdriver 相关属性
        delete navigator.__proto__.webdriver;
        
        // 覆盖 navigator.plugins - 模拟真实插件
        Object.defineProperty(navigator, 'plugins', {
            get: () => {
                const plugins = [
                    { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer' },
                    { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai' },
                    { name: 'Native Client', filename: 'internal-nacl-plugin' }
                ];
                plugins.length = 3;
                return plugins;
            },
            configurable: true
        });
        
        // 覆盖 navigator.languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['zh-CN', 'zh', 'en-US', 'en'],
            configurable: true
        });
        
        // 覆盖 navigator.platform
        Object.defineProperty(navigator, 'platform', {
            get: () => 'iPhone',
            configurable: true
        });
        
        // 覆盖 navigator.vendor
        Object.defineProperty(navigator, 'vendor', {
            get: () => 'Apple Computer, Inc.',
            configurable: true
        });
        
        // 覆盖 chrome runtime
        window.chrome = {
            runtime: {},
            loadTimes: function() {},
            csi: function() {},
            app: {}
        };
        
        // 覆盖权限查询
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
            Promise.resolve({ state: Notification.permission }) :
            originalQuery(parameters)
        );
        
        // 隐藏自动化相关的 window 属性
        const automationProps = [
            'callPhantom', '_phantom', 'phantom',
            '__nightmare', 'domAutomation', 'domAutomationController',
            '_selenium', 'callSelenium', '_Selenium_IDE_Recorder',
            '__webdriver_evaluate', '__selenium_evaluate',
            '__webdriver_script_function', '__webdriver_script_func',
            '__webdriver_script_fn', '__fxdriver_evaluate',
            '__driver_unwrapped', '__webdriver_unwrapped',
            '__driver_evaluate', '__selenium_unwrapped',
            '__fxdriver_unwrapped', '_WEBDRIVER_ELEM_CACHE',
            'ChromeDriverw', 'driver-hierarchical_sampling',
            '$cdc_', '$chrome_', '$wdc_'
        ];
        
        automationProps.forEach(prop => {
            try {
                Object.defineProperty(window, prop, {
                    get: () => undefined,
                    configurable: true
                });
            } catch(e) {}
        });
        
        // 模拟真实的 screen 属性
        Object.defineProperty(screen, 'availWidth', { get: () => window.innerWidth });
        Object.defineProperty(screen, 'availHeight', { get: () => window.innerHeight });
        
        // 隐藏 Playwright 特征
        Object.defineProperty(navigator, 'maxTouchPoints', {
            get: () => 5,
            configurable: true
        });
        
        // 覆盖 canvas 指纹
        const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
        HTMLCanvasElement.prototype.toDataURL = function(type) {
            if (type === 'image/png' && this.width === 220 && this.height === 30) {
                // 可能是指纹检测，添加噪声
                const ctx = this.getContext('2d');
                const imageData = ctx.getImageData(0, 0, this.width, this.height);
                for (let i = 0; i < imageData.data.length; i += 4) {
                    imageData.data[i] ^= Math.random() > 0.5 ? 1 : 0;
                }
                ctx.putImageData(imageData, 0, 0);
            }
            return originalToDataURL.apply(this, arguments);
        };
        
        // 模拟真实的触摸事件支持
        Object.defineProperty(navigator, 'ontouchstart', {
            get: () => null,
            configurable: true
        });
        
        console.log('Stealth scripts injected');
        """
        
        await self._context.add_init_script(stealth_js)
    
    async def _load_cookies(self):
        """加载已保存的Cookie"""
        cookies_file = self.config.account.cookies_file
        if not cookies_file:
            cookies_path = PROJECT_ROOT / "config" / "cookies.json"
        else:
            cookies_path = Path(cookies_file)
            if not cookies_path.is_absolute():
                cookies_path = PROJECT_ROOT / cookies_path
        
        self._log(f"Cookie文件路径: {cookies_path}")
        self._log(f"Cookie文件存在: {cookies_path.exists()}")
        
        if cookies_path.exists():
            try:
                with open(cookies_path, 'r', encoding='utf-8') as f:
                    cookies = json.load(f)
                
                # 处理Cookie格式 - 确保兼容Playwright
                processed_cookies = []
                for cookie in cookies:
                    processed = {
                        'name': cookie.get('name', ''),
                        'value': cookie.get('value', ''),
                        'domain': cookie.get('domain', '.damai.cn'),
                        'path': cookie.get('path', '/'),
                    }
                    # 确保domain格式正确
                    if not processed['domain'].startswith('.'):
                        processed['domain'] = '.' + processed['domain']
                    processed_cookies.append(processed)
                
                # 先访问目标域名，再设置Cookie
                if self._page:
                    await self._page.goto('https://m.damai.cn', wait_until='domcontentloaded')
                    await asyncio.sleep(1)
                
                await self._context.add_cookies(processed_cookies)
                self._log(f"已加载Cookie: {len(processed_cookies)}条")
                
                # 打印关键Cookie用于调试
                key_cookies = [c['name'] for c in processed_cookies if c['name'] in ['_tb_token_', 'cookie2', 'sgcookie', 'munb', 't']]
                self._log(f"关键Cookie: {key_cookies}")
                
            except Exception as e:
                self._log(f"加载Cookie失败: {e}")
    
    async def save_cookies(self):
        """保存当前Cookie"""
        if not self._context:
            return
            
        cookies_file = self.config.account.cookies_file
        if not cookies_file:
            cookies_path = PROJECT_ROOT / "config" / "cookies.json"
        else:
            cookies_path = Path(cookies_file)
            if not cookies_path.is_absolute():
                cookies_path = PROJECT_ROOT / cookies_path
            
        cookies_path.parent.mkdir(parents=True, exist_ok=True)
        
        cookies = await self._context.cookies()
        with open(cookies_path, 'w', encoding='utf-8') as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
            
        self._log(f"已保存Cookie: {len(cookies)}条")
    
    async def goto(self, url: str, wait_until: str = 'domcontentloaded') -> bool:
        """
        导航到指定URL
        
        Args:
            url: 目标URL
            wait_until: 等待条件 ('load', 'domcontentloaded', 'networkidle')
        """
        if not self._page:
            raise RuntimeError("浏览器未启动")
            
        try:
            self._log(f"正在访问: {url}")
            await self._page.goto(url, wait_until=wait_until)
            return True
        except Exception as e:
            self._log(f"页面加载失败: {e}")
            return False
    
    async def click(self, selector: str, timeout: int = 5000) -> bool:
        """点击元素"""
        try:
            await self._page.click(selector, timeout=timeout)
            return True
        except Exception as e:
            self._log(f"点击失败 [{selector}]: {e}")
            return False
    
    async def fill(self, selector: str, value: str) -> bool:
        """填写输入框"""
        try:
            await self._page.fill(selector, value)
            return True
        except Exception as e:
            self._log(f"填写失败 [{selector}]: {e}")
            return False
    
    async def wait_for_selector(self, selector: str, timeout: int = 10000, 
                                 state: str = 'visible') -> bool:
        """等待元素出现"""
        try:
            await self._page.wait_for_selector(selector, timeout=timeout, state=state)
            return True
        except Exception:
            return False
    
    async def get_text(self, selector: str) -> Optional[str]:
        """获取元素文本"""
        try:
            element = await self._page.query_selector(selector)
            if element:
                return await element.text_content()
        except Exception:
            pass
        return None
    
    async def screenshot(self, path: str = None) -> bytes:
        """截图"""
        if not path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            screenshot_path = PROJECT_ROOT / "logs" / f"screenshot_{timestamp}.png"
        else:
            screenshot_path = Path(path)
            if not screenshot_path.is_absolute():
                screenshot_path = PROJECT_ROOT / screenshot_path
            
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        return await self._page.screenshot(path=str(screenshot_path), full_page=False)
    
    async def execute_js(self, script: str) -> Any:
        """执行JavaScript"""
        return await self._page.evaluate(script)
    
    async def random_delay(self, min_ms: int = 100, max_ms: int = 500):
        """随机延迟，模拟人类操作"""
        delay = random.randint(min_ms, max_ms) / 1000
        await asyncio.sleep(delay)
    
    async def close(self):
        """关闭浏览器"""
        self._log("正在关闭浏览器...")
        
        # CDP模式下只断开连接，不关闭实际页面
        if self._is_cdp_mode:
            self._log("CDP模式: 断开连接但保留浏览器")
            self._page = None
            self._context = None
            if self._browser:
                await self._browser.close()  # 这只会断开CDP连接，不会关闭实际浏览器
                self._browser = None
            if self._playwright:
                await self._playwright.stop()
                self._playwright = None
            self._log("CDP连接已断开")
            return
        
        # 非CDP模式，正常关闭
        if self._page:
            await self._page.close()
            self._page = None
            
        if self._context:
            await self._context.close()
            self._context = None
            
        if self._browser:
            await self._browser.close()
            self._browser = None
            
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None
            
        self._log("浏览器已关闭")
    
    @property
    def page(self) -> Optional[Page]:
        """获取当前页面对象"""
        return self._page
    
    @property
    def is_running(self) -> bool:
        """检查浏览器是否运行中"""
        return self._browser is not None and self._page is not None


class BrowserEngineFactory:
    """
    浏览器引擎工厂 - Factory模式
    
    支持创建不同配置的浏览器引擎
    """
    
    @staticmethod
    def create_default() -> BrowserEngine:
        """创建默认配置的浏览器引擎"""
        return BrowserEngine()
    
    @staticmethod
    def create_headless() -> BrowserEngine:
        """创建无头浏览器引擎"""
        config = Config.get_instance()
        config.browser.headless = True
        return BrowserEngine(config)
    
    @staticmethod
    def create_with_proxy(proxy: str) -> BrowserEngine:
        """创建带代理的浏览器引擎"""
        config = Config.get_instance()
        config.browser.proxy = proxy
        return BrowserEngine(config)
    
    @staticmethod
    def create_debug() -> BrowserEngine:
        """创建调试模式的浏览器引擎"""
        config = Config.get_instance()
        config.browser.headless = False
        config.browser.slow_mo = 500  # 慢速模式，便于观察
        return BrowserEngine(config)
