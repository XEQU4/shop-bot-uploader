"""Creates products in the shop bot, one by one."""

import logging
from collections.abc import Iterable

from . import layout
from .chat import Chat
from .products import Product
from .progress import Progress, Status

log = logging.getLogger(__name__)


class UploadError(Exception):
    """A product was not uploaded completely."""

    def __init__(self, product: Product, reason: Exception, *, started: bool):
        super().__init__(f"row {product.row}, {product.name}: {reason}")
        self.product = product
        self.started = started


async def _create(chat: Chat, product: Product) -> None:
    """Everything up to the last question. The bot saves nothing yet."""
    await chat.send("/start")
    menu = await chat.wait(layout.MAIN_MENU)
    await chat.click(menu, layout.MAIN_MENU_ADMIN_ROW)
    menu = await chat.wait(layout.ADMIN_MENU)
    await chat.click(menu, layout.ADMIN_MENU_PRODUCTS_ROW)
    menu = await chat.wait_menu()
    await chat.click(menu, layout.PRODUCTS_CREATE_ROW)

    menu = await chat.wait(layout.ASK_CATEGORY)
    await chat.click(menu, product.category)
    menu = await chat.wait(layout.ASK_SUBCATEGORY)
    await chat.click(menu, product.subcategory)

    await chat.wait(layout.ASK_NAME)
    await chat.send(product.name)
    await chat.wait(layout.ASK_PRICE)
    await chat.send(product.price)
    await chat.wait(layout.ASK_DESCRIPTION)
    await chat.send(product.description)
    await chat.wait(layout.ASK_PHOTO)
    await chat.send_photo(product.image)
    await chat.wait(layout.ASK_ENDLESS)


async def _finish(chat: Chat, product: Product) -> None:
    """Saves the product and adds the link that buyers get."""
    await chat.send(layout.ENDLESS)
    card = await chat.wait(layout.PRODUCT_CARD)
    await chat.click(card, layout.PRODUCT_CARD_LOAD_ROW)
    await chat.wait(layout.ASK_LINK)
    await chat.send(product.link)
    answer = await chat.wait(layout.LINK_ADDED, layout.UPLOAD_DONE)
    if layout.LINK_ADDED in answer.text and answer.rows:
        await chat.click(answer, layout.LINK_ADDED_FINISH_ROW)


async def upload_all(chat: Chat, products: Iterable[Product], progress: Progress) -> int:
    """Stops at the first problem, so that one mistake is not repeated for the whole table."""
    count = 0
    for product in products:
        log.info("row %s: %s", product.row, product.name)
        started = False
        try:
            await _create(chat, product)
            # From here the product may exist in the bot. Another try would create it twice.
            progress.set(product, Status.UNFINISHED)
            started = True
            await _finish(chat, product)
        except Exception as error:
            raise UploadError(product, error, started=started) from error
        progress.set(product, Status.DONE)
        count += 1
    return count
