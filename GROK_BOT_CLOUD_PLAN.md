# 语指事成：Grok Bot 云端电脑工作区完整复刻实现方案

> **编写依据（全部基于真实源码与实测结果，非纸上谈兵）：**
> 1. **`haomingweng3-eng/phone-workspace-agent`** 完整源码与 22 份实验验证文档（已基于 Apache-2.0 `nativefunc/WorkAgentSDK` OpenMuse 跑通文档工具、SRT 沙盒 Shell 审批、Playwright 网页研究、浏览器互斥接管、Hypercorn 重启恢复与 Ubuntu 24.04 一键部署脚本）
> 2. **`d:\phone-work` 现有成品**（仿 Grok Bot Apple Liquid Glass 移动端前端 + 已封装完成的 70MB Android APK，内置 `mobile-use` V0/L0 6901 句本地引擎 + `dsh-Go` L2 手机复杂操控 + 阿里云百炼语音悬浮麦）
> 3. **2025–2026 社区一线开源项目调研**：`nativefunc/WorkAgentSDK`、`bytebot-ai/bytebot`、`kortix-ai/suna`、`trycua/cua`、`@anthropic-ai/sandbox-runtime (SRT)`、`KasmVNC`、`Playwright`、`Model Context Protocol (MCP)`

---

## 1. 产品终局与现状差距诊断

我们要复刻的不是“套壳聊天机器人”，而是 **Grok Bot 的真实产品范式**：
> **用户在手机里打开一个极简聊天界面，背后绑定一台 24 小时永不关机、持续保存文件与浏览器登录态的专属云电脑；多个不同职责的 Bot 共享这台电脑，替你异步办事、遇敏感操作主动审批、遇登录/验证码交给你在手机上直接接管屏幕，做完把文件/成果/记忆留下来供隔天续办；且与已完成的手机端控制能力双向协同。**

### 1.1 现状对照盘点（我们已有 vs 距离“完美复刻 Grok Bot”还差什么）

| Grok Bot 核心体验 | 现有基础（可直接复用） | 当前缺口（本方案重点攻克） |
|---|---|---|
| **1. 简洁移动端前端 & 多 Bot 管理** | `d:\phone-work` 已建成 Apple Liquid Glass 前端（Home / Chat / Bot 编辑器 / ComputerSheet / Automations / Library / Projects / Settings）并打通 Android APK | 目前 `App.tsx` 的云端对话、电脑画面、文件库、定时任务仍是前端模拟状态，未对接真实后端 API/SSE/WS |
| **2. 持久共享云电脑（文件 + 登录态 + 终端）** | `phone-workspace-agent` 已跑通 Ubuntu/Lima 工作区、SRT Bubblewrap 沙盒、Playwright 持久 Chromium Profile、PDF/DOCX 文档读写与字节一致交付 | 尚未与 `d:\phone-work` 前端打通；单机桌面服务（KasmVNC/Xvfb）尚未配成与浏览器并列的常驻服务 |
| **3. 独立自主的模型规划与执行** | `phone-workspace-agent` 已预留 `--planner api` 与 `OpenAICompatible / Qwen` 适配层 | `phone-workspace-agent` 目前演示仍停留在 `AssistedPlanner`（人工在队列里代为规划），**尚未完成真实模型 API 的自主多步工具循环、视觉读屏与报错自愈验收** |
| **4. 手机看屏 & 互斥人工接管** | `phone-workspace-agent` 已实测 `CoordinatedBrowserUse` 执行层互斥锁（防接管时 Agent 乱点、归还后自动令旧计划失效）及 `/api/control` WS 推帧 | `ComputerSheet.tsx` 尚未接入真实 WS 视频/帧流与触控坐标映射；手机端中文软键盘/快捷键输入体验需专门补强 |
| **5. 离线续跑、定时盯盘与主动通知** | `WorkAgentSDK` 已内置 `Scheduler` 与重启后会话恢复；Hypercorn 断连清理已修复 | 缺“条件触发才打扰（diff 检测）”语义、缺 Android 锁屏推送/本地轮询通知、缺多 Bot 共享电脑时的资源排队锁 |
| **6. 连接器、长期记忆与端云双向协同** | `d:\phone-work` APK 已具备手机端 L0/L1/dsh-Go L2 操控；`WorkAgentSDK` 已有 MCP 传输与 OAuth 基础库 | 缺实测跑通的真实邮件/日历连接器（带发前审批）、缺可查看/可纠正/可遗忘的用户记忆层、缺**云端 Bot 反向调用手机能力**的桥接通道 |

---

## 2. 开源技术选型矩阵（最大化复用，拒绝重复造轮子）

结合 `phone-workspace-agent` 的实测踩坑经验与社区最新开源项目对比，确立以下**最稳、最轻、可单机也可上云**的组合栈：

| 层级 | 最终选型（开源项目） | 选用理由（为什么选它而不是别的） | 备选方案 |
|---|---|---|---|
| **核心 Agent 运行时与控制面** | **`nativefunc/WorkAgentSDK` (OpenMuse, Apache-2.0)** + **`phone-workspace-agent` 11 份已验证补丁** | 队友已踩平最痛苦的坑：同源 HTTPS/SSE/WS、Hypercorn 退出卡死修复、`CoordinatedBrowserUse` 浏览器互斥锁、PDF/DOCX 原生文档工具、SRT Shell 审批。直接复用可省 3–4 周基础设施工期 | `kortix-ai/suna`（太重，强依赖 Supabase + Redis + Daytona） |
| **多 Bot / 项目 / 记忆扩展层** | **在 OpenMuse FastAPI + SQLite(WAL) 上扩展薄业务层（`grokbot_ext/`）** | 保持单进程 + 单 SQLite 文件（零运维、可一键备份迁移），在原 `chats/messages` 之上增加 `bots`、`projects`、`memories`、`automations` 表，天然对齐 `d:\phone-work` 前端模型 | 独立重写 Node/NestJS 网关（会丢失 SDK 原生 Runner/Relay/Tool 生态） |
| **持久云电脑沙盒** | **Ubuntu 24.04（云主机或本机 Docker）+ `@anthropic-ai/sandbox-runtime@0.0.83` (SRT/Bubblewrap) + 持久卷 `/workspace`** | `deploy_cloud_vm.sh` 已验证 Bubblewrap + 作用域 AppArmor 隔离（无需禁用系统 AppArmor，也不像 Firecracker 那样挑嵌套虚拟化硬件），普通 2C4G 云服务器或本机 Docker 都能直接跑 | `e2b-dev/e2b`（依赖 KVM/Firecracker，国内普通云服务器大多无嵌套虚拟化） |
| **网页与桌面双执行器** | **1) 原生工具（文件/Python/MCP）→ 2) Playwright 持久 Chromium（DOM + 截屏）→ 3) Xvfb + Openbox + `xdotool` 桌面兜底（借鉴 `bytebotd`）** | 严格遵循“**能走 API/脚本就不开浏览器，能走 DOM 就不靠纯视觉瞎点**”的流畅度原则；同时保留完整 Linux X11 桌面，遇到非网页软件（LibreOffice/终端/弹窗）照样能操作 | 纯视觉 GUI 方案（每步截图慢、Token 贵、极易点偏） |
| **手机端实时看屏与接管** | **双模引擎**：<br>• **Mode 1（首期标配）**：OpenMuse `/api/control` WS 实时帧 + `CoordinatedBrowserUse` 互斥锁 + 手机专用底部虚拟工具栏（中文输入框/回车/退格/粘贴）<br>• **Mode 2（进阶丝滑桌面）**：**KasmVNC**（WebSocket 压缩流 + 业界最好的移动端触控与虚拟键盘适配） | `noVNC` 在手机端输入中文和点小按钮体验极差；首期复用 `/api/control`（已实测 154ms 首帧）并在前端加一个**原生中文文本发送条**（把手机输入法打好的中文直接通过 CDP/X11 `type` 注入电脑输入框），立刻解决 95% 的登录/验证码/填表接管需求；二期再嵌 KasmVNC 跑重度桌面交互 | `selkies-gstreamer`（WebRTC 需公网 UDP/TURN 穿透，部署复杂度高） |
| **模型大脑（支持多模型路由）** | **阿里云百炼（`qwen-plus` / `qwen3.8-max` / `qwen3.8-omni-flash`）** + DeepSeek / Claude / OpenAI 兼容切换 | 你已经开通阿里云百炼 API，且百炼同时提供强工具调用模型与视觉多模态模型（看截图/验证码判断），一套 Key 打通**手机 L2 + 手机实时语音 + 云端 Grok Bot**！ | 仅绑死单一海外模型（国内云机网络不稳定） |
| **跨应用连接器** | **MCP 客户端（复用 `WorkAgentSDK`）+ 官方 REST 轻量工具（Gmail / CalDAV / IMAP / Notion / GitHub）** | 吸取 `component-reuse-audit.md` 的教训：Gmail 官方 MCP 的 Elicitation 审批协议尚未在 SDK 闭环，采用**标准 OAuth/IMAP 工具 + 现有 Approval 审批卡**最可控、100% 保证发前确认 | 盲目挂一堆未经审批拦截的社区 MCP |

---

## 3. 总体架构：端云一体 Grok Bot 系统拓扑

```mermaid
flowchart TB
    subgraph Phone["📱 Android App（d:\\phone-work 现有 APK 升级）"]
        UI["Apple Liquid Glass UI<br/>Home · Chat · ComputerSheet · Automations · Library · Projects"]
        LocalRouter["端云路由器 TaskRouter<br/>30ms 判定：手机 L0/L1 · 手机 L2 · 云电脑 · 端云混合"]
        PhoneEngine["本机操控引擎（已完成）<br/>mobile-use V0/L0 + dsh-Go L2 + 百炼语音悬浮麦"]
        CloudSDK["CloudBotClient（新增）<br/>REST + SSE 断点续传 + WS 接管画布 + 端云反调通道"]
        UI --> LocalRouter
        LocalRouter -->|"手机任务"| PhoneEngine
        LocalRouter -->|"云电脑/混合任务"| CloudSDK
        CloudSDK <-->|"云端反调手机写日历/读通知"| PhoneEngine
    end

    subgraph Gateway["☁️ 云端控制面（Caddy HTTPS + FastAPI + SQLite WAL）"]
        Auth["鉴权 & 单用户/多设备 Token"]
        BotMgr["Multi-Bot & Project 管理器<br/>（所有 Bot 共享一台电脑，各自隔离人设/对话/记忆）"]
        RunLoop["持久任务引擎（WorkAgentSDK Runner）<br/>异步排队 · 断线续跑 · 随时插话 · 审批挂起 · 取消校验"]
        Sched["定时与盯盘调度器（Scheduler + Diff Watcher）<br/>有重要变化才主动推通知"]
        Mem["长期记忆层（SQLite + MEMORY.md）<br/>自动沉淀偏好 · 支持查看/纠正/遗忘"]
        Handoff["互斥接管协调器（CoordinatedBrowserUse + ComputerLock）<br/>人工接管即暂停 Agent · 归还即版本号+1 强制重观察"]
    end

    subgraph CloudPC["🖥️ 持久专属云电脑（Ubuntu 24.04 / Docker 持久卷）"]
        FS["共享持久文件系统 /workspace<br/>projects/ · artifacts/ · uploads/ · memory/"]
        Browser["持久 Chromium（Playwright CDP）<br/>保留登录态 Cookies/LocalStorage"]
        Sandbox["受控执行环境（SRT Bubblewrap Shell + Python/LibreOffice/Matplotlib）"]
        Desktop["按需图形桌面（Xvfb + Openbox + xdotool / KasmVNC）"]
        Connectors["受控连接器（邮件 / Notion / GitHub / 网页检索）"]
    end

    CloudSDK <==>|"HTTPS REST + SSE 事件流"| Auth
    CloudSDK <==>|"WSS /api/control 实时画面与触控输入"| Handoff
    Auth --> BotMgr --> RunLoop
    Sched --> RunLoop
    Mem <--> RunLoop
    RunLoop --> Handoff
    RunLoop --> FS & Sandbox & Connectors
    Handoff --> Browser & Desktop
```

---

## 4. 六大核心子系统的代码级实现设计

### 4.1 共享一台电脑的多 Bot 数据模型（完美对齐现有前端）

Grok Bot 的精髓在于 **“多个 Bot，一台共享电脑”**：你在「训练计划」Bot 里登录过的网站、在「Guide」里下载的文件，新建一个「旅行规划」Bot 后立刻就能接着用，无需重复登录或传文件。

在 OpenMuse 现有 SQLite（开启 `PRAGMA journal_mode=WAL`）上新增以下核心表（存放于 `server/grokbot_ext/schema.sql`）：

| 表名 | 核心字段 | 作用（精确对应 `d:\phone-work` 前端视图） |
|---|---|---|
| `bots` | `id, name, shape, color, eye_tilt, is_primary, system_prompt, workspace_subdir, model_override, status, status_text, created_at` | 对应 `HomeView` 机器人列表与 `BotEditorModal`（12 种几何形象 + 专属人设） |
| `threads` | `id, bot_id, kind ('bot'\|'quick'), title, project_id, openmuse_chat_id, updated_at` | 绑定每个 Bot 主对话和底部“快速对话”，映射到 OpenMuse 的 `chat_id` |
| `runs` | `id, thread_id, bot_id, status, model_name, active_tool, started_at, finished_at, error_msg` | 跟踪后台异步长任务生命周期，支持退出重进、取消、重启恢复 |
| `events` | `seq (自增主键), thread_id, run_id, type, payload_json, created_at` | **断点续传核心**：App 断网或锁屏重连时带 `Last-Event-ID: seq`，一条不漏补齐所有进度、步骤卡、文件卡和审批卡 |
| `approvals` | `id, run_id, thread_id, kind ('shell'\|'email_send'\|'calendar'\|'delete'\|'payment'), title, summary, args_json, status ('pending'\|'approved'\|'rejected'\|'expired'), resolved_at` | 对应 `ChatView` 里的内联审批卡片（`ApprovalCard`），拒绝后记录为 `rejected` 而非报错 |
| `artifacts` | `id, thread_id, bot_id, project_id, name, rel_path, mime_type, size_bytes, sha256, kind ('doc'\|'spreadsheet'\|'image'\|'archive'\|'ics'), created_at` | 对应 `LibraryView`（照片库/文件库）与聊天内联下载预览卡 |
| `projects` | `id, name, description, workspace_dir, pinned_memory_md, updated_at` | 对应 `ProjectsView`，每个项目绑定云电脑真实目录 `/workspace/projects/{id}` |
| `automations` | `id, bot_id, title, schedule_cron, prompt, notify_mode ('always'\|'on_change'), last_digest, enabled, next_run_at, last_run_summary` | 对应 `AutomationsView`，支持定时执行 + **摘要对比“有变化才通知”** |
| `memories` | `id, scope ('global'\|'bot'\|'project'), scope_id, fact, source_run_id, updated_at, forgotten` | 持久个人偏好记忆（如“出行优先早班直飞”“报告默认导出中文 PDF”），支持用户随时编辑/遗忘 |

---

### 4.2 从 `AssistedPlanner` 升级为真正的自主多模型执行引擎

`phone-workspace-agent` 目前只差临门一脚——把人工队列规划替换为**稳定、可控、省 Token 的自主模型规划循环**。结合我们前面做 `dsh-Go L2` 踩过的坑，云端规划器必须内置以下 5 条铁律：

1. **工具分层优先级（写入 System Prompt + 运行时引导，大幅提速降费）**：
   - **L1 直达工具（最快，<1s）**：`read_document`（PDF/DOCX/XLSX/TXT/CSV）、`save_document`、`share_file`、`workspace_ls/grep`、`memory_search/save`、`calendar_ops`、`connector_*`（邮件/API）
   - **L2 沙盒计算工具（1–5s）**：受 SRT Bubblewrap 隔离的 `python_exec` / `shell`（数据分析、生成 Excel/图表 PNG/ZIP、批量整理文件；写外部或高危命令自动弹审批卡）
   - **L3 持久浏览器结构化工具（2–8s）**：`CoordinatedBrowserUse`（`navigate` → `read_page` / DOM 提取 → `form_input` / `click`，仅在需要视觉核对或防反爬页面时调用 `screenshot` 传给视觉模型）
   - **L4 完整桌面 GUI 兜底**：`ComputerUse`（仅当目标是没有 Web 端/CLI 的桌面软件时启用）
2. **多模型双轨路由（用你现成的阿里云百炼 Key 就能直接跑通）**：
   - **文本与工具编排主模型**：`qwen-plus` 或 `qwen3.8-max` / `deepseek-chat`（速度快、Function Calling 稳定、价格低）
   - **视觉看图/网页校验模型**：当工具返回截图（浏览器视觉确认、PDF 扫描件 OCR、桌面 GUI 坐标定位）时，自动切到多模态视觉模型（如百炼 `qwen3.8-omni-flash` / `qwen-vl-max` 或 `gui-plus`）
3. **强制调用工具防“空口规划”**：
   - 沿用我们刚在手机 L2 验证通过的防护机制：若模型只输出“我计划先做1、2、3步”却没调工具，编排器注入纠偏消息强制立即调用真实工具，直到拿到真实结果或明确需要人工接管。
4. **单用户电脑资源串行排队 + 无冲突并发**：
   - 多个 Bot 共享同一台云电脑时：
     - 文件读写/Python 脚本按子目录隔离，可**并行运行**；
     - 共享浏览器（同一个 Chromium Profile）和桌面 X11 持有**排他锁**，第二个需要操作浏览器的 Bot 自动排队并在聊天里显示「正在等待另一个机器人使用完浏览器…」，绝不互相抢焦点或破坏登录态。
5. **随时插话（Mid-Flight Steering）与优雅取消**：
   - 任务运行期间用户在 `ChatView` 继续发消息，后端不报错也不强行打断正在执行的原子工具，而是写入 `pending_steers` 队列；在**下一轮模型思考前**自动注入上下文（如“用户刚刚补充：预算改成 3000 以内，不要红眼航班”），立刻调整后续计划！

---

### 4.3 异步长任务状态机与“关手机不中断”机制

```mermaid
stateDiagram-v2
    [*] --> Queued: 用户发消息 / 定时触发
    Queued --> Running: Runner 领取任务（写 WAL）
    Running --> Running: 执行工具 / 写入 events(seq++) / 吸收中途插话
    Running --> WaitingApproval: 命中敏感动作（发邮件/高危Shell/删除/外发）
    WaitingApproval --> Running: 用户点「批准」
    WaitingApproval --> Running: 用户点「拒绝」（注入拒绝理由，模型改方案或温和收尾）
    Running --> WaitingTakeover: 遇到登录/2FA/验证码/付款页面
    WaitingTakeover --> Running: 用户手机接管操作完成并点「交还给 Bot」<br/>（state_version++，强制重新读屏再规划）
    Running --> Completed: 输出最终汇总 + 交付 Artifacts + 提炼记忆
    Running --> Cancelled: 用户点「停止」（后续迟到工具/模型响应一律丢弃）
    WaitingApproval --> Cancelled: 用户取消任务
    WaitingTakeover --> Cancelled: 用户取消任务
```

**为什么关掉手机 App 甚至断网 2 小时，回来照样接得上？**
- 任务完全运行在云端 `systemd` 托管的 FastAPI/Runner 进程中，与手机网络连接彻底解耦。
- 每条模型回复、工具步骤、产物卡片、审批请求都先落 SQLite `events(seq)` 表，再广播给在线 SSE 客户端。
- 手机重开 App 时，`CloudBotClient` 携带本地缓存的 `last_seq` 重连 `GET /api/threads/{id}/stream?after_seq={seq}`，瞬间回放错过的全部进展与最新文件卡。
- **服务端重启恢复**：复用 `phone-workspace-agent` 已验证的 Hypercorn 退出修复与 Runner 重启扫描逻辑，重启后等待审批/等待接管的任务状态 100% 保留，已生成文件哈希不变。

---

### 4.4 手机端实时看屏 & 无缝接管方案（攻克移动端最大痛点）

用户躺在床上用手机看云端 1280×800 的电脑屏幕、输密码/过验证码，最怕三件事：**画面糊/卡、点不准、手机输入法打不了中文**。本方案分两层解决：

1. **接管互斥与状态版本（直接复用 `phone-workspace-agent` 已验证的 `BrowserHandoff`）**：
   - 用户在 `ComputerSheet.tsx` 点「**接管电脑**」→ 前端打开 `WSS /api/control?target=browser|computer&thread_id={id}` → 后端立刻取得用户级 `browser_lock / computer_lock`，**强制暂停所有 Agent 工具执行**，且拒绝第二个客户端抢占。
   - 用户操作完毕点「**我已处理好，交还给 Bot**」→ 后端释放锁并将 `state_version += 1`，丢弃接管前残留的任何旧模型计划，强制 Bot 先 `read_page / screenshot` 观察登录后的新画面再继续推进！
2. **手机触控与中文输入体验精修（升级 `ComputerSheet.tsx`）**：
   - **真实 `<canvas>` / `<img>` 帧渲染 + 精确归一化坐标映射**：将手机触摸 `(clientX, clientY)` 按实际渲染缩放比例映射为 `(0..1, 0..1)` 相对坐标发送给后端，避免 `phone-workspace-agent` 踩过的无障碍语义点偏中心坑；支持**双指缩放/平移查看细节**，单指点击精确落点并显示触控波纹。
   - **移动端专属“输入助手条”（解决 VNC 无法输入中文的千古难题）**：在 `ComputerSheet` 画面下方放一个原生单行输入框 + `发送文字` / `回车` / `退格` / `粘贴` / `Ctrl+A` / `Esc` 快捷按钮。用户用自己熟悉的手机输入法打好中文或粘贴验证码，点一下「发送」，后端直接通过 Playwright `keyboard.insert_text()` 或 X11 剪贴板粘贴注入焦点框——**100% 完美支持中文、密码和短信验证码！**
   - **二期可选升级 KasmVNC**：当需要操作复杂 Linux 桌面软件（如 VS Code、LibreOffice 表格）时，云电脑容器并行开放 KasmVNC WebSocket 端口，经 Caddy 鉴权反代进 `ComputerSheet` 的 WebView，获得 30–60fps 流畅画面与内置移动端触控板模式。

---

### 4.5 定时自动化、持续盯盘（Automations）与主动通知

复刻 Grok Bot 的“**你委托它持续关注的事，有重要变化才主动告诉你**”：

1. **调度器复用**：直接挂载 `WorkAgentSDK` 内置的 `Scheduler`（支持 Cron 与固定间隔，落盘 SQLite，重启不丢）。
2. **“有变化才打扰”防骚扰引擎**：
   - 当一条 Automation 设置 `notify_mode = "on_change"` 时，每次运行完毕先由模型产出结构化状态摘要 `current_digest`（例如：`{"price": 1280, "status": "已发邮件", "epoch": 17}`）。
   - 与上次落盘的 `last_digest` 对比：无实质变化仅静默写入运行日志，**不弹打扰消息**；出现重要变化（降价、训练异常、收到回复、需要人工接管）时，立即在对应 Bot 对话插入汇报消息并触发推送通知！
3. **Android 端主动提醒闭环**：
   - 首期不依赖海外 FCM（国内手机常收不到）：在现有 Android APK 的常驻前台服务（或 Capacitor 后台定时拉取 + 在线 SSE）中订阅 `/api/notifications/stream`，一旦云端产生 `needs_attention`（待审批/待接管）或 `important_update`（盯盘命中变化），直接调用 Android 原生 `NotificationManager` 弹出高优先级系统通知，点击通知直达对应 Bot 对话页或接管画面！

---

### 4.6 端云双向协同（我们的独家杀手锏：超越原版 Grok Bot）

原版 Grok Bot 只有云端电脑，操不了你的手机；我们的合体版把**已做好的手机引擎**和**即将接通的云电脑**做成双向闭环：

| 场景方向 | 具体流转路径 | 典型高光演示场景 |
|---|---|---|
| **正向：手机 → 云电脑** | `TaskRouter` 判为 `cloud_vm`，手机直接把文字/拍照/分享的 PDF、DOCX 上传 `/api/uploads` 交给云端 Bot 深度处理 | 手机转发一份课程通知 PDF + 预算表 → 锁屏放兜里 → 云电脑写 Python 核对预算冲突、画图表 PNG、生成 Word 清单和邮件草稿 → 手机收到通知直接预览下载 |
| **反向：云电脑 → 手机** | 云端 Bot 拥有一个特殊工具 `phone_bridge(action, payload)`，通过在线 WS 发往手机 APK 的 `MobileUseBridgePlugin`（带用户确认卡） | 云端 Bot 从邮箱/网页核对出最终会议时间和地点 → 下发 `phone_bridge("add_calendar", ...)` → 手机端经用户一键确认后，**直接调用手机本地日历和闹钟真正写入你的手机**（不再只是下载一个 `.ics` 文件！） |
| **混合：手机采集 → 云电脑加工 → 手机交付** | `TaskRouter` 判为 `hybrid` 生成三段式流水线 | 手机端用 `dsh-Go L2` 读取微信群/美团订单信息 → 送给云端电脑汇总生成对比 Excel/汇报文档 → 回传手机 `LibraryView` 并可一键转发 |

---

## 5. 与现有 `d:\phone-work` 前端和 APK 的逐文件接线清单

无需推翻重画任何 UI！现有 Apple Liquid Glass 前端已把所有页面和交互壳子做好，只需按以下清单接入真实云端服务：

| 现有文件（`d:\phone-work`） | 改造内容 | 对接的真实云端接口 |
|---|---|---|
| **[新建] `src/services/cloudClient.ts`** | 实现带自动重连的统一云端客户端（Token 管理、REST CRUD、SSE `after_seq` 断点续传、`/api/control` WS 画面与输入通道、文件上传下载） | `/api/auth/*`, `/api/bots/*`, `/api/threads/*`, `/api/control`, `/api/uploads/*` |
| **[改造] `src/services/bridge.ts`** | 保留本地 `MobileUseNative` 桥接，新增 `cloudServerUrl` 与 `cloudToken` 配置；将 `dispatch()` 的 `cloud_vm` / `hybrid` 真正转发到云端 `cloudClient` | `POST /api/threads/{id}/messages` |
| **[改造] `src/App.tsx`** | 把 `INITIAL_BOTS / INITIAL_MESSAGES / INITIAL_LIBRARY / INITIAL_AUTOMATIONS` 替换为**在线时从云端拉取 + 离线时本地缓存兜底**；主聊天框发送消息先过 `TaskRouter` 自动分流手机或云电脑！ | `GET /api/bootstrap`, `GET /api/threads/{id}/stream` |
| **[改造] `src/components/ChatView.tsx`** | 接入实时 SSE 步骤条（`computerSteps` 展示真实工具名与耗时）、真实附件上传（`+` 号选图片/PDF/Word 上传 `/api/uploads`）、图片内联预览、审批卡片点击调真实 `/api/approvals/{id}/resolve` | `POST /api/uploads`, `POST /api/approvals/{id}/resolve`, `POST /api/runs/{id}/cancel` |
| **[改造] `src/components/ComputerSheet.tsx`** | 替换静态模拟屏幕为真实 `/api/control` WebSocket 实时画面 `<canvas>` + 触控坐标转发 + 底部**中文输入助手条** + 接管/交还按钮真正触发 `CoordinatedBrowserUse` 互斥锁 | `WS /api/control?target=browser\|computer&thread_id={id}` |
| **[改造] `src/components/AutomationsView.tsx`** | 新建/开关/立即运行/查看上次执行记录全部对接云端 `Scheduler` | `GET/POST/PATCH /api/automations`, `POST /api/automations/{id}/run` |
| **[改造] `src/components/LibraryView.tsx` & `ProjectsView.tsx`** | 展示云电脑 `/workspace` 真实产物与项目目录，点击文件触发鉴权预览/下载到手机本地 | `GET /api/artifacts`, `GET /api/uploads/{id}`, `GET/POST /api/projects` |
| **[改造] `src/components/SettingsView.tsx`** | 新增「**云端电脑服务器配置**」卡片（服务器地址 HTTPS URL、登录账号/配对码、云端连接状态指示灯、长期记忆管理入口与真实连接器 OAuth 开关） | `GET /api/health`, `GET /api/computer/status`, `GET/DELETE /api/memories` |
| **[改造] `android/.../MobileUseBridgePlugin.kt`** | 新增接收云端 `phone_bridge` 反向指令与弹出 Android 系统通知的能力 | 云端 WS `phone_tool_request` & `push_notification` |

---

## 6. 两套极速部署方案（零成本起步 → 24h 永不关机）

### 方案 A：零服务器费用·立刻实操版（本机电脑 Docker + 内网穿透）
适合**开发联调、比赛 Demo、个人先白嫖体验**：
1. 在你当前 Windows（WSL2 + Docker Desktop）或 Mac 上跑一个 `docker-compose.yml`，包含：
   - `orca-cloud-pc` 容器（Ubuntu 24.04 + Python 3.12 + WorkAgentSDK/OpenMuse + Playwright Chromium + SRT Bubblewrap + Xvfb/Openbox + KasmVNC + 挂载本地持久化卷 `./cloud_workspace:/var/lib/orca`）
   - `grokbot-api`（同一容器内运行 FastAPI + `grokbot_ext`，端口 `18870`）
2. 手机连入方式：
   - **同一 Wi-Fi**：手机 App 设置页直接填 `http://192.168.x.x:18870`（零延迟）
   - **出门走 5G 流量**：配一个免费 **Cloudflare Tunnel (`cloudflared`)** 或 **Tailscale**，自动获得可信 HTTPS 域名，出门在外照样随时连回家里电脑干活！

### 方案 B：真正 24 小时永不关机版（独立 Ubuntu 24.04 云主机）
适合**日常真正替代 Grok Bot、长期盯盘、公网随时可用**：
- **最低起步配置**：任意 2 核 4 GB / 40 GB SSD Ubuntu 24.04 云主机（阿里云/腾讯云轻量应用服务器，约 ¥30–60/月；如常跑重型网页/多任务推荐 4 核 8 GB）。
- **一键部署**：直接升级 `phone-workspace-agent/experiments/deploy_cloud_vm.sh`，加装 `grokbot_ext` 扩展层与 Caddy 自动 HTTPS + `systemd` 守护。
- **大模型费用**：直接复用你刚开通的**阿里云百炼 API Key**（新开通模型有百万级免费额度，日常跑 `qwen-plus` / `qwen3.8-omni-flash` 单次复杂任务成本仅几分钱）。

---

## 7. 分阶段落地执行计划（按“每阶段都能真机演示”切分）

| 阶段 | 核心目标 | 交付物 | 实测验收标准（高信号闭环） |
|---|---|---|---|
| **Phase 1：云端底座 + 自主 API 闭环 + Docker 一键起机**（最优先） | 搭建 `cloud-backend/`（集成 `WorkAgentSDK` + `phone-workspace-agent` 11 补丁 + `grokbot_ext` 多 Bot/事件/产物表 + 真实百炼 API 自主规划循环），并提供一键 `docker-compose.yml` | `cloud-backend/` 目录、`Dockerfile`、`docker-compose.yml`、多 Bot + SSE + 文件上传/下载 API | 在电脑上启动容器，用百炼 Key 真实执行：“上传两份 PDF/DOCX → 自主调用文档工具+Python 生成总结与 PNG 图表 → 返回可下载文件”，全程无需人工代规划 |
| **Phase 2：接通 `d:\phone-work` 前端与 Android APK** | 实现 `cloudClient.ts`，将 `App.tsx` / `ChatView` / `LibraryView` / `ProjectsView` / `SettingsView` 全部切到真实云端 API + SSE 断点续传，并打通主聊天框的端云自动分流 | 更新版前端 + 新版 APK | 实体手机在聊天框发一句云端任务 → **立刻锁屏退出 App** → 30 秒后重新打开 → 自动续接看到完整步骤卡、内联图表预览和文件下载；发一句手机任务仍自动走本机 L0/dsh-Go L2 |
| **Phase 3：手机实时看屏 + 互斥人工接管 + 中文输入条** | 把 `ComputerSheet.tsx` 真正连上 `WS /api/control`，加入双指缩放/精确触控坐标映射 + 底部原生中文输入发送条 + `BrowserHandoff` 接管/交还互斥锁 | 真实可用的手机远程电脑接管界面 | 云端 Bot 打开一个需要登录的网站 → 暂停并发出“需要接管”卡片 → 手机点开画面实时看到浏览器 → 用手机输入法打字完成登录 → 点“交还给 Bot” → Bot 自动识别已登录页面继续干完后续任务 |
| **Phase 4：定时盯盘、真实邮箱连接器、长期记忆与端云反调** | 接入 `AutomationsView` 真实定时与“有变化才打扰”逻辑 + Android 系统通知；接入带审批卡的真实邮箱（IMAP/SMTP 或 Gmail OAuth）；上线记忆管理页与云端反调手机写日历 | 完整体 Grok Bot + Mobile-Use 个人助手 | 1) 创建一条每小时盯盘任务，数据变化时手机弹出通知；2) 读测试邮件 → 网页核对 → 弹审批卡确认后发邮件 + 反向写入手机本机日历；3) 对它说“以后报告都按三段式写”，隔天新建对话仍生效，说“忘掉这条偏好”后不再使用 |

---

## 8. 关键风控与边界（避免重蹈常见开源项目覆辙）

1. **绝不把 API Key / 邮箱 OAuth 凭据放进沙盒环境变量**：所有凭据只驻留在宿主控制面加密存储（`0600` 权限），沙盒内的 Shell/Python 进程完全不可见（防止提示词注入窃取密钥）。
2. **发外信 / 删文件 / 高危 Shell 必须在代码层硬卡审批**：绝不靠 Prompt 叮嘱“发邮件前问用户”，必须在 `Hooks.before_tool` 里硬拦截生成 `Approval`，用户点拒绝则明确返回 `rejected` 状态。
3. **浏览器接管互斥必须在执行层加锁**：沿用 `phone-workspace-agent` 的 `BrowserHandoff` 锁 + `state_version` 递增校验，确保人工输密码时 Agent 绝对不会发任何鼠标/导航指令，归还后旧计划自动作废。
4. **隐私与网络边界**：公网部署强制 Caddy HTTPS + Bearer Token + CORS 严格白名单；`OPENMUSE_SANDBOX_NETWORK` 默认拒绝访问宿主内网段与云元数据地址（`169.254.169.254`）。
