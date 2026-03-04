# 大麦网抢票助手

🎫 一款基于 Python + Playwright + PyQt6 的大麦网自动抢票工具。

## 特性

- ✅ **高稳定性** - 使用 Playwright 模拟真实浏览器，不易被检测
- ✅ **图形界面** - PyQt6 现代化深色主题界面
- ✅ **智能重试** - 支持指数退避算法，避免被限流
- ✅ **Cookie持久化** - 登录一次，长期有效
- ✅ **反检测机制** - 隐藏自动化特征
- ✅ **实时日志** - 详细的运行状态显示

## 快速开始

### 1. 安装依赖

```bash
# 创建虚拟环境 (推荐)
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium
```

### 2. 运行程序

```bash
# GUI模式 (推荐)
python main.py

# 命令行模式
python main.py --cli --url "https://detail.damai.cn/item.htm?id=xxx" --price "580元" --count 2
```

## 使用说明

### GUI界面

1. **演出链接**: 填入大麦网演出详情页的完整URL
2. **目标票价**: 填入想要的票价（如"580元"），留空则自动选择
3. **购票数量**: 选择需要的票数
4. **高级设置**:
   - 最大重试: 抢票失败重试次数
   - 重试间隔: 每次重试的间隔时间
   - 提前开始: 开票前多少秒开始刷新
   - 自动提交: 是否自动提交订单

### 首次使用

1. 点击「测试登录」按钮
2. 在弹出的浏览器中完成登录（扫码或账号密码）
3. 登录成功后，Cookie会自动保存
4. 下次使用无需重复登录

### 抢票流程

1. 填写演出链接和票务信息
2. 点击「开始抢票」
3. 程序会自动:
   - 检查登录状态
   - 等待开票时间
   - 快速刷新页面
   - 选择票价和数量
   - 提交订单

## 项目结构

```
damai-ticket/
├── main.py              # 程序入口
├── requirements.txt     # 依赖列表
├── config/              # 配置目录
│   ├── settings.json    # 用户配置
│   └── cookies.json     # 登录Cookie
├── logs/                # 日志目录
└── src/
    ├── core/            # 核心模块
    │   ├── config.py    # 配置管理
    │   ├── browser_engine.py  # 浏览器引擎
    │   └── ticket_grabber.py  # 抢票逻辑
    ├── gui/             # GUI界面
    │   └── main_window.py
    └── utils/           # 工具模块
        └── logger.py    # 日志系统
```

## 设计模式

项目采用了多种设计模式保证代码质量:

- **Singleton**: 配置管理、日志系统
- **Builder**: 配置构建器
- **Factory**: 浏览器引擎工厂
- **Facade**: 浏览器操作封装
- **Strategy**: 重试策略
- **Observer**: 状态变更通知
- **State**: 抢票状态机

## 注意事项

⚠️ **免责声明**:
- 本工具仅供学习交流使用
- 请遵守大麦网的用户协议
- 不要频繁操作以免被封号
- 使用本工具造成的任何后果自负

## 常见问题

### Q: 登录状态失效怎么办？
A: 删除 `config/cookies.json` 文件，重新登录。

### Q: 抢票速度太慢？
A: 可以将重试间隔调整为「极速」模式，但可能增加被限流风险。

### Q: 浏览器闪退？
A: 检查是否正确安装了 Playwright 浏览器: `playwright install chromium`

## 许可证

MIT License
