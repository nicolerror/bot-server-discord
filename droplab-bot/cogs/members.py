from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from core.constants import COLOR_MUTED
from core.embeds import store_link_view, welcome_embed
from core.utils import get_channel, get_guild

logger = logging.getLogger(__name__)


def _base_permissions() -> discord.Permissions:
    return discord.Permissions(
        view_channel=True,
        send_messages=True,
        read_message_history=True,
        add_reactions=True,
        use_external_emojis=True,
        embed_links=True,
        attach_files=True,
        connect=True,
        speak=True,
        use_application_commands=True,
        change_nickname=True,
    )


class Members(commands.Cog, name="Membri"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._lock = asyncio.Lock()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        guild = get_guild(self.bot, self.bot.config.guild_id)
        if guild is None:
            logger.warning("Server configurato non trovato: impossibile preparare i ruoli.")
            return
        await self.ensure_roles(guild)

    async def ensure_roles(self, guild: discord.Guild) -> dict[str, discord.Role | None]:
        async with self._lock:
            roles = {
                "cliente": await self._resolve_role(
                    guild,
                    key="cliente",
                    name="Cliente",
                    color=0xF59E0B,
                ),
                "membro": await self._resolve_role(
                    guild,
                    key="membro",
                    name="Membro",
                    color=COLOR_MUTED,
                ),
            }
            try:
                self.bot.config.save()
            except OSError:
                logger.exception("Impossibile salvare gli ID dei ruoli in config.json.")
            return roles

    async def _resolve_role(
        self,
        guild: discord.Guild,
        *,
        key: str,
        name: str,
        color: int,
    ) -> discord.Role | None:
        configured_id = self.bot.config.role_id(key)
        if configured_id:
            role = guild.get_role(configured_id)
            if role is not None:
                return role

        role = next((item for item in guild.roles if item.name.casefold() == name.casefold()), None)
        if role is not None:
            if self.bot.config.set_role_id(key, role.id):
                logger.info("Ruolo %s collegato all'ID %s.", name, role.id)
            return role

        try:
            role = await guild.create_role(
                name=name,
                colour=discord.Colour(color),
                permissions=_base_permissions(),
                hoist=False,
                mentionable=False,
                reason="Configurazione automatica DropLab™",
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile creare il ruolo %s.", name)
            return None

        self.bot.config.set_role_id(key, role.id)
        logger.info("Ruolo %s creato con ID %s.", name, role.id)
        return role

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        if self.bot.config.guild_id and member.guild.id != self.bot.config.guild_id:
            return

        roles = await self.ensure_roles(member.guild)
        member_role = roles.get("membro")
        if member_role is not None and member_role not in member.roles:
            try:
                await member.add_roles(member_role, reason="Ruolo automatico DropLab™")
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Impossibile assegnare il ruolo Membro a %s.", member)

        channel = await get_channel(self.bot, self.bot.config.channel_id("benvenuto"))
        if not isinstance(channel, discord.TextChannel):
            logger.warning("Canale di benvenuto non configurato o non valido.")
            return

        view = store_link_view(self.bot.config.store_url)
        try:
            await channel.send(
                content=member.mention,
                embed=welcome_embed(member),
                view=view,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False,
                    roles=False,
                    users=True,
                ),
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile inviare il messaggio di benvenuto.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Members(bot))
