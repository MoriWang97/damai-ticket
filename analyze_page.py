"""分析大麦页面结构"""
import asyncio
from playwright.async_api import async_playwright

async def analyze_page():
    print('=== 分析大麦页面结构 ===')
    p = await async_playwright().start()
    browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
    
    ctx = browser.contexts[0]
    pages = ctx.pages
    
    # 找到大麦页面
    page = None
    for pg in pages:
        if 'damai' in pg.url and 'item' in pg.url:
            page = pg
            break
    
    if not page:
        page = pages[0]
        print(f'未找到演出页面，使用: {page.url}')
    else:
        print(f'找到演出页面: {page.url}')
    
    # 分析页面上的按钮
    print('\n查找购买相关按钮:')
    buttons = await page.query_selector_all('button, [class*="btn"], [class*="buy"], [class*="Buy"]')
    for i, btn in enumerate(buttons[:20]):
        text = await btn.text_content()
        cls = await btn.get_attribute('class')
        if text:
            text = text.strip()[:30]
        if cls and ('buy' in cls.lower() or 'btn' in cls.lower() or 'sku' in cls.lower()):
            print(f'  {i}: class="{cls}" text="{text}"')
    
    # 查找底部按钮区域
    print('\n查找底部固定区域:')
    footer = await page.query_selector_all('[class*="footer"], [class*="bottom"], [class*="fixed"]')
    for elem in footer[:10]:
        cls = await elem.get_attribute('class')
        text = await elem.text_content()
        if text:
            text = text.strip().replace('\n', ' ')[:50]
        print(f'  class="{cls}" -> "{text}"')
    
    # 检查特定选择器
    print('\n检查特定选择器:')
    selectors = [
        '.buybtn',
        '.buy-btn',
        '.sku-btn',
        '.dm-btn',
        '[class*="buybtn"]',
        '[class*="buy-btn"]',
        '[class*="bottom-bar"]',
        '[class*="footer-btn"]',
        'text=立即购买',
        'text=特惠选座',
        'text=选座购买',
        'text=立即预订',
    ]
    for sel in selectors:
        try:
            elem = await page.query_selector(sel)
            if elem:
                text = await elem.text_content()
                text_str = text.strip()[:30] if text else ""
                print(f'  找到 {sel}: "{text_str}"')
        except Exception as e:
            pass
    
    # 截图保存
    print('\n保存页面截图...')
    await page.screenshot(path='logs/page_analysis.png')
    print('截图已保存到 logs/page_analysis.png')
    
    await browser.close()
    await p.stop()

if __name__ == '__main__':
    asyncio.run(analyze_page())
