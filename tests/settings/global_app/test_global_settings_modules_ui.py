from __future__ import annotations

import re

import allure
import pytest

from mobile_ui.core.ui_prerequisites import DeviceConnectionRequired
from mobile_ui.locators.loona.app_management_locators import AppManagementLocators
from mobile_ui.locators.loona.system_settings_locators import SystemSettingsLocators
from mobile_ui.pages.loona import (
    AppManagementPage,
    DeviceSettingsPage,
    PersonalProfilePage,
    ScreenMirroringPage,
    SettingsMenuPage,
    SystemSettingsPage,
)

pytestmark = [
    pytest.mark.ios,
    pytest.mark.settings,
    pytest.mark.global_app,
    pytest.mark.requires_auth_data,
]


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("设置菜单")
@allure.title("设置页展示六个正式业务模块入口")
def test_global_settings_menu_ui(global_settings_menu_page: SettingsMenuPage) -> None:
    """验证五个原模块与新增产品使用引导入口齐全。"""

    assert global_settings_menu_page.is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("电脑同屏")
@allure.title("电脑同屏三页引导及二维码扫描入口可用")
@pytest.mark.skip(reason="电脑端联动按当前测试范围暂缓")
def test_global_screen_mirroring_ui(
    global_settings_menu_page: SettingsMenuPage,
    screen_mirroring_page: ScreenMirroringPage,
) -> None:
    """验证三页功能介绍可滑动浏览，且扫码页可安全打开和退出。"""

    global_settings_menu_page.open_screen_mirroring()
    screen_mirroring_page.wait_until_loaded().go_to_page(1)
    assert screen_mirroring_page.current_page() == 1
    assert screen_mirroring_page.is_page_content_visible(1)

    screen_mirroring_page.go_to_page(2)
    assert screen_mirroring_page.current_page() == 2
    assert screen_mirroring_page.is_page_content_visible(2)

    screen_mirroring_page.go_to_page(3)
    assert screen_mirroring_page.current_page() == 3
    assert screen_mirroring_page.is_page_content_visible(3)

    screen_mirroring_page.open_qr_scanner()
    assert screen_mirroring_page.is_qr_scanner_loaded()
    screen_mirroring_page.close_qr_scanner()
    screen_mirroring_page.go_back()
    assert global_settings_menu_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("应用管理")
@allure.title("应用管理的十四项正式服务各自展示连接入口")
def test_global_app_management_ui(
    global_settings_menu_page: SettingsMenuPage,
    app_management_page: AppManagementPage,
) -> None:
    """核验十四项正式服务及各自的连接按钮，兼容旧版页面上的独立文档卡片。"""

    global_settings_menu_page.open_app_management()
    app_management_page.wait_until_loaded()
    assert app_management_page.connection_snapshot() == dict.fromkeys(
        AppManagementLocators.SERVICE_NAMES, "连接"
    )
    for service in AppManagementLocators.SERVICE_NAMES:
        app_management_page.scroll_to_service(service)
        assert app_management_page.is_service_card_visible(service), (
            f"服务卡片或连接入口不可见：{service}"
        )
    app_management_page.go_back()
    assert global_settings_menu_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("个人档案")
@allure.title("个人档案按当前账号状态展示档案或创建入口")
def test_global_personal_profile_settings_ui(
    global_settings_menu_page: SettingsMenuPage,
    personal_profile_page: PersonalProfilePage,
) -> None:
    """兼容已建立档案与尚未建立档案，不触发主人信息重新绑定。"""

    global_settings_menu_page.open_personal_profile()
    personal_profile_page.wait_until_loaded()
    assert (
        personal_profile_page.has_profile_summary() or personal_profile_page.is_onboarding_visible()
    )
    personal_profile_page.go_back()
    assert global_settings_menu_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("个人档案")
@allure.title("未建立档案时展示新版个人信息表单并可返回")
def test_global_personal_profile_onboarding_entry_ui(
    global_settings_menu_page: SettingsMenuPage,
    personal_profile_page: PersonalProfilePage,
) -> None:
    """校验新版个人信息第一步全部输入和操作入口，返回时不保存或采集人脸。"""

    global_settings_menu_page.open_personal_profile()
    personal_profile_page.wait_until_loaded()
    if not personal_profile_page.is_onboarding_visible():
        pytest.skip("当前账号已有个人档案，创建引导仅适用于未建档账号")
    personal_profile_page.open_create_profile()
    assert personal_profile_page.is_personal_info_loaded()
    personal_profile_page.go_back()
    assert personal_profile_page.wait_until_loaded().is_onboarding_visible()
    assert not personal_profile_page.is_personal_info_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("设备设置")
@allure.title("设备设置和自动唤醒软件UI；App硬件前置不满足时明确受阻")
def test_global_device_settings_ui(
    global_settings_menu_page: SettingsMenuPage,
    device_settings_page: DeviceSettingsPage,
) -> None:
    """仅校验新版自动唤醒 UI 和返回链路，不读取硬件或修改 iOS 快捷指令。"""

    try:
        global_settings_menu_page.open_device_settings()
    except DeviceConnectionRequired:
        pytest.skip("当前App阻止未连接设备进入设置；硬件操作已排除，需软件测试入口")
    device_settings_page.wait_until_loaded()
    assert device_settings_page.is_loaded()

    device_settings_page.open_auto_wake()
    assert device_settings_page.is_auto_wake_loaded()
    device_settings_page.return_from_auto_wake()
    assert device_settings_page.is_loaded()
    assert not device_settings_page.is_auto_wake_loaded()
    device_settings_page.go_back()
    assert global_settings_menu_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("登录后设置")
@allure.story("系统设置")
@allure.title("系统设置六个当前标准入口加载完整，引导已迁出")
def test_global_system_settings_ui(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """验证0.9.3实测的六个正式入口；用户确认移除的AI助手控制不纳入范围。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded()
    assert system_settings_page.menu_item_count() == 6
    assert re.fullmatch(r"\d+\.\d+\.\d+", system_settings_page.current_app_version())
    system_settings_page.scroll_to_feedback()
    system_settings_page.go_back()
    assert global_settings_menu_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("语言选择弹层可打开并取消，保留原语言")
def test_global_system_language_picker_can_be_cancelled(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """验证语言列表及取消操作，避免更改测试手机语言。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_language_picker()
    assert system_settings_page.is_language_picker_loaded()
    system_settings_page.cancel_language_picker()
    assert system_settings_page.is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("常见问题分类可打开")
def test_global_system_faq_categories_ui(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """验证 FAQ 中账号登录与硬件设备两个核心分类。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_faq()
    assert system_settings_page.is_faq_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("七个当前范围内的常见问题分类均有内容")
def test_global_system_faq_category_content_ui(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """逐个核验非电脑/非版本更新的 FAQ 分类展示对应问题。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_faq()
    for category in SystemSettingsLocators.FAQ_CATEGORY_FIRST_QUESTION:
        system_settings_page.open_faq_category(category)
        assert system_settings_page.is_faq_category_content_loaded(category)


@pytest.mark.parametrize(
    "category",
    tuple(SystemSettingsLocators.FAQ_CATEGORY_FIRST_QUESTION),
    ids=("pairing", "account", "support", "device", "voice", "privacy", "authorization"),
)
@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("常见问题分类的每篇文章可查看正文并返回")
def test_global_system_faq_articles(
    category: str,
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """逐条验证当前分类的标题和正文，返回后确认仍在同一分类。"""

    global_settings_menu_page.open_system_settings()
    page = system_settings_page
    page.wait_until_loaded().open_faq()
    page.open_faq_category(category)
    verified = set()
    for _ in range(100):
        questions = page.wait_until(lambda _: page.visible_faq_questions(category))
        title = next((question for question in questions if question not in verified), None)
        if title:
            page.open_faq_question(title)
            assert page.faq_article_has_body(title)
            verified.add(title)
            page.go_back()
            continue
        page.swipe("up")
        if page.wait_until(lambda _: page.visible_faq_questions(category)) == questions:
            break
    else:
        pytest.fail("FAQ 列表未到达末尾")
    assert verified, "没有找到可验证的常见问题正文"
    allure.attach(str(len(verified)), name="已核验文章数")
    page.go_back()
    assert page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("账号注销常见问题可进入正文并安全返回")
def test_global_system_account_faq_article_ui(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """验证账号与登录分类中的注销数据说明，不触发实际注销。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_faq()
    system_settings_page.open_account_faq()
    system_settings_page.open_account_deactivation_article()
    assert system_settings_page.is_account_deactivation_article_loaded()
    system_settings_page.go_back()
    assert system_settings_page.is_displayed(
        SystemSettingsLocators.FAQ_ACCOUNT_DEACTIVATION_QUESTION
    )


@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("问题反馈表单可打开并取消，不发送数据")
def test_global_system_feedback_can_be_cancelled(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """填写合成草稿后取消，重新打开时确认表单恢复为空。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_feedback()
    assert system_settings_page.is_feedback_loaded()
    assert system_settings_page.feedback_text() == ""
    system_settings_page.fill_feedback("Loona UI cancel test")
    system_settings_page.cancel_feedback()
    assert system_settings_page.is_loaded()
    system_settings_page.open_feedback()
    assert system_settings_page.feedback_text() == ""
    system_settings_page.cancel_feedback()
    assert system_settings_page.is_loaded()


@pytest.mark.usefixtures("test_feedback_submission_enabled")
@pytest.mark.sensitive
@allure.title("提交测试反馈，看到成功提示并返回系统设置")
def test_global_system_feedback_submission(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """使用合成内容提交一次，并核验当前 App 的明确成功回执。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_feedback()
    system_settings_page.fill_feedback("Loona UI automation test - please ignore.")
    system_settings_page.submit_feedback()
    assert system_settings_page.wait_until_loaded().is_loaded()


@pytest.mark.parametrize("document_kind", ("terms", "privacy"))
@allure.epic("Loona iOS 国际版")
@allure.feature("系统设置")
@allure.title("用户协议和隐私政策可进入独立页面")
def test_global_system_legal_document_ui(
    document_kind: str,
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
) -> None:
    """验证两个法律文档入口均可打开，并能返回系统设置。"""

    global_settings_menu_page.open_system_settings()
    system_settings_page.wait_until_loaded().open_legal_document(document_kind)
    assert system_settings_page.is_legal_document_loaded(document_kind)
    system_settings_page.go_back()
    assert system_settings_page.wait_until_loaded().is_loaded()
