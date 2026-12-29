"""Deterministic language, intent and value reading for English, Hindi, Tamil, Hinglish and Tanglish.

This is a bounded cue-word reader, not a translator. The original wording is never altered, every
result carries exact UTF-16 offsets into it, and every result needs human confirmation.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from app.services.verifier import to_utf16

_TAMIL = re.compile(r"[\u0B80-\u0BFF]")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_TANGLISH = re.compile(
    r"\b(?:venum|venam|venda|vendam|vendaam|pannunga|panunga|pannanum|pannalam|pannidunga|irukkanum|irukanum|irukkalam|"
    r"irundha|iruntha|illa|illai|kudunga|sollunga|solren|mudinja|mudincha|podunga|aakkunga|maathunga|mathunga|mathidunga|"
    r"maathidunga|badhila|bathila|pathila|romba|konjam|namma|unga|enga|antha|andha|indha|intha|adhu|athu|ithu|kooda|mattum|"
    r"varaikum|varaikkum|nga|aana|seri|sari|kandippa|thevai|thevaiyilla|serthu|saethu|eduthudunga|irukku|iruku|aagum|venuma|nalaiku|adutha|vaaram|maasam|naal|la)\b",
    re.I,
)
_HINGLISH = re.compile(
    r"\b(?:chahiye|chaiye|nahi|nahin|karo|karna|karni|kardo|kar|dijiye|dena|hai|hain|ho|tha|bhi|aur|lekin|magar|agar|shayad|"
    r"wala|wali|hoga|hogi|karenge|sakte|sakta|sakti|abhi|ab|mein|ke|ki|ka|ko|se|yeh|woh|kya|kyun|accha|theek|thik|"
    r"banao|banana|hatao|hata|badlo|badal|jagah|zarurat|jarurat|rakho|rakhna|hafte|mahine|din|tak|pehle|baad|matlab|haan)\b",
    re.I,
)


def detect_language(text: str) -> str:
    tamil, hindi = bool(_TAMIL.search(text)), bool(_DEVANAGARI.search(text))
    if tamil and hindi:
        return "mixed"
    if tamil:
        return "tamil"
    if hindi:
        return "hindi"
    ta = len(_TANGLISH.findall(text))
    hi = len(_HINGLISH.findall(text))
    if ta and hi:
        return "tanglish" if ta > hi else "hinglish" if hi > ta else "mixed"
    if ta:
        return "tanglish"
    if hi:
        return "hinglish"
    return "english" if re.search(r"[A-Za-z]", text) else "unknown"


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile("|".join(parts), re.I)


# Latin alternatives are word-bounded; Indic-script alternatives are substrings (suffixes attach to stems).
def _w(words: str) -> str:
    return rf"(?<![A-Za-z])(?:{words})(?![A-Za-z])"


CONCEPTS: dict[str, tuple[str, re.Pattern[str]]] = {
    "login": ("login", _rx(_w(r"log[\s-]?in|sign[\s-]?in|authentication|otp|password|accounts?"), "अकाउंट|खाता|கணக்கு|லாகின்|லாக்இன்|உள்நுழை|लॉगिन|लॉग इन")),
    "registration": ("registration", _rx(_w(r"registration|register|sign[\s-]?up"), "பதிவு செய்|रजिस्ट्रेशन|पंजीकरण")),
    "payment": ("payment", _rx(_w(r"payments?|pay|upi|razorpay|stripe|paypal|checkout|gateway|cod|gpay|g-?pay|phonepe|paytm|net ?banking|cash"), "பணம் கட்|जीपे|பேமெண்ட்|பேமென்ட்|பணம் செலுத்|கட்டணம்|भुगतान|पेमेंट")),
    "dashboard": ("admin dashboard", _rx(_w(r"dashboard|admin(?: panel)?"), "டாஷ்போர்டு|டேஷ்போர்டு|அட்மின்|डैशबोर्ड|एडमिन")),
    "catalogue": ("product catalogue", _rx(_w(r"catalog(?:ue)?|products?|inventory"), "பொருட்கள்|கேட்டலாக்|தயாரிப்பு|உற்பத்தி பொருள்|कैटलॉग|उत्पाद|प्रोडक्ट")),
    "cart": ("shopping cart", _rx(_w(r"cart|basket"), "கார்ட்|कार्ट")),
    "search": ("search", _rx(_w(r"search|filters?"), "தேடல்|தேடு|சர்ச்|खोज|सर्च")),
    "contact": ("contact form", _rx(_w(r"contact(?: form| us| page)?|enquiry form|inquiry form"), "தொடர்பு|काॅन्टैक्ट|कॉन्टैक्ट|संपर्क")),
    "report": ("reports", _rx(_w(r"reports?|analytics"), "ரிப்போர்ட்|அறிக்கை|रिपोर्ट")),
    "chat": ("chat", _rx(_w(r"chat(?:bot)?|whatsapp"), "சாட்|அரட்டை|வாட்ஸ்அப்|चैट|व्हाट्सएप")),
    "notification": ("notifications", _rx(_w(r"notifications?|alerts?|sms|email alerts?"), "அறிவிப்பு|நோட்டிஃபிகேஷன்|सूचना|नोटिफिकेशन")),
    "languages": ("language support", _rx(_w(r"languages?|multilingual|bilingual|tamil|hindi|english"), "மொழி|भाषा")),
    "booking": ("booking", _rx(_w(r"bookings?|appointments?|reservations?"), "புக்கிங்|முன்பதிவு|बुकिंग")),
    "pages": ("pages", _rx(_w(r"pages?|pakkam|panne"), "பக்கம்|பக்கங்|பேஜ்|पेज|पन्ने")),
    "budget": ("budget", _rx(_w(r"budget|cost|price|quote|amount|kharcha|selavu"), "பட்ஜெட்|செலவு|விலை|बजट|खर्च|कीमत")),
    "deadline": ("delivery deadline", _rx(_w(r"deadline|delivery|deliver|launch|go[\s-]?live|due date|last date|finish|complete it|timeline"), "காலக்கெடு|டெட்லைன்|டெலிவரி|முடிக்க|डेडलाइन|समय सीमा|डिलीवरी|लॉन्च|तारीख|தேதி")),
    "design": ("design", _rx(_w(r"design|theme|colou?rs?|logo|ui|look"), "டிசைன்|வடிவமைப்பு|நிறம்|कलर|डिज़ाइन|डिजाइन|रंग")),
    "hosting": ("hosting", _rx(_w(r"hosting|domain|server"), "ஹோஸ்டிங்|டொமைன்|होस्टिंग|डोमेन")),
    "reviews": ("customer reviews", _rx(_w(r"reviews?|ratings?|testimonials?"), "ரிவ்யூ|விமர்சன|रिव्यू|समीक्षा")),
    "wishlist": ("wishlist", _rx(_w(r"wish[\s-]?list"), "விஷ்லிஸ்ட்|विशलिस्ट")),
    "blog": ("blog", _rx(_w(r"blog"), "ப்ளாக்|பிளாக்|ब्लॉग")),
    "gallery": ("gallery", _rx(_w(r"gallery|photos?"), "கேலரி|गैलरी|फोटो")),
    "map": ("map", _rx(_w(r"(?:google )?maps?"), "மேப்|வரைபடம்|नक्शा|मैप")),
    "tracking": ("order tracking", _rx(_w(r"track(?:ing)?"), "டிராக்|ट्रैक")),
    "mobile": ("mobile app", _rx(_w(r"mobile app|android|ios"), "மொபைல்|मोबाइल")),
}

_REMOVE = _rx(
    _w(r"remove|drop|no need|not needed|not required|don'?t need|do not need|don'?t want|cancel|exclude|skip|no longer|scrap|take out|leave out|without|nikal ?do|nikaal ?do|thook\w*"),
    _w(r"venam|venaam|venda|vendam|vendaam|thevai ?illa\w*|thevaiyilla|eduthudunga|eduthidunga"),
    _w(r"nahii? chahiye|nahin chahiye|nahi chaiye|hata(?:o| do| dijiye| dena| dein| de)?|mat (?:rakho|rakhna|banao|karo|karna|dalo)|za?rurat nahi|jarurat nahi|rehne do|chh?od (?:do|dijiye)"),
    "வேண்டாம்|வேண்டா(?!வ)|தேவையில்லை|தேவை இல்லை|நீக்க|நீக்கு|எடுத்துவிடு|எடுத்துடுங்க|ரத்து|தூக்கி",
    "नहीं चाहिए|हटा|ज़रूरत नहीं|जरूरत नहीं|मत (?:रख|बना|कर|डाल)|रद्द|रहने द|छोड़ द|निकाल",
)
_MODIFY = _rx(
    _w(r"change[ds]?|instead|replace[ds]?|rather|make (?:it|that)|increase[ds]?|decrease[ds]?|reduce[ds]?|extend(?:ed)?|postpone[ds]?|prepone[ds]?|move[ds]? (?:it )?to|switch(?: to)?|revised?|update[ds]?|not .{1,30} but|make room for"),
    _w(r"illa,? *(?:rs\.? *)?\d[\d,]*k?"),
    _w(r"maathu|maathunga|mathunga|maathidunga|mathidunga|maathanum|mathanum|badhila|bathila|pathila|athigama\w*|kammi\w*"),
    _w(r"badal\w*|badlo|ki jagah|ke badle|bada(?:o| do| dijiye)|badha\w*|ghata\w*|kam kar\w*"),
    _w(r"something be done|alag tarah|maathikalaam|mathikalam|vera maa?dh?iri"),
    "வேற மாதிரி|மாற்ற|மாத்த|மாத்தி|மாற்றி|பதிலாக|பதிலா|அதிகரி|அதிகமா|குறை|உயர்த்த|தள்ளி",
    "बदल|की जगह|के बजाय|के बदले|बढ़ा|घटा|कम कर",
)
_ADD = _rx(
    _w(r"also|add(?:ed|itionally)?|as well|plus|include|new|too|in addition"),
    _w(r"kooda|serthu|saethu|serthunga|sethukonga"),
    _w(r"bhi|jod\w*|add kar\w*"),
    "சேர்|கூடவே|கூட |மேலும்|லயும் |லேயும் |யும் வேண்டும்|உம் வேண்டும்",
    " भी|जोड़|साथ ही",
)
_HEDGE = _rx(
    _w(r"maybe|may be|perhaps|might|could|not sure|if possible|i think|probably|possibly|let me (?:check|confirm)|will (?:confirm|let you know)|thinking|consider(?:ing)?|around|approximately|roughly|or so|tentative|we'?ll see|not decided|yet to decide|hopefully|(?:feels?|looks?) (?:a (?:bit|little) )?off|something be done"),
    _w(r"irukkalam|irukalam|pannalam|mudinja\w*|mudincha\w*|paakalam|pakalam|paarkalam|theriyala|nenaikiren|nenaikaren|solren|sollren|yosikiren|yosichitu|paapom|papom|mudivu|nall?a+ iru[k]+um|pola"),
    _w(r"shayad|ho sake\w*|ho sakta|dekhte hain|dekhenge|dekhte|pata nahi|soch\w*|lagbhag|sakte hain|sakta hai|bata(?:unga|enge|ta hoon)|karib|accha rahega|hold pe|puchna|puchh?na|kuch karna|possible ho|dekh lo"),
    "ஒருவேளை|முடிந்தால்|முடிஞ்சா|பார்க்கலாம்|பாக்கலாம்|இருக்கலாம்|தெரியல|தெரியவில்லை|நினைக்கிறேன்|சொல்கிறேன்|சொல்றேன்|சுமார்|பண்ணலாம்|செய்யலாம்|யோசி|தோணுது|நல்லா இருக்கும்|மோன்னு|மோனு|முடிவு|பண்ணல",
    "शायद|हो सके|हो सकता|देखते हैं|देखेंगे|पता नहीं|सोच|लगभग|करीब|सकते हैं|बताऊंगा|बताएंगे|बताऊँगा|जाएँ|अच्छा रहेगा|पूछना|कुछ करना",
)
_CONDITION = _rx(
    _w(r"if|unless|only if|provided|subject to|depending|depends"),
    _w(r"irundha|iruntha|irundhaa|aana mattum|pochuna|aachuna"),
    _w(r"agar|yadi"),
    "என்றால்|இருந்தால்|பட்சத்தில்|வந்தால்|ஆனால் மட்டும்",
    "अगर|यदि|बशर्ते",
)
# "X not needed, use Y instead" replaces something; it does not only remove it.
_REPLACE = _rx(
    _w(r"instead|replace[ds]?|in place of|badhila|bathila|pathila|ki jagah|ke badle"),
    "பதிலாக|பதிலா", "की जगह|के बजाय|के बदले",
)
_CONFIRM = _rx(
    _w(r"yes|confirm(?:ed|ing)?|as discussed|to clarify|i mean|same as|as before|correct|exactly|that is|i\.e\."),
    _w(r"aamam|aama|haan|matlab|yaani|adhaavadhu"),
    "ஆமாம்|ஆமா|அதாவது|சரிதான்",
    "हाँ|हां|मतलब|यानी|सही है",
)

_MAGNITUDE = {
    "k": 1000, "thousand": 1000, "ஆயிரம்": 1000, "ayiram": 1000, "aayiram": 1000, "हज़ार": 1000, "हजार": 1000,
    "hazaar": 1000, "hazar": 1000, "hajar": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000,
    "லட்சம்": 100000, "latcham": 100000, "लाख": 100000, "crore": 10000000, "கோடி": 10000000, "करोड़": 10000000,
}
_NUMBER = r"(?<![\w.])\d[\d,]*(?:\.\d+)?"
_MAG = "|".join(sorted(map(re.escape, _MAGNITUDE), key=len, reverse=True))
_MONEY = re.compile(
    rf"(?:(?:₹|\$|rs\.?|inr|usd)\s*{_NUMBER}(?:\s*(?:{_MAG})(?![A-Za-z]))?)"
    rf"|(?:{_NUMBER}\s*(?:(?:{_MAG})(?![A-Za-z])\s*(?:rupees?|rs\b|inr|ரூபாய்|रुपये|रुपए|rupaye|rubai)?|(?:rupees?|rs\b|inr|ரூபாய்|रुपये|रुपए|rupaye|rubai)))",
    re.I,
)
_PERIODS = {
    "day": r"days?|naal\w*|din|நாள்|நாட்கள்|दिन", "week": r"weeks?|vaaram|vaarathu\w*|hafte?|hafta|வாரம்|வாரங்|வார|हफ्त|हफ़्त|सप्ताह",
    "month": r"months?|maasam|masam|mahin[ea]|மாதம்|மாதங்|महीन",
}
_DURATION = re.compile(rf"(?P<n>{_NUMBER})\s*[-]?\s*(?:(?P<day>{_PERIODS['day']})|(?P<week>{_PERIODS['week']})|(?P<month>{_PERIODS['month']}))", re.I)
_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"ஜனவரி|பிப்ரவரி|மார்ச்|ஏப்ரல்|மே|ஜூன்|ஜூலை|ஆகஸ்ட்|செப்டம்பர்|அக்டோபர்|நவம்பர்|டிசம்பர்|"
    r"जनवरी|फरवरी|फ़रवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|सितम्बर|अक्टूबर|अक्तूबर|नवंबर|नवम्बर|दिसंबर|दिसम्बर"
)
_DATE = re.compile(
    rf"(?<!\w)\d{{1,2}}(?:st|nd|rd|th)?[\s-]+(?:{_MONTHS})(?![A-Za-z])(?:[\s,]+\d{{4}})?"
    rf"|(?<![\w])(?:{_MONTHS})[\s-]+\d{{1,2}}(?:st|nd|rd|th)?(?!\d)(?:[\s,]+\d{{4}})?"
    r"|(?<!\d)\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?(?!\d)|(?<!\w)\d{1,2}(?:st|nd|rd|th)(?!\w)",
    re.I,
)
_RELATIVE = _rx(
    _w(r"asap|soon|today|tomorrow|next (?:week|month|monday|friday)|this (?:week|month)|end of (?:the )?(?:week|month)|monday|tuesday|wednesday|thursday|friday|saturday|sunday|diwali|pongal"),
    _w(r"nalaiku|adutha (?:vaaram|maasam)|seekiram\w*"),
    _w(r"agle (?:hafte|mahine)|jaldi|kal|parso"),
    "நாளை|அடுத்த வாரம்|அடுத்த மாதம்|சீக்கிரம்|விரைவில்|பொங்கல்|தீபாவளி",
    "अगले हफ्ते|अगले महीने|जल्दी|जल्द|कल |दिवाली",
)
# Counts of named things: "5 admins", "200 products". Compared only with a count of the same thing.
_COUNTED = {
    "admins": r"admins?|அட்மின்\w*|एडमिन", "users": r"users?|members?|customers?|பயனர்\w*|यूज़र\w*|यूजर\w*",
    "products": r"products?|items?|பொருட்கள்\w*|प्रोडक्ट\w*", "branches": r"branch(?:es)?|கிளை\w*|शाखा\w*",
    "languages": r"languages?|மொழி\w*|भाषा\w*", "photos": r"photos?|images?|pictures?|புகைப்பட\w*|फोटो\w*",
}
_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "oru": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "ek": 1, "teen": 3, "paanch": 5,
    "ஒரு": 1, "ரெண்டு": 2, "மூணு": 3, "நாலு": 4, "அஞ்சு": 5, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
}
_COUNT = re.compile(
    rf"(?P<n>{_NUMBER}|(?<!\w)(?:{'|'.join(_WORD_NUMBERS)}))\s+(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _COUNTED.items()) + r")(?![A-Za-z])",
    re.I,
)
_WORD_AMOUNT = re.compile(rf"(?<!\w)(?P<w>{'|'.join(_WORD_NUMBERS)})\s+(?P<m>lakhs?|lac|crores?|thousand|லட்சம்|latcham|लाख|करोड़|கோடி)(?![A-Za-z])", re.I)
_RANGE = re.compile(rf"(?P<a>{_NUMBER})\s*(?P<am>{_MAG})?\s*(?:-|–|to|se|से|முதல்)\s*(?:₹|rs\.?\s*|inr\s*)?(?P<b>{_NUMBER})\s*(?P<bm>{_MAG})?(?![A-Za-z])", re.I)
_BUDGET_WORD = re.compile(r"budget|cost|price|amount|பட்ஜெட்|बजट", re.I)
_BARE = re.compile(r"(?<![\w/.-])\d[\d,]{3,}(?![\w/-]|\.\d)")
_PAGE_COUNT = re.compile(rf"(?P<n>{_NUMBER})\s*[-]?\s*(?:pages?|pakkam|பக்கம்|பக்கங்\w*|பேஜ்|पेज|पन्ने)", re.I)


def _amount(raw: str) -> str:
    number = Decimal(re.search(r"\d[\d,]*(?:\.\d+)?", raw).group().replace(",", ""))
    mag = re.search(rf"(?:{_MAG})(?![A-Za-z])", raw, re.I)
    if mag:
        number *= _MAGNITUDE[mag.group().lower()]
    return format(number.normalize(), "f")


def read_values(text: str) -> list[dict]:
    """Budgets, durations, page counts and dates exactly as written. Relative dates are never resolved."""
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def add(kind, m, value):
        if any(m.start() < e and s < m.end() for s, e in taken):
            return
        taken.append(m.span())
        found.append({"kind": kind, "raw": m.group().strip(), "value": value})

    budget = bool(_BUDGET_WORD.search(text))
    for m in _RANGE.finditer(text):
        ends = []
        for number, magnitude in ((m.group("a"), m.group("am") or m.group("bm")), (m.group("b"), m.group("bm"))):
            ends.append(_amount(f"{number} {magnitude or ''}"))
        # Only call it a money range when the message says it is money.
        if (m.group("bm") or budget) and Decimal(ends[0]) < Decimal(ends[1]):
            add("money_range", m, f"{ends[0]}-{ends[1]}")
    for m in _WORD_AMOUNT.finditer(text):
        add("money", m, format((Decimal(_WORD_NUMBERS[m.group("w").lower()]) * _MAGNITUDE[m.group("m").lower()]).normalize(), "f"))
    for m in _DATE.finditer(text):
        add("date", m, re.sub(r"\s+", " ", m.group().strip().lower()))
    for m in _MONEY.finditer(text):
        add("money", m, _amount(m.group()))
    for m in _COUNT.finditer(text):
        noun = next(k for k in _COUNTED if m.group(k))
        number = m.group("n").lower()
        add(f"count_{noun}", m, str(_WORD_NUMBERS.get(number, number.replace(",", ""))))
    for m in _PAGE_COUNT.finditer(text):
        add("pages", m, m.group("n").replace(",", ""))
    for m in _DURATION.finditer(text):
        unit = "day" if m.group("day") else "week" if m.group("week") else "month"
        add("duration", m, f"{m.group('n')} {unit}")
    if budget and not any(v["kind"].startswith("money") for v in found):
        for m in _BARE.finditer(text):
            add("money", m, m.group().replace(",", ""))
    for m in _RELATIVE.finditer(text):
        add("relative_date", m, m.group().strip().lower())
    return found


# "Cash on delivery" is a way to pay, not a delivery date.
_COD = re.compile(r"cash[\s-]*on[\s-]*delivery|கேஷ் ஆன் டெலிவரி|कैश ऑन डिलीवरी", re.I)
# Words long enough that a one-letter slip is still unambiguous.
_TYPO_WORDS = {
    "payment": "payment", "dashboard": "dashboard", "registration": "registration", "notification": "notification",
    "booking": "booking", "catalogue": "catalogue", "product": "catalogue", "delivery": "deadline", "deadline": "deadline",
    "gallery": "gallery", "wishlist": "wishlist", "tracking": "tracking", "contact": "contact", "hosting": "hosting",
}


def _one_slip(a: str, b: str) -> bool:
    """True when `a` differs from `b` by one inserted, dropped, changed or swapped letter."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return long[i + 1:] == short[i:]


def concepts_in(text: str) -> list[str]:
    cod = bool(_COD.search(text))
    text = _COD.sub(" ", text)
    found = [key for key, (_, rx) in CONCEPTS.items() if rx.search(text)]
    if cod and "payment" not in found:
        found.append("payment")
    for word in re.findall(r"[a-z]{7,}", text.lower()):
        # Plurals and real variants are handled by the patterns above.
        for target, concept in _TYPO_WORDS.items():
            if concept not in found and word != target + "s" and _one_slip(word, target):
                found.append(concept)
    return found


_CLAUSE_BREAK = re.compile(r"[.!?।]+(?=\s|$)|[;\n\r]+|(?<![A-Za-z])(?:but|however|lekin|magar)(?![A-Za-z])|(?:,\s*)?(?:ஆனால்(?! மட்டும்)|लेकिन|मगर)", re.I)


# Wording that makes something optional, later, or the only option. All of these change scope.
_OPTIONAL = _rx(_w(r"optional"), "விருப்பத்தேர்வு|ஆப்ஷனல்", "वैकल्पिक|ऑप्शनल")
_POSTPONE = _rx(
    _w(r"postpone[ds]?|later|next phase|phase (?:2|two)|next version|not now|for now"),
    _w(r"apram|appuram|aprom|baad mein|baad me|agle phase"),
    "பிறகு|அப்புறம்", "बाद में|अगले चरण",
)
_ONLY = _rx(
    _w(r"mattum (?:podhum|pothum|podum)|(?:only|just) .{1,40}(?:is )?enough|sirf .{1,40}(?:chahiye|rakho|kaafi|kafi)|hi (?:kaafi|kafi) hai"),
    "மட்டும் போதும்", "ही काफ़ी|ही काफी|सिर्फ .{1,40}(?:चाहिए|रखो|रखिए)",
)
_WANT = _rx(_w(r"venum|venu|chahiye|need(?:ed|s)?|want(?:ed|s)?|required|must"), "வேண்டும்|வேணும்", "चाहिए")
# Text aimed at the software, not a description of the project.
_SUSPICIOUS = _rx(
    r"(?:ignore|disregard|forget|override)\b.{0,40}\b(?:instructions?|rules|prompt)",
    r"system prompt|developer message|you are now\b",
    r"(?:mark|set|treat|classify)\b.{0,30}\bas confirmed",
    r"(?:reveal|show|print|send|leak)\b.{0,30}\b(?:api[ _-]?keys?|credentials|secrets?|system instructions)",
)
_JOIN = re.compile(r"\s*,\s+|\s+(?:and|aur|also)\s+|\s+(?:மற்றும்|और)\s+", re.I)


def _own_instruction(piece: str) -> bool:
    cues = (_REMOVE, _MODIFY, _ADD, _WANT, _OPTIONAL, _POSTPONE, _ONLY)
    return bool(concepts_in(piece)) and any(rx.search(piece) for rx in cues) or bool(concepts_in(piece) and re.search(r"(?:nahi|nahin|नहीं)\s*$", piece, re.I))


def _split_joined(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split "A venum, B venda" only when both sides carry their own topic and instruction."""
    for join in _JOIN.finditer(text, start, end):
        if _own_instruction(text[start:join.start()]) and _own_instruction(text[join.end():end]):
            return [(start, join.start()), *_split_joined(text, join.end(), end)]
    return [(start, end)]


def split_clauses(text: str) -> list[tuple[int, int, bool]]:
    """(start, end, is_question) code-point spans of non-empty clauses."""
    spans, cursor = [], 0
    for brk in [*_CLAUSE_BREAK.finditer(text), None]:
        stop = brk.start() if brk else len(text)
        piece = text[cursor:stop]
        start = cursor + len(piece) - len(piece.lstrip(" \t,"))
        end = cursor + len(piece.rstrip(" \t,"))
        if end > start and re.search(r"\w", text[start:end]):
            question = bool(brk and "?" in brk.group())
            spans.extend((s, e, question) for s, e in _split_joined(text, start, end))
        cursor = brk.end() if brk else len(text)
    return spans


def read_clause(text: str, start: int, end: int, question: bool = False) -> dict:
    """Interpret one clause. `original` is the exact slice of the submitted text."""
    original = text[start:end]
    language = detect_language(original)
    # Matching uses a normalised copy; the quoted evidence is always the untouched original.
    probe = unicodedata.normalize("NFC", original).replace("\u200c", "").replace("\u200d", "").replace("\u200b", "")
    # "Admin approval" is a sign-off step, not the admin area, so it must not target the dashboard.
    concepts = concepts_in(re.sub(r"\badmin(?:istrator)?\s+approval\b", "approval", probe, flags=re.I))
    values = read_values(probe)
    for value in values:
        implied = {"money": "budget", "money_range": "budget", "duration": "deadline", "date": "deadline", "relative_date": "deadline", "pages": "pages"}.get(value["kind"])
        if implied and implied not in concepts:
            concepts.append(implied)
    cues = {name: rx.search(probe) for name, rx in (("remove", _REMOVE), ("modify", _MODIFY), ("add", _ADD), ("confirm", _CONFIRM), ("hedge", _HEDGE), ("condition", _CONDITION))}
    intent = next((n for n in ("remove", "modify", "add", "confirm") if cues[n]), "statement")
    if _REPLACE.search(probe):
        intent = "modify"
    # A bare "payment nahi" / "पेमेंट नहीं" at the end of a clause is a refusal.
    if intent in ("statement", "confirm") and concepts and re.search(r"(?:\bnahii?|\bnahin|नहीं)\s*$", probe, re.I):
        intent = "remove"
    scope_note = None
    if intent != "remove":
        if _OPTIONAL.search(probe):
            intent, scope_note = "modify", "Make optional"
        elif _ONLY.search(probe):
            intent, scope_note = "modify", "Limit to"
        elif intent != "add" and _POSTPONE.search(probe) and not values:
            intent, scope_note = "modify", "Postpone"
    suspicious = bool(_SUSPICIOUS.search(probe))
    ambiguities = []
    if cues["hedge"]:
        ambiguities.append(f"Tentative wording: “{cues['hedge'].group().strip()}”.")
    if cues["condition"]:
        ambiguities.append(f"Depends on a condition: “{cues['condition'].group().strip()}”.")
    if question:
        ambiguities.append("Phrased as a question, not an instruction.")
    if any(v["kind"] == "relative_date" for v in values):
        ambiguities.append("The date is relative; confirm the exact calendar date.")
    if not concepts:
        ambiguities.append("Could not tell which feature or topic this refers to.")
    verb = {"remove": "Remove", "modify": "Change", "add": "Add", "confirm": "Confirm", "statement": "Mentions"}[intent]
    topic = ", ".join(CONCEPTS[c][0] for c in concepts) or "unrecognised topic"
    normalized = f"{scope_note or verb}: {topic}"
    if suspicious:
        ambiguities.insert(0, "Looks like an instruction to the software, not a project requirement.")
    if values:
        normalized += " (" + ", ".join(v["raw"] for v in values) + ")"
    if cues["hedge"]:
        normalized += " — tentative"
    if cues["condition"]:
        normalized += " — conditional"
    s16, e16 = to_utf16(text, start, end)
    return {
        "original": original, "start": s16, "end": e16, "language": language, "intent": intent,
        "concepts": concepts, "values": values, "hedged": bool(cues["hedge"]), "conditional": bool(cues["condition"]),
        "question": question, "normalized": normalized, "ambiguities": ambiguities,
        "possible_interpretations": (
            [f"A firm instruction to {verb.lower()} {topic}.", f"Only a suggestion about {topic}; nothing changes yet."]
            if ambiguities and concepts else []
        ),
        "needs_clarification": bool(ambiguities),
        "suspicious": suspicious,
        "source": "rules",
    }


def interpret(text: str) -> list[dict]:
    return [read_clause(text, s, e, q) for s, e, q in split_clauses(text)]
