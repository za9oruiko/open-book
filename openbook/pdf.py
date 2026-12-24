"""Lines of text with their position on the page, in reading order."""

import ctypes
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from pathlib import Path

import pypdfium2
from pypdfium2 import raw

HYPHEN = "\x02"  # a hyphen at the end of a line

# The fonts Symbol and Wingdings have codes of their own. Without this table "≤ 60 °C" cannot be read.
SIGNS = str.maketrans(
    "\uf03c\uf03e\uf0a3\uf0b3\uf0b0\uf0b1\uf0b4\uf0d7\uf0e5\uf06f\uf07f\uf090"
    "\uf061\uf062\uf064\uf065\uf067\uf06d\uf06e\uf073\uf0e6\uf0e7\uf0e8\uf0f6\uf0f7\uf0f8",
    "<>≤≥°±×·∑□□□αβδεγµνσ⎛⎜⎝⎞⎟⎠",
)


class NoFonts(pypdfium2.PdfSysfontBase):
    """The rules are printed in Arial, but the PDF does not contain it. Every system would put in a font of
    its own, and some lines would be joined differently. Without them each computer reads the same text."""

    def EnumFonts(self, _, mapper):
        pass

    def MapFont(self, *_):
        return None

    def GetFont(self, *_):
        return None


NoFonts().setup()


@dataclass(frozen=True)
class Piece:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    font: str
    size: float  # in points


@dataclass(frozen=True)
class Line:
    page: int  # as a PDF viewer counts them, from 1
    x: float
    top: float
    bottom: float
    text: str
    pieces: tuple[Piece, ...]


def pieces(page: pypdfium2.PdfPage) -> list[Piece]:
    """One piece for each text object of the PDF, and every letter in exactly one of them.

    Asking for the text inside a box would be shorter. But an "f" that leans into the next box is then read
    twice, and a quote is no longer word for word.

    A letter is as wide as its font says. Its drawing is narrower, and "5.1.4" would be read as "5.1 .4".
    """
    text = page.get_textpage()
    found: list[tuple[list[float], list[str], str, float]] = []
    before = None
    for i in range(text.count_chars()):
        letter = chr(raw.FPDFText_GetUnicode(text, i))
        if letter.isspace():
            if found and letter not in "\r\n":
                found[-1][1].append(" ")
            continue
        x0, y0, x1, y1 = text.get_charbox(i, loose=True)
        if letter == "\0" or x1 - x0 < 0.01 or y1 - y0 < 0.01:
            continue
        owner = ctypes.cast(raw.FPDFText_GetTextObject(text, i), ctypes.c_void_p).value
        if owner != before:
            found.append(([x0, y0, x1, y1], [], _font(text, i), raw.FPDFText_GetFontSize(text, i)))
            before = owner
        box, letters, *_ = found[-1]
        box[:] = min(box[0], x0), min(box[1], y0), max(box[2], x1), max(box[3], y1)
        letters.append(letter.translate(SIGNS))
    return [Piece(*box, "".join(letters), font, size) for box, letters, font, size in found]


def _font(text: pypdfium2.PdfTextPage, i: int) -> str:
    name = ctypes.create_string_buffer(100)
    raw.FPDFText_GetFontInfo(text, i, name, 100, None)
    return name.value.decode(errors="replace")


def join(parts: list[Piece]) -> str:
    """The PDF stores a line in pieces. A space is only sometimes part of a piece."""
    out = ""
    for before, piece, after in zip([None, *parts], parts, [*parts[1:], None], strict=False):
        if before and piece.x0 - before.x1 > 0.12 * piece.size and not out.endswith(" "):
            out += " "
        elif before and _is_raised(piece, before):
            if piece.text.startswith("-") or re.search(r"\b10$", out):
                out += "^"  # 10^-3
            elif out[-1:].isdigit() or _is_mark(piece, after):
                out += " "  # "Absatz 7.1.2.19.1 1)", or the number would be a different one
        out += piece.text
    return " ".join(out.split(" ")).strip(" ")


def _is_raised(piece: Piece, before: Piece) -> bool:
    return piece.size < 0.9 * before.size and piece.y0 > before.y0 + 1.5


def _is_mark(piece: Piece, after: Piece | None) -> bool:
    """The mark of a footnote ends with a small bracket. "m3" has none, and in "(5 m3)" it is a big one."""
    small = after.text if after and after.size <= piece.size else ""
    return bool(re.match(r"\S{1,2}\)", piece.text + small))


def lines(page: pypdfium2.PdfPage, number: int) -> list[Line]:
    rows: list[list[Piece]] = []
    for run in sorted(_runs(pieces(page)), key=lambda run: (-sum(_height(run)), run[0].x0)):
        top, bottom = _height(run)
        for row in reversed(rows[-3:]):
            above, below = _height(row)
            if min(above, top) - max(below, bottom) > 0.5 * min(above - below, top - bottom):
                row.extend(run)
                break
        else:
            rows.append(run)
    out = []
    for row in rows:
        row.sort(key=lambda p: p.x0)
        out.append(
            Line(number, row[0].x0, max(p.y1 for p in row), min(p.y0 for p in row), join(row), tuple(row))
        )
    return out


def _runs(parts: list[Piece]) -> list[list[Piece]]:
    """Pieces that follow each other without a gap. They stay in one line: "m" and its raised "3"."""
    out: list[list[Piece]] = []
    for piece in parts:
        last = out[-1][-1] if out else None
        gap = abs(piece.x0 - last.x1) if last else 0
        if (
            last
            and gap < 0.12 * last.size
            and max(piece.y0, last.y0) - min(piece.y1, last.y1) < 0.5 * last.size
        ):
            out[-1].append(piece)
        else:
            out.append([piece])
    return out


def _height(run: list[Piece]) -> tuple[float, float]:
    """Top and bottom of the big letters."""
    size = max(piece.size for piece in run)
    big = [piece for piece in run if piece.size > 0.9 * size]
    return max(piece.y1 for piece in big), min(piece.y0 for piece in big)


def read(path: Path, first: int = 1, last: int | None = None) -> list[Line]:
    document = pypdfium2.PdfDocument(path)
    last = last or len(document)
    return [line for n in range(first, last + 1) for line in lines(document[n - 1], n)]


def flow(parts: list[str]) -> str:
    """Lines of one paragraph as running text, with split words put back together."""
    out = ""
    for part in parts:
        apart = (
            not out.endswith((HYPHEN, "-"))
            or re.match(r"(und|oder)\b", part)  # "Be-| und Entladen"
            or (out.endswith(" -") and part[:1].isdigit())  # "0,83 -| 0,87"
        )
        if apart:
            out += f" {part}"
        elif out.endswith(HYPHEN) and _is_one_word(out[:-1], part):
            out = out[:-1] + part
        else:  # "UN-|Nummer"
            out += part
    return " ".join(out.replace(HYPHEN, "-").split())


def _is_one_word(left: str, right: str) -> bool:
    """A split word goes on as it began: "Schiffs|führer", "FLÜS|SIG"."""
    return left[-1:].islower() and right[:1].islower() or left[-1:].isupper() and right[:2].isupper()


@cache
def hyphens(path: Path) -> Callable[[str], str]:
    """Gives names in capitals the hyphen back that they lost at the end of a line: "IONENBATTERIEN".

    It looks the same there as the hyphen of a split word. But in the middle of a line the document writes
    "IONEN-BATTERIEN" and never the other form.
    """
    pages = (page.get_textpage().get_text_range() for page in pypdfium2.PdfDocument(path))
    words = {word for page in pages for word in re.findall(r"[A-ZÄÖÜ]+(?:-[A-ZÄÖÜ]+)*", page)}
    alone = {part for word in words for part in word.split("-")}
    pairs = {left + right: f"{left}-{right}" for word in words for left, right in pairwise(word.split("-"))}
    lost = sorted(pairs.keys() - alone, key=len, reverse=True)
    pattern = re.compile(rf"(?<![A-ZÄÖÜ])(?:{'|'.join(lost)})(?![A-ZÄÖÜ])")
    return lambda text: pattern.sub(lambda match: pairs[match[0]], text)
