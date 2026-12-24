"""Lines of text with their position on the page, in reading order."""

import ctypes
import re
from dataclasses import dataclass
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
        x0, y0, x1, y1 = text.get_charbox(i)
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
    for before, piece in zip([None, *parts], parts, strict=False):
        if before and piece.x0 - before.x1 > 2.2 and not out.endswith(" "):
            out += " "
        elif before and out[-1:].isdigit() and _is_raised(piece, before):
            out += "^" if re.search(r"\b10$", out) else " "  # 10^-3, but "Absatz 7.1.2.19.1 1)"
        out += piece.text
    return " ".join(out.split(" ")).strip(" ")


def _is_raised(piece: Piece, before: Piece) -> bool:
    return piece.size < 0.9 * before.size and piece.y0 > before.y0 + 1.5


def lines(page: pypdfium2.PdfPage, number: int) -> list[Line]:
    rows: list[list[Piece]] = []
    for piece in sorted(pieces(page), key=lambda p: (-sum(_span(p)), p.x0)):
        top, bottom = _span(piece)
        for row in reversed(rows[-3:]):
            tops, bottoms = zip(*map(_span, row), strict=True)
            shared = min(max(tops), top) - max(min(bottoms), bottom)
            if shared > 0.5 * min(max(tops) - min(bottoms), top - bottom):
                row.append(piece)
                break
        else:
            rows.append([piece])
    out = []
    for row in rows:
        row.sort(key=lambda p: p.x0)
        out.append(
            Line(number, row[0].x0, max(p.y1 for p in row), min(p.y0 for p in row), join(row), tuple(row))
        )
    return out


def _span(piece: Piece) -> tuple[float, float]:
    """Top and bottom. Commas and quotation marks count as high as letters, or they would leave their line."""
    if re.fullmatch(r"[,;„‚ ]+", piece.text):
        return piece.y0 + 6, piece.y0
    if re.fullmatch(r"[“”‘’ ]+", piece.text):
        return piece.y1, piece.y1 - 6
    return piece.y1, piece.y0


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
