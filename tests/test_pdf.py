"""Lines from a PDF become running text again."""

import pytest

from openbook import pdf


@pytest.mark.parametrize(
    ("lines", "text"),
    [
        (["Der Schiffs\x02", "führer"], "Der Schiffsführer"),
        (["STOFF, FLÜS\x02", "SIG"], "STOFF, FLÜSSIG"),
        (["Die UN\x02", "Nummer"], "Die UN-Nummer"),
        (["Das Be\x02", "und Entladen"], "Das Be- und Entladen"),
        (["Der LC50-", "Wert"], "Der LC50-Wert"),
        (["0,83 -", "0,87"], "0,83 - 0,87"),
        (["Zellen oder -", "Batterien"], "Zellen oder -Batterien"),
    ],
)
def test_a_word_that_was_split_at_the_end_of_a_line(lines, text):
    assert pdf.flow(lines) == text


@pytest.mark.parametrize(
    ("words", "raised", "text"),
    [
        ("2 × 10", "-3", "2 × 10^-3"),
        ("Absatz 7.1.2.19.1", "1)", "Absatz 7.1.2.19.1 1)"),
        ("5 m", "3", "5 m3"),
    ],
)
def test_a_power_or_a_footnote_mark_does_not_become_a_digit(words, raised, text):
    line = pdf.Piece(100, 700, 150, 707, words, "Arial", 9)
    small = pdf.Piece(151, 703, 155, 708, raised, "Arial", 6)
    assert pdf.join([line, small]) == text
