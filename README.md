# Telegram Channel Copier Bot (Bot API version)

Безопасная версия бота, которая работает **только через Bot Token** (без входа в личный аккаунт).

Бот копирует посты из одного канала в другой и слегка перефразирует текст.

> **Важное ограничение**:  
> Бот **должен быть администратором** в исходном канале (с правом читать сообщения), иначе он не будет получать новые посты.

Если у тебя нет возможности добавить бота админом в исходный канал — эта версия не подойдёт, и придётся использовать userbot (Telethon).

---

## Возможности

- Работает только с Bot Token (безопасно)
- Лёгкое перефразирование текста через OpenAI / совместимые API
- Поддержка текста, фото, видео, документов
- Простая настройка

## Установка

```bash
git clone https://github.com/abrorismurzaev2-cpu/telegram-channel-copier.git
cd telegram-channel-copier
pip install -r requirements.txt
```

Скопируй конфиг:

```bash
cp .env.example .env
```

Заполни `.env`:

```env
BOT_TOKEN=123456:ABC-DEF...          # токен от @BotFather

SOURCE_CHANNEL_ID=-100xxxxxxxxxx     # ID исходного канала
TARGET_CHANNEL_ID=-100xxxxxxxxxx     # ID твоего канала

# Опционально — перефразирование
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
ENABLE_PARAPHRASE=true
```

### Как получить ID канала

1. Добавь бота [@userinfobot](https://t.me/userinfobot) или [@getidsbot](https://t.me/getidsbot) в канал
2. Или перешли любой пост из канала боту [@RawDataBot](https://t.me/RawDataBot)

ID канала выглядит как `-1001234567890`

## Настройка прав бота

1. Добавь бота **администратором** в **исходный** канал (чтобы он получал посты)
2. Добавь бота **администратором** в **твой** канал (с правом публиковать сообщения)

## Запуск

```bash
python main.py
```

Бот начнёт слушать новые посты из исходного канала и публиковать их в твой.

## Перефразирование

Если указать `OPENAI_API_KEY` — текст будет слегка переписан.  
Можно использовать любой OpenAI-совместимый API (в том числе Grok):

```env
OPENAI_BASE_URL=https://api.x.ai/v1
OPENAI_API_KEY=xai-...
OPENAI_MODEL=grok-beta
```

Если ключ не указан — текст копируется без изменений.

## Структура

- `main.py` — основной код
- `.env.example` — пример конфигурации
- `requirements.txt` — зависимости

## Лицензия

MIT
