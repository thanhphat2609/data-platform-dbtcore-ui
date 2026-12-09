"""A small cache of parsed files, keyed by path and modification time."""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Generic, TypeVar

T = TypeVar("T")
log = logging.getLogger("dbtui.artifacts")


class FileCache(Generic[T]):
    def __init__(self, parse: Callable[[Path], T], size: int) -> None:
        self._parse = parse
        self._size = size
        self._items: OrderedDict[tuple[str, int], T] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, path: Path) -> T | None:
        try:
            key = (str(path), path.stat().st_mtime_ns)
        except OSError:
            return None
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        try:
            value = self._parse(path)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("could not read %s: %s", path, exc)
            return None
        with self._lock:
            self._items[key] = value
            while len(self._items) > self._size:
                self._items.popitem(last=False)
        return value
