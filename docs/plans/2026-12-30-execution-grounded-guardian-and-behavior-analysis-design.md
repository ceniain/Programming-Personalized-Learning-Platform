# 执行锚定 Guardian 与轻量过程性学习行为分析设计

- 日期：2026-12-30
- 版本：V1.13
- 状态：设计已确认，待实施

## 1. 背景与目标

本设计对应两项增强：

1. **执行锚定的幻觉防控（Execution-Grounded Guardian）**：在 Guardian 原有“回答与课程知识片段一致性”校验之外，把回答中的代码块送入现有沙箱做编译/运行验证，用客观执行结果作为判据。
2. **轻量过程性学习行为分析**：基于 `code_runs` 记录运行次数、报错类型序列、代码改动跨度、运行间隔等过程数据，用可解释规则识别卡壳类型，并反哺 Coach 讲解策略与学情展示。

约束：本科毕设场景优先控制耗时与复杂度，不引入依赖大量真实数据拟合的模型。

## 2. 功能一：执行锚定的 Guardian

### 2.1 生效入口与策略

| 入口 | 验证时机 | 失败策略 |
| --- | --- | --- |
| `/api/v1/code/analyze`（AI 编程助手错误分析） | **同步**验证 Coach 回答中的代码块 | **严格**：验证失败时把沙箱错误反馈给 Coach，允许重生成 1 次；仍失败则标注未通过并正常返回 |
| `/api/v1/chat/ask`（AI 答疑 SSE） | **先输出回答，后异步补验** | **宽松**：不阻塞、不重生成，只补充验证结果标签 |

### 2.2 代码验证服务

新增 `backend/app/services/agents/code_verify.py`：

- `extract_code_blocks(text, default_language=None)`：提取 Markdown 围栏代码块（```python / ```c / ```cpp 等），最多处理前 2 个代码块。
- `verify_block(language, code, stdin=None)`：
  - Python：先 `compile()` 语法检查，再通过现有 `executor.run_code` 自由运行（带超时）。
  - C/C++：有 `main` 时编译并运行；无 `main` 的片段只做语法编译检查（`-fsyntax-only`），标注“语法检查通过（片段未运行）”。
  - 含 `input()` 但未提供 stdin 导致 EOF 的，标记“未验证（缺少输入）”，不判失败。
  - 返回 `{language, status, message, duration}`，`status` 取值：`passed` / `failed` / `syntax_ok` / `skipped` / `timeout` / `busy`。
- `verify_answer(text, language_hint, strict)`：返回标注后的文本、`code_checks` 列表和是否存在真实失败。

### 2.3 超时、缓存、并发限制与失败降级

所有验证入口共用以下保护：

- **超时**：单个代码块验证超时 3 秒；同步错误分析总验证预算 5 秒；异步答疑任务总预算 6 秒。
- **缓存**：按 `sha256(language + code + stdin)` 缓存验证结果，TTL 600 秒，最多 128 条；命中缓存直接返回。
- **并发限制**：全局最多 2 个沙箱验证并发（线程池 + 信号量）；获取信号量等待超过 1.5 秒直接返回 `busy`。
- **失败降级**：验证服务异常、超时或繁忙时返回 `skipped/timeout/busy`，不阻断主回答；严格模式只有明确的语法/编译/运行失败才触发重生成，基础设施失败不触发。

### 2.4 数据流

1. `/code/analyze`：Router → Coach 生成草稿 → Guardian 一致性校验 → 同步代码验证（严格）。
   - 验证失败 → 将沙箱错误写入 `guard_reason`，Coach 带原因重生成 1 次 → 再验证。
   - 返回新增 `code_checks` 与 `behavior`；反馈文本内代码块后追加验证标注。
2. `/chat/ask`：Router → Tutor/Coach → Guardian 一致性校验 → 立即返回回答与 `meta`。
   - `meta` 新增 `qa_log_id`、`verify_pending`；仅当回答中检测到代码块时 `verify_pending=true`。
   - SSE 结束后提交异步验证任务，更新 `qa_logs.context_meta` 中的 `code_checks`。
   - 前端轮询 `GET /api/v1/chat/verify/{qa_log_id}`（约 800ms 间隔、最多 10 次），展示验证结果。

### 2.5 接口与前端

- `/code/analyze` 响应新增：`code_checks: [{language, status, message, duration}]`、`behavior`。
- `/chat/ask` SSE `meta` 新增：`qa_log_id`、`verify_pending`。
- 新增 `GET /api/v1/chat/verify/{qa_log_id}`：校验归属后返回 `{status: pending/done/skipped, code_checks}`。
- AI 编程助手面板显示「沙箱验证：通过 / 未通过 / 未包含代码 / 验证超时」标签。
- AI 答疑页在回答 meta 区域显示「代码沙箱验证中…」或各代码块验证结果摘要。

## 3. 功能二：轻量过程性学习行为分析

### 3.1 数据层

`code_runs` 新增字段（迁移脚本 `backend/scripts/migrate_v113_behavior.py`）：

- `stdin` TEXT：本次自定义输入
- `error_type` VARCHAR(16)：`syntax` / `runtime` / `wrong_answer` / `passed` / `free`
- `run_seq` INT：同一用户+题目+语言在最近 2 小时内的连续运行序号
- `diff_span` FLOAT：与上一次运行代码的差异比例（0~1，基于 `difflib.SequenceMatcher`）
- `elapsed_sec` FLOAT：与上一次运行的间隔秒数
- `behavior_type` VARCHAR(16)：`initial` / `normal` / `syntax` / `logic` / `concept` / `blind`

### 3.2 规则分类

新增 `backend/app/services/behavior.py`：

- 错误类型：编译/语法报错 → `syntax`；运行异常 → `runtime`；判分未通过 → `wrong_answer`；通过 → `passed`；自由运行无错 → `free`。
- 卡壳类型（按优先级判定）：
  1. `blind` 盲目试错：`run_seq >= 4` 且（`diff_span > 0.5` 或 `elapsed_sec < 20`）且仍未通过。
  2. `syntax` 语法卡壳：`error_type == syntax`。
  3. `logic` 逻辑卡壳：`run_seq >= 2` 且未通过且 `diff_span < 0.25`。
  4. `concept` 概念卡壳：`run_seq >= 2` 且未通过且 `diff_span >= 0.25` 且错误类型未变化（或刚请求 AI 分析）。
  5. `initial` 首次运行；`normal` 已通过或自由运行无错。
- 每种类型提供固定建议文本，例如逻辑卡壳建议“用最小样例手算并打印中间变量”，概念卡壳建议“先回看知识点讲解或向 AI 询问概念”。

### 3.3 接口与 Coach 联动

- `/code/run`：写入新增字段，响应新增 `behavior: {type, label, advice, run_seq, diff_span, elapsed_sec}`。
- 新增 `GET /api/v1/student/behavior`：返回 `latest`、`stats`（各行为类型次数）、`recent`（最近 10 条运行摘要）。
- `/code/analyze`：读取学生最近一次运行行为，将卡壳类型注入 Coach 提示词（如逻辑卡壳要求少给完整答案、多给验证步骤），响应返回 `behavior`。
- 行为分析全部为本地规则计算，不调用 LLM，不增加明显延迟。

### 3.4 前端展示

- 在线 IDE 结果区：显示卡壳类型标签、运行序号、代码改动跨度、建议。
- AI 编程助手面板：显示当前卡壳类型与建议。
- 学情画像页新增「学习行为诊断」卡片：最新诊断与建议、各类型统计、最近运行记录。

## 4. 错误处理与测试

- 代码验证任何异常都不能导致 `/code/analyze` 或 `/chat/ask` 返回 500；统一降级为 `skipped`/`timeout`/`busy` 并记录原因。
- 异步验证任务失败不影响已发送的 AI 回答，`GET /chat/verify/{id}` 返回降级状态。
- 测试覆盖：
  - `tests/test_code_verify.py`：代码块提取、Python 语法/运行验证、C 语法检查、`input()` 缺输入不误判、缓存命中、超时/繁忙降级、严格失败重试一次、宽松只标注。
  - `tests/test_behavior.py`：错误类型、diff/序号计算、四类卡壳规则、`/code/run` 返回 behavior、`/student/behavior` 汇总、Coach 注入行为策略。
  - 回归：后端全量 pytest、前端 `npm run build`、浏览器实测两处入口与画像页。

## 5. 验收标准

1. `/code/analyze` 对含错误代码块的回答能同步发现失败并触发一次重生成，回答中标注沙箱验证结果，响应含 `code_checks` 与 `behavior`。
2. `/chat/ask` 先正常流式返回回答，随后异步补充代码验证结果，前端能轮询展示；验证超时/繁忙时页面仍正常显示回答。
3. 验证缓存命中时不重复执行沙箱；并发超过限制时降级而非阻塞。
4. 在线 IDE 运行后返回行为诊断，学情画像页能看到最新卡壳类型、统计与最近记录。
5. 文档同步更新至 V1.13，后端测试与前端构建通过。
