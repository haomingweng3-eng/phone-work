# 语指事成：Grok Bot + Mobile-Use（L0/L1）+ dsh-Go（L2）代码级整合实现规划

> 基于三个真实代码库源码分析产出：
> 1. **`haomingweng3-eng/phone-workspace-agent`**（云端电脑 / Grok Bot 主线，由队友推进，本文定义清晰对接契约）
> 2. **`morning-cml/mobile-use`**（V0 0.10.0，纯 Kotlin 无障碍底座 + L0 规则/YAML 技能 + L1 端侧 mmBERT ONNX + 语音悬浮球）
> 3. **`ccch1mneyyy/dsh-Go`**（`app/android/.../phone/`：MCP 固定工具集 `PhoneToolCatalog` + 多步声明式执行引擎 `PhonePlan`/`run` + `SafetyGate` + 悬浮控制岛 + 技能自进化 `PhoneSkillDrafter` + 后台虚拟屏）
> 4. **`d:\phone-work`**（本仓库：仿 Grok Bot Apple Liquid Glass 移动端前端 + Mobile-Use 悬浮球麦克风）

---

## 1. 现状诊断：三套系统的优势与互补关系

| 系统 | 实测最强能力（保留复用） | 当前短板 / 边界 | 在整合版中的定位 |
|---|---|---|---|
| **`morning-cml/mobile-use`** | • **极快无障碍底座 (`com.mobileuse.v0`)**：非递归读树抗 3.2 万节点、`find` 7–35ms、`AppStartGuard` 自动点 ColorOS 关联启动框<br>• **L0 规则与 YAML 技能 (`com.mobileuse.core.l0`)**：6901 句说法表 14ms 命中，系统/通用操作 0.57–0.75s 端到端完成<br>• **L1 端侧自训 mmBERT ONNX (`com.mobileuse.core.l1`)**：4.4 万词表，亮屏 **18.6ms/句**离线把口语映射到 L0<br>• **语音与悬浮球 (`FloatButton.kt` / `Voice.kt` / `OfflineStt.kt`)**：`TYPE_ACCESSIBILITY_OVERLAY` 免额外悬浮窗权限，百炼实时 + sherpa-onnx SenseVoice 离线兜底 | **原 L2 (`com.mobileuse.core.l2.Loop`)**：固定单步循环（截屏→模型吐 1 个 JSON 动作→等像素停稳 1s，每步 2.3s），缺少多步批量计划执行、KV Cache 友好的固定工具协议、结构化后置条件验证，以及跑通未知任务后的自动技能沉淀 | **保留全部 V0 底座 + L0 + L1 + 语音悬浮球**，仅替换 `Session.runModel` 挂载的 L2 引擎 |
| **`ccch1mneyyy/dsh-Go`** | • **固定 17 工具 MCP 目录 (`PhoneToolCatalog.kt`)**：Schema 永不变动，最大化大模型 KV Cache 命中<br>• **声明式批量计划 `run` (`PhonePlanParser.kt` + `RuntimeWaiter.kt`)**：一次模型调用下发多步 `open/tap/type/wait/collect`，带 `expect` 后置条件与 `optional:true` 自动跳弹窗，大幅减少模型往返轮次<br>• **`SafetyGate.kt` + 悬浮控制岛 (`ControlOverlay.kt`)**：密码/支付硬拦截、三档确认、卡片插话改方向、熄屏 `interrupted` 精确停机<br>• **自进化技能 (`PhoneSkillDrafter.kt` + `PhoneSkillScriptCompiler.kt`)**：复杂未知任务跑通 ≥3 步自动脱敏起草五节技能文档，稳定后编译回放脚本<br>• **Android 14+ 后台虚拟屏 (`background/`)**：Shizuku/Sui/自连 ADB 不打扰执行 | 原生依托 Flutter + PRoot Ubuntu 本机跑 DSH 引擎（装机需 ~1GB 空间），对简单日常口语没有 `mobile-use` 的 18ms 端侧 L0/L1 秒杀链路 | **提取并移植其 `phone/` 下的 L2 执行引擎、安全门、控制岛与技能沉淀机制**，取代 `com.mobileuse.core.l2.Loop` |
| **`phone-workspace-agent`** | 持久云端 Linux/浏览器工作区、文件/文档生成（PDF/Word/Excel）、跨天记忆与项目沉淀、电脑画面实时接管 | 不适合高频本机 App 操作与系统级语音直达 | **云端电脑执行层（Grok Bot VM）**，承接长耗时/文档/网页/后台盯盘任务 |

---

## 2. 统一端云架构与核心调用链

```mermaid
flowchart TB
    Entry["前端入口 (d:\\phone-work 仿 Grok Bot UI)<br/>• 对话输入框<br/>• 全局可拖拽 Mobile-Use 悬浮球麦克风 (FloatButton / MobileUseOrb)"] --> Router["端云任务路由器 (Task Router)"]

    Router -->|"手机端任务"| PhoneSession["com.mobileuse.core.l0.Session.say()"]
    Router -->|"云端电脑任务"| CloudVM["phone-workspace-agent (Grok Bot VM)<br/>由队友实现，按最小契约接入"]
    Router -->|"混合协同任务"| Hybrid["端云任务编排器<br/>手机采集/写日历 ↔ 云端出文档/发草稿"]

    subgraph MobileEngine["Android 手机控制引擎（保留 L0/L1 + 替换 L2）"]
        L0["L0 规则/页面地图/YAML 技能 (14ms)<br/>Phrases.kt · General.kt · Skills.kt"]
        L1["L1 端侧自训 mmBERT ONNX (18.6ms)<br/>OwnL1.kt · Bpe.kt"]
        L2["新 L2：dsh-Go 思路复杂任务引擎<br/>• DshL2AgentRunner (挂载到 Session.runModel)<br/>• PhoneToolCatalog (17 固定工具，保 KV Cache)<br/>• PhonePlan Runtime (`run` 批量多步 + expect + collect)<br/>• SafetyGate (硬拦截 + 三档确认卡)<br/>• ControlOverlay (胶囊/卡片实时插话 + EdgeBeam)<br/>• PhoneSkillDrafter (≥3步跑通自动沉淀技能 → 反哺 L0/L1)"]
        V0["底层执行驱动：复用 V0Service + TreeDumper + Selector + AppStartGuard<br/>+ 可选扩展 Android 14+ 后台虚拟屏 (Shizuku/自连 ADB)"]

        PhoneSession --> L0
        L0 -->|"未命中说法表"| L1
        L1 -->|"高置信度映射回 L0"| L0
        L0 -->|"done / handback (0.6s 极速结束)"| Done["语音播报 + 回流聊天流"]
        L0 -->|"未识别 或 handover"| L2
        L1 -->|"低置信度 / 未知复杂任务"| L2
        L0 & L2 --> V0
        L2 -.->|"技能验收通过并编译回放脚本"| L0
    end
```

---

## 3. 核心改造一：端云路由器（先判手机还是电脑）

在用户发出文字或悬浮球语音后、进入具体执行前，插入一层轻量级 **Task Router**（优先本地规则 + L0/L1 快速探针，未命中再走轻量模型分类，总延迟控制在 150–300ms 内）：

### 3.1 判定优先级（从快到慢，避免把简单手机任务拖慢）
1. **Step 0 — 本地秒判（< 30ms，零网络）**：
   - 先过 `mobile-use` 的 `L0.parse()` + `OwnL1.recognize()`。
   - 只要高置信度命中 `mobile-use` 的本地技能（闹钟、计时、日历、电量、音量、手电筒、高德导航、打开某 App、念屏等），**直接判为 `phone_l0_l1` 立即本机执行**，根本不走云端分类！
2. **Step 1 — 端云意图分类（~200ms，快速小模型）**：
   - 未命中 L0/L1 的自由指令，携带 `{ text, currentBotId, installedPhoneApps, hasAttachments }` 发给 Router 分类器：
     - **`phone_l2`**：涉及手机上已安装的第三方 App（微信、美团、淘宝、小红书、12306、滴滴、银行等）、或明确要求操作本机屏幕/联系人/本地通知。
     - **`cloud_vm`**：涉及长文档生成（PDF/Word/Excel/PPT）、代码/训练监控、网页深度调研、多文件批处理、后台定时盯盘、持久浏览器会话任务。
     - **`hybrid`**：同时命中两类信号（例如“把微信群通知整理成清单写进手机日历并生成邮件草稿”），输出有序子任务 DAG：手机 L2 采信息 → 云端 VM 整理出稿 → 手机 L0/L1 写日历并展示交付卡片。

---

## 4. 核心改造二：用 `dsh-Go` 思路精确替换 `mobile-use` 的 L2 层

### 4.1 精确代码接缝（Zero-Rewrite 替换点）
在 `morning-cml/mobile-use` 中，L0/L1 与 L2 的边界已经天然解耦在以下两处：
- **`android/core/src/main/kotlin/com/mobileuse/core/l0/Session.kt`（第 25 行）**：
  ```kotlin
  val runModel: ((String, AtomicBoolean, List<Pair<Map<String, Any?>, String>>) -> Map<String, Any?>)? = null
  ```
- **`android/app/src/main/kotlin/com/mobileuse/v0/L0Host.kt`（第 91 行）**：
  ```kotlin
  Session(env(), avoid, l1 = l1(), runModel = ::runModel, onModelStart = ::modelStart, onModelDone = ::modelDone)
  ```
**改造策略**：保留 `V0Service`、`TreeDumper`、`Selector`、`AppStartGuard`、`L0`、`OwnL1`、`FloatButton`、`Voice`/`OfflineStt` 全部不变；将 `L0Host.runModel` 的实现从原来的 `com.mobileuse.core.l2.Loop` 切换为新的 **`DshL2Runner`**！

### 4.2 从 `dsh-Go` 移植到 `DshL2Runner` 的五大核心模块

#### 模块 A：固定工具目录 `PhoneToolCatalog`（保住大模型 KV Cache）
直接借鉴 `dsh-Go` 的 `PhoneToolCatalog.kt` 设计原则：**工具列表与 JSON Schema 永远固定，不随权限开关动态增删**（权限未开时由执行器返回可操作提示，绝不破坏前缀 KV Cache）。

首期接入 12 个核心工具（全部映射到 `mobile-use` 现有的 `LocalPhone` 原语）：

| `dsh-Go` 工具名 | 底层映射到 `mobile-use` V0 原语 | 相比旧 L2 的提升 |
|---|---|---|
| `apps` / `open` | `Apps.list()` / `open` + `AppStartGuard` | 直接复用 `mobile-use` 的真实桌面名称与 ColorOS 关联启动自动放行 |
| `intent` | `Sys.kt` / `L0.kt` 系统直达入口 | L2 规划中途也能主动走原生 Intent，能直达就不点 UI |
| `screen` | `TreeDumper` + 可选端侧 OCR + `AndroidImages` | 返回带编号 `s1/s2...` 的压缩语义元素列表（文本/角色/view_id/容器关系），银行卡/身份证前置打码 |
| `tap` / `type` / `scroll` / `key` | `click` / `type` / `scroll` / `global` | 支持编号选择器 `{"screen":"s7","id":12}` 与字面选择器 `{"text":...,"role":...,"in":...}`；歧义必报 `ambiguous`，不盲点 |
| **`run`（最核心）** | 新增 `PhonePlanRunner`（移植 `dsh-Go/phone/runtime/`） | **一次模型调用执行多步计划**（`open → tap → type(submit, expect) → optional 跳弹窗 → collect`），大幅降低端到端耗时与 Token 消耗 |
| `collect` | 封装 `scroll` + `TreeDumper` 去重收集 | 有界翻页列表采集（`max_pages` 1–30、`until` 停止词），适合查订单/比价/翻聊天记录 |
| `handoff` | 返回 `end="handback"` + 原因卡片 | 显式将密码、验证码、人工登录、最终付款交还给用户，并保留当前上下文待续接 |
| `clipboard` / `notify` | Android `ClipboardManager` / `NotificationManager` | 支持跨 App 传文本与任务完成/待确认推送 |

#### 模块 B：多步声明式执行引擎 `PhonePlan`（`run` 工具）
移植 `dsh-Go` `phone/runtime/` 下的纯 Kotlin 引擎（`PhonePlan.kt`、`PhonePlanParser.kt`、`PhoneSelector.kt`、`RuntimeConditions.kt`、`RuntimeWaiter.kt`）：
- **模型一次输出多步计划**（示例：未知购物/外卖 App 搜索加购）：
  ```json
  {
    "steps": [
      {"do": "open", "app": "美团", "expect": {"app": "com.sankuai.meituan"}},
      {"do": "tap", "on": {"text": "跳过"}, "optional": true},
      {"do": "tap", "on": {"role": "input", "text": "搜索"}},
      {"do": "type", "text": "高分轻食", "submit": true,
       "expect": {"exists": {"text": "销量", "role": "tab"}}},
      {"do": "collect", "on": {"role": "list"}, "max_pages": 2}
    ]
  }
  ```
- **事件驱动等待 + 自动点掉弹窗**：带 `expect` 或 `wait.until` 的步骤用 `mobile-use` 的 `Events.kt` 事件触发条件评估（替代旧 L2 每步固定等 1 秒像素停稳），等待预算（默认 8s）内自动点掉「以后再说/我知道了/跳过」等低风险弹窗（每步最多 3 次）。
- **严格防漂移**：`screen: "s7"` 编号只在最近两次完整原生观察内有效；页面重排或目标歧义时立刻中止 `run`，返回最新屏幕与 `candidates` 交给大模型重新决策，绝不盲目重放发送/支付动作。

#### 模块 C：统一安全门 `SafetyGate`（融合两套安全机制）
合并 `mobile-use` 的 `Safety.kt`（已有的购物页红圈复核、金融包名拦截、系统权限框检测）与 `dsh-Go` 的 `SafetyGate.kt`：
- **硬拦截红线**（始终交还用户，除非用户显式长按 1.5s 解除限制）：密码/验证码输入框、系统权限与设置页、银行/支付/券商黑名单 App。
- **三档确认策略**：`每次都询问`（默认）/ `本任务免确认`（30 分钟或本轮结束过期）/ `始终免确认`。
- **原生确认卡固定三键**：`允许一次` / `本轮允许` / `取消`（30 秒超时按取消处理）。
- **恢复续办补齐**：补全 `Session.kt:128` 之前标为 TODO 的「交还以后接着做（`waiting` 续接）」能力——用户输完密码或确认后点击胶囊里的「继续」，`DshL2Runner` 重新 `screen` 读当前状态并接着完成剩余目标。

#### 模块 D：悬浮球与悬浮控制岛融合（`FloatButton.kt` + `ControlOverlay.kt`）
- **复用 `mobile-use` 的 `TYPE_ACCESSIBILITY_OVERLAY` 通道**：无需申请容易被国产 ROM 拦截的「悬浮窗」权限！
- **三形态状态机**：
  1. **闲置态（悬浮麦克风小球）**：`FloatButton.kt` 升级为 Apple Liquid Glass 样式（对应本前端已实现的 [MobileUseOrb.tsx](file:///d:/phone-work/src/components/MobileUseOrb.tsx)），可 1:1 拖拽、贴边半藏；点击即调 `Voice.wake()` 语音下达指令。
  2. **L2 执行态（顶部 48dp 控制胶囊 + `EdgeBeam` 边缘光效）**：显示目标 App、当前步骤、暂停/继续、长按 1 秒急停；截图与派发手势前自动调用 `concealed()` 隐身避让。
  3. **展开态（控制卡片）**：点击胶囊展开，查看思考摘要、已完成步骤、**实时插话框**（改方向直接注入 `DshL2Runner` 下一轮上下文），遇确认卡或键盘自动平滑上移避让 12dp；熄屏即按 `interrupted=true` 停止。

#### 模块 E：自进化闭环 `PhoneSkillDrafter`（让 L2 越用越快、反哺 L0/L1）
移植 `dsh-Go` `phone/skills/` 的核心机制，解决“复杂未知任务每次都要重走 L2”的问题：
1. **自动起草**：L2 正常完成且至少执行 ≥3 步有效动作后，后台调用起草提示词，读取「用户目标 + 抽象动作清单（不含截屏和隐私文本）」，生成五节自然语言技能文档（入口 / 步骤 / 易错点 / 完成判据 / 交还时机），所有姓名/金额/号码自动脱敏参数化为 `<参数>`。
2. **安全生效生命周期**：草稿出现在当前对话顶部卡片 → 用户点「收下」进入**试用** → 实际办成一次转**常用** → 最近 5 次可评价使用失败 3 次自动停用。
3. **反哺 L0/L1**：L2 新任务启动时自动注入匹配的常用技能摘要（最多 40 条）；对连续稳定跑通的技能，由 `PhoneSkillScriptCompiler` 编译为带参数的确定性 `PhonePlan` 回放脚本，下次 L0/L1 命中后直接本机毫秒级回放！

---

## 5. 与队友 `phone-workspace-agent`（云端电脑）的最小对接契约

前端与手机引擎不依赖队友云端 VM 的内部实现，约定以下 4 个标准接口即可并行开发、一键联调：

| 接口 / 通道 | 方向 | 负载说明 |
|---|---|---|
| `POST /api/router/dispatch` | App → 网关 | `{ text, botId, attachments, phoneApps, phoneForeground }` → 返回 `{ route: "phone_l0_l1" \| "phone_l2" \| "cloud_vm" \| "hybrid", plan }` |
| `WS /api/stream/{botId}` | 云端 → App | 流式事件：`token`、`vm_step`、`approval_required`、`artifact_ready`、`phone_tool_request`（云端任务需要反调手机能力时）、`done` |
| `POST /api/vm/{botId}/takeover` | App ↔ 云端 | 申请/释放云端电脑屏幕接管锁 + 返回实时画面流 URL（直接挂载到前端 [ComputerSheet.tsx](file:///d:/phone-work/src/components/ComputerSheet.tsx)） |
| `POST /api/artifacts/sync` | 手机 ↔ 云端 | 手机 L2 生成的回执/截图与云端 VM 生成的 PDF/表格统一同步至前端 [LibraryView.tsx](file:///d:/phone-work/src/components/LibraryView.tsx) 与 [ProjectsView.tsx](file:///d:/phone-work/src/components/ProjectsView.tsx) |

---

## 6. 建议落地路线图（4 个迭代里程碑）

| 里程碑 | 负责模块 | 具体交付物 | 量化验收标准 |
|---|---|---|---|
| **M1（当前已完成前端基线）** | `d:\phone-work` 前端 | 仿 Grok Bot 全套 Apple Liquid Glass 移动端界面 + 可拖拽 Mobile-Use 悬浮球麦克风 + 端云三路由前端演示 | 真机浏览器/PWA 全屏流畅体验，零报错 |
| **M2（原生 Android 壳 + L0/L1 接通）** | `d:\phone-work` + `mobile-use/android` | 用 Capacitor 将 React 前端打成 Android APK，同进程挂载 `mobile-use` 的 `V0Service`、`L0Host`、`OwnL1` 与 `Voice`/`OfflineStt`；将网页悬浮球绑定原生 `FloatButton` | 语音说“明早 8 点闹钟 / 建日程 / 查电量”真机 **< 0.8s** 完成，离线 L1 意图识别 **< 25ms** |
| **M3（L2 引擎替换上线）** | `mobile-use/android/core` + 移植 `dsh-Go/phone` | 实现 `DshL2Runner` 替换 `L0Host.runModel`：落地 `PhoneToolCatalog`、`PhonePlanParser/Runner` (`run` + `collect`)、`SafetyGate` 三档确认、悬浮控制胶囊插话与 `PhoneSkillDrafter` | 复跑 `mobile-use` 37 道真机评测题 + 5 道新增未知多步任务：模型轮次降低 ≥40%，未知任务成功率显著高于原 `Loop`（29/37），且跑通后可自动生成脱敏技能草稿 |
| **M4（端云合体 + 比赛 Demo）** | 全链路联调 | 接入队友 `phone-workspace-agent` 云端 VM 网关；跑通「悬浮球语音 → 手机 L2 采集群通知 → 手机 L0 写日历 → 云端 VM 生成清单 PDF 与邮件草稿 → 手机接管确认交付」全链路 | 输出完整耗时、模型调用次数、成功率与断线/接管恢复实测报告 |
