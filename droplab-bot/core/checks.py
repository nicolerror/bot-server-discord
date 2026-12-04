from __future__ import annotations

import discord
from discord import app_commands


def has_staff_role(member: discord.Member, staff_role_ids: tuple[int, ...]) -> bool:
    return bool({role.id for role in member.roles}.intersection(staff_role_ids))


def is_staff_or_admin(member: discord.Member, staff_role_ids: tuple[int, ...]) -> bool:
    return member.guild_permissions.administrator or has_staff_role(member, staff_role_ids)


def admin_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return False
        return interaction.user.guild_permissions.administrator

    return app_commands.check(predicate)


def staff_or_admin_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return False
        return is_staff_or_admin(interaction.user, interaction.client.config.staff_role_ids)

    return app_commands.check(predicate)
