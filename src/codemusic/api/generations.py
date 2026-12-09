"""Count generated tracks. The total is one number kept in a small file so it survives restarts.

Only the count is stored: never code, tracks or anything about who generated them (ADR 0004).
Without a configured file the count lives in memory and starts at zero on every start.
"""

import logging
import os
from pathlib import Path
from threading import Lock

COUNTER_FILE_ENV = "CODEMUSIC_COUNTER_FILE"
logger = logging.getLogger("uvicorn.error").getChild(__name__)


class GenerationCounter:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._lock = Lock()
        self._total = self._load()

    @classmethod
    def from_environment(cls) -> "GenerationCounter":
        configured = os.environ.get(COUNTER_FILE_ENV, "").strip()
        return cls(Path(configured) if configured else None)

    @property
    def total(self) -> int:
        return self._total

    def increment(self) -> int:
        with self._lock:
            self._total += 1
            total = self._total
            self._save(total)
        return total

    def _load(self) -> int:
        if self._path is None:
            return 0
        try:
            text = self._path.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            return 0
        except (OSError, UnicodeDecodeError):
            logger.warning("generation_counter_unreadable")
            return 0
        if not text.isdecimal():
            logger.warning("generation_counter_invalid")
            return 0
        return int(text)

    def _save(self, total: int) -> None:
        if self._path is None:
            return
        # Write a sibling file, then rename it over the old one: a crash never leaves half a number.
        partial = self._path.with_name(f"{self._path.name}.partial")
        try:
            partial.write_text(f"{total}\n", encoding="ascii")
            os.replace(partial, self._path)
        except OSError:
            logger.warning("generation_counter_write_failed")
