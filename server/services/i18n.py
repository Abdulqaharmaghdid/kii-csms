"""Backend notification localisation.

Notifications are operational messages with dynamic names/codes, so this module
translates their fixed envelope and common fixed sentences while preserving the
user-supplied parts unchanged.
"""
import re

_EXACT = {
    "en": {},
    "ckb": {
        "New registration awaiting approval": "تۆمارکردنێکی نوێ چاوەڕوانی پەسەندکردنە",
        "Password reset request": "داواکاری نوێکردنەوەی وشەی نهێنی",
        "Welcome to KII Central Store": "بەخێربێیت بۆ کۆگای ناوەندی KII",
        "Account activated": "هەژمارەکە چالاک کرا",
        "Password was reset": "وشەی نهێنی نوێ کرایەوە",
        "New item added to inventory": "کاڵای نوێ زیادکرا بۆ کۆگا",
        "New item available": "کاڵای نوێ بەردەستە",
        "Inventory item edited": "کاڵای کۆگا دەستکاری کرا",
        "Inventory item deleted": "کاڵای کۆگا سڕایەوە",
        "Low stock alert": "ئاگاداری کەمبوونی کۆگا",
        "Your account is ready. You can now request items from the store.": "هەژمارەکەت ئامادەیە. ئێستا دەتوانیت کاڵا لە کۆگا داوا بکەیت.",
        "Your account has been activated. Welcome aboard!": "هەژمارەکەت چالاک کرا. بەخێربێیت!",
        "Please collect your items from the store.": "تکایە کاڵاکانت لە کۆگا وەرگرە.",
    },
    "ar": {
        "New registration awaiting approval": "تسجيل جديد بانتظار الموافقة",
        "Password reset request": "طلب إعادة تعيين كلمة المرور",
        "Welcome to KII Central Store": "مرحباً بك في المخزن المركزي KII",
        "Account activated": "تم تفعيل الحساب",
        "Password was reset": "تمت إعادة تعيين كلمة المرور",
        "New item added to inventory": "تمت إضافة مادة جديدة إلى المخزون",
        "New item available": "مادة جديدة متوفرة",
        "Inventory item edited": "تم تعديل مادة في المخزون",
        "Inventory item deleted": "تم حذف مادة من المخزون",
        "Low stock alert": "تنبيه انخفاض المخزون",
        "Your account is ready. You can now request items from the store.": "حسابك جاهز. يمكنك الآن طلب المواد من المخزن.",
        "Your account has been activated. Welcome aboard!": "تم تفعيل حسابك. مرحباً بك!",
        "Please collect your items from the store.": "يرجى استلام المواد من المخزن.",
    },
}

_WORDS = {
    "ckb": {"request": "داواکاری", "return": "گەڕاندنەوە", "Request": "داواکاری", "Return": "گەڕاندنەوە",
             "sent": "نێردرا", "approved": "پەسەندکرا", "rejected": "ڕەتکرایەوە", "accepted": "قبوڵ کرا",
             "awaiting your approval": "چاوەڕوانی پەسەندکردنی تۆیە", "New": "نوێ"},
    "ar": {"request": "طلب", "return": "إرجاع", "Request": "طلب", "Return": "إرجاع",
            "sent": "أُرسل", "approved": "تمت الموافقة عليه", "rejected": "مرفوض", "accepted": "مقبول",
            "awaiting your approval": "بانتظار موافقتك", "New": "جديد"},
}

_PHRASES = {
    "ckb": [
        ("submitted a request via", "داواکارییەکی نارد لە ڕێگەی"),
        ("submitted a return via", "گەڕاندنەوەیەکی نارد لە ڕێگەی"),
        ("unit(s) was sent", "دانە نێردرا"),
        ("Approved by", "پەسەندکرا لەلایەن"),
        ("Rejected by", "ڕەتکرایەوە لەلایەن"),
        ("Thank you — the returned items were added back to stock.", "سوپاس — کاڵا گەڕێنراوەکان زیادکرانەوە بۆ کۆگا."),
        ("Note:", "تێبینی:"), ("Reason:", "هۆکار:"), ("Preferred approver:", "پەسەندکەری پەسەندکراو:"),
    ],
    "ar": [
        ("submitted a request via", "قدّم طلباً عبر"),
        ("submitted a return via", "قدّم إرجاعاً عبر"),
        ("unit(s) was sent", "وحدة أُرسلت"),
        ("Approved by", "اعتُمد بواسطة"),
        ("Rejected by", "رُفض بواسطة"),
        ("Thank you — the returned items were added back to stock.", "شكراً — تمت إعادة المواد المرتجعة إلى المخزون."),
        ("Note:", "ملاحظة:"), ("Reason:", "السبب:"), ("Preferred approver:", "المعتمد المفضل:"),
    ],
}


def _localize_dynamic(text: str, lang: str) -> str:
    if not text or lang == "en":
        return text
    words = _WORDS[lang]
    def repl(match):
        kind, code, tail = match.group(1), match.group(2), match.group(3) or ""
        return f"{words.get(kind, kind)} {code} {words.get(tail, tail)}".strip()
    text = re.sub(r"\b(request|return|Request|Return) ((?:REQ|RET)-\d+)(?: (sent|approved|rejected|accepted|awaiting your approval))?",
                  repl, text)
    for source, target in _PHRASES[lang]:
        text = text.replace(source, target)
    return text


def localized_notification(language: str, title: str, body: str) -> tuple[str, str]:
    lang = language if language in _EXACT else "en"
    if lang == "en":
        return title, body
    return _localize_dynamic(_EXACT[lang].get(title, title), lang), _localize_dynamic(_EXACT[lang].get(body, body), lang)
