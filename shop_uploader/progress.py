"""Remembers what is already in the bot, so that a restart does not create products twice."""

import json
import os
from enum import StrEnum
from pathlib import Path

from .products import Product


class Status(StrEnum):
    DONE = "done"
    UNFINISHED = "unfinished"


class Progress:
    def __init__(self, path: Path, bot: str):
        self._path = path
        self._bot = bot.lower().lstrip("@")
        self._data: dict[str, dict[str, str]] = {}
        if path.exists():
            self._data = json.loads(path.read_text(encoding="utf-8"))

    def get(self, product: Product) -> Status | None:
        value = self._data.get(self._bot, {}).get(product.key)
        return Status(value) if value else None

    def set(self, product: Product, status: Status) -> None:
        self._data.setdefault(self._bot, {})[product.key] = status.value
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        os.replace(temporary, self._path)
