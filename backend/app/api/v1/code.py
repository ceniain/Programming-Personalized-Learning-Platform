"""代码运行接口：沙箱执行 + Coach 讲解 + AI 错误分析 + 回写 code_runs。"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models.log import CodeRun
from app.models.question import Question
from app.models.user import User
from app.services import llm
from app.services.agents.prompts import COACH_SYSTEM
from app.services.sandbox import executor

router = APIRouter(prefix="/code", tags=["代码运行"])

ALLOWED_LANGS = {"python", "python3", "c", "cpp", "java", "javascript", "typescript", "csharp"}


def _enforce_rate(key: str, limit: int, request: Request, db: Session, user_id: int) -> None:
    count = limiter.incr(f"rl:{key}:{user_id}", 60)
    if count > limit:
        write_audit(
            db,
            actor_id=user_id,
            action="rate_limited",
            target_type="api",
            detail={"api": key},
            ip=(request.client.host if request.client else None),
        )
        raise HTTPException(429, detail="请求过于频繁，请稍后再试", headers={"Retry-After": "60"})


def _check_language(language: str) -> None:
    if language not in ALLOWED_LANGS:
        raise HTTPException(400, detail=f"不支持的语言：{language}")


def _check_cases(cases: list[dict] | None) -> None:
    for i, c in enumerate(cases or []):
        if not isinstance(c, dict):
            raise HTTPException(400, detail=f"第 {i + 1} 条测试用例格式不正确")
        for key in ("input", "expected"):
            if len(str(c.get(key, ""))) > 2000:
                raise HTTPException(400, detail=f"第 {i + 1} 条测试用例过长")


class RunRequest(BaseModel):
    language: str = Field(..., max_length=16)
    code: str = Field(..., min_length=1, max_length=30000)
    test_cases: list[dict] | None = Field(default=None, max_length=100)
    exercise_id: int | None = None
    stdin: str | None = Field(default=None, max_length=10000)  # 自定义输入（自由运行时喂给程序，供学生自行调试判断）


def _coach_explain(code: str, result: dict, language: str) -> str:
    stderr = result.get("stderr", "")
    stdout = result.get("stdout", "")
    messages = [
        {"role": "system", "content": COACH_SYSTEM},
        {"role": "user", "content": f"学生代码（{language}）：\n{code}\n\n标准输出：\n{stdout}\n\n错误输出：\n{stderr}\n\n请给出错误原因、修复建议、相关知识点"},
    ]
    try:
        return llm.chat(messages)
    except Exception:
        return f"运行出错：{stderr}" if stderr else "运行出错，请检查代码。"


@router.post("/run")
def run(body: RunRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _enforce_rate("code_run", settings.CODE_RUN_PER_MINUTE, request, db, user.id)
    _check_language(body.language)
    _check_cases(body.test_cases)
    client_ip = request.client.host if request.client else None
    suspicious_flags: list[str] = []
    if body.language in ("python", "python3"):
        from app.services.sandbox.audit_code import detect_suspicious_code

        suspicious_flags = detect_suspicious_code(body.code)
        if suspicious_flags and settings.SANDBOX_BLOCK_SUSPICIOUS:
            write_audit(
                db,
                actor_id=user.id,
                action="code_blocked",
                target_type="code_run",
                detail={"flags": suspicious_flags[:10], "language": body.language},
                ip=client_ip,
            )
            raise HTTPException(400, detail="检测到危险的系统或网络调用，已阻止执行")
    result = executor.run_code(body.language, body.code, body.test_cases, stdin=body.stdin)
    passed = result.get("passed")  # True / False / None（自由运行不判对错）

    feedback = ""
    if result.get("stderr") or passed is False:
        feedback = _coach_explain(body.code, result, body.language)

    # V1.13 过程性学习行为分析：对比最近 2 小时内同一用户+题目+语言的上一次运行
    from app.services.behavior import (
        behavior_payload,
        classify_behavior,
        classify_error,
        code_diff_span,
    )

    now = datetime.now()
    prev = (
        db.query(CodeRun)
        .filter(
            CodeRun.user_id == user.id,
            CodeRun.exercise_id == body.exercise_id,
            CodeRun.language == body.language,
            CodeRun.created_at >= now - timedelta(hours=2),
        )
        .order_by(CodeRun.id.desc())
        .first()
    )
    run_seq = (prev.run_seq or 1) + 1 if prev else 1
    diff_span = code_diff_span(prev.code, body.code) if prev else None
    elapsed_sec = (now - prev.created_at).total_seconds() if prev and prev.created_at else None
    error_type = classify_error(
        result.get("stderr"), bool(result.get("compile_error")), passed, result.get("mode", "free")
    )
    passed_flag = None if passed is None else (1 if passed else 0)
    behavior_type = classify_behavior(
        run_seq,
        diff_span,
        elapsed_sec,
        error_type,
        passed_flag,
        prev_error_type=prev.error_type if prev else None,
    )

    run = CodeRun(
        user_id=user.id,
        exercise_id=body.exercise_id,
        language=body.language,
        code=body.code,
        stdout=result.get("stdout"),
        stderr=result.get("stderr"),
        passed=passed_flag,
        coach_feedback=feedback,
        stdin=body.stdin,
        error_type=error_type,
        run_seq=run_seq,
        diff_span=diff_span,
        elapsed_sec=elapsed_sec,
        behavior_type=behavior_type,
    )
    db.add(run)
    db.commit()

    # V1.15 安全审计：记录命中危险调用但未达阻断条件（或阻断关闭）的代码
    if suspicious_flags:
        write_audit(
            db,
            actor_id=user.id,
            action="code_suspicious",
            target_type="code_run",
            target_id=run.id,
            detail={"flags": suspicious_flags[:10], "language": body.language},
            ip=client_ip,
        )

    return {
        **result,
        "coach_feedback": feedback,
        "behavior": behavior_payload(behavior_type, run_seq, diff_span, elapsed_sec),
    }


class AnalyzeRequest(BaseModel):
    language: str = Field(..., max_length=16)
    code: str = Field(..., min_length=1, max_length=30000)
    stderr: str | None = Field(default=None, max_length=10000)
    stdout: str | None = Field(default=None, max_length=10000)
    question_id: int | None = None
    cases: list[dict] | None = Field(default=None, max_length=100)  # 判分未通过的用例明细


@router.post("/analyze")
def analyze(
    body: AnalyzeRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """AI 错误分析（多智能体链路 Router → Coach → Guardian）：返回原因、修复建议、知识点与链路信息。"""
    from app.services.agents.analyze import analyze_code_error
    from app.services.behavior import behavior_payload

    _enforce_rate("code_analyze", settings.CODE_ANALYZE_PER_MINUTE, request, db, user.id)
    _check_language(body.language)
    _check_cases(body.cases)

    parts: list[str] = []
    course_id = None
    if body.question_id:
        q = db.get(Question, body.question_id)
        if q is not None:
            course_id = q.course_id
            parts.append(f"题目：{q.stem}")
    parts.append(f"学生代码（{body.language}）：\n{body.code}")
    if body.stdout:
        parts.append(f"标准输出：\n{body.stdout}")
    if body.stderr:
        parts.append(f"错误输出：\n{body.stderr}")
    if body.cases:
        lines = []
        for i, c in enumerate(body.cases):
            if c.get("passed"):
                continue
            lines.append(f"用例{i + 1}：期望 {c.get('expected')}，实际 {c.get('error') or c.get('got')}")
        if lines:
            parts.append("未通过的测试用例：\n" + "\n".join(lines))
    parts.append("请分析错误原因（或未通过原因）、给出修复思路（不要直接贴完整答案）、并指出相关知识点。")

    latest = (
        db.query(CodeRun)
        .filter(CodeRun.user_id == user.id)
        .order_by(CodeRun.id.desc())
        .first()
    )
    behavior_type = latest.behavior_type if latest else None
    res = analyze_code_error(
        code=body.code,
        question="\n\n".join(parts),
        course_id=course_id,
        language=body.language,
        behavior_type=behavior_type,
    )
    res["behavior"] = (
        behavior_payload(behavior_type, latest.run_seq, latest.diff_span, latest.elapsed_sec) if latest else None
    )
    return res
