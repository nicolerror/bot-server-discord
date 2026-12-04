from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import Any
from urllib.parse import urlparse

import aiohttp

from .utils import truncate

logger = logging.getLogger(__name__)

FINANCIAL_STATUS_LABELS = {
    "pending": "In attesa",
    "authorized": "Autorizzato",
    "partially_paid": "Parzialmente pagato",
    "paid": "Pagato",
    "partially_refunded": "Parzialmente rimborsato",
    "refunded": "Rimborsato",
    "voided": "Annullato",
    "expired": "Scaduto",
}

FULFILLMENT_STATUS_LABELS = {
    "fulfilled": "Evaso",
    "partial": "Parzialmente evaso",
    "restocked": "Rimesso a magazzino",
}

CURRENCY_SYMBOLS = {
    "EUR": "€",
    "USD": "$",
    "GBP": "£",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


class ShopifyError(Exception):
    pass


class ShopifyAuthError(ShopifyError):
    pass


class ShopifyRateLimitError(ShopifyError):
    pass


def normalize_order_number(value: str) -> str:
    number = str(value or "").strip().lstrip("#").strip()
    return f"#{number}" if number else ""


def normalize_product_query(value: str) -> str:
    query = str(value or "").strip()
    if not query:
        return ""
    if "://" not in query:
        return query
    try:
        parsed = urlparse(query)
    except ValueError:
        return ""
    parts = [part for part in parsed.path.split("/") if part]
    if "products" not in parts:
        return ""
    index = parts.index("products")
    if index + 1 >= len(parts):
        return ""
    return parts[index + 1].split("?", 1)[0].strip()


def order_email(order: dict[str, Any]) -> str:
    for key in ("email", "contact_email"):
        value = order.get(key)
        if value:
            return str(value).strip()
    customer = order.get("customer")
    if isinstance(customer, dict):
        value = customer.get("email")
        if value:
            return str(value).strip()
    return ""


def email_matches(order: dict[str, Any], email: str) -> bool:
    expected = order_email(order).casefold()
    provided = str(email or "").strip().casefold()
    return bool(expected) and expected == provided


def financial_status_label(order: dict[str, Any]) -> str:
    status = str(order.get("financial_status") or "").strip().lower()
    return FINANCIAL_STATUS_LABELS.get(status, status.replace("_", " ").title() or "Sconosciuto")


def fulfillment_status_label(order: dict[str, Any]) -> str:
    status = str(order.get("fulfillment_status") or "").strip().lower()
    if not status:
        return "Non evaso"
    return FULFILLMENT_STATUS_LABELS.get(status, status.replace("_", " ").title())


def format_money(value: Any, currency: str = "EUR") -> str:
    if value is None:
        return "—"
    raw = str(value).strip()
    if not raw:
        return "—"
    try:
        amount = f"{float(raw):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        amount = raw
    symbol = CURRENCY_SYMBOLS.get(str(currency or "").upper())
    if symbol:
        return f"{amount} {symbol}".strip()
    return f"{amount} {currency}".strip()


def order_total(order: dict[str, Any]) -> str:
    total = order.get("current_total_price")
    if total is None:
        total = order.get("total_price")
    if total is None:
        return "—"
    currency = str(order.get("currency") or "EUR")
    return format_money(total, currency)


def order_items(order: dict[str, Any], limit: int = 5) -> str:
    items = order.get("line_items")
    if not isinstance(items, list) or not items:
        return "—"
    lines: list[str] = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "Prodotto").strip()
        try:
            quantity = int(item.get("quantity") or 1)
        except (TypeError, ValueError):
            quantity = 1
        lines.append(f"{quantity}× {title}")
    if len(items) > limit:
        lines.append(f"… e altri {len(items) - limit}")
    return truncate("\n".join(lines), 1024) or "—"


def order_tracking(order: dict[str, Any]) -> str:
    fulfillments = order.get("fulfillments")
    if not isinstance(fulfillments, list):
        return ""
    lines: list[str] = []
    for fulfillment in fulfillments:
        if not isinstance(fulfillment, dict):
            continue
        number = str(fulfillment.get("tracking_number") or "").strip()
        if not number:
            continue
        company = str(fulfillment.get("tracking_company") or "").strip()
        url = str(fulfillment.get("tracking_url") or "").strip()
        prefix = f"{company}: " if company else ""
        suffix = f"\n{url}" if url else ""
        lines.append(f"{prefix}{number}{suffix}")
    return truncate("\n\n".join(lines), 1024)


def strip_html(value: str) -> str:
    text = _TAG_RE.sub(" ", str(value or ""))
    text = html.unescape(text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def product_price(product: dict[str, Any], currency: str = "EUR") -> str:
    variants = product.get("variants")
    if not isinstance(variants, list) or not variants:
        return "—"
    prices: list[float] = []
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        try:
            prices.append(float(variant.get("price")))
        except (TypeError, ValueError):
            continue
    if not prices:
        return "—"
    lowest = min(prices)
    prefix = "Da " if len(set(prices)) > 1 else ""
    return f"{prefix}{format_money(lowest, currency)}"


class ShopifyClient:
    def __init__(self, config: Any) -> None:
        self.config = config
        self._session: aiohttp.ClientSession | None = None
        self._session_lock = asyncio.Lock()
        self._auth_failed = False

    @property
    def enabled(self) -> bool:
        return bool(self.config.shopify_enabled and not self._auth_failed)

    async def _get_session(self) -> aiohttp.ClientSession:
        async with self._session_lock:
            if self._session is None or self._session.closed:
                self._session = aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=10),
                    headers={"User-Agent": "DropLabBot/1.0"},
                )
            return self._session

    async def close(self) -> None:
        async with self._session_lock:
            if self._session is not None and not self._session.closed:
                await self._session.close()
            self._session = None

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self.config.shopify_enabled:
            raise ShopifyError("Shopify non è configurato.")
        if self._auth_failed:
            raise ShopifyAuthError("Token Shopify non valido o permessi insufficienti.")

        url = (
            f"https://{self.config.shopify_domain}/admin/api/"
            f"{self.config.shopify_api_version}/{path.lstrip('/')}"
        )
        headers = {
            "X-Shopify-Access-Token": self.config.shopify_token,
            "Accept": "application/json",
        }
        session = await self._get_session()
        last_error: Exception | None = None

        for attempt in range(3):
            try:
                async with session.request(method, url, headers=headers, **kwargs) as response:
                    if response.status == 429:
                        if attempt < 2:
                            await asyncio.sleep(self._retry_after(response))
                            continue
                        raise ShopifyRateLimitError(
                            "Shopify ha limitato le richieste. Riprova tra poco."
                        )

                    if response.status in (401, 403):
                        self._auth_failed = True
                        raise ShopifyAuthError(
                            "Token Shopify non valido o permessi insufficienti."
                        )

                    if response.status == 404:
                        return None

                    if response.status >= 500:
                        last_error = ShopifyError(
                            "Shopify non è raggiungibile in questo momento."
                        )
                        if attempt < 2:
                            await asyncio.sleep(1 + attempt)
                            continue
                        raise last_error

                    if response.status >= 400:
                        body = await response.text()
                        logger.warning(
                            "Shopify API %s %s ha restituito %s: %s",
                            method,
                            path,
                            response.status,
                            body[:200],
                        )
                        raise ShopifyError("Richiesta Shopify non valida.")

                    if response.status == 204:
                        return None

                    try:
                        return await response.json()
                    except (aiohttp.ContentTypeError, ValueError) as exc:
                        raise ShopifyError("Risposta Shopify non valida.") from exc
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(1 + attempt)
                    continue
                raise ShopifyError("Impossibile contattare Shopify.") from exc

        if isinstance(last_error, ShopifyError):
            raise last_error
        raise ShopifyError("Impossibile completare la richiesta a Shopify.")

    @staticmethod
    def _retry_after(response: aiohttp.ClientResponse) -> float:
        try:
            value = float(response.headers.get("Retry-After", "2"))
        except (TypeError, ValueError):
            value = 2.0
        return max(0.5, min(value, 5.0))

    async def find_order(self, order_number: str) -> dict[str, Any] | None:
        number = normalize_order_number(order_number)
        if not number:
            return None
        payload = await self._request(
            "GET",
            "orders.json",
            params={"status": "any", "name": number, "limit": 5},
        )
        orders = payload.get("orders") if isinstance(payload, dict) else None
        if not isinstance(orders, list):
            return None
        target = number.lstrip("#").casefold()
        for order in orders:
            if not isinstance(order, dict):
                continue
            name = str(order.get("name") or "").strip().lstrip("#").casefold()
            if name == target:
                return order
        return None

    async def fetch_product(self, query: str) -> dict[str, Any] | None:
        value = normalize_product_query(query)
        if not value:
            return None
        if value.isdigit():
            payload = await self._request("GET", f"products/{value}.json")
            product = payload.get("product") if isinstance(payload, dict) else None
            return product if isinstance(product, dict) else None

        payload = await self._request(
            "GET",
            "products.json",
            params={"handle": value, "limit": 5},
        )
        products = payload.get("products") if isinstance(payload, dict) else None
        if not isinstance(products, list):
            return None
        for product in products:
            if not isinstance(product, dict):
                continue
            if str(product.get("handle") or "").casefold() == value.casefold():
                return product
        return None
