"""Whole conversations with the bot, against a fake Telegram. Nothing here touches the network."""

import asyncio
import itertools
import json
import re
from datetime import datetime
from html import unescape

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat as TgChat, Message, PhotoSize, Sticker, Update, User

from app import texts
from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture)

OWNER = 999
ids = itertools.count(1)


class FakeTelegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def make_request(self, bot, method, timeout=None):
        if method.__api_method__ == "sendMessage":
            assert len(unescape(re.sub("<[^>]+>", "", method.text))) <= 4096  # Telegram counts after parsing
            self.sent.append(method)
        return Message(message_id=next(ids), date=datetime.now(), chat=TgChat(id=1, type="private"))

    async def close(self): ...

    async def stream_content(self, *a, **k):
        yield b""

    def to(self, user_id):
        return [m.text for m in self.sent if m.chat_id == user_id]


@pytest.fixture
def tg(monkeypatch):
    """say(text) sends a message as player 7 and returns the bot's last answer to them."""
    session = FakeTelegram()
    bot = Bot("42:TEST", session=session, default=DefaultBotProperties(parse_mode="HTML"))
    info = _bot(min_deposit=5, max_deposit=1000, )
    monkeypatch.setitem(main.SETTINGS, "shamcash_secret1", "PAY-HERE")
    info["players"]["7"]["name"] = "<b>Ali"
    monkeypatch.setitem(runner._bots, "b1", bot)
    monkeypatch.setitem(main.SETTINGS, "owner_telegram_id", str(OWNER))
    runner.bind(main.BOTS, main.SETTINGS)
    runner._states.clear()
    runner.STATES.unlink(missing_ok=True)
    monkeypatch.setattr(runner, "verify_shamcash", lambda tx: {"ok": True, "amount": 130000, "currency": "SYP"})

    class Tg:
        def __init__(self):
            self.session, self.info, self.player = session, info, info["players"]["7"]

        def update(self, text=None, user=7, chat_type="private", **extra):
            message = Message(message_id=next(ids), date=datetime.now(), text=text,
                              chat=TgChat(id=user if chat_type == "private" else -5, type=chat_type),
                              from_user=User(id=user, is_bot=False, first_name="<b>Ali", username=f"p{user}"), **extra)
            return Update(update_id=next(ids), message=message)

        def say(self, text=None, **kw):
            return self.many(self.update(text, **kw))

        def many(self, *updates):
            async def go():
                dp = runner.build_dispatcher("b1", info)
                await asyncio.gather(*(dp.feed_update(bot, u) for u in updates))
            asyncio.run(go())
            mine = session.to(updates[-1].message.from_user.id)
            return mine[-1] if mine else None

        def buttons(self):
            last = [m for m in session.sent if m.chat_id == 7][-1]
            return [b.text for row in last.reply_markup.keyboard for b in row]

        def to_withdraw_confirm(self, amount="50"):
            self.say("💸 سحب")
            self.say(amount)
            return self.say("ACC-1234")

    yield Tg()
    runner._states.clear()
    main.SETTINGS["owner_telegram_id"] = ""


# ── cancel, menu, wrong input ─────────────────────────────────────────────────


@pytest.mark.parametrize("path", [
    ["إنشاء حساب"], ["شحن ShamCash"], ["شحن ShamCash", "10"], ["سحب"], ["سحب", "50"], ["سحب", "50", "ACC-1"], ["كوبون"], ["الدعم"],
])
def test_every_step_has_a_cancel_button_that_works(tg, path):
    for text in path:
        tg.say(text)
    assert "❌ إلغاء" in tg.buttons()
    assert tg.say("❌ إلغاء") == texts.CANCELLED
    assert runner.get_state("b1", 7) == {} and "💸 سحب" in tg.buttons()
    assert tg.player["balance"] == 100 and tg.info["withdraws"] == [] and tg.info["bot_deposits"] == []


def test_old_buttons_without_emojis_still_work(tg):
    for old, new in (("سحب", "💸 سحب"), ("الأرصدة", "💰 الأرصدة"), ("حساباتي", "📂 حساباتي")):
        assert tg.say(old) == tg.say(new) != texts.UNKNOWN
    tg.say("/start")
    assert all(runner.button(b) in runner.MENU for b in tg.buttons())


def test_photos_stickers_and_unknown_text(tg):
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)]
    sticker = Sticker(file_id="f", file_unique_id="u", type="regular", width=1, height=1, is_animated=False, is_video=False)
    assert "صورة" in tg.say(photo=photo)
    assert "ملصق" in tg.say(sticker=sticker)
    assert tg.say("hello") == texts.UNKNOWN
    tg.say("شحن")
    tg.say("10")
    assert "رقم العملية" in tg.say(photo=photo)  # says what this step needs…
    assert runner.get_state("b1", 7)["step"] == "deposit_tx"  # …and stays on it
    before = len(tg.session.sent)
    tg.many(*(tg.update(photo=photo, media_group_id="album") for _ in range(4)))
    assert len(tg.session.sent) == before + 1


@pytest.mark.parametrize("text,value", [
    ("50", 50), ("12.5$", 12.5), ("1,000", 1000), ("٥٠", 50), ("50 دولار", 50), ("\u200f20", 20),
    ("abc", None), ("-5", None), ("nan", None), ("1e3", None), ("10,5", None), ("", None), ("9" * 400, None),
])
def test_amounts(text, value):
    assert runner.parse_amount(text) == value


def test_groups_are_ignored(tg):
    assert tg.say("حساباتي", chat_type="supergroup") is None and tg.session.sent == []


def test_banned_player_can_do_nothing(tg):
    tg.to_withdraw_confirm()
    tg.player["banned"] = True
    assert tg.say("✅ تأكيد") == texts.BANNED and tg.player["balance"] == 100


def test_a_crash_is_answered(tg, monkeypatch):
    def boom(*a):
        raise RuntimeError
    monkeypatch.setattr(runner, "player_history", boom)
    assert tg.say("سجل عملياتي") == texts.ERROR


# ── withdrawals ───────────────────────────────────────────────────────────────


def test_withdraw_shows_everything_then_needs_confirm(tg):
    intro = tg.say("سحب")
    assert "100$" in intro and "من 5$ إلى 1,000$" in intro and "10%" in intro
    summary = tg.to_withdraw_confirm()
    for part in ("رصيدك: 100$", "من 5$ إلى 1,000$", "المبلغ: 50$", "(10%): 5$", "<b>45$</b>", "ACC-1234"):
        assert part in summary
    assert tg.buttons() == ["✅ تأكيد", "❌ إلغاء"]
    assert tg.player["balance"] == 100 and tg.info["withdraws"] == []  # nothing held yet
    tg.say("yes")
    assert tg.info["withdraws"] == []
    assert "45$" in tg.say("✅ تأكيد")
    assert tg.player["balance"] == 50 and len(tg.info["withdraws"]) == 1
    assert "45$" in tg.session.to(OWNER)[-1] and "ACC-1234" in tg.session.to(OWNER)[-1]


def test_double_tap_on_confirm_withdraws_once(tg):
    tg.to_withdraw_confirm()
    tg.many(tg.update("✅ تأكيد"), tg.update("✅ تأكيد"), tg.update("✅ تأكيد"))
    assert tg.player["balance"] == 50 and len(tg.info["withdraws"]) == 1
    assert len(tg.session.to(OWNER)) == 1


def test_balance_is_checked_again_on_confirm(tg):
    tg.to_withdraw_confirm("80")
    tg.player["balance"] = 10.0
    assert "غير كافٍ" in tg.say("✅ تأكيد")
    assert tg.player["balance"] == 10 and tg.info["withdraws"] == []


def test_a_new_fee_is_shown_before_it_is_charged(tg):
    tg.to_withdraw_confirm()
    tg.info["withdraw_fee"] = 20
    assert "<b>40$</b>" in tg.say("✅ تأكيد") and tg.info["withdraws"] == []
    tg.say("✅ تأكيد")
    assert tg.info["withdraws"][0]["net"] == 40


def test_not_enough_balance_is_said_at_the_start(tg):
    tg.player["balance"] = 3.0
    assert "لا يكفي" in tg.say("سحب") and runner.get_state("b1", 7) == {}


# ── deposits ──────────────────────────────────────────────────────────────────


def test_deposit_is_saved_and_the_owner_is_told(tg):
    tg.say("شحن ShamCash")
    assert "PAY-HERE" in tg.say("10") and "130,000" in tg.session.to(7)[-1]
    assert "تم التحقق" in tg.say("TX-1")
    assert tg.player["balance"] == 100  # only the owner's approval adds money
    note = tg.session.to(OWNER)[-1]
    assert "TX-1" in note and "10$" in note and "&lt;b&gt;Ali" in note
    c = _client()
    for _ in range(2):
        c.post(f"/bots/b1/deposits/{tg.info['bot_deposits'][0]['id']}/approve")
    assert tg.player["balance"] == 110


def test_one_transaction_cannot_be_used_twice_in_any_spelling(tg):
    def deposit(tx):
        tg.say("شحن")
        tg.say("10")
        return tg.say(tx)
    deposit("12345")
    for same in ("12345", "#12345", "١٢٣٤٥", "\u200f12345\u200f", "123 45"):
        assert deposit(same) == texts.TX_USED, same
    assert len(tg.info["bot_deposits"]) == 1
    runner.save_deposits([{"id": "m", "tx_id": "#abc9", "status": "pending"}])
    assert runner.tx_already_used("ABC9")


def test_same_transaction_sent_twice_at_once_is_saved_once(tg):
    tg.say("شحن")
    tg.say("10")
    tg.many(tg.update("TX-9"), tg.update("TX-9"))
    assert len(tg.info["bot_deposits"]) == 1


# ── history ───────────────────────────────────────────────────────────────────


def test_history_shows_own_rows_with_status_newest_first(tg):
    tg.info["bot_deposits"] = [
        {"id": "a", "telegram_id": 7, "amount": 20, "credited": 22, "status": "approved", "time": "2026-01-02 10:00"},
        {"id": "b", "telegram_id": "7", "amount": 30, "status": "mismatch", "time": "2026-01-01 10:00"},
        {"id": "c", "telegram_id": 8, "amount": 777, "status": "approved", "time": "2026-01-09 10:00"},
    ]
    tg.info["withdraws"] = [
        {"id": "w", "telegram_id": 7, "amount": 40, "net": 36, "status": "paid", "time": "2026-01-03 10:00"},
        {"telegram_id": 7, "amount": 5, "status": "rejected"},  # very old row, missing fields
    ]
    text = tg.say("📜 سجل عملياتي")
    assert "777" not in text and "تم الدفع" in text and "قيد المراجعة" in text and "أُعيد" in text
    assert text.index("40$") < text.index("22$") < text.index("30$") < text.index("5$</b> (")
    tg.info["bot_deposits"] = tg.info["withdraws"] = []
    assert tg.say("سجل عملياتي") == texts.NO_HISTORY


# ── the step survives a restart ───────────────────────────────────────────────


def test_step_survives_a_restart(tg):
    tg.to_withdraw_confirm()
    runner._states.clear()  # what a restart does to memory
    runner._states.update(runner._load_states())
    tg.say("✅ تأكيد")
    assert tg.info["withdraws"][0]["destination"] == "ACC-1234" and tg.player["balance"] == 50
    assert runner._load_states() == {}  # finished steps are gone from disk too


def test_damaged_or_old_step_file_is_ignored():
    for content in ("{broken", "[]", '{"b1:7": 5}', json.dumps({"b1:7": {"step": "coupon", "at": 1}})):
        runner.STATES.write_text(content, encoding="utf-8")
        assert runner._load_states() == {}
    runner.STATES.unlink()


# ── support, coupons, accounts ────────────────────────────────────────────────


def test_support_message_reaches_the_owner(tg):
    tg.say("الدعم")
    assert tg.say("help <me> & " + "&" * 4000) == texts.SUPPORT_SENT
    assert "help &lt;me&gt;" in tg.session.to(OWNER)[-1]
    assert tg.info["support"][0]["text"].startswith("help <me>")


def test_coupon_and_account(tg):
    runner.save_offers([{"id": "o", "title": "A & B", "code": "FIVE", "kind": "fixed", "value": 5, "max_uses": 9, "active": True}])
    tg.say("كوبون")
    assert "A &amp; B" in tg.say("five") and tg.player["balance"] == 105
    tg.say("إنشاء حساب")
    assert tg.say("no spaces") == texts.BAD_USERNAME
    assert "dog_1" in tg.say("dog_1") and tg.player["accounts"][0]["password"] in tg.say("حساباتي")


# ── owner's Telegram ID in the panel ──────────────────────────────────────────


def test_no_owner_id_means_no_alerts(tg):
    main.SETTINGS["owner_telegram_id"] = ""
    tg.say("الدعم")
    tg.say("hi")
    assert tg.session.to(OWNER) == [] and len(tg.info["support"]) == 1


def test_owner_id_setting(tg):
    c = _client()

    def save(value):
        return c.post("/settings/owner", data={"owner_telegram_id": value}, follow_redirects=False).headers["location"]

    assert "owner=ok" in save(" 123456 ") and main._read_json(main.SETTINGS_FILE, {})["owner_telegram_id"] == "123456"
    assert "Test" in tg.session.to(123456)[-1]
    for bad in ("@me", "-100123456", "12"):
        assert "owner=bad" in save(bad)
    assert main.SETTINGS["owner_telegram_id"] == "123456"
    c.post("/settings", data={"shamcash_secret1": "x"})  # the other form on the page doesn't clear it
    assert main.SETTINGS["owner_telegram_id"] == "123456"
    main.SETTINGS["shamcash_secret1"] = ""
    runner._bots.clear()
    assert "owner=missed" in save("123456")
    assert "owner=off" in save("") and main.SETTINGS["owner_telegram_id"] == ""


def test_cashier_cannot_change_the_owner_id():
    main.CASHIERS["cash9"] = {"password_hash": main.hash_password("cashier-pass-9"), "name": "x"}
    c = _client(login=False)
    c.post("/login", data={"username": "cash9", "password": "cashier-pass-9"})
    c.post("/settings/owner", data={"owner_telegram_id": "123456"})
    assert main.SETTINGS["owner_telegram_id"] == ""


def test_panel_messages_escape_what_people_typed():
    assert "&lt;" in texts.support_reply("<x") and "&lt;" in texts.deposit_rejected({"amount": 1, "tx_id": "<x"})
