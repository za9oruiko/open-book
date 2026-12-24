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
