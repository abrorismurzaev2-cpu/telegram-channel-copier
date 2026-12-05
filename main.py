#!/usr/bin/env python3
"""
Telegram Channel Copier Bot (чистый Bot API)
Безопасная версия — работает только через токен бота.
Бот должен быть администратором в исходном канале.
"""

import asyncio
import logging
import os
import re
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ContentType
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv

load_dotenv()

# ==================== Конфигурация ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
SOURCE_CHANNEL_ID = int(os.getenv("SOURCE_CHANNEL_ID", "0"))
TARGET_CHANNEL_ID = int(os.getenv("TARGET_CHANNEL_ID", "0"))

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")
ENABLE_PARAPHRASE = os.getenv("ENABLE_PARAPHRASE", "true").lower() in ("true", "1", "yes")

# ======================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()


async def paraphrase_text(text: str) -> str:
    """Лёгкое перефразирование текста."""
    if not text or not text.strip():
        return text

    if not ENABLE_PARAPHRASE or not OPENAI_API_KEY:
        return text

    try:
        from openai import AsyncOpenAI

        kwargs = {"api_key": OPENAI_API_KEY}
        if OPENAI_BASE_URL:
            kwargs["base_url"] = OPENAI_BASE_URL

        client = AsyncOpenAI(**kwargs)

        prompt = (
            "Перепиши следующий текст на русском языке, сохранив смысл, стиль и тон. "
            "Измени формулировки и синонимы так, чтобы текст выглядел оригинальным. "
            "Не добавляй ничего лишнего. Сохрани эмодзи, хештеги и ссылки.\n\n"
            f"Текст:\n{text}"
        )

        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "Ты аккуратно перефразируешь тексты."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=2000,
        )

        result = response.choices[0].message.content.strip()
        logger.info("Текст успешно перефразирован")
        return result

    except Exception as e:
        logger.warning(f"Ошибка перефразирования: {e}. Использую оригинал.")
        return text


def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dp.channel_post()
async def handle_channel_post(message: Message):
    """Обработка новых постов из исходного канала."""

    # Проверяем, что пост пришёл именно из нужного канала
    if message.chat.id != SOURCE_CHANNEL_ID:
        return

    logger.info(f"Получен новый пост (id={message.message_id}) из {message.chat.title}")

    original_text = message.text or message.caption or ""
    text = clean_text(original_text)

    if text:
        text = await paraphrase_text(text)

    try:
        # Копируем пост в целевой канал
        if message.photo:
            # Берём самое большое фото
            photo = message.photo[-1]
            await bot.send_photo(
                chat_id=TARGET_CHANNEL_ID,
                photo=photo.file_id,
                caption=text if text else None,
            )
        elif message.video:
            await bot.send_video(
                chat_id=TARGET_CHANNEL_ID,
                video=message.video.file_id,
                caption=text if text else None,
            )
        elif message.document:
            await bot.send_document(
                chat_id=TARGET_CHANNEL_ID,
                document=message.document.file_id,
                caption=text if text else None,
            )
        elif message.animation:
            await bot.send_animation(
                chat_id=TARGET_CHANNEL_ID,
                animation=message.animation.file_id,
                caption=text if text else None,
            )
        elif message.audio:
            await bot.send_audio(
                chat_id=TARGET_CHANNEL_ID,
                audio=message.audio.file_id,
                caption=text if text else None,
            )
        elif message.voice:
            await bot.send_voice(
                chat_id=TARGET_CHANNEL_ID,
                voice=message.voice.file_id,
                caption=text if text else None,
            )
        elif text:
            # Просто текст
            await bot.send_message(
                chat_id=TARGET_CHANNEL_ID,
                text=text,
            )
        else:
            logger.info("Пустое сообщение — пропущено")
            return

        logger.info("Пост успешно опубликован в целевой канал")

    except Exception as e:
        logger.error(f"Ошибка при публикации: {e}")


async def main():
    if not BOT_TOKEN or not SOURCE_CHANNEL_ID or not TARGET_CHANNEL_ID:
        logger.error("Заполни BOT_TOKEN, SOURCE_CHANNEL_ID и TARGET_CHANNEL_ID в .env!")
        return

    logger.info("Запуск бота (Bot API версия)...")
    logger.info(f"Источник: {SOURCE_CHANNEL_ID}")
    logger.info(f"Цель:     {TARGET_CHANNEL_ID}")

    # Удаляем вебхук на всякий случай (если был)
    await bot.delete_webhook(drop_pending_updates=True)

    logger.info("Бот запущен и слушает посты. Нажми Ctrl+C для остановки.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен.")
