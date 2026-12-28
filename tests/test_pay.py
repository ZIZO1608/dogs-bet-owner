"""Payment methods of each bot, the move from dollars to NPS, and the channels a player must join first."""
import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Update, User

from app import pay, runner, texts
from tests.test_conversation import OWNER, tg  # noqa: F401  (fixture)
from tests.test_panel import _bot, _client, clean_state, main  # noqa: F401  (fixture)

TRON, BSC, HASH = "T" + "a" * 33, "0x" + "aB" * 20, "ab" * 32


@pytest.fixture
def files():
    """The migrations write these."""
    settings = copy.deepcopy(main.SETTINGS)
    yield
    main.SETTINGS.clear()
    main.SETTINGS.update(settings)
    for path in (main.SETTINGS_FILE, main.OFFERS, main.STATES):
        path.unlink(missing_ok=True)
    for path in (main.DATA / "backup-dollars").glob("*"):
        path.unlink()


# ── methods ───────────────────────────────────────────────────────────────────


def test_only_filled_methods_are_offered(tg):  # noqa: F811
    tg.info.update(syriatel_account="0933", usdt_address=TRON, syp_rate=13250, max_deposit=100000)
    tg.say("💳 شحن")
    assert tg.buttons() == ["ShamCash", "Syriatel Cash", "USDT", "❌ إلغاء"]
    assert tg.say("Whish Money") == texts.PICK_METHOD
    tg.say("usdt")
    text = tg.say("1325")
    assert TRON in text and "10 USDT" in text and "TRC20" in text
    tg.say(f"https://tronscan.org/#/transaction/{HASH}")
    row = tg.info["bot_deposits"][0]
    assert (row["tx_id"], row["status"], row["method"], row["pay_amount"], row["credit"]) == (HASH, "pending", "usdt", 10, 1325)
    assert "10 USDT" in tg.session.to(OWNER)[-1] and "10 USDT" in _client().get("/deposits").text


def test_no_method_no_deposit(tg):  # noqa: F811
    tg.info["shamcash_secret1"] = ""
    assert tg.say("شحن") == texts.NO_METHODS
    assert "أضف وسيلة دفع" in _client().get("/bots/b1").text


def test_dollar_method_needs_a_rate(tg):  # noqa: F811
    tg.info.update(shamcash_secret1="", whish_account="70", syp_rate=0)
    tg.say("شحن")
    assert tg.say("100") == texts.METHOD_UNAVAILABLE


def test_a_number_is_used_once_across_methods(tg):  # noqa: F811
    main.BOTS["b2"] = {"id": "b2", "bot_deposits": [{"id": "x", "tx_id": "0x" + HASH.upper(), "status": "approved"}]}
    try:
        for same in (HASH, f"0x{HASH}", f"https://bscscan.com/tx/0x{HASH}"):
            assert runner.tx_already_used(same)
        tg.say("شحن")
        tg.say("10")
        assert tg.say(HASH) == texts.TX_USED
        _client().post("/deposits", data={"player": "p", "amount": 5, "tx_id": HASH})
        assert runner.load_deposits() == []
    finally:
        main.BOTS.pop("b2")


def test_withdraw_to_usdt(tg):  # noqa: F811
    tg.info.update(usdt_address=BSC, usdt_network="BEP20", syp_rate=1000)
    tg.say("سحب")
    assert tg.say("50") == texts.ASK_RECEIVE_METHOD
    assert "BEP20" in tg.say("USDT")
    assert "BEP20" in tg.say(TRON) and runner.get_state("b1", 7)["step"] == "withdraw_dest"  # another network: money lost
    assert "4.50 USDT" in tg.say(BSC)
    tg.say("تأكيد")
    row = tg.info["withdraws"][0]
    assert (row["method"], row["network"], row["pay_amount"], row["net"]) == ("usdt", "BEP20", 4.5, 45)
    assert "4.5 USDT" in _client().get("/withdraws").text


def test_payment_form():
    info, c = _bot(), _client()
    c.post("/bots/b1/pay", data={"shamcash_secret1": " S1 ", "shamcash_api_key": "KEY-1", "usdt_address": TRON, "shamcash_unit": "NPS"})
    assert info["shamcash_secret1"] == "S1" and pay.offered(info) == ["shamcash", "usdt"] and info["shamcash_unit"] == "NPS"
    assert "pay_err" in str(c.post("/bots/b1/pay", data={"usdt_address": TRON, "usdt_network": "BEP20"}).url)
    assert info["shamcash_secret1"] == "S1"  # nothing was saved
    c.post("/bots/b1/pay", data={"whish_account": "70"})
    assert pay.offered(info) == ["whish"] and info["shamcash_api_key"] == "KEY-1"
    assert "KEY-1" not in c.get("/bots/b1").text


def test_manual_deposits_add_up_in_nps(monkeypatch):
    monkeypatch.setitem(main.SETTINGS, "syp_rate", 13250)
    assert [main._nps(100, code) for code in ("NPS", "SYP", "USD", "USDT", None)] == [100, 1, 13250, 13250, 13250]
    _client().post("/deposits", data={"player": "p", "amount": 5, "tx_id": "TX-55", "currency": "EUR"})
    assert runner.load_deposits() == []


# ── from dollars to NPS ───────────────────────────────────────────────────────


def test_everything_moves_to_nps_once(files):
    main.SETTINGS.update(syp_rate=13250, min_deposit=5, max_deposit=1000, min_withdraw=10, max_withdraw=500)
    main.SETTINGS.pop("unit", None)
    main.save_settings_file()
    runner.save_offers([{"id": "o", "kind": "fixed", "value": 5, "code": "A"}, {"id": "p", "kind": "percent", "value": 10, "code": "B"}])
    info = _bot(agent_currency="NPS100", min_deposit=50, max_deposit=133000, min_withdraw=700, max_withdraw=133000,
                bot_deposits=[{"id": "d", "amount": 10, "credit_usd": 8, "credited": 8.8, "bonus": 0.8, "tx_id": "T"}],
                withdraws=[{"id": "w", "amount": 10, "fee": 1.01, "net": 8.99}],
                transfers=[{"id": "t", "amount": 20, "fee": 1, "site_amount": 2600, "site_currency": "NPS"}],
                adjustments=[{"amount": -2}])
    info.pop("unit", None)
    runner.save_bots(main.BOTS)
    runner._states.update({"b1:7": {"step": "deposit_tx", "amount": 10, "at": 1}, "b1:8": {"step": "withdraw_dest", "amount": 10, "at": 1}})
    main._move_to_nps()
    after = copy.deepcopy(info)
    main._move_to_nps()
    assert info == after
    row = info["bot_deposits"][0]
    assert info["players"]["7"]["balance"] == 13250
    assert (row["amount"], row["credit"], row["credited"], row["bonus"], row["method"]) == (1325, 1060, 1166, 106, "shamcash")
    assert "credit_usd" not in row
    assert info["withdraws"][0]["amount"] == 1325 and info["withdraws"][0]["net"] == round(1325 - info["withdraws"][0]["fee"], 2)
    assert info["transfers"][0]["amount"] == 2600 and info["adjustments"][0]["amount"] == -265
    assert info["max_deposit"] == 133000  # never changed from the first defaults, which were pounds already
    assert main.SETTINGS["min_deposit"] == 662.5
    assert [o["value"] for o in runner.load_offers()] == [662.5, 10]
    assert runner._states["b1:7"]["amount"] == 1325 and "b1:8" not in runner._states
    backup = json.loads((main.DATA / "backup-dollars" / runner.STORE.name).read_text())
    assert backup["b1"]["players"]["7"]["balance"] == 100


def test_shared_shamcash_goes_to_each_bot(files):
    main.SETTINGS.update(shamcash_secret1="SHARED", shamcash_api_key="KEY")
    info = _bot()
    main.BOTS["b2"] = {**info, "id": "b2", "old_shamcash": ["OWN"]}
    try:
        main._shamcash_per_bot()
        main._shamcash_per_bot()
        assert info["shamcash_secret1"] == "SHARED" and main.BOTS["b2"]["shamcash_secret1"] == "OWN"
        assert info["shamcash_api_key"] == main.BOTS["b2"]["shamcash_api_key"] == "KEY"
        assert "shamcash_secret1" not in main.SETTINGS and "old_shamcash" not in main.BOTS["b2"]
    finally:
        main.BOTS.pop("b2")


# ── channels ──────────────────────────────────────────────────────────────────


@pytest.fixture
def club(tg, monkeypatch):  # noqa: F811
    """Two channels; club.status says what Telegram answers about anyone, or raises it."""
    tg.info.update(channel1="@one_ch", channel2="@two_ch")
    state = SimpleNamespace(status={"@one_ch": "left", "@two_ch": "left"}, asked=0, tg=tg)

    async def get_chat_member(self, chat_id, user_id, request_timeout=None):
        state.asked += 1
        answer = state.status[chat_id]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(status=answer, is_member=False)

    monkeypatch.setattr(runner.Bot, "get_chat_member", get_chat_member)
    runner._joined.clear()
    runner._channel_alert.clear()
    yield state
    runner._joined.clear()


def bad(text):
    return TelegramBadRequest(method=None, message=text)


def test_must_join_before_anything_but_support(club):
    tg = club.tg  # noqa: F811
    for text in ("/start", "سحب", "شحن", "حساباتي"):
        answer = tg.say(text)
        assert "@one_ch" in answer and "@two_ch" in answer and runner.get_state("b1", 7) == {}
    assert [r[0].url for r in tg.session.sent[-1].reply_markup.inline_keyboard[:2]] == ["https://t.me/one_ch", "https://t.me/two_ch"]
    club.status["@one_ch"] = "member"
    answer = tg.say("سحب")
    assert "@one_ch" not in answer and "@two_ch" in answer
    club.status["@two_ch"] = bad("Bad Request: PARTICIPANT_ID_INVALID")
    assert "@two_ch" in tg.say("سحب")
    assert tg.say("الدعم") and runner.get_state("b1", 7)["step"] == "support"
    club.status["@two_ch"] = "member"
    assert "سحب" in tg.say("سحب") and runner.get_state("b1", 7)["step"] == "withdraw_amount"
    asked = club.asked
    tg.say("سحب")
    assert club.asked == asked  # remembered for a few minutes


def test_a_player_who_already_paid_can_finish(club):
    club.status.update({"@one_ch": "member", "@two_ch": "member"})
    club.tg.say("شحن")
    club.tg.say("10")
    runner._joined.clear()
    club.status["@one_ch"] = "left"
    club.tg.say("TX-1")
    assert len(club.tg.info["bot_deposits"]) == 1


def test_joined_button(club, monkeypatch):
    answers = []

    async def answer(self, text=None, show_alert=None):
        answers.append(text)

    monkeypatch.setattr(CallbackQuery, "answer", answer)
    query = CallbackQuery(id="1", from_user=User(id=7, is_bot=False, first_name="A"), chat_instance="1", data="joined")

    def press():
        async def go():
            await runner.build_dispatcher("b1", club.tg.info).feed_update(runner._bots["b1"], Update(update_id=1, callback_query=query))
        asyncio.run(go())

    press()
    assert answers == [texts.NOT_JOINED] and club.tg.session.to(7) == []
    club.status.update({"@one_ch": "member", "@two_ch": "administrator"})
    press()
    assert answers[-1] is None and "أهلاً" in club.tg.session.to(7)[-1]


def test_a_broken_channel_locks_nobody_out(club):
    club.status.update({"@one_ch": bad("Bad Request: member list is inaccessible"), "@two_ch": "member"})
    for _ in range(3):
        assert "أهلاً" in club.tg.say("/start")
    alerts = club.tg.session.to(OWNER)
    assert len(alerts) == 1 and "@one_ch" in alerts[0]


def test_channel_form(club):
    c, info = _client(), club.tg.info

    def save(a, b=""):
        return str(c.post("/bots/b1/channels", data={"channel1": a, "channel2": b}).url)

    club.status["@one_ch"] = "administrator"
    assert "ch_err" in save("https://t.me/+AbCdEf123") and "ch_err" in save("@one_ch", "@two_ch")  # not an admin in the second
    assert info["channel2"] == "@two_ch"
    assert "ch_ok" in save("https://t.me/one_ch", "one_ch") and (info["channel1"], info["channel2"]) == ("@one_ch", "")
    assert "ch_ok" in save("") and runner.channels(info) == []
    cashier = _client(login=False)
    cashier.post("/bots/b1/channels", data={"channel1": "@one_ch"})
    assert runner.channels(info) == []
