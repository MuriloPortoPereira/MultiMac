import datetime
import os
import sys
from pathlib import Path
from typing import Optional

from engine.config import LOGS_DIR, LOG_FILE

MAX_LOG_BYTES = 5 * 1024 * 1024  # 5 MB rotation threshold


def _rotate_if_needed(log_path: Path) -> None:
    try:
        if log_path.exists() and log_path.stat().st_size > MAX_LOG_BYTES:
            backup = log_path.with_suffix(".log.1")
            if backup.exists():
                backup.unlink()
            log_path.rename(backup)
    except Exception:
        pass


def write_log(message: str, level: str = "INFO", log_file: Optional[Path] = None) -> str:
    """
    Write a timestamped entry to ~/Desktop/MultiMac/Logs/multimac.log and stdout.
    """
    target = log_file or LOG_FILE
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted = f"[{timestamp}] [{level.upper()}] {message}"
    try:
        print(formatted)
        sys.stdout.flush()
    except Exception:
        pass

    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        _rotate_if_needed(target)
        with open(target, "a", encoding="utf-8") as f:
            f.write(formatted + "\n")
    except Exception as e:
        try:
            sys.stderr.write(f"[Logger Error] Could not write to {target}: {e}\n")
        except Exception:
            pass

    return formatted


def log_info(message: str) -> str:
    return write_log(message, "INFO")


def log_warning(message: str) -> str:
    return write_log(message, "WARNING")


def log_error(message: str) -> str:
    return write_log(message, "ERROR")
