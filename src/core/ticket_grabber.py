"""
抢票核心逻辑模块

设计模式:
- State: 抢票状态机
- Strategy: 重试策略
- Observer: 状态变更通知
"""

import asyncio
import time
import random
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Callable, List, Dict, Any
from dataclasses import dataclass

from .config import Config
from .browser_engine import BrowserEngine


class GrabState(Enum):
    """抢票状态枚举"""
    IDLE = auto()           # 空闲
    PREPARING = auto()      # 准备中
    WAITING = auto()        # 等待开票
    GRABBING = auto()       # 抢票中
    SELECTING = auto()      # 选座中
    SUBMITTING = auto()     # 提交订单中
    SUCCESS = auto()        # 成功
    FAILED = auto()         # 失败
    STOPPED = auto()        # 已停止


@dataclass
class GrabResult:
    """抢票结果"""
    success: bool
    message: str
    order_id: Optional[str] = None
    screenshot_path: Optional[str] = None
    retry_count: int = 0
    elapsed_time: float = 0.0


class RetryStrategy:
    """
    重试策略 - Strategy模式
    
    支持:
    - 固定间隔
    - 指数退避
    - 随机抖动
    """
    
    def __init__(self, config: Config):
        self.config = config
        self._retry_count = 0
        
    def reset(self):
        """重置重试计数"""
        self._retry_count = 0
        
    def get_delay(self) -> float:
        """获取下次重试的延迟时间"""
        self._retry_count += 1
        
        base_delay = self.config.grab.retry_interval
        
        if self.config.grab.use_exponential_backoff:
            # 指数退避: delay = base * 2^(retry-1)
            delay = base_delay * (2 ** (self._retry_count - 1))
            delay = min(delay, self.config.grab.max_backoff)
        else:
            delay = base_delay
            
        # 添加随机抖动 ±20%
        jitter = delay * 0.2 * (random.random() * 2 - 1)
        delay = max(0.05, delay + jitter)
        
        return delay
    
    @property
    def retry_count(self) -> int:
        return self._retry_count
    
    @property
    def can_retry(self) -> bool:
        return self._retry_count < self.config.grab.max_retry


class TicketGrabber:
    """
    抢票器主类
    
    核心功能:
    1. 登录状态检测与维护  
    2. 演出信息解析
    3. 智能抢票循环
    4. 订单自动提交
    """
    
    # 大麦网关键URL和选择器
    DAMAI_BASE = "https://m.damai.cn"  # 移动端首页
    DAMAI_LOGIN = "https://m.damai.cn/damai/mine/my/index.html"  # 移动端个人中心
    
    # 页面选择器 - 移动端H5选择器 (2024年大麦移动端)
    SELECTORS = {
        # 登录相关 - 移动端
        'login_btn': '[class*="login"], [class*="Login"]',
        'user_avatar': '[class*="avatar"], [class*="user"], [class*="nickname"], [class*="mine-header"]',
        
        # 演出详情页 - 移动端H5
        'buy_btn': '.bottom-bar-wrapper, [class*="bottom-bar"]',  # 底部按钮栏
        'buy_btn_text': ['特惠选座', '立即购买', '选座购买', '立即预订', '立即抢购'],  # 购买按钮文字
        'price_list': '[class*="sku"], [class*="price"], .perform-select, [class*="ticket-price"]',
        'ticket_num': '[class*="num"], [class*="count"], .stepper, [class*="stepper"]',
        
        # 订单确认页 - 移动端
        'confirm_btn': '[class*="submit"], [class*="Submit"], [class*="confirm"], .order-btn, .pay-btn, [class*="pay"]',
        'order_success': '[class*="success"], [class*="Success"]',
        
        # 选座页面
        'seat_area': '[class*="seat"], [class*="venue"]',
        'available_seat': '[class*="seat"]:not([class*="sold"]):not([class*="disabled"])',
    }
    
    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.get_instance()
        self.browser = BrowserEngine(self.config)
        self.retry_strategy = RetryStrategy(self.config)
        
        self._state = GrabState.IDLE
        self._stop_flag = False
        self._callbacks: Dict[str, List[Callable]] = {
            'state_change': [],
            'log': [],
            'progress': [],
        }
        
    # ========== Observer模式: 事件订阅 ==========
    
    def on(self, event: str, callback: Callable):
        """订阅事件"""
        if event in self._callbacks:
            self._callbacks[event].append(callback)
            
    def off(self, event: str, callback: Callable):
        """取消订阅"""
        if event in self._callbacks and callback in self._callbacks[event]:
            self._callbacks[event].remove(callback)
            
    def _emit(self, event: str, *args, **kwargs):
        """触发事件"""
        for callback in self._callbacks.get(event, []):
            try:
                callback(*args, **kwargs)
            except Exception as e:
                print(f"回调执行错误: {e}")
    
    def _set_state(self, state: GrabState):
        """设置状态并通知"""
        old_state = self._state
        self._state = state
        self._emit('state_change', old_state, state)
        
    def _log(self, message: str, level: str = 'INFO'):
        """输出日志"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        log_msg = f"[{timestamp}] [{level}] {message}"
        print(log_msg)
        self._emit('log', log_msg, level)
        
    # ========== 核心抢票流程 ==========
    
    async def start(self) -> GrabResult:
        """
        启动抢票流程
        
        流程:
        1. 启动浏览器
        2. 检查登录状态
        3. 进入演出页面
        4. 等待开票时间
        5. 执行抢票循环
        6. 提交订单
        """
        self._stop_flag = False
        self.retry_strategy.reset()
        start_time = time.time()
        
        try:
            # 准备阶段
            self._set_state(GrabState.PREPARING)
            await self.browser.start()
            self.browser.set_log_callback(lambda msg: self._log(msg))
            
            # 进入目标页面（先尝试直接访问，Cookie应该已经加载）
            target_url = self.config.ticket.target_url
            if not target_url:
                return GrabResult(False, "未设置目标演出URL")
            
            self._log(f"正在访问目标页面: {target_url}")
            await self.browser.goto(target_url)
            await asyncio.sleep(2)
            
            # 等待页面稳定
            try:
                await self.browser._page.wait_for_load_state('networkidle', timeout=10000)
            except:
                pass
            
            # 检查是否被重定向到登录页
            current_url = self.browser._page.url if self.browser._page else ""
            self._log(f"当前URL: {current_url}")
            
            login_indicators = ['passport.damai.cn', 'login.taobao', 'login.m.taobao', '/login']
            is_login_page = any(indicator in current_url.lower() for indicator in login_indicators)
            
            if is_login_page:
                self._log("Cookie无效或已过期！请重新获取Cookie后再试", "ERROR")
                return GrabResult(False, "Cookie无效或已过期，请在浏览器中重新登录大麦网，导出Cookie到cookies.json后再试")
            
            self._log("Cookie有效，已进入目标页面")
            
            # 等待开票
            self._set_state(GrabState.WAITING)
            await self._wait_for_sale_time()
            
            # 开始抢票
            self._set_state(GrabState.GRABBING)
            result = await self._grab_loop()
            
            elapsed = time.time() - start_time
            result.elapsed_time = elapsed
            result.retry_count = self.retry_strategy.retry_count
            
            if result.success:
                self._set_state(GrabState.SUCCESS)
                self._log(f"抢票成功! 耗时: {elapsed:.2f}秒", "SUCCESS")
            else:
                self._set_state(GrabState.FAILED)
                self._log(f"抢票失败: {result.message}", "ERROR")
                
            # 截图保存
            try:
                screenshot_path = await self.browser.screenshot()
                result.screenshot_path = str(screenshot_path)
            except:
                pass
                
            return result
            
        except Exception as e:
            self._set_state(GrabState.FAILED)
            self._log(f"抢票异常: {e}", "ERROR")
            return GrabResult(False, str(e))
            
    async def stop(self):
        """停止抢票"""
        self._stop_flag = True
        self._set_state(GrabState.STOPPED)
        self._log("收到停止信号", "WARN")
        await self.browser.close()
        
    @property
    def state(self) -> GrabState:
        return self._state
        
    # ========== 内部方法 ==========
    
    async def _check_login(self) -> bool:
        """检查是否已登录（移动端）"""
        # 直接去个人中心页面检测
        try:
            await self.browser.goto(self.DAMAI_LOGIN)
        except Exception as e:
            self._log(f"导航异常: {e}")
        
        # 等待页面稳定（可能会发生重定向）
        await asyncio.sleep(3)
        
        # 等待页面加载完成
        try:
            await self.browser._page.wait_for_load_state('networkidle', timeout=10000)
        except:
            pass
        
        # 检查当前URL - 如果被重定向到登录页说明未登录
        current_url = self.browser._page.url if self.browser._page else ""
        self._log(f"当前URL: {current_url}")
        
        # 判断是否在登录页
        login_indicators = ['passport.damai.cn', 'login.taobao', 'login.m.taobao', '/login']
        for indicator in login_indicators:
            if indicator in current_url.lower():
                self._log("检测到需要登录（URL重定向到登录页）")
                return False
        
        # 如果URL仍然在大麦个人中心，说明已登录
        if 'mine' in current_url.lower() or 'my' in current_url.lower():
            self._log("已登录（URL停留在个人中心）")
            return True
        
        # 其他情况，尝试通过页面内容判断
        try:
            await asyncio.sleep(1)
            # 简单检查：看URL是否包含登录相关
            is_logged = 'login' not in current_url.lower()
            return is_logged
        except Exception as e:
            self._log(f"登录检测异常: {e}")
        
        return False
    
    async def _wait_for_login(self, timeout: int = 300):
        """等待用户手动登录"""
        await self.browser.goto(self.DAMAI_LOGIN)
        
        start = time.time()
        while time.time() - start < timeout:
            if self._stop_flag:
                raise RuntimeError("用户取消")
                
            if await self._check_login():
                return
                
            await asyncio.sleep(2)
            self._emit('progress', f"等待登录... {int(time.time() - start)}秒")
            
        raise TimeoutError("登录超时")
    
    async def _wait_for_sale_time(self):
        """等待开票时间"""
        # 如果配置了预售时间，等待到指定时间
        pre_start = self.config.grab.pre_start_seconds
        
        # 从页面尝试获取开票时间
        sale_time = await self._get_sale_time()
        
        if sale_time:
            now = datetime.now()
            wait_until = sale_time - timedelta(seconds=pre_start)
            
            if now < wait_until:
                wait_seconds = (wait_until - now).total_seconds()
                self._log(f"距离开票还有 {wait_seconds:.0f} 秒，等待中...")
                
                while datetime.now() < wait_until:
                    if self._stop_flag:
                        raise RuntimeError("用户取消")
                    
                    remaining = (wait_until - datetime.now()).total_seconds()
                    self._emit('progress', f"等待开票: {remaining:.0f}秒")
                    await asyncio.sleep(0.5)
                    
            self._log("准备开始抢票!")
        else:
            self._log("未检测到开票时间，直接开始抢票")
    
    async def _get_sale_time(self) -> Optional[datetime]:
        """从页面获取开票时间"""
        # 尝试从页面提取开票时间
        # 这里需要根据大麦网实际页面结构调整
        try:
            time_text = await self.browser.get_text('.sale-time, .presell-time')
            if time_text:
                # 解析时间字符串，格式可能是 "2026-02-15 10:00:00"
                for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%m月%d日 %H:%M']:
                    try:
                        return datetime.strptime(time_text.strip(), fmt)
                    except ValueError:
                        continue
        except:
            pass
        return None
    
    async def _grab_loop(self) -> GrabResult:
        """
        抢票主循环
        
        策略:
        1. 快速刷新检测购买按钮
        2. 自动选择票价和数量
        3. 提交订单
        4. 失败则重试
        """
        while self.retry_strategy.can_retry and not self._stop_flag:
            try:
                self._log(f"尝试抢票 (第{self.retry_strategy.retry_count + 1}次)")
                
                # 刷新页面
                await self.browser.page.reload()
                await asyncio.sleep(0.3)
                
                # 选择票价
                if self.config.ticket.ticket_price:
                    await self._select_price()
                
                # 选择数量
                await self._select_ticket_count()
                
                # 点击购买
                buy_clicked = await self._click_buy_button()
                if not buy_clicked:
                    delay = self.retry_strategy.get_delay()
                    self._log(f"购买按钮不可点击，{delay:.2f}秒后重试")
                    await asyncio.sleep(delay)
                    continue
                
                # 等待跳转到订单确认页
                await asyncio.sleep(1)
                
                # 检查是否进入订单确认页
                current_url = self.browser.page.url
                if 'order' in current_url or 'confirm' in current_url:
                    self._set_state(GrabState.SUBMITTING)
                    
                    # 提交订单
                    if self.config.grab.auto_submit:
                        submit_result = await self._submit_order()
                        if submit_result:
                            return GrabResult(True, "订单提交成功")
                    else:
                        self._log("已进入订单页，请手动提交", "SUCCESS")
                        return GrabResult(True, "已进入订单确认页")
                
                # 检查是否需要选座
                if await self._is_seat_selection_page():
                    self._set_state(GrabState.SELECTING)
                    await self._select_seats()
                    continue
                    
            except Exception as e:
                self._log(f"抢票出错: {e}", "ERROR")
                
            delay = self.retry_strategy.get_delay()
            self._emit('progress', f"重试中... ({self.retry_strategy.retry_count}/{self.config.grab.max_retry})")
            await asyncio.sleep(delay)
            
        return GrabResult(False, f"达到最大重试次数({self.config.grab.max_retry})")
    
    async def _select_price(self) -> bool:
        """选择票价"""
        target_price = self.config.ticket.ticket_price
        self._log(f"选择票价: {target_price}")
        
        try:
            # 查找所有票价选项
            price_items = await self.browser.page.query_selector_all(
                self.SELECTORS['price_list']
            )
            
            for item in price_items:
                text = await item.text_content()
                if target_price in text:
                    await item.click()
                    self._log(f"已选择: {text}")
                    return True
                    
            # 如果没找到指定票价，选第一个可用的
            if price_items:
                await price_items[0].click()
                
        except Exception as e:
            self._log(f"选择票价失败: {e}", "WARN")
            
        return False
    
    async def _select_ticket_count(self) -> bool:
        """选择购票数量"""
        count = self.config.ticket.ticket_count
        self._log(f"选择数量: {count}")
        
        try:
            # 尝试不同的数量选择方式
            # 方式1: 下拉框
            selector = await self.browser.page.query_selector('select[class*="num"]')
            if selector:
                await selector.select_option(str(count))
                return True
                
            # 方式2: 加减按钮
            plus_btn = await self.browser.page.query_selector('.btn-plus, .increase')
            if plus_btn:
                for _ in range(count - 1):
                    await plus_btn.click()
                    await asyncio.sleep(0.1)
                return True
                
        except Exception as e:
            self._log(f"选择数量失败: {e}", "WARN")
            
        return False
    
    async def _click_buy_button(self) -> bool:
        """点击购买按钮 - 移动端H5版"""
        # 方式1: 通过按钮文字定位
        buy_texts = self.SELECTORS.get('buy_btn_text', ['特惠选座', '立即购买', '选座购买'])
        
        for text in buy_texts:
            try:
                # 使用text选择器
                btn = await self.browser.page.query_selector(f'text={text}')
                if btn:
                    # 检查是否可见
                    is_visible = await btn.is_visible()
                    if is_visible:
                        await btn.click()
                        self._log(f"已点击: {text}")
                        return True
            except Exception as e:
                continue
        
        # 方式2: 通过底部按钮栏定位
        try:
            bottom_bar = await self.browser.page.query_selector('.bottom-bar-wrapper, [class*="bottom-bar"]')
            if bottom_bar:
                # 查找栏内的可点击按钮
                btns = await bottom_bar.query_selector_all('div, span, button')
                for btn in btns:
                    text = await btn.text_content()
                    if text and any(t in text for t in buy_texts):
                        await btn.click()
                        self._log(f"已点击底部按钮: {text.strip()[:20]}")
                        return True
        except Exception as e:
            self._log(f"底部按钮栏查找失败: {e}", "WARN")
        
        # 方式3: 传统选择器
        selectors = [
            '.buybtn:not(.disabled)',
            '.buy-btn:not(.disabled)',
            'button[class*="buy"]:not([disabled])',
            '.J_GoBuy:not(.disabled)',
        ]
        
        for selector in selectors:
            try:
                btn = await self.browser.page.query_selector(selector)
                if btn:
                    is_disabled = await btn.get_attribute('disabled')
                    class_name = await btn.get_attribute('class') or ''
                    
                    if not is_disabled and 'disabled' not in class_name:
                        await btn.click()
                        self._log("已点击购买按钮")
                        return True
            except:
                continue
                
        self._log("未找到可点击的购买按钮", "WARN")
        return False
    
    async def _is_seat_selection_page(self) -> bool:
        """检查是否是选座页面"""
        return await self.browser.wait_for_selector(
            self.SELECTORS['seat_area'], timeout=2000
        )
    
    async def _select_seats(self):
        """自动选座"""
        self._log("进入选座页面")
        
        try:
            # 查找可用座位
            available_seats = await self.browser.page.query_selector_all(
                self.SELECTORS['available_seat']
            )
            
            count = self.config.ticket.ticket_count
            selected = 0
            
            for seat in available_seats:
                if selected >= count:
                    break
                    
                try:
                    await seat.click()
                    selected += 1
                    await asyncio.sleep(0.1)
                except:
                    continue
                    
            self._log(f"已选择 {selected} 个座位")
            
            # 点击确认选座
            confirm_btn = await self.browser.page.query_selector(
                '.confirm-btn, .J_ConfirmSeat'
            )
            if confirm_btn:
                await confirm_btn.click()
                
        except Exception as e:
            self._log(f"选座失败: {e}", "ERROR")
    
    async def _submit_order(self) -> bool:
        """提交订单"""
        self._log("正在提交订单...")
        
        try:
            # 等待提交按钮出现
            for selector in ['.submit', '.confirm-btn', '.J_OrderSubmit', 'button[type="submit"]']:
                btn = await self.browser.page.query_selector(selector)
                if btn:
                    await btn.click()
                    self._log("已点击提交按钮")
                    break
                    
            # 等待订单结果
            await asyncio.sleep(3)
            
            # 检查是否成功
            success_indicator = await self.browser.wait_for_selector(
                self.SELECTORS['order_success'], timeout=10000
            )
            
            if success_indicator:
                order_text = await self.browser.get_text('.order-no, .order-id')
                self._log(f"订单提交成功! 订单号: {order_text}")
                return True
                
        except Exception as e:
            self._log(f"提交订单失败: {e}", "ERROR")
            
        return False
    
    async def cleanup(self):
        """清理资源"""
        await self.browser.close()
