"""Bots created by Telegram through the main bot, against a fake Telegram."""

import asyncio
import json
import traceback

import pytest

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture; sets DATA_DIR, so it comes first)

maker = main.maker

MAIN, NEW = "900:main-token", "555:new-token"
OWNER, STRANGER = 11, 66


class Telegram:
    def __init__(self):
        self.me = {"username": "wolf_main_bot", "can_manage_bots": True}
        self.fail, self.calls, self.started, self.updates = {}, [], [], []

    async def call(self, token, method, wait=0, **params):
        self.calls.append((method, params))
        if method in self.fail:
            raise maker.ApiError(self.fail[method], "nope")
        if method == "getUpdates":
            batch, self.updates = self.updates, []
            if not batch:
                await asyncio.sleep(0.01)
            return batch
        return {"getMe": self.me, "getManagedBotToken": NEW}.get(method, True)

    def said(self):
        return [p for m, p in self.calls if m == "sendMessage"]


@pytest.fixture(autouse=True)
def tg(monkeypatch):
    fake = Telegram()

    async def start_bot(bot_id, info):
        fake.started.append((bot_id, info["token"]))
        info["status"] = "running"

    async def start(token, username, on_token):  # tests run the rounds themselves
        maker.state.update(status="running" if token else "off", username=username)

    monkeypatch.setattr(maker, "call", fake.call)
    monkeypatch.setattr(maker, "start", start)
    monkeypatch.setattr(main, "start_bot", start_bot)

    def reset():
        maker._requests.clear(), maker._passwords.clear(), main.CASHIERS.clear()
        maker.PENDING.unlink(missing_ok=True)
        main.SETTINGS.update(main_bot_token="", main_bot_username="")
        maker.state.update(status="off", username="")

    reset()
    yield fake
    reset()


def _connect(c, token=MAIN):
    return c.post("/bots/main", data={"token": token}, follow_redirects=False).headers["location"]


def _ask(c, **data):
    r = c.post("/bots/new", data={"name": "Wolf 1", "generate": "1", **data}, follow_redirects=False)
    assert "/bots/auto/" in r.headers["location"], r.text
    return r.headers["location"].rsplit("/", 1)[1]


def _text(user, text, kind="private"):
    return {"message": {"chat": {"type": kind}, "from": {"id": user}, "text": text}}


def _made(user, number=555):
    return {"managed_bot": {"user": {"id": user}, "bot": {"id": number, "username": "wolf_one_bot"}}}


def _made_message(user, number=555):
    return {"message": {"chat": {"type": "private"}, "from": {"id": user},
                        "managed_bot_created": {"bot": {"id": number, "username": "wolf_one_bot"}}}}


def _go(*updates):
    async def go():
        for update in updates:
            await maker._handle(MAIN, update)
        return await maker._finish(MAIN, main.add_bot)
    return asyncio.run(go())


def _step(c, code):
    return c.get(f"/bots/auto/{code}/status").json()["step"]


def test_whole_way_from_name_to_running_bot(tg):
    c = _client()
    assert "main=ok" in _connect(c)
    code = _ask(c, shamcash_secret1="PAY")
    html = c.get(f"/bots/auto/{code}").text
    assert f"https://t.me/wolf_main_bot?start={code}" in html and _step(c, code) == "wait"

    _go(_text(OWNER, f"/start {code}"))
    key = tg.said()[-1]["reply_markup"]["keyboard"][0][0]["request_managed_bot"]
    assert key["suggested_name"] == "Wolf 1" and key["suggested_username"].endswith("bot") and _step(c, code) == "opened"

    assert _go(_made(OWNER), _made_message(OWNER)) is True  # Telegram reports it twice
    assert len(main.BOTS) == 1 and len(tg.started) == 1
    (bot_id, info), = main.BOTS.items()
    assert info["token"] == NEW and info["shamcash_secret1"] == "PAY" and info["status"] == "running"
    assert ("setManagedBotAccessSettings", {"user_id": 555, "is_access_restricted": False}) in tg.calls

    page = c.get(f"/bots/auto/{code}")
    assert page.url.path == f"/bots/{bot_id}" and info["cashier_user"] in page.text and "انسخ كلمة المرور الآن" in page.text
    password = page.text.split('<b class="mono">')[1].split("<")[0]
    assert "انسخ كلمة المرور الآن" not in c.get(f"/bots/auto/{code}").text  # shown once
    r = _client(login=False).post("/login", data={"username": info["cashier_user"], "password": password}, follow_redirects=False)
    assert r.headers["location"] == "/"
    for file in runner.DATA.glob("*.json"):
        assert password not in file.read_text(encoding="utf-8")
    assert MAIN not in c.get("/bots").text and NEW not in c.get(f"/bots/{bot_id}").text


def test_only_the_person_who_opened_the_link_counts(tg):
    c = _client()
    _connect(c)
    code = _ask(c)
    _go(_made(STRANGER))  # nobody opened the link yet
    _go(_text(OWNER, f"/start {code}"), _text(STRANGER, f"/start {code}"), _text(STRANGER, "/start wrong"), _made(STRANGER))
    assert main.BOTS == {} and _step(c, code) == "opened"
    assert not any("keyboard" in p.get("reply_markup", {}) for p in tg.said() if p["chat_id"] == STRANGER)
    before = len(tg.calls)
    _go(_text(OWNER, f"/start {code}", kind="group"))
    assert len(tg.calls) == before


def test_a_failed_token_is_tried_again_even_after_a_restart(tg):
    c = _client()
    _connect(c)
    code = _ask(c)
    tg.fail["getManagedBotToken"] = 0
    assert _go(_text(OWNER, f"/start {code}"), _made(OWNER)) is False
    assert _step(c, code) == "retry" and main.BOTS == {}
    c.post(f"/bots/auto/{code}/cancel")  # too late: Telegram already created it
    maker._requests.clear(), maker._passwords.clear()
    maker.load()
    tg.fail.clear()
    assert _go() is True and len(main.BOTS) == 1
    page = c.get(f"/bots/auto/{code}").text
    assert "أنشئ كلمة جديدة" in page  # the password was only in memory; the owner makes a new one


def test_later_reports_about_the_same_bot_change_nothing(tg):
    c = _client()
    _connect(c)
    first = _ask(c)
    _go(_text(OWNER, f"/start {first}"), _made(OWNER))
    second = _ask(c, name="Wolf 2")
    _go(_text(OWNER, f"/start {second}"), _made(OWNER))  # e.g. its token was changed
    assert len(main.BOTS) == 1 and _step(c, second) == "opened"


def test_the_same_bot_is_never_added_twice(tg):
    fields = {"id": "aaaa1111", "name": "X", "cashier_user": "cash", "password_hash": "h1",
              "shamcash_secret1": "", "shamcash_secret2": "", "shamcash_secret3": ""}
    main.CASHIERS["cash"] = {"password_hash": "someone-else", "name": "Y"}
    asyncio.run(main.add_bot(dict(fields), NEW))
    asyncio.run(main.add_bot(dict(fields, id="bbbb2222"), NEW))
    assert list(main.BOTS) == ["aaaa1111"] and main.CASHIERS["cash"]["password_hash"] == "someone-else"
    assert main.BOTS["aaaa1111"]["cashier_user"] == "cash_aaaa"


def test_bad_main_tokens_are_refused(tg):
    c = _client()
    _bot(token="900:in-use")
    assert "main=used" in _connect(c)
    main.BOTS.clear()
    assert "main=bad" in _connect(c, "junk") and "main=bad" in _connect(c, "")
    tg.me["can_manage_bots"] = False
    tg.fail["setMySettings"] = 400
    assert "main=off" in _connect(c)
    tg.fail["getMe"] = 401
    assert "main=bad" in _connect(c)
    tg.fail["getMe"] = 0
    assert "main=net" in _connect(c)
    assert main.SETTINGS["main_bot_token"] == ""


def test_the_panel_turns_the_permission_on_by_itself(tg):
    tg.me["can_manage_bots"] = False
    assert "main=ok" in _connect(_client()) and ("setMySettings", {"can_manage_bots": True}) in tg.calls


def test_main_bot_can_not_become_a_players_bot_and_tokens_by_hand_still_work(tg):
    c = _client()
    _connect(c)
    assert "مستخدم" in c.post("/bots/new", data={"name": "X", "token": MAIN, "generate": "1"}).text and main.BOTS == {}
    c.post("/bots/new", data={"name": "X", "token": NEW, "generate": "1"})
    assert [b["token"] for b in main.BOTS.values()] == [NEW]


def test_not_connected_expired_cancelled_and_cashier_names(tg):
    c = _client()
    _connect(c)
    maker.state["status"] = "network"
    assert "لا يتصل بتيليجرام" in c.post("/bots/new", data={"name": "X", "generate": "1"}).text and main.BOTS == {}
    maker.state["status"] = "running"
    code = _ask(c, generate="", cashier_user="ali", cashier_pass="long-password")
    r = c.post("/bots/new", data={"name": "Y", "cashier_user": "ali", "cashier_pass": "long-password"})
    assert "مستخدم أو محجوز" in r.text
    c.post(f"/bots/auto/{code}/cancel")
    assert _step(c, code) == "gone"
    code = _ask(c)
    maker._requests[code]["at"] -= maker.OPEN_FOR + 1
    assert "main=expired" in c.get(f"/bots/auto/{code}", follow_redirects=False).headers["location"]


def test_cashiers_and_visitors_can_not_use_it(tg):
    c = _client()
    _connect(c)
    code = _ask(c)
    main.CASHIERS["cash1"] = {"password_hash": main.hash_password("long-password"), "name": "x"}
    cashier = _client(login=False)
    cashier.post("/login", data={"username": "cash1", "password": "long-password"})
    for other in (cashier, _client(login=False)):
        assert other.get(f"/bots/auto/{code}", follow_redirects=False).headers["location"] == "/"
        assert other.get(f"/bots/auto/{code}/status").status_code == 403
        other.post(f"/bots/auto/{code}/cancel")
        other.post("/bots/main/remove")
        other.post("/bots/main", data={"token": "901:other"})
    assert _step(c, code) == "wait" and main.SETTINGS["main_bot_token"] == MAIN
    c.post("/bots/main/remove")
    assert main.SETTINGS["main_bot_token"] == ""


@pytest.mark.parametrize("name", ["Wolf Bet", "بوت الذئب", "123", "x" * 60, "MyBot", "___"])
def test_suggested_usernames_are_valid(name):
    import re
    assert re.fullmatch(r"[a-z][a-z0-9_]{3,30}bot", maker.suggest_username(name))


def test_the_loop_survives_errors_and_reads_updates_in_order(tg, monkeypatch):
    real_sleep = asyncio.sleep
    monkeypatch.setattr(maker.asyncio, "sleep", lambda s: real_sleep(0.001))

    async def go():
        maker.state.update(status="starting", username="wolf_main_bot")
        code = maker.open_request({"id": "c1", "name": "W", "cashier_user": "k", "password_hash": "h", "shamcash_secret1": "",
                                   "shamcash_secret2": "", "shamcash_secret3": ""}, "pw")
        tg.fail["getUpdates"] = 409
        task = asyncio.create_task(maker._run(MAIN, main.add_bot))
        await real_sleep(0.05)
        assert maker.state["status"] == "conflict"
        tg.fail.clear()
        tg.updates = [{"update_id": 1, "message": {"chat": None}}, {"update_id": 2, **_text(OWNER, f"/start {code}")},
                      {"update_id": 3, "managed_bot": {}}, {"update_id": 4, **_made(OWNER)}]
        await real_sleep(0.1)
        task.cancel()
        assert maker.state["status"] == "running" and len(main.BOTS) == 1
        assert [p for m, p in tg.calls if m == "getUpdates"][-1]["offset"] == 5
    asyncio.run(go())
    assert json.loads(maker.PENDING.read_text(encoding="utf-8"))


def test_errors_never_contain_the_token(monkeypatch):
    monkeypatch.undo()  # the real call()
    monkeypatch.setattr(maker, "API", "http://127.0.0.1:9")  # nothing listens here
    with pytest.raises(maker.ApiError) as caught:
        asyncio.run(maker.call("900:SECRET", "getMe"))
    shown = "".join(traceback.format_exception(caught.value, limit=0))
    assert caught.value.code == 0 and "SECRET" not in shown
