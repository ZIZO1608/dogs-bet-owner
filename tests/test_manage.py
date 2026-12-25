"""Bot management (name, token, restart, cashier reset, delete), general ShamCash values and Syria time."""

import asyncio
from datetime import timedelta

import pytest

from app import texts
from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture)

TOKEN = "123456:ABC-def"


@pytest.fixture(autouse=True)
def fake_bots(monkeypatch):
    calls = []

    async def start_bot(bot_id, info):
        calls.append(("start", bot_id, info.get("token")))

    async def stop_bot(bot_id):
        calls.append(("stop", bot_id))

    monkeypatch.setattr(main, "start_bot", start_bot)
    monkeypatch.setattr(main, "stop_bot", stop_bot)
    runner.DELETED.unlink(missing_ok=True)
    main.CASHIERS.clear()
    shared = {k: "" for k in ("shamcash_secret1", "shamcash_secret2", "shamcash_secret3", "shamcash_api_key")}
    main.SETTINGS.update(shared)
    yield calls
    main.CASHIERS.clear()
    runner.DELETED.unlink(missing_ok=True)
    main.SETTINGS.update(shared)


def _cashier(password="old-password"):
    main.CASHIERS["cash1"] = {"password_hash": main.hash_password(password), "name": "x"}
    c = _client(login=False)
    c.post("/login", data={"username": "cash1", "password": password})
    return c


def test_rename_and_new_token_keep_players(fake_bots):
    info = _bot(token="1:old")
    c = _client()
    c.post("/bots/b1/identity", data={"name": "New", "token": TOKEN})
    assert (info["name"], info["token"]) == ("New", TOKEN) and info["players"]["7"]["balance"] == 100.0
    c.post("/bots/b1/identity", data={"name": "New2", "token": ""})
    assert info["token"] == TOKEN and len(fake_bots) == 2
    assert TOKEN not in c.get("/bots/b1").text


def test_bad_or_duplicate_token_changes_nothing(fake_bots):
    info = _bot(token="1:old")
    main.BOTS["b2"] = {"id": "b2", "name": "B2", "token": TOKEN}
    c = _client()
    for token in ("junk", "123456:other-key"):  # same Telegram bot as b2
        r = c.post("/bots/b1/identity", data={"name": "X", "token": token}, follow_redirects=False)
        assert "token_err" in r.headers["location"]
    assert info["token"] == "1:old" and info["name"] == "Test" and fake_bots == []
    assert "مستخدم في بوت آخر" in c.post("/bots/new", data={"name": "C", "token": TOKEN, "generate": "1"}).text


def test_cashier_reset_changes_password_and_signs_out():
    _bot(cashier_user="cash1")
    cashier = _cashier()
    assert cashier.get("/deposits", follow_redirects=False).status_code == 200
    owner = _client()
    page = owner.post("/bots/b1/cashier/reset").text
    assert cashier.get("/deposits", follow_redirects=False).status_code == 307
    assert not main.check_password("old-password", main.CASHIERS["cash1"]["password_hash"])
    password = page.split('<b class="mono">')[1].split("</b>")[0]
    again = _client(login=False)
    again.post("/login", data={"username": "cash1", "password": password})
    assert again.get("/deposits", follow_redirects=False).status_code == 200
    assert password not in owner.get("/bots/b1").text  # shown once


def test_delete_needs_the_name_then_archives(fake_bots):
    _bot(cashier_user="cash1", bot_deposits=[{"id": "d1", "tx_id": "USED-1", "status": "approved"}])
    cashier = _cashier()
    c = _client()
    c.post("/bots/b1/delete", data={"confirm_name": "wrong"})
    assert "b1" in main.BOTS and fake_bots == []
    c.post("/bots/b1/delete", data={"confirm_name": "Test"})
    assert main.BOTS == {} and runner.load_bots() == {} and "cash1" not in main.CASHIERS
    assert fake_bots == [("stop", "b1")]
    assert runner.load_deleted()[0]["players"]["7"]["balance"] == 100.0
    assert runner.tx_already_used("used-1")  # an old transfer can't be credited again in another bot
    assert cashier.get("/deposits", follow_redirects=False).status_code == 307


def test_cashier_cannot_manage_bots(fake_bots):
    info = _bot(cashier_user="cash1")
    cashier = _cashier()
    for path, data in (("identity", {"name": "X"}), ("restart", {}), ("cashier/reset", {}), ("delete", {"confirm_name": "Test"})):
        cashier.post(f"/bots/b1/{path}", data=data)
    assert info["name"] == "Test" and "b1" in main.BOTS and fake_bots == []


def test_general_shamcash_values_are_a_fallback():
    c = _client()
    c.post("/settings", data={"shamcash_secret1": "GENERAL", "shamcash_api_key": "KEY-general"})
    assert runner.shamcash_secrets({}) == ["GENERAL"] and "GENERAL" in texts.pay_shamcash({}, 5, runner.shamcash_secrets({}))
    assert runner.shamcash_secrets({"shamcash_secret2": "OWN"}) == ["OWN"]
    assert runner.shamcash_api_key({}) == "KEY-general" and runner.shamcash_api_key({"shamcash_api_key": "own"}) == "own"
    assert "KEY-general" not in c.get("/settings").text
    c.post("/settings", data={"shamcash_secret1": "GENERAL"})
    assert runner.shamcash_api_key({}) == "KEY-general"  # empty box keeps it


def test_times_are_syria_time():
    assert runner.now_local().utcoffset() == timedelta(hours=3)


def test_stop_bot_waits_until_polling_has_ended():
    events = []

    async def scenario():
        async def poll():
            try:
                await asyncio.sleep(60)
            finally:
                await asyncio.sleep(0.01)
                events.append("closed")
        runner._tasks["x"] = asyncio.create_task(poll())
        await asyncio.sleep(0)
        await runner.stop_bot("x")
        events.append("stopped")

    asyncio.run(scenario())
    assert events == ["closed", "stopped"] and "x" not in runner._tasks


def test_adjustments_are_listed():
    _bot()
    c = _client()
    c.post("/players/b1/7/adjust", data={"amount": "5", "reason": "welcome gift"})
    assert "welcome gift" in c.get("/bots/b1").text


def test_failed_transfer_can_be_resent_from_a_phone():
    _bot(transfers=[{"id": "t1", "deposit_id": "d1", "player": "p7", "telegram_id": 7, "account": "acc", "amount": 5, "status": "failed", "time": ""}])
    page = _client().get("/bots/b1").text
    # On phones an action cell without .actions is hidden, so the button must be inside one.
    assert '<div class="actions"><form method="post" action="/bots/b1/transfers/t1/retry">' in page


def test_tour_text_and_button_follow_the_role():
    _bot()
    owner = _client().get("/").text
    assert "data-tour-start" in owner and "owner-withdraws" in owner and '"/bots/b1"' in owner
    cashier = _cashier().get("/").text
    assert "cashier-deposit" in cashier and "owner-" not in cashier
    assert "site-tour" not in _client(login=False).get("/login").text


def test_only_the_owner_changes_prices(monkeypatch):
    monkeypatch.setattr(main, "fetch_market_rate", lambda: pytest.fail("a cashier must not refresh the rate"))
    info = _bot(cashier_user="cash1", withdraw_fee=15)
    before = dict(main.SETTINGS)
    cashier = _cashier()
    new = {"min_deposit": 1, "max_deposit": 2, "min_withdraw": 1, "max_withdraw": 2, "withdraw_fee": 0}
    for r in (cashier.get("/prices", follow_redirects=False), cashier.post("/prices", data=new, follow_redirects=False),
              cashier.post("/prices/refresh", data={"side": "buy"}, follow_redirects=False)):
        assert (r.status_code, r.headers["location"]) == (303, "/")
    assert main.SETTINGS == before and info["withdraw_fee"] == 15
    for url in ("/", "/deposits"):
        assert 'href="/prices"' not in cashier.get(url).text
    assert 'href="/prices"' in _client().get("/").text and _client().get("/prices").status_code == 200


def test_failed_transfer_can_be_resent_from_a_phone():
    _bot(transfers=[{"id": "t1", "deposit_id": "d1", "player": "p7", "telegram_id": 7, "account": "acc", "amount": 5, "status": "failed", "time": ""}])
    page = _client().get("/bots/b1").text
    # On phones an action cell without .actions is hidden, so the button must be inside one.
    assert '<div class="actions"><form method="post" action="/bots/b1/transfers/t1/retry">' in page
