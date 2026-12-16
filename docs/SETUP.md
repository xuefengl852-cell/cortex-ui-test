# 环境安装与配置

本项目在 macOS + iPhone 真机验证。当前基线：Python 3.12、Appium 3.8.0、
XCUITest Driver 12.20.0、Allure 3.22.1、Xcode 26.3；Node.js 使用 24.x，npm 10 或更新版本。
Python 依赖通过 `uv.lock` 固定，安装时使用 `uv sync --frozen`。

## 真机调试隧道

国际版真机上如 Appium 报告 RemoteXPC 隧道缺失，同时 WDA 状态无法连通，
可在 Mac 终端运行 `bash scripts/start_global_ui_tunnel.sh`。脚本读取项目已有真机配置，
只对该国际版测试 iPhone 启动官方 Appium 隧道。系统提示时在终端输入本机管理员密码，
保持该窗口打开，测试完成后 Ctrl+C 停止。`--check` 只检查本地配置，不创建隧道、不提权。
隧道启动不等于 WDA 会话已通过，开始业务测试前仍需复验。

如果设备已部署签名匹配的预装 WDA，且已验证该启动方式可用，可设置
`IOS_USE_PREINSTALLED_WDA=true` 再执行国际版用例。默认不启用，不会由此选项自动重装 WDA
或 Loona。首次部署或更新 WDA 后应先运行启动冒烟；用例运行期间保持隧道终端开启。

有线连接不可用时，可在可信测试网络上用 Xcode 启动已签名的 WDA，从运行日志读取
`ServerURLHere` 地址，并设置 `IOS_WEB_DRIVER_AGENT_URL`。此模式要求真机 UDID、已安装应用的
Bundle ID 和 `IOS_NO_RESET=true`，同时关闭 `IOS_USE_PREINSTALLED_WDA`。
Appium 先连接 WDA，再启动并核对配置的应用。使用网络直连 WDA 时，丢包用例需要独立控制链路。

## 安装与初始化

先安装完整 Xcode、Node.js 和 uv，确认 `node`、`npm`、`uv` 在终端 PATH 中：

```bash
npm install -g appium@3.8.0 allure@3.22.1
appium driver install xcuitest@12.20.0
uv sync --frozen
source scripts/env.sh
scripts/check_env.sh
```

Appium 优先从 PATH 查找，并兼容原有 `~/.local/bin/appium`。环境脚本不绑定某个架构的 Node 安装路径。

## Xcode 与 WebDriverAgent

首次打开 Xcode 并完成许可、组件安装与初始化；也可手动执行项目入口：

```bash
scripts/initialize_xcode.command
scripts/finish_xcode_setup.sh
```

管理员密码与 Xcode 许可操作在本机交互完成。通过 USB 连接 iPhone，在手机上信任 Mac、
启用开发者模式，并在 Xcode 的 Settings → Accounts 添加可用 Apple 账号。

WebDriverAgent 是 XCUITest Driver 安装的外部依赖，Xcode 工程通常位于：

```text
$APPIUM_HOME/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj
```

`APPIUM_HOME` 默认为 `~/.appium`。本仓库管理测试代码、签名配置模板和初始化脚本，
不复制整个 `node_modules` 或 WDA 构建输出。Team ID、WDA Bundle ID 写入本机 `.env`；
p12、私钥、描述文件及 DerivedData 不提交。换 Mac 后需重新配置本机钥匙串签名身份。

## 设备与 App 配置

复制 `.env.example` 为 `.env` 并填写：

| 字段 | 用途 |
| --- | --- |
| `IOS_UDID` | iPhone 标识；留空时运行脚本选择可用模拟器 |
| `IOS_DEVICE_NAME`、`IOS_PLATFORM_VERSION` | 设备名和 iOS 版本 |
| `LOONA_VARIANT` | `global` 国际版，`cn` 国内版 |
| `IOS_BUNDLE_ID` | 显式覆盖包名；使用版本映射时保持为空 |
| `IOS_APP` | 安装包路径；真机已安装 App 时可留空 |
| `IOS_XCODE_ORG_ID` | WDA 签名 Team ID |
| `IOS_XCODE_SIGNING_ID` | 通常为 `Apple Development` |
| `IOS_UPDATED_WDA_BUNDLE_ID` | 当前团队可签名的 WDA Bundle ID |
| `IOS_ALLOW_PROVISIONING_DEVICE_REGISTRATION` | 按签名环境决定是否允许注册设备 |

国际版包名 `com.keyirobot.loona-dm`，国内版 `com.keyirobot.loona-dm-cn`。
显式 `IOS_BUNDLE_ID` 优先于 `LOONA_VARIANT`。现有业务用例带 `global_app` 标记，
切换包名不代表已经实现国内版完整用例。模拟器需要 Loona 对应的模拟器构建包。

## 国内外独立测试数据

国际版数据放在 `test_data/loona/global/`，国内版放在 `test_data/loona/cn/`。
公共 `auth.yaml` 与本机 `auth.local.yaml` 递归合并，本机值优先；本地文件不提交。

```bash
cp test_data/loona/global/auth.local.example.yaml test_data/loona/global/auth.local.yaml
cp test_data/loona/global/app_management.local.example.yaml test_data/loona/global/app_management.local.yaml
```

| 数据位置 | 内容 |
| --- | --- |
| `login` | 日常设置测试使用的已注册 Loona 邮箱。设置 `password_keychain_service` 时从 macOS 钥匙串读取密码，否则使用本地 `password` |
| `registration` | 可重复注册的专用邮箱和自动注销开关。用例生成临时密码，也可用 `password_keychain_service` 保存固定测试密码 |
| 顶层 `verification_email` | 注册邮箱 IMAP 地址、端口、过滤规则和钥匙串服务名 |
| `password_reset` | 长期保留且已注册的 Loona 邮箱、原密码钥匙串服务名 |
| `password_reset.verification_email` | 重置邮箱独立的 IMAP 配置 |
| `google` | 预留第三方测试配置，不表示已实现成功登录闭环 |
| `third_party_auth.local.yaml` | 独立的人工辅助 Apple／Google 登录：显式启用测试身份、已核验的 `expected_user_id`；运行时需 `--manual-auth`，不填写Apple密码或验证码 |
| `app_management.local.yaml` | 十四项服务的 `username` 和 `password_keychain_service`。ClickUp 需核验 `workspace`，Outlook 需区分 `account_type: work` 或 `personal`，Slack 需填写工作区地址和确认后的 `expected_account_label`。Zoom 用邮箱和独立 Zoom 密码时填写 `account_type: email` |

`verification_code` 是一次性验证码，使用 IMAP 时留空，不是邮箱授权码。

国际版 0.9.3 的通知用例需要先在 iPhone 允许 Loona 的系统通知，再用 `--account-settings-write`
运行。用例核验关闭指引和授权状态在重进及重启后保持。

真实应用绑定用例默认不启用，需逐项添加 `--authorize-service 'Microsoft To Do'` 等参数。
它会创建并清理本轮新绑定，不断开运行前已有连接。密码错误时停止重试并核对本地数据；
CAPTCHA、系统生物识别及管理员审批需要人工或组织配合，不使用脚本绕过。
Slack已走查的新浏览器邮箱确认码可按下节显式配置，通过正常IMAP收取，不绕过验证码验证。Google可单独暂缓。
Microsoft选账号时同时匹配测试邮箱和工作／个人账户类型，不选列表首项，也不依赖手机其他个人账号。
若多个Microsoft服务确认是同一个测试身份，应同步维护其凭据，不能把其他人的账号默认复用。
固定注册测试密码对应 Loona 账号。完整注册用例会生成临时密码，并在结束后注销 Loona 测试账号。
保持 `registration.cleanup.delete_account_after_test: true`，仅配置可注销的专用账号。

### 在本机保存测试凭据

凭据保存在 macOS 钥匙串，使用隐藏输入，不放入公开 YAML 或进程命令行参数：

```bash
scripts/store_imap_password.command "注册测试邮箱@qq.com" "loona-ui-test-qq-imap"
scripts/store_imap_password.command "重置测试邮箱@163.com" "loona-ui-test-163-imap"
```

更新 Loona 或第三方登录密码时，同样运行 `scripts/store_imap_password.command`，
使用对应配置里的账号和 `password_keychain_service`。项目文件只保存账号和引用；换 Mac 后需在新 Mac 的钥匙串中重新配置。
首次从工作簿导入的入口是 `.venv/bin/python -m scripts.import_agent_accounts`，它会写入本地账号配置和钥匙串引用。

163 邮箱使用 `imap.163.com:993`，并启用 `send_client_id: true`。
本轮实测有一封邮件在请求约197秒后才投递；163收码等待改为240秒，QQ仍为120秒。
认证会话的驱动空闲时间至少360秒以覆盖收码等待，但页面断言不因此延长或放宽。
验证码仍按300秒有效期验收；到期计时从验证页确认开始，不从邮件迟到后重新计满五分钟。
发送／重发之间严格区分邮件，日期下界仅容许2秒精度误差，避免30秒重发时误取上一请求迟到邮件。

### Slack 邮箱确认码

在本地`app_management.local.yaml`的`services.Slack.verification_email`中启用：
`enabled: true`，`address`必须与Slack的`username`完全一致，当前只接受
`imap.feishu.cn:993`及TLS，钥匙串服务名为`loona-ui-test-slack-feishu-imap`。
专用密码不是Slack密码，不写在YAML中；SMTP不用于收码，无需配置。

同一Slack配置下填写`expected_account_label`：取自人工确认的Loona“Slack 账户”面板用户名。
该界面没有展示邮箱，不能从登录邮箱前缀猜测用户名，也不能填写密码或工作区作为标识。
实际值只写Git忽略的本地文件；公共模板保持空值。缺少已确认标识时用例在连接前跳过，
工作流及清理方法也会阻止继续。身份断言只读取唯一账户面板标题至“配置其他账号”的范围，
要求唯一用户名精确匹配，背景同名文本不算通过；其余服务仍校验原有邮箱身份。
授权同意页还须核验精确配置的工作区域名、Loona Deskmate客户端标题及唯一允许按钮。
账户面板不展示Slack成员ID或工作区ID，因此不能将此UI断言等同于服务端身份协议校验。

在项目目录静默保存或覆盖专用密码，并验证IMAP只读登录：

```bash
.venv/bin/python -m scripts.configure_slack_mail --store-password
```

只验证已有钥匙串配置，不修改密码或读取邮件：

```bash
.venv/bin/python -m scripts.configure_slack_mail
```

真实流程在提交Slack密码前记录UIDVALIDITY与UIDNEXT，仅搜索本轮新到达的Slack邮件；
先核验发件域、收件人和日期，再使用`BODY.PEEK`获取匹配正文，不标记已读或删除邮件。
只接受唯一6位或3-3格式确认码，HTML样式及链接中的数字不作为验证码。
确认码页还须匹配指定工作区、测试邮箱及6个实际输入框；不会对CAPTCHA或未知挑战输入。
已打开的旧确认码页不会搜索历史邮件，需在邮箱可用后从新的登录请求开始。
邮箱认证失败、UID变化、超时或未知授权页均停止，不能算作绑定成功。

2026-11-05首次IMAP认证失败是历史记录；用户重录后只读认证、新码收取及权限回调已通过真机走查。
用户进一步确认面板用户名后已保存本地标识，并核验清理了走查新建绑定，十四项恢复初始状态。
正式完整闭环结果以[REGRESSION.md](REGRESSION.md)最新定向记录为准，单元测试不代替UI验收。

单独执行Slack完整绑定用例（仅操作本轮新建绑定，不采用运行前已有绑定）：

```bash
scripts/run_ios_tests.sh tests/settings/global_app/test_global_app_binding_round_trip.py \
  -k Slack --authorize-service Slack -v
```

注册邮箱和重置邮箱分别配置地址与钥匙串服务名。重置账号须先完成 Loona 注册并长期保留。

同一隐藏输入工具也可用于保存原 Loona 密码，此时输入原账号密码：

```bash
scripts/store_imap_password.command "重置测试邮箱@163.com" "loona-ui-test-reset-account"
```

服务名对应 `password_reset.original_password_keychain_service`。改密用例自动生成临时密码，
保存到 `<原密码服务名>-pending-reset`；恢复原密码且再次登录通过后删除临时条目。
如果进程中断，下次运行会先恢复原密码。

### 个人档案、头像和系统设置

个人档案和头像保存用例用 `registration` 配置中的专用邮箱创建临时账号，结束后注销并核验邮箱可再次注册。
头像用例需要两张可在测试 iPhone 相册当前网格内找到的专用测试图，按精确无障碍标签定位。
首次选择基准图，替换后重启，再恢复基准图并复核。头像像素只在内存中比较。

```bash
scripts/run_ios_tests.sh tests/settings/global_app/test_global_personal_profile_persistence.py --account-settings-write -v
scripts/run_ios_tests.sh tests/profile/global_app/test_global_avatar_persistence.py --account-settings-write \
  --avatar-fixture-photo '第一张测试图的无障碍标签' \
  --avatar-fixture-photo '第二张测试图的无障碍标签' -v
```

系统设置语言用例从简体中文切换到英文，重启核验后恢复简体中文。
通知权限闭环通过 iOS 设置切换 Loona 的授权，重启检查 App 状态，并恢复原授权。
中断时用钥匙串记录本次设备的原状态，下一次运行同一通知用例先恢复。
反馈取消用例使用合成文本。实际提交会发送诊断日志，执行该项时显式指定 `--submit-test-feedback`。

```bash
scripts/run_ios_tests.sh tests/settings/global_app/test_global_system_language_persistence.py -v
scripts/run_ios_tests.sh tests/profile/global_app/test_global_notification_round_trip.py -k ios_notification --account-settings-write -v
scripts/run_ios_tests.sh tests/settings/global_app/test_global_settings_modules_ui.py -k 'faq_articles or feedback_can_be_cancelled' -v
scripts/run_ios_tests.sh tests/settings/global_app/test_global_settings_modules_ui.py -k feedback_submission --submit-test-feedback -v
```

### 邮箱登录、注册和改密专项

私有账号仍写入 `test_data/loona/global/auth.local.yaml`，国内版独立存放在
`test_data/loona/cn/auth.local.yaml`。注册账号必须与长期登录、改密账号分离，且只能配置可注销的
专用测试账号。收码优先使用 IMAP，不在用例或报告中保存验证码、邮箱授权码和临时密码。

公开预期位于 `test_data/loona/global/email_auth.yaml`：

- 用户后续确认按当前App实际行为维护回归：密码8–16位、重发间隔30秒。
  8／12／16位注册及改密、300秒后旧码被拒并重发恢复、5次错密后正确凭据被拒、等待600秒后
  同一身份自然登录及注销恢复均已实跑通过；不只凭界面提示认定通过，也未量化TTL／锁定窗口的每一时点。
- 原先用户给出的6–18位／60秒保留在 `previous_user_rules`，不是被悄悄覆盖或当成已经符合。
  注册、改密的最短／典型／最长长度从同一规则文件推导；非法长度使用相邻的7／17位。
- 首次发码后5分钟内重发会收到相同的验证码。10分钟锁定仅用于邮箱登录连续输错密码5次。
  密码复杂度仍待确认。
- 固定提示优先读取 `messages_by_flow.<流程>`，未配置的键继承公共 `messages`。
  实测“确认密码为空”在注册页提示“请输入密码”，改密页提示“两次输入密码需一致”；
  专用预期显式为空时仍标记未验收，不擅自套用公共提示。

专项代码分工：

| 文件 | 职责 |
| --- | --- |
| `tests/auth/global_app/test_global_auth_ui.py` | 入口、协议、输入、登录和注册闭环及密码长度边界 |
| `tests/auth/global_app/test_global_email_auth_closure.py` | 必填、重复注册、错码恢复、重发、密码表单、真实验证码到期 |
| `tests/auth/global_app/test_global_password_reset_round_trip.py` | 改密后新密码可登录、旧密码失效、恢复后临时密码失效及同一用户 |
| `tests/auth/global_app/test_global_email_lockout_ui.py` | 只用新建临时账号验证四次错密仍可恢复、五次锁定及自然解锁 |
| `tests/fixtures/email_auth_fixtures.py` | 发码前游标、独占账号、负向密码提交恢复和失败停测 |
| `mobile_ui/workflows/email_registration.py` | 注册前登记清理义务、注销、核验原邮箱可重新注册 |
| `mobile_ui/workflows/password_reset.py` | 原密码恢复及中断续跑保护 |

发码和重发之前记录只读UID游标；匹配本轮新邮件的收发件人、时间及UIDVALIDITY，
再以 `BODY.PEEK` 读取匹配正文。不读取历史验证码、不删除邮件，也不标记已读。
邮箱缺少有效UIDNEXT时，只读搜索已有UID计算下一边界，不回退到任意历史邮件正文。

常规专项与长等待专项分开执行，单台手机必须串行：

```bash
# 常规邮箱专项，不触发Apple/Google，也不等待验证码到期
scripts/run_ios_tests.sh \
  tests/auth/global_app/test_global_auth_ui.py \
  tests/auth/global_app/test_global_password_reset_round_trip.py \
  tests/auth/global_app/test_global_email_auth_closure.py \
  -k 'not apple and not google and not real_code_expires' -v

# 真实验证码到期，两条各需等待五分钟；不能用随意错码代替过期码
scripts/run_ios_tests.sh tests/auth/global_app/test_global_email_auth_closure.py \
  -k real_code_expires -v

# 仅显式启用时创建并锁定临时账号，不锁长期登录/改密账号
scripts/run_ios_tests.sh tests/auth/global_app/test_global_email_lockout_ui.py \
  --auth-lockout -v -s
```

锁定专项正常等待服务端解锁，不改设备时钟，不重置密码绕过锁定；验证即时拒绝和等待600秒后恢复，
并不等于已连续测量整个600秒窗口的每一时点。默认不运行锁定专项。

新真机会话前通过CoreDevice只读检查当前 `passcodeRequired`；要求解锁或无法确认状态时停止
后续会话，不反复启动WDA。`unlockedSinceBoot` 只表示开机后曾解锁，不能证明当前已解锁。
此门禁只针对iPhone测试设备，模拟器不调用真机查询，不涉及Loona实体硬件或自动输入锁屏密码。
重发时长从提交发码返回后开始观察，不将输入邮箱、勾选协议的操作时间混入冷却间隔。

注册待清理记录保存在钥匙串 `loona-ui-test-registration-pending`，改密记录保存在
`<原密码服务名>-pending-reset`。恢复失败会保留记录并停止后续UI，不能手动删记录掩盖未恢复状态。
认证用例禁止自动截图和XML，失败堆栈不输出函数实参；Allure仍保留真实失败状态和脱敏定位信息。
运行结果和未验收项目以 [REGRESSION.md](REGRESSION.md) 最新记录为准，代码存在不等于真机已通过。

### Excel 账号导入

应用管理测试优先使用本地 YAML。如需导入工作簿，可在 `.env` 设置
`AGENT_TEST_ACCOUNTS_XLSX=/绝对路径/账号表.xlsx` 后执行：

```bash
uv run python -m scripts.import_agent_accounts
```

导入器不覆盖现有本地文件；重新导入前人工检查并备份旧数据。账号工作簿与本地 YAML 均不提交。

## 执行与报告

```bash
scripts/run_ios_tests.sh -m smoke
scripts/run_ios_tests.sh tests/auth/global_app -v
scripts/run_ios_tests.sh tests/auth/global_app/test_global_password_reset_round_trip.py -v
scripts/run_ios_tests.sh tests/profile/global_app -v
scripts/run_ios_tests.sh tests/settings/global_app -v
scripts/run_ios_tests.sh -v
scripts/allure_report.sh
```

解锁 iPhone 并保持亮屏；单台真机不要使用 xdist 并发执行 UI 用例。
建议临时开启勿扰／专注模式，避免通知横幅拦截返回区域的点击；测试不自动修改手机系统设置。
实体 Loona 的搜索、配对和在线信息测试已移除，不需要硬件 SN 或 Loona 蓝牙连接。
设备设置和自动唤醒说明只检查 App UI，不校验硬件版本、电量或端口，不启动快捷指令。
若前台已切到第三方 App，恢复动作停止，失败附件也不采集第三方应用的截图或 XML。
旧本地硬件 YAML 或环境变量可以自行归档，当前代码不再读取。
第三方人机验证或二次验证由账号持有人在手机上完成。

单元测试和用例收集无需手机：

```bash
uv run pytest tests/unit -q
uv run pytest --collect-only -q -o addopts=''
```

默认 pytest 会清理 `artifacts/allure-results`。保留多批结果时使用独立目录：

```bash
scripts/run_ios_tests.sh -v -o addopts='-ra --strict-markers' \
  --alluredir=artifacts/my-run/allure-results --junitxml=artifacts/my-run/results.xml
scripts/allure_report.sh --no-open artifacts/my-run/allure-results artifacts/my-run/report
```

Allure 右下角的「问题链路」按模块列出失败、异常和跳过，可按状态筛选。展开一条记录可看到设计路径、已记录的实际步骤、问题阶段及收尾核验，也可跳转至 Allure 原用例和附件。多个批次合并后，页面使用 Allure 当前展示的最新结果。历史报告可运行 `.venv/bin/python -m scripts.build_issue_chain_report <Allure目录>` 补建入口。

## PyCharm 与 Gitea

PyCharm 打开仓库根目录，选择其 `.venv/bin/python` 解释器，测试工作目录使用仓库根目录。
首次提交前配置作者，并在本机系统钥匙串或 PyCharm 完成公司 Gitea 认证：

```bash
git config user.name "你的提交姓名"
git config user.email "你的公司邮箱"
git remote -v
```

仓库地址：`https://gitea.keyi.lan/liuxuefeng/loona-deskmate-app-ui-test.git`。
公司内网 CA 按 IT 提供的可信证书配置，保持 TLS 校验开启，不将令牌放入 remote URL。
其他成员克隆后仍需配置自己的 `.env`、私有数据、钥匙串凭据及 Xcode 签名。
