"""
抖音答题自动化主脚本
使用adb_helper.py里的ADBHelper和UIDataReader
每一步都从XML动态读取坐标
"""
import os
import csv
import time
import re
from datetime import datetime
from adb_helper import ADBHelper, UIDataReader


# APP包名
DOUYIN_PACKAGE = "com.ss.android.ugc.aweme"
MEITUAN_PACKAGE = "com.sankuai.meituan"

# 结果文件
RESULT_FILE = "answer_results.csv"


class DouyinAnswerBot:

    def __init__(self):
        self.adb = ADBHelper()
        self.reader = UIDataReader(self.adb)
        self.stats = {'total': 0, 'success': 0, 'failed': 0, 'income': 0}

    def log(self, msg):
        ts = datetime.now().strftime('%H:%M:%S')
        print(f"[{ts}] {msg}")

    def wait(self, seconds, msg=""):
        if msg:
            self.log(f"等待{seconds}秒 {msg}...")
        time.sleep(seconds)

    # ============ 步骤1：读取抖音题目 ============
    def step1_read_question(self):
        self.log("=== 步骤1：读取题目 ===")

        for attempt in range(4):
            content = self.reader.dump_and_read("ui_question.xml")
            all_texts = self.reader.find_all_text(content)

            shop_name = None
            shop_address = None
            shop_name_pos = None
            shop_address_pos = None

            found_men_dian = False
            for item in all_texts:
                text = item['text']
                if '门店信息' in text or '门店名称' in text or '店铺信息' in text:
                    found_men_dian = True
                    continue
                if found_men_dian and shop_name is None and text.strip():
                    shop_name = text
                    shop_name_pos = (item['x'], item['y'])
                elif found_men_dian and shop_address is None and text.strip():
                    shop_address = text
                    shop_address_pos = (item['x'], item['y'])
                    break

            if shop_name:
                self.log(f"门店名称: {shop_name}")
                self.log(f"门店地址: {shop_address}")
                return {
                    'shop_name': shop_name,
                    'shop_address': shop_address,
                    'shop_name_pos': shop_name_pos,
                    'shop_address_pos': shop_address_pos,
                }

            if attempt < 3:
                self.log(f"第{attempt+1}次未找到门店信息，等3秒重试")
                self.log(f"页面文字({len(all_texts)}个): {[t['text'][:15] for t in all_texts[:10]]}")
                # 点一下WebView内容区域，唤醒accessibility
                self.adb.tap(540, 800)
                self.wait(3)

        self.log("4次重试后仍未找到门店名称")
        return None

    # ============ 步骤2：复制门店名称 ============
    def step2_copy_shop_name(self, question_info):
        self.log("=== 步骤2：复制门店名称 ===")
        pos = question_info['shop_name_pos']
        if pos:
            self.adb.tap(pos[0], pos[1])
            self.log(f"点击复制: {question_info['shop_name']}")
            self.wait(1, "让复制生效")
            return True
        return False

    # ============ 步骤3：切换到美团 ============
    def step3_switch_to_meituan(self):
        self.log("=== 步骤3：切换到美团 ===")
        self.adb.run("shell", "am", "start", "-n",
                     "com.sankuai.meituan/com.meituan.android.pt.homepage.activity.MainActivity")
        # 等美团首页出现"搜索"文字
        hit = self.reader.wait_for(["搜索"], timeout=8, xml_file="ui_meituan_home.xml")
        self.log(f"美团已打开" + (f"(匹配:{hit})" if hit else "(超时)"))
        return True

    # ============ 步骤4：在美团搜索 ============
    def step4_search_in_meituan(self, city, shop_name):
        self.log("=== 步骤4：在美团搜索 ===")
        content = self.reader.dump_and_read("ui_meituan_home.xml")

        # 找搜索框：优先找"搜索"文字，点击同Y的搜索框区域
        all_texts = self.reader.find_all_text(content)
        search_y = None
        for item in all_texts:
            if item['text'] == '搜索' and item['y'] < 400:
                search_y = item['y']
                break

        if search_y:
            self.adb.tap(540, search_y)
            self.log(f"点击搜索框: (540, {search_y})")
            # 等搜索输入页出现
            self.reader.wait_for(["搜索"], timeout=5, xml_file="ui_search_open.xml")
        else:
            # 备用：找Y在300-350之间的元素
            clicked = False
            for item in all_texts:
                if 300 <= item['y'] <= 350 and item['text'] != '搜索':
                    self.adb.tap(item['x'], item['y'])
                    self.log(f"点击搜索框: ({item['x']}, {item['y']})")
                    clicked = True
                    break
            if not clicked:
                self.log("未找到搜索框，使用默认坐标")
                self.adb.tap(539, 311)

        # 输入完整查询（市+店名）。adb的input text不支持中文，
        # 装了ADBKeyboard就直接输入完整中文查询；没装只能粘贴剪贴板里的店名（步骤2已复制）
        query = f"{city}{shop_name}" if city else shop_name
        if self.adb.input_text_unicode(query):
            self.log(f"ADBKeyboard输入: {query}")
        else:
            self.adb.paste()
            self.log(f"粘贴店名(未启用ADBKeyboard，无市前缀): {shop_name}")
        time.sleep(0.5)

        # 找搜索按钮（排除左上角返回按钮，选Y>200的）
        content = self.reader.dump_and_read("ui_search_input.xml")
        search_results = self.reader.find_all_by_text(content, "搜索")
        clicked = False
        for x, y, text in search_results:
            if y > 200:
                self.adb.tap(x, y)
                self.log(f"点击搜索按钮: ({x}, {y})")
                clicked = True
                break

        if not clicked:
            self.log("未找到搜索按钮，使用回车")
            self.adb.enter()

        # 等搜索结果出现：找评分、营业、距离等结果页文字
        self.reader.wait_for(["营业", "公里", "评分", "查看"], timeout=8, xml_file="ui_search_result.xml")
        return True

    # ============ 步骤5：点搜索结果，用地址验证 ============
    def _extract_city(self, address):
        """从地址提取城市名（跳过省份）"""
        addr = re.sub(r'^.+?(省|自治区|特别行政区)', '', address, count=1)
        # 先找 XX市
        m = re.search(r'(\S+?市)', addr)
        if m:
            return m.group(1)
        # 再找 XX自治州（如 西双版纳傣族自治州->西双版纳）
        m = re.search(r'自治州', addr)
        if m:
            prefix = addr[:m.start()]
            prefix = re.sub(r'(苗族|彝族|壮族|藏族|回族|满族|蒙古族|傣族|土家族|侗族)$', '', prefix)
            return prefix if prefix else ""
        return ""

    def _extract_district(self, address):
        """从地址提取区/县名（带后缀），如'龙岗区'/'泗阳县'"""
        addr = re.sub(r'^.+?(省|自治区|特别行政区)', '', address, count=1)
        # 找XX区 或 XX县（在市之后）
        m = re.search(r'市(.+?(?:区|县))', addr)
        if m:
            return m.group(1)
        # 没有市前缀的情况（自治州）
        m = re.search(r'((?:\S+?)(?:区|县))', addr)
        if m:
            return m.group(1)
        return ""

    def step5_find_store(self, shop_name, shop_address):
        """点击第一个搜索结果，用店名+地址校验是否正确店铺"""
        self.log("=== 步骤5：找店铺 ===")

        # 点第一个搜索结果（屏幕中间）
        self.adb.tap(540, 600)
        # 等详情页出现：找"电话"/"营业"/"地址"等详情页关键词
        self.reader.wait_for(["电话", "营业", "地址", "导航"], timeout=10, xml_file="ui_detail.xml")

        # 读详情页全部文字，dump可能超时返回空，重试一次
        detail = self.reader.dump_and_read("ui_detail.xml")
        all_items = self.reader.find_all_text(detail)
        if len(all_items) < 3:
            self.log(f"dump只读到{len(all_items)}个元素，可能超时，重试")
            self.wait(2)
            detail = self.reader.dump_and_read("ui_detail_retry.xml")
            all_items = self.reader.find_all_text(detail)
        detail_text = ' '.join([t['text'] for t in all_items])
        self.log(f"详情页读到{len(all_items)}个文字元素")

        # 分店名(括号内)、品牌名、地址短关键词，分别命中
        branch_keys, brand_keys = self._name_keys(shop_name)
        addr_keys = self._address_keys(shop_address)
        branch_hit = [k for k in branch_keys if k in detail_text]
        brand_hit = [k for k in brand_keys if k in detail_text]
        addr_hit = [k for k in addr_keys if k in detail_text]
        self.log(f"分店名:{branch_hit}/{branch_keys} 品牌:{brand_hit}/{brand_keys} 地址:{addr_hit}/{addr_keys}")

        # 匹配规则：
        # 1. 分店名命中=正确分店
        # 2. 有分店名但没命中=别的分店，不算
        # 3. 无分店名时：品牌命中+地址至少命中1个=正确单店
        # 4. 品牌命中但地址全不命中=同名不同址，不算
        # 5. 地址特定词(区/路)命中=正确店
        has_branch = bool(branch_keys)
        specific_addr = [k for k in addr_hit if not k.endswith('市')]
        if has_branch:
            ok = bool(branch_hit) or bool(specific_addr) or len(addr_hit) >= 2
        else:
            # 无分店名时，品牌命中需要地址也匹配
            ok = (bool(brand_hit) and len(addr_hit) >= 1) or bool(specific_addr) or len(addr_hit) >= 2
        if ok:
            self.log("店铺匹配成功")
            return True
        else:
            self.log("不匹配，选B不能")
            return False

    # 地址里这些字是行政层级边界，提取短词时遇到就停(州/道常出现在地名内，不列入)
    _BOUNDARY = set('省市县区旗路街镇乡村号段幢层')

    def _token_before(self, addr, suffix, minlen=2, maxlen=5):
        """取 suffix 紧前面的2-5个汉字(遇到边界字就停)，连suffix一起返回"""
        idx = addr.find(suffix)
        if idx < 0:
            return None
        i = idx - 1
        cnt = 0
        start = idx
        while i >= 0 and cnt < maxlen:
            ch = addr[i]
            if '\u4e00' <= ch <= '\u9fa5' and ch not in self._BOUNDARY:
                start = i
                i -= 1
                cnt += 1
            else:
                break
        return addr[start:idx + len(suffix)] if cnt >= minlen else None

    def _address_keys(self, address):
        """从地址提取短而独立的关键词：市、区/县、路/街、地标。各自独立不拼长串"""
        # 先去掉开头省/自治区，避免把'山西省'拼进'山西省太原市'
        addr = re.sub(r'^.+?(省|自治区|特别行政区)', '', address, count=1)
        keys = []
        for suf in ['市', '区', '县', '旗', '路', '街', '大道', '广场', '大厦', '中心', '城']:
            tok = self._token_before(addr, suf)
            if tok and tok not in keys:
                keys.append(tok)
                # 长token加个短版本：取前缀前3字+后缀，e.g."哥伦布商业广场"→"哥伦布广场"
                prefix = tok[:-len(suf)]
                if len(prefix) >= 4:
                    short = prefix[:3] + suf
                    if short not in keys:
                        keys.append(short)
        return keys[:6]

    def _name_keys(self, shop_name):
        """返回(分店名关键词, 品牌名关键词)。分店名取括号内、去掉'店'字"""
        branch_keys = []
        m = re.search(r'[(（]([^()（）]+)[)）]', shop_name)
        if m:
            branch = m.group(1).replace('分店', '').replace('店', '').strip()
            if branch:
                branch_keys.append(branch)
        brand_keys = []
        brand = re.sub(r'[(（].*$', '', shop_name).strip()
        if brand:
            brand_keys.append(brand)
        return branch_keys, brand_keys

    # ============ 步骤6：点击电话图标 ============
    def step6_click_phone_icon(self):
        self.log("=== 步骤6：点击电话图标 ===")
        content = self.reader.dump_and_read("ui_detail.xml")

        # 先找电话号码（可能直接显示）
        phone = self.reader.find_phone_number(content)
        if phone:
            self.log(f"直接找到电话: {phone}")
            return phone

        # 找"电话"或类似文字
        phone_element = (
            self.reader.find_by_text(content, "电话") or
            self.reader.find_by_text(content, "拨号") or
            self.reader.find_by_text(content, "呼叫") or
            self.reader.find_by_text(content, "致电")
        )
        if phone_element:
            x, y, text = phone_element
            self.adb.tap(x, y)
            self.log(f"点击电话图标: ({x}, {y}) {text}")
            # 等号码出现：找11位手机号或座机号格式
            # 轮询直到dump里能找到电话号码
            for _ in range(3):
                content = self.reader.dump_and_read("ui_phone_shown.xml")
                phone = self.reader.find_phone_number(content)
                if phone:
                    self.log(f"电话号码出现: {phone}")
                    return "CLICKED_ICON"
                time.sleep(0.5)
            self.log("点了电话图标但号码未出现")
            return "CLICKED_ICON"
        else:
            # 垫底：电话文字没抓到，试试底部操作栏常见位置
            self.log("未找到电话文字，试底部操作栏位置")
            self.adb.tap(200, 2250)
            self.wait(1)
            # 轮询等号码
            for _ in range(3):
                content = self.reader.dump_and_read("ui_phone_shown.xml")
                phone = self.reader.find_phone_number(content)
                if phone:
                    self.log(f"电话号码出现: {phone}")
                    return "CLICKED_ICON"
                time.sleep(0.5)
            self.log("底部操作栏也未出现号码，将选B不能")
            return "NO_PHONE"

    # ============ 步骤7：读取号码并截图 ============
    def step7_read_phone_and_screenshot(self):
        self.log("=== 步骤7：读取号码并截图 ===")
        content = self.reader.dump_and_read("ui_phone_shown.xml")

        phone = self.reader.find_phone_number(content)
        if not phone:
            self.log("未找到电话号码")
        else:
            self.log(f"电话号码: {phone}")

        # 截图
        screenshot_name = f"answer_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        screenshot_path = self.adb.screenshot(screenshot_name)
        self.log(f"截图保存: {screenshot_path}")

        return phone, screenshot_path

    # ============ 步骤8：切换回抖音 ============
    def step8_switch_to_douyin(self):
        self.log("=== 步骤8：切换回抖音 ===")
        # 用am task focus直接切换到抖音小程序的Task

        # 方法1：查dumpsys找到抖音小程序的Task ID
        task_id = self.get_miniapp_task_id()
        if task_id:
            self.adb.run("shell", "am", "task", "focus", str(task_id))
            self.log(f"切换到抖音小程序 Task#{task_id}")
            # 等小程序恢复：找"能"/"不能"/"门店"等答题页关键词
            self.reader.wait_for(["能", "门店", "下一题"], timeout=8, xml_file="ui_douyin_back.xml")
            return True

        # 方法2：备用 - 用已知Task ID（但可能变化）
        self.log("未找到抖音小程序Task，尝试常见Task ID")
        self.adb.run("shell", "am", "task", "focus", "20560")
        self.wait(2)
        return True

    def get_miniapp_task_id(self):
        """从dumpsys查找抖音小程序的Task ID"""
        output = self.adb.run("shell", "dumpsys", "activity", "activities")
        # 用MiniAppUIX标识匹配
        pattern = r'Task\{[^}]+\s+#(\d+)\s+[^}]*MiniAppUIX[^}]*\}'
        match = re.search(pattern, output)
        if match:
            tid = match.group(1)
            self.log(f"找到抖音小程序Task#{tid}")
            return tid
        self.log("未找到抖音小程序Task")
        return None

    # ============ 步骤9：提交答案（A能或B不能） ============
    def step9_submit_answer(self, phone, screenshot_path):
        self.log("=== 步骤9：提交答案 ===")
        content = self.reader.dump_and_read("ui_submit.xml")

        if phone and phone != "NO_PHONE":
            # ---------- 选A能 ----------
            a_option = self.reader.find_exact_text(content, "能", y_min=400, y_max=1500)
            if a_option:
                x, y, text = a_option
                self.adb.tap(x, y)
                self.log(f"点击'A能': ({x}, {y})")

            # 读新UI
            content = self.reader.dump_and_read("ui_after_a.xml")

            # ---------- 填电话号码 ----------
            # 这页是WebView：输入框不是EditText、也没有clickable属性，
            # 只能按标签相对位置点。输入框在"请填写..."和"请上传..."两个标签中间，横跨全宽
            label_input = self.reader.find_by_text(content, "请填写")
            label_upload = self.reader.find_by_text(content, "请上传")
            edit_pos = self.reader.find_edittext(content, y_min=1000, y_max=1600)
            if label_input and label_upload:
                input_x = 540
                input_y = (label_input[1] + label_upload[1]) // 2
                self.log(f"输入框定位(两标签中点): ({input_x}, {input_y})")
            elif edit_pos:
                input_x, input_y = edit_pos
                self.log(f"找到输入框控件: ({input_x}, {input_y})")
            elif label_input:
                input_x, input_y = 540, label_input[1] + 130
                self.log(f"输入框定位(标签下方): ({input_x}, {input_y})")
            else:
                input_x, input_y = None, None

            if input_x:
                self.adb.tap(input_x, input_y)
                self.wait(1)
                # 双击确保WebView输入框获得焦点
                self.adb.tap(input_x, input_y)
                self.wait(1)
                # 优先ADBKeyboard注入，不行再逐字keyevent
                if not self.adb.input_text_unicode(phone):
                    self.adb.type_by_keys(phone)
                self.log(f"输入号码: {phone}")
            else:
                self.log("未定位到输入框，跳过填号码")

            # ---------- 上传截图 ----------
            # 上传按钮文字是"上传或拍摄"(含"拍摄")。注意不能用"上传"——
            # 它会先匹配到标签"请上传佐证图片"导致点空
            upload_btn = (
                self.reader.find_by_text(content, "拍摄") or
                self.reader.find_by_text(content, "上传或拍摄") or
                self.reader.find_by_text(content, "添加图片") or
                self.reader.find_by_text(content, "添加")
            )
            if upload_btn and screenshot_path:
                bx, by, btext = upload_btn
                self.adb.tap(bx, by)
                self.log(f"点击上传按钮: ({bx}, {by}) {btext}")
                # 等选择器弹出：找"相册"/"拍照"/"图库"等
                self.reader.wait_for(["相册", "拍照", "图库", "从相册", "照片"],
                                     timeout=8, xml_file="ui_picker.xml")

                # 选择器：找"相册/照片"入口
                picker = self.reader.dump_and_read("ui_picker.xml")
                album = (
                    self.reader.find_by_text(picker, "相册") or
                    self.reader.find_by_text(picker, "从相册") or
                    self.reader.find_by_text(picker, "照片") or
                    self.reader.find_by_text(picker, "图库")
                )
                if album:
                    ax, ay, atext = album
                    self.adb.tap(ax, ay)
                    self.log(f"选择入口: {atext} ({ax},{ay})")
                    # 等相册列表出现
                    self.reader.wait_for(["完成", "确定", "最近", "所有"],
                                         timeout=8, xml_file="ui_picker2.xml")

                # 相册网格：截图是最新一张，优先按文件名找，找不到点左上角第一个缩略图
                picker2 = self.reader.dump_and_read("ui_picker2.xml")
                fname = screenshot_path.split("/")[-1].split("\\")[-1].replace(".png", "")
                file_item = self.reader.find_by_text(picker2, fname, y_min=200, y_max=2000)
                if file_item:
                    fx, fy, _ = file_item
                    self.adb.tap(fx, fy)
                    self.log(f"选择文件: {fname} ({fx},{fy})")
                else:
                    self.log("未找到文件名，点左上角第一个缩略图(最新照片)")
                    self.adb.tap(270, 500)
                self.wait(2)

                # 选完照片后重新dump，看进入裁切/确认页
                picker3 = self.reader.dump_and_read("ui_picker3.xml")
                done = (
                    self.reader.find_by_text(picker3, "完成") or
                    self.reader.find_by_text(picker3, "确定") or
                    self.reader.find_by_text(picker3, "下一步") or
                    self.reader.find_exact_text(picker3, "✓") or
                    self.reader.find_by_text(picker, "完成") or
                    self.reader.find_by_text(picker, "确定") or
                    self.reader.find_by_text(picker2, "完成") or
                    self.reader.find_by_text(picker2, "确定") or
                    self.reader.find_by_text(picker2, "下一步") or
                    self.reader.find_exact_text(picker2, "✓")
                )
                if done:
                    dx, dy, dtext = done
                    self.adb.tap(dx, dy)
                    self.log(f"点击完成: {dtext} ({dx},{dy})")
                else:
                    # 找不到完成按钮，试探右下角常见位置
                    self.log("找完成按钮，试探右下角")
                    self.adb.tap(950, 2200)
                    self.wait(1)
                    self.adb.tap(950, 2200)
                self.wait(2)

            elif not screenshot_path:
                self.log("无截图文件，跳过上传")
            else:
                self.log("未找到上传按钮，跳过上传")

            # ---------- 提交 ----------
            # 重新读UI（上传后页面可能变了）
            final_ui = self.reader.dump_and_read("ui_final.xml")
            submit_btn = (
                self.reader.find_by_text(final_ui, "提交") or
                self.reader.find_by_text(final_ui, "确认") or
                self.reader.find_by_text(content, "提交") or
                self.reader.find_by_text(content, "确认")
            )
            if submit_btn:
                x, y, text = submit_btn
                self.adb.tap(x, y)
                self.log(f"点击提交: ({x}, {y}) {text}")
                self.wait(3, "等待提交完成")

        else:  # ---- B不能 ----
            b_option = self.reader.find_by_text(content, "不能")
            if b_option:
                x, y, text = b_option
                self.adb.tap(x, y)
                self.log(f"点击'B不能': ({x}, {y})")
                self.wait(1)

            # 重新dump，找"下一题"或"提交答案"（第3题显示"提交答案"）
            after_b = self.reader.dump_and_read("ui_after_b.xml")
            next_btn = (
                self.reader.find_by_text(after_b, "下一题") or
                self.reader.find_by_text(after_b, "提交答案")
            )
            if next_btn:
                x, y, text = next_btn
                self.adb.tap(x, y)
                self.log(f"点击'{text}': ({x}, {y})")
                self.wait(2)
                if "提交答案" == text:
                    self._click_continue()

            return "B_SUBMITTED"

        return True

    # ============ 步骤10：下一题（只有选A时才需要） ============
    def step10_next_question(self):
        self.log("=== 步骤10：下一题 ===")
        content = self.reader.dump_and_read("ui_next.xml")

        next_btn = (
            self.reader.find_by_text(content, "下一题") or
            self.reader.find_by_text(content, "提交答案")
        )
        if next_btn:
            x, y, text = next_btn
            self.adb.tap(x, y)
            self.log(f"点击'{text}': ({x}, {y})")
            self.wait(2)
            if "提交答案" == text:
                self._click_continue()
            return True
        return False

    def _click_continue(self):
        """提交答案后出现"继续答题"，点它以开始下个任务"""
        self.reader.wait_for(["继续答题", "继续"], timeout=5, xml_file="ui_continue_wait.xml")
        cont = self.reader.dump_and_read("ui_continue.xml")
        btn = (
            self.reader.find_by_text(cont, "继续答题") or
            self.reader.find_by_text(cont, "继续")
        )
        if btn:
            x, y, text = btn
            self.adb.tap(x, y)
            self.log(f"点击'{text}': ({x}, {y})")
            self.wait(2)

    # ============ 运行一道题 ============
    def run_one_question(self):
        try:
            # 步骤1：读取题目
            q = self.step1_read_question()
            if not q:
                return False

            # 步骤2：复制门店名称
            self.step2_copy_shop_name(q)

            # 步骤3：切换到美团
            self.step3_switch_to_meituan()

            # 构建搜索词：优先"市+区+店名"，没有区就"市+店名"
            city = self._extract_city(q['shop_address'])
            district = self._extract_district(q['shop_address'])
            search_prefix = f"{city}{district}" if district else city
            self.log(f"搜索词: {search_prefix}{q['shop_name']}")

            # 步骤4：在美团搜索
            self.step4_search_in_meituan(search_prefix, q['shop_name'])

            # 步骤5：找店铺（地址验证）
            has_result = self.step5_find_store(q['shop_name'], q['shop_address'])

            phone = None
            screenshot = None

            if has_result:
                # 步骤6：点击电话图标
                phone = self.step6_click_phone_icon()

                if phone == "CLICKED_ICON":
                    # 已点电话图标，步骤7读号码+截图
                    phone, screenshot = self.step7_read_phone_and_screenshot()
                elif phone and phone != "NO_PHONE":
                    # 号码直接显示，步骤7截图
                    phone, screenshot = self.step7_read_phone_and_screenshot()
                else:
                    phone = None
            else:
                self.log("无搜索结果，选B不能")

            # 步骤8：切换回抖音
            self.step8_switch_to_douyin()

            # 步骤9：提交答案（A能或B不能）
            result = self.step9_submit_answer(phone, screenshot)

            # 步骤10：下一题（只有选A时才需要，选B已在步骤9里点下一题）
            if result != "B_SUBMITTED":
                self.step10_next_question()

            # 统计
            self.stats['total'] += 1
            if phone:
                self.stats['success'] += 1
                self.stats['income'] += 0.5
            else:
                self.stats['failed'] += 1

            self.save_result(q, phone, screenshot)
            return True

        except Exception as e:
            self.log(f"出错: {e}")
            self.stats['failed'] += 1
            return False

    def save_result(self, question, phone, screenshot):
        with open(RESULT_FILE, 'a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                question['shop_name'],
                question['shop_address'],
                phone or '未找到',
                screenshot or '',
                0.5 if phone else 0
            ])

    def print_stats(self):
        self.log("=== 统计 ===")
        self.log(f"总数: {self.stats['total']}")
        self.log(f"成功: {self.stats['success']}")
        self.log(f"失败: {self.stats['failed']}")
        self.log(f"收入: {self.stats['income']}元")


def main():
    bot = DouyinAnswerBot()
    bot.log("抖音答题自动化启动")
    bot.log("请确保手机已连接，抖音在答题页面，美团已登录")

    # 切换到ADBKeyboard以便输入中文
    prev_ime = bot.adb.switch_to_adbkeyboard()
    bot.log(f"已切换到ADBKeyboard（原输入法: {prev_ime}）")

    try:
        count = 0
        max_count = 100  # 最多跑100题

        while count < max_count:
            bot.log(f"\n--- 第{count+1}题 ---")
            ok = bot.run_one_question()
            if not ok:
                bot.log("可能没有题目了，退出")
                break
            count += 1
            bot.wait(0.03, "间隔")
            

        bot.print_stats()
    finally:
        # 切回原输入法（通常是VIVO百度输入法）
        bot.adb.restore_ime(prev_ime)
        bot.log(f"已切回原输入法: {prev_ime}")


if __name__ == "__main__":
    main()
