from datetime import datetime, timedelta
import asyncio
import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlparse

from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import agent, maker, pay, texts
from app.runner import (
    DATA,
    LOCAL_TZ,
    LOGOS,
    OFFERS,
    STATES,
    STORE,
    _money,
    _states as runner_states,
    apply_deposit_bonus,
    archive_bot,
    announce_site_withdraw,
    begin_transfer,
    bind,
    bot_by_number,
    channel_name,
    channel_problem,
    forget_joined,
    close_interrupted_transfers,
    finish,
    load_bots,
    load_deposits,
    load_offers,
    notify,
    now_local,
    notify_owner,
    refund_transfer,
    run_transfer,
    save_bots,
    save_deposits,
    save_offers,
    settle_site_withdraw,
    start_all,
    start_bot,
    stop_bot,
    token_ok,
    tx_already_used,
)

log = logging.getLogger("dogs.panel")

# ── Persistent JSON files (survive restarts; live in the /app/data volume) ─────

SETTINGS_FILE = DATA / "settings.json"
CASHIERS_FILE = DATA / "cashiers.json"
SUBS_FILE = DATA / "sub_owners.json"
SECRET_KEY_FILE = DATA / "secret_key.txt"
OWNER_PASSWORD_FILE = DATA / "owner_password.txt"


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves a half-written file


def _persistent_secret(env_name: str, path: Path, what: str) -> str:
    """Use the env var if set. Otherwise generate a random value ONCE and keep it in the data volume."""
    value = os.getenv(env_name, "").strip()
    if value:
        return value
    if path.exists() and path.read_text(encoding="utf-8").strip():
        return path.read_text(encoding="utf-8").strip()
    value = secrets.token_urlsafe(24)
    path.write_text(value, encoding="utf-8")
    log.warning("%s was not set — generated one and saved it to %s. Set %s in Coolify.", what, path, env_name)
    return value


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${digest}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, _digest = stored.split("$", 2)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


SECRET_KEY = _persistent_secret("SECRET_KEY", SECRET_KEY_FILE, "SECRET_KEY")
OWNER_PASSWORD = _persistent_secret("OWNER_PASSWORD", OWNER_PASSWORD_FILE, "OWNER_PASSWORD")
OWNERS = {"owner": OWNER_PASSWORD}
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1") != "0"  # set COOKIE_SECURE=0 only for local http testing

app = FastAPI(title="Dogs Bet Owner Panel")
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    https_only=COOKIE_SECURE,
    same_site="lax",
    max_age=12 * 3600,
)


@app.middleware("http")
async def same_origin_posts(request: Request, call_next):
    """Block forms posted from other websites (CSRF). Browsers always send Origin on POST."""
    if request.method == "POST":
        origin = request.headers.get("origin") or request.headers.get("referer")
        host = request.headers.get("x-forwarded-host") or request.headers.get("host")
        if origin and urlparse(origin).netloc != host:
            return PlainTextResponse("Forbidden", status_code=403)
    return await call_next(request)


STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def bot_status(status: str | None) -> tuple[str, str]:
    """(Arabic label, pill colour) for a bot's runner status."""
    status = status or "saved"
    if status == "running":
        return "يعمل", "ok"
    if status == "starting":
        return "يبدأ…", "warn"
    if status == "missing token":
        return "التوكن ناقص", "bad"
    if status.startswith("error"):
        return "متوقف بخطأ", "bad"
    return "محفوظ", ""


templates.env.globals["bot_status"] = bot_status
templates.env.globals["maker"] = maker.state
templates.env.globals["pay"] = pay


# Numbers and dates are left-to-right even inside Arabic text. Without <bdi dir="ltr"> the browser
# shows "2026-12-22 05:03" as "05:03 2026-12-22" and moves the $ sign around.

def nps_filter(value) -> Markup:
    return Markup('<bdi dir="ltr">{} NPS</bdi>').format(texts.num(value))


def per_dollar_filter(old_pounds) -> str:
    """The market rate in NPS: 13250 → 132.50"""
    return f"{float(old_pounds or 0) / pay.OLD_PER_NPS:,.2f}"


def num_filter(value) -> str:
    """13250.0 → 13,250 · 40.5 → 40.5"""
    try:
        text = f"{float(value or 0):,.2f}"
    except (TypeError, ValueError):
        return str(value)
    return text.rstrip("0").rstrip(".")


def when_filter(value) -> Markup:
    """Our own times are "YYYY-MM-DD HH:MM" in Syria time; the rate API sends ISO ("2026-01-02T03:04:05Z")."""
    text = str(value or "")
    if len(text) > 16 and text[10] == "T":
        try:
            moment = datetime.fromisoformat(text)
            text = (moment.astimezone(LOCAL_TZ) if moment.tzinfo else moment).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    return Markup('<bdi dir="ltr" class="when">{}</bdi>').format(escape(text))


templates.env.filters.update(nps=nps_filter, per_dollar=per_dollar_filter, num=num_filter, when=when_filter)

RATE_API_URL = os.getenv(
    "SYRIAN_RATE_API_URL",
    "https://aumzkcizwfnvnncggfpq.supabase.co/functions/v1/exchange-rates",
)
RATE_API_KEY = os.getenv("SYRIAN_RATE_API_KEY", "")

DEFAULT_SETTINGS = {
    "syp_rate": 13000,  # old pounds per dollar, as the market writes it; all other money is NPS
    "min_deposit": 50,
    "max_deposit": 133000,
    "min_withdraw": 700,
    "max_withdraw": 133000,
    "withdraw_fee": 15,
    "owner_telegram_id": "",
    "main_bot_token": "",
    "main_bot_username": "",
}
SETTINGS = {**DEFAULT_SETTINGS, **_read_json(SETTINGS_FILE, {})}


def save_settings_file() -> None:
    _write_json(SETTINGS_FILE, SETTINGS)


BOTS = load_bots()
bind(BOTS, SETTINGS)

# Cashiers: {username: {"password_hash": ..., "name": ...}} — only hashes are stored.
CASHIERS: dict[str, dict] = _read_json(CASHIERS_FILE, {})

# Sub-owners: {username: {"password_hash", "can": [...], "created", "reset_at"}}. They see every bot's work and change
# only what the owner ticked. Bots, tokens, ShamCash, the platform login and this list are never theirs.
SUBS: dict[str, dict] = _read_json(SUBS_FILE, {})
PERMISSIONS = {
    "requests": ("قبول الشحن ودفع السحب", "ويرد على رسائل الدعم."),
    "coupons": ("الكوبونات", "يضيف كوبونات ويوقفها ويحذفها. الكوبون يعطي اللاعبين رصيداً حقيقياً."),
    "prices": ("الأسعار والحدود", "يختار سعر البيع أو الشراء، ويغيّر الحدود ورسوم السحب لكل البوتات."),
    "players": ("أرصدة اللاعبين", "يضيف رصيداً أو يخصمه، ويوقف لاعباً."),
}
SUB_NAME = re.compile(r"[A-Za-z0-9_.-]{3,32}")


def _migrate_cashiers() -> None:
    """Older versions kept cashiers only in memory and stored plain passwords inside bots.json."""
    changed = False
    for info in BOTS.values():
        user, plain = info.get("cashier_user"), info.pop("cashier_pass", None)
        if user and plain and user not in CASHIERS:
            CASHIERS[user] = {"password_hash": hash_password(plain), "name": info.get("name", "")}
            changed = True
        elif plain:
            changed = True
    env_cashier = os.getenv("CASHIER_PASSWORD", "").strip()
    if env_cashier:  # optional shared cashier, only if the owner set a password for it
        CASHIERS["cashier"] = {"password_hash": hash_password(env_cashier), "name": "Default cashier"}
        changed = True
    if changed:
        _write_json(CASHIERS_FILE, CASHIERS)
        save_bots(BOTS)


_migrate_cashiers()

MONEY_SETTINGS = ("min_deposit", "max_deposit", "min_withdraw", "max_withdraw")


def _backup_dollar_files() -> None:
    folder = DATA / "backup-dollars"
    folder.mkdir(exist_ok=True)
    for path in (STORE, SETTINGS_FILE, OFFERS, STATES):
        if path.exists() and not (folder / path.name).exists():  # never replace the first copy
            (folder / path.name).write_bytes(path.read_bytes())


def _limits_to_nps(target: dict, rate: float) -> None:
    """The first defaults (50, 133,000, 700) were pound numbers from the start; only limits somebody chose are dollars."""
    if all(float(target.get(key, DEFAULT_SETTINGS[key])) == DEFAULT_SETTINGS[key] for key in MONEY_SETTINGS):
        return
    for key in MONEY_SETTINGS:
        if key in target:
            target[key] = round(float(target[key]) * rate, 2)


def _bot_to_nps(info: dict, rate: float) -> None:
    def convert(row: dict, *keys: str) -> None:
        for key in keys:
            if row.get(key) is not None:
                row[key] = round(float(row[key]) * rate, 2)

    for player in (info.get("players") or {}).values():
        convert(player, "balance")
    for row in info.get("bot_deposits") or []:
        convert(row, "amount", "credit_usd", "credited", "bonus")
        if "credit_usd" in row:
            row["credit"] = row.pop("credit_usd")
        row.setdefault("method", "shamcash")
    for row in info.get("withdraws") or []:
        convert(row, "amount", "fee", "net")
        if row.get("fee") is not None and row.get("net") is not None:
            row["net"] = round(row["amount"] - row["fee"], 2)
        row.setdefault("method", "shamcash")
    for row in info.get("transfers") or []:
        convert(row, "amount", "fee")
        if row.get("site_currency") == "NPS" and row.get("site_amount") and info.get("agent_currency") == "NPS100":
            row["amount"] = row["site_amount"]  # what really moved, at the rate of that day
    for row in info.get("adjustments") or []:
        convert(row, "amount")
    _limits_to_nps(info, rate)
    for key, state in list(runner_states.items()):
        if key.startswith(f"{info.get('id')}:") and state.get("unit") != "NPS":
            state["unit"] = "NPS"
            if str(state.get("step")).startswith("withdraw"):
                runner_states.pop(key)  # shown in dollars: the player starts it again
            else:
                convert(state, "amount")
                state["paying"] = {"method": "shamcash"}
    info["unit"] = "NPS"


def _move_to_nps() -> None:
    """Once per file: everything was counted in dollars before. Each part is marked, so a crash in between is safe."""
    old_bots = [info for info in BOTS.values() if info.get("unit") != "NPS"]
    offers = load_offers()
    old_offers = [o for o in offers if o.get("kind") == "fixed" and o.get("unit") != "NPS"]
    old_settings = SETTINGS.get("unit") != "NPS"
    if not (old_bots or old_offers or old_settings):
        return
    rate = pay.nps_per_dollar(SETTINGS) or DEFAULT_SETTINGS["syp_rate"] / pay.OLD_PER_NPS
    if old_bots or old_offers or SETTINGS_FILE.exists():
        _backup_dollar_files()
    if old_offers:
        for offer in old_offers:
            offer.update(value=round(float(offer.get("value") or 0) * rate, 2), unit="NPS")
        save_offers(offers)
    if old_bots:
        for info in old_bots:
            _bot_to_nps(info, rate)
        _write_json(STATES, runner_states)
        save_bots(BOTS)
        log.warning("Counted in dollars before, now in NPS at %s per dollar: %s bots", rate, len(old_bots))
    if old_settings:
        if SETTINGS_FILE.exists():
            _limits_to_nps(SETTINGS, rate)
        SETTINGS["unit"] = "NPS"
        save_settings_file()


def _shamcash_per_bot() -> None:
    """For a while one ShamCash account served every bot. Give each bot its own copy, or the account it had before that."""
    shared = {key: SETTINGS.get(key) or "" for key in (*pay.SHAMCASH, "shamcash_api_key")}
    before = [info for info in BOTS.values() if "old_shamcash" in info]
    if not BOTS or not any(shared.values()) and not before:
        return
    for info in BOTS.values():
        own = info.pop("old_shamcash", None)
        if not pay.accounts(info, "shamcash"):
            info.update(dict(zip(pay.SHAMCASH, [*own, "", "", ""])) if own else {key: shared[key] for key in pay.SHAMCASH})
        if not info.get("shamcash_api_key"):
            info["shamcash_api_key"] = shared["shamcash_api_key"]
    save_bots(BOTS)  # first: a crash here must not lose the only copy
    for key in shared:
        SETTINGS.pop(key, None)
    save_settings_file()


_move_to_nps()
_shamcash_per_bot()

APPROVABLE = ("pending", "verified", "mismatch")  # bot deposit statuses the owner can still decide
MAX_LOGO_BYTES = 2 * 1024 * 1024

# ── Login throttling: 5 wrong tries per IP in 15 minutes → locked for the rest of the window ──

_FAILS: dict[str, list[float]] = {}
_FAIL_WINDOW = 15 * 60
_FAIL_LIMIT = 5


def _client_ip(request: Request) -> str:
    # The LAST entry is the one added by our own proxy (Coolify/Traefik); earlier ones can be faked.
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[-1].strip() if fwd else (request.client.host if request.client else "?")


def _locked(ip: str) -> bool:
    now = time.monotonic()
    _FAILS[ip] = [t for t in _FAILS.get(ip, []) if now - t < _FAIL_WINDOW]
    return len(_FAILS[ip]) >= _FAIL_LIMIT


def get_user(request: Request):
    return request.session.get("user")


def role_of(user: str | None) -> str | None:
    if user in OWNERS:
        return "owner"
    if user in CASHIERS:
        return "cashier"
    if user in SUBS:
        return "sub"
    return None


def can(user: str | None, permission: str) -> bool:
    """May this person change it? A cashier works on their own bots only (see require_bot): requests always, and
    coupons when the owner allows it."""
    role = role_of(user)
    if role == "sub":
        return permission in SUBS[user].get("can", [])
    if role == "cashier" and permission == "coupons":  # without a bot the coupon would have nowhere to work
        return "coupons" in CASHIERS[user].get("can", []) and bool(bots_of(user))
    return role == "owner" or (role == "cashier" and permission == "requests")


def require_login(request: Request):
    user = get_user(request)
    if not user or not role_of(user):
        return None
    # A password reset signs the person out everywhere.
    account = CASHIERS.get(user) or SUBS.get(user) or {}
    if request.session.get("at", 0) < account.get("reset_at", 0):
        return None
    return user


def require_owner(request: Request):
    user = require_login(request)
    return user if user and role_of(user) == "owner" else None


def require_manager(request: Request):
    """The owner or a sub-owner: may look at the work of every bot."""
    user = require_login(request)
    return user if user and role_of(user) in ("owner", "sub") else None


def require_can(request: Request, permission: str):
    """The owner, or a sub-owner with this permission. Never a cashier."""
    user = require_manager(request)
    return user if user and can(user, permission) else None


def bots_of(user: str | None) -> list[dict]:
    """The owner and sub-owners see every bot, a cashier only the bots they are the cashier of."""
    role = role_of(user)
    if role in ("owner", "sub"):
        return list(BOTS.values())
    return [bot for bot in BOTS.values() if role == "cashier" and bot.get("cashier_user") == user]


def cashier_choices() -> list[tuple[str, list[str]]]:
    """Every cashier with the names of their bots, for the owner to pick from."""
    return [(user, [bot.get("name", "") for bot in BOTS.values() if bot.get("cashier_user") == user]) for user in CASHIERS]


def _drop_idle_cashier(user: str | None) -> None:
    """A cashier without any bot loses the account, unless a bot for them is being created right now."""
    if user in CASHIERS and not maker.cashier_reserved(user) and not any(b.get("cashier_user") == user for b in BOTS.values()):
        CASHIERS.pop(user)
        _write_json(CASHIERS_FILE, CASHIERS)


def require_bot(request: Request, bot_id: str) -> tuple[str | None, dict | None]:
    """(user, bot) if this person may handle the bot's requests, else (None, None)."""
    user = require_login(request)
    info = BOTS.get(bot_id)
    if user and info and can(user, "requests") and any(bot is info for bot in bots_of(user)):
        return user, info
    return None, None


def _today() -> str:
    return now_local().strftime("%Y-%m-%d")


MANUAL_CURRENCIES = {"NPS": "NPS", "USD": "USD", "USDT": "USDT", "SYP": "ليرة قديمة"}


def _nps(amount, currency: str | None) -> float:
    """Manual deposits keep the currency they were paid in; dashboards add everything up in NPS."""
    value, code = float(amount or 0), (currency or "USD").upper()  # the oldest rows have no currency: dollars
    if code == "SYP":
        return value / pay.OLD_PER_NPS
    return value if code == "NPS" else value * pay.nps_per_dollar(SETTINGS)


def _token_in_use(token: str, except_bot: str = "") -> bool:
    """The part before ":" is the Telegram bot itself. Two copies of one bot would steal each other's messages."""
    number = token.strip().split(":")[0]
    if number and number == str(SETTINGS.get("main_bot_token") or "").split(":")[0]:
        return True
    return bool(number) and any(
        str(bot.get("token") or "").split(":")[0] == number for bot_id, bot in BOTS.items() if bot_id != except_bot
    )


def _limits_ok(lo_dep: float, hi_dep: float, lo_wd: float, hi_wd: float, fee: float) -> bool:
    """Finite, positive, min ≤ max, and a fee between 0 and 100%."""
    values = (lo_dep, hi_dep, lo_wd, hi_wd, fee)
    return (all(math.isfinite(v) for v in values) and 0 <= lo_dep <= hi_dep and 0 <= lo_wd <= hi_wd
            and hi_dep > 0 and hi_wd > 0 and 0 <= fee <= 100)


def _safe_next(target: str, fallback: str) -> str:
    """Only allow redirects back to our own pages."""
    return target if target.startswith("/") and not target.startswith("//") else fallback


def _bot_deposits_of(user: str | None):
    for bot in bots_of(user):
        for row in bot.get("bot_deposits") or []:
            yield bot, row


def _withdraws_of(user: str | None):
    for bot in bots_of(user):
        for row in bot.get("withdraws") or []:
            if row.get("id"):  # very old rows (before the fix) had no id and can't be acted on
                yield bot, row


def _waiting_support(user: str | None) -> int:
    return sum(1 for bot in bots_of(user) for m in bot.get("support") or [] if m.get("id") and not m.get("reply"))


def nav_counts(user: str | None) -> dict:
    """What waits for this person's decision."""
    deps = sum(1 for _, r in _bot_deposits_of(user) if r.get("status") in APPROVABLE)
    if role_of(user) in ("owner", "sub"):
        deps += sum(1 for r in load_deposits() if r.get("status") == "pending")
    return {"deposits": deps, "withdraws": sum(1 for _, r in _withdraws_of(user) if r.get("status") == "pending"),
            "support": _waiting_support(user)}


def page(request: Request, name: str, active: str, status_code: int = 200, **extra):
    user = require_login(request)
    role = role_of(user)
    ctx = {
        "request": request,
        "user": user,
        "role": role,
        "is_owner": role == "owner",
        "is_manager": role in ("owner", "sub"),
        "can": {key: can(user, key) for key in PERMISSIONS},
        "has_bot": bool(bots_of(user)),
        "active": active,
        "counts": nav_counts(user) if role else {"deposits": 0, "withdraws": 0, "support": 0},
        "rate": SETTINGS.get("syp_rate"),  # old pounds; templates show it with |per_dollar
        "first_bot": next(iter(BOTS), None),  # the guided tour opens this bot's page
    }
    ctx.update(extra)
    return templates.TemplateResponse(name, ctx, status_code=status_code)


def _error_page(request: Request, status_code: int, title: str, text: str):
    return page(request, "error.html", "", status_code=status_code, title=title, text=text)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return _error_page(request, 404, "الصفحة غير موجودة", "الرابط خاطئ أو أن الصفحة حُذفت.")
    return PlainTextResponse(str(exc.detail), status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def form_error(request: Request, exc: RequestValidationError):
    return _error_page(request, 422, "بيانات غير صحيحة", "أحد الحقول فارغ أو يحتوي قيمة غير صحيحة. ارجع وحاول مرة أخرى.")


def owner_dashboard() -> dict:
    today = _today()
    dep_today = dep_today_n = wd_today = 0.0
    pending: list[dict] = []
    days = {}
    for i in range(6, -1, -1):
        day = (now_local() - timedelta(days=i)).strftime("%Y-%m-%d")
        days[day] = 0.0

    decided: dict[str, dict] = {}  # what each cashier approved and paid today

    def add_decided(row: dict, key: str, value) -> None:
        name = row.get("by")
        if name and role_of(name) != "owner":
            sums = decided.setdefault(name, {"approved": 0.0, "paid": 0.0})
            sums[key] += float(value or 0)

    per_bot = []
    for bot in BOTS.values():
        b_today = b_pend_d = b_pend_w = 0
        for row in bot.get("bot_deposits") or []:
            when = str(row.get("approved_at") or row.get("time") or "")
            if row.get("status") == "approved":
                credit = float(row.get("credited", row.get("amount")) or 0)
                if when.startswith(today):
                    dep_today += credit
                    dep_today_n += 1
                    b_today += credit
                    add_decided(row, "approved", credit)
                if when[:10] in days:
                    days[when[:10]] += credit
            elif row.get("status") in APPROVABLE:
                b_pend_d += 1
                pending.append({"kind": "deposit", "bot": bot, "row": row, "time": row.get("time", "")})
        for row in bot.get("withdraws") or []:
            if not row.get("id"):
                continue
            if row.get("status") == "pending":
                b_pend_w += 1
                pending.append({"kind": "withdraw", "bot": bot, "row": row, "time": row.get("time", "")})
            elif row.get("status") == "paid" and str(row.get("decided_at") or "").startswith(today):
                wd_today += float(row.get("net") or 0)
                add_decided(row, "paid", row.get("net"))
        players = (bot.get("players") or {}).values()
        per_bot.append({
            "bot": bot,
            "players": len(players),
            "no_pay": not pay.offered(bot),
            "balances": round(sum(float(p.get("balance") or 0) for p in players), 2),
            "today": round(b_today, 2),
            "pending_d": b_pend_d,
            "pending_w": b_pend_w,
            "unclear": sum(1 for t in bot.get("transfers") or [] if t.get("status") == "unclear"),
            "support": sum(1 for m in bot.get("support") or [] if m.get("id") and not m.get("reply")),
        })

    cashiers = {name: {"name": name, "count": 0, "sum": 0.0, "pending": 0} for name in [*CASHIERS, *decided]}
    for row in load_deposits():
        c = cashiers.setdefault(row.get("cashier") or "—", {"name": row.get("cashier") or "—", "count": 0, "sum": 0.0, "pending": 0})
        if row.get("status") == "pending":
            c["pending"] += 1
            pending.append({"kind": "manual", "bot": None, "row": row, "time": row.get("time", "")})
        elif row.get("status") == "approved":
            when = str(row.get("approved_at") or row.get("time") or "")
            value = _nps(row.get("amount"), row.get("currency"))
            if when.startswith(today):
                c["count"] += 1
                c["sum"] += value
                dep_today += value
                dep_today_n += 1
            if when[:10] in days:
                days[when[:10]] += value

    for name, row in cashiers.items():
        row.update({k: round(v, 2) for k, v in decided.get(name, {"approved": 0.0, "paid": 0.0}).items()})
    pending.sort(key=lambda item: item["time"], reverse=True)
    peak = max(days.values()) or 1
    chart = [{"day": d[5:], "value": round(v, 2), "pct": round(v / peak * 100)} for d, v in days.items()]
    return {
        "dep_today": round(dep_today, 2),
        "dep_today_n": int(dep_today_n),
        "wd_today": round(wd_today, 2),
        "pending_total": len(pending),
        "pending": pending[:8],
        "players": sum(b["players"] for b in per_bot),
        "balances": round(sum(b["balances"] for b in per_bot), 2),
        "per_bot": per_bot,
        "cashiers": sorted(cashiers.values(), key=lambda c: -(c["approved"] + c["paid"] + c["sum"])),
        "chart": chart,
        "week_total": round(sum(days.values()), 2),
    }


def cashier_dashboard(user: str) -> dict:
    today = _today()
    rows = [r for r in load_deposits() if r.get("cashier") == user]
    today_rows = [r for r in rows if str(r.get("time", "")).startswith(today)]
    return {
        "today_n": len(today_rows),
        "today_sum": round(sum(_nps(r.get("amount"), r.get("currency")) for r in today_rows), 2),
        "pending": sum(1 for r in rows if r.get("status") == "pending"),
        "recent": rows[:6],
    }


def apply_rate(data: dict, side: str = "sell") -> float:
    value = float(data["buy"] if side == "buy" else data["sell"])
    SETTINGS["syp_rate"] = value
    SETTINGS["rate_buy"] = float(data["buy"])
    SETTINGS["rate_sell"] = float(data["sell"])
    SETTINGS["rate_side"] = side
    SETTINGS["rate_updated"] = data.get("timestamp") or ""
    save_settings_file()
    for info in BOTS.values():
        info["syp_rate"] = value
        info["rate_buy"] = SETTINGS["rate_buy"]
        info["rate_sell"] = SETTINGS["rate_sell"]
    save_bots(BOTS)
    return value


@app.on_event("startup")
async def startup():
    async def boot():
        try:
            BOTS.clear()
            BOTS.update(load_bots())
            bind(BOTS)
        except Exception:
            log.exception("Could not load bots")
        # Picked now: an approval made while the bots are still starting is not an interrupted one.
        interrupted = [t for i in BOTS.values() for t in i.get("transfers") or [] if t.get("status") == "sending"]
        try:
            data = await asyncio.to_thread(fetch_market_rate)
            apply_rate(data, SETTINGS.get("rate_side") or "sell")
        except Exception as exc:
            log.warning("Rate refresh failed: %s", exc)
        try:
            await start_all(BOTS)
        except Exception:
            log.exception("Could not start bots")
        maker.load()
        await start_maker()
        try:
            await close_interrupted_transfers(interrupted)
        except Exception:
            log.exception("Could not close interrupted transfers")
        while True:
            await asyncio.sleep(300)
            try:
                data = await asyncio.to_thread(fetch_market_rate)
                apply_rate(data, SETTINGS.get("rate_side") or "sell")
            except Exception as exc:
                log.warning("Rate refresh failed: %s", exc)

    asyncio.create_task(boot())


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = require_login(request)
    if not user:
        return RedirectResponse("/login")
    if role_of(user) in ("owner", "sub"):
        return page(request, "dashboard.html", "home", settings=SETTINGS, d=owner_dashboard())
    return page(request, "dashboard.html", "home", settings=SETTINGS, cd=cashier_dashboard(user), my_bots=bots_of(user))


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    ip = _client_ip(request)
    if _locked(ip):
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "محاولات كثيرة. حاول بعد 15 دقيقة."}, status_code=429
        )
    username = username.strip()
    ok = False
    if username in OWNERS:
        ok = hmac.compare_digest(OWNERS[username].encode(), password.encode())
    elif username in CASHIERS:
        ok = check_password(password, CASHIERS[username].get("password_hash", ""))
    elif username in SUBS:
        ok = check_password(password, SUBS[username].get("password_hash", ""))
    if ok:
        _FAILS.pop(ip, None)
        request.session.clear()
        request.session["user"] = username
        request.session["at"] = time.time()
        return RedirectResponse("/", status_code=303)
    _FAILS.setdefault(ip, []).append(time.monotonic())
    return templates.TemplateResponse("login.html", {"request": request, "error": "خطأ في البيانات"}, status_code=401)


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login")


@app.get("/bots", response_class=HTMLResponse)
async def bots_page(request: Request):
    if not require_manager(request):
        return RedirectResponse("/")
    return page(request, "bots.html", "bots", bots=list(BOTS.values()))


@app.get("/bots/new", response_class=HTMLResponse)
async def new_bot_page(request: Request):
    if not require_owner(request):
        return RedirectResponse("/")
    return page(request, "new_bot.html", "bots", auto=bool(SETTINGS.get("main_bot_token")), cashiers=cashier_choices())


@app.post("/bots/new")
async def create_bot(
    request: Request,
    name: str = Form(...),
    token: str = Form(""),
    cashier_user: str = Form(""),
    cashier_pass: str = Form(""),
    generate: str = Form(""),
    same_cashier: str = Form(""),
):
    if not require_owner(request):
        return RedirectResponse("/")
    bot_id = secrets.token_hex(4)
    cashier_user = cashier_user.strip()
    same_cashier = same_cashier.strip()  # one of the cashiers we already have, who gets this bot too
    if generate or not cashier_user:
        cashier_user = f"cashier_{bot_id[:4]}"
        cashier_pass = secrets.token_urlsafe(9)
    typed = {"name": name, "cashier_user": "" if generate else cashier_user, "same_cashier": same_cashier}

    def again(error: str):
        return page(request, "new_bot.html", "bots", form=typed, auto=bool(SETTINGS.get("main_bot_token")),
                    cashiers=cashier_choices(), error=error)

    token = token.strip()
    auto = not token and bool(SETTINGS.get("main_bot_token"))
    if auto and not maker.ready():
        return again("البوت الرئيسي لا يتصل بتيليجرام الآن. انتظر دقيقة وحاول مرة أخرى، أو الصق التوكن بنفسك.")
    if token and not token_ok(token):
        return again("التوكن غير صحيح. انسخه كاملاً من @BotFather، مثل 123456:ABC-xyz")
    if _token_in_use(token):
        return again("هذا التوكن مستخدم في بوت آخر.")
    if same_cashier:
        if same_cashier not in CASHIERS:
            return again("هذا الكاشير لم يعد موجوداً. اختر غيره أو أنشئ كاشيراً جديداً.")
        cashier_user, cashier_pass = same_cashier, ""
    elif role_of(cashier_user) or maker.cashier_reserved(cashier_user):
        return again("اسم الكاشير مستخدم أو محجوز. لإعطاء البوت لكاشير موجود اختره من القائمة.")
    elif len(cashier_pass) < 8:
        return again("كلمة مرور الكاشير 8 أحرف على الأقل")
    fields = {
        "id": bot_id,
        "name": name,
        "cashier_user": cashier_user,
        "password_hash": CASHIERS[same_cashier]["password_hash"] if same_cashier else hash_password(cashier_pass),
        "same_cashier": bool(same_cashier),
    }
    if auto:  # Telegram creates it through the main bot; add_bot() runs when the token arrives
        return RedirectResponse(f"/bots/auto/{maker.open_request(fields, cashier_pass)}", status_code=303)
    await add_bot(fields, token)
    if same_cashier:  # they keep the password they have
        return RedirectResponse(f"/bots/{bot_id}?created=same", status_code=303)
    # Shown ONCE on the next page; only the hash is kept.
    request.session["new_cashier"] = {"user": cashier_user, "password": cashier_pass}
    return RedirectResponse(f"/bots/{bot_id}", status_code=303)


async def add_bot(fields: dict, token: str) -> None:
    """Save the bot and its cashier, then start it. Calling it again for the same bot changes nothing."""
    if bot_by_number(token.split(":")[0]):
        return
    bot_id, user = fields["id"], fields["cashier_user"]
    same = fields.get("same_cashier") and user in CASHIERS  # the owner chose a cashier who already works here
    if not same and (user in SUBS or user in CASHIERS and CASHIERS[user].get("password_hash") != fields["password_hash"]):  # taken while Telegram was creating the bot: never replace someone's password
        user = fields["cashier_user"] = f"{user}_{bot_id[:4]}"
    if not same:
        CASHIERS[user] = {**CASHIERS.get(user, {}), "password_hash": fields["password_hash"], "name": fields["name"]}
        _write_json(CASHIERS_FILE, CASHIERS)
    BOTS[bot_id] = {
        "id": bot_id,
        "name": fields["name"],
        "token": token,
        "tg_name": fields.get("tg_name") or "",
        "cashier_user": user,
        "created": now_local().strftime("%Y-%m-%d %H:%M"),
        "status": "starting",
        "logo": "",
        "unit": "NPS",
        "syp_rate": SETTINGS["syp_rate"],
        "min_deposit": SETTINGS["min_deposit"],
        "max_deposit": SETTINGS["max_deposit"],
        "min_withdraw": SETTINGS["min_withdraw"],
        "max_withdraw": SETTINGS["max_withdraw"],
        "withdraw_fee": SETTINGS["withdraw_fee"],
        "actions": [],
    }
    save_bots(BOTS)
    try:
        await start_bot(bot_id, BOTS[bot_id])
    except Exception as exc:  # it is saved; the owner sees the error on its page and can restart it
        BOTS[bot_id]["status"] = f"error: {exc}"
        log.exception("Could not start bot %s", bot_id)
    save_bots(BOTS)


# ── Bots created by Telegram through the main bot (app/maker.py) ──


async def start_maker() -> None:
    await maker.start(SETTINGS.get("main_bot_token") or "", SETTINGS.get("main_bot_username") or "", add_bot)


@app.post("/bots/main")
async def save_main_bot(request: Request, token: str = Form("")):
    if not require_owner(request):
        return RedirectResponse("/")

    def back(result: str):
        return RedirectResponse(f"/bots?main={result}#main-bot", status_code=303)

    token = token.strip()
    if not token or not token_ok(token):
        return back("bad")
    if bot_by_number(token.split(":")[0]):  # players' bots read their own messages; two readers would clash
        return back("used")
    try:
        username = await maker.check(token)
    except maker.ApiError as exc:
        return back({401: "bad", 404: "bad", 1000: "off"}.get(exc.code, "net"))
    SETTINGS.update(main_bot_token=token, main_bot_username=username)
    save_settings_file()
    await start_maker()
    return back("ok")


@app.post("/bots/main/remove")
async def remove_main_bot(request: Request):
    if not require_owner(request):
        return RedirectResponse("/")
    SETTINGS.update(main_bot_token="", main_bot_username="")
    save_settings_file()
    await maker.stop()
    return RedirectResponse("/bots?main=removed#main-bot", status_code=303)


@app.get("/bots/auto/{code}", response_class=HTMLResponse)
async def auto_bot_page(request: Request, code: str):
    if not require_owner(request):
        return RedirectResponse("/")
    req = maker.get(code)
    if not req:
        return RedirectResponse("/bots?main=expired")
    if req.get("done"):
        password = maker.take_password(code)
        if password:  # shown ONCE on the next page
            request.session["new_cashier"] = {"user": req["cashier_user"], "password": password}
        bot_id = bot_by_number(req["tg_id"])
        created = "same" if req.get("same_cashier") else "1"
        return RedirectResponse(f"/bots/{bot_id}?created={created}" if bot_id else "/bots", status_code=303)
    return page(request, "auto_bot.html", "bots", req=req, code=code, step=_auto_step(req),
                link=f"https://t.me/{SETTINGS['main_bot_username']}?start={code}")


def _auto_step(req: dict | None) -> str:
    if not req:
        return "gone"
    if req.get("done"):
        return "done"
    if req.get("tg_id"):
        return "retry" if req.get("error") else "token"
    return "opened" if req.get("user") else "wait"


@app.get("/bots/auto/{code}/status")
async def auto_bot_status(request: Request, code: str):
    if not require_owner(request):
        return JSONResponse({"step": "gone"}, status_code=403)
    return JSONResponse({"step": _auto_step(maker.get(code))})


@app.post("/bots/auto/{code}/cancel")
async def cancel_auto_bot(request: Request, code: str):
    if not require_owner(request):
        return RedirectResponse("/")
    if not maker.cancel(code) and maker.get(code):
        return RedirectResponse(f"/bots/auto/{code}", status_code=303)
    return RedirectResponse("/bots", status_code=303)


@app.post("/bots/{bot_id}/logo")
async def upload_logo(request: Request, bot_id: str, logo: UploadFile = File(...)):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    data = await logo.read(MAX_LOGO_BYTES + 1)
    is_jpeg = data[:3] == bytes([0xFF, 0xD8, 0xFF])
    is_png = data[:8] == bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    if len(data) > MAX_LOGO_BYTES or not (is_jpeg or is_png):
        return RedirectResponse(f"/bots/{bot_id}?logo_err=1", status_code=303)
    path = LOGOS / f"{bot_id}.jpg"
    path.write_bytes(data)
    info["logo"] = str(path)
    save_bots(BOTS)
    await start_bot(bot_id, info)
    save_bots(BOTS)
    return RedirectResponse("/bots?logo=1", status_code=303)


@app.get("/bots/{bot_id}", response_class=HTMLResponse)
async def bot_page(request: Request, bot_id: str):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    info.setdefault("actions", [])
    info.setdefault("syp_rate", SETTINGS["syp_rate"])
    info.setdefault("min_deposit", SETTINGS["min_deposit"])
    info.setdefault("max_deposit", SETTINGS["max_deposit"])
    info.setdefault("min_withdraw", SETTINGS["min_withdraw"])
    info.setdefault("max_withdraw", SETTINGS["max_withdraw"])
    info.setdefault("withdraw_fee", SETTINGS["withdraw_fee"])
    new_cashier = request.session.pop("new_cashier", None)
    owed = sum(float(p.get("balance") or 0) for p in (info.get("players") or {}).values())
    return page(request, "bot.html", "bots", bot=info, new_cashier=new_cashier, settings=SETTINGS, cashiers=cashier_choices(),
                cashier_can=CASHIERS[info["cashier_user"]].get("can", []) if info.get("cashier_user") in CASHIERS else None,
                agent_test=request.session.pop("agent_test", None), agent_ready=agent.configured(info), owed=round(owed, 2))


@app.post("/bots/{bot_id}/settings")
async def save_bot_settings(
    request: Request,
    bot_id: str,
    agent_base_url: str = Form(""),
    agent_username: str = Form(""),
    agent_password: str = Form(""),
    agent_currency: str = Form(""),
    min_deposit: float = Form(50),
    max_deposit: float = Form(133000),
    min_withdraw: float = Form(700),
    max_withdraw: float = Form(133000),
    withdraw_fee: float = Form(15),
    auto_transfer: str = Form(""),
    then: str = Form(""),
):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    if not _limits_ok(min_deposit, max_deposit, min_withdraw, max_withdraw, withdraw_fee):
        return RedirectResponse(f"/bots/{bot_id}?bad=1", status_code=303)
    info.update({
        "agent_base_url": agent.clean_url(agent_base_url),
        "agent_username": agent_username.strip(),
        "auto_transfer": bool(auto_transfer),
        "syp_rate": SETTINGS["syp_rate"],
        "min_deposit": min_deposit,
        "max_deposit": max_deposit,
        "min_withdraw": min_withdraw,
        "max_withdraw": max_withdraw,
        "withdraw_fee": withdraw_fee,
    })
    # Secret fields are never sent back to the browser; an empty box means "keep the current one".
    if agent_currency in agent.CURRENCIES:
        info["agent_currency"] = agent_currency
    if agent_password.strip():
        info["agent_password"] = agent_password.strip()
    save_bots(BOTS)
    if then == "test":  # one button saves and tests, so what was just typed is what gets tested
        request.session["agent_test"] = await _test_agent(info)
        return RedirectResponse(f"/bots/{bot_id}?saved=1#agent", status_code=303)
    return RedirectResponse(f"/bots/{bot_id}?saved=1", status_code=303)


@app.post("/bots/{bot_id}/pay")
async def save_bot_pay(
    request: Request,
    bot_id: str,
    shamcash_secret1: str = Form(""),
    shamcash_secret2: str = Form(""),
    shamcash_secret3: str = Form(""),
    shamcash_api_key: str = Form(""),
    shamcash_unit: str = Form(""),
    syriatel_account: str = Form(""),
    whish_account: str = Form(""),
    usdt_address: str = Form(""),
    usdt_network: str = Form("TRC20"),
):
    """Where this bot's players pay. An empty account hides the method."""
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    address = usdt_address.strip()
    if usdt_network not in pay.USDT_NETWORKS or address and not pay.usdt_address_ok(usdt_network, address):
        return RedirectResponse(f"/bots/{bot_id}?pay_err=1#pay", status_code=303)  # a wrong address loses the money
    info.update({
        "shamcash_secret1": shamcash_secret1.strip(),
        "shamcash_secret2": shamcash_secret2.strip(),
        "shamcash_secret3": shamcash_secret3.strip(),
        "shamcash_unit": shamcash_unit if shamcash_unit in ("NPS", "OLD") else "",
        "syriatel_account": syriatel_account.strip(),
        "whish_account": whish_account.strip(),
        "usdt_address": address,
        "usdt_network": usdt_network,
    })
    if shamcash_api_key.strip():  # never sent back to the browser; empty means "keep the current one"
        info["shamcash_api_key"] = shamcash_api_key.strip()
    save_bots(BOTS)
    return RedirectResponse(f"/bots/{bot_id}?pay_ok=1#pay", status_code=303)


@app.post("/bots/{bot_id}/channels")
async def save_bot_channels(request: Request, bot_id: str, channel1: str = Form(""), channel2: str = Form("")):
    """Channels a player must join before using the bot. Both empty = no condition."""
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    names: list[str] = []
    problem = ""
    for typed in filter(None, (channel1.strip(), channel2.strip())):
        name = channel_name(typed)
        problem = await channel_problem(bot_id, name) if name else "اكتب معرّف القناة العامة مثل @wolf، أو رابطها t.me/wolf"
        if problem:  # saving a channel we can't check would be a condition that does nothing
            return RedirectResponse(f"/bots/{bot_id}?ch_err={quote(problem)}#channels", status_code=303)
        if name.lower() not in (other.lower() for other in names):
            names.append(name)
    info["channel1"], info["channel2"] = [*names, "", ""][:2]
    forget_joined(bot_id)
    save_bots(BOTS)
    return RedirectResponse(f"/bots/{bot_id}?ch_ok=1#channels", status_code=303)


@app.post("/bots/{bot_id}/identity")
async def save_bot_identity(request: Request, bot_id: str, name: str = Form(""), token: str = Form("")):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    name, token = name.strip()[:64], token.strip()  # 64 is Telegram's limit for a bot name
    if token and (not token_ok(token) or _token_in_use(token, bot_id)):
        return RedirectResponse(f"/bots/{bot_id}?token_err=1#manage", status_code=303)
    if name:
        info["name"] = name
    if token:  # an empty box means "keep the current one"
        if token != info.get("token"):
            info["tg_name"] = ""  # another bot: its link comes when it starts
        info["token"] = token
    await start_bot(bot_id, info)
    save_bots(BOTS)
    return RedirectResponse(f"/bots/{bot_id}?saved=1", status_code=303)


@app.post("/bots/{bot_id}/restart")
async def restart_bot(request: Request, bot_id: str):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    await start_bot(bot_id, info)
    save_bots(BOTS)
    return RedirectResponse(f"/bots/{bot_id}?restarted=1", status_code=303)


@app.post("/bots/{bot_id}/cashier/reset")
async def reset_cashier(request: Request, bot_id: str):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    user = info.get("cashier_user") or f"cashier_{bot_id[:4]}"
    password = secrets.token_urlsafe(9)
    info["cashier_user"] = user
    CASHIERS[user] = {**CASHIERS.get(user, {"name": info.get("name", "")}),
                      "password_hash": hash_password(password), "reset_at": time.time()}
    _write_json(CASHIERS_FILE, CASHIERS)
    save_bots(BOTS)
    request.session["new_cashier"] = {"user": user, "password": password}  # shown once
    return RedirectResponse(f"/bots/{bot_id}", status_code=303)


@app.post("/bots/{bot_id}/cashier/move")
async def move_bot(request: Request, bot_id: str, cashier: str = Form("")):
    """Give the bot to another cashier, who may have other bots too. "new" creates one."""
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    before = info.get("cashier_user")
    if cashier == "new":
        cashier, password = f"cashier_{secrets.token_hex(3)}", secrets.token_urlsafe(9)
        CASHIERS[cashier] = {"password_hash": hash_password(password), "name": info.get("name", "")}
        _write_json(CASHIERS_FILE, CASHIERS)
        request.session["new_cashier"] = {"user": cashier, "password": password}  # shown once
    elif cashier not in CASHIERS:
        return RedirectResponse(f"/bots/{bot_id}?cashier_err=1#manage", status_code=303)
    if cashier != before:
        info["cashier_user"] = cashier
        save_bots(BOTS)
        _drop_idle_cashier(before)
    return RedirectResponse(f"/bots/{bot_id}?moved=1", status_code=303)


@app.post("/bots/{bot_id}/cashier/can")
async def save_cashier_can(request: Request, bot_id: str, coupons: str = Form("")):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    if info.get("cashier_user") in CASHIERS:
        CASHIERS[info["cashier_user"]]["can"] = ["coupons"] if coupons else []
        _write_json(CASHIERS_FILE, CASHIERS)
    return RedirectResponse(f"/bots/{bot_id}?saved=1#manage", status_code=303)


@app.post("/bots/{bot_id}/delete")
async def delete_bot(request: Request, bot_id: str, confirm_name: str = Form("")):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    if confirm_name.strip() != str(info.get("name") or "").strip():
        return RedirectResponse(f"/bots/{bot_id}?del_err=1#manage", status_code=303)
    archive_bot(info)  # first: if this fails, nothing has been removed yet
    BOTS.pop(bot_id, None)
    save_bots(BOTS)
    user = info.get("cashier_user")
    _drop_idle_cashier(user)
    await stop_bot(bot_id)
    return RedirectResponse("/bots?deleted=1", status_code=303)


def _find(rows: list, row_id: str) -> dict | None:
    return next((r for r in rows or [] if r.get("id") == row_id), None)


@app.post("/bots/{bot_id}/transfers/{transfer_id}/{action}")
async def decide_transfer(request: Request, bot_id: str, transfer_id: str, action: str):
    """arrived / refund: the owner checked an unclear transfer. retry: send a failed one again."""
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    back = f"/bots/{bot_id}"
    transfer = _find(info.get("transfers"), transfer_id)
    if not transfer:
        return RedirectResponse(back, status_code=303)
    player = (info.get("players") or {}).get(str(transfer["telegram_id"]))
    telegram_id = int(transfer["telegram_id"])
    # As everywhere: the status changes before any await, so a double click does nothing.
    if transfer.get("direction") == "in":
        if transfer["status"] == "unclear" and action == "arrived" and player:
            withdraw, error = settle_site_withdraw(info, transfer)
            save_bots(BOTS)
            await announce_site_withdraw(bot_id, info, transfer, withdraw, error)
        elif transfer["status"] == "unclear" and action == "refund":
            refund_transfer(info, transfer, "refunded")
            save_bots(BOTS)
            await notify(bot_id, telegram_id, texts.site_withdraw_failed(False))
    elif action == "arrived" and transfer["status"] == "unclear":
        transfer["status"] = "sent"
        save_bots(BOTS)
        await notify(bot_id, telegram_id, texts.transfer_arrived(transfer))
    elif action == "refund" and transfer["status"] == "unclear":
        refund_transfer(info, transfer, "refunded")
        save_bots(BOTS)
        await notify(bot_id, telegram_id, texts.transfer_refunded(transfer, player["balance"] if player else None))
    elif action == "retry" and transfer["status"] == "failed":
        again = begin_transfer(info, player, transfer["amount"], transfer["account"], transfer["deposit_id"])
        if not again:
            return RedirectResponse(f"{back}?retry_err=1#transfers", status_code=303)
        transfer["status"] = "retried"
        save_bots(BOTS)

        async def work():
            await run_transfer(bot_id, info, again)
            if again["status"] == "sent":
                await notify(bot_id, telegram_id, texts.transfer_arrived(again))

        await finish(work())
    return RedirectResponse(f"{back}#transfers", status_code=303)


async def _test_agent(info: dict) -> dict:
    missing = [label for key, label in (("agent_base_url", "Base URL"), ("agent_username", "Agent username"),
                                        ("agent_password", "Agent password")) if not info.get(key)]
    try:
        if missing:
            raise agent.Refused(f"املأ هذه الخانات أولاً: {'، '.join(missing)}")
        money = await asyncio.to_thread(agent.test_connection, info)
        return {"ok": True, "text": f"الاتصال يعمل. المتاح عند الوكيل: {money}"}
    except Exception as exc:
        return {"ok": False, "text": f"فشل الاتصال: {exc}"[:300]}


@app.post("/bots/{bot_id}/agent/test")
async def test_agent(request: Request, bot_id: str):
    if not require_owner(request):
        return RedirectResponse("/")
    info = BOTS.get(bot_id)
    if not info:
        return RedirectResponse("/bots")
    request.session["agent_test"] = await _test_agent(info)
    return RedirectResponse(f"/bots/{bot_id}#agent", status_code=303)


def _bot_home(user: str, bot_id: str) -> str:
    return f"/bots/{bot_id}" if role_of(user) == "owner" else "/"


def _too_late(target: str, user: str, bot_id: str, row: dict | None) -> RedirectResponse:
    """The owner and the cashier can open the same request. The second one must hear that it was already decided,
    above all before paying a withdrawal twice."""
    back = _safe_next(target, _bot_home(user, bot_id))
    who = (row or {}).get("by") or ""
    return RedirectResponse(f"{back}{'&' if '?' in back else '?'}{urlencode({'late': who or '1'})}", status_code=303)


@app.post("/bots/{bot_id}/deposits/{deposit_id}/approve")
async def approve_bot_deposit(request: Request, bot_id: str, deposit_id: str, next: str = Form("")):
    user, info = require_bot(request, bot_id)
    if not info:
        return RedirectResponse("/", status_code=303)
    row = _find(info.get("bot_deposits"), deposit_id)
    # Status is changed BEFORE any await, so a double click can't credit twice.
    if row and row.get("status") in APPROVABLE:
        credit = _money(row.get("credit", row.get("amount")))  # verified amount, not the typed one
        player = (info.get("players") or {}).get(str(row.get("telegram_id")))
        bonus = apply_deposit_bonus(player, credit)  # percent coupon the player activated earlier
        row["status"] = "approved"
        row["credited"] = _money(credit + bonus)
        row["bonus"] = bonus
        row["by"] = user
        row["approved_at"] = now_local().strftime("%Y-%m-%d %H:%M")
        if player is not None:
            player["balance"] = _money(_money(player.get("balance")) + credit + bonus)
        transfer = begin_transfer(info, player, credit + bonus, row.get("site_account"), deposit_id)
        save_bots(BOTS)

        async def work():
            if transfer:
                await run_transfer(bot_id, info, transfer)
            await notify(bot_id, int(row.get("telegram_id") or 0),
                         texts.deposit_approved(credit, bonus, player["balance"] if player is not None else None, transfer))

        await finish(work())
    else:
        return _too_late(next, user, bot_id, row)
    return RedirectResponse(_safe_next(next, _bot_home(user, bot_id)), status_code=303)


@app.post("/bots/{bot_id}/deposits/{deposit_id}/reject")
async def reject_bot_deposit(request: Request, bot_id: str, deposit_id: str, next: str = Form("")):
    user, info = require_bot(request, bot_id)
    if not info:
        return RedirectResponse("/", status_code=303)
    row = _find(info.get("bot_deposits"), deposit_id)
    if row and row.get("status") in APPROVABLE:
        row["status"] = "rejected"
        row["by"] = user
        save_bots(BOTS)
        await notify(bot_id, int(row.get("telegram_id") or 0), texts.deposit_rejected(row))
    else:
        return _too_late(next, user, bot_id, row)
    return RedirectResponse(_safe_next(next, _bot_home(user, bot_id)), status_code=303)


@app.post("/bots/{bot_id}/withdraws/{withdraw_id}/paid")
async def mark_withdraw_paid(request: Request, bot_id: str, withdraw_id: str, next: str = Form("")):
    user, info = require_bot(request, bot_id)
    if not info:
        return RedirectResponse("/", status_code=303)
    row = _find(info.get("withdraws"), withdraw_id)
    if row and row.get("status") == "pending":
        row["status"] = "paid"
        row["by"] = user
        row["decided_at"] = now_local().strftime("%Y-%m-%d %H:%M")
        save_bots(BOTS)
        await notify(bot_id, int(row.get("telegram_id") or 0), texts.withdraw_paid(row))
    else:
        return _too_late(next, user, bot_id, row)
    return RedirectResponse(_safe_next(next, _bot_home(user, bot_id)), status_code=303)


@app.post("/bots/{bot_id}/withdraws/{withdraw_id}/reject")
async def reject_withdraw(request: Request, bot_id: str, withdraw_id: str, next: str = Form("")):
    user, info = require_bot(request, bot_id)
    if not info:
        return RedirectResponse("/", status_code=303)
    row = _find(info.get("withdraws"), withdraw_id)
    if row and row.get("status") == "pending":
        row["status"] = "rejected"
        row["by"] = user
        row["decided_at"] = now_local().strftime("%Y-%m-%d %H:%M")
        player = (info.get("players") or {}).get(str(row.get("telegram_id")))
        if player is not None:  # give the held money back
            player["balance"] = _money(_money(player.get("balance")) + _money(row.get("amount")))
        save_bots(BOTS)
        await notify(bot_id, int(row.get("telegram_id") or 0),
                     texts.withdraw_rejected(row, player["balance"] if player is not None else None))
    else:
        return _too_late(next, user, bot_id, row)
    return RedirectResponse(_safe_next(next, _bot_home(user, bot_id)), status_code=303)


@app.post("/bots/{bot_id}/support/{message_id}/reply")
async def reply_support(request: Request, bot_id: str, message_id: str, text: str = Form("")):
    user, info = require_bot(request, bot_id)
    if not info:
        return RedirectResponse("/", status_code=303)
    row, text = _find(info.get("support"), message_id), text.strip()[:2000]
    result = ""
    if row and text and not row.get("reply"):
        # Only marked as answered if Telegram really delivered it.
        if await notify(bot_id, int(row.get("telegram_id") or 0), texts.support_reply(text)):
            row["reply"] = text
            row["by"] = user
            row["replied_at"] = now_local().strftime("%Y-%m-%d %H:%M")
            save_bots(BOTS)
            result = "?replied=1"
        else:
            result = "?reply_err=1"
    back = f"/bots/{bot_id}" if role_of(user) == "owner" else "/support"
    return RedirectResponse(f"{back}{result}#support", status_code=303)


@app.get("/support", response_class=HTMLResponse)
async def support_page(request: Request):
    """Support messages for cashiers and sub-owners. The owner answers on each bot's page."""
    user = require_login(request)
    if not user or role_of(user) == "owner":
        return RedirectResponse("/bots" if user else "/login")
    return page(request, "support.html", "support", bots=bots_of(user))


def require_coupons(request: Request):
    """Whoever may change coupons, cashiers the owner allowed included. They must check _own_offer too."""
    user = require_login(request)
    return user if user and can(user, "coupons") else None


def _own_offer(user: str, offer: dict) -> bool:
    """A cashier only touches coupons that work in their own bots and nowhere else."""
    if role_of(user) != "cashier":
        return True
    return bool(offer.get("bots")) and set(offer["bots"]) <= {bot["id"] for bot in bots_of(user)}


@app.get("/offers", response_class=HTMLResponse)
async def offers_page(request: Request):
    user = require_manager(request) or require_coupons(request)
    if not user:
        return RedirectResponse("/")
    offers = [o for o in load_offers() if role_of(user) != "cashier" or _own_offer(user, o)]
    return page(request, "offers.html", "offers", offers=offers, bot_names={b["id"]: b["name"] for b in BOTS.values()})


@app.post("/offers")
async def create_offer(
    request: Request,
    title: str = Form(...),
    code: str = Form(...),
    kind: str = Form("percent"),
    value: float = Form(...),
    max_uses: int = Form(100),
    note: str = Form(""),
):
    user = require_coupons(request)
    if not user:
        return RedirectResponse("/")
    offers = load_offers()
    code = code.strip().upper()
    kind = "fixed" if kind.strip().lower() == "fixed" else "percent"
    if (not code or not math.isfinite(value) or round(value, 2) <= 0 or max_uses < 1
            or (kind == "percent" and value > 100)):
        return RedirectResponse("/offers?bad=1", status_code=303)
    if any(o.get("code") == code for o in offers):  # the bot would only ever find the first one
        return RedirectResponse("/offers?dup=1", status_code=303)
    offers.insert(0, {
        "id": secrets.token_hex(4),
        "title": title.strip(),
        "code": code,
        "kind": kind,
        "value": value,
        "unit": "NPS",
        "max_uses": max_uses,
        "used": 0,
        "note": note.strip(),
        "active": True,
        "created_by": user,
        "created": now_local().strftime("%Y-%m-%d %H:%M"),
    })
    mine = bots_of(user) if role_of(user) == "cashier" else []
    if mine:  # no "bots" = works in every bot
        offers[0]["bots"] = [bot["id"] for bot in mine]
    save_offers(offers)
    if mine:
        await notify_owner(mine[0]["id"], texts.owner_coupon(user, "، ".join(b["name"] for b in mine), offers[0]))
    return RedirectResponse("/offers?saved=1", status_code=303)


@app.post("/offers/{offer_id}/toggle")
async def toggle_offer(request: Request, offer_id: str):
    user = require_coupons(request)
    if not user:
        return RedirectResponse("/")
    offers = load_offers()
    for offer in offers:
        if offer["id"] != offer_id or not _own_offer(user, offer):
            continue
        if offer.get("active", True):
            offer.update(active=False, stopped_by=user)
        elif role_of(user) != "cashier" or offer.get("stopped_by") == user:  # what the owner stopped stays stopped
            offer["active"] = True
            offer.pop("stopped_by", None)
    save_offers(offers)
    return RedirectResponse("/offers", status_code=303)


@app.post("/offers/{offer_id}/delete")
async def delete_offer(request: Request, offer_id: str):
    user = require_coupons(request)
    if not user:
        return RedirectResponse("/")
    save_offers([o for o in load_offers() if o["id"] != offer_id or not _own_offer(user, o)])
    return RedirectResponse("/offers", status_code=303)


@app.get("/deposits", response_class=HTMLResponse)
async def deposits_page(request: Request):
    user = require_login(request)
    if not user:
        return RedirectResponse("/login")
    rows = load_deposits()
    bot_rows = []
    if role_of(user) == "cashier":
        rows = [d for d in rows if d.get("cashier") == user]
    status = request.query_params.get("status", "open")
    for bot, row in _bot_deposits_of(user):
        if status == "all" or (status == "open" and row.get("status") in APPROVABLE) or row.get("status") == status:
            bot_rows.append({"bot": bot, "row": row})
    bot_rows.sort(key=lambda item: str(item["row"].get("time", "")), reverse=True)
    return page(request, "deposits.html", "deposits", deposits=rows, bot_rows=bot_rows[:200],
                status=status, my_bots=bots_of(user), currencies=MANUAL_CURRENCIES)


@app.post("/deposits")
async def add_deposit(
    request: Request,
    player: str = Form(...),
    amount: float = Form(...),
    currency: str = Form("NPS"),
    tx_id: str = Form(...),
    method: str = Form("shamcash"),
    note: str = Form(""),
):
    user = require_login(request)
    if not user:
        return RedirectResponse("/login")
    if not can(user, "requests"):
        return RedirectResponse("/", status_code=303)
    tx, currency = tx_id.strip(), currency.strip().upper()
    if currency not in MANUAL_CURRENCIES or method not in pay.METHODS or not tx or not player.strip() or not math.isfinite(amount) or amount <= 0:
        return RedirectResponse("/deposits?bad=1", status_code=303)
    if tx_already_used(tx):  # checks this page AND every bot's requests
        return RedirectResponse("/deposits?dup=1", status_code=303)
    rows = load_deposits()
    rows.insert(0, {
        "id": secrets.token_hex(4),
        "player": player.strip(),
        "amount": amount,
        "currency": currency,
        "tx_id": tx,
        "method": pay.label(method),
        "note": note.strip(),
        "cashier": user,
        "status": "pending",
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
    })
    save_deposits(rows)
    return RedirectResponse("/deposits?saved=1", status_code=303)


def _may_decide_manual(user: str, row: dict | None) -> bool:
    """Once only, and nobody but the owner decides an entry they recorded themselves."""
    return bool(row) and row.get("status") == "pending" and (role_of(user) == "owner" or row.get("cashier") != user)


@app.post("/deposits/{deposit_id}/approve")
async def approve_deposit(request: Request, deposit_id: str):
    user = require_can(request, "requests")
    if not user:
        return RedirectResponse("/", status_code=303)
    rows = load_deposits()
    row = _find(rows, deposit_id)
    if _may_decide_manual(user, row):
        row["status"] = "approved"
        row["by"] = user
        row["approved_at"] = now_local().strftime("%Y-%m-%d %H:%M")
        save_deposits(rows)
        telegram_id, bot_id = row.get("telegram_id"), row.get("bot_id")
        if telegram_id and bot_id:
            await notify(bot_id, int(telegram_id), f"✅ تم قبول الشحن {texts.num(row.get('amount'))} {texts.esc(row.get('currency', 'USD'))}")
    return RedirectResponse("/deposits", status_code=303)


@app.post("/deposits/{deposit_id}/reject")
async def reject_deposit(request: Request, deposit_id: str):
    user = require_can(request, "requests")
    if not user:
        return RedirectResponse("/", status_code=303)
    rows = load_deposits()
    row = _find(rows, deposit_id)
    if _may_decide_manual(user, row):  # an approved deposit can't be flipped to rejected
        row["status"] = "rejected"
        row["by"] = user
        save_deposits(rows)
    return RedirectResponse("/deposits", status_code=303)


@app.get("/prices", response_class=HTMLResponse)
async def prices_page(request: Request):
    if not require_manager(request):
        return RedirectResponse("/", status_code=303)
    return page(request, "prices.html", "prices", settings=SETTINGS)


def fetch_market_rate() -> dict:
    if not RATE_API_KEY:
        raise RuntimeError("ضع SYRIAN_RATE_API_KEY في إعدادات Coolify")
    req = urllib.request.Request(
        RATE_API_URL,
        headers={"x-api-key": RATE_API_KEY, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"API {exc.code}: {body[:180]}") from exc
    if not data.get("success"):
        raise RuntimeError(data.get("error") or "لم يرجع API سعراً")
    usd = (data.get("data") or {}).get("USD") or data
    if "buy" not in usd or "sell" not in usd:
        raise RuntimeError("الرد لا يحتوي سعر الدولار")
    return {
        "buy": usd["buy"],
        "sell": usd["sell"],
        "timestamp": data.get("last_updated") or data.get("timestamp") or "",
    }


@app.post("/prices/refresh")
async def refresh_prices(request: Request, side: str = Form("sell")):
    side = "buy" if side == "buy" else "sell"
    if not require_can(request, "prices"):
        return RedirectResponse("/", status_code=303)
    try:
        data = await asyncio.to_thread(fetch_market_rate)
        apply_rate(data, side)
    except Exception as exc:
        return page(request, "prices.html", "prices", settings=SETTINGS, rate_error=str(exc))
    return RedirectResponse("/prices?saved=1", status_code=303)


@app.post("/prices")
async def save_prices(
    request: Request,
    min_deposit: float = Form(50),
    max_deposit: float = Form(133000),
    min_withdraw: float = Form(700),
    max_withdraw: float = Form(133000),
    withdraw_fee: float = Form(15),
):
    user = require_can(request, "prices")
    if not user:
        return RedirectResponse("/", status_code=303)
    if not _limits_ok(min_deposit, max_deposit, min_withdraw, max_withdraw, withdraw_fee):
        return RedirectResponse("/prices?bad=1", status_code=303)
    SETTINGS.update({
        "min_deposit": min_deposit,
        "max_deposit": max_deposit,
        "min_withdraw": min_withdraw,
        "max_withdraw": max_withdraw,
        "withdraw_fee": withdraw_fee,
        "limits_by": user,
        "limits_at": now_local().strftime("%Y-%m-%d %H:%M"),
    })
    save_settings_file()
    for info in BOTS.values():
        info["syp_rate"] = SETTINGS["syp_rate"]
        info["min_deposit"] = min_deposit
        info["max_deposit"] = max_deposit
        info["min_withdraw"] = min_withdraw
        info["max_withdraw"] = max_withdraw
        info["withdraw_fee"] = withdraw_fee
    save_bots(BOTS)
    return RedirectResponse("/prices?saved=1", status_code=303)


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    if not require_owner(request):
        return RedirectResponse("/")
    return page(request, "settings.html", "settings", settings=SETTINGS)


@app.post("/settings/owner")
async def save_owner_telegram(request: Request, owner_telegram_id: str = Form("")):
    if not require_owner(request):
        return RedirectResponse("/")
    value = owner_telegram_id.strip()
    if value and not (value.isascii() and value.isdigit() and 5 <= len(value) <= 15):
        return RedirectResponse("/settings?owner=bad#owner", status_code=303)
    SETTINGS["owner_telegram_id"] = value
    save_settings_file()
    if not value:
        return RedirectResponse("/settings?owner=off#owner", status_code=303)
    # A test message through every bot: Telegram only delivers if the owner has opened that bot.
    missed = [i.get("name", "") for bot_id, i in list(BOTS.items())
              if not await notify(bot_id, int(value), texts.owner_test(i.get("name", "")))]
    return RedirectResponse(f"/settings?owner={'missed' if missed or not BOTS else 'ok'}#owner", status_code=303)


# ── Sub-owners (owner only) ──


def _save_subs() -> None:
    _write_json(SUBS_FILE, SUBS)


@app.get("/team", response_class=HTMLResponse)
async def team_page(request: Request):
    if not require_owner(request):
        return RedirectResponse("/")
    return page(request, "team.html", "team", subs=SUBS, permissions=PERMISSIONS,
                new_sub=request.session.pop("new_sub", None))


@app.post("/team")
async def add_sub(request: Request, username: str = Form(""), can: list[str] = Form([])):
    if not require_owner(request):
        return RedirectResponse("/", status_code=303)
    name = username.strip()
    taken = {n.lower() for n in (*OWNERS, *CASHIERS, *SUBS)}
    # "cashier..." is kept for the cashiers the panel names by itself.
    if not SUB_NAME.fullmatch(name) or name.lower().startswith("cashier"):
        return RedirectResponse("/team?err=name", status_code=303)
    if name.lower() in taken or maker.cashier_reserved(name):
        return RedirectResponse("/team?err=taken", status_code=303)
    password = secrets.token_urlsafe(9)
    SUBS[name] = {"password_hash": hash_password(password), "can": [p for p in PERMISSIONS if p in can],
                  "created": now_local().strftime("%Y-%m-%d %H:%M"), "reset_at": time.time()}
    _save_subs()
    request.session["new_sub"] = {"user": name, "password": password}  # shown once
    return RedirectResponse("/team", status_code=303)


@app.post("/team/{name}/{action}")
async def change_sub(request: Request, name: str, action: str, can: list[str] = Form([])):
    if not require_owner(request):
        return RedirectResponse("/", status_code=303)
    if name not in SUBS or action not in ("save", "reset", "delete"):
        return RedirectResponse("/team", status_code=303)
    if action == "save":  # checked on every request, so it applies at once
        SUBS[name]["can"] = [p for p in PERMISSIONS if p in can]
    elif action == "reset":
        password = secrets.token_urlsafe(9)
        SUBS[name].update(password_hash=hash_password(password), reset_at=time.time())
        request.session["new_sub"] = {"user": name, "password": password}
    else:
        SUBS.pop(name)
    _save_subs()
    return RedirectResponse("/team" + {"save": "?saved=1", "delete": "?deleted=1"}.get(action, ""), status_code=303)


@app.get("/users", response_class=HTMLResponse)
async def users_page(request: Request):
    """Cashiers can look up their bot's players; changing a balance or stopping a player needs "players"."""
    user = require_login(request)
    if not user:
        return RedirectResponse("/login")
    q = request.query_params.get("q", "").strip().lower()
    bot_filter = request.query_params.get("bot", "")
    players = []
    for bot in bots_of(user):
        if bot_filter and bot.get("id") != bot_filter:
            continue
        deposits_by_player: dict[str, list] = {}
        for row in bot.get("bot_deposits") or []:
            deposits_by_player.setdefault(str(row.get("telegram_id")), []).append(row)
        for key, player in (bot.get("players") or {}).items():
            haystack = f"{player.get('username', '')} {player.get('name', '')} {key}".lower()
            if q and q not in haystack:
                continue
            approved = [r for r in deposits_by_player.get(key, []) if r.get("status") == "approved"]
            players.append({
                "bot": bot,
                "key": key,
                "p": player,
                "deposited": round(sum(float(r.get("credited", r.get("amount")) or 0) for r in approved), 2),
                "deposits": len(approved),
            })
    players.sort(key=lambda item: -float(item["p"].get("balance") or 0))
    return page(request, "users.html", "users", players=players[:300], total=len(players),
                q=request.query_params.get("q", ""), bot_filter=bot_filter, bots=bots_of(user))


def _player_or_none(bot_id: str, telegram_id: str):
    info = BOTS.get(bot_id)
    if not info:
        return None, None
    return info, (info.get("players") or {}).get(telegram_id)


@app.post("/players/{bot_id}/{telegram_id}/adjust")
async def adjust_player(request: Request, bot_id: str, telegram_id: str,
                        amount: float = Form(...), reason: str = Form(""), next: str = Form("")):
    user = require_can(request, "players")
    if not user:
        return RedirectResponse("/")
    back = _safe_next(next, "/users")
    info, player = _player_or_none(bot_id, telegram_id)
    if player is None or amount == 0 or not math.isfinite(amount):
        return RedirectResponse(back, status_code=303)
    new_balance = _money(_money(player.get("balance")) + amount)
    if new_balance < 0:
        sep = "&" if "?" in back else "?"
        return RedirectResponse(f"{back}{sep}err=neg", status_code=303)
    player["balance"] = new_balance
    info.setdefault("adjustments", []).insert(0, {
        "time": now_local().strftime("%Y-%m-%d %H:%M"),
        "player": player.get("username"),
        "telegram_id": telegram_id,
        "amount": _money(amount),
        "reason": reason.strip()[:200] or "تعديل يدوي",
        "by": user,
    })
    save_bots(BOTS)
    await notify(bot_id, int(telegram_id), texts.balance_adjusted(_money(amount), new_balance))
    sep = "&" if "?" in back else "?"
    return RedirectResponse(f"{back}{sep}ok=1", status_code=303)


@app.post("/players/{bot_id}/{telegram_id}/ban")
async def toggle_ban(request: Request, bot_id: str, telegram_id: str, next: str = Form("")):
    if not require_can(request, "players"):
        return RedirectResponse("/")
    _info, player = _player_or_none(bot_id, telegram_id)
    if player is not None:
        player["banned"] = not player.get("banned", False)
        save_bots(BOTS)
    return RedirectResponse(_safe_next(next, "/users"), status_code=303)


@app.get("/withdraws", response_class=HTMLResponse)
async def withdraws_page(request: Request):
    user = require_login(request)
    if not user:
        return RedirectResponse("/login")
    status = request.query_params.get("status", "pending")
    rows = [
        {"bot": bot, "row": row}
        for bot, row in _withdraws_of(user)
        if status == "all" or row.get("status") == status
    ]
    rows.sort(key=lambda item: str(item["row"].get("time", "")), reverse=True)
    pending = [row for _, row in _withdraws_of(user) if row.get("status") == "pending"]
    return page(request, "withdraws.html", "withdraws", rows=rows[:300], status=status,
                pending_sum=round(sum(float(r.get("net") or 0) for r in pending), 2))
