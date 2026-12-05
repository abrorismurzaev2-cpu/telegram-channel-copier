#!/usr/bin/env python3
"""
Telegram Channel Copier Bot
Мониторит посты из одного канала, слегка перефразирует текст и публикует в другой.
"""

import asyncio
import logging
import os
import re
from typing import Optional

from dotenv import load_dotenv
from telethon import TelegramClient, events
from telethon.tl.types import (
    MessageMediaPhoto,
    MessageMediaDocument,
    MessageMediaWebPage,
)

load_dotenv()

# ==================== Конфигурация ====================
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
PHONE = os.getenv("PHONE", "")

SOURCE_CHANNEL = os.getenv("SOURCE_CHANNEL", "")
TARGET_CHANNEL = os.getenv("TARGET_CHANNEL", "")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")  # можно указать другой endpoint
ENABLE_PARAPHRASE = os.getenv("ENABLE_PARAPHRASE", "true").lower() in ("true", "1", "yes")

# ======================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Клиент Telethon
client = TelegramClient("session", API_ID, API_HASH)


async def paraphrase_text(text: str) -> str:
    """
    Лёгкое перефразирование текста с помощью OpenAI-совместимого API.
    Если ключ не задан или ошибка — возвращает исходный текст.
    """
    if not text or not text.strip():
        return text

    if not ENABLE_PARAPHRASE or not OPENAI_API_KEY:
        return text

    try:
        from openai import AsyncOpenAI

        kwargs = {"api_key": OPENAI_API_KEY}
        if OPENAI_BASE_URL:
            kwargs["base_url"] = OPENAI_BASE_URL

        openai_client = AsyncOpenAI(**kwargs)

        prompt = (
            "Перепиши следующий текст на русском языке, сохранив смысл, стиль и тон. "
            "Измени формулировки, синонимы и структуру предложений так, чтобы текст "
            "выглядел оригинальным, но передавал ту же информацию. "
            "Не добавляй ничего лишнего, не пиши комментарии. "
            "Сохрани эмодзи, хештеги и ссылки, если они есть.\n\n"
            f"Текст:\n{text}"
        )

        response = await openai_client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "Ты помощник, который аккуратно перефразирует тексты."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=2000,
        )

        result = response.choices[0].message.content.strip()
        logger.info("Текст успешно перефразирован")
        return result

    except Exception as e:
        logger.warning(f"Ошибка при перефразировании: {e}. Использую оригинальный текст.")
        return text


def clean_text(text: Optional[str]) -> str:
    """Небольшая очистка текста."""
    if not text:
        return ""
    # Убираем лишние пробелы
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def process_message(event):
    """Обработка нового сообщения из исходного канала."""
    message = event.message

    # Пропускаем служебные сообщения
    if not message or message.action:
        return

    logger.info(f"Получен новый пост (id={message.id})")

    original_text = message.message or message.raw_text or ""
    text = clean_text(original_text)

    # Перефразируем только если есть текст
    if text:
        text = await paraphrase_text(text)

    try:
        # Если есть медиа — скачиваем и отправляем заново
        if message.media and not isinstance(message.media, MessageMediaWebPage):
            # Скачиваем медиа во временный файл
            file_path = await client.download_media(message)

            if file_path:
                await client.send_file(
                    TARGET_CHANNEL,
                    file_path,
                    caption=text if text else None,
                    parse_mode="html",
                )
                # Удаляем временный файл
                try:
                    os.remove(file_path)
                except Exception:
                    pass
                logger.info("Пост с медиа успешно опубликован")
            else:
                # Если не удалось скачать — просто текст
                if text:
                    await client.send_message(TARGET_CHANNEL, text, parse_mode="html")
                    logger.info("Опубликован только текст (медиа не скачалось)")
        else:
            # Только текст
            if text:
                await client.send_message(TARGET_CHANNEL, text, parse_mode="html")
                logger.info("Текстовый пост успешно опубликован")
            else:
                logger.info("Пустое сообщение — пропущено")

    except Exception as e:
        logger.error(f"Ошибка при публикации: {e}")


async def main():
    if not all([API_ID, API_HASH, PHONE, SOURCE_CHANNEL, TARGET_CHANNEL]):
        logger.error("Заполни все обязательные переменные в .env файле!")
        return

    logger.info("Запуск бота...")
    await client.start(phone=PHONE)

    me = await client.get_me()
    logger.info(f"Авторизован как: {me.first_name} (@{me.username})")

    # Проверяем доступ к каналам
    try:
        source = await client.get_entity(SOURCE_CHANNEL)
        target = await client.get_entity(TARGET_CHANNEL)
        logger.info(f"Источник: {getattr(source, 'title', SOURCE_CHANNEL)}")
        logger.info(f"Цель:     {getattr(target, 'title', TARGET_CHANNEL)}")
    except Exception as e:
        logger.error(f"Не удалось получить доступ к каналам: {e}")
        return

    # Подписываемся на новые сообщения в исходном канале
    @client.on(events.NewMessage(chats=SOURCE_CHANNEL))
    async def handler(event):
        await process_message(event)

    logger.info("Бот запущен и слушает новые посты. Нажми Ctrl+C для остановки.")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен.")
