from contextvars import ContextVar
from urllib.parse import urlencode

from fastapi import Request

SUPPORTED = ("he", "en")
DEFAULT_LANG = "he"
_current: ContextVar[str] = ContextVar("lang", default=DEFAULT_LANG)

MESSAGES = {
    "en": {
        "enter_name": "Enter a name.",
        "enter_address": "Enter an address.",
        "enter_full_address": "Enter the street and the house number.",
        "alt_phone": "Enter a valid Israeli additional phone number, or leave it blank.",
        "choose_fulfillment": "Choose delivery or pickup.",
        "choose_city": "Choose a town we deliver to.",
        "choose_pickup": "Choose a pickup point.",
        "fulfillment_delivery": "Delivery",
        "fulfillment_pickup": "Pickup",
        "name_long": "Name is too long.",
        "address_long": "Address is too long.",
        "phone": "Enter an Israeli phone number, for example 050-123-4567.",
        "email": "Enter a valid email address.",
        "notes_long": "Notes are too long.",
        "choose_loaf": "Choose at least one item.",
        "choose_payment": "Choose how you will pay.",
        "enter_payment_other": "Enter how you will pay.",
        "payment_other_long": "That payment note is too long.",
        "whole_number": "Enter a whole number of units.",
        "choose_from_bake": "Choose a product from this week's bake.",
        "one_left": "There are not enough units in this bake; that quantity was not added.",
        "n_left": "There are not enough units in this bake; that quantity was not added.",
        "unavailable": "A chosen item is no longer available.",
        "order_number": "Could not reserve an order number. Please try again.",
        "fully_booked": "This delivery is full.",
        "choose_morning": "That delivery week is not open.",
        "cross_site": "This order cannot be submitted from another site.",
        "payment_start": "Payment could not be started. Please try again.",
        "order_not_found": "Order not found.",
        "reorder_unavailable": "Those items are no longer available.",
        "pay_bit": "Bit",
        "pay_paybox": "PayBox",
        "pay_bank_transfer": "Bank transfer",
        "pay_cash": "Cash",
        "pay_other": "Other",
        "login_required": "Sign in to order.",
        "username_invalid": "Usernames use 3–40 letters (any language), numbers, or underscores.",
        "password_invalid": "Passwords need at least 6 characters.",
        "password_wrong": "The current password is wrong.",
        "password_mismatch": "The new passwords do not match.",
        "username_taken": "That username is already taken.",
        "phone_taken": "That phone number already belongs to another customer.",
        "email_taken": "That email already belongs to another customer.",
        "login_failed": "Wrong username or password.",
        "welcome_back": "Wonderful to see you again, {name}",
        "guest_failed": "Could not start a guest session. Please try again.",
        "guest_no_profile": "Guest visits do not keep saved details.",
        "admin_only": "Admin access required.",
        "admin_saved": "Saved.",
        "admin_password_saved": "Password updated.",
        "admin_bad_status": "Choose a valid order status.",
        "admin_product_missing": "Product not found.",
        "admin_product_name": "Enter a product name in English or Hebrew.",
        "admin_bad_price": "Enter a valid price.",
        "admin_bad_hours": "Enter valid fermentation hours.",
        "admin_bad_limit": "Enter a whole number for the shared delivery quantity, or leave the field blank.",
        "admin_bad_product_order": "The product order could not be saved. Refresh the page and try again.",
        "admin_bad_capacity": "Enter a whole number of units for the weekly capacity.",
        "admin_bad_aging": "Enter a whole number of weeks (0–260) for the report aging threshold.",
        "product_sold_out": "That item is sold out for this delivery; nothing was added to your cart.",
        "product_one_left": "That quantity of this item is not available for this delivery; nothing was added to your cart.",
        "product_n_left": "That quantity of this item is not available for this delivery; nothing was added to your cart.",
        "report_pick_delivery": "Choose at least one delivery date.",
        "admin_user_missing": "User not found.",
        "admin_guest_password": "Guest accounts do not use a password.",
        "admin_guest_admin": "Guest accounts cannot be admins.",
        "admin_cannot_demote_self": "You cannot remove your own admin access.",
        "admin_cannot_delete_self": "You cannot delete your own account.",
        "admin_last_admin": "Keep at least one admin account.",
        "admin_bad_line": "That order line could not be updated.",
        "admin_user_deleted": "User removed.",
        "admin_role_saved": "Admin access updated.",
        "admin_doc_backup_off": "Google Docs backup is not configured on this server.",
        "admin_doc_sync_failed": "Could not update the Google Doc. Check server logs.",
        "admin_pictures_off": "Google Drive is not configured for product photos on this server.",
        "admin_pictures_upload_failed": "Could not upload the image to Google Drive.",
        "admin_pictures_list_failed": "Could not load images from Google Drive.",
    },
    "he": {
        "enter_name": "הזינו שם.",
        "enter_address": "הזינו כתובת.",
        "enter_full_address": "הזינו רחוב ומספר בית.",
        "alt_phone": "הזינו מספר טלפון ישראלי נוסף תקין, או השאירו את השדה ריק.",
        "choose_fulfillment": "בחרו משלוח או איסוף עצמי.",
        "choose_city": "בחרו ישוב שאליו אנחנו מגיעים.",
        "choose_pickup": "בחרו נקודת איסוף.",
        "fulfillment_delivery": "משלוח",
        "fulfillment_pickup": "איסוף עצמי",
        "name_long": "השם ארוך מדי.",
        "address_long": "הכתובת ארוכה מדי.",
        "phone": "הזינו מספר טלפון ישראלי, למשל 050-123-4567.",
        "email": "הזינו כתובת דוא״ל תקינה.",
        "notes_long": "ההערות ארוכות מדי.",
        "choose_loaf": "בחרו לפחות יחידה אחת.",
        "choose_payment": "בחרו איך תשלמו.",
        "enter_payment_other": "הזינו איך תשלמו.",
        "payment_other_long": "הערת התשלום ארוכה מדי.",
        "whole_number": "הזינו מספר שלם של יחידות.",
        "choose_from_bake": "בחרו מוצר מהאפייה.",
        "one_left": "אין מספיק יחידות באפייה הזו; הכמות לא נוספה לסל.",
        "n_left": "אין מספיק יחידות באפייה הזו; הכמות לא נוספה לסל.",
        "unavailable": "אחד הפריטים שנבחרו כבר לא זמין.",
        "order_number": "לא הצלחנו לשמור מספר הזמנה. נסו שוב.",
        "fully_booked": "המשלוח הזה מלא.",
        "choose_morning": "שבוע המשלוח הזה אינו פתוח.",
        "cross_site": "אי אפשר לשלוח את ההזמנה מאתר אחר.",
        "payment_start": "לא הצלחנו לפתוח את התשלום. נסו שוב.",
        "order_not_found": "ההזמנה לא נמצאה.",
        "reorder_unavailable": "הפריטים מההזמנה הזו כבר לא זמינים.",
        "pay_bit": "Bit",
        "pay_paybox": "PayBox",
        "pay_bank_transfer": "העברה בנקאית",
        "pay_cash": "מזומן",
        "pay_other": "אחר",
        "login_required": "התחברו כדי להזמין.",
        "username_invalid": "שם משתמש: 3–40 אותיות (כולל עברית), ספרות או קו תחתון.",
        "password_invalid": "סיסמה צריכה לפחות 6 תווים.",
        "password_wrong": "הסיסמה הנוכחית שגויה.",
        "password_mismatch": "הסיסמאות החדשות לא תואמות.",
        "username_taken": "שם המשתמש כבר תפוס.",
        "phone_taken": "מספר הטלפון כבר שייך ללקוח אחר.",
        "email_taken": "כתובת הדוא״ל כבר שייכת ללקוח אחר.",
        "login_failed": "שם משתמש או סיסמה שגויים.",
        "welcome_back": "נפלא לראותך שוב {name}",
        "guest_failed": "לא הצלחנו לפתוח אורח. נסו שוב.",
        "guest_no_profile": "לביקור כאורח אין פרטים שמורים.",
        "admin_only": "נדרשת הרשאת מנהל.",
        "admin_saved": "נשמר.",
        "admin_password_saved": "הסיסמה עודכנה.",
        "admin_bad_status": "בחרו סטטוס הזמנה תקין.",
        "admin_product_missing": "המוצר לא נמצא.",
        "admin_product_name": "הזינו שם מוצר בעברית או באנגלית.",
        "admin_bad_price": "הזינו מחיר תקין.",
        "admin_bad_hours": "הזינו שעות תסיסה תקינות.",
        "admin_bad_limit": "הזינו מספר שלם לכמות המרבית לכל הלקוחות במשלוח, או השאירו את השדה ריק.",
        "admin_bad_product_order": "לא הצלחנו לשמור את סדר המוצרים. רעננו את העמוד ונסו שוב.",
        "admin_bad_capacity": "הזינו מספר שלם של יחידות למכסה השבועית.",
        "admin_bad_aging": "הזינו מספר שלם של שבועות (0–260) לסף הגיל בדוחות.",
        "product_sold_out": "הפריט הזה אזל למשלוח הזה; לא נוסף דבר לסל.",
        "product_one_left": "אי אפשר להוסיף את הכמות הזו מהפריט הזה למשלוח הזה; לא נוסף דבר לסל.",
        "product_n_left": "אי אפשר להוסיף את הכמות הזו מהפריט הזה למשלוח הזה; לא נוסף דבר לסל.",
        "report_pick_delivery": "בחרו לפחות תאריך משלוח אחד.",
        "admin_user_missing": "המשתמש לא נמצא.",
        "admin_guest_password": "לחשבונות אורח אין סיסמה.",
        "admin_guest_admin": "אי אפשר להפוך אורח למנהל.",
        "admin_cannot_demote_self": "אי אפשר להסיר מעצמכם הרשאת מנהל.",
        "admin_cannot_delete_self": "אי אפשר למחוק את החשבון שלכם.",
        "admin_last_admin": "חייבים להשאיר לפחות מנהל אחד.",
        "admin_bad_line": "לא הצלחנו לעדכן את שורת ההזמנה.",
        "admin_user_deleted": "המשתמש הוסר.",
        "admin_role_saved": "הרשאת המנהל עודכנה.",
        "admin_doc_backup_off": "גיבוי Google Docs לא מוגדר בשרת הזה.",
        "admin_doc_sync_failed": "לא הצלחנו לעדכן את מסמך Google. בדקו את לוג השרת.",
        "admin_pictures_off": "תמונות מוצר ב־Google Drive לא מוגדרות בשרת הזה.",
        "admin_pictures_upload_failed": "לא הצלחנו להעלות את התמונה ל־Google Drive.",
        "admin_pictures_list_failed": "לא הצלחנו לטעון תמונות מ־Google Drive.",
    },
}


def set_lang(lang: str) -> str:
    chosen = lang if lang in SUPPORTED else DEFAULT_LANG
    _current.set(chosen)
    return chosen


def get_lang() -> str:
    return _current.get()


def t(key: str, **values) -> str:
    catalog = MESSAGES[get_lang()]
    return catalog[key].format(**values)


def resolve_lang(request: Request) -> str:
    query = request.query_params.get("lang")
    if query in SUPPORTED:
        return set_lang(query)
    if request.url.path == "/":
        return set_lang(DEFAULT_LANG)
    cookie = request.cookies.get("bf_lang")
    if cookie in SUPPORTED:
        return set_lang(cookie)
    return set_lang(DEFAULT_LANG)


def language_switch(request: Request, target: str) -> str:
    path = request.url.path if request.method == "GET" else "/"
    params = dict(request.query_params) if request.method == "GET" else {}
    params.pop("lang", None)
    if target != DEFAULT_LANG:
        params["lang"] = target
    query = urlencode(params)
    return f"{path}?{query}" if query else path
