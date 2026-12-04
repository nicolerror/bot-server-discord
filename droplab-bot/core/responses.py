from __future__ import annotations

import logging

import discord

from .embeds import error_embed, success_embed

logger = logging.getLogger(__name__)


async def respond(
    interaction: discord.Interaction,
    *,
    embed: discord.Embed | None = None,
    content: str | None = None,
    ephemeral: bool = True,
) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(content=content, embed=embed, ephemeral=ephemeral)
        else:
            await interaction.response.send_message(content=content, embed=embed, ephemeral=ephemeral)
    except discord.HTTPException:
        logger.warning("Impossibile inviare una risposta all'interazione %s.", interaction.id)


async def respond_error(
    interaction: discord.Interaction,
    message: str,
    *,
    title: str = "Operazione non riuscita",
    ephemeral: bool = True,
) -> None:
    await respond(
        interaction,
        embed=error_embed(title, message),
        ephemeral=ephemeral,
    )


async def respond_success(
    interaction: discord.Interaction,
    message: str,
    *,
    title: str = "Operazione completata",
    ephemeral: bool = True,
) -> None:
    await respond(
        interaction,
        embed=success_embed(title, message),
        ephemeral=ephemeral,
    )
