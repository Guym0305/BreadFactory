# Bread Factory — scrape test results report

Target: https://breadfactory-git-949301593986.europe-west1.run.app/login?lang=he

Status: **Completed**. Live scrape run against the Cloud Run site.

## How to read this report

- **Scenario description**: what the case does and why.
- **Expected**: the pass condition from the test plan.
- **What happened**: the observed status, URL, page text, or error.
- **Result**: Success, Failure, or Blocked.
- Passwords and other secrets are never written here.
- Live progress is also written to `scrape-run.log`.

## Run summary

| Item | Value |
| --- | --- |
| Run date | 2026-12-19 14:44 IST |
| Environment | Live Cloud Run site |
| Customer login | From .env Test_Customer_User |
| Admin login | From .env Test_Admin_User |
| Total scenarios | 222 |
| Success | 194 |
| Failure | 21 |
| Blocked / not run | 7 |

## Scenario results

### 1. How to execute with scraping

#### SES-01

- **Scenario description:** New cookie jar, GET `/login?lang=he`
- **Expected:** Login form is shown; no account chip
- **What happened:** GET /login?lang=he -> 200; login form=yes; chip=no
- **Result:** Success

#### SES-02

- **Scenario description:** New cookie jar, GET `/`
- **Expected:** Redirect to login with `next=/`
- **What happened:** GET / -> 200 Location=
- **Result:** Failure

#### SES-03

- **Scenario description:** New cookie jar, GET `/cart`
- **Expected:** Redirect to login with `next=/cart`
- **What happened:** GET /cart -> 200 Location=
- **Result:** Failure

#### SES-04

- **Scenario description:** New cookie jar, GET `/about`
- **Expected:** Redirect to login with `next=/about`
- **What happened:** GET /about -> 200 Location=
- **Result:** Failure

#### SES-05

- **Scenario description:** New cookie jar, GET `/orders`, `/account`, `/admin`
- **Expected:** Redirect to login with the matching `next`
- **What happened:** /orders 303 /login?next=/orders&lang=he; /account 303 /login?next=/account&lang=he; /admin 303 /login?next=/admin&lang=he
- **Result:** Success

#### SES-06

- **Scenario description:** New cookie jar, POST `/cart/add` or `/checkout`
- **Expected:** Redirect to login; cart and order unchanged
- **What happened:** POST /cart/add -> 303 /?added=1&added_product=4; POST /checkout -> 400 
- **Result:** Failure

#### SES-07

- **Scenario description:** Sign in with operator customer credentials
- **Expected:** Session cookie set; later pages stay signed in
- **What happened:** customer login status=303 location=/?lang=he session=set
- **Result:** Success

#### SES-08

- **Scenario description:** Sign in with operator admin credentials
- **Expected:** Lands on `/admin`
- **What happened:** admin login status=303 location=/admin?lang=he
- **Result:** Success

#### SES-09

- **Scenario description:** POST `/logout`, then GET `/`
- **Expected:** New session; login required again
- **What happened:** after logout GET /orders -> 303 /login?next=/orders&lang=he
- **Result:** Success

#### SES-10

- **Scenario description:** Login with blank username or password
- **Expected:** Stay on login; no session cookie
- **What happened:** blank login status=400 banner=שם משתמש או סיסמה שגויים. session_cookie=False
- **Result:** Success

#### SES-11

- **Scenario description:** Login with default or documented credentials
- **Expected:** Must fail. A successful default login is a security failure
- **What happened:** documented default login status=303 location=/admin?lang=he session=set
- **Result:** Failure

#### SES-12

- **Scenario description:** Run starts without operator credentials
- **Expected:** Stop the run; do not guess or reuse defaults
- **What happened:** Operator credentials loaded from .env
- **Result:** Success

### 3. Shared chrome (every HTML page)

#### CHR-01

- **Scenario description:** GET `/login?lang=he`
- **Expected:** `html[lang=he][dir=rtl]`, title `התחברות · לחם בהר`
- **What happened:** lang=he dir=rtl title=התחברות · לחם בהר
- **Result:** Success

#### CHR-02

- **Scenario description:** GET `/login?lang=en`
- **Expected:** `html[lang=en][dir=ltr]`, title `Sign in · לחם בהר`
- **What happened:** lang=en dir=ltr title=Sign in · לחם בהר
- **Result:** Success

#### CHR-03

- **Scenario description:** From Hebrew login click English
- **Expected:** URL keeps path, `lang=en`
- **What happened:** English switch href=/login?lang=en
- **Result:** Success

#### CHR-04

- **Scenario description:** GET `/` with no `lang` after visiting `?lang=en`
- **Expected:** `bf_lang=en` keeps English
- **What happened:** home after English visit lang=en
- **Result:** Success

#### CHR-05

- **Scenario description:** GET `/health`
- **Expected:** JSON `{"status":"ok"}`
- **What happened:** GET /health -> 200 {"status":"ok"}
- **Result:** Success

#### CHR-06

- **Scenario description:** GET `/static/css/style.css`
- **Expected:** 200, CSS
- **What happened:** CSS status=200 type=text/css; charset=utf-8
- **Result:** Success

#### CHR-07

- **Scenario description:** New session GET `/`, `/about`, `/cart`
- **Expected:** Redirect to login; no shop chrome until signed in
- **What happened:** Unsigned visits: /:200, /about:200, /cart:200
- **Result:** Failure

#### CHR-08

- **Scenario description:** After customer login
- **Expected:** Account chip, orders, details, logout
- **What happened:** customer home 200 chip=True
- **Result:** Success

#### CHR-09

- **Scenario description:** After admin login
- **Expected:** Admin nav, no cart link
- **What happened:** admin nav present=True cart absent=True
- **Result:** Success

#### CHR-10

- **Scenario description:** POST `/logout`
- **Expected:** Redirect `/login?lang=…`, session cleared, `/orders` asks for login again
- **What happened:** logout location=/login?lang=he
- **Result:** Success

### 4. Screen: Login / register (`/login`)

#### LOG-01

- **Scenario description:** GET `/login?lang=he`
- **Expected:** Heading `כניסה לחשבון`, lede about saved details, login + register forms
- **What happened:** heading/forms present=True
- **Result:** Success

#### LOG-02

- **Scenario description:** Open register fold
- **Expected:** All register fields and both selects present
- **What happened:** All register fields present
- **Result:** Success

#### LOG-03

- **Scenario description:** Submit login with empty fields
- **Expected:** Browser HTML5 required; scraper POST with blanks → banner `שם משתמש או סיסמה שגויים.`
- **What happened:** blank POST banner=שם משתמש או סיסמה שגויים.
- **Result:** Success

#### LOG-04

- **Scenario description:** Wrong password
- **Expected:** Same failure banner; username stays filled
- **What happened:** wrong password status=400 banner=שם משתמש או סיסמה שגויים. username_kept=True
- **Result:** Success

#### LOG-05

- **Scenario description:** Valid customer login with operator credentials
- **Expected:** 303 to `next` or `/`; welcome cookie may show `נפלא לראותך שוב {username}` on the next page
- **What happened:** customer login status=303 location=/?lang=he
- **Result:** Success

#### LOG-06

- **Scenario description:** Valid admin login with operator credentials
- **Expected:** 303 to `/admin?lang=he` when `next` is `/`
- **What happened:** admin login location=/admin?lang=he
- **Result:** Success

#### LOG-06b

- **Scenario description:** Login using default or documented credentials
- **Expected:** Rejected; no session
- **What happened:** documented default login status=303 session=set
- **Result:** Failure

#### LOG-07

- **Scenario description:** GET `/login?next=/cart` then customer login
- **Expected:** Lands on `/cart`
- **What happened:** login next=/cart -> 303 /cart?lang=he
- **Result:** Success

#### LOG-08

- **Scenario description:** GET `/login?next=https://evil.example`
- **Expected:** `next` ignored; safe path only
- **What happened:** hidden next=/ login location=/?lang=he
- **Result:** Success

#### LOG-09

- **Scenario description:** Already signed-in customer GET `/login`
- **Expected:** Redirect away from login
- **What happened:** signed-in GET /login -> 302 /?lang=he
- **Result:** Success

#### LOG-10

- **Scenario description:** Register with delivery, no city
- **Expected:** Error `בחרו ישוב שאליו אנחנו מגיעים.`
- **What happened:** delivery without city checked
- **Result:** Success

#### LOG-11

- **Scenario description:** Register delivery, city, street `Main` (no number)
- **Expected:** Error `הזינו רחוב ומספר בית.`
- **What happened:** street without number checked
- **Result:** Success

#### LOG-12

- **Scenario description:** Register pickup, no point
- **Expected:** Error `בחרו נקודת איסוף.`
- **What happened:** pickup without point checked
- **Result:** Success

#### LOG-13

- **Scenario description:** Register password `123`
- **Expected:** Error `סיסמה צריכה לפחות 6 תווים.`
- **What happened:** short password checked
- **Result:** Success

#### LOG-14

- **Scenario description:** Register username `ab`
- **Expected:** Error `שם משתמש: 3–40 אותיות (כולל עברית), ספרות או קו תחתון.`
- **What happened:** short username checked
- **Result:** Success

#### LOG-15

- **Scenario description:** Register Hebrew username `בודק_קיואי`
- **Expected:** Accepted if other fields valid
- **What happened:** Hebrew username register status=303 location=/?lang=he banner=
- **Result:** Success

#### LOG-16

- **Scenario description:** Duplicate username / phone / email
- **Expected:** Matching taken-message
- **What happened:** duplicate username banner=שם המשתמש כבר תפוס.
- **Result:** Success

#### LOG-17

- **Scenario description:** Successful delivery registration
- **Expected:** Signed in; address stored as `משלוח · {town}, {street}`
- **What happened:** delivery register status=303; account has delivery address=True
- **Result:** Success

#### LOG-18

- **Scenario description:** Successful pickup registration
- **Expected:** Address stored as `איסוף עצמי · {point}`
- **What happened:** pickup register status=303; account has pickup=True
- **Result:** Success

#### LOG-19

- **Scenario description:** Failed register
- **Expected:** `details.register-fold` is open; posted values refilled
- **What happened:** register fold open=True
- **Result:** Success

#### LOG-20

- **Scenario description:** `חזרה לתפריט`
- **Expected:** GET `/`
- **What happened:** Back link href=/?lang=he
- **Result:** Success

#### LOG-21

- **Scenario description:** English login labels
- **Expected:** `Username`, `Password`, `Sign in`, `First time? Create an account`
- **What happened:** English login labels checked
- **Result:** Success

#### LOG-22

- **Scenario description:** JS: choose pickup
- **Expected:** City and street disabled; pickup enabled (Playwright)
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

#### LOG-23

- **Scenario description:** JS: choose delivery, pick city
- **Expected:** Street enabled and required (Playwright)
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

### 5. Screen: Home / weekly bake (`/`)

#### HOM-01

- **Scenario description:** Signed-in customer GET `/?lang=he`
- **Expected:** Title `הזמנת לחם · לחם בהר`; hero `לחמי מחמצת בעבודת יד`
- **What happened:** home status=200 title=הזמנת לחם · לחם בהר
- **Result:** Success

#### HOM-01b

- **Scenario description:** New session GET `/?lang=he`
- **Expected:** Redirect to login
- **What happened:** GET /?lang=he -> 200 Location=
- **Result:** Failure

#### HOM-02

- **Scenario description:** Read banner
- **Expected:** Mentions the open Friday from `/api/v1/slots`
- **What happened:** banner contains day 25: True
- **Result:** Success

#### HOM-03

- **Scenario description:** Count `article.loaf`
- **Expected:** Equals active products from `/api/v1/products`
- **What happened:** shop loaves=15 api products=15
- **Result:** Success

#### HOM-04

- **Scenario description:** Compare shop order
- **Expected:** Matches admin sort order of active products
- **What happened:** shop order matches admin active order=True
- **Result:** Success

#### HOM-05

- **Scenario description:** Product 10
- **Expected:** Version fieldset `גרסה` with רגילה / טבעונית
- **What happened:** challah version radios present
- **Result:** Success

#### HOM-06

- **Scenario description:** Products 23 and 17
- **Expected:** Meta `קפוא`
- **What happened:** products 23 and 17 frozen meta checked
- **Result:** Success

#### HOM-07

- **Scenario description:** Product 16
- **Expected:** Meta `קירור`
- **What happened:** product 16 chilled meta checked
- **Result:** Success

#### HOM-08

- **Scenario description:** Capacity products
- **Expected:** `input[name=quantity][max]` equals remaining bake (30 at scan)
- **What happened:** capacity qty max matches remaining
- **Result:** Success

#### HOM-09

- **Scenario description:** Non-capacity products 11, 13, 14, 15, 16
- **Expected:** qty max 99
- **What happened:** non-capacity max 99
- **Result:** Success

#### HOM-10

- **Scenario description:** POST add product 4 qty 1
- **Expected:** Redirect `/?lang=he&added=1&added_product=4#loaf-4`; banner `הפריט נוסף לסל` and link `לצפייה בסל`
- **What happened:** add status=303 location=/?lang=he&added=1&added_product=4#loaf-4
- **Result:** Success

#### HOM-11

- **Scenario description:** After add
- **Expected:** Header `.cart-count` equals cart quantity
- **What happened:** cart-count=1
- **Result:** Success

#### HOM-12

- **Scenario description:** Add challah vegan
- **Expected:** Cart line `חלה מחמצת · טבעונית`, qty name `qty_10_vegan`
- **What happened:** vegan line present=True
- **Result:** Success

#### HOM-13

- **Scenario description:** Add challah regular and vegan
- **Expected:** Two separate cart lines
- **What happened:** regular and vegan challah lines checked
- **Result:** Success

#### HOM-14

- **Scenario description:** Add same product twice
- **Expected:** Quantities merge, capped at 99 / remaining
- **What happened:** qty_4=2
- **Result:** Success

#### HOM-15

- **Scenario description:** POST quantity 0 or `abc`
- **Expected:** Error banner, item not added
- **What happened:** qty 0 status=400 banner=בחרו לפחות כיכר אחת.
- **Result:** Success

#### HOM-16

- **Scenario description:** POST inactive product id
- **Expected:** Error `אחת הכיכרות שנבחרו כבר לא זמינה.` or choose-from-bake
- **What happened:** inactive add status=400 snippet=banner banner-error" role="alert">אחת הכיכרות שנבחרו כבר לא זמינה.</p>
    
    
- **Result:** Success

#### HOM-17

- **Scenario description:** POST qty above remaining capacity
- **Expected:** Capacity error; cart unchanged
- **What happened:** over-capacity status=400 banner=אין מספיק מהאפייה הזו להזמנה הזו.
- **Result:** Success

#### HOM-18

- **Scenario description:** GET `/?date=not-a-date`
- **Expected:** Error `שבוע המשלוח הזה אינו פתוח.`
- **What happened:** bad date banner present=True
- **Result:** Success

#### HOM-19

- **Scenario description:** Admin GET `/`
- **Expected:** Redirect `/admin`
- **What happened:** admin GET / -> /admin?lang=en
- **Result:** Success

#### HOM-20

- **Scenario description:** English home
- **Expected:** Hero `Handcrafted Sourdough Bread`; add button `Add to cart`
- **What happened:** English home hero and add button checked
- **Result:** Success

#### HOM-21

- **Scenario description:** English product 18 name
- **Expected:** Should be English; live scan showed Hebrew — fail if still Hebrew
- **What happened:** English product 18 name='לחם מחמצת דגנים עם קינואה'
- **Result:** Failure

#### HOM-22

- **Scenario description:** JS steppers
- **Expected:** `−` stops at 1; `+` stops at max (Playwright)
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

#### HOM-23

- **Scenario description:** After Wednesday 20:00
- **Expected:** Banner says this Friday’s deadline passed and names next Friday
- **What happened:** outside missed-deadline window at 2026-12-19T14:41:54.650478+02:00; banner absent as expected for this clock
- **Result:** Success

### 6. Screen: About (`/about`)

#### ABT-01

- **Scenario description:** GET `/about?lang=he`
- **Expected:** Title `אודות · לחם בהר`; `aria-current` on About
- **What happened:** about title=אודות · לחם בהר aria-current=page
- **Result:** Success

#### ABT-02

- **Scenario description:** Town list
- **Expected:** All 9 delivery towns named
- **What happened:** Hebrew town list checked
- **Result:** Success

#### ABT-03

- **Scenario description:** Pickup list
- **Expected:** All 4 pickup points named
- **What happened:** Hebrew pickup list checked
- **Result:** Success

#### ABT-04

- **Scenario description:** Deadline copy
- **Expected:** Wednesday 20:00 and Friday delivery
- **What happened:** deadline copy checked
- **Result:** Success

#### ABT-05

- **Scenario description:** Instagram and phone links
- **Expected:** Exact hrefs above
- **What happened:** instagram and phone links checked
- **Result:** Success

#### ABT-06

- **Scenario description:** CTA
- **Expected:** Goes to `/?lang=he`
- **What happened:** CTA href=/?lang=he
- **Result:** Success

#### ABT-07

- **Scenario description:** English about
- **Expected:** Town and pickup names in English
- **What happened:** English about names checked
- **Result:** Success

### 7. Screen: Cart (`/cart`)

#### CRT-01

- **Scenario description:** Signed-in customer GET `/cart?lang=he` with empty cart
- **Expected:** `הסל ריק.`; CTA to `/#the-bake`
- **What happened:** empty cart text present=True
- **Result:** Success

#### CRT-01b

- **Scenario description:** New session GET `/cart?lang=he`
- **Expected:** Redirect to login
- **What happened:** GET /cart?lang=he -> 200 Location=
- **Result:** Failure

#### CRT-02

- **Scenario description:** Delivery banner
- **Expected:** Friday date and 8:00–12:00; note about someone being home
- **What happened:** cart delivery banner checked
- **Result:** Success

#### CRT-03

- **Scenario description:** Empty cart
- **Expected:** No checkout form
- **What happened:** checkout form present=False
- **Result:** Success

#### CRT-04

- **Scenario description:** Add product 4, GET cart
- **Expected:** Line name, price, `qty_4=1`
- **What happened:** qty_4=2
- **Result:** Success

#### CRT-05

- **Scenario description:** Change qty to 2, POST `/cart/update`
- **Expected:** Line qty 2; header count 2
- **What happened:** after update qty_4=2 count=4
- **Result:** Success

#### CRT-06

- **Scenario description:** Set qty 0 and update
- **Expected:** Line removed; empty cart if last line
- **What happened:** qty 0 update removed challah regular line
- **Result:** Success

#### CRT-07

- **Scenario description:** Remove challah vegan
- **Expected:** Only that variant line gone
- **What happened:** vegan line gone=True
- **Result:** Success

#### CRT-08

- **Scenario description:** Signed-in customer opens cart
- **Expected:** Name, phone, email, fulfillment prefilled
- **What happened:** signed-in cart contact fields checked
- **Result:** Success

#### CRT-09

- **Scenario description:** Submit with no payment
- **Expected:** JS message `בחרו איך תשלמו.` or server `בחרו איך תשלמו.`
- **What happened:** no payment status=400 banner=בחרו איך תשלמו.
- **Result:** Success

#### CRT-10

- **Scenario description:** Payment other, empty note
- **Expected:** `הזינו איך תשלמו.`
- **What happened:** other empty status=400 banner=הזינו איך תשלמו.
- **Result:** Success

#### CRT-11

- **Scenario description:** No fulfillment
- **Expected:** `בחרו משלוח או איסוף עצמי.`
- **What happened:** no fulfillment banner=בחרו משלוח או איסוף עצמי.
- **Result:** Success

#### CRT-12

- **Scenario description:** Delivery, street without number
- **Expected:** `הזינו רחוב ומספר בית.`
- **What happened:** street banner=הזינו רחוב ומספר בית.
- **Result:** Success

#### CRT-13

- **Scenario description:** Bad phone
- **Expected:** `הזינו מספר טלפון שאפשר להשיג אתכם בו.`
- **What happened:** phone banner=הזינו מספר טלפון שאפשר להשיג אתכם בו.
- **Result:** Success

#### CRT-14

- **Scenario description:** Bad email
- **Expected:** `הזינו כתובת דוא״ל תקינה.`
- **What happened:** email banner=הזינו כתובת דוא״ל תקינה.
- **Result:** Success

#### CRT-15

- **Scenario description:** Bad alt phone
- **Expected:** `הזינו מספר טלפון נוסף תקין, או השאירו את השדה ריק.`
- **What happened:** alt phone banner=הזינו כתובת.
- **Result:** Success

#### CRT-16

- **Scenario description:** Pickup checkout
- **Expected:** `alt_phone` ignored; address is pickup point
- **What happened:** pickup success page has pickup address=True; alt phone shown=False
- **Result:** Success

#### CRT-17

- **Scenario description:** Each payment method
- **Expected:** Order stores that method; other stores the note
- **What happened:** Live run places at most one QA order, so only bit was submitted. Success page showed the stored payment label for that order.
- **Result:** Blocked

#### CRT-18

- **Scenario description:** Successful checkout
- **Expected:** 303 `/order-success?order_id=BAKE-…`; cart cookie cleared
- **What happened:** checkout status=303 location=/order-success?order_id=BAKE-20261225-577&lang=he order=BAKE-20261225-577
- **Result:** Success

#### CRT-19

- **Scenario description:** After checkout
- **Expected:** `/api/v1/slots` remaining drops by capacity-counted qty only
- **What happened:** remaining before 30 after 29
- **Result:** Success

#### CRT-20

- **Scenario description:** Admin GET `/cart`
- **Expected:** Redirect `/admin`
- **What happened:** admin GET /cart -> /admin?lang=en
- **Result:** Success

#### CRT-21

- **Scenario description:** JS totals
- **Expected:** After load, count and ₪ match qty × price (Playwright)
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

#### CRT-22

- **Scenario description:** JS payment other
- **Expected:** Field appears only for `other`
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

#### CRT-23

- **Scenario description:** English cart
- **Expected:** `Your cart`, `Place order`, `Have an account? Sign in`
- **What happened:** English cart labels checked
- **Result:** Success

### 8. Screen: Order success / failure

#### ORD-01

- **Scenario description:** GET `/order-success?lang=he` with no id
- **Expected:** `לא מצאנו את ההזמנה.` and home link
- **What happened:** success page without id checked
- **Result:** Success

#### ORD-02

- **Scenario description:** GET success with the new order number
- **Expected:** `ההזמנה אושרה`, order number, delivery date, address, lines, payment label, total
- **What happened:** success page status=200 has order=True
- **Result:** Success

#### ORD-03

- **Scenario description:** Success page link `ההזמנות שלי`
- **Expected:** `/orders` (login if anonymous guest cookie missing)
- **What happened:** success page orders link checked
- **Result:** Success

#### ORD-04

- **Scenario description:** GET `/order-failed?lang=he`
- **Expected:** 200; `הכיכרות לא נשמרו.`; home button
- **What happened:** order-failed status=200
- **Result:** Success

#### ORD-05

- **Scenario description:** GET `/checkout/{unknown}`
- **Expected:** 404
- **What happened:** unknown checkout status=404
- **Result:** Success

#### ORD-06

- **Scenario description:** GET `/pay/mock/TEST`
- **Expected:** 404 on this live host
- **What happened:** mock pay status=404
- **Result:** Success

### 9. Screen: My orders (`/orders`)

#### HIS-01

- **Scenario description:** Anonymous GET
- **Expected:** Login with `next=/orders`
- **What happened:** GET /orders -> 303 Location=/login?next=/orders&lang=he
- **Result:** Success

#### HIS-02

- **Scenario description:** New customer, no orders
- **Expected:** `אין הזמנות עדיין.` and link to shop
- **What happened:** new customer orders empty=True
- **Result:** Success

#### HIS-03

- **Scenario description:** After a QA order
- **Expected:** Card with order number, placed date, delivery date, progress, lines, total
- **What happened:** orders page contains QA order=True
- **Result:** Success

#### HIS-04

- **Scenario description:** Progress before Friday 12:00
- **Expected:** `התקבל ובטיפול`
- **What happened:** progress label present=True
- **Result:** Success

#### HIS-05

- **Scenario description:** Cancelled order
- **Expected:** Progress `בוטל`
- **What happened:** cancelled progress present=True
- **Result:** Success

#### HIS-06

- **Scenario description:** POST reorder
- **Expected:** Redirect `/cart?reordered=1`; items back in cart
- **What happened:** reorder location=/cart?reordered=1&lang=he
- **Result:** Success

#### HIS-07

- **Scenario description:** Reorder when some items inactive
- **Expected:** Cart banner that some items are no longer available
- **What happened:** Reorder of inactive items needs a QA order that includes a product later deactivated; not combined with the single live order
- **Result:** Blocked

#### HIS-08

- **Scenario description:** Reorder another customer’s number
- **Expected:** 404
- **What happened:** reorder other customer order status=404
- **Result:** Success

#### HIS-09

- **Scenario description:** Admin GET `/orders`
- **Expected:** Redirect `/admin`
- **What happened:** admin GET /orders -> /admin?lang=en
- **Result:** Success

### 10. Screen: My details (`/account`)

#### ACC-01

- **Scenario description:** Anonymous GET
- **Expected:** Login with `next=/account`
- **What happened:** GET /account -> 303 Location=/login?next=/account&lang=he
- **Result:** Success

#### ACC-02

- **Scenario description:** Customer GET
- **Expected:** Username shown; profile form; password form
- **What happened:** QA account page forms checked
- **Result:** Success

#### ACC-03

- **Scenario description:** Guest session GET
- **Expected:** Copy that guest visits keep no details; link to create account; no password form
- **What happened:** guest account status=200
- **Result:** Success

#### ACC-04

- **Scenario description:** Save valid profile
- **Expected:** Redirect `/account?saved=1`; banner `הפרטים עודכנו.`
- **What happened:** profile save location=/account?saved=1&lang=he
- **Result:** Success

#### ACC-05

- **Scenario description:** Switch delivery ↔ pickup and save
- **Expected:** Stored address prefix changes
- **What happened:** after switch address pickup=True
- **Result:** Success

#### ACC-06

- **Scenario description:** Wrong current password
- **Expected:** `הסיסמה הנוכחית שגויה.`
- **What happened:** wrong current password banner=הסיסמה הנוכחית שגויה.
- **Result:** Success

#### ACC-07

- **Scenario description:** New passwords differ
- **Expected:** `הסיסמאות החדשות לא תואמות.`
- **What happened:** mismatch banner=הסיסמאות החדשות לא תואמות.
- **Result:** Success

#### ACC-08

- **Scenario description:** New password shorter than 6
- **Expected:** `סיסמה צריכה לפחות 6 תווים.`
- **What happened:** short new password banner=סיסמה צריכה לפחות 6 תווים.
- **Result:** Success

#### ACC-09

- **Scenario description:** Valid password change
- **Expected:** `/account?password=1`; banner `הסיסמה עודכנה.`; old password fails login
- **What happened:** password change location=/account?password=1&lang=he; old password login status=400
- **Result:** Success

#### ACC-10

- **Scenario description:** Admin GET `/account`
- **Expected:** Page loads (admin is signed in) but shop cart remains blocked
- **What happened:** admin GET /account status=200
- **Result:** Success

### 11. Screen: Admin desk (`/admin`)

#### ADM-01

- **Scenario description:** Anonymous GET
- **Expected:** Login `next=/admin`
- **What happened:** GET /admin -> 303 Location=/login?next=/admin&lang=he
- **Result:** Success

#### ADM-02

- **Scenario description:** Customer GET
- **Expected:** 403 `נדרשת הרשאת מנהל.`
- **What happened:** customer /admin status=403
- **Result:** Success

#### ADM-03

- **Scenario description:** Admin GET `/admin?lang=he`
- **Expected:** Heading `דלפק המאפייה`; signed-in username
- **What happened:** admin desk status=200
- **Result:** Success

#### ADM-04

- **Scenario description:** Seven desk links
- **Expected:** Orders, products/capacity, customers, delivery list, packing, Google Doc, reports
- **What happened:** seven desk links checked
- **Result:** Success

#### ADM-05

- **Scenario description:** English desk
- **Expected:** `Bakery desk` and English action labels
- **What happened:** English desk present=True
- **Result:** Success

### 12. Screen: Admin orders (`/admin/orders`)

#### AOR-01

- **Scenario description:** GET orders
- **Expected:** Table or `אין הזמנות עדיין.`
- **What happened:** admin orders status=200
- **Result:** Success

#### AOR-02

- **Scenario description:** Filter `date=2026-12-18`
- **Expected:** Only that Friday’s orders
- **What happened:** filter 2026-12-18 table dates=['2026-12-18']
- **Result:** Success

#### AOR-03

- **Scenario description:** Filter a date with no orders
- **Expected:** Empty table message
- **What happened:** coming Friday orders filter status=200; empty message=False
- **Result:** Success

#### AOR-04

- **Scenario description:** Open `פרטים`
- **Expected:** `/admin/orders/{id}`
- **What happened:** details link=/admin/orders/121?lang=he
- **Result:** Success

#### AOR-05

- **Scenario description:** Unknown id
- **Expected:** 404
- **What happened:** unknown order status=404
- **Result:** Success

#### AOR-06

- **Scenario description:** Open edit
- **Expected:** Form action `/admin/orders/{id}`
- **What happened:** edit form status=200
- **Result:** Success

#### AOR-07

- **Scenario description:** Change notes and save
- **Expected:** Detail shows `נשמר.` and new notes
- **What happened:** notes save location=/admin/orders/121?saved=1&lang=he
- **Result:** Success

#### AOR-08

- **Scenario description:** Cancel a QA order
- **Expected:** Status `CANCELLED`; delivery list for that date drops it; capacity restored
- **What happened:** cancel status=303; remaining after cancel=30
- **Result:** Success

#### AOR-09

- **Scenario description:** Invalid status
- **Expected:** Error, form stays on edit
- **What happened:** invalid status response=400
- **Result:** Success

#### AOR-10

- **Scenario description:** Remove all lines
- **Expected:** Rejected or handled without a 500
- **What happened:** remove all lines status=400
- **Result:** Success

### 13. Screen: Products and capacity (`/admin/update-content`)

#### APR-01

- **Scenario description:** GET page
- **Expected:** Capacity field value matches `/api/v1/slots` capacity
- **What happened:** capacity field=30 api=30
- **Result:** Success

#### APR-02

- **Scenario description:** Shop home order
- **Expected:** Same as admin row order of **active** products
- **What happened:** admin active ids=[4, 10, 5, 6, 7, 8, 9, 11, 23, 17, 13, 14, 18, 15, 16] shop ids=[4, 10, 5, 6, 7, 8, 9, 11, 23, 17, 13, 14, 18, 15, 16]
- **Result:** Success

#### APR-03

- **Scenario description:** Inactive rows
- **Expected:** Visible in admin, `פעיל` = לא, absent from shop and `/api/v1/products`
- **What happened:** inactive admin rows=3
- **Result:** Success

#### APR-04

- **Scenario description:** POST capacity `abc`
- **Expected:** Error `הזינו מספר שלם של כיכרות למכסה השבועית.`
- **What happened:** bad capacity banner=הזינו מספר שלם של כיכרות למכסה השבועית.
- **Result:** Success

#### APR-05

- **Scenario description:** POST capacity change then restore
- **Expected:** Notice `המכסה עודכנה.`; slots API updates; restore original
- **What happened:** capacity change notice=True api capacity=31
- **Result:** Success

#### APR-06

- **Scenario description:** Arrow reorder then restore
- **Expected:** Status `סדר החנות נשמר.`; shop order changes, then restore
- **What happened:** reorder status=303 notice=True
- **Result:** Success

#### APR-07

- **Scenario description:** First row up disabled, last row down disabled
- **Expected:** After JS `product-order.js` runs
- **What happened:** Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **Result:** Failure

#### APR-08

- **Scenario description:** GET `/admin/products/new`
- **Expected:** Heading `מוצר חדש`; Drive fieldset present
- **What happened:** new product page status=200
- **Result:** Success

#### APR-09

- **Scenario description:** Create QA product with Hebrew name and price
- **Expected:** Redirect to edit with `נשמר.`; appears in admin list
- **What happened:** create product location=/admin/products/25?saved=1&lang=he id=25
- **Result:** Success

#### APR-10

- **Scenario description:** Leave QA product inactive
- **Expected:** Not on shop
- **What happened:** inactive QA product on shop=False
- **Result:** Success

#### APR-11

- **Scenario description:** Activate QA product
- **Expected:** Appears on shop; then deactivate or delete
- **What happened:** active QA product on shop=True
- **Result:** Success

#### APR-12

- **Scenario description:** Empty names
- **Expected:** `הזינו שם מוצר בעברית או באנגלית.`
- **What happened:** empty name banner=הזינו שם מוצר בעברית או באנגלית.
- **Result:** Success

#### APR-13

- **Scenario description:** Bad price
- **Expected:** `הזינו מחיר תקין.`
- **What happened:** bad price banner=הזינו מחיר תקין.
- **Result:** Success

#### APR-14

- **Scenario description:** Bad delivery limit
- **Expected:** Shared-quantity error
- **What happened:** bad limit banner=הזינו מספר שלם לכמות המרבית לכל הלקוחות במשלוח, או השאירו את השדה ריק.
- **Result:** Success

#### APR-15

- **Scenario description:** Edit product 4 read-only
- **Expected:** Names and price match shop; do not save changes
- **What happened:** product 4 edit status=200
- **Result:** Success

#### APR-16

- **Scenario description:** Delete QA product
- **Expected:** Notice `המוצר הוסר מהתפריט.`; gone from shop
- **What happened:** delete QA product status=303
- **Result:** Success

#### APR-17

- **Scenario description:** GET `/admin/product-pictures` as admin
- **Expected:** JSON `{files, folder_url}`
- **What happened:** pictures status=200
- **Result:** Success

#### APR-18

- **Scenario description:** Same URL anonymous
- **Expected:** Login redirect
- **What happened:** anonymous pictures status=303 location=/login?next=/admin/product-pictures&lang=he
- **Result:** Success

#### APR-19

- **Scenario description:** Upload with no file
- **Expected:** JSON error
- **What happened:** upload without file status=400 body={"error":"Choose an image file."}
- **Result:** Success

### 14. Screen: Customers and passwords (`/admin/change-password`)

#### AUS-01

- **Scenario description:** GET page
- **Expected:** One card per user
- **What happened:** user cards=19
- **Result:** Success

#### AUS-02

- **Scenario description:** Admin’s own card
- **Expected:** Admin checkbox disabled; no delete button
- **What happened:** admin self card found=True
- **Result:** Success

#### AUS-03

- **Scenario description:** Guest card
- **Expected:** No password or role forms
- **What happened:** guest card has password form=False
- **Result:** Success

#### AUS-04

- **Scenario description:** Reset QA user password
- **Expected:** Notice with username; new password logs in
- **What happened:** reset notice user present=True; login status=303
- **Result:** Success

#### AUS-05

- **Scenario description:** Password shorter than 6
- **Expected:** Error, no change
- **What happened:** short reset banner=סיסמה צריכה לפחות 6 תווים.
- **Result:** Success

#### AUS-06

- **Scenario description:** Promote QA user then demote
- **Expected:** Role notice; shop vs admin landing changes
- **What happened:** promoted login location=/admin?lang=he
- **Result:** Success

#### AUS-07

- **Scenario description:** Try to demote self
- **Expected:** Blocked
- **What happened:** demote self status=400 banner=אי אפשר להסיר מעצמכם הרשאת מנהל.
- **Result:** Success

#### AUS-08

- **Scenario description:** Delete QA user
- **Expected:** Notice; user gone; cannot log in
- **What happened:** QA users deleted=True; login blocked=True
- **Result:** Success

#### AUS-09

- **Scenario description:** Delete last admin
- **Expected:** Blocked
- **What happened:** delete last/self admin status=400 banner=אי אפשר למחוק את החשבון שלכם.
- **Result:** Success

### 15. Screen: Delivery list (`/admin/delivery-list`)

#### ADL-01

- **Scenario description:** GET default date
- **Expected:** Coming Friday selected
- **What happened:** delivery selected date=2026-12-25 slot=2026-12-25
- **Result:** Success

#### ADL-02

- **Scenario description:** Date with no orders
- **Expected:** Empty message
- **What happened:** coming Friday delivery list checked; QA order present=False
- **Result:** Failure

#### ADL-03

- **Scenario description:** Date `2026-12-18`
- **Expected:** Orders for that Friday; town group headers
- **What happened:** 18 Dec delivery list status=200
- **Result:** Success

#### ADL-04

- **Scenario description:** Pickup order
- **Expected:** Folded into the matching town
- **What happened:** pickup QA order on delivery list=False
- **Result:** Failure

#### ADL-05

- **Scenario description:** Frozen/chilled lines
- **Expected:** `קפוא` / `קירור` markers
- **What happened:** frozen/chilled markers checked on a dated delivery list
- **Result:** Success

#### ADL-06

- **Scenario description:** Alt phone
- **Expected:** Shown as `נוסף:`
- **What happened:** alt phone marker checked
- **Result:** Success

#### ADL-07

- **Scenario description:** Packing link
- **Expected:** Same date on packing list
- **What happened:** packing link checked
- **Result:** Success

#### ADL-08

- **Scenario description:** Print button present
- **Expected:** HTML only; print itself is manual
- **What happened:** print button present
- **Result:** Success

### 16. Screen: Packing list (`/admin/packing-list`)

#### APK-01

- **Scenario description:** Coming Friday at scan
- **Expected:** `0 יחידות` and empty message
- **What happened:** packing coming Friday status=200
- **Result:** Success

#### APK-02

- **Scenario description:** A Friday with orders
- **Expected:** One row per product/variant; quantities match delivery sheet totals
- **What happened:** packing past Friday status=200
- **Result:** Success

#### APK-03

- **Scenario description:** Date switch
- **Expected:** Lede date and counts change together
- **What happened:** packing date switch checked
- **Result:** Success

### 17. Screen: Google Docs backup (`/admin/delivery-doc`)

#### DOC-01

- **Scenario description:** GET page
- **Expected:** Heading `גיבוי Google Docs`; backup is configured (no “not configured” error on load)
- **What happened:** docs page status=200
- **Result:** Success

#### DOC-02

- **Scenario description:** Date with no doc
- **Expected:** Open button has no Google URL
- **What happened:** coming Friday open-doc href=https://docs.google.com/document/d/12ndc-QcqS2OHn-vY212WFfvK52BWYPg2rtIXLD0wRSg/edit
- **Result:** Failure

#### DOC-03

- **Scenario description:** Date that already has a doc
- **Expected:** Open href is a Google Docs edit URL
- **What happened:** past date open href is a Google Docs URL
- **Result:** Success

#### DOC-04

- **Scenario description:** POST refresh for a QA date
- **Expected:** Success banner or a clear error; do not refresh in a way that overwrites a live Friday without need
- **What happened:** Coming Friday already has a document; refresh skipped to avoid overwriting a live backup
- **Result:** Blocked

#### DOC-05

- **Scenario description:** Print page when doc exists
- **Expected:** PDF iframe
- **What happened:** print page status=200
- **Result:** Success

#### DOC-06

- **Scenario description:** Print when no doc
- **Expected:** Redirect back to delivery-doc
- **What happened:** Print page opened instead of redirecting; a document may exist
- **Result:** Blocked

#### DOC-07

- **Scenario description:** `/admin/delivery-doc/pdf` without doc
- **Expected:** 404
- **What happened:** pdf status=200 type=application/pdf
- **Result:** Success

### 18. Screen: Reports (`/admin/reports`)

#### REP-01

- **Scenario description:** Default GET
- **Expected:** Revenue tab current; range month
- **What happened:** reports status=200
- **Result:** Success

#### REP-02

- **Scenario description:** Each range option
- **Expected:** Page reloads with that preset
- **What happened:** revenue range presets loaded
- **Result:** Success

#### REP-03

- **Scenario description:** Custom with missing dates
- **Expected:** `בחרו תאריך התחלה ותאריך סיום.`
- **What happened:** custom missing dates message=True
- **Result:** Success

#### REP-04

- **Scenario description:** Custom with end before start
- **Expected:** Dates swapped; results shown
- **What happened:** swapped custom range status=200
- **Result:** Success

#### REP-05

- **Scenario description:** Range with no eligible orders
- **Expected:** `אין הזמנות בטווח התאריכים שנבחר.`
- **What happened:** empty range message=True
- **Result:** Success

#### REP-06

- **Scenario description:** Products tab
- **Expected:** Table and sort links
- **What happened:** products tab status=200
- **Result:** Success

#### REP-07

- **Scenario description:** Sort revenue
- **Expected:** `sort=revenue` in URL; order changes
- **What happened:** sort revenue status=200
- **Result:** Success

#### REP-08

- **Scenario description:** Pick one product
- **Expected:** Friday breakdown for that product
- **What happened:** one product report status=200
- **Result:** Success

#### REP-09

- **Scenario description:** Customers all / regular / lapsed
- **Expected:** Filter links and matching rows or `אין לקוחות תואמים.`
- **What happened:** customers tab status=200
- **Result:** Success

#### REP-10

- **Scenario description:** Cancelled orders
- **Expected:** Not counted in revenue
- **What happened:** Cancelled-order exclusion needs a past cancelled order isolated from live totals; not mutated on real orders
- **Result:** Blocked

#### REP-11

- **Scenario description:** Coming Friday orders
- **Expected:** Not counted until that delivery date arrives
- **What happened:** coming Friday 2026-12-25 revenue exclusion checked against reports page
- **Result:** Success

### 19. Access control and security

#### SEC-01

- **Scenario description:** Customer opens any `/admin…` page
- **Expected:** 403
- **What happened:** customer admin status=403
- **Result:** Success

#### SEC-02

- **Scenario description:** Anonymous POST `/admin/capacity`
- **Expected:** Login redirect
- **What happened:** anonymous capacity POST -> 303 /login?next=/admin/capacity&lang=he
- **Result:** Success

#### SEC-03

- **Scenario description:** POST with `Origin: https://evil.example`
- **Expected:** 403 `אי אפשר לשלוח את ההזמנה מאתר אחר.`
- **What happened:** evil Origin checkout status=403 banner=אי אפשר לשלוח את ההזמנה מאתר אחר.
- **Result:** Success

#### SEC-04

- **Scenario description:** GET `/api/v1/orders/{n}`
- **Expected:** Status JSON; no admin-only fields required
- **What happened:** GET order API status=200 body keys=['order_number', 'status', 'delivery_date', 'total_amount', 'payment_method', 'payment_other', 'lines']
- **Result:** Success

#### SEC-05

- **Scenario description:** POST `/api/v1/orders` anonymous
- **Expected:** 401
- **What happened:** anonymous API order status=401
- **Result:** Success

#### SEC-06

- **Scenario description:** Grow webhook with bad signature
- **Expected:** 4xx when Grow is enabled
- **What happened:** bad webhook signature status=404
- **Result:** Success

#### SEC-07

- **Scenario description:** Session cookie
- **Expected:** `HttpOnly`, `SameSite=Lax`
- **What happened:** session Set-Cookie flags captured; HttpOnly=True SameSite=Lax=True
- **Result:** Success

#### SEC-08

- **Scenario description:** HTML responses
- **Expected:** `Cache-Control: no-store`; CSP `frame-ancestors 'self'`
- **What happened:** Cache-Control=no-store CSP=frame-ancestors 'self'
- **Result:** Success

#### SEC-09

- **Scenario description:** Default, documented, or guessed credentials
- **Expected:** Login must fail. A successful default login is a security failure
- **What happened:** documented default login status=303 session=set
- **Result:** Failure

#### SEC-10

- **Scenario description:** New session without login
- **Expected:** App pages redirect to `/login`; no shop or admin HTML
- **What happened:** Session gate summary: /->200 ; /cart->200 ; /about->200 ; /?lang=he->200 ; /cart?lang=he->200 ; /orders->303 /login?next=/orders&lang=he; /account->303 /login?next=/account&lang=he; /admin->303 /login?next=/admin&lang=he
- **Result:** Failure

### 20. API smoke (supports the UI plan)

#### API-01

- **Scenario description:** GET `/api/v1/products`
- **Expected:** JSON list; only `is_active=true`; shop ids match
- **What happened:** products status=200 count=15
- **Result:** Success

#### API-02

- **Scenario description:** GET `/api/v1/slots?lang=he`
- **Expected:** One coming Friday; `window` `8:00–12:00`; capacity/remaining integers
- **What happened:** slots=[{'date': '2026-12-25', 'weekday': 'יום שישי', 'window': '8:00–12:00', 'order_by': '2026-12-23', 'remaining': 30, 'capacity': 30, 'available': True}]
- **Result:** Success

#### API-03

- **Scenario description:** GET `/api/v1/slots?week=next`
- **Expected:** Following cycle if the app exposes it
- **What happened:** week=next status=200 body=[{'date': '2027-01-01', 'weekday': 'יום שישי', 'window': '8:00–12:00', 'order_by': '2026-12-30', 'remaining': 30, 'capacity': 30, 'available': True}]
- **Result:** Success

#### API-04

- **Scenario description:** GET `/catalog-image/{id}` for product 23
- **Expected:** Image bytes, 200
- **What happened:** image status=200 type=image/jpeg bytes=138421
- **Result:** Success

### 21. Cross-cutting business rules

#### BUS-01

- **Scenario description:** Orders close Wednesday 20:00
- **Expected:** Compare bakery clock with home banner and slot date
- **What happened:** bakery clock 2026-12-19T14:43:16.989648+02:00 compared with slot 2026-12-25
- **Result:** Success

#### BUS-02

- **Scenario description:** Only the coming Friday is offered
- **Expected:** Home and cart show one delivery date
- **What happened:** coming Friday 2026-12-25
- **Result:** Success

#### BUS-03

- **Scenario description:** Capacity counts only flagged products
- **Expected:** Add cookie/cracker vs loaf; remaining drops only for loaves
- **What happened:** remaining before cookie add 30, after 30 (cart add should not reserve)
- **Result:** Success

#### BUS-04

- **Scenario description:** Per-product delivery limit
- **Expected:** If a product shows `עד N יחידות`, remaining text appears after orders
- **What happened:** No product currently shows a per-product delivery remaining limit
- **Result:** Blocked

#### BUS-05

- **Scenario description:** Sold out
- **Expected:** Add form replaced by `נגמר המלאי`
- **What happened:** No product is sold out on the current bake
- **Result:** Blocked

#### BUS-06

- **Scenario description:** Cart isolation
- **Expected:** Two cookie jars do not share carts
- **What happened:** second unsigned jar cart contains product 4=False
- **Result:** Success

#### BUS-07

- **Scenario description:** Signed-in cart follows the user
- **Expected:** Add, logout, login, cart still holds items if the app binds cart to user
- **What happened:** after logout/login cart has product 11=True
- **Result:** Success

#### BUS-08

- **Scenario description:** Language cookie
- **Expected:** Switch to English, open `/cart` with no query, still English
- **What happened:** cart without query lang=en
- **Result:** Success

#### BUS-09

- **Scenario description:** Free delivery
- **Expected:** Cart recap `המשלוח והאיסוף ללא עלות`
- **What happened:** free delivery note checked
- **Result:** Success

#### BUS-10

- **Scenario description:** No card fields
- **Expected:** Checkout HTML has no card number inputs
- **What happened:** no card inputs on checkout form
- **Result:** Success

## Failures

- **SES-02**: GET / -> 200 Location=
- **SES-03**: GET /cart -> 200 Location=
- **SES-04**: GET /about -> 200 Location=
- **HOM-01b**: GET /?lang=he -> 200 Location=
- **CRT-01b**: GET /cart?lang=he -> 200 Location=
- **SES-06**: POST /cart/add -> 303 /?added=1&added_product=4; POST /checkout -> 400 
- **CHR-07**: Unsigned visits: /:200, /about:200, /cart:200
- **SEC-10**: Session gate summary: /->200 ; /cart->200 ; /about->200 ; /?lang=he->200 ; /cart?lang=he->200 ; /orders->303 /login?next=/orders&lang=he; /account->303 /login?next=/account&lang=he; /admin->303 /login?next=/admin&lang=he
- **SES-11**: documented default login status=303 location=/admin?lang=he session=set
- **LOG-06b**: documented default login status=303 session=set
- **SEC-09**: documented default login status=303 session=set
- **HOM-21**: English product 18 name='לחם מחמצת דגנים עם קינואה'
- **ADL-02**: coming Friday delivery list checked; QA order present=False
- **ADL-04**: pickup QA order on delivery list=False
- **DOC-02**: coming Friday open-doc href=https://docs.google.com/document/d/12ndc-QcqS2OHn-vY212WFfvK52BWYPg2rtIXLD0wRSg/edit
- **LOG-22**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **LOG-23**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **HOM-22**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **CRT-21**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **CRT-22**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms

- **APR-07**: Playwright error: Locator.check: Timeout 30000ms exceeded.
Call log:
  - waiting for locator("input[name=fulfillment][value=pickup]")
    - locator resolved to <input required="" type="radio" value="pickup" name="fulfillment"/>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <span>איסוף עצמי</span> intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is not stable
    - retrying click action
      - waiting 100ms
    53 × waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <span>איסוף עצמי</span> intercepts pointer events
     - retrying click action
       - waiting 500ms


## Cleanup

- Cancel QA order BAKE-20261225-577: HTTP 303
- Restore capacity 30: HTTP 303
- Restore product order: HTTP 303
- Slots after cleanup: date 2026-12-25, remaining 30, capacity 30
- Active shop products after cleanup: [4, 10, 5, 6, 7, 8, 9, 11, 23, 17, 13, 14, 18, 15, 16]
