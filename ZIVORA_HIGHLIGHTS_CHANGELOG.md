# Zivora 细节亮点融入记录（基于 `codex/zivora-integration` · `bb607c3`）

> 记录时间：2026-12-18 · 基线分支：`codex/zivora-integration`（`bb607c3`）  
> 目标：在不破坏 Codex 已完成的 S0–S4 基线（ECS 私网工作站、`/zivora-api/*` BFF、Windows 独立客户端、手机保数据升级与全部回归测试）的前提下，将 Zivora 仓库（`d7344c7`）中最具产品质感与高性价比的 6 项细节亮点融入 Phone Work。

---

## 一、本次新增与升级的 6 项细节亮点

### 1. 通用对话对比决策工具 `compare_options` + 双端原生渲染
- **后端工具与卡片**：
  - [cloud-backend/app/cards.py](cloud-backend/app/cards.py)：新增 `comparison_cards(title, criteria, options)`，校验 2–6 维度与 2–6 唯一选项，自动识别同单位数值列（支持 `¥/$` 前缀及 `% / 元 / 小时 / 分钟 / 天 / 公里 / 千克 / g / GB / ℃` 等后缀）并生成独立 `comparison` + `chart` 卡片。
  - [cloud-backend/app/tools.py](cloud-backend/app/tools.py) & [cloud-backend/app/planner.py](cloud-backend/app/planner.py)：注册 `compare_options` 工具并加入 `_SPECIALIST_GROUPS` 路由，无需先生成 CSV/Excel 文件即可在选品、酒店、方案对比中直接触发。
  - [cloud-backend/app/runner.py](cloud-backend/app/runner.py)：在每轮运行中收集工具生成的 `tool_cards` / `tool_comparisons`（中途改口 steer 时自动清空防旧结果污染），随最终消息写入 `meta.cards` / `meta.comparisons`。
  - [cloud-backend/app/zivora_compat.py](cloud-backend/app/zivora_compat.py)：新增 `project_messages()`，将带 `comparisons` 的消息自动映射为 `openmuse.comparison` 卡片事件 + 助手推荐文本，让 Windows/Zivora 桌面原页的 Chart.js 交互对比矩阵也同步生效。
- **手机端交互**：
  - [src/components/ChatView.tsx](src/components/ChatView.tsx)：放宽渲染条件为 `attachments` 或 `cards` 任一存在即展示，支持无附件独立卡片。
  - [src/components/ResultCards.tsx](src/components/ResultCards.tsx)：支持独立对比卡多选对比项并回填 `关于「标题」，我想进一步了解「A」和「B」，`；支持带单位数值（如 `¥2199`、`30小时`）的柱状图/折线图切换；全相同或全不同时自动隐藏「只看差异」按钮；完全兼容原有 CSV/XLSX 对比与版本链行为。

### 2. 聊天气泡内 `.ics` 24 小时拖动改期日历卡
- **后端解析与桌面端兼容**：
  - [cloud-backend/app/cards.py](cloud-backend/app/cards.py)：新增 `calendar_card(raw)`，在 `cards_for()` 中对交付的 `.ics` 附件做 SHA-256 完整性校验与单次非重复 UTC `VEVENT` 解析，输出 `kind="calendar"` 卡片数据。
  - [cloud-backend/app/mcp_calendar_server.py](cloud-backend/app/mcp_calendar_server.py)：导出 `.ics` 时将 `UID` 统一为 `orca-<event_id>@grokbot.local`，使桌面端 Zivora 原页的 `calendar/event.js` 也能自动挂载原生拖动改期卡。
- **手机端互动卡片**：
  - [src/components/CalendarCard.tsx](src/components/CalendarCard.tsx)（接入 [src/components/ResultCards.tsx](src/components/ResultCards.tsx)）：实现撕页月/日角标、日期与起止时间编辑、**0–24 时 15 分钟吸附拖动滑块（拖动改期自动保持原时长）**、一键「还原」、一键「继续修改」回填精确改期指令到输入框，以及前端原地重算 UTC 时间并递增 `SEQUENCE` 的「下载日历 / 下载修改版」。

### 3. 手机端海洋人物体验升级（活体悬停预览 + 8 态试演 + 配色记忆 + 柔和眼神追踪）
- [src/components/OceanAvatar.tsx](src/components/OceanAvatar.tsx) & [src/components/BotEditorModal.tsx](src/components/BotEditorModal.tsx)：
  - 21 个海洋/OpenBot 缩略图网格默认静帧省电，**悬停/点按单个生物时当场唤醒活体动画**；
  - 新增 `savedLooks` 配色记忆：在网格中来回切换试造型时自动保留刚调过的身体色/眼色，点「恢复默认」才重置；
  - 新增 **8 态现场动作试演条**（待命 / 聆听 / 思考 / 工作 / 等待 / 受阻 / 完成 / 休息），直接驱动编辑器顶部 76px 大头像实时演示；
  - 将眼神追踪改为 Zivora 风格的 `Math.tanh(dx / 80)` 柔和曲线（>260px 自动收回目光），并在开启自动眼色时同步调用 `OpenBot.autoEyeColor` 计算高对比眼色。

### 4. 「指向屏幕」单点打靶 Pin 准星标注与隐私压暗遮罩
- [src/components/FrameCrop.tsx](src/components/FrameCrop.tsx)：
  - 保留原有拖动精确框选（含反向拖动像素级一致）；
  - 新增**单点打靶 Pin 模式**：轻点画面某处（移动 < 12px）自动以点击点为中心裁出约 45% 上下文区域，并在预览与导出图片上绘制青色准星圆环，文件名记录相对坐标 `指屏-pin-<x>-<y>-<ts>.png`；
  - 选区外叠加半透明深色隐私遮罩，明确提示「深色遮罩外不会加入对话」。

### 5. 后端主动智能细节：`watch_page` 网页变化哨兵 + `[quiet]` 静默 + 夜间免打扰 + 去 AI 套话
- [cloud-backend/app/watch_tools.py](cloud-backend/app/watch_tools.py) & [cloud-backend/app/tools.py](cloud-backend/app/tools.py) & [cloud-backend/app/planner.py](cloud-backend/app/planner.py)：
  - 新增 SSRF 安全的只读 `watch_page` 工具（拒绝私网/回环/元数据 `100.100.x.x`/Tailscale 域名），支持 `digest`（内容变动）、`keyword`（新关键词首次出现）、`numeric`（正则提取数值跨阈值，如 `票价￥(\d+)` < 500 才触发）三种模式，快照原子落盘在 `data_dir/watch/`。
- [cloud-backend/app/proactive_polish.py](cloud-backend/app/proactive_polish.py) & [cloud-backend/app/runner.py](cloud-backend/app/runner.py) & [cloud-backend/app/main.py](cloud-backend/app/main.py)：
  - 自动化输出 `[quiet]` 时静默结束（标为 `ok_no_change`，不发消息、不推送打扰）；
  - 自动化简报自动剥离「希望这能帮到你 / 需要我继续处理吗 / 已附文件编号」等套话，且严格保护代码块；
  - 新增云端可配置项 `briefing_quiet`（默认关闭，开启后 22:00–08:00 夜间例行巡检只写对话、不发打扰推送），并在 [src/components/SettingsView.tsx](src/components/SettingsView.tsx) 与 [src/services/cloudClient.ts](src/services/cloudClient.ts) 接入开关。

### 6. Android「重要消息通知守卫」（自动屏蔽验证码 + 锁屏保密 + 点开核对）
- [android/app/src/main/kotlin/com/phonework/grokbot/ImportantMessages.kt](android/app/src/main/kotlin/com/phonework/grokbot/ImportantMessages.kt) & [android/app/src/main/AndroidManifest.xml](android/app/src/main/AndroidManifest.xml)：
  - 新增独立可选 `NotificationListenerService`（默认不勾选任何应用、零静默上传）；
  - 硬正则自动屏蔽所有验证码 / 动态口令 / OTP，10 分钟内按内容 SHA-256 去重，锁屏通知设 `VISIBILITY_SECRET` 不泄露原文，点击提醒以 `ACTION_SEND` 带入现有 `InboundSheet` 供用户核对后再决定是否发送。
- [android/app/src/main/kotlin/com/phonework/grokbot/MobileUseBridgePlugin.kt](android/app/src/main/kotlin/com/phonework/grokbot/MobileUseBridgePlugin.kt) & [src/services/bridge.ts](src/services/bridge.ts) & [src/components/SettingsView.tsx](src/components/SettingsView.tsx)：
  - 新增 `importantMessages` 原生桥接方法与设置页「重要消息通知守卫」可折叠配置面板（一键跳转通知读取权限、筛选勾选监控应用、自定义关注关键词）。

---

## 二、测试与验证清单

- 新增后端单测：[cloud-backend/tests/test_highlights.py](cloud-backend/tests/test_highlights.py)（覆盖 `compare_options` + 桌面映射、`.ics` 日历卡解析、SSRF 拦截 + `watch_page` 阈值边沿触发、`[quiet]`/去套话/夜间免打扰、planner 工具选择）。
- 新增前端 Playwright 冒烟：[desktop-web/highlights-smoke.cjs](desktop-web/highlights-smoke.cjs)（覆盖 8 态试演 + 配色记忆、独立多选对比卡 + 折线图、日历卡滑块改期/还原/回填、FrameCrop 单点打靶 Pin + 零上传）。
- **全部验证实测结果（均使用独立临时 `GROKBOT_DATA_DIR`，未改动本机正式数据库）**：
  - `npm run build`（`tsc -b && vite build`）：**通过**（0 错误）
  - `npm run lint`（`oxlint`）：**通过**（48 个文件 0 错误）
  - Playwright 手机与组件回归（7 组全绿）：`mobile-smoke.cjs`、`highlights-smoke.cjs`、`local_chats_ui.cjs`、`p1_ui.cjs`、`p3_ui.cjs`、`mobile_inbound_ui.cjs`、`p5_ui.cjs` 全部 **PASS**
  - 电脑原页 BFF 冒烟（`desktop-web/smoke.py`）：**PASS**（配对、历史、上传、提交、恢复、控屏全通过）
  - 后端隔离 `pytest`：**148/148 通过**（`test_highlights.py` 5 + `test_cards.py` 2 + `test_sheet.py` 27 + `test_zivora_compat.py` + `test_station.py` 7 + `test_cloud_e2e.py` 107，其中 `test_dsh_sdk_workstation` 并发跑 Gradle 时超时 1 次，单独重跑 33.99s 通过）
  - Android 同步与编译测试：`npx cap sync android` 成功；`gradlew.bat :app:testDebugUnitTest --no-daemon` **BUILD SUCCESSFUL**（`ImportantMessages.kt` 与 `MobileUseBridgePlugin.kt` 编译与单测通过）

## 三、改动文件总览

- **新增文件（7 个）**：
  - `cloud-backend/app/watch_tools.py`
  - `cloud-backend/app/proactive_polish.py`
  - `cloud-backend/tests/test_highlights.py`
  - `src/components/CalendarCard.tsx`
  - `desktop-web/highlights-smoke.cjs`
  - `android/app/src/main/kotlin/com/phonework/grokbot/ImportantMessages.kt`
  - `ZIVORA_HIGHLIGHTS_CHANGELOG.md`
- **增量升级文件（17 个）**：
  - 后端：`cloud-backend/app/cards.py`、`tools.py`、`planner.py`、`runner.py`、`zivora_compat.py`、`main.py`、`mcp_calendar_server.py`
  - 手机前端：`src/components/OceanAvatar.tsx`、`BotEditorModal.tsx`、`ResultCards.tsx`、`ChatView.tsx`、`FrameCrop.tsx`、`SettingsView.tsx`、`src/services/bridge.ts`、`cloudClient.ts`
  - Android 原生：`android/app/src/main/AndroidManifest.xml`、`android/app/src/main/kotlin/com/phonework/grokbot/MobileUseBridgePlugin.kt`
- **尚未部署到 ECS / 真机 APK**：改动已全部落在本地分支 `codex/zivora-integration`，未推送远端、未替换已安装的 APK 或 ECS 运行版本；下一步重新打包 APK 并部署 ECS 后即可双端实机体验。
