# 抖音答题自动化助手

一个基于 ADB + UIAutomator 的 Android 自动化框架，自动完成抖音"小步拍店答题"任务。

## 工作流程

```
读取题目 → 复制店名 → 切换美团 → 搜索门店 → 验证地址 → 点击电话
    → 读取号码 → 截图 → 切回抖音 → 选择答案 → 提交 → 下一题
```

## 技术栈

- **ADB** — 控制 Android 设备（tap / input / screencap / uiautomator dump）
- **UIAutomator XML 解析** — 从 dump 的 XML 中提取 UI 元素坐标和文本
- **ADBKeyboard** — 通过 broadcast 注入中文输入（绕过 `input text` 不支持中文的限制）
- **状态机** — 9 步流程，每步独立、可重试、可回退
- **纯 Python 标准库** — 无需安装第三方依赖

## 核心设计

### 动态坐标读取（非硬编码）

```python
content = self.reader.dump_and_read("ui_current.xml")
phone_element = self.reader.find_by_text(content, "电话")
# 返回 (x, y, text) 或 None
```

每次操作前都重新 dump UI XML 并解析元素坐标，适配不同分辨率和页面布局变化。

### 智能等待（非固定 sleep）

```python
self.reader.wait_for(["营业", "公里", "评分"], timeout=8)
# 轮询 dump 直到关键词出现，页面加载完立即继续
```

替代 `time.sleep()`，页面 1 秒加载完就继续，不用等满超时。

### 门店地址验证

从题目地址中提取城市、区县、道路、地标等关键词，在美团详情页中进行多维度匹配：

```python
# 题目地址: "江苏省宿迁市泗阳县振兴路与人民路交汇处海欣哥伦布商业广场F1"
# 提取关键词: ['宿迁市', '泗阳县', '振兴路', '哥伦布广场']
# 匹配规则: 品牌 + 至少1个地址关键词 → 匹配成功
```

支持自治州地址（如"西双版纳傣族自治州" → "西双版纳"）。

### ADBKeyboard 中文输入

```
adb shell am broadcast -a ADB_INPUT_B64 --es msg <base64>
```

将中文文本 base64 编码后通过 broadcast 发送给 ADBKeyboard IME，绕过 `adb shell input text` 不支持 Unicode 的限制。

## 文件结构

```
douyin-auto-answer/
├── adb_helper.py           # ADB 操作封装 + UI XML 解析器
├── douyin_answer_bot.py    # 9 步自动化流程 + 批量循环
├── test_bot.py             # 交互式测试菜单（7 个选项）
└── requirements.txt
```

## 使用方法

### 前置条件

- Android 设备已开启 USB 调试，通过 ADB 连接
- 设备已安装 ADBKeyboard（用于中文输入）
- 抖音已打开到答题页面
- 美团已登录

### 运行

```bash
# 交互式测试
python test_bot.py

# 批量自动运行
python douyin_answer_bot.py
```

## 处理的难点

| 问题 | 方案 |
|---|---|
| `input text` 不支持中文 | ADBKeyboard broadcast + base64 编码 |
| WebView 页面 uiautomator 读不到内容 | 多次重试 + 点击唤醒 accessibility |
| "能"匹配到"不能" | `find_exact_text()` 精确匹配 |
| 同名不同店 | 地址关键词多维度匹配验证 |
| 固定 sleep 太慢 | `wait_for()` 轮询，加载完即继续 |
| 第 3 题按钮文字从"下一题"变"提交答案" | 同时匹配两种文字 |
| 提交后出现"继续答题" | 检测并点击 |
| 自治州地址无法提取城市 | 去掉民族名后缀（"西双版纳傣族" → "西双版纳"） |

## License

MIT
