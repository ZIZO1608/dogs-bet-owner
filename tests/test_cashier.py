"""A cashier handles the money requests of their own bot, and nothing else."""

import pytest

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture; sets DATA_DIR)


def _rows():
    who = {"player": "p7", "telegram_id": 7, "time": "2026-01-01 10:00"}
    return {
        "bot_deposits": [{"id": "d1", **who, "amount": 50, "credit_usd": 40, "tx_id": "T1", "status": "verified"}],
        "withdraws": [{"id": "w1", **who, "amount": 30, "fee": 3, "net": 27, "destination": "SC-1", "status": "pending"}],
        "support": [{"id": "s1", **who, "text": "hello-from-p7"}],
    }


@pytest.fixture(autouse=True)
def two_bots(monkeypatch):
    sent = []

    async def notify(bot_id, telegram_id, text, keyboard=None):
        sent.append((bot_id, telegram_id, text))
        return True

    monkeypatch.setattr(main, "notify", notify)
    main.CASHIERS.clear()
    for name in ("ali", "omar", "nobot"):
        main.CASHIERS[name] = {"password_hash": main.hash_password("long-password"), "name": name}
    _bot(cashier_user="ali", name="Bot Ali", **_rows())
    main.BOTS["b2"] = {**main.BOTS["b1"], **_rows(), "id": "b2", "name": "Bot Omar", "cashier_user": "omar",
                       "players": {"7": {"telegram_id": 7, "username": "other-player", "balance": 5.0, "accounts": []}}}
    yield sent
    main.CASHIERS.clear()


def _login(name):
    c = _client(login=False)
    c.post("/login", data={"username": name, "password": "long-password"})
    return c


def _post(c, path, **data):
    return c.post(path, data=data, follow_redirects=False)


DECISIONS = ["deposits/d1/approve", "deposits/d1/reject", "withdraws/w1/paid", "withdraws/w1/reject", "support/s1/reply"]


def test_approves_and_pays_for_the_own_bot(two_bots):
    c, info = _login("ali"), main.BOTS["b1"]
    r = _post(c, "/bots/b1/deposits/d1/approve", next="/deposits?status=open")
    assert r.headers["location"] == "/deposits?status=open"
    assert info["players"]["7"]["balance"] == 140.0 and info["bot_deposits"][0]["by"] == "ali"
    _post(c, "/bots/b1/withdraws/w1/paid")
    assert (info["withdraws"][0]["status"], info["withdraws"][0]["by"]) == ("paid", "ali")
    r = _post(c, "/bots/b1/support/s1/reply", text="hi")
    assert r.headers["location"] == "/support?replied=1#support" and info["support"][0]["by"] == "ali"
    assert len(two_bots) == 3 and {b for b, *_ in two_bots} == {"b1"}
    saved = runner.load_bots()["b1"]
    assert saved["withdraws"][0]["by"] == "ali" and saved["bot_deposits"][0]["by"] == "ali"
    home = _client().get("/").text  # the owner sees what the cashier did today
    row = home[home.index('data-label="الكاشير">ali'):].split("</tr>")[0]
    assert "40.00$" in row and "27.00$" in row
    assert "ali" in _client().get("/withdraws?status=paid").text.split("<tbody>")[1]


def test_rejecting_gives_the_money_back():
    c, info = _login("ali"), main.BOTS["b1"]
    _post(c, "/bots/b1/withdraws/w1/reject")
    _post(c, "/bots/b1/deposits/d1/reject")
    assert info["players"]["7"]["balance"] == 130.0
    assert [info[k][0]["status"] for k in ("withdraws", "bot_deposits")] == ["rejected", "rejected"]


@pytest.mark.parametrize("path", DECISIONS)
@pytest.mark.parametrize("name", ["omar", "nobot", None])
def test_nobody_else_can_decide(two_bots, path, name):
    c = _login(name) if name else _client(login=False)
    before = repr(main.BOTS)
    r = _post(c, f"/bots/b1/{path}", text="x")
    assert r.status_code == 303 and r.headers["location"] == "/" and repr(main.BOTS) == before and two_bots == []


def test_pages_show_only_the_own_bot():
    c = _login("ali")
    for url in ("/", "/deposits?status=all", "/withdraws?status=all", "/users", "/users?bot=b2", "/users?q=other", "/support"):
        html = c.get(url).text
        assert "Bot Omar" not in html and "other-player" not in html, url
    assert "hello-from-p7" in c.get("/support").text and "p7" in c.get("/users").text
    assert "/bots/b1/withdraws/w1/paid" in c.get("/withdraws").text
    assert "/bots/b1/deposits/d1/approve" in c.get("/deposits").text
    assert main.nav_counts("ali") == {"deposits": 1, "withdraws": 1, "support": 1}
    assert main.nav_counts("nobot") == {"deposits": 0, "withdraws": 0, "support": 0}
    for url in ("/", "/deposits", "/withdraws", "/users", "/support"):
        assert _login("nobot").get(url).status_code == 200 and "Bot Ali" not in _login("nobot").get(url).text


def test_owner_only_powers_stay_with_the_owner():
    info = main.BOTS["b1"]
    info["transfers"] = [{"id": "t1", "telegram_id": 7, "amount": 10, "account": "x", "deposit_id": "d", "status": "unclear"}]
    info["token"], info["shamcash_secret1"], info["agent_password"] = "123:TOKENTOKEN", "SHAMSECRET", "AGENTPASS"
    c = _login("ali")
    c.post("/deposits", data={"player": "p7", "amount": 5, "tx_id": "MAN-1"})
    manual = runner.load_deposits()[0]["id"]
    before = repr(main.BOTS)
    for path, data in (("/players/b1/7/adjust", {"amount": 500}), ("/players/b1/7/ban", {}), ("/bots/b1/transfers/t1/arrived", {}),
                       ("/bots/b1/transfers/t1/refund", {}), (f"/deposits/{manual}/approve", {}), ("/bots/b1/restart", {}),
                       ("/bots/b1/settings", {"withdraw_fee": 0}), ("/bots/b1/agent/test", {})):
        _post(c, path, **data)
    assert repr(main.BOTS) == before and runner.load_deposits()[0]["status"] == "pending"
    for url in ("/", "/deposits", "/withdraws", "/users", "/support", "/bots", "/bots/b1", "/settings"):
        html = c.get(url).text
        assert not any(word in html for word in ("TOKENTOKEN", "SHAMSECRET", "AGENTPASS", "/adjust", "/ban\"")), url


def test_the_second_person_hears_that_it_was_already_decided(two_bots):
    cashier, owner = _login("ali"), _client()
    _post(owner, "/bots/b1/withdraws/w1/paid")
    r = _post(cashier, "/bots/b1/withdraws/w1/paid", next="/withdraws?status=pending")
    assert r.headers["location"] == "/withdraws?status=pending&late=owner" and len(two_bots) == 1
    assert "قرّر بشأنه" in cashier.get(r.headers["location"]).text
    _post(cashier, "/bots/b1/deposits/d1/approve")
    for action in ("approve", "reject"):
        r = _post(owner, f"/bots/b1/deposits/d1/{action}")
        assert r.headers["location"] == "/bots/b1?late=ali"
    assert main.BOTS["b1"]["players"]["7"]["balance"] == 140.0 and main.BOTS["b1"]["bot_deposits"][0]["status"] == "approved"


def test_a_new_password_stops_the_old_cashier():
    c = _login("ali")
    _client().post("/bots/b1/cashier/reset")
    _post(c, "/bots/b1/deposits/d1/approve")
    assert main.BOTS["b1"]["bot_deposits"][0]["status"] == "verified"


def test_owner_goes_to_the_bot_page_for_support():
    assert _client().get("/support", follow_redirects=False).headers["location"] == "/bots"
    assert _client(login=False).get("/support", follow_redirects=False).headers["location"] == "/login"
