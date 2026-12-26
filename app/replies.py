"""Every sentence a customer can receive. Nothing else in the app writes customer text."""

WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "ta": ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"],
}
MONTHS = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "hi": ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "ta": ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
}
SLOTS = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}
FIELDS = {
    "en": {"line1": "house or flat number with street", "landmark": "a nearby landmark", "pincode": "the 6-digit pincode"},
    "hinglish": {"line1": "ghar ya flat number aur gali", "landmark": "paas ka landmark", "pincode": "6 digit ka pincode"},
    "hi": {"line1": "घर या फ्लैट नंबर और गली", "landmark": "पास का लैंडमार्क", "pincode": "6 अंकों का पिनकोड"},
    "ta": {"line1": "வீட்டு எண் மற்றும் தெரு", "landmark": "அருகிலுள்ள அடையாளம்", "pincode": "6 இலக்க பின்கோடு"},
}
REASONS = {
    "CUSTOMER_NOT_REACHABLE": {"en": "we could not reach you", "hi": "आपसे संपर्क नहीं हो पाया", "ta": "உங்களைத் தொடர்பு கொள்ள முடியவில்லை"},
    "ADDRESS_ISSUE": {"en": "the courier could not find your address", "hi": "कूरियर को आपका पता नहीं मिला", "ta": "கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை"},
    "FUTURE_DELIVERY_REQUESTED": {"en": "you asked for another day", "hi": "आपने किसी और दिन के लिए कहा था", "ta": "வேறு நாளில் வேண்டும் என்று கேட்டிருந்தீர்கள்"},
    "CUSTOMER_REFUSED": {"en": "the order was not accepted", "hi": "ऑर्डर लिया नहीं गया", "ta": "ஆர்டர் ஏற்கப்படவில்லை"},
    "COD_NOT_READY": {"en": "the cash payment was not ready", "hi": "नकद भुगतान तैयार नहीं था", "ta": "பணம் தயாராக இல்லை"},
}
QUESTIONS = {
    "CUSTOMER_NOT_REACHABLE": {
        "en": "Which day should we come again, and in the morning, afternoon or evening?",
        "hi": "हम दोबारा किस दिन आएँ, और सुबह, दोपहर या शाम में?",
        "ta": "மீண்டும் எந்த நாள் வர வேண்டும்? காலை, மதியம் அல்லது மாலை?"},
    "ADDRESS_ISSUE": {
        "en": "Please send your house number and street, a nearby landmark and the 6-digit pincode.",
        "hi": "कृपया अपना घर नंबर और गली, पास का लैंडमार्क और 6 अंकों का पिनकोड भेजें।",
        "ta": "உங்கள் வீட்டு எண் மற்றும் தெரு, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு ஆகியவற்றை அனுப்புங்கள்."},
    "CUSTOMER_REFUSED": {
        "en": "Would you like us to try the delivery again?",
        "hi": "क्या आप चाहते हैं कि हम दोबारा डिलीवरी की कोशिश करें?",
        "ta": "மீண்டும் டெலிவரி செய்ய முயற்சிக்கலாமா?"},
    "COD_NOT_READY": {
        "en": "Would you like to pay online, or pay cash on another day? If cash, tell us the day and time.",
        "hi": "क्या आप ऑनलाइन भुगतान करेंगे या किसी और दिन नकद देंगे? नकद के लिए दिन और समय बताएँ।",
        "ta": "ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது வேறு நாளில் பணமாகத் தருகிறீர்களா? பணம் என்றால் நாள் மற்றும் நேரத்தைச் சொல்லுங்கள்."},
}
QUESTIONS["FUTURE_DELIVERY_REQUESTED"] = QUESTIONS["CUSTOMER_NOT_REACHABLE"]
OPENING = {
    "en": "Hello from {brand}. We could not deliver your order ({item}) because {reason}. {question} Reply STOP to stop messages.",
    "hi": "{brand} की ओर से नमस्ते। आपका ऑर्डर ({item}) डिलीवर नहीं हो सका क्योंकि {reason}। {question} मैसेज बंद करने के लिए STOP लिखें।",
    "ta": "{brand} சார்பாக வணக்கம். உங்கள் ஆர்டரை ({item}) டெலிவரி செய்ய முடியவில்லை, ஏனெனில் {reason}. {question} மெசேஜ்களை நிறுத்த STOP என்று அனுப்புங்கள்.",
}

TEXTS = {
    "ask_when": {
        "en": "Which day should we deliver, and in the morning, afternoon or evening?",
        "hinglish": "Kis din deliver karein, aur subah, dopahar ya shaam mein?",
        "hi": "किस दिन डिलीवर करें, और सुबह, दोपहर या शाम में?",
        "ta": "எந்த நாள் டெலிவரி செய்ய வேண்டும்? காலை, மதியம் அல்லது மாலை?"},
    "ask_date": {
        "en": "Which day should we deliver? We can come in the {slot}, from today up to 3 days ahead, but not on Sunday.",
        "hinglish": "{slot} theek hai. Kis din deliver karein? Aaj se 3 din tak, Sunday chhodkar.",
        "hi": "{slot} ठीक है। किस दिन डिलीवर करें? आज से 3 दिन तक, रविवार को छोड़कर।",
        "ta": "{slot} சரி. எந்த நாள் டெலிவரி செய்ய வேண்டும்? இன்று முதல் 3 நாட்களுக்குள், ஞாயிறு தவிர."},
    "ask_slot": {
        "en": "For {day}, should we come in the morning, afternoon or evening?",
        "hinglish": "{day} ko subah, dopahar ya shaam, kab aayein?",
        "hi": "{day} को सुबह, दोपहर या शाम, कब आएँ?",
        "ta": "{day} அன்று காலை, மதியம் அல்லது மாலை, எப்போது வரலாம்?"},
    "confirm_reattempt": {
        "en": "We will deliver on {day}, in the {slot}. Is that correct? Reply YES to confirm.",
        "hinglish": "Hum {day} ko {slot} mein deliver karenge. Kya yeh sahi hai? Confirm karne ke liye HAAN likhein.",
        "hi": "हम {day} को {slot} में डिलीवर करेंगे। क्या यह सही है? पक्का करने के लिए हाँ लिखें।",
        "ta": "{day} அன்று {slot} டெலிவரி செய்வோம். இது சரியா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."},
    "why_sunday": {
        "en": "We do not deliver on Sunday. The nearest day is {day}.",
        "hinglish": "Sunday ko delivery nahi hoti. Sabse paas ka din {day} hai.",
        "hi": "रविवार को डिलीवरी नहीं होती। सबसे नज़दीकी दिन {day} है।",
        "ta": "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. அடுத்த அருகிலுள்ள நாள் {day}."},
    "why_window": {
        "en": "We can only book from today up to 3 days ahead. The nearest day is {day}.",
        "hinglish": "Hum aaj se sirf 3 din aage tak book kar sakte hain. Sabse paas ka din {day} hai.",
        "hi": "हम आज से केवल 3 दिन आगे तक बुक कर सकते हैं। सबसे नज़दीकी दिन {day} है।",
        "ta": "இன்று முதல் 3 நாட்களுக்குள் மட்டுமே பதிவு செய்ய முடியும். அருகிலுள்ள நாள் {day}."},
    "why_slot_over": {
        "en": "That time has already passed today. The next one is {day}, in the {slot}.",
        "hinglish": "Aaj woh time nikal chuka hai. Agla time {day}, {slot} hai.",
        "hi": "आज वह समय निकल चुका है। अगला समय {day}, {slot} है।",
        "ta": "இன்று அந்த நேரம் கடந்துவிட்டது. அடுத்த நேரம் {day}, {slot}."},
    "done_reattempt": {
        "en": "Done. Your delivery is booked for {day}, in the {slot}. Thank you!",
        "hinglish": "Ho gaya. Aapki delivery {day} ko {slot} mein book ho gayi hai. Dhanyavaad!",
        "hi": "हो गया। आपकी डिलीवरी {day} को {slot} में बुक हो गई है। धन्यवाद!",
        "ta": "முடிந்தது. உங்கள் டெலிவரி {day} அன்று {slot} பதிவு செய்யப்பட்டது. நன்றி!"},
    "uncertain": {
        "en": "We have noted your request. Our system is slow right now, so our team will confirm it shortly.",
        "hinglish": "Aapki request note kar li hai. System abhi slow hai, hamari team jaldi confirm karegi.",
        "hi": "आपका अनुरोध नोट कर लिया है। सिस्टम अभी धीमा है, हमारी टीम जल्द ही पुष्टि करेगी।",
        "ta": "உங்கள் கோரிக்கையைக் குறித்துக்கொண்டோம். சிஸ்டம் இப்போது மெதுவாக உள்ளது, எங்கள் குழு விரைவில் உறுதி செய்யும்."},
    "ask_address": {
        "en": "Please send {fields}.",
        "hinglish": "Kripya {fields} bhejein.",
        "hi": "कृपया {fields} भेजें।",
        "ta": "தயவுசெய்து {fields} அனுப்புங்கள்."},
    "bad_pincode": {
        "en": "That pincode does not look right. It must have exactly 6 digits.",
        "hinglish": "Yeh pincode sahi nahi lag raha. Pincode mein poore 6 digit hone chahiye.",
        "hi": "यह पिनकोड सही नहीं लग रहा। पिनकोड में पूरे 6 अंक होने चाहिए।",
        "ta": "இந்த பின்கோடு சரியாகத் தெரியவில்லை. பின்கோட்டில் சரியாக 6 இலக்கங்கள் இருக்க வேண்டும்."},
    "unserviceable": {
        "en": "Sorry, we do not deliver to pincode {pincode}. Do you have another address or pincode we can use?",
        "hinglish": "Maaf kijiye, pincode {pincode} par delivery nahi hoti. Kya koi doosra address ya pincode hai?",
        "hi": "माफ़ कीजिए, पिनकोड {pincode} पर डिलीवरी नहीं होती। क्या कोई दूसरा पता या पिनकोड है?",
        "ta": "மன்னிக்கவும், பின்கோடு {pincode} க்கு டெலிவரி இல்லை. வேறு முகவரி அல்லது பின்கோடு உள்ளதா?"},
    "confirm_address": {
        "en": "New address: {line1}, landmark: {landmark}, {city} {pincode}. Is that correct? Reply YES to confirm.",
        "hinglish": "Naya address: {line1}, landmark: {landmark}, {city} {pincode}. Kya yeh sahi hai? Confirm karne ke liye HAAN likhein.",
        "hi": "नया पता: {line1}, लैंडमार्क: {landmark}, {city} {pincode}। क्या यह सही है? पक्का करने के लिए हाँ लिखें।",
        "ta": "புதிய முகவரி: {line1}, அடையாளம்: {landmark}, {city} {pincode}. இது சரியா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."},
    "done_address": {
        "en": "Done. Your address is updated.",
        "hinglish": "Ho gaya. Aapka address update ho gaya hai.",
        "hi": "हो गया। आपका पता अपडेट हो गया है।",
        "ta": "முடிந்தது. உங்கள் முகவரி புதுப்பிக்கப்பட்டது."},
    "confirm_prepaid": {
        "en": "We will change this order from cash to online payment. The payment link will come from the delivery system. Is that correct? Reply YES to confirm.",
        "hinglish": "Hum is order ko cash se online payment mein badal denge. Payment link delivery system se aayega. Kya yeh sahi hai? Confirm karne ke liye HAAN likhein.",
        "hi": "हम इस ऑर्डर को नकद से ऑनलाइन भुगतान में बदल देंगे। भुगतान लिंक डिलीवरी सिस्टम से आएगा। क्या यह सही है? पक्का करने के लिए हाँ लिखें।",
        "ta": "இந்த ஆர்டரை பணத்திலிருந்து ஆன்லைன் கட்டணமாக மாற்றுவோம். கட்டண லிங்க் டெலிவரி சிஸ்டத்திலிருந்து வரும். இது சரியா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."},
    "done_prepaid": {
        "en": "Done. This order is now set to online payment. The delivery system will send you the payment link.",
        "hinglish": "Ho gaya. Order ab online payment par hai. Payment link aapko delivery system se milega.",
        "hi": "हो गया। ऑर्डर अब ऑनलाइन भुगतान पर है। भुगतान लिंक आपको डिलीवरी सिस्टम से मिलेगा।",
        "ta": "முடிந்தது. ஆர்டர் இப்போது ஆன்லைன் கட்டணத்தில் உள்ளது. கட்டண லிங்க் டெலிவரி சிஸ்டத்திலிருந்து வரும்."},
    "confirm_rto": {
        "en": "We can cancel the delivery and return the order. Sometimes a family member has ordered it, so please check once. Should we return it? Reply YES to confirm.",
        "hinglish": "Hum delivery cancel karke order wapas bhej sakte hain. Kabhi kabhi ghar mein kisi aur ne order kiya hota hai, ek baar check kar lein. Kya wapas bhej dein? Confirm karne ke liye HAAN likhein.",
        "hi": "हम डिलीवरी रद्द करके ऑर्डर वापस भेज सकते हैं। कभी-कभी घर में किसी और ने ऑर्डर किया होता है, एक बार देख लें। क्या वापस भेज दें? पक्का करने के लिए हाँ लिखें।",
        "ta": "டெலிவரியை ரத்து செய்து ஆர்டரைத் திருப்பி அனுப்பலாம். சில நேரம் குடும்பத்தில் வேறு யாராவது ஆர்டர் செய்திருக்கலாம், ஒருமுறை பாருங்கள். திருப்பி அனுப்பலாமா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."},
    "done_rto": {
        "en": "Done. The order will be returned to the seller. You do not need to do anything.",
        "hinglish": "Ho gaya. Order seller ko wapas bhej diya jayega. Aapko kuch nahi karna hai.",
        "hi": "हो गया। ऑर्डर विक्रेता को वापस भेज दिया जाएगा। आपको कुछ नहीं करना है।",
        "ta": "முடிந்தது. ஆர்டர் விற்பனையாளருக்குத் திருப்பி அனுப்பப்படும். நீங்கள் எதுவும் செய்ய வேண்டியதில்லை."},
    "what_change": {
        "en": "No problem. What should we change? You can send a new day, time or address.",
        "hinglish": "Koi baat nahi. Kya badalna hai? Naya din, time ya address bhej dein.",
        "hi": "कोई बात नहीं। क्या बदलना है? नया दिन, समय या पता भेज दें।",
        "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்? புதிய நாள், நேரம் அல்லது முகவரியை அனுப்புங்கள்."},
    "no_promise": {
        "en": "Sorry, we cannot offer discounts, refunds or free delivery here. We can deliver again on a day you choose, or return the order. Which would you like?",
        "hinglish": "Maaf kijiye, yahan discount, refund ya free delivery nahi de sakte. Hum aapke chune hue din dobara deliver kar sakte hain ya order wapas bhej sakte hain. Aap kya chahenge?",
        "hi": "माफ़ कीजिए, यहाँ छूट, रिफंड या मुफ़्त डिलीवरी नहीं दे सकते। हम आपके चुने हुए दिन दोबारा डिलीवर कर सकते हैं या ऑर्डर वापस भेज सकते हैं। आप क्या चाहेंगे?",
        "ta": "மன்னிக்கவும், இங்கே தள்ளுபடி, பணம் திரும்பப் பெறுதல் அல்லது இலவச டெலிவரி தர முடியாது. நீங்கள் சொல்லும் நாளில் மீண்டும் டெலிவரி செய்யலாம் அல்லது ஆர்டரைத் திருப்பி அனுப்பலாம். எது வேண்டும்?"},
    "abuse": {
        "en": "We are sorry for the trouble. We will not disturb you further now. If you want help from our team, reply AGENT.",
        "hinglish": "Pareshani ke liye maaf kijiye. Abhi hum aapko aur pareshan nahi karenge. Hamari team se madad chahiye to AGENT likhein.",
        "hi": "परेशानी के लिए माफ़ कीजिए। अभी हम आपको और परेशान नहीं करेंगे। हमारी टीम से मदद चाहिए तो AGENT लिखें।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இப்போது உங்களை மேலும் தொந்தரவு செய்ய மாட்டோம். எங்கள் குழுவின் உதவி வேண்டுமானால் AGENT என்று அனுப்புங்கள்."},
    "opted_out": {
        "en": "You will not receive any more messages from us.",
        "hinglish": "Ab aapko hamari taraf se koi message nahi aayega.",
        "hi": "अब आपको हमारी ओर से कोई मैसेज नहीं आएगा।",
        "ta": "இனி எங்களிடமிருந்து உங்களுக்கு எந்த மெசேஜும் வராது."},
    "redirect": {
        "en": "I can only help with this delivery.",
        "hinglish": "Main sirf is delivery mein madad kar sakta hoon.",
        "hi": "मैं केवल इस डिलीवरी में मदद कर सकता हूँ।",
        "ta": "இந்த டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்."},
    "not_clear": {
        "en": "Sorry, I did not understand.",
        "hinglish": "Maaf kijiye, main samajh nahi paya.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया।",
        "ta": "மன்னிக்கவும், எனக்குப் புரியவில்லை."},
    "handoff": {
        "en": "Our team will take this forward and contact you here.",
        "hinglish": "Hamari team ab isse dekhegi aur yahin aapse baat karegi.",
        "hi": "हमारी टीम अब इसे देखेगी और यहीं आपसे बात करेगी।",
        "ta": "எங்கள் குழு இதைக் கவனித்து இங்கேயே உங்களைத் தொடர்பு கொள்ளும்."},
    "already_booked": {
        "en": "Your delivery is already booked for {day}, in the {slot}.",
        "hinglish": "Aapki delivery {day} ko {slot} mein pehle se book hai.",
        "hi": "आपकी डिलीवरी {day} को {slot} में पहले से बुक है।",
        "ta": "உங்கள் டெலிவரி {day} அன்று {slot} ஏற்கனவே பதிவு செய்யப்பட்டுள்ளது."},
    "change_to_ops": {
        "en": "A request for this order is already with the courier, so I cannot change it myself. Our team will check and contact you here.",
        "hinglish": "Is order ki request courier ke paas pehle se hai, isliye main khud nahi badal sakta. Hamari team check karke yahin bataegi.",
        "hi": "इस ऑर्डर का अनुरोध कूरियर के पास पहले से है, इसलिए मैं इसे खुद नहीं बदल सकता। हमारी टीम देखकर यहीं बताएगी।",
        "ta": "இந்த ஆர்டருக்கான கோரிக்கை ஏற்கனவே கூரியரிடம் உள்ளது, அதனால் என்னால் மாற்ற முடியாது. எங்கள் குழு பார்த்து இங்கேயே சொல்லும்."},
    "rejected_date": {
        "en": "Sorry, the courier could not accept that day.",
        "hinglish": "Maaf kijiye, courier us din nahi aa sakta.",
        "hi": "माफ़ कीजिए, कूरियर उस दिन नहीं आ सकता।",
        "ta": "மன்னிக்கவும், அந்த நாளில் கூரியர் வர முடியாது."},
    "rejected_address": {
        "en": "Sorry, the courier could not accept that address.",
        "hinglish": "Maaf kijiye, courier us address ko nahi le saka.",
        "hi": "माफ़ कीजिए, कूरियर उस पते को स्वीकार नहीं कर सका।",
        "ta": "மன்னிக்கவும், அந்த முகவரியை கூரியர் ஏற்கவில்லை."},
    "ask_pay": {
        "en": "Would you like to pay online, or pay cash on another day? If cash, tell us the day and time.",
        "hinglish": "Aap online pay karenge ya kisi aur din cash denge? Cash ke liye din aur time batayein.",
        "hi": "आप ऑनलाइन भुगतान करेंगे या किसी और दिन नकद देंगे? नकद के लिए दिन और समय बताएँ।",
        "ta": "ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது வேறு நாளில் பணமாகத் தருகிறீர்களா? பணம் என்றால் நாள் மற்றும் நேரத்தைச் சொல்லுங்கள்."},
    "ask_retry": {
        "en": "Would you like us to try the delivery again?",
        "hinglish": "Kya hum dobara delivery ki koshish karein?",
        "hi": "क्या हम दोबारा डिलीवरी की कोशिश करें?",
        "ta": "மீண்டும் டெலிவரி செய்ய முயற்சிக்கலாமா?"},
    "about_order": {
        "en": "This is about your {brand} order ({item}).",
        "hinglish": "Yeh aapke {brand} order ({item}) ke baare mein hai.",
        "hi": "यह आपके {brand} ऑर्डर ({item}) के बारे में है।",
        "ta": "இது உங்கள் {brand} ஆர்டர் ({item}) பற்றியது."},
    "welcome": {
        "en": "Thank you! Message us here if you need anything else for this delivery.",
        "hinglish": "Dhanyavaad! Is delivery ke liye aur kuch chahiye to yahin message karein.",
        "hi": "धन्यवाद! इस डिलीवरी के लिए और कुछ चाहिए तो यहीं मैसेज करें।",
        "ta": "நன்றி! இந்த டெலிவரிக்கு வேறு ஏதாவது வேண்டுமானால் இங்கே மெசேஜ் செய்யுங்கள்."},
    "reminder": {
        "en": "A reminder about your {brand} order ({item}): it is still waiting for your reply.",
        "hinglish": "Aapke {brand} order ({item}) ke liye yaad dila rahe hain: aapke jawab ka intezaar hai.",
        "hi": "आपके {brand} ऑर्डर ({item}) के लिए याद दिला रहे हैं: आपके जवाब का इंतज़ार है।",
        "ta": "உங்கள் {brand} ஆர்டர் ({item}) பற்றிய நினைவூட்டல்: உங்கள் பதிலுக்காகக் காத்திருக்கிறோம்."},
}


def day_text(day, language):
    # Hinglish uses English day and month names, as people do when typing it.
    names = language if language in WEEKDAYS else "en"
    return f"{WEEKDAYS[names][day.weekday()]}, {day.day} {MONTHS[names][day.month - 1]}"


def slot_text(slot, language):
    return SLOTS[language][slot]


def field_list(fields, language):
    return ", ".join(FIELDS[language][field] for field in fields)


def say(key, language, **values):
    text = TEXTS[key][language].format(**values)
    return text[:1].upper() + text[1:]


def item_text(ndr):
    items = ndr.raw.get("items") or [{}]
    return items[0].get("name") or "your item"


def opening(ndr):
    """Preferred language if we know it. If not, English plus Hindi, or Tamil in Tamil cities."""
    preferred = ndr.raw["customer"].get("preferred_language")
    tamil_city = ndr.raw["address"].get("city") in ("Chennai", "Coimbatore")
    languages = [preferred] if preferred in OPENING else ["en", "ta" if tamil_city else "hi"]
    reason = ndr.reason_code if ndr.reason_code in REASONS else "CUSTOMER_NOT_REACHABLE"
    return "\n\n".join(
        OPENING[language].format(brand=ndr.brand, item=item_text(ndr), reason=REASONS[reason][language],
                                 question=QUESTIONS[reason][language])
        for language in languages)
