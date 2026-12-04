from __future__ import annotations

import asyncio
import copy
import json
import os
from pathlib import Path
from typing import Any


class DataStoreError(Exception):
    pass


class DataStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = asyncio.Lock()
        self._data: dict[str, Any] = {
            "tickets": {},
            "status_channel_id": None,
            "status_message_id": None,
        }

    async def load(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            await self._save()
            return

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DataStoreError(
                f"Il file dati {self.path.name} non è un JSON valido: {exc}"
            ) from exc

        if not isinstance(raw, dict):
            raise DataStoreError(f"Il file dati {self.path.name} deve contenere un oggetto JSON.")

        tickets = raw.get("tickets")
        if tickets is not None and not isinstance(tickets, dict):
            raise DataStoreError("La sezione 'tickets' del file dati non è valida.")

        self._data = {
            "tickets": tickets or {},
            "status_channel_id": raw.get("status_channel_id"),
            "status_message_id": raw.get("status_message_id"),
        }

    def get_ticket(self, channel_id: int) -> dict[str, Any] | None:
        ticket = self._data["tickets"].get(str(channel_id))
        return copy.deepcopy(ticket) if isinstance(ticket, dict) else None

    def active_ticket_for_user(self, guild_id: int, user_id: int) -> dict[str, Any] | None:
        for ticket in self._data["tickets"].values():
            if (
                isinstance(ticket, dict)
                and ticket.get("guild_id") == guild_id
                and ticket.get("owner_id") == user_id
            ):
                return copy.deepcopy(ticket)
        return None

    async def add_ticket(self, ticket: dict[str, Any]) -> None:
        async with self._lock:
            self._data["tickets"][str(ticket["channel_id"])] = copy.deepcopy(ticket)
            await self._save()

    async def update_ticket(self, channel_id: int, **changes: Any) -> dict[str, Any] | None:
        async with self._lock:
            ticket = self._data["tickets"].get(str(channel_id))
            if not isinstance(ticket, dict):
                return None
            ticket.update(changes)
            await self._save()
            return copy.deepcopy(ticket)

    async def remove_ticket(self, channel_id: int) -> None:
        async with self._lock:
            if self._data["tickets"].pop(str(channel_id), None) is not None:
                await self._save()

    def status_message(self) -> tuple[int, int] | None:
        channel_id = self._as_id(self._data.get("status_channel_id"))
        message_id = self._as_id(self._data.get("status_message_id"))
        if channel_id and message_id:
            return channel_id, message_id
        return None

    async def set_status_message(self, channel_id: int, message_id: int) -> None:
        async with self._lock:
            self._data["status_channel_id"] = channel_id
            self._data["status_message_id"] = message_id
            await self._save()

    async def _save(self) -> None:
        payload = json.dumps(self._data, ensure_ascii=False, indent=2) + "\n"
        await asyncio.to_thread(self._write, payload)

    def _write(self, payload: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(payload, encoding="utf-8")
        os.replace(temp, self.path)

    @staticmethod
    def _as_id(value: Any) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0
