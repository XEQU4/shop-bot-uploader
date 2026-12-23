import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient

from .chat import TelegramChat
from .products import Product, TableError, load_products
from .progress import Progress, Status
from .upload import UploadError, upload_all

log = logging.getLogger("shop_uploader")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="shop_uploader", description="Uploads products from an Excel table to a Telegram shop bot."
    )
    parser.add_argument("table", type=Path, help="Excel table; images/ and descriptions/ must be next to it")
    parser.add_argument("--check", action="store_true", help="only check the table, send nothing")
    parser.add_argument("--limit", type=int, metavar="N", help="upload no more than N products")
    parser.add_argument(
        "--delay", type=float, default=1.5, metavar="SEC", help="pause before each action, 1.5 by default"
    )
    parser.add_argument(
        "--timeout", type=float, default=30, metavar="SEC", help="how long to wait for the bot, 30 by default"
    )
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.delay < 0.5:
        parser.error("--delay must be at least 0.5")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    return args


async def run(args: argparse.Namespace, products: list[Product], api_id: int, api_hash: str, bot_name: str) -> int:
    progress = Progress(Path("progress.json"), bot_name)
    unfinished = [product for product in products if progress.get(product) is Status.UNFINISHED]
    for product in unfinished:
        log.warning(
            "row %s, %s: created earlier without confirmation, check it in the bot by hand", product.row, product.name
        )
    waiting = [product for product in products if progress.get(product) is None]
    log.info("in the table: %s, left to upload: %s", len(products), len(waiting))
    waiting = waiting[: args.limit]
    if not waiting:
        return 0

    client = TelegramClient("uploader", api_id, api_hash)
    # Asks for the phone number, the code and the password in the terminal on the first run.
    await client.start()
    try:
        bot = await client.get_entity(bot_name)
        if not getattr(bot, "bot", False):
            log.error("%s is not a bot", bot_name)
            return 1
        async with TelegramChat(client, bot, delay=args.delay, timeout=args.timeout) as chat:
            count = await upload_all(chat, waiting, progress)
    except UploadError as error:
        log.error("stopped: %s", error)
        if error.started:
            log.error("this product may already be in the bot without a link, finish it by hand")
        return 1
    finally:
        await client.disconnect()
    log.info("uploaded: %s", count)
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("telethon").setLevel(logging.WARNING)
    args = parse_args()

    if not args.table.is_file():
        log.error("no such file: %s", args.table)
        return 1
    try:
        products = load_products(args.table)
    except TableError as error:
        for problem in error.problems:
            log.error(problem)
        return 1
    if args.check:
        log.info("the table is correct, products: %s", len(products))
        return 0

    load_dotenv()
    api_id, api_hash, bot = (os.getenv(name, "").strip() for name in ("API_ID", "API_HASH", "BOT"))
    if not api_id.isdigit() or not api_hash or not bot:
        log.error("fill in API_ID, API_HASH and BOT in .env, see .env.example")
        return 1
    try:
        return asyncio.run(run(args, products, int(api_id), api_hash, bot))
    except KeyboardInterrupt:
        log.warning("stopped by you")
        return 130


if __name__ == "__main__":
    sys.exit(main())
