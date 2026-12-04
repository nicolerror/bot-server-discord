from __future__ import annotations

import logging
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from core.checks import is_staff_or_admin, staff_or_admin_only
from core.constants import (
    COLOR_MUTED,
    COLOR_PRIMARY,
    COLOR_SECONDARY,
    CustomID,
)
from core.embeds import brand_embed, store_link_view
from core.responses import respond_error, respond_success
from core.shopify import ShopifyError, product_price, strip_html
from core.ui import DropLabModal
from core.utils import get_channel, is_valid_url, truncate

logger = logging.getLogger(__name__)


class NewProductModal(DropLabModal):
    name = discord.ui.TextInput(
        label="Nome prodotto",
        placeholder="Es. Configurazione Survival Pro",
        custom_id=CustomID.FIELD_PRODUCT_NAME,
        min_length=2,
        max_length=100,
    )
    description = discord.ui.TextInput(
        label="Descrizione",
        placeholder="Descrivi il prodotto, i plugin inclusi e i punti di forza.",
        style=discord.TextStyle.paragraph,
        custom_id=CustomID.FIELD_PRODUCT_DESCRIPTION,
        min_length=10,
        max_length=1500,
    )
    price = discord.ui.TextInput(
        label="Prezzo",
        placeholder="Es. 49,90 € oppure 149 €",
        custom_id=CustomID.FIELD_PRODUCT_PRICE,
        min_length=1,
        max_length=50,
    )

    def __init__(self, cog: "Catalog") -> None:
        super().__init__(title="Nuovo prodotto", custom_id=CustomID.MODAL_PRODUCT)
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.publish_product(
            interaction,
            name=str(self.name.value or "").strip(),
            description=str(self.description.value or "").strip(),
            price=str(self.price.value or "").strip(),
        )


class Catalog(commands.Cog, name="Catalogo"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.config = bot.config
        self.store = bot.store
        self.shopify = bot.shopify
        self.product_modal_template = NewProductModal(self)

    async def publish_product(
        self,
        interaction: discord.Interaction,
        *,
        name: str,
        description: str,
        price: str,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await respond_error(interaction, "Operazione disponibile solo nel server.")
            return
        if not is_staff_or_admin(interaction.user, self.config.staff_role_ids):
            await respond_error(
                interaction,
                "Solo lo staff può pubblicare nuovi prodotti.",
                title="Permessi insufficienti",
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        if not is_valid_url(self.config.store_url):
            await respond_error(
                interaction,
                "Il link dello Store Shopify non è configurato correttamente.",
                title="Configurazione mancante",
            )
            return

        embed = brand_embed(name, description, color=COLOR_PRIMARY)
        embed.add_field(name="Prezzo", value=price, inline=True)
        embed.add_field(name="Codice sconto", value=f"`{self.config.discount_code}`", inline=True)
        embed.add_field(name="Consegna", value="Digitale", inline=True)
        embed.set_footer(text="DropLab™ • Catalogo ufficiale")

        await self._publish_embed(interaction, embed, self.config.store_url)

    async def _publish_embed(
        self,
        interaction: discord.Interaction,
        embed: discord.Embed,
        button_url: str,
        *,
        action: str = "pubblicato",
    ) -> None:
        channel = await get_channel(self.bot, self.config.channel_id("catalogo"))
        if not isinstance(channel, discord.TextChannel):
            await respond_error(
                interaction,
                "Il canale catalogo non è configurato correttamente.",
                title="Configurazione mancante",
            )
            return

        try:
            message = await channel.send(
                embed=embed,
                view=store_link_view(
                    button_url,
                    label="Acquista su Shopify",
                    emoji="🛒",
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile pubblicare un prodotto nel catalogo.")
            await respond_error(
                interaction,
                "Non sono riuscito a pubblicare il prodotto nel catalogo.",
            )
            return

        await respond_success(
            interaction,
            f"Prodotto {action}: {message.jump_url}",
            title="Catalogo aggiornato",
        )

    def _product_embed(self, product: dict[str, Any]) -> discord.Embed | None:
        title = str(product.get("title") or "").strip()
        if not title:
            return None
        description = strip_html(str(product.get("body_html") or ""))
        embed = brand_embed(
            truncate(title, 256),
            truncate(description, 2000) or "Nessuna descrizione disponibile.",
            color=COLOR_PRIMARY,
        )
        embed.add_field(
            name="Prezzo",
            value=product_price(product, self.config.shopify_currency),
            inline=True,
        )
        availability = (
            "Disponibile"
            if str(product.get("status") or "").lower() == "active"
            else "Non disponibile"
        )
        embed.add_field(name="Disponibilità", value=availability, inline=True)
        embed.add_field(
            name="Codice sconto",
            value=f"`{self.config.discount_code}`",
            inline=True,
        )
        vendor = str(product.get("vendor") or "").strip()
        if vendor:
            embed.add_field(name="Brand", value=truncate(vendor, 1024), inline=True)
        product_type = str(product.get("product_type") or "").strip()
        if product_type:
            embed.add_field(
                name="Categoria",
                value=truncate(product_type, 1024),
                inline=True,
            )
        image = product.get("image")
        if not isinstance(image, dict):
            images = product.get("images")
            if isinstance(images, list) and images:
                image = images[0]
        if isinstance(image, dict) and image.get("src"):
            embed.set_image(url=str(image["src"]))
        embed.set_footer(text="DropLab™ • Catalogo Shopify")
        return embed

    def _product_url(self, product: dict[str, Any]) -> str:
        handle = str(product.get("handle") or "").strip()
        if not handle or not self.config.shopify_domain:
            return ""
        return f"https://{self.config.shopify_domain}/products/{handle}"

    @app_commands.command(
        name="nuovo-prodotto",
        description="Pubblica un nuovo prodotto nel catalogo DropLab™.",
    )
    @app_commands.guild_only()
    @staff_or_admin_only()
    async def new_product(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(NewProductModal(self))

    @app_commands.command(
        name="importa-prodotto",
        description="Importa un prodotto da Shopify nel catalogo DropLab™.",
    )
    @app_commands.describe(prodotto="ID, handle o link del prodotto Shopify.")
    @app_commands.guild_only()
    @staff_or_admin_only()
    async def import_product(
        self,
        interaction: discord.Interaction,
        prodotto: str,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await respond_error(interaction, "Operazione disponibile solo nel server.")
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        if not self.config.shopify_enabled:
            await respond_error(
                interaction,
                "Shopify non è configurato. Inserisci shop_domain e admin_token in config.json.",
                title="Shopify non configurato",
            )
            return

        try:
            product = await self.shopify.fetch_product(prodotto)
        except ShopifyError:
            logger.exception("Impossibile leggere il prodotto da Shopify.")
            await respond_error(
                interaction,
                "Non sono riuscito a leggere il prodotto da Shopify. Riprova tra poco.",
                title="Shopify non disponibile",
            )
            return

        if product is None:
            await respond_error(
                interaction,
                "Prodotto non trovato su Shopify. Controlla ID, handle o link.",
                title="Prodotto non trovato",
            )
            return

        url = self._product_url(product)
        embed = self._product_embed(product)
        if embed is None or not is_valid_url(url):
            await respond_error(
                interaction,
                "Il prodotto Shopify non ha un link valido.",
                title="Dati prodotto incompleti",
            )
            return

        await self._publish_embed(interaction, embed, url, action="importato")

    @staticmethod
    def _status_embed(stato: str, tempi: str, nota: str | None) -> discord.Embed:
        status = {
            "aperto": ("🟢 Aperto", "Stiamo accettando nuovi ordini.", COLOR_PRIMARY),
            "limitato": ("🟣 Limitato", "Disponibilità ridotta: nuovi ordini a numero chiuso.", COLOR_SECONDARY),
            "chiuso": ("⚫ Chiuso", "Nuovi ordini temporaneamente sospesi.", COLOR_MUTED),
        }
        label, description, color = status[stato]
        embed = brand_embed(
            "Stato dei Servizi",
            f"**{label}**\n{description}",
            color=color,
        )
        embed.add_field(name="Tempi di consegna", value=tempi, inline=False)
        if nota:
            embed.add_field(name="Note", value=nota, inline=False)
        embed.set_footer(text="DropLab™ • Ultimo aggiornamento")
        return embed

    @app_commands.command(
        name="stato-servizi",
        description="Aggiorna lo stato operativo dei servizi DropLab™.",
    )
    @app_commands.describe(
        stato="Stato attuale dei servizi.",
        tempi="Tempi di consegna stimati.",
        nota="Nota aggiuntiva opzionale.",
    )
    @app_commands.choices(
        stato=[
            app_commands.Choice(name="Aperto", value="aperto"),
            app_commands.Choice(name="Limitato", value="limitato"),
            app_commands.Choice(name="Chiuso", value="chiuso"),
        ]
    )
    @app_commands.guild_only()
    @staff_or_admin_only()
    async def service_status(
        self,
        interaction: discord.Interaction,
        stato: app_commands.Choice[str],
        tempi: str,
        nota: str | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        tempi = truncate(tempi.strip(), 1024)
        nota = truncate(nota.strip(), 1024) if nota else None
        if not tempi:
            await respond_error(
                interaction,
                "Indica i tempi di consegna stimati.",
                title="Dati mancanti",
            )
            return

        channel = await get_channel(self.bot, self.config.channel_id("stato_servizi"))
        if not isinstance(channel, discord.TextChannel):
            await respond_error(
                interaction,
                "Il canale stato servizi non è configurato correttamente.",
                title="Configurazione mancante",
            )
            return

        embed = self._status_embed(stato.value, tempi, nota)
        stored = self.store.status_message()
        message: discord.Message | None = None

        if stored is not None and stored[0] == channel.id:
            try:
                message = await channel.fetch_message(stored[1])
                await message.edit(embed=embed)
            except discord.NotFound:
                message = None
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Impossibile aggiornare il messaggio di stato.")
                await respond_error(
                    interaction,
                    "Non sono riuscito ad aggiornare il messaggio di stato.",
                )
                return

        if message is None:
            try:
                message = await channel.send(
                    embed=embed,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                await self.store.set_status_message(channel.id, message.id)
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Impossibile pubblicare il messaggio di stato.")
                await respond_error(
                    interaction,
                    "Non sono riuscito a pubblicare lo stato dei servizi.",
                )
                return

        await respond_success(
            interaction,
            f"Stato servizi aggiornato: {message.jump_url}",
            title="Stato aggiornato",
        )

    @app_commands.command(
        name="verifica-cliente",
        description="Assegna il ruolo Cliente a un membro.",
    )
    @app_commands.describe(utente="Membro da verificare come cliente.")
    @app_commands.guild_only()
    @staff_or_admin_only()
    async def verify_customer(
        self,
        interaction: discord.Interaction,
        utente: discord.Member,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await respond_error(interaction, "Operazione disponibile solo nel server.")
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        members = self.bot.get_cog("Membri")
        if members is not None:
            await members.ensure_roles(interaction.guild)

        role = interaction.guild.get_role(self.config.role_id("cliente"))
        if role is None:
            await respond_error(
                interaction,
                "Il ruolo Cliente non è configurato o non esiste più.",
                title="Ruolo non disponibile",
            )
            return

        if role in utente.roles:
            await respond_error(
                interaction,
                f"{utente.mention} possiede già il ruolo {role.mention}.",
                title="Ruolo già assegnato",
            )
            return

        try:
            await utente.add_roles(role, reason=f"Verifica cliente eseguita da {interaction.user}")
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile assegnare il ruolo Cliente a %s.", utente.id)
            await respond_error(
                interaction,
                "Non sono riuscito ad assegnare il ruolo. Controlla la gerarchia dei ruoli.",
            )
            return

        await respond_success(
            interaction,
            f"Il ruolo {role.mention} è stato assegnato a {utente.mention}.",
            title="Cliente verificato",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Catalog(bot))
