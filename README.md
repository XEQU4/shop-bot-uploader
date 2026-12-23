# shop-bot-uploader

**English** | [Русский](README.ru.md)

![shop-bot-uploader: products from an Excel table go to a Telegram shop bot](docs/preview.png)

Fills a Telegram shop bot with products from an Excel table. Many shop bots only let you add products by hand, one question at a time. This tool signs in to your own Telegram account, which must be an administrator of the bot, and goes through that admin menu for you: category, subcategory, name, price, description, photo, and the link the buyer gets.

- Checks the whole table first and lists every mistake with its row number.
- Remembers uploaded products, so a restart does not add them twice.
- Stops at the first problem and says at which product and step.
- Your phone number and password are typed in the terminal on the first run and are not written to a config file.

> **Limitation.** The tool relies on the texts and button order of one particular Russian-language shop bot. For another bot, change [`shop_uploader/layout.py`](shop_uploader/layout.py). Its tests run against a simulated bot, so start with `--limit 1` on yours.

## Usage

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env    # fill in API_ID, API_HASH and BOT

uv run python -m shop_uploader products/products.xlsx --check
uv run python -m shop_uploader products/products.xlsx --limit 1
uv run python -m shop_uploader products/products.xlsx
```

`API_ID` and `API_HASH` come from [my.telegram.org](https://my.telegram.org/auth), section *API development tools*.

| Option | Meaning |
|---|---|
| `--check` | Only check the table, send nothing |
| `--limit N` | Upload no more than N products |
| `--delay SEC` | Pause before each action, `1.5` by default |
| `--timeout SEC` | How long to wait for the bot's answer, `30` by default |

Press `Ctrl+C` to stop.

## Table

Copy the [`example`](example) folder to `products` and replace its contents. The first row is the header, columns after G are ignored.

| Column | Contents |
|---|---|
| A, B | Category and subcategory: the button's position in the bot, counted from 0 |
| C | Name |
| D | Price |
| E | Link the buyer gets |
| F | Image file from `images/`, `.jpg` or `.png` |
| G | Description file from `descriptions/`: UTF-8 text up to 1024 characters, without `<` and `>` |

## If it stops halfway

Run the same command again and it continues with the remaining products. If it stopped after the bot had already saved a product, that product is marked `unfinished` in `progress.json` and skipped: check it in the bot and add the link by hand.

`uploader.session` gives access to your Telegram account. Never share it or commit it (it is in `.gitignore`).

## Tests

```bash
uv run pytest
uv run ruff check .
```

## License

[MIT](LICENSE)
