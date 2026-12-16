# Loona Deskmate iOS UI 自动化

基于 Python 3.12、pytest、Appium 3 / XCUITest 和 Allure 3，按 POM 分层维护。
当前业务用例针对 Loona 国际版，包含真机运行、独立测试数据、邮箱自动收码和用例结束后的状态恢复。

- [环境安装、真机签名与数据配置](docs/SETUP.md)
- [POM、定位器、夹具与开发规范](docs/POM_GUIDE.md)
- [回归结果与尚未覆盖的分支](docs/REGRESSION.md)
- [重构后产品使用引导用例与测试数据](docs/ONBOARDING.md)
- [第三方登录与应用授权实施矩阵](docs/THIRD_PARTY_AUTH.md)
- [应用管理启停、双态持久化及基线恢复](docs/APP_TOGGLE.md)
- [Teams绑定、启停、断开重连与临时账号清理](docs/TEAMS_UI.md)
- [无人值守绑定回归与待接入的后端接口](docs/UNATTENDED_BINDINGS.md)
- [邮箱认证异常恢复、时间边界与验收限制](docs/EMAIL_AUTH_COVERAGE.md)
- [UI尚未闭环的场景、实际阻塞及所需条件](docs/UI_CLOSURE_BLOCKERS.yaml)

Teams专项（2026-11-25）：已补独立注册基线、双态启停、断开重连、重连后重进及重启、先恢复绑定再注销账号。完整884单元通过；新模式真机尚未执行，当前被iOS的WDA信任校验拒绝。报告：`artifacts/teams-closure-20261125-pz4o7ybt/index.html`。

2026-11-25目录修复后复验：已实际核对目录加载，并完成To Do旧绑定独立恢复，同机、同用户、全14项状态及实际重启保持均通过。
正式续跑首批在设置入口前置超时；该入口已改为点击经过命中检查的原生元素，单次真机导航及完整871条单元检查通过。
之后两批均在邮箱登录前置明确提示“请求失败，请重试”，未开始启停，后7项未执行；原始失败保留。
当前14项绑定恢复记录为restored，但当前登录基线未建立，不能将两者视为完整App状态已恢复。
累计最新有效业务结果仍为5通过、8异常、1授权受阻，本轮无新增启停通过。Slack继续暂缓。
报告、Allure及21张已审查截图：`artifacts/app-toggle-recheck-20261125-e2d4mx2x/index.html`。当前需要先恢复测试包的邮箱登录请求；具体网络、服务端或客户端根因尚未确定。

以下为此前时点快照。

2026-11-25续验：WDA成功准入，手机保持Loona前台。首轮独立登录等待超时，随后一次受控提交成功并核对原专用用户；
应用管理目录显示“请求超时，请重试！”，一次重试后仍未加载。之后实际重启App回到欢迎页，登录态保持未通过，底层原因未确认。
当前To Do恢复记录仍armed；本轮未开始新启停业务，也没有新增通过。累计最新有效业务结果仍为5通过、8异常、1授权受阻，业务样本来自11月24日。
报告及20张已审查截图：`artifacts/app-toggle-recheck-20261125-f3nv6ww8/index.html`。完整870条单元检查是11月24日结果，今日沿用原代码，单元和真机分别统计。
需要先让App目录正常加载并核对重启登录态，才能从原恢复记录续跑；Slack仍按用户要求暂缓。

以下为此前时点记录。

2026-11-24应用管理启停专项：最新有效结果仍为5项闭环通过、8项异常、1项授权受阻，尚未完成全量验收。
通过：ClickUp、Outlook Mail、Outlook Calendar、Outlook People、其他邮箱。
用户确认Safari根登录页可达后，Loona内Gmail授权弹层仍空白加载；Gmail原恢复义务随后独立解除。
Microsoft To Do已完成真实授权回调和预期账号核验，重进应用目录超时，尚未开始启停；当前该项恢复记录仍armed，不能声称全量基线已恢复。
原签名团队和证书未变，隔离重建及描述文件续期后的WDA已准入；最新独立恢复因手机前台切为飞书停止，未点击或采集飞书内容。
目录恢复增加唯一“立即重试”按钮的一次有界重试，并等待真实卡片加载；业务失败不会因此隐藏。
Slack按用户要求暂缓，待更新邮箱客户端专用密码；Notion权限页后半及Zoom跳转仍待真机续验。
870条单元检查通过，独立于UI结果。含Allure、18张已审查截图和逐项卡点的报告：`artifacts/app-toggle-recheck-20261124-1l5sdti4/index.html`。
执行与恢复说明见 [APP_TOGGLE.md](docs/APP_TOGGLE.md)。以下为历史记录。

2026-11-23邮箱网络专项：12条分批真机闭环通过（6条物理断网＋6条明确超时）。
注册／改密 × 邮箱／验证码／密码阶段均按真实反馈和自然收尾验收；注册自动注销及邮箱复用，改密恢复原密码并核对同一用户。
严格USB控制及系统双向100%丢包已实测，一键入口复用原可信WDA，不需要管理员隧道命令。
独立单元787条通过；原始失败、独立账号恢复、各批源码和SHA-256保留，未以独立清理代替网络用例通过。
最终报告：`artifacts/email-network-20261123-50xq4uri/index.html`；真机Allure：`artifacts/email-network-20261123-50xq4uri/report-final/index.html`。
重复执行：`scripts/run_email_network_tests.sh`。本结论仅适用于这12条网络UI，不代表其他专项完成。

以下注册专项及阶段记录为历史快照；网络当前结果以上述报告为准。

2026-11-23邮箱注册专项已完成真机验收：最新四例正式批次全部通过，另有原候选密码续接与清理1条独立通过。
覆盖8／12／16位密码注册、实际退出重登同一用户、重启保持，以及首次注册自动登录后直接重启；
每次均自然执行自动注销、重启后同邮箱可再次注册及回欢迎页。未遗留注册恢复义务。
本轮666条单元通过，单元与真机分别统计；没有调用业务API。
报告：`artifacts/registration-retry-20261123-w3rou0uc/index.html`；正式Allure为`artifacts/registration-retry-20261123-w3rou0uc/report/index.html`。
历史超时、输入准备失败及WDA中断的原始记录保留，根因未独立证明，不以复跑通过宣称根因已修复。
此结论仅适用于注册专项，不代表全App或全部邮箱异常矩阵完成验收。

此前安装、信任、XCTest授权及11月20日断连等阶段完整保留在回归记录中；当前结果以上述专项报告为准。

## 快速开始

先按 [SETUP.md](docs/SETUP.md) 安装 Xcode、Node.js、Appium、Allure 和 uv，再执行：

```bash
git clone https://gitea.keyi.lan/liuxuefeng/loona-deskmate-app-ui-test.git
cd loona-deskmate-app-ui-test
uv sync --frozen
cp .env.example .env
cp test_data/loona/global/auth.local.example.yaml test_data/loona/global/auth.local.yaml
```

在 `.env` 填写本机 iPhone 及签名，在本地 YAML 填写测试账号。真实密码、邮箱授权码、
证书及本地配置不随仓库提交，其他开发者需要配置自己的环境。

```bash
source scripts/env.sh
scripts/check_env.sh
scripts/run_ios_tests.sh -m smoke
scripts/run_ios_tests.sh -v
scripts/allure_report.sh
```

同一台 iPhone 的 UI 用例串行执行。运行前解锁手机并保持亮屏。
实体 Loona 的搜索、配对、在线状态、SN、版本和电量测试已移除，不再要求连接 Loona。
若当前App阻止未连接设备进入软件设置，用例明确记录前置受阻，不自动恢复硬件连接测试。
旧“AI助手控制”入口已确认移除，系统设置按当前六项入口维护。

## 项目结构

```text
config/                         环境默认值
mobile_ui/config/               YAML、.env 与版本配置加载
mobile_ui/core/                 Appium、Driver 工厂及报告脱敏
mobile_ui/locators/             按页面保存元素定位器
mobile_ui/components/           系统弹窗等复用组件
mobile_ui/pages/base_page.py    查找、等待、点击、输入与滚动基类
mobile_ui/pages/loona/          Loona 页面对象
mobile_ui/pages/system/         iOS 系统页面对象
mobile_ui/workflows/            跨页面业务流程与清理、恢复守卫
mobile_ui/integrations/         IMAP 验证码和 macOS 钥匙串
mobile_ui/data/                 数据合并、账号表读取
test_data/loona/global/         国际版数据及本地字段模板
test_data/loona/cn/             国内版独立数据及模板
tests/fixtures/                 驱动、页面、账号及数据夹具
tests/auth/global_app/          认证测试
tests/profile/global_app/       账号信息与头像测试
tests/settings/global_app/      设置页面及服务授权入口 UI 测试
tests/onboarding/global_app/    新版产品使用引导、全部示例卡片及状态恢复
tests/smoke/                    App 启动冒烟
tests/unit/                     数据、验证码、恢复及脱敏单测
tests/hooks/                    失败附件采集
scripts/                        环境检查、运行、报告及页面检查工具
docs/                           环境、开发及回归说明
artifacts/                      本机日志、截图与报告，Git 忽略
```

## 常用命令

```bash
# 无需手机的检查
uv run ruff check mobile_ui tests scripts
uv run ruff format --check mobile_ui tests scripts
uv run pytest tests/unit -q
uv run pytest --collect-only -q -o addopts=''

# 指定业务模块
scripts/run_ios_tests.sh tests/auth/global_app -v
scripts/run_ios_tests.sh tests/profile/global_app -v
scripts/run_ios_tests.sh tests/settings/global_app -v
scripts/run_ios_tests.sh tests/onboarding -v

# 保存页面 XML 和截图，用于补充定位器
uv run python -m scripts.inspect_page
```

pytest 负责启动 Appium，并复用已运行的本地服务。未配置 UDID 时，运行脚本选择可用 iPhone
Simulator；模拟器执行业务用例还需要 Loona 的模拟器构建包。

## 状态恢复与凭据

- 认证用例前后返回欢迎页；完整注册用例会注销本次创建的专用 Loona 账号。
- 个人信息及设置用例结束后关闭相机、相册或授权网页，回到设置菜单并保留登录态。
- 改密用例先保存随机临时密码，完成登录验证后恢复原密码；恢复失败时保留钥匙串条目供重试。
- 注册邮箱和长期保留的重置邮箱独立管理，重置账号不参与注册用例的自动注销。
- 含敏感输入的报告步骤使用 `private_step`，不自动传递密码或验证码参数。

`.env`、`*.local.yaml`、账号 Excel、证书、安装包、Xcode 构建输出与报告由 `.gitignore` 排除。
WebDriverAgent 是 Appium 安装依赖；Xcode 签名与初始化说明见 [SETUP.md](docs/SETUP.md#xcode-与-webdriveragent)。

## 最近验证基线

2026-11-11 邮箱规则更新。首次发码后5分钟内重发复用同一码，邮箱登录连续输错密码5次后锁定10分钟。
注册、改密保留普通错码拒绝和恢复。更新后的两条重发用例待真机复验，见[邮箱覆盖矩阵](docs/EMAIL_AUTH_COVERAGE.md)。

2026-11-10 全量闭环续建：补充未注册账号的明确拒绝识别与停测保护，430条单元通过；
当前174条UI设计不等于已通过。手机解锁、已配对且开发者模式开启，但WDA准入失败：
Xcode退出65，测试runner在建立连接前退出74，日志记录XCTest通道拒绝及IDE断连。
没有执行新的功能UI或修改任何账号／资料，旧改密恢复记录保留；须先恢复真机调试连接。
独立离线Allure：`artifacts/ui-closure-20261110-mf1iWa/unit-final-report/index.html`（430单元，不含UI）。
详见[本轮回归记录](docs/REGRESSION.md)。

2026-11-06 再次解锁复查：系统确认解锁，重置邮箱自动提交一次后45秒仍未跳转；
人工Next观察180秒内也未检测到验证码页，尚无用户手动点击反馈，不能推断人工点击失败。
未进入密码提交、未清除恢复记录、未启动新功能UI；观察驱动已关闭。
本轮安全恢复诊断目录：`artifacts/email-auth-recovery-20261106-ncHLL0/`，不计为新增UI通过。

2026-11-06 解锁后续跑：手机已确认解锁，但账号恢复卡在重置邮箱提交后无跳转。
已检查国际版、前台应用、邮箱、协议及键盘；原生点击和可见中心点击均未观察到明确反馈。
原密码恢复尚未确认，恢复记录仍保留，没有开始新的功能UI；等待手机上人工Next单次点击对照。
锁定边界已拆为独立前／后两条，当时共85条邮箱UI设计，412条单元通过。
本次单元报告：`artifacts/email-auth-continue-20261106-1xAutI/unit-report/index.html`。
下面是此前阶段的历史结果，详情以[回归记录](docs/REGRESSION.md)为准。

2026-11-06：补充39条邮箱异常／边界设计，合计84条邮箱UI设计，不代表全部实测通过。
412条单元通过；真机新增专项最新3通过、1异常，手机系统锁屏伴随WDA断连，原密码恢复尚未确认，
待恢复记录保留，后续UI已停止。解锁后必须先恢复账号再续跑。
重发前后新邮件码值相同，当时按旧预期跳过。网络故障环境和秒级服务端时间证据仍需补齐。
本轮UI报告：`artifacts/email-auth-gaps-20261106-7xNf0v/final-report/index.html`；
单元报告：同目录`unit-final-report/index.html`。完整矩阵与限制见[邮箱覆盖说明](docs/EMAIL_AUTH_COVERAGE.md)。
下方为此前历史基线，不代表本轮新设计已全绿。

2026-11-05 邮箱专项完成：45条UI最新结果通过，372条单元通过；只统计已确认规则，
不是全项目134条UI回归，也不是一次连续全绿。密码8／12／16位注册及改密、原密码恢复与旧密码失效、
真实验证码300秒到期及新码恢复、5次错密后正确凭据被拒、等待600秒后同一身份自然恢复均已完成。
临时Loona账号已注销并核验邮箱可复用，注册及改密恢复记录均为空。
当前按App实测8–16位／30秒维护回归，原6–18位／60秒保留在公共规则文件。
分批过程中修正改密提示差异、详情页身份判断和阻塞式结果轮询；163投递延迟及历史失败均保留，
间歇导航超时根因仍未证实，密码复杂度仍待确认。

报告根目录：`artifacts/email-auth-resume-20261105-XfAdFW/`。
`report/index.html` 仅含45条UI；`unit-latest-report/index.html` 单独包含372条单元；
`historical-final-report/index.html` 保留8个用例各自最近一次历史失败，不代表仍有8项未修复。
报告按时间选择最新结果，不择优挑通过，不改动原始结果。9,100个文本结果文件（含本轮临时凭据）
扫描无私密值匹配。具体范围、阶段及未验收规则见[REGRESSION.md](docs/REGRESSION.md)。
下方为此前锁屏中断及其他模块的历史基线。

2026-11-05 最新邮箱专项：按6–18位密码、300秒验证码、60秒重发、5次错密锁定600秒补齐
45条邮箱UI设计及账号恢复保护。334条最新单元通过；真机最新批次8通过、3异常、1中断跳过，
系统确认手机要求解锁后停止，注册／改密／到期／锁定完整闭环尚未实跑完成。
部分执行Allure：`artifacts/email-auth-20261105-BoOqHJ/report/index.html`，
342通过包含334单元，不能当成UI全绿。新增真机锁屏准入，避免后续连续启动失败；
当前界面8–16位提示、30秒倒计时与用户规则的差异仍待验收。
配置及专项命令见[SETUP.md](docs/SETUP.md#邮箱登录注册和改密专项)，各阶段结果见
[REGRESSION.md](docs/REGRESSION.md)。下方为此前阶段基线。

2026-11-05：为Slack单独接入飞书邮箱确认码，邮箱与Slack测试身份精确匹配，专用密码仅存本机钥匙串。
只读读取本轮游标之后的新Slack邮件，核验发件域、收件人、时间并在邮件头匹配后才取正文；不复用昨日确认码。
首次IMAP登录未通过；用户重新录入后只读认证已通过，已在真机走查获取本轮新码并进入权限页、授权回调和已连接卡片。
用户已确认Loona账户面板的Slack用户名；预期标识仅存本地私有数据，按唯一账户面板范围精确断言，不猜测邮箱前缀。
真机核验后已清理走查新建的Slack绑定，十四项恢复初始未连接状态。正式首轮因动态正文尚未加载而跳过，原结果保留；
已补有限等待，Slack完整绑定／重启／断开重连及最终恢复正式通过1条（327.73秒），夹具回到设置菜单。
271条最新单元通过，387条可收集（116UI＋271单元）。定向Allure共272通过＝1UI＋271单元：
`artifacts/slack-confirmed-20261105-6bNfeU/report/index.html`；首轮跳过报告与原始结果单独保留。
本轮未再次要求邮箱验证码，不能算作本轮自动填码覆盖；此前新码获取走查及尚待触发的填码分支见回归记录。
本机可运行`.venv/bin/python -m scripts.configure_slack_mail --store-password`静默录入并验证邮箱，
不需要在聊天中发送密码。详情见[SETUP.md](docs/SETUP.md#slack-邮箱确认码)。下面为此前阶段基线。

2026-11-04 最新：Teams、To Do、ClickUp及Outlook三项共六项真实绑定完整闭环已通过，覆盖预期邮箱、
取消账户管理、重进、重启、断开、重连及最终恢复。220条最新单元通过；当前可收集336条（116UI＋220单元）。
八项参数化绑定用例默认关闭，需通过 `--authorize-service` 逐项启用；不是八项全部绑定成功。
Slack指定工作区已在真机确认有效，单次密码登录后要求新浏览器邮箱确认码，等待用户在手机完成；
已补登录页面和定位器，但确认码后权限页及完整闭环尚未验证。Zoom凭据被拒绝；Google暂缓，其他邮箱缺配置。
九项非Google入口／取消全部通过；连续打开复验在Outlook People收尾时因Loona不在前台而中断，
四项有完整通过结果、一项含收尾异常，其余未在该批次执行。保留原异常，不当作全量通过。
首批四项的历史Allure仍在`artifacts/oauth-services-20261104-gk3_c748/report/index.html`，
206通过＝11条当时定向UI＋195单元；它不包含后续Outlook、Slack走查或最新单元结果。
本轮原始结果和各阶段范围见 [REGRESSION.md](docs/REGRESSION.md)，不代表全项目UI全部通过。
下面为此前阶段基线。

2026-11-04 最新：Apple人工辅助认证已完成3条定向真机验证（身份、重启保持、退出后再次登录同一账号及最终退出）；
155条单元通过，Allure共158通过，不代表全项目108条UI已全绿。
本机报告：`artifacts/apple-confirmed-20261104-45obbdqc/report-final/index.html`。
Gmail应用授权当前等待Google人机验证，尚未绑定；其他应用成功授权仍在实施。
当前可收集263条（108UI＋155单元）。下方为之前阶段记录。

2026-11-04 信任恢复后的续跑：WDA已恢复，当前Apple ID获得测试许可，手机停在Apple系统验证。
新增2条人工辅助真实登录闭环及用户ID／重启／重复登录断言，尚未真机验证；
当前104条UI、138条单元测试，本轮138条单元通过。人工辅助用例需要 `--manual-auth` 和已核验的预期ID。
不能将单元测试通过等同于真实第三方登录通过。下方为此前阶段的记录。

2026-11-04 第三方授权补充进行中：统一十三项 OAuth 服务及其他邮箱清单；
授权入口／取消用例扩展为26条（尚待真机验证）。当前可收集102条UI、111条单元测试；
本轮111条单元通过。WDA开发者证书未受信任阻塞真机启动，未输入第三方密码或改动绑定。
成功授权、身份、断开重连仍待完成；实施矩阵见 [THIRD_PARTY_AUTH.md](docs/THIRD_PARTY_AUTH.md)。
下方为此前已完成的验证记录，不是本轮新增UI的通过结果。

2026-11-03 当前范围已调整：Google Docs 合并后不再保留独立入口及账号要求，
应用管理按真机当前十四项服务逐一校验列表与连接按钮，原九项已有账号服务校验授权域名；
新增五项仅验证展示和连接按钮，不宣称已完成授权。注销取消、个人档案及自动唤醒按最新界面维护。
个人档案仅检查“填写个人信息”入口及字段并返回，不提交主人资料或采集人脸。
自动唤醒只检查说明页并通过返回退出，不启动 iOS 快捷指令。
设备设置仍保留页面 UI 测试，但不连接实体 Loona，不校验硬件读数。
本机旧私有硬件配置不再读取，历史报告不删除。

本次80条单元测试和14条定向UI的最新结果均通过（含修复重跑，非全量UI回归）。
合并报告：`artifacts/settings-update-20261103-iTlfb3/report/index.html`，范围和初轮记录见
[REGRESSION.md](docs/REGRESSION.md)。当时可收集85条UI、80条单元测试。

2026-11-03 已重新走查并重写产品使用引导：五个主页面、8张示例卡片，
25条新版引导和2条关联设置用例真机全部通过，43项单测通过。
覆盖与首次自动触发等限制见 [ONBOARDING.md](docs/ONBOARDING.md)；
本机报告为`artifacts/onboarding-20261103-z5hjzu/report/index.html`。
其他模块本轮未全量执行，下面的旧版结果仅作历史参考。

2026-10-29～30 全量执行及修复重跑后，73 条现有用例的最新结果为 **71 通过、2 跳过**，
其中包含 10 条单元测试；63 条 UI 用例中 61 通过、2 跳过，当时包含现已移除的实体硬件测试。
该结果包含重跑，不等同于所有业务分支均已覆盖。

本机报告位于 `artifacts/regression-20261030/report/index.html`，原始结果与报告不提交 Git。
详细结果和遗漏见 [REGRESSION.md](docs/REGRESSION.md)。
