# Grok Bot V4 架构级升级计划书：借力成熟开源内核（DSH + browser-use + MCP + 跨网穿透）

> **定位**：彻底告别“从零硬写所有底层 Agent 循环”，保留我们已验证好用的 **Grok Bot Apple Liquid Glass 前端 + 手机端原版 `mobile-use`（L0/L1/L2）+ 独立云浏览器手机实时接管**，将电脑端执行内核升级为 **标准化 MCP 生态 + `browser-use` 专业网页引擎 + DeepSeek Harness (`DSH`) 工业级 Agent 底座 + 零配置跨网穿透**。
>
> **本机前置环境已实测就绪**（无需重装基础运行环境）：
> - `Python 3.12.4`（`cloud-backend\.venv`）
> - `Node v24.21.0` / `npm 11.19.0`（直接满足 `@deepseek-ai/dsh` 与主流 `npx` MCP Server）
> - `Docker 29.4.3`（可选容器隔离）
> - 本机 Chrome 持久化沙盒（`cloud-backend/data/browser_profile`）

---

## 一、 核心评估：会强多少？有信心做好吗？能复刻到什么程度？

### 1. 会强大很多吗？
**是的，是“工具层 + 大脑底座”的双重代差跃升**：
- **工具能力从“手写 15 个工具”跃升为“标准 MCP 无限生态”**：过去查 12306 车票要在浏览器里点 12 步还容易被新标签页/弹窗卡住；接入标准 MCP 后（如 `12306-mcp`、高德地图、Fetch、Excel、GitHub、Notion），查票变成 **1 次结构化调用、1 秒拿到全部车次/余票/票价，直接产出 Markdown 表 + `.xlsx` + 图表**。
- **网页自动化从“自研简化版 CDP”跃升为 `browser-use` 工业级视觉 DOM 引擎**：自带 Set-of-Mark 视觉红框标注、Shadow DOM / 多层 `iframe` 穿透、下拉联想框与动态页面稳定等待，同时通过 `cdp_url` 直接挂载到我们现有的持久化 Chrome 上，**100% 保留手机接管登录与扫码回传**。
- **电脑端长程任务底座从“轻量单循环”跃升为 DeepSeek Harness (`DSH`) 级引擎**：你换上 `deepseek4.1flash1017` 后已经明显感受到强模型的差距；DSH 是 DeepSeek 官方专门围绕 DeepSeek V4 / 长上下文 / Cordis 插件架构打造的运行时，原生具备长上下文管理、多工具编排、会话持久化、审批门与插件热插拔。
- **连接方式从“必须同 Wi-Fi 手填局域网 IP”跃升为“出门 5G 扫码一键直连”**：集成 Cloudflare Quick Tunnel（强制随机 Token 鉴权、手机免装软件）与 Tailscale（WireGuard 原生 P2P 内网）双模式。

### 2. 工程把握与防翻车保险丝
**把握很高**，核心原因不是盲目乐观，而是我们坚持 **Adapter 桥接 + 双引擎热切换** 原则：
1. **绝不推倒重来**：现有前端（Chat / Settings / ComputerSheet / Library / Automations / Projects）、SQLite 历史记录、Android `mobile-use` 原生插件、WebSocket 实时浏览器接管流**全部原样保留**。
2. **每个新能力都有回退开关**：电脑端保留 `引擎模式：内置轻量引擎 / DSH 旗舰内核`、`网页执行：内置 CDP / browser-use` 切换开关；任何第三方组件波动都能 1 秒切回稳定内置通路，绝不会再出现“一改把原来能用的搞坏”。
3. **逐阶段真机+CLI 验收**：每个阶段完成后用 `pytest` / `test_cloud_e2e.py` + 我们刚建好的 `grokbot.cmd verify` + 真机 USB 实测验收，通过一项再推进下一项。

### 3. 诚实边界：能复刻什么 & 刻意不做什么

| 能力维度 | 升级后能否复刻/超越 `dsh-Go` 与 Grok Bot | 说明 |
|---|---|---|
| **电脑端 Agent 规划智商与长程执行** | **95%+ 复刻 `dsh-Go` 电脑模式** | 直接桥接 `@deepseek-ai/dsh` 内核 + 配合 `deepseek4.1flash1017` / `qwen3.8-max` |
| **MCP 工具与外部应用生态** | **100% 复刻并可视化管理** | 手机「设置 → 已连接的应用 (MCP)」变为真实生效的 MCP 管理台 |
| **网页操作 + 手机接管扫码登录** | **显著超越 `dsh-Go`，贴近真 Grok Bot** | `browser-use` 挂载共享持久化 Chrome + `BrowserHandoffLock` + 二维码直发聊天 |
| **手机本机日常操控速度** | **保持比 `dsh-Go` 更轻更快** | 保留 `mobile-use` 14ms L0 + 18ms ONNX L1 + 原版 L2，**不往手机塞 1GB PRoot Ubuntu 容器** |
| **5G 跨网遥控家里电脑** | **同等可用且零运维成本** | 用 Tailscale（原生 P2P）+ `cloudflared`（一键 HTTPS + 强制 Token 扫码配对）替代自建中继服务器 |
| **桌宠 / 酒馆 / 鸿蒙三端 / PRoot** | **刻意不做** | 保持 Grok Bot 极简高效的个人助理定位，避免软件臃肿失焦 |

---

## 二、 V4 目标架构全景

```mermaid
flowchart TB
    subgraph Phone["Android 手机端（保留现有 Grok Bot UI + 原版 mobile-use）"]
        UI["Grok Bot Apple Liquid Glass UI<br/>Chat · ComputerSheet · Library · Settings(真MCP管理)"]
        MU["本机手机操控引擎<br/>mobile-use V0 + L0(14ms) + L1 ONNX(18ms) + 原版L2"]
        UI <--> MU
    end

    subgraph Net["零配置跨网通道（阶段 4）"]
        LAN["局域网直连（同 Wi-Fi 自动过滤虚拟网卡）"]
        CF["Cloudflare Tunnel HTTPS + 强制 Bearer Token + 扫码配对"]
        TS["Tailscale WireGuard P2P（隐私零公网暴露）"]
    end

    subgraph Gateway["电脑端统一网关 cloud-backend (FastAPI, :18870)"]
        API["统一 REST + SSE(after_seq补帧) + WS(/api/control & /api/phone-bridge)"]
        Router["执行内核调度器（支持设置页热切换 + 异常自动降级）"]
        State["持久工作区 + SQLite(对话/记忆/定时/产物) + 审批门"]
        API --> Router
        Router <--> State
    end

    subgraph Engines["三大成熟开源执行引擎（阶段 1 ~ 3）"]
        MCP["1. 标准 MCP Client Hub (app/mcp_hub.py)<br/>stdio + Streamable HTTP<br/>12306 / Fetch / Filesystem / Excel / GitHub / 自定义"]
        BU["2. browser-use 专业网页引擎 (app/browser_use_bridge.py)<br/>通过 cdp_url 挂载共享持久化 Chrome<br/>Set-of-Mark 视觉 + iframe穿透 + 遇登录自动移交手机接管"]
        DSH["3. DeepSeek Harness 引擎 (app/dsh_bridge.py)<br/>本地 @deepseek-ai/dsh (Cordis + dsh-mcp-client)<br/>长上下文记忆 · 子代理 · 强代码/文件/终端编排"]
    end

    subgraph Chrome["共享持久化隔离 Chrome (data/browser_profile)"]
        CDP["单一 CDP 端口 + BrowserHandoffLock 互斥锁<br/>AI 与手机接管共享同一登录态，永不抢本机桌面"]
    end

    UI <-->|"HTTP / SSE / WS"| Net
    Net <--> API
    Router <--> MCP
    Router <--> BU
    Router <--> DSH
    DSH -.->|"共享 MCP 配置"| MCP
    BU <-->|"cdp_url 挂载"| CDP
    API <-->|"WS /api/control 实时画面接管"| CDP
```

---

## 三、 四阶段可靠落地路线（每阶段独立可验收、零破坏）

### 阶段 1：标准化 MCP 客户端网关（最快见效，彻底告别手写单网站适配）
**目标**：把手机「设置 → 已连接的应用（MCP 连接器）」从演示列表变成**真正可用的标准 MCP 工具中心**；让查高铁票、抓网页、读本地文档、写 Excel 从“浏览器瞎点 12 步”变成 **1 秒精准调用**。

1. **新增模块 `cloud-backend/app/mcp_hub.py`**：
   - 安装官方 Python SDK：`mcp`（同时支持 `stdio` 子进程和 `streamable-http` 远程 MCP Server）。
   - 持久化配置文件 `cloud-backend/data/mcp_servers.json`，支持热启用/禁用、健康探活、超时隔离（单个 MCP Server 挂掉绝不影响主服务）。
   - 工具命名沿用 DSH/行业标准 `mcp__<server>__<tool>`，自动把已启用 MCP Server 的 JSON Schema 注入 `planner.py` 工具列表，并统一走 `tools.py` 路由与敏感动作审批门。
2. **预置首批高频免配 Key 的实用 MCP Server（一键开关）**：
   - `12306`（如开源 `12306-mcp`：直接查真实车次、发到时刻、历时、各席别余票与票价，1 秒出完整表格）；
   - `fetch`（高精度网页正文/Markdown 抓取，查资讯/文档无需开浏览器）；
   - `filesystem`（限定在 `cloud-backend/data/workspace` 沙盒内的标准化文件读写与搜索）；
   - 可选扩展模板（填 Key 即用）：高德地图 `amap-maps`、GitHub、Notion、Brave/Tavily 搜索。
3. **新增网关接口与手机端真开关**：
   - `GET /api/mcp/servers`、`POST /api/mcp/servers`、`PATCH /api/mcp/servers/{id}/toggle`、`POST /api/mcp/servers/{id}/test`、`DELETE /api/mcp/servers/{id}`。
   - 更新 [SettingsView.tsx](file:///d:/phone-work/src/components/SettingsView.tsx) 中的「已连接的应用（MCP 连接器）」，实时展示已加载的工具数量与状态，支持手机端一键开关与新增自定义 MCP Server。
4. **阶段 1 验收标准**：
   - 手机发送「找 12 月 13 号青岛到济南的高铁票，做成表格并生成 Excel 发给我」→ AI **1 步调用 MCP 拿到真实全量车次** → `run_python` 生成 `.xlsx` + 高清表格图 → **15 秒内**在手机聊天里同时交付 Markdown 表格 + 图片预览 + 可下载 Excel。

---

### 阶段 2：接入 `browser-use` 专业网页引擎（共享持久化 Chrome + 保留手机接管）
**目标**：保留我们独有的持久化隔离 Chrome 与手机实时画面接管，把“AI 操作复杂网站”的大脑从简单手写 CDP 升级为成熟的 **`browser-use`**。

1. **升级 [browser_handoff.py](file:///d:/phone-work/cloud-backend/app/browser_handoff.py) 暴露稳定共享 `cdp_url`**：
   - 给 `PersistentCloudBrowser` 增加 `get_cdp_http_url()`（返回当前运行的 `http://127.0.0.1:{port}`，若未启动则按已有防管理员降权误杀 + 防 40s 心跳超时逻辑自动启动）。
   - 确保 Chrome 实例始终只由 `PersistentCloudBrowser` 管理生命周期，**AI 侧和手机 `WS /api/control` 接管侧操作的是完全同一份浏览器和登录态**。
2. **新增模块 `cloud-backend/app/browser_use_bridge.py`**：
   - 安装 `browser-use`（OpenAI 兼容适配器直接复用用户在手机设置里填好的 `base_url` / `api_key` / `model`，如 `deepseek4.1flash1017` 或 `qwen3.8-max`）。
   - 对外暴露高层原子工具 **`browser_auto_task(goal, start_url?, max_steps=10)`**（同时保留轻量 `browser_navigate` / `browser_read_page` / `browser_screenshot` / `send_image_to_chat` 用于简单快速查询）：
     - 执行前先获取 `BrowserHandoffLock`（如果用户中途在手机点击「接管电脑」，`browser-use` 立即通过 `pause()` 挂起，绝不与用户抢鼠标！用户点「交还」后自动 `resume()` 并重新视觉观察页面！）；
     - 每执行一步实时推送 `run.step` 事件到手机聊天气泡，让用户看到清晰的进度；
     - 在 `browser-use` 内部注册自定义 Action `request_human_takeover(reason, message)`：一旦识别到登录墙、短信验证码、滑块或付款页，自动截一张高清图发进聊天（`send_image_to_chat`）并弹出手机端「接管电脑」卡片！
3. **阶段 2 验收标准**：
   - 复杂多步网页任务（QQ 邮箱写信并发送、电商查商品比价、带联想下拉框与新标签页的网站）一次成功率显著提升；
   - 任务中途在手机点「接管电脑」输入验证码/扫码，点「操作完成，交还给 Guide」后任务自动无缝续跑，无断连、无重新跳转登录页。

---

### 阶段 3：桥接 DeepSeek Harness (`@deepseek-ai/dsh`) 旗舰电脑内核（双引擎热切换）
**目标**：让电脑端拥有与 `dsh-Go` 同等级别的工业级 Agent 运行时，同时不丢弃 Grok Bot 的产品形态与前端体验。

1. **新增模块 `cloud-backend/app/dsh_bridge.py`（DSH 进程管理与协议适配层）**：
   - 借助本机已安装的 `Node v24` 管理本地 `@deepseek-ai/dsh`（隔离目录 `cloud-backend/data/dsh_home`，不污染用户系统全局目录）。
   - 自动将手机设置里保存的模型配置（如 `deepseek4.1flash1017`、Base URL、API Key）以及阶段 1 的 MCP 清单同步生成到 `dsh_home/profiles/web/cordis.patch.yml`，并把我们独有的 **云浏览器接管工具 (`browser_auto_task` / `send_image_to_chat` / `browser_request_takeover`)** 和 **手机反调桥 (`phone_bridge`)** 封装成一个本地轻量 MCP Server（`grokbot-bridge-mcp`）挂载给 DSH！
   - **这一步的设计精髓**：DSH 负责它最擅长的**长上下文规划、代码/文档/Shell 执行、子代理拆解、会话压缩与重试**；而一旦任务涉及“看网页/扫码接管”或“联动操控手机”，DSH 通过标准 MCP 工具透明调用我们的 `browser-use` 和 `phone_bridge`！
2. **协议翻译与事件流对齐**：
   - `dsh_bridge.py` 订阅本地 DSH 的会话事件流，实时翻译为 `cloud-backend` 现有的标准 SSE 事件（`run.step` / `approval.required` / `artifact.ready` / `message.created` / `run.completed`），**手机前端零重构即可享受到 DSH 级思考过程、工具审批与中途插话排队**。
3. **双引擎热切换保险丝（设置页一键切换）**：
   - 电脑端提供 `agent_engine = "native_mcp"`（默认极速轻量引擎，已含 MCP + `browser-use`）与 `agent_engine = "dsh"`（DeepSeek Harness 旗舰内核）。
   - 若本机未拉取 DSH 包或 DSH 启动异常，自动无感降级回 `native_mcp`，确保系统 100% 永远可用。
4. **阶段 3 验收标准**：
   - 复杂长程任务（例如“把上传的 3 份文档整理汇总、写 Python 做数据分析画 2 张中文图表、查网页补充最新信息并生成完整汇报 PDF + Excel”）能在 DSH 内核下自动规划拆解、零截断、完整交付所有产物且支持中途插话改需求。

---

### 阶段 4：零配置 5G 跨网穿透与一键扫码配对
**目标**：解决“离开家/切 5G 连不上电脑”与“手输局域网 IP 容易输错虚拟网卡地址”的最后痛点。

1. **电脑端启动器 [start-local.ps1](file:///d:/phone-work/cloud-backend/start-local.ps1) 增加 `-Remote` 一键穿透模式**：
   - **模式 A（推荐默认公网直达）：自动拉起 `cloudflared` Quick Tunnel**
     - 首次运行自动下载单文件 `cloudflared.exe` 到 `cloud-backend/bin/`（零安装、免费）；
     - 只要开启公网穿透，**强制自动生成并持久化 32 位高强度 `GROKBOT_API_TOKEN`**（绝不裸奔暴露公网！）；
     - 控制台直接输出公网 `https://xxx.trycloudflare.com` 与**字符配对二维码**（含 URL + Token JSON）。
   - **模式 B（零公网隐私党）：自动检测本机 Tailscale IP（`100.x.y.z`）**
     - 若本机装了 Tailscale，自动打印 `Tailscale URL : http://100.x.y.z:18870`，原生 WireGuard P2P 加密直连。
2. **手机端设置页新增「一键粘贴配对码 / 扫码绑定」**：
   - 自动解析 URL + Token 并立即测试 `/api/health` 与 `/api/models`，1 秒完成连接，免手工敲 IP。
3. **断线补帧与长连稳健化**：
   - 强化手机切 5G/Wi-Fi 后的 SSE `Last-Event-ID` 自动重连补帧与 `/api/phone-bridge` 心跳保活，确保手机息屏/切网络后任务进展和成品图片一条不丢。

---

## 四、 风险与避坑清单（吸取前几轮实测教训）

| 潜在风险 | 提前预防措施 |
|---|---|
| **Windows 管理员终端启动 Chrome 降权退出** | `browser-use` 严格复用我们已修好的 `PersistentCloudBrowser` 提供的 `cdp_url`，绝不自己重新乱起第二个锁冲突 Chrome |
| **本地网络代理拦截 `127.0.0.1`（Clash/Meta TUN）** | 所有内部 HTTP/WS/CDP/DSH 调用强制 `trust_env=False` / `proxy=None` |
| **MCP 子进程在 Windows 出现路径/编码乱码或僵尸进程** | 统一 `PYTHONUTF8=1`、`CREATE_NO_WINDOW` 启动，服务退出时统一 `taskkill /F /T` 回收子进程树 |
| **新引入大型依赖导致启动变慢或装不上** | `mcp` 仅数 MB（阶段 1 优先装）；`browser-use` 与 `@deepseek-ai/dsh` 采用按需懒加载 + 启动探针，任何一项未装好都自动平滑回退到内置引擎 |
| **公网暴露安全隐患** | 启用 `cloudflared` 隧道时硬性强制开启 Bearer Token，严禁无密码暴露公网；Shell / 外部发信 / 手机联动继续强制走手机审批卡片 |

---

## 五、 建议执行节奏与里程碑验收总览

| 阶段 | 核心交付 | 需不需要重装手机 APK | 体感提升 |
|---|---|---|---|
| **阶段 1（MCP 真生态）** | `mcp_hub.py` + 预置 `12306/fetch/filesystem` + 手机端真 MCP 开关 | 轻更新 1 次 APK（设置页真开关） | 查车票/查数据/出表从 2 分钟降到 **10 秒内**，100% 准 |
| **阶段 2（`browser-use` 网页引擎）** | `browser_use_bridge.py` + 共享持久化 Chrome CDP + 接管暂停/续跑 | **不需要**（纯电脑端升级） | 复杂网页（QQ 邮箱/电商/表单）操作成功率与容错翻倍 |
| **阶段 3（DSH 旗舰内核）** | `dsh_bridge.py` + `grokbot-bridge-mcp` + 双引擎热切换 | 轻更新 1 次 APK（设置页引擎切换） | 拥有 `dsh-Go` 同款 DeepSeek Harness 工业级电脑大脑 |
| **阶段 4（5G 跨网穿透）** | `start-local.ps1 -Remote`（`cloudflared` + 强制 Token + Tailscale）+ 一键绑定 | 轻更新 1 次 APK（一键配对） | 出门用 5G 随时随地连家里电脑，彻底摆脱同 Wi-Fi 限制 |

> **下一步建议**：如果你认可这份计划书，最稳的推进顺序是 **先干阶段 1 + 阶段 2（MCP 生态 + `browser-use` 共享 Chrome 挂载）**，立刻就能把查票做表和复杂网页操作拉满，验收丝滑后再顺势接入 **阶段 3（DSH 内核）** 和 **阶段 4（5G 跨网穿透）**。
