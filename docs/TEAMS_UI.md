# Teams UI 闭环专项

## 当前状态

2026-11-26最终验收：`app-toggle-20261126-keti3weh`通过USB完成1条完整Teams真机用例，17项交付核验全部通过。覆盖临时邮箱注册和自动收码、Loona及微软身份、启停双态及幂等、重进与真实重启、仅本轮绑定断开重连、重连持久化、其他13项隔离、全部14项原状态恢复、临时账号注销和邮箱复用。
手机重启后唯一USB记录、CoreDevice wired及解锁已核验；恢复期间10次USB抽样均通过。`wbh0sn5d`先恢复了原遗留账号和绑定，随后才开启新用例。服务刷新、换线及手机重启的先后经过保留，没有独立证明其中某一步就是底层故障原因。
专项准入直接核验所选传输，不回退无线；真实重启后的SpringBoard过渡仅只读等待10秒，其他或未知前台立即停止。当前实现完整906单元通过，真机37份和单元39份源码摘要与当前一致。
最终账号和绑定恢复记录已清空／restored；临时开启的勿扰已核验恢复为原关闭值。此前`75asc8uq`在微软初始阶段识别等待超时，但恢复及注销通过，其原始失败保留；本轮通过不改写历史。
当前验收及Allure：`artifacts/teams-device-delivery-20261126-uke2mnlc/index.html`。仅代表Teams服务完整闭环，不表示其余13项各自已重新验收。以下保留此前时点。

2026-11-26换线后的最新复查：USB注册表、IOUSBHostDevice和系统信息仍未出现iPhone，配对USB探测为零；没有认定线材或端口就是根因。
本日`hafvv0ar`及`nwtrstpm`分别尝试CoreDevice和显式Network，仅用于恢复原义务；两次均在WDA准入停止，日志确认XCTest控制通道被拒绝、Runner因IDE断开退出，未建立WDA服务，未操作账号或绑定。
在无活动测试时，已正常重启并核验当前用户的CoreDeviceService；配对保留，刷新后隧道为unavailable。没有删除缓存、配对、证书或修改系统保护。
已为IDE断开补充独立诊断，完整903单元通过；当前原恢复义务仍armed。待核对手机插线后的附件允许/信任提示及充电状态，不能把本轮错误再当作WDA证书信任问题。
最新检查报告：`artifacts/ios-connection-repair-20261126-c4n_r9pi/index.html`。以下保留此前时点。

2026-11-26最新：管理员认证已完成，Apple移动设备连接服务已成功重启，原进程退出、新进程运行；没有修改SIP、配对或证书。
本日两次只读检查（包括用户重新直连之后）均未在USB注册表及系统信息发现iPhone，usbmux仅Network，Xcode显示Disconnected。昨日曾枚举到USB的记录属于历史时点，不代表今天仍有USB数据连接；线材、接口或设备侧的具体原因尚未确定。
`hafvv0ar`通过原配对链路尝试恢复，在WDA准入停止，未修改原账号或绑定；原恢复记录仍armed，必须先恢复再启动新注册。
专项USB/Network准入现直接查询配置手机的唯一usbmux传输记录，不再用CoreDevice的transportType代替该核验；失败不回退网络。此改动没有放宽邮箱断网专项的独立控制限制。
完整901单元、Ruff及Node语法检查通过；实际只读探测返回USB零条、Network一条，未创建转发端口。新准入尚未取得真机业务通过结果。
当前修复检查：`artifacts/ios-connection-repair-20261126-qxxugy2d/index.html`。USB数据通道恢复后，先恢复登记临时身份及Teams绑定，再做连接稳定性及Teams闭环复验。以下为11月25日历史记录。

18:47最新：真机正式执行了三轮，Teams整条闭环仍未通过，详见当前报告指针`artifacts/.latest-teams-closure-delivery`。
`1r27utvn`授权、启停双态、幂等、重进与重启断言通过，重连前返回设置超时；随后`ck11yxe9`独立恢复全部14项、重启保持、注销临时账号及邮箱复用通过，原失败保留。
修正设置返回为唯一原生hittable控件并复核前台后，`opjol97n`在微软账号选择后读到SpringBoard而停止；该轮自动恢复及注销通过。
授权前台增加仅针对SpringBoard的3秒只读等待，合法前台恢复才继续；第三方前台或持续主屏仍停止。完整891单元、Ruff及格式检查通过。
`kfysyqwp`实际接受了已发生的真实授权回调并核验Teams绑定，停用及重进通过；18:18:00 CoreDevice远程进程连接失效，先于18:18:52的重启后身份等待超时，不能据此认定App本身丢失登录态。
该轮绑定及临时账号恢复未完成，记录仍armed，注册凭据保留在原钥匙串，必须先恢复原义务。
当前物理USB及Apple USB Multiplexor接口存在，但usbmux配对服务只有Network记录，InterfaceIndex映射en0；CoreDevice选择localNetwork，USB数据通道尚未登记。不能把CoreDevice选择无线等同于用户没有插线。
Mac连接服务kickstart已取得管理员认证但被SIP拒绝；未改系统安全设置。正常退出已核验服务的修复脚本已发起，当前仍待新的系统管理员认证，尚未宣称修复成功。
只在USB注册和实际稳定性验证通过后续跑；不继续让用户重复安装、签名或信任。当前诊断及Allure：`artifacts/teams-device-delivery-20261125-cptfd6sh/index.html`。
以下均为前序时点。

17时重启后复验：首次`tjfmj1pv`仍受安全拒绝，但随后同一已安装Runner直接启动返回成功；未重装或改签。
继续运行`txfdih2e`免安装批次，XCTest实际进入Running tests，日志不再出现证书信任拒绝。
当前真机截图明确显示“为 XCTest 输入 iPhone 密码 / Enable UI Automation”；因未完成系统授权，实际日志最终为启用自动化模式超时。
当前需要在测试手机直接输入锁屏密码完成该系统授权；不在聊天、配置或报告中保存密码。旧PPQ错误不作为本轮最新卡点。
本轮未启动pytest业务，Teams尚未验收；无新注册或绑定写入，原绑定恢复记录仍restored。

前序复验：用户反馈已用纯蜂窝完成验证后，`wi7k7pwm`免安装启动仍未准入，没有执行Teams业务。
14:00的Xcode真机截图处于Loona欢迎页，但状态栏显示Wi-Fi，不能据此确认启动期间一直走纯蜂窝。
清空旧采集后重新限定PPQ日志，14:00:49和14:00:54的`online-auth-agent`仍报相同授权端点`NSURLErrorDomain -1005`、stream错误57。
当前已请求保持Wi-Fi及VPN关闭直到WDA真正启动，未要求重装或反复点同一信任按钮。
签名备选也已只读核对：Xcode当前账号仅显示Personal Team，没有可用公司团队入口；未生成离线描述文件或改签。
Apple官方离线描述文件可作为后续备选，但需要有对应权限的开发团队提供与WDA标识、签名证书及测试设备相匹配的描述文件，不能通过修改本地文件伪造离线权限。
以下为本日已保留的前序证据。

2026-11-25：长期Loona邮箱登录前置实际显示“请求失败，请重试”，Teams正式调用尚未开始。
新增临时注册账号模式和本轮绑定断开重连；独立注册邮箱IMAP只读预检通过、无遗留注册记录，完整884条单元通过。
新模式尚未取得真机通过结果。此前目标Runner缺失已通过部署原构建恢复；当前安装数量及版本核对通过。
用户已反馈当前Runner信任及验证成功，手机已返回Loona；13:20经Xcode Devices取得的真机截图确认处于欢迎页。
随后`nneg_j9a`免安装批次仍被iOS拒绝，业务用例未执行。进一步使用macOS Console只读采集当前手机日志：
13:22:32的SpringBoard明确显示该Runner为`Profile Needs Network Validation / Requires Network Validation`；
13:22:37、13:22:42、13:22:47的`online-auth-agent`访问`https://ppq.apple.com/v2/authorization`均报`NSURLErrorDomain -1005`，连接在加载中断开。
开发者信任反馈和当前描述文件在线验证状态分别记录，不把新的失败解释为用户未操作。
13:08旧截图中的“无法验证 App”弹窗继续保留，不能当作13:20手机仍停留该页。
原产物本地深度签名校验、描述文件有效期和设备范围均通过，但这些检查不能替代手机在线验证。
当前需要先恢复测试iPhone的Apple验证链路；已请求用纯蜂窝网络完成一次验证并暂时保持该网络。
已确认的是设备端Apple验证请求连接中断；没有证据断定是VPN、运营商、网络策略或Apple服务的具体故障。
Apple说明开发签名App首次启动需要联网检查，相关网络须允许`ppq.apple.com`；见[开发描述文件说明](https://developer.apple.com/help/account/provisioning-profiles/provisioning-profile-updates)及[Apple网络要求](https://support.apple.com/101555)。
本轮没有创建临时账号或写入Teams绑定；验证成功后仍复用免安装描述，不再次安装或签名。
单元、源代码实现及准备完成均不算Teams业务闭环通过。

## 执行

```bash
teams_wda_run_file="$(cat artifacts/.teams-destination-xctestrun)"
IOS_WDA_XCTESTRUN="$teams_wda_run_file" bash scripts/run_app_toggle_tests.sh \
  --transport USB \
  --service 'Microsoft Teams' \
  --prepare-bindings \
  --account-source registration \
  --verify-reconnect \
  --provider-verification-wait-seconds 600
```

本机指针引用已核验的`UseDestinationArtifacts`运行描述，复用当前测试iPhone上的Runner，不安装测试产物。
USB模式在启动Appium和业务会话前核验该手机唯一的USB记录；未登记时停止。不能以“已插线”反馈或CoreDevice的localNetwork/wired枚举替代转发通道证据。
该路径仅适用于已经安装且版本核对一致的本机设备；其他机器需要准备自己的构建及设备信任。
免安装配置仍接受iOS正常的签名和信任校验，不能代替手机端授权。

`registration`使用既有独立注册测试邮箱，创建临时Loona用户，不修改长期登录及改密账号。
未指定此参数时仍使用原长期邮箱登录基线；未指定`--verify-reconnect`时保留原启停范围。
临时账号及断开重连都必须同时启用`--prepare-bindings`；运行前已有授权不因重连选项被解除。

## 数据与分层

- Teams身份：`test_data/loona/global/app_management.local.yaml`的`services.Microsoft Teams`，沿用已有专用测试数据。
- 临时Loona账号：`test_data/loona/global/auth.local.yaml`的`registration.email`；收码使用`verification_email`。
- 注册邮箱必须与长期`login`、`password_reset`隔离，且自动注销开启。临时密码随机生成，只进入既有钥匙串恢复记录。
- 微软页面及定位：`mobile_ui/pages/loona/microsoft_authorization_page.py`和对应`microsoft_authorization_locators.py`。
- 状态与业务断言：`mobile_ui/workflows/app_toggle.py`。
- 用户及收尾夹具：`tests/fixtures/app_toggle_fixtures.py`。
- 正式用例：`tests/settings/global_app/test_global_app_toggle_round_trip.py`的`Microsoft Teams`参数。

## 验收链路

1. 检查旧绑定恢复义务；存在未完成或损坏记录时，不创建临时用户。
2. 专用邮箱自动收码注册Loona，读取并固定本轮真实用户身份。
3. 保存完整14项初始状态；通过微软官方入口选择指定测试身份，回调后核验Teams账户。
4. 停用、重复停用、返回重进、真实重启；检查目标状态、账户数量、提供商身份及其他13项保持。
5. 启用、重复启用，并完成相同的重进及重启检查。
6. 仅断开本轮创建的Teams绑定，核对全部原状态，再重新授权相同测试身份。
7. 重连后再次核对返回重进和实际重启保持。
8. 恢复全部14项原状态并实际重启核验。
9. 绑定恢复通过后，注销本轮临时Loona用户，重启验证同邮箱可再次注册，最后回欢迎页。

所有成功判断都要求实际UI状态与身份相符；网页消失、绑定走查或单元通过不能替代业务通过。

## 异常恢复

绑定固定记录为`artifacts/app-toggle-recovery.json`。临时注册沿用
`loona-ui-test-registration-pending`钥匙串记录，不把密码写入报告或Git。

绑定恢复失败时保留临时账号及注册凭据，停止后续用例；不以删除账号代替绑定恢复。
注册或注销失败同样保留原恢复记录。必须先完成原义务，再使用同一测试邮箱开始新一轮。
微软明确错密、管理员审批、系统验证或未知页面均如实记录受阻，不尝试其他身份。

## 报告

运行目录包含真实JUnit、原始及派生Allure结果、源码SHA-256及覆盖矩阵。
重连完成和临时账号注销另有阶段标记；调用或夹具失败时，整条不算通过。
认证全屏图保持本机私有，公开报告仅附已核验的公共标题区域。
