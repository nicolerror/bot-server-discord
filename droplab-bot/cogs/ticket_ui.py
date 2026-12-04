from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord

from core.constants import (
    COLOR_PRIMARY,
    COLOR_SECONDARY,
    CustomID,
    TICKET_EMOJIS,
)
from core.embeds import brand_embed
from core.ui import DropLabModal, DropLabView
from core.utils import discord_timestamp, ticket_label

if TYPE_CHECKING:
    from cogs.tickets import Tickets


def panel_embed() -> discord.Embed:
    embed = brand_embed(
        "Assistenza DropLab™",
        (
            "Scegli il tipo di richiesta qui sotto.\n"
            "Apriremo un canale privato dedicato a te e al team di supporto."
        ),
        color=COLOR_PRIMARY,
    )
    embed.add_field(
        name="🛒 Consegna / Info Ordine",
        value="Per ricevere un prodotto digitale o verificare un ordine Shopify.",
        inline=False,
    )
    embed.add_field(
        name="🛠️ Preventivo Custom",
        value="Per una configurazione server Minecraft personalizzata.",
        inline=False,
    )
    embed.add_field(
        name="❓ Assistenza Tecnica",
        value="Per problemi con un prodotto o un servizio già acquistato.",
        inline=False,
    )
    embed.set_footer(text="DropLab™ • Supporto rapido e dedicato")
    return embed


def ticket_embed(ticket: dict[str, Any]) -> discord.Embed:
    ticket_type = str(ticket.get("type", "support"))
    claimed_by = ticket.get("claimed_by")
    embed = brand_embed(
        "Ticket aperto",
        (
            "Grazie per averci contattato. Un membro dello staff prenderà in carico "
            "la richiesta il prima possibile."
        ),
        color=COLOR_SECONDARY if claimed_by else COLOR_PRIMARY,
    )
    embed.add_field(name="Cliente", value=f"<@{ticket['owner_id']}>", inline=True)
    embed.add_field(name="Tipo", value=ticket_label(ticket_type), inline=True)
    embed.add_field(
        name="Aperto il",
        value=discord_timestamp(ticket.get("created_at")),
        inline=True,
    )
    if claimed_by:
        embed.add_field(name="Stato", value=f"In carico a <@{claimed_by}>", inline=False)
    else:
        embed.add_field(name="Stato", value="In attesa di presa in carico", inline=False)

    details = ticket.get("details") or {}
    if isinstance(details, dict):
        for label, value in details.items():
            if value:
                embed.add_field(name=str(label), value=str(value), inline=False)

    embed.add_field(
        name="Come procedere",
        value=(
            "Descrivi la richiesta e allega eventuali screenshot o file utili. "
            "Puoi chiudere il ticket quando tutto è risolto."
        ),
        inline=False,
    )
    embed.set_footer(text="DropLab™ • Ticket privato")
    return embed


class TicketPanelView(DropLabView):
    def __init__(self, cog: "Tickets") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Consegna / Info Ordine",
        emoji=TICKET_EMOJIS["order"],
        style=discord.ButtonStyle.primary,
        custom_id=CustomID.TICKET_PANEL_ORDER,
    )
    async def order_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await self.cog.open_order_modal(interaction)

    @discord.ui.button(
        label="Preventivo Custom",
        emoji=TICKET_EMOJIS["quote"],
        style=discord.ButtonStyle.secondary,
        custom_id=CustomID.TICKET_PANEL_QUOTE,
    )
    async def quote_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await self.cog.open_quote_modal(interaction)

    @discord.ui.button(
        label="Assistenza Tecnica",
        emoji=TICKET_EMOJIS["support"],
        style=discord.ButtonStyle.success,
        custom_id=CustomID.TICKET_PANEL_SUPPORT,
    )
    async def support_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await self.cog.open_support_ticket(interaction)


class TicketControlView(DropLabView):
    def __init__(self, cog: "Tickets") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Prendi in carico",
        emoji="🙋",
        style=discord.ButtonStyle.success,
        custom_id=CustomID.TICKET_CLAIM,
    )
    async def claim_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await self.cog.claim_ticket(interaction)

    @discord.ui.button(
        label="Chiudi Ticket",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id=CustomID.TICKET_CLOSE,
    )
    async def close_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await self.cog.close_ticket(interaction)


class OrderTicketModal(DropLabModal):
    order_number = discord.ui.TextInput(
        label="Numero d'ordine Shopify",
        placeholder="Es. #1001",
        custom_id=CustomID.FIELD_ORDER_NUMBER,
        min_length=1,
        max_length=100,
    )
    contact = discord.ui.TextInput(
        label="Email o prodotto",
        placeholder="Email usata su Shopify (consigliata) oppure nome del prodotto",
        custom_id=CustomID.FIELD_ORDER_CONTACT,
        min_length=2,
        max_length=200,
    )

    def __init__(self, cog: "Tickets") -> None:
        super().__init__(title="Consegna / Info ordine", custom_id=CustomID.MODAL_ORDER)
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit_order_ticket(
            interaction,
            order_number=str(self.order_number.value or "").strip(),
            contact=str(self.contact.value or "").strip(),
        )


class QuoteTicketModal(DropLabModal):
    server_type = discord.ui.TextInput(
        label="Tipo di server / prodotto",
        placeholder="Es. Survival con economy e claim",
        custom_id=CustomID.FIELD_QUOTE_TYPE,
        min_length=2,
        max_length=200,
    )
    version = discord.ui.TextInput(
        label="Versione Minecraft",
        placeholder="Es. 1.21.4 Paper",
        custom_id=CustomID.FIELD_QUOTE_VERSION,
        min_length=1,
        max_length=50,
    )
    budget = discord.ui.TextInput(
        label="Budget indicativo",
        placeholder="Es. 150 €",
        custom_id=CustomID.FIELD_QUOTE_BUDGET,
        min_length=1,
        max_length=50,
    )

    def __init__(self, cog: "Tickets") -> None:
        super().__init__(title="Preventivo Custom", custom_id=CustomID.MODAL_QUOTE)
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit_ticket_modal(
            interaction,
            ticket_type="quote",
            details={
                "Tipo di server / prodotto": str(self.server_type.value or "").strip(),
                "Versione Minecraft": str(self.version.value or "").strip(),
                "Budget indicativo": str(self.budget.value or "").strip(),
            },
        )
