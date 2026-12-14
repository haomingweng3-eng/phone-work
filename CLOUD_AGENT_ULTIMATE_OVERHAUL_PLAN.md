# 云端智能体执行内核 V5 深度调研与大改总方案

> **核心目标**：聚焦单机云电脑执行内核本身（暂不铺商业化/多人/托管云），彻底解决「复杂任务易卡死、遇全新陌生任务不够聪明、网页操作脆弱、交付质量不稳定」四大痛点，将真实开放任务完成率推向 **≥95%~98%**，遇未见过的新问题也能自主拆解、自动绕路、自我验收、稳定交付。

---

## 一、深度诊断：为什么现在还做不到“百分百完成 + 遇新题也能解”？

通过对当前云端核心源码（[runner.py](file:///d:/phone-work/cloud-backend/app/runner.py)、[planner.py](file:///d:/phone-work/cloud-backend/app/planner.py)、[tools.py](file:///d:/phone-work/cloud-backend/app/tools.py)、[browser_handoff.py](file:///d:/phone-work/cloud-backend/app/browser_handoff.py)、[browser_use_bridge.py](file:///d:/phone-work/cloud-backend/app/browser_use_bridge.py)、[dsh_bridge.py](file:///d:/phone-work/cloud-backend/app/dsh_bridge.py)）的逐行审计，结合 2025–2026 业界 SOTA Agent 工程实践（Manus Context Engineering、Anthropic Effective Harnesses、CodeAct / Programmatic Tool Calling、Stagehand / Playwright Accessibility Tree + Set-of-Mark），我们定位出 **10 个决定上限的结构性硬伤**：

| # | 根因短板 | 源码精确位置 | 实际引发的“笨 / 失败 / 卡死”现象 |
|---|---|---|---|
| **1** | **一刀切关掉深度思考（无快慢脑协同）** | [planner.py#L499-L500](file:///d:/phone-work/cloud-backend/app/planner.py#L499-L500) | 对所有轮次（包括第 1 轮拆解陌生难题、连续报错后找破局方案）全强制 `enable_thinking=False`。简单查票很快，但**遇没见过的新任务模型根本没动脑，拍脑袋直接乱调工具**。 |
| **2** | **没有显式任务计划板（`plan.json` 注意力锚定）** | [runner.py#L848-L878](file:///d:/phone-work/cloud-backend/app/runner.py#L848-L878) | 面对包含 4~6 个子目标的长任务（如“抓 3 家竞品 → 对比算 ROI → 写 Word → 画 2 张图 → 核对无误交付”），无结构化进度清单，做到第 3 步就遗忘第 4 步或漂移跑偏。 |
| **3** | **暴力截断旧上下文 + 破坏 KV-Cache** | [runner.py#L1619-L1629](file:///d:/phone-work/cloud-backend/app/runner.py#L1619-L1629) | `_compact_messages` 阈值仅 `28,000` 字符（不到模型 128K 窗口的 7%！）且直接就地改写旧消息，既**击穿 KV-Cache 拖慢响应**，又把前几轮辛辛苦苦抓到的网页数据/表头截没，导致后半程失忆或胡编。 |
| **4** | **死正则工具裁剪，遇新任务直接“砍掉手脚”** | [planner.py#L236-L264](file:///d:/phone-work/cloud-backend/app/planner.py#L236-L264) | `_SPECIALIST_GROUPS` 靠硬编码关键词放行工具。用户说“把这个视频转 gif / 跑个脚本转换格式 / 分析这个数据库”，只要没说出“shell/终端”等死词，`run_shell` 等关键工具**直接被隐藏，模型以为自己做不到**。 |
| **5** | **`run_python` 还是“瘸腿脚本”，不是真正的 CodeAct** | [tools.py#L1202-L1237](file:///d:/phone-work/cloud-backend/app/tools.py#L1202-L1237) | ① `cwd` 在 `tmp/run_xxx`，但上传文件在 `workspace/uploads/`，相对路径天然错位必报一次 `FileNotFoundError`；② 不能在 Python 内直接批量调用 MCP/工具（10 次查询要跑 10 轮 LLM，按 BFCL 衰减公式 0.9¹⁰ 仅剩 35% 成功率）；③ 缺常用第三方库时无法自动补装；④ 每次冷启动无法复用中间变量。 |
| **6** | **内置浏览器感知停留在浅层 DOM，看不懂现代复杂网页** | [browser_handoff.py#L140-L310](file:///d:/phone-work/cloud-backend/app/browser_handoff.py#L140-L310) | ① 穿不透 **Shadow DOM** 和**跨域 iframe**；② 只扫前 90 个元素，导航栏一多正文按钮直接丢失；③ 缺 **CDP 无障碍树（AXTree）** 和 **Set-of-Mark（红框编号截图）**；④ 缺 6 个刚需原子能力：按键（Enter/Esc/Ctrl+A）、下拉选择、网页上传文件、等待网络空闲、多标签页切换、只读 JS 抽取表格/网络接口数据。 |
| **7** | **`browser-use` 桥接存在 3 处自毁配置** | [browser_use_bridge.py#L50-L103](file:///d:/phone-work/cloud-backend/app/browser_use_bridge.py#L50-L103), [#L186-L208](file:///d:/phone-work/cloud-backend/app/browser_use_bridge.py#L186-L208) | ① 强制每 2 步打断重注入提示，且页面文本 2 步没变化就强行判失败；② 给需要看图操作的 `browser-use` 传了纯文本模型 `cfg["model"]` 而不是多模态视觉模型；③ `surface_endpoint` 拦截了 `Target.createTarget`，任何点击开新标签页的网站（电商/新闻/OA）直接被拦死！ |
| **8** | **“熔断器”只会一刀切杀任务，不会分级换路破局** | [runner.py#L201-L230](file:///d:/phone-work/cloud-backend/app/runner.py#L201-L230), [#L1182-L1230](file:///d:/phone-work/cloud-backend/app/runner.py#L1182-L1230) | `LoopBreaker` 连续失败 3 次直接 `raise PlannerError` 宣告死亡；步数提示不区分“正在稳步推进复杂任务”还是“原地死循环”。缺乏结构化的 **策略降级/升级阶梯** 与 **根因会诊（Reflexion）**。 |
| **9** | **交付验收只查“文件大于 1 字节”，不查内容真假与质量** | [runner.py#L535-L596](file:///d:/phone-work/cloud-backend/app/runner.py#L535-L596) | 不自动验 Excel 公式错误（`#REF!/#DIV/0!`）；不看一眼画出来的图表是不是中文乱码/文字重叠/白图；不核对网页表单是否真提交成功；不核对结论数字是否与工具原始返回一致。 |
| **10** | **串行调工具 + 无跨任务经验沉淀** | [runner.py#L988-L1180](file:///d:/phone-work/cloud-backend/app/runner.py#L988-L1180) | ① 同一轮模型并发发起的多个只读查询仍被 `for` 循环串行执行（耗时白白翻 3~4 倍）；② 辛辛苦苦攻克一个新网站/新流程的 10 步经验用完即丢，下次遇到同类新任务重新踩一遍所有坑。 |

---

## 二、2025–2026 业界 SOTA 核心共识（我们该直接借力的设计哲学）

综合调研 **Manus**、**Anthropic Claude Agent Harness**、**Microsoft CodeAct / Programmatic Tool Calling**、**Stagehand / Playwright MCP / Browser-Use 3.0** 四大一线实践，2026 年高可靠通用 Agent 已经形成非常明确的 5 条黄金法则：

1. **代码即行动（CodeAct + Programmatic Tool Calling）远胜纯 JSON 工具堆砌**：
   - 研究数据（BFCL v3/v4）：当活跃工具超过 20 个时，单步选错/传错参数的比例高达 22%~35%，5 步链式调用累积成功率直接腰斩到 ~59%。
   - 让 Agent 在一个**强力 Python 工作区里直接写代码编排循环、解析任意新格式、并发调用内部工具代理、并现场 `assert` 自检**，能把 10 轮脆弱工具调用压缩成 1~2 轮确定性代码，而且对**从未见过的陌生任务具备无限泛化能力**（没有专用工具？自己写 20 行 Python 现场造工具！）。
2. **上下文工程三原则（Manus 实战验证）**：
   - **KV-Cache 稳定优先**：系统前缀与核心工具定义保持稳定，动态信息（计划板、当前网页、临时提醒）永远追加在队尾，绝不就地篡改旧消息。
   - **文件系统即无限外存 + 保留真实错误轨迹**：大段网页/表格存进工作区文件、只留索引摘要，随时按需翻阅；**保留失败报错堆栈在上下文里**，让模型看到错因才能真正改道，而不是盲目重试。
   - **显式计划复述（`plan.json` / `todo` Recitation）**：复杂任务维护一份结构化 JSON 任务清单并投影到最近上下文末尾，利用注意力近因效应彻底根治“做一半忘需求”。
3. **浏览器三层混合感知（AXTree + DOM 抽取 + Set-of-Mark 视觉）**：
   - **日常导航用 CDP Accessibility Tree（无障碍树）**：比原始 HTML 省 80% Token、穿透 ARIA 语义且不怕 CSS 类名改版；
   - **页面数据抓取直接跑只读 JS / 拦截 XHR JSON**：1 秒拿全页表格/列表，绝不用视觉截图逐行肉眼抄数；
   - **Canvas / 复杂图标 / 无语义控件切 Set-of-Mark（红框编号标注截图）+ VLM**：模型只需说“点 `[17]`”，彻底消灭坐标偏移。
4. **分层验证器（Deterministic + Visual Critic）取代“求模型别犯错”**：
   - Anthropic 明确指出：靠提示词叮嘱“请仔细检查”在规模化场景下必然失效，必须由 **Harness 确定性代码验证 + 轻量视觉自检** 把关：Excel 必跑公式与空值检查、图片必跑空白/乱码/视觉抽检、网页提交必验 URL/DOM 状态变更。
5. **动态快慢脑与能力升级阶梯（Adaptive Reasoning + Escalation Ladder）**：
   - 简单任务快脑直出；复杂/陌生任务或连续受挫时，自动拉起**慢脑深度思考（Thinking / 强模型）**做一次全局复盘并切换执行层级，绝不一条黑路走到死。

---

## 三、云端智能体 V5 终极重构架构蓝图

我们不需要推倒重写已有 UI、密码盒、二维码直发、31 个 MCP 和手机联动，而是把 **云端执行大脑与四肢升级为统一的 V5 Autonomous Harness**：

```mermaid
flowchart TD
    U["用户任务 / 文件 / 网页指令"] --> R["① 意图分诊与快慢脑路由 (Task Triage)"]
    R -->|"简单直达任务"| FAST["快脑模式 (非思考极速模型)"]
    R -->|"陌生/多目标/复杂任务"| PLAN["慢脑初始化 (开启 Thinking 生成结构化 PlanBoard)"]
    PLAN --> LOOP["② 核心执行循环 (Append-Only 上下文 + KV-Cache 友好)"]
    FAST --> LOOP

    subgraph LADDER["③ 五级自动升级执行阶梯 (遇到卡点自动换道, 绝不死循环)"]
        direction LR
        L0["L0 直连 MCP\n(31连接器 + 按需发现)"] --> L1["L1 超级 CodeAct\n(Python内嵌工具SDK + 并发 + 自动装库)"]
        L1 --> L2["L2 强力可控浏览器\n(CDP AXTree + XHR拦截 + 全原子操作)"]
        L2 --> L3["L3 VLM 视觉 SoM\n(红框编号图 + 多模态精准点击)"]
        L3 --> L4["L4 外科手术人机协同\n(密码盒盲填 / 二维码直发 / 局部接管)"]
    end

    LOOP --> LADDER
    LADDER -->|"并行执行只读工具"| OBS["④ 状态观测 & 失败根因会诊 (Reflexion)"]
    OBS -->|"未完成/遇挫"| REFLECT{"连续失败或卡顿?"}
    REFLECT -->|"是: 拉起慢脑会诊换路线"| LOOP
    REFLECT -->|"否: 更新 PlanBoard"| LOOP
    OBS -->|"宣称完成"| VERIFY["⑤ 独立质量验收网关 (Deterministic + Visual Critic)"]
    VERIFY -->|"不通过 (缺文件/公式错/图乱码/未生效)"| LOOP
    VERIFY -->|"验收通过"| LEARN["⑥ 交付成果 + 异步提炼可复用经验 (Auto-Skill)"]
```

---

## 四、六大核心大改模块详解（精确到文件与实现机制）

### 模块 1：快慢脑动态路由 + 结构化任务板（PlanBoard）
> **解决**：陌生任务不动脑、多目标做到一半漏项、报错后只会机械重试。
> **涉及文件**：[planner.py](file:///d:/phone-work/cloud-backend/app/planner.py)、[runner.py](file:///d:/phone-work/cloud-backend/app/runner.py)

1. **三档自适应思考模式（Adaptive Reasoning）**：
   - **极速直行（`thinking=False`）**：单一查询、日常对话、常规工具执行步，保持 1~2 秒级低延迟。
   - **战略规划 / 破局会诊（`thinking=True` 或切高智商模型如 `qwen3.8-max` / `deepseek-v4.1` 思考模式）**：仅在 **3 个关键节点** 自动开启：
     1. 判定为「复杂/陌生多步任务」的 **Turn 1**（先花 3~5 秒想清楚完整路线和兜底方案）；
     2. 触发 **卡点会诊**（连续 2 次工具失败或页面无进展，强行切慢脑分析根因并换路线）；
     3. 验收器打回或长文档深度综合撰稿轮次。
   - **视觉专脑（`vision_model`）**：凡涉及网页截图、SoM 红框图、用户发图、扫描 PDF、图表质量抽检，**强制走多模态模型**（`qwen3.8-omni-flash` / `qwen3-vl-plus`），彻底修复以前把纯文本模型塞给视觉流程的问题。
2. **结构化 `PlanBoard` 工具（`plan_update`）与末尾复述**：
   - 新增轻量内部工具 `plan_update(goal, steps=[{id, title, status, note}], deliverable_spec)`，复杂任务第 1 轮先写下明确的子步骤和预期交付物清单（存成 `run_dir/plan.json`）。
   - 每轮只把最新 5 行精简版 `PlanBoard` 附在末尾提示里（Manus Recitation 技巧），**绝不改写前面的历史消息**，既保持 KV-Cache 命中率，又让模型永远记得还差哪一步没交付。

---

### 模块 2：超级 CodeAct 引擎（赋予处理一切“从未见过的新任务”的万能创造力）
> **解决**：没有现成工具就不会做、多步批量查询极慢且出错、路径错位、缺库直接挂。
> **涉及文件**：[python_runtime.py](file:///d:/phone-work/cloud-backend/app/python_runtime.py)、[tools.py](file:///d:/phone-work/cloud-backend/app/tools.py)

这是让 Agent 在**陌生新任务上脱胎换骨**的头号杀器：
1. **统一工作区路径与智能文件解析**：
   - 在 [python_runtime.py](file:///d:/phone-work/cloud-backend/app/python_runtime.py) 注入轻量 helper 模块 `grok_env`（或预置符号链接/快捷路径映射），让模型无论写 `"uploads/a.csv"` 还是 `"artifacts/out.xlsx"` 都能自动定位到真实工作区，**零路径踩坑**；并把运行目录中新建的 `artifacts/*` 文件自动列回给模型，支持一键标注交付。
2. **Programmatic Tool Calling（在 Python 里直接调 MCP / 网页 / 文档！）**：
   - 启动一个仅绑定 `127.0.0.1` + 一次性 run token 的**只读内部工具桥**，在 `python_runtime.py` 提供 `gb.search(q)`、`gb.fetch(url)`、`gb.mcp(server, tool, **kwargs)`、`gb.read_doc(path)`、`gb.ocr_image(path)`。
   - **威力示例**：用户让“对比北京、上海、深圳、青岛、成都未来 7 天天气，以及 5 家新能源车企最新股价，做成带双轴图表的专业 Excel 报告并转高清图”——以前要跑 12 轮 LLM 极易超时/丢数据；升级后 **1 段 Python `ThreadPoolExecutor` 并发调完 10 个 MCP + 清洗 + 画图 + 写 Excel + 自检断言**，1 轮 8 秒搞定，准确率翻倍！
3. **内置万能文档与数据处理工具箱 + 缺失库受控自愈**：
   - 预装并统一封装高频处理库（`openpyxl`, `python-docx`, `python-pptx`, `pypdf`, `pdfplumber`, `pypdfium2`, `pillow`, `matplotlib`, `pandas`, `beautifulsoup4`, `lxml`, `qrcode`, `chardet`）。
   - 若执行新任务遇到 `ModuleNotFoundError`（例如用户传了 `.ics`/`.eml`/`.epub`/音频/特殊压缩包），提供白名单内的受控自动补装或优雅回退策略，而不是直接报错放弃。
4. **结构化代码报错引导 + 保留完整上下文轨迹**：
   - 出错时保留精确 traceback + 行号上下文 + 当前目录文件列表；移除暴力 28K 截断，改用 **两层无损外存机制**：单次工具输出超 12KB 时自动落盘到 `tmp/obs_<step>.txt`，消息里保留前 4KB + 关键结构摘要 + 行号查询方法，历史内容永远不丢！

---

### 模块 3：统一动态工具发现（淘汰死正则裁剪，让 31+ 个 MCP 真正召之即来）
> **解决**：死正则把真正需要的工具藏没了，而全量塞给模型又导致选错工具。
> **涉及文件**：[planner.py](file:///d:/phone-work/cloud-backend/app/planner.py)、[tools.py](file:///d:/phone-work/cloud-backend/app/tools.py)

1. **精简稳固的常驻核心工具集（固定 ~15 个，保护 KV-Cache！）**：
   - 通用万能底座始终在场：`plan_update`、`run_python`（超级 CodeAct）、`run_shell`（带审批门）、`list_workspace`、`read_document`、`save_document`、`share_file`、`table_to_png`、`send_image_to_chat`、`browser_*`（精简强力组）、`mcp__websearch__web_search`、`mcp__fetch__fetch_webpage`、`tool_search`、`done`。
   - **关键变化**：`run_shell` 不再被死正则藏死（安全仍由审批卡严格把关！），遇到任何系统级新工具需求（ffmpeg/git/zip/node 脚本）模型永远知道自己能做！
2. **新增元工具 `tool_search(query)` + 语义标签目录**：
   - 在系统提示词末尾附一份极简的 **10 行“可扩展能力目录表”**（仅占 ~300 Token：列出所有已启用的 31 个 MCP / 专业工具的一句话能力和 ID，不塞冗长 JSON Schema）。
   - 命中明显语义直接预加载；一旦遇到**新颖跨界需求**，模型可以随时调 `tool_search("股票/B站/飞书/PDF/密码箱")`，后端立即把对应工具的完整 Schema 注入下一轮！彻底兼顾 **“零工具遗漏”** 与 **“Schema 精炼不降智”**。
3. **只读工具自动并行执行**：
   - [runner.py#L988](file:///d:/phone-work/cloud-backend/app/runner.py#L988) 识别模型单轮发出的多个只读工具调用（`mcp__websearch__*`、`mcp__fetch__*`、`mcp__finance__*`、`mcp__weather__*`、`mcp__knowledge__*`、`read_document`、`list_workspace`），使用 `asyncio.gather` **真并行执行**，保留原顺序写回结果，调研类任务直接提速 2~4 倍！

---

### 模块 4：下一代混合浏览器内核（AXTree + Set-of-Mark + XHR 拦截 + 完整操控）
> **解决**：复杂陌生网站点不中、看不见 Shadow DOM、弹新标签页被拦死、`browser-use` 频繁超时回退。
> **涉及文件**：[browser_handoff.py](file:///d:/phone-work/cloud-backend/app/browser_handoff.py)、[browser_use_bridge.py](file:///d:/phone-work/cloud-backend/app/browser_use_bridge.py)、[tools.py](file:///d:/phone-work/cloud-backend/app/tools.py)

1. **升级 `browser_read_page` → 真 CDP 无障碍树（Accessibility Tree）+ Shadow DOM 穿透**：
   - 调用原生 CDP `Accessibility.getFullAXTree` + 递归穿透 `el.shadowRoot` 和嵌套 `iframe`，生成类似 Playwright MCP 的极简语义树（每个可交互节点分配稳定短期 ID `[e1]..[e150]`，附带 role、name、value、checked/disabled 状态和精确坐标）。
   - 同时保留 **Set-of-Mark（视觉编号叠加模式）**：当遇到 Canvas、图标按钮、复杂日历选择器或连续点击无效时，后端用 Pillow 自动在截图上给可点击元素画醒目红框和数字标号 `[1][2][3]...` 发给视觉模型，模型只需调用 `browser_click(element_id=17)`，**点击精度质变！**
2. **补齐 6 个必杀浏览器原子工具**：
   - `browser_press_key(key)`：支持 `Enter`、`Escape`、`Tab`、`ArrowDown`、`Control+A`、`Backspace`（填搜索框、关弹窗、表单全选刚需）；
   - `browser_select_option(element_id_or_selector, value_or_label)`：原生 `<select>` 与常见下拉组件选择；
   - `browser_upload_file(element_id_or_selector, workspace_path)`：通过 CDP `DOM.setFileInputFiles` 直接把云电脑工作区里的 PDF/简历/图片上传到任意网页！
   - `browser_wait(condition="network_idle"|"text"|"selector", value=..., timeout=10)`：告别固定 `sleep`，等待 SPA 动态加载彻底就绪；
   - `browser_tabs(action="list"|"switch"|"close", tab_id=...)`：支持正常打开并切换新标签页（**解除 `surface_endpoint` 对点击弹出新标签页的误杀**，改为追踪同 Bot 派生出来的标签页树！）；
   - `browser_extract(mode="tables"|"links"|"json_apis"|"js", expression=...)`：
     - 自动提取页面上所有 HTML `<table>` 为结构化二维数组；
     - **网络层 XHR/Fetch JSON 嗅探缓存**（被动记录当前页最近 20 条 JSON API 响应摘要）——遇到反爬/分页列表页，直接读网页自己拉回来的干净 JSON，1 秒拿齐 100 条结构化数据！
3. **彻底修复 `browser_use_bridge.py`**：
   - 把传递给 `browser-use` 的模型从纯文本模型升级为 **可配置的视觉/强模型**（若主模型无视觉则自动设 `use_vision=False` 走纯 DOM 极速模式，或切 `vision_model` 走真视觉模式，绝不静默出错）；
   - 取消荒唐的 `max_steps=2` 强行切片打断，改为单次 `max_steps=8~12` + 基于步级回调检测“连续 3 步无 URL/DOM/网络变化”才提前中止；
   - 把我们的 `vault_list_logins` / `browser_fill_credential` / `browser_capture_qr` 同样注册为 `browser-use` 的原生自定义动作，让两条浏览器路线能力完全拉齐！

---

### 模块 5：五级自动升级阶梯 + Reflexion 破局会诊（告别“撞墙就挂”）
> **解决**：一出错就报 `loop_breaker` 终止任务，或一直盲点网页耗尽 24 轮。
> **涉及文件**：[runner.py](file:///d:/phone-work/cloud-backend/app/runner.py)

1. **把“死板杀进程的 LoopBreaker”升级为“故障分类 + 自动破局器”**：
   - 将工具失败细分为 **6 类结构化故障**，每类对应不同的自动恢复动作，而非一刀切放弃：
     | 故障类型 | 自动恢复策略（无需人工干预） |
     |---|---|
     | **限流 / 403 / 反爬**（搜索引擎或某站点） | 自动换数据源（如 `websearch` 换引擎 / `fetch` 换 `browser` / 换百科·arXiv·财经 MCP），绝不原地重复刷同一源 |
     | **元素定位失败 / 点击后页面无变化** | 第 1 次自动用 `browser_wait` + 重抓 AXTree；第 2 次自动触发 **Set-of-Mark 红框截图 + 视觉脑重定位**；仍无解自动换 `browser_extract` 或人工接管 |
     | **Python 代码运行报错 / 路径错误** | 自动注入完整 traceback + 工作区真实文件列表，允许连续 2 次精准修代码；若因缺库按白名单补装 |
     | **登录墙 / 验证码 / 扫码 / 付款** | 立刻识别（URL + DOM + 视觉关键词）：有密码箱条目自动盲填，无条目弹 **Secure Store 卡片**，有二维码秒发 **`browser_capture_qr`**，验证码立即申请局部接管 |
     | **模型返回空/无效 JSON 参数** | 局部参数修复重试（不消耗大轮次），并记录参数 schema 提示 |
     | **真正不可达（域名不存在 / 站点宕机）** | 快速确认并如实告知用户，提供替代数据源方案，**绝不编造虚假数据** |
2. **智能进展评估替代机械步数上限**：
   - 不再因为做了 6 步浏览器就无脑打断（有些真实工作流比如填报复杂表单确实需要 10 步）。改为监测 **“信息增益 / 状态进展”**（是否出现了新 URL、新页面内容、新数据文件、或更新了 `PlanBoard` 步骤状态）：
     - 有实质进展 → 放宽预算到 `MAX_TURNS = 32` 安心做完；
     - 连续 3 轮无任何状态增量 → **自动触发一次“慢脑破局会诊”**（开启 Thinking 强制审视：为什么卡住？下一步换 L0/L1/L2/L3/L4 哪一条新路？），如果会诊换路后依然无法推进，才优雅降级并带齐已有成果向用户汇报卡点。

---

### 模块 6：独立交付质量验收网关（Deterministic + Visual Critic）+ 自动经验沉淀
> **解决**：做出来的 Excel 有公式错、图表乱码/挤成一团、漏答需求、下次同类新任务重踩坑。
> **涉及文件**：[runner.py](file:///d:/phone-work/cloud-backend/app/runner.py)、[office_tools.py](file:///d:/phone-work/cloud-backend/app/office_tools.py)、[skills_manager.py](file:///d:/phone-work/cloud-backend/app/skills_manager.py)

1. **三道强制自动质检关卡（模型调用 `done` 前自动执行，不通过打回自修最多 2 次）**：
   - **关卡 A（确定性文件质检 — 0 毫秒 LLM 成本）**：
     - 交付 `.xlsx` → 自动调用 `validate_excel()`，若存在 `#REF! / #DIV/0! / #VALUE! / #NAME?` 或空表，直接把具体工作表和单元格坐标打回给模型修好！
     - 交付 `.png / .jpg`（图表/表格图）→ 自动检查像素方差（防纯白/纯黑坏图）、尺寸分辨率（防糊图）以及文字是否含方块豆腐字（`□`）。
     - 交付 `.pdf / .docx / .csv` → 自动验证页数/行数 > 0、UTF-8 编码无乱码、非空可读。
     - 若有 `PlanBoard` → 检查是否还有 `pending / failed` 的关键子任务未交代。
   - **关卡 B（视觉质检 — 仅在生成复杂 Matplotlib 图表/海报/网页关键结果时触发，耗时 ~1.5s）**：
     - 用轻量多模态模型看一眼生成的图表：“中文标签是否清晰不重叠？图例是否被裁切？标题和数据是否完整可读？” 发现遮挡或截断，立刻给出 1 句具体修改意见让 `run_python` 重画！
   - **关卡 C（事实一致性抽核）**：
     - 对网页提交类动作（发信、建日程、填表）核查最后一步页面状态或接口回执；禁止把“工具失败/未查到”包装成“已完成”。
2. **跨任务自动经验沉淀（Episodic Memory / Auto-Playbook）**：
   - 当一个非平凡任务（步数 ≥ 4 且中途发生过纠错/换路）最终高分通过验收时，后台异步用轻量 LLM 提炼一条 5 行以内的 **经验卡（Playbook）**：
     - 适用场景 / 域名、最有效的工具组合路线、曾踩过的坑与绕法（例如“某网站必须先点 X 再填表”或“某类报表用 openpyxl 设置列宽避免 ###”）。
   - 存入 SQLite 经验表（与用户个人隐私记忆分开，脱敏存储），下次遇到相似任务自动检索 Top-2 注入上下文，**越用越稳、越用越像老手！**

---

## 五、分阶段落地路线图（先拿最大收益，每阶段独立可测）

为了控制风险并让每一步改进都能在真实压测中立竿见影，拆分为 **4 个高内聚阶段（P7–P10）**：

| 阶段 | 代号 | 核心改动 | 预期提升（量化） | 预计工作量 |
|---|---|---|---|---|
| **阶段 1（P7）** | **快慢脑 + 计划板 + 超级 CodeAct** | ① `planner.py` 三档自适应 Thinking 路由 + `tool_search` 取代死正则；② `runner.py` 新增 `PlanBoard`、只读工具并行执行、无损外存取代 28K 暴力截断；③ `python_runtime.py` 统一路径映射 + 内嵌只读 MCP/工具调用 SDK（Programmatic Tool Calling） | 开放式复杂/陌生多步任务成功率 **+25%~35%**；多源调研耗时 **-40%~60%** | 2~3 天 |
| **阶段 2（P8）** | **下一代混合浏览器内核** | ① `browser_handoff.py` 接入 CDP AXTree + Shadow DOM 穿透 + Set-of-Mark 红框编号图；② 补齐 6 个原子动作（按键/下拉/上传文件/智能等待/多标签页/JS+XHR 抽取）；③ 修复 `browser_use_bridge.py` 2 步强断、视觉模型错配和新标签页误拦 | 陌生复杂动态网站操作成功率 **从 ~55% 提到 ~90%+** | 2~3 天 |
| **阶段 3（P9）** | **五级升级阶梯 + Reflexion 破局 + 三道验收网关** | ① 重构 `LoopBreaker` 为 6 类故障自愈 + 进展评估 + 慢脑破局会诊；② `done` 前强制接入确定性文件质检（Excel 公式/图表白图/PDF 页数）+ 图表视觉自检打回重画 | 交付物“有文件但内容烂/公式错/图表乱码”问题 **趋近于 0**；卡死率 **-70%+** | 2 天 |
| **阶段 4（P10）** | **自动经验沉淀 + 50 题陌生难题大考** | ① 上线 Episodic Playbook 异步经验提炼与检索；② 搭建 50 题覆盖全场景的**真实模型盲测基准集**，跑 3 轮迭代把失败样本逐一清零 | 形成持续自进化闭环；真实盲测完成率稳定 **≥95%** | 1~2 天 |

---

## 六、终极验收标准：50 题「真实陌生难题」盲测体系（不刷熟题，专测泛化）

改造完成与否，**不以单元测试通过为准**，必须通过以下 6 大类共 50 个未提前写剧本的真实任务压测（使用真实百炼模型 + 真实外网 + 真实文件）：

1. **多源深度调研与复杂制表（10 题）**：多城市天气+高铁+酒店综合规划、多支 A/港/美股+汇率横向分析、学术论文综述表（arXiv + GitHub + 对比图）、多条件商品选型表。
2. **陌生复杂动态网站实操（10 题）**：含 Shadow DOM / iframe / 下拉框 / 翻页 / 新标签页跳转 / 表单上传本地文件 / 网页动态表格精准抓取。
3. **非标异构文件处理与跨格式创作（10 题）**：多 Sheet 脏数据 Excel 清洗建公式并校验、多 PDF 合并抽页+图表提取、Word+Excel 交叉核对找差异、从零生成高质量多图可视化报告与 PPT/HTML 看板。
4. **“无现成工具”全新跨界题（8 题）**：测 CodeAct 现场造工具能力（如解析陌生 JSON/XML/日志/SQLite 库、生成二维码/流程图/日历批量排班、音频/图片批量裁剪加水印）。
5. **人机协同与异常对抗（6 题）**：密码箱盲填 + 二次二维码验证、反爬 403 自动切路线、任务做到一半用户插话改需求、故意给不存在域名/损坏文件测试诚实度与容错。
6. **长链路持久与多轮接续（6 题）**：基于上一轮产物做局部修订不覆盖旧版、跨会话长期记忆调用、变化监控定时规则创建与防误报。

**核心硬指标**：
- **端到端一次交付合格率（含确定性+视觉质检）**：`≥ 95%`（此前基线在复杂陌生题上约 65%~75%）
- **无意义空转 / 死循环熔断率**：`< 3%`
- **交付物硬伤率（公式报错 / 图表乱码重叠 / 假完成 / 重复附件）**：`0%`
- **平均单任务耗时**：常规任务 `< 15s`，复杂多源深度交付 `< 45s`
