"""The two official PDFs, read and compared with what they say about themselves."""

import hashlib
import random
import re
from collections import Counter

import pypdfium2
import pytest

from openbook import exam, pdf, rules, sources

# Lines that say nothing on their own: "Kapitel 1.2" and numbers that are reserved or deleted.
EMPTY = re.compile(r"^(Teil \d|Kapitel \d\.\d+)$|\((bleibt offen|gestrichen)\)$|^[\d. ]+[–-]$")


def test_every_letter_is_read_exactly_once(questions, substances):
    """On every page of the catalogue and of the rules."""
    for source in (sources.EXAM, sources.RULES):
        for number, page in enumerate(pypdfium2.PdfDocument(source.path), 1):
            letters = page.get_textpage().get_text_range().replace("\ufffe", pdf.HYPHEN).translate(pdf.SIGNS)
            read = "".join("".join(piece.text.split()) for piece in pdf.pieces(page))
            assert Counter(read) == Counter("".join(letters.split())), (source.file, number)


def test_every_valid_question_is_read(questions):
    assert len(questions) == 691
    assert Counter(q.part for q in questions) == {"general": 319, "dry cargo": 173, "tank vessel": 199}
    for q in questions:
        assert list(q.options) == list("ABCD"), q.id
        assert all(q.options.values()) and len(q.text) > 10, q.id


def test_page_numbers_and_headings_are_not_part_of_a_question(questions):
    for q in questions:
        for text in (q.text, *q.options.values()):
            assert not re.search(rf"\s({q.page}|{q.page + 1})$|Prüfungsziel \d|Nummer Quelle", text), q.id
            assert not re.search(r"^,|\s,|,,", text), q.id  # a comma in its own piece of the PDF


@pytest.mark.parametrize("vessel", exam.MATRIX)
def test_a_paper_has_thirty_different_questions(questions, vessel):
    paper = exam.paper(questions, vessel, random.Random(1))
    assert len({q.id for q in paper}) == 30
    assert {q.part for q in paper} == {"general", vessel}


def test_no_sign_without_a_meaning_is_left(questions, regulations, substances):
    """The regulations print "≤" in a font with codes of its own."""
    everything = f"{questions} {regulations} {substances[0]}"
    assert "Flammpunkt ≤ 60 °C" in everything
    assert not re.search("[\ue000-\uf8ff]", everything)


def test_names_in_capitals_keep_their_hyphen_at_the_end_of_a_line(questions, regulations, substances):
    everything = f"{questions} {regulations} {substances[0]}"
    assert "ES-TRIN" in everything and "LITHIUM-IONEN-BATTERIEN" in everything
    assert not re.search("ESTRIN|IONENBATTERIEN|LITHIUMMETALL", everything)


def test_numbers_are_not_torn_apart(regulations):
    everything = " ".join(rule.text for rule in regulations)
    assert "siehe Absatz 5.1.5.1.4 a)" in everything
    assert "von mehr als 0,45 m3 (450 Liter)" in everything  # the "3" is a piece of its own
    assert not re.search(r"\d \.\d", everything)


def test_no_line_of_the_rules_is_lost(regulations, substances):
    """Every line is in a paragraph or a title, apart from one heading over deleted paragraphs."""

    def letters(text: str) -> str:
        return re.sub(r"[\W_]+", "", text)

    whole = letters(" ".join(f"{rule.path} {rule.title} {rule.text}" for rule in regulations))
    document = pypdfium2.PdfDocument(sources.RULES.path)
    lost = []
    for number in range(regulations[0].page, regulations[-1].page + 1):
        page = document[number - 1]
        for line in pdf.lines(page, number) if number not in substances[1] else ():
            text = re.sub(r"^\d\.[\d.]+(\s|$)", "", line.text)
            inside = line.bottom > 50 and line.top < page.get_size()[1] - 55  # without header and footer
            if inside and not EMPTY.search(line.text) and letters(text) not in whole:
                lost.append(line.text)
    assert [text.split()[0] for text in lost] == ["1.6.9"]


def test_long_lists_are_cited_by_their_entries(regulations):
    terms = {rule.entry for rule in regulations if rule.number == rules.DEFINITIONS}
    assert {"Entlader", "Schüttgut-Container", "UN-Nummer", "Geschützter Bereich"} <= terms
    assert not {"Außerdem", "Typ G", "Zone 1"} & terms  # these words also stand before a colon
    provisions = {rule.entry: rule.text for rule in regulations if rule.number == rules.PROVISIONS}
    assert all(text.startswith(entry) for entry, text in provisions.items() if entry in {"302", "584", "638"})
    assert {"302", "584", "638"} <= set(provisions) and "585" not in provisions  # 585 is deleted


def test_a_footnote_stands_under_the_paragraph_that_has_its_mark(regulations):
    """Printed, it stands at the foot of the page, below other paragraphs."""

    def owner(words: str) -> set[tuple[str, str]]:
        return {(rule.number, rule.entry) for rule in regulations if words in rule.text}

    assert owner("Für UN 1845 Kohlendioxid, fest (Trockeneis) siehe Abschnitt 5.5.3") == {("2.2.9.1.14", "")}
    assert owner("Siehe insbesondere Teil C der Richtlinie 2001/18/EG") == {("3.3.1", "637")}


def test_rules_are_read_in_order_and_with_text(regulations):
    assert len(regulations) == 3330
    text = "\n".join(rule.text for rule in regulations)  # the same on every computer, whatever fonts it has
    assert hashlib.sha256(text.encode()).hexdigest().startswith("f2d2e428d8184baa")
    assert all(rule.text and rule.page for rule in regulations)
    assert max(len(rule.text) for rule in regulations) < 1600
    assert not any(rule.text.endswith("-") for rule in regulations)  # never cut inside a word
    assert len({rule.number for rule in regulations}) > 2000


def test_every_paragraph_the_exam_names_exists(questions, regulations, substances):
    """The catalogue names 3.2.3.4 as a source four times. The 2025 rules have no such paragraph."""
    known = {rule.number for rule in regulations} | {"3.2.1", "3.2.3.2"}
    missing = {
        number
        for q in questions
        for number in q.rules
        if not any(k == number or k.startswith(number + ".") for k in known)
    }
    assert missing == {"3.2.3.4"}


def test_known_rows_of_the_substance_table(substances):
    rows = {(s.table, s.un): s for s in reversed(substances[0])}
    petrol = rows["A", "1203"]
    assert petrol.name.startswith("BENZIN")
    assert (petrol.cells["3a"], petrol.cells["4"], petrol.cells["7a"], petrol.cells["12"]) == (
        "3",
        "II",
        "1 L",
        "1",
    )
    assert rows["A", "1435"].cells["11"] == "LO03 HA07, HA08 IN01, IN03"  # three narrow columns, two lines
    assert rows["C", "1055"].cells["15"] == "T2 1) 12)"  # class T2 and two footnotes, not "T21"
    assert Counter(s.table for s in substances[0]) == {"A": 2946, "C": 678}
