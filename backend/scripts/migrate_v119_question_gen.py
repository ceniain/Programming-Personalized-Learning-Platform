"""V1.19 迁移：智能出题生成记录、候选题版本快照与题目来源/版本字段。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from app.db.session import engine
from app.models.question_generation import QuestionCandidate, QuestionGeneration

QUESTION_COLUMNS = [
    ("source", "ALTER TABLE questions ADD COLUMN source VARCHAR(16) NOT NULL DEFAULT 'bank'"),
    ("generation_id", "ALTER TABLE questions ADD COLUMN generation_id BIGINT NULL"),
    ("candidate_id", "ALTER TABLE questions ADD COLUMN candidate_id BIGINT NULL"),
    ("version", "ALTER TABLE questions ADD COLUMN version INT NOT NULL DEFAULT 1"),
]


def main() -> None:
    with engine.begin() as conn:
        rows = conn.execute(text("SHOW COLUMNS FROM questions")).fetchall()
        existing = {r[0] for r in rows}
        for col, ddl in QUESTION_COLUMNS:
            if col not in existing:
                conn.execute(text(ddl))
                print(f"questions.{col} added")
    QuestionGeneration.__table__.create(bind=engine, checkfirst=True)
    QuestionCandidate.__table__.create(bind=engine, checkfirst=True)
    print("question generation schema ready")


if __name__ == "__main__":
    main()
