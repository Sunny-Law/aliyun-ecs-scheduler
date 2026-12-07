#!/usr/bin/env python3
"""阿里云 ECS 定时启停应用入口。"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ecs_scheduler.config import ConfigError, load_config
from ecs_scheduler.logging_config import configure_logging
from ecs_scheduler.runner import run_scheduler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="阿里云 ECS 定时启停调度器")
    parser.add_argument(
        "-c",
        "--config",
        dest="config",
        type=Path,
        default=Path(__file__).with_name("config.yaml"),
        help="配置文件路径（默认：项目目录下的 config.yaml）",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2

    try:
        configure_logging(config.logging, config.timezone)
    except OSError as exc:
        print(f"日志初始化失败: {exc}", file=sys.stderr)
        return 2

    logger = logging.getLogger("ecs_scheduler")
    logger.info("应用启动，配置文件=%s，时区=%s", config.config_path, config.timezone)
    logger.info("加载任务数量=%d", len(config.tasks))
    try:
        run_scheduler(config)
    except Exception:
        logger.exception("调度器异常退出")
        return 1
    logger.info("应用已退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
