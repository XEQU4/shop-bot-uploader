"""Reads the product table and checks every row before anything is sent."""

import hashlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

COLUMNS = ("category", "subcategory", "name", "price", "link", "image", "description")
IMAGE_TYPES = {".jpg", ".jpeg", ".png"}
MAX_DESCRIPTION = 1024  # the limit for a photo caption in Telegram


class TableError(Exception):
    """The table has mistakes. `problems` lists all of them."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Product:
    row: int
    category: int
    subcategory: int
    name: str
    price: str
    link: str
    image: Path
    description: str

    @property
    def key(self) -> str:
        """Stays the same when rows are moved, or a price or a text is corrected."""
        raw = "\0".join((str(self.category), str(self.subcategory), self.name, self.link))
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _index(value: str) -> int | None:
    return int(value) if value.isascii() and value.isdigit() else None


def _price_ok(value: str) -> bool:
    try:
        price = Decimal(value)
    except InvalidOperation:
        return False
    return price.is_finite() and price > 0


def _inside(folder: Path, name: str) -> Path | None:
    """The file with this name, only if it is really in the folder."""
    path = folder / name
    return path if name and path.is_file() and path.resolve().is_relative_to(folder.resolve()) else None


def load_products(table: Path) -> list[Product]:
    workbook = load_workbook(table, read_only=True, data_only=True)
    try:
        rows = list(workbook.active.iter_rows(min_row=2, max_col=len(COLUMNS), values_only=True))
    finally:
        workbook.close()

    products: list[Product] = []
    problems: list[str] = []
    seen: dict[str, int] = {}

    for number, values in enumerate(rows, start=2):
        cells = [_text(value) for value in values]
        cells += [""] * (len(COLUMNS) - len(cells))
        if not any(cells):
            continue

        category_text, subcategory_text, name, price, link, image_name, description_name = cells
        errors: list[str] = []

        category, subcategory = _index(category_text), _index(subcategory_text)
        if category is None:
            errors.append("category must be a number starting from 0")
        if subcategory is None:
            errors.append("subcategory must be a number starting from 0")
        if not name:
            errors.append("no name")
        if not _price_ok(price):
            errors.append(f"wrong price: {price or 'empty'}")
        if not link:
            errors.append("no link")

        image = _inside(table.parent / "images", image_name)
        if image is None:
            errors.append(f"no such image: images/{image_name}")
        elif image.suffix.lower() not in IMAGE_TYPES:
            errors.append(f"the image must be .jpg or .png: {image_name}")

        description = ""
        description_path = _inside(table.parent / "descriptions", description_name)
        if description_path is None:
            errors.append(f"no such description: descriptions/{description_name}")
        else:
            try:
                description = description_path.read_text(encoding="utf-8-sig").strip()
            except UnicodeDecodeError:
                errors.append(f"the description must be saved in UTF-8: {description_name}")
            else:
                if not description:
                    errors.append(f"the description is empty: {description_name}")
                elif len(description) > MAX_DESCRIPTION:
                    errors.append(f"the description is longer than {MAX_DESCRIPTION} characters: {description_name}")
                elif "<" in description or ">" in description:
                    errors.append(f"the description must not contain < or >: {description_name}")

        if errors or category is None or subcategory is None or image is None:
            problems += [f"row {number}: {error}" for error in errors]
            continue

        product = Product(number, category, subcategory, name, price, link, image, description)
        if product.key in seen:
            problems.append(f"row {number}: the same product as in row {seen[product.key]}")
            continue
        seen[product.key] = number
        products.append(product)

    if problems:
        raise TableError(problems)
    return products
