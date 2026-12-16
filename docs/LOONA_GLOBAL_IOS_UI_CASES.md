# Loona Deskmate 国际版 iOS UI 自动化用例与链路

- **盘点日期** 2026-11-30
- **目标 App** Loona Deskmate 国际版 `com.keyirobot.loona-dm`
- **技术栈** pytest、Appium XCUITest、WebDriverAgent、Allure、POM

## 1. 宣讲摘要

自动化从 App 的正式入口操作，覆盖登录前认证、登录后账号与设置、应用授权与管理，以及产品使用引导。涉及账号和配置变更的用例，会在操作前记录身份与初始状态，在收尾复查恢复结果。

| 范围 | 收集条数 | 主要测试内容 |
| --- | ---: | --- |
| 认证 | 93 | 欢迎页、邮箱登录／注册／改密、验证码规则、锁定、异常恢复、Apple／Google 登录 |
| 账号、头像和通知 | 9 | 个人信息、取消注销、相册与相机头像、App 通知和 iOS 通知权限 |
| 设置与应用管理 | 87 | 设置菜单、系统设置、个人档案、自动唤醒、授权入口、绑定、启停和预置绑定 |
| 产品使用引导 | 26 | 五个主步骤、八张轮播卡片、返回和重进、前后台恢复 |
| 通用冒烟 | 2 | Loona 启动，以及目标配置为 iOS 设置时的系统 App 启动 |
| **合计** | **217** | **215 条国际版功能 UI 用例，2 条通用冒烟** |

条数按 `pytest --collect-only -m ios` 展开参数统计，包含条件执行、受阻和标记暂缓的用例。各次真机结果分别记录在 Allure 和验收记录中。应用管理 **14 项服务累计 10 项完成启停验收，4 项待验收**。

人工配合集中在设备准入、专用数据准备、第三方身份确认及少数专项的执行确认。详见[人工配合与环境准备](#4-人工配合与环境准备)。

当前宣讲范围是国际版功能 UI。电脑同屏二维码和电脑端联动、在线更新、实体设备搜索配对与状态、性能测试暂不纳入验收。电脑同屏引导与扫码入口有 1 条已标记跳过的代码。Google Docs 和旧 AI 助手控制已从独立业务范围移除。

## 2. 端到端测试链路

| 链路 | 操作路径 | 关键通过条件 |
| --- | --- | --- |
| 启动 | 启动目标 App → 等待就绪 | 目标 App 可打开，命中当前页面就绪条件 |
| 邮箱登录 | 欢迎页 → 邮箱登录 → 账号信息 → 重启 → 退出 → 同一账号重登 → 最终退出 | 核对同一用户 ID，重启保留会话，退出回欢迎页 |
| 邮箱注册 | 邮箱注册 → IMAP 本轮验证码 → 设置密码 → 自动登录 → 重登／重启 → 注销 → 复用原邮箱 | 8／12／16 位密码分别跑通，登录身份一致，临时账号确实注销，同邮箱可进入下一次注册 |
| 重置密码 | 忘记密码 → 收码 → 设新密码 → 登录并核对身份 → 恢复原密码 → 重登 | 新密码在改密后有效，恢复后原密码有效且临时密码被拒绝，账号身份一致 |
| 邮箱异常 | 注册或改密 → 在邮箱、验证码或密码阶段注入故障 → 恢复 → 继续并收尾 | 可见错误时停留在正确阶段，恢复后完成真实流程，注销临时账号或恢复原密码与网络 |
| 邮箱锁定 | 专用临时账号连续 5 次错密 → 用正确密码验证锁定 → 自然解锁 → 正确登录 → 注销 | 锁定时拒绝登录，解锁后同一用户可登录。精确到期前后由独立定时用例测量 |
| Apple／Google 登录 | 正式入口 → 提供商认证 → 回到 Loona → 用户详情 → 重启 → 退出重登 | 回调对应预期用户 ID，重启保持，重新登录仍为同一账号。系统身份验证可人工完成后接续核验 |
| 账号与头像 | 设置菜单 → 账号头像 → 个人信息 → 相机／相册 → 保存或取消 → 重启 | 取消注销保留账号，取消换图不提交，保存后头像和用户身份保持，测试头像或临时账号按夹具恢复 |
| 通知 | 账号信息 → 通知指引 → 回到账号页；iOS 设置 → 撤销／重新授予 → 重启 Loona | App 显示与 iOS 权限一致，恢复原权限和状态 |
| 个人档案 | 设置 → 个人档案 → 创建 → 填写必填或全部字段 → 保存 → 重启 → 取消更新 | 草稿返回不保留，保存后显示正确摘要，取消「仍要更新」保留现有资料 |
| 系统设置 | 设置 → 系统设置 → 语言／FAQ／协议／隐私／反馈 → 返回 | 入口完整，页面可打开并返回。语言改为英文后重启保持，再恢复简体中文。取消反馈后草稿清空 |
| 设备设置 | 设置 → 设备设置 → 自动唤醒说明 → 返回 | 核验软件入口、说明、视频容器和「开始设置」入口。设备连接前置拦截时记录受阻 |
| 应用授权入口 | 应用管理 → 选择服务 → 打开提供商授权页 → 取消 → 再打开并取消 | 授权地址属于预期域名，回到原目录，账号数和全部服务状态保持 |
| 应用绑定 | 应用管理 → 授权 → 回调 → 核对账号 → 重进／重启 → 取消断开 → 断开 → 重连 → 恢复 | 同一身份和绑定可持久化，取消不解绑，断开后可重新绑定，清理本轮建立的绑定 |
| 应用启停 | 记录 14 项基线 → 停用两次 → 重进／重启 → 启用两次 → 重进／重启 → 恢复 | 两种状态及重复操作正确，目标绑定身份与账号数保持，其余 13 项不变，最终 14 项恢复。开启定向重连时，仅操作本轮创建的绑定 |
| 预置绑定 | 测试接口准备身份 → App 内查看和启停 → 重启 → UI 解绑 → 重新准备 → 恢复 | UI 与测试绑定状态一致，租约和专用测试数据正确清理。依赖非生产后端 |
| 产品使用引导 | 设置 → 产品使用引导 → 认识 Loona → 邮件 → 日历 → 消息 → 多工具协作 → 完成 | 五页顺序正确，8 张轮播的内容及边界正确，完成回设置，重复进入从首页开始 |

## 3. 模块测试点和验收状态

### 认证

- **入口与校验**。检查欢迎页三个正式入口、Apple 取消、Google 授权打开和取消、邮箱表单、协议勾选、密码显隐，以及登录／注册／改密各自的用户协议和隐私政策。负向场景覆盖空字段、非法邮箱、协议未勾选、重复注册、错密、密码长度 7／17 位、确认密码为空或两次不一致。
- **验证码**。覆盖自动收取本轮邮件、正确码、错误码后恢复、倒计时后重发、5 分钟内复用同一码、到期拒绝和重新获取。当前用例按 300 秒有效期和实测 30 秒重发倒计时执行。
- **会话中断与重复提交**。注册和改密分别覆盖邮箱、验证码、密码三个阶段。切后台与杀进程共 12 条，原生双击提交共 6 条。双击验收范围是 UI 落点、账号身份和恢复结果。
- **网络**。上述两流程的三个阶段分别覆盖真实断网与明确超时，共 12 条，已分批真机通过。每条检查错误反馈、阶段状态、恢复网络后续跑及账号收尾。
- **定时边界**。注册验证码与改密验证码各有到期前、到期后两条，登录锁定有 10 分钟到期前、到期后两条，共 6 条。已实现，精确验收还需要统一时钟的服务端证据或受控测试时钟。
- **真实账号**。邮箱登录到设置的基础链路已真机复验。注册 8／12／16 位、首次注册后直接重启、遗留注册续接共 5 条分批真机通过。改密用例需要分别核对新密码、原密码和同一用户 ID。
- **第三方登录**。Apple 有人工辅助闭环记录，Google App 登录有历史定向真机闭环记录。首次 Apple 的隐藏／分享邮箱、切换身份和系统认证中断，以及提供商异常矩阵仍待补齐。遇到官方身份确认时，由测试人员完成后再接续。

[邮箱验收与异常矩阵](EMAIL_AUTH_COVERAGE.md) · [第三方登录说明](THIRD_PARTY_AUTH.md) · [邮箱登录到设置报告](../artifacts/login-settings-recheck-20261120-q00z6ftj/report/index.html) · [注册专项报告](../artifacts/registration-retry-20261123-w3rou0uc/index.html) · [网络专项报告](../artifacts/email-network-20261123-50xq4uri/index.html)

### 账号信息、头像、个人档案与通知

| 测试点 | 具体覆盖 | 验收情况 |
| --- | --- | --- |
| 账号信息与注销取消 | 点击登录头像、核对个人信息和头像编辑入口、取消注销、重启后保留同一账号 | 有真机通过记录 |
| 头像来源和权限 | 拍照／相册来源菜单、相机权限、拍照／重拍、相册权限及取消选择 | 有真机通过记录 |
| 头像保存与恢复 | 合成相册图保存、重启比对、恢复基准头像。相机实拍、保存、重启比对、清理临时账号 | 两条定向真机链路已通过 |
| App 与 iOS 通知 | 通知说明和返回、重进和重启、在 iOS 撤销和重新授予、App 状态同步、恢复原设置 | 有真机通过记录 |
| 个人档案基本流程 | 有／无档案入口、未建档表单与取消、仅填称呼、称呼＋职业＋偏好、保存摘要重启保持、取消重新录入 | 有真机通过记录 |
| 个人档案中断 | 草稿未提交时切后台或杀进程，再进入、保存、重启和清理 | 2 条已实现，待单独真机复验 |
| 个人档案重新录入 | 确认「仍要更新」后的页面、途中取消、保存并重启 | 后续页面待真机走查和补用例 |

[个人资料与系统设置报告](../artifacts/profile-settings-20261111-sNDDMu/report/index.html) · [回归记录](REGRESSION.md)

### 设置、FAQ 与产品使用引导

| 测试点 | 具体覆盖 | 验收情况 |
| --- | --- | --- |
| 主设置菜单 | 电脑同屏、应用管理、个人档案、设备设置、系统设置、产品使用引导六个入口 | 菜单覆盖已复验。电脑同屏联动暂缓 |
| 系统设置 | 版本信息格式、语言、常见问题、用户协议、隐私政策和反馈六个入口 | 已真机复验 |
| 语言 | 打开取消保留原值。简体中文切英文，重启保持，再恢复简体中文并重启 | 有真机通过记录。全页面英文布局另待验收 |
| FAQ | 分类、列表、文章正文和返回，独立核验账号注销说明 | 7 类共 47 篇有真机记录。设备类只检查帮助内容 |
| 用户协议和隐私政策 | 分别打开正确内容页并返回 | 有既往 UI 回归记录 |
| 问题反馈 | 填写后取消、重开为空。显式启用时提交合成反馈并核验成功回执 | 取消和单次授权提交有真机记录。提交会附诊断日志 |
| 自动唤醒 | 设备设置软件页、自动唤醒标题、说明、视频容器、「开始设置」及返回 | 说明页有历史通过。当前设备连接前置可能受阻，快捷指令创建与取消待补 |
| 引导页与轮播 | 五页正文、进度和按钮，邮件 3 张、日历 3 张、消息 2 张，主步骤前进／返回、轮播首尾边界、跨步回来重置首卡 | 25 条旧基线已真机通过。现有第 26 条首屏返回并重入待单独确认 |
| 引导会话 | 完成回设置、连续三次重进、首／中／末页切后台、终止重启后可重新进入 | 覆盖设置入口回看。正式首次触发和完成标记仍待验收 |
| 引导媒体和适配 | 已断言视频容器可见 | 真播放、进度、暂停／恢复、离线／坏素材报错与重试，以及英文、大字体、VoiceOver、多机型待补 |

[引导专项说明](ONBOARDING.md) · [引导专项 Allure](../artifacts/onboarding-20261103-z5hjzu/report/index.html) · [软件设置最新阻塞清单](UI_CLOSURE_BLOCKERS.yaml)

### 应用管理 14 项服务矩阵

每项各有绑定闭环和启停闭环两条参数化用例。走浏览器授权的 13 项另有两条入口／取消用例，其他邮箱在绑定流程中走原生表单。下表按真机分批累计记录。

| 服务 | 授权方式或关键断言 | 最近验收 | 人工配合 |
| --- | --- | --- | --- |
| Gmail | Google 授权，核对预期邮箱 | 待完整验收。最近一次 App 内授权弹层空白 | **按提示** Google 身份验证。白屏时先恢复授权页 |
| Google Calendar | Google 授权，核对日历卡片和账号 | 待完整验收 | **按提示** Google 身份验证 |
| Google Drive | Google 授权，核对云盘卡片和账号 | 待完整验收 | **按提示** Google 身份验证 |
| Google Contacts | Google 授权，核对通讯录卡片和账号 | 待完整验收 | **按提示** Google 身份验证 |
| Slack | 指定工作区，邮箱读取本轮确认码，核对 Loona 面板中对应账号 | 授权、双态启停、断开重连、重启保持、状态恢复已分批真机通过 | **开跑前** 工作区、面板账号标签和收码配置。正常收码自动 |
| Notion | Google 登录后选择专用工作区、授权事先允许的页面、核对回调账号 | 业务链路已真机通过。首次和重连的 Google 身份验证由人工完成 | **开跑前** 确认工作区及页面范围。**执行中** 上次首次授权、重连均人工完成 Google 验证 |
| Outlook Mail | Microsoft 授权，核对邮件服务的原状态及账号 | 启停闭环真机通过 | **按提示** Microsoft MFA／租户审批 |
| Outlook Calendar | Microsoft 授权，核对日历服务的原状态及账号 | 启停闭环真机通过 | **按提示** Microsoft MFA／租户审批 |
| Outlook People | Microsoft 授权，核对联系人服务的原状态及账号 | 启停闭环真机通过 | **按提示** Microsoft MFA／租户审批 |
| Microsoft Teams | Microsoft 测试身份，核对该服务绑定和同账号重连 | 授权、启停、重连及恢复已在 USB 真机通过 | **按提示** Microsoft MFA／租户审批 |
| Microsoft To Do | 个人 Microsoft 测试身份，核对 To Do 的回调和同账号重连 | 业务断言通过，前台中断后的 14 项恢复和退出已独立真机复验 | **按提示** Microsoft MFA |
| ClickUp | ClickUp 授权与账号核验 | 启停闭环真机通过 | **开跑前** 确认测试工作区。**按提示** 官方身份验证 |
| Zoom | 邮箱密码登录，IMAP 读取本轮验证码，核对回调和账号 | 授权、双态启停、重连及恢复已真机通过。重连复用了既有 Zoom 会话 | **开跑前** 准备 Zoom 邮箱收码。普通邮件验证码自动，额外验证按提示处理 |
| 其他邮箱 | App 原生表单，自动识别邮箱服务器，核对绑定账号 | 正常绑定和启停闭环真机通过。无效字段、授权码和服务器识别失败待补 | **开跑前** 客户端授权码。正常服务器识别和绑定自动 |

- **共同异常分支**。拒绝或部分授权、不同测试身份、没有工作区权限、管理员拒绝、授权页中断、网络或回调失败恢复尚未形成全服务矩阵。
- **无人值守链路**。已有 Gmail、Google Calendar、Google Drive、Google Contacts、Notion、其他邮箱 6 条预置绑定 UI，用例需要接通真实测试后端后验收。另有 12 条凭据生命周期集成用例，覆盖四项 Google 服务的过期刷新、撤权和权限不足，独立于 UI 数量统计。

[应用启停规则](APP_TOGGLE.md) · [当前验收状态](UI_CLOSURE_BLOCKERS.yaml) · [无人值守绑定](UNATTENDED_BINDINGS.md) · [Teams 真机报告](../artifacts/teams-device-delivery-20261126-uke2mnlc/index.html) · [To Do Allure](../artifacts/app-toggle-20261130-fslc_2wx/report/index.html) · [To Do 恢复复验](../artifacts/app-toggle-20261130-fslc_2wx/todo-independent-restore.json) · [Slack 真机记录](../artifacts/slack-email-console-2ykzqnks/slack-reconnect-observations.json) · [Zoom 真机记录](../artifacts/zoom-email-console-ajj4687h/zoom-email-closure.json) · [Notion 真机记录](../artifacts/notion-usb-console-hlfoh3r6/notion-retry-observations.json)

## 4. 人工配合与环境准备

| 标注 | 含义 |
| --- | --- |
| **开跑前** | 测试人员或账号负责人准备设备、权限、账号、素材或专项开关。准备完成后由脚本执行 |
| **执行中** | 用例明确需要人工认证，或本次真机验收确实由人工完成了指定步骤 |
| **按提示** | 当次出现系统／提供商验证或基础环境中断时才介入 |
| **环境待接通** | 需要研发或测试环境负责人提供能力，可以按专项跟进 |

### 真机与数据准备

| 适用范围 | 时机和负责人 | 要做什么 | 准备好后 |
| --- | --- | --- | --- |
| 所有真机用例 | **开跑前** · 测试人员 | 安装指定国际版测试包，准备可专用的已解锁 iPhone，保持亮屏并开启勿扰。确认 Mac 能识别测试机，手机可访问 Loona 和当批第三方服务 | Appium 启动目标 App，脚本执行链路 |
| iOS 与 WDA 准入 | **按提示** · 测试人员／Mac 管理员 | 手机提示时信任此电脑、启用开发者模式、信任实际部署的 WDA 或完成「启用 UI 自动化」及锁屏密码确认。Mac 仅在实际要求时完成 Xcode 初始化或系统管理员认证 | 重新检查控制通道，再开始或续跑 |
| 邮箱登录、注册、改密 | **开跑前** · 账号负责人 | 准备独立的登录、可注销复用的注册、已注册的改密账号，以及注册／改密的 IMAP 收信权限。配置到本地数据与钥匙串 | 登录、验证码收取、改密还原、注销与邮箱复用自动执行 |
| 邮箱断网与明确超时 | **开跑前** · 测试人员 | 直连数据 USB 并确认有独立控制通道。真实断网组要求 Wi‑Fi 已连接、蜂窝数据原本关闭。明确超时组要求网络链接调节器原本关闭，可读取 `100% Loss` 预置 | 脚本切换 Wi‑Fi 或注入丢包，验证反馈后还原原状态 |
| 相册与相机头像保存 | **开跑前** · 测试人员 | 在测试机相册准备两张可区分的合成测试图，填入各自标签。相机保存场景把后置镜头对准纯色测试画面。启用资料写入专项 | 素材选择、拍摄、保存、重启比对和临时账号清理自动执行 |
| 个人档案和通知 | **开跑前** · 测试人员 | 未建档场景准备符合条件的测试账号。通知已授权场景如遇首次 iOS 提示，先按该场景选择允许。资料写入、通知变更与恢复用例显式启用 `--account-settings-write` | 档案和通知断言自动执行，iOS 权限切换用例由脚本读取及恢复开关原值 |
| 问题反馈实际提交 | **开跑前** · 执行人 | 确认本轮可发送合成反馈和附带诊断日志，再启用 `--submit-test-feedback` | 脚本填表、提交、核验成功回执。反馈取消用例可独立运行 |
| 真实应用绑定与启停 | **开跑前** · 账号负责人／执行人 | 配置对应服务专用身份，明确工作／个人账户类型及工作区。需要新建测试绑定时，运行前显式选择服务 | 脚本核对身份和回调、执行启停与恢复。有可用且身份匹配的既有绑定时，可直接做单独启停 |

[环境与账号配置](SETUP.md) · [邮箱网络测试前置](EMAIL_AUTH_COVERAGE.md) · [启停执行规则](APP_TOGGLE.md)

### 测试中需要协助的步骤

| 场景 | 何时介入 | 人工动作 | 脚本继续的部分 |
| --- | --- | --- | --- |
| Apple 完整登录、退出后重登 | **执行中** · 出现 `MANUAL_AUTH_REQUIRED` 或 Apple 系统认证页 | 在测试 iPhone 选已允许的专用 Apple ID，按系统提示完成确认，可能需要 Face ID 或设备密码。首次登录和重登各在系统要求时确认 | 核对回调用户 ID、重启保持、退出重登和最终退出 |
| Apple／Google 已认证会话接续 | **执行中** · 接续类用例开始前 | 完成该提供商的真实认证，确认当前会话来源及专用身份，并指定对应接续模式 | 核对已登录身份及重启保持 |
| Google 完整登录、Google 四项应用授权 | **按提示** · 官方要求验证身份或 CAPTCHA 时。显式选择人工辅助登录时由测试员完成认证 | 在官方页面完成当前会话的验证，保留验证后的界面。自动登录若已跳过，完成设备检查后按人工辅助模式复验 | 在支持接续的会话中继续核对授权回调、账号身份及后续状态 |
| Notion 首次绑定和断开重连 | **执行中** · 最近一轮两次均出现 Google 身份验证 | 提前确认专用工作区和允许授权的测试页面。Google 提示时分别完成官方验证 | 回到 Notion 后识别已确认范围，完成授权回调、启停、重连和恢复 |
| Teams、To Do、Outlook、ClickUp | **按提示** · 提供商要求 MFA、账号归属确认或租户管理员审批时 | 由账号负责人完成官方验证，或由管理员审批专用账号的权限 | 当前场景可继续时核验身份和授权，受阻时保留原因并在条件恢复后定向复跑 |
| Slack、Zoom 及其他邮箱 | **开跑前／按提示** · 邮箱或提供商确有异常时 | 正常邮件验证码已接 IMAP。授权码失效时由邮箱负责人更新本地配置。若提供商另有人工身份确认，按官方提示处理 | 自动读本轮邮件、提交验证码或登录、核对身份与恢复状态 |
| 设备掉线、锁屏、误切前台或原状态恢复失败 | **按提示** · 运行提示中断时 | 恢复数据连接或解锁，按当前暂停提示回到测试 App。若有待恢复记录，先由测试人员核对同一设备、用户与原状态 | 优先复查或继续未完成收尾，再续跑测试。Allure 保留原业务结果及独立恢复结果 |

入口打开后立即取消的用例走脚本操作。应用绑定的人工等待只在当前流程支持且显式配置时启用。若当轮被标记为跳过、受阻或中断，汇报时沿用实际结果，复验单独记录。 [第三方认证规则](THIRD_PARTY_AUTH.md) · [授权等待配置](../tests/fixtures/app_connection_fixtures.py)

### 依赖研发或测试环境的验收项

| 验收项 | 需要的支持 |
| --- | --- |
| 邮箱验证码与登录锁定 6 条精确边界 | 同一时钟的发码、过期、锁定与请求到达时间，或受控测试时钟 |
| Google 授权页持续白屏 | 排查 App 内授权页与测试机网络，恢复后再验到真实授权和启停。仅出现官方验证页时才进入人工验证步骤 |
| 6 条预置绑定无人值守用例 | 部署真实测试接口，准备专用身份和授权状态，联通同一环境的 iOS 测试包 |
| 首次产品引导与自动唤醒快捷指令 | 关闭引导旁路的测试包、可重置新账号，以及可进入设备设置的受控软件状态 |
| 多机型与无障碍 | 提供测试机型、iOS 版本和适配验收标准 |

[当前覆盖与阻塞记录](UI_CLOSURE_BLOCKERS.yaml) · [无人值守绑定前置](UNATTENDED_BINDINGS.md)

## 5. POM、夹具和报告

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 用例与断言 | [tests](../tests/) | 组织测试步骤、参数和业务断言，例如同一 ID、状态保持、错误提示和恢复结果 |
| 夹具 | [tests/fixtures](../tests/fixtures/) | 启动驱动、创建页面对象、加载专用账号和测试数据、记录及恢复可变状态 |
| 流程 | [mobile_ui/workflows](../mobile_ui/workflows/) | 封装登录、注册注销、改密恢复、绑定与启停等跨页面操作 |
| 页面对象 | [mobile_ui/pages](../mobile_ui/pages/) | 封装点击、输入、等待和页面状态；[BasePage](../mobile_ui/pages/base_page.py) 提供共用操作 |
| 元素定位 | [mobile_ui/locators](../mobile_ui/locators/) | 按 Loona 和 iOS 系统页面管理定位器 |
| 测试数据 | [国际版](../test_data/loona/global/) · [国内版](../test_data/loona/cn/) | 两个版本分开管理。专用凭据由本地数据和钥匙串提供 |
| 报告 | [tests/hooks](../tests/hooks/) | Allure 记录步骤、结果和可公开证据。「问题链路」展示失败、异常与跳过的实际步骤、出错阶段及收尾，支持跳转到原用例 |

**恢复顺序。** 确认测试用户与目标身份 → 记录初始状态 → 执行并断言 → 恢复密码、网络、权限、语言或绑定 → 重进或重启复核。注册临时账号用注销与邮箱复用作收尾。恢复失败时保留待恢复记录，报告记录业务和收尾各自的结果。

**宣讲演示。** 用「邮箱登录 → 账号信息 → 重启保持 → 退出」展示身份断言，用「产品使用引导 → 卡片 → 完成」展示页面定位和参数化，再以 To Do 的正式报告及独立恢复记录展示异常归档和收尾复核。

```bash
# 查看当前用例及参数，收集不会启动手机 UI
.venv/bin/python -m pytest -o addopts='' --collect-only -q -m ios

# 真机已准备且本地账户已配置时，可定向演示引导
scripts/run_ios_tests.sh tests/onboarding/global_app/test_global_product_guide_ui.py -v
```

[POM 开发说明](POM_GUIDE.md) · [环境配置](SETUP.md) · [历史回归记录](REGRESSION.md)

## 6. 源码用例索引

以下每行对应一个测试函数。方括号内为实际 pytest 参数 ID，表中数量已经展开。某用例含多个测试点时，按同一条用例计数，例如一条 FAQ 测试核验同分类多篇正文。

专项用例的人工配合标在测试点列。其余用例在真机和数据准备好后由脚本执行。共用准入步骤见[第 4 节](#4-人工配合与环境准备)。

### 认证 · 93 条

**[test_global_auth_ui.py](../tests/auth/global_app/test_global_auth_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_auth_entries_are_visible`](../tests/auth/global_app/test_global_auth_ui.py#L76) | 无参数 | 1 | 欢迎页展示三个正式认证入口 |
| [`test_global_apple_login_can_be_cancelled`](../tests/auth/global_app/test_global_auth_ui.py#L88) | 无参数 | 1 | Apple 登录弹层取消后仍可进入邮箱登录 |
| [`test_global_google_login_opens_authorization`](../tests/auth/global_app/test_global_auth_ui.py#L105) | 无参数 | 1 | Google 登录打开授权浏览器并可取消 |
| [`test_global_email_login_page_ui`](../tests/auth/global_app/test_global_auth_ui.py#L130) | 无参数 | 1 | 可以从欢迎页进入邮箱登录页面 |
| [`test_global_agreement_switch_can_be_toggled`](../tests/auth/global_app/test_global_auth_ui.py#L145) | 无参数 | 1 | 可以勾选和取消用户协议 |
| [`test_global_login_password_visibility_can_be_toggled`](../tests/auth/global_app/test_global_auth_ui.py#L162) | 无参数 | 1 | 登录密码可以显示后再次隐藏 |
| [`test_global_login_legal_document_ui`](../tests/auth/global_app/test_global_auth_ui.py#L183) | `[terms]`、`[privacy]` | 2 | 登录页用户协议和隐私政策可打开并返回 |
| [`test_global_secondary_auth_legal_document_ui`](../tests/auth/global_app/test_global_auth_ui.py#L207) | `[terms-registration]`、`[terms-password_reset]`、`[privacy-registration]`<br>`[privacy-password_reset]` | 4 | 注册和重置页的用户协议及隐私政策可打开并返回 |
| [`test_global_login_requires_agreement`](../tests/auth/global_app/test_global_auth_ui.py#L239) | 无参数 | 1 | 未同意协议时登录会显示提示 |
| [`test_global_login_rejects_invalid_email`](../tests/auth/global_app/test_global_auth_ui.py#L254) | 无参数 | 1 | 邮箱格式错误时不能完成登录 |
| [`test_global_registration_page_ui`](../tests/auth/global_app/test_global_auth_ui.py#L274) | 无参数 | 1 | 可以从邮箱登录页进入账户注册页面 |
| [`test_global_registration_requires_agreement`](../tests/auth/global_app/test_global_auth_ui.py#L292) | 无参数 | 1 | 未同意协议时注册会显示提示 |
| [`test_global_registration_rejects_invalid_email`](../tests/auth/global_app/test_global_auth_ui.py#L309) | `[empty]`、`[malformed]` | 2 | 无效邮箱不能进入注册验证码步骤 |
| [`test_global_password_reset_page_ui`](../tests/auth/global_app/test_global_auth_ui.py#L329) | 无参数 | 1 | 可以从邮箱登录页进入重置密码页面 |
| [`test_global_password_reset_requires_agreement`](../tests/auth/global_app/test_global_auth_ui.py#L345) | 无参数 | 1 | 未同意协议时不能提交重置密码邮箱 |
| [`test_global_password_reset_rejects_invalid_email`](../tests/auth/global_app/test_global_auth_ui.py#L362) | `[empty]`、`[malformed]` | 2 | 无效邮箱不能进入重置密码验证码步骤 |
| [`test_global_email_login_with_configured_account`](../tests/auth/global_app/test_global_auth_ui.py#L383) | 无参数 | 1 | 使用本地配置的国际版账号登录并退出 |
| [`test_global_registration_email_step`](../tests/auth/global_app/test_global_auth_ui.py#L405) | 无参数 | 1 | 使用本地配置的新邮箱进入验证码步骤 |
| [`test_global_registration_verification_code_is_accepted`](../tests/auth/global_app/test_global_auth_ui.py#L425) | 无参数 | 1 | 提交注册邮箱后自动读取并核验本轮验证码 |
| [`test_global_registration_complete_and_cleanup`](../tests/auth/global_app/test_global_auth_ui.py#L466) | `[min-length]`、`[normal-length]`、`[max-length]` | 3 | 8／12／16 位注册、重登、重启、注销和邮箱复用 |
| [`test_global_registration_fresh_session_survives_relaunch`](../tests/auth/global_app/test_global_auth_ui.py#L507) | 无参数 | 1 | 首次注册自动登录后直接重启，保持同一用户并最终注销 |
| [`test_global_password_reset_email_step`](../tests/auth/global_app/test_global_auth_ui.py#L534) | 无参数 | 1 | 使用本地配置的邮箱进入验证码步骤 |
| [`test_global_password_reset_verification_code_is_accepted`](../tests/auth/global_app/test_global_auth_ui.py#L554) | 无参数 | 1 | 自动获取本轮改密验证码并进入密码设置 |

**[test_global_email_auth_closure.py](../tests/auth/global_app/test_global_email_auth_closure.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_login_missing_required_fields`](../tests/auth/global_app/test_global_email_auth_closure.py#L45) | `[both]`、`[email]`、`[password]` | 3 | 登录缺少必填字段时有明确提示，且不会进入登录态 |
| [`test_global_duplicate_registration_is_rejected`](../tests/auth/global_app/test_global_email_auth_closure.py#L63) | 无参数 | 1 | 重复注册已有测试邮箱被明确拒绝，不修改已有账号 |
| [`test_global_verification_resend_and_accept`](../tests/auth/global_app/test_global_email_auth_closure.py#L83) | `[registration]`、`[password_reset]` | 2 | 验证码冷却后正常重发，使用本轮新邮件进入密码设置 |
| [`test_global_incorrect_code_then_recover`](../tests/auth/global_app/test_global_email_auth_closure.py#L98) | `[registration]`、`[password_reset]` | 2 | 错误验证码被明确拒绝，正常重发后可继续 |
| [`test_global_password_form_validation_and_restore`](../tests/auth/global_app/test_global_email_auth_closure.py#L113) | `[registration]`、`[password_reset]` | 2 | 密码必填、长度和两次不一致均被拒绝，账号最终恢复 |
| [`test_global_real_code_expires_then_recover`](../tests/auth/global_app/test_global_email_auth_closure.py#L171) | `[registration]`、`[password_reset]` | 2 | 真实验证码到期后被拒绝，重新获取后恢复 |
| [`test_global_incorrect_password_then_success`](../tests/auth/global_app/test_global_email_auth_closure.py#L217) | 无参数 | 1 | 错误密码只提交一次，明确拒绝后使用正确密码恢复登录 |

**[test_global_email_code_policy_ui.py](../tests/auth/global_app/test_global_email_code_policy_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_resend_reuses_code_within_ttl`](../tests/auth/global_app/test_global_email_code_policy_ui.py#L19) | `[registration]`、`[password_reset]` | 2 | 五分钟内重发收到相同验证码，完成注册／改密闭环 |
| [`test_global_code_expiry_boundary`](../tests/auth/global_app/test_global_email_code_policy_ui.py#L48) | `[before-registration]`、`[before-password_reset]`、`[after-registration]`<br>`[after-password_reset]` | 4 | 真实验证码到期前后边界，记录请求区间，跨界误差不冒充精确通过。 **环境待接通** 服务端时间证据或受控时钟 |

**[test_global_email_lock_boundary_ui.py](../tests/auth/global_app/test_global_email_lock_boundary_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_lock_expiry_before_after_boundary`](../tests/auth/global_app/test_global_email_lock_boundary_ui.py#L28) | `[before]`、`[after]` | 2 | 独占账号分别验证锁定到期前或后，量化误差并自然解锁注销。 **环境待接通** 服务端锁定时间证据或受控时钟 |

**[test_global_email_lockout_ui.py](../tests/auth/global_app/test_global_email_lockout_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_email_lockout_and_natural_recovery`](../tests/auth/global_app/test_global_email_lockout_ui.py#L44) | 无参数 | 1 | 独占临时账号五次错密后拒绝正确密码，十分钟自然解锁并注销恢复 |

**[test_global_email_resilience_ui.py](../tests/auth/global_app/test_global_email_resilience_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_auth_interruption_and_recovery`](../tests/auth/global_app/test_global_email_resilience_ui.py#L55) | `[background-email-registration]`、`[background-email-password_reset]`、`[background-verification-registration]`<br>`[background-verification-password_reset]`、`[background-password-registration]`、`[background-password-password_reset]`<br>`[terminate-email-registration]`、`[terminate-email-password_reset]`、`[terminate-verification-registration]`<br>`[terminate-verification-password_reset]`、`[terminate-password-registration]`、`[terminate-password-password_reset]` | 12 | 注册／改密三个阶段切后台或杀进程后，可安全继续并恢复基线 |
| [`test_global_auth_double_submit_and_recovery`](../tests/auth/global_app/test_global_email_resilience_ui.py#L78) | `[email-registration]`、`[email-password_reset]`、`[verification-registration]`<br>`[verification-password_reset]`、`[password-registration]`、`[password-password_reset]` | 6 | 注册／改密三个阶段连续双击提交，UI单一落点且账号可恢复 |
| [`test_global_auth_network_timeout_and_recovery`](../tests/auth/global_app/test_global_email_resilience_ui.py#L119) | `[email-registration]`、`[email-password_reset]`、`[verification-registration]`<br>`[verification-password_reset]`、`[password-registration]`、`[password-password_reset]` | 6 | 真实网络故障后显示失败反馈，恢复网络后完成同一业务链路并恢复账号。 **开跑前** 独立 USB 控制与故障组网络基线 |
| [`test_global_auth_explicit_timeout_and_recovery`](../tests/auth/global_app/test_global_email_resilience_ui.py#L206) | `[email-registration]`、`[email-password_reset]`、`[verification-registration]`<br>`[verification-password_reset]`、`[password-registration]`、`[password-password_reset]` | 6 | 注册／改密三个阶段明确出现超时后可恢复，普通网络错误不能替代。 **开跑前** 独立 USB 控制与调节器基线 |

**[test_global_password_reset_round_trip.py](../tests/auth/global_app/test_global_password_reset_round_trip.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_password_reset_changes_password_and_restores_original`](../tests/auth/global_app/test_global_password_reset_round_trip.py#L23) | `[min-length]`、`[normal-length]`、`[max-length]` | 3 | 8／12／16 位改密、验证新密码后恢复原密码 |

**[test_global_registration_recovery_ui.py](../tests/auth/global_app/test_global_registration_recovery_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_pending_registration_recovery_ui`](../tests/auth/global_app/test_global_registration_recovery_ui.py#L20) | 无参数 | 1 | 恢复遗留注册、验证同一身份并注销，邮箱可以再次注册 |

**[test_global_third_party_login_round_trip.py](../tests/auth/global_app/test_global_third_party_login_round_trip.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_third_party_login_round_trip`](../tests/auth/global_app/test_global_third_party_login_round_trip.py#L31) | `[apple]`、`[google]` | 2 | 真实回调、同一用户、重启、退出与重登。 **执行中** Apple 人工认证。Google 自动模式遇官方验证转人工复验 |

**[test_global_third_party_session_checkpoint.py](../tests/auth/global_app/test_global_third_party_session_checkpoint.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_confirmed_third_party_session_identity`](../tests/auth/global_app/test_global_third_party_session_checkpoint.py#L35) | `[apple]`、`[google]` | 2 | 接续已确认的提供商会话，核对用户 ID。 **执行中** 操作者先完成并确认提供商认证 |
| [`test_global_confirmed_third_party_session_survives_relaunch`](../tests/auth/global_app/test_global_third_party_session_checkpoint.py#L58) | `[apple]`、`[google]` | 2 | 接续同一提供商用户，实际重启并核对用户 ID。 **执行中** 操作者先完成并确认提供商认证 |

### 账号、头像与通知 · 9 条

**[test_global_avatar_persistence.py](../tests/profile/global_app/test_global_avatar_persistence.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_avatar_save_persistence_and_restore`](../tests/profile/global_app/test_global_avatar_persistence.py#L34) | 无参数 | 1 | 保存相册头像，重启后保持，恢复测试基准头像。 **开跑前** 两张相册合成测试图、标签及资料写入开关 |
| [`test_global_camera_avatar_survives_relaunch`](../tests/profile/global_app/test_global_avatar_persistence.py#L71) | 无参数 | 1 | 保存相机拍摄的头像，重启后保持同一用户和照片。 **开跑前** 摆放纯色测试画面并开启资料写入 |

**[test_global_notification_round_trip.py](../tests/profile/global_app/test_global_notification_round_trip.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_notification_round_trip`](../tests/profile/global_app/test_global_notification_round_trip.py#L18) | 无参数 | 1 | 国际版系统通知已授权，关闭指引、重进及重启保持。 **开跑前** iOS 已允许通知，开启资料写入开关 |
| [`test_global_ios_notification_permission_round_trip`](../tests/profile/global_app/test_global_notification_round_trip.py#L27) | 无参数 | 1 | 在 iOS 撤销及重新授予 Loona 通知权限，验证应用同步并恢复。 **开跑前** 开启资料写入。权限切换和恢复由脚本操作 |

**[test_global_profile_avatar_ui.py](../tests/profile/global_app/test_global_profile_avatar_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_account_profile_ui`](../tests/profile/global_app/test_global_profile_avatar_ui.py#L22) | 无参数 | 1 | 点击登录头像后展示完整账号信息和头像编辑入口 |
| [`test_global_account_deactivation_can_be_cancelled`](../tests/profile/global_app/test_global_profile_avatar_ui.py#L36) | 无参数 | 1 | 注销确认页可取消，重启后保留原账号 |
| [`test_global_avatar_source_menu_ui`](../tests/profile/global_app/test_global_profile_avatar_ui.py#L59) | 无参数 | 1 | 点击头像后可以展示并关闭拍照和相册来源菜单 |
| [`test_global_avatar_camera_ui`](../tests/profile/global_app/test_global_profile_avatar_ui.py#L75) | 无参数 | 1 | 可以进入相机拍照、重拍并安全退出 |
| [`test_global_avatar_photo_library_ui`](../tests/profile/global_app/test_global_profile_avatar_ui.py#L97) | 无参数 | 1 | 可以授权并打开系统相册后取消选择 |

### 设置与应用管理 · 87 条

**[test_global_app_binding_round_trip.py](../tests/settings/global_app/test_global_app_binding_round_trip.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_app_binding_round_trip`](../tests/settings/global_app/test_global_app_binding_round_trip.py#L39) | `[Gmail]`、`[Google Calendar]`、`[Google Drive]`<br>`[Google Contacts]`、`[Other Mail]`、`[Notion]`<br>`[Microsoft Teams]`、`[Microsoft To Do]`、`[ClickUp]`<br>`[Zoom]`、`[Outlook Mail]`、`[Outlook Calendar]`<br>`[Outlook People]`、`[Slack]` | 14 | 授权、账号核验、取消断开、重启、断开重连与恢复。 **开跑前** 选择真实绑定服务。**按提示** 提供商验证，详见 14 项矩阵 |

**[test_global_app_connections_ui.py](../tests/settings/global_app/test_global_app_connections_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_app_connection_entry`](../tests/settings/global_app/test_global_app_connections_ui.py#L25) | `[Gmail]`、`[Google Calendar]`、`[Google Drive]`<br>`[Google Contacts]`、`[Slack]`、`[Notion]`<br>`[Outlook Mail]`、`[Outlook Calendar]`、`[Outlook People]`<br>`[Microsoft Teams]`、`[Microsoft To Do]`、`[ClickUp]`<br>`[Zoom]` | 13 | 授权入口域名正确，取消后连接状态不变 |
| [`test_global_app_authorization_can_be_reopened`](../tests/settings/global_app/test_global_app_connections_ui.py#L56) | `[Gmail]`、`[Google Calendar]`、`[Google Drive]`<br>`[Google Contacts]`、`[Slack]`、`[Notion]`<br>`[Outlook Mail]`、`[Outlook Calendar]`、`[Outlook People]`<br>`[Microsoft Teams]`、`[Microsoft To Do]`、`[ClickUp]`<br>`[Zoom]` | 13 | 连续打开取消两次，连接状态与账号数不变 |

**[test_global_app_toggle_round_trip.py](../tests/settings/global_app/test_global_app_toggle_round_trip.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_app_toggle_round_trip`](../tests/settings/global_app/test_global_app_toggle_round_trip.py#L36) | `[Microsoft Teams]`、`[Microsoft To Do]`、`[ClickUp]`<br>`[Zoom]`、`[Outlook Mail]`、`[Outlook Calendar]`<br>`[Outlook People]`、`[Slack]`、`[Other Mail]`<br>`[Gmail]`、`[Google Calendar]`、`[Google Drive]`<br>`[Google Contacts]`、`[Notion]` | 14 | 停用与启用、幂等、双态重启保持、服务隔离及恢复。 **按提示** 新建或重连触发提供商验证。既有测试绑定上的启停由脚本执行 |

**[test_global_personal_profile_interruption.py](../tests/settings/global_app/test_global_personal_profile_interruption.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_unsaved_profile_interruption_does_not_publish_and_can_resume`](../tests/settings/global_app/test_global_personal_profile_interruption.py#L22) | `[background]`、`[terminate]` | 2 | 草稿中断不误提交，恢复后保存并核验持久化。 **开跑前** 准备独占临时注册邮箱，启用资料写入 |

**[test_global_personal_profile_persistence.py](../tests/settings/global_app/test_global_personal_profile_persistence.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_personal_profile_save_and_reopen`](../tests/settings/global_app/test_global_personal_profile_persistence.py#L21) | `[required-only]`、`[all-fields]` | 2 | 个人档案可保存并重启保持，取消更新保留原档案。 **开跑前** 准备独占临时注册邮箱，启用资料写入 |

**[test_global_prepared_bindings_ui.py](../tests/settings/global_app/test_global_prepared_bindings_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_prepared_binding_ui_round_trip`](../tests/settings/global_app/test_global_prepared_bindings_ui.py#L19) | `[Gmail]`、`[Google Calendar]`、`[Google Contacts]`<br>`[Google Drive]`、`[Notion]`、`[\u5176\u4ed6\u90ae\u7bb1]` | 6 | 接口准备后验证绑定、启停、解绑重连及恢复。 **环境待接通** 测试后端与匹配的 iOS 测试包 |

**[test_global_settings_modules_ui.py](../tests/settings/global_app/test_global_settings_modules_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_settings_menu_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L32) | 无参数 | 1 | 设置页展示六个正式业务模块入口 |
| [`test_global_screen_mirroring_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L43) | 无参数 | 1 | 电脑同屏三页引导及二维码扫描入口可用 |
| [`test_global_app_management_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L73) | 无参数 | 1 | 应用管理的十四项正式服务各自展示连接入口 |
| [`test_global_personal_profile_settings_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L97) | 无参数 | 1 | 个人档案按当前账号状态展示档案或创建入口 |
| [`test_global_personal_profile_onboarding_entry_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L116) | 无参数 | 1 | 未建立档案时展示新版个人信息表单并可返回。 **开跑前** 已确认的未建档测试账号 |
| [`test_global_device_settings_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L137) | 无参数 | 1 | 设备设置和自动唤醒软件UI；App硬件前置不满足时明确受阻。 **环境待接通** 当前被连接前置拦截时需要受控软件入口 |
| [`test_global_system_settings_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L163) | 无参数 | 1 | 系统设置六个当前标准入口加载完整，引导已迁出 |
| [`test_global_system_language_picker_can_be_cancelled`](../tests/settings/global_app/test_global_settings_modules_ui.py#L181) | 无参数 | 1 | 语言选择弹层可打开并取消，保留原语言 |
| [`test_global_system_faq_categories_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L197) | 无参数 | 1 | 常见问题分类可打开 |
| [`test_global_system_faq_category_content_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L211) | 无参数 | 1 | 七个当前范围内的常见问题分类均有内容 |
| [`test_global_system_faq_articles`](../tests/settings/global_app/test_global_settings_modules_ui.py#L232) | `[pairing]`、`[account]`、`[support]`<br>`[device]`、`[voice]`、`[privacy]`<br>`[authorization]` | 7 | 常见问题分类的每篇文章可查看正文并返回 |
| [`test_global_system_account_faq_article_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L267) | 无参数 | 1 | 账号注销常见问题可进入正文并安全返回 |
| [`test_global_system_feedback_can_be_cancelled`](../tests/settings/global_app/test_global_settings_modules_ui.py#L287) | 无参数 | 1 | 问题反馈表单可打开并取消，不发送数据 |
| [`test_global_system_feedback_submission`](../tests/settings/global_app/test_global_settings_modules_ui.py#L309) | 无参数 | 1 | 提交测试反馈，看到成功提示并返回系统设置。 **开跑前** 确认可提交反馈与诊断日志，并显式启用专项 |
| [`test_global_system_legal_document_ui`](../tests/settings/global_app/test_global_settings_modules_ui.py#L326) | `[terms]`、`[privacy]` | 2 | 用户协议和隐私政策可进入独立页面 |

**[test_global_system_language_persistence.py](../tests/settings/global_app/test_global_system_language_persistence.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_global_system_language_persists_and_restores`](../tests/settings/global_app/test_global_system_language_persistence.py#L13) | 无参数 | 1 | Loona 语言切换为英文，重启保持并恢复简体中文 |

### 产品使用引导 · 26 条

**[test_global_product_guide_ui.py](../tests/onboarding/global_app/test_global_product_guide_ui.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_page_content`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L37) | `[intro]`、`[mail]`、`[calendar]`<br>`[messages]`、`[collaboration]` | 5 | 各页正文、按钮、进度及首末页差异 |
| [`test_forward_sequence`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L65) | 无参数 | 1 | 完整前进链路严格按五页顺序展示，不启动外部授权 |
| [`test_back_and_forward`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L79) | `[1]`、`[2]`、`[3]`<br>`[4]` | 4 | 返回恰好上一页，并可再次前进 |
| [`test_all_carousel_cards`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L96) | `[1]`、`[2]`、`[3]` | 3 | 所有示例卡可正向和反向浏览 |
| [`test_carousel_boundaries`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L114) | `[1]`、`[2]`、`[3]` | 3 | 轮播首尾不越界、不绕回，主步骤保持 |
| [`test_carousel_resets_after_navigation`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L135) | `[1]`、`[2]`、`[3]` | 3 | 离开再返回恢复首卡，主进度正确 |
| [`test_complete_returns_to_settings`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L153) | 无参数 | 1 | 末页完成返回原设置菜单，保持已登录状态 |
| [`test_intro_back_exits_and_reopens`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L164) | 无参数 | 1 | 介绍首屏返回设置，再次进入仍从介绍页开始 |
| [`test_reopen_after_completion`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L177) | 无参数 | 1 | 完成后可连续三次重新进入产品使用引导，每次从介绍页开始 |
| [`test_background_resume`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L191) | `[0]`、`[2]`、`[4]` | 3 | 切后台再恢复，保持当前主步骤 |
| [`test_relaunch_can_reenter`](../tests/onboarding/global_app/test_global_product_guide_ui.py#L207) | 无参数 | 1 | 中断回看并重启App后，仍能恢复设置菜单并重新进入引导 |

### 通用冒烟 · 2 条

**[test_ios_settings_smoke.py](../tests/smoke/test_ios_settings_smoke.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_ios_settings_app_opens`](../tests/smoke/test_ios_settings_smoke.py#L14) | 无参数 | 1 | iOS 设置 App 可打开 |

**[test_loona_smoke.py](../tests/smoke/test_loona_smoke.py)**

| 用例函数 | 参数 ID | 条数 | 测试点 |
| --- | --- | ---: | --- |
| [`test_loona_app_opens`](../tests/smoke/test_loona_smoke.py#L17) | 无参数 | 1 | 当前配置的 Loona App 可启动 |
