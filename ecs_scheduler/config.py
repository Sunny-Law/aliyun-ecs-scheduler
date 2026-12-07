"""配置加载与校验。"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from .cron import CronConfigError, build_cron_trigger


class ConfigError(ValueError):
    """配置文件无效。"""


@dataclass(frozen=True)
class AliyunConfig:
    access_key_id: str
    access_key_secret: str


@dataclass(frozen=True)
class LogConfig:
    level: str
    output: str
    log_file: Path
    max_age: int


@dataclass(frozen=True)
class ActionConfig:
    enabled: bool
    cron: str | None
    force: bool = False
    mode: str = "StopCharging"


@dataclass(frozen=True)
class TaskConfig:
    name: str
    enabled: bool
    region_id: str
    instance_id: str
    start: ActionConfig
    stop: ActionConfig


@dataclass(frozen=True)
class AppConfig:
    aliyun: AliyunConfig
    logging: LogConfig
    timezone: str
    tasks: tuple[TaskConfig, ...]
    config_path: Path


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_LOG_LEVELS = {
    "debug": "DEBUG",
    "info": "INFO",
    "warn": "WARNING",
    "warning": "WARNING",
    "error": "ERROR",
    "critical": "CRITICAL",
}
_LOG_OUTPUTS = {"console", "file", "both"}
_STOP_MODES = {"StopCharging", "KeepCharging"}


def _expand_environment(value: Any, missing: set[str]) -> Any:
    if isinstance(value, str):

        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            expanded = os.environ.get(name)
            if expanded is None or expanded.strip() == "":
                missing.add(name)
                return ""
            return expanded

        return _ENV_PATTERN.sub(replace, value)
    if isinstance(value, list):
        return [_expand_environment(item, missing) for item in value]
    if isinstance(value, dict):
        return {key: _expand_environment(item, missing) for key, item in value.items()}
    return value


def _mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{field} 必须是对象")
    return value


def _required_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field} 必须是非空字符串")
    return value.strip()


def _boolean(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{field} 必须是 true 或 false")
    return value


def _parse_action(
    raw_value: Any,
    task_name: str,
    action_name: str,
    timezone_name: str,
) -> ActionConfig:
    if raw_value is None:
        return ActionConfig(enabled=False, cron=None)

    raw = _mapping(raw_value, f"tasks[{task_name}].{action_name}")
    enabled = _boolean(
        raw.get("enabled", True),
        f"tasks[{task_name}].{action_name}.enabled",
    )
    cron_value = raw.get("cron")
    cron: str | None = None
    if cron_value is not None:
        cron = _required_string(cron_value, f"tasks[{task_name}].{action_name}.cron")
        try:
            build_cron_trigger(cron, timezone_name)
        except CronConfigError as exc:
            raise ConfigError(str(exc)) from exc
    elif enabled:
        raise ConfigError(f"tasks[{task_name}].{action_name}.cron 不能为空")

    force = _boolean(
        raw.get("force", False),
        f"tasks[{task_name}].{action_name}.force",
    )
    mode = str(raw.get("mode", "StopCharging")).strip()
    if mode not in _STOP_MODES:
        raise ConfigError(
            f"tasks[{task_name}].{action_name}.mode 必须为 StopCharging 或 KeepCharging"
        )

    return ActionConfig(enabled=enabled, cron=cron, force=force, mode=mode)


def _resolve_log_path(raw_path: str, config_path: Path) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = config_path.parent / path
    return path.resolve()


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).expanduser()
    if not config_path.is_absolute():
        config_path = Path.cwd() / config_path
    config_path = config_path.resolve()

    try:
        raw_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在: {config_path}") from exc
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件 {config_path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML 解析失败: {exc}") from exc

    missing_env: set[str] = set()
    raw_config = _expand_environment(raw_config, missing_env)
    if missing_env:
        names = ", ".join(sorted(missing_env))
        raise ConfigError(f"缺少环境变量: {names}")

    root = _mapping(raw_config, "配置根节点")

    timezone_name = _required_string(root.get("timezone", "Asia/Shanghai"), "timezone")
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"无效的 timezone: {timezone_name}") from exc

    aliyun_raw = _mapping(root.get("aliyun"), "aliyun")
    aliyun = AliyunConfig(
        access_key_id=_required_string(
            aliyun_raw.get("access_key_id"), "aliyun.access_key_id"
        ),
        access_key_secret=_required_string(
            aliyun_raw.get("access_key_secret"), "aliyun.access_key_secret"
        ),
    )

    logging_raw = _mapping(root.get("logging", {}), "logging")
    level_value = str(logging_raw.get("level", "info")).strip().lower()
    if level_value not in _LOG_LEVELS:
        raise ConfigError("logging.level 必须为 debug、info、warn、error 或 critical")
    output = str(logging_raw.get("output", "console")).strip().lower()
    if output not in _LOG_OUTPUTS:
        raise ConfigError("logging.output 必须为 console、file 或 both")

    max_age_value = logging_raw.get("max_age", 30)
    if (
        isinstance(max_age_value, bool)
        or not isinstance(max_age_value, int)
        or max_age_value <= 0
    ):
        raise ConfigError("logging.max_age 必须是大于 0 的整数")

    log_file = _resolve_log_path(
        _required_string(
            logging_raw.get("log_file", "./logs/app.log"), "logging.log_file"
        ),
        config_path,
    )
    log_config = LogConfig(
        level=_LOG_LEVELS[level_value],
        output=output,
        log_file=log_file,
        max_age=max_age_value,
    )

    tasks_raw = root.get("tasks")
    if not isinstance(tasks_raw, list) or not tasks_raw:
        raise ConfigError("tasks 必须是非空数组")

    tasks: list[TaskConfig] = []
    seen_names: set[str] = set()
    for index, task_raw_value in enumerate(tasks_raw):
        task_raw = _mapping(task_raw_value, f"tasks[{index}]")
        name = _required_string(task_raw.get("name"), f"tasks[{index}].name")
        if name in seen_names:
            raise ConfigError(f"任务名称重复: {name}")
        seen_names.add(name)

        enabled = _boolean(task_raw.get("enabled", True), f"tasks[{name}].enabled")
        region_id = _required_string(
            task_raw.get("region_id"), f"tasks[{name}].region_id"
        )
        instance_id = _required_string(
            task_raw.get("instance_id"), f"tasks[{name}].instance_id"
        )

        start = _parse_action(task_raw.get("start"), name, "start", timezone_name)
        stop = _parse_action(task_raw.get("stop"), name, "stop", timezone_name)
        tasks.append(
            TaskConfig(
                name=name,
                enabled=enabled,
                region_id=region_id,
                instance_id=instance_id,
                start=start,
                stop=stop,
            )
        )

    return AppConfig(
        aliyun=aliyun,
        logging=log_config,
        timezone=timezone_name,
        tasks=tuple(tasks),
        config_path=config_path,
    )
