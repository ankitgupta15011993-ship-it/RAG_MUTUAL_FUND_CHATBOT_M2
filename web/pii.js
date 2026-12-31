/* Browser PII guard. Patterns match app/pipeline/pii.py and tests/fixtures/pii_cases.yaml. */
(function (root) {
  const DIGIT_MAP = {
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
  };

  const PAN_RE = /\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b/;
  const EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/;
  const FOLIO_RE = /\b\d{4,16}\s*\/\s*\d{1,4}\b/;
  const AADHAAR_GROUP_RE = /\b\d{4}[\s-]\d{4}[\s-]\d{4}\b/;
  const NUM_SEQ_RE = /\d(?:[\s().-]*\d){3,}/g;
  const OTP_WORD_RE = /\b(?:otp|one[\s-]?time(?:\s+password)?|code|pin|password)\b/gi;
  const OTP_DIGITS_RE = /\d(?:[\s-]?\d){3,7}/g;

  function normalizePiiText(text) {
    const folded = String(text || "").normalize("NFKC");
    return folded.replace(/[०-९٠-٩۰-۹]/g, (ch) => DIGIT_MAP[ch] || ch);
  }

  function digits(value) {
    return String(value).replace(/\D/g, "");
  }

  function otpNearby(text) {
    OTP_WORD_RE.lastIndex = 0;
    let match;
    while ((match = OTP_WORD_RE.exec(text))) {
      const start = Math.max(0, match.index - 24);
      const end = Math.min(text.length, match.index + match[0].length + 24);
      const window = text.slice(start, end);
      OTP_DIGITS_RE.lastIndex = 0;
      let digitMatch;
      while ((digitMatch = OTP_DIGITS_RE.exec(window))) {
        const n = digits(digitMatch[0]).length;
        if (n >= 4 && n <= 8) return true;
      }
    }
    return false;
  }

  function numericPii(text) {
    if (AADHAAR_GROUP_RE.test(text) || FOLIO_RE.test(text)) return true;
    NUM_SEQ_RE.lastIndex = 0;
    let match;
    while ((match = NUM_SEQ_RE.exec(text))) {
      const value = digits(match[0]);
      const n = value.length;
      if (n === 12) return true;
      if (n === 10 && "6789".includes(value[0])) return true;
      if (n === 11 && value[0] === "0" && "6789".includes(value[1])) return true;
      if (n === 12 && value.startsWith("91") && "6789".includes(value[2])) return true;
      if (n >= 9 && n <= 18) return true;
    }
    return false;
  }

  function hasPii(text) {
    if (!text || !String(text).trim()) return false;
    const normalized = normalizePiiText(text);
    if (PAN_RE.test(normalized) || EMAIL_RE.test(normalized)) return true;
    if (otpNearby(normalized)) return true;
    return numericPii(normalized);
  }

  root.hasPii = hasPii;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { hasPii };
  }
})(typeof window !== "undefined" ? window : globalThis);
