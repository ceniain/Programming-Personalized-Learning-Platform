"""代码运行接口：沙箱执行 + Coach 讲解 + 回写 code_runs。"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.log import CodeRun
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
    result = executor.run_code(body.language, body.code, body.test_cases)

    feedback = ""
    if result.get("stderr") or not result.get("passed"):
        feedback = _coach_explain(body.code, result, body.language)

    run = CodeRun(
        user_id=user.id,
        exercise_id=body.exercise_id,
        language=body.language,
        code=body.code,
        stdout=result.get("stdout"),
        stderr=result.get("stderr"),
        passed=1 if result.get("passed") else 0,
        coach_feedback=feedback,
    )
    db.add(run)
    db.commit()

    return {**result, "coach_feedback": feedback}
