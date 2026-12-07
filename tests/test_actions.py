import logging
import unittest

from ecs_scheduler.actions import perform_start, perform_stop
from ecs_scheduler.config import ActionConfig, TaskConfig


class FakeClient:
    def __init__(self, status: str) -> None:
        self.status = status
        self.describe_calls = 0
        self.start_calls: list[str] = []
        self.stop_calls: list[tuple[str, bool, str]] = []
        self.action_error: Exception | None = None

    def describe_status(self, instance_id: str) -> str:
        self.describe_calls += 1
        return self.status

    def start_instance(self, instance_id: str) -> str:
        self.start_calls.append(instance_id)
        if self.action_error:
            raise self.action_error
        return "start-request"

    def stop_instance(self, instance_id: str, *, force: bool, mode: str) -> str:
        self.stop_calls.append((instance_id, force, mode))
        if self.action_error:
            raise self.action_error
        return "stop-request"


def make_task(*, force: bool = True, mode: str = "StopCharging") -> TaskConfig:
    return TaskConfig(
        name="test-task",
        enabled=True,
        region_id="ap-northeast-1",
        instance_id="i-test",
        start=ActionConfig(enabled=True, cron="0 * * * * *"),
        stop=ActionConfig(
            enabled=True,
            cron="0 0 * * * *",
            force=force,
            mode=mode,
        ),
    )


class ActionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.logger = logging.getLogger("test.actions")
        self.logger.addHandler(logging.NullHandler())
        self.logger.propagate = False
        self.task = make_task()

    def test_start_only_when_stopped_and_checks_status_once(self) -> None:
        client = FakeClient("Stopped")
        perform_start(client, self.task, self.logger)

        self.assertEqual(client.describe_calls, 1)
        self.assertEqual(client.start_calls, ["i-test"])
        self.assertEqual(client.stop_calls, [])

    def test_start_skips_other_statuses(self) -> None:
        client = FakeClient("Running")
        perform_start(client, self.task, self.logger)
        self.assertEqual(client.describe_calls, 1)
        self.assertEqual(client.start_calls, [])

    def test_stop_only_when_running_and_checks_status_once(self) -> None:
        client = FakeClient("Running")
        perform_stop(client, self.task, self.logger)

        self.assertEqual(client.describe_calls, 1)
        self.assertEqual(
            client.stop_calls,
            [("i-test", True, "StopCharging")],
        )

    def test_stop_skips_other_statuses(self) -> None:
        client = FakeClient("Stopped")
        perform_stop(client, self.task, self.logger)
        self.assertEqual(client.describe_calls, 1)
        self.assertEqual(client.stop_calls, [])

    def test_action_error_is_not_retried(self) -> None:
        client = FakeClient("Stopped")
        client.action_error = RuntimeError("API failed")
        with self.assertRaisesRegex(RuntimeError, "API failed"):
            perform_start(client, self.task, self.logger)

        self.assertEqual(client.describe_calls, 1)
        self.assertEqual(client.start_calls, ["i-test"])


if __name__ == "__main__":
    unittest.main()
