#!/usr/bin/env python3
"""
Русскоязычные новости бизнеса и экономики в Telegram-канал.
Одна публикация каждые N минут, источник в конце поста.
"""

import asyncio
import html
import logging
import os
import re
import sqlite3
from datetime import datetime, timezone

import feedparser
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
TARGET_CHANNEL_ID = int(os.getenv("TARGET_CHANNEL_ID", "0"))
POST_INTERVAL_MINUTES = int(os.getenv("POST_INTERVAL_MINUTES", "15"))
ENABLE_PARAPHRASE = os.getenv("ENABLE_PARAPHRASE", "false").lower() in ("true", "1", "yes")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or None

FEEDS = [
    ("Ведомости", "https://www.vedomosti.ru/rss/rubric/economics"),
    ("Ведомости", "https://www.vedomosti.ru/rss/rubric/business"),
    ("Коммерсантъ", "https://www.kommersant.ru/RSS/section-economics.xml"),
    ("Коммерсантъ", "https://www.kommersant.ru/RSS/section-business.xml"),
]

DB_PATH = "seen.sqlite"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("newsbot")


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS seen (url TEXT PRIMARY KEY, posted_at TEXT)"
    )
    return conn


def is_seen(conn: sqlite3.Connection, url: str) -> bool:
    row = conn.execute("SELECT 1 FROM seen WHERE url = ?", (url,)).fetchone()
    return row is not None


def mark_seen(conn: sqlite3.Connection, url: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO seen (url, posted_at) VALUES (?, ?)",
        (url, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def collect_items() -> list[dict]:
    items: list[dict] = []
    for source, url in FEEDS:
        try:
            parsed = feedparser.parse(url)
        except Exception as exc:
            log.warning("Не удалось прочитать %s: %s", url, exc)
            continue
        if getattr(parsed, "bozo", False) and not parsed.entries:
            log.warning("Пустая или битая лента %s", url)
            continue
        for entry in parsed.entries[:20]:
            link = (entry.get("link") or "").strip()
            title = strip_html(entry.get("title") or "")
            summary = strip_html(
                entry.get("summary") or entry.get("description") or ""
            )
            if not link or not title:
                continue
            published = entry.get("published_parsed") or entry.get("updated_parsed")
            stamp = 0
            if published:
                try:
                    stamp = int(datetime(*published[:6], tzinfo=timezone.utc).timestamp())
                except Exception:
                    stamp = 0
            items.append(
                {
                    "source": source,
                    "url": link,
                    "title": title,
                    "summary": summary[:700],
                    "stamp": stamp,
                }
            )
    items.sort(key=lambda x: x["stamp"], reverse=True)
    return items


async def paraphrase(title: str, summary: str) -> tuple[str, str]:
    if not ENABLE_PARAPHRASE or not OPENAI_API_KEY:
        return title, summary
    try:
        from openai import AsyncOpenAI

        kwargs = {"api_key": OPENAI_API_KEY}
        if OPENAI_BASE_URL:
            kwargs["base_url"] = OPENAI_BASE_URL
        client = AsyncOpenAI(**kwargs)
        prompt = (
            "Перепиши новость на русском. Смысл не меняй. "
            "Верни две строки: сначала заголовок, затем короткий текст до 400 символов. "
            "Без вступлений и без ссылки на источник.\n\n"
            f"Заголовок: {title}\nТекст: {summary}"
        )
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=400,
        )
        text = (response.choices[0].message.content or "").strip()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return title, summary
        new_title = lines[0]
        new_summary = " ".join(lines[1:]).strip() or summary
        return new_title, new_summary
    except Exception as exc:
        log.warning("Перефраз не сработал: %s", exc)
        return title, summary


def format_post(title: str, summary: str, source: str, url: str) -> str:
    parts = [f"<b>{html.escape(title)}</b>"]
    if summary and summary.lower() != title.lower():
        parts.append("")
        parts.append(html.escape(summary))
    parts.append("")
    parts.append(f"Источник: {html.escape(source)}")
    parts.append(html.escape(url))
    return "\n".join(parts)


async def publish_one(bot: Bot, conn: sqlite3.Connection) -> bool:
    for item in collect_items():
        if is_seen(conn, item["url"]):
            continue
        title, summary = await paraphrase(item["title"], item["summary"])
        text = format_post(title, summary, item["source"], item["url"])
        if len(text) > 4000:
            text = text[:3990] + "…"
        await bot.send_message(chat_id=TARGET_CHANNEL_ID, text=text, disable_web_page_preview=False)
        mark_seen(conn, item["url"])
        log.info("Опубликовано: %s | %s", item["source"], title[:80])
        return True
    log.info("Новых новостей нет")
    return False


async def main() -> None:
    if not BOT_TOKEN or not TARGET_CHANNEL_ID:
        raise SystemExit("Заполни BOT_TOKEN и TARGET_CHANNEL_ID в .env")

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    conn = db()
    interval = max(1, POST_INTERVAL_MINUTES) * 60
    log.info("Старт. Интервал %s мин, канал %s", POST_INTERVAL_MINUTES, TARGET_CHANNEL_ID)

    try:
        while True:
            try:
                await publish_one(bot, conn)
            except Exception as exc:
                log.error("Ошибка публикации: %s", exc)
            await asyncio.sleep(interval)
    finally:
        conn.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Остановлено")
