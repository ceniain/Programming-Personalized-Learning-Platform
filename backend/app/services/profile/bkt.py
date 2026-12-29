"""BKT 贝叶斯知识追踪：把知识点掌握度建模为隐马尔可夫模型，每次作答后更新 P(L)。

四参数默认值取自 Corbett & Anderson (1995) 经典设定。
"""

DEFAULT_PARAMS = {"P_L0": 0.3, "P_T": 0.1, "P_S": 0.1, "P_G": 0.2}


def bkt_update(p_l: float, correct: bool, params: dict | None = None) -> float:
    """一次作答后更新掌握概率 P(L)，返回 0~1。"""
    p = params or DEFAULT_PARAMS
    p_s, p_g, p_t = p["P_S"], p["P_G"], p["P_T"]

    if correct:
        numerator = p_l * (1 - p_s)
        denom = numerator + (1 - p_l) * p_g
        p_l_given = numerator / denom if denom > 0 else p_l
    else:
        numerator = p_l * p_s
        denom = numerator + (1 - p_l) * (1 - p_g)
        p_l_given = numerator / denom if denom > 0 else p_l

    return p_l_given + (1 - p_l_given) * p_t


def init_mastery(correct_rate: float) -> float:
    """入学测评：按答对率折算初始掌握度 P(L0)（0~1）。"""
    return max(0.0, min(1.0, correct_rate))


def mastery_to_percent(p_l: float) -> int:
    """P(L) → 0~100 整数（画像存储口径）。"""
    return round(max(0.0, min(1.0, p_l)) * 100)
