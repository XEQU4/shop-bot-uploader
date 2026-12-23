"""The conversation with the shop bot."""

import asyncio
import logging
import time
from pathlib import Path
from typing import Protocol

from telethon import TelegramClient, events
from telethon.errors import BotResponseTimeoutError

log = logging.getLogger(__name__)


class ChatError(Exception):
    """The bot did not do what was expected."""


class Reply(Protocol):
    """A message from the bot."""

    id: int

    @property
    def text(self) -> str: ...

    @property
    def rows(self) -> int: ...


class Chat(Protocol):
    async def send(self, text: str) -> None: ...

    async def send_photo(self, path: Path) -> None: ...

    async def click(self, reply: Reply, row: int) -> None: ...

    async def wait(self, *texts: str) -> Reply: ...

    async def wait_menu(self) -> Reply: ...


class TelegramReply:
    def __init__(self, message):
        self.message = message
        self.id = message.id

    @property
    def text(self) -> str:
        return self.message.raw_text or ""

    @property
    def rows(self) -> int:
        return len(self.message.buttons or [])


class TelegramChat:
    """Sends messages with a pause and collects the bot's answers, both new and edited messages."""

    def __init__(self, client: TelegramClient, bot, *, delay: float = 1.5, timeout: float = 30, click_wait: float = 3):
        self._client = client
        self._bot = bot
        self._delay = delay
        self._timeout = timeout
        self._click_wait = click_wait
        self._replies: asyncio.Queue[TelegramReply] = asyncio.Queue()
        self._clicks: set[asyncio.Task] = set()

    async def __aenter__(self):
        self._client.add_event_handler(self._on_message, events.NewMessage(chats=self._bot, incoming=True))
        self._client.add_event_handler(self._on_message, events.MessageEdited(chats=self._bot, incoming=True))
        return self

    async def __aexit__(self, *_):
        self._client.remove_event_handler(self._on_message)
        for task in self._clicks:
            task.cancel()
        await asyncio.gather(*self._clicks, return_exceptions=True)

    async def _on_message(self, event) -> None:
        self._replies.put_nowait(TelegramReply(event.message))

    async def _before_action(self) -> None:
        await asyncio.sleep(self._delay)
        # Anything that came before our action is not an answer to it.
        while not self._replies.empty():
            self._replies.get_nowait()

    async def send(self, text: str) -> None:
        await self._before_action()
        await self._client.send_message(self._bot, text, parse_mode=None, link_preview=False)

    async def send_photo(self, path: Path) -> None:
        await self._before_action()
        await self._client.send_file(self._bot, path)

    async def click(self, reply: TelegramReply, row: int) -> None:
        if not 0 <= row < reply.rows:
            raise ChatError(f"there is no button in row {row}, the message has {reply.rows}: {reply.text[:80]!r}")
        await self._before_action()
        # Many bots never confirm a click, and Telegram then waits for about 10 seconds. The bot's message is enough.
        task = asyncio.create_task(self._press(reply, row))
        self._clicks.add(task)
        done, _ = await asyncio.wait({task}, timeout=self._click_wait)
        if done:
            self._clicks.discard(task)
            task.result()
        else:
            task.add_done_callback(self._late_click)

    @staticmethod
    async def _press(reply: TelegramReply, row: int) -> None:
        try:
            await reply.message.click(row, 0)
        except BotResponseTimeoutError:
            pass

    def _late_click(self, task: asyncio.Task) -> None:
        self._clicks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.warning("a click failed: %s", error)

    async def _next(self, deadline: float, expected: str) -> TelegramReply:
        try:
            async with asyncio.timeout(deadline - time.monotonic()):
                return await self._replies.get()
        except TimeoutError:
            raise ChatError(f"the bot did not answer in {self._timeout:g} s, expected {expected}") from None

    async def wait(self, *texts: str) -> TelegramReply:
        """The next message that contains one of the texts."""
        deadline = time.monotonic() + self._timeout
        expected = " or ".join(repr(text) for text in texts)
        while True:
            reply = await self._next(deadline, expected)
            if any(text in reply.text for text in texts):
                return reply
            log.debug("skipped a message: %r", reply.text[:80])

    async def wait_menu(self) -> TelegramReply:
        """The next message with buttons, whatever its text is."""
        deadline = time.monotonic() + self._timeout
        while True:
            reply = await self._next(deadline, "a message with buttons")
            if reply.rows:
                return reply
