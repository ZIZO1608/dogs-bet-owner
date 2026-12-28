"""Everything the bot says, in one place. Messages are Telegram HTML, so every value from outside goes through esc()."""

from html import escape

from app import pay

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

BAD_AMOUNT = "⚠️ أرسل المبلغ بـ NPS كرقم فقط، مثل <code>500</code>"
BAD_TX = "⚠️ رقم العملية غير صحيح. انسخه من تطبيق الدفع وأرسله وحده بدون أي كلام."
TX_USED = "⚠️ رقم العملية هذا مستخدم من قبل. تأكد منه وأرسله مرة أخرى، أو اضغط إلغاء."
CHECKING = "⏳ جارٍ التحقق من العملية…"

ASK_METHOD = "💳 كيف تريد الدفع؟ اختر من الأزرار 👇"
ASK_RECEIVE_METHOD = "🏦 كيف تريد استلام المبلغ؟ اختر من الأزرار 👇"
PICK_METHOD = "⚠️ اختر واحدة من الطرق الموجودة في الأزرار 👇"
NO_METHODS = "💳 الشحن غير متاح الآن. تواصل مع «الدعم»."
METHOD_UNAVAILABLE = "😕 هذه الطريقة غير متاحة الآن. لم يُسجل شيء. جرّب طريقة أخرى أو تواصل مع «الدعم»."

ASK_ACCOUNT = "🎮 إلى أي حساب تريد الشحن؟ اختر من الأزرار 👇"
PICK_ACCOUNT = "⚠️ اختر واحداً من حساباتك من الأزرار 👇"
ACCOUNT_FIRST = "🎮 الشحن يصل مباشرة إلى حسابك على الموقع. اضغط «إنشاء حساب» أولاً، ثم اشحن."

READING_BALANCE = "⏳ جارٍ قراءة رصيدك على الموقع…"
TAKING_FROM_SITE = "⏳ جارٍ سحب المبلغ من حسابك على الموقع…"
SITE_UNAVAILABLE = "😕 تعذر الوصول إلى حسابك على الموقع الآن. لم يُسحب أي مبلغ. حاول لاحقاً أو تواصل مع الدعم."
SITE_WITHDRAW_UNCLEAR = (
    "⏳ <b>طلب السحب قيد التأكد</b>\n\nلم يصلنا رد واضح من الموقع. ستتأكد الإدارة وسيصلك إشعار.\nلا ترسل الطلب مرة ثانية."
)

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
    "deposit_method": "اختر طريقة الدفع من الأزرار 👇",
    "deposit_amount": "أرسل المبلغ كرقم، مثل <code>500</code>",
    "deposit_tx": "لا أستطيع قراءة الإيصال من صورة. انسخ رقم العملية وأرسله كتابةً.",
    "withdraw_source": "اختر من أين تريد السحب من الأزرار 👇",
    "withdraw_amount": "أرسل المبلغ كرقم، مثل <code>500</code>",
    "withdraw_method": "اختر طريقة الاستلام من الأزرار 👇",
    "withdraw_dest": "أرسل رقم الحساب أو العنوان كتابةً.",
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


def nps(value) -> str:
    return f"\u2066{num(value)} NPS\u2069"


def paid_in(paying: dict) -> str:
    """The amount in the method's own currency: 10 USDT. Empty for NPS, which is already written."""
    if not paying.get("pay_amount") or paying.get("pay_currency") == "NPS":
        return ""
    return f"\u2066{num(paying['pay_amount'])} {esc(paying['pay_currency'])}\u2069"


def ltr(value) -> str:
    """Keeps dates in the right order inside Arabic text."""
    return f"\u2066{esc(value)}\u2069"


def limits(lo: float, hi: float) -> str:
    return f"من {nps(lo)} إلى {nps(hi)}" if hi < 10**9 else f"{nps(lo)} على الأقل"


def media(kind: str, step: str | None) -> str:
    return f"{MEDIA.get(kind, '📩 وصلتني رسالتك')}، لكنني أفهم الرسائل المكتوبة فقط.\n\n" + (
        NEEDED.get(step or "") or "اختر من القائمة 👇"
    )


def _rate(info: dict) -> str:
    rate = pay.nps_per_dollar(info)
    return f"💱 سعر الدولار: <b>{nps(rate)}</b>" if rate else ""


NOT_JOINED = "لم تشترك بعد. اشترك أولاً، ثم اضغط «اشتركت»."


def join_first(info: dict, missing: list[str]) -> str:
    where = "القناة الرسمية" if len(missing) == 1 else "القناتين الرسميتين"
    return (f"📢 لاستخدام <b>{esc(info.get('name'))}</b> اشترك أولاً في {where}:\n\n" + "\n".join(esc(c) for c in missing)
            + "\n\nبعد الاشتراك اضغط «✅ اشتركت».\nتحتاج مساعدة؟ اكتب <b>الدعم</b>.")


def owner_channel(info: dict, channel: str) -> str:
    return (f"⚠️ <b>شرط الاشتراك لا يعمل في {esc(info.get('name'))}</b>\n\nلا أستطيع فحص المشتركين في {esc(channel)}. "
            "تأكد أن البوت ما زال مشرفاً فيها. حتى ذلك الوقت يدخل اللاعبون بدون هذا الشرط.")


def welcome(info: dict) -> str:
    parts = [f"🐶 أهلاً بك في <b>{esc(info.get('name'))}</b>!", _rate(info), "اختر ما تريد من القائمة 👇"]
    return "\n\n".join(part for part in parts if part)


def balance(info: dict, player: dict) -> str:
    lines = [f"💰 رصيدك في البوت: <b>{nps(player.get('balance'))}</b>"]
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


def ask_deposit(lo: float, hi: float, account: str | None = None, method: str = "shamcash") -> str:
    target = f"🎮 إلى حساب: <code>{esc(account)}</code>\n" if account else ""
    return f"💳 <b>شحن {pay.label(method)}</b>\n\n{target}أرسل مبلغ الشحن بـ NPS.\nالحدود: {limits(lo, hi)}"


def out_of_limits(lo: float, hi: float) -> str:
    return f"⚠️ المبلغ خارج الحدود. المسموح {limits(lo, hi)}."


def pay_to(amount: float, paying: dict, targets: list[str]) -> str:
    """paying: pay.in_method()."""
    method, net = paying["method"], paying.get("network", "")
    lines = [f"💳 <b>شحن {pay.label(method, net)}</b>", "", f"💵 المبلغ: <b>{nps(amount)}</b>"]
    if paid_in(paying):
        lines.append(f"👉 ادفع: <b>{paid_in(paying)}</b>")
    else:  # some apps still show old pounds
        lines.append(f"(تساوي {num(amount * pay.OLD_PER_NPS)} ليرة قديمة)")
    where = "ادفع إلى واحد من هذه (اضغط للنسخ):" if len(targets) > 1 else "ادفع إلى (اضغط للنسخ):"
    lines += ["", f"1️⃣ {where}", *(f"<code>{esc(t)}</code>" for t in targets)]
    if net:
        lines.append(f"⚠️ أرسل على شبكة <b>{esc(net)}</b> فقط، وإلا يضيع المبلغ.")
    return "\n".join([*lines, "", "2️⃣ بعد الدفع أرسل <b>رقم العملية</b> هنا."])


def _on_site(transfer: dict) -> str:
    """The same money as the player sees it on the platform, when the number is different."""
    if not transfer.get("site_amount") or (transfer.get("site_currency"), transfer["site_amount"]) == ("NPS", transfer["amount"]):
        return ""
    return f" (\u2066{num(transfer['site_amount'])} {esc(transfer['site_currency'])}\u2069)"


def deposit_saved(row: dict) -> str:
    head = f"رقم الطلب: <code>{row['id']}</code>\n"
    if row["status"] == "verified":
        return f"✅ <b>تم التحقق من العملية</b>\n\n{head}المبلغ: {nps(row['amount'])}\n\n⏳ بانتظار موافقة الإدارة، وسيصلك إشعار."
    if row["status"] == "mismatch":
        return (f"⚠️ <b>المبلغ المحوّل أقل من المطلوب</b>\n\n{head}طلبت: {nps(row['amount'])}\n"
                f"وصل تقريباً: {nps(row['credit'])}\n\n⏳ ستراجع الإدارة الطلب، وسيصلك إشعار.")
    return f"📝 <b>تم حفظ طلب الشحن</b>\n\n{head}المبلغ: {nps(row['amount'])}\n\n⏳ ستراجعه الإدارة، وسيصلك إشعار."


def deposit_approved(credit: float, bonus: float, new_balance: float | None, transfer: dict | None = None) -> str:
    lines = ["✅ <b>تم قبول الشحن</b>", "", f"💵 المبلغ: <b>{nps(credit)}</b>"]
    if bonus:
        lines.append(f"🎁 بونص: <b>{nps(bonus)}</b>")
    if transfer and transfer["status"] == "sent":
        lines.append(f"🎮 وصل إلى حسابك: <code>{esc(transfer['account'])}</code>{_on_site(transfer)}")
    elif transfer and transfer["status"] == "unclear":
        lines.append("⏳ التحويل إلى حسابك على الموقع قيد التأكد، وسيصلك إشعار.")
    elif new_balance is not None:
        lines.append(f"💰 رصيدك في البوت: <b>{nps(new_balance)}</b>")
    return "\n".join(lines)


def transfer_arrived(transfer: dict) -> str:
    return f"🎮 <b>وصل الشحن إلى حسابك</b>\n\n💵 {nps(transfer['amount'])}{_on_site(transfer)}\n👤 <code>{esc(transfer['account'])}</code>"


def transfer_refunded(transfer: dict, new_balance: float | None) -> str:
    text = f"ℹ️ لم يصل التحويل إلى حسابك على الموقع، وأُعيد {nps(transfer['amount'])} إلى رصيدك في البوت."
    return text + (f"\n💰 رصيدك الآن: <b>{nps(new_balance)}</b>" if new_balance is not None else "")


def deposit_rejected(row: dict) -> str:
    return (f"❌ <b>تم رفض طلب الشحن</b>\n\nالمبلغ: {nps(row.get('amount'))}\n"
            f"رقم العملية: <code>{esc(row.get('tx_id'))}</code>\n\nإذا كان هناك خطأ، تواصل مع «الدعم».")


# ── withdrawals ───────────────────────────────────────────────────────────────


def _fee(info: dict) -> str:
    return f"{num(info.get('withdraw_fee'))}%"


def _balance_of(account: str | None) -> str:
    return f"رصيد <code>{esc(account)}</code> على الموقع" if account else "رصيدك"


def ask_source(bot_balance: float) -> str:
    return f"💸 <b>سحب</b>\n\nمن أين تريد السحب؟ اختر من الأزرار 👇\n\n💰 رصيد البوت: {nps(bot_balance)}"


def site_withdraw_failed(not_enough: bool) -> str:
    if not_enough:
        return "⚠️ رصيدك على الموقع لم يعد يكفي. لم يُسحب أي مبلغ."
    return "😕 <b>لم يتم السحب</b>\n\nالموقع لم يقبل سحب هذا المبلغ، ولم يُسحب شيء من حسابك. تواصل مع «الدعم»."


def site_withdraw_kept(transfer: dict, new_balance: float, error: str) -> str:
    return (f"ℹ️ خرج {nps(transfer['amount'])} من حسابك على الموقع وأصبح في رصيد البوت، لكن لم يُسجل طلب السحب.\n{error}\n\n"
            f"💰 رصيد البوت الآن: <b>{nps(new_balance)}</b>")


def withdraw_intro(info: dict, current: float, lo: float, hi: float, enough: bool, account: str | None = None) -> str:
    end = "أرسل مبلغ السحب بـ NPS." if enough else "⚠️ رصيدك لا يكفي للسحب الآن."
    return (f"💸 <b>سحب</b>\n\n💰 {_balance_of(account)}: <b>{nps(current)}</b>\n📏 الحدود: {limits(lo, hi)}\n"
            f"🧾 الرسوم: {_fee(info)}\n\n{end}")


DESTINATIONS = {
    "shamcash": "رقم حساب ShamCash الذي تريد استلام المبلغ عليه", "syriatel": "رقم Syriatel Cash الذي تريد استلام المبلغ عليه",
    "whish": "رقم هاتف حساب Whish Money الذي تريد استلام المبلغ عليه", "usdt": "عنوان محفظة USDT التي تريد استلام المبلغ عليها",
}


def ask_destination(method: str, net: str = "") -> str:
    warning = f"\n⚠️ العنوان يجب أن يكون على شبكة <b>{esc(net)}</b>." if net else ""
    return f"🏦 أرسل {DESTINATIONS[method]}.{warning}"


def bad_destination(method: str, net: str | None) -> str:
    if method == "usdt":
        return f"⚠️ هذا ليس عنواناً صحيحاً على شبكة <b>{esc(net)}</b>. انسخه من محفظتك وأرسله مرة أخرى."
    return "⚠️ رقم الحساب غير صحيح. أرسله مرة أخرى."


def _receives(net_amount: float, paying: dict) -> str:
    """45 NPS (0.34 USDT) · Whish Money"""
    other = paid_in(paying)
    return f"<b>{nps(net_amount)}</b>" + (f" = <b>{other}</b>" if other else "") + f"\n💳 {pay.label(paying.get('method'), paying.get('network', ''))}"


def low_balance(current: float) -> str:
    return f"⚠️ رصيدك غير كافٍ. رصيدك: {nps(current)}"


def confirm_withdraw(info: dict, current: float, amount: float, fee: float, net: float, dest: str, lo: float, hi: float,
                     account: str | None = None, paying: dict | None = None) -> str:
    return (f"🔎 <b>راجع طلب السحب</b>\n\n💰 {_balance_of(account)}: {nps(current)}\n📏 الحدود: {limits(lo, hi)}\n\n"
            f"💵 المبلغ: {nps(amount)}\n🧾 الرسوم ({_fee(info)}): {nps(fee)}\n📬 يصلك: {_receives(net, paying or {})}\n"
            f"🏦 إلى: <code>{esc(dest)}</code>\n\nتأكد من رقم الحساب ثم اضغط «تأكيد».")


def withdraw_changed() -> str:
    return "ℹ️ تغيّرت الرسوم أثناء طلبك. راجع المبالغ الجديدة:"


def withdraw_saved(row: dict, new_balance: float) -> str:
    return (f"✅ <b>تم تسجيل طلب السحب</b>\n\nرقم الطلب: <code>{row['id']}</code>\n📬 يصلك: {_receives(row['net'], row)}\n"
            f"💰 رصيدك في البوت: {nps(new_balance)}\n\n⏳ سيصلك إشعار عند الدفع.")


def withdraw_paid(row: dict) -> str:
    return (f"✅ <b>تم دفع السحب</b>\n\n📬 المبلغ: {_receives(row.get('net'), row)}\n"
            f"🏦 إلى: <code>{esc(row.get('destination'))}</code>")


def withdraw_rejected(row: dict, new_balance: float | None) -> str:
    text = f"❌ <b>تم رفض السحب</b>\n\nأُعيد {nps(row.get('amount'))} إلى رصيدك في البوت."
    return text + (f"\n💰 رصيدك الآن: <b>{nps(new_balance)}</b>" if new_balance is not None else "")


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
            blocks.append(f"⬇️ شحن <b>{nps(row.get('amount') if amount is None else amount)}</b> · {status}\n{ltr(row.get('time'))}")
        elif kind == "site_withdraw":
            blocks.append(f"⬆️ سحب من الموقع <b>{nps(row['amount'])}</b> · ⏳ قيد التأكد\n{ltr(row.get('time'))}")
        else:
            status = WITHDRAW_STATUS.get(row.get("status"), "⏳ قيد التنفيذ")
            blocks.append(f"⬆️ سحب <b>{nps(row.get('amount'))}</b> (يصلك {nps(row.get('net'))}) · {status}\n{ltr(row.get('time'))}")
    return f"📜 <b>آخر {len(rows)} عمليات</b>\n\n" + "\n\n".join(blocks)


def support_reply(text: str) -> str:
    return f"💬 <b>رد الدعم</b>\n\n{esc(text)}"


def balance_adjusted(amount: float, new_balance: float) -> str:
    sign = "➕" if amount > 0 else "➖"
    return f"ℹ️ <b>تم تعديل رصيدك</b>\n\n{sign} {nps(abs(amount))}\n💰 رصيدك الآن: <b>{nps(new_balance)}</b>"


# ── messages to the owner ─────────────────────────────────────────────────────


def _who(player: dict) -> str:
    user_id, username = player["telegram_id"], str(player.get("username") or "")
    handle = f" @{esc(username)}" if username and username != str(user_id) else ""
    return f"👤 {esc(player.get('name') or user_id)}{handle} · <code>{user_id}</code>"


def owner_deposit(player: dict, row: dict) -> str:
    paid = f"💳 {pay.label(row.get('method'), row.get('network', ''))}" + (f" · يجب أن يصلك {paid_in(row)}" if paid_in(row) else "")
    check = {"verified": "✅ تم التحقق من ShamCash", "mismatch": f"⚠️ {esc(row.get('reason'))}"}.get(
        row["status"], f"⚠️ لم يتم التحقق، افحصها بنفسك: {esc(str(row.get('reason'))[:200])}")
    return (f"🔔 <b>طلب شحن جديد</b>\n\n{_who(player)}\n💵 المبلغ: {nps(row['amount'])}\n➕ سيُضاف: <b>{nps(row['credit'])}</b>\n{paid}\n"
            f"🧾 رقم العملية: <code>{esc(row['tx_id'])}</code>\n{check}\n\nوافق أو ارفض من لوحة التحكم.")


def owner_withdraw(player: dict, row: dict, account: str | None = None) -> str:
    source = f"🎮 خرج المبلغ من حسابه على المنصة: <code>{esc(account)}</code>\n" if account else ""
    return (f"🔔 <b>طلب سحب جديد</b>\n\n{_who(player)}\n📬 ادفع له: {_receives(row['net'], row)}\n"
            f"💵 المبلغ {nps(row['amount'])} · الرسوم {nps(row['fee'])}\n🏦 إلى: <code>{esc(row['destination'])}</code>\n{source}\n"
            "بعد الدفع اضغط «تم الدفع» في لوحة التحكم.")


def owner_transfer(transfer: dict) -> str:
    head = (f"👤 {esc(transfer['player'])} · <code>{transfer['telegram_id']}</code>\n🎮 الحساب: <code>{esc(transfer['account'])}</code>\n"
            f"💵 {nps(transfer['amount'])}{_on_site(transfer)}\n📝 {esc(str(transfer.get('reason'))[:400])}")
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
    value = f"{nps(offer['value'])} لكل لاعب" if fixed else f"بونص {num(offer['value'])}% على الشحنة القادمة"
    cost = f"\n💰 أقصى تكلفة: <b>{nps(offer['value'] * offer['max_uses'])}</b>" if fixed else ""
    return (f"🎁 <b>الكاشير أضاف كوبوناً</b>\n\n👤 {esc(cashier)} · {esc(bots)}\n🏷 <code>{esc(offer['code'])}</code>: {value}\n"
            f"🔢 عدد الاستخدامات: {num(offer['max_uses'])}{cost}\n\nيمكنك إيقافه من صفحة العروض والكوبونات.")


def owner_test(bot_name: str) -> str:
    return f"✅ ستصلك هنا تنبيهات بوت <b>{esc(bot_name)}</b>: الشحن والسحب والدعم."
