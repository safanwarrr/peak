"""Telegram alerts: anyone who sends /start to the bot gets a push the moment a story starts rising,
with a button that opens that story's briefing on the website.

Two background threads, started by worker.py when TELEGRAM_BOT_TOKEN is set:
  - listen(): reads messages sent to the bot (/start, /stop) and keeps the subscriber list;
  - announce(): every few seconds, sends any new visible story that hasn't been sent yet.
Subscribers live in the main database, so people who joined also get alerts during replays."""
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import config
import newsrooms
from db import get_db

API = "https://api.telegram.org/bot{token}/{method}"
LONDON = ZoneInfo("Europe/London")
WELCOME = ("You're following Peak. 🔴\n\nWhen a story starts rising on Bluesky, you'll get a message here "
           "with what it is and a link to its briefing.\n\nSend /stop to stop.")


def call(method, **params):
    """One Telegram Bot API request; returns its result, or None on failure (alerts must never stop Peak)."""
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, method=method)
    data = json.dumps(params).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    timeout = params.get("timeout", 0) + 10
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
            return out.get("result") if out.get("ok") else None
    except Exception as e:
        print(f"[alerts] {method} failed: {type(e).__name__}")
        return None


def listen(subs):
    offset = None
    while True:
        updates = call("getUpdates", timeout=25, offset=offset, allowed_updates=["message"]) or []
        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            chat, text = msg.get("chat", {}).get("id"), (msg.get("text") or "").strip().lower()
            if chat is None:
                continue
            if text.startswith("/start"):
                subs.update_one({"_id": chat}, {"$set": {"joined_at": datetime.now(timezone.utc),
                                                         "name": msg["chat"].get("first_name")}}, upsert=True)
                call("sendMessage", chat_id=chat, text=WELCOME)
                print(f"[alerts] new follower ({subs.count_documents({})} in total)")
            elif text.startswith("/stop"):
                subs.delete_one({"_id": chat})
                call("sendMessage", chat_id=chat, text="Stopped. Send /start to follow Peak again.")
        if not updates:
            time.sleep(1)


def story_url(trend_id, replay):
    return f"{config.SITE_URL}/t/{trend_id}" + ("?replay=1" if replay else "")


def message(t, now, cov=()):
    since = t["created_at"].astimezone(LONDON).strftime("%H:%M")
    cat = (t.get("category") or "").upper()
    return (f"🔴 <b>RISING NOW</b>{' · ' + cat if cat else ''}\n\n"
            f"<b>{escape(t['title'])}</b>\n{escape(t.get('one_line') or '')}\n\n"
            f"Spotted by Peak at {since}. {newsrooms.summary_line(list(cov))}")


def escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def announce(db, subs, replay):
    while True:
        try:
            status = db.status.find_one({"_id": "worker"}) or {}
            now = status.get("minute")
            q = {"hidden": False, "title": {"$nin": [None, ""]}, "alerted_at": {"$exists": False},
                 "status": {"$nin": ["resolved", "expired"]}}
            if now:   # only fresh stories: never a burst of old ones when Peak restarts
                q["created_at"] = {"$gte": now - timedelta(minutes=30)}
            for t in db.trends.find(q).sort("created_at", 1):
                # mark first, so a crash never sends the same story twice
                db.trends.update_one({"_id": t["_id"]}, {"$set": {"alerted_at": datetime.now(timezone.utc)}})
                text = message(t, now, newsrooms.coverage(db, t))
                button = {"inline_keyboard": [[{"text": "Open briefing →", "url": story_url(t["_id"], replay)}]]}
                sent = 0
                for s in subs.find({}, {"_id": 1}):
                    if call("sendMessage", chat_id=s["_id"], text=text, parse_mode="HTML",
                            reply_markup=button, link_preview_options={"is_disabled": True}):
                        sent += 1
                print(f"[alerts] sent '{t['title']}' to {sent} follower(s)")
        except Exception as e:
            print(f"[alerts] {e!r}")
        time.sleep(5)


def start(db, replay):
    if not config.TELEGRAM_BOT_TOKEN:
        print("[alerts] no TELEGRAM_BOT_TOKEN in .env: phone alerts are off")
        return
    me = call("getMe")
    if not me:
        print("[alerts] the Telegram token didn't work: phone alerts are off")
        return
    subs = get_db().telegram_subscribers
    print(f"[alerts] on: t.me/{me['username']} ({subs.count_documents({})} follower(s))")
    if not replay:   # only one program may read the bot's messages; replays just send
        threading.Thread(target=listen, args=(subs,), daemon=True).start()
    threading.Thread(target=announce, args=(db, subs, replay), daemon=True).start()


if __name__ == "__main__":
    # quick check: python alerts.py  -> prints the bot's link and sends a test message to every follower
    me = call("getMe")
    if not me:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing or wrong in .env")
    subs = get_db().telegram_subscribers
    print(f"Bot: https://t.me/{me['username']}  followers: {subs.count_documents({})}")
    for s in subs.find({}, {"_id": 1}):
        call("sendMessage", chat_id=s["_id"], text="✅ Test from Peak: alerts are working.")
