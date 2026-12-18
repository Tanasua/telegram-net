"""Проба: чи може бот мережі взяти ВЕЛИКЕ відео з чужого публічного каналу.

Веб-версія t.me не віддає великі відео («Media is too big»). Ідея: бот
пересилає пост джерела у приватний службовий канал, бере file_id відео з
відповіді й надсилає відео за file_id з нашим підписом. Файл лишається на
серверах Telegram, тож обмеження Bot API на розмір не діють.

Усе надсилається ЛИШЕ в службовий канал (шукаємо його за назвою серед
каналів, куди бота додали адміном). Якщо знайдений канал — один із каналів
мережі, проба зупиняється, нічого не надіславши.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
API = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"
http = httpx.Client(timeout=60)


def call(method: str, **params) -> dict:
    data = http.post(f"{API}/{method}", json=params).json()
    if not data.get("ok"):
        raise RuntimeError(f"{method}: {data.get('description', data)}")
    return data["result"]


def network_chat_ids() -> set[int]:
    seed = json.loads((ROOT / "data/sources_seed.json").read_text(encoding="utf-8"))
    ids = set()
    for ch in seed.get("channels", []):
        chat = ch.get("telegram_chat_id")
        if not chat:
            continue
        try:
            ids.add(int(call("getChat", chat_id=chat)["id"]))
        except Exception as exc:  # без цього списку пробу не продовжуємо
            raise SystemExit(f"Не вдалося перевірити канал мережі {chat}: {exc}")
    return ids


def main() -> None:
    cfg = json.loads((ROOT / "probe/config.json").read_text(encoding="utf-8"))
    me = call("getMe")
    print(f"Бот мережі: @{me['username']} ({me.get('first_name', '')})")

    channels = {}
    for upd in call("getUpdates", allowed_updates=["my_chat_member"]):
        m = upd.get("my_chat_member")
        if m and m["chat"]["type"] == "channel":
            channels[m["chat"]["id"]] = (m["chat"].get("title", ""), m["new_chat_member"]["status"])
    print("Канали, де бота нещодавно додали чи змінили права:")
    for cid, (title, status) in channels.items():
        print(f"  {cid} · «{title}» · {status}")

    title = cfg.get("service_channel_title", "").strip()
    if not title:
        print("Назву службового каналу не вказано — лише перелік, нічого не надсилаю.")
        return
    matches = [cid for cid, (t, status) in channels.items() if t.strip() == title and status == "administrator"]
    if len(matches) != 1:
        raise SystemExit(f"Службовий канал «{title}» з ботом-адміном не знайдено однозначно: {matches}")
    target = matches[0]
    if target in network_chat_ids():
        raise SystemExit("Знайдений канал — один із каналів мережі. Зупиняюсь, нічого не надіслано.")

    source, msg_id = cfg["source"], int(cfg["message_id"])
    try:
        fwd = call("forwardMessage", chat_id=target, from_chat_id=source, message_id=msg_id, disable_notification=True)
    except RuntimeError as exc:
        print(f"РЕЗУЛЬТАТ: бот НЕ може переслати пост з {source}: {exc}")
        sys.exit(2)
    video = fwd.get("video")
    if not video:
        print(f"РЕЗУЛЬТАТ: пересилання спрацювало, але в повідомленні немає відео: {sorted(fwd)}")
        sys.exit(3)
    size_mb = (video.get("file_size") or 0) / 1024 / 1024
    print(f"Переслано: відео {video.get('duration')} с, {size_mb:.1f} МБ, {video.get('width')}x{video.get('height')}")
    sent = call(
        "sendVideo",
        chat_id=target,
        video=video["file_id"],
        caption="<b>Проба сітки</b>\n\nТак виглядатиме пост з великим відео з джерела.",
        parse_mode="HTML",
        supports_streaming=True,
        disable_notification=True,
    )
    print(f"РЕЗУЛЬТАТ: працює. Відео надіслано за file_id у службовий канал (повідомлення {sent['message_id']}).")


if __name__ == "__main__":
    main()
