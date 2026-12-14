#!/usr/bin/env python3
"""Публикует новые релизы GitHub в Telegram-канал.

Вариант для GitHub Actions:
  - настройки приходят из переменных окружения (Secrets / Variables репозитория);
  - состояние хранится в файле state.json в корне репозитория, workflow его коммитит.

Локальный запуск тоже работает: можно указать .env рядом со скриптом или задать переменные вручную.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
ATOM = "https://github.com/{repo}/releases.atom"
TG_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LEN = 4096
NS = {"a": "http://www.w3.org/2005/Atom"}


def load_env() -> dict:
    data = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GITHUB_REPO", "STATE_FILE"):
        if data.get(key):
            os.environ.setdefault(key, data[key])
    return data


def get_text(el, tag):
    child = el.find(tag, NS)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def plain(html: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.I)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.I)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&nbsp;", " ")
    )
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def fetch_releases(repo: str, timeout: int = 20) -> list:
    url = ATOM.format(repo=repo)
    req = urllib.request.Request(url, headers={"User-Agent": "github-telegram-relay/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    root = ET.fromstring(raw)
    releases = []
    for entry in root.findall("a:entry", NS):
        link = ""
        for l in entry.findall("a:link", NS):
            if l.get("rel") in (None, "alternate"):
                link = l.get("href", "")
                break
        releases.append(
            {
                "id": get_text(entry, "a:id"),
                "title": get_text(entry, "a:title"),
                "link": link,
                "updated": get_text(entry, "a:updated"),
                "content": get_text(entry, "a:content"),
            }
        )
    return releases


def load_state(path: Path) -> set:
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return set(data.get("seen", []))
    except (json.JSONDecodeError, OSError):
        return set()


def save_state(path: Path, seen: set) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"seen": sorted(seen)[-200:]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def format_message(release: dict, repo: str) -> str:
    title = release["title"] or "Новый релиз"
    desc = plain(release.get("content", ""))
    if len(desc) > 1200:
        desc = desc[:1200].rstrip() + "…"
    parts = [f"<b>{title}</b> — {repo}"]
    if desc:
        parts.append(desc)
    if release.get("link"):
        parts.append(f'<a href="{release["link"]}">Открыть релиз на GitHub</a>')
    text = "\n\n".join(parts)
    return text if len(text) <= MAX_LEN else text[: MAX_LEN - 1] + "…"


def send_telegram(token: str, chat_id: str, text: str, timeout: int = 20) -> None:
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        TG_API.format(token=token),
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Telegram ответил {e.code}: {detail}") from e
    if not body.get("ok"):
        raise RuntimeError(f"Telegram error: {body}")


def main() -> int:
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "@Nurv_ad-Pril")
    repo = os.environ.get("GITHUB_REPO", "nurvad/fuel-log-apk")
    # В Actions состояние лежит рядом со скриптом; при локальном запуске можно переопределить.
    state_default = HERE / "state.json"
    state_file = Path(os.environ.get("STATE_FILE") or state_default).expanduser()

    if not token:
        print("Не задан TELEGRAM_BOT_TOKEN (Secret репозитория или .env)", file=sys.stderr)
        return 2

    releases = fetch_releases(repo)
    seen = load_state(state_file)

    if not releases:
        print(f"В {repo} релизов не найдено", file=sys.stderr)
        return 0

    # Первый запуск: запоминаем текущие релизы и ничего не отправляем.
    if not seen:
        save_state(state_file, {r["id"] for r in releases if r["id"]})
        print(f"Первый запуск: запомнил {len(releases)} релиз(ов), ничего не отправлял.")
        return 0

    fresh = [r for r in releases if r["id"] and r["id"] not in seen]
    sent_any = False
    # В ленте новые сверху; отправляем от старых к новым.
    for release in reversed(fresh):
        text = format_message(release, repo)
        try:
            send_telegram(token, chat_id, text)
        except RuntimeError as e:
            print(f"Не удалось отправить «{release['title']}»: {e}", file=sys.stderr)
            save_state(state_file, seen)
            return 1
        seen.add(release["id"])
        sent_any = True

    save_state(state_file, seen)
    if sent_any:
        print(f"Отправлено новых релизов: {len(fresh)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
