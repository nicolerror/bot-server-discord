from __future__ import annotations

from typing import Any

import discord

from .constants import BRAND, FOOTER_TEXT
from .utils import format_datetime, ticket_label


def _user_line(user: discord.abc.User | None, fallback_id: int | None = None) -> str:
    if user is None:
        return f"ID {fallback_id}" if fallback_id else "Sconosciuto"
    username = getattr(user, "name", "utente")
    display_name = getattr(user, "display_name", username)
    return f"{display_name} (@{username} • {user.id})"


def _message_block(message: discord.Message, timezone_name: str) -> str:
    lines = [
        f"[{format_datetime(message.created_at, timezone_name, '%d/%m/%Y %H:%M:%S')}] "
        f"{_user_line(message.author)}",
    ]
    content = message.content.strip() if message.content else ""
    lines.append(content if content else "(nessun testo)")

    if message.attachments:
        lines.append("Allegati:")
        for attachment in message.attachments:
            lines.append(f"- {attachment.filename}: {attachment.url}")

    if message.embeds:
        for embed in message.embeds:
            label = embed.title or embed.description or "Embed"
            lines.append(f"[Embed] {label[:200]}")

    return "\n".join(lines)


async def build_transcript(
    channel: discord.TextChannel,
    ticket: dict[str, Any],
    owner: discord.abc.User | None,
    closer: discord.abc.User,
    timezone_name: str,
) -> tuple[str, int]:
    lines = [
        "=" * 72,
        f"TRASCRIZIONE TICKET — {BRAND}",
        "=" * 72,
        f"Canale: #{channel.name}",
        f"Tipo: {ticket_label(str(ticket.get('type', 'support')))}",
        f"Aperto da: {_user_line(owner, ticket.get('owner_id'))}",
        f"Aperto il: {format_datetime(ticket.get('created_at'), timezone_name, '%d/%m/%Y %H:%M:%S')}",
    ]

    if ticket.get("claimed_by"):
        lines.append(
            f"Presa in carico da: {ticket.get('claimed_by_name') or ticket['claimed_by']}"
        )
    else:
        lines.append("Presa in carico da: Non assegnato")

    lines.extend(
        [
            f"Chiuso da: {_user_line(closer)}",
            f"Chiuso il: {format_datetime(discord.utils.utcnow(), timezone_name, '%d/%m/%Y %H:%M:%S')}",
            "=" * 72,
            "",
        ]
    )

    count = 0
    async for message in channel.history(limit=None, oldest_first=True):
        count += 1
        lines.append(_message_block(message, timezone_name))
        lines.append("-" * 72)

    lines.extend(["", f"Totale messaggi: {count}", FOOTER_TEXT])
    return "\n".join(lines), count
