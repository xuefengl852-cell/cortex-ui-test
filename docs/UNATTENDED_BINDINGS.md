# 无人值守应用绑定回归

11月20日后续UI专项代码验证已到628条单元通过；下文603条属于接口框架初交付批次。
接口准备模式仍无真实后端/真机验收通过记录。单次普通BFF登录已观测到token、user及区域响应头，
手机公开API无凭据访问返回预期401；这些诊断不证明测试支持接口可用，也不证明App采用相同环境。
当前实际阻塞和截图见[回归记录](REGRESSION.md)及[未闭环清单](UI_CLOSURE_BLOCKERS.yaml)。

## 当前交付状态（2026-11-20）

测试端已实现，真实测试后端尚未接通。不能把本机 HTTP 替身或接口准备后的 UI 回归，
写成 Google 官网登录、真实令牌刷新或 Notion 授权已通过。

本轮 603 条单元测试通过，其中新增本机 HTTP 契约验证 40 条。新入口正常收集六条 UI 与十二条
集成用例；默认未启用时十八条全部跳过，显式启用但缺配置时返回错误。未新增真机通过记录。
单元 Allure 位于 `artifacts/binding-test-framework-20261120-ALE869/unit-report/index.html`。

采用两条独立链路：

1. 初次真实授权由官方 OAuth 流程取得，凭据保存在服务端；遇到官方人机或身份验证时由测试人员完成。
   真实授权用例继续保留，默认遇到验证就记录受阻，不操作 CAPTCHA。
2. 日常无人值守回归通过测试接口引用已保存的授权或受控 provider，验证绑定业务状态、App 展示、
   启停、持久化、解绑、重连和恢复。它不覆盖 Google 网页登录本身。

测试后端必须部署在与 iOS 测试包相同的非生产环境。服务端准备接口采用
[提议契约](BINDING_TEST_API.openapi.yaml)，目前未在所读代码中发现实现，不是假定已有接口。

## 已核对的源代码

| 仓库 | 阅读版本 | 找到的职责 |
|---|---|---|
| `liuxu/cortex` | `c2906cdd` | 调用 ToolHub `ListAuthorizedApps` 读取快照，不保存或刷新第三方令牌 |
| `pub/emb.data.toolhub` | `23b71dbe` | 协议库，授权快照透传 user_center，不做 provider 探活 |
| `pub/emb.bff.deskmate` | `043e1563` | 正常登录、授权目录、启停、指定账户解绑的协议与生成代码 |
| `pub/emb.data.ucenter` | `c0ebeaa8` | 获取令牌时刷新、scope 权限移除等协议；未含业务实现 |

现有 BFF 适配器按协议使用：

| 操作 | 正常业务接口 |
|---|---|
| 邮箱登录 | `POST /api/v1/auth/login` |
| 核验 Loona 用户 | `GET /api/v1/user` |
| 当前授权目录及账户明细 | `GET /api/v2/integrations` |
| 应用启停 | `PUT /api/v1/user/oauth/{provider}/status` |
| 指定账户解绑 | `DELETE /api/v1/user/oauth/{provider}/permissions?app=…&account=…` |

映射以服务端目录中的 `provider/app` 为准；账户明细降级为空时不把概要状态当作身份已确认。
普通 BFF 用户令牌与测试接口管理令牌分开。登录后的区域从响应头 `x-md-global-region` 获取，
不以用户国家字段代替。以上只是已发布协议适配，实际环境的响应封装与运行行为仍需联调。

目前缺的是 **user_center/ucenter 或 loonadm 的服务实现仓库**，其中应包含授权回调、令牌落库、
刷新、应用关系、解绑等业务实现。不是 iOS App 仓库。App 端仅在没有切换测试环境的入口时才需要配合。

## 用例范围

六条真机参数用例覆盖 Gmail、Google Calendar、Google Contacts、Google Drive、Notion、其他邮箱。
每条执行：

1. 核对手机、BFF 和测试接口为同一 Loona 专用用户；保存全部十四项 UI 基线。
2. 目标已有绑定时停止覆盖；本轮 UUID 及恢复义务先落盘，再请求准备绑定。
3. 服务端只读探测凭据可用性，正常 BFF 目录核对真实身份，重新进入 App 列表核对状态和显示身份。
4. 面板取消、真实 UI 关闭/开启应用、返回重进、终止并重新启动 App。
5. 真实 UI 解绑，独立核对后端已断开；再次准备同一身份并验证。
6. 清理本轮资源，确认十四项状态恢复并返回设置。清理不明确时保留恢复记录并停批。

mock provider 的十二条集成用例覆盖四项 Google 服务的三类故障：过期刷新一次、授权撤销、权限不足。
重复探测不能重复刷新或自动提升权限。不把 Google 刷新令牌语义直接套用到 Notion 或 IMAP 邮箱。
real 模式仅执行六条 UI 用例，不对真实共享授权注入撤销故障。

## 配置位置

将 `test_data/loona/global/binding_api.local.example.yaml` 复制为同目录 `binding_api.local.yaml`。
后者已被 Git 忽略。填写：

- `bff`：测试环境地址、专用 Loona 数字用户 ID、测试包版本、语言；已有会话时还需区域。
  无用户令牌时使用现有 `auth.local.yaml` 的独立登录账号正常登录。
- `binding_api`：测试接口地址、环境 ID、相同 Loona 用户 ID、`mock/real` 模式。
- `credential_aliases`：服务端凭据保管库中的引用；不能填写原始 OAuth 令牌或邮箱授权码。
- `expected_identities`：已核验的后端 `authorized_account`。Notion 不能从 SSO 邮箱猜测。
- UI 显示的测试邮箱继续由 `app_management.local.yaml` 管理；准备模式不会向第三方网页输入该密码。

将 `LOONA_BINDING_API_TOKEN` 放在本地环境变量/`.env`，或填写测试接口钥匙串引用。
已有用户会话可通过 `LOONA_BFF_ACCESS_TOKEN` 提供。不要提交真实凭据或完整授权响应。

## 执行与结果解释

```bash
# 接口实际部署并配置后执行完整批次；无配置返回非零，不启动手机。
bash scripts/run_unattended_bindings.sh

# 单项 UI 调试。显式启用仍会先检查全部必要配置及真实接口准入。
.venv/bin/pytest -o addopts='' --binding-api --binding-service Gmail \
  tests/settings/global_app/test_global_prepared_bindings_ui.py \
  --alluredir=artifacts/gmail-prepared-results

# 仅本机 HTTP 契约测试，无需手机，不连接 Google 或 Loona 服务。
.venv/bin/pytest -o addopts='' tests/unit/test_binding_api_contract.py -q
```

完整入口先做只读接口准入和遗留资源恢复，再由 pytest 取得 BFF 会话并核验身份。
准入 JSON 的 `accepted` 仅代表测试接口自声明符合契约，`bff_authenticated/real_ui_accepted`
保持 false；不能把它当作真机通过。批次报告独立存入 `artifacts/unattended-bindings-*`，
任何失败、异常或跳过均不宣称完整验收通过。

恢复文件在 `artifacts/binding-api-recovery`，不含令牌。创建前写盘，接口应答丢失也按同一 UUID
清理。服务端须保留清理墓碑，阻止延迟创建/准备请求复活资源；租期到期也必须自动清理。
仅操作本轮绑定，不整组吊销 Google 授权，也不清除其他账户。无法恢复时先处理恢复义务再续跑。

## 后端联调所需内容

1. 实际用户中心/loonadm 服务实现仓库及测试环境地址。
2. 按契约实现的测试接口，测试角色凭据、专用用户和六项凭据引用；接口不得部署为公开生产能力。
3. 与该环境对应的 iOS 测试包或切换环境方式。
4. real profile 的初次有效授权与最小必要权限。真实授权撤销、到期或要求再次验证时需官方重新授权；
   不承诺第三方身份验证永久无人介入。

这些条件具备后，再执行真实服务和真机验收，并分别记录 mock、real、真实 OAuth 网页三类证据。
