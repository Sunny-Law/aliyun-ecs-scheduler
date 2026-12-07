"""日志初始化。"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from zoneinfo import ZoneInfo

from .config import LogConfig


class AppFormatter(logging.Formatter):
    def __init__(self, *, timezone_name: str, date_format: str) -> None:
        super().__init__(
            "%(asctime)s %(levelname)s %(name)s - %(message)s",
            datefmt=date_format,
        )
        self._timezone = ZoneInfo(timezone_name)

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        value = datetime.fromtimestamp(record.created, tz=self._timezone)
        return value.strftime(datefmt or "%Y-%m-%d %H:%M:%S")


def configure_logging(config: LogConfig, timezone_name: str) -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, config.level, logging.INFO))
    logging.getLogger("apscheduler").setLevel(
        logging.INFO if root.level <= logging.DEBUG else logging.WARNING
    )
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()

    formatter = AppFormatter(
        timezone_name=timezone_name,
        date_format="%Y-%m-%d %H:%M:%S",
    )
    handlers: list[logging.Handler] = []
    if config.output in {"console", "both"}:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        handlers.append(console_handler)

    if config.output in {"file", "both"}:
        config.log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = TimedRotatingFileHandler(
            filename=config.log_file,
            when="midnight",
            backupCount=config.max_age,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)

    for handler in handlers:
        root.addHandler(handler)
