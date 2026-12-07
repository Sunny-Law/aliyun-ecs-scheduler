"""Cron 表达式解析。"""

from apscheduler.triggers.cron import CronTrigger


class CronConfigError(ValueError):
    """Cron 表达式无效。"""


def build_cron_trigger(expression: str, timezone_name: str) -> CronTrigger:
    """构建 APScheduler 触发器。

    支持六段（秒 分 时 日 月 周）和五段（分 时 日 月 周）表达式。
    """
    parts = str(expression).split()
    if len(parts) == 6:
        second, minute, hour, day, month, day_of_week = parts
    elif len(parts) == 5:
        second = "0"
        minute, hour, day, month, day_of_week = parts
    else:
        raise CronConfigError(
            f"Cron 表达式必须为 5 段或 6 段，当前收到 {len(parts)} 段: {expression}"
        )

    try:
        return CronTrigger(
            second=second,
            minute=minute,
            hour=hour,
            day=day,
            month=month,
            day_of_week=day_of_week,
            timezone=timezone_name,
        )
    except (TypeError, ValueError) as exc:
        raise CronConfigError(f"Cron 表达式无效: {expression} ({exc})") from exc
