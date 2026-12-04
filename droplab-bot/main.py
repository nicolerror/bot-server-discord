from __future__ import annotations

import logging
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from core.config import Config, ConfigError
from core.responses import respond_error
from core.shopify import ShopifyClient
from core.storage import DataStore, DataStoreError

BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger("droplab")


class DropLabBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions(
                everyone=False,
                roles=False,
                users=True,
            ),
            activity=discord.Game(name="/store • DropLab™"),
            status=discord.Status.online,
        )
        self.config = config
        self.store = DataStore(BASE_DIR / "data" / "store.json")
        self.shopify = ShopifyClient(config)
        self._ready_announced = False

    async def setup_hook(self) -> None:
        await self.store.load()

        extensions = (
            "cogs.members",
            "cogs.tickets",
            "cogs.reviews",
            "cogs.catalog",
            "cogs.community",
        )
        for extension in extensions:
            await self.load_extension(extension)

        self.tree.on_error = self.on_app_command_error
        self._register_persistent_components()

        guild = discord.Object(id=self.config.guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        logger.info("Comandi slash sincronizzati sul server %s.", self.config.guild_id)

    def _register_persistent_components(self) -> None:
        tickets = self.get_cog("Ticket")
        reviews = self.get_cog("Recensioni")
        catalog = self.get_cog("Catalogo")
        if tickets is None or reviews is None or catalog is None:
            raise RuntimeError("Impossibile caricare tutti i moduli del bot.")

        self.add_view(tickets.panel_view)
        self.add_view(tickets.control_view)
        self.add_view(tickets.order_modal_template)
        self.add_view(tickets.quote_modal_template)
        self.add_view(reviews.prompt_view)
        self.add_view(reviews.modal_template)
        self.add_view(catalog.product_modal_template)

    async def on_ready(self) -> None:
        if self._ready_announced:
            return
        self._ready_announced = True
        logger.info(
            "DropLab™ online come %s su %s server.",
            self.user,
            len(self.guilds),
        )
        if self.shopify.enabled:
            logger.info("Integrazione Shopify configurata per %s.", self.config.shopify_domain)
        else:
            logger.info("Integrazione Shopify non configurata.")

    async def close(self) -> None:
        await self.shopify.close()
        await super().close()

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.CommandOnCooldown):
            await respond_error(
                interaction,
                f"Riprova tra {error.retry_after:.0f} secondi.",
                title="Troppe richieste",
            )
            return

        if isinstance(error, (app_commands.MissingPermissions, app_commands.CheckFailure)):
            await respond_error(
                interaction,
                "Non hai i permessi necessari per usare questo comando.",
                title="Permessi insufficienti",
            )
            return

        original = getattr(error, "original", error)
        logger.error(
            "Errore nel comando %s.",
            getattr(interaction.command, "name", "sconosciuto"),
            exc_info=original,
        )
        await respond_error(
            interaction,
            "Si è verificato un errore imprevisto. Riprova tra qualche istante.",
        )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%d/%m/%Y %H:%M:%S",
    )
    try:
        config = Config.load(BASE_DIR / "config.json")
    except ConfigError as exc:
        logger.error("Configurazione non valida: %s", exc)
        return 1

    bot = DropLabBot(config)
    try:
        bot.run(config.token, log_handler=None)
    except discord.LoginFailure:
        logger.error("Token del bot non valido. Controlla config.json.")
        return 1
    except discord.PrivilegedIntentsRequired:
        logger.error(
            "Abilita Server Members Intent e Message Content Intent nel Discord Developer Portal."
        )
        return 1
    except DataStoreError as exc:
        logger.error("Dati persistenti non validi: %s", exc)
        return 1
    except discord.HTTPException as exc:
        logger.error("Errore di comunicazione con Discord: %s", exc)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
