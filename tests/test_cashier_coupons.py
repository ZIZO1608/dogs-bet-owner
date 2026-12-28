"""Coupons added by a cashier: only when the owner allows it, and only for their own bot."""

import pytest

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture; sets DATA_DIR, so it comes first)

FORM = {"title": "بونص", "code": "ali10", "kind": "fixed", "value": "10", "max_uses": "5"}


@pytest.fixture
def ali(monkeypatch):
    _bot(cashier_user="ali")
    main.BOTS["b2"] = {**main.BOTS["b1"], "id": "b2", "name": "Other", "cashier_user": "omar",
                       "players": {"8": {"telegram_id": 8, "username": "p8", "balance": 0.0}}}
    main.CASHIERS.clear()
    for name in ("ali", "omar", "shared"):
        main.CASHIERS[name] = {"password_hash": main.hash_password("long-password"), "can": ["coupons"]}
    runner.save_offers([{"id": "all", "title": "t", "code": "GENERAL", "kind": "fixed", "value": 1, "max_uses": 5, "used": 0, "active": True}])
    sent = []

    async def notify_owner(bot_id, text):
        sent.append((bot_id, text))

    monkeypatch.setattr(main, "notify_owner", notify_owner)
    c = _login("ali")
    c.sent = sent
    yield c
    main.CASHIERS.clear()
    runner.save_offers([])


def _login(name):
    c = _client(login=False)
    c.post("/login", data={"username": name, "password": "long-password"})
    return c


def _codes():
    return [o["code"] for o in runner.load_offers()]


def test_coupon_works_only_in_the_cashiers_bot(ali):
    ali.post("/offers", data=FORM)
    assert _codes() == ["ALI10", "GENERAL"] and runner.load_offers()[0]["bots"] == ["b1"]
    mine, other = main.BOTS["b1"], main.BOTS["b2"]
    assert not runner.redeem_coupon(other, other["players"]["8"], "ALI10")[0] and other["players"]["8"]["balance"] == 0
    assert runner.redeem_coupon(mine, mine["players"]["7"], "ali10")[0] and mine["players"]["7"]["balance"] == 110
    assert runner.redeem_coupon(other, other["players"]["8"], "GENERAL")[0]  # the owner's work everywhere
    bot_id, text = ali.sent[0]
    assert bot_id == "b1" and "ali" in text and "ALI10" in text and "50 NPS" in text  # 10 x 5


def test_cashier_sees_and_changes_only_their_own(ali):
    ali.post("/offers", data=FORM)
    _login("omar").post("/offers", data={**FORM, "code": "OMAR"})
    html = ali.get("/offers").text
    assert "ALI10" in html and "OMAR" not in html and "GENERAL" not in html
    ids = {o["code"]: o["id"] for o in runner.load_offers()}
    for code in ("OMAR", "GENERAL"):
        ali.post(f"/offers/{ids[code]}/toggle")
        ali.post(f"/offers/{ids[code]}/delete")
    assert len(_codes()) == 3 and all(o["active"] for o in runner.load_offers())
    ali.post(f"/offers/{ids['ALI10']}/toggle")
    assert "OMAR" in _codes() and not next(o for o in runner.load_offers() if o["code"] == "ALI10")["active"]
    ali.post(f"/offers/{ids['ALI10']}/toggle")
    assert all(o["active"] for o in runner.load_offers())
    ali.post(f"/offers/{ids['ALI10']}/delete")
    assert "ALI10" not in _codes()


def test_what_the_owner_stopped_stays_stopped(ali):
    ali.post("/offers", data=FORM)
    offer_id = runner.load_offers()[0]["id"]
    _client().post(f"/offers/{offer_id}/toggle")
    assert "أوقفه المالك" in ali.get("/offers").text
    ali.post(f"/offers/{offer_id}/toggle")
    assert not runner.load_offers()[0]["active"]
    _client().post(f"/offers/{offer_id}/toggle")
    assert runner.load_offers()[0]["active"]


def test_owner_switches_it_per_cashier(ali):
    owner = _client()
    assert "/offers" in ali.get("/").text and "cashier-offers" in ali.get("/").text
    owner.post("/bots/b1/cashier/can", data={})
    assert main.CASHIERS["ali"]["can"] == [] and main.CASHIERS["omar"]["can"] == ["coupons"]
    assert "/offers" not in ali.get("/").text
    ali.post("/offers", data=FORM)
    assert _codes() == ["GENERAL"]
    ali.post("/bots/b1/cashier/can", data={"coupons": "1"})  # not by themselves
    assert main.CASHIERS["ali"]["can"] == []
    owner.post("/bots/b1/cashier/can", data={"coupons": "1"})
    assert main.CASHIERS["ali"]["can"] == ["coupons"] and 'value="1" checked' in owner.get("/bots/b1").text
    owner.post("/bots/b1/cashier/reset")
    assert main.CASHIERS["ali"]["can"] == ["coupons"]  # a new password keeps it


def test_it_opens_nothing_else(ali):
    before = repr((main.BOTS, main.SETTINGS))
    for url in ("/prices", "/users/b1/7/adjust", "/team", "/settings"):
        ali.post(url, data={"amount": "5", "reason": "x"})
    assert repr((main.BOTS, main.SETTINGS)) == before


def test_cashier_without_a_bot_cannot_make_one_for_everyone(ali):
    c = _login("shared")
    c.post("/offers", data=FORM)
    assert _codes() == ["GENERAL"] and "/offers" not in c.get("/").text


def test_owner_sees_which_bot_it_is_for(ali):
    ali.post("/offers", data=FORM)
    assert "يعمل فقط في" in _client().get("/offers").text
    main.BOTS.pop("b1")
    assert "بوت محذوف" in _client().get("/offers").text
