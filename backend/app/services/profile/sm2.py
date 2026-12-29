"""SM-2 间隔重复调度：为已掌握知识点计算下次复习时间。"""

MIN_EASE = 1.3


def sm2_update(ease: float, interval: int, quality: int) -> tuple[float, int, int]:
    """SM-2 一次复习后的更新，返回 (new_ease, new_interval, next_review_days)。

    quality: 0~5（>=3 记为回忆成功，<3 记为失败）。
    """
    if quality < 3:
        new_interval = 1
        next_days = 1
    else:
        if interval == 0:
            new_interval = 1
        elif interval == 1:
            new_interval = 6
        else:
            new_interval = round(interval * ease)
        next_days = new_interval

    new_ease = ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    if new_ease < MIN_EASE:
        new_ease = MIN_EASE

    return new_ease, new_interval, next_days


def quality_from_correct(correct: bool) -> int:
    """答对/答错 → SM-2 quality 评分。"""
    return 5 if correct else 2
