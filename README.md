# 课径 CoursePath

[![CI](https://github.com/hajimiaaa/chuanzhi/actions/workflows/ci.yml/badge.svg)](https://github.com/hajimiaaa/chuanzhi/actions/workflows/ci.yml)

> 🌐 **在线演示：<http://47.104.191.147/>** —— 打开即用，无需克隆、无需安装。
>
> 如无法访问（服务器到期 / 网络受限），请按下方[「10 分钟极速复现指南」](#10-分钟极速复现指南)在本地运行，
> **同样不需要任何 API Key**。
>
> ⚠️ 未备案，暂用 IP 访问，浏览器会提示"不安全"——这是 HTTP 而非 HTTPS，不影响功能。
> 在线演示只解决"看效果"；要验证代码与测试，请走本地复现路径。
>
> 部署方式与更新流程见 [`docs/部署.md`](docs/部署.md)。

> 把大学四年的培养方案，从一张看不懂的 PDF，变成一张能拖拽调整、实时算学分、自动查冲突的交互式路径图。

**参赛作品** — 第九届传智杯 · 全国高校 Vibe Coding 开发挑战赛 · B 组（个人赛）

> 🎬 **演示视频**（国赛版 6 分 51 秒 / 1080p，含 AI 协同过程复现）：<https://www.bilibili.com/video/BV1dxxk61ET8>

---

## 这是什么

选课真正的困难不是"选哪门课好"，而是**约束满足**。四类约束的当前状态**如实列出**，不把"待接入"写成"已支持"：

| 约束 | 状态 | 说明 |
|---|---|---|
| **学分结构** | ✅ 已实现 | 必修 / 专业选修 / 通识 / 实践，逐类核对最低学分 |
| **先修链** | ⚠️ 逻辑已实现，官方数据未标注 | 先修缺失、顺序颠倒、先修未通过、循环先修均有单测；但 53 份官方 2023 级培养方案的课程表**不含先修字段**（`prerequisites` 为空），真数据上暂只表现为"没有先修数据"，不是没有校验。样例方案带先修关系，可用于验证这条逻辑 |
| **时间冲突** | ⚠️ 逻辑已实现，数据未接入 | 重叠判定（含周次）有完整单测；但上课时段来自排课表而非培养方案，样例数据不含该字段，界面上会**显式提示"本次未检测"**，而不是假装没有冲突 |
| **个人多目标**（保研 / 早修完 / 大四实习） | ⏳ 未实现 | 不在当前 MVP 范围内，未在界面承诺 |

课径把已实现的部分做成一个可视化规划器：拖动课程到不同学期，**实时**看到学分进度变化、冲突红色高亮，以及（课程数据带先修关系时的）先修链断裂警告。

**特别针对的场景：转专业学生。** 这个场景的痛点不是"选课选得好不好"，而是**信息到不了手**：

> "转专业难吗，通识课分数真的要卡到 70 分吗，转专业除了学生守则上的要求，还有其他特殊要求吗"
> —— 某校园社区，浏览 822 次，5 条回复

调研发现（见 `docs/用户调研.md`），学生真正卡住的地方有两处，都在现有工具的覆盖之外：

- **转专业前 · 查不清规则** — 挂科要求、分数门槛、笔试面试、专业与校区限制，这些信息官网都有，但散落在文件里，学生只能靠学长学姐的口语经验拼图，答案还互相矛盾（同一个问题，我们收集到过三个不同回答）。
- **转专业后 · 算不清学分** — 已修课程如何折抵、要补修哪些课、什么时候排得开，**零工具、纯人工**：对着学校文件自己核算。

课径把这两件事都变成看得懂、能动手算的图：**官方文件 → 结构化数据 → 可交互的路径图**。

**这不是我们的推测——学校自己的文件就是这么要求的：**

> 学生应**充分了解所申请专业的相关情况**，根据自己的志趣和能力慎重选择，不可盲目跟从，以免转专业后造成学习不适应，影响学业。
> —— 枣庄学院《关于做好 2024 级普通全日制学生转专业的通知》

校方明确要求学生"充分了解专业"，却没有提供任何工具。而规则本身还是分散的：**1 份校级通知 + 21 个学院各自网站公示的方案 + 学分认定办法**……学生要拼出完整答案，得跨 4~5 份文件、21 个网站。（依赖图见 `docs/校方文件分析.md`）

> 边界说明：课径解决的是**信息问题**，不解决**学业能力问题**。转专业笔试考的是高中物理与高等数学，绩点门槛是硬指标——这些我们不承诺覆盖。

---

## 10 分钟极速复现指南

> 本节面向评审专家。**无需任何 API Key 即可完整运行核心功能。**

### 1. 环境要求

| 依赖 | 版本 | 说明 |
|---|---|---|
| Python | 3.11+ | 后端 |
| Node.js | **20.19+ / 22.12+** | 前端（Vite 8 的最低要求；开发机实测 Node 24.15） |
| Git | 任意 | |

> ⚠️ Windows 用户注意：若 `python` 命令报错，请改用 `py -3.11`。

### 2. 克隆仓库

```bash
git clone https://github.com/hajimiaaa/chuanzhi.git
cd chuanzhi
```

### 3. 后端

```bash
py -3.11 -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

pip install -r backend/requirements.txt
copy .env.example .env          # Windows(cmd)；Git Bash / macOS / Linux 用 cp
                                # 无需填写任何值，留空即可运行

# ① 数据自检 —— 纯标准库，不装依赖也能跑
py -3.11 tools/validate_programs_json.py
py -3.11 tools/validate_rules_json.py

# ② 约束引擎单测 —— 应全部通过
cd backend
pytest -q

# ③ 启动服务 —— ⚠️ 工作目录必须是 backend/，否则 app 包无法导入
uvicorn app.main:app --reload --port 8000
```

### 4. 前端

⚠️ **后端必须先在另一个终端跑起来**（上一步的 `uvicorn`）。前端直连 `http://127.0.0.1:8000`，不走代理。

```bash
# 另开一个终端，先回到仓库根目录（即上面 git clone 出来的 chuanzhi/）
cd frontend
npm install
npm run dev          # → http://localhost:5173
```

```bash
npm run typecheck    # 类型检查
npm test             # 前端单测（reducer / SSE 解帧 / 本地预判 / 规则登记表 / 成绩单 / 专业匹配）
npm run e2e          # 端到端冒烟（先起后端 :8000 与前端 :5173；首次需 npx playwright install chromium，
                     # Windows 上没装 Chromium 时会自动回退到系统 Edge）
npm run build        # 生产构建，可核实产物体积
```

> **以后每次启动（Windows）**：双击仓库根目录的 `启动课径.bat`，
> 它会打开后端与前端两个窗口并自动打开浏览器。
> 首次运行仍需先完成上面的 `pip install` 与 `npm install`。

> **dev server 锁死 5173（`strictPort`）。** 端口被占时 Vite 默认会静默升到 5174，
> 而后端 CORS 白名单只放行 5173 —— 结果是**页面能打开、每个请求都跨域失败**，
> 是最难排查的一种坏法。所以这里刻意让它直接报错退出。
> 排查：`netstat -ano | findstr :5173` → `taskkill /PID <pid> /F`

> **后端没起时页面不会白屏**，而是给出一条贯通顶部、附带可直接复制命令的提示。

### 5. 关于 AI 功能

应用**默认运行在 mock 模式**，使用内置样例数据，所有核心功能（学分校验、冲突检测、路径规划、可视化）**均无需联网即可完整演示**。

mock 不是一段无人调用的死代码——访问 `GET /api/health` 会直接看到 `"llm": {"provider": "mock"}`，
调用 `POST /api/llm/explain` 会返回一段由内置规则生成的中文解释，**无需任何 Key 即可现场验证这条链路**。

**流式**：`POST /api/llm/explain/stream` 以 SSE 逐块返回，mock 模式下同样是真流式 ——
`"".join(stream)` 与 `/api/llm/explain` 返回的 `text` **逐字节相同**（有单测锁住这条等式）。
不上浏览器也能验证：

```bash
curl -N -X POST http://127.0.0.1:8000/api/llm/explain/stream \
  -H "Content-Type: application/json" \
  -d '{"program_id":"computer-science-2024-sample","items":[{"course_code":"CS101","term":3}],"completed":[]}'
# -N 关缓冲，肉眼可见 meta → thinking → delta… 逐条到达
```

若需体验真实的大模型能力，在 `.env` 中填写 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` 后重启后端即可
（后端启动时会自动读取 `.env`，三个变量齐全才切换到真实模型，否则回退 mock 并打印提示）。

---

## 项目结构

```
课径/
├── backend/                 FastAPI 后端
│   ├── app/
│   │   ├── config.py        路径基准 + .env 读取（全项目唯一解析仓库路径的地方）
│   │   ├── models.py        领域模型（纯标准库 dataclass，无 I/O）
│   │   ├── store.py         数据访问层（全项目唯一文件 I/O）
│   │   ├── constraints.py   约束校验引擎（纯函数，无 I/O）
│   │   ├── planner.py       路径规划算法
│   │   ├── llm.py           大模型适配层（mock 优先，零第三方依赖）
│   │   ├── sse.py           SSE 帧格式与响应头（纯标准库）
│   │   ├── schemas.py       API 请求模型（Pydantic 只出现在这一层与 main.py）
│   │   └── main.py          FastAPI 入口
│   ├── tests/               约束引擎、接口、流式、规则与补修单测（201 项）
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/                React 前端
│   ├── e2e/smoke.mjs        Playwright 端到端冒烟（CI 里真实起前后端跑一遍）
│   ├── src/
│   │   ├── api/             类型契约 · HTTP 客户端 · SSE 读取（stream.ts 最易出错）
│   │   ├── state/           规划状态的纯 reducer + Context（可单测）
│   │   ├── hooks/           探活 · 加载 · 实时校验（防抖 + 竞态守卫 + 失败不清空）
│   │   ├── lib/             冲突登记表 · 配色令牌 · 学分派生 · 本地预判 · 专业目录匹配
│   │   └── components/      泳道板 · 课程卡 · 冲突面板 · 学分 meter · 图表 · 流式解读
│   └── vite.config.ts       dev server 锁死 5173（后端 CORS 只认它）
├── data/                    结构化数据
│   ├── majors-枣庄学院-2024级.json   21 个学院 / 108 个专业（由官方文件转换）
│   ├── rules/               转专业规则（结构化的准入条件，含"查不到"清单）
│   │   ├── 转专业管理办法-枣庄学院-2025.json   21 条 / 2 处缺口
│   │   └── 转专业通知-枣庄学院-2024级.json     17 条 / 5 处缺口
│   └── programs/            培养方案
│       ├── *-2023级.json                     ✅ 官方方案 53 份（四年制 51）
│       └── 样例-计算机科学与技术.json            ⚠️ 样例数据（41 门，演示用）
├── tools/
│   ├── export_prompts.py          开发过程留痕导出工具
│   ├── build_prompt_index.py      为留痕导出生成索引（去重 + 只留真需求）
│   ├── build_majors_json.py       官方专业目录 xlsx → JSON（可复现的数据管道）
│   ├── build_rules_json.py        转专业通知 txt → JSON（引用逐字回溯）
│   ├── build_transfer_rules_json.py  转专业管理办法 txt → JSON（同上，另一条独立管道）
│   ├── build_program_from_pdf.py  培养方案 PDF → JSON（⚠️ 唯一需要第三方库的脚本）
│   ├── validate_programs_json.py  培养方案自检（纯标准库，可零依赖运行）
│   ├── validate_rules_json.py     转专业规则自检（引用回溯 + 缺口反证，扫全目录）
│   └── build_tech_pdf.py          技术文档 md → PDF（pandoc + 无头 Edge）
├── docs/
│   ├── prompts/             Prompt 链路记录（开发过程留痕）
│   ├── 调研原始材料/         原始证据（访谈记录、二手资料、校方文件原件）
│   │                        ⚠️ 社区帖截图含第三方昵称，为保护隐私不入库（内容已逐字摘录）
│   ├── 用户调研.md           学生侧证据：社区原话、二手报道、痛点发现
│   ├── 校方文件分析.md        制度侧证据：官方规则还原、文件依赖图
│   ├── 社区数据采集方案.md     可复现的调研方法
│   ├── 备赛手册.md           赛事规则、评分表、关键日期、留痕流程
│   ├── 开发日志.md           每轮迭代的人工复盘
│   ├── 技术文档.md           意图控制策略、架构决策、可复现性论证
│   ├── 技术文档.pdf          提交用 PDF（21 页，由 tools/build_tech_pdf.py 生成）
│   └── 作品介绍.pdf          提交用 PDF（11 页，含作品图片）
├── .env.example
└── .gitignore
```

### 数据与依赖分层

| 层 | 文件 | 依赖 |
|---|---|---|
| 领域 / 数据 | `config.py` `models.py` `store.py` | **仅标准库** |
| 引擎 | `constraints.py` `planner.py` `llm.py` | **仅标准库**（LLM 走 `urllib`） |
| 边缘 | `schemas.py` `main.py` | fastapi / pydantic |

这样分层是为了：**约束引擎与数据校验完全不依赖 web 栈**，因此
`py -3.11 tools/validate_programs_json.py` 可以在不装 fastapi、不开 venv 的情况下跑通，
形成一条独立的复现链。

**唯一的例外是两个培养方案转换脚本**：表格的行列结构只能靠字符坐标还原，
因此需要 `pdfplumber`。这只影响**重新生成**那一步——产出的 JSON 仍由零依赖的
校验脚本检查，所以评审"读产物、跑校验"不需要装任何东西。要重跑生成：

```bash
pip install pdfplumber

# 批量：整份学院 PDF → 自动分专业（53 份方案就是这么来的）
py -3.11 tools/batch_build_programs.py \
    --dir docs/调研原始材料/校方文件 --out-dir data/programs

# 单个专业：手工指定教学计划表的页码范围（自动分不清时用这个）
py -3.11 tools/build_program_from_pdf.py \
    --pdf "docs/调研原始材料/校方文件/培养方案-2023-信息科学与工程学院.pdf" \
    --major "计算机科学与技术（云计算）" --pages 92-98 \
    --out "data/programs/计算机科学与技术（云计算）专业-2023级.json"
```

> 批量脚本的 `--dry-run` 会打印「专业 → 页码范围 → 门数 → 毕业学分」，
> 改规则后先看一眼这张表，比直接写文件安全。

---

## 技术栈

- **前端**：React + Vite + TypeScript，`@dnd-kit`（学期泳道拖拽）、ECharts（按需引入 + 懒加载）
- **后端**：FastAPI + **JSON 文件存储**（数据即文件，评审可直接打开核对，无需数据库即可零配置复现）
- **大模型**：可插拔适配层，零第三方依赖，无 Key 时自动降级为 mock；支持真 SSE 流式

> 关于前端主视图的选型：培养方案是「学期 × 课程」的**二维表**，不是需要自由布点的有向图编辑场景，
> 先修关系用冲突提示表达已经足够，因此没有引入 React Flow（那会多一份重依赖）。
> ECharts 只用于「每学期负荷」一张堆叠柱，且按需引入后仍是 **179 kB (gzip)**，所以单独懒加载，
> 不阻塞首屏（首屏 JS 约 98 kB gzip）。

> 关于持久化：当前数据以 JSON 文件形式存放于 `data/`，每个文件都配有可复现的生成/校验脚本。
> SQLite 顺延至「需要保存用户自己编辑的规划」时引入——在那之前引入只是多一层目前用不上的复杂度。

---

## 持续集成

每次 push 自动跑（`.github/workflows/ci.yml`）：

| 步骤 | 内容 |
|---|---|
| 零依赖数据校验 | 三个脚本：培养方案、转专业规则、文档数字一致性 |
| 后端 | 201 项单测 |
| 前端 | typecheck + 107 项单测（含"51 份官方方案都能被点到"的真实数据防回归） |
| 端到端冒烟 | Playwright：真实起前后端，走一遍首次选专业 → 计算机（云计算）→ 拖错课 → 补修粘贴 → 规则切换与带引用问答 |

**零依赖那一步刻意排在 `pip install` 之前**——它同时证明了
「评委不装 fastapi、不开 venv 也能跑通这条复现链」这句话不是修辞。

文档数字一致性检查是后补的：这个项目两次在定稿里留过过期数字
（技术文档曾写「67 passed」而实际 82；改 165 时漏掉一处 159）。
机器一眼能查的事，不该靠人每次重扫。

## 开发过程留痕

本作品的完整 AI 协作开发过程记录在 `docs/prompts/` 目录下，由 `tools/export_prompts.py` 从开发会话中自动导出，包含每次迭代的完整 Prompt 链。

每条 Git 提交对应一次与 AI 的核心对话或一个功能模块的落地。

**先看 [`docs/prompts/索引.md`](docs/prompts/索引.md)。** 那里回答两个问题：

- 26 份导出不是 26 次独立对话——**每次导出都是累积快照**，后一份完整包含前一份。
  索引会告诉你每份**新增**了多少轮（已扣除重复），所以你不必翻 20 万行。
- 每份文件里哪些发言**是真正的需求**。索引只列 ≥15 字的，"改一下把"这类操作指令不占位置。

索引由 `tools/build_prompt_index.py` 生成，CI 会检查它是否过期——
**过期的索引比没有索引更糟**，它会把「去哪找什么」指向错的地方。

---

## 开源许可

MIT
