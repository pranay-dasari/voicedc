"""Every sentence the agent speaks about an order is built here, never by the model (D4).

The Hindi, Kannada and Telugu wording has NOT been reviewed by a speaker.
Read-back templates (anything a clerk can say yes to) must not contain words the
confirmation gate treats as negatives, or speaker echo would refuse the clerk.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Literal, get_args

Language = Literal["en", "hi", "kn", "te"]
LANGUAGES: tuple[str, ...] = get_args(Language)

_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "read_back": "Order {order}, {customer}. {qty} of {total}. {after} pending. Save?",
        "read_back_partial": "Order {order}, {customer}. {qty} of {total} pending. "
        "{after} will remain. Save?",
        "similar": "A similar dispatch was recorded in the last 10 minutes.",
        "over": "Only {pending} {unit} are pending on order {order}. Shall I record {pending}?",
        "nothing_pending": "Nothing is pending on order {order}.",
        "order_cancelled": "Order {order} is cancelled.",
        "unit_mismatch": "Order {order} is in {unit}. Please give the quantity in {unit}.",
        "whole_number": "Please give a whole number of {unit}.",
        "not_found": "I could not find that order. Please repeat or spell the order number "
        "or customer name.",
        "need_search": "Which order or customer?",
        "choice": "order {order}, {customer}, with {pending} pending",
        "ambiguous": "I found {count} matching orders: {choices}. Which one?",
        "suggest": "I could not match that exactly. Did you mean {choices}?",
        "or": "or",
        "ask_order": "Which order?",
        "ask_quantity": "How many?",
        "kept_order": "Order {order}.",
        "kept_quantity": "{qty}.",
    },
    "hi": {
        "read_back": "ऑर्डर {order}, {customer}। {total} में से {qty}। {after} बाकी। सेव करूँ?",
        "read_back_partial": "ऑर्डर {order}, {customer}। बाकी {total} में से {qty}। "
        "इसके बाद {after} बाकी। सेव करूँ?",
        "similar": "पिछले 10 मिनट में ऐसा ही डिस्पैच दर्ज हुआ है।",
        "over": "ऑर्डर {order} पर सिर्फ {pending} {unit} बाकी हैं। {pending} दर्ज करूँ?",
        "nothing_pending": "ऑर्डर {order} पर बाकी: 0।",
        "order_cancelled": "ऑर्डर {order} रद्द है।",
        "unit_mismatch": "ऑर्डर {order} {unit} में है। मात्रा {unit} में बताइए।",
        "whole_number": "{unit} की पूरी संख्या बताइए।",
        "not_found": "वह ऑर्डर मिला नहीं। ऑर्डर नंबर या ग्राहक का नाम दोबारा बताइए।",
        "need_search": "कौन सा ऑर्डर या ग्राहक?",
        "choice": "ऑर्डर {order}, {customer}, {pending} बाकी",
        "ambiguous": "{count} ऑर्डर मिले: {choices}। कौन सा?",
        "suggest": "पूरा मेल नहीं मिला। क्या आपका मतलब {choices}?",
        "or": "या",
        "ask_order": "कौन सा ऑर्डर?",
        "ask_quantity": "कितने?",
        "kept_order": "ऑर्डर {order}।",
        "kept_quantity": "{qty}।",
    },
    "kn": {
        "read_back": "ಆರ್ಡರ್ {order}, {customer}. {total} ರಲ್ಲಿ {qty}. {after} ಬಾಕಿ. ಸೇವ್ ಮಾಡಲೇ?",
        "read_back_partial": "ಆರ್ಡರ್ {order}, {customer}. ಬಾಕಿ {total} ರಲ್ಲಿ {qty}. "
        "ನಂತರ {after} ಬಾಕಿ. ಸೇವ್ ಮಾಡಲೇ?",
        "similar": "ಕಳೆದ 10 ನಿಮಿಷಗಳಲ್ಲಿ ಇಂತಹದೇ ಡಿಸ್ಪ್ಯಾಚ್ ದಾಖಲಾಗಿದೆ.",
        "over": "ಆರ್ಡರ್ {order} ನಲ್ಲಿ {pending} {unit} ಮಾತ್ರ ಬಾಕಿ ಇದೆ. {pending} ದಾಖಲಿಸಲೇ?",
        "nothing_pending": "ಆರ್ಡರ್ {order} ನಲ್ಲಿ ಬಾಕಿ: 0.",
        "order_cancelled": "ಆರ್ಡರ್ {order} ರದ್ದಾಗಿದೆ.",
        "unit_mismatch": "ಆರ್ಡರ್ {order} {unit} ನಲ್ಲಿದೆ. ಪ್ರಮಾಣವನ್ನು {unit} ನಲ್ಲಿ ಹೇಳಿ.",
        "whole_number": "{unit} ಪೂರ್ಣ ಸಂಖ್ಯೆ ಹೇಳಿ.",
        "not_found": "ಆ ಆರ್ಡರ್ ಸಿಗಲಿಲ್ಲ. ಆರ್ಡರ್ ಸಂಖ್ಯೆ ಅಥವಾ ಗ್ರಾಹಕರ ಹೆಸರು ಮತ್ತೆ ಹೇಳಿ.",
        "need_search": "ಯಾವ ಆರ್ಡರ್ ಅಥವಾ ಗ್ರಾಹಕ?",
        "choice": "ಆರ್ಡರ್ {order}, {customer}, {pending} ಬಾಕಿ",
        "ambiguous": "{count} ಆರ್ಡರ್‌ಗಳು ಸಿಕ್ಕಿವೆ: {choices}. ಯಾವುದು?",
        "suggest": "ನಿಖರ ಹೊಂದಾಣಿಕೆ ಸಿಗಲಿಲ್ಲ. ನೀವು ಹೇಳಿದ್ದು {choices}?",
        "or": "ಅಥವಾ",
        "ask_order": "ಯಾವ ಆರ್ಡರ್?",
        "ask_quantity": "ಎಷ್ಟು?",
        "kept_order": "ಆರ್ಡರ್ {order}.",
        "kept_quantity": "{qty}.",
    },
    "te": {
        "read_back": "ఆర్డర్ {order}, {customer}. {total} లో {qty}. {after} పెండింగ్. సేవ్ చేయాలా?",
        "read_back_partial": "ఆర్డర్ {order}, {customer}. పెండింగ్ {total} లో {qty}. "
        "తర్వాత {after} పెండింగ్. సేవ్ చేయాలా?",
        "similar": "గత 10 నిమిషాల్లో ఇలాంటి డిస్పాచ్ నమోదైంది.",
        "over": "ఆర్డర్ {order} లో {pending} {unit} మాత్రమే పెండింగ్‌లో ఉన్నాయి. {pending} నమోదు చేయాలా?",
        "nothing_pending": "ఆర్డర్ {order} లో పెండింగ్: 0.",
        "order_cancelled": "ఆర్డర్ {order} రద్దయింది.",
        "unit_mismatch": "ఆర్డర్ {order} {unit} లో ఉంది. పరిమాణం {unit} లో చెప్పండి.",
        "whole_number": "{unit} పూర్తి సంఖ్య చెప్పండి.",
        "not_found": "ఆ ఆర్డర్ దొరకలేదు. ఆర్డర్ నంబర్ లేదా కస్టమర్ పేరు మళ్ళీ చెప్పండి.",
        "need_search": "ఏ ఆర్డర్ లేదా కస్టమర్?",
        "choice": "ఆర్డర్ {order}, {customer}, {pending} పెండింగ్",
        "ambiguous": "{count} ఆర్డర్లు దొరికాయి: {choices}. ఏది?",
        "suggest": "ఖచ్చితమైన సరిపోలిక దొరకలేదు. మీ ఉద్దేశం {choices}?",
        "or": "లేదా",
        "ask_order": "ఏ ఆర్డర్?",
        "ask_quantity": "ఎన్ని?",
        "kept_order": "ఆర్డర్ {order}.",
        "kept_quantity": "{qty}.",
    },
}

_PIECES = {"en": "pieces", "hi": "पीस", "kn": "ಪೀಸ್", "te": "పీస్‌లు"}


def number(value: Decimal) -> str:
    """40.000 -> "40", 2.500 -> "2.5"."""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def unit_name(language: str, unit: str) -> str:
    return _PIECES[language] if unit == "pieces" else unit


def say(language: str, key: str, **values: object) -> str:
    return _TEXT[language][key].format(**values)


def read_back(
    language: str,
    *,
    order: str,
    customer: str,
    qty: Decimal,
    ordered: Decimal,
    pending: Decimal,
    similar: bool,
) -> str:
    untouched = ordered == pending
    sentence = say(
        language,
        "read_back" if untouched else "read_back_partial",
        order=order,
        customer=customer,
        qty=number(qty),
        total=number(ordered if untouched else pending),
        after=number(pending - qty),
    )
    return f"{say(language, 'similar')} {sentence}" if similar else sentence


def list_choices(language: str, choices: Sequence[tuple[str, str, Decimal]]) -> str:
    """Each choice is (order_no, customer, pending)."""
    parts = [say(language, "choice", order=o, customer=c, pending=number(p)) for o, c, p in choices]
    if len(parts) == 1:
        return parts[0]
    return f"{', '.join(parts[:-1])}, {say(language, 'or')} {parts[-1]}"
