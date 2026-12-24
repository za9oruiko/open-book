"""The rules as numbered paragraphs, the way people cite them: 7.1.4.1.1, 1.2.1 "Haltezeit"."""

import re
from dataclasses import dataclass, replace
from itertools import takewhile
from pathlib import Path

import pypdfium2

from openbook import pdf

NUMBER = re.compile(r"^(\d\.\d+(?:\.\d+)*)(?:\s+(.*))?$")
PART = re.compile(r"\bTeil (\d)\b")
CHAPTER = re.compile(r"^(?:Teil (\d)|Kapitel (\d\.\d+))$")
PROVISION = re.compile(r"^(\d{2,3})\s+(\S.*)$")
EMPTY = re.compile(r"\((?:bleibt offen|gestrichen)\)$|(?:^|\s)[–-]$")  # numbers that are reserved or deleted
TERM_FONT = "BoldItalic"  # the regulations print every defined term this way
LETTER = re.compile(r"^[A-Z]$")  # the alphabet between the definitions
MARK = re.compile(r"(?:\d{1,2}|\*)\)")  # of a footnote

DEFINITIONS = "1.2.1"
PROVISIONS = "3.3.1"
LONGEST = 1500  # characters in one passage


@dataclass(frozen=True)
class Rule:
    number: str
    entry: str  # the term in 1.2.1 or the special provision in 3.3.1, otherwise empty
    title: str
    path: str  # titles of the sections around it
    text: str
    page: int


def _key(number: str) -> tuple[int, ...]:
    """Reading order. In chapter 2.2 the third number is a class: 2.2.43 (class 4.3) comes before 2.2.7."""
    key = [int(n) for n in number.split(".")]
    if key[:2] == [2, 2] and len(key) > 2 and key[2] < 10:
        key[2] *= 10
    return tuple(key)


def _blocks(lines: list[pdf.Line], number: str = "") -> list[list[pdf.Line]]:
    """Lines that belong together. A block starts after a visible gap, on a new page or with a provision."""
    out: list[list[pdf.Line]] = []
    for line in lines:
        before = out[-1][-1] if out else None
        close = before and before.page == line.page and abs(before.top - line.top) < 16
        if close and not _is_full(out[-1]) and not (number == PROVISIONS and _provision(line)):
            out[-1].append(line)
        else:
            out.append([line])
    return out


def _is_full(block: list[pdf.Line]) -> bool:
    """Long paragraphs are cut after a sentence, if one ends in time, and never inside a word."""
    length, end = sum(len(line.text) for line in block), block[-1].text
    if end.endswith((".", ";", ":")):
        return length > 0.6 * LONGEST
    return length > LONGEST - 200 and not end.endswith(pdf.HYPHEN)


def _body(page: pypdfium2.PdfPage, number: int) -> tuple[int, list[pdf.Line]]:
    """The part of the regulations a page belongs to and its lines without header and footer."""
    height = page.get_size()[1]
    lines = pdf.lines(page, number)
    head = " ".join(line.text for line in lines if line.top > height - 55)
    part = PART.search(head)
    return int(part[1]) if part else 0, [
        line for line in lines if line.bottom > 50 and line.top < height - 55
    ]


def parse(path: Path, skip: set[int]) -> list[Rule]:
    """Every numbered paragraph with its text. `skip` holds the pages of the substance tables."""
    document = pypdfium2.PdfDocument(path)
    found: list[tuple[str, list[pdf.Line]]] = []
    chapters: dict[str, list[pdf.Line]] = {}
    chapter = ""
    for n in range(1, len(document) + 1):
        if n in skip:
            continue
        part, lines = _body(document[n - 1], n)
        if not part:
            continue
        lines, notes = _footnotes(lines)
        for line in lines:
            heading = CHAPTER.match(line.text)
            if heading:
                chapter = heading[1] or heading[2]
                chapters[chapter] = []
                continue
            match = NUMBER.match(line.text)
            if (
                match
                and line.x < 100
                and int(match[1][0]) == part
                and (not found or _key(match[1]) > _key(found[-1][0]))
            ):
                found.append((match[1], []))
                chapter = ""
                if match[2]:
                    found[-1][1].append(_without(line, match[2]))
            elif chapter:
                chapters[chapter].append(line)
            elif found and not (found[-1][0] == DEFINITIONS and LETTER.match(line.text)):
                found[-1][1].append(line)
        for mark, note in notes:
            _attach(note, mark, found)
    titles = {}
    for number, lines in chapters.items():
        heading, *notes = [lines] if len(number) == 1 else _blocks(lines)
        titles[number] = _flow(heading)
        if notes:  # what a chapter says before its first paragraph is cited by the number of the chapter
            found.append((number, [line for block in notes for line in block]))
    mend = pdf.hyphens(path)
    return [
        replace(rule, **{part: mend(getattr(rule, part)) for part in ("entry", "title", "path", "text")})
        for rule in _rules(sorted(found, key=lambda rule: _key(rule[0])), titles)
    ]


def _marks(line: pdf.Line) -> list[str]:
    """The footnote marks in a line, small and with a bracket: "3)" or "*)"."""
    return MARK.findall("".join(piece.text if piece.size < 7 else " " for piece in line.pieces))


def _footnotes(lines: list[pdf.Line]) -> tuple[list[pdf.Line], list[tuple[str, list[pdf.Line]]]]:
    """Takes the footnotes from the foot of a page. The first one repeats a mark from the text above."""
    body: list[pdf.Line] = []
    notes: list[tuple[str, list[pdf.Line]]] = []
    seen: set[str] = set()
    for line in lines:
        marks = _marks(line)
        if marks and line.text.startswith(marks[0]) and (notes or marks[0] in seen):
            notes.append((marks[0], []))
        (notes[-1][1] if notes else body).append(line)
        seen.update(marks)
    return body, notes


def _attach(note: list[pdf.Line], mark: str, found: list[tuple[str, list[pdf.Line]]]) -> None:
    """Puts a footnote behind the paragraph or entry that has its mark."""
    page = note[0].page
    for number, lines in reversed(found):
        for i, line in enumerate(lines):
            if line.page == page and mark in _marks(line):
                later = range(i + 1, len(lines))
                end = next((k for k in later if _entry(number, [lines[k]])), len(lines))
                lines[end:end] = note
                return
    found[-1][1].extend(note)


def _path(number: str, titles: dict[str, str]) -> str:
    parents = [number.rsplit(".", cut)[0] for cut in range(number.count("."), 0, -1)]
    return " > ".join(titles[parent] for parent in parents if titles.get(parent))


def _without(line: pdf.Line, text: str) -> pdf.Line:
    return pdf.Line(line.page, 128, line.top, line.bottom, text, line.pieces)


def _rules(found: list[tuple[str, list[pdf.Line]]], titles: dict[str, str]) -> list[Rule]:
    out = []
    parents = {number.rsplit(".", 1)[0] for number, _ in found}
    for number, lines in found:
        blocks = _blocks(lines, number)
        if blocks and _is_title(blocks[0]) and (len(blocks) > 1 or number in parents):
            titles[number] = _flow(blocks.pop(0))
        if not blocks or len(blocks) == 1 and EMPTY.search(_flow(blocks[0])):
            continue
        path, title = _path(number, titles), titles.get(number, "")
        entry = ""
        for block in blocks:
            text = _flow(block)
            start = _entry(number, block)
            if start and EMPTY.search(text):
                continue
            entry = start or entry
            last = out[-1] if out else None
            joined = f"{last.text}\n{text}" if last else ""
            if last and (last.number, last.entry) == (number, entry) and not start and len(joined) <= LONGEST:
                out[-1] = Rule(number, entry, title, path, joined, last.page)
            else:
                out.append(Rule(number, entry, title, path, text, block[0].page))
    return out


def _flow(block: list[pdf.Line]) -> str:
    return pdf.flow([line.text for line in block])


def _is_title(block: list[pdf.Line]) -> bool:
    text = _flow(block)
    return len(text) < 200 and not re.search(r"[.:;,]$", text)


def _entry(number: str, block: list[pdf.Line]) -> str:
    """Paragraphs that are long lists are cited by the entry: a defined term, a special provision."""
    if number == DEFINITIONS:
        return _term(block)
    return _provision(block[0]) if number == PROVISIONS else ""


def _provision(line: pdf.Line) -> str:
    match = PROVISION.match(line.text)
    return match[1] if match and line.x < 110 else ""


def _term(block: list[pdf.Line]) -> str:
    """The words in the font of defined terms at the start of a block. Long terms run over several lines."""
    out = []
    for line in block:
        term = list(takewhile(lambda piece: TERM_FONT in piece.font, line.pieces))
        out.append(pdf.join(term))
        if len(term) < len(line.pieces):
            break
    return pdf.flow([part for part in out if part]).rstrip(": ")
