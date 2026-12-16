# POM 分层使用指南

## 分层职责

| 层 | 目录 | 只负责什么 |
| --- | --- | --- |
| 配置层 | `mobile_ui/config/` | 加载 YAML、`.env` 和设备签名配置 |
| 驱动层 | `mobile_ui/core/` | Appium 服务和 iOS Driver 生命周期 |
| 流程层 | `mobile_ui/workflows/` | 跨页面注册清理、改密与原密码恢复 |
| 集成层 | `mobile_ui/integrations/` | IMAP 验证码和 macOS 钥匙串 |
| 定位器层 | `mobile_ui/locators/` | 保存页面元素，不编写操作逻辑 |
| 组件层 | `mobile_ui/components/` | 多页面复用的小组件，例如系统弹窗 |
| 页面层 | `mobile_ui/pages/` | 页面状态、页面操作和等待逻辑 |
| 数据层 | `test_data/` | 与环境无关的业务测试数据 |
| Fixture 层 | `tests/fixtures/` | 创建 Driver、Page Object、组件和数据 |
| 用例层 | `tests/` | 组合页面动作，只写场景和断言 |
| 报告层 | `tests/hooks/` | 失败截图、页面 XML 和 Allure 附件 |

## 新增页面的标准步骤

假设新增“反馈”页面：

1. 创建 `mobile_ui/locators/loona/feedback_locators.py`，保存所有元素。
2. 创建 `mobile_ui/pages/loona/feedback_page.py`，封装点击、输入和页面状态。
3. 在 `tests/fixtures/page_fixtures.py` 创建 `feedback_page` Fixture。
4. 在 `tests/` 下创建测试，只调用 `feedback_page` 的公开方法。

定位器示例：

```python
from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class FeedbackLocators:
    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "feedback_title")
    CANCEL_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == 'cancel_button'",
    )
```

页面对象示例：

```python
from mobile_ui.locators.loona.feedback_locators import FeedbackLocators
from mobile_ui.pages.base_page import BasePage


class FeedbackPage(BasePage):
    def title(self) -> str:
        """读取当前反馈页面的标题。"""

        return self.text_of(FeedbackLocators.TITLE)

    def cancel(self) -> None:
        """取消反馈并返回，不发送测试数据。"""

        self.tap(FeedbackLocators.CANCEL_BUTTON)
```

## BasePage 常用能力

2026-11-03重构的“产品使用引导”已独立分层，定位器、页面对象、25条UI用例、
数据和恢复夹具见 [新版引导说明](ONBOARDING.md)。旧系统设置四页交互引导已替换，
不要继续在`SystemSettingsPage`添加这部分业务。

所有业务页面都继承 `mobile_ui/pages/base_page.py`，通常无需直接调用 Driver：

| 场景 | 推荐方法 |
| --- | --- |
| 查找元素 | `find`、`find_visible`、`find_clickable`、`find_all` |
| 等待 | `wait_for_all`、`wait_until_gone`、`wait_until`、`wait_for_text` |
| 点击和输入 | `tap`、`tap_if_present`、`clear_text`、`enter_text` |
| 读取和判断 | `text_of`、`attribute_of`、`is_present`、`is_displayed` |
| 滑动和拖动 | `swipe_up`、`swipe_down`、`drag`、`scroll_until_visible`、`scroll_to_element` |
| 应用和上下文 | `activate_app`、`terminate_app`、`switch_to_webview` |
| 报告附件 | `attach_screenshot`、`attach_page_source` |

业务页面只组合这些基础方法，不应重复实现显式等待、点击或截图逻辑。每个公开函数都应保留
一条中文文档注释，说明该函数面向业务的用途。

## 定位器优先级

1. `ACCESSIBILITY_ID`：最稳定，建议开发在 App 中提供唯一标识。
2. `IOS_PREDICATE`：适合按 `name`、`label`、`value` 和状态组合查询。
3. `IOS_CLASS_CHAIN`：适合稳定的 iOS 层级关系。
4. `XPATH`：层级变化容易失效，只作为最后选择。

运行以下命令可将当前页面截图、XML 和元数据保存到 `artifacts/inspection/`：

```bash
source scripts/env.sh
.venv/bin/python -m scripts.inspect_page
```

在 XML 中找到稳定的 `name`、`label` 或 `value` 后，将定位器写入对应的
`mobile_ui/locators/<业务域>/` 文件，不要直接写在测试用例中。

当前国外版欢迎页的真实元素已保存在
`mobile_ui/locators/loona/home_locators.py`，对应的点击方法保存在
`mobile_ui/pages/loona/home_page.py`。由于 App 当前暴露的是中文本地化标签，后续如果开发
提供固定的 `accessibilityIdentifier`，应优先替换为与语言无关的标识。

国际版登录、注册和重置密码元素统一保存在
`mobile_ui/locators/loona/auth_locators.py`，对应页面对象分别是：

- `mobile_ui/pages/loona/email_login_page.py`
- `mobile_ui/pages/loona/registration_page.py`
- `mobile_ui/pages/loona/password_reset_page.py`

公开业务数据与本地敏感数据采用同版本目录合并，例如国际版会将 `global/auth.yaml` 和
`global/auth.local.yaml` 合并。不要把真实账号、密码或验证码写入公开 YAML。

## Fixture 与业务基线

`tests/conftest.py` 只注册插件，夹具按职责拆分：

| 文件 | 主要职责 |
| --- | --- |
| `appium_fixtures.py` | 配置、会话级 Appium 服务、每条用例独立 Driver |
| `page_fixtures.py` | 页面对象、认证欢迎页基线、系统组件 |
| `data_fixtures.py` | 国内外数据、账号、注册/重置独立收码器 |
| `auth_fixtures.py` | `registration_cleanup_guard` 清理本次新建账号 |
| `email_auth_fixtures.py` | 同一公共规则推导密码边界、请求前邮件游标、验证码上下文、负向改密恢复 |
| `profile_fixtures.py` | 登录和账号页基线，关闭相机/相册后恢复菜单 |
| `settings_fixtures.py` | 正式设置菜单的登录基线及页面恢复 |

实体 Loona 的搜索、配对、SN、版本、电量及在线用例和夹具已移除。
保留的 `DeviceSettingsPage` 仅负责设备设置和新版自动唤醒说明 UI，不操作实体设备。
新版个人档案从“填写个人信息”第一步检查字段和操作入口，返回时不保存资料。
单台 iPhone 串行运行，不把上一条用例成功作为下一条的前置条件。

跨页面操作放在 `workflows`，测试用例保留场景和断言。恢复动作使用 `finally` 或 Fixture teardown，
恢复失败必须显式失败。注册清理只用于可删除的专用账号；普通登录不触发永久注销。
`PasswordResetWorkflow` 改密前保存临时密码，恢复原密码并验证后才清理条目。

`EmailSessionWorkflow.identity()` 允许从已打开的账号详情页重复读取身份，不错误等待首页标记；
仍必须读取唯一真实用户ID。`login_outcome()` 的每轮轮询只读取一次页面快照，同时识别拒绝和
认证后页面，避免混入多个等待式元素查询而漏采短暂提示。未知态不视为锁定成功；详情页仍需
校验预期用户身份。锁定异常先记录固定标记／数量／布尔状态，再正常等待可能的锁定窗口后清理。

邮箱专项规则统一在 `test_data/loona/global/email_auth.yaml`，最短／典型／最长密码通过
`mobile_ui/data/email_auth_policy.py` 推导，不在两个测试文件分别硬编码。
每个 `auth` 会话显式重启被测App进程，但保持 `noReset`，不清除账号、缓存或系统权限。
注销后的邮箱复用以再次重启后进入新注册验证码页核验，同时检查删除状态持久保存。
若已注销但复用核验中断，钥匙串的 `deleted` 阶段只继续核验，不再次登录或重复注销。
这不替代注销后即时导航的独立验收，初轮即时跳转异常应保留在回归记录中。
真机会话前的锁屏准入只读检查iPhone，不自动解锁，也不连接实体Loona。

## 等待、滚动与敏感报告

- 成功条件检查目标页面及真实业务状态，不能只检查标题短暂消失或加载动画结束。
- iOS 系统授权“继续”提示可能延迟，通过 `SystemAlert` 等待并处理。
- 长列表固定卡片优先用 `scroll_to_element`，由 XCTest 计算方向和距离。
- 元素边界异常超出屏幕时用 `tap_visible_area`，避免中心点击落在错误位置。
- 敏感方法使用 `mobile_ui.core.reporting.private_step`；不要直接用自动收集全部实参的
  `@allure.step` 装饰密码、邮箱、验证码输入，也不要将敏感值放在标题和断言消息中。
- `sensitive` 标记禁用失败截图/XML，但不能替代输入参数脱敏；测试日志同样不能打印密码。
- 页面检查脚本仅用于本机诊断，截图/XML 可能包含账号信息，不上传 Git。

## 提交前检查

```bash
uv run ruff check mobile_ui tests scripts
uv run ruff format --check mobile_ui tests scripts
uv run pytest tests/unit -q
uv run pytest --collect-only -q -o addopts=''
git diff --check
git status --short
```

提交源码、公共数据、字段模板、依赖锁文件和说明文档；不提交私有数据、账号工作簿、
邮箱授权码、证书、WDA 构建输出或测试报告。
环境字段见 [SETUP.md](SETUP.md)，真实覆盖边界见 [REGRESSION.md](REGRESSION.md)。
