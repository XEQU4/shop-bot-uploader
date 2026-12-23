"""What the shop bot writes and where its buttons are.

If your bot has other texts or another order of buttons, this is the only file to change.
Texts are parts of the bot's messages. Button rows are counted from 0.
"""

# /start -> main menu -> admin menu -> products -> create a product
MAIN_MENU = "Спасибо что пользуешься нашим Магазином"
MAIN_MENU_ADMIN_ROW = 3
ADMIN_MENU = "Добро пожаловать в меню Администратора"
ADMIN_MENU_PRODUCTS_ROW = 5
PRODUCTS_CREATE_ROW = 2

ASK_CATEGORY = "Выберите категорию для создания позиции"
ASK_SUBCATEGORY = "Выберите под-категорию (Или категорию) для создания позиции"
ASK_NAME = "Введите название для позиции"
ASK_PRICE = "Введите цену для позиции"
ASK_DESCRIPTION = "Введите описание для позиции"
ASK_PHOTO = "Отправьте фото для позиции"

ASK_ENDLESS = "Отправьте + если хотите чтоб товар был бесконечным"
ENDLESS = "+"

# The card of the new product
PRODUCT_CARD = "💎 Категория:"
PRODUCT_CARD_LOAD_ROW = 3

ASK_LINK = "Чтобы отделить товары, оставить между ними пустую"
LINK_ADDED = "Товары в кол-ве"
LINK_ADDED_FINISH_ROW = 0
UPLOAD_DONE = "Загрузка товаров была успешно завершена"
