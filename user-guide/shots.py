"""Writes the capture configs (one per role/screen size) into .configs/. Used by build.sh."""
import json
from pathlib import Path

OUT = Path(__file__).parent / ".configs"; OUT.mkdir(exist_ok=True)
card = lambda title: f"section.card:has(h2:text-is('{title}'))"
row = lambda text: f"tr:has-text('{text}')"
btn = lambda scope, text: f"{scope} >> button:has-text('{text}')"
co = lambda **k: [{"key": a, "selector": b} for a, b in k.items()]
S = lambda id, url, clip=None, actions=(), callouts=(), **k: {"id": id, "url": url, "actions": list(actions), "callouts": list(callouts), **({"clip": clip} if clip else {}), **k}
fill = lambda sel, v: {"fill": {"selector": sel, "value": v}}


def config(name, port, user, pw, viewport, screens, mobile=True, hide_bars=True):
    (OUT / f"{name}.json").write_text(json.dumps({
        "base_url": f"http://localhost:{port}", "display_base_url": "https://wolf.ahmad-zaven.io", "viewport": viewport, "is_mobile": mobile, "locale": "ar-SY",
        "css": ".tabbar,.mtop{display:none!important}" if hide_bars else "", "delay_ms": 150,
        "login": {"url": "/login", "actions": [fill("#l-user", user), fill("#l-pass", pw), {"click": "button[type=submit]"}], "wait_for": "main"},
        "languages": {"ar": {}}, "screens": screens}, ensure_ascii=False, indent=1), encoding="utf-8")


TALL = {"width": 390, "height": 2600}
OWNER = ("owner", "demo-owner-1")
W1, W2 = row("rami88"), row("abu_khaled")
dep = lambda who: f"section.card:has(h2:text-is('من البوتات')) >> tr:has-text('{who}')"
tr = lambda who: f"#transfers >> tr:has-text('{who}')"
config("work", 8201, *OWNER, TALL, [
    S("kpis", "/", ".kpis", callouts=co(dep=".kpis .kpi:nth-child(1)", wd=".kpis .kpi:nth-child(2)", wait=".kpis .kpi:nth-child(3)", owed=".kpis .kpi:nth-child(4)")),
    S("dep-ok", "/deposits", dep("lina_sy"), callouts=co(credit=f"{dep('lina_sy')} >> td[data-label='سيُضاف']", check=f"{dep('lina_sy')} >> .pill", yes=btn(dep("lina_sy"), "قبول"), no=btn(dep("lina_sy"), "رفض"))),
    S("dep-less", "/deposits", dep("abu_khaled"), callouts=co(credit=f"{dep('abu_khaled')} >> td[data-label='سيُضاف']", check=f"{dep('abu_khaled')} >> .pill")),
    S("dep-unv", "/deposits", dep("sara_h"), callouts=co(tx=f"{dep('sara_h')} >> td[data-label='رقم العملية'] .mono", check=f"{dep('sara_h')} >> .pill", yes=btn(dep("sara_h"), "قبول"))),
    S("dep-man", "/deposits", row("hassan_m"), callouts=co(cash=f"{row('hassan_m')} >> td[data-label='الكاشير']", yes=btn(row("hassan_m"), "قبول"))),
    S("wd", "/withdraws", W1, callouts=co(net=f"{W1} >> td[data-label='ادفع له']", dest=f"{W1} >> td[data-label='إلى حساب']", paid=btn(W1, "تم الدفع"), no=btn(W1, "رفض وإرجاع"))),
    S("tr-out", "/bots/b1", tr("lina_sy"), callouts=co(acc=f"{tr('lina_sy')} >> td[data-label='حساب المنصة']", amt=f"{tr('lina_sy')} >> td[data-label='المبلغ']", yes=f"{tr('lina_sy')} >> button.ok", no=f"{tr('lina_sy')} >> button.danger")),
    S("tr-in", "/bots/b1", tr("abu_khaled"), callouts=co(yes=f"{tr('abu_khaled')} >> button.ok", no=f"{tr('abu_khaled')} >> button.danger")),
    S("tr-fail", "/bots/b1", tr("rami88"), callouts=co(why=f"{tr('rami88')} >> td[data-label='الحالة'] .meta", again=btn(tr("rami88"), "إرسال مرة أخرى"))),
    S("player", "/users?bot=b1", "main", [fill("input[name=q]", "lina"), {"press": "Enter"}, {"wait_for": "text=مطابق للبحث"}, {"click": "summary.btn"}, fill("input[name=amount]", "2000"), fill("input[name=reason]", "تعويض عن تأخير")],
      co(search=".search", amount="input[name=amount]", reason="input[name=reason]", save=".pop button", ban="button:has-text('إيقاف')")),
    S("support", "/bots/b1", "#support", [fill("#support input[name=text]", "تم التحقق، سيصلك الرصيد خلال دقائق.")], co(msg="#support .msg p", reply="#support input[name=text]", send="#support .msg-form button")),
])
config("setup", 8202, *OWNER, TALL, [
    S("rate", "/prices", card("سعر السوق السوري"), callouts=co(upd="p:has-text('آخر تحديث')", side="form[action='/prices/refresh']")),
    S("limits", "/prices", card("الحدود والرسوم"), callouts=co(fee="#p-fee", save="button:has-text('حفظ لكل البوتات')")),
    S("offer", "/offers", card("عرض أو كوبون جديد"), [fill("#o-title", "بونص أول شحن"), fill("#o-code", "WELCOME20"), fill("#o-val", "20"), {"eval": "document.querySelectorAll('.form-grid.two+.form-grid~label,#o-note').forEach(e=>e.style.display='none')"}],
      co(code="#o-code", kind="#o-kind", val="#o-val", max="#o-max", add="form button:has-text('إضافة')")),
    S("offer-row", "/offers", row("WELCOME10"), callouts=co(used="td[data-label='الاستخدام']", off="button:has-text('إيقاف')", rm="button:has-text('حذف')")),
    S("sham", "/bots/b1", "#pay .grid-2 > div >> nth=0", callouts=co(s1="#pay-s1", api="#pay-api", unit="#pay-unit")),
    S("pay-other", "/bots/b1", "#pay .grid-2 > div >> nth=1", callouts=co(other="#pay-syr", whish="#pay-whish", usdt="#pay-usdt")),
    S("channels", "/bots/b1", "#channels", callouts=co(ch="#ch-1", save="#channels button")),
    S("team-new", "/team", "#new-sub", [fill("#t-name", "sami"), {"click": "#new-sub [value=coupons]"}], co(name="#t-name", can="#new-sub [value=coupons]", add="#new-sub button")),
    S("team-edit", "/team", ".sub-card >> nth=0", callouts=co(save=".sub-card >> nth=0 >> button >> nth=0", new=".sub-card >> nth=0 >> button >> nth=1", rm=".sub-card >> nth=0 >> button >> nth=2")),
    S("alerts-set", "/settings", "#owner", [fill("#s-owner", "123456789")], co(id="#s-owner", save="#owner button")),
    S("agent", "/bots/b1", "#agent", callouts=co(url="#b-url", user="#b-au", pw="#b-ap", cur="#b-cur", link="#agent label:has(input[type=checkbox])", test="button:has-text('حفظ واختبار الاتصال')")),
    S("bot-limits", "/bots/b1", card("الحدود والرسوم لهذا البوت")),
    S("logo", "/bots/b1", card("اللوجو"), callouts=co(file="input[type=file]", up="button:has-text('رفع اللوجو')")),
    S("ident", "/bots/b1", card("الاسم والتوكن"), callouts=co(name="#m-name", token="#m-token", save="button:has-text('حفظ وإعادة تشغيل')")),
    S("run", "/bots/b1", card("التشغيل والكاشير"), callouts=co(re="button:has-text('إعادة تشغيل البوت')", pw="button:has-text('كلمة مرور جديدة للكاشير')")),
    S("cash-move", "/bots/b1", "#cashier-move", callouts=co(who="#m-cashier", save="#cashier-move button")),
    S("cash-can", "/bots/b1", "#cashier-can", callouts=co(box="#cashier-can .check", save="#cashier-can button")),
    S("delete", "/bots/b1", ".danger-zone", callouts=co(owed=".danger-zone .notice", name="#m-del", rm=".danger-zone button")),
    S("main-bot", "/bots", "#main-bot", [fill("#m-token", "123456789:AAExample-Token-From-BotFather")], co(token="#m-token", save="#main-bot button:has-text('ربط البوت الرئيسي')")),
    S("main-ok", None, "#main-bot", [{"click": "#main-bot button:has-text('ربط البوت الرئيسي')"}, {"wait_for": "#main-bot .notice.ok"}], co(ok="#main-bot .pill")),
    S("new-bot", "/bots/new", "form .grid-2", [fill("#n-name", "Dogs Bet حمص"), {"check": "input[name=generate]"}],
      co(name="#n-name", token="#n-token", gen="label.check", who="#n-same")),
    S("new-wait", None, "section.card", [{"click": "button:has-text('إنشاء وتشغيل')"}, {"wait_for": ".steps"}], co(open="a:has-text('فتح تيليجرام')")),
    S("new-cash", None, ".notice.warn", [{"eval": "fetch('/demo-created',{method:'POST'})"}, {"wait_for": ".notice.warn"}, {"eval": "document.querySelector('.notice b.mono').textContent='Xk7-demo-Pw3q'"}]),
    *[S(f"chat-{n}", f"/demo-chat/{n}", "#chat", clip_padding=0) for n in ("start", "account", "deposit", "withdraw", "alerts")],
])
PHONE = {"width": 390, "height": 800}
nav = lambda n: f".tabbar > :nth-child({n})"
config("phone", 8203, *OWNER, PHONE, [
    S("home-phone", "/", callouts=co(rate=".rate-chip", todo=".notice", tabs=".tabbar")),
    S("tour-menu", "/", None, [{"click": ".mtop [data-tour-start]"}, {"wait_for": "site-tour .item"}], co(help=".mtop [data-tour-start]", pick="site-tour .item[data-id=owner-start]", voice="site-tour [data-a=voice]")),
    S("more", "/", actions=[{"click": ".tabbar summary"}], callouts=co(prices=".more-menu a:nth-child(1)", offers=".more-menu a:nth-child(2)", bots=".more-menu a:nth-child(3)", sham=".more-menu a:nth-child(4)", out=".more-menu a:nth-child(5)")),
    S("login", "/logout", ".login", callouts=co(user="#l-user", pw="#l-pass", go="button")),
], hide_bars=False)
config("desk", 8203, *OWNER, {"width": 1280, "height": 800}, [
    S("home-desk", "/", callouts=co(nav=".nav", kpi=".kpis", todo=".notice", out=".logout")),
], mobile=False, hide_bars=False)
config("cash", 8204, "cashier_damascus", "demo-cash-1", TALL, [
    S("c-home", "/", ".kpis", callouts=co(dep=".kpis .kpi:nth-child(1)", wd=".kpis .kpi:nth-child(2)", today=".kpis .kpi:nth-child(3)", wait=".kpis .kpi:nth-child(4)")),
    S("c-dep", "/deposits", dep("lina_sy"), callouts=co(credit=f"{dep('lina_sy')} >> td[data-label='سيُضاف']", check=f"{dep('lina_sy')} >> .pill", yes=btn(dep("lina_sy"), "قبول"), no=btn(dep("lina_sy"), "رفض"))),
    S("c-wd", "/withdraws", W1, callouts=co(net=f"{W1} >> td[data-label='ادفع له']", dest=f"{W1} >> td[data-label='إلى حساب']", paid=btn(W1, "تم الدفع"), no=btn(W1, "رفض وإرجاع"))),
    S("c-support", "/support", "main .card .msg:first-of-type", [fill(".msg-form input", "تم التحقق، سيصلك الرصيد خلال دقائق.")], co(reply=".msg-form input", send=".msg-form button")),
    S("c-form", "/deposits", card("تسجيل شحن يدوي"), [fill("#f-player", "hassan_m"), fill("#f-amount", "75"), fill("#f-tx", "55204810"), fill("#f-note", "دفع في المكتب")],
      co(player="#f-player", amount="#f-amount", cur="#f-cur", tx="#f-tx", save="form button:has-text('تسجيل الشحن')")),
    S("c-list", "/deposits", card("سجل شحناتي")),
])
