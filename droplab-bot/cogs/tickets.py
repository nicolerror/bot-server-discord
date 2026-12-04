from __future__ import annotations

import asyncio
import io
import logging
from datetime import datetime, timezone
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from core.checks import admin_only, has_staff_role
from core.constants import (
    COLOR_MUTED,
    COLOR_PRIMARY,
    TICKET_CLOSE_DELAY,
)
from core.embeds import brand_embed, success_embed
from core.responses import respond_error, respond_success
from core.shopify import (
    ShopifyError,
    email_matches,
    financial_status_label,
    fulfillment_status_label,
    order_items,
    order_total,
    order_tracking,
)
from core.transcripts import build_transcript
from core.utils import (
    discord_timestamp,
    format_datetime,
    get_channel,
    now_iso,
    sanitize_channel_name,
    ticket_label,
)
from cogs.ticket_ui import (
    OrderTicketModal,
    QuoteTicketModal,
    TicketControlView,
    TicketPanelView,
    panel_embed,
    ticket_embed,
)

logger = logging.getLogger(__name__)


class Tickets(commands.Cog, name="Ticket"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.store = bot.store
        self.config = bot.config
        self.shopify = bot.shopify
        self.panel_view = TicketPanelView(self)
        self.control_view = TicketControlView(self)
        self.order_modal_template = OrderTicketModal(self)
        self.quote_modal_template = QuoteTicketModal(self)
        self._open_lock = asyncio.Lock()
        self._closing: set[int] = set()
        self._deletion_tasks: set[asyncio.Task] = set()

    async def _active_ticket(
        self,
        guild: discord.Guild,
        user_id: int,
    ) -> dict[str, Any] | None:
        ticket = self.store.active_ticket_for_user(guild.id, user_id)
        if ticket is None:
            return None
        channel = self.bot.get_channel(ticket.get("channel_id", 0))
        if channel is not None:
            return ticket
        await self.store.remove_ticket(ticket["channel_id"])
        return None

    async def _ensure_can_open(self, interaction: discord.Interaction) -> bool:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await respond_error(interaction, "Questa operazione è disponibile solo nel server.")
            return False

        active = await self._active_ticket(interaction.guild, interaction.user.id)
        if active is not None:
            await respond_error(
                interaction,
                f"Hai già un ticket aperto: <#{active['channel_id']}>.",
                title="Ticket già aperto",
            )
            return False
        return True

    async def open_order_modal(self, interaction: discord.Interaction) -> None:
        if await self._ensure_can_open(interaction):
            await interaction.response.send_modal(OrderTicketModal(self))

    async def open_quote_modal(self, interaction: discord.Interaction) -> None:
        if await self._ensure_can_open(interaction):
            await interaction.response.send_modal(QuoteTicketModal(self))

    async def open_support_ticket(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self._create_ticket(interaction, "support", {})

    async def submit_ticket_modal(
        self,
        interaction: discord.Interaction,
        *,
        ticket_type: str,
        details: dict[str, str],
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self._create_ticket(interaction, ticket_type, details)

    async def submit_order_ticket(
        self,
        interaction: discord.Interaction,
        *,
        order_number: str,
        contact: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        details = {
            "Numero ordine": order_number,
            "Email / prodotto": contact,
        }
        if self.config.shopify_enabled:
            try:
                details.update(
                    await self._verify_shopify_order(order_number, contact)
                )
            except ShopifyError as exc:
                logger.warning(
                    "Verifica Shopify non riuscita per l'ordine %s: %s",
                    order_number,
                    exc,
                )
                details["Verifica Shopify"] = (
                    "⚠️ Verifica automatica non disponibile. "
                    "Lo staff controllerà manualmente."
                )
        await self._create_ticket(interaction, "order", details)

    async def _verify_shopify_order(
        self,
        order_number: str,
        contact: str,
    ) -> dict[str, str]:
        order = await self.shopify.find_order(order_number)
        if order is None:
            return {
                "Verifica Shopify": (
                    "⚠️ Ordine non trovato automaticamente. "
                    "Lo staff verificherà manualmente."
                )
            }

        contact = contact.strip()
        if "@" not in contact:
            return {
                "Verifica Shopify": (
                    "ℹ️ Ordine trovato, ma per la verifica automatica serve "
                    "l'email usata su Shopify. Lo staff controllerà manualmente."
                )
            }

        if not email_matches(order, contact):
            return {
                "Verifica Shopify": (
                    "⚠️ Email non corrispondente all'ordine. "
                    "Lo staff verificherà manualmente."
                )
            }

        details = {
            "Verifica Shopify": "✅ Ordine verificato",
            "Stato pagamento": financial_status_label(order),
            "Stato evasione": fulfillment_status_label(order),
            "Totale": order_total(order),
            "Prodotti": order_items(order),
        }
        tracking = order_tracking(order)
        if tracking:
            details["Tracking"] = tracking
        created_at = order.get("created_at")
        if created_at:
            details["Data ordine"] = format_datetime(
                created_at,
                self.config.timezone,
                "%d/%m/%Y %H:%M",
            )
        return details

    async def _staff_roles(self, guild: discord.Guild) -> list[discord.Role]:
        roles = [guild.get_role(role_id) for role_id in self.config.staff_role_ids]
        if any(role is None for role in roles):
            try:
                await guild.fetch_roles()
            except discord.HTTPException:
                pass
            roles = [guild.get_role(role_id) for role_id in self.config.staff_role_ids]
        return [role for role in roles if role is not None]

    async def _create_ticket(
        self,
        interaction: discord.Interaction,
        ticket_type: str,
        details: dict[str, str],
    ) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            await respond_error(interaction, "Questa operazione è disponibile solo nel server.")
            return

        async with self._open_lock:
            active = await self._active_ticket(guild, member.id)
            if active is not None:
                await respond_error(
                    interaction,
                    f"Hai già un ticket aperto: <#{active['channel_id']}>.",
                    title="Ticket già aperto",
                )
                return

            category = await get_channel(self.bot, self.config.category_id("supporto"))
            if not isinstance(category, discord.CategoryChannel):
                await respond_error(
                    interaction,
                    "La categoria di supporto non è configurata correttamente. Contatta un amministratore.",
                    title="Configurazione mancante",
                )
                return

            staff_roles = await self._staff_roles(guild)
            if len(staff_roles) != len(self.config.staff_role_ids):
                await respond_error(
                    interaction,
                    "Uno o più ruoli staff non esistono nel server. Contatta un amministratore.",
                    title="Configurazione ruoli non valida",
                )
                return

            overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                member: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    attach_files=True,
                    read_message_history=True,
                ),
            }
            for role in staff_roles:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    manage_messages=True,
                    attach_files=True,
                    read_message_history=True,
                )

            try:
                channel = await guild.create_text_channel(
                    name=f"ticket-{sanitize_channel_name(member.name)}",
                    category=category,
                    overwrites=overwrites,
                    reason=f"Ticket DropLab aperto da {member}",
                )
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Impossibile creare il canale ticket per %s.", member.id)
                await respond_error(
                    interaction,
                    "Non sono riuscito a creare il canale del ticket. Riprova più tardi.",
                    title="Creazione non riuscita",
                )
                return

            ticket = {
                "channel_id": channel.id,
                "guild_id": guild.id,
                "owner_id": member.id,
                "owner_name": str(member),
                "type": ticket_type,
                "details": details,
                "created_at": now_iso(),
                "claimed_by": None,
                "claimed_by_name": None,
                "claimed_at": None,
                "panel_message_id": None,
            }

            try:
                await self.store.add_ticket(ticket)
                panel_message = await channel.send(
                    content=member.mention,
                    embed=ticket_embed(ticket),
                    view=TicketControlView(self),
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False,
                        roles=False,
                        users=True,
                    ),
                )
                ticket["panel_message_id"] = panel_message.id
                await self.store.update_ticket(channel.id, panel_message_id=panel_message.id)
            except Exception:
                logger.exception("Impossibile completare l'apertura del ticket.")
                await self.store.remove_ticket(channel.id)
                try:
                    await channel.delete(reason="Errore durante l'apertura del ticket")
                except discord.HTTPException:
                    pass
                await respond_error(
                    interaction,
                    "Non sono riuscito a completare l'apertura del ticket. Riprova più tardi.",
                    title="Apertura non riuscita",
                )
                return

            await respond_success(
                interaction,
                (
                    f"Il tuo ticket è stato aperto in {channel.mention}.\n"
                    "Un membro dello staff ti risponderà il prima possibile."
                ),
                title="Ticket aperto",
            )

    async def claim_ticket(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if (
            guild is None
            or not isinstance(interaction.user, discord.Member)
            or not isinstance(channel, discord.TextChannel)
        ):
            await respond_error(interaction, "Operazione disponibile solo in un ticket.")
            return

        if not has_staff_role(interaction.user, self.config.staff_role_ids):
            await respond_error(
                interaction,
                "Solo lo staff può prendere in carico un ticket.",
                title="Permessi insufficienti",
            )
            return

        if channel.id in self._closing:
            await respond_error(interaction, "Il ticket è già in fase di chiusura.")
            return

        ticket = self.store.get_ticket(channel.id)
        if ticket is None:
            await respond_error(interaction, "Questo ticket non è più attivo.")
            return

        await interaction.response.defer(ephemeral=True)
        updated = await self.store.update_ticket(
            channel.id,
            claimed_by=interaction.user.id,
            claimed_by_name=str(interaction.user),
            claimed_at=now_iso(),
        )
        if updated is None:
            await respond_error(interaction, "Questo ticket non è più attivo.")
            return

        if interaction.message is not None:
            try:
                await interaction.message.edit(embed=ticket_embed(updated))
            except discord.HTTPException:
                logger.exception("Impossibile aggiornare il pannello del ticket.")
        await interaction.followup.send(
            embed=success_embed("Ticket preso in carico", "Il ticket ora è assegnato a te."),
            ephemeral=True,
        )

    async def close_ticket(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if (
            guild is None
            or not isinstance(interaction.user, discord.Member)
            or not isinstance(channel, discord.TextChannel)
        ):
            await respond_error(interaction, "Operazione disponibile solo in un ticket.")
            return

        ticket = self.store.get_ticket(channel.id)
        if ticket is None:
            await respond_error(interaction, "Questo ticket non è più attivo.")
            return

        is_staff = has_staff_role(interaction.user, self.config.staff_role_ids)
        if interaction.user.id != ticket.get("owner_id") and not is_staff:
            await respond_error(
                interaction,
                "Solo il cliente che ha aperto il ticket o lo staff può chiuderlo.",
                title="Permessi insufficienti",
            )
            return

        if channel.id in self._closing:
            await respond_error(interaction, "La chiusura del ticket è già in corso.")
            return

        self._closing.add(channel.id)
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)
            await self._perform_close(
                interaction,
                guild=guild,
                channel=channel,
                ticket=ticket,
                is_staff=is_staff,
            )
        finally:
            self._closing.discard(channel.id)

    async def _perform_close(
        self,
        interaction: discord.Interaction,
        *,
        guild: discord.Guild,
        channel: discord.TextChannel,
        ticket: dict[str, Any],
        is_staff: bool,
    ) -> None:
        log_channel = await get_channel(self.bot, self.config.channel_id("log_transcript"))
        if not isinstance(log_channel, discord.TextChannel):
            await respond_error(
                interaction,
                "Il canale log delle trascrizioni non è configurato correttamente.",
                title="Configurazione mancante",
            )
            return

        owner: discord.abc.User | None = guild.get_member(ticket["owner_id"])
        if owner is None:
            try:
                owner = await self.bot.fetch_user(ticket["owner_id"])
            except (discord.NotFound, discord.HTTPException):
                owner = None

        try:
            transcript, message_count = await build_transcript(
                channel,
                ticket,
                owner,
                interaction.user,
                self.config.timezone,
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile generare la trascrizione del ticket.")
            await respond_error(
                interaction,
                "Non sono riuscito a leggere la cronologia del ticket. Riprova.",
                title="Trascrizione non riuscita",
            )
            return

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        transcript_file = discord.File(
            io.BytesIO(transcript.encode("utf-8")),
            filename=f"transcript-{channel.name}-{timestamp}.txt",
        )
        log_embed = brand_embed(
            "Ticket chiuso",
            f"La trascrizione del ticket **#{channel.name}** è disponibile in allegato.",
            color=COLOR_PRIMARY,
        )
        log_embed.add_field(name="Aperto da", value=f"<@{ticket['owner_id']}>", inline=True)
        log_embed.add_field(name="Chiuso da", value=interaction.user.mention, inline=True)
        log_embed.add_field(name="Tipo", value=ticket_label(str(ticket.get("type", "support"))), inline=True)
        log_embed.add_field(name="Messaggi", value=str(message_count), inline=True)
        log_embed.add_field(
            name="Aperto il",
            value=discord_timestamp(ticket.get("created_at")),
            inline=True,
        )

        try:
            log_message = await log_channel.send(embed=log_embed, file=transcript_file)
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile inviare la trascrizione nel canale log.")
            await respond_error(
                interaction,
                "Non sono riuscito a inviare la trascrizione nel canale log. Il ticket è ancora aperto.",
                title="Chiusura non riuscita",
            )
            return

        review_status = "Non prevista"
        if is_staff and interaction.user.id != ticket["owner_id"]:
            reviews = self.bot.get_cog("Reviews")
            if reviews is None:
                review_status = "Non inviata (modulo recensioni non disponibile)"
            elif owner is None:
                review_status = "Non inviata (utente non disponibile)"
            else:
                review_status = await reviews.send_review_prompt(owner, ticket)

        closing_embed = brand_embed(
            "Ticket chiuso",
            (
                f"Ticket chiuso da {interaction.user.mention}.\n"
                f"La trascrizione è stata inviata nel canale log.\n"
                f"Il canale verrà eliminato tra **{TICKET_CLOSE_DELAY} secondi**."
            ),
            color=COLOR_MUTED,
        )
        try:
            await channel.send(embed=closing_embed)
        except discord.HTTPException:
            logger.exception("Impossibile inviare il messaggio di chiusura nel ticket.")

        await self.store.remove_ticket(channel.id)
        confirmation = (
            f"Ticket chiuso. Trascrizione inviata in {log_channel.mention}.\n"
            f"Recensione in DM: **{review_status}**.\n"
            f"[Apri la trascrizione]({log_message.jump_url})"
        )
        task = asyncio.create_task(self._delete_channel_later(channel))
        self._deletion_tasks.add(task)
        task.add_done_callback(self._deletion_tasks.discard)
        try:
            await interaction.followup.send(
                embed=success_embed("Ticket chiuso", confirmation),
                ephemeral=True,
            )
        except discord.HTTPException:
            logger.exception("Impossibile inviare la conferma di chiusura del ticket.")

    async def _delete_channel_later(self, channel: discord.TextChannel) -> None:
        await asyncio.sleep(TICKET_CLOSE_DELAY)
        try:
            await channel.delete(reason="Ticket DropLab chiuso")
        except discord.NotFound:
            return
        except discord.HTTPException:
            logger.exception("Impossibile eliminare il canale ticket %s.", channel.id)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        if self.store.get_ticket(channel.id) is not None:
            await self.store.remove_ticket(channel.id)

    @app_commands.command(
        name="setup-ticket",
        description="Pubblica il pannello di assistenza DropLab™.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.guild_only()
    @admin_only()
    async def setup_ticket(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = await get_channel(self.bot, self.config.channel_id("ticket"))
        if not isinstance(channel, discord.TextChannel):
            await respond_error(
                interaction,
                "Il canale ticket non è configurato correttamente.",
                title="Configurazione mancante",
            )
            return

        try:
            await channel.send(embed=panel_embed(), view=TicketPanelView(self))
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile pubblicare il pannello ticket.")
            await respond_error(
                interaction,
                "Non sono riuscito a pubblicare il pannello nel canale ticket.",
            )
            return

        await respond_success(
            interaction,
            f"Pannello di assistenza pubblicato in {channel.mention}.",
            title="Setup completato",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tickets(bot))
