"""对话式学习计划（V1.12）：约束解析 + 按天排程 + 临时计划持久化。

流程：从学生问题中解析考试目标知识点 / 天数 / 每日时长（规则优先，LLM 兜底，最后默认值），
再结合知识图谱前置关系与 BKT 掌握度生成按天分配的学习计划，写入 temp_plans 表。
"""

import json
import re

from sqlalchemy.orm import Session

from app.models.course import KnowledgePoint, KnowledgeRelation
from app.models.temp_plan import TempPlan
from app.services.agents.path_utils import (
    MASTERED_THRESHOLD,
    REMEDIAL_THRESHOLD,
    topological_sort,
)

DEFAULT_DAYS = 7
DEFAULT_MINUTES = 60
MAX_DAYS = 30
MIN_MINUTES = 15
MAX_MINUTES = 600
KP_MINUTES = {1: 25, 2: 35, 3: 45}
MAX_KPS = 12

_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
# 常见口语别名 → 课程知识点名称（仅在该课程存在对应知识点时生效）
_ALIASES = {
    "链表": ["线性表", "链表"],
    "数组": ["数组", "列表"],
    "列表": ["列表"],
    "栈": ["栈与队列"],
    "队列": ["栈与队列"],
    "树": ["树"],
    "图": ["图"],
}


def parse_days(text: str) -> int | None:
    text = text or ""
    if "后天" in text:
        return 2
    if "明天" in text:
        return 1
    m = re.search(r"(\d+)\s*天", text)
    if m:
        return max(1, min(MAX_DAYS, int(m.group(1))))
    m = re.search(r"(\d+)\s*周", text)
    if m:
        return max(1, min(MAX_DAYS, int(m.group(1)) * 7))
    m = re.search(r"([一二两三四五六七八九十])\s*天", text)
    if m:
        return max(1, min(MAX_DAYS, _CN_NUM.get(m.group(1), 1)))
    m = re.search(r"([一二两三四五六七八九十])\s*周", text)
    if m:
        return max(1, min(MAX_DAYS, _CN_NUM.get(m.group(1), 1) * 7))
    if "下周" in text or "一周" in text or "一星期" in text:
        return 7
    if "两周" in text or "半个月" in text:
        return 14
    return None


def parse_daily_minutes(text: str) -> int | None:
    text = text or ""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:个)?\s*小时", text)
    if m:
        return int(max(MIN_MINUTES, min(MAX_MINUTES, round(float(m.group(1)) * 60))))
    m = re.search(r"(\d+)\s*分钟", text)
    if m:
        return int(max(MIN_MINUTES, min(MAX_MINUTES, int(m.group(1)))))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:个)?\s*h\b", text, re.IGNORECASE)
    if m:
        return int(max(MIN_MINUTES, min(MAX_MINUTES, round(float(m.group(1)) * 60))))
    return None


def match_target_kps(text: str, kps: list[KnowledgePoint]) -> list[KnowledgePoint]:
    """把问题文本里的知识点名称/别名匹配到当前课程知识点。"""
    text = text or ""
    matched: list[KnowledgePoint] = []
    for kp in kps:
        name = kp.name or ""
        hit = bool(name) and name in text
        if not hit:
            # 名称拆分（如「栈与队列」拆成「栈」「队列」）
            parts = [p for p in re.split(r"[与和、/（）()\s]+", name) if len(p) >= 2]
            hit = any(p in text for p in parts)
        if not hit:
            for alias, names in _ALIASES.items():
                if alias in text and name in names:
                    hit = True
                    break
        if hit:
            matched.append(kp)
    return matched


def _llm_extract(question: str, kps: list[KnowledgePoint]) -> dict:
    """规则无法识别目标知识点时，调用轻量 LLM 抽取约束（失败由调用方兜底）。"""
    from app.services import llm

    names = "、".join(k.name for k in kps)
    messages = [
        {
            "role": "system",
            "content": (
                "你是学习计划约束抽取器。根据学生的话抽取：目标知识点（只能从给定列表中选择）、"
                "计划天数 days（1~30 整数）、每天分钟数 daily_minutes（15~600 整数）。"
                '只输出 JSON：{"targets": ["知识点名称"], "days": 7, "daily_minutes": 60}'
            ),
        },
        {"role": "user", "content": f"课程知识点列表：{names}\n学生的话：{question}"},
    ]
    data = llm.chat_json(messages)
    return data if isinstance(data, dict) else {}


def extract_constraints(question: str, course_id: int) -> dict:
    """解析约束：返回 {days, daily_minutes, target_kp_ids, source}。"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
    finally:
        db.close()

    text = question or ""
    days = parse_days(text)
    daily = parse_daily_minutes(text)
    targets = match_target_kps(text, kps)
    source = "rule" if targets else "default"

    if not targets and kps:
        try:
            data = _llm_extract(text, kps)
            names = [str(n).strip() for n in (data.get("targets") or []) if str(n).strip()]
            kp_map = {k.name: k for k in kps}
            picked: list[KnowledgePoint] = []
            for n in names:
                kp = kp_map.get(n)
                if kp is None:
                    kp = next((k for k in kps if n in k.name or k.name in n), None)
                if kp is not None and kp not in picked:
                    picked.append(kp)
            if picked:
                targets = picked
                source = "llm"
            if days is None and data.get("days"):
                try:
                    days = max(1, min(MAX_DAYS, int(data["days"])))
                except (TypeError, ValueError):
                    pass
            if daily is None and data.get("daily_minutes"):
                try:
                    daily = max(MIN_MINUTES, min(MAX_MINUTES, int(data["daily_minutes"])))
                except (TypeError, ValueError):
                    pass
        except Exception:
            pass

    return {
        "days": days or DEFAULT_DAYS,
        "daily_minutes": daily or DEFAULT_MINUTES,
        "target_kp_ids": [k.id for k in targets],
        "source": source,
    }


def _ancestors(target_ids: list[int], edges: list[tuple[int, int]]) -> set[int]:
    """回溯目标知识点的所有前置（edges: from 是 to 的前置）。"""
    prereq: dict[int, list[int]] = {}
    for f, t in edges:
        prereq.setdefault(t, []).append(f)
    needed = set(target_ids)
    stack = list(target_ids)
    while stack:
        cur = stack.pop()
        for p in prereq.get(cur, []):
            if p not in needed:
                needed.add(p)
                stack.append(p)
    return needed


def build_temp_plan(
    course_id: int,
    mastery: dict[str, int],
    target_kp_ids: list[int],
    days: int,
    daily_minutes: int,
) -> dict:
    """按目标 + 图谱前置 + 掌握度生成按天计划（纯算法，不落库）。"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
        kp_map = {k.id: k for k in kps}
        kp_ids = [k.id for k in kps]
        rels = (
            db.query(KnowledgeRelation)
            .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
            .all()
        )
        edges = [(r.from_kp_id, r.to_kp_id) for r in rels]
    finally:
        db.close()

    order = topological_sort(kp_ids, edges)
    target_set = {kid for kid in target_kp_ids if kid in kp_map}

    if target_set:
        needed = _ancestors(list(target_set), edges)
        selected = [kid for kid in order if kid in needed]
    else:
        # 未指定目标：优先薄弱知识点（掌握度升序），最多 days*2 个
        weak = sorted(
            (kid for kid in kp_ids if mastery.get(str(kid), 0) < MASTERED_THRESHOLD),
            key=lambda kid: mastery.get(str(kid), 0),
        )
        picked = weak[: max(1, min(days * 2, MAX_KPS))] if weak else order[: min(days, MAX_KPS)]
        needed = _ancestors(picked, edges) if picked else set()
        selected = [kid for kid in order if kid in needed]

    selected = selected[:MAX_KPS]
    items: list[dict] = []
    day = 1
    remaining = daily_minutes
    for kid in selected:
        kp = kp_map[kid]
        m = mastery.get(str(kid), 0)
        if m >= MASTERED_THRESHOLD:
            task = "复习"
        else:
            task = "学习"
        minutes = min(KP_MINUTES.get(kp.difficulty or 1, 35), daily_minutes)
        if minutes > remaining:
            day += 1
            remaining = daily_minutes
        if day > days:
            break
        reason = "考试目标" if kid in target_set else "前置知识"
        reason += "，掌握度偏低需重点学习" if m < REMEDIAL_THRESHOLD else ("，已掌握可快速回顾" if m >= MASTERED_THRESHOLD else "")
        items.append(
            {
                "day": day,
                "kp_id": kid,
                "kp_name": kp.name,
                "minutes": minutes,
                "task": task,
                "mastery": m,
                "reason": reason,
            }
        )
        remaining -= minutes
        if remaining < MIN_MINUTES:
            day += 1
            remaining = daily_minutes

    # 剩余天数补复习/自测任务
    used_days = {it["day"] for it in items}
    for d in range(1, days + 1):
        if d not in used_days:
            items.append(
                {
                    "day": d,
                    "kp_id": None,
                    "kp_name": "错题复习与综合自测",
                    "minutes": daily_minutes,
                    "task": "复习",
                    "mastery": None,
                    "reason": "巩固已学内容，检验学习效果",
                }
            )
    items.sort(key=lambda x: x["day"])

    target_names = [kp_map[kid].name for kid in target_kp_ids if kid in kp_map]
    focus = "、".join(target_names[:4]) if target_names else "薄弱知识点"
    title = f"{focus} 冲刺计划（{days} 天）" if target_names else f"个性化学习计划（{days} 天）"
    summary = f"{days} 天冲刺：{focus}，每天 {daily_minutes} 分钟"
    return {
        "title": title,
        "days": days,
        "daily_minutes": daily_minutes,
        "summary": summary,
        "items": items,
    }


def save_temp_plan(db: Session, user_id: int, course_id: int, plan: dict) -> TempPlan:
    tp = TempPlan(
        user_id=user_id,
        course_id=course_id,
        title=plan["title"],
        days=plan["days"],
        daily_minutes=plan["daily_minutes"],
        plan_json=json.dumps(plan, ensure_ascii=False),
        status="draft",
    )
    db.add(tp)
    db.commit()
    db.refresh(tp)
    return tp


def generate_and_save_plan(
    db: Session, user_id: int, course_id: int, question: str, mastery: dict[str, int]
) -> tuple[TempPlan, dict, dict]:
    """对话式生成并保存临时计划，返回 (TempPlan, plan dict, constraints)。"""
    cons = extract_constraints(question, course_id)
    plan = build_temp_plan(
        course_id=course_id,
        mastery=mastery or {},
        target_kp_ids=cons["target_kp_ids"],
        days=cons["days"],
        daily_minutes=cons["daily_minutes"],
    )
    tp = save_temp_plan(db, user_id, course_id, plan)
    return tp, plan, cons
