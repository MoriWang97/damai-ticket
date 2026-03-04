"""调试Cookie验证问题"""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

async def debug_cookie():
    print('=== Cookie验证调试 ===')
    
    # 1. 检查cookie文件
    cookies_path = Path('D:/VSCodeRepos/damai-ticket/config/cookies.json')
    with open(cookies_path, 'r', encoding='utf-8') as f:
        cookies = json.load(f)
    print(f'Cookie文件中有 {len(cookies)} 条Cookie')
    
    # 打印关键cookie
    key_names = ['_tb_token_', 'munb', 't', 'h5token', 'loginkey', 'damai.cn_user']
    for c in cookies:
        if c['name'] in key_names:
            val = c['value']
            print(f"  {c['name']}: {val[:30] if len(val) > 30 else val}...")
    
    # 2. 启动浏览器
    print('\n启动浏览器...')
    p = await async_playwright().start()
    
    browser = await p.chromium.launch(
        headless=False,
        args=['--disable-blink-features=AutomationControlled']
    )
    
    # 移动端模拟
    iphone = p.devices['iPhone 13 Pro']
    context = await browser.new_context(**iphone)
    page = await context.new_page()
    
    # 3. 先访问damai.cn
    print('访问 m.damai.cn...')
    await page.goto('https://m.damai.cn', wait_until='domcontentloaded')
    await asyncio.sleep(2)
    
    # 4. 设置cookie
    print('设置Cookie...')
    processed_cookies = []
    for cookie in cookies:
        processed = {
            'name': cookie.get('name', ''),
            'value': cookie.get('value', ''),
            'domain': cookie.get('domain', '.damai.cn'),
            'path': cookie.get('path', '/'),
        }
        if not processed['domain'].startswith('.'):
            processed['domain'] = '.' + processed['domain']
        processed_cookies.append(processed)
    
    await context.add_cookies(processed_cookies)
    print(f'已设置 {len(processed_cookies)} 条Cookie')
    
    # 5. 刷新页面
    print('刷新页面...')
    await page.reload()
    await asyncio.sleep(2)
    
    # 6. 访问个人中心
    test_url = 'https://m.damai.cn/damai/mine/my/index.html'
    print(f'访问个人中心: {test_url}')
    await page.goto(test_url)
    await asyncio.sleep(3)
    
    # 7. 检查URL
    current_url = page.url
    print(f'当前URL: {current_url}')
    
    # 判断登录状态
    login_indicators = ['passport.damai.cn', 'login.taobao', 'login.m.taobao', '/login']
    is_login_page = any(indicator in current_url.lower() for indicator in login_indicators)
    
    if is_login_page:
        print('>>> 检测为登录页面 - Cookie无效')
    else:
        print('>>> 未检测到登录页面 - Cookie可能有效')
    
    # 8. 检查页面内容
    content = await page.content()
    if '登录' in content:
        print('页面HTML中包含"登录"字样')
    if '我的订单' in content:
        print('页面HTML中包含"我的订单"字样 - 登录成功标志')
    
    # 获取已设置的cookie，看是否真的被设置了
    print('\n浏览器中的Cookie:')
    browser_cookies = await context.cookies()
    for c in browser_cookies:
        if c['name'] in key_names:
            print(f"  {c['name']}: {c['value'][:30]}...")
    
    # 等待用户查看
    print('\n请查看浏览器窗口，按Enter关闭...')
    input()
    
    await browser.close()
    await p.stop()
    print('完成')

if __name__ == '__main__':
    asyncio.run(debug_cookie())
