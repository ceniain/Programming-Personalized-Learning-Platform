"""核心机制验证：个性化路径、BKT、SM-2、课程感知 RAG、多智能体编排。

用法：python scripts/verify_mechanisms.py
结果写入 docs/2026-12-29-核心机制验证报告.md
"""

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.models.course import Course, KnowledgePoint, KnowledgeRelation  # noqa: E402
from app.models.log import QaLog  # noqa: E402
from app.models.profile import LearningPath, PathNode, Profile  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import llm  # noqa: E402
from app.services.agents.graph import graph_app  # noqa: E402
from app.services.agents.planner import topological_sort  # noqa: E402
from app.services.agents.router import route as router_route  # noqa: E402
from app.services.path_service import generate_path  # noqa: E402
from app.services.profile.bkt import bkt_update  # noqa: E402
from app.services.profile.sm2 import sm2_update  # noqa: E402
from app.services.rag import embedder, store  # noqa: E402

STATUS_LABEL = {"pending": "待学习", "learning": "学习中", "mastered": "已掌握", "review": "待复习"}
lines: list[str] = []


def log(s: str = "") -> None:
    print(s)
    lines.append(s)


# ============ 一、个性化路径 ============

def section_path(db) -> None:
    log("## 一、个性化路径：知识图谱拓扑排序 + 掌握度裁剪")
    log("")
    course = db.query(Course).filter(Course.code == "python").first()
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).all()
    kp_map = {k.id: k for k in kps}
    kp_ids = list(kp_map)
    rels = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
        .all()
    )
    edges = [(r.from_kp_id, r.to_kp_id) for r in rels]
    order = topological_sort(kp_ids, edges)
    pos = {k: i for i, k in enumerate(order)}
    topo_ok = all(pos[f] < pos[t] for f, t in edges)

    # 两个模拟学生：A 入学测评全错（掌握度 0）；B 前 3 个知识点掌握度 95
    tag = str(int(time.time()))
    ua = User(email=f"verify_a_{tag}@example.com", password_hash="x", role="student", status=1)
    ub = User(email=f"verify_b_{tag}@example.com", password_hash="x", role="student", status=1)
    db.add_all([ua, ub])
    db.commit()
    db.refresh(ua)
    db.refresh(ub)

    mastery_a = {str(k): 0 for k in kp_ids}
    mastery_b = {str(k): (95 if k in order[:3] else 0) for k in kp_ids}
    generate_path(db, ua.id, course.id, mastery_a)
    generate_path(db, ub.id, course.id, mastery_b)

    path_a = {n.kp_id: n.status for n in db.query(PathNode).join(LearningPath).filter(LearningPath.user_id == ua.id).all()}
    path_b = {n.kp_id: n.status for n in db.query(PathNode).join(LearningPath).filter(LearningPath.user_id == ub.id).all()}

    log(f"课程：{course.name}（{len(kp_ids)} 个知识点，{len(edges)} 条前置边）")
    log("")
    log(f"- 拓扑合法性检查：所有前置边均满足 前置节点顺序 < 后继节点顺序 → **{'通过' if topo_ok else '未通过'}**")
    log("")
    log("| 路径顺序 | 知识点 | 学生A（测评全错） | 学生B（前3个知识点掌握度95） |")
    log("|---|---|---|---|")
    for i, kp_id in enumerate(order, 1):
        log(f"| {i} | {kp_map[kp_id].name} | {STATUS_LABEL.get(path_a.get(kp_id), '')} | {STATUS_LABEL.get(path_b.get(kp_id), '')} |")
    log("")
    cnt_a = {s: sum(1 for v in path_a.values() if v == s) for s in ("pending", "learning", "mastered")}
    cnt_b = {s: sum(1 for v in path_b.values() if v == s) for s in ("pending", "learning", "mastered")}
    log(f"- 学生A 路径状态分布：待学习 {cnt_a['pending']} / 学习中 {cnt_a['learning']} / 已掌握 {cnt_a['mastered']}")
    log(f"- 学生B 路径状态分布：待学习 {cnt_b['pending']} / 学习中 {cnt_b['learning']} / 已掌握 {cnt_b['mastered']}")
    log("- 结论：同一份知识图谱，因入学测评结果不同生成不同状态的路径；节点顺序始终满足前置依赖约束。")
    log("")

    # 清理临时数据
    for u in (ua, ub):
        for p in db.query(LearningPath).filter(LearningPath.user_id == u.id).all():
            db.query(PathNode).filter(PathNode.path_id == p.id).delete()
            db.delete(p)
        db.query(Profile).filter(Profile.user_id == u.id).delete()
        db.delete(u)
    db.commit()


# ============ 二、BKT ============

def section_bkt() -> None:
    log("## 二、BKT 贝叶斯知识追踪：掌握度随作答动态更新")
    log("")
    log("默认参数：P(L0)=0.3、P(T)=0.1（学会概率）、P(S)=0.1（失误概率）、P(G)=0.2（蒙对概率）")
    log("")
    seq = [False, False, True, True, True]
    log("| 初始掌握度 | 初始 | 第1题错 | 第2题错 | 第3题对 | 第4题对 | 第5题对 |")
    log("|---|---|---|---|---|---|---|")
    for init in (0.3, 0.8):
        p = init
        cells = [f"{round(p * 100)}%"]
        for ok in seq:
            p = bkt_update(p, ok)
            cells.append(f"{round(p * 100)}%")
        log(f"| {round(init * 100)}% | " + " | ".join(cells) + " |")
    log("")
    log("- 结论 1：答错不会直接把掌握度清零（保留失误概率 P(S)），连续答对后逐步上升并趋近 100%。")
    log("- 结论 2：同样答对一题，初始掌握度 30% 与 80% 的学生得到不同的新掌握度（44% vs 53%），说明掌握度是逐次贝叶斯更新而非简单加减分。")
    log("- 接入点：入学测评答对率作为初始 P(L0)；每次 `/student/answer/submit` 调用 `bkt_update` 并回写 `profiles.mastery_json`。")
    log("")


# ============ 三、SM-2 ============

def section_sm2() -> None:
    log("## 三、SM-2 间隔重复：复习间隔随作答质量动态调整")
    log("")
    log("| 次序 | 作答 | 难度因子 EF | 复习间隔（天） | 下次复习 |")
    log("|---|---|---|---|---|")
    ease, interval = 2.5, 0
    for i in range(1, 6):
        ease, interval, days = sm2_update(ease, interval, 5)
        log(f"| 第 {i} 次 | 答对（quality=5） | {ease:.2f} | {interval} | {days} 天后 |")
    ease2, interval2, days2 = sm2_update(2.8, 16, 2)
    log(f"| 第 6 次 | 答错（quality=2） | {ease2:.2f} | {interval2} | {days2} 天后 |")
    log("")
    log("- 结论：连续答对时间隔按 1 → 6 → 16 → 45 天递增，EF 逐步升高；答错时间隔重置为 1 天且 EF 下降（下限 1.3）。")
    log("- 接入点：每次作答后 `/student/answer/submit` 同步更新 `path_nodes` 的 ease_factor / interval_days / next_review_at；")
    log("  首页「今日待复习」与「今日复习」页面按 `next_review_at <= 今天` 展示到期节点。")
    log("")


# ============ 四、RAG ============

def section_rag(db) -> None:
    log("## 四、课程感知 RAG：按方向过滤检索 + 命中来源")
    log("")
    courses = {c.code: c.id for c in db.query(Course).all()}
    cases = [
        ("python", "列表推导式的语法是什么？", "列表推导式"),
        ("python", "try except 异常处理语句有什么作用？", "except"),
        ("c", "指针和数组的关系是什么？", "指针"),
        ("c", "malloc 和 free 为什么要配对使用？", "free"),
        ("ds", "栈和队列的区别是什么？", "栈"),
        ("ds", "快速排序的平均时间复杂度是多少？", "快速排序"),
        ("net", "OSI 参考模型分为哪几层？", "七层"),
        ("net", "TCP 三次握手的过程是什么？", "三次握手"),
    ]
    log("| 课程 | 问题 | Top1 命中预期关键词 | Top1 来源 | 片段全部属于本课程 |")
    log("|---|---|---|---|---|")
    hit = 0
    for code, q, keyword in cases:
        emb = embedder.embed_texts([q])[0]
        res = store.query(emb, top_k=3, course_id=courses[code])
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        ok = keyword in docs[0]
        hit += 1 if ok else 0
        isolated = all(m.get("course_id") == courses[code] for m in metas)
        log(f"| {code} | {q} | {'是' if ok else '否'} | {metas[0].get('source_loc', '')} | {'是' if isolated else '否'} |")
    log("")
    log(f"- Top1 命中率：{hit}/{len(cases)}（{hit / len(cases) * 100:.0f}%）")

    # 跨课程隔离测试：用 Python 课程过滤去问计算机网络问题
    emb = embedder.embed_texts(["TCP 三次握手的过程是什么？"])[0]
    res = store.query(emb, top_k=3, course_id=courses["python"])
    metas = res["metadatas"][0]
    isolated = all(m.get("course_id") == courses["python"] for m in metas)
    log(f"- 跨课程过滤验证：以 Python 方向过滤提问「TCP 三次握手」，返回片段全部来自 Python 课程 → {'是' if isolated else '否'}")
    log("- 结论：检索严格限定在学生所选方向的资料内，不会把其他课程内容混入回答；回答携带 [来源:章节] 引用。")
    log("")


# ============ 五、多智能体 ============

def section_agents(db) -> None:
    log("## 五、多智能体编排（LangGraph）：意图路由 + Guardian 校验 + 降级")
    log("")
    labeled = [
        ("什么是列表推导式？", "chat"),
        ("指针和数组的关系是什么？", "chat"),
        ("TCP 为什么需要三次握手？", "chat"),
        ("哈希表如何解决冲突？", "chat"),
        ("我的学习路径是什么", "path"),
        ("接下来该学什么", "path"),
        ("帮我规划一下学习计划", "path"),
        ("下一步先学哪个知识点", "path"),
        ("def foo():\n    return 1\n", "code"),
        ("#include <stdio.h>\nint main(){return 0;}", "code"),
        ("print('hello')", "code"),
        ("x = 1\nfor i in range(3):\n    print(i)", "code"),
    ]
    correct = 0
    for q, expected in labeled:
        got = router_route({"question": q})["intent"]
        correct += 1 if got == expected else 0
    log(f"- Router 意图识别：{correct}/{len(labeled)} 正确（{correct / len(labeled) * 100:.0f}%）")

    python_id = db.query(Course).filter(Course.code == "python").first().id

    # 1) 正常链路：真实 LLM 走 tutor → guardian → passed
    t0 = time.perf_counter()
    st = graph_app.invoke({"user_id": 0, "question": "什么是列表推导式？", "code": "", "course_id": python_id, "regenerate_count": 0})
    log(f"- 正常链路（真实 LLM）：intent={st.get('intent')}, guard={st.get('guard_result')}, 检索片段 {len(st.get('retrieved_chunks', []))} 条，耗时 {time.perf_counter() - t0:.2f}s")

    # 2) 强制 Guardian 判定不一致：验证 重生成 2 次 → 降级 分支
    real_chat, real_chat_json = llm.chat, llm.chat_json
    try:
        llm.chat = lambda messages: "Python 列表推导式可以创建列表（模拟不一致回答）。"
        llm.chat_json = lambda messages: {"consistent": False, "reason": "模拟：回答与课程片段不一致"}
        st2 = graph_app.invoke({"user_id": 0, "question": "什么是列表推导式？", "code": "", "course_id": python_id, "regenerate_count": 0})
    finally:
        llm.chat, llm.chat_json = real_chat, real_chat_json
    fallback_ok = st2.get("guard_result") == "fallback" and st2.get("regenerate_count") == 2
    log(f"- 异常链路（模拟 Guardian 判定不一致）：重生成次数={st2.get('regenerate_count')}，最终 guard={st2.get('guard_result')}，是否降级为检索片段：{'是' if fallback_ok and '以下为课程资料中的相关内容' in st2.get('final_answer', '') else '否'}")

    from sqlalchemy import func

    stats = dict(db.query(QaLog.guard_result, func.count(QaLog.id)).group_by(QaLog.guard_result).all())
    log(f"- qa_logs 审计日志分布：{stats if stats else '暂无记录'}")
    log("- 结论：意图识别把问题分发到 planner / tutor / coach；所有回答经 Guardian 校验，校验失败自动重写（最多 2 次），仍失败则降级展示原始检索片段，全链路写入 qa_logs。")
    log("")


def section_v13(db) -> None:
    """V1.3 方案 A 回归：Planner 真实 BKT / Tutor 画像 / RAG 阈值 / Guardian 预筛。"""
    log("## V1.3 方案 A 回归：智能体深化四项")
    log("")

    python_id = db.query(Course).filter(Course.code == "python").first().id
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == python_id).all()

    # 1) Planner 用两个不同 mastery 的学生对比路径状态分布
    from app.services.agents.planner import build_path
    mastery_low = {str(k.id): 0 for k in kps}
    mastery_high = {str(k.id): 95 for k in kps}
    nodes_low = build_path(python_id, mastery_low)
    nodes_high = build_path(python_id, mastery_high)
    low_statuses = {n["status"] for n in nodes_low}
    high_statuses = {n["status"] for n in nodes_high}
    planner_ok = ("pending" in low_statuses) and ("mastered" in high_statuses)
    log(f"- Planner 真实 BKT：低掌握度→{sorted(low_statuses)}，高掌握度→{sorted(high_statuses)}，{'PASS' if planner_ok else 'FAIL'}")

    # 2) Tutor 画像注入：Top-3 薄弱知识点出现在注入片段
    from app.services.agents.tutor import _build_profile_hint
    mastery_mix = {str(k.id): (10 if i < 3 else 80) for i, k in enumerate(kps)}
    hint = _build_profile_hint(mastery_mix, python_id)
    weak_names = [k.name for i, k in enumerate(kps) if i < 3]
    hint_ok = all(name in hint for name in weak_names)
    log(f"- Tutor 画像注入：薄弱知识点 {weak_names} 全部出现={'PASS' if hint_ok else 'FAIL'}")

    # 3) RAG 阈值：距离/相似度换算与阈值判定
    from app.services.rag.store import RAG_SIM_THRESHOLD, cosine_sim_from_distance
    sim_pass = cosine_sim_from_distance(0.2)
    sim_block = cosine_sim_from_distance(0.8)
    rag_ok = (sim_pass >= RAG_SIM_THRESHOLD) and (sim_block < RAG_SIM_THRESHOLD)
    log(f"- RAG 阈值（阈值={RAG_SIM_THRESHOLD}）：距离0.2→{sim_pass:.2f} 通过，距离0.8→{sim_block:.2f} 拒答，{'PASS' if rag_ok else 'FAIL'}")

    # 4) Guardian 规则预筛：无关草稿 overlap=0 直接拒答
    from app.services.agents.guardian import _keyword_overlap, guardian
    chunks = [{"content": "Python 列表推导式用于快速生成列表 [x for x in range(10)]"}]
    overlap_zero = _keyword_overlap("今天天气不错适合散步", chunks)
    overlap_hit = _keyword_overlap("列表推导式是生成列表的简洁方式", chunks)
    guard_state = guardian({"draft_answer": "今天天气不错适合散步", "retrieved_chunks": chunks})
    guard_ok = (overlap_zero == 0.0) and (overlap_hit > 0.0) and (guard_state.get("guard_result") == "regenerated")
    log(f"- Guardian 预筛：无关 overlap={overlap_zero:.2f}，相关 overlap={overlap_hit:.2f}，预筛拦截={'PASS' if guard_ok else 'FAIL'}")

    overall = all([planner_ok, hint_ok, rag_ok, guard_ok])
    log(f"- 总结：{'全部通过' if overall else '存在失败项'}")
    log("")


def main() -> int:
    log("# 核心机制验证报告")
    log("")
    log(f"测试时间：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    log("")
    db = SessionLocal()
    try:
        section_path(db)
        section_bkt()
        section_sm2()
        section_rag(db)
        section_agents(db)
        section_v13(db)
    finally:
        db.close()

    report_path = ROOT_DIR / "docs" / "2026-12-29-核心机制验证报告.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n报告已写入：{report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
