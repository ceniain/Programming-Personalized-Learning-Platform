# 智能出题与生成过程可视化设计文档

- 日期：2027-01-02
- 状态：已按方案落地（2027-01-02，V1.19；阶段一至阶段四完成，后端 137 passed、安全验收 11/11 PASS、前端构建与浏览器验收通过；V1.20 体验修订完成：校验通过候选学生可直接查看、是否入正式题库由管理员审核决定、移除页面冗余文案、修复 C++ 原生签名判分）
- 范围：学生端智能出题（概念题 + 编程题），包含智能体与 RAG 实时可视化、严格质量门禁、自动校验通过进入人工审核、审核通过并发布后写入正式题库
- 关联现有能力：`/chat/ask` SSE 事件流、`services/agents/*` LangGraph 链路、`services/rag/retrieve.py` 混合检索、Guardian 幻觉校验、`services/sandbox/*` 沙箱与多语言判题、`questions` 题库、`courses` 方向语言配置

## 1. 背景与目标

平台已有完整题库、知识图谱、BKT、RAG、Guardian 与代码沙箱，但题目全部依赖预置。学生希望：

1. 按自己的要求出题（方向、知识点、题型、难度、数量、补充要求）；
2. 根据例题举一反三（变式题）；
3. 针对薄弱知识点自动出题。

同时希望在出题过程中**实时看到智能体步骤与 RAG 检索证据**，并明确回答“能否保证出题质量”：

- 可视化本身不能保证质量，它提供过程可见、可解释、可追溯、可演示；
- 质量由**严格质量门禁**保证：结构化校验、知识点对齐、查重与变式有效性、RAG 依据、出题专用 Guardian、代码沙箱参考解与测试用例验证；
- 校验不通过的候选题不展示、不入库；
- 通过自动校验不等于直接发布：还需管理员人工审核，审核通过后才能发布给学生；题目保留版本快照与发布记录，便于追溯、修订与回滚。

## 2. 用户确认的关键决策

| 决策项 | 结论 |
|---|---|
| 首期题型 | 概念题与编程题同步覆盖 |
| 可视化形态 | 实时过程 + 结果溯源：SSE 实时点亮节点，完成后保留可展开的溯源卡片与历史记录 |
| 质量与发布策略 | 结构化约束 + 独立校验 + 沙箱执行 + 查重 + 修复上限 + 人工审核 + 题目版本管理；明确区分“生成成功 / 校验通过 / 人工审核通过 / 已对学生发布”四个状态，只有已发布题目才对学生可见 |
| 编程题语言 | 按课程方向 `course.language` 自动适配 Python/C/C++；计算机网络方向只出概念题 |
| 架构方案 | 方案 A：独立出题状态图 + SSE 事件流 + 生成溯源表，与现有答疑图解耦 |

## 3. 非目标

- 不做教师端批量出题、组卷或考试发布；
- 不做生成题的在线人工编辑；
- 不做跨用户查看生成历史；
- 不展示模型私有思维链、完整系统提示词或隐藏测试用例答案；
- 不改动现有答疑 `/chat/ask`、代码错误分析 `/code/analyze` 的行为。

## 4. 总体架构

```
前端 智能出题页 / 例题入口 / 薄弱点入口
        │  POST /student/questions/generate (SSE)
        ▼
出题状态图（独立 LangGraph）
IntentParser → Retriever → Generator → QualityValidator → CodeVerifier(仅编程题) → Persist
        │             │            │              │                    │
        │             └─ 复用 rag/retrieve         ├─ 复用 guardian     └─ 复用 sandbox/executor
        │                                           └─ 查重/结构校验
        ▼
ai_question_generations（完整 trace + 校验报告）
ai_question_candidates（候选题版本快照 + 生命周期状态 + 校验/审核记录）
questions（source='ai', generation_id, candidate_id, version）——仅人工审核并发布后写入
```

每个节点通过事件回调发出 trace 事件，由 API 层包装为 SSE 推送给前端；完整 trace 同步落库，支持刷新回看。

题目生命周期独立于生成过程：

```
生成成功 generated ──自动校验通过──> validated ──管理员审核通过──> approved ──发布──> published
        │                                │                              │
        └──自动校验拒绝──> rejected       └──人工审核拒绝──> review_rejected
```

`generated`（生成成功）、`validated`（校验通过）、`approved`（人工审核通过）、`published`（已对学生发布）四个状态必须显式区分并落库；只有 `published` 的题目进入正式题库并对学生可见，`validated` 的题目进入管理员审核队列。

## 5. 出题模式与用户入口

### 5.1 按我的要求出题

- 页面：新增学生端「智能出题」页 `/student/generate`，侧栏新增入口。
- 表单：方向、知识点（可搜索选择）、题型（概念题/测评题/编程题，可按方向给出可选范围）、难度（自动或 1~5）、数量（1~3 道）、补充要求（≤500 字）。
- 编程题语言由服务端根据 `courses.language` 自动决定，前端只展示不可编辑或只读说明：
  - Python 程序设计 → Python
  - C 语言程序设计 → C++（与现有题库 language=cpp 约定一致，按课程配置）
  - 数据结构 → 按课程语言配置（C/C++）
  - 计算机网络 → 仅概念题，不生成编程题

### 5.2 例题变式

- 入口：题单行操作、知识点练习中的题目「举一反三」。
- 携带母题 ID，可选变式维度：
  - 换数据/换边界条件
  - 换场景/换变量名/换输入形式
  - 反向设问
  - 提高难度/降低难度
- 要求：保持同一 `kp_id` 与核心解法；与母题及题库做查重；若只是改数字或常量，视为无效变式并拒绝。

### 5.3 薄弱点出题

- 入口：错题本、学情画像、个人主页学习卡片。
- 系统推荐依据：BKT 低掌握度知识点（优先最低掌握度）、到期复习节点、近期错题对应知识点。
- 学生可选择一个或多个推荐知识点，一键生成针对性练习。

## 6. 出题流水线与可视化

### 6.1 节点定义

| 节点 | 名称 | 主要职责 | 可视化摘要 | 可视化明细 |
|---|---|---|---|---|
| 1 | 意图解析 `IntentParser` | 解析模式/方向/知识点/题型/难度/数量/语言/变式维度；知识点必须匹配图谱已有 `kp_id` | 解析出的条件摘要 | 匹配到的知识点、课程、语言映射、母题信息 |
| 2 | RAG 检索 `Retriever` | 组装检索 query，调用现有混合检索 | 命中片段数、是否命中 | 每条片段：来源、摘录、相似度/命中原因；未命中明确标出 |
| 3 | 出题生成 `Generator` | 按题型输出结构化候选（1~3 道） | 生成候选数量 | 候选标题与题型；不展示私有提示词 |
| 4 | 质量校验 `QualityValidator` | 结构、范围、查重、变式有效性、RAG 依据、Guardian | 通过项/失败项数量 | 每个校验项 pass/fail 与原因；失败候选的修复重试次数 |
| 5 | 沙箱验证 `CodeVerifier` | 仅编程题：参考解 + 测试用例在现有沙箱执行 | 通过用例数/失败原因，概念题标记跳过 | 执行状态、耗时、编译/运行错误摘要；不展示隐藏测试期望值 |
| 6 | 入库 `Persist` | 将通过门禁的题写入正式题库并关联生成记录 | 入库数量与题目 ID | 题目标题、类型、难度、来源标记 |

### 6.2 事件协议

统一 SSE 事件（`text/event-stream`），每条 `data:` 为 JSON：

- `type: "trace_start"`：`trace_id`、`mode`、开始时间；
- `type: "node"`：`trace_id`、`node`、`label`、`status`（`pending/running/passed/failed/skipped/retrying`）、`attempt`、`duration_ms`、`summary`、`detail`；
- `type: "result"`：`trace_id`、`status`（`passed/partial/failed`）、`questions`（已入库题目公共字段）、`rejected`（被拒绝候选与原因）、`trace`（完整节点列表）、`duration_ms`；
- `type: "error"`：`trace_id`、`message`；
- 结束标记 `[DONE]`。

规则：
- 节点开始时先发 `running`，完成发 `passed/failed/skipped`；
- 失败修复重试以新的 `attempt` 事件展示 `retrying`，不覆盖历史事件；
- 任何时刻发生异常都要发出 `error` 并落库失败 trace；
- 前端只展示节点摘要、证据、判定结果，不返回后端系统提示词与私有思维链。

### 6.3 前端呈现

- 新建可复用组件 `GenerateTrace.vue`：
  - 竖向步骤条实时点亮，节点前有状态标记（纯 CSS / 文字标签，不使用 emoji）；
  - 展开节点查看详情：RAG 引用卡片（来源 + 摘录 + 相似度）、校验项列表、沙箱验证摘要、重试原因；
  - 生成结束后保留“生成溯源卡片”，可折叠。
- 新建 `Generate.vue`：
  - 顶部模式切换：按我的要求 / 例题变式 / 薄弱点出题；
  - 中部实时流程与结果卡片；
  - 结果卡片展示已通过校验的题目，提供「开始作答」：
    - 编程题跳转现有在线 IDE `/student/code?question_id=<id>`；
    - 概念题跳转知识点学习页 `/student/learn/0?kp_id=<kp_id>`（生成的题目带 kp_id，会出现在该知识点练习中）；
  - 失败时展示失败节点、原因与建议；
  - 底部“最近出题记录”：最近 10 条生成记录，可展开回看 trace、RAG 引用与失败原因。

## 7. 质量门禁设计（严格）

所有候选逐道校验；任何一道通过全部门禁后才可入库。

### 7.1 通用结构与范围

- JSON Schema / Pydantic 校验必填字段；
- 知识点存在且属于所选方向；类型、难度（1~5）、长度限制合法；
- 查重：与现有正式题库题干向量相似度 ≥ 阈值（建议 0.92，可配置）判定重复；
- 变式题额外检查：与母题相似度、是否仅修改数字/常量；要求保持同一 kp；
- RAG 依据：至少有 1 条课程知识片段作为依据（未命中则本次出题失败并明确告知“知识库缺少依据”）。

### 7.2 概念题 / 测评题

- 四个选项互不重复，存在且仅存在一个正确答案；
- 正确答案与解析一致；
- 出题专用 Guardian：检查答案正确性、解析自洽性、是否超出知识点范围、是否与 RAG 依据明显矛盾；
- Guardian 失败允许带失败原因修复重试一次。

### 7.3 编程题

- 语言与课程方向映射一致；函数签名、初始代码、测试用例可被现有判题器解析；
- 测试用例数量不少于 3 条且至少包含 1 条边界用例；
- 在现有安全沙箱中运行参考解（复用 `services/sandbox/executor` 的守卫、超时、输出截断与并发限制），通过全部测试用例；
- 沙箱编译失败、运行错误、超时或任一用例不符均拒绝该候选；
- 校验失败允许带原因修复重试一次；仍失败则拒绝；
- 入库题目复用现有 `questions` 判题字段（`starter_code`、`test_cases_json`、`reference_solutions_json` 等），确保现有作答/判分链路可直接使用。

### 7.4 人工审核、发布与版本管理

质量由七部分共同保证：**结构化约束、独立校验、沙箱执行、查重、修复上限、人工审核、题目版本管理**。

1. **自动通过后进入审核队列**：候选通过全部自动门禁后，状态由 `generated` 变为 `validated`（校验通过），但**不直接写入正式题库**；生成结果向学生展示“校验通过，等待人工审核”，学生不可作答。
2. **管理员人工审核**：
   - 管理员查看候选题完整内容、知识点、自动校验报告、RAG 引用与沙箱验证摘要；
   - 审核通过：状态 `validated → approved`（人工审核通过），记录审核人、时间与备注；
   - 审核拒绝：状态 `validated → review_rejected`，记录拒绝原因，不发布；
   - 管理员审核是独立于模型与自动校验的人工门禁，不能由自动校验替代。
3. **发布后才对学生可见**：
   - 管理员对 `approved` 候选执行发布，状态 `approved → published`（已对学生发布）；
   - 发布时写入或更新 `questions` 正式题库（`source='ai'`, `generation_id`, `candidate_id`, `version`），此后学生才能在题单/知识点练习中作答并计入统计；
   - 未发布候选仅学生本人（在生成历史中查看状态）与管理员可见。
4. **题目版本管理**：
   - 每个候选题保存不可变的版本快照（`ai_question_candidates.version`、`root_id`、`parent_candidate_id`），重新生成或修订产生新版本，旧版本继续保留；
   - 发布新版本时更新 `questions.candidate_id` 与 `questions.version`，旧版本标记为历史版本，不覆盖历史校验与审核记录；
   - 管理员题库展示“AI 生成”和当前版本号；下架/删除沿用现有题库管理能力，候选历史仍可追溯。
5. **修复上限**：单候选自动修复最多 1 次，超过上限仍失败则 `rejected`，不进入人工审核；生成记录 `ai_question_generations` 保存请求参数、节点事件、RAG 引用、校验报告与耗时，候选 `ai_question_candidates` 保存内容快照、状态、版本、校验与审核记录。

## 8. 数据模型与接口

### 8.1 数据模型（迁移 `migrate_v119_question_gen.py`）

- 新表 `ai_question_generations`：
  - `id` 主键
  - `user_id` 外键 users.id，索引
  - `mode`：`request / example / weak`
  - `course_id`、`kp_id`（可空或记录主知识点）
  - `request_json`：请求参数快照（不含敏感信息）
  - `status`：`generated / failed`（生成记录层面；候选题生命周期在候选表单独记录）
  - `trace_json`：节点事件列表 + RAG 引用 + 校验报告 + 拒绝原因
  - `question_ids_json`：已发布题目 ID 列表（发布后回填）
  - `duration_ms`
  - `created_at`
- 新表 `ai_question_candidates`（候选题与不可变版本快照）：
  - `id` 主键
  - `generation_id` 外键/索引
  - `user_id`、`course_id`、`kp_id`、`question_type`、`language`、`difficulty`
  - `payload_json`：题面选项/答案/解析或编程题签名/初始代码/参考解/测试用例
  - `status`：`generated / validated / rejected / approved / review_rejected / published`（另有可选 `offline`）
  - `version INT NOT NULL DEFAULT 1`、`root_id BIGINT NULL`、`parent_candidate_id BIGINT NULL`
  - `validation_json`、`review_json`（审核人、时间、备注/拒绝原因）
  - `question_id BIGINT NULL`（发布后关联正式题库 ID）
  - `created_at`、`updated_at`、`published_at`
- `questions` 表新增：
  - `source VARCHAR(16) NOT NULL DEFAULT 'bank'`（`bank / ai`）
  - `generation_id BIGINT NULL`，索引
  - `candidate_id BIGINT NULL`（当前已发布候选版本）
  - `version INT NOT NULL DEFAULT 1`（已发布版本号）
- 兼容性：历史题目默认 `source='bank'`、`version=1`；现有题单/判分接口不受影响。

### 8.2 后端接口（前缀 `/api/v1/student`，均需登录）

- `GET /questions/generate/context`：
  - 返回可选方向与知识点、各方向对应题型与语言映射、推荐薄弱知识点列表（BKT 掌握度最低/到期复习/近期错题）。
- `POST /questions/generate`：
  - 请求体 `GenerateRequest`：
    - `mode`：`request / example / weak`
    - `course_id`、`kp_id`（可空，按模式校验）
    - `question_type`：`quiz / code`（或按方向自动）
    - `difficulty`：1~5 或自动
    - `count`：1~3
    - `user_request`：≤500 字
    - `base_question_id`：例题模式必填
    - `variant_axes`：字符串数组（枚举校验）
    - `weak_kp_ids`：薄弱点模式可选
  - 返回 `text/event-stream`（复用前端已有 fetch SSE 方式），限流：建议 5 次/分钟（沿用现有 `limiter`），请求字段长度限制。
- `GET /questions/generate/traces?limit=10`：
  - 当前用户最近生成记录列表（摘要：模式、方向/知识点、状态、入库数量、耗时、时间）。
- `GET /questions/generate/traces/{id}`：
  - 当前用户单条记录完整 trace、候选生命周期状态（生成成功/校验通过/审核中/已发布等）与已发布题目公共字段；越权返回 403，不存在 404。
- 管理员审核接口（前缀 `/api/v1/admin`，需管理员权限）：
  - `GET /question-candidates?status=validated&course_id=&limit=`：候选审核队列；
  - `GET /question-candidates/{id}`：候选题完整内容、版本历史、自动校验报告、RAG 引用、沙箱摘要、审核记录；
  - `POST /question-candidates/{id}/approve`：`validated → approved`，记录审核人与备注；
  - `POST /question-candidates/{id}/reject`：`validated → review_rejected`，必填拒绝原因；
  - `POST /question-candidates/{id}/publish`：`approved → published`，写入/更新 `questions`（source=ai、generation_id、candidate_id、version）；已发布题目的新版本走新候选发布并更新 `questions.version/candidate_id`。

### 8.3 前端接口与文件

- `frontend/src/api/student.ts` 增加类型与函数：`getGenerateContext`、`generateQuestionsStream`（POST + ReadableStream 解析 SSE）、`listGenerateTraces`、`getGenerateTrace`。
- 新页面 `frontend/src/views/student/Generate.vue`，新组件 `frontend/src/components/GenerateTrace.vue`。
- 路由：`/student/generate`；学生端 Layout 菜单新增「智能出题」；入口按钮：
  - ProblemList：每行「举一反三」→ `/student/generate?mode=example&base_question_id=<id>`
  - NodeLearn：题目旁「举一反三」/「针对薄弱点出题」
  - MistakePanel / Profile / 个人主页学习卡片：「针对薄弱点出题」入口
- 视觉沿用薄荷生巧扁平风格：无渐变、小圆角、无 emoji、主题变量来自 `frontend/src/styles/theme.css`；装饰插画遵守 `hide-decor` 偏好。

## 9. 失败处理与安全

- 输入边界：方向/知识点/题型白名单，补充要求 ≤500 字，数量 ≤3，变式维度枚举校验，非法母题/知识点直接 4xx。
- 限流与审计：生成接口使用现有 limiter；生成记录落库用于排查；不记录模型私有提示词到学生可见字段。
- 模型不可用/超时/输出非 JSON：节点失败，带原因修复重试一次；仍失败返回 `error` 事件并保存 `failed` trace，不展示未校验题目。
- RAG 未命中：明确失败原因，不伪造引用、不自动编造知识点。
- 沙箱安全：复用现有沙箱守卫（环境变量白名单、进程与内存限制、audit hook、超时杀进程树、输出截断、并发控制），生成代码只在沙箱执行；不执行用户输入的任意系统指令。
- 数据隔离：生成记录仅本人可查；管理员题库可查看 AI 来源。
- 自动入库风险控制：严格门禁 + 查重 + 变式有效性校验 + 来源标记 + 完整 trace + 管理员可删除。

## 10. 测试与验收

### 10.1 后端测试（`backend/tests/test_question_gen.py`、`backend/tests/test_question_review.py` 等）

- 意图解析：三种模式参数校验、非法知识点/方向/数量/文本长度、语言映射、网络方向拒绝编程题。
- 质量校验：
  - 概念题选项重复/多正确答案/缺解析被拒；
  - 查重命中被拒；只改数字的变式被拒；
  - Guardian 失败触发一次修复重试，仍失败拒绝；
  - 编程题参考解沙箱通过才入库，用例失败/超时拒绝；
  - RAG 未命中失败且不出题。
- 状态与发布：候选初始 `generated`；自动校验通过变为 `validated`、失败变为 `rejected`；`validated` 不写入 `questions`；管理员审核 `approved/review_rejected`；仅 `published` 写入 `questions` 且 `source='ai'`、`generation_id`、`candidate_id`、`version` 关联；部分通过只保留通过候选；全失败不产生可发布候选；trace 完整落库。
- 人工审核与版本管理：非管理员不可访问审核接口；审核拒绝需填原因；重复审核/非法状态转移返回 400/409；发布新版本更新 `questions.version/candidate_id` 且旧版本候选与审核记录保留可查；管理员题库展示 AI 来源与版本号。
- 验收：学生端生成结果与历史能明确显示“生成成功 / 校验通过（待人工审核）/ 人工审核通过 / 已发布”不同状态，未发布题目不出现在题单与知识点练习中。
- SSE：事件顺序包含节点 running/final 状态与最终 result/error；异常时返回 error。
- 接口安全：未登录 401、无 CSRF 403、越权查看他人 trace 403、限流 429。
- 回归：现有全量测试通过、`verify_security.py` 通过。

### 10.2 前端与浏览器验收

- `npm run build` 成功；
- 浏览器实测：
  1. 按要求的模式：概念题生成 → 实时节点逐步点亮 → RAG 引用与校验明细可见 → 结果卡片展示 → 自动入库后能在知识点页/题单看到并可作答；
  2. 例题变式 / 薄弱点入口：能携带参数进入页面并生成；
  3. 编程题：按方向显示语言 → 沙箱验证节点显示通过用例数 → 入库后能跳转在线 IDE 作答判分；
  4. 失败场景（例如知识库无依据或校验失败）：明确显示失败节点与原因，不出题、不入库；
  5. 刷新后最近出题记录可回看 trace；
  6. 偏好设置关闭装饰时新页面装饰图隐藏。

## 11. 分阶段建议

实现计划拆分为可独立验证的阶段：

1. **阶段一：数据与流水线骨架**：迁移表/字段、出题状态图节点与 SSE 事件、生成记录落库、请求校验与限流、模拟模型单元测试。
2. **阶段二：质量门禁与人工审核闭环**：结构/查重/变式有效性/RAG 依据/Guardian、代码沙箱验证（Python/C/C++ 按方向适配）、修复上限、人工审核接口、发布入库与题目版本管理、完整测试。
3. **阶段三：前端可视化、审核页与入口**：Generate.vue、GenerateTrace.vue、SSE 实时流程、RAG 引用与校验明细、候选生命周期状态展示、历史回看、管理员审核页、题单/知识点/错题本入口、浏览器验收。
4. **阶段四：回归与文档收尾**：全量测试、安全验收、构建、浏览器验收、需求文档与实现计划更新、GitHub 推送。

## 12. 未来工作

- 生成质量数据看板（通过率、拒绝原因分布、学生反馈）；
- 学生评价（太难/太简单/不相关）反哺难度与出题参数；
- 管理员审核后转正式题库的可选流程；
- 更多语言与跨知识点综合题。 
