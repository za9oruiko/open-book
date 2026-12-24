"""A question about a substance brings the rules along that the table itself points to."""

import pytest
from conftest import row

from openbook import details

ROW = [row("9003", "MUSTERSTOFF", "I", "0")]


@pytest.mark.parametrize(
    ("question", "sections"),
    [
        ("Wie viele Kegel braucht ein Schiff mit UN 9003?", ["7.1.5"]),
        ("Braucht man für UN 9003 ein Atemschutzgerät?", ["8.1.5"]),
        ("Braucht ein Schiff mit 500 kg UN 9003 einen Kegel?", ["7.1.5", "1.1.3.6"]),
        ("Zu welcher Klasse gehört UN 9003?", []),
    ],
)
def test_related_sections(question, sections):
    assert details.related(question, ROW) == sections


def test_a_mass_alone_says_nothing_about_a_substance():
    assert details.related("Darf ein Matrose 25 kg heben?", []) == []
