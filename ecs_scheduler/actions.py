"""ECS 状态前置检查与启停动作。"""

from __future__ import annotations

import logging

from .client import EcsClient
from .config import TaskConfig


def perform_start(client: EcsClient, task: TaskConfig, logger: logging.Logger) -> None:
    status = client.describe_status(task.instance_id)
    logger.info("[%s] 当前实例状态: %s", task.name, status)
    if status != "Stopped":
        logger.info("[%s] 状态不是 Stopped，跳过启动", task.name)
        return

    request_id = client.start_instance(task.instance_id)
    logger.info(
        "[%s] 已提交启动请求，RequestId=%s",
        task.name,
        request_id or "-",
    )


def perform_stop(client: EcsClient, task: TaskConfig, logger: logging.Logger) -> None:
    status = client.describe_status(task.instance_id)
    logger.info("[%s] 当前实例状态: %s", task.name, status)
    if status != "Running":
        logger.info("[%s] 状态不是 Running，跳过停止", task.name)
        return

    request_id = client.stop_instance(
        task.instance_id,
        force=task.stop.force,
        mode=task.stop.mode,
    )
    logger.info(
        "[%s] 已提交停止请求，ForceStop=%s，StoppedMode=%s，RequestId=%s",
        task.name,
        str(task.stop.force).lower(),
        task.stop.mode,
        request_id or "-",
    )
