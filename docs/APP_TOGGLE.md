# 国际版应用管理启停专项

这是应用开关的独立回归。第三方绑定成功不等于启停验收完成；每项必须在真实绑定上验证两个状态，以及退出页面、杀进程后的持久化。Google Docs、实体硬件、性能、电脑同屏和更新不在本专项范围。

2026-11-26：Teams已独立真机闭环通过；Zoom尚未闭环：Google SSO身份验证受阻，上一会话验证组件明确报错，未进入后续启停及重连。Zoom采用现有专用Loona邮箱登录基线；原14项状态及测试网络已恢复，长期账号仅退出登录。其余12项本次未重跑。Zoom报告：`artifacts/zoom-device-delivery-20261126-sjskjomy/index.html`；Teams报告：`artifacts/teams-device-delivery-20261126-uke2mnlc/index.html`。

## 用例矩阵

14项服务：Microsoft Teams、Microsoft To Do、ClickUp、Zoom、Outlook Mail、Outlook Calendar、Outlook People、Slack、其他邮箱、Gmail、Google Calendar、Google Drive、Google Contacts、Notion。每项独立参数化，用例文件为 `tests/settings/global_app/test_global_app_toggle_round_trip.py`。

每条用例覆盖以下链路：

1. 使用本地专用Loona登录数据建立真实用户身份基线，核对该服务唯一的测试账号。
2. 记录全部14项原始连接/启停状态及账户数量。
3. 停用目标应用；重复设置停用，验证幂等、绑定身份保持、账户数保持，其余13项不变。
4. 返回设置并重新进入，核验停用状态和身份保持。
5. 实际终止并启动App，核验同一Loona用户、停用状态和绑定身份保持。
6. 启用目标应用；重复设置启用，执行相同的身份、账户数和隔离断言。
7. 返回重进及实际重启，分别核验启用状态和身份保持。
8. 收尾恢复全部14项原始状态，再次重启验证持久化，最后停留在设置菜单。

既有绑定只在身份匹配时采用，测试后保留；原本停用会恢复停用。原本未连接时，默认跳过，不能把“没有开关”记为通过。显式启用 `--prepare-bindings` 后，使用项目已有真实授权流程准备绑定，测试结束仅断开本轮创建且身份已核验的绑定。

如果原绑定已停用，先启用并核验，再开始停用阶段，确保实际执行启用到停用的转换；用例结束仍恢复原来的停用值。

此处验收的是App应用管理UI、账户保持及客户端可见的重进/重启持久化；不以UI结果单独证明服务端写入或网络请求次数。不验证机器人收到通知等硬件端效果，也不据此声称下游事件投递已覆盖。

## 分层及数据

- 元素定位：`mobile_ui/locators/loona/app_management_locators.py`。
- 页面操作：`mobile_ui/pages/loona/app_management_page.py`。
- 状态解析：`mobile_ui/data/connection_state.py`，必须同时核对连接标记、账户入口、开关，且拒绝重复或缺失的卡片证据。
- 业务闭环/恢复：`mobile_ui/workflows/app_toggle.py`。
- 夹具：启停测试文件的 `toggle_workflow`，独立管理专用登录和恢复，复用设置POM、驱动和应用管理数据夹具。
- Loona登录：`test_data/loona/global/auth.local.yaml` 的 `login`。
- 各应用身份：`test_data/loona/global/app_management.local.yaml` 的 `services`，支持已有钥匙串密码配置。

不在代码、Git或报告复制密码、验证码、token。Slack使用已确认的账户面板标签；其他服务核对唯一预期邮箱。官方人机验证、MFA、管理员审批和凭据拒绝会如实记录受阻，不模拟绕过。同一Google测试身份受阻后，不重复向其余Google服务提交相同验证。

## 执行

```bash
# 全14项；允许为未连接的服务创建并清理本轮专用绑定
bash scripts/run_app_toggle_tests.sh --transport CoreDevice --prepare-bindings

# 只验收某项，不创建新绑定
bash scripts/run_app_toggle_tests.sh --transport CoreDevice --service 'Slack'

# 已确认usbmux USB数据记录可用时，也可显式选USB
bash scripts/run_app_toggle_tests.sh --transport USB --prepare-bindings
```

`CoreDevice`读取配置手机的已配对且已连接的系统隧道地址；复用原可信WDA，不重新签名、安装或改动手机网络。三种传输需要显式选择，失败不自动切换。邮箱网络异常专项仍使用原来严格的USB独立转发，不受本脚本影响。

USB/Network模式先通过配对转发脚本的只读`--probe`核验配置手机在所选传输下唯一登记。CoreDevice的路由枚举不是物理插线检测；报告通道不可用时不能仅据此判断用户没有插线。USB通道不存在或重复即停止，不能自动回退无线继续修改账号或绑定。

授权异常的收尾先在已核验官方域名和前台的系统Safari弹层中点击唯一可原生命中的关闭按钮，等待真实返回Loona。
取消不使用坐标或杀进程替代；其后仍实际终止并启动Loona，核验同一用户、14项原状态和重启保持。
未知域名、其他前台应用、关闭按钮重复或不可命中均保留恢复义务并停止，不能自动改用另一种取消方式冒充恢复。

工具管理自己启动的Appium/WDA/转发进程；遇到用户中断，先等待pytest恢复夹具结束，再释放控制链路。已有Appium会话无法确认空闲时不接管。

## 恢复与结果

固定恢复记录：`artifacts/app-toggle-recovery.json`。第一个业务写入之前原子落盘，文件权限600。保存全量初始状态和设备、Loona用户、预期提供商身份摘要，不含原始身份或凭据。

异常或重启进程后，必须先恢复这份记录；不同设备、Loona用户、服务身份、损坏记录、未知授权回调、非目标服务漂移均阻止盲目写入。原有绑定意外丢失也不能通过重新授权来冒充原状态恢复。恢复失败会停止整批并保留记录，不能删文件或改新路径绕过。

`artifacts/.latest-app-toggle-run`指向最新运行目录。该目录包含Allure报告、JUnit、`summary.json`、14项实际覆盖矩阵及源文件摘要。`passed`只计业务真机通过；`skipped`、`broken`和`unexecuted`分别保留，环境准入错误不伪造成业务测试。单项复验通过仅表示该项，`all_services_complete`只有14项全部通过且完成基线恢复才为true。

调用状态即使是passed或skipped，只要关联的前置／收尾夹具失败，派生Allure整体状态就记为broken并保留归类审计；原始JSON不修改。缺少完整结果身份的中断临时通过仍被排除。

失败时允许保存前台Loona/系统设置的私有原图和XML到`private-failures`（目录700、文件600），不附入公开Allure；默认不采集第三方认证网页。需要排查授权问题时，可显式设置`LOONA_CAPTURE_PRIVATE_AUTH_DIAGNOSTICS=1`，仅为本次授权弹层保存本机私有PNG，不保存认证XML或附入公开Allure。Allure的公开截图仅来自已匹配的公共标题区域。

微软登录域名按[官方认证端点清单](https://learn.microsoft.com/en-us/azure/azure-portal/azure-portal-safelist-urls)补充精确的`login.microsoft.com`；不放开所有`microsoft.com`站点。

## 目录服务修复后的当前状态

原To Do义务已通过独立恢复：同机、同用户、预期提供商身份、全14项状态及实际重启保持均核验。
当前目录可用，固定绑定恢复记录restored；最新登录基线未建立，二者分别统计。

首批设置入口前置失败后，改用已核验原生元素点击，真机单次导航及871条单元检查通过。
其后两批均在邮箱登录前置实际提示“请求失败，请重试”，首项整体broken、后7项未执行，尚未进入启停。
累计仍为5项业务闭环、8异常、1授权受阻，本轮无新增启停通过。需要先恢复测试包的登录请求可用性；根因未确定。

报告：`artifacts/app-toggle-recheck-20261125-e2d4mx2x/index.html`，含业务Allure、21张已审查截图及独立恢复证明。Slack仍按用户要求暂缓。

## 2026-11-25 早间历史状态

最新累计业务结果为5通过、8异常、1授权受阻，正式业务样本来自11月24日。本轮只做原To Do恢复，没有新增启停调用或通过。
当前手机前台及WDA准入均正常；一次受控登录已核对原专用用户，但应用目录请求超时，一次重试后仍失败。
随后实际重启App回欢迎页，登录态保持无法核验，底层原因未确认。固定To Do恢复记录仍为armed，不能以重登或旧恢复记录视为已清理。

当前需先恢复这份App的目录加载及重启登录态，再从原恢复记录续跑。Slack专用邮箱密码仍待用户稍后更新。
报告：`artifacts/app-toggle-recheck-20261125-f3nv6ww8/index.html`，包含业务Allure、20张已审查截图和独立恢复摘要。870单元结果为11月24日验证，单独统计。

## 2026-11-24 历史验收快照



最新有效结果仍为5通过、8异常、1授权受阻。通过服务为ClickUp、Outlook Mail、Outlook Calendar、Outlook People、其他邮箱。
870条单元检查通过，不能替代真机结果。当前Microsoft To Do恢复记录为armed，尚未核验恢复完整14项基线。

- 用户确认Safari根登录表单可达后，Loona内Gmail授权弹层仍空白加载。Gmail原义务已独立恢复，业务原失败保留。
- Microsoft To Do已实际完成授权回调和预期账号身份核验；重进应用目录显示请求超时，未进入启停，不能记为闭环通过。
- 恢复允许明确目录错误下点击唯一“立即重试”一次，并等待真实目录卡片；所有恢复阶段共享一次预算。业务原始失败不重试隐藏。
- WDA已在隔离目录按原团队和证书重建，开发描述文件续期；用户信任反馈后成功准入。同一任务持有调试运行时，避免在批次间反复启动。
- 最新独立恢复因前台切为飞书停止，未采集或点击飞书。手机回Loona后须先完成该原恢复义务再发起新服务用例。
- Slack按用户要求暂缓，IMAP客户端专用密码认证被拒，更新后再复验；不重复提交旧密码。
- Zoom已点击Google入口，后续跳转仍未完成；Notion唯一Google按钮及缓存返回已实现，工作区及页面权限后半仍待走查。

本机报告：`artifacts/app-toggle-recheck-20261124-1l5sdti4/index.html`。包含Allure、18张已审查截图、逐项卡点、完整单元JUnit和来源审计。
`artifacts/.latest-app-toggle-delivery`记录最近多轮汇总入口。历史见 [REGRESSION.md](REGRESSION.md)。

## 2026-11-26 Zoom定向续验

Zoom尚未闭环：Google SSO身份验证受阻，上一会话验证组件明确报错，未进入后续启停及重连。本轮正式结果仅1条；911条单元检查单独统计，不计作UI通过数。

最终不等待人工复验仍触发Google验证，原收尾前台保护中止，Allure为broken；随后独立恢复全部十四项及真实重启通过，原异常保留。

本轮修正Zoom点击Google后域名在两次读取间变化的竞态：重新核验官方Google域名后继续，未再次点击入口；未知域名仍停止。新增三条定向回归，覆盖已跳到Google、仍在Zoom及未知网站；另补两条Google验证错误遮挡标题时的停止与域名保护检查。

正式用例先通过专用Loona邮箱真实登录与身份核验。注册发码的历史请求失败仍保留，原未知注册已独立续接、注销并验证邮箱复用；没有用新账号覆盖原义务。曾等待Google验证超时的旧批次，后来同机同用户独立恢复十四项并实际重启核验，原异常不改写。

本轮显式使用CoreDevice，前后独立核验系统实际wired；没有重新安装或签名WDA，也没有修改配对。临时复用手机既有VPN及节点，在既有default.conf加入Loona接口直连及系统DNS设置；客户端保存、重开后，分别验证真实Loona登录/目录及Google重新加载。测试后已恢复原配置规则与DNS、原节点、原路由、VPN、勿扰、代理日志，并关闭本轮诊断标签页。未导入新订阅或配置。

```bash
bash scripts/run_app_toggle_tests.sh --transport CoreDevice --service Zoom --prepare-bindings --account-source login --verify-reconnect --provider-verification-wait-seconds 600
```

`services.Zoom.account_type: google`。密码继续从Git忽略的本地配置/钥匙串读取。长期Loona基线只退出登录，不永久注销。既有绑定按原状态恢复；断开重连仅限本轮创建并已核验身份的绑定。Google官方验证出现时只等待测试人员完成后接续，无法据缓存SSO一次通过推断挑战可无人值守。

报告、逐项验收、Allure、历史截图与恢复证据：`artifacts/zoom-device-delivery-20261126-sjskjomy/index.html`。
