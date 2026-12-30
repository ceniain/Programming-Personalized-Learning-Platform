"""代码运行接口：沙箱执行 + Coach 讲解 + AI 错误分析 + 回写 code_runs。"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.log import CodeRun
from app.models.question import Question
from app.models.user import User
from app.services import llm
from app.services.agents.prompts import COACH_SYSTEM
from app.services.sandbox import executor

router = APIRouter(prefix="/code", tags=["代码运行"])


class RunRequest(BaseModel):
    language: str
    code: str
    test_cases: list[dict] | None = None
    exercise_id: int | None = None
    stdin: str | None = None  # 自定义输入（自由运行时喂给程序，供学生自行调试判断）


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
def run(body: RunRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = executor.run_code(body.language, body.code, body.test_cases, stdin=body.stdin)
    passed = result.get("passed")  # True / False / None（自由运行不判对错）

    feedback = ""
    if result.get("stderr") or passed is False:
        feedback = _coach_explain(body.code, result, body.language)

    run = CodeRun(
        user_id=user.id,
        exercise_id=body.exercise_id,
        language=body.language,
        code=body.code,
        stdout=result.get("stdout"),
        stderr=result.get("stderr"),
        passed=None if passed is None else (1 if passed else 0),
        coach_feedback=feedback,
    )
    db.add(run)
    db.commit()

    return {**result, "coach_feedback": feedback}


class AnalyzeRequest(BaseModel):
    language: str
    code: str
    stderr: str | None = None
    stdout: str | None = None
    question_id: int | None = None
    cases: list[dict] | None = None  # 判分未通过的用例明细


@router.post("/analyze")
def analyze(
    body: AnalyzeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """AI 错误分析（多智能体链路 Router → Coach → Guardian）：返回原因、修复建议、知识点与链路信息。"""
    from app.services.agents.analyze import analyze_code_error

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

    return analyze_code_error(code=body.code, question="\n\n".join(parts), course_id=course_id)
