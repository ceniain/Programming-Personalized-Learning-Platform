# 智能出题与生成过程可视化设计文档

- 日期：2027-01-02
- 状态：设计已经与用户逐项确认，待编写实现计划与分阶段开发
- 范围：学生端智能出题（概念题 + 编程题），包含智能体与 RAG 实时可视化、严格质量门禁、通过后自动入正式题库
- 关联现有能力：`/chat/ask` SSE 事件流、`services/agents/*` LangGraph 链路、`services/rag/retrieve.py` 混合检索、Guardian 幻觉校验、`services/sandbox/*` 沙箱与多语言判题、`questions` 题库、`courses` 方向语言配置

## 1. 背景与目标

平台已有完整题库、知识图谱、BKT、RAG、Guardian 与代码沙箱，但题目全部依赖预置。学生希望：

1. 按自己的要求出题（方向、知识点、题型、难度、数量、补充要求）；
2. 根据例题举一反三（变式题）；
3. 针对薄弱知识点自动出题。

同时希望在出题过程中**实时看到智能体步骤与 RAG 检索证据**，并明确回答“能否保证出题质量”：

- 可视化本身不能保证质量，它提供过程可见、可解释、可追溯、可演示；
- 质量由**严格质量门禁**保证：结构化校验、知识点对齐、查重与变式有效性、RAG 依据、出题专用 Guardian、代码沙箱参考解与测试用例验证；
- 校验不通过的候选题不展示、不入库。

## 2. 用户确认的关键决策

| 决策项 | 结论 |
|---|---|
| 首期题型 | 概念题与编程题同步覆盖 |
| 可视化形态 | 实时过程 + 结果溯源：SSE 实时点亮节点，完成后保留可展开的溯源卡片与历史记录 |
| 质量与入库策略 | 严格门禁 + 通过后自动写入正式题库（标记 AI 来源，可追溯、可下架） |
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
questions（source='ai', generation_id）——通过门禁后自动入库
```

每个节点通过事件回调发出 trace 事件，由 API 层包装为 SSE 推送给前端；完整 trace 同步落库，支持刷新回看。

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

### 7.4 自动入库策略

- 通过的题目写入 `questions`：
  - `source='ai'`，`generation_id` 关联生成记录；
  - 正常出现在题单/知识点练习中，可被作答并计入统计；
  - 管理员题库展示“AI 生成”来源标识，可按现有管理能力删除/下架；
- `ai_question_generations` 保存请求参数、每个节点摘要与明细、校验报告、拒绝原因、入库题目 ID、耗时；
- 部分候选通过时只入库通过项并标记 `partial`；全部候选未通过时 `failed`，不入库；
- 生成记录与题目关联，便于追溯与回滚。

## 8. 数据模型与接口

### 8.1 数据模型（迁移 `migrate_v119_question_gen.py`）

- 新表 `ai_question_generations`：
  - `id` 主键
  - `user_id` 外键 users.id，索引
  - `mode`：`request / example / weak`
  - `course_id`、`kp_id`（可空或记录主知识点）
  - `request_json`：请求参数快照（不含敏感信息）
  - `status`：`passed / partial / failed`
  - `trace_json`：节点事件列表 + RAG 引用 + 校验报告 + 拒绝原因
  - `question_ids_json`：入库题目 ID 列表
  - `duration_ms`
  - `created_at`
- `questions` 表新增：
  - `source VARCHAR(16) NOT NULL DEFAULT 'bank'`（`bank / ai`）
  - `generation_id BIGINT NULL`，索引
- 兼容性：历史题目默认 `source='bank'`；现有题单/判分接口不受影响。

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
  - 当前用户单条记录完整 trace 与入库题目公共字段；越权返回 403，不存在 404。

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

### 10.1 后端测试（`backend/tests/test_question_gen.py` 等）

- 意图解析：三种模式参数校验、非法知识点/方向/数量/文本长度、语言映射、网络方向拒绝编程题。
- 质量校验：
  - 概念题选项重复/多正确答案/缺解析被拒；
  - 查重命中被拒；只改数字的变式被拒；
  - Guardian 失败触发一次修复重试，仍失败拒绝；
  - 编程题参考解沙箱通过才入库，用例失败/超时拒绝；
  - RAG 未命中失败且不出题。
- 自动入库：通过题写入 `questions` 且 `source='ai'`、`generation_id` 关联；部分通过只入通过项；全失败不入库；trace 完整落库。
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
2. **阶段二：质量门禁与自动入库**：结构/查重/变式有效性/RAG 依据/Guardian、代码沙箱验证（Python/C/C++ 按方向适配）、自动入库与题目字段兼容、完整测试。
3. **阶段三：前端可视化与入口**：Generate.vue、GenerateTrace.vue、SSE 实时流程、RAG 引用与校验明细、历史回看、题单/知识点/错题本入口、浏览器验收。
4. **阶段四：回归与文档收尾**：全量测试、安全验收、构建、浏览器验收、需求文档与实现计划更新、GitHub 推送。

## 12. 未来工作

- 生成质量数据看板（通过率、拒绝原因分布、学生反馈）；
- 学生评价（太难/太简单/不相关）反哺难度与出题参数；
- 管理员审核后转正式题库的可选流程；
- 更多语言与跨知识点综合题。 
