# CODEX 执行指导书｜云端智能体内核 V5 大改（P7–P10）

> **致 Codex**：本文档是 `d:\phone-work\cloud-backend` 云端执行引擎的直接工程实施规范。
> 配套架构调研与痛点分析见：[CLOUD_AGENT_ULTIMATE_OVERHAUL_PLAN.md](CLOUD_AGENT_ULTIMATE_OVERHAUL_PLAN.md) 与 [HANDOVER_FOR_AI.md](HANDOVER_FOR_AI.md)。
> **唯一核心目标**：在不破坏现有任何功能与前端 UI 的前提下，把云端执行内核升级为「快慢脑协同 + 计划板 + 超级 CodeAct + AXTree/SoM 混合浏览器 + 分级破局 + 三道自动验收 + 经验沉淀」，让开放式全新陌生任务的真实模型端到端完成率达到 **≥95%**。

---

## 0. 当前最新基线（上一任 AI 刚完成的工作 — 请在此基础上直接从 P7 开始！）

在动手前请先确认以下已完成成果，**切勿重复开发、切勿回滚覆盖**：

1. **前期路线图 P1–P6 均已完成并收口**（原 73 项测试全部通过）。
2. **安全密码盒 + 高清二维码直发已落地**：`request_secure_credential`（Secure Store 加密卡片 + 后端内存盲填）与 `browser_capture_qr`（跨 iframe 精确定位放大发进聊天）已跑通并实测通过。
3. **前端 Apple Liquid Glass 视觉精修与交互收口已完成（`grok-bot-v3.1.4.apk` / `versionCode=23`）**：
   - 端云分流已收口为默认云端 + 明确“在手机上/去某 App”走 `mobile-use`；输入框上方已精简为单个「云端电脑（可点击固定）」胶囊；
   - 已移除「说完直发」，思考/操作过程已改为单行可折叠进度条（默认折叠显示最新一步，点击展开）；
   - **因此本轮严禁改动 `src/` 前端与 `android/` 原生代码！**
4. **12 场景真实模型 QA 压测与 4 项真实 Bug 已修复**：
   - `app/runner.py`：扩展了 `12306` 触发正则（覆盖 `高铁/动车/火车/列车/车次`）并通用化了 `share_file` 去重（不再只去重 `.ics`，防止 `save_document` + `share_file` 发重复附件）；
   - `app/office_tools.py` + `app/tools.py`：修复 `table_png` 遇到 emoji（`✅❌⚠️⭐`）缺字形崩溃问题，并按表格标题自动命名 PNG；
   - `app/tools.py`：`_list_workspace("")` 根目录自动展开最近 20 个 `uploads/` 和 `artifacts/` 文件；
   - `app/mcp_websearch_server.py`：增加 Bing 模板垃圾过滤与 DuckDuckGo/360 回退。
5. **全网 31 个标准 MCP Server 已全部配置完成并入库（刚刚完成）**：
   - **11 个免 Key 开箱即用内置 Python MCP**（全部 `enabled=True` 且已实测通过）：原有 5 个（`websearch`, `fetch`, `12306`, `weather`, `calendar`）+ **刚新建的 6 个**：
     - `app/mcp_finance_server.py`（汇率换算 / A股港股美股实时行情 / BTC·ETH·SOL 币价）
     - `app/mcp_knowledge_server.py`（中英文维基百科 / arXiv 论文 / GitHub 仓库检索）
     - `app/mcp_hotnews_server.py`（Hacker News / GitHub 飙升 / IT之家 / 少数派 / V2EX / B站热门 / 通用 RSS）
     - `app/mcp_media_server.py`（B站视频信息与分P / YouTube 标题与公开字幕）
     - `app/mcp_time_server.py`（全球城市跨时区含夏令时 / 中国法定节假日与调休倒计时）
     - `app/mcp_sqlite_server.py`（工作区 SQLite 严格只读查表与 SELECT 分析）
   - **5 个免 Key 官方 `npx` 扩展 MCP**（`filesystem`, `sequential_thinking`, `memory_graph`, `playwright`, `context7`）+ **15 个国内外生态 Vault 密钥绑定 MCP**（`amap`, `baidumap`, `feishu`, `tavily`, `brave_search`, `exa`, `firecrawl`, `notion`, `linear`, `github`, `figma`, `supabase`, `cloudflare`, `sentry`, `stripe`），已在 `app/mcp_hub.py` 预配置并写入 `data/mcp_servers.json`（含并行 `warmup_enabled`、通用 `Bearer ` 补齐和缺失密钥友好中文提示）。
   - `app/planner.py` 已接入全部 11 个内置 MCP 的初步提示与路由模式（你在 **P7.3** 中将其升级为“稳固核心集 + `tool_search` 元工具动态解锁”，但务必保留已有测试 `test_smart_tool_pruning_clock_bing_guard_and_reply_preservation` 与 `test_expanded_mcp_catalog_discovery_and_pruning` 的兼容性！）。
6. **当前自动化测试基线**：`cloud-backend/tests/test_cloud_e2e.py` 共 **77 项测试全部通过（77 passed, 0 failed）**。

### 你应该从哪里开始？
- **直接从下面的「阶段一（P7）：P7.1 → P7.5」开始编码**，按 **P7 → P8 → P9 → P10** 顺序逐阶段实施与验收。
- **P7 开始前的第一步**：先用下方隔离命令跑一遍现有 `pytest` 确认本地 77/77 基线全绿，再开始改 P7.1。

---

## 1. 绝对红线与开发环境（开始写代码前必读）

### 不可触碰红线
1. **禁止大改前端与 Android**：本轮 P7–P10 **100% 在 `d:\phone-work\cloud-backend/` 内完成**，不改动 `src/` React UI 布局和 `android/` Kotlin 代码（保持手机 APK 零重装直接生效）。
2. **禁止破坏安全边界**：
   - `app/vault.py` 的脱敏、加密、`domain_matches` 与明文隔离不可弱化；
   - `email_send`、`run_shell`、`phone_bridge`、`routine_propose`、`mcp__calendar__calendar_create` 的审批门（`ApprovalRequired`）不可被绕过；
   - `request_secure_credential`（Secure Store 盲填卡）与 `browser_capture_qr`（高清二维码直发）链路保持 100% 兼容；
   - `run_python` 子进程绝不注入任何 LLM API Key / 邮箱密码 / Vault 明文密钥；
   - 现有 **31 个标准 MCP Server**（含 11 个免 Key 内置 Python MCP）与 **77 项现有后端自动化测试** 必须全部保持绿色通过。
3. **测试隔离要求（Windows 必读）**：
   - 用户电脑上可能同时运行着 `start-local.bat`，锁定了 `d:\phone-work\cloud-backend\data`。
   - 跑 pytest 或自测脚本时，**必须设置独立临时 `GROKBOT_DATA_DIR`**，绝不直接向生产 `data/` 写入脏测试数据：
   ```powershell
   $env:GROKBOT_DATA_DIR = Join-Path $env:TEMP ('grokbot_pytest_' + [guid]::NewGuid().ToString('N').Substring(0,8))
   d:\phone-work\cloud-backend\.venv\Scripts\python.exe -m pytest d:\phone-work\cloud-backend\tests\test_cloud_e2e.py -q
   ```
   - 严禁依赖外部未声明的新系统二进制；新增 Python 依赖需先检查 `.venv` 是否已装，优先使用 `.venv` 内已有库（`httpx`, `websockets`, `openpyxl`, `python-docx`, `pypdf`, `pypdfium2`, `pillow`, `matplotlib`, `pandas`, `beautifulsoup4`, `mcp`, `browser_use`）。

### 当前核心源码地图
- 规划与模型调用：`cloud-backend/app/planner.py`（`CloudModelPlanner`, `_select_tools`, `next_step`）
- 任务编排主循环：`cloud-backend/app/runner.py`（`CloudRunManager._execute_run`, `LoopBreaker`, `_verify_delivery`, `_compact_messages`）
- 工具注册与执行：`cloud-backend/app/tools.py`（`CLOUD_TOOLS_SCHEMA`, `CloudToolExecutor`, `_run_python`, `_office`）
- Python 子进程引导：`cloud-backend/app/python_runtime.py`
- 内置 CDP 浏览器：`cloud-backend/app/browser_handoff.py`（`EXTRACT_PAGE_JS`, `FIND_ELEMENT_XY_JS`, `_NativeCdpSession`, `PersistentCloudBrowser`）
- `browser-use` 桥接：`cloud-backend/app/browser_use_bridge.py`（`surface_endpoint`, `run_batches`, `BrowserUseBridge`）
- MCP 中心：`cloud-backend/app/mcp_hub.py`（31 个 Server，11 个默认启用）
- 办公质检：`cloud-backend/app/office_tools.py`（`validate_excel`, `table_png`, `pdf_process`）
- 持久化与技能：`cloud-backend/app/db.py`、`cloud-backend/app/skills_manager.py`
- 全量测试套件：`cloud-backend/tests/test_cloud_e2e.py`（当前基线：**77 passed**）

---

## 阶段一（P7）：快慢脑协同 + 计划板 + 动态工具发现 + 超级 CodeAct + 并行执行

> **本阶段验收目标**：复杂多步任务会先规划清单、绝不因死正则丢工具、多源只读查询并发提速、Python 脚本零路径踩坑且可直接调用内部只读工具桥。

### P7.1 自适应快慢脑思考路由（`app/planner.py`）
1. 在 `CloudModelPlanner.next_step(...)` 增加参数 `reasoning_mode: str = "fast"`（可选 `"fast" | "deep"`）：
   - `"fast"`：保持现有 DashScope `enable_thinking: False` 极速路径；
   - `"deep"`：对支持思考模式的模型（如 DashScope `deepseek-v4*` / `deepseek-v3.2*` / `qwen3*`）显式传 `enable_thinking: True`（若接口返回 400 不支持则自动回退去掉该字段，保留现有兜底逻辑），并把 `timeout` 提升到 `150s`。
   - **注意**：流式解析 `_completion(...)` 时，若 `delta` 含 `reasoning_content`，**不要**把它当成正文推给用户聊天泡（保持现有静默，只推 `delta["content"]` 和 `done` preview）。
2. 在 `CloudRunManager._execute_run` 决定每轮 `reasoning_mode`：
   - 新增启发式判定 `_is_complex_task(user_text, attachments)`：满足以下任一条件判为复杂任务：字数 ≥ 35 且含多步骤连接词（`并且|然后|顺便|分别|对比|同时|分析|报告|整理并|先.*再`）、或多个附件、或涉及网页表单/多源研究/代码调试。
   - **仅在 3 种情形传 `reasoning_mode="deep"`**：
     1. 复杂任务的 **Turn 1**（战略拆解）；
     2. 刚触发 **Reflexion 破局会诊** 的那一轮；
     3. 刚被 **交付验收网关打回重修** 的那一轮。
   - 其余常规中间执行轮全部走 `"fast"`，兼顾速度与智商。

### P7.2 结构化任务板 `plan_update`（`app/tools.py` + `app/runner.py`）
1. 在 `CLOUD_TOOLS_SCHEMA` 新增工具 `plan_update`：
   ```json
   {
     "name": "plan_update",
     "description": "创建或更新当前复杂任务的执行清单与预期交付物。多步骤任务第1轮必须先写清单，每完成关键节点更新状态。",
     "parameters": {
       "type": "object",
       "properties": {
         "goal": {"type": "string"},
         "deliverables": {"type": "array", "items": {"type": "string"}},
         "steps": {
           "type": "array",
           "items": {
             "type": "object",
             "properties": {
               "id": {"type": "string"},
               "title": {"type": "string"},
               "status": {"type": "string", "enum": ["pending", "in_progress", "done", "blocked"]},
               "note": {"type": "string"}
             },
             "required": ["id", "title", "status"]
           }
         }
       },
       "required": ["steps"]
     }
   }
   ```
2. 执行 `plan_update` 时：持久化写入 `run_dir/plan.json`（只写内存+临时目录，不发附件卡），并把精简摘要挂到 `ctx.plan_board`（在 `ActiveRunContext` 新增字段 `plan_board: dict | None = None`）。
3. **注意力近因复述（不破坏 KV-Cache！）**：
   - 在 `runner.py` 构造每轮 `plan(...)` 请求时，**不要修改历史消息**；仅当 `ctx.plan_board` 存在且距离上次 `plan_update` 超过 2 轮时，在传给模型的临时消息列表末尾附加一条轻量 `system` 或 `user` 进度提示（≤ 250 字，列出未完成步骤与待交付物）。

### P7.3 淘汰死正则裁剪：稳固核心集 + `tool_search` 元工具（`app/planner.py` + `app/tools.py` + `app/runner.py`）
1. **常驻核心工具 `_CORE_TOOLS` 保持固定（保护 KV-Cache）**：
   - 将 `plan_update`、`tool_search`、`run_shell`（仍有 `ApprovalRequired` 审批门，绝不能被死正则藏死！）纳入常驻核心集。
2. **新增 `tool_search(query: str)` 元工具**：
   - 接收关键词或自然语言意图（如 `"股票 汇率"`, `"PDF 合并"`, `"密码箱 登录"`, `"B站 字幕"`, `"飞书"`），在所有 `CLOUD_TOOLS_SCHEMA` + `mcp_hub.openai_tools_schema()` 中按名称/分类/描述做中英文分词与子串打分，返回最相关的前 8 个工具名称、参数简述与说明，同时将其工具名加入本次运行的 `ctx.unlocked_tools: set[str]`。
   - 修改 `CloudModelPlanner._select_tools(..., unlocked_tools: set[str] | None = None)`：始终放行 `unlocked_tools` 中的全部工具（同时兼容旧调用签名，不破坏现有单测！）。
3. **系统提示词附轻量能力索引**：
   - 在 `runner.py` 组装 `sys_prompt` 时，附一段 ≤ 400 字的**精简能力索引表**（仅列已启用的专业工具分组与 MCP 类别名称，如 `finance(汇率/股票/加密)`、`knowledge(维基/arXiv/GitHub)`、`hotnews(热榜/RSS)`、`media(B站/YouTube)`、`time_utils(时区/节假日)`、`sqlite_data(SQLite只读)`、`pdf_process`、`excel_validate`、`vault/QR`、`phone_bridge`，提示模型“若当前工具栏缺少所需工具，立刻调 `tool_search` 一秒解锁”）。

### P7.4 无损外存上下文管理 + 只读工具并发执行（`app/runner.py`）
1. **修复 `_compact_messages` 暴力失忆与 KV-Cache 破坏**：
   - 将触发阈值从 `28000` 提高到 `96000` 字符（~30K tokens，充分发挥 128K 上下文优势）；
   - 将 `_tool_content` 超长溢写阈值从 `10000` 优化为 `12000` 字符，落盘 `tmp/obs_<run_id>_<idx>.txt` 时在摘要中明确标出**总字节数、总行数、前 3500 字 + 尾 2000 字 + 相对路径**，方便模型随时用 `run_python` 精准读取全量数据；
   - 仅当总字符超过 `96000` 时，才对最早的旧工具输出执行压缩，并保留其 `full_path` 索引引用，**绝不销毁最近 6 轮的完整观测与报错堆栈**。
2. **只读工具自动并行执行**：
   - 定义安全只读工具集合 `_PARALLEL_SAFE_PREFIXES_AND_NAMES`：
     - 精确名：`list_workspace`, `read_document`, `email_list`, `vault_list_logins`, `skill_list`, `skill_get`, `list_team_bots`, `excel_validate`, `tool_search`
     - 只读 MCP 前缀：`mcp__websearch__`, `mcp__fetch__`, `mcp__12306__`, `mcp__weather__`, `mcp__finance__`, `mcp__knowledge__`, `mcp__hotnews__`, `mcp__media__`, `mcp__time_utils__`, `mcp__sqlite_data__`（以及 `mcp__calendar__calendar_list`）。
   - 当模型单轮返回 ≥2 个 `tool_calls` 且**全部**属于只读安全集合（且不含 `invalid_arguments` / `breaker` 拦截）时，先统一创建 step entries 并发布进度，再用 `asyncio.gather` 并发执行所有只读工具，最后按原始 `tool_calls` 顺序依次记录结果与 `llm_messages`。

### P7.5 超级 CodeAct：`python_runtime.py` + 只读内部工具桥（`app/python_runtime.py` + `app/tools.py` + `app/codeact_bridge.py`）
1. **新建 `app/codeact_bridge.py` — 仅限本机 `127.0.0.1` 的一次性只读工具代理**：
   - 当 `_run_python` 启动时，起一个轻量局部 `asyncio` HTTP server（或复用主服务内独立内部路由，绑在 `127.0.0.1` 随机端口 + 每次 run 独立一次性随机 Bearer Token，**严禁暴露到公网/局域网**，运行完即销毁）。
   - **严格安全白名单**：只允许 Python 脚本通过该桥调用**纯只读工具**：`web_search`、`news_search`、`fetch_webpage`、`read_document`、`list_workspace` 及已启用的只读 MCP 工具（`12306` / `weather` / `finance` / `knowledge` / `hotnews` / `media` / `time_utils` / `sqlite_data`）。
   - **绝不允许通过该桥调用**：`email_send`、`run_shell`、`phone_bridge`、`calendar_create`、`vault`、`browser_fill_credential` 等任何写/敏感操作！返回结果同样经过 `vault.clean(...)` 脱敏。
2. **升级 `app/python_runtime.py`**：
   - 在注入运行环境前，自动暴露易用的标准辅助模块 `gb`（可通过 `import grokbot_sdk as gb` 或内置全局变量使用）：
     - `gb.WORKSPACE`（`Path` 对象，指向真实 `workspace` 根目录）
     - `gb.UPLOADS`（`workspace/uploads`）、`gb.ARTIFACTS`（当前 `run_dir/artifacts`）
     - `gb.resolve(path)`：智能查找文件——先查当前 `cwd`，找不到自动回退查 `workspace/`、`workspace/uploads/`、`workspace/artifacts/`，彻底消灭相对路径 `FileNotFoundError`！
     - `gb.mcp(server, tool, **kwargs)`、`gb.search(query, max_results=6)`、`gb.fetch(url)`、`gb.read_doc(path)`：同步封装调用只读内部工具桥，支持在 `ThreadPoolExecutor` 里并发拉 10 个数据源再一次性清洗制表！
   - 保持现有自动中文字体配置 `setup_fonts()`，并额外设置 `openpyxl` / `pandas` UTF-8 友好默认选项。
3. **在 `tools.py` 的 `run_python` 工具描述与 `SYSTEM_TEMPLATE` 中写明 `gb` 用法**（3 行极简示例），让模型面对批量抓取/多表合并/陌生格式转换时主动写出干净的 CodeAct 代码。

### P7 阶段必过测试
在 `tests/test_cloud_e2e.py` 新增 `test_p7_adaptive_reasoning_planboard_toolsearch_and_codeact`：
- 验证复杂任务 Turn 1 传 `enable_thinking=True`，后续常规轮传 `enable_thinking=False`；
- 验证 `plan_update` 写入 `plan.json` 并在 `ctx.plan_board` 更新；
- 验证 `tool_search("股票")` 即使未在正则命中也能动态解锁 `mcp__finance__get_stock_quote`；
- 验证单轮 3 个只读 MCP 调用真实并发执行（用 mock `asyncio.sleep(0.25)` 断言总耗时 `< 0.55s`）；
- 验证 `run_python` 脚本通过 `gb.resolve("uploads/x.csv")` 无报错读到工作区上传文件，且通过 `gb.mcp("time_utils", "get_china_holiday_info", date_or_year="2026-10-01")` 成功取数，同时验证通过桥尝试调用 `email_send` / `run_shell` 被严格拒绝（403）！

---

## 阶段二（P8）：下一代混合浏览器内核（AXTree + Set-of-Mark + 6 个新原子能力 + 修复 `browser-use`）

> **本阶段验收目标**：能穿透 Shadow DOM / iframe 看懂现代 SPA 网页；遇到图标/Canvas 可用红框编号精准点击；能按键/选下拉/传文件/切标签页/直接抽表格与 XHR JSON；`browser-use` 不再 2 步误杀、不误配纯文本模型、不误拦新标签页。

### P8.1 CDP 无障碍树（AXTree）+ Shadow DOM 穿透 + 元素编号缓存（`app/browser_handoff.py`）
1. 在 `_NativeCdpSession` 中升级 `read_page(...)`：
   - **增强 DOM 遍历 JS**：递归穿透 `el.shadowRoot` 以及同源 `iframe`，元素上限从 `90` 提高到 `160`，优先保留视口内交互元素并按“表单输入 → 按钮/链接 → 选项卡/下拉”排序，附带 `disabled`、`checked`、`value`（password 类型必须脱敏为 `"***"`！）。
   - **融合 CDP `Accessibility.getFullAXTree`（带优雅降级）**：尝试通过 CDP `Accessibility.getFullAXTree` 拉取可交互节点（`button`, `link`, `textbox`, `combobox`, `checkbox`, `radio`, `tab`, `menuitem`）的语义 `name`、`role`、`value` 与 `backendDOMNodeId`，补全无文本图标按钮的 `aria-label`，再用 `DOM.getBoxModel` 或 DOM 匹配补坐标；若该页 CDP AXTree 不可用则无缝回退到增强 Shadow-DOM 遍历结果。
   - **元素编号会话缓存**：每次 `read_page` 把 `[1..N]` 元素坐标与 selector 缓存在 `PersistentCloudBrowser` 当前页状态中，使 `browser_click(element_id=17)` 和 `browser_type(element_id=5, text=...)` 可以直接按编号精准操作！
2. **Set-of-Mark（红框编号标注截图）**：
   - 在 `browser_screenshot` 新增可选参数 `annotate: bool = True`（默认开启，当页面已有元素缓存或实时读取交互元素后，用 Pillow 在截图副本上为可见交互元素绘制清晰半透明边框 + 高对比黑底白字编号标签 `[1]..[60]`，避免遮挡文字中心），发给视觉模型看图！
   - 保留 `send_image_to_chat` 为纯净无红框原始截图（给用户看的图保持美观干净）。

### P8.2 补齐 6 个必杀浏览器原子工具（`app/browser_handoff.py` + `app/tools.py`）
在 `CLOUD_TOOLS_SCHEMA`、`CloudToolExecutor` 和 `PersistentCloudBrowser` 中新增以下 6 个工具（全部严格遵守 `browser.handoff.agent_action(run_id)` 锁机制）：
1. **`browser_press_key(key: str, modifiers: list[str] = [])`**：通过 CDP `Input.dispatchKeyEvent` 发送真实按键（支持 `Enter`, `Escape`, `Tab`, `Backspace`, `Delete`, `ArrowDown`, `ArrowUp`, `Space` 及 `Control+a` 等组合键）。
2. **`browser_select_option(selector_or_id: str, value: str)`**：支持原生 `<select>` 设值并派发 `input`/`change` 事件，也支持点击自定义下拉组件后按文字选子项。
3. **`browser_upload_file(selector_or_id: str, workspace_path: str)`**：先用 `_resolve_readable_file` 校验文件位于工作区内部，再用 CDP `DOM.getDocument` + `DOM.querySelector`（穿透 Shadow DOM/iframe，或定位当前页唯一 `input[type=file]`）+ `DOM.setFileInputFiles(files=[abs_path])` 完成真实网页文件上传！
4. **`browser_wait(mode: "network_idle"|"text"|"selector"|"seconds", value: str = "", timeout_sec: float = 10.0)`**：轮询等待目标文字/选择器出现或页面 `document.readyState === 'complete'` 且 DOM 稳定 500ms，最长限制 15s。
5. **`browser_tabs(action: "list"|"switch"|"close", target_id: str = "")`**：列出当前 Bot 可见的页面标签页（标题+URL+ID）、切换到目标新开的标签页、或关闭多余子标签页（禁止关闭最后一个标签页）。
6. **`browser_extract(mode: "tables"|"links"|"json_apis"|"eval_readonly", expression: str = "")`**：
   - `tables`：一次性提取当前页（含 Shadow DOM / iframe）所有 `<table>` 和 ARIA `role="table"` 的表头与二维行数据，直接返回干净 JSON；
   - `links`：提取页面所有有效链接与锚文本；
   - `json_apis`：被动开启 CDP `Network.enable`（轻量环形缓冲区，只缓存当前页最近 20 条 `application/json` 响应的 URL、状态码和前 4KB 脱敏正文，过滤掉含 cookie/token/password 的敏感字段），让模型直接读网页自己拉回来的干净接口 JSON！
   - `eval_readonly`：执行受限只读 JS 表达式提取结构化数据（静态拦截 `fetch`/`XMLHttpRequest`/`document.cookie`/`localStorage`/`sessionStorage`/`window.open`/赋值提交等副作用）。

### P8.3 修复 `browser_use_bridge.py` 三处核心缺陷
1. **修复模型错配**：检查 `cfg["model"]` 是否具备视觉能力；在 DashScope 下若主模型是纯文本模型（如 `deepseek-v4*` / `deepseek-v3*` / `qwen-plus`）：
   - 方案优先：给 `browser-use` 的 `Agent` 自动传 `use_vision=False`（走 `browser-use` 极速 DOM/AXTree 文本模式，速度提升 3 倍且绝不因模型不支持图片 400 崩溃），或当调用方显式要求 `use_vision=True` 时切换 `cfg["vision_model"]`（`qwen3.8-omni-flash` / `qwen3-vl-plus`）！
2. **修复 `run_batches` 2 步强行打断**：
   - 将单次 `batch` 调整为 `min(6, remaining)`，不再每 2 步就硬插提示语；
   - 页面无变化检测增加 URL、DOM 节点数、`innerText` 长度和活跃元素位置联合指纹，只有连续 2 个 batch（或 4 步）完全无变化且无弹窗/新标签页才停止。
3. **修复 `surface_endpoint` 误拦新标签页**：
   - 允许页面点击合法派生出的新标签页（维护 `allowed_targets: set[str]`，把该 `surface_id` 打开的新 target 加入白名单，只拦截其他 Bot 的隔离标签页与 `Browser.close`），并在 `run_task` 结束后同步最新焦点标签页。
4. **注册密码箱与二维码动作**：在 `browser-use` 的 `custom_tools` 中补充 `capture_qr_to_chat`（复用 `browser.capture_qr_png`），与主引擎能力对齐。

### P8 阶段必过测试
在 `tests/test_cloud_e2e.py` 新增 `test_p8_browser_axtree_som_new_actions_and_extract`：
- 起一个本地临时测试 HTML 页面（包含 Shadow DOM 按钮、原生 `<select>`、`<input type="file">`、`<table>`、以及一个 `fetch('/api/items')` 返回 JSON）；
- 验证 `browser_read_page` 穿透 Shadow DOM 识别出按钮并支持 `element_id` 点击；
- 验证 `browser_screenshot(annotate=True)` 生成带标注的有效图像；
- 验证 `browser_select_option`、`browser_press_key`、`browser_upload_file` 真实生效；
- 验证 `browser_extract(mode="tables")` 精准抽回二维数组、`browser_extract(mode="json_apis")` 捕获到 `/api/items` JSON；
- 验证 `browser_use_bridge` 在纯文本主模型配置下不会误传 vision 报错。

---

## 阶段三（P9）：五级自动换道 + Reflexion 破局会诊 + 三道交付质检网关

> **本阶段验收目标**：不再一报错就粗暴熔断杀任务；遇阻自动换路线并拉起慢脑会诊；交付前的 Excel 公式错、图表白图/文字重叠/乱码、漏掉子任务能在发给用户前被自动拦下并修好。

### P9.1 智能故障分类器 + 进展守卫 + Reflexion 破局会诊（`app/runner.py`）
1. **新建 `app/recovery.py`**，封装：
   - **`classify_failure(tool_name, result_obj) -> FailureKind`**：返回 6 类标签：`rate_limit_or_403` | `element_not_found_or_noop` | `code_runtime_error` | `auth_or_captcha` | `invalid_args` | `unreachable_source` | `other`。
   - **`ProgressTracker`**：追踪每轮的**真实状态进展**（新生成的 artifact、新访问的有效 URL、新增的 `PlanBoard` 完成步骤数、首次成功拉回的新数据源）。
   - **升级 `LoopBreaker` 协同逻辑**：
     - 保留防真死循环兜底（同一完全相同参数调用第 3 次仍拦截，保持现有测试语义兼容）；
     - 将“首次同类错误达 2 次”或“连续 3 轮零状态进展”从直接杀任务改为 **触发 1 次 Reflexion 破局会诊**：
       - 把下一轮 `reasoning_mode` 强制设为 `"deep"`（开启 Thinking）；
       - 按故障类型注入精准的**五级升级阶梯换路指令**：
         - `rate_limit_or_403` → 禁止重刷同一搜索源，立刻换其他 MCP（`knowledge`/`hotnews`/`finance`/`fetch`）或直接用已有真实数据进交付；
         - `element_not_found_or_noop` → 自动先 `browser_wait` + 抓带红框编号的 `browser_screenshot(annotate=True)` 切视觉脑，或用 `browser_extract(mode="json_apis")` 绕过 UI；
         - `code_runtime_error` → 列出当前工作区真实文件与完整最后 25 行 traceback，要求修复代码或换纯标准库实现；
         - `auth_or_captcha` → 引导按「`vault_list_logins` → `browser_fill_credential` / `request_secure_credential` / `browser_capture_qr` / `browser_request_takeover`」链路交接。
       - 每个 run 最多允许 **2 次 Reflexion 会诊**；若会诊换路后仍连续失败，才体面收尾并如实汇报已完成成果与精确卡点。
   - **提升复杂任务步数上限**：当 `ProgressTracker` 检测到持续正向进展（有新步骤完成或新文件产出）时，动态将 `MAX_TURNS` 从 `24` 放宽至 `32`（硬上限 `32` 防失控）。

### P9.2 独立三道交付验收网关（新建 `app/verifier.py`，接入 `runner.py`）
在 `runner.py` 中模型宣称 `done`（或 `text_only` 结束）之前，调用 `DeliveryVerifier.verify(...)`，若未通过且 `verify_retries < 2`，把具体可执行的缺陷列表打回给模型自修（且修稿轮切 `reasoning_mode="deep"`）：

1. **关卡 A：确定性文件与清单质检（0 延迟，必跑）**：
   - 复用现有 `_verify_delivery` 的存在性与格式匹配逻辑；
   - **Excel 强制校验**：凡交付物包含 `.xlsx`/`.xlsm`，自动调用 `office_tools.validate_excel(path)`；若 `issue_count > 0`（如 `#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, 空表），直接返回失败及精确工作表/单元格列表打回修公式！
   - **图片基础健康检查**：凡交付物包含 `.png`/`.jpg`（且非原始网页截图），用 Pillow 检查分辨率（宽 ≥ 300px）与像素标准差（`stddev > 4.0`，防止生成纯白/纯黑废图）；
   - **PDF / DOCX / CSV 非空校验**：PDF 页数 ≥ 1 且能打开、DOCX 含段落或表格、CSV 行数 ≥ 2 且无明显编码乱码；
   - **`PlanBoard` 闭环检查**：若存在 `ctx.plan_board`，检查是否有关键 `pending` 步骤被遗漏未做且未在答复中说明原因。
2. **关卡 B：轻量视觉质检 Critic（仅对本次 `run_python` 新画的图表 `.png` 触发，最多抽检 2 张）**：
   - 仅当当前 planner 是真实 `CloudModelPlanner` 且配置了可用视觉模型时执行（单测里的 `ScriptedPlanner` 自动跳过，不拖慢单测）：
   - 发送低 Token 缩略图给 `vision_model`，要求返回极简 JSON：`{"pass": true/false, "issues": ["..."]}`，专门检查：**① 中文是否出现方块乱码 `□`；② 标签/标题/图例是否严重重叠或被画布边缘裁切；③ 图表是否为空白或明显错位**。
   - 若 `pass == false`，把 `issues` 直接反馈给主循环让 `run_python` 调整 `figsize` / `tight_layout` / 旋转 x 轴标签后重画并覆盖产出！若视觉 API 临时不可用，静默降级放行（绝不因质检接口波动阻断正常交付）。
3. **关卡 C：反幻觉与状态核对**：
   - 保留现有 `仅用 MCP` 强制数据源核查；
   - 若最后一步是 `browser_click` / `browser_type` 类的提交操作但后续没有 `browser_read_page` / `browser_screenshot` 确认结果，提示模型先核对页面状态再宣称提交成功。

### P9 阶段必过测试
在 `tests/test_cloud_e2e.py` 新增 `test_p9_reflexion_recovery_and_delivery_verifier`：
- 验证生成含 `#DIV/0!` 错误公式的 `.xlsx` 时，验收网关自动拦下打回，模型修复后第 2 次验收通过并只交付修复后的正确文件；
- 验证 `run_python` 生成纯白废图 `.png` 时，确定性图片质检拦下打回重画；
- 验证连续 2 次触发 `rate_limit_or_403` 时触发 Reflexion 慢脑会诊而非直接崩溃，换路线后成功交付。

---

## 阶段四（P10）：跨任务经验沉淀（Auto-Playbook）+ 50 题陌生难题盲测验收

> **本阶段验收目标**：做过一次的复杂新任务自动沉淀脱敏经验卡，下次同类任务直达最优解；搭建 50 题覆盖全场景的真实模型盲测基准脚本并跑出 ≥95% 合格率。

### P10.1 轻量经验库（`app/db.py` + `app/playbooks.py` + `app/runner.py`）
1. **在 `app/db.py` 的 `SCHEMA_SQL` 增加独立表 `playbooks`**（`CREATE TABLE IF NOT EXISTS`，向后 100% 兼容现有数据库）：
   ```sql
   CREATE TABLE IF NOT EXISTS playbooks (
       id TEXT PRIMARY KEY,
       domain_or_topic TEXT NOT NULL,
       keywords TEXT NOT NULL,
       summary_md TEXT NOT NULL,
       tool_pattern TEXT NOT NULL DEFAULT '',
       success_count INTEGER NOT NULL DEFAULT 1,
       updated_at REAL NOT NULL,
       created_at REAL NOT NULL
   );
   CREATE INDEX IF NOT EXISTS idx_playbooks_updated ON playbooks(updated_at DESC);
   ```
2. **新建 `app/playbooks.py`**：
   - **检索（任务开始前，0ms 本地匹配）**：根据 `user_text` 的关键词/域名从 `playbooks` 匹配 Top-2 经验卡（排除过期或低相关条目），以 ≤ 300 字注入 `sys_prompt`（标明“历史成功避坑参考”）。
   - **异步提炼（任务成功后后台执行，绝不拖慢用户收到回复）**：
     - 触发条件：本次任务 `outcome == "succeeded"`、有效工具步数 `>= 4`、且中途发生过至少 1 次工具错误/换路/验收打回（说明是有价值的“踩坑后攻克”经验）；
     - 用轻量文本调用将「任务类型 + 最终成功的工具路线 + 避坑要点」提炼成 ≤ 250 字的通用规则，**必须经 `vault.redact_secrets` 与正则脱敏（剥离邮箱/手机号/账号/私有姓名/具体金额）**后写入或合并进 `playbooks` 表。

### P10.2 50 题真实陌生难题盲测框架（`tests/benchmark_v5_unseen.py`）
1. 新建 `cloud-backend/tests/benchmark_v5_unseen.py`（独立运行脚本，不放进默认 `pytest` 以免 CI 消耗真实模型额度）：
   - 自动创建隔离临时 `GROKBOT_DATA_DIR`，只读取用户真实配置的模型 API Key（只读拷贝设置），绝不污染生产数据库；
   - 包含 **6 大类 50 个真实开放陌生任务**（涵盖多源调研+制表、陌生网页交互/Shadow DOM/表格抓取、脏数据 Excel+公式校验、多 PDF+Word+可视化图表、无专用工具的 CodeAct 跨界任务、反爬/不存在域名/中途插话/多轮修订对抗）；
   - 对每题自动做 **程序化硬验收**（非空回答、真实可读文件、Excel 零公式错、图表非白图、无重复附件、无虚假完成、记录耗时/步数/是否触发 Reflexion/是否触发验收自修），生成 `V5_BENCHMARK_REPORT.md` 报告。
2. 验收硬指标：
   - 全量 `pytest tests/test_cloud_e2e.py`：**100% 通过（≥ 81 passed，0 failed）**；
   - 真实模型盲测（先抽跑 20 题核心集验证，再跑满 50 题）：**一次交付合格率 ≥ 95%，公式/坏图/假完成硬伤率 0%**。

---

## 给 Codex 的直接开干指令（复制下面这段直接发给 Codex）

```text
请先阅读 d:\phone-work\CODEX_V5_IMPLEMENTATION_GUIDE.md（含第 0 节“最新基线交接”）和 d:\phone-work\CLOUD_AGENT_ULTIMATE_OVERHAUL_PLAN.md。

最新进展说明（你无需重做，直接在此基础上推进）：
- P1–P6、Secure Store 密码盒、高清二维码直发、v3.1.4 前端精修、12 场景 QA 4 项修复，以及 31 个标准 MCP（含 11 个免 Key 内置 Python MCP：websearch/fetch/12306/weather/calendar/finance/knowledge/hotnews/media/time_utils/sqlite_data）均已完成，当前后端基线为 77/77 pytest 全绿。

请你直接从「阶段一（P7）」开始，按 P7 -> P8 -> P9 -> P10 顺序实施云端智能体内核 V5 升级：
1. 严格遵守第 1 节红线：只改 d:\phone-work\cloud-backend\，不动 src/ 前端和 android/ APK；不破坏 Vault 加密隔离、审批门、Secure Store、二维码直发和现有 31 个 MCP。
2. 先用隔离的 GROKBOT_DATA_DIR 跑一次 pytest 确认 77/77 基线全绿，然后逐阶段编码、补齐该阶段自动化测试并全量跑绿后再进下一阶段：
   $env:GROKBOT_DATA_DIR = Join-Path $env:TEMP ('grokbot_pytest_' + [guid]::NewGuid().ToString('N').Substring(0,8)); d:\phone-work\cloud-backend\.venv\Scripts\python.exe -m pytest d:\phone-work\cloud-backend\tests\test_cloud_e2e.py -q
3. P10 完成后，运行 tests/benchmark_v5_unseen.py 做真实模型陌生任务盲测，遇到失败样本直接定位修复并复测，最后汇报各阶段改动清单、全量 pytest 结果与真模型验收报告。
```
