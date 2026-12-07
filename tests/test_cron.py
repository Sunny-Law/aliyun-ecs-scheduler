import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from ecs_scheduler.cron import CronConfigError, build_cron_trigger


class CronTests(unittest.TestCase):
    def setUp(self) -> None:
        self.timezone = ZoneInfo("Asia/Shanghai")

    def test_six_field_expression(self) -> None:
        trigger = build_cron_trigger("0 * 0,8-23 * * *", "Asia/Shanghai")
        next_run = trigger.get_next_fire_time(
            None,
            datetime(2026, 12, 7, 7, 59, 59, tzinfo=self.timezone),
        )
        self.assertEqual(
            next_run,
            datetime(2026, 12, 7, 8, 0, 0, tzinfo=self.timezone),
        )

    def test_five_field_expression_defaults_seconds_to_zero(self) -> None:
        trigger = build_cron_trigger("0 8 * * *", "Asia/Shanghai")
        next_run = trigger.get_next_fire_time(
            None,
            datetime(2026, 12, 7, 7, 59, 59, tzinfo=self.timezone),
        )
        self.assertEqual(
            next_run,
            datetime(2026, 12, 7, 8, 0, 0, tzinfo=self.timezone),
        )

    def test_invalid_expression(self) -> None:
        with self.assertRaises(CronConfigError):
            build_cron_trigger("* * * *", "Asia/Shanghai")
        with self.assertRaises(CronConfigError):
            build_cron_trigger("0 0 25 * * *", "Asia/Shanghai")


if __name__ == "__main__":
    unittest.main()
