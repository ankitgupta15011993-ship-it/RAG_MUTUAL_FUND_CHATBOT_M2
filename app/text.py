"""Text helpers shared by ingestion, validation, and formatting."""

import re

# Abbreviations that are normally followed by more of the same sentence.
_ABBREVIATIONS = {
    "rs", "re", "inr", "no", "nos", "mr", "mrs", "ms", "dr", "st", "vs", "viz",
    "e.g", "i.e", "approx", "incl", "max", "min", "p.a", "w.e.f", "a/c",
}
# These can also end a sentence, so they only join when lowercase or a digit follows.
_SOFT_ABBREVIATIONS = {"etc", "ltd", "pvt", "co", "inc", "cr", "jan", "feb", "mar",
                       "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"}

_BOUNDARY_RE = re.compile(r"([.!?]+)[\"')\]]*\s+")


def _is_abbreviation(before: str, after: str) -> bool:
    match = re.search(r"([A-Za-z][A-Za-z./]*)$", before)
    if not match:
        return False
    word = match.group(1)
    lower = word.lower()
    if lower in _ABBREVIATIONS:
        return True
    if lower in _SOFT_ABBREVIATIONS:
        return after[:1].islower() or after[:1].isdigit()
    # Single initials such as "A. Kumar".
    return len(word) == 1 and word.isupper() and after[:1].isupper()


def split_sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    sentences, start = [], 0
    for m in _BOUNDARY_RE.finditer(text):
        after = text[m.end():]
        if m.group(1) == "." and _is_abbreviation(text[start:m.start()], after):
            continue
        sentences.append(text[start:m.end()].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def count_sentences(text: str) -> int:
    return len(split_sentences(text))


_URL_RE = re.compile(
    r"(https?://|www\.|\b[a-z0-9-]+\.(com|in|org|net|gov|io|co)\b)", re.IGNORECASE
)


def contains_url(text: str) -> bool:
    return bool(_URL_RE.search(text))
