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
    ("words", "raised", "rest", "text"),
    [
        ("2 × 10", "-3", "", "2 × 10^-3"),
        ("Absatz 7.1.2.19.1", "1)", ".", "Absatz 7.1.2.19.1 1)."),
        ("II B", "4)", "", "II B 4)"),
        ("(5 m", "3", ")", "(5 m3)"),
    ],
)
def test_powers_and_footnote_marks_do_not_change_what_they_follow(words, raised, rest, text):
    line = pdf.Piece(100, 700, 150, 708, words, "Arial", 9)
    small = pdf.Piece(150, 704, 154, 709, raised, "Arial", 6)
    end = pdf.Piece(154, 700, 156, 708, rest, "Arial", 9)
    assert pdf.join([line, small, end]) == text
