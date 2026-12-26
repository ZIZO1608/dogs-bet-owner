"""One cashier can run several bots, only the owner makes bots, and one ShamCash account serves them all."""
import pytest

from app import main, maker, runner
from tests.test_panel import _bot, _client


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    async def start_bot(bot_id, info):
        info["status"] = "running"

    async def stop_bot(bot_id):
        pass

    monkeypatch.setattr(main, "start_bot", start_bot)
    monkeypatch.setattr(main, "stop_bot", stop_bot)
    runner.DELETED.unlink(missing_ok=True)
    before = {key: main.SETTINGS.get(key, "") for key in main.SHAMCASH}
    main.CASHIERS.clear()
    for user in ("ali", "omar"):
        main.CASHIERS[user] = {"password_hash": main.hash_password(f"{user}-password"), "name": user}
    _bot(cashier_user="ali", name="Bot 1")
    main.BOTS["b2"] = {**main.BOTS["b1"], "id": "b2", "name": "Bot 2", "cashier_user": "omar"}
    yield
    main.CASHIERS.clear()
    main.BOTS.pop("b2", None)
    main.SETTINGS.update(before)
    runner.DELETED.unlink(missing_ok=True)


def _login(user):
    c = _client(login=False)
    c.post("/login", data={"username": user, "password": f"{user}-password"})
    return c


def _new(c, token="777:" + "A" * 35, **data):
    return c.post("/bots/new", data={"name": "Bot 3", "token": token, **data}, follow_redirects=False)


def test_new_bot_for_a_cashier_who_already_works():
    c, ali = _client(), _login("ali")
    before = dict(main.CASHIERS["ali"])
    r = _new(c, same_cashier="ali", cashier_user="ignored", generate="1")
    bot_id = r.headers["location"].split("/")[-1].split("?")[0]
    assert main.BOTS[bot_id]["cashier_user"] == "ali" and set(main.CASHIERS) == {"ali", "omar"}
    assert main.CASHIERS["ali"] == before  # same password, and still signed in
    assert {b["name"] for b in main.bots_of("ali")} == {"Bot 1", "Bot 3"} and "Bot 3" in ali.get("/").text
    page = c.get(r.headers["location"]).text
    assert "كلمة مروره الحالية" in page and "انسخ كلمة المرور الآن" not in page
    main.BOTS.pop(bot_id)


def test_unknown_or_typed_cashier_is_refused():
    c = _client()
    assert "لم يعد موجوداً" in _new(c, same_cashier="ghost").text
    assert "اختره من القائمة" in _new(c, cashier_user="ali", cashier_pass="another-password").text
    assert len(main.BOTS) == 2


def test_a_cashier_cannot_make_or_move_bots():
    ali = _login("ali")
    _new(ali, same_cashier="ali")
    ali.post("/bots/b2/cashier/move", data={"cashier": "ali"})
    ali.post("/settings", data={"shamcash_secret1": "MINE"})
    assert set(main.BOTS) == {"b1", "b2"} and main.BOTS["b2"]["cashier_user"] == "omar"
    assert main.SETTINGS.get("shamcash_secret1") != "MINE"


def test_moving_a_bot(monkeypatch):
    c, ali, omar = _client(), _login("ali"), _login("omar")
    c.post("/bots/b2/cashier/move", data={"cashier": "ghost"})
    c.post("/bots/b2/cashier/move", data={"cashier": "omar"})
    assert main.BOTS["b2"]["cashier_user"] == "omar" and "omar" in main.CASHIERS
    c.post("/bots/b2/cashier/move", data={"cashier": "ali"})
    assert {b["id"] for b in main.bots_of("ali")} == {"b1", "b2"} and "omar" not in main.CASHIERS
    assert omar.get("/", follow_redirects=False).headers.get("location") == "/login"
    c.post("/bots/b1/delete", data={"confirm_name": "Bot 1"})
    assert "ali" in main.CASHIERS  # still has the other bot
    page = c.post("/bots/b2/cashier/move", data={"cashier": "new"}).text
    user = main.BOTS["b2"]["cashier_user"]
    assert user.startswith("cashier_") and "انسخ كلمة المرور الآن" in page and list(main.CASHIERS) == [user]


def test_cashier_stays_while_telegram_makes_their_next_bot(monkeypatch):
    monkeypatch.setitem(maker._requests, "c", {"cashier_user": "omar", "at": main.time.time()})
    _client().post("/bots/b2/delete", data={"confirm_name": "Bot 2"})
    assert "omar" in main.CASHIERS


def test_old_shamcash_values_move_to_the_one_page():
    main.SETTINGS.update({key: "" for key in main.SHAMCASH})
    main.BOTS["b1"].update(shamcash_secret1="FIRST", shamcash_api_key="KEY")
    main.BOTS["b2"].update(shamcash_secret1="SECOND")
    main._one_shamcash()
    assert runner.shamcash_secrets() == ["FIRST"] and runner.shamcash_api_key() == "KEY"
    assert not any(key in bot for bot in main.BOTS.values() for key in main.SHAMCASH)
    c = _client()
    page = c.get("/settings").text
    assert "SECOND" in page and "Bot 2" in page and "KEY" not in page.replace("API key", "")
    main._one_shamcash()
    assert runner.shamcash_secrets() == ["FIRST"]
    c.post("/settings", data={"shamcash_secret1": "FIRST"})
    assert "SECOND" not in c.get("/settings").text and "old_shamcash" not in main.BOTS["b2"]


def test_a_saved_general_account_wins():
    main.SETTINGS.update({"shamcash_secret1": "GENERAL", "shamcash_secret2": "", "shamcash_secret3": "", "shamcash_api_key": "G"})
    main.BOTS["b1"].update(shamcash_secret1="GENERAL", shamcash_api_key="OLD")
    main.BOTS["b2"].update(shamcash_secret1="OTHER")
    main._one_shamcash()
    assert runner.shamcash_secrets() == ["GENERAL"] and runner.shamcash_api_key() == "G"
    assert "old_shamcash" not in main.BOTS["b1"] and main.BOTS["b2"]["old_shamcash"] == ["OTHER"]
    assert "shamcash_secret1" not in _client().get("/bots/b1").text + _client().get("/bots/new").text
