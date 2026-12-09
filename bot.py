"""Gamers Escrow fee calculator bot & Math calculator. Command: /f80, and direct math like 40+30."""
import hashlib
import hmac
import json
import logging
import os
import queue
import re
import threading
import time
import ast
import operator
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("fees")

# ===================== EDIT HERE =====================
TEAM_LINK = "https://t.me/GAMER_ESCROW_TEAM"
# (highest amount in this tier, fee). ("flat", Rs) or ("pct", percent) or None = not set yet.
TIERS = [
    (100,   ("flat", "3")),
    (500,   ("flat", "7")),
    (1000,  ("flat", "15")),
    (2000,  ("pct", "1")),         # Rs 1001 to 2000
    (3000,  ("pct", "1.3")),
    (None,  ("pct", "1")),         # everything above Rs 3000
]
DEFAULT_SETS = ("http_coldyultra_by_fStikBot,Patriot_Pack,vector_icons_by_fStikBot,"
                "Stiklarm_by_fStikBot,Iam_Hacker7_by_fStikBot")
# =====================================================

EMOJI_SETS = [s.strip() for s in os.environ.get("EMOJI_SETS", DEFAULT_SETS).split(",") if s.strip()]
EMOJI, POOL = {}, []
EMOJI_RE = re.compile("(?:[0-9#*]️?⃣|[\U0001F300-\U0001FAFF☀-➿⭐⭕⌚-⏿⬅-⬇]️?)")
BASE = ""
SESSION = requests.Session()
BOT_USERNAME = ""


def api(method, **params):
    params = {k: v for k, v in params.items() if v is not None}
    try:
        data = SESSION.post(BASE + method, json=params, timeout=20).json()
    except (requests.RequestException, ValueError) as e:
        log.warning("%s: network error (%s)", method, type(e).__name__)
        return None
    if data.get("ok"):
        return data["result"]
    log.warning("%s failed: %s", method, data.get("description"))
    return None


def load_emoji():
    for name in EMOJI_SETS:
        pack, n = api("getStickerSet", name=name), 0
        for st in (pack or {}).get("stickers", []):
            if st.get("custom_emoji_id"):
                n += 1
                POOL.append(st["custom_emoji_id"])
                if st.get("emoji"):
                    EMOJI.setdefault(st["emoji"].replace("️", ""), st["custom_emoji_id"])
        log.info("emoji set %s: %d custom emoji%s", name, n, "" if n else " (not a custom emoji set?)")


def resolve(char):
    key = char.replace("️", "")
    if key in EMOJI:
        return EMOJI[key]
    if not POOL or key[-1:] == "⃣":
        return None
    return POOL[sum(map(ord, key)) % len(POOL)]


def fancy(text):
    def swap(m):
        cid = resolve(m.group(0))
        return f'<tg-emoji emoji-id="{cid}">{m.group(0)}</tg-emoji>' if cid else m.group(0)
    return EMOJI_RE.sub(swap, text) if POOL else text


def fancy_rows(rows):
    out = []
    for row in rows:
        new = []
        for b in row:
            b = dict(b)
            m = EMOJI_RE.match(b["text"])
            cid = resolve(m.group(0)) if m else None
            if cid:
                b["icon_custom_emoji_id"] = cid
                b["text"] = b["text"][m.end():].strip() or "⠀"
            new.append(b)
        out.append(new)
    return out


def send(chat_id, text, rows=None, thread=None, reply_to=None):
    base = dict(chat_id=chat_id, parse_mode="HTML", message_thread_id=thread,
                reply_parameters={"message_id": reply_to, "allow_sending_without_reply": True} if reply_to else None,
                link_preview_options={"is_disabled": True})
    if POOL and api("sendMessage", text=fancy(text), reply_markup={"inline_keyboard": fancy_rows(rows)} if rows else None, **base):
        return
    api("sendMessage", text=text, reply_markup={"inline_keyboard": rows} if rows else None, **base)


# ---------- fee logic ----------

def fee_for(amount):
    """Return the fee as a Decimal, or None if that range has no fee set."""
    for limit, rule in TIERS:
        if limit is None or amount <= limit:
            if rule is None:
                return None
            kind, value = rule
            fee = Decimal(value) if kind == "flat" else amount * Decimal(value) / 100
            return fee.quantize(Decimal("0.01"))
    return None


def money(d):
    s = f"{d:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


CMD = re.compile(r"^/f(?:@(\w+))?\s*(?:rs\.?|inr|₹)?\s*([\d,]*\.?\d+)\s*(?:rs\.?|inr|₹)?\s*(?:@(\w+))?\s*$", re.I)
BARE = re.compile(r"^/f(?:@(\w+))?\s*$", re.I)

START = ("👋 <b>Hi, I am Gamers Escrow Fees & Math Calculator Bot!</b>\n\n"
         "💎 I tell you the escrow fee for any deal amount, or calculate math instantly.\n\n"
         "✍️ <b>How to use:</b>\n"
         "• Escrow Fee: <code>/f80</code> or <code>/f 2500</code>\n"
         "• Math Calculation: <code>40+30</code>, <code>500*2</code>, etc.\n\n"
         "🛡 Trusted escrow by @GAMER_ESCROW_TEAM")
START_ROWS = [[{"text": "🛡 Gamers Escrow Team", "url": TEAM_LINK, "style": "primary"}]]


# ---------- math calculation logic ----------
op_map = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    elif isinstance(node, ast.Num):
        return node.n
    elif isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type in op_map:
            left = safe_eval(node.left)
            right = safe_eval(node.right)
            return op_map[op_type](left, right)
    elif isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type in op_map:
            operand = safe_eval(node.operand)
            return op_map[op_type](operand)
    raise ValueError("Unsupported operation")


def evaluate_math(expr):
    expr = expr.strip()
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s]+", expr):
        return None
    if not re.search(r"[\+\-\*\/]", expr):
        return None
    try:
        tree = ast.parse(expr, mode='eval')
        result = safe_eval(tree.body)
        if isinstance(result, float):
            if result.is_integer():
                result = int(result)
            else:
                result = round(result, 4)
        return result
    except Exception:
        return None


def on_message(m):
    text = (m.get("text") or "").strip()
    if not text or m.get("from", {}).get("is_bot"):
        return
    chat, thread = m["chat"]["id"], m.get("message_thread_id") if m.get("is_topic_message") else None
    mid = m["message_id"]

    # Check if command
    if text.startswith("/"):
        head = text.split()[0][1:]
        name, _, mention = head.partition("@")
        if mention and mention.lower() != BOT_USERNAME.lower():
            return
        if name.lower() in ("start", "help"):
            return send(chat, START, START_ROWS, thread)
        found = CMD.fullmatch(text)
        if found:
            for who in (found.group(1), found.group(3)):
                if who and who.lower() != BOT_USERNAME.lower():
                    return
            try:
                amount = Decimal(found.group(2).replace(",", ""))
            except InvalidOperation:
                return
            if amount <= 0 or amount > Decimal("1000000000000"):
                return send(chat, "❗ Send a valid amount, like <code>/f80</code>", thread=thread, reply_to=mid)
            fee = fee_for(amount)
            shown = money(amount)
            if fee is None:
                return send(chat, f"⚠️ ₹{shown} = fee not set for this amount yet. Ask the admin.", thread=thread, reply_to=mid)
            return send(chat, f"💰 ₹{shown} = ₹{money(fee)} 💸", thread=thread, reply_to=mid)
        if BARE.fullmatch(text) or re.match(r"(?i)^/f\b", text) or re.match(r"(?i)^/f\d", text):
            send(chat, "❗ Send the amount like this: <code>/f80</code>", thread=thread, reply_to=mid)
        return

    # Check if direct math calculation (e.g. 40+30, 50*2)
    ans = evaluate_math(text)
    if ans is not None:
        send(chat, f"🔢 <code>{text}</code> = <b>{ans}</b>", thread=thread, reply_to=mid)


# ---------- server ----------
UPDATES = queue.Queue(maxsize=1000)


def worker():
    while True:
        u = UPDATES.get()
        try:
            if u.get("message"):
                on_message(u["message"])
        except Exception:
            log.exception("update failed")


def make_handler(secret):
    class H(BaseHTTPRequestHandler):
        timeout = 15

        def reply(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            self.reply(200, b"Fee bot is running")
        do_HEAD = do_GET

        def do_POST(self):
            given = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if self.path != "/webhook" or not hmac.compare_digest(given.encode(), secret.encode()):
                return self.reply(403)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 1_000_000:
                    return self.reply(400)
                UPDATES.put_nowait(json.loads(self.rfile.read(n)))
            except ValueError:
                return self.reply(400)
            except queue.Full:
                return self.reply(503)
            self.reply(200)

        def log_message(self, *a):
            pass
    return H


def main():
    global BASE, BOT_USERNAME
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set the BOT_TOKEN environment variable.")
    BASE = f"https://api.telegram.org/bot{token}/"
    me = api("getMe")
    if not me:
        raise SystemExit("getMe failed: check BOT_TOKEN.")
    BOT_USERNAME = me["username"]
    load_emoji()
    api("setMyCommands", commands=[{"command": "f", "description": "Fee for an amount, e.g. /f80"},
                                   {"command": "start", "description": "About this bot"}])
    allowed = ["message"]
    threading.Thread(target=worker, daemon=True).start()
    url = (os.environ.get("WEBHOOK_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if url:
        secret = hashlib.sha256(("hook:" + token).encode()).hexdigest()
        server = ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), make_handler(secret))
        if not api("setWebhook", url=url + "/webhook", secret_token=secret, allowed_updates=allowed):
            raise SystemExit("setWebhook failed.")
        log.info("@%s running with webhook", BOT_USERNAME)
        server.serve_forever()
    else:
        api("deleteWebhook")
        log.info("@%s running with polling", BOT_USERNAME)
        offset = None
        while True:
            try:
                data = SESSION.post(BASE + "getUpdates", json={"timeout": 30, "offset": offset, "allowed_updates": allowed}, timeout=40).json()
                ups = data.get("result") if data.get("ok") else None
            except (requests.RequestException, ValueError):
                ups = None
            if ups is None:
                time.sleep(3)
                continue
            for u in ups:
                offset = u["update_id"] + 1
                UPDATES.put(u)


if __name__ == "__main__":
    main()
