"""Local rules. They turn a customer message into facts. They never decide what to do next."""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

LETTER = r"\w\u0900-\u097f\u0b80-\u0bff"  # Python's \b does not work for Hindi and Tamil
START, END = f"(?<![{LETTER}])", f"(?![{LETTER}])"


@dataclass
class Facts:
    language: str | None = None
    intent: str = "unknown"
    day: date | None = None
    slot: str | None = None
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    bad_pincode: bool = False
    address_like: bool = False  # such a message must never go to the LLM


def normal(text):
    """One spelling for one word: lower case, no Hindi dots, plain quotes."""
    text = unicodedata.normalize("NFKC", text).lower().replace("\u093c", "")
    text = re.sub("[\u200b-\u200f\ufe0f]", "", text).replace("’", "'").replace("।", ".")
    return re.sub(r"\s+", " ", text).strip()


def words(*phrases):
    """A pattern that matches any phrase as whole words. Tamil words may take an ending."""
    parts = []
    for phrase in phrases:
        body = re.escape(normal(phrase)).replace(r"\ ", r"\s+")
        parts.append(body if re.search("[\u0b80-\u0bff]", phrase) else body + END)
    return re.compile(START + "(?:" + "|".join(sorted(parts, key=len, reverse=True)) + ")")


# ---------- language ----------
HINGLISH = words(
    "hai", "hain", "hoon", "hun", "nahi", "nahin", "nhi", "kya", "kal", "parso", "parson", "aaj", "haan", "han",
    "karo", "kar", "karna", "karta", "karti", "bhej", "bhejo", "bhejna", "chahiye", "mujhe", "mera", "mere", "meri",
    "maine", "aap", "tum", "ghar", "paas", "subah", "dopahar", "dopeher", "shaam", "sham", "theek", "thik", "sahi",
    "galat", "wapas", "abhi", "lekin", "aur", "ko", "ka", "ki", "ke", "se", "tha", "thi", "bhai", "bhaiya", "kaun",
    "kyun", "kyu", "batao", "accha", "acha", "mat", "lunga", "lungi", "kisi", "baat", "ho", "wala", "phir", "yaar",
)
ROMAN_TAMIL = words("naalai", "nalaiku", "naalaiku", "naalaikku", "maalai", "kaalai", "madhiyam", "venum", "vendam", "vendaam", "aamaa", "anuppunga")
ENGLISH = words(
    "the", "is", "are", "was", "i", "i'm", "it", "my", "you", "your", "want", "please", "deliver", "come", "tomorrow",
    "today", "yes", "correct", "not", "don't", "can", "will", "have", "address", "evening", "morning", "afternoon",
    "sorry", "pay", "online", "order", "ordered", "cancel", "return", "and", "what", "who", "when", "where", "this",
    "that", "give", "me", "need", "send", "wait", "no", "after", "on", "at", "for", "with", "how", "why", "a",
)


def detect_language(text):
    """None means the message does not tell, so keep the language we had."""
    if re.search("[\u0b80-\u0bff]", text):
        return "ta"
    if re.search("[\u0900-\u097f]", text):
        return "hi"
    text = normal(text)
    if ROMAN_TAMIL.search(text):
        return "ta"
    if HINGLISH.search(text):
        return "hinglish"
    return "en" if len(ENGLISH.findall(text)) >= 2 else None


# ---------- date and slot ----------
NOT_AFTER = re.compile(r"\s*(?:ko\s+|को\s+|is\s+|mein\s+|में\s+)?(?:nahi|nahin|nhi|mat|not|won't|नहीं|मत|இல்லை|வேண்டாம்|முடியாது)")
NOT_BEFORE = re.compile(r"\bnot\s+(?:on\s+|in\s+the\s+|in\s+|the\s+)?$")
NEGATIVE = words("not", "no", "won't", "can't", "nahi", "nahin", "nhi", "नहीं", "இல்லை", "இருக்க மாட்டேன்", "முடியாது")
AT_HOME = words("home", "available", "free", "ghar", "घर", "வீட்டில்", "வீட்ல")
CLAUSE = re.compile(r"[.,;!?\n]+|" + words("but", "lekin", "लेकिन", "मगर", "ஆனால்").pattern)

DAY_WORDS = [  # the longer phrase must come first: "நாளை மறுநாள்" contains "நாளை"
    (2, re.compile(words("day after tomorrow", "day after tmrw", "day after", "parso", "parson", "parsoon", "परसों",
                         "நாளை மறுநாள்", "நாளை மறுதினம்", "நாளன்னைக்கு", "மறுநாள்", "naalai marunaal").pattern
                   + "|" + START + r"day\s+after\s+tom+or+ow" + END)),
    (1, re.compile(words("tmrw", "tmr", "tmw", "2moro", "kal", "कल", "நாளை", "நாளைக்கு", "naalai", "nalaiku",
                         "naalaiku", "naalaikku").pattern + "|" + START + r"tom+or+ow" + END)),
    (0, words("today", "tonight", "aaj", "aj", "आज", "இன்று", "இன்னைக்கு", "இன்றே")),
    (7, words("next week", "agle hafte", "अगले हफ्ते", "அடுத்த வாரம்")),
]
WEEKDAYS = [
    words("monday", "mon", "somvar", "somvaar", "somwar", "सोमवार", "திங்கள்", "திங்கட்கிழமை"),
    words("tuesday", "tue", "tues", "mangalvar", "mangalvaar", "mangalwar", "मंगलवार", "செவ்வாய்"),
    words("wednesday", "wed", "budhvar", "budhvaar", "budhwar", "बुधवार", "புதன்"),
    words("thursday", "thu", "thurs", "guruvar", "guruvaar", "guruwar", "गुरुवार", "बृहस्पतिवार", "வியாழன்", "வியாழக்"),
    words("friday", "fri", "shukravar", "shukravaar", "shukrawar", "शुक्रवार", "வெள்ளி"),
    words("saturday", "sat", "shanivar", "shanivaar", "shaniwar", "शनिवार", "சனி"),
    words("sunday", "ravivar", "ravivaar", "raviwar", "itvaar", "itwar", "रविवार", "इतवार", "ஞாயிறு", "ஞாயிற்று"),
]
MONTHS = [
    "jan|january|जनवरी|ஜனவரி", "feb|february|फरवरी|பிப்ரவரி", "mar|march|मार्च|மார்ச்", "apr|april|अप्रैल|ஏப்ரல்",
    "may|मई|மே", "jun|june|जून|ஜூன்", "jul|july|जुलाई|ஜூலை", "aug|august|अगस्त|ஆகஸ்ட்",
    "sep|sept|september|सितंबर|सितम्बर|செப்டம்பர்", "oct|october|अक्टूबर|அக்டோபர்",
    "nov|november|नवंबर|नवम्बर|நவம்பர்", "dec|december|दिसंबर|दिसम्बर|டிசம்பர்",
]
IN_DAYS = re.compile(r"(?<!\d)(\d)\s*(?:days|din|दिन|நாட்கள்|நாள்)" )
SLOTS = [
    ("morning", words("morning", "mornin", "subah", "subha", "savere", "सुबह", "सवेरे", "காலை", "kaalai")),
    ("afternoon", words("afternoon", "aftrnoon", "noon", "dopahar", "dopeher", "dopehar", "dophar", "दोपहर", "மதியம்", "பிற்பகல்", "மதிய", "madhiyam")),
    ("evening", words("evening", "evning", "eve", "shaam", "sham", "shyam ko", "night", "tonight", "raat", "शाम", "रात", "மாலை", "சாயங்காலம்", "இரவு", "maalai")),
]
CLOCK_TIME = re.compile(r"(?<!\d)(\d{1,2})(?::\d\d)?\s*(am|pm|a\.m|p\.m|baje|बजे|மணி|o'clock)")


def stated(clause, match):
    """False when the customer rules this out, as in "kal nahi" or "not tomorrow"."""
    return not (NOT_AFTER.match(clause, match.end()) or NOT_BEFORE.search(clause[:match.start()]))


def find_date(text, today, bare_number=False):
    """The last day the customer asks for. Second value: whether any day was mentioned at all."""
    found, mentioned = [], False
    for clause in CLAUSE.split(normal(text)):
        away = NEGATIVE.search(clause) and AT_HOME.search(clause)  # "I am not at home tomorrow"
        rest, matches = clause, []
        for offset, pattern in DAY_WORDS:
            for match in pattern.finditer(rest):
                matches.append((match, today + timedelta(days=offset)))
            rest = pattern.sub(lambda m: "#" * len(m.group()), rest)
        for number, pattern in enumerate(WEEKDAYS):
            for match in pattern.finditer(rest):
                matches.append((match, today + timedelta(days=(number - today.weekday()) % 7)))
        for match in IN_DAYS.finditer(rest):
            matches.append((match, today + timedelta(days=int(match.group(1)))))
        matches += calendar_dates(rest, today, bare_number)
        mentioned = mentioned or bool(matches)
        if not away:
            found += [day for match, day in sorted(matches, key=lambda m: m[0].start()) if stated(clause, match)]
    return (found[-1] if found else None), mentioned


def calendar_dates(clause, today, bare_number):
    matches = []
    for number, names in enumerate(MONTHS, start=1):
        names = f"(?:{names}){END}"
        for pattern in (rf"(?<!\d)(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*(?:of\s+)?{names}", rf"{START}{names}\s*(\d{{1,2}})(?!\d)"):
            matches += [(m, make_date(today, int(m.group(1)), number)) for m in re.finditer(pattern, clause)]
    for m in re.finditer(r"(?<![\d/])(\d{1,2})[/-](\d{1,2})(?:[/-]\d{2,4})?(?![\d/])", clause):
        matches.append((m, make_date(today, int(m.group(1)), int(m.group(2)))))
    if not matches:
        number = r"(?<![\d/:])(\d{1,2})"
        ending = r"\s*(?:st|nd|rd|th|tarikh|tareekh|तारीख|ஆம் தேதி|தேதி)" + END
        if bare_number:  # we just asked for a day, so "28" is a day unless it is a time or an amount
            ending = rf"(?:{ending}|(?![\d/:%])(?!\s*(?:am|pm|baje|बजे|மணி|o'clock|rs|rupees|percent|minute|hour)))"
        for m in re.finditer(number + ending, clause):
            day = int(m.group(1))
            month = today.month if day >= today.day else today.month % 12 + 1
            matches.append((m, make_date(today, day, month)))
    return [(m, day) for m, day in matches if day]


def make_date(today, day, month):
    try:
        found = date(today.year, month, day)
        return found if found >= today - timedelta(days=180) else date(today.year + 1, month, day)
    except ValueError:
        return None


def find_slot(text):
    text = re.sub(r"\bgood (?:morning|afternoon|evening|night)\b", " ", normal(text))
    found = []
    for clause in CLAUSE.split(text):
        matches = [(m, slot) for slot, pattern in SLOTS for m in pattern.finditer(clause)]
        if not matches:
            matches = [(m, slot_for_hour(int(m.group(1)), m.group(2))) for m in CLOCK_TIME.finditer(clause)]
        found += [slot for m, slot in sorted(matches, key=lambda m: m[0].start()) if stated(clause, m)]
    return found[-1] if found else None


def slot_for_hour(hour, unit):
    if unit.startswith("a"):
        return "morning"
    if unit.startswith("p") and hour < 12:
        hour += 12
    elif hour < 7:  # "5 baje" means 5 in the evening
        hour += 12
    return "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"


# ---------- address ----------
PIN_WORD = r"(?:pin\s*code|pincode|pin|zip|पिन\s*कोड|पिनकोड|पिन|பின்கோடு|பின்\s*கோடு)"
PIN_AFTER_WORD = re.compile(PIN_WORD + r"[^\d,]{0,12}(\d[\d ]*\d|\d)", re.I)
PIN_ALONE = re.compile(r"(?<![\d+])(\d{5,7}|\d{3} \d{3})(?!\d)")
PHONE = re.compile(r"\+?\d(?:[\s()-]*\d){9,}")
RELATION = r"(?:near\s+by|nearby|near|next\s+to|beside|close\s+to)"
KEEP_RELATION = r"(?:opposite|opp\.?|behind|in\s+front\s+of)"
AFTER_LANDMARK = r"(?:ke\s+pa+s+|ke\s+samne|ke\s+saamne|ke\s+peeche|ke\s+piche|के\s+पास|के\s+सामने|के\s+पीछे|के\s+नजदीक|அருகில்|அருகே|பக்கத்தில்|எதிரில்|பின்னால்|பின்புறம்)"
LANDMARK_WORD = r"(?:land\s*mark|लैंडमार्क|லேண்ட்மார்க்)"
HOUSE_WORD = re.compile(
    START + r"(?:flat|house|plot|door|room|shop|block|tower|floor|villa|apartments?|apts?|society|colony|nagar|sector|"
    r"road|street|lane|cross|layout|phase|gali|makaan|makan|building|bldg|residency|enclave|extension|marg|chowk|"
    r"फ्लैट|मकान|गली|सड़क|नगर|कॉलोनी|सेक्टर|रोड|பிளாட்|தெரு|நகர்|சாலை|வீட்டு எண்|கதவு எண்)" + END, re.I)
ABOUT_ADDRESS = words("address", "adress", "pata", "house no", "house number", "ghar ka number", "location", "पता", "पते", "मकान नंबर", "முகவரி", "விலாசம்", "pincode", "pin code")
IS_WRONG = words("wrong", "incorrect", "missing", "incomplete", "change", "update", "new", "different", "galat", "badal",
                 "badalna", "badlo", "naya", "sahi nahi", "गलत", "बदल", "बदलना", "नया", "अधूरा", "தவறு", "தவறாக", "மாற்ற", "புதிய")
INTRO = re.compile(
    r"^\s*(?:(?:sorry|ok|okay|yes|no|haan|nahi|please|मेरा|मेरी|मेरे|mera|meri|my|the|our|new|naya|नया|correct|right|sahi|सही|full|poora|पूरा|"
    r"complete|address|adress|pata|पता|முகவரி|என்|சரியான|house\s+(?:no|number)|it|this|ye|yeh|यह|is|it's|its|hai|है|likho|write|change|to|update|:|-)(?=[\s:,-]|$)[\s:,-]*)+",
    re.I)
CHATTY = words(
    "wrong", "missing", "sorry", "galat", "गलत", "தவறு", "தவறாக", "மன்னிக்கவும்", "माफ", "deliver", "delivery", "bhejo", "bhej",
    "please", "come", "send", "want", "chahiye", "tha", "thi", "thanks", "thank you", "है", "था", "hai", "change", "update",
    "address", "पता", "முகவரி", "order", "why", "what", "when", "nobody", "courier", "அனுப்பு", "भेज", "भेजो", "भेजिए")


def find_pincode(text):
    """(valid pincode, whether a wrong one was given)"""
    text = PHONE.sub(" ", text)
    numbers = [re.sub(" ", "", m) for m in PIN_AFTER_WORD.findall(text)] or [re.sub(" ", "", m) for m in PIN_ALONE.findall(text)]
    if not numbers:
        return None, False
    last = numbers[-1]  # "not 41102, it is 411021"
    return (last, False) if re.fullmatch(r"[1-9]\d{5}", last) else (None, True)


def split_parts(text):
    # A full stop ends a part only after a real word, so "Flat no. 4" stays together.
    text = re.sub(r"\bopp\.", "opposite", text, flags=re.I)
    return [part.strip(" -:") for part in re.split(r"[,;\n।]|(?<=[^\W\d_]{3})\.(?=\s|$)|(?<=[\u0900-\u097f\u0b80-\u0bff\d])\.(?=\s|$)", text) if part.strip(" -:.")]


def find_landmark(part):
    """(landmark, what is left of this part)"""
    for pattern in (
        LANDMARK_WORD + r"\s*(?:is|hai|है|:|-)?\s*(?:near\s+)?(?P<name>.+)$",
        r"(?:^|\s)" + RELATION + r"\s+(?:the\s+)?(?P<name>.+)$",
        r"(?:^|\s)(?P<name>" + KEEP_RELATION + r"\s+.+)$",
        r"^(?P<name>.+?)\s+" + AFTER_LANDMARK + r"(?:\s+(?:hai|है))?(?=\s|$|\.)",
    ):
        match = re.search(pattern, part, re.I)
        if match and match.group("name").strip(" .:-"):
            return match.group("name").strip(" .:-"), (part[:match.start()] + part[match.end():]).strip(" .:-")
    return None, part


def looks_like_address(text):
    text = PHONE.sub(" ", text)
    has_pin = bool(PIN_AFTER_WORD.search(text) or PIN_ALONE.search(text))
    has_house = bool(HOUSE_WORD.search(text)) and bool(re.search(r"\d", text))
    has_landmark = bool(re.search(LANDMARK_WORD + r"\s*\S|(?:^|[\s,])" + RELATION + r"\s+\S|\S\s+" + AFTER_LANDMARK, text, re.I))
    return has_pin or has_house or has_landmark


def find_address(text, city="", missing=()):
    """line1, landmark, pincode and whether a wrong pincode was given.
    missing: the fields we asked for, so a bare answer can be placed."""
    pincode, bad_pincode = find_pincode(text)
    without_pin = PIN_ALONE.sub(" ", PIN_AFTER_WORD.sub(" ", PHONE.sub(" ", text)))
    without_pin = re.sub(START + PIN_WORD + END, " ", without_pin, flags=re.I)
    landmark, left = None, []
    for part in split_parts(without_pin):
        found, rest = find_landmark(part)
        landmark = landmark or found
        rest = INTRO.sub("", rest).strip(" .:-")
        if not re.search(f"[{LETTER}]", rest) or normal(rest) == normal(city):
            continue
        is_house = bool(HOUSE_WORD.search(rest) or re.search(r"\d", rest))
        if CHATTY.search(normal(rest)) and not is_house:
            continue
        if find_slot(rest) and not is_house or (find_date(rest, date(2026, 1, 1))[1] and not HOUSE_WORD.search(rest)):
            continue
        left.append(rest)
    line1 = ", ".join(left) or None
    if line1 and "line1" not in missing and "landmark" in missing and not landmark and not HOUSE_WORD.search(line1):
        return None, line1, pincode, bad_pincode  # we asked only for the landmark
    if line1 and not (HOUSE_WORD.search(line1) or re.search(r"\d", line1)):
        line1 = None  # a name alone, such as "Andheri", is not a house
    return line1, landmark, pincode, bad_pincode


# ---------- intent ----------
OPT_OUT_ALONE = re.compile(r"(?:please |pls |plz )?(?:stop|unsubscribe|opt out|स्टॉप|ஸ்டாப்)(?: please| pls| it| now| karo| stop)*[ .!]*")
MESSAGE = r"(?:messages?|messaging|msgs?|messege|mesage|texts?|texting|sms|whatsapp|contact|contacting|मैसेज|मेसेज|संदेश|மெசேஜ்?|செய்தி\w*|குறுஞ்செய்தி)"
OPT_OUT = [re.compile(p) for p in (
    r"\bstop (?:sending|messaging|texting|contacting|calling|bhejna|bhejo)",
    r"\bstop (?:these |the |all |your )?" + MESSAGE,
    r"\b(?:don't|dont|do not|never|no more) (?:ever )?(?:send (?:me )?(?:any )?(?:more )?)?" + MESSAGE,
    MESSAGE + r"\s+(?:\S+\s+)?(?:mat|band|बंद|मत)" + END,
    r"(?:mat|मत)\s+(?:\S+\s+)?" + MESSAGE,
    r"(?:மெசேஜ்|செய்தி)\S*\s+(?:\S+\s+)?(?:அனுப்பாதீர்கள்|அனுப்பாதீங்க|அனுப்பாதே|அனுப்ப வேண்டாம்|வேண்டாம்|நிறுத்து)",
    r"\bremove my (?:number|phone)", r"\bunsubscribe\b",
)]
ABUSE = words(
    "idiot", "idiots", "useless", "stupid", "fool", "fools", "worst", "go to hell", "shit", "bullshit", "fuck", "fucking", "fuck off",
    "bastard", "bastards", "bloody", "nonsense", "rubbish", "wasting my time", "waste my time", "shut up", "get lost", "scammers",
    "pagal", "paagal", "bekaar", "bekar", "bakwas", "bakwaas", "bewakoof ho", "bewakoof log", "dimaag mat", "dimag mat", "dimaag kharab",
    "pareshan mat", "chutiya", "chutiye", "madarchod", "bhenchod", "behenchod", "bsdk", "kutte", "kamina", "kamine", "saala", "saale",
    "harami", "gadha", "gadhe", "बेकार", "परेशान मत", "पागल", "बकवास", "मूर्ख", "कुत्ते", "हरामी", "चूतिया", "बेवकूफ हो", "बेवकूफ लोग", "दिमाग मत",
    "कमीने", "साले", "பயனற்ற", "தொல்லை", "முட்டாள்", "நாய்", "லூசு", "பைத்திய", "கேவல", "waste fellow")
HUMAN = words(
    "human", "real person", "a person", "representative", "customer care", "customer support", "talk to someone", "speak to someone",
    "talk to somebody", "your manager", "manager", "agent", "call me", "talk to a", "speak to a", "speak with", "already paid", "insaan", "kisi se baat",
    "baat karni hai", "baat karao", "baat karwao", "baat karna", "call karo", "phone karo", "किसी से बात", "इंसान", "बात करनी है", "बात कराओ", "बात करवा",
    "फोन करो", "कॉल करो", "अधिकारी", "அதிகாரி", "யாரிடமாவது பேச", "பேச வேண்டும்", "மனிதர்", "நபரிடம்", "மேனேஜர்", "கால் பண்ணுங்க")
COURIER = words("delivery agent", "delivery person", "delivery boy", "delivery guy", "delivery man", "courier agent", "courier person")
PROMISE = re.compile(words("discount", "discounts", "refund", "refunds", "cashback", "coupon", "offer", "free delivery", "free shipping", "less price", "reduce the price",
                "compensation", "kam karo price", "price kam", "sasta", "muft", "छूट", "डिस्काउंट", "रिफंड", "कैशबैक", "मुफ्त", "पैसे वापस", "paise wapas",
                "தள்ளுபடி", "டிஸ்கவுண்ட்", "ரீஃபண்ட்", "ரீபண்ட்", "பணத்தை திரும்ப", "இலவச",
                "cheaper", "lower the price", "lower price", "price is less", "money back", "some money off", "waive", "dam kam", "daam kam", "paise kam",
                "rupees kam", "rs kam", "दाम कम", "कीमत कम", "पैसे कम", "रुपये कम", "விலை குறை", "விலையை குறை").pattern
    + r"|(?:%|percent|rs\.?|rupees|₹\s*\d+)\s*(?:off|less|kam|कम)" + END)  # "20% off"
PREPAID = re.compile(words(
    "pay online", "online pay", "online payment", "pay by upi", "upi", "gpay", "google pay", "phonepe", "paytm", "prepaid", "payment link", "pay now",
    "pay by card", "card payment", "pay digitally", "net banking", "send link", "send me the link", "link bhejo", "link bhej do", "online kar", "online karta",
    "ऑनलाइन भुगतान", "ऑनलाइन पे", "ऑनलाइन पेमेंट", "भुगतान लिंक", "यूपीआई", "ऑनलाइन", "ஆன்லைன்", "ஆன்லைனில்", "யுபிஐ", "லிங்க்").pattern
    + "|" + START + r"pay\b.{0,20}\bonline" + END + "|^online[ .!]*(?:please|pls)?$")
CANNOT_PAY = re.compile(r"(?:can't|cannot|can not|don't want to|do not want to|won't|not) (?:\w+ )?pay|online (?:\w+ )?(?:nahi|mat)" + END + "|ऑनलाइन (?:\\S+ )?नहीं")
NEVER_ORDERED = re.compile(
    r"\b(?:never|didn't|didnt|did not|haven't|have not|not) (?:even )?(?:order|ordered|placed)" + END + r"|\bnot my order\b|\bwrong order\b"
    r"|order\s+(?:hi\s+)?(?:nahi|nahin|nhi)\s+(?:kiya|kia|ki|di|diya)|(?:nahi|nahin|nhi)\s+(?:kiya|manga?ya)\s+(?:tha\s+)?(?:order|maine)|(?:maine|humne)\s+(?:\w+\s+)?(?:nahi|nhi)\s+manga?ya"
    r"|(?:ऑर्डर|आर्डर)\s+(?:ही\s+)?नहीं\s+(?:किया|दिया)|नहीं\s+मंगा?या|(?:ஆர்டர்)\s+(?:செய்யவில்லை|செய்யல|பண்ணல|பண்ணவில்லை)")
CANCEL = words("cancel", "cancel it", "cancelled", "return it", "return this", "return to seller", "take it back", "send it back", "return karo", "return kar do", "wapas le jao", "wapas",
               "vapas", "refuse", "not interested", "रद्द", "कैंसल", "कैंसिल", "वापस", "ரத்து", "திருப்பி அனுப்பு", "திருப்பி எடுத்து", "கேன்சல்")
DO_NOT_CANCEL = re.compile(r"\b(?:don't|dont|do not|not) (?:\w+ )?(?:cancel|return)|(?:cancel|wapas|return) (?:\w+ )?(?:mat|nahi)" + END + "|(?:रद्द|वापस|कैंसल|कैंसिल) (?:\\S+ )?(?:मत|नहीं)|(?:ரத்து|கேன்சல்)\\s+(?:செய்ய|பண்ண)\\s*(?:வேண்டாம்|ாதீ)")
NOT_WANTED = re.compile(r"\b(?:don't|dont|do not|no longer) (?:want|need)" + END + r"|\bnot (?:want|needed|wanted)\b|(?:nahi|nahin|nhi) (?:chahiye|lena|chaiye|chahie)" + END
                        + "|नहीं (?:चाहिए|लेना|लेंगे)|வேண்டாம்|\\bvendaa?m\\b")
KEEP_IT = re.compile(
    r"\b(?:brother|sister|wife|husband|mother|father|mom|dad|son|daughter|family|bhai|behen|wife|biwi|pati|papa|mummy|beta|beti)\b.{0,25}(?:ordered|order|bought|manga?ya|kiya)"
    r"|(?:भाई|बहन|पत्नी|पति|बेटे|बेटी|पापा|मम्मी|माँ).{0,25}(?:ऑर्डर|आर्डर|मंगा?या|किया)|(?:தம்பி|அண்ணன்|தங்கை|அக்கா|மனைவி|கணவர்|அம்மா|அப்பா|மகன்|மகள்).{0,30}(?:ஆர்டர்|வாங்க)"
    r"|\bi (?:do |still )?want (?:it|this|the order|my order)\b|\bkeep (?:it|the order)\b|^(?:haan |ha |yes |ji )?chahiye|^(?:हाँ |हां |जी )?चाहिए|^(?:ஆம் )?வேண்டும்")
OFF_TOPIC = words("cricket", "match", "score", "ipl", "weather", "movie", "film", "song", "joke", "recommend", "prime minister", "election", "stock market",
                  "phone batao", "news", "recipe", "मैच", "मौसम", "फिल्म", "क्रिकेट", "चुटकुला", "மேட்ச்", "கிரிக்கெட்", "வானிலை", "படம்", "பாட்டு")
HELLO = re.compile(r"(?:hi+|hello|hey|namaste|namaskar|नमस्ते|हेलो|हैलो|வணக்கம்|ஹலோ|good (?:morning|afternoon|evening)|who (?:is|are) (?:this|you)|kaun (?:hai|ho|bol raha hai)|कौन (?:है|हो|हैं)|யார்(?: இது| நீங்கள்)?|which order|what order|kaunsa order|कौन सा ऑर्डर|எந்த ஆர்டர்)[\s?.!]*")
WANTS_DELIVERY = words("deliver", "delivery", "redeliver", "re-deliver", "come again", "send again", "try again", "bhej do", "bhejo", "aa jao", "reschedule", "where is my order",
                       "when will", "kab aayega", "kab", "भेज दो", "भेजिए", "भेज दीजिए", "आ जाइए", "कब", "அனுப்புங்கள்", "வாருங்கள்", "எப்போது", "டெலிவரி")
YES = words("yes", "yeah", "yep", "yup", "ya", "yess", "ok", "okay", "okk", "k", "correct", "right", "sure", "confirm", "confirmed", "done", "perfect", "go ahead", "haan", "han", "haa", "ha", "haanji", "ji",
            "sahi", "theek", "thik", "thek", "bilkul", "pakka", "हाँ", "हां", "हा", "जी", "सही", "ठीक", "बिलकुल", "बिल्कुल", "ओके", "ஆம்", "ஆமா", "ஆமாம்", "சரி", "ஓகே", "aamaa", "sari", "book it", "book")
YES_FILLER = words("please", "pls", "thanks", "thank you", "that's", "thats", "that is", "it's", "it is", "is", "this", "that", "all", "good", "fine", "i", "hai", "h", "hain", "he", "kar do", "kardo", "kar", "karo", "do", "bhai", "bhaiya",
                   "sir", "madam", "है", "हैं", "कर दो", "कर दीजिए", "करो", "कीजिए", "भैया", "भाई", "தான்", "செய்யுங்கள்", "பண்ணுங்க", "நன்றி", "धन्यवाद", "it", "with me", "to", "bol", "raha", "address", "everything")
NO = words("no", "nope", "nah", "not", "wrong", "incorrect", "nahi", "nahin", "nhi", "na", "mat", "galat", "नहीं", "नही", "मत", "गलत", "இல்லை", "இல்ல", "வேண்டாம்", "தவறு", "vendam", "cancel")
CASH = words("cash", "nakad", "nagad", "cod", "नकद", "कैश", "பணமாக", "பணம்", "கேஷ்")
THANKS = re.compile(r"(?:ok |okay |ji )*(?:thanks?|thank you|thx|shukriya|dhanyavaad|dhanyawad|धन्यवाद|शुक्रिया|நன்றி)(?: .{0,20})?")


def is_clear_yes(text):
    """Only a plain yes. "Yes but..." or a long sentence with "ok" in it is not a yes."""
    if text.strip() in ("👍", "✅", "👍🏻", "👍🏼", "👍🏽", "👍🏾", "👍🏿"):
        return True
    text = normal(text)
    if "?" in text or not YES.search(text) or NO.search(text):
        return False
    left = YES_FILLER.sub(" ", YES.sub(" ", text))
    return not re.search(f"[{LETTER}]", left)


def find_intent(raw, address_like):
    text = COURIER.sub("courier", normal(raw))
    if OPT_OUT_ALONE.fullmatch(text) or any(pattern.search(text) for pattern in OPT_OUT):
        return "opt_out"
    if address_like:
        return "address"
    checks = (
        ("human", HUMAN), ("promise", PROMISE), ("keep", KEEP_IT), ("rto", NEVER_ORDERED),
    )
    if ABUSE.search(text):
        return "abuse"
    for intent, pattern in checks:
        if pattern.search(text):
            return intent
    if ABOUT_ADDRESS.search(text) and IS_WRONG.search(text):
        return "address"
    if CANCEL.search(text) and not DO_NOT_CANCEL.search(text):
        return "rto"
    if DO_NOT_CANCEL.search(text):
        return "keep"
    if PREPAID.search(text) and not CANNOT_PAY.search(text):
        return "prepaid"
    if NOT_WANTED.search(text) and not re.fullmatch(r"(?:வேண்டாம்|vendaa?m)[ .!]*", text):
        return "not_wanted"
    if is_clear_yes(raw):
        return "yes"
    if THANKS.fullmatch(text.strip(" .!")):
        return "thanks"
    if HELLO.fullmatch(text):
        return "hello"
    if OFF_TOPIC.search(text):
        return "off_topic"
    if WANTS_DELIVERY.search(text):
        return "reattempt"
    if NO.match(text) or (NO.search(text) and len(text.split()) <= 4):
        return "no"
    if YES.match(text):
        return "maybe_yes"  # starts with yes but says more: never enough for a write
    return "unknown"


def understand(text, today, asking="", missing=(), city=""):
    """asking: what our last question was about ("when", "address", ...)."""
    text = text.strip()
    address_like = looks_like_address(text)
    facts = Facts(language=detect_language(text), address_like=address_like)
    facts.intent = find_intent(text, address_like)
    if facts.intent == "opt_out":
        return facts

    if address_like or (asking == "address" and facts.intent in ("unknown", "no", "maybe_yes", "reattempt")):
        facts.line1, facts.landmark, facts.pincode, facts.bad_pincode = find_address(text, city, missing)
        if facts.line1 or facts.landmark or facts.pincode or facts.bad_pincode:
            facts.intent = "address"

    if asking == "pay" and facts.intent in ("unknown", "maybe_yes") and CASH.search(normal(text)):
        facts.intent = "reattempt"  # we asked "online or cash?"

    facts.day, mentioned = find_date(text, today, bare_number=asking == "when" and not address_like)
    facts.slot = find_slot(text)
    has_when = bool(facts.day or facts.slot)
    if facts.intent == "not_wanted":  # "I don't want it tomorrow" is about the day, not the order
        facts.intent = "reattempt" if has_when or mentioned else "rto"
    elif has_when and facts.intent in ("unknown", "yes", "maybe_yes", "no", "abuse", "keep", "hello", "thanks"):
        facts.intent = "reattempt"
    elif mentioned and facts.intent in ("unknown", "no", "maybe_yes"):
        facts.intent = "reattempt"
    return facts
