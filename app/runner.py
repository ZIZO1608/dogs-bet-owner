import asyncio
import json
import logging
import os
import re
import secrets
import string
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.types import ErrorEvent, FSInputFile, KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.utils.token import TokenValidationError, validate_token

from app import agent, texts

log = logging.getLogger("dogs.runner")
DATA = Path(os.getenv("DATA_DIR", "/app/data"))
try:
    DATA.mkdir(parents=True, exist_ok=True)
except OSError:
    DATA = Path("/tmp/dogs-panel")
    DATA.mkdir(parents=True, exist_ok=True)
STORE = DATA / "bots.json"
OFFERS = DATA / "offers.json"
DEPOSITS = DATA / "deposits.json"
DELETED = DATA / "deleted_bots.json"
STATES = DATA / "states.json"
LOGOS = DATA / "logos"
LOGOS.mkdir(parents=True, exist_ok=True)

_tasks: dict[str, asyncio.Task] = {}
_bots: dict[str, Bot] = {}
_store: dict = {}
_defaults: dict = {}  # the panel's general settings; ShamCash values here are used by bots without their own

try:
    LOCAL_TZ = ZoneInfo(os.getenv("PANEL_TZ") or "Asia/Damascus")
except Exception:
    LOCAL_TZ = timezone(timedelta(hours=3))  # Syria has been UTC+3 all year since 2022


def now_local() -> datetime:
    """Servers run on UTC; the owner's "today" is Syria's."""
    return datetime.now(LOCAL_TZ)


def token_ok(token: str) -> bool:
    try:
        return validate_token(token)
    except TokenValidationError:
        return False


def bot_by_number(number) -> str | None:
    """The id of our bot with this Telegram number (the part of a token before ":")."""
    return next((bot_id for bot_id, bot in _store.items()
                 if str(bot.get("token") or "").split(":")[0] == str(number)), None)


def bind(bots: dict, defaults: dict | None = None) -> None:
    global _store, _defaults
    _store = bots
    if defaults is not None:
        _defaults = defaults


def shamcash_secrets(info: dict) -> list[str]:
    """The bot's own secrets, or the general ones from the ShamCash page if it has none."""
    for source in (info, _defaults):
        found = [str(source.get(f"shamcash_secret{i}") or "").strip() for i in (1, 2, 3)]
        if any(found):
            return [value for value in found if value]
    return []


def shamcash_api_key(info: dict) -> str:
    return str(info.get("shamcash_api_key") or _defaults.get("shamcash_api_key") or "").strip()


def log_action(info: dict, user: str, text: str) -> None:
    info.setdefault("actions", [])
    info["actions"].insert(0, {
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
        "user": user,
        "text": text[:180],
    })
    info["actions"] = info["actions"][:100]
    if _store:
        save_bots(_store)


def _atomic_write(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_bots() -> dict:
    if not STORE.exists():
        return {}
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_bots(bots: dict) -> None:
    _atomic_write(STORE, bots)


def load_deleted() -> list:
    if not DELETED.exists():
        return []
    try:
        return json.loads(DELETED.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def archive_bot(info: dict) -> None:
    """Deleted bots are kept on disk: their balances may still be owed and their transaction IDs stay used."""
    _atomic_write(DELETED, [{**info, "deleted_at": now_local().strftime("%Y-%m-%d %H:%M")}, *load_deleted()])


def load_offers() -> list:
    if not OFFERS.exists():
        return []
    try:
        return json.loads(OFFERS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_offers(offers: list) -> None:
    _atomic_write(OFFERS, offers)


def load_deposits() -> list:
    if not DEPOSITS.exists():
        return []
    try:
        return json.loads(DEPOSITS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_deposits(rows: list) -> None:
    _atomic_write(DEPOSITS, rows)


def _keyboard(*rows: list[str]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in row] for row in rows], resize_keyboard=True)


def menu() -> ReplyKeyboardMarkup:
    return _keyboard(
        ["👤 إنشاء حساب", "📂 حساباتي"],
        ["💳 شحن ShamCash", "💸 سحب"],
        ["💰 الأرصدة", "📜 سجل عملياتي"],
        ["🎁 كوبون", "💬 الدعم"],
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return _keyboard(["❌ إلغاء"])


def confirm_kb() -> ReplyKeyboardMarkup:
    return _keyboard(["✅ تأكيد", "❌ إلغاء"])


def button(text: str) -> str:
    """A button's text without its emoji. Phones keep showing the old keyboard (no emojis), so both must work."""
    return re.sub(r"^\W+", "", text).strip()


# ── The player's current step. Saved on disk, so a restart or deploy doesn't lose it. ──

STATE_DAYS = 7


def _load_states() -> dict[str, dict]:
    try:
        saved = json.loads(STATES.read_text(encoding="utf-8"))
        oldest = time.time() - STATE_DAYS * 86400
        return {k: v for k, v in saved.items() if v.get("step") and v.get("at", 0) > oldest}
    except (OSError, ValueError, AttributeError, TypeError):  # missing or damaged: players just start again
        return {}


_states: dict[str, dict] = _load_states()


def get_state(bot_id: str, user_id: int) -> dict:
    return _states.get(f"{bot_id}:{user_id}", {})


def set_state(bot_id: str, user_id: int, step: str | None, **data) -> None:
    """step=None ends the conversation."""
    key = f"{bot_id}:{user_id}"
    if step:
        _states[key] = {"step": step, "at": time.time(), **data}
    elif _states.pop(key, None) is None:
        return
    try:
        _atomic_write(STATES, _states)
    except OSError:  # the bot still works from memory
        log.exception("Could not save player steps")


def _player(info: dict, message: Message) -> dict:
    info.setdefault("players", {})
    key = str(message.from_user.id)
    row = info["players"].setdefault(key, {
        "telegram_id": message.from_user.id,
        "username": message.from_user.username or key,
        "name": message.from_user.full_name,
        "balance": 0,
        "accounts": [],
        "lang": "ar",
    })
    row["username"] = message.from_user.username or row["username"]
    return row


USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,20}")


def make_site_password() -> str:
    """10 chars with an upper, a lower, a digit and a symbol (what the site's rules ask for).
    This exact string is sent to the site AND shown to the player."""
    alphabet = string.ascii_letters + string.digits
    chars = [secrets.choice(alphabet) for _ in range(6)]
    chars += [secrets.choice(string.ascii_uppercase), secrets.choice(string.ascii_lowercase),
              secrets.choice(string.digits), "!"]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _register_unlocked(info: dict, username: str, password: str) -> tuple[bool | None, str]:
    """Returns (ok, message). ok=None means Agent API isn't set up, so the account is local only."""
    base = (info.get("agent_base_url") or "").rstrip("/")
    agent_user = info.get("agent_username") or ""
    agent_pass = info.get("agent_password") or ""
    if not (base and agent_user and agent_pass):
        return None, "⚠️ الحساب محفوظ في البوت فقط ولم يُفعّل على الموقع. تواصل مع الدعم."
    try:
        req = urllib.request.Request(
            f"{base}/global/api/UserApi/signIn",
            data=json.dumps({"username": agent_user, "password": agent_pass}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode())
        result = data.get("result") if isinstance(data, dict) else None
        if not isinstance(result, dict) or not result.get("accessToken"):
            log.warning("Agent API sign-in refused. Check the agent login on the bot page.")
            return False, "تعذر الاتصال بالمنصة. حاول لاحقاً أو تواصل مع الدعم."
        token = result["accessToken"]
        parent_id = ""
        try:
            import base64
            payload = token.split(".")[1]
            payload += "=" * (4 - len(payload) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload))
            parent_id = str(claims.get("affiliateId") or "")
        except Exception:
            parent_id = ""
        if not parent_id:  # never register players under someone else's agent
            log.warning("Agent API token has no affiliateId")
            return False, "تعذر الاتصال بالمنصة. تواصل مع الدعم."
        body = {
            "player": {
                "email": f"{username}@dogs.bet",
                "password": password,
                "parentId": parent_id,
                "login": username,
            }
        }
        req2 = urllib.request.Request(
            f"{base}/global/api/UserApi/registerPlayer",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req2, timeout=25) as resp2:
            created = json.loads(resp2.read().decode())
        # "status" is true in refusals too, and a refusal can come with HTTP 200: only "result" tells
        if isinstance(created, dict) and created.get("result") in (1, "1"):
            return True, "✅ الحساب جاهز على الموقع."
        log.warning("registerPlayer refused: %s", agent._reason(created))
        return False, "المنصة رفضت الحساب. جرّب اسماً آخر."
    except urllib.error.HTTPError as exc:
        try:
            reason = agent._reason(json.loads(exc.read().decode()))
        except Exception:
            reason = ""
        log.warning("Agent API answered HTTP %s: %s", exc.code, reason)
        if exc.code == 422:  # the documented answer for an account it doesn't accept
            return False, "المنصة رفضت الحساب. جرّب اسماً آخر."
        return False, "تعذر الاتصال بالمنصة. حاول لاحقاً أو تواصل مع الدعم."
    except Exception:
        log.warning("registerPlayer failed", exc_info=True)
        return False, "تعذر الاتصال بالمنصة. حاول لاحقاً."


def _register_on_platform(info: dict, username: str, password: str) -> tuple[bool | None, str]:
    """registerPlayer signs in, which would kill the token of a transfer in progress: wait for it."""
    with agent.LOCK:
        return _register_unlocked(info, username, password)


def username_taken(info: dict, username: str) -> bool:
    wanted = username.lower()
    for player in (info.get("players") or {}).values():
        for acc in player.get("accounts") or []:
            if str(acc.get("username", "")).lower() == wanted:
                return True
    return False


# ── #10 coupons ───────────────────────────────────────────────────────────────


def redeem_coupon(info: dict, player: dict, code_text: str) -> tuple[bool, str]:
    """Fixed coupon → added to balance now. Percent coupon → bonus on the player's next approved deposit.
    Each player can use a code once. Saves offers.json; the caller saves bots.json."""
    code = code_text.strip().upper()
    offers = load_offers()
    offer = next((o for o in offers if o.get("code") == code and o.get("active")), None)
    if not offer or (offer.get("bots") and info.get("id") not in offer["bots"]):  # a cashier's coupon: their bots only
        return False, "الكوبون غير صالح."
    used_codes = player.setdefault("coupons", [])
    if code in used_codes:
        return False, "لقد استخدمت هذا الكوبون من قبل."
    if int(offer.get("used", 0)) >= int(offer.get("max_uses", 0)):
        return False, "انتهى استخدام هذا الكوبون."
    try:
        value = _money(offer.get("value"))
    except ValueError:
        return False, "الكوبون غير صالح."
    if value <= 0:
        return False, "الكوبون غير صالح."
    if offer.get("kind") == "percent":
        if player.get("deposit_bonus"):
            return False, "لديك بونص شحن لم يُستخدم بعد. اشحن أولاً ثم فعّل كوبوناً جديداً."
        player["deposit_bonus"] = {"code": code, "percent": min(value, 100.0)}
        message = f"✅ تم تفعيل {offer.get('title')}: بونص {texts.num(value)}% على شحنتك القادمة."
    else:
        player["balance"] = _money(_money(player.get("balance")) + value)
        message = f"✅ تم تفعيل {offer.get('title')}: أُضيف {texts.usd(value)} لرصيدك. رصيدك الآن {texts.usd(player['balance'])}"
    used_codes.append(code)
    offer["used"] = int(offer.get("used", 0)) + 1
    save_offers(offers)
    return True, message


def apply_deposit_bonus(player: dict | None, credit: float) -> float:
    """Extra USD from a pending percent coupon; removes the coupon once used."""
    if not player or not player.get("deposit_bonus"):
        return 0.0
    bonus = player.pop("deposit_bonus")
    return _money(credit * float(bonus.get("percent") or 0) / 100)


def _limits(info: dict) -> tuple[float, float]:
    return float(info.get("min_deposit") or 1), float(info.get("max_deposit") or 100000)


def verify_shamcash(info: dict, transaction_id: str) -> dict:
    api_key = shamcash_api_key(info)
    if not api_key:
        return {"ok": False, "error": "ضع ShamCash API key في صفحة البوت"}
    req = urllib.request.Request(
        "https://api.payment-api.shop/api/sham/transaction",
        data=json.dumps({"transactionId": transaction_id}).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode())
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    if not data.get("success"):
        return {"ok": False, "error": data.get("message") or "العملية غير موجودة"}
    tx = data.get("data") or {}
    return {
        "ok": True,
        "amount": tx.get("amount"),
        "currency": tx.get("currencyName") or "SYP",
        "sender": tx.get("userName") or tx.get("peerUserName") or "",
        "note": tx.get("note") or "",
        "date": f"{tx.get('tranDate') or ''} {tx.get('tranTime') or ''}".strip(),
    }


# ── Money safety helpers ──────────────────────────────────────────────────────


def _money(value) -> float:
    number = float(value or 0)
    if number != number or number in (float("inf"), float("-inf")):  # NaN / inf
        raise ValueError("not a number")
    return round(number, 2)


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
AMOUNT_RE = re.compile(r"\d{1,9}(\.\d+)?")
TX_RE = re.compile(r"[A-Za-z0-9._/-]{4,64}")


def _visible(text: str) -> str:
    """Without the invisible direction marks that copying from Arabic apps adds."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf").strip()


def parse_amount(text: str) -> float | None:
    """"50", "12.5$", "1,000" and "٥٠" are fine. Anything unclear is None, never a guess."""
    value = _visible(text).translate(ARABIC_DIGITS)
    value = re.sub(r"\$|usd|دولار|\s", "", value, flags=re.IGNORECASE)
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", value):
        value = value.replace(",", "")
    return _money(value) if AMOUNT_RE.fullmatch(value) else None


def clean_tx(tx_id: str) -> str:
    """One spelling per transaction: "#123", "١٢٣" and "12 3" are all 123, so none of them can be used twice."""
    return re.sub(r"[\s#]", "", _visible(str(tx_id)).translate(ARABIC_DIGITS))


def tx_already_used(tx_id: str) -> bool:
    """A ShamCash transaction ID may be used ONCE, across every bot and the manual deposits page.
    A rejected request frees the ID again (e.g. the player typed the wrong amount)."""
    key = clean_tx(tx_id).upper()
    if not key:
        return False
    for bot in [*(_store or {}).values(), *load_deleted()]:
        for row in bot.get("bot_deposits") or []:
            if clean_tx(row.get("tx_id", "")).upper() == key and row.get("status") != "rejected":
                return True
    for row in load_deposits():
        if clean_tx(row.get("tx_id", "")).upper() == key and row.get("status") != "rejected":
            return True
    return False


def _is_usd(currency: str) -> bool:
    c = (currency or "").upper()
    return "USD" in c or "$" in c or "دولار" in c


def judge_transfer(info: dict, typed_usd: float, check: dict) -> tuple[str, float, str]:
    """Compare what the player TYPED with what ShamCash says was really sent.
    Returns (status, usd_to_credit, reason).
      verified  - the transfer covers the typed amount -> credit the typed amount
      mismatch  - transfer is smaller -> credit only what was really sent (owner sees a warning)
      pending   - could not verify -> owner must check by hand before approving
    """
    if not check.get("ok"):
        return "pending", _money(typed_usd), str(check.get("error") or "لم يتم التحقق")
    try:
        sent = float(check.get("amount") or 0)
    except (TypeError, ValueError):
        return "pending", _money(typed_usd), "مبلغ غير مفهوم من ShamCash"
    if _is_usd(str(check.get("currency") or "")):
        sent_usd = sent
    else:
        rate = float(info.get("syp_rate") or 0)
        if rate <= 0:
            return "pending", _money(typed_usd), "سعر الدولار غير جاهز"
        sent_usd = sent / rate
    if sent_usd + 0.01 >= typed_usd * 0.99:  # 1% tolerance for rate rounding
        return "verified", _money(typed_usd), ""
    return "mismatch", _money(sent_usd), f"المرسل فعلياً ≈ {sent_usd:.2f}$ فقط"


def _withdraw_limits(info: dict) -> tuple[float, float]:
    return float(info.get("min_withdraw") or 0), float(info.get("max_withdraw") or 10**9)


def withdraw_quote(info: dict, amount: float) -> tuple[float, float]:
    """(fee, what the player receives)."""
    fee = _money(amount * float(info.get("withdraw_fee") or 0) / 100)
    return fee, _money(amount - fee)


def hold_withdraw(info: dict, player: dict, amount: float, destination: str, fee: float | None = None) -> tuple[dict | None, str]:
    """Validate limits/balance and take the money out of the player's balance immediately.
    Returns (row, error_message)."""
    lo, hi = _withdraw_limits(info)
    if amount <= 0 or amount < lo or amount > hi:
        return None, texts.out_of_limits(lo, hi)
    balance = _money(player.get("balance"))
    if amount > balance:
        return None, texts.low_balance(balance)
    if fee is None:  # a platform withdrawal passes the fee the player confirmed
        fee, _ = withdraw_quote(info, amount)
    net = _money(amount - fee)
    player["balance"] = _money(balance - amount)
    row = {
        "id": uuid.uuid4().hex[:8],
        "player": player["username"],
        "telegram_id": player["telegram_id"],
        "amount": _money(amount),
        "fee": fee,
        "net": net,
        "destination": destination[:200],
        "status": "pending",
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    }
    info.setdefault("withdraws", []).insert(0, row)
    return row, ""


# ── Money between the bot and the player's account on the platform ────────────
#
# Approved deposits go out. Withdrawals from a platform account come in (transfer["direction"] == "in") and become a
# normal withdrawal request once the money has left the platform.
#
# transfer["status"]: sending → sent
#                             → failed   nothing moved
#                             → unclear  the owner checks the platform: "sent" or "refunded" (= it never moved)
# "retried" = a failed one the owner sent again (as a new transfer). Nothing is ever sent again by itself.


def site_accounts(player: dict) -> list[str]:
    """Accounts that exist on the platform (on_site=False ones were only saved in the bot)."""
    return [a["username"] for a in player.get("accounts") or [] if a.get("username") and a.get("on_site") is not False]


def auto_transfer_on(info: dict) -> bool:
    return bool(info.get("auto_transfer")) and agent.configured(info)


def _site_money(info: dict, amount: float) -> dict:
    """The amount in the platform's currency. Empty without a usable rate: the transfer is then refused, not guessed."""
    try:
        return agent.to_site(info, amount)
    except agent.Refused:
        return {}


def _move_on_site(move, info: dict, transfer: dict) -> None:
    if not transfer.get("site_amount"):
        raise agent.Refused("سعر الدولار غير جاهز أو غير منطقي")
    move(info, transfer["account"], transfer["site_amount"], f"bot {transfer['id']}", transfer["site_currency"])


def begin_transfer(info: dict, player: dict | None, amount: float, account: str | None, deposit_id: str) -> dict | None:
    """Take the money out of the bot balance and record the transfer. The caller saves bots.json BEFORE sending,
    so a crash can never lose track of money. None = nothing to send, the money stays in the bot balance."""
    accounts = site_accounts(player) if player else []
    if account not in accounts:
        account = accounts[0] if len(accounts) == 1 else None
    amount = _money(amount)
    if not account or not auto_transfer_on(info) or amount <= 0 or _money(player.get("balance")) < amount:
        return None
    player["balance"] = _money(_money(player.get("balance")) - amount)
    transfer = {
        "id": uuid.uuid4().hex[:8],
        "deposit_id": deposit_id,
        "player": player["username"],
        "telegram_id": player["telegram_id"],
        "account": account,
        "amount": amount,
        **_site_money(info, amount),
        "status": "sending",
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    }
    info.setdefault("transfers", []).insert(0, transfer)
    return transfer


def begin_site_withdraw(info: dict, player: dict, account: str, amount: float, fee: float, destination: str) -> dict:
    """Recorded (and saved by the caller) before asking the platform. No balance changes yet."""
    transfer = {
        "id": uuid.uuid4().hex[:8],
        "direction": "in",
        "player": player["username"],
        "telegram_id": player["telegram_id"],
        "account": account,
        "amount": _money(amount),
        **_site_money(info, _money(amount)),
        "fee": fee,
        "destination": destination,
        "status": "sending",
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    }
    info.setdefault("transfers", []).insert(0, transfer)
    return transfer


def settle_site_withdraw(info: dict, transfer: dict) -> tuple[dict | None, str]:
    """The money left the platform: put it in the bot balance and hold it as a withdrawal request, in one go.
    If the limits changed meanwhile there is no request, and the money stays in the bot balance."""
    player = info["players"][str(transfer["telegram_id"])]
    player["balance"] = _money(_money(player.get("balance")) + transfer["amount"])
    transfer["status"] = "sent"
    return hold_withdraw(info, player, transfer["amount"], transfer["destination"], transfer["fee"])


async def announce_site_withdraw(bot_id: str, info: dict, transfer: dict, row: dict | None, error: str) -> None:
    player = info["players"][str(transfer["telegram_id"])]
    if row is None:
        text = texts.site_withdraw_kept(transfer, _money(player["balance"]), error)
    else:
        text = texts.withdraw_saved(row, _money(player["balance"]))
    await notify(bot_id, int(transfer["telegram_id"]), text, menu())
    if row:
        await notify_owner(bot_id, texts.owner_withdraw(player, row, transfer["account"]))


def refund_transfer(info: dict, transfer: dict, status: str) -> None:
    """The money never reached (or never left) the platform."""
    player = (info.get("players") or {}).get(str(transfer["telegram_id"]))
    if player is not None and transfer.get("direction") != "in":  # "in" never touched the bot balance
        player["balance"] = _money(_money(player.get("balance")) + transfer["amount"])
    transfer["status"] = status


_running: set[asyncio.Task] = set()


async def finish(work) -> None:
    """Wait for it, but let it run to the end even if the page is closed or the bot is restarted from the panel."""
    task = asyncio.create_task(work)
    _running.add(task)
    task.add_done_callback(_running.discard)
    await asyncio.shield(task)


async def run_site_withdraw(bot_id: str, info: dict, transfer: dict) -> None:
    """Take the money from the platform once, then tell the player and the owner how it ended."""
    try:
        await asyncio.to_thread(_move_on_site, agent.take_from_player, info, transfer)
    except agent.Refused as exc:
        transfer.update(status="failed", reason=str(exc))
        save_bots(_store)
        await notify(bot_id, int(transfer["telegram_id"]), texts.site_withdraw_failed(isinstance(exc, agent.NotEnough)), menu())
        if not isinstance(exc, agent.NotEnough):
            await notify_owner(bot_id, texts.owner_transfer(transfer))
        return
    except Exception as exc:
        transfer.update(status="unclear", reason=str(exc))
        save_bots(_store)
        await notify(bot_id, int(transfer["telegram_id"]), texts.SITE_WITHDRAW_UNCLEAR, menu())
        await notify_owner(bot_id, texts.owner_transfer(transfer))
        return
    row, error = settle_site_withdraw(info, transfer)
    save_bots(_store)
    await announce_site_withdraw(bot_id, info, transfer, row, error)


async def run_transfer(bot_id: str, info: dict, transfer: dict) -> None:
    """Send it once, save what happened, and tell the owner if something needs them."""
    try:
        await asyncio.to_thread(_move_on_site, agent.send_to_player, info, transfer)
        transfer["status"] = "sent"
    except agent.Refused as exc:
        transfer["reason"] = str(exc)
        refund_transfer(info, transfer, "failed")
    except Exception as exc:
        transfer.update(status="unclear", reason=str(exc))
    save_bots(_store)
    if transfer["status"] != "sent":
        log.warning("transfer %s is %s: %s", transfer["id"], transfer["status"], transfer.get("reason"))
        await notify_owner(bot_id, texts.owner_transfer(transfer))


async def close_interrupted_transfers(interrupted: list[dict]) -> None:
    """After a restart nobody knows how a transfer that was being sent ended."""
    for transfer in interrupted:
        transfer.update(status="unclear", reason="توقف الخادم أثناء التحويل")
    if interrupted:
        save_bots(_store)
    for transfer in interrupted:
        bot_id = next((b for b, info in _store.items() if transfer in (info.get("transfers") or [])), "")
        await notify_owner(bot_id, texts.owner_transfer(transfer))


async def notify(bot_id: str, telegram_id: int, text: str, keyboard: ReplyKeyboardMarkup | None = None) -> bool:
    """text is Telegram HTML: build it with app.texts, which escapes what people typed."""
    bot = _bots.get(bot_id)
    if not bot:
        return False
    try:
        await bot.send_message(telegram_id, text, reply_markup=keyboard)
        return True
    except Exception as exc:
        log.warning("notify failed: %s", exc)
        return False


async def notify_owner(bot_id: str, text: str) -> bool:
    """To the Telegram ID set in the panel. The owner must have opened this bot once."""
    owner_id = str(_defaults.get("owner_telegram_id") or "")
    return bool(owner_id) and await notify(bot_id, int(owner_id), text)


def _set_profile_photo(token: str, logo: str) -> str | None:
    boundary = uuid.uuid4().hex
    photo = Path(logo).read_bytes()
    payload = json.dumps({"type": "static", "photo": "attach://logo"}).encode()
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="photo"\r\n\r\n',
        payload,
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="logo"; filename="logo.jpg"\r\n',
        b"Content-Type: image/jpeg\r\n\r\n",
        photo,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/setMyProfilePhoto",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        if not data.get("ok"):
            return str(data.get("description") or data)
        return None
    except Exception as exc:
        return str(exc)


async def _apply_brand(bot: Bot, info: dict) -> None:
    try:
        await bot.set_my_name(info["name"])
        await bot.set_my_description(f"{info['name']} — Dogs Bet")
        await bot.set_my_short_description("Dogs Bet")
    except Exception as exc:
        log.warning("brand text failed: %s", exc)
    logo = info.get("logo")
    if logo and Path(logo).exists():
        err = await asyncio.to_thread(_set_profile_photo, info["token"], logo)
        info["logo_error"] = err or ""
        if err:
            log.warning("profile photo failed: %s", err)


# ── Conversation with the player ──────────────────────────────────────────────


class Chat:
    """One incoming message, with what every step needs."""

    def __init__(self, bot_id: str, info: dict, message: Message):
        self.bot_id, self.info, self.message = bot_id, info, message
        self.user_id = message.from_user.id
        self.text = (message.text or "").strip()
        self.player = _player(info, message)

    @property
    def state(self) -> dict:
        return get_state(self.bot_id, self.user_id)

    @property
    def balance(self) -> float:
        return _money(self.player.get("balance"))

    def keyboard(self) -> ReplyKeyboardMarkup:
        """The buttons of the current step."""
        step = self.state.get("step")
        if step == "withdraw_confirm":
            return confirm_kb()
        if step == "deposit_account":
            return _keyboard(*([name] for name in site_accounts(self.player)[-30:]), ["❌ إلغاء"])
        if step == "withdraw_source":
            return _keyboard([f"💰 {BOT_BALANCE}"], *([name] for name in site_accounts(self.player)[-30:]), ["❌ إلغاء"])
        return cancel_kb()

    async def ask(self, text: str, step: str, **data) -> None:
        """Move to a step and show its question with a cancel button."""
        set_state(self.bot_id, self.user_id, step, **data)
        await self.message.answer(text, reply_markup=self.keyboard())

    async def retry(self, text: str) -> None:
        """Wrong input: stay on the same step."""
        await self.message.answer(text, reply_markup=self.keyboard())

    def end(self) -> None:
        set_state(self.bot_id, self.user_id, None)

    async def done(self, text: str) -> None:
        await self.message.answer(text, reply_markup=menu())


BOT_BALANCE = "رصيد البوت"


# Main menu buttons


async def show_home(chat: Chat) -> None:
    logo = chat.info.get("logo")
    if logo and Path(logo).exists():
        await chat.message.answer_photo(FSInputFile(logo), caption=texts.welcome(chat.info), reply_markup=menu())
    else:
        await chat.done(texts.welcome(chat.info))


async def show_accounts(chat: Chat) -> None:
    rows = chat.player.get("accounts")
    await chat.done(texts.accounts(rows) if rows else texts.NO_ACCOUNTS)


async def show_balance(chat: Chat) -> None:
    await chat.done(texts.balance(chat.info, chat.player))


def player_history(info: dict, telegram_id: int, limit: int = 10) -> list[tuple[str, dict]]:
    # A platform withdrawal has no request row until the money has left the platform.
    rows = [("site_withdraw", t) for t in info.get("transfers") or []
            if t.get("direction") == "in" and t["status"] in ("sending", "unclear") and str(t["telegram_id"]) == str(telegram_id)]
    rows += [
        (kind, row)
        for kind, key in (("deposit", "bot_deposits"), ("withdraw", "withdraws"))
        for row in info.get(key) or []
        if str(row.get("telegram_id")) == str(telegram_id)
    ]
    rows.sort(key=lambda item: str(item[1].get("time", "")), reverse=True)
    return rows[:limit]


async def show_history(chat: Chat) -> None:
    rows = player_history(chat.info, chat.user_id)
    transfers = {t.get("deposit_id"): t for t in reversed(chat.info.get("transfers") or [])
                 if t.get("direction") != "in"}  # newest one wins
    await chat.done(texts.history(rows, transfers) if rows else texts.NO_HISTORY)


async def start_account(chat: Chat) -> None:
    await chat.ask(texts.ASK_USERNAME, "account_user")


async def start_deposit(chat: Chat) -> None:
    account = None
    if auto_transfer_on(chat.info):
        accounts = site_accounts(chat.player)
        if not accounts:
            await chat.done(texts.ACCOUNT_FIRST)
            return
        if len(accounts) > 1:
            await chat.ask(texts.ASK_ACCOUNT, "deposit_account")
            return
        account = accounts[0]
    await ask_deposit_amount(chat, account)


async def ask_deposit_amount(chat: Chat, account: str | None) -> None:
    await chat.ask(texts.ask_deposit(*_limits(chat.info), account), "deposit_amount", account=account)


async def start_withdraw(chat: Chat) -> None:
    accounts = site_accounts(chat.player) if auto_transfer_on(chat.info) else []
    if len(accounts) == 1 and chat.balance <= 0:
        await withdraw_from_site(chat, accounts[0])
    elif accounts:
        await chat.ask(texts.ask_source(chat.balance), "withdraw_source")
    else:
        await withdraw_from_bot(chat)


async def withdraw_from_bot(chat: Chat) -> None:
    lo, hi = _withdraw_limits(chat.info)
    enough = chat.balance > 0 and chat.balance >= lo
    intro = texts.withdraw_intro(chat.info, chat.balance, lo, hi, enough)
    await (chat.ask(intro, "withdraw_amount") if enough else chat.done(intro))


async def withdraw_from_site(chat: Chat, account: str) -> None:
    chat.end()
    await chat.done(texts.READING_BALANCE)
    try:
        current = await asyncio.to_thread(agent.player_balance, chat.info, account)
    except Exception:
        log.warning("could not read a platform balance", exc_info=True)
        await chat.done(texts.SITE_UNAVAILABLE)
        return
    if chat.state:  # the player started something else while waiting
        return
    lo, hi = _withdraw_limits(chat.info)
    enough = current > 0 and current >= lo
    intro = texts.withdraw_intro(chat.info, current, lo, hi, enough, account)
    await (chat.ask(intro, "withdraw_amount", account=account, current=current) if enough else chat.done(intro))


async def start_coupon(chat: Chat) -> None:
    await chat.ask(texts.ASK_COUPON, "coupon")


async def start_support(chat: Chat) -> None:
    await chat.ask(texts.ASK_SUPPORT, "support")


MENU = {
    "إنشاء حساب": start_account, "حساباتي": show_accounts, "شحن": start_deposit, "شحن ShamCash": start_deposit,
    "سحب": start_withdraw, "كوبون": start_coupon, "الأرصدة": show_balance, "سجل عملياتي": show_history,
    "الدعم": start_support,
}


# Steps


async def step_account_user(chat: Chat) -> None:
    username = chat.text
    if not USERNAME_RE.fullmatch(username):
        await chat.retry(texts.BAD_USERNAME)
        return
    if username_taken(chat.info, username):
        await chat.retry(texts.USERNAME_TAKEN)
        return
    chat.end()
    await chat.done(texts.CREATING)
    password = make_site_password()
    ok, note = await asyncio.to_thread(_register_on_platform, chat.info, username, password)
    if ok is False:  # the site refused: don't hand out credentials that don't work
        await chat.done(texts.account_failed(note))
        return
    account = {"username": username, "password": password, "on_site": bool(ok)}
    chat.player.setdefault("accounts", []).append(account)
    save_bots(_store)
    await chat.done(texts.account_created(account, note))


async def step_deposit_account(chat: Chat) -> None:
    if chat.text not in site_accounts(chat.player):
        await chat.retry(texts.PICK_ACCOUNT)
        return
    await ask_deposit_amount(chat, chat.text)


async def step_deposit_amount(chat: Chat) -> None:
    amount = parse_amount(chat.text)
    if amount is None:
        await chat.retry(texts.BAD_AMOUNT)
        return
    lo, hi = _limits(chat.info)
    if amount <= 0 or amount < lo or amount > hi:
        await chat.retry(texts.out_of_limits(lo, hi))
        return
    await chat.ask(texts.pay_shamcash(chat.info, amount, shamcash_secrets(chat.info)), "deposit_tx",
                   amount=amount, account=chat.state.get("account"))


async def step_deposit_tx(chat: Chat) -> None:
    state, info, player = chat.state, chat.info, chat.player
    tx_id = clean_tx(chat.text)
    if not TX_RE.fullmatch(tx_id):
        await chat.retry(texts.BAD_TX)
        return
    if tx_already_used(tx_id):
        await chat.retry(texts.TX_USED)
        return
    # The step is kept until the request is saved: if the server restarts here, the player just sends the ID again.
    await chat.message.answer(texts.CHECKING)
    check = await asyncio.to_thread(verify_shamcash, info, tx_id)
    # Check again right before saving: another request with the same ID may have
    # been saved while we were waiting for ShamCash.
    if tx_already_used(tx_id):
        await chat.done(texts.TX_USED)
        return
    typed = _money(state.get("amount"))
    status, credit, reason = judge_transfer(info, typed, check)
    row = {
        "id": uuid.uuid4().hex[:8],
        "player": player["username"],
        "telegram_id": player["telegram_id"],
        "amount": typed,
        "credit_usd": credit,
        "tx_id": tx_id,
        "site_account": state.get("account"),
        "status": status,
        "reason": reason,
        "check": check,
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    }
    info.setdefault("bot_deposits", []).insert(0, row)
    save_bots(_store)
    if chat.state is state:  # the player may have started something else while we were checking
        chat.end()
    await chat.done(texts.deposit_saved(row))
    await notify_owner(chat.bot_id, texts.owner_deposit(player, row))


async def step_withdraw_source(chat: Chat) -> None:
    if button(chat.text) == BOT_BALANCE:
        await withdraw_from_bot(chat)
        return
    if chat.text not in site_accounts(chat.player):
        await chat.retry(texts.PICK_ACCOUNT)
        return
    await withdraw_from_site(chat, chat.text)


async def step_withdraw_amount(chat: Chat) -> None:
    amount = parse_amount(chat.text)
    if amount is None:
        await chat.retry(texts.BAD_AMOUNT)
        return
    lo, hi = _withdraw_limits(chat.info)
    if amount <= 0 or amount < lo or amount > hi:
        await chat.retry(texts.out_of_limits(lo, hi))
        return
    source = _source(chat)
    current = source.get("current", chat.balance)
    if amount > current:
        await chat.retry(texts.low_balance(current))
        return
    await chat.ask(texts.ASK_DESTINATION, "withdraw_dest", amount=amount, **source)


def _source(chat: Chat) -> dict:
    """The platform account being withdrawn from and its balance when the player chose it. Empty = bot balance."""
    return {k: chat.state[k] for k in ("account", "current") if chat.state.get("account")}


async def ask_withdraw_confirm(chat: Chat, amount: float, dest: str, intro: str = "") -> None:
    fee, net = withdraw_quote(chat.info, amount)
    source = _source(chat)
    summary = texts.confirm_withdraw(chat.info, source.get("current", chat.balance), amount, fee, net, dest,
                                     *_withdraw_limits(chat.info), source.get("account"))
    await chat.ask(f"{intro}\n\n{summary}".strip(), "withdraw_confirm", amount=amount, destination=dest, net=net, **source)


async def step_withdraw_dest(chat: Chat) -> None:
    dest = _visible(chat.text)
    if not 4 <= len(dest) <= 200:
        await chat.retry(texts.BAD_DESTINATION)
        return
    await ask_withdraw_confirm(chat, _money(chat.state.get("amount")), dest)


async def step_withdraw_confirm(chat: Chat) -> None:
    if button(chat.text) != "تأكيد":
        await chat.retry(texts.PRESS_CONFIRM)
        return
    amount, dest, shown_net = (chat.state.get(k) for k in ("amount", "destination", "net"))
    amount = _money(amount)
    account = chat.state.get("account")
    fee, net = withdraw_quote(chat.info, amount)
    if net != shown_net:  # never charge a fee the player didn't see
        await ask_withdraw_confirm(chat, amount, dest, texts.withdraw_changed())
        return
    # No await between here and save_bots, so a double tap can't create two withdrawals.
    chat.end()
    if account:
        lo, hi = _withdraw_limits(chat.info)
        if not auto_transfer_on(chat.info) or not lo <= amount <= hi:  # changed in the panel meanwhile
            await chat.done(texts.SITE_UNAVAILABLE if lo <= amount <= hi else texts.out_of_limits(lo, hi))
            return
        transfer = begin_site_withdraw(chat.info, chat.player, account, amount, fee, dest)
        save_bots(_store)
        await finish(_site_withdraw(chat, transfer))
        return
    row, error = hold_withdraw(chat.info, chat.player, amount, dest)  # re-checks limits and balance
    if row is None:
        await chat.done(error)
        return
    save_bots(_store)
    await chat.done(texts.withdraw_saved(row, chat.balance))
    await notify_owner(chat.bot_id, texts.owner_withdraw(chat.player, row))


async def _site_withdraw(chat: Chat, transfer: dict) -> None:
    try:
        await chat.done(texts.TAKING_FROM_SITE)
    except Exception:  # a lost "please wait" must not leave the transfer hanging
        log.warning("could not send the waiting message")
    await run_site_withdraw(chat.bot_id, chat.info, transfer)


async def step_coupon(chat: Chat) -> None:
    chat.end()
    ok, reply = redeem_coupon(chat.info, chat.player, chat.text)
    if ok:
        save_bots(_store)
    await chat.done(texts.esc(reply))


async def step_support(chat: Chat) -> None:
    chat.info.setdefault("support", []).insert(0, {
        "id": uuid.uuid4().hex[:8],
        "player": chat.player["username"],
        "telegram_id": chat.player["telegram_id"],
        "text": chat.text,
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    })
    save_bots(_store)
    chat.end()
    await chat.done(texts.SUPPORT_SENT)
    await notify_owner(chat.bot_id, texts.owner_support(chat.player, chat.text))


STEPS = {
    "account_user": step_account_user, "deposit_account": step_deposit_account, "deposit_amount": step_deposit_amount, "deposit_tx": step_deposit_tx,
    "withdraw_source": step_withdraw_source, "withdraw_amount": step_withdraw_amount, "withdraw_dest": step_withdraw_dest,
    "withdraw_confirm": step_withdraw_confirm, "coupon": step_coupon, "support": step_support,
}
_last_album: dict[int, str] = {}


async def handle_message(bot_id: str, info: dict, message: Message) -> None:
    chat = Chat(bot_id, info, message)
    log_action(info, message.from_user.username or str(chat.user_id), chat.text or "رسالة")
    if chat.player.get("banned"):  # owner banned this player from the panel's Players page
        chat.end()
        await message.answer(texts.BANNED)
        return
    if not chat.text:  # photo, sticker, voice…
        album = message.media_group_id
        if album and _last_album.get(chat.user_id) == album:
            return  # an album arrives as many messages: answer once
        _last_album[chat.user_id] = album or ""
        step = chat.state.get("step")
        answer = texts.media(message.content_type, step)
        await (chat.retry(answer) if step in STEPS else chat.done(answer))
        return

    pressed = button(chat.text)
    if chat.text.split()[0].split("@")[0] == "/start":
        chat.end()
        await show_home(chat)
    elif pressed in ("إلغاء", "cancel"):
        had_step = bool(chat.state)
        chat.end()
        await chat.done(texts.CANCELLED if had_step else texts.NOTHING_TO_CANCEL)
    elif pressed in MENU:
        chat.end()
        await MENU[pressed](chat)
    elif chat.state.get("step") in STEPS:
        await STEPS[chat.state["step"]](chat)
    else:
        await chat.done(texts.NOTHING_TO_CONFIRM if pressed == "تأكيد" else texts.UNKNOWN)


def build_dispatcher(bot_id: str, info: dict) -> Dispatcher:
    dp = Dispatcher()

    @dp.message(F.chat.type == "private")  # never in groups: answers contain balances and passwords
    async def on_message(message: Message):
        await handle_message(bot_id, info, message)

    @dp.error()
    async def on_error(event: ErrorEvent):
        log.error("bot %s could not handle a message", bot_id, exc_info=event.exception)
        if event.update.message:
            try:
                await event.update.message.answer(texts.ERROR, reply_markup=menu())
            except Exception:
                log.warning("could not send the error message either")

    return dp


async def stop_bot(bot_id: str) -> None:
    """Stop polling and wait for it to end, so Telegram never sees two copies of the same bot."""
    _bots.pop(bot_id, None)
    old = _tasks.pop(bot_id, None)
    if old and not old.done():
        old.cancel()
        await asyncio.wait({old}, timeout=10)


async def start_bot(bot_id: str, info: dict) -> None:
    await stop_bot(bot_id)
    token = info.get("token")
    if not token or ":" not in token:
        info["status"] = "missing token"
        return
    if not token_ok(token):
        info["status"] = "error: invalid token"
        return
    bot = Bot(token, default=DefaultBotProperties(parse_mode="HTML"))
    _bots[bot_id] = bot
    dp = build_dispatcher(bot_id, info)

    async def run():
        try:
            info["status"] = "running"
            name = (await bot.me()).username or ""  # its link is shown in the panel; it can change in BotFather
            if info.get("tg_name") != name:
                info["tg_name"] = name
                save_bots(_store)
            await dp.start_polling(bot, handle_signals=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            info["status"] = f"error: {exc}"
            log.exception("bot %s stopped", bot_id)
        finally:
            await bot.session.close()

    _tasks[bot_id] = asyncio.create_task(run())
    await _apply_brand(bot, info)


async def start_all(bots: dict) -> None:
    for bot_id, info in list(bots.items()):
        try:
            await start_bot(bot_id, info)
        except Exception as exc:  # one broken bot must not stop the others from starting
            info["status"] = f"error: {exc}"
            log.exception("Could not start bot %s", bot_id)

