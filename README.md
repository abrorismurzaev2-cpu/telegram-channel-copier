# Telegram Channel Copier Bot

Бот, который мониторит посты из одного Telegram-канала, немного перефразирует текст (чтобы снизить риск проблем с копированием) и публикует их в ваш канал.

Работает через **Telethon** (userbot).

## Возможности

- Мониторинг новых постов в реальном времени
- Лёгкое перефразирование текста через OpenAI (можно отключить)
- Поддержка текста, фото, видео, документов, альбомов
- Сохранение форматирования где возможно
- Простая настройка через `.env`

## Требования

- Python 3.10+
- Аккаунт Telegram (для userbot)
- API ID и API Hash с [my.telegram.org](https://my.telegram.org)
- (Опционально) OpenAI API ключ для качественного перефразирования

## Установка

```bash
git clone https://github.com/abrorismurzaev2-cpu/telegram-channel-copier.git
cd telegram-channel-copier
pip install -r requirements.txt
```

Скопируй пример конфига:

```bash
cp .env.example .env
```

Заполни `.env`:

```env
API_ID=12345678
API_HASH=your_api_hash_here
PHONE=+79991234567          # номер телефона аккаунта

SOURCE_CHANNEL=@source_channel   # или -100xxxxxxxxxx
TARGET_CHANNEL=@your_channel     # или -100xxxxxxxxxx

# Опционально — для перефразирования
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
ENABLE_PARAPHRASE=true
```

## Запуск

```bash
python main.py
```

При первом запуске Telethon попросит код подтверждения из Telegram (и пароль 2FA, если есть). После этого создастся файл сессии `session.session` — его нужно хранить в секрете.

## Важные замечания

1. **Аккаунт должен быть подписан** на исходный канал.
2. **Аккаунт должен иметь право публиковать** посты в целевом канале (админ с правом Post Messages).
3. Перефразирование делает текст немного другим, но не даёт 100% гарантии от жалоб. Используйте ответственно.
4. Не злоупотребляйте — Telegram может ограничить аккаунт при частых действиях.

## Структура

- `main.py` — основной код бота
- `.env.example` — пример конфигурации
- `requirements.txt` — зависимости

## Лицензия

MIT
