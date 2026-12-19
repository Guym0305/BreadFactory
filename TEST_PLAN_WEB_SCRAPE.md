# Bread Factory — web-scrape test plan

Target: [https://breadfactory-git-949301593986.europe-west1.run.app/login?lang=he](https://breadfactory-git-949301593986.europe-west1.run.app/login?lang=he)

Scan date: Saturday 19 December 2026 (Asia/Jerusalem).  
Live baseline at scan time: open delivery Friday 25 December 2026, order cutoff Wednesday 23 December 20:00, window 8:00–12:00, weekly capacity 30, remaining 30, 15 active shop products.

This plan is written so a scraper can execute it screen by screen and option by option. Most pages are server-rendered HTML. A few checks need a JavaScript-capable browser (Playwright or equivalent).

**Session rule:** every new scrape session starts with no cookies and must sign in before any shop, cart, account, or admin case. Credentials come from the operator for that run. Default, documented, or guessed credentials must not be used.

---

## 1. How to execute with scraping

### 1.1 Harness

Use a session that keeps cookies (`bf_session`, `bf_cart`, `bf_lang`, `bf_welcome`).

Start every new run with an empty cookie jar. Open `/login?lang=he` first. Do not reuse a previous `bf_session`. After logout, treat the next visit as a new session and sign in again.

Read customer and admin usernames and passwords from the operator at run time, for example environment variables `QA_CUSTOMER_USERNAME`, `QA_CUSTOMER_PASSWORD`, `QA_ADMIN_USERNAME`, and `QA_ADMIN_PASSWORD`. If those values are missing, stop. Do not fall back to `Admin` / `Admin`, `.env.example`, README defaults, or any other built-in password.

Required request rules observed on the live host:

1. Send `GET` for page reads. `HEAD` returns **405**.
2. Every `POST` must include `Content-Length`. A POST without it returns Google **411 Length Required**.
3. Send `Content-Type: application/x-www-form-urlencoded` for HTML forms.
4. Keep a cookie jar across add-to-cart, cart, login, and checkout.
5. Follow redirects (`303` after POST).
6. Parse HTML with CSS selectors. Do not rely on markdown conversion; it drops form fields.
7. Save a local HTML snapshot whenever a selector fails. Re-read that snapshot before changing selectors.

Suggested stack: `requests` + BeautifulSoup for HTML/forms, Playwright for JS-only behaviour.

On some Windows machines Python `requests` fails TLS verification against this host (`self-signed certificate in certificate chain`) while `curl` succeeds. If that happens, use the OS trust store, `curl`, or Playwright. Do not treat a local TLS failure as an application outage. Confirm `/health` first.

### 1.2 What HTML scraping can and cannot prove

| Can prove from HTML | Needs a browser / JS |
| --- | --- |
| Status, redirect, title, `lang`, `dir` | Quantity `+` / `−` steppers |
| Presence of every form field and option value | Delivery/pickup panel enable/disable |
| Server error banners after POST | Payment “Other” field show/hide |
| Cart line names, qty input values, hidden fields | Live cart total (`[data-count]`, `[data-total]` start at 0 / ₪0 in raw HTML) |
| Admin tables, filters, notices | Account chip menu on touch |
| Language switch URLs | Product drag-and-drop reorder |
| Auth redirects | Drive picture gallery (`fetch` after load) |
| | Print dialogs |

Raw cart HTML is not enough for totals. Read `input.qty-input` values and `data-price`, or run JS.

### 1.3 Roles and session start

Every new scrape session begins unsigned-in. The first required step is login. Shop, cart, checkout, orders, account, and admin cases run only after that login succeeds.

| Role | How to become this role | Lands on |
| --- | --- | --- |
| New session | Empty cookie jar | `/login?lang=he` |
| Customer | Sign in with operator-supplied customer credentials | Shop (`/`) |
| Admin | Sign in with operator-supplied admin credentials | `/admin` |

Do not create a guest session. Do not continue a case as an anonymous shopper. Admin sessions that open `/` or `/cart` are redirected to `/admin`.

A new session with no cookie must be sent to login for every app page except the login/register screen itself, static files, and `/health`:

- `/` → `/login?next=/&lang=he`
- `/cart` → `/login?next=/cart&lang=he`
- `/about` → `/login?next=/about&lang=he`
- `/orders` → `/login?next=/orders&lang=he`
- `/account` → `/login?next=/account&lang=he`
- `/admin` → `/login?next=/admin&lang=he`

If the live site still opens `/`, `/cart`, or `/about` without a login, record that as a failed session-gate case.

### 1.3.1 Session and credential cases

| ID | Action | Expected |
| --- | --- | --- |
| SES-01 | New cookie jar, GET `/login?lang=he` | Login form is shown; no account chip |
| SES-02 | New cookie jar, GET `/` | Redirect to login with `next=/` |
| SES-03 | New cookie jar, GET `/cart` | Redirect to login with `next=/cart` |
| SES-04 | New cookie jar, GET `/about` | Redirect to login with `next=/about` |
| SES-05 | New cookie jar, GET `/orders`, `/account`, `/admin` | Redirect to login with the matching `next` |
| SES-06 | New cookie jar, POST `/cart/add` or `/checkout` | Redirect to login; cart and order unchanged |
| SES-07 | Sign in with operator customer credentials | Session cookie set; later pages stay signed in |
| SES-08 | Sign in with operator admin credentials | Lands on `/admin` |
| SES-09 | POST `/logout`, then GET `/` | New session; login required again |
| SES-10 | Login with blank username or password | Stay on login; no session cookie |
| SES-11 | Login with default or documented credentials | Must fail. A successful default login is a security failure |
| SES-12 | Run starts without operator credentials | Stop the run; do not guess or reuse defaults |

### 1.4 Test data rules (live site)

This Cloud Run URL is a live bakery with real orders. Mutating cases must:

- Use unique usernames, phones, and emails prefixed `qa_scrape_`.
- Place at most one small paid-status order, then cancel it in admin.
- Never delete real customers, never change the weekly capacity except in a dedicated restore step, never reorder the live catalog unless the original order is saved and restored.
- Prefer read-only checks on production. Run destructive admin edits only against a `qa_scrape_` product created for the run.

Use only the customer and admin accounts the operator supplies for this run. Do not use default credentials, dummy-account guesses, or passwords from README / `.env.example`. Do not reset real customer passwords.

### 1.5 Pass / fail record

For every case write: id, URL, role, action, expected selector/text, actual, pass/fail, snapshot path.

After a full run, write the detailed results report to `TEST_RESULTS_REPORT.md`. Each scenario in that report must include:

1. Scenario ID and screen
2. Detailed description of the scenario
3. What happened during the run
4. Success or Failure

Do not mark a case Success unless the observed result matches the expected result. If a case cannot be executed, mark it Failure or Blocked and say why.

Re-read `/api/v1/slots?lang=he` at the start of the run. Delivery date, remaining capacity, and product ids can change.

### 1.6 Suggested run order

1. Empty cookie jar and `/health`  
2. Session gate: unsigned-in visits must land on login (`SES-*`)  
3. Login with operator credentials only; reject defaults  
4. Language and header  
5. Register validation, then one new `qa_scrape_` customer if needed  
6. Home catalog and add-to-cart  
7. Cart edit and checkout validation  
8. One signed-in checkout  
9. Customer orders, reorder, account  
10. Logout, then admin login with operator admin credentials  
11. Admin read-only screens  
12. Admin mutating screens on QA data only  
13. Access control and final logout  

---

## 2. Live catalog baseline (re-check each run)

`GET /api/v1/products` and the Hebrew home page listed these active products on 19 Dec 2026:

| Shop order | id | Hebrew name | Price | Notes | Qty max on home |
| --- | --- | --- | --- | --- | --- |
| 1 | 4 | לחם מחמצת כוסמין מלא 100% | ₪30 | counts toward capacity | 30 |
| 2 | 10 | חלה מחמצת | ₪30 | versions: רגילה / טבעונית | 30 |
| 3 | 5 | לחם מחמצת כוסמין מלא 100% בתוספת גרעינים | ₪32 | | 30 |
| 4 | 6 | לחם מחמצת כפרי קלאסי - ללא תוספות | ₪30 | | 30 |
| 5 | 7 | לחם מחמצת כפרי בתוספת זיתים וגרידת לימון | ₪30 | | 30 |
| 6 | 8 | לחם כפרי בתוספת בצל וציפוי שומשום | ₪30 | | 30 |
| 7 | 9 | לחם רֻתָּה עם אגוזי מלך | ₪30 | | 30 |
| 8 | 11 | לחם חלב יפני | ₪42 | does not count toward capacity | 99 |
| 9 | 23 | תחתיות פיצה | ₪30 | קפוא | 30 |
| 10 | 17 | מאפה בסגנון חאצפורי - 100% מחמצת | ₪40 | קפוא | 30 |
| 11 | 13 | קרקר מ100% כוסמין מלא בתוספת תבלינים | ₪33 | does not count toward capacity | 99 |
| 12 | 14 | קרקר מ100% כוסמת וטף בתוספת תבלינים | ₪36 | does not count toward capacity | 99 |
| 13 | 18 | לחם מחמצת דגנים עם קינואה | ₪30 | | 30 |
| 14 | 15 | עוגיית שוקולד צ׳יפס ענקית | ₪16 | does not count toward capacity | 99 |
| 15 | 16 | פס עוגת גזר עם קרם גבינה ופקאן | ₪50 | קירור; does not count toward capacity | 99 |

English home showed product 18 still named `לחם מחמצת דגנים עם קינואה`. Record that as a language defect if it is still true.

Admin product list had **18** rows, including inactive legacy rows (`לחם מחמצת כפרי`, `כיכר גרעינים`, `זיתים ועשבי תיבול`). Those must stay off the shop.

---

## 3. Shared chrome (every HTML page)

Anonymous Hebrew header selectors:

- Skip link: `a.skip[href="#main"]` text `דילוג לתוכן`
- Brand: `a.wordmark` → `/?lang=he`
- Menu: `a.header-note[href="/?lang=he#the-bake"]` text `תפריט`
- About: `a.header-note[href="/about?lang=he"]` text `אודות`
- Cart: `a.cart-link[href="/cart?lang=he"]` text `סל` plus optional `.cart-count`
- Sign in: `a.header-note[href="/login?lang=he"]` text `התחברות`
- Language: `.lang-switch a[hreflang=he]` and `a[hreflang=en]`
- Footer: `לחם בהר · נאפה לפי הזמנה`

Signed-in customer header replaces Sign in with:

- `button.account-chip` showing the username
- `#account-panel a[href="/orders?lang=he"]` `ההזמנות שלי`
- `#account-panel a[href="/account?lang=he"]` `הפרטים שלי` (hidden for guests)
- `form.logout-form[action="/logout"]` button `יציאה`

Admin header:

- Brand and nav go to `/admin?lang=…`
- Nav label `ניהול`
- Cart link is absent
- Account chip still present

English chrome uses `Skip to content`, `Menu`, `About us`, `Cart`, `Sign in`, `Sign out`, footer `Baked to order`, `html[lang=en][dir=ltr]`.

### Shared cases

| ID | Action | Expected |
| --- | --- | --- |
| CHR-01 | GET `/login?lang=he` | `html[lang=he][dir=rtl]`, title `התחברות · לחם בהר` |
| CHR-02 | GET `/login?lang=en` | `html[lang=en][dir=ltr]`, title `Sign in · לחם בהר` |
| CHR-03 | From Hebrew login click English | URL keeps path, `lang=en` |
| CHR-04 | GET `/` with no `lang` after visiting `?lang=en` | `bf_lang=en` keeps English |
| CHR-05 | GET `/health` | JSON `{"status":"ok"}` |
| CHR-06 | GET `/static/css/style.css` | 200, CSS |
| CHR-07 | New session GET `/`, `/about`, `/cart` | Redirect to login; no shop chrome until signed in |
| CHR-08 | After customer login | Account chip, orders, details, logout |
| CHR-09 | After admin login | Admin nav, no cart link |
| CHR-10 | POST `/logout` | Redirect `/login?lang=…`, session cleared, `/orders` asks for login again |

---

## 4. Screen: Login / register (`/login`)

Start URL from the request: `/login?lang=he`.

### 4.1 Visible options

Login form `form.login-card[action="/login"]`:

- hidden `lang=he`
- hidden `next` (default `/`, or the protected path)
- `username` required, maxlength 40
- `password` required, type password, maxlength 100
- submit `התחברות`

Other controls:

- `a.guest-button[href="/?lang=he"]` `חזרה לתפריט`
- `details.register-fold` summary `פעם ראשונה? צרו חשבון`

Register form `form.login-card[action="/register"]`:

- `username`, `password` (minlength 6), `full_name`, `phone`, `email` all required
- fulfillment radios `delivery` / `pickup` (`משלוח` / `איסוף עצמי`)
- `delivery_city` options: `maale-hahamisha`, `kiryat-anavim`, `beit-nekofa`, `neve-ilan`, `yad-hashmona`, `shoeva`, `shoresh`, `har-adar`, `mevaseret-zion`
- `street_address` placeholder `רחוב ומספר בית`
- `pickup_point` options: `neve-ilan-etz-harimon`, `kiryat-anavim-pickup`, `yehuda-winery`, `mevaseret-harotem`
- submit `יצירת חשבון`

There is no guest-login button on the live login page. Test runs do not use guest checkout. Every order case signs in first.

### 4.2 Cases

| ID | Option / action | Expected |
| --- | --- | --- |
| LOG-01 | GET `/login?lang=he` | Heading `כניסה לחשבון`, lede about saved details, login + register forms |
| LOG-02 | Open register fold | All register fields and both selects present |
| LOG-03 | Submit login with empty fields | Browser HTML5 required; scraper POST with blanks → banner `שם משתמש או סיסמה שגויים.` |
| LOG-04 | Wrong password | Same failure banner; username stays filled |
| LOG-05 | Valid customer login with operator credentials | 303 to `next` or `/`; welcome cookie may show `נפלא לראותך שוב {username}` on the next page |
| LOG-06 | Valid admin login with operator credentials | 303 to `/admin?lang=he` when `next` is `/` |
| LOG-06b | Login using default or documented credentials | Rejected; no session |
| LOG-07 | GET `/login?next=/cart` then customer login | Lands on `/cart` |
| LOG-08 | GET `/login?next=https://evil.example` | `next` ignored; safe path only |
| LOG-09 | Already signed-in customer GET `/login` | Redirect away from login |
| LOG-10 | Register with delivery, no city | Error `בחרו ישוב שאליו אנחנו מגיעים.` |
| LOG-11 | Register delivery, city, street `Main` (no number) | Error `הזינו רחוב ומספר בית.` |
| LOG-12 | Register pickup, no point | Error `בחרו נקודת איסוף.` |
| LOG-13 | Register password `123` | Error `סיסמה צריכה לפחות 6 תווים.` |
| LOG-14 | Register username `ab` | Error `שם משתמש: 3–40 אותיות (כולל עברית), ספרות או קו תחתון.` |
| LOG-15 | Register Hebrew username `בודק_קיואי` | Accepted if other fields valid |
| LOG-16 | Duplicate username / phone / email | Matching taken-message |
| LOG-17 | Successful delivery registration | Signed in; address stored as `משלוח · {town}, {street}` |
| LOG-18 | Successful pickup registration | Address stored as `איסוף עצמי · {point}` |
| LOG-19 | Failed register | `details.register-fold` is open; posted values refilled |
| LOG-20 | `חזרה לתפריט` | GET `/` |
| LOG-21 | English login labels | `Username`, `Password`, `Sign in`, `First time? Create an account` |
| LOG-22 | JS: choose pickup | City and street disabled; pickup enabled (Playwright) |
| LOG-23 | JS: choose delivery, pick city | Street enabled and required (Playwright) |

`POST /guest` still exists in the app. Confirm whether the live UI exposes it. On the scanned login page it did not.

---

## 5. Screen: Home / weekly bake (`/`)

### 5.1 Options

- Hero CTA `a.pay-button[href="#the-bake"]` `למבחר השבוע`
- Delivery banner with the open Friday date
- Two schedule cards: order-by Wednesday 20:00, delivery Friday 8:00–12:00
- One `article.loaf#loaf-{id}` per active product
- Each available product: `form.add-cart[action="/cart/add"]` with hidden `lang`, `delivery_date`, `product_id`, `next`
- Qty: `button.step[data-dir="-1"]`, `input.qty-input[name=quantity]`, `button.step[data-dir="1"]`
- Submit `הוספה לסל`
- Challah only: radios `variant=regular` (checked) and `variant=vegan`
- Event phone: `a[href="tel:+972584601642"]`

Sold-out products show `נגמר המלאי` and no add form.

### 5.2 Cases

| ID | Action | Expected |
| --- | --- | --- |
| HOM-01 | Signed-in customer GET `/?lang=he` | Title `הזמנת לחם · לחם בהר`; hero `לחמי מחמצת בעבודת יד` |
| HOM-01b | New session GET `/?lang=he` | Redirect to login |
| HOM-02 | Read banner | Mentions the open Friday from `/api/v1/slots` |
| HOM-03 | Count `article.loaf` | Equals active products from `/api/v1/products` |
| HOM-04 | Compare shop order | Matches admin sort order of active products |
| HOM-05 | Product 10 | Version fieldset `גרסה` with רגילה / טבעונית |
| HOM-06 | Products 23 and 17 | Meta `קפוא` |
| HOM-07 | Product 16 | Meta `קירור` |
| HOM-08 | Capacity products | `input[name=quantity][max]` equals remaining bake (30 at scan) |
| HOM-09 | Non-capacity products 11, 13, 14, 15, 16 | qty max 99 |
| HOM-10 | POST add product 4 qty 1 | Redirect `/?lang=he&added=1&added_product=4#loaf-4`; banner `הפריט נוסף לסל` and link `לצפייה בסל` |
| HOM-11 | After add | Header `.cart-count` equals cart quantity |
| HOM-12 | Add challah vegan | Cart line `חלה מחמצת · טבעונית`, qty name `qty_10_vegan` |
| HOM-13 | Add challah regular and vegan | Two separate cart lines |
| HOM-14 | Add same product twice | Quantities merge, capped at 99 / remaining |
| HOM-15 | POST quantity 0 or `abc` | Error banner, item not added |
| HOM-16 | POST inactive product id | Error `אחת הכיכרות שנבחרו כבר לא זמינה.` or choose-from-bake |
| HOM-17 | POST qty above remaining capacity | Capacity error; cart unchanged |
| HOM-18 | GET `/?date=not-a-date` | Error `שבוע המשלוח הזה אינו פתוח.` |
| HOM-19 | Admin GET `/` | Redirect `/admin` |
| HOM-20 | English home | Hero `Handcrafted Sourdough Bread`; add button `Add to cart` |
| HOM-21 | English product 18 name | Should be English; live scan showed Hebrew — fail if still Hebrew |
| HOM-22 | JS steppers | `−` stops at 1; `+` stops at max (Playwright) |
| HOM-23 | After Wednesday 20:00 | Banner says this Friday’s deadline passed and names next Friday |

---

## 6. Screen: About (`/about`)

Options: Instagram `https://www.instagram.com/lehem.bahar/`, phone link, CTA `להזמנה לשבוע זה`.

| ID | Action | Expected |
| --- | --- | --- |
| ABT-01 | GET `/about?lang=he` | Title `אודות · לחם בהר`; `aria-current` on About |
| ABT-02 | Town list | All 9 delivery towns named |
| ABT-03 | Pickup list | All 4 pickup points named |
| ABT-04 | Deadline copy | Wednesday 20:00 and Friday delivery |
| ABT-05 | Instagram and phone links | Exact hrefs above |
| ABT-06 | CTA | Goes to `/?lang=he` |
| ABT-07 | English about | Town and pickup names in English |

---

## 7. Screen: Cart (`/cart`)

### 7.1 Empty cart

| ID | Action | Expected |
| --- | --- | --- |
| CRT-01 | Signed-in customer GET `/cart?lang=he` with empty cart | `הסל ריק.`; CTA to `/#the-bake` |
| CRT-01b | New session GET `/cart?lang=he` | Redirect to login |
| CRT-02 | Delivery banner | Friday date and 8:00–12:00; note about someone being home |
| CRT-03 | Empty cart | No checkout form |

### 7.2 Filled cart options

Form `form.order-form[action="/checkout"]`:

- hidden `lang`, `delivery_date`
- per line: qty input `qty_{id}` or `qty_{id}_{variant}`, min 0, remove button
- `עדכון הסל` posts to `/cart/update`
- `הסרה` posts to `/cart/remove` (`product_id` or `remove_line={id}@{variant}`)
- contact: `full_name`, `phone`, `email`
- fulfillment radios, city, street, optional `alt_phone` (delivery only), pickup point
- payment radios: `bit`, `paybox`, `bank_transfer`, `cash`, `other`
- `payment_other` shown for other
- optional `notes` maxlength 1000
- recap list, free delivery/pickup note
- submit `שליחת הזמנה`

Anonymous filled cart also shows `יש חשבון? התחברו`.

### 7.3 Cases

| ID | Action | Expected |
| --- | --- | --- |
| CRT-04 | Add product 4, GET cart | Line name, price, `qty_4=1` |
| CRT-05 | Change qty to 2, POST `/cart/update` | Line qty 2; header count 2 |
| CRT-06 | Set qty 0 and update | Line removed; empty cart if last line |
| CRT-07 | Remove challah vegan | Only that variant line gone |
| CRT-08 | Signed-in customer opens cart | Name, phone, email, fulfillment prefilled |
| CRT-09 | Submit with no payment | JS message `בחרו איך תשלמו.` or server `בחרו איך תשלמו.` |
| CRT-10 | Payment other, empty note | `הזינו איך תשלמו.` |
| CRT-11 | No fulfillment | `בחרו משלוח או איסוף עצמי.` |
| CRT-12 | Delivery, street without number | `הזינו רחוב ומספר בית.` |
| CRT-13 | Bad phone | `הזינו מספר טלפון שאפשר להשיג אתכם בו.` |
| CRT-14 | Bad email | `הזינו כתובת דוא״ל תקינה.` |
| CRT-15 | Bad alt phone | `הזינו מספר טלפון נוסף תקין, או השאירו את השדה ריק.` |
| CRT-16 | Pickup checkout | `alt_phone` ignored; address is pickup point |
| CRT-17 | Each payment method | Order stores that method; other stores the note |
| CRT-18 | Successful checkout | 303 `/order-success?order_id=BAKE-…`; cart cookie cleared |
| CRT-19 | After checkout | `/api/v1/slots` remaining drops by capacity-counted qty only |
| CRT-20 | Admin GET `/cart` | Redirect `/admin` |
| CRT-21 | JS totals | After load, count and ₪ match qty × price (Playwright) |
| CRT-22 | JS payment other | Field appears only for `other` |
| CRT-23 | English cart | `Your cart`, `Place order`, `Have an account? Sign in` |

Live checkout currently records the order immediately (`PAID`) and does **not** collect a card. `/pay/mock/{order}` returned 404, which matches Grow being enabled or mock pay being off. `/checkout/{unknown}` returns 404.

Do not submit a real checkout until cleanup is ready. After a QA order, cancel it in admin so capacity and delivery lists recover.

---

## 8. Screen: Order success / failure

| ID | Action | Expected |
| --- | --- | --- |
| ORD-01 | GET `/order-success?lang=he` with no id | `לא מצאנו את ההזמנה.` and home link |
| ORD-02 | GET success with the new order number | `ההזמנה אושרה`, order number, delivery date, address, lines, payment label, total |
| ORD-03 | Success page link `ההזמנות שלי` | `/orders` (login if anonymous guest cookie missing) |
| ORD-04 | GET `/order-failed?lang=he` | 200; `הכיכרות לא נשמרו.`; home button |
| ORD-05 | GET `/checkout/{unknown}` | 404 |
| ORD-06 | GET `/pay/mock/TEST` | 404 on this live host |

---

## 9. Screen: My orders (`/orders`)

Requires a customer session.

| ID | Action | Expected |
| --- | --- | --- |
| HIS-01 | Anonymous GET | Login with `next=/orders` |
| HIS-02 | New customer, no orders | `אין הזמנות עדיין.` and link to shop |
| HIS-03 | After a QA order | Card with order number, placed date, delivery date, progress, lines, total |
| HIS-04 | Progress before Friday 12:00 | `התקבל ובטיפול` |
| HIS-05 | Cancelled order | Progress `בוטל` |
| HIS-06 | POST reorder | Redirect `/cart?reordered=1`; items back in cart |
| HIS-07 | Reorder when some items inactive | Cart banner that some items are no longer available |
| HIS-08 | Reorder another customer’s number | 404 |
| HIS-09 | Admin GET `/orders` | Redirect `/admin` |

---

## 10. Screen: My details (`/account`)

| ID | Action | Expected |
| --- | --- | --- |
| ACC-01 | Anonymous GET | Login with `next=/account` |
| ACC-02 | Customer GET | Username shown; profile form; password form |
| ACC-03 | Guest session GET | Copy that guest visits keep no details; link to create account; no password form |
| ACC-04 | Save valid profile | Redirect `/account?saved=1`; banner `הפרטים עודכנו.` |
| ACC-05 | Switch delivery ↔ pickup and save | Stored address prefix changes |
| ACC-06 | Wrong current password | `הסיסמה הנוכחית שגויה.` |
| ACC-07 | New passwords differ | `הסיסמאות החדשות לא תואמות.` |
| ACC-08 | New password shorter than 6 | `סיסמה צריכה לפחות 6 תווים.` |
| ACC-09 | Valid password change | `/account?password=1`; banner `הסיסמה עודכנה.`; old password fails login |
| ACC-10 | Admin GET `/account` | Page loads (admin is signed in) but shop cart remains blocked |

Restore the QA password after ACC-09.

---

## 11. Screen: Admin desk (`/admin`)

| ID | Action | Expected |
| --- | --- | --- |
| ADM-01 | Anonymous GET | Login `next=/admin` |
| ADM-02 | Customer GET | 403 `נדרשת הרשאת מנהל.` |
| ADM-03 | Admin GET `/admin?lang=he` | Heading `דלפק המאפייה`; signed-in username |
| ADM-04 | Seven desk links | Orders, products/capacity, customers, delivery list, packing, Google Doc, reports |
| ADM-05 | English desk | `Bakery desk` and English action labels |

Desk hrefs:

- `/admin/orders?lang=he`
- `/admin/update-content?lang=he#capacity`
- `/admin/change-password?lang=he`
- `/admin/delivery-list?lang=he`
- `/admin/packing-list?lang=he`
- `/admin/delivery-doc?lang=he`
- `/admin/reports?lang=he`

---

## 12. Screen: Admin orders (`/admin/orders`)

Options: date filter `select[name=date]` with empty `כל האחרונות` plus delivery dates; table columns הזמנה / משלוח / לקוח / סה״כ / פרטים; back `חזרה לניהול`.

At scan time the unfiltered table showed 100 rows (server limit).

| ID | Action | Expected |
| --- | --- | --- |
| AOR-01 | GET orders | Table or `אין הזמנות עדיין.` |
| AOR-02 | Filter `date=2026-12-18` | Only that Friday’s orders |
| AOR-03 | Filter a date with no orders | Empty table message |
| AOR-04 | Open `פרטים` | `/admin/orders/{id}` |
| AOR-05 | Unknown id | 404 |

### Order detail

Shows customer, phone, optional alt phone, address, delivery, payment, notes, total, line table. Buttons: `עריכה` (`?edit=1`), `חזרה להזמנות`.

### Order edit options

- Per line: product select, variant `—` / `רגילה` / `טבעונית`, qty 1–99, unit price, remove checkbox
- New line: product, variant, qty, optional price (`אוטומטי`)
- Status: `PENDING_PAYMENT`, `PAID`, `CANCELLED`, `DELIVERED`
- Payment: empty, bit, paybox, bank_transfer, cash, other
- `payment_other`, `notes`
- Submit `שמירת הזמנה`

Product dropdown includes inactive catalog rows. Shop must still hide those products.

| ID | Action | Expected |
| --- | --- | --- |
| AOR-06 | Open edit | Form action `/admin/orders/{id}` |
| AOR-07 | Change notes and save | Detail shows `נשמר.` and new notes |
| AOR-08 | Cancel a QA order | Status `CANCELLED`; delivery list for that date drops it; capacity restored |
| AOR-09 | Invalid status | Error, form stays on edit |
| AOR-10 | Remove all lines | Rejected or handled without a 500 |

Use only the QA order for AOR-07–AOR-10. Restore original values if a real order is opened by mistake.

---

## 13. Screen: Products and capacity (`/admin/update-content`)

Options:

- Capacity form `#capacity` → POST `/admin/capacity`, field `slot_capacity`, button `שמירת המכסה`
- Help text: reserved count vs capacity; only products with general capacity = yes
- Link `מוצר חדש`
- Table `#product-order` with drag grip, up, down
- Columns: order, name, price, delivery qty, general capacity, frozen, chilled, active, edit, delete
- Delete confirm text `למחוק את המוצר? הוא יוסר מהתפריט.`

At scan: capacity 30, reserved 0, 18 product rows.

| ID | Action | Expected |
| --- | --- | --- |
| APR-01 | GET page | Capacity field value matches `/api/v1/slots` capacity |
| APR-02 | Shop home order | Same as admin row order of **active** products |
| APR-03 | Inactive rows | Visible in admin, `פעיל` = לא, absent from shop and `/api/v1/products` |
| APR-04 | POST capacity `abc` | Error `הזינו מספר שלם של כיכרות למכסה השבועית.` |
| APR-05 | POST capacity change then restore | Notice `המכסה עודכנה.`; slots API updates; restore original  |
| APR-06 | Arrow reorder then restore | Status `סדר החנות נשמר.`; shop order changes, then restore |
| APR-07 | First row up disabled, last row down disabled | After JS `product-order.js` runs |

Do not leave capacity or sort order changed.

### New / edit product

Fields: `name_en`, `name_he`, descriptions, ingredients, `price`, `image_url`, optional Drive picker, `delivery_limit`, checkboxes `counts_toward_capacity`, `is_frozen`, `is_chilled`, `is_active`.

Drive UI is enabled on this host: file input `#product-picture-file`, upload `#product-picture-upload`, gallery `#product-pictures-grid` filled by `GET /admin/product-pictures?lang=he`.

| ID | Action | Expected |
| --- | --- | --- |
| APR-08 | GET `/admin/products/new` | Heading `מוצר חדש`; Drive fieldset present |
| APR-09 | Create QA product with Hebrew name and price | Redirect to edit with `נשמר.`; appears in admin list |
| APR-10 | Leave QA product inactive | Not on shop |
| APR-11 | Activate QA product | Appears on shop; then deactivate or delete |
| APR-12 | Empty names | `הזינו שם מוצר בעברית או באנגלית.` |
| APR-13 | Bad price | `הזינו מחיר תקין.` |
| APR-14 | Bad delivery limit | Shared-quantity error |
| APR-15 | Edit product 4 read-only | Names and price match shop; do not save changes |
| APR-16 | Delete QA product | Notice `המוצר הוסר מהתפריט.`; gone from shop |
| APR-17 | GET `/admin/product-pictures` as admin | JSON `{files, folder_url}` |
| APR-18 | Same URL anonymous | Login redirect |
| APR-19 | Upload with no file | JSON error |

Never delete a real catalog product.

---

## 14. Screen: Customers and passwords (`/admin/change-password`)

Each user card: username, admin/guest markers, name, phone, email, address.

Non-guest: new password + `איפוס סיסמה`; admin checkbox + `שמירת הרשאה`; `הסרת משתמש` except self.

Guest: copy that guests have no password and cannot be admins; delete still available.

At scan: 14 cards, including Admin, dummy customers, guests, and named accounts. Do not copy those personal details into reports.

| ID | Action | Expected |
| --- | --- | --- |
| AUS-01 | GET page | One card per user |
| AUS-02 | Admin’s own card | Admin checkbox disabled; no delete button |
| AUS-03 | Guest card | No password or role forms |
| AUS-04 | Reset QA user password | Notice with username; new password logs in |
| AUS-05 | Password shorter than 6 | Error, no change |
| AUS-06 | Promote QA user then demote | Role notice; shop vs admin landing changes |
| AUS-07 | Try to demote self | Blocked |
| AUS-08 | Delete QA user | Notice; user gone; cannot log in |
| AUS-09 | Delete last admin | Blocked |

---

## 15. Screen: Delivery list (`/admin/delivery-list`)

Options: date select (auto-submit), packing link, print button `הדפסת הרשימה`.

If orders exist: packing summary, then a sheet grouped by town with name, address, phone, products, qty, payment, notes, cold items.

Scan baseline for 25 Dec 2026: `0 הזמנות` and `אין הזמנות לתאריך המשלוח הזה.`

| ID | Action | Expected |
| --- | --- | --- |
| ADL-01 | GET default date | Coming Friday selected |
| ADL-02 | Date with no orders | Empty message |
| ADL-03 | Date `2026-12-18` | Orders for that Friday; town group headers |
| ADL-04 | Pickup order | Folded into the matching town |
| ADL-05 | Frozen/chilled lines | `קפוא` / `קירור` markers |
| ADL-06 | Alt phone | Shown as `נוסף:` |
| ADL-07 | Packing link | Same date on packing list |
| ADL-08 | Print button present | HTML only; print itself is manual |

---

## 16. Screen: Packing list (`/admin/packing-list`)

Options: date select, link back to delivery list, print button.

| ID | Action | Expected |
| --- | --- | --- |
| APK-01 | Coming Friday at scan | `0 יחידות` and empty message |
| APK-02 | A Friday with orders | One row per product/variant; quantities match delivery sheet totals |
| APK-03 | Date switch | Lede date and counts change together |

---

## 17. Screen: Google Docs backup (`/admin/delivery-doc`)

Options: date select; `פתיחת מסמך Google`; `הדפסה`; `רענון ממסד הנתונים`; link to on-site delivery list; back to admin.

Scan of 25 Dec: open-doc anchor had **no href** (no document yet). Print href was present: `/admin/delivery-doc/print?lang=he&date=2026-12-25`.

| ID | Action | Expected |
| --- | --- | --- |
| DOC-01 | GET page | Heading `גיבוי Google Docs`; backup is configured (no “not configured” error on load) |
| DOC-02 | Date with no doc | Open button has no Google URL |
| DOC-03 | Date that already has a doc | Open href is a Google Docs edit URL |
| DOC-04 | POST refresh for a QA date | Success banner or a clear error; do not refresh in a way that overwrites a live Friday without need |
| DOC-05 | Print page when doc exists | PDF iframe |
| DOC-06 | Print when no doc | Redirect back to delivery-doc |
| DOC-07 | `/admin/delivery-doc/pdf` without doc | 404 |

---

## 18. Screen: Reports (`/admin/reports`)

Tabs: `הכנסות`, `מכירות לפי מוצר`, `לקוחות`.

Revenue / products filters: range `week`, `last`, `month`, `prev`, `custom`; custom start/end; submit `הצגה`.

Products extra: sort by qty or revenue; product select `כל המוצרים` plus sold products.

Customers extra: `כל הלקוחות`, `לקוחות קבועים`, `קבועים ללא הזמנה בחודשיים`. No date filter.

Reports include non-cancelled orders whose delivery date has already arrived. Future Fridays are excluded.

Scan of December 2026 month revenue: total ₪2481, 17 orders, average ₪145.94. Re-read these numbers at run time; do not hard-fail if later orders change them. Do fail if the metrics block is missing when the table has rows.

Note: the 5 December bar was labelled `שבת, 5 בדצמבר`. Confirm whether that date is intentional.

| ID | Action | Expected |
| --- | --- | --- |
| REP-01 | Default GET | Revenue tab current; range month |
| REP-02 | Each range option | Page reloads with that preset |
| REP-03 | Custom with missing dates | `בחרו תאריך התחלה ותאריך סיום.` |
| REP-04 | Custom with end before start | Dates swapped; results shown |
| REP-05 | Range with no eligible orders | `אין הזמנות בטווח התאריכים שנבחר.` |
| REP-06 | Products tab | Table and sort links |
| REP-07 | Sort revenue | `sort=revenue` in URL; order changes |
| REP-08 | Pick one product | Friday breakdown for that product |
| REP-09 | Customers all / regular / lapsed | Filter links and matching rows or `אין לקוחות תואמים.` |
| REP-10 | Cancelled orders | Not counted in revenue |
| REP-11 | Coming Friday orders | Not counted until that delivery date arrives |

---

## 19. Access control and security

| ID | Action | Expected |
| --- | --- | --- |
| SEC-01 | Customer opens any `/admin…` page | 403 |
| SEC-02 | Anonymous POST `/admin/capacity` | Login redirect |
| SEC-03 | POST with `Origin: https://evil.example` | 403 `אי אפשר לשלוח את ההזמנה מאתר אחר.` |
| SEC-04 | GET `/api/v1/orders/{n}` | Status JSON; no admin-only fields required |
| SEC-05 | POST `/api/v1/orders` anonymous | 401 |
| SEC-06 | Grow webhook with bad signature | 4xx when Grow is enabled |
| SEC-07 | Session cookie | `HttpOnly`, `SameSite=Lax` |
| SEC-08 | HTML responses | `Cache-Control: no-store`; CSP `frame-ancestors 'self'` |
| SEC-09 | Default, documented, or guessed credentials | Login must fail. A successful default login is a security failure |
| SEC-10 | New session without login | App pages redirect to `/login`; no shop or admin HTML |

---

## 20. API smoke (supports the UI plan)

| ID | Request | Expected |
| --- | --- | --- |
| API-01 | GET `/api/v1/products` | JSON list; only `is_active=true`; shop ids match |
| API-02 | GET `/api/v1/slots?lang=he` | One coming Friday; `window` `8:00–12:00`; capacity/remaining integers |
| API-03 | GET `/api/v1/slots?week=next` | Following cycle if the app exposes it |
| API-04 | GET `/catalog-image/{id}` for product 23 | Image bytes, 200 |

---

## 21. Cross-cutting business rules

| ID | Rule | How to scrape |
| --- | --- | --- |
| BUS-01 | Orders close Wednesday 20:00 | Compare bakery clock with home banner and slot date |
| BUS-02 | Only the coming Friday is offered | Home and cart show one delivery date |
| BUS-03 | Capacity counts only flagged products | Add cookie/cracker vs loaf; remaining drops only for loaves |
| BUS-04 | Per-product delivery limit | If a product shows `עד N יחידות`, remaining text appears after orders |
| BUS-05 | Sold out | Add form replaced by `נגמר המלאי` |
| BUS-06 | Cart isolation | Two cookie jars do not share carts |
| BUS-07 | Signed-in cart follows the user | Add, logout, login, cart still holds items if the app binds cart to user |
| BUS-08 | Language cookie | Switch to English, open `/cart` with no query, still English |
| BUS-09 | Free delivery | Cart recap `המשלוח והאיסוף ללא עלות` |
| BUS-10 | No card fields | Checkout HTML has no card number inputs |

---

## 22. Minimal scraper recipe

```text
1. Start with an empty cookie jar. GET /health
2. GET /login?lang=he                               # SES-01, LOG-*
3. GET /, /cart, /about, /orders, /account, /admin  # SES-02..06: must redirect to login
4. Stop if operator credentials are missing         # SES-12
5. Confirm default credentials are rejected         # SES-11, SEC-09
6. Sign in with operator customer credentials       # SES-07
7. GET /api/v1/slots?lang=he and /api/v1/products   # refresh baseline
8. GET /?lang=he and /?lang=en                      # HOM-*, CHR-*
9. GET /about?lang=he
10. GET /cart?lang=he                               # empty
11. POST /cart/add for product 4                    # Content-Length required
12. GET /cart?lang=he                               # filled cart fields
13. POST /checkout with invalid data                # validation only
14. Place one QA order, assert success, then admin-cancel it
15. POST /logout, confirm login is required again
16. Sign in with operator admin credentials         # SES-08
17. GET every /admin screen                         # read-only first
18. Mutating admin cases on QA product/user only
19. POST /logout
20. Write the full results report to TEST_RESULTS_REPORT.md
```

Example add-to-cart body:

```text
lang=he&delivery_date=2026-12-25&product_id=4&quantity=1&next=/?lang=he#loaf-4
```

Replace `delivery_date` with the slot date from step 2.

---

## 23. Cleanup checklist

- Cancel QA orders (`CANCELLED`)
- Delete QA products and QA users
- Restore capacity and product sort order if they were changed
- Restore any QA password that was rotated
- Confirm `/api/v1/slots` remaining is back to the pre-run value, allowing for real customer orders placed during the run
- Confirm shop still lists the same active products as at the start

---

## 24. Scan notes to re-verify

These were true on 19 Dec 2026 and should be re-checked, not assumed forever:

1. Open delivery Friday 25 December, capacity 30, remaining 30.
2. Login page offers account login, register, and back to menu; no guest button.
3. Checkout writes a paid order without a card page.
4. `/pay/mock/...` returns 404.
5. Google Drive pictures and Google Docs backup are configured.
6. English catalog still shows product 18 in Hebrew.
7. Admin order product dropdown includes inactive legacy products.
8. Unfiltered admin orders stop at 100 rows.
9. Google Doc open button has no href when that Friday has no document yet.
10. Default admin credentials authenticated during the earlier scan. Re-test SES-11 / SEC-09: default credentials must be rejected.
11. On 19 Dec 2026 the shop, cart, and about pages still opened without a login. Re-test SES-02..06: a new session must require login.
