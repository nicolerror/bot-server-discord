from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .constants import DEFAULT_DISCOUNT_CODE, DEFAULT_STAFF_ROLE_IDS


class ConfigError(Exception):
    pass


class Config:
    def __init__(self, path: Path, data: dict[str, Any]) -> None:
        self.path = path
        self.data = data

    @classmethod
    def load(cls, path: Path) -> "Config":
        if not path.exists():
            raise ConfigError(
                "config.json non trovato. Copia config.example.json e compila i valori richiesti."
            )

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"config.json non è un JSON valido: {exc}") from exc

        if not isinstance(data, dict):
            raise ConfigError("config.json deve contenere un oggetto JSON.")

        config = cls(path, data)
        config._validate()
        return config

    def _validate(self) -> None:
        token = self.data.get("token")
        if not isinstance(token, str) or not token.strip():
            raise ConfigError("Inserisci il token del bot nella voce 'token' di config.json.")

        if not self._as_id(self.data.get("guild_id")):
            raise ConfigError("Inserisci l'ID del server nella voce 'guild_id' di config.json.")

        for key in ("canali", "categorie", "ruoli"):
            if not isinstance(self.data.get(key), dict):
                raise ConfigError(f"La voce '{key}' di config.json deve essere un oggetto.")

        staff = self.data["ruoli"].get("staff")
        if staff is None:
            self.data["ruoli"]["staff"] = list(DEFAULT_STAFF_ROLE_IDS)
        elif not isinstance(staff, list):
            raise ConfigError("La voce 'ruoli.staff' di config.json deve essere una lista di ID.")

        shopify = self.data.get("shopify")
        if shopify is None:
            self.data["shopify"] = {}
        elif not isinstance(shopify, dict):
            raise ConfigError("La voce 'shopify' di config.json deve essere un oggetto.")

    @staticmethod
    def _as_id(value: Any) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @property
    def token(self) -> str:
        return self.data["token"].strip()

    @property
    def guild_id(self) -> int:
        return self._as_id(self.data.get("guild_id"))

    @property
    def store_url(self) -> str:
        return str(self.data.get("store_url") or "").strip()

    @property
    def discount_code(self) -> str:
        return str(self.data.get("discount_code") or DEFAULT_DISCOUNT_CODE).strip()

    @property
    def timezone(self) -> str:
        return str(self.data.get("timezone") or "Europe/Rome").strip()

    @property
    def staff_role_ids(self) -> tuple[int, ...]:
        configured = {
            self._as_id(role_id)
            for role_id in self.data["ruoli"].get("staff", [])
            if self._as_id(role_id)
        }
        return tuple(sorted(set(DEFAULT_STAFF_ROLE_IDS) | configured))

    def _shopify(self) -> dict[str, Any]:
        value = self.data.get("shopify")
        return value if isinstance(value, dict) else {}

    @property
    def shopify_domain(self) -> str:
        raw = str(self._shopify().get("shop_domain") or "").strip()
        if not raw:
            return ""
        if "://" not in raw:
            raw = f"https://{raw.lstrip('/')}"
        try:
            parsed = urlparse(raw)
        except ValueError:
            return ""
        host = (parsed.netloc or parsed.path).strip().lower().rstrip("/")
        return host.split("/", 1)[0]

    @property
    def shopify_token(self) -> str:
        env = os.environ.get("SHOPIFY_ADMIN_TOKEN", "").strip()
        if env:
            return env
        return str(self._shopify().get("admin_token") or "").strip()

    @property
    def shopify_api_version(self) -> str:
        value = str(self._shopify().get("api_version") or "").strip()
        return value if re.fullmatch(r"\d{4}-\d{2}", value) else "2026-10"

    @property
    def shopify_currency(self) -> str:
        value = str(self._shopify().get("currency") or "EUR").strip().upper()
        return value or "EUR"

    @property
    def shopify_enabled(self) -> bool:
        return bool(self.shopify_domain and self.shopify_token)

    def channel_id(self, name: str) -> int:
        return self._as_id(self.data["canali"].get(name))

    def category_id(self, name: str) -> int:
        return self._as_id(self.data["categorie"].get(name))

    def role_id(self, name: str) -> int:
        return self._as_id(self.data["ruoli"].get(name))

    def set_role_id(self, name: str, role_id: int) -> bool:
        if self.role_id(name) == role_id:
            return False
        self.data["ruoli"][name] = role_id
        return True

    def save(self) -> None:
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temp, self.path)
