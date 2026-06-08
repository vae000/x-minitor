import logging
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

DEFAULT_LOG_DIR = Path("logs")
DEFAULT_LOG_FILE = "app.log"

NOISY_LOGGERS = (
    "tweepy",
    "urllib3",
    "httpx",
    "httpcore",
    "requests",
)


def _backup_log_file(log_file: Path) -> Path | None:
    if not log_file.exists() or log_file.stat().st_size == 0:
        return None
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = log_file.with_name(f"{log_file.name}.{timestamp}")
    log_file.rename(backup_path)
    return backup_path


def setup_logging(log_dir: Path | None = None) -> Path:
    """初始化 loguru：stderr + 文件，仅记录 INFO 及以上。"""
    log_dir = log_dir or DEFAULT_LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / DEFAULT_LOG_FILE

    backup = _backup_log_file(log_file)
    if backup:
        print(f"日志已备份: {backup}", file=sys.stderr)

    logger.remove()

    log_format = "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}"

    logger.add(sys.stderr, level="INFO", format=log_format, colorize=True)
    logger.add(
        log_file,
        level="INFO",
        format=log_format,
        encoding="utf-8",
        rotation="10 MB",
        retention="30 days",
    )

    _configure_stdlib_logging()
    return log_file


def _configure_stdlib_logging() -> None:
    """屏蔽 tweepy / urllib3 等第三方库的 DEBUG 日志。"""
    class InterceptHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            if record.levelno < logging.WARNING:
                return
            level = logger.level(record.levelname).name
            logger.opt(depth=6, exception=record.exc_info).log(
                level, record.getMessage()
            )

    logging.basicConfig(handlers=[InterceptHandler()], level=logging.WARNING, force=True)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
