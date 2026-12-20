"""Offline prototype: remembering a person by their stable Telegram user id.

Rules this module is built to prove:
- the key is the authenticated numeric user id, never a username or a chat id;
- deleting the Telegram chat does not erase saved work, and reopening a chat from
  the same account finds it again;
- a different account sees nothing;
- "forget me" deletes the saved state, and that is different from deleting a chat;
- nothing is kept until the person opts in;
- state lives outside the process, so a restart does not lose it.
"""
from __future__ import annotations

import json
from pathlib import Path


class ContinuityError(RuntimeError):
    pass


class Continuity:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    # -- storage -----------------------------------------------------
    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    # -- consent -----------------------------------------------------
    def is_remembered(self, user_id: int) -> bool:
        return str(user_id) in self._load()

    def remember(self, user_id: int) -> None:
        data = self._load()
        data.setdefault(str(user_id), {"items": {}})
        self._save(data)

    def forget(self, user_id: int) -> bool:
        data = self._load()
        existed = data.pop(str(user_id), None) is not None
        self._save(data)
        return existed

    # -- work items --------------------------------------------------
    def _bucket(self, user_id: int, create: bool = False) -> dict:
        data = self._load()
        entry = data.get(str(user_id))
        if entry is None:
            if not create:
                raise ContinuityError("this account has not opted in")
            entry = {"items": {}}
            data[str(user_id)] = entry
            self._save(data)
        return entry

    def save_item(self, user_id: int, item_id: str, kind: str, payload: dict) -> None:
        if kind not in {"draft", "list", "task"}:
            raise ContinuityError("unknown item kind")
        if not item_id or len(item_id) > 40:
            raise ContinuityError("bad item id")
        entry = self._bucket(user_id, create=True)
        entry["items"][item_id] = {"kind": kind, "payload": payload}
        data = self._load()
        data[str(user_id)] = entry
        self._save(data)

    def get_item(self, user_id: int, item_id: str) -> dict | None:
        return self._bucket(user_id).get("items", {}).get(item_id)

    def list_items(self, user_id: int, kind: str | None = None) -> list[tuple[str, dict]]:
        items = self._bucket(user_id).get("items", {})
        return [(item_id, item) for item_id, item in items.items()
                if kind is None or item["kind"] == kind]

    def delete_item(self, user_id: int, item_id: str) -> bool:
        entry = self._bucket(user_id)
        existed = entry["items"].pop(item_id, None) is not None
        data = self._load()
        data[str(user_id)] = entry
        self._save(data)
        return existed
