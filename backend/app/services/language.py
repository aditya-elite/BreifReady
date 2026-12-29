"""Deterministic language, intent and value reading for English, Hindi, Tamil, Hinglish and Tanglish.

This is a bounded cue-word reader, not a translator. The original wording is never altered, every
result carries exact UTF-16 offsets into it, and every result needs human confirmation.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from app.services.injection import INJECTION, genuine_parts
from app.services.textnorm import to_utf16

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


_NUKTA = "\u093c"


def fold_script(text: str) -> str:
    """Matching copy only: composed form without joiners or the optional Hindi dot (ज़रूरत / जरूरत)."""
    text = unicodedata.normalize("NFD", text).replace(_NUKTA, "")
    return re.sub("[\u200b-\u200d]", "", unicodedata.normalize("NFC", text))


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile(fold_script("|".join(parts)), re.I)


# Latin alternatives are word-bounded; Indic-script alternatives are substrings (suffixes attach to stems).
def _w(words: str) -> str:
    return rf"(?<![A-Za-z])(?:{words})(?![A-Za-z])"


CONCEPTS: dict[str, tuple[str, re.Pattern[str]]] = {
    "login": ("login", _rx(_w(r"log[\s-]?in|sign[\s-]?in|authentication|otp|password|accounts?"), "अकाउंट|खाता|கணக்கு|லாகின்|லாக்இன்|உள்நுழை|लॉगिन|लॉग इन")),
    "registration": ("registration", _rx(_w(r"registration|register|sign[\s-]?up"), "பதிவு செய்|रजिस्ट्रेशन|पंजीकरण")),
    "payment": ("payment", _rx(_w(r"payments?|pay(?:ing|s)?|refunds?|upi|razorpay|stripe|paypal|checkout|gateway|cod|gpay|g-?pay|phonepe|paytm|net ?banking|cash"), "பணம் கட்|ஆன்லைனில் பணம்|जीपे|பேமெண்ட்|பேமென்ட்|பணம் செலுத்|கட்டணம்|भुगतान|पेमेंट")),
    "dashboard": ("admin dashboard", _rx(_w(r"dashboard|admin(?: panel| area| login)?|back[\s-]?office"), "டாஷ்போர்டு|டேஷ்போர்டு|அட்மின்|डैशबोर्ड|एडमिन")),
    "catalogue": ("product catalogue", _rx(_w(r"catalog(?:ue)?|products?|inventory"), "பொருட்கள்|கேட்டலாக்|தயாரிப்பு|உற்பத்தி பொருள்|कैटलॉग|उत्पाद|प्रोडक्ट")),
    "cart": ("shopping cart", _rx(_w(r"cart|basket"), "கார்ட்|कार्ट")),
    "search": ("search", _rx(_w(r"search|filters?"), "தேடல்|தேடு|சர்ச்|खोज|सर्च")),
    "contact": ("contact form", _rx(_w(r"contact(?: form| us| page)?|enquiry form|inquiry form"), "தொடர்பு|காண்டாக்ட்|काॅन्टैक्ट|कॉन्टैक्ट|संपर्क")),
    "report": ("reports", _rx(_w(r"reports?|analytics"), "ரிப்போர்ட்|அறிக்கை|रिपोर्ट")),
    "chat": ("chat", _rx(_w(r"chat(?:bot)?|whatsapp"), "சாட்|உரையாடல்|அரட்டை|வாட்ஸ்அப்|चैट|व्हाट्सएप")),
    "notification": ("notifications", _rx(_w(r"notifications?|alerts?|sms|reminders?|email alerts?"), "அறிவிப்பு|நோட்டிஃபிகேஷன்|நினைவூட்ட|எஸ்எம்எஸ்|सूचना|नोटिफिकेशन|रिमाइंडर|एसएमएस")),
    "languages": ("language support", _rx(_w(r"languages?|multilingual|bilingual|tamil|hindi|english|telugu|malayalam|kannada|bengali|marathi|gujarati|punjabi|urdu|french|german|spanish|italian|portuguese|arabic|japanese|chinese"), "மொழி|தமிழில|ஆங்கில|हिंदी|हिन्दी|अंग्रेज|तमिल|भाषा")),
    "booking": ("booking", _rx(_w(r"bookings?|appointments?|reservations?"), "புக்கிங்|முன்பதிவு|ரிசர்வேஷன்|बुकिंग|रिजर्वेशन|अपॉइंटमेंट")),
    "calendar": ("calendar", _rx(_w(r"calendars?"), "காலண்டர்|கேலண்டர்|कैलेंडर")),
    "timetable": ("timetable", _rx(_w(r"time ?tables?|timings?"), "டைமிங்|நேர அட்டவணை|टाइमटेबल|टाइमिंग|समय सारणी")),
    "pages": ("pages", _rx(_w(r"pages?|pakkam|panne"), "பக்கம்|பக்கங்|பேஜ்|पेज|पन्ने")),
    "budget": ("budget", _rx(_w(r"budget|cost|quote|amount|kharcha|selavu"), "பட்ஜெட்|செலவு|बजट|खर्च")),
    "pricing": ("displayed prices", _rx(_w(r"prices?|pricing|rates?|fees?|tariffs?"), "விலை|கட்டண விவர|ஃபீஸ்|कीमत|दाम|फीस")),
    "approval": ("approval step", _rx(_w(r"approvals?|approve[ds]?|sign[\s-]?off|manzoori|anumathi"), "ஒப்புதல்|அனுமதி|मंजूरी|अनुमति|स्वीकृति")),
    "menu": ("menu", _rx(_w(r"menu|dish(?:es)?"), "மெனு|मेन्यू|मेनू|डिश")),
    "deadline": ("delivery deadline", _rx(_w(r"deadline|delivery|deliver|launch|go[\s-]?live|due date|last date|finish|complete it|timeline"), "காலக்கெடு|டெட்லைன்|டெலிவரி|முடிக்க|தொடங்க வேண்|தளம் தொடங்க|டெட்லைன்|டெட் லைன்|डेडलाइन|समय सीमा|डिलीवरी|लॉन्च|लांच|तारीख|தேதி")),
    "design": ("design", _rx(_w(r"design|theme|colou?rs?|logo|ui|look"), "டிசைன்|வடிவமைப்பு|நிறம்|कलर|डिज़ाइन|डिजाइन|रंग")),
    "hosting": ("hosting", _rx(_w(r"hosting|domain|server"), "ஹோஸ்டிங்|டொமைன்|होस्टिंग|डोमेन")),
    "reviews": ("customer reviews", _rx(_w(r"reviews?|ratings?|testimonials?"), "ரிவ்யூ|விமர்சன|रिव्यू|समीक्षा")),
    "wishlist": ("wishlist", _rx(_w(r"wish[\s-]?list"), "விஷ்லிஸ்ட்|विशलिस्ट")),
    "blog": ("blog", _rx(_w(r"blog"), "ப்ளாக்|பிளாக்|வலைப்பதிவு|ब्लॉग")),
    "gallery": ("gallery", _rx(_w(r"gallery|photos?"), "கேலரி|போட்டோ|புகைப்பட|गैलरी|फोटो")),
    "map": ("map", _rx(_w(r"(?:google )?maps?"), "மேப்|வரைபட|नक्श|मैप")),
    "tracking": ("order tracking", _rx(_w(r"track(?:ing)?"), "டிராக்|ट्रैक")),
    "mobile": ("mobile app", _rx(_w(r"mobile app|android|ios|iphone"), "மொபைல் ஆப்|மொபைல் செயலி|ஆண்ட்ராய்டு|ஐஓஎஸ்|मोबाइल ऐप|एंड्रॉइड|आईओएस")),
}

_REMOVE = _rx(
    _w(r"remov(?:e|ed|ing)|drop(?:ped|ping)?|delet(?:e|ed|ing)|no need|(?:not|isn'?t|aren'?t) (?:be )?(?:needed|required|necessary)|(?:don'?t|do not|won'?t|will not|no longer|not) (?:be )?(?:need(?:ing)?|want|requir(?:e|ing))|do(?:n'?t| not) (?:include|add|build|show)|cancel(?:led|ling)?|exclud(?:e|ed|ing)|skip|no longer|scrap(?:ped|ping)?|get(?:ting)? rid of|take out|leave out|without|nikal ?do|nikaal ?do|thook\w*"),
    r"(?:^|(?<=[,;:]\s))\s*(?:and |so |also |ok(?:ay)?,? |actually,? |please,? |sorry,? )*no (?!(?:problem|worries|issues?|idea|doubt|one|more than|less than|later than|longer|need|matter)\b)[a-z]",
    _w(r"venam|venaam|vena|venda|vendam|vendaam|thevai ?illa\w*|thevaiyilla\w*|thevai ?padadhu|kidaiyathu|koodathu|niruth\w*|edu(?:thu|t)?(?:dunga|dungo|vidunga|dalaam)|eduthudunga|eduthidunga"),
    _w(r"nahii? chah?iye|nahin chah?iye|(?:nahii?|nahin) (?:rakhna|rakhni|banana|banani|karna|dalna|lagana)|hat(?:a|aa)\w*|nik(?:a|aa)l\w*|mat (?:rakho|rakhna|rakhiye|banao|banana|karo|karna|dalo|dalna|lagao)|[zj]a?r[ou]+rat (?:hi )?(?:nahii?|nahin)|rehne (?:do|dijiye)|band kar\w*|chh?od (?:do|dijiye|dena)"),
    "வேண்டாம்|வேண்டா(?!வ)|வேணாம்|தேவையில்லை|தேவை இல்லை|தேவைப்பட(?:ாது|வில்லை|ல)|அவசியம் ?இல்லை|இருக்க(?:க்)? ?கூடாது|நீக்க|நீக்கு|நீக்கி|நிறுத்த|எடுத்துவிடு|எடுத்துடு|எடுத்துரு|ரத்து|தூக்கி",
    "नहीं चाहिए|नहीं (?:रखन|बनान|बनवान|करन|डालन|लगान)|हटा|ज़रूरत (?:ही )?(?:नहीं|न )|आवश्यकता नहीं|आवश्यक नहीं|ज़रूरी नहीं|मत (?:रख|बना|कर|डाल|लगा)|रद्द|रहने द|छोड़ द|निकाल|बंद कर",
)
_MODIFY = _rx(
    _w(r"change[ds]?|instead|replace[ds]?|rather|make (?:it|that)|increase[ds]?|decrease[ds]?|reduce[ds]?|cut(?: down)?|lower(?:ed)?|raise[ds]?|bump(?:ed)?|(?:chang|replac|increas|decreas|reduc|cutt|lower|rais|bump|extend|postpon|push|swapp|switch|revis|updat)ing|extend(?:ed)?|push(?:ed)?(?: back)?|bring forward|convert|swap|postpone[ds]?|prepone[ds]?|mov(?:e|ed|ing) (?:.{1,30} )?to|switch(?: to)?|revised?|update[ds]?|not .{1,30} but|make room for"),
    _w(r"illa,? *(?:rs\.? *)?\d[\d,]*k?"),
    _w(r"maath\w*|math(?:u|unga|idunga|anum)|thalli\w*|koota\w*|badhila|bathila|pathila|athigama\w*|kammi\w*"),
    _w(r"badh\w*|(?:hafte|din|mahine) (?:pehle|baad)|(?:vaaram|maasam|naal) (?:munnadi\w*|kazhichu)|badal\w*|badlo|badhvana|ki jagah|ke badle|bada(?:o| do| dijiye)|badha\w*|ghata\w*|kam kar\w*"),
    _w(r"(?:go(?:es)?|going) (?:up|down)|higher|lower|earlier|sooner|later than|alag tarah|maathikalaam|mathikalam|vera maa?dh?iri"),
    "வேற மாதிரி|மாற்ற|மாற்று|மாத்த|மாத்து|மாத்தி|மாற்றி|பதிலாக|பதிலா|அதிகரி|அதிகமா|குறை|கூட்டு|உயர்த்த|உயர்த்து|தள்ளி|கூடலாம்|முன்னாடியே முடி|வாரம் முன்",
    "बदल|की जगह|के बजाय|के बदले|बढ़|घट|कम कर|कम हो|(?:हफ्ते|दिन|महीने) पहले",
)
_ADD = _rx(
    _w(r"also|add(?:ed|itionally)?|as well|plus|include|new|too|in addition"),
    _w(r"kooda|serthu\w*|saethu\w*|sethu\w*|um (?:venum|serthu\w*|podunga|vainga)"),
    _w(r"bhi|jod\w*|add kar\w*|da+l (?:do|dijiye|dena|dein)|laga (?:do|dijiye|dena|dein)"),
    "சேர்|சேரு|கூடவே|ப்பும் வேண்|கூட |மேலும்|லயும் |லேயும் |யும் வேண்டும்|உம் வேண்டும்",
    " भी|जोड़|साथ ही",
)
_HEDGE = _rx(
    _w(r"maybe|may be|perhaps|might|(?<!you )could(?! you)|not (?:yet )?sure|unsure|undecided|whether|if possible|i think|probably|possibly|let me (?:check|confirm)|will (?:confirm|let you know)|thinking|consider(?:ing)?|around|approximately|roughly|or so|tentative|we'?ll see|not decided|yet to decide|hopefully|(?:feels?|looks?) (?:a (?:bit|little) )?off|something be done"),
    _w(r"(?:aa?galam|koodalam|kuraiyalam)|irukkalam|irukalam|pannalam|mudinja\w*|mudincha\w*|mudiyuma|oruvela|venuma|thevaiya|doubt\w*|paakalam|pakalam|paarkalam|theriyala|nenaikiren|nenaikaren|solren|sollren|yosi\w*|paapom|papom|mudivu|nall?a+ iru[k]+um|pola"),
    _w(r"shayad|(?:rakhein|rakhe|karein|chahiye) ya nahii?|ho sake\w*|ho sakta|dekhte hain|dekhenge|dekhte|pata nahi|soch\w*|lagbhag|sakte hain|sakta hai|bata(?:unga|enge|ta hoon)|karib|accha rahega|hold pe|puchna|puchh?na|kuch karna|possible ho|dekh lo"),
    "ஒருவேளை|தேவையா|வேணுமா|வேண்டுமா|முடியுமா|முடிந்தால்|முடிஞ்சா|பார்க்கலாம்|பாக்கலாம்|இருக்கலாம்|தெரியல|தெரியவில்லை|நினைக்கிறேன்|சொல்கிறேன்|சொல்றேன்|சுமார்|பண்ணலாம்|செய்யலாம்|யோசி|தோணுது|நல்லா இருக்கும்|மோன்னு|மோனு|முடிவு|பண்ணல|கூடலாம்|ஆகலாம்",
    "शायद|चाहिए या नहीं|हो सके|हो सकता|देखते हैं|देखेंगे|पता नहीं|सोच|लगभग|करीब|सकते हैं|सकता है|सकती है|बताऊंगा|बताएंगे|बताऊँगा|जाएँ|अच्छा रहेगा|पूछना|कुछ करना",
)
_CONDITION = _rx(
    _w(r"if|unless|only if|provided|subject to|depending|depends"),
    _w(r"irundha|iruntha|irundhaa|aana mattum|pochuna|aachuna"),
    _w(r"agar|yadi"),
    "என்றால்|இருந்தால்|பட்சத்தில்|வந்தால்|ஆனால் மட்டும்",
    "अगर|यदि|बशर्ते",
)
# Asks for a change without saying what it should become.
_VAGUE_CHANGE = _rx(
    _w(r"(?:do|change|fix) something|something (?:about|be done)|can you (?:fix|improve)|not (?:quite )?right|(?:feels?|looks?) (?:a (?:bit|little) )?(?:off|wrong|odd)"),
    _w(r"kuch (?:kar\w*|badal\w*)|th(?:oda|oda sa) (?:alag|the?ek|sahi) (?:tari\w*|kar\w*)|konjam (?:sari|vera maa?dh?iri)|vera maa?dh?iri"),
    "வேற மாதிரி|சரி (?:பண்|செய்)", "कुछ (?:कर|बदल)|ठीक कर",
)
_FASTER = _rx(_w(r"sooner|jaldi|seekiram\w*"), "சீக்கிரம்|விரைவாக", "जल्दी|जल्द")
# "X not needed, use Y instead" replaces something; it does not only remove it.
_REPLACE = _rx(
    _w(r"instead|replace[ds]?|in place of|badhila|bathila|pathila|ki jagah|ke badle"),
    "பதிலாக|பதிலா", "की जगह|के बजाय|के बदले",
)
# "Budget 60,000 kar do", "take the budget to 65k", "should now be": an instruction to use a new value.
_SET = _rx(
    _w(r"(?:set|make|take|bring|keep|put|fix) .{0,40}(?:to|at|as|up to|down to)|make (?:the |our |my )?(?:budget|deadline|delivery|launch)|(?:is|are|be|should) now(?: be)?|should be now|now (?:is|at)|now(?= (?:rs|inr|₹|\d))"),
    _w(r"(?:kar|rakh|le) ?(?:do|dijiye|dijiyega|dein|den|dena|lo|lijiye)|karo|kariye|kijiye|rakho|rakhiye|rakhna|ab"),
    _w(r"pann(?:unga|idunga|irunga|ungo|u|ikonga)|aakk?(?:unga|idunga|u)|vechi?(?:dunga|konga|kalam)|vai(?:nga|yunga)|ippo|ini(?:mel)?"),
    "ஆக்கு|ஆக்கி|பண்ணுங்க|பண்ணிடு|வையுங்க|வைங்க|வெச்சு(?:க்கோ|டு|க்க)|வைத்துக்|இனி|இப்போ|இப்ப ",
    "कर द|करो|कीजिए|करें|कर ल|रखो|रखिए|रखें|रख द|रख ल|अब ",
)
# Asking whether something is needed is an open question about removing it.
_DOUBT = _rx(
    _w(r"(?:not sure|unsure|don'?t know|wondering|doubt) .{0,40}(?:need|want|worth|required?)|do we (?:really |still )?need"),
    _w(r"venuma|thevaiya|chahiye ya nahii?|(?:rakhein|rakhe|rakhna hai) ya nahii?"),
    "தேவையா|வேணுமா|வேண்டுமா", "चाहिए या नहीं|ज़रूरत है या",
)
# "Can you add X?" is a polite instruction. "Can we raise the budget?" is still a question.
_POLITE = re.compile(r"\b(?:can|could|will|would) (?:you|u)\b.{0,20}\b(?:add|remove|drop|change|set|make|include|let|put|move|update|delete|replace)\b|\bcan we also (?:add|have|include|put|get)\b", re.I)
_CONFIRM = _rx(
    _w(r"yes|yep|confirm(?:ed|ing)?|still|as discussed|to clarify|i mean|same as|as before|correct|exactly|that is|i\.e\."),
    _w(r"aamam|aama|haan|ji haan|pakka|wahi (?:rahega|rahe|rakh\w*)|same (?:rahega|rakh\w*|irukkattum)|stays? the same|unchanged|as it is|apdiye|appadiye|matlab|yaani|adhaavadhu"),
    "அப்படியே இரு|ஆமாம்|ஆமா|அதாவது|சரிதான்",
    "वही रहे|वैसा ही|हाँ|हां|मतलब|यानी|सही है",
)

_MAGNITUDE = {
    "k": 1000, "thousand": 1000, "ஆயிரம்": 1000, "ayiram": 1000, "aayiram": 1000, "हज़ार": 1000, "हजार": 1000,
    "hazaar": 1000, "hazar": 1000, "hajar": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000,
    "லட்சம்": 100000, "latcham": 100000, "लाख": 100000, "crore": 10000000, "கோடி": 10000000, "करोड़": 10000000,
}
_MAGNITUDE = {fold_script(k): v for k, v in _MAGNITUDE.items()}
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
_NUMBER_WORD = "one|two|three|four|five|six|eight|ten|twelve|oru|rendu|moonu|naalu|anju|ek|do|teen|chaar|paanch|ஒரு|இரண்டு|ரெண்டு|மூன்று|மூணு|நாலு|நான்கு|एक|दो|तीन|चार|पांच|पाँच"
_DURATION = re.compile(rf"(?P<n>{_NUMBER}|(?<!\w)(?:{_NUMBER_WORD}))\s*[-]?\s*(?:(?P<day>{_PERIODS['day']})|(?P<week>{_PERIODS['week']})|(?P<month>{_PERIODS['month']}))", re.I)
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
_MONTH_NUMBER = {fold_script(name): (i % 12) + 1 for names in (
    "jan feb mar apr may jun jul aug sep oct nov dec",
    "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்",
    "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर",
    "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितम्बर अक्तूबर नवम्बर दिसम्बर",
) for i, name in enumerate(names.split())}


def date_key(raw: str) -> tuple[int | None, int, int] | None:
    """(year or None, month, day) for a written date. Numeric dates that could be read two ways give None."""
    text = fold_script(raw).lower()
    numeric = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?", text)
    if numeric:
        a, b, year = int(numeric.group(1)), int(numeric.group(2)), numeric.group(3)
        if a > 12 >= b or (a == b and a <= 12):
            return (int(year) if year else None, b, a)
        if b > 12 >= a:
            return (int(year) if year else None, a, b)
        return None
    month = next((n for name, n in _MONTH_NUMBER.items() if (re.search(rf"(?<![a-z]){name}", text) if name.isascii() else name in text)), None)
    day = re.search(r"(?<!\d)\d{1,2}(?!\d)", text)
    year = re.search(r"\d{4}", text)
    return (int(year.group()) if year else None, month, int(day.group())) if month and day else None


def same_date(a: str, b: str) -> bool | None:
    """None when either date is ambiguous or incomplete enough that they cannot be compared."""
    x, y = date_key(a), date_key(b)
    if not x or not y:
        return None
    return x[1:] == y[1:] and (x[0] is None or y[0] is None or x[0] == y[0])


_RELATIVE = _rx(
    _w(r"asap|soon|today|tomorrow|next (?:week|month|monday|friday)|this (?:week|month|year)|next year|end of (?:the )?(?:week|month)|monday|tuesday|wednesday|thursday|friday|saturday|sunday|diwali|deepavali|pongal|christmas|new year|eid|holi|onam|navratri"),
    _w(r"nalaiku|adutha (?:vaaram|maasam)|seekiram\w*"),
    _w(r"agle (?:hafte|mahine)|jaldi|kal|parso"),
    "நாளை|அடுத்த வாரம்|அடுத்த மாதம்|சீக்கிரம்|விரைவில்|பொங்கல்|தீபாவளி",
    "अगले हफ्ते|अगले महीने|जल्दी|जल्द|कल |दिवाली",
)
# Counts of named things: "5 admins", "200 products". Compared only with a count of the same thing.
_COUNTED = {
    "admins": r"admins?|அட்மின்\w*|एडमिन", "users": r"users?|members?|customers?|பயனர்\w*|यूज़र\w*|यूजर\w*",
    "products": r"products?|items?|பொருட்கள்\w*|प्रोडक्ट\w*", "branches": r"branch(?:es)?|கிளை\w*|शाखा\w*",
    "languages": r"languages?|மொழி\w*|भाषा\w*", "staff": r"staff|employees?|people|per(?:\s+ku|ukku)|பேர்|लोग\w*", "photos": r"photos?|images?|pictures?|புகைப்பட\w*|போட்டோ\w*|फोटो\w*|फ़ोटो\w*",
}
_WORD_NUMBERS = {
    "do": 2, "chaar": 4, "இரண்டு": 2, "மூன்று": 3, "நான்கு": 4, "twelve": 12, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "oru": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "ek": 1, "teen": 3, "paanch": 5,
    "ஒரு": 1, "ரெண்டு": 2, "மூணு": 3, "நாலு": 4, "அஞ்சு": 5, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
}
_COUNT = re.compile(
    rf"(?P<n>{_NUMBER}|(?<!\w)(?:{'|'.join(w for w in _WORD_NUMBERS if w != 'do')}))\s+(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _COUNTED.items()) + r")(?![A-Za-z])",
    re.I,
)
_WORD_AMOUNT = re.compile(rf"(?<!\w)(?P<w>{'|'.join(w for w in _WORD_NUMBERS if w != 'do')})\s+(?P<m>lakhs?|lac|crores?|thousand|லட்சம்|latcham|लाख|करोड़|கோடி)(?![A-Za-z])", re.I)
_RANGE = re.compile(rf"(?P<a>{_NUMBER})\s*(?P<am>{_MAG})?\s*(?:rupees?|rs\.?|inr)?\s*(?:-|–|to|and|se|से|முதல்)\s*(?:₹|rs\.?\s*|inr\s*)?(?P<b>{_NUMBER})\s*(?P<bm>{_MAG})?(?![A-Za-z])", re.I)
_BUDGET_WORD = re.compile(r"budget|cost|price|amount|kharcha|selavu|பட்ஜெட்|செலவு|बजट|खर्च", re.I)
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
        number = m.group("n").lower()
        add("duration", m, f"{_WORD_NUMBERS.get(number, number)} {unit}")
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


# "Admin approval" is a sign-off step, not the admin area.
_ADMIN_APPROVAL = re.compile(r"\badmin(?:istrator)?(?:'s)?\s+(?=approv|sign[\s-]?off|manzoori|anumathi)", re.I)


def concepts_in(text: str) -> list[str]:
    text = _ADMIN_APPROVAL.sub("", fold_script(text))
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


_CLAUSE_BREAK = re.compile(r"[.!?।]+(?=\s|$)|[;\n\r]+|(?<![A-Za-z])(?:but|however|lekin|magar)(?![A-Za-z])|(?:,\s*)?(?:ஆனா(?:ல்)?(?![\u0B80-\u0BFF]| மட்டும்)|ஆனால்(?! மட்டும்)|लेकिन|मगर)", re.I)


# Wording that makes something optional, later, or the only option. All of these change scope.
_OPTIONAL = _rx(_w(r"optional|nice to have|good to have|not mandatory|not compulsory|zaroori nahii?|zaruri nahii?"), "விருப்பத்தேர்வ|விருப்பம் இருந்தால்|கட்டாயமில்லை|ஆப்ஷனல்", "वैकल्पिक|ऑप्शनल|अनिवार्य नहीं")
_POSTPONE = _rx(
    _w(r"(?:to |in )?phase (?:ii|iii|3|three)|second phase|next release|postpone[ds]?|later|next phase|phase (?:2|two)|next version|not now|for now"),
    _w(r"apram|appuram|aprom|baad mein|baad me|agle phase"),
    "பிறகு|அப்புறம்|அடுத்த கட்ட", "बाद में|अगले चरण|दूसरे चरण",
)
_ONLY = _rx(
    _w(r"mattum (?:podhum|pothum|podum)|(?:only|just) .{1,40}(?:is )?enough|sirf .{1,40}(?:chahiye|rakho|kaafi|kafi)|hi (?:kaafi|kafi) hai"),
    "மட்டும் போதும்", "ही काफ़ी|ही काफी|सिर्फ .{1,40}(?:चाहिए|रखो|रखिए)",
)
_WANT = _rx(
    _w(r"keep|retain|rakhna|rakhiye|venum|venu|vendum|thevai|kandippa|kattayam\w*|chah?iye|chahta|chahte|zaroori|zaruri|jaruri|banana hai|banani hai|banwan[ai] hai|need(?:ed|s)?|want(?:ed|s)?|required?|must"),
    "வேண்டும்|வேணும்|தேவை(?!ய)|கட்டாயம்|அவசியம்(?! ?இல்)", "चाहिए|ज़रूर रख|ज़रूरी(?! नहीं)|अनिवार्य|बनान[ाी] है|बनवान[ाी] है",
)
# "हटाकर", "நீக்கிட்டு" and "hatake" mean "remove it and then"; what follows is a second instruction.
_THEN = r"(?<=हटाकर)\s+|(?<=हटा कर)\s+|(?<=निकालकर)\s+|(?<=நீக்கிட்டு)\s+|(?<=நீக்கிவிட்டு)\s+|(?<=எடுத்துட்டு)\s+|(?<=\bhatake)\s+|(?<=\bhatakar)\s+|(?<=\bhata kar)\s+|(?<=\bhata ke)\s+|(?<=\bnikaalke)\s+|(?<=\bnikalke)\s+|(?<=\beduthuttu)\s+"
_JOIN = re.compile(_THEN + r"|\s*,\s+(?:(?:and|aur|aana|also|மற்றும்|और)\s+)?|\s+(?:and|aur|also|aana)\s+|\s+(?:மற்றும்|और)\s+", re.I)


# The product itself, in the scripts this reader covers.
PROJECT_WORDS = _rx(_w(r"web ?site|web ?page|app|store|shop|dukaan|dukan|kadai"), "वेबसाइट|साइट|दुकान|ऐप", "வெப்சைட்|இணையதள|தளம்|கடை|செயலி")


def _own_instruction(piece: str) -> bool:
    cues = (_REMOVE, _MODIFY, _ADD, _WANT, _OPTIONAL, _POSTPONE, _ONLY, _SET, _HEDGE, _CONFIRM)
    piece = fold_script(piece)
    topics = concepts_in(piece)
    if {"budget", "deadline"} & set(topics) and read_values(piece):
        return True
    return bool(topics or PROJECT_WORDS.search(piece)) and any(rx.search(piece) for rx in cues) or bool(concepts_in(piece) and re.search(r"(?:nahi|nahin|नहीं)\s*$", piece, re.I))


def _split_joined(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split "A venum, B venda" only when both sides carry their own topic and instruction."""
    for join in _JOIN.finditer(text, start, end):
        if _own_instruction(text[start:join.start()]) and _own_instruction(text[join.end():end]):
            return [(start, join.start()), *_split_joined(text, join.end(), end)]
    return [(start, end)]


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    piece = text[start:end]
    return start + len(piece) - len(piece.lstrip(" \t,")), start + len(piece.rstrip(" \t,"))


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
            pieces = [(start, end)]
            if INJECTION.search(text[start:end]):
                # Keep genuine requests beside the injected words; the injected rest stays visible as its own clause.
                kept = [(start + a, start + b) for a, b in genuine_parts(text[start:end])]
                edges = [start, *(x for span in kept for x in span), end]
                pieces = kept + [(a, b) for a, b in zip(edges[::2], edges[1::2]) if INJECTION.search(text[a:b])]
                pieces = sorted(_trim(text, a, b) for a, b in pieces)
            spans.extend((s, e, question) for a, b in pieces for s, e in _split_joined(text, a, b))
        cursor = brk.end() if brk else len(text)
    return spans


_FILLER = set("""a an the and or to of for with in on is are be we i you it this that these those our my us me please can could would will
also add added adding include put new too as well one more another some there have has get want need needs like let let's just ok okay hi hello hey so then
ek aur bhi kar karo do dijiye dena daal dal lagao lagana jod jodo chahiye hai ho ka ki ke ko mein me se
oru um kooda serthu serthunga podunga pannunga venum vainga la ku nu ah""".split())


def named_topic(text: str) -> list[str]:
    """Latin words that name a thing, once instruction and filler words are taken out."""
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", text) if w.lower() not in _FILLER]


def read_clause(text: str, start: int, end: int, question: bool = False) -> dict:
    """Interpret one clause. `original` is the exact slice of the submitted text."""
    original = text[start:end]
    language = detect_language(original)
    # Matching uses a normalised copy; the quoted evidence is always the untouched original.
    probe = unicodedata.normalize("NFC", original).replace("\u200c", "").replace("\u200d", "").replace("\u200b", "")
    cue_text = fold_script(original)
    concepts = concepts_in(probe)
    values = read_values(probe)
    for value in values:
        implied = {"money": "budget", "money_range": "budget", "duration": "deadline", "date": "deadline", "relative_date": "deadline", "pages": "pages"}.get(value["kind"])
        if implied and implied not in concepts:
            concepts.append(implied)
    cues = {name: rx.search(cue_text) for name, rx in (("remove", _REMOVE), ("modify", _MODIFY), ("add", _ADD), ("confirm", _CONFIRM), ("hedge", _HEDGE), ("condition", _CONDITION))}
    intent = next((n for n in ("remove", "modify", "add", "confirm") if cues[n]), "statement")
    # Naming a new value with "set it" wording replaces the old one.
    setting = bool(values) and bool(_SET.search(cue_text))
    if intent in ("add", "confirm", "statement") and setting and not (intent == "confirm" and not _MODIFY.search(cue_text)):
        intent = "modify"
    if _REPLACE.search(cue_text):
        intent = "modify"
    vague = _VAGUE_CHANGE.search(cue_text)
    if intent in ("statement", "confirm", "modify") and not values and vague:
        intent = "modify"
    else:
        vague = None
    # "a bit sooner", "two weeks earlier" move the delivery date even when it is not named.
    if intent in ("statement", "modify") and _FASTER.search(cue_text) or (intent == "modify" and any(v["kind"] == "duration" for v in values)):
        intent = "modify"
        if "deadline" not in concepts:
            concepts.append("deadline")
    doubt = _DOUBT.search(cue_text)
    if doubt and intent in ("statement", "confirm"):
        intent = "remove"
    # A bare "payment nahi" / "पेमेंट नहीं" at the end of a clause is a refusal.
    if intent in ("statement", "confirm") and concepts and re.search(r"(?:\bnahii?|\bnahin|नहीं)(?:\s+(?:hai|है))?\s*$", probe, re.I):
        intent = "remove"
    scope_note = None
    if intent != "remove":
        if _OPTIONAL.search(cue_text):
            intent, scope_note = "modify", "Make optional"
        elif _ONLY.search(cue_text):
            intent, scope_note = "modify", "Limit to"
        elif intent != "add" and _POSTPONE.search(cue_text) and not values:
            intent, scope_note = "modify", "Postpone"
    suspicious = bool(INJECTION.search(cue_text))
    ambiguities = []
    if cues["hedge"]:
        ambiguities.append(f"Tentative wording: “{cues['hedge'].group().strip()}”.")
    if cues["condition"]:
        ambiguities.append(f"Depends on a condition: “{cues['condition'].group().strip()}”.")
    if vague:
        ambiguities.append("Asks for a change without saying what it should become.")
    if doubt and not cues["hedge"]:
        ambiguities.append(f"Asks whether this is needed: “{doubt.group().strip()}”.")
    if question and not _POLITE.search(cue_text):
        ambiguities.append("Phrased as a question, not an instruction.")
    if any(v["kind"] == "relative_date" for v in values):
        ambiguities.append("The date is relative; confirm the exact calendar date.")
    named = not concepts and language in ("english", "hinglish", "tanglish") and intent == "add" and len(named_topic(cue_text)) > 0
    if not concepts and not named:
        ambiguities.append("Could not tell which feature or topic this refers to.")
    verb = {"remove": "Remove", "modify": "Change", "add": "Add", "confirm": "Confirm", "statement": "Mentions"}[intent]
    topic = ", ".join(CONCEPTS[c][0] for c in concepts) or ("“" + " ".join(named_topic(cue_text)[:6]) + "”" if named else "unrecognised topic")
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
        "concepts": concepts, "values": values, "hedged": bool(cues["hedge"] or doubt), "conditional": bool(cues["condition"]),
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


# --- positions used by the requirement extractor and the verifier ------------

def is_firm_request(clause: dict, text: str) -> bool:
    """The client plainly asks for this: wanted or commanded, with no hedge, condition, question or refusal."""
    if clause["hedged"] or clause["conditional"] or clause["question"] or clause["suspicious"]:
        return False
    if clause["intent"] == "remove" or _OPTIONAL.search(fold_script(text)) or _POSTPONE.search(fold_script(text)):
        return False
    if any(v["kind"] == "relative_date" for v in clause["values"]):
        return False
    return bool(_WANT.search(fold_script(text)) or (clause["values"] and {"budget", "deadline"} & set(clause["concepts"])))


def is_exclusion(clause: dict) -> bool:
    """The client plainly refuses this. Hedged, conditional or postponed wording is not a refusal."""
    return clause["intent"] == "remove" and not (clause["hedged"] or clause["conditional"] or clause["question"] or clause["suspicious"])


_MONTH_NAMES_EN = "January February March April May June July August September October November December".split()


def english_gloss(text: str, title: str = "") -> str:
    """`text` with the English names of what it states, for comparison only. English text is returned unchanged."""
    if detect_language(text) == "english":
        return text
    out = text
    for name, number in sorted(_MONTH_NUMBER.items(), key=lambda x: -len(x[0])):
        if not name.isascii():
            out = re.sub(name, f" {_MONTH_NAMES_EN[number - 1]} ", fold_script(out))
    out = fold_script(out)
    out = re.sub(r"तक|க்குள்|\b(?:tak|kulla|kulle)\b", " by ", out)
    names = [CONCEPTS[c][0] for c in concepts_in(text)]
    if PROJECT_WORDS.search(fold_script(text)):
        names.append("app" if re.search(r"\bapp\b|ऐप|செயலி", fold_script(text), re.I) else "website")
    # स्कूल is the word "school" in another script.
    names += sorted(sounds_like(text, set(re.findall(r"[a-z]{4,}", title.lower()))))
    return re.sub(r"\s+", " ", " ".join([*names, out])).strip()


# Rough consonant classes: enough to see that कैटलॉग, கேலரி or रिपोर्ट are the English words catalogue, gallery, report.
_LATIN_CLASS = {**dict.fromkeys("kgcqx", "K"), **dict.fromkeys("td", "T"), **dict.fromkeys("pbfvw", "P"), **dict.fromkeys("sjz", "S"), **dict.fromkeys("mn", "N"), "l": "L", "r": "R"}
_INDIC_CLASS = {
    **dict.fromkeys("கஙकखगघङ", "K"), **dict.fromkeys("டதटठडढतथदध", "T"), **dict.fromkeys("பவஃपफबभव", "P"),
    **dict.fromkeys("சஜஷஸஶचछजझशषस", "S"), **dict.fromkeys("மநனணஞनणमञ", "N"), **dict.fromkeys("லளழल", "L"), **dict.fromkeys("ரறर", "R"),
    "ं": "N", "ँ": "N",
}


def skeleton(word: str) -> str:
    word = fold_script(word).lower()
    word = word.replace("sch", "sk")
    word = re.sub(r"sh|ch|tion", lambda m: {"sh": "s", "ch": "s", "tion": "sn"}[m.group()], word).replace("ph", "f")
    out = ""
    for ch in word:
        code = _LATIN_CLASS.get(ch) or _INDIC_CLASS.get(ch) or ""
        if code and not out.endswith(code):
            out += code
    return out


def sounds_like(native: str, english_words: set[str]) -> set[str]:
    """English words that a Tamil or Hindi loanword in `native` spells out. Short words are ignored."""
    # Instruction words such as வேண்டும் are not loanwords, however they sound.
    cues = (_REMOVE, _MODIFY, _ADD, _WANT, _SET, _HEDGE, _CONFIRM, _CONDITION, _ONLY)
    words = [w for w in re.findall(r"[\u0900-\u097F\u0B80-\u0BFF]{3,}", native) if not any(rx.search(fold_script(w)) for rx in cues)]
    heard = [skeleton(w) for w in words]
    hits = set()
    for word in english_words - {"online", "website", "customer"}:
        shape = skeleton(word.removesuffix("s"))
        # Suffixes attach to the end of the word, so a leading match is enough.
        if len(shape) >= 3 and any(h.startswith(shape) and len(h) <= len(shape) + (1 if len(shape) == 3 else 3) for h in heard):
            hits.add(word)
    return hits
