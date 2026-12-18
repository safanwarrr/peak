"""Telegram alerts: a journalist makes a Peak account on the website, connects Telegram by scanning a QR code
(a one-time /start <code> link), and gets a push the moment a story starts rising, with a button that opens
its briefing. Their account page (website) holds their settings, which this bot reads for every alert:

  sensitivity    only the sure ones (1% level, the default) / more (10%) / everything (25%)
  topics         only stories about their topics (beats.py, matched by meaning), learning from their feedback
  outlets        their own outlets, added to "who's covered it yet"
  buttons on every alert: Useful / Not a story / Not my beat. "Not a story" and "Useful" train the junk
  filter (junk.py); "Useful" and "Not my beat" teach that journalist's own topic cut-off (logistic regression).

People who just tap Start without an account get every "sure" story.

Two background threads, started by worker.py when TELEGRAM_BOT_TOKEN is set:
  - listen(): reads messages and button presses (live Peak only: one program may read the bot);
  - announce(): every few seconds, sends each new story to the journalists it suits.
Subscribers, accounts and feedback live in the main database. Replays only alert followers marked demo
(python alerts.py demo <chat id>), and say REPLAY. A database lease makes sure only one copy of Peak reads the
bot and sends alerts, so nobody gets doubles."""
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId

import config
import newsrooms
from beats import learn_cut
from db import get_db

API = "https://api.telegram.org/bot{token}/{method}"
LONDON = ZoneInfo("Europe/London")
SENSITIVITY = {0.01: "Only the sure ones", 0.10: "More", 0.25: "Everything"}
DEFAULT_SENSITIVITY = 0.01   # tested: at this level the stories kept were mostly real
WELCOME = ("You're following Peak. 🔴\n\nWhen a story starts rising on Bluesky, you'll get a message here "
           "with what it is and a link to its briefing.\n\n"
           "Choose how many alerts you get, your topics and the outlets you watch on the Peak website: "
           "{site}/account\n\nEvery alert has buttons: tell Peak what's useful and what isn't, and it learns.\n/stop to stop.")
THANKS = {"useful": "👍 Thanks! Peak will send you more stories like this.",
          "notstory": "🚫 Thanks! Peak will learn to skip stories like this.",
          "notbeat": "Thanks! Peak will adjust your topic."}
COMMANDS = [("settings", "Change your alerts on the Peak website"), ("help", "What Peak does"), ("stop", "Stop alerts")]


class TokenBucket:
    """Telegram allows about 30 messages a second: send at full speed until the tokens run out, then wait only
    as long as needed (shared by every story, so two stories breaking at once still stay under the limit)."""

    def __init__(self, rate=config.TELEGRAM_SENDS_PER_SEC, size=config.TELEGRAM_SENDS_PER_SEC):
        self.rate, self.size, self.tokens, self.t = rate, size, size, time.monotonic()
        self.lock = threading.Lock()

    def take(self):
        with self.lock:
            now = time.monotonic()
            self.tokens = min(self.size, self.tokens + (now - self.t) * self.rate)
            self.t = now
            wait = 0 if self.tokens >= 1 else (1 - self.tokens) / self.rate
            self.tokens -= 1
        if wait:
            time.sleep(wait)


SENDS = TokenBucket()
HEALTH = {"fails": 0, "ok": True}   # refused calls in a row: after 3, the website shows "Alerts paused"


def _health(ok):
    was = HEALTH["ok"]
    HEALTH["fails"] = 0 if ok else HEALTH["fails"] + 1
    HEALTH["ok"] = ok or HEALTH["fails"] < 3
    if HEALTH["ok"] != was:
        print(f"[alerts] Telegram {'working again' if HEALTH['ok'] else 'refused 3 calls in a row: alerts paused'}")
        try:
            get_db().status.update_one({"_id": "alerts"}, {"$set": {"ok": HEALTH["ok"], "at": datetime.now(timezone.utc)}},
                                       upsert=True)
        except Exception:
            pass


def call(method, _tries=3, **params):
    """One Telegram Bot API request; returns its result, or None on failure (alerts must never stop Peak).
    If Telegram says "slow down" (429), waits the time it asks for and tries again."""
    if method == "sendMessage":
        SENDS.take()
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, method=method)
    data = json.dumps(params).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    timeout = params.get("timeout", 0) + 5
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
            if not out.get("ok"):
                print(f"[alerts] {method} refused by Telegram: {out.get('description')}")
            _health(bool(out.get("ok")))
            return out.get("result") if out.get("ok") else None
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except Exception:
            body = {}
        if e.code == 429 and _tries > 1:
            wait = (body.get("parameters") or {}).get("retry_after", 1)
            print(f"[alerts] Telegram asked Peak to wait {wait}s before {method}")
            time.sleep(wait)
            return call(method, _tries=_tries - 1, **params)
        print(f"[alerts] {method} refused by Telegram: {body.get('description', e.code)}")
        # a blocked or deleted chat is that journalist's choice, not a broken bot
        _health(e.code in (400, 403))
        return None
    except Exception as e:
        print(f"[alerts] {method} failed: {type(e).__name__}")
        _health(False)
        return None


class Lease:
    """Leader election with a lease: only the copy of Peak holding this lock reads the bot or sends alerts.
    The holder renews it every few seconds; if it crashes, the lock runs out after config.LEASE_SECONDS."""

    def __init__(self, name):
        import os, socket
        self.name, self.me = name, f"{socket.gethostname()}:{os.getpid()}"
        self.col = get_db().locks
        self.warned = False

    def hold(self):
        now = datetime.now(timezone.utc)
        from pymongo.errors import DuplicateKeyError
        try:
            got = self.col.find_one_and_update(
                {"_id": self.name, "$or": [{"owner": self.me}, {"expires": {"$lt": now}}]},
                {"$set": {"owner": self.me, "expires": now + timedelta(seconds=config.LEASE_SECONDS)}}, upsert=True)
            ok = True
        except DuplicateKeyError:   # someone else holds it and it hasn't run out
            ok = False
        if not ok and not self.warned:
            other = (self.col.find_one({"_id": self.name}) or {}).get("owner")
            print(f"[alerts] another copy of Peak ({other}) is already sending alerts: this one won't, to avoid doubles")
        self.warned = not ok
        return ok


def escape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Bot:
    def __init__(self, db, replay):
        self.db, self.replay = db, replay
        self.main = get_db()
        self.subs = self.main.telegram_subscribers
        self.listen_lease, self.send_lease = Lease("telegram-listen"), Lease(f"telegram-send:{db.name}")
        self.beats = None
        try:
            from beats import Beats
            from embed import Embedder
            self.beats = Beats(Embedder(cache=self.main.emb_cache))
        except Exception as e:
            print(f"[alerts] beats work by words only (no embeddings: {e!r})")

    # ---------- reading messages and button presses ----------
    def listen(self):
        call("setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS])
        offset = None
        while True:
            # short polls: a long-held request sometimes missed a tap until it ran out (taps arrived ~35 s late)
            if not self.listen_lease.hold():
                time.sleep(10)
                continue
            asked = time.time()
            updates = call("getUpdates", timeout=5, offset=offset, allowed_updates=["message", "callback_query"]) or []
            if updates:
                print(f"[alerts] {datetime.now(LONDON):%H:%M:%S} {len(updates)} update(s) after a {time.time() - asked:.1f}s wait")
            for u in updates:
                offset = u["update_id"] + 1
                if "callback_query" in u:
                    print(f"[alerts] {datetime.now(LONDON):%H:%M:%S} got a button tap")
                try:
                    if "callback_query" in u:
                        self.on_button(u["callback_query"])
                    elif "message" in u:
                        self.on_message(u["message"])
                except Exception as e:
                    print(f"[alerts] couldn't handle an update: {e!r}")
            if not updates:
                time.sleep(1)

    def say(self, chat, text, **kw):
        return call("sendMessage", chat_id=chat, text=text, parse_mode="HTML",
                    link_preview_options={"is_disabled": True}, **kw)

    def on_message(self, msg):
        chat = msg.get("chat", {}).get("id")
        raw = (msg.get("text") or "").strip()
        cmd, _, arg = raw.partition(" ")
        cmd = cmd.lower().split("@")[0]
        if chat is None:
            return
        welcome = WELCOME.format(site=config.SITE_URL)
        if cmd == "/start":
            user = self.link(chat, arg.strip(), msg["chat"]) if arg.strip() else None
            self.subs.update_one({"_id": chat}, {"$set": {"joined_at": datetime.now(timezone.utc),
                                                          "name": msg["chat"].get("first_name"),
                                                          **({"user_id": user["_id"]} if user else {})},
                                                 "$setOnInsert": {"sensitivity": DEFAULT_SENSITIVITY}}, upsert=True)
            if user:
                self.say(chat, f"✅ Connected to your Peak account ({escape(user['email'])}).\n\n" + welcome)
                print(f"[alerts] a Peak account connected its Telegram ({self.subs.count_documents({})} follower(s))")
            else:
                if arg.strip():
                    self.say(chat, "That connect link has expired. Make a new one on your Peak account page; "
                                   "until then you get every story.")
                self.say(chat, welcome)
                print(f"[alerts] new follower ({self.subs.count_documents({})} in total)")
            return
        if cmd == "/stop":
            self.subs.delete_one({"_id": chat})
            self.main.users.update_many({"telegram.chat": chat}, {"$unset": {"telegram": ""}})
            self.say(chat, "Stopped. Send /start to follow Peak again.")
            return
        if not self.subs.find_one({"_id": chat}):
            self.say(chat, "Send /start first.")
        elif cmd in ("/settings", "/sensitivity", "/beat", "/beats", "/outlet", "/outlets"):
            self.say(chat, f"Change how many alerts you get, your topics and your outlets here: {config.SITE_URL}/account")
        elif cmd == "/help":
            self.say(chat, welcome)
        else:
            self.say(chat, "I didn't get that. /help shows what I can do.")

    def link(self, chat, code, tg_chat):
        """/start <code> from the website's "Connect Telegram" QR: tie this chat to that Peak account."""
        now = datetime.now(timezone.utc)
        user = self.main.users.find_one({"link.code": code, "link.expires": {"$gt": now}})
        if not user:
            return None
        name = " ".join(x for x in (tg_chat.get("first_name"), tg_chat.get("last_name")) if x) or tg_chat.get("username")
        self.main.users.update_many({"telegram.chat": chat, "_id": {"$ne": user["_id"]}}, {"$unset": {"telegram": ""}})
        if user.get("telegram") and user["telegram"]["chat"] != chat:   # moved to a new phone / account
            self.subs.delete_one({"_id": user["telegram"]["chat"]})
        self.main.users.update_one({"_id": user["_id"]}, {"$set": {"telegram": {"chat": chat, "name": name, "linked_at": now}},
                                                          "$unset": {"link": ""}})
        return user

    def prefs(self, sub):
        """A follower's settings: from their Peak account if they connected one, else the defaults."""
        user = self.main.users.find_one({"_id": sub["user_id"]}) if sub.get("user_id") else None
        if user:
            st = user.get("settings") or {}
            topics = st.get("topics", [])
            # topics typed on the website get their meaning-vector here, once
            if self.beats and any(not t.get("vec") for t in topics):
                for t in topics:
                    if not t.get("vec"):
                        t["vec"] = self.beats.vector(t["text"])
                        t["model"] = self.beats.emb.provider if t["vec"] else None
                self.save_topics(user["_id"], topics)
            return {"user_id": user["_id"], "sensitivity": st.get("sensitivity", DEFAULT_SENSITIVITY),
                    "beats": topics, "outlets": st.get("outlets", []), "topic_cut": user.get("topic_cut")}
        return {"user_id": None, "sensitivity": sub.get("sensitivity", DEFAULT_SENSITIVITY),
                "beats": sub.get("beats", []), "outlets": sub.get("outlets", []), "topic_cut": sub.get("topic_cut")}

    def save_topics(self, user_id, topics):
        # match by text, so a topic removed on the website meanwhile isn't brought back
        user = self.main.users.find_one({"_id": user_id}, {"settings.topics": 1}) or {}
        by_text = {t["text"]: t for t in topics}
        fresh = [by_text.get(t["text"], t) for t in (user.get("settings") or {}).get("topics", [])]
        self.main.users.update_one({"_id": user_id}, {"$set": {"settings.topics": fresh}})

    def on_button(self, cb):
        chat = cb["message"]["chat"]["id"]
        kind, _, arg = cb.get("data", "").partition(":")
        got = time.time()
        if kind in ("useful", "notstory", "notbeat"):
            # stop the button's spinner at once, then thank them with a message, as a reply to that alert
            call("answerCallbackQuery", callback_query_id=cb["id"])
            ok = self.say(chat, THANKS[kind], reply_parameters={"message_id": cb["message"]["message_id"]})
            print(f"[alerts] {datetime.now(LONDON):%H:%M:%S} button '{kind}' answered in {time.time() - got:.1f}s"
                  + ("" if ok else " (Telegram refused the reply)"))
            self.feedback(chat, self.prefs(self.subs.find_one({"_id": chat}) or {}), kind, arg)
            return
        call("answerCallbackQuery", callback_query_id=cb["id"])   # old buttons (settings moved to the website)

    def find_trend(self, tid):
        if not ObjectId.is_valid(tid):
            print(f"[alerts] a button pointed at a story id that isn't valid: {tid!r}")
            return None, None
        for d in (self.main, get_db(config.MONGODB_DB + "_replay")):
            t = d.trends.find_one({"_id": ObjectId(tid)})
            if t:
                return d, t
        return None, None

    def feedback(self, chat, sub, kind, tid):
        d, t = self.find_trend(tid)
        if not t:
            return
        names = {"useful": "useful", "notstory": "not_story", "notbeat": "not_beat"}
        self.main.feedback.update_one({"trend_id": t["_id"], "chat": chat},
                                      {"$set": {"kind": names[kind], "at": datetime.now(timezone.utc), "title": t.get("title"),
                                                "features": (t.get("junk_check") or {}).get("features")}}, upsert=True)
        # a tap on an alert sent because of a topic teaches this journalist's own topic cut-off
        why = (t.get("_beat_for") or {}).get(str(chat))
        if kind in ("useful", "notbeat") and isinstance(why, dict) and why.get("score") is not None:
            col, key = (self.main.users, sub["user_id"]) if sub.get("user_id") else (self.subs, chat)
            # one lesson per story: a repeat tap replaces the earlier answer instead of counting again
            col.update_one({"_id": key}, {"$pull": {"topic_labels": {"trend_id": t["_id"]}}})
            col.update_one({"_id": key}, {"$push": {"topic_labels": {"$each": [
                {"score": why["score"], "y": int(kind == "useful"), "trend_id": t["_id"]}], "$slice": -200}}})
            labels = [(x["score"], x["y"]) for x in (col.find_one({"_id": key}, {"topic_labels": 1}) or {}).get("topic_labels", [])]
            cut = learn_cut(labels)
            col.update_one({"_id": key}, {"$set": {"topic_cut": cut}})
            print(f"[alerts] topic cut-off for this journalist now {cut:.2f} (from {len(labels)} taps)")
        print(f"[alerts] feedback: {names[kind]} on '{t.get('title')}'")

    # ---------- sending ----------
    def message(self, t, cov, sub, beat_text):
        since = t["created_at"].astimezone(LONDON).strftime("%H:%M")
        cat = (t.get("category") or "").upper()
        own = [o["name"] for o in sub.get("outlets", [])]
        lines = [("▶️ <b>REPLAY</b> (a recorded day, not live news)\n\n" if self.replay else "") + f"🔴 <b>RISING NOW</b>{' · ' + cat if cat else ''}" + (f" · your beat: {escape(beat_text)}" if beat_text else ""),
                 "", f"<b>{escape(t['title'])}</b>", escape(t.get("one_line") or ""), "",
                 f"Spotted by Peak at {since}. {escape(newsrooms.summary_line(cov, own))}"]
        if t.get("campaign"):
            lines.append("⚠️ Possible bots or a coordinated campaign: many similar posts. Check sources.")
        return "\n".join(lines)

    def buttons(self, t, has_beats):
        tid = str(t["_id"])
        url = f"{config.SITE_URL}/t/{tid}" + ("?replay=1" if self.replay else "")
        row = [{"text": "👍 Useful", "callback_data": f"useful:{tid}"}, {"text": "🚫 Not a story", "callback_data": f"notstory:{tid}"}]
        if has_beats:
            row.append({"text": "Not my beat", "callback_data": f"notbeat:{tid}"})
        return {"inline_keyboard": [[{"text": "Open briefing →", "url": url}], row]}

    def announce(self):
        while True:
            try:
                status = self.db.status.find_one({"_id": "worker"}) or {}
                now = status.get("minute")
                q = {"hidden": False, "title": {"$nin": [None, ""]}, "alerted_at": {"$exists": False},
                     "status": {"$nin": ["resolved", "expired"]}}
                if now:   # only fresh stories: never a burst of old ones when Peak restarts
                    q["created_at"] = {"$gte": now - timedelta(minutes=30)}
                if not self.send_lease.hold():
                    time.sleep(10)
                    continue
                if not self.replay:
                    self.send_outbox()
                while True:
                    # claim and mark "alerted" in one step: even two copies of Peak can't both send a story
                    t = self.db.trends.find_one_and_update(q, {"$set": {"alerted_at": datetime.now(timezone.utc)}},
                                                           sort=[("created_at", 1)])
                    if not t:
                        break
                    self.send(t)
            except Exception as e:
                print(f"[alerts] {e!r}")
            time.sleep(5)

    def send_outbox(self):
        """Messages the website asked the bot to send (password-reset links), each sent once."""
        while True:
            m = self.main.outbox.find_one_and_delete({}, sort=[("created", 1)])
            if not m:
                return
            ok = self.say(m["chat"], escape(m["text"]))
            print(f"[alerts] sent a website message (password reset){'' if ok else ': Telegram refused it'}")

    def send(self, t):
        cov = newsrooms.coverage(self.db, t)
        level = t.get("level", DEFAULT_SENSITIVITY)
        vec = None
        sent, skipped = 0, []
        beat_for = {}
        # replays play back an old day: only demo accounts get them, so a journalist never gets an old story as news
        for sub in self.subs.find({"demo": True} if self.replay else {}):
            s = {**self.prefs(sub), "_id": sub["_id"]}
            if level > s["sensitivity"]:
                skipped.append("sensitivity")
                continue
            beat_text = None
            beats = s["beats"]
            if beats:
                if self.beats and vec is None:
                    vec = self.beats.story_vector(self.db, t)
                i, score = self.beats.match(beats, t, db=self.db, cut=s["topic_cut"], story_vec=vec) if self.beats else (None, None)
                if i is None:
                    skipped.append("not their beat")
                    continue
                beat_text = beats[i]["text"]
                beat_for[str(s["_id"])] = {"i": i, "text": beat_text, "score": score}
            if self.say(s["_id"], self.message(t, cov, s, beat_text), reply_markup=self.buttons(t, bool(beats))):
                sent += 1
        if beat_for:
            self.db.trends.update_one({"_id": t["_id"]}, {"$set": {"_beat_for": beat_for}})
        why = f" (skipped: {', '.join(f'{skipped.count(k)} {k}' for k in set(skipped))})" if skipped else ""
        print(f"[alerts] sent '{t['title']}' to {sent} follower(s){why}")


def start(db, replay):
    if not config.TELEGRAM_BOT_TOKEN:
        print("[alerts] no TELEGRAM_BOT_TOKEN in .env: phone alerts are off")
        return
    me = call("getMe")
    if not me:
        print("[alerts] the Telegram token didn't work: phone alerts are off")
        return
    bot = Bot(db, replay)
    print(f"[alerts] on: t.me/{me['username']} ({bot.subs.count_documents({})} follower(s))")
    if not replay:   # only one program may read the bot's messages; replays just send
        threading.Thread(target=bot.listen, daemon=True).start()
    threading.Thread(target=bot.announce, daemon=True).start()
    return bot


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] in ("demo", "undemo"):
        # python alerts.py demo <chat id>: this follower also gets replay alerts (for showing Peak on stage)
        r = get_db().telegram_subscribers.update_one({"_id": int(sys.argv[2])}, {"$set": {"demo": sys.argv[1] == "demo"}})
        raise SystemExit(f"{'marked' if r.modified_count else 'no change for'} {sys.argv[2]}")
    # quick check: python alerts.py  -> prints the bot's link and sends a test message to every follower
    me = call("getMe")
    if not me:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing or wrong in .env")
    subs = get_db().telegram_subscribers
    print(f"Bot: https://t.me/{me['username']}  followers: {subs.count_documents({})}")
    for s in subs.find({}, {"_id": 1}):
        call("sendMessage", chat_id=s["_id"], text="✅ Test from Peak: alerts are working.")
