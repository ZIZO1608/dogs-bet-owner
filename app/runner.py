import asyncio
import json
import logging
import os
import re
import secrets
import string
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.utils.token import TokenValidationError, validate_token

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


def menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="إنشاء حساب")],
            [KeyboardButton(text="حساباتي")],
            [KeyboardButton(text="شحن ShamCash"), KeyboardButton(text="سحب")],
            [KeyboardButton(text="كوبون"), KeyboardButton(text="الأرصدة")],
            [KeyboardButton(text="الدعم")],
        ],
        resize_keyboard=True,
    )


_states: dict[tuple[str, int], dict] = {}
BANNED_TEXT = "⛔️ حسابك موقوف. تواصل مع الدعم."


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


def _shamcash_text(info: dict, amount: float) -> str:
    rate = float(info.get("syp_rate") or 0)
    syp = round(amount * rate) if rate else 0
    secrets = shamcash_secrets(info)
    lines = [
        "شحن ShamCash",
        f"المبلغ: {amount} USD",
        f"سعر الدولار: {rate or '—'}",
        f"ادفع تقريباً: {syp} ل.س" if syp else "سعر الدولار غير جاهز بعد",
    ]
    if secrets:
        lines.append("انسخ أحد الأسرار وادفع:")
        lines.extend(secrets)
    else:
        lines.append("المالك لم يضع أسرار ShamCash بعد.")
    lines.append("بعد الدفع أرسل رقم العملية.")
    return "\n".join(lines)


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


def _register_on_platform(info: dict, username: str, password: str) -> tuple[bool | None, str]:
    """Returns (ok, message). ok=None means Agent API isn't set up, so the account is local only."""
    base = (info.get("agent_base_url") or "").rstrip("/")
    agent_user = info.get("agent_username") or ""
    agent_pass = info.get("agent_password") or ""
    if not (base and agent_user and agent_pass):
        return None, "الحساب المحلي جاهز. Agent API غير مضبوط على الموقع."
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
            return False, "فشل دخول الوكيل. راجع بيانات Agent API."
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
            return False, "تعذر تحديد حساب الوكيل (affiliateId). تواصل مع الدعم."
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
        if created.get("result") in (1, True) or created.get("status") is True:
            return True, "تم إنشاء الحساب على المنصة ✅"
        return False, "المنصة رفضت الحساب. جرّب اسماً آخر."
    except Exception:
        log.warning("registerPlayer failed", exc_info=True)
        return False, "تعذر الاتصال بالمنصة. حاول لاحقاً."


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
    if not offer:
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
        message = f"✅ تم تفعيل {offer.get('title')}: بونص {value}% على شحنتك القادمة."
    else:
        player["balance"] = _money(_money(player.get("balance")) + value)
        message = f"✅ تم تفعيل {offer.get('title')}: أُضيف {value} USD لرصيدك. رصيدك الآن {player['balance']} USD"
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


def tx_already_used(tx_id: str) -> bool:
    """A ShamCash transaction ID may be used ONCE, across every bot and the manual deposits page.
    A rejected request frees the ID again (e.g. the player typed the wrong amount)."""
    key = tx_id.strip().upper()
    if not key:
        return False
    for bot in [*(_store or {}).values(), *load_deleted()]:
        for row in bot.get("bot_deposits") or []:
            if str(row.get("tx_id", "")).strip().upper() == key and row.get("status") != "rejected":
                return True
    for row in load_deposits():
        if str(row.get("tx_id", "")).strip().upper() == key and row.get("status") != "rejected":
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


def hold_withdraw(info: dict, player: dict, amount: float, destination: str) -> tuple[dict | None, str]:
    """Validate limits/balance and take the money out of the player's balance immediately.
    Returns (row, error_message)."""
    lo = float(info.get("min_withdraw") or 0)
    hi = float(info.get("max_withdraw") or 10**9)
    if amount <= 0 or amount < lo or amount > hi:
        return None, f"مبلغ السحب يجب أن يكون بين {lo} و {hi}."
    balance = _money(player.get("balance"))
    if amount > balance:
        return None, f"رصيدك غير كافٍ. رصيدك: {balance} USD"
    fee_pct = float(info.get("withdraw_fee") or 0)
    fee = _money(amount * fee_pct / 100)
    player["balance"] = _money(balance - amount)
    row = {
        "id": uuid.uuid4().hex[:8],
        "player": player["username"],
        "telegram_id": player["telegram_id"],
        "amount": _money(amount),
        "fee": fee,
        "net": _money(amount - fee),
        "destination": destination[:200],
        "status": "pending",
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    }
    info.setdefault("withdraws", []).insert(0, row)
    return row, ""


async def notify(bot_id: str, telegram_id: int, text: str) -> bool:
    bot = _bots.get(bot_id)
    if not bot:
        return False
    try:
        await bot.send_message(telegram_id, text)
        return True
    except Exception as exc:
        log.warning("notify failed: %s", exc)
        return False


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
    bot = Bot(token)
    _bots[bot_id] = bot
    dp = Dispatcher()

    def welcome() -> str:
        return (
            f"مرحباً بك في {info['name']}\nDogs Bet\n"
            f"سعر الدولار: {info.get('syp_rate', '—')} ل.س"
        )

    async def send_home(message: Message):
        logo = info.get("logo")
        text = welcome()
        if logo and Path(logo).exists():
            await message.answer_photo(FSInputFile(logo), caption=text, reply_markup=menu())
        else:
            await message.answer(text, reply_markup=menu())

    @dp.message(CommandStart())
    async def on_start(message: Message):
        user = message.from_user.username or str(message.from_user.id)
        player = _player(info, message)
        log_action(info, user, "/start")
        _states.pop((bot_id, message.chat.id), None)
        if player.get("banned"):
            await message.answer(BANNED_TEXT)
            return
        await send_home(message)

    @dp.message()
    async def on_any(message: Message):
        user = message.from_user.username or str(message.from_user.id)
        text = (message.text or "").strip()
        log_action(info, user, text or "رسالة")
        player = _player(info, message)
        if player.get("banned"):  # owner banned this player from the panel's Players page
            _states.pop((bot_id, message.chat.id), None)
            await message.answer(BANNED_TEXT)
            return
        state = _states.get((bot_id, message.chat.id), {})
        step = state.get("step")

        if text in {"إنشاء حساب", "حساباتي", "شحن", "شحن ShamCash", "سحب", "كوبون", "الأرصدة", "الدعم", "/start"}:
            _states.pop((bot_id, message.chat.id), None)
            step = None

        if step == "account_user":
            username = text.strip()
            if not USERNAME_RE.fullmatch(username):
                await message.answer("اسم المستخدم: حروف إنجليزية وأرقام و _ فقط، من 3 إلى 20.")
                return
            if username_taken(info, username):
                await message.answer("هذا الاسم مستخدم. أرسل اسماً آخر.")
                return
            _states.pop((bot_id, message.chat.id), None)
            password = make_site_password()
            ok, platform = await asyncio.to_thread(_register_on_platform, info, username, password)
            if ok is False:  # the site refused: don't hand out credentials that don't work
                await message.answer(f"لم يتم إنشاء الحساب.\n{platform}", reply_markup=menu())
                return
            player["accounts"].append({"username": username, "password": password, "on_site": bool(ok)})
            save_bots(_store)
            await message.answer(
                f"تم إنشاء الحساب\nالمستخدم: {username}\nكلمة المرور: {password}\n{platform}",
                reply_markup=menu(),
            )
            return
        if step == "deposit_amount":
            try:
                amount = _money(text)
            except ValueError:
                await message.answer("اكتب مبلغاً رقمياً.")
                return
            lo, hi = _limits(info)
            if amount < lo or amount > hi:
                await message.answer(f"المبلغ يجب أن يكون بين {lo} و {hi}.")
                return
            _states[(bot_id, message.chat.id)] = {"step": "deposit_tx", "amount": amount}
            await message.answer(_shamcash_text(info, amount))
            return
        if step == "deposit_tx":
            tx_id = text.strip()
            if len(tx_id) < 4 or len(tx_id) > 64:
                await message.answer("رقم العملية غير صحيح. أرسله مرة أخرى.")
                return
            if tx_already_used(tx_id):
                _states.pop((bot_id, message.chat.id), None)
                await message.answer("⚠️ رقم العملية هذا مستخدم من قبل.", reply_markup=menu())
                return
            info.setdefault("bot_deposits", [])
            check = await asyncio.to_thread(verify_shamcash, info, tx_id)
            # Check again right before saving: another request with the same ID may have
            # been saved while we were waiting for ShamCash.
            if tx_already_used(tx_id):
                _states.pop((bot_id, message.chat.id), None)
                await message.answer("⚠️ رقم العملية هذا مستخدم من قبل.", reply_markup=menu())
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
                "status": status,
                "reason": reason,
                "check": check,
                "time": now_local().strftime("%Y-%m-%d %H:%M"),
            }
            info["bot_deposits"].insert(0, row)
            save_bots(_store)
            _states.pop((bot_id, message.chat.id), None)
            if status == "verified":
                await message.answer(
                    f"تم التحقق من العملية.\nالمبلغ: {check.get('amount')} {check.get('currency')}\nبانتظار قبول المالك.",
                    reply_markup=menu(),
                )
            elif status == "mismatch":
                await message.answer(
                    f"⚠️ المبلغ المحوّل أقل من المطلوب ({reason}). سيراجع المالك الطلب.",
                    reply_markup=menu(),
                )
            else:
                await message.answer(
                    "تم حفظ الطلب وسيراجعه المالك.",  # the technical reason is only for the owner's panel
                    reply_markup=menu(),
                )
            return
        if step == "withdraw_amount":
            try:
                amount = _money(text)
            except ValueError:
                await message.answer("اكتب مبلغاً رقمياً.")
                return
            lo = float(info.get("min_withdraw") or 0)
            hi = float(info.get("max_withdraw") or 10**9)
            if amount <= 0 or amount < lo or amount > hi:
                await message.answer(f"مبلغ السحب يجب أن يكون بين {lo} و {hi}.")
                return
            if amount > _money(player.get("balance")):
                _states.pop((bot_id, message.chat.id), None)
                await message.answer(f"رصيدك غير كافٍ. رصيدك: {_money(player.get('balance'))} USD", reply_markup=menu())
                return
            _states[(bot_id, message.chat.id)] = {"step": "withdraw_dest", "amount": amount}
            await message.answer("أرسل رقم حساب ShamCash الذي تريد السحب إليه.")
            return
        if step == "withdraw_dest":
            dest = text.strip()
            if len(dest) < 4:
                await message.answer("أرسل رقم حساب صحيح.")
                return
            _states.pop((bot_id, message.chat.id), None)
            # hold_withdraw re-checks the balance at the moment of saving.
            row, error = hold_withdraw(info, player, _money(state.get("amount")), dest)
            if row is None:
                await message.answer(error, reply_markup=menu())
                return
            save_bots(_store)
            await message.answer(
                f"تم تسجيل طلب السحب #{row['id']}\nالمبلغ: {row['amount']} USD\nالرسوم: {row['fee']} USD\nالصافي: {row['net']} USD\nرصيدك الآن: {player['balance']} USD",
                reply_markup=menu(),
            )
            return
        if step == "coupon":
            _states.pop((bot_id, message.chat.id), None)
            ok, reply = redeem_coupon(info, player, text)
            if ok:
                save_bots(_store)
            await message.answer(reply, reply_markup=menu())
            return
        if step == "support":
            info.setdefault("support", [])
            info["support"].insert(0, {
                "id": uuid.uuid4().hex[:8],
                "player": player["username"],
                "telegram_id": player["telegram_id"],
                "text": text,
                "time": now_local().strftime("%Y-%m-%d %H:%M"),
            })
            save_bots(_store)
            _states.pop((bot_id, message.chat.id), None)
            await message.answer("وصلت رسالتك للدعم.", reply_markup=menu())
            return

        if text == "إنشاء حساب":
            _states[(bot_id, message.chat.id)] = {"step": "account_user"}
            await message.answer("أرسل اسم المستخدم للحساب الجديد (حروف إنجليزية وأرقام، 3-20).")
            return
        if text == "حساباتي":
            if not player["accounts"]:
                await message.answer("لا توجد حسابات. اضغط إنشاء حساب.", reply_markup=menu())
                return
            lines = [f"{a['username']} / {a['password']}" for a in player["accounts"]]
            await message.answer("حساباتك:\n" + "\n".join(lines), reply_markup=menu())
            return
        if text in {"شحن", "شحن ShamCash"}:
            _states[(bot_id, message.chat.id)] = {"step": "deposit_amount"}
            lo, hi = _limits(info)
            await message.answer(f"أرسل مبلغ الشحن بالدولار. الحد {lo} - {hi}.")
            return
        if text == "سحب":
            _states[(bot_id, message.chat.id)] = {"step": "withdraw_amount"}
            await message.answer("أرسل مبلغ السحب بالدولار.")
            return
        if text == "كوبون":
            _states[(bot_id, message.chat.id)] = {"step": "coupon"}
            await message.answer("أرسل كود الكوبون.")
            return
        if text == "الأرصدة":
            await message.answer(
                f"الرصيد المحلي: {player.get('balance', 0)} USD\nسعر الدولار: {info.get('syp_rate', '—')}",
                reply_markup=menu(),
            )
            return
        if text == "الدعم":
            _states[(bot_id, message.chat.id)] = {"step": "support"}
            await message.answer("اكتب رسالة الدعم.")
            return
        await message.answer("اختر من القائمة.", reply_markup=menu())

    async def run():
        try:
            info["status"] = "running"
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

