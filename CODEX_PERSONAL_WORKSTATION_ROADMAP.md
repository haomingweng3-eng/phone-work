# 个人全能工作站（Grok Bot + Mobile-Use）长期演进与可靠性规划（P1–P6 · Codex 执行总纲）

> **致 Codex**：
> 本文档是当前项目的**唯一权威长期执行路线图**（替代并精简了 `GROK_BOT_IMPROVEMENT_IMPLEMENTATION_PLAN.md` 中偏向商业化/多租户的 M16-B / M17 内容）。
> **唯一北极星目标**：**不做商用、不做多人 SaaS、不做应用商店商业化改造；集中全部精力把个人端云工作站的所有功能打磨完善，确保用户交办任意日常/复杂工作都能稳稳办成、不丢数据、不假完成、不卡死。**

---

## 0. 绝对红线与范围边界（每个阶段开工前必读）

### 必须死守的红线
1. **⛔ 严禁大改前端 UI**：保留现有 Liquid Glass 风格、首页/聊天/资料库/项目/自动化/设置骨架、配色字体、状态栏安全区、圆润头像、五柱波形与底部三键；绝不加回页内悬浮麦克风球。
2. **⛔ 严禁阉割个人工作站核心生产力**：
   - **必须保留** `run_python`（数据分析、画中文图表、生成 Excel/Word/PDF 是核心王牌能力，只做每次运行独立临时目录防并发冲突，**绝不要禁用**）；
   - **必须保留** 原版 `morning-cml/mobile-use` 作为手机端默认操控引擎；
   - **必须保留** 独立持久化 Chrome 浏览器（保留登录态），**绝不**把宿主机 Windows 真实桌面工具暴露给 LLM。
3. **⛔ 严禁过度企业级设计**：
   - 保持单机 **FastAPI + SQLite WAL** 清晰架构；
   - **明确不做**：多租户托管云平台（M16-B）、组织/团队权限（Team Bots）、商业订阅与计费系统、Google Play 双证书/商店去无障碍改版、工信部备案流程、5 张企业级 IAM 权限表、分布式任务集群。
4. **✅ 每阶段必须可运行、可验证、可回滚**：
   - 所有数据库修改必须幂等增量迁移（兼容已有 `cloud-backend/data/grokbot.db`，绝不删库）；
   - 每个 Phase 完成后必须跑通全套 `pytest` + `npm run build`，并在改动前端/Android 时递增 `versionCode` / `versionName` 输出版本化 APK；
   - 调试/测试结束后必须清理所有临时后台进程，不在电脑遗留僵尸进程。

---

## 1. 总体路线图总览（P1 → P6）

| 阶段 | 核心主题 | 解决什么实质问题 | 对应吸收/精简范围 |
|---|---|---|---|
| **P1** | **高危缺陷清零（止血）** | 消灭已复现的 E01–E06、E08、E09：不清空历史、不丢草稿、围观不抢控、终结假完成、审批不乱、记忆不串、定时真等距 | 完整吸收 M9.1 + M9.2 + M9.3 + `diagnostics.py` 代理修复 |
| **P2** | **任务执行引擎硬化（最核心！）** | 让“任意工作都能稳稳做完不出问题”：Python 自动纠错隔离、浏览器多 Bot 独立 Tab + 弹窗/登录自愈 + 双引擎热切换、手机真回执、模型死循环熔断 | 强化 Agent 可靠性 + 轻量化 M11/M12（保留 `run_python`） |
| **P3** | **日常顺手度与轻安全加固** | 解决越聊越卡（E10）、系统分享直接交办任务、点通知直达原卡片、轻量可信配对与主机切换不串数据 | 精选 M13 + 轻量版 M10（砍掉企业 IAM） |
| **P4** | **工作流深度闭环** | 发信前看全文并直接改稿再批准、聊天一句话建/改自动化、邮件/网页监控零误报、技能草稿试跑与报告持续迭代（轻量 Pages） | 精选 M14 + 轻量 M15.2 |
| **P5** | **语音实战、多 Bot 协同与高频工具** | 实时语音通话真机可用（防误发、可看电脑、蓝牙/来电不崩）、多 Bot 委派透明协作、高频办公/搜索/天气/12306 工具网络自适应 | 精选 M15.1/M15.3/M15.4 + MCP 稳健度升级 |
| **P6** | **真实模型 30 场景压测与一键稳态交付** | 不只测 mock！用真实百炼模型把 6 大类 30 个日常任务逐一跑顺并修清边角 Bug；完善一键启动、备份恢复与最终稳定版 APK | 真实评测体系 + 轻量 M16-A 自托管发行 |

---

## 2. 分阶段详细执行规范

---

### Phase P1：高危缺陷清零（止血与数据可信）

> **目标**：把 Codex 上轮复现的 `E01–E06`、`E08`、`E09` 一次性根治，确保日常使用绝不误删数据、不误抢屏幕、不假汇报成功。

#### P1.1 新对话、草稿保护与只读围观（修 E01–E03）
1. **新建对话与清空彻底分离**：
   - `App.tsx`：主聊天右上角「新对话」改为调用 `createQuickThread('新对话', activeBot.id)`（新建一个归属当前 Bot 的新线程并切换，原主线程历史/附件/搜索索引 100% 保留）；快速会话再点新对话继承原 `botId`，项目会话沿用项目线程。仅在后端返回成功后切路由。
   - 「清空当前对话」改为 Bot 详情页里的独立危险按钮（二次确认弹窗 + 后端要求显式 `confirm=true` 且拦截正在运行中的线程）。
2. **发送失败零丢稿**：
   - `ChatView.tsx` & `App.tsx`：`onSendMessage` 返回 `Promise<{ ok: boolean; status: 'accepted' | 'failed' | 'unknown'; error?: string }>`；只在 `accepted` 时清空刚才那份已发内容与附件列表（保留用户在发送期间新打的字）；失败或断网时完整保留草稿与附件，给出行内「重试」按钮，且对已上传成功的 `artifact_id` 复用不重复传。
3. **预览电脑 vs 接管电脑彻底解耦**：
   - `ComputerSheet.tsx`：删除 `useState(initialTakeover || true)` 的恒真 bug，默认按真实 `initialTakeover`（普通点「查看电脑」为 `false`，仅点接管卡才为 `true`）。
   - 只读预览态只接收帧，禁用键鼠/地址栏/录制；服务端 `/api/control` 严格校验 `claimed == True` 才受理 `input` 与 `record_start`；显式点击「接管这台电脑」收到 `claimed` 后才开放操作。
   - 区分「主动点交还」(`done/handback`) vs 「仅关闭窗口/网络断线」：断线只释放锁、**绝不**自动把登录验证标成已完成；主动交还时附带 `thread_id/run_id` 通知后端重新读页面并核验登录态。

#### P1.2 真实完成核验、审批状态机与配置一致（修 E04、E05、E08）
1. **终结“假完成”**：
   - `planner.py`：缺 API Key、鉴权失败、余额不足、HTTP 4xx/5xx、超时等一律返回结构化错误，不再混作普通回复。
   - `db.py` & `runner.py`：`runs` 表增量新增 `outcome`（`succeeded | partial | failed | needs_setup | needs_human | cancelled | unknown`）、`reason_code`、`evidence_json`（保留 `status` 向后兼容）。
   - 删除 `runner.py` 无证据时的“已完成”空壳兜底。建立清晰核验规则：
     - 纯问答：有实质回答且无供应商错误 → `succeeded`；
     - 明确要求生成/交付文件（Excel/图/文档）：必须至少有 1 份真实存在、非空、可读的关联产物，否则记 `partial` / `failed` 并明确说明缺少什么；
     - 监控任务：抓取失败记 `error`，绝不伪装成“无变化”。
2. **审批状态机与过期保护**：
   - `approvals` 表增量新增 `revision`、`expires_at`、`payload_hash`、`decided_at`。
   - `POST /api/approvals/{id}/resolve` 事务内校验：仅 `pending` 且所属 `run` 仍处于存活等待态且未过期才允许更新；重复提交相同决定幂等返回原结果，相反决定返回 `409 Conflict`；后端重启调用 `mark_interrupted_runs_on_startup()` 时将孤立 `pending` 审批一并标为 `expired`，前端卡片只读提示「任务已中断，请重新发起」。
3. **配置就绪状态与代理检查统一**：
   - `main.py`：抽公共函数 `_email_status(db)`，`/api/bootstrap` 与 `/api/config` 统一返回 `unconfigured | configured | verified`（账号和授权码缺一不可）。
   - `diagnostics.py`：`llm` 连通性检查改为复用 `planner.py` 的 `is_domestic` 判断（国内直连 `trust_env=False`，海外走系统代理 `trust_env=True`）。
   - `SettingsView.tsx` & `App.tsx`：本机保存与云端保存分开反馈结果；删除 Bot 若后端报错则回滚不从界面消失。

#### P1.3 记忆作用域严格隔离 & 固定间隔排期（修 E06、E09）
1. **记忆不误删**：`tools.py` 的 `memory_forget` 默认只检索当前 `bot_id` 下的记忆（先精确/模糊匹配返回候选 ID，按 `id + scope` 精确删除；转义 `LIKE` 中的 `%` 和 `_`）；涉及 `global` 记忆或多条批量遗忘时默认仅删最匹配单条或在描述中清晰列明影响范围，严禁跨 Bot 误删。
2. **固定间隔真等距**：`automations` 表增量新增 `schedule_kind`（`'cron' | 'interval'`）、`interval_seconds`、`anchor_at`、`timezone`（默认 `'Asia/Shanghai'`）。`schedule_parser.py` 解析「每 N 分钟 / 每 N 小时」时走 `schedule_kind='interval'`（如每 40 分钟从 09:00 起严格输出 `09:40, 10:20, 11:00, 11:40`）；「每天/工作日/每周/每月」走标准 `cron` 并按时区计算未来 3 次预览。

#### P1 验收标准
- 为 E01–E06、E08、E09 全部补齐可复现自动化测试并全部通过；现有 27 项测试 + 新增测试 100% 绿灯；`npm run build` 零错。

---

### Phase P2：任务执行引擎硬化（确保“完成任意工作不出问题”的命门）

> **目标**：把最容易让 AI “办砸事、卡死、绕圈、抢页面、假汇报”的 3 条执行链路（大脑+Python、隔离浏览器、手机联动）全部做硬！

#### P2.1 大脑循环自愈 + Python 沙盒稳态化
1. **每次任务独立工作子目录（保留 `run_python` 全部能力！）**：
   - `tools.py`：每次 `run_python` 在 `workspace/tmp/run_<run_id>/` 下创建独立脚本文件与临时输出目录，**严禁使用固定临时文件名**，彻底杜绝并发冲突；脚本超时（默认 60s，可按需放宽到 120s）干净杀掉整个进程树。
   - 内置轻量运行时辅助模块（自动注入 `sys.path` 或环境变量）：自动定位 Windows/Linux 可用中文字体（`Microsoft YaHei` / `SimHei` / `Noto Sans CJK`），彻底告别 `matplotlib` 画图中文变方块（`□□□`）的问题！
   - **代码自动纠错**：`run_python` 报错时返回精简清晰的 `traceback`（最后 25 行）+ 当前目录已有文件列表，引导模型单次自修；同时设置同类报错连续超过 2 次的熔断提示，防止死循环烧 Token。
2. **防重复提交 & 死循环熔断**：
   - `POST /api/threads/{id}/messages` 支持可选 `client_message_id`（`submissions` 表唯一约束），网络抖动双击重发直接返回原 `run_id`，绝不建重复任务。
   - `runner.py` 新增 **Loop Breaker**：检测连续 3 次调用完全相同工具+相同参数，或连续 3 次同类型错误时，注入强策略提示要求换路线（如切 MCP / 换 `browser_auto_task` / 请求人类接管）或如实汇报卡点，绝不傻跑满 20 轮。
   - 工具单次返回值超长（> 10,000 字符）时，自动把完整内容存成 `workspace/tmp/tool_out_<id>.txt` 并把路径 + 首尾摘要喂给模型，避免撑爆上下文或丢关键尾部数据。
   - 强化 JSON 工具参数容错解析（处理个别模型返回截断 JSON / 多余包裹符）。

#### P2.2 独立持久化浏览器：多 Bot 隔离 Tab + 复杂网页自愈
1. **任务级排队 + 按 Bot 分配独立标签页 (`surface_id`)**：
   - `browser_handoff.py`：维护 `bot_id -> target_id (CDP tab)` 映射表。Guide 在操作邮箱时，`差旅与日程` 去查网站会自动在自己的独立标签页操作，**绝不把用户正在登录的页面导航走**！
   - 同一时间对同一个 `surface_id` 保持严格串行锁；不同 Bot 在不同 Tab 上通过统一调度队列安全复用同一个持久化 Chrome（共享 Cookie 登录态）。
   - `ComputerSheet.tsx` 连接 `/api/control?bot_id=...` 自动聚焦并推流该 Bot 专属的 Tab 画面。
2. **双引擎无缝协同 (`browser-use` ↔ `builtin_cdp`)**：
   - 两者统一绑定当前 Bot 的 `surface_id`（同一个 Tab）；
   - `browser_auto_task` 遇异常、超时或连续 2 步无进展时，自动无感降级回 `builtin_cdp` 在**当前同一页面**继续推进（绝不重开首页丢进度）。
3. **常见网页阻塞自动识别**：
   - `browser_read_page` 增强启发式检测：识别常见登录墙、扫码弹窗、滑块/图形验证码、付费确认页，在工具返回中附加 `detected_blocker: "login_wall" | "captcha" | "qr_code"`，引导模型第一时间截屏发聊天 + 调 `browser_request_takeover` 请用户手机接管。

#### P2.3 手机端 `mobile-use` 真回执与设备路由
1. **严分设备能力**：
   - `/api/phone-bridge` 握手时客户端必须上报 `{ device_id, platform: "android" | "web", app_version, accessibility_enabled }`；普通电脑网页端**不得**注册为 Android 执行设备。
   - 云端反调 `phone_bridge` 时只发给在线的 Android 真机设备；离线时明确提示「手机端未在线，请打开手机 App」。
2. **真实终态回执**：
   - `MobileUseBridgePlugin.kt` & `bridge.ts`：每条手机指令带唯一 `command_id`，状态流转严格区分 `accepted → running → succeeded / failed / needs_permission / cancelled / unknown`。
   - 未开启无障碍或权限被拒时准确返回 `needs_permission`（附带一键跳设置），**绝不**在刚发出去（`wait=false`）时就假装返回“已完成”。

#### P2 验收标准
- 并发跑 2 个 `run_python` 画中文图任务：文件不冲突、图片中文无乱码、均通过校验；
- 并发触发 2 个不同 Bot 打开不同测试网页：两个 Tab 互不覆盖、截图和读取内容各自准确；
- 双击重复发同一 `client_message_id` 只启动 1 次运行；手机离线或仅网页在线时反调手机返回清晰不可达原因而非假成功。

---

### Phase P3：日常顺手度、速度优化与轻量安全

> **目标**：让软件每天高频打开都丝滑顺手（不卡顿、随手从微信/相册分享进来、点通知直达、切网络不串数据）。

#### P3.1 摘要启动 + 消息分页 + 流式上传（修 E10）
1. `GET /api/bootstrap?view=summary`：只返回 Bot 列表、各线程最近 1 条预览、未读待办数、活跃任务摘要和游标；100 个快速会话的启动快照体积压到 **250 KiB 以内**。
2. `GET /api/threads/{id}/messages?before_ts=...&before_id=...&limit=40`：进入具体对话时按需加载最近 40 条，上拉加载更早历史不跳滚动条；搜索命中历史消息时支持拉取该消息前后窗口并高亮定位。
3. SSE 客户端 (`cloudClient.ts`)：严格在前端状态应用成功后再推进 `last_seq`；按服务器地址隔离 `last_seq` 缓存；服务端订阅队列满时发送 `resync_required` 事件触发轻量拉取，永不静默漏消息。
4. `POST /api/uploads` 改为流式分块写临时文件（单文件上限可配如 100MB，提前检查磁盘余量），防止大文件打爆内存。

#### P3.2 Android 系统分享入站 + 通知回执与直达（极高日常价值！）
1. **Android 系统分享接收（`ACTION_SEND` / `ACTION_SEND_MULTIPLE`）**：
   - 在 `AndroidManifest.xml` 与 `MainActivity.java` 接收来自微信、相册、WPS、浏览器的文本、链接、图片、PDF/Excel；
   - 唤起 App 后弹出轻量确认（选目标 Bot + 可补充一句话要求），点确认直接上传并派发任务——真正实现“看到什么顺手甩给助手办”。
2. **通知真回执与直达卡片（修 E07）**：
   - `notifications` 表增加 `acked_at`、`read_at`、`target_message_id`、`target_approval_id`、`device_id`；只有手机真正收到并回复 `notification_ack` 才标记已送达（不再以服务端写出代替）；
   - 点击系统通知直达对应的 Bot 对话并滚动到对应审批卡/接管卡/产物卡；
   - 在首页现有状态区轻量显示「待你处理 N 项」（待审批 / 待接管 / 失败重试），点击弹出原风格底部列表一键处理。

#### P3.3 轻量个人级安全与多机切换（拒绝企业级膨胀）
1. **不建 5 张 IAM 表**，只做个人自用最实用且牢靠的 4 件事：
   - 局域网与远程统一强制要求 Token（启动脚本自动生成并持久化，提供一次性 5 分钟有效的配对码 `grokbot://pair?code=...` 换发设备 Token，支持在设置页一键重置/踢出旧设备）；
   - 新配对先拿候选配置探活+鉴权验证成功后再覆盖旧配置；切换主机时彻底销毁旧 SSE/WS 与前端旧状态，绝不串数据；
   - Android 端 `PhoneWorkPrefs.kt` 使用 Android Keystore（`EncryptedSharedPreferences` 或 Keystore AES-GCM）加密保存 API Key 与连接 Token（兼容旧明文无缝迁移并清理明文）；
   - `start-local.ps1` 重启前校验占用 18870 端口的进程确实是本项目的 `uvicorn/python`，绝不误杀其他软件。

#### P3 验收标准
- 100 会话压力集 `/api/bootstrap?view=summary` < 250 KiB；
- 模拟发完通知但手机未回 ACK 断线，重连后准确补发且不重复展示；
- 切换主机 A → B 后，旧主机的消息与 WS 回调零残留；Android 系统分享图片/PDF 冷启动和热启动均可进入预填发送流。

---

### Phase P4：工作流闭环升级（改稿、一句话自动化、技能与报告版本）

> **目标**：打通用户最高频的“调研 → 整理 → 改稿 → 批准 → 下次自动复跑”闭环。

#### P4.1 邮件与外发：全文预览 + 行内改稿 + 版本绑定批准
- `tools.py` & `db.py`：引入轻量 `drafts`（或扩展 `approvals` 的完整载荷）：
  - `email_send` 先生成完整草稿（含完整收件人、抄送、主题、**全文正文**、附件列表与 SHA-256），审批卡片支持展开查看全文并在卡片内直接修改主题/正文后点「批准发送」；
  - 任何对收件人、正文或附件的修改都会递增 `revision`，旧版本审批自动作废，发送超时记 `unknown`（提示核对已发送箱、绝不自动重发导致连发两封）。

#### P4.2 聊天一句话建/改自动化 + 零误报监听
- `tools.py` 新增 `routine_propose` 工具：用户在聊天里说“以后每天早上 8 点半查一遍青岛天气和 12306 余票发给我”或“帮我盯着这个网页，有变动再叫我”，模型输出结构化提案卡（展示 Bot、触发类型、未来 3 次时间、是否仅变动通知），用户点一下「启用」直接落库生效。
- `scheduler.py` 增强：
  - 每次触发写入去重键（定时按 `auto_id + scheduled_for`，邮件按 `uid`，Webhook 按 `delivery_id` / body hash），防止重复触发；
  - 区分「来源抓取失败」vs「成功抓取且无变化」：抓失败记录明确错误并按策略提醒，绝不静默当成“无变化”；
  - 电脑休眠唤醒后错过多轮定时：只读监控自动合并执行 1 次最新状态，写操作类自动化跳过补跑并提醒用户确认。

#### P4.3 Skills 试跑与版本保护 + 报告/表格持续更新（轻量 Pages）
- `skills_manager.py`：给技能补充 `status`（`draft | active`）、`version`、`last_test_status`、`parameters_hint`；浏览器示教录制先存为 `draft`，支持用户在聊天气泡里一键「试跑一次」，验收通过后再切 `active`；页面结构变化或缺少关键参数时暂停并说明，绝不盲目乱点。
- **报告/表格同页更新（轻量 Pages 体验）**：`artifacts` 表增量加 `series_id`、`version`（默认 1）、`source_refs_json`。当用户说“把刚才那份表格第 3 行改一下重新出图”时，新生成文件继承同一 `series_id`、版本号 `+1`，在照片库预览页可一键切回上一版本对比。

#### P4 验收标准
- 改邮件正文第 300 字后旧批准返回 409 失效；本地模拟 SMTP 接收器验证仅最终版发出且恰好 1 份；
- 在聊天中自然语言创建“每 40 分钟”自动化任务，预览展示等距 3 次时间并正常入库；
- 网页监听目标返回 500 时记录 `error` 而非 `ok_no_change`。

---

### Phase P5：语音通话打磨、多 Bot 透明协作与高频工具补强

> **目标**：把已有特色能力（语音、多 Bot、MCP 工具箱）全部打磨到日常顺手、稳定不掉链子。

1. **语音交互打磨（`VoiceCallOverlay.tsx` + `ChatView.tsx` + `voiceSession.ts`）**：
   - `ChatView` 里的语音听写按钮改为默认**先回填到输入框可编辑**（避免语音识别错字直接触发电脑操作，同时提供轻量「说完直发」小开关）；
   - `VoiceCallOverlay` 把会话生命周期上提到父级，通话中点「查看电脑」能平滑切换或明确提示状态，挂断/静音/切后台/来电时 100% 释放麦克风与音频播放器；
   - 强化 `voice_service.py` 的 ASR/TTS 容错（在线不可用秒切本地端侧 STT / Android `Speaker.kt` / Windows SAPI，绝不卡死在“识别中”或“播报中”）。
2. **多 Bot 协同透明化**：
   - `delegate_to_bot` 记录 `parent_run_id`，子任务步骤和产出文件清晰展示在主回复的折叠步骤里；子任务失败或部分完成时，主 Bot 必须如实汇总，禁止包装成全部成功；
   - 严格隔离各 Bot 私有记忆，委派时仅传递主 Bot 显式指定的任务背景和附件引用。
3. **高频零 Key 工具与网络自适应补强**：
   - 为 `mcp_weather_server.py`、`mcp_websearch_server.py`、`mcp_fetch_server.py` 统一增加国内/代理网络自适应回退（优先走系统代理，超时/连接失败自动尝试直连，超时适当放宽至 12–15s，杜绝因电脑开/关 Clash 导致搜索和查天气偶发挂掉）；
   - 在 `tools.py` 或内置 MCP 中补齐高频实用办公助手能力：PDF 拆分/合并/转图片、Excel 公式与表结构校验、常见表格直接转精美高清中文 PNG 的内置 helper 函数（大幅降低 AI 每次手写 100 行 matplotlib 样式代码的出错率！）。

#### P5 验收标准
- 断网/关代理/开代理 3 种网络下，天气/网页搜索/12306/语音降级均不崩溃且给出可用结果或明确指引；
- Guide 委派子 Bot 完成子任务并在子任务故意失败时正确呈现 `partial/failed` 而不是全绿成功；
- 内置中文表格出图 helper 产出的 PNG 清晰、零乱码、列宽自适应。

---

### Phase P6：真实模型 30 场景压测 & 个人工作站终极稳态交付

> **目标**：这是决定软件到底能不能做到“**完成任意工作不出问题**”的终极关卡——**用真实模型、真实网页、真实文件、真实手机逐类压测并逐项修复提示词/工具/容错缺陷！**

#### P6.1 真实端到端压测基准集（`cloud-backend/tests/benchmark_real_tasks.py`）
单独建一份可选手动运行的真实评测脚本（不混入日常 CI 的 mock 测试，避免平时跑单测消耗余额），覆盖 **6 大类 × 30 个典型任务**，每个任务都有自动结果核验（检查文件存在、Excel 行列/数值准确、图片分辨率非空、网页数据非编造、无重复副作用）：
1. **文档与表格分析画图（6 题）**：上传带异常数据的 Excel 找异常+标色回传、PDF 长文提炼摘要+做对比表、CSV 数据画中文折线/柱状图 PNG、基于上一版修改指定行出 v2、多文件汇总成 Word 报告、大文档分段检索回答；
2. **复杂网页操控与人机接管（6 题）**：B 站/知乎检索整理 TOP 榜、多页翻页/排序采集、带 iframe 页面点击输入、触发登录墙发截图+接管卡片+交还续跑、`browser-use` 超时无感回退 `builtin_cdp`、两 Bot 并发开不同网页互不干扰；
3. **MCP 工具免浏览器秒办（5 题）**：12306 查余票并出图出 Excel、查 15 天城市天气并做穿衣/出行建议表、全网搜索最新新闻带来源链接、新建日程并导出 `.ics`、组合天气+车票做一份周末行程方案；
4. **邮件拟稿、改稿与安全审批（4 题）**：读最近未读邮件摘要、按要求拟草稿→改正文→批准发送（对接本地调试 SMTP）、拒绝敏感 Shell 命令验证零副作用、超时/重启后过期审批不可被误批；
5. **自动化与持久记忆（5 题）**：聊天一句话建「每 40 分钟」任务、网页内容变化触发通知、无变化静默、写入/跨对话调用/精准单 Bot 遗忘记忆、技能录制→草稿试跑→复用；
6. **端云联动与异常恢复（4 题）**：手机端 `mobile-use` 指令真回执、系统分享文件入站交办、断网重试不丢稿不重复执行、语音通话下达任务并播报结果。

- **执行闭环**：每跑完一轮，按失败原因分类（提示词不清 / 工具返回太长 / DOM 选择器失效 / 字体缺失 / 超时），直接修到 **P0 级错误（丢数据/假完成/重复外发/卡死）= 0，真实任务通过率持续拉高**！

#### P6.2 个人工作站一键运维与稳态发版
1. **一键启停与数据自保**：
   - `start-local.bat` / `start-remote-5g.bat` 增加启动前自检摘要（端口归属、Python/Chrome/MCP/磁盘健康状态一目了然）；
   - 新增一键备份与恢复脚本 `cloud-backend/backup-data.ps1`（使用 SQLite 在线备份 API 安全打包 `grokbot.db` + `.vault.key` + `mcp_servers.json` + `skills/`，支持带日期归档与一键还原，防止重装电脑丢掉长期记忆和登录配置）。
2. **最终版本打包交付**：
   - 全量后端 `pytest` 全部通过 + `npm run build` 零错 + Android Gradle 构建最新稳定版 APK（递增 `versionCode`/`versionName`）并同步更新 [HANDOVER_FOR_AI.md](HANDOVER_FOR_AI.md)。

---

## 3. 给 Codex 的分批执行节奏与标准汇报格式

为了每一步都稳扎稳打、绝不把已稳定功能改坏，请按以下 **6 批顺序**推进（每完成一批跑通验证并汇报后再进下一批）：

1. **第 1 批（立刻开工）**：执行 **Phase P1**（P1.1 → P1.2 → P1.3 全量止血）→ 跑全量 `pytest` + `npm run build` → 输出版本化 APK（如 `v2.4.1`）。
2. **第 2 批**：执行 **Phase P2**（Python 隔离自修与中文字体、Loop Breaker、多 Bot 独立浏览器 Tab、双引擎同页回退、手机真回执）→ 跑全量 `pytest` + `npm run build` → 输出版本化 APK（如 `v2.5.0`）。
3. **第 3 批**：执行 **Phase P3**（摘要启动与消息分页、Android 系统分享入站、通知 ACK 与直达卡片、轻量配对与 Keystore 加密）→ 跑全量 `pytest` + `npm run build` → 输出版本化 APK（如 `v2.6.0`）。
4. **第 4 批**：执行 **Phase P4**（邮件全文改稿审批、聊天建自动化 `routine_propose`、零误报监听、技能试跑与报告版本）→ 跑全量 `pytest` + `npm run build` → 输出版本化 APK（如 `v2.7.0`）。
5. **第 5 批**：执行 **Phase P5**（语音防误发与稳定性、多 Bot 透明协作、MCP 代理自适应与内置办公出图工具）→ 跑全量 `pytest` + `npm run build` → 输出版本化 APK（如 `v2.8.0`）。
6. **第 6 批**：执行 **Phase P6**（建立并运行 30 场景真实模型压测、按真实失败样本专项调优、补齐一键备份脚本、发布稳定版 `v3.0.0` APK）。

### 每批完成后的统一验证命令
```powershell
d:\phone-work\cloud-backend\.venv\Scripts\python.exe -m pytest d:\phone-work\cloud-backend\tests\test_cloud_e2e.py -v
npm --prefix d:\phone-work run build
```
每批结束请简洁汇报：① 修改文件清单；② 新增与通过的测试数量；③ 仍需真机实测确认的 1–3 个具体点；④ 若涉及前端/Android 改动，给出新版本号 APK 路径。
