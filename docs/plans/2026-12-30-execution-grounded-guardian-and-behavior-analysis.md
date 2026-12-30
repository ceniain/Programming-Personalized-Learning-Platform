# V1.13 执行锚定 Guardian 与轻量学习行为分析 Implementation Plan

> **For Codex:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 AI 错误分析和 AI 答疑增加代码沙箱验证（同步严格 + 异步宽松），并基于 `code_runs` 实现可解释的轻量学习行为诊断。

**Architecture:** 新增 `code_verify.py` 统一封装代码块提取、沙箱验证、缓存、并发限制和超时降级；Guardian 在一致性校验后调用验证；`/code/analyze` 同步严格校验并允许一次重生成，`/chat/ask` 先返回回答再异步补验并通过轮询接口取结果；新增 `behavior.py` 规则分类，扩展 `code_runs` 字段并在 `/code/run`、`/code/analyze`、`/student/behavior` 和前端展示。

**Tech Stack:** FastAPI、SQLAlchemy、MySQL、现有 `executor.run_code`、LangGraph、Vue3 + Element Plus、pytest。

---

### Task 1: 扩展 `code_runs` 行为字段与迁移脚本

**Files:**
- Modify: `d:\over2\backend\app\models\log.py`
- Create: `d:\over2\backend\scripts\migrate_v113_behavior.py`
- Test: `d:\over2\backend\tests\test_behavior.py`

**Step 1: 修改模型**

在 `CodeRun` 中新增字段：

```python
stdin = Column(Text, nullable=True)
error_type = Column(String(16), nullable=True)
run_seq = Column(SmallInteger, nullable=True, default=1)
diff_span = Column(Float, nullable=True)
elapsed_sec = Column(Float, nullable=True)
behavior_type = Column(String(16), nullable=True)
```

**Step 2: 编写迁移脚本**

使用与 `migrate_v112_temp_plans.py` 相同的 `ALTER TABLE` 幂等写法，为 `code_runs` 增加上述 6 列；执行脚本并确认输出 `code_runs behavior columns ready`。

**Step 3: 验证**

运行 `cd d:\over2\backend; $env:PYTHONPATH="d:\over2\backend"; python scripts/migrate_v113_behavior.py`，再运行现有测试确认无回归。

---

### Task 2: 实现学习行为分类服务

**Files:**
- Create: `d:\over2\backend\app\services\behavior.py`
- Test: `d:\over2\backend\tests\test_behavior.py`

**Step 1: 写失败测试**

覆盖：
- `classify_error(stderr, compile_error, passed, mode)`：`SyntaxError` → `syntax`；运行异常 → `runtime`；`passed=False` 且无报错 → `wrong_answer`；`passed=True` → `passed`；自由运行无错 → `free`。
- `classify_behavior(run_seq, diff_span, elapsed_sec, error_type, passed)`：
  - `run_seq=1` → `initial`
  - `passed=1` → `normal`
  - 语法错 → `syntax`
  - `run_seq>=2, diff_span<0.25` 未通过 → `logic`
  - `run_seq>=2, diff_span>=0.25` 且错误类型未变 → `concept`
  - `run_seq>=4` 且（`diff_span>0.5` 或 `elapsed_sec<20`）→ `blind`
- `code_diff_span(prev, cur)`：相同代码 0，完全不同接近 1。
- `advice_for(type)` 返回非空建议。

**Step 2: 实现服务**

导出常量与函数：

```python
BEHAVIOR_LABELS = {
    "initial": "首次尝试", "normal": "状态正常", "syntax": "语法卡壳",
    "logic": "逻辑卡壳", "concept": "概念卡壳", "blind": "盲目试错",
}
BEHAVIOR_ADVICE = {...}

def classify_error(stderr: str, compile_error: bool, passed, mode: str) -> str: ...
def code_diff_span(prev_code: str | None, code: str) -> float | None: ...
def classify_behavior(run_seq: int, diff_span: float | None, elapsed_sec: float | None,
                      error_type: str, passed) -> str: ...
def advice_for(behavior_type: str) -> str: ...
def summarize_behavior(db, user_id: int, limit: int = 10) -> dict: ...
```

`summarize_behavior` 查询最近 100 条 `CodeRun` 统计 `behavior_type` 次数，返回 `{latest, stats, recent}`。

**Step 3: 运行测试**

`python -m pytest tests/test_behavior.py -q`，期望全部通过。

---

### Task 3: 实现代码沙箱验证服务

**Files:**
- Create: `d:\over2\backend\app\services\agents\code_verify.py`
- Test: `d:\over2\backend\tests\test_code_verify.py`

**Step 1: 写失败测试**

覆盖：
- `extract_code_blocks("```python\nprint(1)\n```")` 返回 `[{"language": "python", "code": "print(1)"}]`；无代码块返回 `[]`。
- `verify_block("python", "print(1)")` → `passed`。
- `verify_block("python", "def f(:\n  pass")` → `failed`。
- `verify_block("python", "x=input()")` → `skipped`（缺少输入，不误判失败）。
- `verify_block("c", "int main(){return 0;}")` → `passed`；无 `main` 片段 → `syntax_ok` 或 `failed` 需按实际语法。
- 相同代码第二次调用命中缓存（可 monkeypatch 统计沙箱调用次数）。
- 信号量繁忙时返回 `busy`；超时返回 `timeout`。

**Step 2: 实现服务**

关键实现要求：
- `verify_block` 使用 `executor.run_code`；C/C++ 无 `main` 时通过 `subprocess.run([gcc, "-fsyntax-only", file])` 做语法检查，路径从 `settings` 或现有 `executor` 获取。
- 模块级缓存：`_CACHE: dict[str, tuple[float, dict]]`，TTL 600s，最多 128 条，线程锁保护。
- 全局并发：`_SEM = threading.BoundedSemaphore(2)`，`_SEM.acquire(timeout=1.5)`，失败返回 `busy`。
- 单块超时 3s，总预算由调用方控制；异常统一返回 `{language, status: "skipped", message: str(e)[:200], duration: 0}`。
- `verify_answer(text, language_hint=None, strict=False, max_blocks=2)` 返回：
  `{text: annotated_text, checks: [...], failed: bool}`；严格模式仅 `status == "failed"` 视为 `failed=True`；`skipped/timeout/busy/syntax_ok` 不算失败。
- 标注文本：在对应代码块后追加 `> 沙箱验证：已通过 Python 沙箱验证（0.12s）` / `> 沙箱验证：未通过（原因）` / `> 沙箱验证：已跳过（超时/繁忙/缺少输入）`。

**Step 3: 运行测试**

`python -m pytest tests/test_code_verify.py -q`，期望全部通过。

---

### Task 4: Guardian 接入与 `/code/analyze` 同步严格校验

**Files:**
- Modify: `d:\over2\backend\app\services\agents\state.py`
- Modify: `d:\over2\backend\app\services\agents\guardian.py`
- Modify: `d:\over2\backend\app\services\agents\analyze.py`
- Modify: `d:\over2\backend\app\services\agents\prompts.py`
- Modify: `d:\over2\backend\app\api\v1\code.py`
- Test: `d:\over2\backend\tests\test_code_verify.py`

**Step 1: 扩展 AgentState**

新增：

```python
code_language_hint: str | None
verify_mode: str       # strict / lenient
code_checks: list
behavior_type: str | None
```

**Step 2: Guardian 接入验证**

`guardian(state)` 在知识一致性校验通过后调用 `code_verify.verify_answer(draft, language_hint, strict=(verify_mode == "strict"))`：
- `strict` 且 `failed` → 返回 `guard_result="regenerated"`、`guard_reason="沙箱验证失败：..."`、`final_answer` 为带标注文本、`code_checks`。
- 否则返回 `passed`、`final_answer=annotated_text`、`code_checks`。
- 无代码块时保持原行为，`code_checks=[]`。

**Step 3: `/code/analyze` 严格模式 + 一次重试**

- `analyze_code_error(code, question, course_id=None, language=None, behavior_type=None)`：
  - 在 `guard_state` 中传 `code_language_hint=language`、`verify_mode="strict"`。
  - 重试循环保持 `MAX_RETRY=1`；重试后仍失败则返回带「未通过沙箱验证」标注的最终回答。
  - 返回新增 `code_checks`、`behavior`（由行为服务生成）。
- `_coach_draft` 增加 `behavior_type` 参数，在提示词中追加：
  - `logic`：少给完整答案，多给最小样例与打印验证步骤；
  - `concept`：先讲概念再给局部提示；
  - `blind`：要求先写思路、每次只改一处；
  - 其他保持原 `COACH_SYSTEM`。
- `/code/analyze` 查询当前用户最近一条 `CodeRun`，传入其 `behavior_type`。

**Step 4: 测试**

- mock LLM 返回含错误代码块的草稿：首次验证失败触发第二次 Coach 调用，第二次通过后返回 `guard=passed`、`code_checks`。
- mock 沙箱超时/繁忙：不触发重试，返回 `skipped/busy` 并正常 200。
- 运行 `python -m pytest tests/test_code_verify.py -q`。

---

### Task 5: `/chat/ask` 先回答后异步补验

**Files:**
- Modify: `d:\over2\backend\app\api\v1\chat.py`
- Modify: `d:\over2\backend\app\services\agents\graph.py`（如 Tutor 状态需要传 `verify_mode="lenient"`）
- Test: `d:\over2\backend\tests\test_code_verify.py`

**Step 1: 异步任务**

在 `code_verify.py` 增加：

```python
def schedule_chat_verification(qa_log_id: int, answer: str, language_hint: str | None = None) -> None:
    """提交到后台线程池：验证后把 code_checks 写入 qa_logs.context_meta。"""
```

使用模块级 `ThreadPoolExecutor(max_workers=2)`，任务内部使用同一缓存/信号量/超时预算 6s，异常时写入 `[{status: "skipped", message: "验证服务异常"}]`，不抛出。

**Step 2: 修改 `/chat/ask`**

- SSE 的 `meta` 增加 `qa_log_id`（QaLog 提交后取 `log.id`）和 `verify_pending`（`bool(extract_code_blocks(final))`）。
- 在 yield `[DONE]` 后调用 `schedule_chat_verification(log_id, final, language_hint)`；`language_hint` 可由 `course_id` 对应课程的 `language` 推断（查询 `Course`）。
- 新增 `GET /api/v1/chat/verify/{qa_log_id}`：校验 `QaLog.user_id == user.id`（不存在 404，越权 403），读取 `context_meta.code_checks`，返回 `{status: "done" if checks else "pending", code_checks: checks or []}`。

**Step 3: 测试**

- 调用 `/chat/ask` 不等待验证即可收到完整 delta 和 `[DONE]`；随后轮询 `/chat/verify/{id}` 得到 `code_checks`。
- 模拟验证异常时轮询返回降级状态，不影响回答。

---

### Task 6: `/code/run` 写入行为与 `/student/behavior` 接口

**Files:**
- Modify: `d:\over2\backend\app\api\v1\code.py`
- Modify: `d:\over2\backend\app\api\v1\student.py`
- Test: `d:\over2\backend\tests\test_behavior.py`

**Step 1: `/code/run` 记录行为**

在写入 `CodeRun` 前查询同一用户+`exercise_id`+`language` 最近 2 小时的上一轮记录：
- `run_seq = prev.run_seq + 1`（无则 1）
- `diff_span = code_diff_span(prev.code, body.code)`
- `elapsed_sec = (now - prev.created_at).total_seconds()`
- `error_type = classify_error(...)`
- `behavior_type = classify_behavior(...)`
- 写入新字段并返回 `behavior: {type, label, advice, run_seq, diff_span, elapsed_sec}`。

**Step 2: 新增学生行为接口**

在 `student.py` 末尾新增 `GET /student/behavior`，调用 `summarize_behavior(db, user.id)`，返回 `{latest, stats, recent}`。

**Step 3: 测试**

- `/code/run` 首次返回 `initial`，连续两次相似错误返回 `logic`，语法错返回 `syntax`。
- `/student/behavior` 返回 `latest/stats/recent` 且统计正确。
- 运行 `python -m pytest tests/test_behavior.py -q`。

---

### Task 7: 前端展示与轮询

**Files:**
- Modify: `d:\over2\frontend\src\api\student.ts`
- Modify: `d:\over2\frontend\src\views\student\CodeEditor.vue`
- Modify: `d:\over2\frontend\src\components\AiAssistant.vue`
- Modify: `d:\over2\frontend\src\views\student\AiChat.vue`
- Modify: `d:\over2\frontend\src\views\student\Profile.vue`

**Step 1: API 类型与函数**

- `analyzeCode` 返回类型增加 `code_checks?: CodeCheck[]`、`behavior?: BehaviorInfo`。
- `runCode` 返回增加 `behavior?: BehaviorInfo`。
- 新增 `getBehavior()` → `GET /student/behavior`；新增 `getChatVerify(qaLogId)` → `GET /chat/verify/{qaLogId}`。
- `askStream` meta 增加 `qa_log_id?: number`、`verify_pending?: boolean`。

**Step 2: 页面展示**

- `CodeEditor.vue` 结果区新增行为诊断卡片：卡壳类型标签、运行序号、代码改动跨度百分比、建议。
- `AiAssistant.vue` 面板新增「沙箱验证」标签与「学习行为」标签/建议。
- `AiChat.vue` meta 区：`verify_pending` 时显示「代码沙箱验证中…」，随后轮询 `getChatVerify` 最多 10 次（800ms 间隔），展示各代码块验证结果；超时/失败显示“验证超时/已跳过”，不阻断回答。
- `Profile.vue` 新增「学习行为诊断」卡片：最新类型/建议、各类型统计、最近 10 条运行记录。

**Step 3: 构建**

`cd d:\over2\frontend; npm run build`，期望构建成功。

---

### Task 8: 文档、全量测试与验收

**Files:**
- Modify: `d:\over2\docs\2026-12-24-编程个性化学习平台-需求文档.md`（升至 V1.13）
- Modify: `d:\over2\.trae\documents\编程个性化学习平台_实现计划_plan.md`（新增 11.18/11.19 与测试行）

**Step 1: 更新文档**

补充执行锚定 Guardian（同步严格/异步宽松、超时/缓存/并发/降级）与学习行为分析（字段、规则、接口、页面）说明及验收标准。

**Step 2: 全量测试**

- 后端：`cd d:\over2\backend; $env:PYTHONPATH="d:\over2\backend"; python -m pytest -q`
- 前端：`cd d:\over2\frontend; npm run build`
- 重启后端服务（uvicorn 无 --reload），确认 `/health` 200。

**Step 3: 浏览器验收**

- 在线 IDE 连续运行错误代码，查看行为诊断卡片。
- AI 编程助手分析错误，查看沙箱验证标签。
- AI 答疑提问含代码问题，确认回答先出现、验证结果随后补充。
- 学情画像页查看学习行为诊断卡片。

**Step 4: 提交推送**

```powershell
git add -A
git commit -m "V1.13: 执行锚定Guardian(同步严格/异步宽松+超时缓存并发降级)与轻量学习行为分析"
git -c http.sslVerify=false push origin main
```
