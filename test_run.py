#!/usr/bin/env python3
"""Quick test script"""

import asyncio
from src.core import Config, BrowserEngine

async def quick_test():
    print('=== Starting Quick Test ===\n')
    
    # Test 1: Config
    print('1. Testing Config...')
    config = Config.get_instance()
    print(f'   Config path: {config._config_path}')
    print(f'   Headless: {config.browser.headless}')
    
    # Force headless for testing
    config.browser.headless = True
    print('   -> Forced headless mode for test')
    
    # Test 2: Browser
    print('\n2. Testing BrowserEngine...')
    engine = BrowserEngine(config)
    
    try:
        page = await engine.start()
        print(f'   Browser started: {engine.is_running}')
        
        # Test 3: Navigation
        print('\n3. Testing navigation to Baidu...')
        await engine.goto('https://www.baidu.com')
        title = await page.title()
        print(f'   Page title: {title}')
        
        # Test 4: Screenshot
        print('\n4. Testing screenshot...')
        await engine.screenshot()
        print('   Screenshot saved to logs/')
        
        print('\n=== All Tests Passed! ===')
        
    except Exception as e:
        print(f'\n!!! Test Failed: {e}')
        import traceback
        traceback.print_exc()
        
    finally:
        print('\n5. Cleaning up...')
        await engine.close()
        print('   Browser closed.')

if __name__ == '__main__':
    asyncio.run(quick_test())
