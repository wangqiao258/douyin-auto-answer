"""
测试脚本
先测试单个步骤，确认每一步都能工作
"""
import os
import time
from adb_helper import ADBHelper, UIDataReader


def test_step1_read_question():
    """测试：读取抖音题目"""
    print("\n=== 测试步骤1：读取题目 ===")
    adb = ADBHelper()
    reader = UIDataReader(adb)

    print("请确保抖音在答题页面，按回车继续...")
    input()

    content = reader.dump_and_read("ui_test1.xml")
    all_texts = reader.find_all_text(content)

    print(f"找到{len(all_texts)}个文字元素")
    for item in all_texts:
        print(f"  Y={item['y']} text={item['text']}")

    # 找门店信息
    found_men_dian = False
    for item in all_texts:
        if '门店信息' in item['text']:
            found_men_dian = True
            continue
        if found_men_dian:
            print(f"\n门店名称: {item['text']}")
            print(f"位置: ({item['x']}, {item['y']})")
            break


def test_step2_copy():
    """测试：点击复制门店名称"""
    print("\n=== 测试步骤2：复制门店名称 ===")
    adb = ADBHelper()
    reader = UIDataReader(adb)

    content = reader.dump_and_read("ui_test2.xml")
    all_texts = reader.find_all_text(content)

    found_men_dian = False
    for item in all_texts:
        if '门店信息' in item['text']:
            found_men_dian = True
            continue
        if found_men_dian:
            print(f"点击复制: {item['text']} at ({item['x']}, {item['y']})")
            adb.tap(item['x'], item['y'])
            time.sleep(1)
            print("已点击，剪贴板应该有店铺名了")
            return True

    print("未找到门店名称")
    return False


def test_step4_search():
    """测试：在美团搜索"""
    print("\n=== 测试步骤4：在美团搜索 ===")
    adb = ADBHelper()
    reader = UIDataReader(adb)

    print("请切换到美团首页，按回车继续...")
    input()

    content = reader.dump_and_read("ui_meituan_home.xml")
    all_texts = reader.find_all_text(content)

    print("美团首页文字元素:")
    for item in all_texts:
        if item['y'] < 500:
            print(f"  Y={item['y']} text={item['text']}")

    # 找搜索框：优先找"搜索"文字，点击同Y的搜索框区域（不点按钮本身）
    search_y = None
    for item in all_texts:
        if item['text'] == '搜索' and item['y'] < 400:
            search_y = item['y']
            print(f"找到搜索按钮: Y={search_y}")
            break

    if search_y:
        # 点击搜索框中心（X=540，同Y坐标）
        print(f"点击搜索框: (540, {search_y})")
        adb.tap(540, search_y)
        time.sleep(2)
    else:
        # 备用：找Y在300-350之间的元素
        for item in all_texts:
            if 300 <= item['y'] <= 350 and item['text'] != '搜索':
                print(f"点击搜索框: ({item['x']}, {item['y']}) text={item['text']}")
                adb.tap(item['x'], item['y'])
                time.sleep(2)
                break

    # 粘贴
    print("粘贴...")
    adb.paste()
    time.sleep(1)

    # 找搜索按钮（排除左上角返回按钮，选Y>200的）
    content = reader.dump_and_read("ui_search_input.xml")
    search_results = reader.find_all_by_text(content, "搜索")
    print(f"找到{len(search_results)}个'搜索'按钮")
    for x, y, text in search_results:
        print(f"  ({x}, {y})")

    # 选Y>200的搜索按钮（右侧搜索按钮）
    for x, y, text in search_results:
        if y > 200:
            print(f"\n点击搜索按钮: ({x}, {y})")
            adb.tap(x, y)
            time.sleep(3)
            break


def test_step6_phone():
    """测试：读取电话号码"""
    print("\n=== 测试步骤6：读取电话号码 ===")
    adb = ADBHelper()
    reader = UIDataReader(adb)

    print("请在美团店铺详情页，点开电话，按回车继续...")
    input()

    content = reader.dump_and_read("ui_phone_test.xml")
    phone = reader.find_phone_number(content)

    if phone:
        print(f"找到电话号码: {phone}")
    else:
        print("未找到电话号码")
        print("所有文字:")
        for item in reader.find_all_text(content):
            print(f"  Y={item['y']} text={item['text']}")


if __name__ == "__main__":
    print("抖音答题自动化测试")
    print("=" * 50)
    print("1. 测试读取题目")
    print("2. 测试复制")
    print("3. 测试美团搜索")
    print("4. 测试读取电话")
    print("5. 测试完整流程（单题）")
    print("6. 测试切换回抖音")
    print("7. 批量运行（一直跑，Ctrl+C停止）")
    print("0. 退出")

    choice = input("\n选择测试项目: ")
    if choice == "1":
        test_step1_read_question()
    elif choice == "2":
        test_step2_copy()
    elif choice == "3":
        test_step4_search()
    elif choice == "4":
        test_step6_phone()
    elif choice == "5":
        from douyin_answer_bot import DouyinAnswerBot
        bot = DouyinAnswerBot()
        bot.log("测试单题流程")
        # 切换到ADBKeyboard输入中文，结束后切回
        prev_ime = bot.adb.switch_to_adbkeyboard()
        bot.log(f"已切换到ADBKeyboard（原: {prev_ime}）")
        try:
            bot.run_one_question()
        finally:
            bot.adb.restore_ime(prev_ime)
            bot.log(f"已切回原输入法: {prev_ime}")
        bot.print_stats()
    elif choice == "6":
        print("\n=== 测试步骤8：切换回抖音 ===")
        from douyin_answer_bot import DouyinAnswerBot
        bot = DouyinAnswerBot()
        print("请确保在美团页面，按回车...")
        input()
        task_id = bot.get_miniapp_task_id()
        if task_id:
            print(f"发现Task#{task_id}，执行切换...")
            bot.adb.run("shell", "am", "task", "focus", task_id)
            print("切换完成，检查手机")
        else:
            print("未找到抖音小程序Task")
    elif choice == "7":
        print("\n=== 批量运行 ===")
        from douyin_answer_bot import main
        main()
