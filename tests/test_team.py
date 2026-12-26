"""Sub-owners: they see every bot's work, change only what the owner ticked, and never touch bots or secrets."""

import copy
import re

import pytest

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture; sets DATA_DIR)

SECRETS = {"token": "123:TOKENTOKEN", "shamcash_secret1": "SHAMSECRET", "agent_password": "AGENTPASS", "agent_username": "AGENTUSER"}
# permission -> every form it opens
OPENS = {
    "requests": [("/bots/b1/deposits/d1/approve", {}), ("/bots/b1/deposits/d1/reject", {}), ("/bots/b1/withdraws/w1/paid", {}),
                 ("/bots/b1/withdraws/w1/reject", {}), ("/bots/b1/support/s1/reply", {"text": "hi"}),
                 ("/deposits", {"player": "x", "amount": 5, "tx_id": "NEW-1"}), ("/deposits/m1/approve", {}), ("/deposits/m1/reject", {})],
    "coupons": [("/offers", {"title": "t", "code": "NEW", "value": 5}), ("/offers/o1/toggle", {}), ("/offers/o1/delete", {})],
    "prices": [("/prices", {"withdraw_fee": 3}), ("/prices/refresh", {"side": "buy"})],
    "players": [("/players/b1/7/adjust", {"amount": 5}), ("/players/b1/7/ban", {})],
}
OWNER_ONLY = [("/bots/new", {"name": "x"}), ("/bots/main", {"token": "1:x"}), ("/bots/main/remove", {}), ("/bots/auto/x/cancel", {}),
              ("/bots/b1/settings", {"withdraw_fee": 1}), ("/bots/b1/identity", {"name": "x"}), ("/bots/b1/restart", {}),
              ("/bots/b1/cashier/reset", {}), ("/bots/b1/delete", {"confirm_name": "Test"}), ("/bots/b1/transfers/t1/arrived", {}),
              ("/bots/b1/transfers/t1/refund", {}), ("/bots/b1/agent/test", {}), ("/settings", {"shamcash_secret1": "x"}),
              ("/settings/owner", {"owner_telegram_id": "123456"}), ("/team", {"username": "friend"}),
              ("/team/sub1/save", {"can": "players"}), ("/team/sub1/reset", {}), ("/team/sub1/delete", {})]


@pytest.fixture(autouse=True)
def world(monkeypatch):
    async def notify(*args, **kwargs):
        return True

    monkeypatch.setattr(main, "notify", notify)
    monkeypatch.setattr(main, "fetch_market_rate", lambda: {"buy": 12000, "sell": 13000, "timestamp": ""})
    settings = copy.deepcopy(main.SETTINGS)
    main.CASHIERS.clear()
    main.SUBS.clear()
    who = {"player": "p7", "telegram_id": 7, "time": "2026-01-01 10:00"}
    _bot(cashier_user="ali", status="error: TELEGRAMERROR", **SECRETS,
         bot_deposits=[{"id": "d1", **who, "amount": 50, "credit_usd": 40, "tx_id": "T1", "status": "verified"}],
         withdraws=[{"id": "w1", **who, "amount": 30, "fee": 3, "net": 27, "destination": "SC-1", "status": "pending"}],
         support=[{"id": "s1", **who, "text": "help"}],
         transfers=[{"id": "t1", **who, "amount": 10, "account": "x", "deposit_id": "d", "status": "unclear"}])
    runner.save_offers([{"id": "o1", "title": "t", "code": "OLD", "kind": "fixed", "value": 1, "max_uses": 5, "used": 0, "active": True}])
    runner.save_deposits([{"id": "m1", "player": "p", "amount": 5, "currency": "USD", "tx_id": "M1", "cashier": "ali", "status": "pending", "time": "2026-01-01 10:00"}])
    yield
    main.SETTINGS.clear()
    main.SETTINGS.update(settings)
    main.CASHIERS.clear()
    main.SUBS.clear()
    runner.save_offers([])


def _everything():
    return repr((main.BOTS, main.SETTINGS, main.SUBS, main.CASHIERS, runner.load_offers(), runner.load_deposits()))


def _sub(*can, name="sub1"):
    """Made the way the owner makes one."""
    page = _client().post("/team", data={"username": name, "can": list(can)}).text
    password = re.search(r'<b class="mono">([^<]+)</b>', page).group(1)
    return _login(name, password), password


def _login(name, password):
    c = _client(login=False)
    c.post("/login", data={"username": name, "password": password})
    return c


def _post(c, path, data):
    return c.post(path, data=data, follow_redirects=False)


@pytest.mark.parametrize("given", [None, *OPENS])
def test_only_the_ticked_things_can_be_changed(given):
    c, _ = _sub(*([given] if given else []))
    for permission, forms in OPENS.items():
        if permission == given:
            continue
        for path, data in forms:
            before = _everything()
            assert _post(c, path, data).status_code in (303, 307), path
            assert _everything() == before, path


@pytest.mark.parametrize("path, data", [(p, d) for forms in OPENS.values() for p, d in forms])
def test_every_tick_opens_its_forms(path, data):
    permission = next(k for k, forms in OPENS.items() if (path, data) in forms)
    c, _ = _sub(permission)
    before = _everything()
    _post(c, path, data)
    assert _everything() != before


@pytest.mark.parametrize("path, data", OWNER_ONLY)
def test_bots_secrets_and_the_team_stay_with_the_owner(path, data):
    c, _ = _sub(*main.PERMISSIONS)
    before = _everything()
    _post(c, path, data)
    assert _everything() == before


@pytest.mark.parametrize("can", [[], list(main.PERMISSIONS)])
def test_pages_show_the_work_but_no_secrets(can):
    c, _ = _sub(*can)
    for url in ("/", "/deposits", "/withdraws", "/users", "/support", "/prices", "/offers", "/bots"):
        r = c.get(url, follow_redirects=False)
        assert r.status_code == 200, url
        for word in (*SECRETS.values(), "TELEGRAMERROR", "/bots/new", 'href="/bots/b1', "/bots/main", 'href="/settings"', 'href="/team"', "new-token"):
            assert word not in r.text, (url, word)
        if not can:
            assert 'method="post"' not in r.text or url == "/prices", url
            assert "حفظ لكل البوتات" not in r.text
    for url in ("/bots/new", "/bots/b1", "/bots/auto/x", "/settings", "/team"):
        assert c.get(url, follow_redirects=False).status_code in (303, 307), url
    assert "p7" in c.get("/users").text and "OLD" in c.get("/offers").text


def test_names_are_kept_and_shown_to_the_owner():
    c, _ = _sub(*main.PERMISSIONS)
    _post(c, "/bots/b1/deposits/d1/approve", {})
    _post(c, "/deposits/m1/approve", {})
    _post(c, "/offers", {"title": "t", "code": "SUBCODE", "value": 5})
    _post(c, "/prices", {"withdraw_fee": 3})
    _post(c, "/players/b1/7/adjust", {"amount": 5, "reason": "gift"})
    info = main.BOTS["b1"]
    assert info["bot_deposits"][0]["by"] == info["adjustments"][0]["by"] == "sub1" and runner.load_deposits()[0]["by"] == "sub1"
    owner = _client()
    for url in ("/", "/offers", "/prices", "/bots/b1", "/deposits"):
        assert "sub1" in owner.get(url).text, url


def test_a_sub_owner_cannot_approve_their_own_manual_entry():
    c, _ = _sub("requests")
    _post(c, "/deposits", {"player": "x", "amount": 5, "tx_id": "MINE"})
    row = runner.load_deposits()[0]
    assert row["cashier"] == "sub1"
    _post(c, f"/deposits/{row['id']}/approve", {})
    assert runner.load_deposits()[0]["status"] == "pending" and f"/deposits/{row['id']}/approve" not in c.get("/deposits").text
    _post(_client(), f"/deposits/{row['id']}/approve", {})
    assert runner.load_deposits()[0]["status"] == "approved"


def test_changes_apply_at_once_to_someone_already_logged_in():
    c, old = _sub("coupons")
    owner = _client()
    _post(owner, "/team/sub1/save", {})
    _post(c, "/offers/o1/delete", {})
    assert len(runner.load_offers()) == 1  # the tick was taken away
    new = re.search(r'<b class="mono">([^<]+)</b>', owner.post("/team/sub1/reset").text).group(1)
    assert c.get("/", follow_redirects=False).headers["location"] == "/login"
    assert _login("sub1", old).get("/", follow_redirects=False).status_code == 307
    c = _login("sub1", new)
    assert c.get("/", follow_redirects=False).status_code == 200
    _post(owner, "/team/sub1/delete", {})
    assert c.get("/", follow_redirects=False).headers["location"] == "/login"
    main.time.sleep(0.01)
    _sub(*main.PERMISSIONS)  # somebody new gets the same name: the old login must not come back
    assert c.get("/", follow_redirects=False).headers["location"] == "/login"


def test_password_is_shown_once_and_only_a_hash_is_saved():
    _, password = _sub()
    assert password not in _client().get("/team").text
    saved = main.SUBS_FILE.read_text()
    assert "sub1" in saved and password not in saved


@pytest.mark.parametrize("name", ["owner", "OWNER", "ali", "cashier", "cashier_9f2a", "ab", "has space", "<b>x</b>", "a/b", "سامي", ""])
def test_bad_or_taken_names_are_refused(name):
    main.CASHIERS["ali"] = {"password_hash": "x"}
    r = _post(_client(), "/team", {"username": name})
    assert "err=" in r.headers["location"] and not main.SUBS


def test_a_new_bot_cannot_take_a_sub_owners_name():
    _sub("coupons")
    _post(_client(), "/bots/new", {"name": "x", "cashier_user": "sub1", "cashier_pass": "long-password"})
    assert "sub1" not in main.CASHIERS and len(main.BOTS) == 1


def test_unknown_permissions_are_ignored():
    _post(_client(), "/team", {"username": "sub2", "can": ["coupons", "bots"]})
    assert main.SUBS["sub2"]["can"] == ["coupons"]


def _tours(html):
    return re.findall(r'^    \{ id: "([\w-]+)"', html, re.M)


def test_every_account_gets_tours_for_exactly_its_own_pages():
    main.CASHIERS["ali"] = main.CASHIERS["shared"] = {"password_hash": main.hash_password("long-password")}
    pages = {"deposits": "requests", "withdraws": "requests", "support": "requests", "players": "players", "prices": "prices", "offers": "coupons"}
    for given in [[], *([p] for p in main.PERMISSIONS), list(main.PERMISSIONS)]:
        main.SUBS.clear()
        tours = _tours(_sub(*given)[0].get("/").text)
        assert "sub-start" in tours and "view-bots" in tours and len(tours) == len(set(tours))
        for name, permission in pages.items():  # either how to do it or how to read it, never both
            assert (f"view-{name}" in tours) == (permission not in given), (given, name)
        assert ("manual-deposit" in tours) == ("requests" in given)
        assert not {"owner-start", "owner-team", "owner-pay", "owner-main-bot", "owner-new-bot", "owner-bot-setup"} & set(tours)
    assert _tours(_login("ali", "long-password").get("/").text) == [
        "cashier-start", "cashier-requests", "cashier-withdraws", "cashier-support", "cashier-deposit", "view-players"]
    assert _tours(_login("shared", "long-password").get("/").text) == ["cashier-start", "cashier-deposit"]  # no bot yet
    owner = _tours(_client().get("/").text)
    assert {"owner-team", "owner-follow", "owner-main-bot", "owner-bot-setup"} <= set(owner) and not any(t.startswith("view-") for t in owner)
