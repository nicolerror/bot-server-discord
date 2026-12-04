from __future__ import annotations

import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord

from .constants import TICKET_LABELS


def get_guild(bot: Any, guild_id: int) -> discord.Guild | None:
    guild = bot.get_guild(guild_id) if guild_id else None
    if guild is not None:
        return guild
    if len(bot.guilds) == 1:
        return bot.guilds[0]
    return None


async def get_channel(bot: Any, channel_id: int) -> discord.abc.GuildChannel | None:
    if not channel_id:
        return None
    channel = bot.get_channel(channel_id)
    if channel is not None:
        return channel
    try:
        return await bot.fetch_channel(channel_id)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return None


def ticket_label(ticket_type: str) -> str:
    return TICKET_LABELS.get(ticket_type, "Richiesta generica")


def sanitize_channel_name(username: str) -> str:
    base = re.sub(r"[^a-z0-9._-]+", "-", username.casefold()).strip("-._")
    return (base or "utente")[:80]


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def stars(rating: int) -> str:
    return "⭐" * rating + "☆" * (5 - rating)


def is_valid_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now_utc().isoformat()


def parse_datetime(value: str | datetime | None) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@lru_cache(maxsize=8)
def timezone_for(name: str) -> timezone | ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now().astimezone().tzinfo or timezone.utc


def format_datetime(
    value: str | datetime | None,
    timezone_name: str,
    fmt: str = "%d/%m/%Y %H:%M",
) -> str:
    parsed = parse_datetime(value)
    if parsed is None:
        return "—"
    return parsed.astimezone(timezone_for(timezone_name)).strftime(fmt)


def discord_timestamp(value: str | datetime | None, style: str = "f") -> str:
    parsed = parse_datetime(value)
    if parsed is None:
        return "—"
    return f"<t:{int(parsed.timestamp())}:{style}>"
