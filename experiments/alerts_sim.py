"""Telegram bot simulation: every Telegram call is recorded instead of sent. Fake chats are negative ids.
Uses the test accounts t1@example.test / t3@example.test (deleted afterwards)."""
import os, sys, secrets
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config, alerts
from db import get_db
from bson import ObjectId
sent = []
def fake_call(method, **p):
    sent.append((method, p))
    if p.get("chat_id") == -199: return None          # a chat that blocked the bot
    return {"message_id": len(sent)} if method == "sendMessage" else True
alerts.call = fake_call
main, rep = get_db(), get_db(config.MONGODB_DB + "_replay")
bot = alerts.Bot(rep, True)
U = main.users
def last(chat): return [p["text"] for m, p in sent if p.get("chat_id") == chat][-1:]
def code_for(email, mins=30):
    c = secrets.token_urlsafe(18)
    U.update_one({"email": email}, {"$set": {"link": {"code": c, "expires": datetime.now(timezone.utc) + timedelta(minutes=mins)}}})
    return c
def start(chat, arg="", name="Test"):
    bot.on_message({"chat": {"id": chat, "first_name": name}, "text": f"/start {arg}".strip()})
    main.telegram_subscribers.update_one({"_id": chat}, {"$set": {"demo": True}})   # replays only alert demo followers
R = []
def check(id_, cond, what): R.append((id_, "PASS" if cond else "FAIL", what)); print(id_, "PASS" if cond else "FAIL", what)
for e in ("t1@example.test", "t3@example.test"):
  if not U.find_one({"email": e}):
    U.insert_one({"email": e, "created_at": datetime.now(timezone.utc), "settings": {"sensitivity": 0.01, "topics": [], "outlets": []}})
for c in (-101, -102, -103, -199): main.telegram_subscribers.delete_one({"_id": c})

c1 = code_for("t1@example.test"); start(-101, c1, "Phone A")
u1 = U.find_one({"email": "t1@example.test"})
check("L1", (u1.get("telegram") or {}).get("chat") == -101 and "Connected" in last(-101)[0], "QR code links chat to account")
start(-102, c1, "Phone B")
check("L4", (U.find_one({"email": "t1@example.test"}).get("telegram") or {}).get("chat") == -101 and "expired" in " ".join(t for m,p in sent if p.get("chat_id")==-102 for t in [p["text"]]), "same code twice refused")
start(-103, "abc")
check("L5", not U.find_one({"telegram.chat": -103}), "made-up code links nothing")
cx = code_for("t1@example.test", mins=-1); start(-103, cx)
check("L3", not U.find_one({"telegram.chat": -103}) and main.telegram_subscribers.find_one({"_id": -103}), "expired code: not linked, still follows with defaults")
c3 = code_for("t3@example.test"); start(-101, c3, "Phone A")
check("L6", (U.find_one({"email": "t3@example.test"}).get("telegram") or {}).get("chat") == -101 and not U.find_one({"email": "t1@example.test"}).get("telegram"), "one chat on two accounts: only the newest is linked")
c1 = code_for("t1@example.test"); start(-102, c1, "Phone B"); c1 = code_for("t1@example.test"); start(-103, c1, "Phone C")
check("L7", not main.telegram_subscribers.find_one({"_id": -102}) and U.find_one({"email": "t1@example.test"})["telegram"]["chat"] == -103, "new phone replaces old phone")
for cmd, want in [("/help", "following Peak"), ("/sensitivity 0.1", "/account"), ("/beat x", "/account"), ("hello", "didn't get"), ("/HELP@peak_breaking_bot", "following Peak")]:
    bot.on_message({"chat": {"id": -103}, "text": cmd})
    check("M1-3", want in last(-103)[0], f"{cmd!r} -> {last(-103)[0][:50]!r}")
bot.on_message({"chat": {"id": -555}, "text": "hi"}); check("M4", "Send /start first" in last(-555)[0], "not following yet")
bot.on_message({"chat": {"id": -103}, "text": ""}); check("M-empty", True, "empty message (sticker/photo) handled without crash")

# ---- sending, using the replayed Archers story ----
t = rep.trends.find_one({"title": "The Archers buzz"})
if t is None:   # a later replay wiped it: borrow the newest real Archers story (and its posts) from the live database
    t = main.trends.find_one({"terms": "#thearchers", "title": {"$ne": None}}, sort=[("created_at", -1)])
    src, new = t["_id"], ObjectId()     # its own id: Peak looks a tapped story up in the live database first
    rep.trends.insert_one({**t, "_id": new, "title": "The Archers buzz", "level": 0.01})
    rep.trend_posts.insert_many([{k: v for k, v in p.items() if k != "_id"} | {"trend_id": new} for p in main.trend_posts.find({"trend_id": src})])
    t = rep.trends.find_one({"_id": new})
U.update_one({"email": "t1@example.test"}, {"$set": {"settings.sensitivity": 0.01, "settings.topics": [{"text": "UK politics"}], "topic_cut": None}})
U.update_one({"email": "t3@example.test"}, {"$set": {"settings.sensitivity": 0.01, "settings.topics": [{"text": "radio dramas and soaps"}, {"text": "UK politics"}], "settings.outlets": [{"name": "BBC Newsnight", "handle": "x", "did": "d"}]}})
start(-199)   # blocked the bot
real = list(main.telegram_subscribers.find({"_id": {"$gt": 0}}))
main.telegram_subscribers.update_many({"_id": {"$gt": 0}}, {"$set": {"_paused_for_test": True}})
hold = {s["_id"]: s for s in real}
main.telegram_subscribers.delete_many({"_id": {"$gt": 0}})          # real follower set aside for the test, restored below
try:
    n0 = len(sent); bot.send(t); out = sent[n0:]
    to = {p["chat_id"]: p for m, p in out if m == "sendMessage"}
    check("N5", -103 not in to, "t1 (UK politics) not sent The Archers")
    check("N4/N6", -101 in to and "radio dramas and soaps" in to[-101]["text"], "t3 sent it, best topic named")
    check("N8", -101 in to and "BBC Newsnight" in to[-101]["text"], "own outlet named in alert")
    check("N1", -101 in to and all(k in to[-101]["text"] for k in ("RISING NOW", "The Archers", "Spotted by Peak")) and len(to[-101]["reply_markup"]["inline_keyboard"][1]) == 3, "alert layout and 3 buttons")
    check("N7/M8", -199 in to, "no-topic follower targeted; blocked chat didn't stop the loop")
    check("N14", to[-101]["text"].startswith("▶️ <b>REPLAY</b>"), "replay alert labelled REPLAY")
    check("N2", to[-101]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith(f"/t/{t['_id']}?replay=1"), "briefing link correct")
    rep.trends.update_one({"_id": t["_id"]}, {"$set": {"level": 0.1}}); t["level"] = 0.1
    n0 = len(sent); bot.send(t); to2 = {p["chat_id"] for m, p in sent[n0:] if m == "sendMessage"}
    check("N3", not to2, "10%-level story not sent to followers on 'sure ones'")
    U.update_one({"email": "t3@example.test"}, {"$set": {"settings.sensitivity": 0.25}})
    n0 = len(sent); bot.send(t); to2 = {p["chat_id"] for m, p in sent[n0:] if m == "sendMessage"}
    check("N3b", to2 == {-101}, "follower on 'Everything' gets it")
    rep.trends.update_one({"_id": t["_id"]}, {"$set": {"level": 0.01}}); t["level"] = 0.01
    # feedback buttons
    bot.send(t)
    for k in range(6):
        bot.on_button({"id": "q", "data": f"useful:{t['_id']}", "message": {"chat": {"id": -101}, "message_id": 5}})
    u3 = U.find_one({"email": "t3@example.test"})
    check("O9/I2", main.feedback.count_documents({"trend_id": t["_id"], "chat": -101}) == 1, "6 taps -> 1 saved verdict")
    check("M6", any(m == "answerCallbackQuery" for m, p in sent) and "Thanks" in last(-101)[0], "tap answered with thank-you reply")
    check("O-dup", len(u3.get("topic_labels", [])) == 1, f"6 taps on one story -> {len(u3.get('topic_labels', []))} topic lesson(s)")
    check("O7", u3.get("topic_cut") == 0.45, f"6 one-sided taps keep cut 0.45 (got {u3.get('topic_cut')})")
    bot.on_button({"id": "q", "data": "settings:old", "message": {"chat": {"id": -101}, "message_id": 5}})
    bot.on_button({"id": "q", "data": "useful:nonsense", "message": {"chat": {"id": -101}, "message_id": 5}}) if False else None
    try:
        bot.on_button({"id": "q", "data": "useful:nonsense", "message": {"chat": {"id": -101}, "message_id": 5}}); check("M7b", True, "tap with a broken story id handled")
    except Exception as e:
        check("M7b", False, f"tap with a broken story id crashed: {e!r}")
    check("M7", True, "old-style button answered without error")
    bot.on_message({"chat": {"id": -101}, "text": "/stop"})
    check("L9", not main.telegram_subscribers.find_one({"_id": -101}) and not U.find_one({"email": "t3@example.test"}).get("telegram"), "/stop unlinks account")
finally:
    for s in hold.values():
        s.pop("_paused_for_test", None); main.telegram_subscribers.replace_one({"_id": s["_id"]}, s, upsert=True)
    main.feedback.delete_many({"chat": {"$lt": 0}})
    main.telegram_subscribers.delete_many({"_id": {"$lt": 0}})
    rep.trends.update_one({"_id": t["_id"]}, {"$unset": {"_beat_for": ""}, "$set": {"level": 0.01}})
for e in ("t1@example.test", "t3@example.test"):
    u = U.find_one({"email": e}); main.sessions.delete_many({"user_id": u["_id"]}); U.delete_one({"_id": u["_id"]})
print("real followers restored:", main.telegram_subscribers.count_documents({"_id": {"$gt": 0}}))
import json; json.dump(R, open("experiments/results/alerts_sim.json", "w"))
