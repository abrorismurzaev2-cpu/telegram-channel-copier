"""Vercel Cron: русские новости бизнес/экономика/крипта/золото/евро, развёрнутый пост, каждые 15 мин."""

import hashlib
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler

FEEDS = [
    ("Ведомости", "https://www.vedomosti.ru/rss/rubric/economics"),
    ("Ведомости", "https://www.vedomosti.ru/rss/rubric/business"),
    ("Ведомости", "https://www.vedomosti.ru/rss/rubric/finance"),
    ("Коммерсантъ", "https://www.kommersant.ru/RSS/section-economics.xml"),
    ("Коммерсантъ", "https://www.kommersant.ru/RSS/section-business.xml"),
    ("ForkLog", "https://forklog.com/feed"),
]

TOPIC_RE = re.compile(
    r"крипт|биткоин|bitcoin|ethereum|eth\b|btc\b|блокчейн|токен|стейблкоин|usdt|"
    r"золот|gold|xau|евро\b|eur\b|курс\s+валют|валютн|доллар|рубл|"
    r"бизнес|эконом|рынк|инфляц|ставк|цб\b|банк|инвест|акци|бирж|нефть|сырь",
    re.I,
)

DISCUSSION_URL = "https://t.me/+ywht1eRFcZdmMmNi"
DISCUSSION_LABEL = "Обсуждения твоих идей"
MARKER = "NB"
UA = "Mozilla/5.0 (compatible; biznes-news-bot/1.1)"


def env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def tg(method: str, payload: dict) -> dict:
    token = env("BOT_TOKEN")
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode())
    if not body.get("ok"):
        raise RuntimeError(f"{method}: {body}")
    return body


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def key_of(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:12]


def fetch_url(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def extract_meta_description(page: str) -> str:
    m = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        page,
        re.I,
    )
    if not m:
        m = re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']',
            page,
            re.I,
        )
    return strip_html(m.group(1)) if m else ""


def extract_article_facts(page: str) -> str:
    blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        page,
        flags=re.I | re.S,
    )
    for block in blocks:
        try:
            data = json.loads(block)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            body = item.get("articleBody") or item.get("description") or ""
            if isinstance(body, str) and len(body) > 80:
                return strip_html(body)[:2500]
    return ""


def fetch_feed(source: str, url: str) -> list:
    raw = fetch_url(url, timeout=25)
    root = ET.fromstring(raw)
    items = []
    for item in root.iter("item"):
        title = strip_html("".join(item.findtext("title") or ""))
        link = (item.findtext("link") or "").strip()
        summary = strip_html(
            "".join(item.findtext("description") or item.findtext("summary") or "")
        )
        if not title or not link:
            continue
        blob = f"{title} {summary}"
        if source != "ForkLog" and not TOPIC_RE.search(blob):
            continue
        items.append(
            {"source": source, "title": title, "url": link, "summary": summary[:1200]}
        )
    return items


def collect():
    found = []
    errors = []
    for source, url in FEEDS:
        try:
            found.extend(fetch_feed(source, url))
        except Exception as exc:
            errors.append(f"{source}: {exc}")
    uniq = []
    seen = set()
    for item in found:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        uniq.append(item)
    return uniq, errors


def load_state() -> set:
    data = tg("getMyDescription", {})["result"]
    text = data.get("description") or ""
    if not text.startswith(MARKER):
        return set()
    return set(re.findall(r"[0-9a-f]{12}", text))


def save_state(keys: set) -> None:
    body = MARKER + " " + " ".join(list(keys)[-36:])
    tg("setMyDescription", {"description": body[:512]})


def expand_with_ai(title: str, seed: str, source: str) -> str:
    key = env("OPENAI_API_KEY")
    if not key:
        return ""
    base = env("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    model = env("OPENAI_MODEL") or "gpt-4o-mini"
    prompt = (
        "Напиши развёрнутую новостную заметку на русском (900–1400 символов). "
        "Сохрани факты, но полностью перепиши своими словами. "
        "3–4 абзаца. Без заголовка и ссылок.\n\n"
        f"Заголовок: {title}\nИсточник: {source}\nФакты: {seed[:1800]}"
    )
    payload = {
        "model": model,
        "temperature": 0.55,
        "max_tokens": 900,
        "messages": [{"role": "user", "content": prompt}],
    }
    try:
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode())
        text = (data["choices"][0]["message"]["content"] or "").strip()
        return text[:2000] if len(text) > 200 else ""
    except Exception:
        return ""


def expand_locally(title: str, seed: str, source: str) -> str:
    if not seed:
        seed = title
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", seed) if s.strip()]
    facts = []
    for s in sentences:
        if len(s) < 20:
            continue
        if len(s) > 280:
            s = s[:277] + "…"
        facts.append(s)
        if len(facts) >= 6:
            break
    if not facts:
        facts = [title]
    p1 = facts[0]
    p2 = " ".join(facts[1:3]) if len(facts) > 1 else (
        "Тема активно обсуждается на фоне новостей бизнеса, рынков и финансов."
    )
    p3 = " ".join(facts[3:5]) if len(facts) > 3 else (
        "Для читателей важны последствия для курса валют, инвестиций и реального сектора."
    )
    p4 = (
        f"Подробности — на сайте издания «{source}». "
        f"Сравнивайте с другими отчётами рынка."
    )
    body = "\n\n".join([p1, p2, p3, p4])
    if len(body) < 700:
        body += (
            "\n\nТакие новости влияют на ожидания инвесторов, "
            "курс активов и решения компаний. Смотрите не только заголовок, "
            "но и контекст: ставки, спрос, регулирование."
        )
    return body[:1800]


def build_long_post(title: str, summary: str, source: str, url: str) -> str:
    meta = ""
    facts = ""
    try:
        page = fetch_url(url, timeout=18)
        meta = extract_meta_description(page)
        facts = extract_article_facts(page)
    except Exception:
        pass
    seed_parts = []
    if summary and summary.lower() not in title.lower():
        seed_parts.append(summary)
    if meta and meta.lower() not in (summary or "").lower():
        seed_parts.append(meta)
    if facts:
        sentences = re.split(r"(?<=[.!?])\s+", facts)
        seed_parts.append(" ".join(sentences[:4]))
    seed = re.sub(r"\s+", " ", " ".join(seed_parts).strip())
    expanded = expand_with_ai(title, seed, source)
    body = expanded if expanded else expand_locally(title, seed, source)
    parts = [
        f"<b>{html.escape(title)}</b>",
        "",
        html.escape(body),
        "",
        f"Источник: {html.escape(source)}",
        html.escape(url),
        "",
        f'💬 <a href="{DISCUSSION_URL}">{html.escape(DISCUSSION_LABEL)}</a>',
    ]
    return "\n".join(parts)[:4000]


def run() -> str:
    token = env("BOT_TOKEN")
    chat_id = env("TARGET_CHANNEL_ID")
    if not token or not chat_id:
        return "missing BOT_TOKEN or TARGET_CHANNEL_ID"
    try:
        keys = load_state()
    except Exception as exc:
        return f"state failed: {exc}"
    try:
        items, errors = collect()
    except Exception as exc:
        return f"feeds failed: {exc}"
    picked = next((item for item in items if key_of(item["url"]) not in keys), None)
    if not picked:
        return "no new items" + (("; " + "; ".join(errors)) if errors else "")
    try:
        text = build_long_post(
            picked["title"], picked["summary"], picked["source"], picked["url"]
        )
        tg(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": False,
            },
        )
    except Exception as exc:
        return f"send failed: {exc}"
    keys.add(key_of(picked["url"]))
    try:
        save_state(keys)
    except Exception as exc:
        return f"posted but state failed: {exc}"
    return f"posted {picked['source']}: {picked['title'][:100]}"


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        secret = env("CRON_SECRET")
        auth = self.headers.get("Authorization", "")
        if secret and auth != f"Bearer {secret}":
            self._send(401, "unauthorized")
            return
        try:
            message = "v3 " + run()
            code = 200 if "missing" not in message else 500
            self._send(code, message)
        except Exception as exc:
            self._send(500, f"v3 error: {exc}")

    def do_POST(self):
        self.do_GET()

    def _send(self, code: int, message: str) -> None:
        body = message.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:
        return
