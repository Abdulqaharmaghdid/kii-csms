"""Best-effort localization of API error messages for authenticated users."""
import jwt

from ..config import SECRET_KEY
from ..database import SessionLocal
from ..models import User

_ERRORS = {
    "ckb": {
        "Not authenticated": "ناسنامە پشتڕاست نەکراوەتەوە",
        "Session expired, please sign in again": "کاتی دانیشتن تەواو بووە، تکایە جارێکی تر بچۆرەوە",
        "Account is not active or the session expired": "هەژمارەکە چالاک نییە یان کاتی دانیشتن تەواو بووە",
        "Password change required before continuing": "پێش بەردەوامبوون دەبێت وشەی نهێنی بگۆڕیت",
        "Administrator access required": "مافی بەڕێوەبەر پێویستە",
        "You do not have permission for this area": "مافی ئەم بەشەت نییە",
        "Incorrect email or password": "ئیمەیڵ یان وشەی نهێنی هەڵەیە",
        "Your account is waiting for administrator activation": "هەژمارەکەت چاوەڕوانی چالاککردنی بەڕێوەبەرە",
        "Incorrect two-factor authentication code": "کۆدی پەسەندکردنی دوو هەنگاوی هەڵەیە",
        "Two-factor authentication code required": "کۆدی پەسەندکردنی دوو هەنگاوی پێویستە",
        "Current password is incorrect": "وشەی نهێنی ئێستا هەڵەیە",
        "Item not found": "کاڵاکە نەدۆزرایەوە",
        "Project not found": "پرۆژەکە نەدۆزرایەوە",
        "Request not found": "داواکارییەکە نەدۆزرایەوە",
        "Too many attempts. Please wait a few minutes and try again.": "هەوڵەکان زۆرن. تکایە چەند خولەکێک چاوەڕوان بە و دووبارە هەوڵبدەرەوە.",
    },
    "ar": {
        "Not authenticated": "المصادقة مطلوبة",
        "Session expired, please sign in again": "انتهت الجلسة، يرجى تسجيل الدخول مرة أخرى",
        "Account is not active or the session expired": "الحساب غير نشط أو انتهت الجلسة",
        "Password change required before continuing": "يجب تغيير كلمة المرور قبل المتابعة",
        "Administrator access required": "صلاحية المسؤول مطلوبة",
        "You do not have permission for this area": "ليس لديك إذن لهذه المنطقة",
        "Incorrect email or password": "البريد الإلكتروني أو كلمة المرور غير صحيحة",
        "Your account is waiting for administrator activation": "حسابك بانتظار تفعيل المسؤول",
        "Incorrect two-factor authentication code": "رمز المصادقة الثنائية غير صحيح",
        "Two-factor authentication code required": "رمز المصادقة الثنائية مطلوب",
        "Current password is incorrect": "كلمة المرور الحالية غير صحيحة",
        "Item not found": "المادة غير موجودة",
        "Project not found": "المشروع غير موجود",
        "Request not found": "الطلب غير موجود",
        "Too many attempts. Please wait a few minutes and try again.": "محاولات كثيرة جداً. يرجى الانتظار بضع دقائق والمحاولة مرة أخرى.",
    },
}


def user_language_from_authorization(header: str | None) -> str:
    if not header or not header.lower().startswith("bearer "):
        return "en"
    try:
        payload = jwt.decode(header.split(None, 1)[1], SECRET_KEY, algorithms=["HS256"])
        with SessionLocal() as db:
            user = db.get(User, int(payload.get("sub", 0)))
            return user.language if user and user.language in _ERRORS else "en"
    except Exception:
        return "en"


def translate_error(message, authorization: str | None):
    if not isinstance(message, str):
        return message
    lang = user_language_from_authorization(authorization)
    return _ERRORS.get(lang, {}).get(message, message)
