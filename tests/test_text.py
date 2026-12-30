import pytest

from app.text import count_sentences, split_sentences


@pytest.mark.parametrize("text,expected", [
    ("", 0),
    ("   ", 0),
    ("No trailing period", 1),
    ("The expense ratio is 0.73%.", 1),
    ("The minimum SIP is Rs. 500.", 1),
    ("The minimum SIP is Rs.500 per month.", 1),
    ("Charges, e.g. exit load, apply. See the source.", 2),
    ("One. Two! Three?", 3),
    ("One. Two. Three. Four.", 4),
    ("It tracks the NIFTY 50. The fee is 0.29%.", 2),
    ('The label is "Very High." Next sentence.', 2),
    ("Managed by A. Kumar.", 1),
    ("Run by HDFC AMC Ltd. It is large.", 2),
    ("Stocks, bonds, etc. are held.", 1),
    ("First line.\nSecond line.", 2),
])
def test_count_sentences(text, expected):
    assert count_sentences(text) == expected


def test_split_keeps_text():
    assert split_sentences("Fee is 1.5%.  Load is nil.") == ["Fee is 1.5%.", "Load is nil."]
