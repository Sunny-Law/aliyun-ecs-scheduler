"""任务注册与常驻调度。"""

from __future__ import annotations

import logging
import signal
from types import FrameType

from apscheduler.schedulers.blocking import BlockingScheduler

from .actions import perform_start, perform_stop
from .client import EcsClient
from .config import AliyunConfig, AppConfig, TaskConfig
from .cron import build_cron_trigger


def _execute_action(
    task: TaskConfig,
    action_name: str,
    aliyun: AliyunConfig,
    logger: logging.Logger,
) -> None:
    client = EcsClient(
        access_key_id=aliyun.access_key_id,
        access_key_secret=aliyun.access_key_secret,
        region_id=task.region_id,
    )
    try:
        if action_name == "start":
            perform_start(client, task, logger)
        else:
            perform_stop(client, task, logger)
    except Exception as exc:
        logger.error(
            "[%s] %s 任务执行失败，等待下一次计划任务: %s",
            task.name,
            action_name,
            exc,
        )
        logger.debug("任务异常详情", exc_info=True)
    finally:
        client.close()


def build_scheduler(config: AppConfig) -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone=config.timezone)
    logger = logging.getLogger("ecs_scheduler")
    job_count = 0

    for task in config.tasks:
        if not task.enabled:
            logger.info("[%s] 任务已禁用，跳过注册", task.name)
            continue

        for action_name, action in (("start", task.start), ("stop", task.stop)):
            if not action.enabled:
                continue
            if not action.cron:
                continue
            trigger = build_cron_trigger(action.cron, config.timezone)
            scheduler.add_job(
                _execute_action,
                trigger=trigger,
                args=[task, action_name, config.aliyun, logger],
                id=f"{task.name}:{action_name}",
                name=f"{task.name}:{action_name}",
                coalesce=True,
                max_instances=1,
                misfire_grace_time=30,
            )
            job_count += 1
            logger.info(
                "[%s] 已注册 %s 任务，cron=%s，timezone=%s",
                task.name,
                action_name,
                action.cron,
                config.timezone,
            )

    if job_count == 0:
        logger.warning("没有可运行的启用任务，调度器将保持空闲")
    return scheduler


def run_scheduler(config: AppConfig) -> None:
    logger = logging.getLogger("ecs_scheduler")
    scheduler = build_scheduler(config)

    def stop_scheduler(signum: int, _frame: FrameType | None) -> None:
        logger.info("收到信号 %s，正在停止调度器", signum)
        if scheduler.running:
            scheduler.shutdown(wait=False)

    previous_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, stop_scheduler)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("调度器已中断")
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
        if scheduler.running:
            scheduler.shutdown(wait=False)
