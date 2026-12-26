"""The bot's Telegram link, for the owner and its cashier."""

import asyncio
from types import SimpleNamespace

from tests.test_panel import _bot, _client, clean_state, main, runner  # noqa: F401  (fixture; sets DATA_DIR, so it comes first)

LINK = "https://t.me/wolf_1_bot"


def _cashier(name):
    main.CASHIERS[name] = {"password_hash": main.hash_password("long-password")}
    c = _client(login=False)
    c.post("/login", data={"username": name, "password": "long-password"})
    return c


def test_owner_and_only_its_cashier_see_the_link():
    _bot(tg_name="wolf_1_bot", cashier_user="ali")
    owner = _client()
    assert f'data-copy="{LINK}"' in owner.get("/bots/b1").text and LINK in owner.get("/bots").text
    assert f'data-copy="{LINK}"' in _cashier("ali").get("/").text
    assert "t.me/" not in _cashier("other").get("/").text


def test_new_password_box_copies_login_and_link():
    _bot(tg_name="wolf_1_bot", cashier_user="ali")
    main.CASHIERS["ali"] = {"password_hash": "x"}
    html = _client().post("/bots/b1/cashier/reset").text
    box = html.split("نسخ كل البيانات")[0].rsplit('data-copy="', 1)[1]
    assert "{origin}/login" in box and "ali" in box and LINK in box


def test_no_link_before_telegram_told_us():
    _bot(cashier_user="ali")
    assert "t.me/" not in _client().get("/bots/b1").text
    assert "يظهر الرابط بعد تشغيل البوت" in _cashier("ali").get("/").text


def test_name_is_learned_on_start_and_forgotten_with_the_token(monkeypatch):
    info = _bot(token="555:" + "a" * 35) or main.BOTS["b1"]

    class Bot:
        def __init__(self, *a, **k):
            self.session = SimpleNamespace(close=self.nothing)

        async def nothing(self, *a, **k): ...
        async def me(self):
            return SimpleNamespace(username="wolf_1_bot")

    async def polling(*a, **k): ...

    async def go():
        await runner.start_bot("b1", info)
        await runner._tasks["b1"]

    monkeypatch.setattr(runner, "Bot", Bot)
    monkeypatch.setattr(runner, "_apply_brand", Bot().nothing)
    monkeypatch.setattr(runner, "build_dispatcher", lambda *a: SimpleNamespace(start_polling=polling))
    asyncio.run(go())
    assert info["tg_name"] == "wolf_1_bot"
    runner._tasks.clear(), runner._bots.clear()

    async def no_start(bot_id, bot): ...

    monkeypatch.setattr(main, "start_bot", no_start)
    _client().post("/bots/b1/identity", data={"name": "New", "token": ""})
    assert info["tg_name"] == "wolf_1_bot"
    _client().post("/bots/b1/identity", data={"name": "", "token": "777:" + "b" * 35})
    assert info["tg_name"] == ""
