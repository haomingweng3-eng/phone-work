# Grok Bot 真软件化：全量后端功能补齐与架构实现规划（Codex 执行指南）

> **目标读者**：接手本项目的 **Codex**（或任意自主编码 Agent）。
> **前置必读**：开始前请先阅读 [HANDOVER_FOR_AI.md](HANDOVER_FOR_AI.md) 了解现有目录、环境、构建命令与历史深坑。
> **核心目标**：把当前已经具备雏形的前端壳子与云电脑内核，补齐为**真正可日常使用的完整 Grok Bot 级软件**——消灭所有硬编码假数据/空壳按钮，补齐官方 Grok Bot 核心后端能力（持久电脑、真语音通话、真定时/事件自动化、真项目知识库、真文件与成果管理、Skills 技能与录屏示教、多 Bot 协作、加密保险库 Vault、全文检索与完整 MCP 生态）。

---

## 0. 给 Codex 的硬性工程纪律（严格遵守）

1. **⛔ 严禁大改前端 UI 风格与布局**：
   - 现有手机端 UI（仿 Grok Bot 极简白底 + `#F2F2F7` Apple Grouped 卡片 + Liquid Glass 顶栏/底栏 + 顶部状态栏安全区下移）已定型，用户非常满意。
   - **只允许**：在现有卡片/列表/弹窗内把假状态替换成真实后端数据，或按原有 Apple/Liquid Glass 风格补最小必要的交互控件（如删除图标、立即运行按钮、技能标签）。
   - **严禁**：改配色主题、改字体层级、重构页面导航骨架、加回已删除的页内悬浮麦克风球。
2. **⛔ 严禁将宿主机 Windows 真实桌面工具暴露给 LLM**：
   - 保持云端隔离 Chrome 浏览器（`PersistentCloudBrowser`）为唯一 AI 网页操作目标，不暴露 `desktop_*` 给模型。
3. **✅ 增量小步提交 + 每阶段必跑测试**：
   - 严格按 **Milestone M1 → M8** 顺序推进，每完成一个 Milestone 必须：
     1. 后端补齐对应单元测试 / E2E 测试并跑通 `pytest`；
     2. 前端跑通 `npm run build`（`tsc -b && vite build` 零报错）；
     3. 确认 SQLite 迁移兼容旧库 `cloud-backend/data/grokbot.db`（`ALTER TABLE ... ADD COLUMN` 幂等迁移，绝不能删库重建导致用户数据丢失！）。
4. **✅ 兼容现有防踩坑机制**：
   - 国内 API 保持 `trust_env=not is_domestic` 绕过 Clash 代理；
   - `db.list_messages` 保持倒序取最新 N 条再正序还原；
   - 云端图片预览一律走 `CloudImage.tsx`（`fetch + Bearer -> Blob URL`）；
   - Windows `.bat` / `.cmd` 保持纯 ASCII + CRLF。

---

## 1. 全量功能缺口审计（官方 Grok Bot 对标 × 当前代码逐项排查）

下表基于对 `src/` 与 `cloud-backend/` 的逐行源码审计，列出所有**“界面看着有、实际没真功能”**以及**官方 Grok Bot 核心缺失能力**：

| # | 功能域 | 官方 Grok Bot 能力 | 当前项目实况（源码定位） | 状态 | 归属阶段 |
|---|---|---|---|---|---|
| 1 | **持久化存储 & 磁盘清理** | 真实工作区/缓存用量监控与清理 | `SettingsView.tsx:1039-1058` 写死 `18.4 GB / 100 GB`，点「磁盘清理」仅 `setDiskCleaned(true)` 改成 `14.2 GB`，**无任何后端调用** | 🔴 纯假 | **M1** |
| 2 | **全局「先询问」与通知开关** | 敏感操作审批策略 + 仅重要变化推送 | `SettingsView.tsx:69-70, 1340-1382` 纯前端 `useState`，重启即丢，后端 `tools.py`/`runner.py` 未读取 | 🔴 纯假 | **M1** |
| 3 | **Bot 详情页记忆与审批规则** | 每个 Bot 独立的记忆库、指令与审批策略 | `App.tsx:168-169, 761-835` 保存 Bot 时直接丢弃 `data.memory` 和 `data.autoReview`，`db.py` `bots` 表无 `auto_review` 字段 | 🔴 未落库 | **M1** |
| 4 | **用户资料卡与离线假连接器** | 真实用户资料与真实连接状态 | `HomeView.tsx:99-107` / `SettingsView.tsx:287-300` 写死「示例用户 / Premium / 在线」；`App.tsx:1027-1035` 离线连接器切换写死 `demo@example.com` | 🔴 纯假 | **M1** |
| 5 | **首页「对话」快速会话** | 多线程持久会话、自动命名、删除同步 | `App.tsx` 未加载 `bootstrap().quick_threads`，一直显示 `mockData`；新建/删除仅改内存；发消息会被强行跳进 `bot-guide` | 🔴 半假 | **M2** |
| 6 | **全局搜索（消息/文件/项目）** | 搜跨天对话、产物文件、记忆、决定 | `HomeView.tsx:57-72` 仅内存过滤 Bot 名与对话标题，搜不到聊天内容和文件 | 🟡 残缺 | **M2** |
| 7 | **真流式回复 + 运行统计** | 实时打字机输出、步骤持久化、用量统计 | `runner.py` 等整轮结束才吐整条消息，刷新会丢运行中步骤；`runs` 表无 token/耗时/费用统计 | 🟡 残缺 | **M2** |
| 8 | **自动化任务（定时 & 事件）** | 自然语言频率、邮件/网页/Webhook 真事件触发、手动试跑、执行历史 | `App.tsx:982` 把所有定时都**写死为 `'0 9 * * *'`**；「事件触发」只是假标记；UI 无「立即运行」「删除」「历史记录」按钮 | 🟡 半残 | **M3** |
| 9 | **项目空间（Projects）** | 建/改/删项目、项目知识库 `pinned_memory_md`、项目文件目录、绑定 Bot 与专属对话 | `ProjectsView.tsx` 仅只读列表，点卡片只跳第一个 Bot；`App.tsx:265-266` 写死关联前 2 个 Bot 和全量文件数 | 🔴 壳子 | **M4** |
| 10 | **照片库 & 文件工作区** | 文本/表格/PDF 真实预览、删除/重命名/归档到项目、Android 原生下载与系统分享、「继续修改」带文件上下文 | `LibraryView.tsx` 无删除、无真预览（`excerpt` 写死 SHA-256 字符串）、WebView `<a download>` 在 Android 上易失效、「继续修改」不带文件引用 | 🟡 残缺 | **M4** |
| 11 | **实时语音通话（Voice Mode）** | 连续语音对话、语音直接下达电脑/手机任务、语音播报回复、静音/打断、转写落库 | `VoiceCallOverlay.tsx:22-39` **100% 假动画**（3 句写死字幕每 3.5 秒轮播，无录音/无 ASR/无 LLM/无 TTS） | 🔴 纯假 | **M5** |
| 12 | **Skills（可复用工作流技能）** | 把成功任务保存为命名技能，跨对话复用与自动触发 | **完全缺失** | ⚫ 缺失 | **M6** |
| 13 | **Teach a Task（浏览器示教录制）** | 接管电脑操作一遍，自动归纳成可复用的 Skill | **完全缺失** | ⚫ 缺失 | **M6** |
| 14 | **多 Bot 团队协作（A2A 委派）** | 主 Bot（Guide）向专业 Bot 分派子任务并汇总结果 | **完全缺失**（各 Bot 之间孤立，无互调工具） | ⚫ 缺失 | **M6** |
| 15 | **安全凭证保险库（Vault）** | API Key / 邮箱授权码 / 网站凭据 / MCP 密钥落盘加密 + 日志脱敏 | 当前 `grokbot.db` 和 `mcp_servers.json` 全明文存储 | 🔴 风险 | **M7** |
| 16 | **开箱即用高频生态连接器** | 网页搜索、天气、日历日程、GitHub/Notion 预设、外部消息推送（飞书/钉钉/Bark） | 当前仅有内置 12306 + WebFetch + 简单 IMAP/SMTP，搜普通信息仍被迫开重型浏览器 | 🟡 偏少 | **M7** |
| 17 | **DSH 流式进度 & 浏览器智能路由** | DSH 子进程实时步骤推送；`browser-use` / `builtin_cdp` 自动容错路由 | `dsh_bridge.py` 执行期间前端只看到静态转圈；引擎切换纯手动 | 🟡 待补 | **M8** |
| 18 | **离线推送 & 系统自检诊断** | 手机断网补发通知队列、后端健康自检面板、完整自动化回归 | 断线期间的 `push_notification` 直接丢失 | 🟡 待补 | **M8** |

---

## 2. 数据库 Schema 增量迁移规范 (`cloud-backend/app/db.py`)

**重要原则**：新增一个幂等的 `self._migrate_schema()` 方法，在 `Database.__init__()` 中紧跟 `_init_schema()` 调用。对既有表使用 `PRAGMA table_info(<table>)` 检查列是否存在后再 `ALTER TABLE ... ADD COLUMN`，绝不破坏用户现有 `grokbot.db` 数据！

### 新增列（既有表）
1. **`bots` 表**：
   - `auto_review INTEGER NOT NULL DEFAULT 1`
   - `model_override TEXT NOT NULL DEFAULT ''`
   - `default_project_id TEXT DEFAULT NULL`
   - `connected_apps_json TEXT NOT NULL DEFAULT '[]'`
2. **`threads` 表**：
   - `pinned INTEGER NOT NULL DEFAULT 0`
   - `archived INTEGER NOT NULL DEFAULT 0`
3. **`runs` 表**：
   - `model_used TEXT NOT NULL DEFAULT ''`
   - `prompt_tokens INTEGER NOT NULL DEFAULT 0`
   - `completion_tokens INTEGER NOT NULL DEFAULT 0`
   - `duration_ms INTEGER NOT NULL DEFAULT 0`
   - `engine_used TEXT NOT NULL DEFAULT 'native_mcp'`
4. **`automations` 表**：
   - `trigger_type TEXT NOT NULL DEFAULT 'schedule'` (`'schedule' | 'email_watcher' | 'webpage_watcher' | 'webhook'`)
   - `trigger_config_json TEXT NOT NULL DEFAULT '{}'`（如发件人/主题关键词、监控 URL、CSS 选择器等）
   - `hook_token TEXT NOT NULL DEFAULT ''`（Webhook 专属触发令牌）
   - `last_status TEXT NOT NULL DEFAULT 'idle'` (`'idle' | 'ok' | 'changed' | 'error'`)
   - `run_count INTEGER NOT NULL DEFAULT 0`
5. **`projects` 表**：
   - `bot_ids_json TEXT NOT NULL DEFAULT '["bot-guide"]'`
   - `archived INTEGER NOT NULL DEFAULT 0`
6. **`artifacts` 表**：
   - `excerpt TEXT NOT NULL DEFAULT ''`（文件生成或上传时自动提取的前 400 字真实摘要）

### 新增表
1. **`skills` 表**（M6）：
   ```sql
   CREATE TABLE IF NOT EXISTS skills (
       id TEXT PRIMARY KEY,
       slug TEXT NOT NULL UNIQUE,
       name TEXT NOT NULL,
       description TEXT NOT NULL DEFAULT '',
       trigger_hints TEXT NOT NULL DEFAULT '',
       steps_md TEXT NOT NULL DEFAULT '',
       source TEXT NOT NULL DEFAULT 'manual', -- 'manual' | 'chat_saved' | 'recorded'
       bot_ids_json TEXT NOT NULL DEFAULT '[]', -- 空数组表示所有 Bot 共享
       requires_approval INTEGER NOT NULL DEFAULT 0,
       use_count INTEGER NOT NULL DEFAULT 0,
       enabled INTEGER NOT NULL DEFAULT 1,
       updated_at REAL NOT NULL,
       created_at REAL NOT NULL
   );
   ```
2. **`automation_runs` 表**（M3）：
   ```sql
   CREATE TABLE IF NOT EXISTS automation_runs (
       id TEXT PRIMARY KEY,
       automation_id TEXT NOT NULL,
       run_id TEXT DEFAULT NULL,
       status TEXT NOT NULL, -- 'ok_no_change' | 'notified' | 'error'
       digest TEXT NOT NULL DEFAULT '',
       summary TEXT NOT NULL DEFAULT '',
       started_at REAL NOT NULL,
       finished_at REAL DEFAULT NULL
   );
   ```
3. **`vault_entries` 表**（M7）：
   ```sql
   CREATE TABLE IF NOT EXISTS vault_entries (
       id TEXT PRIMARY KEY,
       name TEXT NOT NULL,
       category TEXT NOT NULL DEFAULT 'generic', -- 'api_key' | 'email' | 'website' | 'mcp_secret' | 'generic'
       host_or_scope TEXT NOT NULL DEFAULT '',
       username TEXT NOT NULL DEFAULT '',
       secret_enc TEXT NOT NULL, -- Fernet 密文，绝不回传明文到列表接口
       notes TEXT NOT NULL DEFAULT '',
       updated_at REAL NOT NULL,
       created_at REAL NOT NULL
   );
   ```
4. **`calendar_events` 表**（M7）：
   ```sql
   CREATE TABLE IF NOT EXISTS calendar_events (
       id TEXT PRIMARY KEY,
       title TEXT NOT NULL,
       start_iso TEXT NOT NULL,
       end_iso TEXT NOT NULL,
       location TEXT NOT NULL DEFAULT '',
       notes TEXT NOT NULL DEFAULT '',
       bot_id TEXT DEFAULT NULL,
       reminded INTEGER NOT NULL DEFAULT 0,
       created_at REAL NOT NULL
   );
   ```
5. **`notifications` 表**（M8）：
   ```sql
   CREATE TABLE IF NOT EXISTS notifications (
       id TEXT PRIMARY KEY,
       bot_id TEXT NOT NULL DEFAULT '',
       thread_id TEXT NOT NULL DEFAULT '',
       title TEXT NOT NULL,
       body TEXT NOT NULL,
       priority TEXT NOT NULL DEFAULT 'normal', -- 'normal' | 'high'
       delivered INTEGER NOT NULL DEFAULT 0,
       created_at REAL NOT NULL
   );
   ```
6. **SQLite FTS5 虚表 `search_index`**（M2）：
   ```sql
   CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
       entity_type, entity_id, title, body, bot_id, updated_at UNINDEXED,
       tokenize = 'unicode61'
   );
   ```

---

## 3. 分阶段实施路线（Milestone M1 → M8）

每个 Milestone 均可独立交付、独立验证。请 Codex 按顺序逐个实现。

---

### Milestone M1：消灭全部假控件，打通真实系统配置、存储与 Bot 独立属性

**目标**：彻底清除设置页和 Bot 详情页中的假数字/假开关，让每一个按钮都对应真实的 SQLite 持久化与后端行为。

#### 后端改动 (`cloud-backend/app/`)
1. **`db.py`**：
   - 迁移 `bots` 表增加 `auto_review`、`model_override`、`default_project_id`、`connected_apps_json`。
   - 更新 `create_bot()` / `update_bot()` 支持上述字段。
   - 新增 `replace_bot_memories(bot_id: str, facts: list[str])`：对比该 Bot 现有 `scope='bot', scope_id=bot_id` 记忆，增删同步（保留 `global` 记忆不受影响）。
2. **`main.py`**：
   - `GET /api/bootstrap`：为每个 Bot 附加真实字段 `memories`（该 Bot 的 `scope='bot'` 条目数组）、`auto_review`、`connected_apps`；附加 `profile` 与 `storage` 摘要。
   - `GET /api/config` & `PUT /api/config`：新增并持久化 `ask_before_sensitive: bool`（默认 `true`）、`notify_important_only: bool`（默认 `true`）。
   - `GET /api/profile` & `PUT /api/profile`：读写 `settings` 中的 `profile_name`（默认 `"个人工作站"` 或保留原名）、`profile_avatar_text`、`profile_subtitle`。
   - `GET /api/system/storage`：真实扫描统计以下目录字节数与磁盘剩余空间（`shutil.disk_usage`）：
     - `workspace_uploads_bytes` (`workspace/uploads`)
     - `workspace_artifacts_bytes` (`workspace/artifacts` + `workspace/projects`)
     - `browser_cache_bytes` (`data/browser_profile` 下的 `Cache` / `Code Cache` / `GPUCache` / `Service Worker/CacheStorage`)
     - `db_bytes` (`data/grokbot.db`)
     - `total_used_bytes`、`disk_free_bytes`、`quota_bytes`（默认 100GB 或宿主机磁盘总量，取较小值）。
   - `POST /api/system/cleanup`：真实安全清理（仅清浏览器缓存目录、`workspace/tmp`、超过 7 天未引用的临时截屏、`VACUUM` SQLite；**严禁删除 Chrome Cookies/Login Data/Local Storage 导致掉登录态，严禁删除用户产物**），返回 `{ ok, freed_bytes, storage }`。
   - `POST /api/bots` & `PATCH /api/bots/{bot_id}`：接收可选 `auto_review: bool`、`memory: list[str]`、`model_override: str`，落库并同步 `replace_bot_memories`。
3. **`tools.py` & `runner.py`**：
   - 审批门统一读取 `global_ask = db.get_setting("ask_before_sensitive", "true") == "true"` 以及当前 Bot 的 `bot["auto_review"]`：
     - `email_send`、`phone_bridge`（写操作）、危险文件删除、付款类操作：只要 `global_ask` 或 `bot["auto_review"]` 为真，强制抛出 `ApprovalRequired`；
     - `run_shell`：遵循 `shell_approval` 与上述规则。
   - `runner.py` 通知推送遵循 `notify_important_only`：为 `true` 时，普通短对话完成且 App 在线时静默，仅在**审批/接管/报错/后台自动化有变化/耗时 > 20s 的长任务完成**时调用 `phone_bridge.push_notification()`。

#### 前端接线（保持 UI 外观不变）
- **`src/services/cloudClient.ts`**：新增 `getStorage()`、`cleanupStorage()`、`getProfile()`、`updateProfile()`，并在 `CloudConfigState` 补齐 `ask_before_sensitive` / `notify_important_only`。
- **`src/components/SettingsView.tsx`**：
  - 持久化存储进度条与「磁盘清理」按钮接入真实 `getStorage()` / `cleanupStorage()`，展示真实 `MB/GB` 与释放量；
  - 全局「先询问」保护 & 「仅重要变化主动通知」开关绑定 `/api/config`；
  - 顶部用户卡状态徽章绑定真实 `cloudConnected`（在线绿色 / 离线灰色），点击名字可轻量编辑昵称（复用原生 prompt 或内联编辑，不改卡片造型）；
  - 离线状态下移除 `demo@example.com` 假切换，改为提示「连接云端电脑后管理真实 MCP 连接器」。
- **`src/App.tsx`**：
  - `mapCloudBot()` 读取后端真实的 `memory` 数组和 `auto_review` 布尔值；
  - `handleSaveBot()` 把 `auto_review` 与 `memory` 一并提交到 `/api/bots`。

#### 验收标准
- `pytest` 新增测试验证：修改 Bot 的 `memory` 和 `auto_review` 后重新请求 `/api/bootstrap` 保持一致；`POST /api/system/cleanup` 真实清理临时缓存文件且保留 Cookies；关闭 `ask_before_sensitive` 与 `auto_review` 后审批门按策略变化。

---

### Milestone M2：快速对话持久化 + SQLite FTS5 全文搜索 + 真流式进度与用量统计

**目标**：让首页的「对话」和底部「搜索框」变成真正跨重启、跨天可检索的生产功能，并让长任务回复与进度条真正流式可见。

#### 后端改动
1. **`db.py`**：
   - 创建 `search_index` FTS5 虚表，提供 `reindex_all()`（启动时异步增量补索引）以及在 `add_message` / `create_artifact` / `save_memory` / `create_project` / `create_automation` / `save_skill` 时自动 upsert 索引；删除时同步删索引。
   - 新增 `search_all(query: str, limit: int = 30)`：同时支持 FTS5 `MATCH` 与中文子串 `LIKE` 兜底（因为 `unicode61` 对连续中文短语不切词，**务必实现 `LIKE` + FTS5 双路融合并去重排序**！），按类别返回 `{ messages, artifacts, projects, memories, automations, skills }`。
   - `runs` 表记录 `model_used`、`prompt_tokens`、`completion_tokens`、`duration_ms`、`engine_used`，新增 `get_usage_summary(days: int = 30)`。
   - 新增 `update_thread(thread_id, title=..., pinned=..., archived=...)`。
2. **`planner.py` & `runner.py`**：
   - 解析 OpenAI 响应中的 `usage.prompt_tokens` / `usage.completion_tokens` 并累加到当前 `run`；
   - 新增 SSE 事件：
     - `run.steps.updated`（每步状态变化附带完整 `steps` 数组，避免手机刷新丢失正在跑的步骤条）；
     - `message.delta`（在纯文本回复或最终 `done` 汇报时，支持将流式文本片段或进度摘要推送给前端，降低等待焦虑）；
   - 快速对话（`kind='quick'`）的首轮消息完成后，若标题仍为 `"新对话"`，自动取首条提问精炼成 12 字以内的真实标题并持久化，同时广播 `thread.updated` 事件。
   - `GET /api/bootstrap` 返回每个线程当前仍在运行中的 `active_runs`（含已执行 `steps`），手机解锁重连后可立刻还原进度条。
3. **`main.py`**：
   - 新增 `PATCH /api/threads/{thread_id}`（重命名/置顶/归档）；
   - 新增 `GET /api/search?q=...`；
   - 新增 `GET /api/usage?days=30`。

#### 前端接线（保持 UI 外观不变）
- **`src/App.tsx`**：
  - `hydrateFromCloud()` 真正加载 `data.quick_threads` 填充 `conversations`（连接云端后彻底不再用 `INITIAL_CONVERSATIONS` 假数据）；
  - `onQuickCompose()` 调用 `cloudClient.createQuickThread()` 创建真实后端线程；
  - `onDeleteConversation()` 调用 `cloudClient.deleteThread(convId)`；
  - `handleSendMessageToQuickConv()` 在云端在线时**直接在当前 `convId` 对应的真实 `thread_id` 上发送消息**（不再强制跳走去 `bot-guide`！），且 `handleCloudEvent` 同步处理 `quick_threads` 的 `message.created` / `run.*` 事件！
- **`src/components/HomeView.tsx`**：
  - 底部搜索栏防抖 250ms 调用 `cloudClient.search(query)`，在现有滚动列表区直接分组展示命中的「机器人」「对话记录」「文件与产物」「项目与记忆」，点击消息/文件直接跳转对应对话或打开预览。
- **`src/components/ChatView.tsx`**：
  - 在 `isTyping` 气泡下实时展示当前运行中的 `activeSteps`（来自 SSE `run.step` / `run.steps.updated`），不再等到任务完全结束才一次性看到步骤列表。

#### 验收标准
- 新建快速对话 → 发消息 → 刷新页面/重启后端 → 对话和历史消息完整留存；
- 搜索昨天的关键词（如「具身智能」「车票」）能准确命中历史消息与已生成的文件卡片；
- `GET /api/usage` 返回真实累计 token 数和任务数。

---

### Milestone M3：自动化任务全量补齐（自然语言排期 + 真事件监听 + Webhook + 执行历史）

**目标**：复刻 Grok Bot 的 **Routines（自动化盯盘与事件触发）**，彻底修掉写死 `'0 9 * * *'` 的半成品状态。

#### 后端改动
1. **新建 `cloud-backend/app/schedule_parser.py`**：
   - 将自然语言频率稳定解析为 5 段标准 Cron（并附带规范化中文标签与下次运行时间）：
     - `"每5分钟"` / `"every 5 min"` → `"*/5 * * * *"`（最小间隔限制 5 分钟，防滥用，与 Grok Bot 一致）
     - `"每15分钟"` → `"*/15 * * * *"`
     - `"每小时"` / `"每2小时"` → `"0 * * * *"` / `"0 */2 * * *"`
     - `"每天 09:00"` / `"每天早上8点半"` → `"0 9 * * *"` / `"30 8 * * *"`
     - `"工作日 09:00"` → `"0 9 * * 1-5"`
     - `"每周一 10:00"` / `"每周五 18:00"` → `"0 10 * * 1"` / `"0 18 * * 5"`
     - `"每月1号 09:00"` → `"0 9 1 * *"`
     - 已是合法 5 段 cron 字符串则直接原样通过；无法识别时返回明确校验提示或安全默认 `"0 9 * * *"` 并带 warning。
2. **升级 `cloud-backend/app/scheduler.py`**：
   - **定时触发 (`trigger_type='schedule'`)**：按解析后的真实 `schedule_cron` 触发。
   - **真实邮件事件监听 (`trigger_type='email_watcher'`)**：
     - `trigger_config`: `{ "from_contains": "sheerid", "subject_contains": "", "poll_minutes": 5 }`；
     - 维护 `last_seen_uid` 在 `trigger_config_json` 里，通过 IMAP 轻量查询新邮件头（**零 LLM Token 消耗**），仅当匹配到新邮件时才唤醒对应 Bot 带着邮件摘要执行任务！
   - **真实网页变化监听 (`trigger_type='webpage_watcher'`)**：
     - `trigger_config`: `{ "url": "https://...", "keyword": "", "poll_minutes": 15 }`；
     - 用 `httpx`（绕过无关代理）抓取文本并算规范化内容 hash，仅当页面实质内容变化或命中关键词时才唤醒 Bot 分析并汇报（**零无效 Token 消耗**）。
   - **入站 Webhook 触发 (`trigger_type='webhook'`)**：
     - 创建时自动生成 `hook_token`（32 位随机串）；
     - 新增免鉴权但强令牌校验的入口 `POST /api/hooks/{hook_token}`：接收 GitHub / Linear / 外部脚本 JSON payload，立即触发对应 Bot 执行并把 payload 注入上下文！
   - 每次执行自动写入 `automation_runs` 表，并在结束后：
     - 更新 `automations.last_run_at` / `last_run_summary` / `last_status` / `run_count` / `next_run_at`；
     - 广播 `automation.updated` SSE 事件实时刷新手机 UI；
     - 若有重要变化（或 `notify_mode='always'`），强制推送 `phone_bridge.push_notification()`。
3. **`main.py`**：
   - `POST /api/automations` 自动调用 `parse_schedule(schedule_label or schedule_cron)`，支持 `trigger_type` / `trigger_config`；
   - 新增 `GET /api/automations/{auto_id}/runs`（查最近 20 条执行历史）；
   - 新增 `POST /api/automations/parse-schedule`（实时预览 Cron 与下次触发时间）；
   - 新增 `POST /api/hooks/{hook_token}`。

#### 前端接线（保持 `AutomationsView.tsx` 原有卡片设计）
- **`src/App.tsx`**：不再写死 `'0 9 * * *'`，传真实 `schedule_label`、`trigger_type`、`trigger_config`，并监听 `automation.updated` SSE 事件实时刷新列表。
- **`src/components/AutomationsView.tsx`**：
  - 在现有任务卡片底部状态条旁轻量补充 **「试跑」(`Play`)** 与 **「删除」(`Trash2`)** 小图标按钮（保持紧凑，不破坏卡片高度与视觉）；
  - 点击卡片展开/弹出该任务的最近执行记录（来自 `/api/automations/{id}/runs`）及 Webhook 地址一键复制；
  - 新建弹窗里「事件触发」选项支持选择：`邮件监控` / `网页变化监控` / `Webhook 触发`，并实时展示解析出的下次运行时间。

#### 验收标准
- 创建「每 15 分钟」任务，数据库 `schedule_cron` 真实保存为 `*/15 * * * *`；
- 点「试跑」立即触发真实运行并生成 `automation_runs` 记录；
- 调用 `POST /api/hooks/{hook_token}` 能真实唤醒 Bot 并附带 Webhook JSON 执行。

---

### Milestone M4：项目空间全功能化 & 照片库/文件工作区深度补齐

**目标**：让「项目」和「照片库」从只读展示变成真正能管资料、管上下文、管原文件的持久工作区。

#### 后端改动
1. **`db.py` & `main.py`（Projects 完整 CRUD）**：
   - 新增 `GET /api/projects/{project_id}`（返回项目详情 + 绑定的真实 Bots + 项目下所有 Artifacts + 项目目录内文件树 + 项目专属线程列表）；
   - 新增 `PATCH /api/projects/{project_id}`（修改名称、描述、颜色、`pinned_memory_md`、`bot_ids`）；
   - 新增 `DELETE /api/projects/{project_id}`（仅删项目记录或可选归档，默认保护磁盘文件不被误删）；
   - 新增 `POST /api/projects/{project_id}/threads`（创建绑定 `project_id` 的专属对话线程）；
   - `POST /api/uploads` 支持传 `project_id`，上传文件直接存入 `workspace/projects/<project_id>/` 并关联 `project_id`。
2. **`runner.py` & `tools.py`（项目上下文真正生效）**：
   - 当线程关联了 `project_id` 时，`runner.py` 自动把该项目的 `pinned_memory_md`（项目背景/约定/决策记录）和项目文件列表注入 system prompt；
   - `save_document` / `share_file` 自动记录当前 `project_id`，默认落盘到对应项目目录。
3. **`main.py`（Artifacts & Workspace 文件能力）**：
   - 文件上传/生成注册 `artifact` 时自动提取真实 `excerpt`（TXT/MD/JSON/PY/CSV 前 400 字；XLSX 取表名+前 5 行；PDF 取首页前 400 字；图片取宽高与格式）；
   - 新增 `GET /api/artifacts/{artifact_id}/preview`：返回文本/表格 JSON 预览数据（如 Excel 前 50 行二维数组、Markdown/代码正文、PDF 提取文本），支持手机端直接在线查看表格和文档！
   - 新增 `PATCH /api/artifacts/{artifact_id}`（重命名 / 归属到指定 `project_id`）；
   - 新增 `DELETE /api/artifacts/{artifact_id}`（删除记录及可选删磁盘文件，防路径越界）；
   - 新增 `GET /api/workspace/tree?subdir=...`（列出整个工作区真实文件目录，并支持把未登记的文件一键注册为 Artifact）。
4. **Android 原生增强 (`MobileUseBridgePlugin.kt` + `src/services/bridge.ts`)**：
   - 新增 `downloadAndOpenFile(url, filename, mimeType, authToken)` 原生方法：在后台线程带 Bearer Token 下载文件到 Android `Downloads/GrokBot/`，并通过 `FileProvider` + `Intent.ACTION_VIEW` / `ACTION_SEND` 调起 WPS/Excel/相册/微信分享——彻底解决 Capacitor WebView 下 `<a download>` 无效的问题！

#### 前端接线（保持原 UI 风格）
- **`src/components/ProjectsView.tsx`**：
  - 顶栏右侧补回 `+` 新建项目按钮（与 `AutomationsView` 顶栏对称）；
  - 点击项目卡片进入轻量**项目详情抽屉/子视图**（可编辑 `pinned_memory_md` 长期备忘、上传/查看/下载项目文件、管理关联 Bot、点击「在该项目下继续对话」）；
  - 修正 `fileCount` 为该项目真实关联文件数。
- **`src/components/LibraryView.tsx`**：
  - 预览抽屉里对 CSV/XLSX/MD/Code/PDF 显示真实在线预览（紧凑滚动区），而非假 SHA-256 字符串；
  - 「下载原文件」在 Android 上调用 `unifiedBridge.downloadAndOpenFile()`（图片支持「保存到相册」）；
  - 「继续修改」跳转到对应 Bot 聊天时，自动预填上下文引用（如附带该文件的引用芯片或输入框预设 `"请基于文件《xxx》继续修改："`）；
  - 预览抽屉补「归档到项目」与「删除文件」按钮。

#### 验收标准
- 创建项目 → 写入 `pinned_memory_md`（「所有表格必须带表头配色和汇总行」）→ 在项目内发起对话，验证模型自动遵循该项目规范；
- 生成 Excel 后在照片库中直接看到前几行真实表格内容，并能删除/归档/原生下载打开。

---

### Milestone M5：真·实时语音通话模式（Voice Mode 全链路落地）

**目标**：把 `VoiceCallOverlay.tsx` 从 3 句假字幕动画升级为官方 Grok Bot 级别的**实时语音交互**——说一句话直接让云端电脑干活，并语音播报进度与结果。

#### 后端改动
1. **新建 `cloud-backend/app/voice_service.py`**：
   - **云端 ASR (`transcribe_audio`)**：接收 WebM/OGG/WAV/M4A 音频，优先调用用户已有百炼/OpenAI 兼容接口（阿里云百炼支持 `qwen3-asr-flash` / `paraformer-realtime` / `sensevoice` 或标准 `/audio/transcriptions`），国内接口同样绕代理直连；若未配置或超时则优雅降级提示使用端侧 STT。
   - **云端 TTS (`synthesize_speech`)**：
     - 方案 A（零额外费用、中文自然度极高）：引入轻量 `edge-tts`（微软神经网络中文音色如 `zh-CN-XiaoxiaoNeural` / `zh-CN-YunxiNeural`，支持绕代理/可控超时）；
     - 方案 B（百炼 CosyVoice / OpenAI `/audio/speech`）：按配置可选切换；
     - 统一输出 `audio/mpeg` 字节流。
   - **语音对话编排 (`voice_turn`)**：
     - 接收 `{ thread_id, bot_id, text }`，调用真实 `CloudRunManager`（附加语音模式指令：口语化、简洁直给、避免念 Markdown 符号和长 URL），并将问答同样写入正常聊天记录，若触发了电脑/工具执行则同步实时播报结果！
2. **`main.py`**：
   - `POST /api/voice/stt`（`UploadFile` 音频 → `{ ok, text }`）
   - `POST /api/voice/tts`（`{ text, voice? }` → `audio/mpeg` 流）
   - `POST /api/voice/turn`（文本指令 → 触发真实 Bot 运行并返回适合语音朗读的摘要 + 完整消息 ID）
3. **Android 原生桥接 (`MobileUseBridgePlugin.kt`)**：
   - 复用现有 `Speaker.kt` 暴露 `speakText(text)` 与 `stopSpeaking()`（作为云端 TTS 离线/弱网时的 0 延迟兜底）；
   - 复用现有 `dictateOnce()` / `OfflineStt.kt` 支持连续监听与停止监听。

#### 前端接线 (`src/components/VoiceCallOverlay.tsx`，**完全保留现有全屏圆润头像 + 5 柱波形 + 底部三键造型**)
- 状态机：`listening`（收音中）→ `transcribing`（识别中）→ `thinking`（云端处理/执行任务中）→ `speaking`（播报回复中）→ 自动回到 `listening`；
- 中心字幕区实时显示**真实识别出的用户话语**与**Bot 真实回复/当前执行的电脑步骤**；
- 静音键真正暂停/恢复麦克风收音；点击波形或说话支持**打断播报（Barge-in）**；挂断键立即中止录音、停止播放并清理音频资源；
- 右下角「查看电脑」键在语音触发电脑任务后一键切入实时接管画面。

#### 验收标准
- 后端测试验证 `/api/voice/tts` 返回有效 MP3 音频头，`/api/voice/turn` 真实驱动 `CloudRunManager` 并写入 `messages` 表；
- 前端 `VoiceCallOverlay.tsx` 中不再存在任何写死的 `captions` 假数组。

---

### Milestone M6：Grok Bot 核心王牌 — Skills 技能库 + Teach a Task 示教录制 + 多 Bot 协作

**目标**：补齐官方 Grok Bot 最具差异化的三大高阶 Agent 能力，让软件越用越聪明。

#### 1. Skills 可复用工作流引擎
- **新建 `cloud-backend/app/skills_manager.py`**：
  - 双向同步 SQLite `skills` 表与磁盘 `workspace/skills/<slug>.md`（便于用户或 DSH 直接查看/编辑 Markdown 技能文件）；
  - 在 `runner.py` 构建 system prompt 时，注入当前 Bot 可用的已启用 Skills 目录（名称 + 简短触发条件，保持精简不爆上下文）；
  - 在 `tools.py` 新增 3 个工具：
    - `skill_save(name, description, trigger_hints, steps_md, bot_scope)`：把刚跑通的复杂任务沉淀成命名技能；
    - `skill_get(name_or_slug)`：模型命中某技能时按需拉取完整 `steps_md` 照着执行；
    - `skill_list()`：查看已有技能。
  - 在 `main.py` 新增 `GET/POST /api/skills`、`PATCH/DELETE /api/skills/{id}`。

#### 2. "Teach a Task" 浏览器操作录制转技能
- **升级 `cloud-backend/app/browser_handoff.py` & `main.py` (`/api/control` WS)**：
  - 支持 WS 控制消息 `{ type: "record_start" }` / `{ type: "record_stop" }`；
  - 录制期间，每次用户通过 `human_input` 执行 `navigate`、`click`（后端顺便通过 CDP `Runtime.evaluate` 抓取该坐标元素的标签名、可见文本、aria-label、稳定选择器）、`type`（若目标 input `type="password"` 自动脱敏为 `{{SECRET_PASSWORD}}`！）、`scroll`、`key` 时，追加一条结构化动作到 `recording_trace`；
  - 停止录制后返回 `trace`，调用 `POST /api/skills/from-recording` 由 LLM 将原始操作序列提炼为结构化、带参数占位符的 `Skill` 草稿并保存！
- **`ComputerSheet.tsx` 最小增量接线**：在现有工具栏条内增加一个紧凑的「录制技能」胶囊按钮（录制中红点闪烁，点停止自动弹窗确认保存技能名称）。

#### 3. 多 Bot 团队协作（A2A Sub-Bot Delegation）
- **升级 `cloud-backend/app/tools.py` & `runner.py`**：
  - 新增 `list_team_bots()` 工具：列出用户所有专业 Bot 及其职责描述与状态；
  - 新增 `delegate_to_bot(bot_name_or_id, task, attachment_paths=[])` 工具：
    - 在目标 Bot 的线程中启动一次带深度上限（`depth <= 1`，防递归死循环）的子任务执行；
    - 目标 Bot 使用**它自己的 `system_prompt` 和专属 `memory`** 完成子任务，产物文件自动共享回主 Bot，并把结构化执行结果返回给调用方 Bot 汇总汇报给用户！
    - 全过程在两个 Bot 的聊天记录中透明留痕，完全符合官方 Grok Bot 的「协作型数字同事」体验。

#### 验收标准
- 端到端测试：通过 `skill_save` 创建技能 → 新对话触发 `skill_get` 复用；
- 模拟一段录制 trace 调用 `POST /api/skills/from-recording` 自动生成带脱敏占位符的技能；
- Guide 调用 `delegate_to_bot` 委派 `训练计划` 执行子任务并返回汇总结果（且防无限递归校验生效）。

---

### Milestone M7：安全凭证保险库（Vault）+ 开箱即用高频 MCP 连接器包

**目标**：解决生产级安全痛点（明文密匙落盘），并补齐日常高频零门槛连接器，让软件不再什么事都得慢吞吞开浏览器。

#### 1. 加密保险库 `cloud-backend/app/vault.py`
- 依赖 `cryptography`（Fernet 对称加密）：
  - 首次启动自动生成 32 字节主密钥写入 `data/.vault.key`（POSIX `chmod 600` / Windows 当前用户 ACL）；
  - 提供 `encrypt(plain)` / `decrypt(token)` / `redact_secrets(text)`（自动扫描并把所有已登记的明文密钥/密码替换成 `***REDACTED***`，防止意外打印到日志、SSE 事件或 LLM 上下文！）；
  - 透明迁移现有 `settings` 中的 `llm_api_key`、`email_pass` 为 `enc::...` 密文存储（向后兼容旧明文读取，下次保存自动升级密文）；
  - `main.py` 新增 `/api/vault` CRUD（列表接口**永不返回明文**，只返回脱敏掩码 `sk-****1234`），在 `SettingsView.tsx` 复用卡片风格增加「安全保险库（Vault）」管理区。

#### 2. 新增 3 个零 Key 内置标准 MCP Server + 1 组官方模板
在 `cloud-backend/app/` 新增并默认注册到 `mcp_hub.py`：
1. **`mcp_websearch_server.py`（全网实时搜索 MCP）**：
   - 工具：`web_search(query, max_results=6)`、`news_search(query)`；
   - 默认支持免 Key 聚合搜索（DuckDuckGo HTML / Bing RSS / SearXNG 可选），若用户在 Vault 配置了 `TAVILY_API_KEY` 或 `BOCHA_API_KEY` 则自动升级为高质量结构化搜索结果！
2. **`mcp_weather_server.py`（全球/国内天气预报 MCP）**：
   - 工具：`get_weather(city, days=7)`（最多 15 天）；
   - 基于 Open-Meteo Geocoding + Forecast API（免费免 Key、JSON 结构化，直接秒查 15 天温度/降水/风力，彻底告别查个青岛天气还要开浏览器等半天！）。
3. **`mcp_calendar_server.py`（个人日程与待办 MCP）**：
   - 工具：`calendar_list(start_date, end_date)`、`calendar_create(title, start_iso, end_iso, location, notes)`（受审批策略控制）、`calendar_export_ics(event_id)`（自动生成 `.ics` 交付卡片，手机一键导入系统日历！）；
   - 数据持久化在 SQLite `calendar_events` 表，并在 `scheduler.py` 中到点前 15 分钟自动推送提醒。
4. **`mcp_hub.py` 内置官方生态连接器模板（未启用状态预置，填 Token 一键启用）**：
   - GitHub MCP、Notion MCP、Linear MCP、Filesystem（受限于工作区）MCP、Fetch、12306、WebSearch、Weather、Calendar；
   - 环境变量支持引用 Vault：`env: { "GITHUB_TOKEN": "vault://github_pat" }`，启动子进程前由 `vault.py` 动态解密注入。
5. **外部消息推送通道 (`cloud-backend/app/notifier.py`)**：
   - 支持配置飞书 / 钉钉 / 企业微信 Webhook 或 Bark URL：当手机离线（`phone_bridge.connected_count == 0`）且有高优先级事件（需要接管/审批/定时盯盘发现异常变化）时，自动走外部通道秒推提醒！

#### 验收标准
- `vault.py` 单元测试验证加密/解密、旧明文兼容升级、日志脱敏拦截；
- `mcp_weather_server.py`、`mcp_websearch_server.py`、`mcp_calendar_server.py` 均通过 MCP 2.x 协议工具探测与真实调用验证。

---

### Milestone M8：生产级稳定性、DSH 流式进度、智能路由与发布验收

**目标**：把所有子系统拧成一台稳如磐石的真软件，跑通全量 E2E 回归并打包正式版 APK。

1. **DSH (`@deepseek-ai/dsh`) 流式事件桥接 (`dsh_bridge.py` + `runner.py`)**：
   - 将 `run_headless()` 升级为流式读取子进程 stdout/stderr，解析工具调用行与阶段提示，实时通过回调发送 `run.step` SSE 事件到手机端；支持 `cancel_event` 取消时干净终止 DSH 进程树。
2. **智能浏览器双引擎自动容错路由 (`runner.py` + `tools.py`)**：
   - 当配置为 `browser_use` 时，若 `browser_auto_task` 连续失败或超时，自动无缝回退到 `builtin_cdp` 继续在**同一持久浏览器标签页**上推进，不丢当前页面状态。
3. **离线通知队列 (`notifications` 表 + `phone_bridge`)**：
   - 手机 WS 断开时，重要通知落入 `notifications (delivered=0)`；手机下次连上 `/api/phone-bridge` 时自动补发未读通知并标记 `delivered=1`。
4. **系统自检诊断端点 (`GET /api/diagnostics`)**：
   - 一键返回 Python/Node/Chrome/CDP/MCP/DSH/Tunnel/Disk/LLM 连通性（带实时延迟毫秒数），供 CLI (`grokbot.cmd doctor`) 和设置页排障使用。
5. **全量 E2E 测试套件 (`cloud-backend/tests/test_cloud_e2e.py`)**：
   - 保留原有 7 项测试并扩展至 **16+ 项**：覆盖 M1 存储清理/安全开关/Bot 记忆、M2 快速对话/FTS5 搜索/用量统计、M3 自然语言排期/Webhook/网页监控、M4 项目知识库/产物预览与删除、M5 语音接口、M6 Skills/录制转技能/多 Bot 委派、M7 Vault 加密脱敏/天气日历 MCP、M8 离线通知补发与诊断。
6. **正式版打包与交付**：
   - 跑通 `pytest` 全部绿色 + `npm run build` 零错误；
   - 更新 `android/app/build.gradle`（例如 `versionCode 10`, `versionName "2.4.0"`）；
   - 输出 `grok-bot-v2.4.0.apk` 并同步更新 `grok-bot-mobile-debug.apk` 与 [HANDOVER_FOR_AI.md](HANDOVER_FOR_AI.md)。

---

## 4. 给 Codex 的快速启动指令模板

为了避免一次改动范围过大导致难以回滚，推荐按单个 Milestone 执行，例如：

- **第 1 批（立竿见影消假功能）**：先执行 **M1 + M2**（设置页真实存储/开关、Bot 记忆落库、快速对话持久化、FTS5 全局搜索、流式步骤）→ 跑通 `pytest` 与 `npm run build`。
- **第 2 批（补齐核心工作流页面）**：执行 **M3 + M4**（自然语言定时/真事件触发/Webhook/运行历史、项目详情工作区、照片库真预览/删除/Android 原生下载）→ 跑通 `pytest` 与 `npm run build`。
- **第 3 批（真语音 + Grok Bot 王牌能力）**：执行 **M5 + M6**（真 Voice Mode、Skills 技能库、Teach a Task 录制、多 Bot 协作）→ 跑通 `pytest` 与 `npm run build`。
- **第 4 批（安全生态与正式发版）**：执行 **M7 + M8**（Encrypted Vault、搜索/天气/日历 MCP、外部推送、DSH 流式进度、诊断接口、打包新版本 APK）。

> **最后提醒 Codex**：每完成一批，请务必在终端运行：
> ```powershell
> d:\phone-work\cloud-backend\.venv\Scripts\python.exe -m pytest d:\phone-work\cloud-backend\tests\test_cloud_e2e.py -v
> npm run build
> ```
> 且**严禁擅自改动现有 UI 的视觉主题、排版骨架和 Liquid Glass 风格**。
