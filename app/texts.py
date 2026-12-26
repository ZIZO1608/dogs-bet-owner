"""Everything the bot says, in one place. Messages are Telegram HTML, so every value from outside goes through esc()."""

from html import escape

DEPOSIT_STATUS = {"approved": "✅ مقبول", "rejected": "❌ مرفوض"}  # anything else is still being reviewed
WITHDRAW_STATUS = {"paid": "✅ تم الدفع", "rejected": "❌ مرفوض وأُعيد المبلغ"}

BANNED = "⛔️ حسابك موقوف. تواصل مع الدعم."
CANCELLED = "👌 تم الإلغاء. اختر من القائمة."
NOTHING_TO_CANCEL = "لا يوجد شيء لإلغائه. اختر من القائمة 👇"
NOTHING_TO_CONFIRM = "لا يوجد طلب بانتظار التأكيد. راجع «سجل عملياتي»."
UNKNOWN = "🤔 لم أفهم رسالتك. اختر من القائمة 👇"
ERROR = "😕 حدث خطأ غير متوقع. راجع «سجل عملياتي» قبل أن تعيد المحاولة."

ASK_USERNAME = (
    "👤 <b>إنشاء حساب جديد</b>\n\nأرسل اسم المستخدم الذي تريده:\n"
    "• حروف إنجليزية وأرقام و _ فقط\n• من 3 إلى 20 حرفاً\n\nمثال: <code>dog_123</code>"
)
BAD_USERNAME = "⚠️ الاسم غير مناسب. استخدم حروفاً إنجليزية وأرقاماً و _ فقط، من 3 إلى 20 حرفاً."
USERNAME_TAKEN = "⚠️ هذا الاسم مستخدم. أرسل اسماً آخر."
CREATING = "⏳ جارٍ إنشاء حسابك…"
NO_ACCOUNTS = "📭 لا توجد لديك حسابات بعد. اضغط «إنشاء حساب»."

BAD_AMOUNT = "⚠️ أرسل المبلغ بالدولار كرقم فقط، مثل <code>50</code> أو <code>12.5</code>"
BAD_TX = "⚠️ رقم العملية غير صحيح. انسخه من ShamCash وأرسله وحده بدون أي كلام."
TX_USED = "⚠️ رقم العملية هذا مستخدم من قبل. تأكد منه وأرسله مرة أخرى، أو اضغط إلغاء."
CHECKING = "⏳ جارٍ التحقق من العملية…"

ASK_ACCOUNT = "🎮 إلى أي حساب تريد الشحن؟ اختر من الأزرار 👇"
PICK_ACCOUNT = "⚠️ اختر واحداً من حساباتك من الأزرار 👇"
ACCOUNT_FIRST = "🎮 الشحن يصل مباشرة إلى حسابك على الموقع. اضغط «إنشاء حساب» أولاً، ثم اشحن."

READING_BALANCE = "⏳ جارٍ قراءة رصيدك على الموقع…"
TAKING_FROM_SITE = "⏳ جارٍ سحب المبلغ من حسابك على الموقع…"
SITE_UNAVAILABLE = "😕 تعذر الوصول إلى حسابك على الموقع الآن. لم يُسحب أي مبلغ. حاول لاحقاً أو تواصل مع الدعم."
SITE_WITHDRAW_UNCLEAR = (
    "⏳ <b>طلب السحب قيد التأكد</b>\n\nلم يصلنا رد واضح من الموقع. ستتأكد الإدارة وسيصلك إشعار.\nلا ترسل الطلب مرة ثانية."
)

ASK_DESTINATION = "🏦 أرسل رقم حساب ShamCash الذي تريد استلام المبلغ عليه."
BAD_DESTINATION = "⚠️ رقم الحساب غير صحيح. أرسله مرة أخرى."
PRESS_CONFIRM = "اضغط «تأكيد» لإرسال طلب السحب، أو «إلغاء» للتراجع."

ASK_COUPON = "🎁 أرسل كود الكوبون."
ASK_SUPPORT = "💬 اكتب رسالتك في رسالة واحدة، وسيصلك الرد هنا."
SUPPORT_SENT = "✅ وصلت رسالتك للدعم. سنرد عليك هنا."
NO_HISTORY = "📭 لا توجد عمليات بعد."

MEDIA = {
    "photo": "🖼 وصلتني صورة", "sticker": "😄 ملصق جميل", "video": "🎬 وصلني فيديو", "animation": "🎬 وصلتني صورة متحركة",
    "voice": "🎤 وصلتني رسالة صوتية", "audio": "🎵 وصلني ملف صوتي", "video_note": "🎬 وصلني فيديو",
    "document": "📎 وصلني ملف", "location": "📍 وصلني موقع", "contact": "👤 وصلتني جهة اتصال",
}
# What to send instead of a picture or sticker, for each step.
NEEDED = {
    "account_user": "أرسل اسم المستخدم كتابةً.",
    "deposit_account": "اختر واحداً من حساباتك من الأزرار 👇",
    "deposit_amount": "أرسل المبلغ كرقم، مثل <code>50</code>",
    "deposit_tx": "لا أستطيع قراءة الإيصال من صورة. انسخ رقم العملية وأرسله كتابةً.",
    "withdraw_source": "اختر من أين تريد السحب من الأزرار 👇",
    "withdraw_amount": "أرسل المبلغ كرقم، مثل <code>50</code>",
    "withdraw_dest": "أرسل رقم حساب ShamCash كتابةً.",
    "withdraw_confirm": PRESS_CONFIRM,
    "coupon": "أرسل كود الكوبون كتابةً.",
    "support": "اكتب مشكلتك كتابةً، فالصور لا تصل للدعم.",
}


def esc(value) -> str:
    return escape(str(value if value is not None else ""), quote=False)


def num(value) -> str:
    """1250.0 → 1,250 · 40.5 → 40.50"""
    number = float(value or 0)
    return f"{number:,.0f}" if number == int(number) else f"{number:,.2f}"


def usd(value) -> str:
    return f"{num(value)}$"


def ltr(value) -> str:
    """Keeps dates in the right order inside Arabic text."""
    return f"\u2066{esc(value)}\u2069"


def limits(lo: float, hi: float) -> str:
    return f"من {usd(lo)} إلى {usd(hi)}" if hi < 10**9 else f"{usd(lo)} على الأقل"


def media(kind: str, step: str | None) -> str:
    return f"{MEDIA.get(kind, '📩 وصلتني رسالتك')}، لكنني أفهم الرسائل المكتوبة فقط.\n\n" + (
        NEEDED.get(step or "") or "اختر من القائمة 👇"
    )


def _rate(info: dict) -> str:
    return f"💱 سعر الدولار: <b>{num(info['syp_rate'])}</b> ل.س" if info.get("syp_rate") else ""


def welcome(info: dict) -> str:
    parts = [f"🐶 أهلاً بك في <b>{esc(info.get('name'))}</b>!", _rate(info), "اختر ما تريد من القائمة 👇"]
    return "\n\n".join(part for part in parts if part)


def balance(info: dict, player: dict) -> str:
    lines = [f"💰 رصيدك في البوت: <b>{usd(player.get('balance'))}</b>"]
    if player.get("deposit_bonus"):
        lines.append(f"🎁 بونص شحنتك القادمة: <b>{num(player['deposit_bonus'].get('percent'))}%</b>")
    return "\n".join([*lines, _rate(info)]).strip()


# ── accounts ──────────────────────────────────────────────────────────────────


def _credentials(account: dict) -> str:
    return f"👤 <code>{esc(account.get('username'))}</code>\n🔑 <code>{esc(account.get('password'))}</code>"


def account_created(account: dict, note: str) -> str:
    return f"🎉 <b>تم إنشاء حسابك</b>\n\n{_credentials(account)}\n\n{esc(note)}\nاضغط على الاسم أو كلمة المرور للنسخ."


def account_failed(note: str) -> str:
    return f"😕 <b>لم يتم إنشاء الحساب</b>\n{esc(note)}"


def accounts(rows: list[dict]) -> str:
    return "📂 <b>حساباتك</b>\n\n" + "\n\n".join(_credentials(row) for row in rows[-30:])


# ── deposits ──────────────────────────────────────────────────────────────────


def ask_deposit(lo: float, hi: float, account: str | None = None) -> str:
    target = f"🎮 إلى حساب: <code>{esc(account)}</code>\n" if account else ""
    return f"💳 <b>شحن ShamCash</b>\n\n{target}أرسل مبلغ الشحن بالدولار.\nالحدود: {limits(lo, hi)}"


def out_of_limits(lo: float, hi: float) -> str:
    return f"⚠️ المبلغ خارج الحدود. المسموح {limits(lo, hi)}."


def pay_shamcash(info: dict, amount: float, targets: list[str]) -> str:
    rate = float(info.get("syp_rate") or 0)
    lines = ["💳 <b>شحن ShamCash</b>", "", f"💵 المبلغ: <b>{usd(amount)}</b>"]
    if rate:
        lines += [f"💱 سعر الدولار: {num(rate)} ل.س", f"👉 ادفع: <b>{num(round(amount * rate))}</b> ل.س تقريباً"]
    if targets:
        lines += ["", "1️⃣ ادفع إلى واحد من هذه (اضغط للنسخ):", *(f"<code>{esc(t)}</code>" for t in targets)]
    else:
        lines += ["", "1️⃣ حساب الدفع غير مضاف بعد. اطلبه من «الدعم» قبل أن تدفع."]
    return "\n".join([*lines, "", "2️⃣ بعد الدفع أرسل <b>رقم العملية</b> هنا."])


def _on_site(transfer: dict) -> str:
    """The same money as the player sees it on the platform, when that isn't dollars."""
    if not transfer.get("site_amount") or transfer.get("site_currency") == "USD":
        return ""
    return f" ({num(transfer['site_amount'])} {esc(transfer['site_currency'])})"


def deposit_saved(row: dict) -> str:
    head = f"رقم الطلب: <code>{row['id']}</code>\n"
    if row["status"] == "verified":
        check = row["check"]
        paid = f"{num(check.get('amount'))} {esc(check.get('currency'))}"
        return f"✅ <b>تم التحقق من العملية</b>\n\n{head}المدفوع: {paid}\n\n⏳ بانتظار موافقة الإدارة، وسيصلك إشعار."
    if row["status"] == "mismatch":
        return (f"⚠️ <b>المبلغ المحوّل أقل من المطلوب</b>\n\n{head}طلبت: {usd(row['amount'])}\n"
                f"وصل تقريباً: {usd(row['credit_usd'])}\n\n⏳ ستراجع الإدارة الطلب، وسيصلك إشعار.")
    return f"📝 <b>تم حفظ طلب الشحن</b>\n\n{head}المبلغ: {usd(row['amount'])}\n\n⏳ ستراجعه الإدارة، وسيصلك إشعار."


def deposit_approved(credit: float, bonus: float, new_balance: float | None, transfer: dict | None = None) -> str:
    lines = ["✅ <b>تم قبول الشحن</b>", "", f"💵 المبلغ: <b>{usd(credit)}</b>"]
    if bonus:
        lines.append(f"🎁 بونص: <b>{usd(bonus)}</b>")
    if transfer and transfer["status"] == "sent":
        lines.append(f"🎮 وصل إلى حسابك: <code>{esc(transfer['account'])}</code>{_on_site(transfer)}")
    elif transfer and transfer["status"] == "unclear":
        lines.append("⏳ التحويل إلى حسابك على الموقع قيد التأكد، وسيصلك إشعار.")
    elif new_balance is not None:
        lines.append(f"💰 رصيدك في البوت: <b>{usd(new_balance)}</b>")
    return "\n".join(lines)


def transfer_arrived(transfer: dict) -> str:
    return f"🎮 <b>وصل الشحن إلى حسابك</b>\n\n💵 {usd(transfer['amount'])}{_on_site(transfer)}\n👤 <code>{esc(transfer['account'])}</code>"


def transfer_refunded(transfer: dict, new_balance: float | None) -> str:
    text = f"ℹ️ لم يصل التحويل إلى حسابك على الموقع، وأُعيد {usd(transfer['amount'])} إلى رصيدك في البوت."
    return text + (f"\n💰 رصيدك الآن: <b>{usd(new_balance)}</b>" if new_balance is not None else "")


def deposit_rejected(row: dict) -> str:
    return (f"❌ <b>تم رفض طلب الشحن</b>\n\nالمبلغ: {usd(row.get('amount'))}\n"
            f"رقم العملية: <code>{esc(row.get('tx_id'))}</code>\n\nإذا كان هناك خطأ، تواصل مع «الدعم».")


# ── withdrawals ───────────────────────────────────────────────────────────────


def _fee(info: dict) -> str:
    return f"{num(info.get('withdraw_fee'))}%"


def _balance_of(account: str | None) -> str:
    return f"رصيد <code>{esc(account)}</code> على الموقع" if account else "رصيدك"


def ask_source(bot_balance: float) -> str:
    return f"💸 <b>سحب</b>\n\nمن أين تريد السحب؟ اختر من الأزرار 👇\n\n💰 رصيد البوت: {usd(bot_balance)}"


def site_withdraw_failed(not_enough: bool) -> str:
    if not_enough:
        return "⚠️ رصيدك على الموقع لم يعد يكفي. لم يُسحب أي مبلغ."
    return "😕 <b>لم يتم السحب</b>\n\nالموقع لم يقبل سحب هذا المبلغ، ولم يُسحب شيء من حسابك. تواصل مع «الدعم»."


def site_withdraw_kept(transfer: dict, new_balance: float, error: str) -> str:
    return (f"ℹ️ خرج {usd(transfer['amount'])} من حسابك على الموقع وأصبح في رصيد البوت، لكن لم يُسجل طلب السحب.\n{error}\n\n"
            f"💰 رصيد البوت الآن: <b>{usd(new_balance)}</b>")


def withdraw_intro(info: dict, current: float, lo: float, hi: float, enough: bool, account: str | None = None) -> str:
    end = "أرسل مبلغ السحب بالدولار." if enough else "⚠️ رصيدك لا يكفي للسحب الآن."
    return (f"💸 <b>سحب</b>\n\n💰 {_balance_of(account)}: <b>{usd(current)}</b>\n📏 الحدود: {limits(lo, hi)}\n"
            f"🧾 الرسوم: {_fee(info)}\n\n{end}")


def low_balance(current: float) -> str:
    return f"⚠️ رصيدك غير كافٍ. رصيدك: {usd(current)}"


def confirm_withdraw(info: dict, current: float, amount: float, fee: float, net: float, dest: str, lo: float, hi: float,
                     account: str | None = None) -> str:
    return (f"🔎 <b>راجع طلب السحب</b>\n\n💰 {_balance_of(account)}: {usd(current)}\n📏 الحدود: {limits(lo, hi)}\n\n"
            f"💵 المبلغ: {usd(amount)}\n🧾 الرسوم ({_fee(info)}): {usd(fee)}\n📬 يصلك: <b>{usd(net)}</b>\n"
            f"🏦 إلى: <code>{esc(dest)}</code>\n\nتأكد من رقم الحساب ثم اضغط «تأكيد».")


def withdraw_changed() -> str:
    return "ℹ️ تغيّرت الرسوم أثناء طلبك. راجع المبالغ الجديدة:"


def withdraw_saved(row: dict, new_balance: float) -> str:
    return (f"✅ <b>تم تسجيل طلب السحب</b>\n\nرقم الطلب: <code>{row['id']}</code>\n📬 يصلك: <b>{usd(row['net'])}</b>\n"
            f"💰 رصيدك في البوت: {usd(new_balance)}\n\n⏳ سيصلك إشعار عند الدفع.")


def withdraw_paid(row: dict) -> str:
    return (f"✅ <b>تم دفع السحب</b>\n\n📬 المبلغ: <b>{usd(row.get('net'))}</b>\n"
            f"🏦 إلى: <code>{esc(row.get('destination'))}</code>")


def withdraw_rejected(row: dict, new_balance: float | None) -> str:
    text = f"❌ <b>تم رفض السحب</b>\n\nأُعيد {usd(row.get('amount'))} إلى رصيدك في البوت."
    return text + (f"\n💰 رصيدك الآن: <b>{usd(new_balance)}</b>" if new_balance is not None else "")


# ── history, support, adjustments ─────────────────────────────────────────────


def history(rows: list[tuple[str, dict]], transfers: dict[str, dict]) -> str:
    """rows: ("deposit" | "withdraw" | "site_withdraw", row), newest first. transfers: by deposit id."""
    blocks = []
    for kind, row in rows:
        if kind == "deposit":
            status = DEPOSIT_STATUS.get(row.get("status"), "⏳ قيد المراجعة")
            moved = transfers.get(row.get("id"), {}).get("status") if row.get("status") == "approved" else None
            status += {"sent": " · 🎮 وصل للموقع", "unclear": " · ⏳ التحويل قيد التأكد"}.get(moved, "")
            amount = row.get("credited") if row.get("status") == "approved" else row.get("amount")
            blocks.append(f"⬇️ شحن <b>{usd(row.get('amount') if amount is None else amount)}</b> · {status}\n{ltr(row.get('time'))}")
        elif kind == "site_withdraw":
            blocks.append(f"⬆️ سحب من الموقع <b>{usd(row['amount'])}</b> · ⏳ قيد التأكد\n{ltr(row.get('time'))}")
        else:
            status = WITHDRAW_STATUS.get(row.get("status"), "⏳ قيد التنفيذ")
            blocks.append(f"⬆️ سحب <b>{usd(row.get('amount'))}</b> (يصلك {usd(row.get('net'))}) · {status}\n{ltr(row.get('time'))}")
    return f"📜 <b>آخر {len(rows)} عمليات</b>\n\n" + "\n\n".join(blocks)


def support_reply(text: str) -> str:
    return f"💬 <b>رد الدعم</b>\n\n{esc(text)}"


def balance_adjusted(amount: float, new_balance: float) -> str:
    sign = "➕" if amount > 0 else "➖"
    return f"ℹ️ <b>تم تعديل رصيدك</b>\n\n{sign} {usd(abs(amount))}\n💰 رصيدك الآن: <b>{usd(new_balance)}</b>"


# ── messages to the owner ─────────────────────────────────────────────────────


def _who(player: dict) -> str:
    user_id, username = player["telegram_id"], str(player.get("username") or "")
    handle = f" @{esc(username)}" if username and username != str(user_id) else ""
    return f"👤 {esc(player.get('name') or user_id)}{handle} · <code>{user_id}</code>"


def owner_deposit(player: dict, row: dict) -> str:
    check = {"verified": "✅ تم التحقق من ShamCash", "mismatch": f"⚠️ {esc(row.get('reason'))}"}.get(
        row["status"], f"⚠️ لم يتم التحقق، افحصها بنفسك: {esc(str(row.get('reason'))[:200])}")
    return (f"🔔 <b>طلب شحن جديد</b>\n\n{_who(player)}\n💵 المبلغ: {usd(row['amount'])}\n➕ سيُضاف: <b>{usd(row['credit_usd'])}</b>\n"
            f"🧾 رقم العملية: <code>{esc(row['tx_id'])}</code>\n{check}\n\nوافق أو ارفض من لوحة التحكم.")


def owner_withdraw(player: dict, row: dict, account: str | None = None) -> str:
    source = f"🎮 خرج المبلغ من حسابه على المنصة: <code>{esc(account)}</code>\n" if account else ""
    return (f"🔔 <b>طلب سحب جديد</b>\n\n{_who(player)}\n📬 ادفع له: <b>{usd(row['net'])}</b>\n"
            f"💵 المبلغ {usd(row['amount'])} · الرسوم {usd(row['fee'])}\n🏦 إلى: <code>{esc(row['destination'])}</code>\n{source}\n"
            "بعد الدفع اضغط «تم الدفع» في لوحة التحكم.")


def owner_transfer(transfer: dict) -> str:
    head = (f"👤 {esc(transfer['player'])} · <code>{transfer['telegram_id']}</code>\n🎮 الحساب: <code>{esc(transfer['account'])}</code>\n"
            f"💵 {usd(transfer['amount'])}{_on_site(transfer)}\n📝 {esc(str(transfer.get('reason'))[:400])}")
    if transfer.get("direction") == "in":
        if transfer["status"] == "failed":
            return f"❌ <b>المنصة لم تقبل سحباً من حساب لاعب</b>\n\n{head}\n\nلم يتحرك أي مبلغ، وتم إبلاغ اللاعب."
        return (f"⚠️ <b>سحب من المنصة غير مؤكد</b>\n\n{head}\n\nافحص رصيد اللاعب على المنصة، ثم اختر من صفحة البوت: "
                "«خرج المبلغ» أو «لم يخرج».\nلا تدفع للاعب قبل الفحص.")
    if transfer["status"] == "failed":
        return f"❌ <b>لم يصل الشحن إلى المنصة</b>\n\n{head}\n\nلم يخرج أي مبلغ، وبقي في رصيد اللاعب بالبوت. يمكنك الإعادة من صفحة البوت."
    return (f"⚠️ <b>تحويل غير مؤكد</b>\n\n{head}\n\nافحص رصيد اللاعب على المنصة، ثم اختر من صفحة البوت: «وصل» أو «لم يصل».\n"
            "لا تحوّل المبلغ مرة ثانية قبل الفحص.")


def owner_support(player: dict, text: str) -> str:
    return f"💬 <b>رسالة دعم جديدة</b>\n\n{_who(player)}\n\n{esc(text[:3000])}\n\nالرد من صفحة البوت في لوحة التحكم."


def owner_coupon(cashier: str, bots: str, offer: dict) -> str:
    fixed = offer["kind"] == "fixed"
    value = f"{usd(offer['value'])} لكل لاعب" if fixed else f"بونص {num(offer['value'])}% على الشحنة القادمة"
    cost = f"\n💰 أقصى تكلفة: <b>{usd(offer['value'] * offer['max_uses'])}</b>" if fixed else ""
    return (f"🎁 <b>الكاشير أضاف كوبوناً</b>\n\n👤 {esc(cashier)} · {esc(bots)}\n🏷 <code>{esc(offer['code'])}</code>: {value}\n"
            f"🔢 عدد الاستخدامات: {num(offer['max_uses'])}{cost}\n\nيمكنك إيقافه من صفحة العروض والكوبونات.")


def owner_test(bot_name: str) -> str:
    return f"✅ ستصلك هنا تنبيهات بوت <b>{esc(bot_name)}</b>: الشحن والسحب والدعم."
