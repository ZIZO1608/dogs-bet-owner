"""Demo panel for the guide's screenshots: made-up data, no Telegram, no ShamCash, no platform.

    python user-guide/demo.py 8201      (owner / demo-owner-1, cashier_damascus / demo-cash-1, sub-owners sami, rana, viewer / demo-sub-1)

Data goes to a new temporary folder. Never point it at real data.
/demo-chat/<name> shows the bot's real answers (app/texts.py) drawn as a chat.
"""
import asyncio, json, os, re, sys, tempfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="dogs-demo-"), COOKIE_SECURE="0", OWNER_PASSWORD="demo-owner-1", SECRET_KEY="demo")
from app import agent, runner, texts  # noqa: E402

D = runner.DATA
NOW = runner.now_local()
T = lambda hours: (NOW - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
PEOPLE = [("lina_sy", "لينا حداد", 32000), ("abu_khaled", "أبو خالد", 145050), ("sara_h", "سارة حمود", 7500),
          ("omar_k", "عمر قباني", 0), ("rami88", "رامي سليمان", 94000)]
SECRET, USDT = "SHAMCASH-DEMO-0001", "TDemoAddressForScreenshotsXXXXXXXX"


def bot(n, name):
    players = {str(700100 + n * 10 + i): {"telegram_id": 700100 + n * 10 + i, "username": u, "name": full, "balance": bal,
               "accounts": [{"username": u, "password": "-", "on_site": True}], "banned": u == "omar_k"}
               for i, (u, full, bal) in enumerate(PEOPLE)}
    who = lambda i: {"player": PEOPLE[i][0], "telegram_id": 700100 + n * 10 + i}
    base = dict(id=f"b{n}", name=name, token="", tg_name=["dogs_damascus_bot", "dogs_aleppo_bot"][n - 1], status="running", created=T(700), cashier_user=["cashier_damascus", "cashier_aleppo"][n - 1],
                syp_rate=13250.0, rate_sell=13250.0, rate_buy=13100.0, min_deposit=500, max_deposit=500000, min_withdraw=2000,
                max_withdraw=500000, withdraw_fee=5, unit="NPS", shamcash_secret1=SECRET, shamcash_api_key="x", shamcash_unit="NPS",
                syriatel_account="0900000001", whish_account="70000001", usdt_address=USDT, usdt_network="TRC20", channel1="@dogs_demo_news",
                agent_base_url="https://agents.example.com", agent_username="agent_demo", agent_password="x", agent_currency="NPS100", auto_transfer=True,
                players=players, bot_deposits=[], withdraws=[], transfers=[], support=[], actions=[], adjustments=[])
    old = [{"id": f"o{n}{k}", **who(k % 5), "amount": a, "credit": a, "credited": a, "bonus": 0, "method": "shamcash", "tx_id": f"4418{n}20{k}", "status": "approved",
            "reason": "", "check": {}, "time": T(h), "approved_at": T(h)} for k, (a, h) in enumerate([(12000, 1), (26000, 26), (18000, 50), (34000, 74), (9000, 98), (21000, 122), (15000, 146)])]
    base["bot_deposits"] = old
    if n == 2:
        return base
    dep = lambda i, k, amount, credit, status, reason, check, h, **x: {"id": k, **who(i), "amount": amount, "credit": credit, "method": "shamcash", "tx_id": f"44190{k[1]}73", "status": status,
                                                                 "reason": reason, "check": check, "time": T(h), "site_account": PEOPLE[i][0], **x}
    base["bot_deposits"] = [
        dep(0, "d1", 10000, 10000, "verified", "", {"amount": 10000, "currency": "SYP"}, .1),
        dep(1, "d2", 20000, 15000, "mismatch", "المرسل فعلياً ≈ 15,000 NPS فقط", {"amount": 15000, "currency": "SYP"}, .4),
        dep(2, "d3", 5300, 5300, "pending", "USDT لا يُفحص تلقائياً. تأكد من وصول المبلغ بنفسك", {}, .8, method="usdt", network="TRC20", pay_amount=40, pay_currency="USDT"), *old]
    wd = lambda i, k, a, st, h: {"id": k, **who(i), "amount": a, "fee": a * .05, "net": a * .95, "destination": f"SC-90218{i}7", "status": st, "time": T(h), **({"decided_at": T(h - .3)} if st != "pending" else {})}
    base["withdraws"] = [wd(4, "w1", 30000, "pending", .3), wd(1, "w2", 12000, "pending", .9), wd(0, "w3", 8000, "paid", 2), wd(2, "w4", 6000, "rejected", 28)]
    tr = lambda i, k, a, st, h, reason="", **x: {"id": k, "deposit_id": k, **who(i), "account": PEOPLE[i][0], "amount": a, "status": st, "time": T(h), "reason": reason, **x}
    base["transfers"] = [tr(0, "t1", 12000, "unclear", .5, "لم تصل إجابة من المنصة"),
                         tr(1, "t2", 9000, "unclear", .7, "لم تصل إجابة من المنصة", direction="in", fee=450, destination="SC-9021817"),
                         tr(4, "t3", 6000, "failed", 1.5, "رصيد الوكيل لا يكفي"), tr(2, "t4", 18000, "sent", 3)]
    base["support"] = [{"id": "s1", **who(2), "text": "مرحبا، شحنت 5300 NPS ولم يصل الرصيد بعد. رقم العملية 44190373", "time": T(.6)},
                       {"id": "s2", **who(0), "text": "متى يصل السحب؟", "time": T(5), "reply": "تم الدفع قبل قليل، تفقد حسابك في ShamCash."}]
    base["actions"] = [{"time": T(.1 * k), "user": PEOPLE[k % 5][0], "text": ["💳 شحن", "💰 الأرصدة", "💸 سحب"][k % 3]} for k in range(9)]
    base["adjustments"] = [{"time": T(6), "player": "lina_sy", "telegram_id": 1, "amount": 2000, "reason": "تعويض عن تأخير", "by": "owner"}]
    return base


put = lambda name, data: (D / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
put("bots.json", {"b1": bot(1, "Dogs Bet دمشق"), "b2": bot(2, "Dogs Bet حلب")})
man = lambda k, p, a, c, st, h, note="": {"id": f"m{k}", "player": p, "amount": a, "currency": c, "tx_id": f"5520{k}81", "method": "ShamCash", "note": note,
                                          "cashier": "cashier_damascus", "status": st, "time": T(h), "approved_at": T(h)}
put("deposits.json", [man(1, "hassan_m", 7500, "NPS", "pending", .2, "دفع في المكتب"), man(2, "maya_r", 662500, "SYP", "approved", 1),
                      man(3, "ziad_7", 4000, "NPS", "rejected", 3)])
put("offers.json", [{"id": "o1", "title": "بونص أول شحن", "code": "WELCOME10", "kind": "percent", "value": 10, "max_uses": 100, "used": 37, "note": "", "active": True},
                    {"id": "o2", "title": "هدية العيد", "code": "EID5", "kind": "fixed", "value": 500, "unit": "NPS", "max_uses": 50, "used": 50, "note": "", "active": False}])
RATE = {"buy": 13100, "sell": 13250, "timestamp": NOW.isoformat()}
put("settings.json", {"unit": "NPS", "syp_rate": 13250.0, "rate_sell": 13250.0, "rate_buy": 13100.0, "rate_side": "sell", "rate_updated": NOW.isoformat(), "min_deposit": 500,
                      "max_deposit": 500000, "min_withdraw": 2000, "max_withdraw": 500000, "withdraw_fee": 5})


async def start_bot(bot_id, info):
    info["status"] = "running"


async def notify(bot_id, telegram_id, text, keyboard=None):
    SENT.append((text, keyboard))
    return True


SENT = []
runner.start_bot, runner.notify = start_bot, notify
runner.verify_shamcash = lambda info, tx: {"ok": True, "amount": 10000, "currency": "SYP"}
runner._register_on_platform = lambda *a: (True, "✅ الحساب جاهز على الموقع.")
runner.make_site_password = lambda: "Demo-7Kq2!"
agent.player_balance = lambda *a: 42000.0
agent.take_from_player = agent.send_to_player = lambda *a: None
from app import main  # noqa: E402


async def main_bot_ok(token):
    return "dogs_main_bot"


async def main_bot_start(token, username, on_token):
    main.maker.state.update(status="running" if token else "off", username=username)


main.maker.check, main.maker.start = main_bot_ok, main_bot_start


@main.app.post("/demo-created")
async def demo_created():
    """Pretend the owner has just confirmed the newest request in Telegram."""
    req = list(main.maker._requests.values())[-1]
    await main.add_bot(req, "555123:demo-demo-demo-demo-demo-demo-demo-1")
    req.update(tg_id=555123, tg_name="dogs_homs_bot", done=True)
    return {}

main.fetch_market_rate = lambda: RATE
for name in ("cashier_damascus", "cashier_aleppo"):
    main.CASHIERS[name] = {"password_hash": main.hash_password("demo-cash-1"), "name": name, "can": ["coupons"]}

for name, can in (("sami", ["coupons"]), ("rana", list(main.PERMISSIONS)), ("viewer", [])):  # sub-owners
    main.SUBS[name] = {"password_hash": main.hash_password("demo-sub-1"), "can": can, "created": T(90)}

if os.getenv("DEMO_EMPTY"):  # a panel on its first day, for check-tour.sh
    main.BOTS.clear(); runner.save_bots(main.BOTS); runner.save_deposits([]); runner.save_offers([])

SCRIPTS = {
    "start": ["/start"],
    "account": ["👤 إنشاء حساب", "lina_2027"],
    "deposit": ["💳 شحن", "ShamCash", "10000", "44990173"],
    "withdraw": ["💸 سحب", "10000", "ShamCash", "SC-9021807", "✅ تأكيد"],
}
CSS = """body{margin:0;font:15px/1.55 'IBM Plex Sans Arabic',sans-serif;background:#dfe7ee}#chat{width:390px;box-sizing:border-box;padding:14px 12px 12px}
.b{width:fit-content;max-width:84%;padding:8px 12px;border-radius:14px;margin:0 0 9px;background:#fff;white-space:pre-line;color:#15202b}
.me{background:#d9fdd3;margin-inline-start:auto}.kb{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:12px}.kb.one{grid-template-columns:1fr}
.kb i{font-style:normal;background:#fff;border-radius:9px;padding:9px;text-align:center;font-weight:600}code{font-family:inherit;color:#1d6fa5;direction:ltr;unicode-bidi:isolate}.me{unicode-bidi:plaintext}"""


async def talk(name):
    info = {**json.loads((D / "bots.json").read_text())["b1"], "id": "demo"}
    info["players"] = {}
    if name in ("deposit", "withdraw"):
        info["players"]["5"] = {"telegram_id": 5, "username": "lina_sy", "name": "لينا", "balance": 0, "accounts": [{"username": "lina_2027", "password": "-", "on_site": True}]}
    out, last = [], []

    async def answer(text, reply_markup=None):
        out.append(("bot", text)); last[:] = [reply_markup]

    for said in SCRIPTS[name]:
        out.append(("me", texts.esc(said))); SENT.clear()
        message = NS(from_user=NS(id=5, username="lina_sy", full_name="لينا"), text=said, media_group_id=None, content_type="text", answer=answer)
        await runner.handle_message("demo", info, message)
        out += [("bot", t) for t, k in SENT if k]
        last[:] = [k for _, k in SENT if k][-1:] or last
    runner.set_state("demo", 5, None)
    rows = last[0].keyboard if last and last[0] else []
    keys = "".join(f"<i>{b.text}</i>" for row in rows for b in row)
    return "".join(f'<div class="b {who}">{text}</div>' for who, text in out) + (f'<div class="kb {"one" if len(rows) == 1 else ""}">{keys}</div>' if keys else "")


@main.app.get("/demo-chat/{name}")
async def demo_chat(name: str):
    if name == "alerts":
        b = main.BOTS["b1"]
        who = list(b["players"].values())
        items = [texts.owner_deposit(who[0], b["bot_deposits"][0]), texts.owner_withdraw(who[4], b["withdraws"][0], "rami88"), texts.owner_support(who[2], b["support"][0]["text"])]
        html = "".join(f'<div class="b">{t}</div>' for t in items)
    else:
        html = await talk(name)
    return main.HTMLResponse(f'<!DOCTYPE html><html lang="ar" dir="rtl"><meta name="viewport" content="width=device-width"><link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;600;700&display=swap" rel="stylesheet">'
                             f"<style>{CSS}</style><div id=chat>{html}</div></html>")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(main.app, port=int(sys.argv[1]), log_level="warning")
