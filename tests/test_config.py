import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ecs_scheduler.config import ConfigError, load_config

CONFIG_TEXT = """
aliyun:
  access_key_id: ${TEST_ECS_AK}
  access_key_secret: ${TEST_ECS_SK}
timezone: Asia/Shanghai
logging:
  level: info
  output: both
  log_file: ./logs/app.log
  max_age: 30
tasks:
  - name: test-task
    enabled: true
    region_id: ap-northeast-1
    instance_id: i-test
    start:
      enabled: true
      cron: "0 * 0,8-23 * * *"
    stop:
      enabled: true
      cron: "0 0 1-7 * * *"
      force: false
      mode: StopCharging
"""


class ConfigTests(unittest.TestCase):
    def _write_config(self, directory: str, content: str = CONFIG_TEXT) -> Path:
        path = Path(directory) / "config.yaml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_load_and_expand_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_config(directory)
            with patch.dict(
                os.environ,
                {"TEST_ECS_AK": "access-id", "TEST_ECS_SK": "access-secret"},
                clear=False,
            ):
                config = load_config(path)

            self.assertEqual(config.aliyun.access_key_id, "access-id")
            self.assertEqual(config.aliyun.access_key_secret, "access-secret")
            self.assertEqual(config.timezone, "Asia/Shanghai")
            self.assertEqual(config.logging.level, "INFO")
            self.assertEqual(
                config.logging.log_file,
                (Path(directory) / "logs" / "app.log").resolve(),
            )
            task = config.tasks[0]
            self.assertEqual(task.name, "test-task")
            self.assertEqual(task.start.cron, "0 * 0,8-23 * * *")
            self.assertFalse(task.stop.force)
            self.assertEqual(task.stop.mode, "StopCharging")

    def test_missing_environment_variable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_config(directory)
            with patch.dict(
                os.environ,
                {"TEST_ECS_AK": "access-id"},
                clear=False,
            ):
                os.environ.pop("TEST_ECS_SK", None)
                with self.assertRaisesRegex(ConfigError, "TEST_ECS_SK"):
                    load_config(path)

    def test_invalid_stop_mode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_config(
                directory,
                CONFIG_TEXT.replace("StopCharging", "InvalidMode"),
            )
            with (
                patch.dict(
                    os.environ,
                    {"TEST_ECS_AK": "access-id", "TEST_ECS_SK": "access-secret"},
                    clear=False,
                ),
                self.assertRaisesRegex(ConfigError, "StopCharging"),
            ):
                load_config(path)

    def test_duplicate_task_name(self) -> None:
        duplicate = (
            CONFIG_TEXT
            + """
  - name: test-task
    enabled: false
    region_id: ap-northeast-1
    instance_id: i-test-2
"""
        )
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_config(directory, duplicate)
            with (
                patch.dict(
                    os.environ,
                    {"TEST_ECS_AK": "access-id", "TEST_ECS_SK": "access-secret"},
                    clear=False,
                ),
                self.assertRaisesRegex(ConfigError, "重复"),
            ):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
