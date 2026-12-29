"""V1.3 方案 A 验证：Planner 真实 BKT / Tutor 画像注入 / RAG 阈值 / Guardian 预筛。

用法：python scripts/verify_v13.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.models.course import Course, KnowledgePoint  # noqa: E402
from app.services.agents.guardian import _keyword_overlap  # noqa: E402
from app.services.agents.planner import build_path  # noqa: E402
from app.services.agents.tutor import _build_profile_hint  # noqa: E402
from app.services.rag.store import RAG_SIM_THRESHOLD, cosine_sim_from_distance  # noqa: E402

lines: list[str] = []


def log(s: str = "") -> None:
    print(s)
    lines.append(s)


def section_planner(db) -> bool:
    log("## 一、Planner 接入真实 BKT 掌握度")
    log("")
    course = db.query(Course).filter(Course.code == "python").first()
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).all()
    kp_ids = [k.id for k in kps]

    # 学生 A：全部掌握度 0
    mastery_a = {str(k): 0 for k in kp_ids}
    # 学生 B：全部掌握度 95
    mastery_b = {str(k): 95 for k in kp_ids}

    nodes_a = build_path(course.id, mastery_a)
    nodes_b = build_path(course.id, mastery_b)

    a_statuses = {n["status"] for n in nodes_a}
    b_statuses = {n["status"] for n in nodes_b}

    log(f"学生 A（全 0 掌握度）状态分布：{sorted(a_statuses)}")
    log(f"学生 B（全 95 掌握度）状态分布：{sorted(b_statuses)}")
    log(f"示例节点：{nodes_a[0]}")

    ok = ("pending" in a_statuses) and ("mastered" in b_statuses)
    log(f"结果：{'PASS' if ok else 'FAIL'} —— 两个学生路径状态分布{'不同' if ok else '相同'}")
    log("")
    return ok


def section_tutor_hint(db) -> bool:
    log("## 二、Tutor 画像注入（Top-3 薄弱知识点）")
    log("")
    course = db.query(Course).filter(Course.code == "python").first()
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).all()

    # 前 3 个知识点掌握度 10，其他 80
    mastery = {str(k.id): (10 if i < 3 else 80) for i, k in enumerate(kps)}
    hint = _build_profile_hint(mastery, course.id)

    log(f"注入 Prompt 片段：{hint[:200]}")

    # 应该包含薄弱知识点名称
    weak_names = [k.name for i, k in enumerate(kps) if i < 3]
    hit = all(name in hint for name in weak_names)
    log(f"薄弱知识点名称全部出现在画像提示中：{'PASS' if hit else 'FAIL'}")
    log("")
    return hit


def section_rag_threshold() -> bool:
    log("## 三、RAG 相似度阈值")
    log("")
    log(f"阈值 RAG_SIM_THRESHOLD = {RAG_SIM_THRESHOLD}")

    # 模拟 Chroma 返回的 distance
    sim_high = cosine_sim_from_distance(0.2)   # 距离小 → 相似度高
    sim_low = cosine_sim_from_distance(0.8)    # 距离大 → 相似度低
    log(f"距离 0.2 → 相似度 {sim_high:.3f}（应≥阈值）")
    log(f"距离 0.8 → 相似度 {sim_low:.3f}（应<阈值）")

    ok = (sim_high >= RAG_SIM_THRESHOLD) and (sim_low < RAG_SIM_THRESHOLD)
    log(f"结果：{'PASS' if ok else 'FAIL'}")
    log("")
    return ok


def section_guardian_prefilter() -> bool:
    log("## 四、Guardian 规则预筛（关键词覆盖）")
    log("")

    # 场景 1：草稿与片段完全无关
    chunks_unrelated = [{"content": "Python 列表推导式用于快速生成列表 [x for x in range(10)]"}]
    draft_unrelated = "今天天气不错，适合去公园散步。"
    overlap1 = _keyword_overlap(draft_unrelated, chunks_unrelated)
    log(f"无关草稿 overlap = {overlap1:.3f}（应为 0）")

    # 场景 2：草稿与片段相关
    chunks_related = [{"content": "Python 列表推导式用于快速生成列表 [x for x in range(10)]"}]
    draft_related = "列表推导式是 Python 中生成列表的简洁方式。"
    overlap2 = _keyword_overlap(draft_related, chunks_related)
    log(f"相关草稿 overlap = {overlap2:.3f}（应 > 0）")

    ok = (overlap1 == 0.0) and (overlap2 > 0.0)
    log(f"结果：{'PASS' if ok else 'FAIL'}")
    log("")
    return ok


def main() -> int:
    log("# V1.3 方案 A 机制验证报告")
    log("")
    db = SessionLocal()
    try:
        r1 = section_planner(db)
        r2 = section_tutor_hint(db)
        r3 = section_rag_threshold()
        r4 = section_guardian_prefilter()
    finally:
        db.close()

    log("## 总结")
    log(f"- Planner 真实 BKT：{'PASS' if r1 else 'FAIL'}")
    log(f"- Tutor 画像注入：{'PASS' if r2 else 'FAIL'}")
    log(f"- RAG 阈值拒答：   {'PASS' if r3 else 'FAIL'}")
    log(f"- Guardian 预筛：  {'PASS' if r4 else 'FAIL'}")

    out = Path(BACKEND_DIR).parent / "docs" / "2026-12-29-V1.3方案A验证报告.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    log(f"\n报告已写入：{out}")

    return 0 if all([r1, r2, r3, r4]) else 1


if __name__ == "__main__":
    sys.exit(main())
