from __future__ import annotations

import logging

import discord

from .responses import respond_error

logger = logging.getLogger(__name__)


class DropLabView(discord.ui.View):
    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item,
    ) -> None:
        logger.exception("Errore nella view %s (item %s).", self.__class__.__name__, item)
        await respond_error(
            interaction,
            "Si è verificato un errore imprevisto. Riprova tra qualche istante.",
        )


class DropLabModal(discord.ui.Modal):
    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        logger.exception("Errore nel modal %s.", self.__class__.__name__, exc_info=error)
        await respond_error(
            interaction,
            "Si è verificato un errore imprevisto. Riprova tra qualche istante.",
        )
