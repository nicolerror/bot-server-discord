from __future__ import annotations

import discord

from .constants import (
    BRAND,
    BRAND_TAGLINE,
    COLOR_DANGER,
    COLOR_PRIMARY,
    COLOR_SECONDARY,
    COLOR_SUCCESS,
    FOOTER_TEXT,
)
from .utils import is_valid_url


def brand_embed(
    title: str | None = None,
    description: str | None = None,
    *,
    color: int = COLOR_PRIMARY,
) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    embed.set_footer(text=FOOTER_TEXT)
    embed.timestamp = discord.utils.utcnow()
    return embed


def success_embed(title: str, description: str | None = None) -> discord.Embed:
    return brand_embed(f"✅ {title}", description, color=COLOR_SUCCESS)


def error_embed(title: str, description: str | None = None) -> discord.Embed:
    return brand_embed(f"❌ {title}", description, color=COLOR_DANGER)


def warning_embed(title: str, description: str | None = None) -> discord.Embed:
    return brand_embed(f"⚠️ {title}", description, color=COLOR_SECONDARY)


def store_link_view(
    url: str,
    *,
    label: str = "Visita lo Store",
    emoji: str = "🛍️",
) -> discord.ui.View | None:
    if not is_valid_url(url):
        return None
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            style=discord.ButtonStyle.link,
            label=label,
            emoji=emoji,
            url=url,
        )
    )
    return view


def welcome_embed(member: discord.Member) -> discord.Embed:
    count = member.guild.member_count or len(member.guild.members)
    embed = brand_embed(
        f"Benvenuto in {BRAND}",
        (
            f"Ciao {member.mention}, siamo felici di averti qui.\n\n"
            "Esplora i nostri prodotti digitali e le configurazioni Minecraft. "
            "Il team DropLab™ è a disposizione per ogni esigenza."
        ),
        color=COLOR_SECONDARY,
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="Membro", value=f"**#{count}**", inline=True)
    embed.add_field(name="Community", value="**DropLab™**", inline=True)
    embed.add_field(
        name="Regolamento",
        value="Leggi il regolamento del server prima di partecipare alla community.",
        inline=False,
    )
    embed.add_field(
        name="Store ufficiale",
        value="Prodotti digitali e configurazioni su misura.",
        inline=False,
    )
    return embed


def store_embed(store_url: str) -> discord.Embed:
    embed = brand_embed(
        f"🛍️ {BRAND} Store",
        (
            "Scopri prodotti digitali, plugin e configurazioni server Minecraft "
            "realizzate dal team DropLab™.\n\n"
            "Acquisto sicuro, consegna rapida e supporto dedicato."
        ),
        color=COLOR_PRIMARY,
    )
    embed.add_field(name="Prodotti digitali", value="Pronti per la consegna.", inline=True)
    embed.add_field(name="Configurazioni Minecraft", value="Su misura per il tuo server.", inline=True)
    embed.add_field(name="Store", value=store_url, inline=False)
    return embed


def discount_embed(discount_code: str, store_url: str) -> discord.Embed:
    embed = brand_embed(
        "🎁 Codice sconto esclusivo",
        (
            f"Usa il codice **`{discount_code}`** al checkout per ottenere "
            "uno sconto dedicato alla community Discord.\n\n"
            "Il codice è valido sullo Store ufficiale DropLab™."
        ),
        color=COLOR_SECONDARY,
    )
    embed.add_field(name="Codice", value=f"`{discount_code}`", inline=True)
    embed.add_field(name="Store", value=store_url, inline=True)
    embed.set_footer(text=f"{BRAND} • {BRAND_TAGLINE}")
    return embed
