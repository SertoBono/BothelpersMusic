import asyncio
import logging
import os
import shutil
import tempfile
import uuid
from collections import OrderedDict
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from yt_dlp import YoutubeDL

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("scbot")

BOT_TOKEN = os.getenv("BOT_TOKEN") or "8285429936:AAF2Okvy5elIAtfmKCB31E486UGctom-9Q0"
# Telegram ID через запятую. Пусто = бот доступен всем.
ALLOWED_USERS = {
    int(x) for x in os.getenv("ALLOWED_USERS", "").replace(" ", "").split(",") if x
}
MAX_FILE_SIZE = 50 * 1024 * 1024  # лимит Telegram для ботов
MAX_CACHED_SEARCHES = 200

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

# search_id -> список треков
searches: "OrderedDict[str, list[dict]]" = OrderedDict()
download_slots = asyncio.Semaphore(2)


def allowed(user_id: int) -> bool:
    return not ALLOWED_USERS or user_id in ALLOWED_USERS


def fmt_duration(sec) -> str:
    if not sec:
        return ""
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def search_sync(query: str) -> list[dict]:
    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"scsearch10:{query}", download=False)
    results = []
    for e in info.get("entries") or []:
        url = e.get("url") or e.get("webpage_url")
        if not url:
            continue
        results.append(
            {
                "url": url,
                "title": e.get("title") or "Без названия",
                "artist": e.get("uploader") or "",
                "duration": e.get("duration"),
            }
        )
    return results


def download_sync(url: str, tmp: str) -> Path:
    opts = {
        "format": "bestaudio/best",
        "outtmpl": f"{tmp}/%(id)s.%(ext)s",
        "quiet": True,
        "noplaylist": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            },
            {"key": "FFmpegMetadata"},
        ],
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    files = list(Path(tmp).glob("*.mp3"))
    if not files:
        raise RuntimeError("mp3 не создан")
    return files[0]


@dp.message(Command("start"))
async def start(message: Message):
    if not allowed(message.from_user.id):
        return
    await message.answer("Напиши /m и название песни, например:\n/m daft punk one more time")


@dp.message(Command("m"))
async def music(message: Message, command: CommandObject):
    if not allowed(message.from_user.id):
        return
    query = (command.args or "").strip()
    if not query:
        await message.answer("Напиши название после команды, например:\n/m daft punk one more time")
        return

    status = await message.answer("🔎 Ищу...")
    try:
        results = await asyncio.to_thread(search_sync, query)
    except Exception:
        log.exception("search failed")
        await status.edit_text("Ошибка поиска, попробуй ещё раз позже.")
        return

    if not results:
        await status.edit_text("Ничего не найдено.")
        return

    sid = uuid.uuid4().hex[:8]
    searches[sid] = results
    while len(searches) > MAX_CACHED_SEARCHES:
        searches.popitem(last=False)

    rows = []
    for i, r in enumerate(results):
        label = f"{r['artist']} — {r['title']}" if r["artist"] else r["title"]
        dur = fmt_duration(r["duration"])
        if dur:
            label = f"{label[:48]} [{dur}]"
        else:
            label = label[:60]
        rows.append([InlineKeyboardButton(text=label, callback_data=f"dl:{sid}:{i}")])

    await status.edit_text(
        f"Результаты по запросу «{query}»:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data.startswith("dl:"))
async def download(call: CallbackQuery):
    if not allowed(call.from_user.id):
        await call.answer()
        return
    _, sid, idx = call.data.split(":")
    results = searches.get(sid)
    if not results:
        await call.answer("Поиск устарел, повтори /m", show_alert=True)
        return

    track = results[int(idx)]
    await call.answer("Скачиваю...")
    status = await call.message.answer(f"⏬ Скачиваю: {track['title']}")

    tmp = tempfile.mkdtemp()
    try:
        async with download_slots:
            path = await asyncio.to_thread(download_sync, track["url"], tmp)

        if path.stat().st_size > MAX_FILE_SIZE:
            await status.edit_text("Файл больше 50 МБ, Telegram не даёт боту его отправить.")
            return

        await call.message.answer_audio(
            FSInputFile(path),
            title=track["title"],
            performer=track["artist"],
            duration=int(track["duration"]) if track["duration"] else None,
        )
        await status.delete()
    except Exception:
        log.exception("download failed")
        await status.edit_text("Не удалось скачать этот трек. Попробуй другой.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
