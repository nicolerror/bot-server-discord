from __future__ import annotations

BRAND = "DropLab™"
BRAND_TAGLINE = "Prodotti digitali & configurazioni Minecraft"
FOOTER_TEXT = f"{BRAND} • {BRAND_TAGLINE}"

COLOR_PRIMARY = 0x38BDF8
COLOR_SECONDARY = 0x8B5CF6
COLOR_ACCENT = 0x22D3EE
COLOR_SUCCESS = 0x22C55E
COLOR_WARNING = 0xF59E0B
COLOR_DANGER = 0xEF4444
COLOR_MUTED = 0x64748B

DEFAULT_DISCOUNT_CODE = "DISCORD10"
DEFAULT_STAFF_ROLE_IDS = (1578087355175407796, 1578105830954504224)
TICKET_CLOSE_DELAY = 5

TICKET_LABELS = {
    "order": "Consegna / Info Ordine",
    "quote": "Preventivo Custom",
    "support": "Assistenza Tecnica",
}

TICKET_EMOJIS = {
    "order": "🛒",
    "quote": "🛠️",
    "support": "❓",
}


class CustomID:
    TICKET_PANEL_ORDER = "droplab:ticket:panel:order"
    TICKET_PANEL_QUOTE = "droplab:ticket:panel:quote"
    TICKET_PANEL_SUPPORT = "droplab:ticket:panel:support"
    TICKET_CLAIM = "droplab:ticket:claim"
    TICKET_CLOSE = "droplab:ticket:close"

    REVIEW_OPEN = "droplab:review:open"

    MODAL_ORDER = "droplab:modal:order"
    MODAL_QUOTE = "droplab:modal:quote"
    MODAL_REVIEW = "droplab:modal:review"
    MODAL_PRODUCT = "droplab:modal:product"

    FIELD_ORDER_NUMBER = "droplab:field:order:number"
    FIELD_ORDER_CONTACT = "droplab:field:order:contact"
    FIELD_QUOTE_TYPE = "droplab:field:quote:type"
    FIELD_QUOTE_VERSION = "droplab:field:quote:version"
    FIELD_QUOTE_BUDGET = "droplab:field:quote:budget"
    FIELD_REVIEW_PRODUCT = "droplab:field:review:product"
    FIELD_REVIEW_RATING = "droplab:field:review:rating"
    FIELD_REVIEW_TEXT = "droplab:field:review:text"
    FIELD_PRODUCT_NAME = "droplab:field:product:name"
    FIELD_PRODUCT_DESCRIPTION = "droplab:field:product:description"
    FIELD_PRODUCT_PRICE = "droplab:field:product:price"
