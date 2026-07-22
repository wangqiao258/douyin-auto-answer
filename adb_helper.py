"""
ADB操作和UI读取工具类
每一步都从uiautomator dump的XML动态读取坐标，不硬编码
"""
import subprocess
import re
import os
import time
import base64
from datetime import datetime


class ADBHelper:
    """ADB操作封装"""

    # 自动查找adb.exe路径：先看同目录，再看PATH
    _ADB_PATH = None

    @classmethod
    def _find_adb(cls):
        if cls._ADB_PATH:
            return cls._ADB_PATH
        # 先找脚本同目录下的adb.exe
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adb.exe")
        if os.path.exists(local):
            cls._ADB_PATH = local
            return local
        # 再找PATH里的adb
        cls._ADB_PATH = "adb"
        return "adb"

    def __init__(self):
        pass

    def run(self, *args, timeout=15):
        cmd = [self._find_adb()] + list(args)
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, errors='replace',
                                   timeout=timeout)
            return result.stdout
        except subprocess.TimeoutExpired:
            print(f"[ADB] 超时: {' '.join(cmd[:3])}...")
            return ""
        except FileNotFoundError:
            print("[ADB] 找不到adb.exe，请确认platform-tools目录在PATH中")
            return ""

    def tap(self, x, y):
        self.run("shell", "input", "tap", str(x), str(y))
        time.sleep(0.5)

    def type_text(self, text):
        """用input text输入文字（剪贴板粘贴的备用方案）"""
        # 空格需要转义为%s，特殊字符需处理
        safe = text.replace(" ", "%s").replace("&", "\\&")
        self.run("shell", "input", "text", safe)
        time.sleep(1)

    def type_by_keys(self, text):
        """用keyevent逐字输入（WebView环境更可靠）"""
        for char in text:
            if char.isdigit():
                code = 7 + int(char)  # keyevent 0=7, 1=8, ..., 9=16
                self.run("shell", "input", "keyevent", str(code))
            elif char == ' ':
                self.run("shell", "input", "keyevent", "62")
            time.sleep(0.05)
        time.sleep(0.5)

    def long_press(self, x, y, duration=1000):
        self.run("shell", "input", "swipe", str(x), str(y), str(x), str(y), str(duration))
        time.sleep(1)

    def paste(self):
        self.run("shell", "input", "keyevent", "279")
        time.sleep(0.5)

    VIVO_IME = "com.baidu.input_vivo/.ImeVivoService"
    ADB_IME = "com.android.adbkeyboard/.AdbIME"

    def get_active_ime(self):
        """返回当前输入法组件名，如 com.android.adbkeyboard/.AdbIME"""
        return self.run("shell", "settings", "get", "secure", "default_input_method").strip()

    def is_adbkeyboard_active(self):
        """ADBKeyboard是否为当前输入法（用于输入中文）"""
        return "adbkeyboard" in self.get_active_ime().lower()

    def switch_to_adbkeyboard(self):
        """切换到ADBKeyboard，返回之前的输入法（用于事后切回）"""
        prev = self.get_active_ime()
        if "adbkeyboard" not in prev.lower():
            self.run("shell", "ime", "enable", self.ADB_IME)
            self.run("shell", "ime", "set", self.ADB_IME)
            time.sleep(0.5)
        return prev

    def restore_ime(self, prev_ime):
        """切回之前的输入法（通常是VIVO百度输入法）"""
        if prev_ime and "adbkeyboard" not in prev_ime.lower():
            self.run("shell", "ime", "set", prev_ime)
            time.sleep(0.5)

    def input_text_unicode(self, text):
        """用ADBKeyboard向当前焦点输入框输入含中文的文字。
        需先安装并启用ADBKeyboard；用base64编码避免中文在shell里被转义。
        返回是否真的执行了输入（IME未启用时返回False）。"""
        if not self.is_adbkeyboard_active():
            return False
        b64 = base64.b64encode(text.encode('utf-8')).decode('ascii')
        self.run("shell", "am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64)
        time.sleep(1)
        return True

    def back(self):
        self.run("shell", "input", "keyevent", "4")
        time.sleep(1)

    def enter(self):
        self.run("shell", "input", "keyevent", "66")
        time.sleep(1)

    def screenshot(self, filename):
        # 保留在手机 /sdcard/Pictures/ 供上传选择器使用，同时拉一份到本地存档
        phone_path = f"/sdcard/Pictures/{filename}.png"
        local_path = f"screenshots/{filename}.png"
        os.makedirs("screenshots", exist_ok=True)
        self.run("shell", "mkdir", "-p", "/sdcard/Pictures")
        self.run("shell", "screencap", "-p", phone_path)
        self.run("pull", phone_path, local_path)
        # 不删除；触发媒体扫描让相册能看见这张新截图
        self.run("shell", "am", "broadcast", "-a",
                 "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                 "-d", f"file://{phone_path}")
        return local_path

    def dump_ui(self, filename="ui_current.xml"):
        phone_path = f"/sdcard/{filename}"
        # uiautomator dump在WebView页面可能很慢，给30秒
        self.run("shell", "uiautomator", "dump", phone_path, timeout=30)
        self.run("pull", phone_path, filename)
        self.run("shell", "rm", phone_path)
        return filename

    def open_app(self, package):
        # 用am start启动，比monkey更可靠
        self.run("shell", "am", "start", "-n", package + "/.MainActivity")
        time.sleep(3)

    def open_app_activity(self, package, activity):
        # 指定Activity启动
        self.run("shell", "am", "start", "-n", package + "/" + activity)
        time.sleep(3)

    def switch_to_recent_app(self):
        # 模拟最近任务键，切换到上一个APP
        self.run("shell", "input", "keyevent", "187")
        time.sleep(2)


class UIDataReader:
    """从uiautomator dump的XML读取UI元素"""

    def __init__(self, adb_helper):
        self.adb = adb_helper

    def dump_and_read(self, xml_file="ui_current.xml"):
        filepath = self.adb.dump_ui(xml_file)
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        return content

    def wait_for(self, keywords, timeout=10, xml_file="ui_wait.xml"):
        """轮询dump直到出现任一关键词，返回命中的关键词或None。
        比固定sleep快：页面1秒加载完就立刻继续，不用等满。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            content = self.dump_and_read(xml_file)
            all_items = self.find_all_text(content)
            for item in all_items:
                for kw in keywords:
                    if kw in item['text']:
                        return kw
            time.sleep(0.3)
        return None

    def find_all_text(self, content, include_empty=False):
        """从XML提取所有文本及其坐标"""
        pattern = r'<node[^>]*text="([^"]*)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"'
        matches = re.findall(pattern, content)
        results = []
        for text, x1, y1, x2, y2 in matches:
            if include_empty or text.strip():
                cx = (int(x1) + int(x2)) // 2
                cy = (int(y1) + int(y2)) // 2
                results.append({
                    'text': text,
                    'x': cx,
                    'y': cy,
                    'bounds': [int(x1), int(y1), int(x2), int(y2)]
                })
        return results

    def find_edittext(self, content, y_min=0, y_max=9999):
        """找EditText输入框，返回中心坐标"""
        pattern = r'<node[^>]*class="android\.widget\.EditText"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"'
        matches = re.findall(pattern, content)
        for x1, y1, x2, y2 in matches:
            cy = (int(y1) + int(y2)) // 2
            cx = (int(x1) + int(x2)) // 2
            if y_min <= cy <= y_max:
                return (cx, cy)
        return None

    def find_buttons(self, content, y_min=0, y_max=9999):
        """找所有Button/BuTextView类控件，返回(x, y, text)列表"""
        pattern = r'<node[^>]*class="android\.widget\.(?:Button|BuTextView)"[^>]*text="([^"]*)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"'
        matches = re.findall(pattern, content)
        results = []
        for text, x1, y1, x2, y2 in matches:
            cy = (int(y1) + int(y2)) // 2
            cx = (int(x1) + int(x2)) // 2
            if y_min <= cy <= y_max:
                results.append((cx, cy, text))
        return results

    def find_by_text(self, content, text, y_min=0, y_max=9999):
        """根据文字查找元素，返回(x, y, text)或None"""
        all_texts = self.find_all_text(content)
        for item in all_texts:
            if text in item['text'] and y_min <= item['y'] <= y_max:
                return (item['x'], item['y'], item['text'])
        return None

    def find_exact_text(self, content, text, y_min=0, y_max=9999):
        """精确匹配文字，返回(x, y, text)或None"""
        all_texts = self.find_all_text(content)
        for item in all_texts:
            if item['text'] == text and y_min <= item['y'] <= y_max:
                return (item['x'], item['y'], item['text'])
        return None

    def find_all_by_text(self, content, text):
        """查找所有匹配的元素"""
        all_texts = self.find_all_text(content)
        results = []
        for item in all_texts:
            if text in item['text']:
                results.append((item['x'], item['y'], item['text']))
        return results

    def find_phone_number(self, content):
        """从UI中查找电话号码"""
        all_texts = self.find_all_text(content)
        for item in all_texts:
            text = item['text']
            clean_text = text.replace(' ', '').replace('-', '')
            if re.match(r'^1\d{10}$', clean_text):
                return clean_text
            if re.match(r'^\d{3,4}\d{7,8}$', clean_text):
                return clean_text
        return None

    def find_first_result(self, content, y_min=400, y_max=700):
        """找搜索结果第一个（Y在指定范围内的第一个文字元素）"""
        all_texts = self.find_all_text(content)
        for item in all_texts:
            if y_min <= item['y'] <= y_max:
                return (item['x'], item['y'], item['text'])
        return None

    def find_best_shop_match(self, content, name, branch, y_min=300, y_max=1200):
        """找最佳匹配的店铺结果：优先同时包含店名+分店名"""
        all_texts = self.find_all_text(content)
        matches = []
        for item in all_texts:
            t = item['text']
            if y_min <= item['y'] <= y_max:
                score = 0
                if name in t:
                    score += 1
                if branch and branch in t:
                    score += 2
                if score > 0:
                    matches.append((score, item['x'], item['y'], t))
        if matches:
            matches.sort(key=lambda x: -x[0])  # 分数越高越靠前
            _, x, y, t = matches[0]
            return (x, y, t)
        return None
