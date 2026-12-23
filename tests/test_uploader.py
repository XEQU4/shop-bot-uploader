from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook

from shop_uploader import layout
from shop_uploader.chat import ChatError, TelegramChat, TelegramReply
from shop_uploader.products import TableError, load_products
from shop_uploader.progress import Progress, Status
from shop_uploader.upload import UploadError, upload_all

EXAMPLE = Path(__file__).parent.parent / "example" / "products.xlsx"
GOOD = (0, 1, "Course", 199, "https://example.com/1", "a.png", "a.txt")


def make_table(folder: Path, *rows) -> Path:
    (folder / "images").mkdir()
    (folder / "descriptions").mkdir()
    (folder / "images" / "a.png").write_bytes(b"png")
    (folder / "descriptions" / "a.txt").write_text("Text", encoding="utf-8")
    book = Workbook()
    book.active.append(["header"] * 7)
    for row in rows:
        book.active.append(row)
    book.save(folder / "products.xlsx")
    return folder / "products.xlsx"


class Message:
    def __init__(self, bot, id, text, rows):
        self.bot, self.id, self.raw_text = bot, id, text
        self.buttons = [[None]] * rows

    async def click(self, row, column):
        assert column == 0
        await self.bot.clicked(self, row)


class ShopBot:
    """Behaves like the real shop bot and also like a Telethon client."""

    def __init__(self, silent_after=None, finish_button=True):
        self.handlers = []
        self.state, self.draft, self.products = None, {}, []
        self.silent_after, self.finish_button = silent_after, finish_button
        self.ids = 0

    def add_event_handler(self, handler, event):
        if type(event).__name__ == "NewMessage":
            self.handlers.append(handler)

    def remove_event_handler(self, handler):
        self.handlers.remove(handler)

    async def say(self, state, text, rows=0):
        if self.silent_after == state:
            return
        self.state = state
        self.ids += 1
        for handler in self.handlers:
            await handler(SimpleNamespace(message=Message(self, self.ids, text, rows)))

    async def send_message(self, bot, text, **_):
        if text == "/start":
            await self.say("main", f"Привет! {layout.MAIN_MENU}", 4)
        elif self.state == "name":
            self.draft["name"] = text
            await self.say("price", layout.ASK_PRICE)
        elif self.state == "price":
            self.draft["price"] = text
            await self.say("description", layout.ASK_DESCRIPTION)
        elif self.state == "description":
            self.draft["description"] = text
            await self.say("photo", layout.ASK_PHOTO)
        elif self.state == "endless":
            assert text == "+"
            self.products.append(self.draft)
            await self.say("card", f"{layout.PRODUCT_CARD} 1", 5)
        elif self.state == "link":
            self.draft["link"] = text
            if self.finish_button:
                await self.say("added", f"{layout.LINK_ADDED} 1", 1)
            else:
                await self.say("main", layout.UPLOAD_DONE)
        else:
            raise AssertionError(f"unexpected text {text!r} in state {self.state}")

    async def send_file(self, bot, path):
        assert self.state == "photo"
        self.draft["image"] = Path(path).name
        await self.say("endless", layout.ASK_ENDLESS)

    async def clicked(self, message, row):
        match self.state, row:
            case "main", layout.MAIN_MENU_ADMIN_ROW:
                await self.say("admin", layout.ADMIN_MENU, 6)
            case "admin", layout.ADMIN_MENU_PRODUCTS_ROW:
                await self.say("products", "Управление товарами", 4)
            case "products", layout.PRODUCTS_CREATE_ROW:
                self.draft = {}
                await self.say("category", layout.ASK_CATEGORY, 2)
            case "category", _:
                self.draft["category"] = row
                await self.say("subcategory", layout.ASK_SUBCATEGORY, 3)
            case "subcategory", _:
                self.draft["subcategory"] = row
                await self.say("name", layout.ASK_NAME)
            case "card", layout.PRODUCT_CARD_LOAD_ROW:
                await self.say("link", f"{layout.ASK_LINK} строку")
            case "added", layout.LINK_ADDED_FINISH_ROW:
                await self.say("main", layout.UPLOAD_DONE)
            case _:
                raise AssertionError(f"unexpected click {row} in state {self.state}")


def chat_with(bot, timeout=0.2):
    return TelegramChat(bot, "bot", delay=0, timeout=timeout)


@pytest.mark.parametrize("finish_button", [True, False])
async def test_uploads_every_product(tmp_path, finish_button):
    products = load_products(
        make_table(tmp_path, GOOD, (1, 2, "Book", 99.5, "https://example.com/2", "a.png", "a.txt"))
    )
    bot = ShopBot(finish_button=finish_button)
    progress = Progress(tmp_path / "progress.json", "@Shop")
    async with chat_with(bot) as chat:
        assert await upload_all(chat, products, progress) == 2
    assert bot.products == [
        {
            "category": 0,
            "subcategory": 1,
            "name": "Course",
            "price": "199",
            "description": "Text",
            "image": "a.png",
            "link": "https://example.com/1",
        },
        {
            "category": 1,
            "subcategory": 2,
            "name": "Book",
            "price": "99.5",
            "description": "Text",
            "image": "a.png",
            "link": "https://example.com/2",
        },
    ]
    again = Progress(tmp_path / "progress.json", "shop")
    assert [again.get(product) for product in products] == [Status.DONE, Status.DONE]
    assert Progress(tmp_path / "progress.json", "other").get(products[0]) is None


async def test_failure_before_saving_can_be_repeated(tmp_path):
    products = load_products(make_table(tmp_path, GOOD))
    progress = Progress(tmp_path / "progress.json", "shop")
    async with chat_with(ShopBot(silent_after="price")) as chat:
        with pytest.raises(UploadError, match="did not answer") as error:
            await upload_all(chat, products, progress)
    assert not error.value.started
    assert progress.get(products[0]) is None


@pytest.mark.parametrize("state", ["card", "link", "added"])
async def test_failure_after_saving_is_not_repeated(tmp_path, state):
    products = load_products(make_table(tmp_path, GOOD))
    progress = Progress(tmp_path / "progress.json", "shop")
    bot = ShopBot(silent_after=state)
    async with chat_with(bot) as chat:
        with pytest.raises(UploadError) as error:
            await upload_all(chat, products, progress)
    assert error.value.started
    assert len(bot.products) == 1
    assert progress.get(products[0]) is Status.UNFINISHED


async def test_category_without_a_button(tmp_path):
    products = load_products(make_table(tmp_path, (7, *GOOD[1:])))
    async with chat_with(ShopBot()) as chat:
        with pytest.raises(UploadError, match="no button in row 7"):
            await upload_all(chat, products, Progress(tmp_path / "progress.json", "shop"))


async def test_old_messages_are_not_answers():
    bot = ShopBot()
    async with chat_with(bot, timeout=0.05) as chat:
        await bot.say("old", layout.ASK_NAME)
        await chat.send("/start")
        with pytest.raises(ChatError):
            await chat.wait(layout.ASK_NAME)


async def test_click_does_not_wait_for_a_silent_bot():
    import asyncio

    class Slow(Message):
        async def click(self, row, column):
            await asyncio.sleep(60)

    async with TelegramChat(ShopBot(), "bot", delay=0, click_wait=0.01) as chat:
        async with asyncio.timeout(1):
            await chat.click(TelegramReply(Slow(None, 1, "", 1)), 0)


def test_all_mistakes_are_reported_at_once(tmp_path):
    table = make_table(
        tmp_path,
        GOOD,
        GOOD,
        (None,) * 7,
        ("x", -1, "", "free", "", "no.png", "no.txt"),
        (0, 1, "Outside", 1, "link", "../products.xlsx", "a.txt"),
        (0, 1, "Infinite", "Infinity", "link", "a.png", "a.txt"),
    )
    with pytest.raises(TableError) as error:
        load_products(table)
    problems = error.value.problems
    assert "row 3: the same product as in row 2" in problems
    assert sum(problem.startswith("row 5:") for problem in problems) == 7
    assert any(problem.startswith("row 6: no such image") for problem in problems)
    assert "row 7: wrong price: Infinity" in problems


def test_bad_descriptions(tmp_path):
    table = make_table(
        tmp_path, *[(0, 1, name, 1, "link", "a.png", f"{name}.txt") for name in ("empty", "html", "long", "ansi")]
    )
    folder = tmp_path / "descriptions"
    (folder / "empty.txt").write_text(" ")
    (folder / "html.txt").write_text("<b>")
    (folder / "long.txt").write_text("x" * 1025)
    (folder / "ansi.txt").write_bytes("Привет".encode("cp1251"))
    with pytest.raises(TableError) as error:
        load_products(table)
    assert len(error.value.problems) == 4


def test_example_is_correct():
    assert len(load_products(EXAMPLE)) == 3
    assert load_workbook(EXAMPLE).active["A1"].value
