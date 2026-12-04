from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from core.constants import COLOR_ACCENT
from core.embeds import (
    brand_embed,
    discount_embed,
    store_embed,
    store_link_view,
)
from core.responses import respond_error
from core.utils import is_valid_url, truncate

logger = logging.getLogger(__name__)


class Community(commands.Cog, name="Community"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.config = bot.config

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        if message.channel.id != self.config.channel_id("richieste_prodotti"):
            return
        if not isinstance(message.channel, discord.TextChannel):
            return

        content = message.content.strip() if message.content else ""
        attachments = [
            f"📎 [{attachment.filename}]({attachment.url})"
            for attachment in message.attachments
        ]
        description = content
        if attachments:
            description = "\n\n".join(part for part in (content, "\n".join(attachments)) if part)
        if not description:
            return

        embed = brand_embed(
            "Nuovo suggerimento",
            truncate(description, 4000),
            color=COLOR_ACCENT,
        )
        embed.set_author(
            name=f"Suggerimento di {message.author.display_name}",
            icon_url=message.author.display_avatar.url,
        )
        embed.timestamp = message.created_at
        embed.set_footer(text="DropLab™ • Suggerimenti prodotto")

        image = next(
            (
                attachment.url
                for attachment in message.attachments
                if attachment.content_type and attachment.content_type.startswith("image/")
            ),
            None,
        )
        if image:
            embed.set_image(url=image)

        try:
            suggestion = await message.channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile ripubblicare un suggerimento.")
            return

        for emoji in ("👍", "👎"):
            try:
                await suggestion.add_reaction(emoji)
            except discord.HTTPException:
                logger.exception("Impossibile aggiungere la reazione %s.", emoji)

        try:
            await message.delete()
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile eliminare il messaggio originale del suggerimento.")

    @app_commands.command(
        name="store",
        description="Apri lo Store ufficiale DropLab™.",
    )
    @app_commands.guild_only()
    async def store(self, interaction: discord.Interaction) -> None:
        if not is_valid_url(self.config.store_url):
            await respond_error(
                interaction,
                "Il link dello Store non è configurato correttamente.",
                title="Store non disponibile",
            )
            return

        await interaction.response.send_message(
            embed=store_embed(self.config.store_url),
            view=store_link_view(self.config.store_url),
            ephemeral=True,
        )

    @app_commands.command(
        name="sconto",
        description="Mostra il codice sconto esclusivo della community.",
    )
    @app_commands.guild_only()
    async def discount(self, interaction: discord.Interaction) -> None:
        if not is_valid_url(self.config.store_url):
            await respond_error(
                interaction,
                "Il link dello Store non è configurato correttamente.",
                title="Store non disponibile",
            )
            return

        await interaction.response.send_message(
            embed=discount_embed(self.config.discount_code, self.config.store_url),
            view=store_link_view(
                self.config.store_url,
                label="Usa il codice sullo Store",
                emoji="🎁",
            ),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Community(bot))
