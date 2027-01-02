"""智能出题请求模型与校验。"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

VARIANT_AXES = ("data", "scenario", "reverse", "harder", "easier")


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

    @model_validator(mode="after")
    def check_mode_requirements(self):
        if self.user_request is not None:
            self.user_request = self.user_request.strip() or None
        if self.mode == "request" and self.kp_id is None:
            raise ValueError("按我的要求出题需要选择知识点")
        if self.mode == "example" and self.base_question_id is None:
            raise ValueError("例题变式需要指定母题")
        if self.mode == "weak" and self.kp_id is None and not self.weak_kp_ids:
            raise ValueError("薄弱点出题需要至少选择一个知识点")
        return self
