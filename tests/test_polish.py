"""Support replies, input checks, bad bot tokens, error pages and number/date display."""

import asyncio

import pytest

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture)


def _support_bot():
    return _bot(support=[{"id": "s1", "player": "p7", "telegram_id": 7, "text": "help me", "time": "2026-01-01 10:00"}])


def _fake_notify(monkeypatch, delivered):
    sent = []

    async def notify(bot_id, telegram_id, text):
        sent.append((bot_id, telegram_id, text))
        return delivered

    monkeypatch.setattr(main, "notify", notify)
    return sent


def test_support_message_is_shown_and_can_be_answered_once(monkeypatch):
    info = _support_bot()
    sent = _fake_notify(monkeypatch, True)
    c = _client()
    assert "/bots/b1#support" in c.get("/").text
    assert "help me" in c.get("/bots/b1").text
    c.post("/bots/b1/support/s1/reply", data={"text": "done"})
    c.post("/bots/b1/support/s1/reply", data={"text": "again"})
    assert len(sent) == 1 and sent[0][1] == 7 and "done" in sent[0][2]
    assert info["support"][0]["reply"] == "done"
    assert "/bots/b1#support" not in c.get("/").text


def test_undelivered_reply_is_not_marked_as_answered(monkeypatch):
    info = _support_bot()
    _fake_notify(monkeypatch, False)
    r = _client().post("/bots/b1/support/s1/reply", data={"text": "hi"}, follow_redirects=False)
    assert "reply_err=1" in r.headers["location"] and "reply" not in info["support"][0]


def test_only_the_owner_can_answer_support(monkeypatch):
    _support_bot()
    sent = _fake_notify(monkeypatch, True)
    main.CASHIERS["cash9"] = {"password_hash": main.hash_password("cashier-pass-9"), "name": "x"}
    c = _client(login=False)
    c.post("/login", data={"username": "cash9", "password": "cashier-pass-9"})
    c.post("/bots/b1/support/s1/reply", data={"text": "x"})
    assert sent == []


def test_bad_token_is_refused_and_creates_nothing():
    c = _client()
    before = set(main.CASHIERS)
    r = c.post("/bots/new", data={"name": "My bot", "token": "not:a token", "generate": "1"})
    assert r.status_code == 200 and "التوكن غير صحيح" in r.text and 'value="My bot"' in r.text
    assert main.BOTS == {} and set(main.CASHIERS) == before


def test_one_broken_bot_does_not_stop_the_others(monkeypatch):
    started = []

    async def start_bot(bot_id, info):
        if bot_id == "bad":
            raise RuntimeError("boom")
        started.append(bot_id)

    monkeypatch.setattr(runner, "start_bot", start_bot)
    bots = {"bad": {}, "good": {}}
    asyncio.run(runner.start_all(bots))
    assert started == ["good"] and bots["bad"]["status"].startswith("error")


@pytest.mark.parametrize("bad", [
    {"min_deposit": 100, "max_deposit": 10}, {"withdraw_fee": 150}, {"max_withdraw": "nan"}, {"min_deposit": -1},
])
def test_impossible_limits_are_not_saved(bad):
    info = _bot()
    data = {"min_deposit": 5, "max_deposit": 100, "min_withdraw": 5, "max_withdraw": 100, "withdraw_fee": 1, **bad}
    before = dict(main.SETTINGS)
    c = _client()
    for url in ("/prices", "/bots/b1/settings"):
        r = c.post(url, data=data, follow_redirects=False)
        assert r.headers["location"].endswith("?bad=1")
    assert main.SETTINGS == before and info["withdraw_fee"] == 10


@pytest.mark.parametrize("amount", ["nan", "inf"])
def test_amounts_that_are_not_numbers_are_refused(amount):
    info = _bot()
    c = _client()
    c.post("/deposits", data={"player": "p", "amount": amount, "tx_id": "N1"})
    assert runner.load_deposits() == []
    assert c.post("/players/b1/7/adjust", data={"amount": amount}).status_code == 200
    assert info["players"]["7"]["balance"] == 100.0


def test_offer_checks():
    runner.save_offers([])
    c = _client()
    base = {"title": "x", "code": "abc", "kind": "percent", "value": 10}
    assert "saved" in c.post("/offers", data=base, follow_redirects=False).headers["location"]
    assert "dup" in c.post("/offers", data={**base, "code": " ABC "}, follow_redirects=False).headers["location"]
    for change in ({"value": 0}, {"value": 101}, {"value": -5, "kind": "fixed"}, {"max_uses": 0}):
        r = c.post("/offers", data={**base, "code": "new", **change}, follow_redirects=False)
        assert "bad" in r.headers["location"], change
    assert len(runner.load_offers()) == 1


def test_friendly_error_pages():
    c = _client()
    r = c.get("/no-such-page")
    assert r.status_code == 404 and "الصفحة غير موجودة" in r.text
    r = c.post("/deposits", data={"player": "p"})
    assert r.status_code == 422 and "بيانات غير صحيحة" in r.text
    assert _client(login=False).get("/no-such-page").status_code == 404


def test_display_filters():
    assert main.num_filter(13250.0) == "13,250" and main.num_filter(40.5) == "40.5" and main.num_filter(None) == "0"
    assert main.nps_filter(1250) == '<bdi dir="ltr">1,250 NPS</bdi>' and main.per_dollar_filter(13250) == "132.50"
    assert "2026-01-02 06:04" in main.when_filter("2026-01-02T03:04:05Z")  # shown in Syria time
    assert "<script>" not in main.when_filter("<script>")
