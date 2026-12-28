"""Approved deposits going to the platform, against a small local server that answers like the Agent API document."""

import asyncio
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import agent, texts
from tests.test_conversation import OWNER, tg  # noqa: F401  (fixture)
from tests.test_panel import _client, clean_state, main, runner  # noqa: F401  (fixture)


class Platform:
    """mode is how depositToPlayer behaves."""

    def __init__(self):
        self.mode, self.token, self.calls, self.received = "ok", 0, [], []
        self.players = {"dog_1": "501", "dog_12": "502", "cat_1": "503"}
        self.currency, self.balance = "NPS", 3
        platform = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): ...

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                answer = platform.answer(self.path.rsplit("/", 1)[1], body, self.headers.get("Authorization"))
                if answer is None:
                    self.close_connection = True  # the connection drops without an answer
                    return
                code, data = answer
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def answer(self, name, body, auth):
        self.calls.append(name)
        error = {"status": True, "result": False, "notification": [{"content": "Not Supported Currency"}]}
        if name == "signIn":
            if body != {"username": "agent", "password": "pw"}:
                return 401, {"result": False, "notification": [{"content": "Invalid username or password."}]}
            self.token += 1
            claims = base64.urlsafe_b64encode(json.dumps({"affiliateId": "9", "n": self.token}).encode()).decode().rstrip("=")
            self.valid = f"h.{claims}.s"
            return 200, {"result": {"accessToken": self.valid, "refreshToken": "r"}}
        if auth != f"Bearer {self.valid}":
            return 200, {"result": "ex"}
        if name == "getPlayersForCurrentAgent":
            like = body["filter"]["userName"]["value"].lower()
            return 200, {"result": {"records": [{"playerId": i, "username": u} for u, i in self.players.items() if like in u]}}
        if name == "getPlayerBalanceById":
            return 200, {"result": [{"balance": self.balance, "currencyCode": self.currency, "main": True}]}
        if name == "getAgentAllWallets":
            return 200, {"result": [{"currencyCode": "NPS", "availability": "250.00"}]}
        if name == "registerPlayer":
            return 200, {"result": 1}
        assert name in ("depositToPlayer", "withdrawFromPlayer")
        assert (body["amount"] < 0) == (name == "withdrawFromPlayer")
        if self.mode == "refused":
            return 422, error
        if self.mode == "refused200":
            return 200, error
        self.received.append(body)  # in every other mode the money did move
        return {"ok": (200, {"result": {"balance": 1, "currencyCode": "USD"}}), "drop": None,
                "500": (500, b"oops"), "html": (200, b"<html>"), "odd": (200, {"result": 1})}[self.mode]


@pytest.fixture
def site(tg):  # noqa: F811
    platform = Platform()
    tg.info.update(agent_base_url=platform.url, agent_username="agent", agent_password="pw", auto_transfer=True)
    tg.player["accounts"] = [{"username": "dog_1", "password": "x", "on_site": True}]
    tg.info["bot_deposits"] = [{"id": "d1", "telegram_id": 7, "player": "p7", "amount": 20, "credit": 20,
                                "tx_id": "T1", "status": "verified", "time": "2026-01-01 10:00", "site_account": "dog_1"}]
    platform.tg, platform.info, platform.player = tg, tg.info, tg.player
    platform.approve = lambda: _client().post("/bots/b1/deposits/d1/approve", follow_redirects=False)
    yield platform
    platform.server.shutdown()
    platform.server.server_close()


def _decide(transfer, action):
    return _client().post(f"/bots/b1/transfers/{transfer['id']}/{action}", follow_redirects=False)


def test_approved_deposit_reaches_the_platform_once(site):
    site.player["deposit_bonus"] = {"code": "X", "percent": 10}
    for _ in range(3):
        site.approve()
    assert len(site.received) == 1
    body = site.received[0]
    assert (body["playerId"], body["amount"], body["currencyCode"], body["moneyStatus"]) == ("501", 22.0, "NPS", 5)
    assert site.player["balance"] == 100.0  # what was there before; the deposit is on the platform
    assert site.info["transfers"][0]["status"] == "sent"
    last = site.tg.session.to(7)[-1]
    assert "dog_1" in last and "22" not in last.split("dog_1")[1]
    assert "وصل للموقع" in site.tg.say("سجل عملياتي")
    assert json.loads(runner.STORE.read_text())["b1"]["transfers"][0]["status"] == "sent"


@pytest.mark.parametrize("mode", ["refused", "refused200"])
def test_refused_money_stays_in_the_bot_and_can_be_sent_again(site, mode):
    site.mode = mode
    site.approve()
    failed = site.info["transfers"][0]
    assert failed["status"] == "failed" and site.player["balance"] == 120.0
    assert "Not Supported Currency" in site.tg.session.to(OWNER)[-1] and "120 NPS" in site.tg.session.to(7)[-1]
    site.mode = "ok"
    _decide(failed, "refund")  # already back: must do nothing
    assert site.player["balance"] == 120.0
    _decide(failed, "retry")
    _decide(failed, "retry")
    assert len(site.received) == 1 and site.player["balance"] == 100.0
    assert [t["status"] for t in site.info["transfers"]] == ["sent", "retried"]


def test_retry_needs_the_money_to_still_be_there(site):
    site.mode = "refused"
    site.approve()
    site.player["balance"] = 5.0
    site.mode = "ok"
    assert "retry_err" in _decide(site.info["transfers"][0], "retry").headers["location"]
    assert site.received == [] and site.player["balance"] == 5.0


@pytest.mark.parametrize("mode", ["drop", "500", "html", "odd"])
def test_no_clear_answer_is_never_sent_again_or_refunded_by_itself(site, mode):
    site.mode = mode
    site.approve()
    site.approve()
    transfer = site.info["transfers"][0]
    assert transfer["status"] == "unclear" and len(site.received) == 1
    assert site.player["balance"] == 100.0  # not given back: it may be on the platform
    assert "3.00 NPS" in site.tg.session.to(OWNER)[-1]  # the balance before, to compare with
    assert "قيد التأكد" in site.tg.session.to(7)[-1]
    c = _client()
    assert "/bots/b1#transfers" in c.get("/").text and "لم يصل، أرجعه" in c.get("/bots/b1").text
    _decide(transfer, "retry")  # not allowed for unclear ones
    assert len(site.received) == 1


def test_owner_decides_an_unclear_transfer_once(site):
    site.mode = "drop"
    site.approve()
    transfer = site.info["transfers"][0]
    _decide(transfer, "arrived")
    _decide(transfer, "refund")
    assert transfer["status"] == "sent" and site.player["balance"] == 100.0
    transfer["status"] = "unclear"
    _decide(transfer, "refund")
    _decide(transfer, "refund")
    _decide(transfer, "arrived")
    assert transfer["status"] == "refunded" and site.player["balance"] == 120.0


@pytest.mark.parametrize("change", [
    {"currency": "EUR"}, {"players": {"dog_12": "502"}}, {"players": {}},
])
def test_wrong_wallet_or_player_sends_nothing(site, change):
    for key, value in change.items():
        setattr(site, key, value)
    site.approve()
    assert site.info["transfers"][0]["status"] == "failed" and site.player["balance"] == 120.0
    assert "depositToPlayer" not in site.calls


def test_platform_down_or_wrong_login_sends_nothing(site):
    site.info["agent_password"] = "bad"
    site.approve()
    assert site.info["transfers"][0]["status"] == "failed" and site.player["balance"] == 120.0
    site.info["agent_base_url"] = "http://127.0.0.1:1"
    with pytest.raises(agent.Refused):
        agent.send_to_player(site.info, "dog_1", 1, "x")


def test_a_second_login_cannot_break_a_transfer(site):
    """Registering a player signs in too, which kills the other token. The lock keeps them apart."""
    results = []

    def send():
        results.append(agent.send_to_player(site.info, "dog_1", 1, "x"))

    threads = [threading.Thread(target=send) for _ in range(4)]
    threads += [threading.Thread(target=runner._register_on_platform, args=(site.info, "new", "pw")) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(results) == 4


def test_restart_in_the_middle_becomes_unclear(site):
    transfer = runner.begin_transfer(site.info, site.player, 30, "dog_1", "d1")
    assert site.player["balance"] == 70.0 and transfer["status"] == "sending"
    asyncio.run(runner.close_interrupted_transfers([transfer]))
    assert transfer["status"] == "unclear" and site.player["balance"] == 70.0
    assert "غير مؤكد" in site.tg.session.to(OWNER)[-1] and site.received == []


def test_switch_off_or_no_account_keeps_the_old_behaviour(site):
    site.info["auto_transfer"] = False
    site.approve()
    assert site.player["balance"] == 120.0 and not site.info.get("transfers") and site.calls == []
    assert "120 NPS" in site.tg.session.to(7)[-1]
    assert "أرسل مبلغ" in site.tg.say("شحن")


def test_player_picks_the_account_before_paying(site):
    tg = site.tg  # noqa: F811
    site.info["bot_deposits"] = []
    site.player["accounts"] = []
    assert tg.say("شحن") == texts.ACCOUNT_FIRST
    site.player["accounts"] = [{"username": "dog_1", "on_site": True}, {"username": "local", "on_site": False}]
    assert "dog_1" in tg.say("شحن")  # only one real account: no question
    site.player["accounts"].append({"username": "cat_1", "on_site": True})
    assert tg.say("شحن") == texts.ASK_ACCOUNT and tg.buttons() == ["dog_1", "cat_1", "❌ إلغاء"]
    assert tg.say("local") == texts.PICK_ACCOUNT and "cat_1" in tg.buttons()
    for text in ("cat_1", "10", "TX-77"):
        tg.say(text)
    row = site.info["bot_deposits"][0]
    assert row["site_account"] == "cat_1"
    _client().post(f"/bots/b1/deposits/{row['id']}/approve")
    assert site.received[0]["playerId"] == "503"


def test_old_request_with_two_accounts_is_not_guessed(site):
    site.player["accounts"].append({"username": "cat_1", "on_site": True})
    del site.info["bot_deposits"][0]["site_account"]
    site.approve()
    assert site.player["balance"] == 120.0 and site.received == []


def test_connection_test_moves_nothing_and_switch_is_saved(site):
    c = _client()
    assert "250.00" in c.post("/bots/b1/agent/test").text
    assert "depositToPlayer" not in site.calls
    site.info["agent_password"] = "bad"
    assert "Invalid username" in c.post("/bots/b1/agent/test").text
    c.post("/bots/b1/settings", data={"agent_base_url": site.url, "agent_username": "agent"})
    assert site.info["auto_transfer"] is False
    c.post("/bots/b1/settings", data={"agent_base_url": site.url, "agent_username": "agent", "auto_transfer": "1"})
    assert site.info["auto_transfer"] is True and "checked" in c.get("/bots/b1").text


def test_only_the_owner_decides_transfers(site):
    site.mode = "drop"
    site.approve()
    c = _client(login=False)
    c.post(f"/bots/b1/transfers/{site.info['transfers'][0]['id']}/refund")
    c.post("/bots/b1/agent/test")
    assert site.info["transfers"][0]["status"] == "unclear" and "getAgentAllWallets" not in site.calls


# ── withdrawals from the platform ─────────────────────────────────────────────


@pytest.fixture
def rich(site):
    """300 NPS on the platform, nothing in the bot. confirm() walks to the summary for 50 NPS."""
    site.balance, site.player["balance"] = 300, 0.0

    def to_confirm(*first):
        for text in (*first, "50"):
            site.tg.say(text)
        return site.tg.say("ACC-1234")

    site.to_confirm = to_confirm
    return site


def test_withdraw_from_platform_becomes_a_normal_request(rich):
    intro = rich.tg.say("سحب")  # one account and an empty bot balance: no question
    assert "300 NPS" in intro and "dog_1" in intro
    summary = rich.to_confirm()
    assert "dog_1" in summary and "300 NPS" in summary and "<b>45 NPS</b>" in summary
    assert rich.received == [] and rich.info["withdraws"] == []
    assert "تم تسجيل" in rich.tg.say("✅ تأكيد")
    assert [(b["playerId"], b["amount"], b["currencyCode"]) for b in rich.received] == [("501", -50, "NPS")]
    row = rich.info["withdraws"][0]
    assert (row["amount"], row["net"], row["status"], row["destination"]) == (50, 45, "pending", "ACC-1234")
    assert rich.player["balance"] == 0 and rich.info["transfers"][0]["status"] == "sent"
    assert "45 NPS" in rich.tg.session.to(OWNER)[-1] and "dog_1" in rich.tg.session.to(OWNER)[-1]
    _client().post(f"/bots/b1/withdraws/{row['id']}/reject")
    assert rich.player["balance"] == 50


def test_double_tap_takes_the_money_once(rich):
    rich.to_confirm("سحب")
    rich.tg.many(*(rich.tg.update("✅ تأكيد") for _ in range(4)))
    assert len(rich.received) == 1 and len(rich.info["withdraws"]) == 1 and rich.player["balance"] == 0


@pytest.mark.parametrize("mode", ["refused", "refused200"])
def test_platform_refuses_a_withdrawal(rich, mode):
    rich.to_confirm("سحب")
    rich.mode = mode
    assert "لم يتم السحب" in rich.tg.say("تأكيد")
    assert rich.info["withdraws"] == [] and rich.player["balance"] == 0
    transfer = rich.info["transfers"][0]
    for action in ("retry", "refund", "arrived"):
        _decide(transfer, action)
    assert transfer["status"] == "failed" and rich.received == [] and rich.player["balance"] == 0


def test_money_spent_on_the_platform_before_confirming(rich):
    rich.to_confirm("سحب")
    rich.balance = 10
    assert "لم يعد يكفي" in rich.tg.say("تأكيد")
    assert "withdrawFromPlayer" not in rich.calls and rich.info["withdraws"] == [] and rich.tg.session.to(OWNER) == []


@pytest.mark.parametrize("mode", ["drop", "500", "html", "odd"])
def test_unclear_withdrawal_waits_for_the_owner(rich, mode):
    rich.to_confirm("سحب")
    rich.mode = mode
    assert rich.tg.say("تأكيد") == texts.SITE_WITHDRAW_UNCLEAR
    transfer = rich.info["transfers"][0]
    assert transfer["status"] == "unclear" and rich.info["withdraws"] == [] and rich.player["balance"] == 0
    assert "لا تدفع" in rich.tg.session.to(OWNER)[-1] and "300.00 NPS" in rich.tg.session.to(OWNER)[-1]
    assert "قيد التأكد" in rich.tg.say("سجل عملياتي") and "خرج المبلغ" in _client().get("/bots/b1").text
    if mode == "drop":
        _decide(transfer, "refund")
        _decide(transfer, "arrived")
        assert transfer["status"] == "refunded" and rich.info["withdraws"] == [] and rich.player["balance"] == 0
        return
    rich.info["withdraw_fee"] = 50  # changed later: the player still pays the fee they confirmed
    _decide(transfer, "arrived")
    _decide(transfer, "arrived")
    _decide(transfer, "refund")
    assert len(rich.info["withdraws"]) == 1 and rich.info["withdraws"][0]["net"] == 45 and rich.player["balance"] == 0
    assert len(rich.received) == 1


def test_limits_changed_while_unclear_keeps_the_money_in_the_bot(rich):
    rich.to_confirm("سحب")
    rich.mode = "drop"
    rich.tg.say("تأكيد")
    rich.info["min_withdraw"] = 500
    _decide(rich.info["transfers"][0], "arrived")
    assert rich.info["withdraws"] == [] and rich.player["balance"] == 50 and "50 NPS" in rich.tg.session.to(7)[-1]


def test_player_chooses_where_to_withdraw_from(rich):
    tg = rich.tg  # noqa: F811
    rich.player["balance"] = 80.0
    assert "80 NPS" in tg.say("سحب") and tg.buttons() == ["💰 رصيد البوت", "dog_1", "❌ إلغاء"]
    assert tg.say("nope") == texts.PICK_ACCOUNT
    rich.to_confirm("💰 رصيد البوت")
    tg.say("تأكيد")
    assert rich.player["balance"] == 30 and rich.received == [] and rich.info["withdraws"][0]["amount"] == 50
    tg.say("سحب")
    tg.say("dog_1")
    assert "300 NPS" in tg.say("301")  # more than the platform balance
    rich.to_confirm()
    tg.say("تأكيد")
    assert rich.player["balance"] == 30 and len(rich.received) == 1 and len(rich.info["withdraws"]) == 2


def test_switch_off_before_confirming_or_platform_down(rich):
    rich.to_confirm("سحب")
    rich.info["auto_transfer"] = False
    assert rich.tg.say("تأكيد") == texts.SITE_UNAVAILABLE and not rich.info.get("transfers")
    rich.info.update(auto_transfer=True, agent_base_url="http://127.0.0.1:1")
    assert rich.tg.say("سحب") == texts.SITE_UNAVAILABLE and runner.get_state("b1", 7) == {}


def test_restart_during_a_withdrawal(rich):
    transfer = runner.begin_site_withdraw(rich.info, rich.player, "dog_1", 50, 5, "ACC")
    asyncio.run(runner.close_interrupted_transfers([transfer]))
    _decide(transfer, "arrived")
    assert rich.info["withdraws"][0]["net"] == 45 and rich.received == []


# ── an agent whose wallet is in dollars ───────────────────────────────────────


@pytest.fixture
def dollars(site):
    """13,250 old pounds per dollar, so $1 = 132.50 NPS."""
    site.currency, site.balance = "USD", 300
    site.info.update(agent_currency="USD", syp_rate=13250, max_deposit=100000, max_withdraw=100000)
    site.info["bot_deposits"][0].update(amount=2650, credit=2650)
    return site


def test_deposit_is_sent_in_dollars(dollars):
    dollars.approve()
    body = dollars.received[0]
    assert (body["amount"], body["currencyCode"], body["currency"]) == (20.0, "USD", "USD")
    assert dollars.player["balance"] == 100.0 and "(20 USD)" in dollars.tg.session.to(7)[-1]
    assert "20 USD" in _client().get("/bots/b1").text


def test_old_pounds_are_a_separate_choice(site):
    site.info["agent_currency"] = "NPS1"
    site.approve()
    assert site.received[0]["amount"] == 2000.0


def test_nps_needs_no_dollar_rate(site):
    site.info["syp_rate"] = 0
    site.approve()
    assert site.received[0]["amount"] == 20.0


def test_withdrawal_reads_and_takes_dollars(dollars):
    tg = dollars.tg  # noqa: F811
    dollars.player["balance"] = 0.0
    assert "39,750 NPS" in tg.say("سحب")
    for text in ("39750", "ACC-1234", "تأكيد"):  # all of it
        tg.say(text)
    assert (dollars.received[0]["amount"], dollars.received[0]["currencyCode"]) == (-300.0, "USD")
    assert dollars.info["withdraws"][0]["amount"] == 39750


@pytest.mark.parametrize("balance", [0.01, 1, 99.99, 132.49, 1000, 7777.77, 39749.99])
@pytest.mark.parametrize("rate", [13250, 13333, 11987.5])
@pytest.mark.parametrize("currency", ["USD", "NPS100", "NPS1"])
def test_the_whole_balance_is_never_more_than_there_is(dollars, balance, rate, currency):
    dollars.currency = "USD" if currency == "USD" else "NPS"
    dollars.balance = balance
    dollars.info.update(syp_rate=rate, agent_currency=currency)
    shown = agent.player_balance(dollars.info, "dog_1")
    assert agent.to_site(dollars.info, shown)["site_amount"] <= balance if shown else balance < 1


@pytest.mark.parametrize("rate", [0, None, 132.5, float("nan")])
def test_a_strange_rate_moves_nothing(dollars, rate):
    dollars.info["syp_rate"] = rate
    dollars.approve()
    assert dollars.info["transfers"][0]["status"] == "failed" and dollars.player["balance"] == 2750.0
    dollars.player["balance"] = 0.0
    assert dollars.received == [] and dollars.tg.say("سحب") == texts.SITE_UNAVAILABLE


def test_amount_is_fixed_when_the_transfer_starts(dollars):
    dollars.player["balance"] = 2650.0
    transfer = runner.begin_transfer(dollars.info, dollars.player, 2650, "dog_1", "d1")
    dollars.info.update(syp_rate=20000, agent_currency="NPS100")
    asyncio.run(runner.run_transfer("b1", dollars.info, transfer))
    assert (dollars.received[0]["amount"], dollars.received[0]["currencyCode"]) == (20.0, "USD")


@pytest.mark.parametrize("wallet,choice", [("USD", "NPS100"), ("NPS", "USD")])
def test_wrong_choice_moves_nothing(dollars, wallet, choice):
    dollars.currency, dollars.info["agent_currency"] = wallet, choice
    dollars.approve()
    assert dollars.received == [] and dollars.player["balance"] == 2750.0


def test_unclear_transfer_tells_the_owner_dollars(dollars):
    dollars.mode = "drop"
    dollars.approve()
    message, html = dollars.tg.session.to(OWNER)[-1], _client().get("/bots/b1").text
    assert "20 USD" in message and "2,650 NPS" in message
    assert "هل رأيت 20 USD في حساب dog_1" in html and "سيعود 2,650 NPS" in html


def test_currency_is_chosen_on_the_bot_page(site):
    c, form = _client(), {"agent_base_url": site.url, "agent_username": "agent"}
    assert 'value="NPS100" selected>NPS</option>' in c.get("/bots/b1").text  # the default
    c.post("/bots/b1/settings", data={**form, "agent_currency": "USD"})
    assert "الموجود: NPS" in c.post("/bots/b1/agent/test").text
    c.post("/bots/b1/settings", data={**form, "agent_currency": "NPS1"})
    for bad in ({}, {"agent_currency": "EUR"}):
        c.post("/bots/b1/settings", data={**form, **bad})
        assert site.info["agent_currency"] == "NPS1"
    assert 'value="NPS1" selected' in c.get("/bots/b1").text
    site.info["agent_currency"] = "NPS100"
    page = c.get("/bots/b1").text  # the new pound is simply "NPS"; the old one is only shown to a bot that has it
    assert "NPS1\"" not in page and "سورية جديدة" not in page


def test_save_and_test_uses_what_was_just_typed(site):
    for key in ("agent_base_url", "agent_username", "agent_password"):
        site.info[key] = ""
    c = _client()
    html = c.post("/bots/b1/settings", data={"then": "test"}).text
    assert "املأ هذه الخانات أولاً: Base URL، Agent username، Agent password" in html
    html = c.post("/bots/b1/settings", data={"then": "test", "agent_base_url": site.url + "/login?x=1", "agent_username": "agent",
                                             "agent_password": "pw", "agent_currency": "NPS100"}).text
    assert "الاتصال يعمل" in html and "250.00" in html and site.info["agent_base_url"] == site.url
    site.info["syp_rate"] = 13000
    assert "بيانات الدخول صحيحة" in c.post("/bots/b1/settings", data={
        "then": "test", "agent_base_url": site.url, "agent_username": "agent", "agent_currency": "USD"}).text


@pytest.mark.parametrize("typed", ["Agents.Site.com", " https://agents.site.com/ ", "agents.site.com/login", "HTTPS://agents.site.com/#/x"])
def test_address_is_cleaned(typed):
    assert agent.clean_url(typed) == "https://agents.site.com"
    assert agent.clean_url("  ") == ""
