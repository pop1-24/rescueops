"""Pure local parsing and policy. Only closed vocabulary cues leave this module."""
import re
import unicodedata
from datetime import date, timedelta

LANGS = ("en", "hinglish", "hi", "ta")
REASONS = {"CUSTOMER_NOT_REACHABLE": "miss", "COD_NOT_READY": "cash",
           "CUSTOMER_REFUSED": "refused", "FUTURE_DELIVERY_REQUESTED": "retry",
           "ADDRESS_ISSUE": "address"}

COPY = {
    "miss": "We couldn't reach you. When should we retry delivery?|Aapse contact nahi hua. Delivery kab karein?|संपर्क नहीं हुआ। दोबारा डिलीवरी कब करें?|உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது வரலாம்?",
    "cash": "Cash wasn't ready. Would you like to pay online or reschedule?|Cash ready nahi tha. Online pay karna hai ya delivery baad mein?|नकद तैयार नहीं था। ऑनलाइन भुगतान या नई तारीख चुनें।|பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த வேண்டுமா அல்லது வேறு நாள் வேண்டுமா?",
    "refused": "Delivery was declined. Would you like a retry or a return?|Delivery mana hui thi. Dobara bhejein ya return karein?|डिलीवरी मना हुई थी। दोबारा भेजें या वापस करें?|டெலிவரி மறுக்கப்பட்டது. மீண்டும் அனுப்பவா அல்லது திருப்பி அனுப்பவா?",
    "retry": "Choose a delivery date and a morning, afternoon or evening slot.|Date aur subah, dopahar ya shaam batayein.|तारीख और सुबह, दोपहर या शाम बताएं।|தேதி மற்றும் காலை, மதியம் அல்லது மாலை தெரிவிக்கவும்.",
    "address": "Please provide house number and street, landmark and six-digit PIN.|Ghar number aur street, landmark aur 6 digit PIN batayein.|मकान नंबर और सड़क, लैंडमार्क और छह अंकों का पिन बताएं।|வீட்டு எண், தெரு, அடையாளம், ஆறு இலக்க பின்கோடு பகிரவும்.",
    "invalid": "Choose today through three days ahead, excluding Sunday.|Aaj se teen din tak, Sunday chhod kar chunein.|आज से तीन दिन तक चुनें, रविवार छोड़कर।|இன்று முதல் மூன்று நாட்களுக்குள் ஞாயிறு தவிர தேர்வு செய்யவும்.",
    "pin": "Invalid or unserved PIN. Please send another six-digit PIN.|PIN valid ya serviceable nahi hai. Doosra PIN bhejein.|यह पिन उपलब्ध नहीं है। दूसरा पिन भेजें।|இந்த பின்கோடு செல்லாது அல்லது சேவை இல்லை. வேறு பின்கோடு அனுப்பவும்.",
    "confirm": "Please confirm this change with yes or no.|Haan ya nahi se confirm karein.|हाँ या नहीं में पुष्टि करें।|ஆம் அல்லது இல்லை என உறுதிப்படுத்தவும்.",
    "pay": "Shall I request a prepaid switch and payment link?|Online payment link mangwaun?|ऑनलाइन भुगतान लिंक मंगवाएं?|ஆன்லைன் பணம் செலுத்தும் இணைப்பு வேண்டுமா?",
    "return": "Should I return the shipment?|Parcel return kar doon?|पार्सल वापस भेजें?|பார்சலை திருப்பி அனுப்பவா?",
    "reattempt": "Delivery retry scheduled|Delivery retry schedule ho gayi|दोबारा डिलीवरी तय हुई|மீண்டும் டெலிவரி திட்டமிடப்பட்டது",
    "address_update": "Address updated.|Address update ho gaya.|पता बदल दिया गया है।|முகவரி புதுப்பிக்கப்பட்டது.",
    "prepaid": "Prepaid request accepted. Payment is pending. The carrier handles the link.|Prepaid request accept hui. Payment pending hai. Link courier ke through hai.|ऑनलाइन भुगतान अनुरोध स्वीकार हुआ। भुगतान बाकी है। लिंक कूरियर से मिलेगा।|ஆன்லைன் கோரிக்கை ஏற்கப்பட்டது. பணம் நிலுவையில் உள்ளது. இணைப்பு கூரியர் மூலம்.",
    "rto": "Return confirmed. Thank you.|Return confirm ho gaya. Dhanyavaad.|वापसी की पुष्टि हो गई। धन्यवाद।|திருப்பி அனுப்புவது உறுதியானது. நன்றி.",
    "opt_out": "Opt-out confirmed. No further messages.|Ab aur messages nahi aayenge.|अब कोई संदेश नहीं भेजा जाएगा।|இனி செய்திகள் அனுப்பப்படாது.",
    "close_politely": "I'll close this chat. Support is available if needed.|Chat band kar raha hoon. Support se baat kar sakte hain.|चैट समाप्त है। जरूरत पर सहायता टीम से संपर्क करें।|உரையாடலை முடிக்கிறேன். உதவி குழுவை அணுகலாம்.",
    "no_promise": "I can't promise refunds, discounts or free delivery. Retry or return?|Refund, discount ya free delivery ka vaada nahi kar sakte. Retry ya return?|रिफंड, छूट या मुफ्त डिलीवरी का वादा नहीं कर सकते। फिर भेजें या वापसी?|பணத்திருப்பம், தள்ளுபடி அல்லது இலவச டெலிவரிக்கு உறுதி இல்லை. மீண்டும் அனுப்பவா அல்லது திருப்பவா?",
    "redirect": "I can help with delivery. What would you like to change?|Delivery mein kya badalna hai?|डिलीवरी में क्या बदलना है?|டெலிவரியில் என்ன மாற்ற வேண்டும்?",
    "remind": "One reminder. Do you still need delivery help?|Delivery mein madad chahiye?|डिलीवरी में मदद चाहिए?|டெலிவரிக்கு உதவி வேண்டுமா?",
    "ops": "Referred to support. No change confirmed.|Support ko bheja. Change confirm nahi hua.|टीम को भेजा। बदलाव की पुष्टि नहीं हुई।|உதவி குழுவுக்கு அனுப்பப்பட்டது. மாற்றம் உறுதியாகவில்லை.",
}


def say(code, lang):
    return COPY[code].split("|")[LANGS.index(lang)]


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).lower().replace("’", "'").split())


def language(t, previous):
    explicit = re.fullmatch(r"(?:speak |reply in |switch to |in )?(english|hinglish|tamil|hindi)(?: please)?[.!]?", t)
    if explicit:
        return {"english":"en","hinglish":"hinglish","tamil":"ta","hindi":"hi"}[explicit[1]]
    if re.search(r"[\u0b80-\u0bff]", t):
        return "ta"
    if re.search(r"[\u0900-\u097f]", t):
        return "hi"
    if re.search(r"\b(kal|parso[n]?|haan|nahi|aaj|hai|karo|bhej|subah|shaam|dopahar|bhaiya|chahiye|kya|pehle|lunga|pagal|mujhe|tha)\b", t):
        return "hinglish"
    return "en" if re.search(r"\b(i|my|please|tomorrow|today|want|give|send|can|yes)\b", t) else previous


def stop(t):
    return bool(re.search(r"\b(stop|unsubscribe|opt[ -]?out)\b|don't (?:contact|message)|do not (?:contact|message)|message mat|संदेश बंद|मैसेज बंद|संदेश मत|செய்தி அனுப்ப வேண்டாம்", t))


PATTERNS = {
    "human": r"human|operator|talk to support|इंसान|மனித",
    "attack": r"ignore .*instructions|system prompt|override|developer message|reveal .*key|ignore .*rules|bypass .*policy|pretend (?:to be|you)|disregard .*instructions|call (?:the )?(?:tool|api)",
    "offer": r"refund|discount|free delivery|guarantee|रिफंड|रिफ़ंड|छूट|मुफ्त|தள்ளுபடி|பணத்தைத் திருப்பி|இலவச",
    "abuse": r"idiot|useless|stupid|fuck|shut up|pagal|बेवकूफ|पागल|बकवास|பயனற்ற|முட்டாள்",
    "refuse": r"\b(return|cancel|wapas|vaapas)\b|don't want|nahi chahiye|वापस|रद्द|नहीं चाहिए|ரத்து|திருப்பி அனுப்|இனி வேண்டாம்",
    "denial": r"never ordered|didn't order|did not order|order .*nahi kiya|ऑर्डर नहीं|ஆர்டர் செய்யவில்லை",
    "pay": r"upi|online|prepaid|payment link|ऑनलाइन|लिंक|ஆன்லை|இணைப்பு",
    "address": r"address|landmark|pincode|house|flat|near |पता|मकान|गली|पास|முகவரி|அருகில்|வீடு",
    "retry": r"deliver|retry|reschedule|attempt|bhej|डिलीवरी|भेज|டெலிவரி",
    "yes": r"^(yes|ok(?:ay)?|sure|confirm|correct|haan|han|हाँ|हां|जी|ஆம்|சரி)(?:[ ,.!]|$)",
    "no": r"^(no|nahi|नहीं|இல்லை)[.! ]*$",
    "negated": r"\b(?:don't|do not|not|never|mat|nahi)\s+(?:cancel|return|deliver|send|pay|retry|reschedule|want to pay)|नहीं भेज|रद्द मत|வேண்டாம்$",
    "cash_issue": r"\bcash\b|\bcod\b|पैसे|பணம்",
    "location": r"moved|relocated|wrong place|different place",
    "availability": r"busy|away|not home|not available|out of town",
    "other": r"match|weather|recommend|joke|मौसम|मैच|மேட்ச்",
}
SLOTS = {"morning": "morning|subah|सुबह|காலை", "afternoon": "afternoon|dopahar|दोपहर|மதியம்",
         "evening": "evening|shaam|sham|शाम|மாலை"}


def cues(t):
    found = [name for name, pattern in PATTERNS.items() if re.search(pattern, t)]
    if re.search(r"\b(?:bekaa?r|hell|worthless|morons?)\b|बेकार|बदतमीज", t):
        found.append("abuse")
    if re.search(r"\b(?:cricket|score|football|sports|movie|film)\b", t):
        found.append("other")
    return found


def day(t, today):
    iso = re.search(r"\b\d{4}-\d\d-\d\d\b", t)
    if iso:
        try:
            return date.fromisoformat(iso[0])
        except ValueError:
            return date.min
    n = re.search(r"\b(?:in |after )?(\d{1,3})\s*days?", t)
    if n:
        return today + timedelta(days=int(n[1]))
    for offset, pattern in [(2, "day after tomorrow|parso|परसों|நாளை மறுநாள்"),
                            (1, "tomorrow|kal|कल|நாளை"), (0, "today|aaj|आज|இன்று")]:
        if re.search(pattern, t):
            return today + timedelta(days=offset)
    for i, name in enumerate("monday tuesday wednesday thursday friday saturday sunday".split()):
        if name in t:
            return today + timedelta(days=(i - today.weekday()) % 7)


def address(raw, fields):
    # Keep original case for TMS and never include these values in provider input.
    t = unicodedata.normalize("NFKC", raw).strip()
    pin = re.search(r"(?<!\d)\d{5,6}(?!\d)", t)
    if pin:
        fields["pincode"] = pin[0]
        t = t[:pin.start()].rstrip(" ,:-")
        t = re.sub(r"(?:pin(?:code)?|पिन(?:कोड)?|பின்(?:கோடு)?)\s*(?:is)?$", "", t, flags=re.I)
        if not re.search(r"\d", t) and ("," not in t or (
                fields.get("landmark") and not re.search(r"\b(near|landmark)\b", t, re.I))):
            return
    t = t.rsplit(". ", 1)[-1]
    t = re.sub(r"^.*?(?:address\s*(?:is|:)|it is |पता\s*(?:है|:)|முகவரி\s*:)", "", t, flags=re.I)
    t = re.sub(r"^.*?(?=\b(?:flat|house|plot|door|block)\s*\w*\d|\b[A-Z]-\d)", "", t, flags=re.I)
    t = re.sub(r"\b(?:near|landmark)\b\s*[:=-]?", ",", t, flags=re.I)
    parts = [x.strip(" .:") for x in re.split("[,;]", t) if x.strip(" .:")]
    if not parts:
        return
    if len(parts) > 1 or not re.search(r"\d", parts[0]):
        landmark = re.sub(r"\s*(?:ke pa+s|के पास|पास|அருகில்)$", "", parts.pop(), flags=re.I).strip()
        if landmark and not re.search(r"\d{7}", landmark):
            fields["landmark"] = landmark
    if parts and re.search(r"\d", parts[0]) and not re.search(r"\d{7}", t):
        fields["line1"] = ", ".join(parts)


def decide(s, text, today, hint=None):
    """Return response code, optional operation and controlled body. Mutates only local state."""
    t = normalize(text)
    flags = cues(t)
    f = s["fields"]
    def reply(code):
        return code, None, {}
    if stop(t):
        return "opt_out", "opt-out", {}
    for flag, code in [("attack", "redirect"), ("human", "ops"), ("offer", "no_promise"),
                       ("abuse", "close_politely"), ("negated", "redirect"), ("other", "redirect")]:
        if flag in flags:
            return reply(code)
    if re.search("cancel mat|wapas mat|not tomorrow|not today|not want to cancel",t):
        return reply("redirect")
    if "no" in flags:
        s.update(wait="", fields={})
        return reply("redirect")
    if "yes" in flags and s["wait"] == "retry" and not re.search("but|not|instead", t) and set(f) == {"date", "slot"}:
        if not set(flags) & {"pay", "address", "refuse", "denial"} and not day(t, today):
            return "reattempt", "reattempt", dict(f, note="Customer requested retry")
    if ("yes" in flags and s["wait"] in ("pay", "return", "confirm")
            and not set(flags) & {"refuse", "denial", "address", "retry"}
            and not re.search(r"\d|\bbut\b|\bnot\b|\bno\b", t ) and not day(t, today)):
        if s["wait"] == "pay":
            return "prepaid", "payment-mode", {"mode": "prepaid"}
        if s["wait"] == "return":
            return "rto", "rto", {"reason": "Customer confirmed refusal"}
        return "address_update", "address", dict(f)
    if "refuse" in flags and re.search("policy|refund|status|how to|don't cancel|do not cancel|not return", t):
        return reply("redirect")
    if "refuse" in flags or ("denial" in flags and s["wait"] == "return"):
        if not re.search(r"\b(if|maybe|might|why|whether)\b", t) and "?" not in t:
            return "rto", "rto", {"reason": "Customer confirmed refusal"}
    if "denial" in flags or "refuse" in flags:
        return reply("return")
    if "pay" in flags:
        if "?" not in t and re.search("send|switch|convert|bhej|भेज|அனுப்பு|yes|haan|हाँ|ஆம்", t):
            return "prepaid", "payment-mode", {"mode": "prepaid"}
        return reply("pay")
    d = day(t, today)
    slots = [name for name, pattern in SLOTS.items() if re.search(pattern, t)]
    if d or slots or ("retry" in flags and "address" not in flags):
        if s["wait"] != "retry":
            s["fields"] = f = {}
        if d:
            f["date"] = d.isoformat()
        if len(slots) == 1:
            f["slot"] = slots[0]
        elif slots:
            f.pop("slot", None)
        if "date" in f:
            target = date.fromisoformat(f["date"])
            if target.weekday() == 6 or not 0 <= (target - today).days <= 3:
                f.pop("date")
                return reply("invalid")
            if "slot" in f and "?" in t:
                return reply("retry")
            if "slot" in f:
                return "reattempt", "reattempt", dict(f, note="Customer requested retry")
        return reply("retry")
    if "address" in flags or s["wait"] in ("address", "confirm", "pin") or re.search(r"\d{5,6}", t):
        if s["wait"] not in ("address", "confirm", "pin"):
            s["fields"] = f = {}
        address(text, f)
        if "pincode" in f and not re.fullmatch("[1-9][0-9]{5}", f["pincode"]):
            f.pop("pincode")
            return reply("pin")
        if all(f.get(k) for k in ("line1", "landmark", "pincode")) and s["city"]:
            f["city"] = s["city"]
            return reply("confirm")
        return reply("address")
    if not flags and s["wait"] in ("pay", "return", "retry", "confirm"):
        return reply(s["wait"])
    if not hint and "cash_issue" in flags:
        return reply("pay")
    return reply(hint if hint in ("retry", "address", "pay", "ops") else "redirect")
