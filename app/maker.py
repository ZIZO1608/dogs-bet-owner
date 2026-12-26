"""The main bot: Telegram creates new bots through it, so the owner never copies a token.

Telegram calls these "managed bots". The panel opens a request with a secret code, the owner opens
t.me/<main bot>?start=<code>, presses one button and confirms. Telegram then lets the main bot read the new bot's token.
Only the Telegram account that opened the owner's link can complete a request; anything else is ignored.

Talks to the Bot API directly, because the aiogram version used by the players' bots doesn't know these methods.
"""

import asyncio
import json
import logging
import re
import secrets
import time

import aiohttp

from app import runner

log = logging.getLogger("dogs.maker")
PENDING = runner.DATA / "pending_bots.json"
OPEN_FOR = 3600  # seconds a request waits for the owner
KEEP_FOR = 7 * 86400  # a bot that Telegram already created is not forgotten sooner than this
BUTTON = "إنشاء البوت"
API = "https://api.telegram.org"

state = {"status": "off", "username": ""}  # off / starting / running / token / conflict / network
_requests: dict[str, dict] = {}
_passwords: dict[str, str] = {}  # cashier passwords wait here, in memory only, until the owner sees them once
_task: asyncio.Task | None = None


class ApiError(Exception):
    """code 0 means no answer. Never carries the address, because the token is part of it."""

    def __init__(self, code: int, text: str = ""):
        super().__init__(f"{code} {text}".strip())
        self.code = code


async def call(token: str, method: str, wait: int = 0, **params):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=wait + 20), trust_env=True) as session:
            async with session.post(f"{API}/bot{token}/{method}", json=params) as answer:
                data = json.loads(await answer.text())
        if not data.get("ok"):
            raise ApiError(int(data.get("error_code") or 1), str(data.get("description") or "")[:200])
        return data.get("result")
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, AttributeError):
        raise ApiError(0, "no answer from Telegram") from None


async def check(token: str) -> str:
    """The main bot's username. Raises ApiError; code 1000 = this bot isn't allowed to create bots."""
    me = await call(token, "getMe")
    if not me.get("can_manage_bots"):
        try:  # newer Bot API: a bot can turn this on for itself
            await call(token, "setMySettings", can_manage_bots=True)
        except ApiError as exc:
            if exc.code in (0, 401, 429):
                raise
            raise ApiError(1000, "management of other bots is off") from None
    return me["username"]


# ── Requests ──────────────────────────────────────────────────────────────────


def _save() -> None:
    runner._atomic_write(PENDING, _requests)


def load() -> None:
    _requests.clear()
    try:
        _requests.update(json.loads(PENDING.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        pass


def _clean() -> None:
    now = time.time()
    for code, req in list(_requests.items()):
        if now - req["at"] > (KEEP_FOR if req.get("tg_id") and not req.get("done") else OPEN_FOR):
            _requests.pop(code)
            _passwords.pop(code, None)


def ready() -> bool:
    return state["status"] == "running"


def get(code: str) -> dict | None:
    _clean()
    return _requests.get(code)


def cashier_reserved(user: str) -> bool:
    _clean()
    return any(r["cashier_user"] == user and not r.get("done") for r in _requests.values())


def suggest_username(name: str) -> str:
    """Telegram wants 5-32 Latin letters, digits or _, starting with a letter and ending in "bot"."""
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base = re.sub(r"_?bot$", "", base)[:18].strip("_")
    if not base or not base[0].isalpha():
        base = f"play_{base}".strip("_")
    return f"{base}_{secrets.token_hex(2)}_bot"


def open_request(fields: dict, password: str) -> str:
    """fields: id, name, cashier_user, password_hash and the ShamCash values. Returns the secret code."""
    _clean()
    code = secrets.token_urlsafe(24)
    _requests[code] = {**fields, "at": time.time(), "main": state["username"], "suggested": suggest_username(fields["name"])}
    _passwords[code] = password
    _save()
    return code


def cancel(code: str) -> bool:
    """Not possible once Telegram has created the bot."""
    req = _requests.get(code)
    if not req or req.get("tg_id"):
        return False
    _requests.pop(code)
    _passwords.pop(code, None)
    _save()
    return True


def take_password(code: str) -> str | None:
    return _passwords.pop(code, None)


# ── The main bot itself ───────────────────────────────────────────────────────


async def _say(token: str, chat_id: int, text: str, **extra) -> None:
    try:
        await call(token, "sendMessage", chat_id=chat_id, text=text, **extra)
    except ApiError as exc:
        log.warning("main bot could not answer: %s", exc)


async def _opened(token: str, user_id: int, code: str) -> None:
    req = get(code)
    if not req or req.get("tg_id") or req.get("user") not in (None, user_id):
        await _say(token, user_id, "هذا الرابط غير صالح أو انتهت مدته. افتح اللوحة وأنشئ البوت من جديد.",
                   reply_markup={"remove_keyboard": True})
        return
    req.update(user=user_id, opened=time.time())
    _save()
    key = {"text": BUTTON, "request_managed_bot": {
        "request_id": secrets.randbelow(2**31 - 1) + 1, "suggested_name": req["name"][:64], "suggested_username": req["suggested"]}}
    await _say(token, user_id, f"بوت جديد: {req['name']}\n\nاضغط زر «{BUTTON}» في الأسفل، ثم وافق.\nحسابك هذا سيكون مالك البوت.",
               reply_markup={"keyboard": [[key]], "resize_keyboard": True, "one_time_keyboard": True})


def _created(user_id: int, bot: dict) -> None:
    """Telegram reports one new bot twice (an update and a chat message), and also reports later token changes."""
    if any(r.get("tg_id") == bot["id"] for r in _requests.values()) or runner.bot_by_number(bot["id"]):
        return
    _clean()
    mine = [r for r in _requests.values() if r.get("user") == user_id and not r.get("tg_id")]
    if not mine:
        log.warning("ignored a bot that was created without a request from the panel")
        return
    max(mine, key=lambda r: r["opened"]).update(tg_id=bot["id"], tg_name=bot.get("username") or "")
    _save()


async def _handle(token: str, update: dict) -> None:
    if event := update.get("managed_bot"):
        _created(event["user"]["id"], event["bot"])
        return
    message = update.get("message") or {}
    if (message.get("chat") or {}).get("type") != "private" or not message.get("from"):
        return
    user_id = message["from"]["id"]
    if made := message.get("managed_bot_created"):
        _created(user_id, made["bot"])
        return
    words = str(message.get("text") or "").split()
    if len(words) == 2 and words[0] == "/start":
        await _opened(token, user_id, words[1])
    else:
        await _say(token, user_id, "هذا البوت الرئيسي، واللاعبون لا يستخدمونه.\nلإنشاء بوت: افتح اللوحة، اضغط «بوت جديد»، ثم «فتح تيليجرام».")


async def _finish(token: str, on_token) -> bool:
    """Fetch the tokens of created bots and start them. What fails is tried again on the next round.
    True when nothing is left waiting."""
    left = False
    for code, req in list(_requests.items()):
        if not req.get("tg_id") or req.get("done") or req["main"] != state["username"]:
            continue  # only the main bot that created it can read its token
        try:
            new_token = await call(token, "getManagedBotToken", user_id=req["tg_id"])
            try:  # players must be able to open it
                await call(token, "setManagedBotAccessSettings", user_id=req["tg_id"], is_access_restricted=False)
            except ApiError as exc:
                log.warning("could not open the new bot to everyone: %s", exc)
            await on_token(req, new_token)
        except Exception as exc:
            left = True
            req["error"] = True
            log.warning("new bot is not ready yet: %s", exc if isinstance(exc, ApiError) else type(exc).__name__)
            continue
        req["done"] = True
        req.pop("error", None)
        req["at"] = time.time()  # the waiting page gets another hour to show the result
        _save()
        await _say(token, req["user"], f"تم إنشاء البوت @{req['tg_name']} وتشغيله.\nارجع إلى اللوحة لنسخ بيانات الكاشير.",
                   reply_markup={"remove_keyboard": True})
    return not left


async def _run(token: str, on_token) -> None:
    offset = 0
    while True:
        try:
            finished = await _finish(token, on_token)
            wait = 0 if state["status"] != "running" else 25 if finished else 5  # answer at once after a (re)start
            updates = await call(token, "getUpdates", wait=wait, offset=offset, timeout=wait,
                                 allowed_updates=["message", "managed_bot"])
            state["status"] = "running"
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    await _handle(token, update)
                except Exception:
                    log.exception("main bot could not handle an update")
        except ApiError as exc:
            state["status"] = {401: "token", 404: "token", 409: "conflict"}.get(exc.code, "network")
            log.warning("main bot: %s", exc)
            await asyncio.sleep(60 if state["status"] == "token" else 5)
        except Exception:
            log.exception("main bot")
            await asyncio.sleep(5)


async def stop() -> None:
    global _task
    task, _task = _task, None
    if task and not task.done():
        task.cancel()
        await asyncio.wait({task}, timeout=10)
    state.update(status="off", username="")


async def start(token: str, username: str, on_token) -> None:
    global _task
    await stop()
    if token:
        state.update(status="starting", username=username)
        _task = asyncio.create_task(_run(token, on_token))
