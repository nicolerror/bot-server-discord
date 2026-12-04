from __future__ import annotations

import logging
from typing import Any

import discord
from discord.ext import commands

from core.constants import COLOR_SECONDARY, CustomID
from core.embeds import brand_embed
from core.responses import respond_error
from core.ui import DropLabModal, DropLabView
from core.utils import get_channel, get_guild, stars, ticket_label

logger = logging.getLogger(__name__)


class ReviewPromptView(DropLabView):
    def __init__(self, cog: "Reviews") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Lascia una Recensione",
        emoji="⭐",
        style=discord.ButtonStyle.primary,
        custom_id=CustomID.REVIEW_OPEN,
    )
    async def leave_review(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await interaction.response.send_modal(ReviewModal(self.cog))


class ReviewModal(DropLabModal):
    product = discord.ui.TextInput(
        label="Prodotto o servizio ricevuto",
        placeholder="Es. Configurazione Server Minecraft",
        custom_id=CustomID.FIELD_REVIEW_PRODUCT,
        min_length=2,
        max_length=100,
    )
    rating = discord.ui.TextInput(
        label="Valutazione da 1 a 5",
        placeholder="Inserisci un numero da 1 a 5",
        custom_id=CustomID.FIELD_REVIEW_RATING,
        min_length=1,
        max_length=1,
    )
    review_text = discord.ui.TextInput(
        label="La tua recensione",
        placeholder="Raccontaci la tua esperienza con DropLab™",
        style=discord.TextStyle.paragraph,
        custom_id=CustomID.FIELD_REVIEW_TEXT,
        min_length=5,
        max_length=1000,
    )

    def __init__(self, cog: "Reviews") -> None:
        super().__init__(title="Lascia una recensione", custom_id=CustomID.MODAL_REVIEW)
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit_review(
            interaction,
            product=str(self.product.value or "").strip(),
            rating_raw=str(self.rating.value or "").strip(),
            review_text=str(self.review_text.value or "").strip(),
        )


class Reviews(commands.Cog, name="Recensioni"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.prompt_view = ReviewPromptView(self)
        self.modal_template = ReviewModal(self)

    def _guild(self) -> discord.Guild | None:
        return get_guild(self.bot, self.bot.config.guild_id)

    async def send_review_prompt(
        self,
        user: discord.abc.User,
        ticket: dict[str, Any],
    ) -> str:
        embed = brand_embed(
            "Grazie per aver scelto DropLab™",
            (
                f"Ciao {user.mention}, il tuo ticket è stato chiuso.\n\n"
                "Ci farebbe piacere sapere com'è andata la tua esperienza. "
                "La tua recensione aiuta la community a scegliere con più fiducia."
            ),
            color=COLOR_SECONDARY,
        )
        embed.add_field(
            name="Richiesta",
            value=ticket_label(str(ticket.get("type", "support"))),
            inline=True,
        )
        embed.add_field(
            name="La tua opinione conta",
            value="Lascia una recensione in meno di un minuto.",
            inline=True,
        )
        embed.set_footer(text="DropLab™ • Grazie per la fiducia")

        try:
            await user.send(embed=embed, view=ReviewPromptView(self))
        except discord.Forbidden:
            logger.info("DM chiusi per l'utente %s: recensione non inviata.", user.id)
            return "non inviata (DM bloccati)"
        except discord.HTTPException:
            logger.exception("Impossibile inviare il DM di recensione a %s.", user.id)
            return "non inviata (errore Discord)"
        return "inviata"

    async def submit_review(
        self,
        interaction: discord.Interaction,
        *,
        product: str,
        rating_raw: str,
        review_text: str,
    ) -> None:
        await interaction.response.defer()
        if not rating_raw.isdigit() or not 1 <= int(rating_raw) <= 5:
            await respond_error(
                interaction,
                "La valutazione deve essere un numero da 1 a 5. Clicca di nuovo il pulsante e riprova.",
                title="Valutazione non valida",
                ephemeral=False,
            )
            return

        guild = self._guild()
        if guild is None:
            await respond_error(
                interaction,
                "Non riesco a trovare il server DropLab™. Contatta lo staff.",
                ephemeral=False,
            )
            return

        channel = await get_channel(self.bot, self.bot.config.channel_id("recensioni"))
        if not isinstance(channel, discord.TextChannel):
            await respond_error(
                interaction,
                "Il canale delle recensioni non è configurato. Contatta lo staff.",
                ephemeral=False,
            )
            return

        rating = int(rating_raw)
        member = guild.get_member(interaction.user.id)
        display_user = member or interaction.user
        embed = brand_embed(
            "Nuova recensione",
            f"{stars(rating)}  **{rating}/5**",
            color=COLOR_SECONDARY,
        )
        embed.set_author(
            name=display_user.display_name,
            icon_url=display_user.display_avatar.url,
        )
        embed.add_field(name="Prodotto / servizio", value=product, inline=False)
        embed.add_field(name="Recensione", value=review_text, inline=False)
        embed.set_footer(text="Recensione verificata • DropLab™")

        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Impossibile pubblicare una recensione.")
            await respond_error(
                interaction,
                "Non sono riuscito a pubblicare la recensione. Contatta lo staff.",
                ephemeral=False,
            )
            return

        confirmation = brand_embed(
            "Recensione pubblicata",
            (
                "Grazie per aver condiviso la tua esperienza con DropLab™.\n"
                "La tua recensione è ora visibile alla community."
            ),
            color=COLOR_SECONDARY,
        )
        await interaction.followup.send(embed=confirmation)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Reviews(bot))
