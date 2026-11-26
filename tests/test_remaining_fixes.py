"""Bugs #9, #10, #13 and the smaller panel fixes."""

import base64
import io
import json

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture)


# ── #9 site account: the password shown is the one sent; no foreign parent ID ──


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_site(monkeypatch, affiliate_id="777"):
    claims = {"affiliateId": affiliate_id} if affiliate_id else {}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    token = f"h.{payload}.s"
    sent = []

    def urlopen(req, timeout=0):
        body = json.loads(req.data.decode())
        sent.append((req.full_url, body))
        if req.full_url.endswith("signIn"):
            return _Resp(json.dumps({"result": {"accessToken": token}}).encode())
        return _Resp(json.dumps({"result": True}).encode())

    monkeypatch.setattr(runner.urllib.request, "urlopen", urlopen)
    return sent


SITE = {"agent_base_url": "https://site.test", "agent_username": "agent", "agent_password": "pw"}


def test_password_sent_to_site_is_the_one_shown(monkeypatch):
    sent = _fake_site(monkeypatch)
    password = runner.make_site_password()
    ok, _ = runner._register_on_platform(SITE, "dog123", password)
    assert ok is True
    player = sent[-1][1]["player"]
    assert player["password"] == password  # before the fix the site got password + "Aa1!"
    assert player["parentId"] == "777"


def test_no_affiliate_id_means_no_registration(monkeypatch):
    sent = _fake_site(monkeypatch, affiliate_id="")
    ok, msg = runner._register_on_platform(SITE, "dog123", runner.make_site_password())
    assert ok is False
    assert not any(url.endswith("registerPlayer") for url, _ in sent)  # never under the hardcoded 2862323


def test_site_password_meets_common_rules():
    for _ in range(50):
        pw = runner.make_site_password()
        assert len(pw) == 10
        assert any(c.isupper() for c in pw) and any(c.islower() for c in pw) and any(c.isdigit() for c in pw)


def test_local_only_when_agent_not_configured():
    ok, _ = runner._register_on_platform({}, "dog123", "x")
    assert ok is None


def test_username_rules_and_duplicates():
    info = _bot()
    info["players"]["7"]["accounts"] = [{"username": "Dog123", "password": "x"}]
    assert runner.username_taken(info, "dog123")
    assert not runner.username_taken(info, "cat1")
    assert runner.USERNAME_RE.fullmatch("dog_123")
    assert not runner.USERNAME_RE.fullmatch("ab")
    assert not runner.USERNAME_RE.fullmatch("bad name")


# ── #10 coupons give real value, once per player ──────────────────────────────


def _offer(**kw):
    offer = {"id": "o1", "title": "Bonus", "code": "WELCOME10", "kind": "percent", "value": 10,
             "max_uses": 100, "used": 0, "active": True}
    offer.update(kw)
    runner.save_offers([offer])


def test_fixed_coupon_adds_balance_once():
    _offer(kind="fixed", value=5, code="FIVE")
    info = _bot()
    player = info["players"]["7"]
    ok, _ = runner.redeem_coupon(info, player, "five")
    assert ok and player["balance"] == 105.0
    ok, msg = runner.redeem_coupon(info, player, "FIVE")
    assert not ok and player["balance"] == 105.0
    assert runner.load_offers()[0]["used"] == 1


def test_percent_coupon_is_applied_on_next_approved_deposit():
    _offer()
    info = _bot(bot_deposits=[{"id": "d1", "telegram_id": 7, "amount": 50, "credit_usd": 50,
                               "tx_id": "T1", "status": "verified"}])
    player = info["players"]["7"]
    ok, _ = runner.redeem_coupon(info, player, "WELCOME10")
    assert ok and player["deposit_bonus"]["percent"] == 10
    c = _client()
    c.post("/bots/b1/deposits/d1/approve")
    assert player["balance"] == 100 + 50 + 5  # 10% bonus
    assert "deposit_bonus" not in player  # used up
    assert info["bot_deposits"][0]["bonus"] == 5.0


def test_coupon_max_uses_and_inactive():
    _offer(max_uses=1, used=1)
    info = _bot()
    assert not runner.redeem_coupon(info, info["players"]["7"], "WELCOME10")[0]
    _offer(active=False)
    assert not runner.redeem_coupon(info, info["players"]["7"], "WELCOME10")[0]


# ── #13 offers are owner-only ─────────────────────────────────────────────────


def test_cashier_cannot_touch_offers():
    _offer()
    main.CASHIERS["cash9"] = {"password_hash": main.hash_password("cashier-pass-9"), "name": "x"}
    c = _client(login=False)
    c.post("/login", data={"username": "cash9", "password": "cashier-pass-9"})
    assert c.get("/offers", follow_redirects=False).status_code in (302, 303, 307)
    c.post("/offers", data={"title": "x", "code": "FREE100", "kind": "fixed", "value": "100"})
    c.post("/offers/o1/delete")
    codes = [o["code"] for o in runner.load_offers()]
    assert codes == ["WELCOME10"]
    assert "/offers" not in c.get("/").text  # not in the menu either


# ── smaller fixes ─────────────────────────────────────────────────────────────


def test_logo_must_be_a_small_image():
    _bot()
    c = _client()
    r = c.post("/bots/b1/logo", files={"logo": ("x.jpg", b"not an image", "image/jpeg")}, follow_redirects=False)
    assert "logo_err=1" in r.headers["location"]
    big = b"\xff\xd8\xff" + b"0" * (3 * 1024 * 1024)
    r = c.post("/bots/b1/logo", files={"logo": ("x.jpg", big, "image/jpeg")}, follow_redirects=False)
    assert "logo_err=1" in r.headers["location"]


def test_json_saves_are_atomic():
    runner.save_offers([{"id": "z"}])
    assert not any(p.suffix == ".tmp" for p in runner.DATA.iterdir())
    assert runner.load_offers() == [{"id": "z"}]
