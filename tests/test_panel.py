"""Run from owner-panel/:  python -m pytest -q tests"""

import os
import sys
import tempfile
from pathlib import Path

# Must happen before app.* is imported.
_DATA = tempfile.mkdtemp(prefix="dogs-panel-test-")
os.environ["DATA_DIR"] = _DATA
os.environ["COOKIE_SECURE"] = "0"
os.environ["OWNER_PASSWORD"] = "owner-test-pass"
os.environ.pop("CASHIER_PASSWORD", None)
os.environ.pop("SECRET_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main, runner  # noqa: E402

RATE = 13000.0


@pytest.fixture(autouse=True)
def clean_state():
    main.BOTS.clear()
    main._FAILS.clear()
    runner.bind(main.BOTS)
    runner.save_deposits([])
    yield


def _bot(**extra):
    info = {
        "id": "b1",
        "name": "Test",
        "token": "",
        "syp_rate": RATE,
        "min_withdraw": 5,
        "max_withdraw": 1000,
        "withdraw_fee": 10,
        "players": {"7": {"telegram_id": 7, "username": "p7", "balance": 100.0, "accounts": []}},
        "bot_deposits": [],
        "withdraws": [],
    }
    info.update(extra)
    main.BOTS["b1"] = info
    return info


def _client(login=True):
    client = TestClient(main.app)
    if login:
        r = client.post("/login", data={"username": "owner", "password": "owner-test-pass"}, follow_redirects=False)
        assert r.status_code == 303
    return client


# ── #2 deposit verification ───────────────────────────────────────────────────


def test_transfer_in_syp_that_covers_amount_is_verified():
    status, credit, _ = runner.judge_transfer({"syp_rate": RATE}, 1000, {"ok": True, "amount": 100000, "currency": "SYP"})
    assert (status, credit) == ("verified", 1000)


def test_smaller_transfer_credits_only_what_was_sent():
    status, credit, _ = runner.judge_transfer({"shamcash_unit": "OLD"}, 1000, {"ok": True, "amount": 1000, "currency": "SYP"})
    assert status == "mismatch" and credit == 10.0


def test_shamcash_unit():
    """1,000 for a typed 1,000: all of it in NPS, 1% of it in old pounds. Only the owner's choice settles that."""
    check = {"ok": True, "amount": 1000, "currency": "SYP"}
    status, credit, reason = runner.judge_transfer({}, 1000, check)
    assert status == "pending" and credit == 1000 and "صفحة البوت" in reason
    assert runner.judge_transfer({"shamcash_unit": "NPS"}, 1000, check)[0] == "verified"
    assert runner.judge_transfer({"shamcash_unit": "NPS"}, 2000, check)[:2] == ("mismatch", 1000)
    assert runner.judge_transfer({}, 1000, {**check, "amount": 5})[:2] == ("mismatch", 0.05)


def test_usd_transfer():
    assert runner.judge_transfer({"syp_rate": RATE}, 2600, {"ok": True, "amount": 20, "currency": "USD"})[0] == "verified"
    assert runner.judge_transfer({}, 2600, {"ok": True, "amount": 20, "currency": "USD"})[0] == "pending"  # no rate


def test_unverified_transfer_stays_pending():
    assert runner.judge_transfer({"syp_rate": RATE}, 20, {"ok": False, "error": "x"})[0] == "pending"


def test_transaction_id_cannot_be_reused_across_bots_and_manual_page():
    _bot(bot_deposits=[{"id": "d1", "tx_id": "ABC123", "status": "approved"}])
    assert runner.tx_already_used(" abc123 ")
    runner.save_deposits([{"id": "m1", "tx_id": "MAN-9", "status": "pending"}])
    assert runner.tx_already_used("man-9")
    assert not runner.tx_already_used("NEW-1")


def test_rejected_transaction_id_can_be_used_again():
    _bot(bot_deposits=[{"id": "d1", "tx_id": "ABC123", "status": "rejected"}])
    assert not runner.tx_already_used("ABC123")


def test_approve_credits_verified_amount_once():
    info = _bot(bot_deposits=[{"id": "d1", "telegram_id": 7, "amount": 100, "credit": 1.0,
                               "tx_id": "T1", "status": "mismatch"}])
    c = _client()
    c.post("/bots/b1/deposits/d1/approve")
    c.post("/bots/b1/deposits/d1/approve")  # double click
    assert info["players"]["7"]["balance"] == 101.0  # +1 (what was really sent), not +100, and only once


# ── #3 withdrawals ─────────────────────────────────────────────────────────────


def test_withdraw_holds_balance_and_rejects_overdraw():
    info = _bot()
    player = info["players"]["7"]
    row, err = runner.hold_withdraw(info, player, 500, "0999")
    assert row is None and "غير كافٍ" in err
    row, err = runner.hold_withdraw(info, player, 50, "0999")
    assert row and player["balance"] == 50.0 and row["fee"] == 5.0 and row["net"] == 45.0
    row, err = runner.hold_withdraw(info, player, 2, "0999")  # below min 5
    assert row is None


def test_rejected_withdraw_refunds_once():
    info = _bot()
    row, _ = runner.hold_withdraw(info, info["players"]["7"], 40, "0999")
    c = _client()
    c.post(f"/bots/b1/withdraws/{row['id']}/reject")
    c.post(f"/bots/b1/withdraws/{row['id']}/reject")
    assert info["players"]["7"]["balance"] == 100.0


def test_paid_withdraw_cannot_then_be_refunded():
    info = _bot()
    row, _ = runner.hold_withdraw(info, info["players"]["7"], 40, "0999")
    c = _client()
    c.post(f"/bots/b1/withdraws/{row['id']}/paid")
    c.post(f"/bots/b1/withdraws/{row['id']}/reject")
    assert info["players"]["7"]["balance"] == 60.0 and row["status"] == "paid"


# ── #4 / #5 login and secrets ──────────────────────────────────────────────────


def test_old_default_passwords_do_not_work():
    c = _client(login=False)
    for user, pw in (("owner", "owner123"), ("cashier", "cashier123")):
        r = c.post("/login", data={"username": user, "password": pw}, follow_redirects=False)
        assert r.status_code == 401


def test_login_locks_after_5_failures():
    c = _client(login=False)
    for _ in range(5):
        c.post("/login", data={"username": "owner", "password": "wrong"})
    r = c.post("/login", data={"username": "owner", "password": "owner-test-pass"}, follow_redirects=False)
    assert r.status_code == 429


def test_post_from_another_website_is_blocked():
    c = _client()
    r = c.post("/settings/owner", data={"owner_telegram_id": "123456"}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_cashier_password_is_hashed_and_persisted():
    c = _client()
    r = c.post("/bots/new", data={"name": "B", "token": "", "cashier_user": "cash1", "cashier_pass": "longpassword1"},
               follow_redirects=False)
    assert r.status_code == 303
    saved = (runner.DATA / "cashiers.json").read_text(encoding="utf-8")
    assert "cash1" in saved and "longpassword1" not in saved
    assert "longpassword1" not in (runner.DATA / "bots.json").read_text(encoding="utf-8")
    c2 = _client(login=False)
    r = c2.post("/login", data={"username": "cash1", "password": "longpassword1"}, follow_redirects=False)
    assert r.status_code == 303


def test_settings_survive_restart():
    c = _client()
    c.post("/prices", data={"min_deposit": 7, "max_deposit": 900, "min_withdraw": 8, "max_withdraw": 800, "withdraw_fee": 3})
    saved = main._read_json(main.SETTINGS_FILE, {})
    assert saved["min_deposit"] == 7 and saved["withdraw_fee"] == 3


def test_secret_fields_not_sent_back_to_browser():
    _bot(agent_password="agent-secret-xyz", shamcash_api_key="api-secret-xyz")
    html = _client().get("/bots/b1").text
    assert "agent-secret-xyz" not in html and "api-secret-xyz" not in html


# ── New pages (dashboard, withdrawals, players) ──────────────────────────────


def test_every_owner_page_renders():
    _bot(bot_deposits=[{"id": "d1", "telegram_id": 7, "player": "p7", "amount": 10, "credit": 10,
                        "tx_id": "T9", "status": "verified", "time": "2026-01-01 10:00"}])
    runner.hold_withdraw(main.BOTS["b1"], main.BOTS["b1"]["players"]["7"], 20, "0999")
    c = _client()
    for url in ("/", "/deposits", "/deposits?status=all", "/withdraws", "/withdraws?status=all", "/users",
                "/users?q=p7", "/bots", "/bots/b1", "/bots/new", "/offers", "/prices", "/settings"):
        r = c.get(url)
        assert r.status_code == 200, url
        assert "Traceback" not in r.text


def test_cashier_dashboard_renders_and_owner_pages_are_hidden():
    main.CASHIERS["cash9"] = {"password_hash": main.hash_password("cashier-pass-9"), "name": "x"}
    c = _client(login=False)
    assert c.post("/login", data={"username": "cash9", "password": "cashier-pass-9"}, follow_redirects=False).status_code == 303
    assert c.get("/").status_code == 200
    for url in ("/bots", "/settings"):
        assert c.get(url, follow_redirects=False).status_code in (302, 303, 307), url


def test_player_name_cannot_inject_script():
    info = _bot()
    info["players"]["7"]["username"] = "x'); alert(1); ('"
    runner.hold_withdraw(info, info["players"]["7"], 20, "<img src=x onerror=alert(1)>")
    c = _client()
    html = c.get("/withdraws").text + c.get("/users").text
    assert "<img src=x" not in html
    assert "onclick" not in html


def test_adjust_and_ban_player():
    info = _bot()
    c = _client()
    c.post("/players/b1/7/adjust", data={"amount": "5.5", "reason": "bonus"})
    assert info["players"]["7"]["balance"] == 105.5
    assert info["adjustments"][0]["reason"] == "bonus"
    c.post("/players/b1/7/adjust", data={"amount": "-500"})
    assert info["players"]["7"]["balance"] == 105.5  # can't go negative
    c.post("/players/b1/7/ban")
    assert info["players"]["7"]["banned"] is True
    c.post("/players/b1/7/ban")
    assert info["players"]["7"]["banned"] is False


def test_redirect_next_only_goes_to_our_own_pages():
    assert main._safe_next("/withdraws?status=pending", "/x") == "/withdraws?status=pending"
    assert main._safe_next("https://evil.example", "/x") == "/x"
    assert main._safe_next("//evil.example", "/x") == "/x"
