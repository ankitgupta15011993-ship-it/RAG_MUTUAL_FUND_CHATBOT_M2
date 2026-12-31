"""Personal-data guard. Patterns are shared with the browser check in Phase 4."""

import re
import unicodedata

# Devanagari and Arabic-Indic digits are not folded by NFKC.
_DIGIT_TRANS = str.maketrans(
    "०१२३४५६७८९٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "012345678901234567890123456789",
)

_PAN_RE = re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_FOLIO_RE = re.compile(r"\b\d{4,16}\s*/\s*\d{1,4}\b")
_AADHAAR_GROUP_RE = re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b")
# Digit runs that may include common separators, but not letters.
_NUM_SEQ_RE = re.compile(r"\d(?:[\s().-]*\d){3,}")
_OTP_WORD_RE = re.compile(
    r"\b(?:otp|one[\s-]?time(?:\s+password)?|code|pin|password)\b",
    re.IGNORECASE,
)
_OTP_DIGITS_RE = re.compile(r"\d(?:[\s-]?\d){3,7}")


def normalize_pii_text(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text)
    return folded.translate(_DIGIT_TRANS)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _otp_nearby(text: str) -> bool:
    for match in _OTP_WORD_RE.finditer(text):
        start = max(0, match.start() - 24)
        end = min(len(text), match.end() + 24)
        window = text[start:end]
        for digits in _OTP_DIGITS_RE.finditer(window):
            n = len(_digits(digits.group()))
            if 4 <= n <= 8:
                return True
    return False


def _numeric_pii(text: str) -> bool:
    if _AADHAAR_GROUP_RE.search(text) or _FOLIO_RE.search(text):
        return True
    for match in _NUM_SEQ_RE.finditer(text):
        digits = _digits(match.group())
        n = len(digits)
        if n == 12:
            return True
        if n == 10 and digits[0] in "6789":
            return True
        if n == 11 and digits[0] == "0" and digits[1] in "6789":
            return True
        if n == 12 and digits.startswith("91") and digits[2] in "6789":
            return True
        if 9 <= n <= 18:
            return True
    return False


def has_pii(text: str) -> bool:
    """Return True when the text contains personal data that must not be processed."""
    if not text or not text.strip():
        return False
    normalized = normalize_pii_text(text)
    if _PAN_RE.search(normalized) or _EMAIL_RE.search(normalized):
        return True
    if _otp_nearby(normalized):
        return True
    return _numeric_pii(normalized)
