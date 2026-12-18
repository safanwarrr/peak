"""Telegram alerts: anyone who sends /start to the bot gets a push the moment a story starts rising, with a
button that opens its briefing. Each journalist can tune what they get:

  /sensitivity   only the sure ones (1% level, the default) / more (10%) / everything (25%)
  /beat <topic>  only stories about their topics (beats.py), learning from their feedback
  /outlet <handle>  add an outlet (e.g. their local paper) to "who's covered it yet"
  buttons on every alert: Useful / Not a story / Not my beat. "Not a story" and "Useful" train the junk
  filter (junk.py); "Useful" and "Not my beat" train that journalist's beat (Rocchio).

Two background threads, started by worker.py when TELEGRAM_BOT_TOKEN is set:
  - listen(): reads messages and button presses (live Peak only: one program may read the bot);
  - announce(): every few seconds, sends each new story to the journalists it suits.
Subscribers and feedback live in the main database, so people who joined also get alerts during replays."""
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
from db import get_db

API = "https://api.telegram.org/bot{token}/{method}"
LONDON = ZoneInfo("Europe/London")
SENSITIVITY = {0.01: "Only the sure ones", 0.10: "More", 0.25: "Everything"}
DEFAULT_SENSITIVITY = 0.01   # tested: at this level the stories kept were mostly real
WELCOME = ("You're following Peak. 🔴\n\nWhen a story starts rising on Bluesky, you'll get a message here "
           "with what it is and a link to its briefing.\n\n"
           "Make it yours:\n"
           "/sensitivity: more alerts, or only the sure ones\n"
           "/beat UK politics: only stories on your topics (add as many as you like; /beats to see them)\n"
           "/outlet yourpaper.co.uk: watch your own outlets in \"who's covered it yet\" (/outlets to see them)\n\n"
           "Every alert has buttons: tell Peak what's useful and what isn't, and it learns.\n/stop to stop.")
THANKS = {"useful": "👍 Thanks! Peak will send you more stories like this.",
          "notstory": "🚫 Thanks! Peak will learn to skip stories like this.",
          "notbeat": "Thanks! Peak will adjust your topic."}
COMMANDS = [("sensitivity", "More alerts, or only the sure ones"), ("beat", "Follow a topic, e.g. /beat UK politics"),
            ("beats", "Your topics"), ("outlet", "Watch an outlet, e.g. /outlet bbcnewsnight.bsky.social"),
            ("outlets", "Your outlets"), ("help", "What Peak can do"), ("stop", "Stop alerts")]


def call(method, **params):
    """One Telegram Bot API request; returns its result, or None on failure (alerts must never stop Peak)."""
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, method=method)
    data = json.dumps(params).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    timeout = params.get("timeout", 0) + 5
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
            if not out.get("ok"):
                print(f"[alerts] {method} refused by Telegram: {out.get('description')}")
            return out.get("result") if out.get("ok") else None
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("description")
        except Exception:
            why = e.code
        print(f"[alerts] {method} refused by Telegram: {why}")
        return None
    except Exception as e:
        print(f"[alerts] {method} failed: {type(e).__name__}")
        return None


def escape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Bot:
    def __init__(self, db, replay):
        self.db, self.replay = db, replay
        self.main = get_db()
        self.subs = self.main.telegram_subscribers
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
        if cmd == "/start":
            self.subs.update_one({"_id": chat}, {"$set": {"joined_at": datetime.now(timezone.utc),
                                                          "name": msg["chat"].get("first_name")},
                                                 "$setOnInsert": {"sensitivity": DEFAULT_SENSITIVITY}}, upsert=True)
            self.say(chat, WELCOME)
            print(f"[alerts] new follower ({self.subs.count_documents({})} in total)")
            return
        if cmd == "/stop":
            self.subs.delete_one({"_id": chat})
            self.say(chat, "Stopped. Send /start to follow Peak again.")
            return
        sub = self.subs.find_one({"_id": chat})
        if not sub:
            self.say(chat, "Send /start first.")
            return
        if cmd == "/help":
            self.say(chat, WELCOME)
        elif cmd == "/sensitivity":
            now = sub.get("sensitivity", DEFAULT_SENSITIVITY)
            self.say(chat, "How many alerts do you want?\n\n<b>Only the sure ones</b> (default): the most surprising stories only.\n"
                           "<b>More</b>: smaller stories too, with more false alarms.\n<b>Everything</b>: you miss the least, but expect noise.",
                     reply_markup={"inline_keyboard": [[{"text": ("✓ " if q == now else "") + name, "callback_data": f"sens:{q}"}]
                                                       for q, name in SENSITIVITY.items()]})
        elif cmd == "/beat":
            topic = arg.strip()[:60]
            if not topic:
                self.say(chat, "Tell me the topic, e.g. <code>/beat UK politics</code>")
                return
            vec = self.beats.vector(topic) if self.beats else None
            beat = {"text": topic, "vec": vec, "model": self.beats.emb.provider if (self.beats and vec) else None}
            self.subs.update_one({"_id": chat}, {"$push": {"beats": beat}})
            self.say(chat, f"Following <b>{escape(topic)}</b>. You'll now only get stories on your topics. /beats to see them.")
        elif cmd == "/beats":
            beats = sub.get("beats", [])
            if not beats:
                self.say(chat, "No topics yet, so you get every story. Add one: <code>/beat UK politics</code>")
            else:
                self.say(chat, "Your topics (tap to remove):", reply_markup={"inline_keyboard": [
                    [{"text": f"✕ {b['text']}" + (f" (learned from {b['nudges']} taps)" if b.get("nudges") else ""),
                      "callback_data": f"beatdel:{i}"}] for i, b in enumerate(beats)]})
        elif cmd == "/outlet":
            found = newsrooms.resolve(arg) if arg.strip() else None
            if not found:
                self.say(chat, "I couldn't find that Bluesky account. Use its handle, e.g. <code>/outlet bbcnewsnight.bsky.social</code>")
                return
            did, name = found
            self.subs.update_one({"_id": chat, "outlets.did": {"$ne": did}},
                                 {"$push": {"outlets": {"did": did, "name": name, "handle": arg.strip().lstrip("@")}}})
            self.say(chat, f"Watching <b>{escape(name)}</b> too. Alerts will say if it has posted the story yet "
                           "(from its next post onwards).")
        elif cmd == "/outlets":
            mine = sub.get("outlets", [])
            text = f"Peak watches {len(newsrooms.OUTLETS)} outlets for everyone (Reuters, AP, the Guardian, Sky News…)."
            if mine:
                self.say(chat, text + "\n\nYours (tap to remove):", reply_markup={"inline_keyboard": [
                    [{"text": f"✕ {o['name']}", "callback_data": f"outdel:{i}"}] for i, o in enumerate(mine)]})
            else:
                self.say(chat, text + "\n\nAdd your own: <code>/outlet yourpaper.bsky.social</code>")
        else:
            self.say(chat, "I didn't get that. /help shows what I can do.")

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
            self.feedback(chat, self.subs.find_one({"_id": chat}) or {}, kind, arg)
            return
        sub = self.subs.find_one({"_id": chat}) or {}
        reply = "Done"
        if kind == "sens":
            q = float(arg)
            self.subs.update_one({"_id": chat}, {"$set": {"sensitivity": q}})
            reply = f"Sensitivity: {SENSITIVITY.get(q, q)}"
            call("editMessageText", chat_id=chat, message_id=cb["message"]["message_id"], text=f"✓ Sensitivity set: {SENSITIVITY.get(q, q)}")
        elif kind in ("beatdel", "outdel"):
            field = "beats" if kind == "beatdel" else "outlets"
            items = sub.get(field, [])
            i = int(arg)
            if 0 <= i < len(items):
                gone = items.pop(i)
                self.subs.update_one({"_id": chat}, {"$set": {field: items}})
                reply = f"Removed {gone.get('text') or gone.get('name')}"
                call("editMessageText", chat_id=chat, message_id=cb["message"]["message_id"], text=f"✓ {reply}")
        call("answerCallbackQuery", callback_query_id=cb["id"], text=reply)

    def find_trend(self, tid):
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
        beats = sub.get("beats", [])
        if beats and kind in ("useful", "notbeat") and self.beats:
            vec = self.beats.story_vector(d, t)
            i = self.beats.match(beats, t, vec) if kind == "useful" else (t.get("_beat_for", {}).get(str(chat)))
            if i is None and kind == "notbeat":
                i = 0 if len(beats) == 1 else None
            if i is not None and i < len(beats):
                beats[i] = self.beats.feedback(beats[i], vec, kind == "useful")
                self.subs.update_one({"_id": chat}, {"$set": {"beats": beats}})
        print(f"[alerts] feedback: {names[kind]} on '{t.get('title')}'")

    # ---------- sending ----------
    def message(self, t, cov, sub, beat_text):
        since = t["created_at"].astimezone(LONDON).strftime("%H:%M")
        cat = (t.get("category") or "").upper()
        own = [o["name"] for o in sub.get("outlets", [])]
        lines = [f"🔴 <b>RISING NOW</b>{' · ' + cat if cat else ''}" + (f" · your beat: {escape(beat_text)}" if beat_text else ""),
                 "", f"<b>{escape(t['title'])}</b>", escape(t.get("one_line") or ""), "",
                 f"Spotted by Peak at {since}. {escape(newsrooms.summary_line(cov, own))}"]
        if t.get("campaign"):
            lines.append("⚠️ Possible coordinated campaign: many near-identical posts. Check sources.")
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
                for t in self.db.trends.find(q).sort("created_at", 1):
                    # mark first, so a crash never sends the same story twice
                    self.db.trends.update_one({"_id": t["_id"]}, {"$set": {"alerted_at": datetime.now(timezone.utc)}})
                    self.send(t)
            except Exception as e:
                print(f"[alerts] {e!r}")
            time.sleep(5)

    def send(self, t):
        cov = newsrooms.coverage(self.db, t)
        level = t.get("level", DEFAULT_SENSITIVITY)
        vec = recent = None
        sent, skipped = 0, []
        beat_for = {}
        for s in self.subs.find({}):
            if level > s.get("sensitivity", DEFAULT_SENSITIVITY):
                skipped.append("sensitivity")
                continue
            beat_text = None
            beats = s.get("beats", [])
            if beats:
                if self.beats and vec is None:
                    vec = self.beats.story_vector(self.db, t)
                    recent = [v for v in (self.beats.story_vector(self.db, o) for o in self.db.trends.find(
                        {"_id": {"$ne": t["_id"]}, "hidden": False}).sort("created_at", -1).limit(40)) if v is not None]
                i = self.beats.match(beats, t, vec, recent or ()) if self.beats else None
                if i is None:
                    skipped.append("not their beat")
                    continue
                beat_text, beat_for[str(s["_id"])] = beats[i]["text"], i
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
    # quick check: python alerts.py  -> prints the bot's link and sends a test message to every follower
    me = call("getMe")
    if not me:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing or wrong in .env")
    subs = get_db().telegram_subscribers
    print(f"Bot: https://t.me/{me['username']}  followers: {subs.count_documents({})}")
    for s in subs.find({}, {"_id": 1}):
        call("sendMessage", chat_id=s["_id"], text="✅ Test from Peak: alerts are working.")
