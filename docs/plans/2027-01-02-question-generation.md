# 智能出题与生成过程可视化 Implementation Plan

> **For Codex:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为学生提供按需求出题、例题变式与薄弱点出题能力，实时展示智能体与 RAG 过程，并以“结构化约束 + 独立校验 + 沙箱执行 + 查重 + 修复上限 + 人工审核 + 版本管理”共同保证质量；明确区分生成成功、校验通过、人工审核通过、已对学生发布四个状态。

**Architecture:** 独立于现有答疑图的 LangGraph 出题流水线（IntentParser → Retriever → Generator → QualityValidator → CodeVerifier → Persist），通过 SSE 实时推送节点事件，完整过程写入 `ai_question_generations`，候选题以不可变版本快照写入 `ai_question_candidates`。自动校验仅将候选推进到 `validated`，管理员人工审核到 `approved`，发布到 `published` 时才写入 `questions`（`source='ai'`、`generation_id`、`candidate_id`、`version`）。前端新增智能出题页、溯源组件与管理员审核页，复用现有主题、SSE、判题与沙箱能力。

**Tech Stack:** FastAPI、SQLAlchemy、LangGraph、Pydantic、SSE、Element Plus、Vue 3、TypeScript、Vite、现有 bge-small-zh 向量与 Chroma 检索、现有 Python/C/C++ 沙箱。

**执行约定：** 按阶段推进；每个阶段完成后先运行测试与验收，向用户汇报并得到明确确认后才进入下一阶段；设计与实现进度同步更新需求文档和设计文档；完成后提交并推送 GitHub。

---

## 阶段一：数据模型与出题流水线骨架

### Task 1.1: 数据库模型与迁移

**Files:**
- Modify: `backend/app/models/question.py`
- Create: `backend/app/models/question_generation.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/scripts/migrate_v119_question_gen.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

```python
def test_question_generation_schema():
    from sqlalchemy import inspect
    from app.db.session import engine

    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("questions")}
    assert {"source", "generation_id", "candidate_id", "version"} <= cols
    assert insp.has_table("ai_question_generations")
    assert insp.has_table("ai_question_candidates")
    gen_cols = {c["name"] for c in insp.get_columns("ai_question_generations")}
    assert {"id", "user_id", "mode", "course_id", "kp_id", "request_json", "status",
            "trace_json", "question_ids_json", "duration_ms", "created_at"} <= gen_cols
    cand_cols = {c["name"] for c in insp.get_columns("ai_question_candidates")}
    assert {"id", "generation_id", "user_id", "course_id", "kp_id", "question_type", "language",
            "difficulty", "payload_json", "status", "version", "root_id", "parent_candidate_id",
            "validation_json", "review_json", "question_id", "created_at", "updated_at", "published_at"} <= cand_cols
```

**Step 2: 运行测试确认失败**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py::test_question_generation_schema -q`
Expected: FAIL，表或字段不存在。

**Step 3: 最小实现**

`questions` 新增：

```python
source = Column(String(16), nullable=False, default="bank", server_default="bank")  # bank / ai
generation_id = Column(BigInteger, nullable=True, index=True)
candidate_id = Column(BigInteger, nullable=True)  # 当前已发布候选版本
version = Column(Integer, nullable=False, default=1, server_default="1")
```

新建 `question_generation.py`（生成记录 + 候选题版本快照）：

```python
class QuestionGeneration(Base):
    __tablename__ = "ai_question_generations"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    mode = Column(String(16), nullable=False)  # request / example / weak
    course_id = Column(BigInteger, nullable=True)
    kp_id = Column(BigInteger, nullable=True)
    request_json = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="failed")  # generated / failed
    trace_json = Column(Text, nullable=True)
    question_ids_json = Column(Text, nullable=True)  # 发布后回填的题目 ID
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class QuestionCandidate(Base):
    __tablename__ = "ai_question_candidates"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    generation_id = Column(BigInteger, ForeignKey("ai_question_generations.id"), nullable=False, index=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    course_id = Column(BigInteger, nullable=False)
    kp_id = Column(BigInteger, nullable=True)
    question_type = Column(String(16), nullable=False)  # quiz / concept / code
    language = Column(String(16), nullable=True)
    difficulty = Column(SmallInteger, nullable=True)
    payload_json = Column(Text, nullable=False)  # 不可变题目内容快照
    status = Column(String(16), nullable=False, default="generated", index=True)
    # generated / validated / rejected / approved / review_rejected / published
    version = Column(Integer, nullable=False, default=1)
    root_id = Column(BigInteger, nullable=True)
    parent_candidate_id = Column(BigInteger, nullable=True)
    validation_json = Column(Text, nullable=True)
    review_json = Column(Text, nullable=True)  # reviewer_id/reviewed_at/comment
    question_id = Column(BigInteger, nullable=True)  # 发布后关联 questions.id
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
    published_at = Column(DateTime, nullable=True)
```

在 `models/__init__.py` 导入并加入 `__all__`。迁移脚本幂等：用 `SHOW COLUMNS` 判断后再 `ALTER TABLE questions ADD COLUMN ...`（`source`、`generation_id`、`candidate_id`、`version`），用 `QuestionGeneration.__table__.create(...)`、`QuestionCandidate.__table__.create(...)` 建表。

**Step 4: 执行迁移并验证**

Run: `cd d:\over2\backend; python scripts/migrate_v119_question_gen.py; pytest tests/test_question_gen.py::test_question_generation_schema -q`
Expected: 输出 `question generation schema ready`，1 passed。

**Step 5: 提交**

```bash
git add backend/app/models backend/scripts/migrate_v119_question_gen.py backend/tests/test_question_gen.py
git commit -m "feat(gen): 出题记录表与题目来源字段迁移"
```

---

### Task 1.2: 出题请求模型与上下文解析

**Files:**
- Create: `backend/app/services/question_gen/__init__.py`
- Create: `backend/app/services/question_gen/schemas.py`
- Create: `backend/app/services/question_gen/parser.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

```python
def test_generate_request_validation():
    from pydantic import ValidationError
    from app.services.question_gen.schemas import GenerateRequest

    ok = GenerateRequest(mode="request", course_id=1, kp_id=1, question_type="quiz", count=2)
    assert ok.count == 2
    with pytest.raises(ValidationError):
        GenerateRequest(mode="request", course_id=1, question_type="quiz")  # 缺 kp_id
    with pytest.raises(ValidationError):
        GenerateRequest(mode="example", course_id=1, question_type="quiz")  # 缺 base_question_id
    with pytest.raises(ValidationError):
        GenerateRequest(mode="request", course_id=1, kp_id=1, question_type="quiz", count=4)


def test_course_language_mapping():
    from app.services.question_gen.parser import course_language
    assert course_language("python", "python") == "python"
    assert course_language("c", "c") == "cpp"
    assert course_language("ds", "c") == "c"
    assert course_language("net", "c") is None
```

**Step 2: 运行确认失败**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -q`
Expected: ImportError / FAIL。

**Step 3: 实现 schema 与解析器**

`schemas.py`：

```python
class GenerateRequest(BaseModel):
    mode: Literal["request", "example", "weak"]
    course_id: int = Field(ge=1)
    kp_id: int | None = Field(default=None, ge=1)
    question_type: Literal["quiz", "code"] = "quiz"
    difficulty: int | None = Field(default=None, ge=1, le=5)
    count: int = Field(default=1, ge=1, le=3)
    user_request: str | None = Field(default=None, max_length=500)
    base_question_id: int | None = Field(default=None, ge=1)
    variant_axes: list[Literal["data", "scenario", "reverse", "harder", "easier"]] = Field(
        default_factory=list, max_length=5
    )
    weak_kp_ids: list[int] = Field(default_factory=list, max_length=5)

    # model_validator: example 需要 base_question_id；request 需要 kp_id；weak 需要 weak_kp_ids 或 kp_id
    # user_request strip 后长度检查
```

`parser.py` 提供：
- `course_language(course_code: str, course_language: str) -> str | None`：`python→python`、`c→cpp`、`ds→(course.language or "c")`、`net→None`；
- `resolve_context(body, user, db) -> dict`：
  - 校验方向存在；`net` + `code` → `HTTPException(400, "计算机网络方向仅支持概念题")`；
  - `request` 校验 kp 存在且属于该方向；`example` 读取母题（不存在 404，不属于该方向 400），取其 kp；`weak` 从 `weak_kp_ids`/`kp_id` 选，无则按 BKT 低掌握度、到期复习节点、近期错题推荐最多 3 个知识点；
  - 返回 `{mode, course:{id,name,code}, kp:{id,name,summary}, language, base_question, weak_kps, difficulty, count, user_request, variant_axes, question_type}`；
  - 编程题语言由服务端强制 `ctx["language"]`，忽略客户端指定语言。

**Step 4: 运行测试**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -q`
Expected: 新增请求与语言映射测试通过。

**Step 5: 提交**

```bash
git add backend/app/services/question_gen backend/tests/test_question_gen.py
git commit -m "feat(gen): 出题请求校验与上下文解析"
```

---

### Task 1.3: 事件追踪、出题流水线骨架与接口

**Files:**
- Create: `backend/app/services/question_gen/trace.py`
- Create: `backend/app/services/question_gen/pipeline.py`
- Create: `backend/app/api/v1/question_gen.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

覆盖：
```python
def test_generate_stream_skeleton(monkeypatch):
    # 注册学生并带 CSRF；monkeypatch pipeline 的候选生成与校验函数为固定数据
    # 断言 SSE 文本按顺序包含 IntentParser、Retriever、Generator、QualityValidator、Persist
    # 断言节点状态包含 running / passed，最终 result 包含 trace_id、candidates（含状态）、trace
    # 断言 ai_question_generations 新增 status='generated' 记录；
    # 断言 ai_question_candidates 中通过校验的候选状态为 validated、失败为 rejected；
    # 断言此时 questions 未新增（validated 仅等待人工审核，不能直接发布）

def test_generate_access_control():
    # 未登录 POST -> 401；无 CSRF -> 403；GET traces 只返回本人记录；查看他人 trace -> 403/404
```

**Step 2: 运行确认失败**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -k "stream or access" -q`
Expected: FAIL。

**Step 3: 实现骨架**

`trace.py`：
- `TraceCollector(trace_id, mode)`：`emit(node, label, status, summary="", detail=None, attempt=1, duration_ms=0)` 追加事件；`snapshot()` 返回列表。

`pipeline.py`：
- `generate_events(body, user_id) -> Iterator[dict]`：
  - 开 `SessionLocal` 执行 `resolve_context`；
  - 依次执行节点，每个节点前后 `emit`：
    1. `IntentParser`：摘要含方向/知识点/题型/语言/数量；
    2. `Retriever`：调用 RAG 检索并记录引用（阶段一可先返回空并标 failed，阶段二接入真实检索）；
    3. `Generator`：调用候选生成钩子 `_generate_candidates(ctx, chunks, feedback)`；
    4. `QualityValidator`：调用 `_validate_candidates(candidates, ctx, chunks, db)`；
    5. `CodeVerifier`：仅 code 题执行 `_verify_code(candidate, language)`，quiz 标 `skipped`；
    6. `Persist`：创建 `ai_question_candidates` 快照记录，通过校验的候选状态写 `validated`、失败写 `rejected`；**阶段一不写入 `questions`**，正式入库留待人工审核并发布后的阶段二接口；
  - 异常捕获：发 `error` 事件并将 `status="failed"` 的 trace 写入 `ai_question_generations`；
  - 结束时发 `result` 事件（`status`、`candidates` 生命周期状态、`rejected`、`trace`、`duration_ms`）并落库；
  - 阶段一将 `_generate_candidates`、`_validate_candidates`、`_verify_code`、`_save_candidates` 设为模块级函数，便于测试 monkeypatch 与阶段二替换。
- 期间使用 `TraceCollector` 保证事件顺序和 `trace_json` 完整。

`api/v1/question_gen.py`（前缀 `/student`，register in main.py）：
- `GET /questions/generate/context`：方向+知识点选项、语言映射、薄弱推荐（BKT 最低 + 到期复习 + 错题 kp 去重取 3）。
- `POST /questions/generate`：依赖 `get_current_user`；CSRF 由既有中间件校验；`limiter` 按 `gen:{user.id}` 限制 5 次/60 秒（超限 429 + `Retry-After`）；校验请求后用 `StreamingResponse(generate_sse(body, user.id), media_type="text/event-stream", headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})`；SSE 每行 `data: {json}\n\n`，最后 `data: [DONE]\n\n`。
- `GET /questions/generate/traces?limit=10`：当前用户最近记录摘要。
- `GET /questions/generate/traces/{trace_id}`：当前用户完整记录；非本人 403，不存在 404。

**Step 4: 运行测试**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -q`
Expected: 骨架与鉴权测试全部通过。

**Step 5: 阶段一验证与提交**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py tests/test_account.py -q`
Expected: PASS；前端暂不改动。

```bash
git add backend/app/services/question_gen backend/app/api/v1/question_gen.py backend/app/main.py backend/tests/test_question_gen.py
git commit -m "feat(gen): 出题状态图骨架、SSE 事件流与生成记录接口"
```

**阶段一完成提示：** 向用户汇报测试结果与已实现接口，得到确认后再进入阶段二。

---

## 阶段二：质量门禁与自动入库

### Task 2.1: 出题提示词与结构化生成/修复

**Files:**
- Create: `backend/app/services/question_gen/prompts.py`
- Create: `backend/app/services/question_gen/generator.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

- monkeypatch `llm.chat_json` 返回合法候选题，断言 `generate_candidates` 返回 1~3 道结构化题；
- 断言 prompt 包含知识点、RAG 片段、数量、难度、补充要求；
- 例题模式断言 prompt 包含母题题干与变式维度且要求保持同一知识点/核心解法；
- 修复调用传入失败原因并被拼入 prompt。

**Step 2-4: 实现并验证**

`prompts.py`：`GENERATION_SYSTEM` + `build_generation_messages(ctx, chunks, feedback=None)`。
- 要求严格输出 JSON：`{"questions":[{...}]}`；
- 概念题字段：`type,kp_id,difficulty,stem,options(4个),answer(A/B/C/D),explanation`；
- 编程题字段：`type="code",kp_id,difficulty,title,stem,language,starter_code,reference_code,test_cases(>=3条),explanation`；
- 语言使用 `ctx["language"]`；编程题测试用例格式遵循现有 `test_cases_json` 支持的 args/call/stdin 三类格式，且包含至少 1 条边界用例；参考解必须与 `language` 一致并能通过全部用例。

`generator.py`：`generate_candidates(ctx, chunks, feedback=None)`：
- 调 `llm.chat_json(messages)`，解析 `questions` 列表，最多 `count` 道；
- 强制覆写 `language=ctx["language"]`、`kp_id=ctx["kp"]["id"]`；
- 解析失败或结构异常抛 `GenerationError("模型输出无法解析")`。

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -k "generator" -q` → PASS。

---

### Task 2.2: 结构、知识点、查重与变式有效性校验

**Files:**
- Create: `backend/app/services/question_gen/dedupe.py`
- Create: `backend/app/services/question_gen/validator.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

覆盖：
- 缺选项、选项重复、答案越界/多个正确答案、缺解析 → 拒绝；
- `kp_id` 不属于当前方向 → 拒绝；
- 题干与现有题库相似度超阈值 → 拒绝；
- 变式题仅修改数字/常量（归一化后与母题相同）→ 拒绝；
- 合法概念题与合法代码题结构检查通过。

**Step 2-4: 实现并验证**

`dedupe.py`：
- `normalize_stem(text)`：去空白/标点/数字；
- `find_duplicate(db, course_id, stem, threshold=0.92, exclude_id=None)`：用现有 `embedder.embed_texts` 计算题干向量，与同方向已有题目题干余弦相似度比较，取最大相似度；embedder 异常时降级为字符 3-gram Jaccard（阈值 0.85）；返回 `(is_dup, max_sim, reason)`。
- `is_numeric_only_variant(base_stem, cand_stem)`：归一化后若完全相同则视为无效变式。

`validator.py`：
- `validate_candidate(candidate, ctx, chunks, db, base_stem=None) -> dict`：返回 `{checks:{schema,kp,dedupe,variant,rag,guardian}, passed, reasons}`；
- 结构化检查：Pydantic 或显式规则；概念题 `type in ("quiz","concept")`、4 个非空唯一选项、answer ∈ A-D、explanation 非空、题干长度 5~1000；
- 代码题：`type=="code"`、语言等于 `ctx["language"]`、starter_code/reference_code 非空、test_cases 长度 ≥3 且每条为 dict；
- 知识点：`candidate["kp_id"] == ctx["kp"]["id"]`（或属于允许的 `weak_kp_ids`）；
- 变式：若 `ctx["mode"]=="example"`，与母题归一化后不能相同；
- 查重：调用 `find_duplicate`，命中则拒绝；
- RAG/Guardian 检查在 Task 2.3 接入（本任务先占位 `skipped`，由 2.3 改为实检）。

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -k "validator or dedupe" -q` → PASS。

---

### Task 2.3: RAG 依据与出题专用 Guardian

**Files:**
- Create: `backend/app/services/question_gen/retriever.py`
- Create: `backend/app/services/question_gen/question_guardian.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

- 检索命中：monkeypatch `retrieve_chunks` 返回 2 条，断言 citations 含来源/摘录/相似度/score，且节点状态 passed；
- 检索未命中：返回空，断言管线在 Retriever/QualityValidator 记录明确失败原因且最终不入库；
- Guardian：monkeypatch `llm.chat_json` 返回 `{"consistent": false, "reason": "解析与答案矛盾"}` → 拒绝并记录原因；返回 true → 通过。

**Step 2-4: 实现并验证**

`retriever.py`：
- `build_query(ctx)`：知识点名 + 摘要 + 学生补充要求 + 母题题干（如有）；
- `retrieve_for_generation(ctx)`：调用 `retrieve_chunks(query, course_id=ctx["course"]["id"], top_k=4)`，返回 `(chunks, citations, max_sim)`；
- `citations` 每条：`{"chunk_id", "source", "content": content[:500], "similarity", "keyword_coverage", "score"}`。

`question_guardian.py`：
- `guard_candidate(candidate, chunks) -> {"passed": bool, "reason": str}`；
- 使用 `llm.chat_json` 与出题专用系统提示，判定：答案是否正确、解析是否自洽、是否超出知识点范围、是否与课程片段矛盾；
- JSON 结构 `{"consistent": bool, "reason": str}`；
- 不吞异常：LLM 异常按失败处理并记录 `Guardian 校验异常`（允许修复重试一次）。

`validator.py` 接入：
- `rag` 检查：`len(chunks) > 0`，否则失败；
- `guardian` 检查：调用 `guard_candidate`；
- 所有失败原因汇总到 `reasons` 并写入 trace detail（不包含模型私有提示词）。

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -k "rag or guardian" -q` → PASS。

---

### Task 2.4: 编程题沙箱验证

**Files:**
- Create: `backend/app/services/question_gen/code_verifier.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

- monkeypatch `executor.run_code` 返回 `{"passed": True, "passed_count": 3, "total": 3}` → 通过，摘要为“参考解通过 3/3 用例”；
- 返回 `passed=False` 或 `compile_error=True` 或抛异常 → 拒绝并记录原因；
- 少于 3 条测试用例 → 拒绝；
- 验证调用参数 `language=ctx["language"]`、`code=reference_code`、`test_cases=...`、`starter_code=...`。

**Step 2-4: 实现并验证**

`code_verifier.py`：
```python
def verify_code_candidate(candidate: dict, language: str) -> dict:
    cases = candidate.get("test_cases") or []
    if len(cases) < 3:
        return {"passed": False, "reason": "测试用例不足 3 条", "passed_count": 0, "total": len(cases)}
    res = executor.run_code(
        language=language,
        code=candidate.get("reference_code") or "",
        test_cases=cases,
        starter_code=candidate.get("starter_code"),
    )
    ok = bool(res.get("passed")) and int(res.get("passed_count", 0)) == len(cases) and not res.get("compile_error")
    ...
```
- 返回 `{passed, passed_count, total, duration_ms, reason}`，不含隐藏测试期望值；
- 仅支持 `python/c/cpp`；语言不在范围内直接失败。

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -k "code_verifier" -q` → PASS；另跑 `pytest tests/test_sandbox.py -q` 确认沙箱回归通过。

---

### Task 2.5: 修复重试、候选生命周期与生成记录闭环

**Files:**
- Modify: `backend/app/services/question_gen/pipeline.py`
- Test: `backend/tests/test_question_gen.py`

**Step 1: 写失败测试**

- 全部候选通过：候选题状态为 `validated`（校验通过），生成记录 `status='generated'`，`questions` 无新增（等待人工审核）；
- 部分候选通过：仅通过项为 `validated`，拒绝项为 `rejected`，拒绝原因写入校验记录与 trace；
- 全部失败：全部候选 `rejected`，无 `validated`；
- 修复重试：首次 Guardian/结构/沙箱失败 → 携带失败原因重新生成并再校验，最多 1 次；重试仍失败转 `rejected`；事件含 `attempt=2` 与 `retrying`；
- 结果接口返回候选生命周期状态（`generated`、`validated`、`rejected`），不返回答案/参考代码/隐藏测试用例。

**Step 2-4: 实现**

`pipeline.py`：
- 校验与沙箱逐候选执行；失败候选收集原因，若修复次数为 0 则调用 `_generate_candidates(ctx, chunks, feedback=失败原因)` 再校验一次（修复轮 attempt=2，节点事件标记 `retrying`）；仍失败写入 `rejected`；
- `_save_candidates(ctx, generation_id, candidates, db)`：每道候选创建 `QuestionCandidate` 快照（`payload_json` 保存完整题目内容、`status='validated'` 或 `'rejected'`、`validation_json` 保存校验报告、`version=1`、`root_id` 自关联、`created_at`）；**不写 `questions`**；
- `result.candidates` 返回公共字段：`{candidate_id, status, question_type, difficulty, language, kp_id, title/stem 摘要}`；
- `result.status` / DB `ai_question_generations.status`：只要模型产出候选题即为 `generated`（生成成功）；无候选或流程异常为 `failed`。候选的 `validated/rejected` 单独表达“校验通过/自动校验拒绝”，不把“生成成功”和“校验通过”混为一谈。

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py -q` → PASS。

---

### Task 2.6: 人工审核、发布与题目版本管理

**Files:**
- Create: `backend/app/services/question_gen/review.py`
- Create: `backend/app/api/v1/admin_question_review.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/api/v1/admin.py`（`_question_out` 与题库列表返回 `source/generation_id/candidate_id/version`）
- Test: `backend/tests/test_question_review.py`（新建）

**Step 1: 写失败测试**

- 非管理员访问审核接口 → 403；无 CSRF → 403；
- 列表按状态过滤只返回 `validated` 审核队列（以及管理员筛选其他状态）；详情包含内容快照、校验报告、版本信息；他人候选无权限；
- 审核通过：`validated → approved`，写审核人、时间、备注；审核拒绝：必须填原因，`validated → review_rejected`；对已审核候选重复审核或非法状态转移 → 400/409；
- 发布：`approved → published`，写入 `questions` 且 `source='ai'`、`generation_id`、`candidate_id`、`version=1`、`question_id` 回填、`published_at` 记录、生成记录 `question_ids_json` 回填；未审核/已拒绝候选不能发布（400/409）；
- 发布后题目可被 `/student/problems`（代码题）或知识点练习（概念题）读取；发布前不可见；
- 版本管理：基于已发布母题创建新候选版本（`parent_candidate_id`、`root_id`、`version=2`），审核通过并发布后更新原 `questions` 的 `candidate_id`、`version=2` 与内容；旧候选仍保留为历史版本可查；历史版本校验/审核记录不被覆盖；
- 管理员 `/admin/questions` 返回 `source`、`version`、`candidate_id`。

**Step 2-4: 实现**

`review.py`：
- 状态常量与转移校验：`VALID_REVIEW_TRANSITIONS`（`validated → approved/review_rejected`、`approved → published`、`validated → rejected` 等严格校验）；
- `approve_candidate(db, candidate, admin, comment)`、`reject_candidate(db, candidate, admin, reason)`、`publish_candidate(db, candidate, admin)`：
  - 发布时按题型构造/更新 `Question`（概念题：`options_json/answer/explanation`；编程题：`language/starter_code/test_cases_json/reference_solutions_json`，字段映射与 Task 2.5 原方案一致）；
  - 若候选存在 `root_id` 且旧版本已发布，更新原题目并递增 `version`，否则新建 `Question(version=1, source='ai', ...)`；
  - 写管理员审计 `write_audit(action="question_candidate_approve/reject/publish")`；记录 `review_json` 与 `published_at`；回填 `candidate.question_id` 和生成记录 `question_ids_json`；
- 新建候选版本接口/服务：`create_next_version(db, old_candidate, payload, admin)`（或由管理员“重新生成/修订”调用，写入新 `QuestionCandidate(version=old.version+1, root_id=old.root_id or old.id, parent_candidate_id=old.id, status='generated')`）。

`admin_question_review.py`（前缀 `/admin`，依赖 `require_admin`）：
- `GET /question-candidates?status=&course_id=&limit=`；
- `GET /question-candidates/{id}`：内容、校验报告、版本链（同 `root_id` 的所有版本）、审核记录；
- `POST /question-candidates/{id}/approve`（body `{comment?}`）；
- `POST /question-candidates/{id}/reject`（body `{reason}`）；
- `POST /question-candidates/{id}/publish`。

`admin.py`：`_question_out` 增加 `"source": q.source, "generation_id": q.generation_id, "candidate_id": q.candidate_id, "version": q.version`。

Run: `cd d:\over2\backend; pytest tests/test_question_review.py tests/test_question_gen.py -q` → PASS。

**Step 5: 阶段二验证与提交**

Run: `cd d:\over2\backend; pytest tests/test_question_gen.py tests/test_question_review.py tests/test_extras.py tests/test_sandbox.py -q`
Expected: PASS。

```bash
git add backend/app/services/question_gen backend/app/api/v1/admin_question_review.py backend/app/api/v1/admin.py backend/app/services/question_gen/review.py backend/app/main.py backend/tests/test_question_gen.py backend/tests/test_question_review.py
git commit -m "feat(gen): 出题质量门禁、人工审核发布与题目版本管理"
```

**阶段二完成提示：** 汇报测试与安全验证结果，确认后进入阶段三。

---

## 阶段三：前端可视化与用户入口

### Task 3.1: 前端 API 类型与 SSE 流解析

**Files:**
- Modify: `frontend/src/api/student.ts`
- Test: `npm run build`

**实现要点：**
- 类型：`GenerateContext`、`GenerateRequest`、`GenerateTraceEvent`、`GenerateNode`、`GenerateResult`、`GenerateTraceItem`；
- `getGenerateContext()`：`GET /student/questions/generate/context`；
- `generateQuestionsStream(payload, handlers)`：
  - 参考现有 `askChatStream`（`student.ts` 约 444 行）使用 `fetch('/api/v1/student/questions/generate', {method:'POST', credentials:'include', headers:{'Content-Type':'application/json','X-CSRF-Token':getCookie('csrf_token')}, body: JSON.stringify(payload)})`；
  - `res.ok` 失败读取 JSON detail 抛错；
  - 读取 `ReadableStream`，按行解析 `data: `，遇到 `[DONE]` 停止；按 `type` 分发 `onTraceStart`、`onNode`、`onResult`、`onError`；
- `listGenerateTraces()`、`getGenerateTrace(id)`。

Run: `cd d:\over2\frontend; npm run build` → 通过。

---

### Task 3.2: 可复用流程溯源组件 GenerateTrace.vue

**Files:**
- Create: `frontend/src/components/GenerateTrace.vue`

**实现要点：**
- Props：`nodes: GenerateNode[]`、`collapsible?: boolean`；
- 竖向步骤条：节点圆点 + 连接线，状态文字标签（等待中/执行中/通过/失败/跳过/重试），显示耗时 `duration_ms`；
- 节点摘要默认可见；点击展开明细：
  - RAG 节点渲染引用卡片（来源、摘录、相似度、混合分）；
  - 校验节点按 `checks` 列表渲染通过/失败/原因；
  - 沙箱节点展示通过用例数/失败原因；
  - 重试节点保留原 attempt 记录并标注“第 2 次尝试”。
- 仅使用 `theme.css` 主题变量（薄荷、棕、奶白、奶粉、深薄荷），无渐变、无 emoji、小圆角；响应式。

---

### Task 3.3: 智能出题页 Generate.vue、路由与侧栏入口

**Files:**
- Create: `frontend/src/views/student/Generate.vue`
- Modify: `frontend/src/router/index.ts`
- Modify: `frontend/src/views/student/Layout.vue`
- Modify: `frontend/src/components/NavIcon.vue`（增加 spark 图标，纯 SVG）

**实现要点：**
- 路由：学生 children 新增 `{ path: 'generate', name: 'generate', component: () => import('../views/student/Generate.vue') }`；侧栏新增 `{ path: '/student/generate', label: '智能出题', icon: 'spark' }`；`pageTitle` 自动来自菜单。
- 读取 `route.query`：`mode=example&base_question_id=` 或 `mode=request&kp_id=&course_id=` 或 `mode=weak&kp_id=`，自动切到对应模式并预选。
- 页面结构：
  1. 模式切换（按我的要求 / 例题变式 / 薄弱点出题）；
  2. 表单：方向下拉、知识点下拉（联动）、题型（概念/编程）、难度（自动/1~5）、数量（1~3）、补充要求（textarea ≤500 字）、变式维度多选（例题模式）、薄弱推荐列表（薄弱模式，来自 context 接口）；
  3. 生成按钮：点击后 `generating=true`，清空结果，接收 SSE `onTraceStart` / `onNode`（按节点替换或追加状态）/ `onResult` / `onError`，生成期间禁用重复提交，按钮 loading；`finally` 恢复并刷新历史；
  4. 实时流程区渲染 `<GenerateTrace :nodes="nodes" />`；
  5. 结果区：明确展示候选生命周期状态：
     - `校验通过（待人工审核）`：展示题型、难度、知识点、题干摘要与“等待管理员审核，发布后可作答”，不提供作答按钮；
     - `已发布`：提供「开始作答」按钮（代码题跳 `/student/code?question_id=`，概念题跳 `/student/learn/0?kp_id=`）；
     - `自动校验拒绝`：折叠列表显示拒绝原因；
     - 失败时显示失败节点与原因；
  6. 最近出题记录：页面加载时拉取最近 10 条，点击加载详情并展开 trace，显示生成成功/校验通过/人工审核通过/已发布/拒绝等状态、模式、时间，已发布题目提供作答入口。
- 视觉沿用现有 `.page-title`、卡片、按钮风格；遵守 `hide-decor` 偏好（装饰图使用 `aria-hidden="true"` 或不要引入多余装饰）。

---

### Task 3.4: 各页面出题入口

**Files:**
- Modify: `frontend/src/views/student/ProblemList.vue`（操作列增加「举一反三」按钮，跳转 `/student/generate?mode=example&base_question_id=<row.id>`；调整操作列宽度）
- Modify: `frontend/src/views/student/NodeLearn.vue`
  - 知识点卡片增加「AI 针对此知识点出题」→ `/student/generate?mode=request&course_id=<kp.course_id>&kp_id=<kp.id>`；
  - 每道练习题旁增加「举一反三」→ `/student/generate?mode=example&base_question_id=<q.id>`；
- Modify: `frontend/src/components/account/MistakePanel.vue`
  - 卡片头增加「针对薄弱点出题」→ `/student/generate?mode=weak`（若题目/复习项有 kp_id，可携带 `kp_id`）；
- Modify: `frontend/src/views/student/Profile.vue` 与 `frontend/src/views/student/Account.vue`（在薄弱知识点/学习名片区域增加「针对薄弱点出题」入口按钮）
- Modify: `backend/app/api/v1/student_extras.py`（错题本 `wrong_questions` 增加 `kp_id` 字段，方便入口携带知识点；同步更新 `tests/test_extras.py` 断言）

Run: `cd d:\over2\frontend; npm run build` → 通过。

---

### Task 3.5: 管理员审核页与导航

**Files:**
- Create: `frontend/src/views/admin/QuestionReview.vue`
- Modify: `frontend/src/api/admin.ts`（新增候选审核列表/详情/通过/拒绝/发布接口）
- Modify: `frontend/src/router/index.ts`（管理员路由 `/admin/question-review`）
- Modify: `frontend/src/views/admin/Layout.vue`（侧栏增加「出题审核」入口与页面标题）
- Modify: `frontend/src/views/admin/Questions.vue`（题目列表展示 `AI 生成` 来源标签与版本号）

**实现要点：**
- 审核页默认展示 `validated` 待审核队列，可按状态/方向筛选；
- 点击候选题打开详情：题干/选项/答案与解析或编程题签名/参考解/测试用例摘要、自动校验报告、RAG 引用、沙箱验证摘要、版本链与审核记录；
- 操作：通过（可填备注）、拒绝（必填原因）、发布（仅 `approved` 可用）；操作后刷新列表与状态标签；
- 管理员题库列表在标题旁展示 `AI 生成` 与 `v版本号`（若列表结构不同，以最小改动实现）。

Run: `cd d:\over2\frontend; npm run build` → 通过。

---

### Task 3.6: 阶段三验证与提交

Run: `cd d:\over2\frontend; npm run build`；浏览器实测：
1. 侧栏进入「智能出题」，按模式生成一道概念题：能看到节点逐步点亮、RAG 引用、校验明细、结果卡片显示“校验通过，等待人工审核”；
2. 用管理员账号进入「出题审核」，查看候选详情并依次执行通过、发布；学生端刷新历史记录显示“已发布”，并可跳转知识点页作答；
3. 题单/知识点页点击「举一反三」能带入母题参数；
4. 生成一道编程题（Python 方向）：沙箱验证节点显示通过用例数；管理员审核发布后可跳转在线 IDE 正常判分；
5. 触发失败场景（如无知识库依据或自动校验拒绝）：显示失败节点和原因，不进入审核队列、不发布；
6. 管理员拒绝候选后，学生端历史显示审核拒绝原因；发布新版本时题库版本号更新且旧版本仍可查；
7. 刷新后最近出题记录可回看完整 trace。

```bash
git add frontend/src/api/student.ts frontend/src/api/admin.ts frontend/src/components/GenerateTrace.vue frontend/src/components/NavIcon.vue frontend/src/views/student/Generate.vue frontend/src/views/admin/QuestionReview.vue frontend/src/views/admin/Questions.vue frontend/src/views/admin/Layout.vue frontend/src/router/index.ts frontend/src/views/student/Layout.vue frontend/src/views/student/ProblemList.vue frontend/src/views/student/NodeLearn.vue frontend/src/components/account/MistakePanel.vue frontend/src/views/student/Profile.vue frontend/src/views/student/Account.vue backend/app/api/v1/student_extras.py backend/tests/test_extras.py
git commit -m "feat(gen): 智能出题页、实时过程可视化、管理员审核页与各页面入口"
```

**阶段三完成提示：** 汇报浏览器验收结果，确认后进入阶段四。

---

## 阶段四：回归验收与文档收尾

### Task 4.1: 全量回归与安全验收

Run:
```bash
cd d:\over2\backend
pytest -q
python scripts/verify_security.py
cd d:\over2\frontend
npm run build
```
Expected: 后端全量测试全部通过（含新增 `test_question_gen.py`）、安全验收 11/11 PASS、前端构建成功。

浏览器最终验收：覆盖概念题、编程题、例题变式、薄弱点入口、失败场景、四态流转（生成成功→校验通过→人工审核通过→已发布）、审核拒绝、版本更新、刷新回看历史、题单/知识点作业检查。

### Task 4.2: 文档同步与推送

**Files:**
- Modify: `docs/2026-12-24-编程个性化学习平台-需求文档.md`（新增 V1.19 智能出题与过程可视化说明）
- Modify: `docs/plans/2027-01-02-question-generation.md`（执行进度）
- Modify: `docs/plans/2027-01-02-question-generation-design.md`（状态更新为已落地）

```bash
git add -A
git commit -m "docs: 智能出题与过程可视化需求与计划更新"
git -c http.sslVerify=false push origin main
```

---

## 验收命令汇总

```bash
cd d:\over2\backend
python scripts/migrate_v119_question_gen.py
pytest tests/test_question_gen.py -q
pytest -q
python scripts/verify_security.py

cd d:\over2\frontend
npm run build
```

## 风险与注意事项

- LLM 输出不稳定：所有生成必须走结构化解析与校验，失败只记录 trace，不把异常内容返回为学生可做题。
- 质量与发布风险：质量由结构化约束、独立校验、沙箱执行、查重、修复上限、人工审核、版本管理共同保证；自动校验通过只进入 `validated` 审核队列，不直接写入正式题库；只有管理员 `approved` 并 `published` 后才写入 `questions` 并对学生可见；保留 `source='ai'`、`generation_id`、`candidate_id`、`version` 与完整校验/审核 trace，版本快照不可变，管理员可追溯、更新版本与删除/下架。
- 代码题沙箱耗时：单次最多 3 道、测试用例数量适中、复用沙箱并发限制；SSE 超时与异常必须落库失败记录。
- C/C++ 与课程语言映射以线上 `courses.language` 为准；实现前检查四门核心课的 `code/language` 配置再定稿映射常量。
- 可视化只展示节点摘要、RAG 证据与校验结果，不泄露系统提示词、私有思维链和隐藏测试用例答案。

---

## 执行进度

- [x] 阶段一：数据模型与出题流水线骨架 — 已完成（2027-01-02）
  - `migrate_v119_question_gen.py` 已执行：`questions` 新增 `source/generation_id/candidate_id/version`，新建 `ai_question_generations`、`ai_question_candidates`。
  - 已实现 `services/question_gen/*`（请求校验、上下文解析、薄弱点推荐、trace、出题状态图骨架与 SSE 事件流）、`api/v1/question_gen.py`（上下文/SSE/历史记录）。
  - 验证：`pytest tests/test_question_gen.py -q` 8 passed；`pytest tests/test_question_gen.py tests/test_account.py -q` 14 passed；阶段一不写入正式题库，候选题状态为 `validated/rejected`。
- [x] 阶段二：质量门禁与人工审核闭环 — 已完成（2027-01-02）
  - 生成与校验：`prompts.py / generator.py` 结构化生成；`retriever.py` RAG 引用；`dedupe.py` 向量查重与数字变式识别；`question_guardian.py` 出题专用 Guardian；`validator.py` 结构/知识点/查重/变式/RAG/Guardian 门禁；`code_verifier.py` Python/C/C++ 沙箱参考解验证（≥3 用例且含边界用例）；`pipeline.py` 失败候选最多修复 1 次，最终保存 `validated/rejected` 快照。
  - 人工审核与发布：`review.py` 与 `admin_question_review.py` 实现待审核队列、详情（内容/校验报告/RAG/版本链）、approve/reject/publish；仅 `approved → published` 写入 `questions` 并标记 `source=ai/generation_id/candidate_id/version`；`create_next_version` 支持不可变版本链，新版本发布更新原题目的 `version/candidate_id`，旧版本快照保留。
  - 验证：`pytest tests/test_question_gen.py tests/test_question_review.py -q` 20 passed；关联模块回归（extras/sandbox/admin）通过。
- [x] 阶段三：前端可视化、审核页与入口 — 已完成（2027-01-02）
  - 学生端：`components/GenerateTrace.vue` 步骤时间线（状态/重试次数/耗时/可展开明细：RAG 引用、校验 checks、沙箱用例通过数、修复反馈）；`views/student/Generate.vue` 三模式表单、SSE 实时轨迹、结果四态卡片与自动拒绝原因、最近出题记录回看（显示人工审核拒绝原因）、仅已发布题目提供「去作答」；注册 `/student/generate` 与学生侧栏入口。
  - 管理员端：`views/admin/QuestionReview.vue` 状态与方向筛选（默认待人工审核）、详情弹窗（题目内容/自动校验报告/RAG 引用/智能体生成过程/版本链/审核记录）、审核通过（选填意见）/拒绝（必填原因）/发布；`admin/Questions.vue` 展示「AI 生成」来源与版本号；注册 `/admin/question-review` 与管理侧栏入口。
  - 各页面入口：题单/知识点练习题「举一反三」、知识点卡片「AI 出题」、错题本/学情画像/个人主页「薄弱点出题」；薄弱入口统一进入弱模式并使用 context 推荐，无需改动错题接口。
  - 后端补充：`admin_question_review.py` 详情返回 `generation/generation_trace/rag`；`question_gen.py` 学生历史候选返回 `review`（拒绝原因）；`test_question_review.py` 增加学生端拒绝原因下发断言。
  - 验证：`npm run build` 通过；`pytest tests/test_question_review.py tests/test_question_gen.py -q` 20 passed；浏览器验收 7 项通过：概念题实时过程+待审核（#108/#148→正式题 #577，学生刷新历史显示已发布并可跳转知识点页作答）；Python 编程题沙箱通过+发布（#110/#150→正式题 #578，沙箱参考解 4/4、IDE 正式判分 4/4）；审核拒绝原因管理员与学生端均可见（#149）；失败记录 #109 无候选题、不进入审核；例题入口预填母题 #218；题库展示 AI 生成 v2 且版本链 v1/v2 与旧版本均可查。
- [x] 阶段四：回归验收与文档收尾 — 已完成（2027-01-02）
  - 全量回归：`pytest -q` 133 passed；`python scripts/verify_security.py` 11/11 PASS；`npm run build` 通过。
  - 浏览器最终验收：概念题/编程题生成与过程可视化、四态流转、管理员审核发布、审核拒绝原因回传、失败场景无候选、例题变式预填、薄弱点入口、版本更新与旧版本可查、刷新回看历史、题单与知识点课后练习均通过；验收中修复薄弱点入口未自动带入推荐方向/知识点的问题（`Generate.vue` 在默认方向前优先匹配推荐列表，已验证进入 `/student/generate?mode=weak` 自动选中「数据结构 · 栈与队列」且可提交）。
  - 文档同步：需求文档新增 V1.19 说明，设计文档状态更新为已落地，计划文档执行进度全部勾选。
- [x] 阶段四后需求修订（2027-01-02，V1.20）— 已完成
  - 学生端校验通过/审核通过待发布/已发布候选支持「查看题目」预览（题干、选项或预置代码，不泄露答案/解析/参考解/隐藏用例）；是否入正式题库仍由管理员审核发布决定，仅已发布提供正式「去作答」。
  - 删除智能出题页顶部说明、状态流转提示与提交区限流/修复次数提示，仅保留阻断提交时的必要校验提示。
  - C++ 沙箱脚手架支持原生函数签名（顶层函数/class Solution）、int*/char* 指针数组、原地修改 mutate，自动补齐 bits/stdc++.h 与 using namespace std;；出题提示词补充 C/C++ args 用例、void mutate 与完整源码约束；真实生成 C 方向编程题「数组逆序与边界处理」首轮通过沙箱校验（候选 #260）。
  - 验证：`pytest -q` 137 passed；`npm run build` 通过；浏览器验证顶部冗余文案已移除、预览弹窗可查看题面、提交区无冗余提示；安全验收 11/11 PASS。
