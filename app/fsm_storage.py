import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey

logger = logging.getLogger(__name__)


def _key_to_str(key: StorageKey) -> str:
    return "|".join(
        str(v) for v in (key.bot_id, key.chat_id, key.user_id, key.thread_id, key.business_connection_id, key.destiny)
    )


class JsonFileStorage(BaseStorage):
    """FSM storage backed by a local JSON file instead of memory, so a passenger or
    driver mid-flow (city picked, trip selected, about to confirm) doesn't lose their
    place every time the process restarts (redeploy, crash) — the previous in-memory
    storage silently reset everyone's state on every restart."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._lock = asyncio.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        if self._path.exists():
            try:
                self._records = json.loads(self._path.read_text())
            except (json.JSONDecodeError, OSError):
                logger.exception("Failed to load FSM storage file %s, starting empty", self._path)
                self._records = {}

    def _flush(self) -> None:
        try:
            self._path.write_text(json.dumps(self._records, default=str))
        except OSError:
            logger.exception("Failed to persist FSM storage file %s", self._path)

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        async with self._lock:
            record = self._records.setdefault(_key_to_str(key), {})
            resolved = state.state if isinstance(state, State) else state
            if resolved is None:
                record.pop("state", None)
            else:
                record["state"] = resolved
            self._flush()

    async def get_state(self, key: StorageKey) -> str | None:
        return self._records.get(_key_to_str(key), {}).get("state")

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        async with self._lock:
            record = self._records.setdefault(_key_to_str(key), {})
            record["data"] = data.copy()
            self._flush()

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        return dict(self._records.get(_key_to_str(key), {}).get("data", {}))

    async def close(self) -> None:
        self._flush()
