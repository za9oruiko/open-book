"""Tables A and C: one row per substance, read along the ruled lines of the PDF."""

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import pypdfium2
import pypdfium2.raw

from openbook import pdf

HEADING = re.compile(r"^\((\d{1,2}[ab]?)\)$")

COLUMNS = {
    "A": {
        "3a": "Klasse",
        "3b": "Klassifizierungscode",
        "4": "Verpackungsgruppe",
        "5": "Gefahrzettel",
        "6": "Sondervorschriften",
        "7a": "Begrenzte Mengen",
        "7b": "Freigestellte Mengen",
        "8": "Beförderung zugelassen",
        "9": "Ausrüstung erforderlich",
        "10": "Lüftung",
        "11": "Maßnahmen während des Ladens, Löschens und Beförderns",
        "12": "Anzahl der Kegel/Lichter",
        "13": "Bemerkungen",
    },
    "C": {
        "3a": "Klasse",
        "3b": "Klassifizierungscode",
        "4": "Verpackungsgruppe",
        "5": "Gefahren",
        "6": "Tankschiffstyp",
        "7": "Ladetankzustand",
        "8": "Ladetanktyp",
        "9": "Ladetankausrüstung",
        "10": "Öffnungsdruck des Überdruckventils in kPa",
        "11": "Höchstzulässiger Füllungsgrad in %",
        "12": "Relative Dichte bei 20 °C",
        "13": "Art der Probeentnahmeeinrichtung",
        "14": "Pumpenraum unter Deck erlaubt",
        "15": "Temperaturklasse",
        "16": "Explosionsgruppe",
        "17": "Explosionsschutz erforderlich",
        "18": "Ausrüstung erforderlich",
        "19": "Anzahl der Kegel/Lichter",
        "20": "Zusätzliche Anforderungen/Bemerkungen",
    },
}


@dataclass(frozen=True)
class Substance:
    table: str
    un: str
    name: str
    page: int
    cells: dict[str, str] = field(hash=False)


def _cluster(values: list[float], gap: float = 2.5) -> list[float]:
    out: list[list[float]] = []
    for value in sorted(values):
        if out and value - out[-1][-1] <= gap:
            out[-1].append(value)
        else:
            out.append([value])
    return [sum(group) / len(group) for group in out]


def _borders(page: pypdfium2.PdfPage) -> tuple[list[float], list[float]]:
    upright, level = [], []
    for path in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_PATH]):
        x0, y0, x1, y1 = path.get_bounds()
        if x1 - x0 < 2 and y1 - y0 > 8:
            upright.append((x0 + x1) / 2)
        elif y1 - y0 < 2 and x1 - x0 > 8:
            level.append((y0 + y1) / 2)
    return _cluster(upright), _cluster(level)[::-1]


def _slot(borders: list[float], value: float) -> int:
    return sum(border <= value for border in borders) - 1


def read(path: Path) -> tuple[list[Substance], set[int]]:
    """All substances and the pages that hold them, with table B, the index of names."""
    document = pypdfium2.PdfDocument(path)
    found: list[Substance] = []
    pages: set[int] = set()
    for number in range(1, len(document) + 1):
        page = document[number - 1]
        wide = page.get_size()[0] > page.get_size()[1]
        got = rows(page, number) if wide else []
        found += got
        if got or _is_index(page):
            pages.add(number)
    mend = pdf.hyphens(path)
    return [replace(row, name=mend(row.name)) for row in found], pages


def _is_index(page: pypdfium2.PdfPage) -> bool:
    head = page.get_textpage().get_text_range(0, 500)
    return "Stoffnummer/" in head and "Benennung und Beschreibung" in head


def rows(page: pypdfium2.PdfPage, number: int) -> list[Substance]:
    columns, levels = _borders(page)
    parts = pdf.pieces(page)
    names: dict[int, str] = {}
    floor = 0.0
    for part in parts:
        heading = HEADING.match(part.text.strip())
        if heading:
            names[_slot(columns, (part.x0 + part.x1) / 2)] = heading[1]
            floor = part.y0
    if len(names) < 14:
        return []
    table = "C" if "20" in names.values() else "A"
    levels = [level for level in levels if level < floor]
    found = []
    for top, bottom in zip(levels, levels[1:], strict=False):
        inside = [p for p in parts if bottom < (p.y0 + p.y1) / 2 < top]
        cells: dict[str, list[pdf.Piece]] = {}
        for slot in range(len(columns)):
            column = names.get(slot, "11")  # column 11 of table A is three narrow columns under one heading
            cells.setdefault(column, []).extend(
                p for p in inside if _slot(columns, (p.x0 + p.x1) / 2) == slot
            )
        text = {name: _cell(got) for name, got in cells.items()}
        if re.fullmatch(r"\d{4}", text.get("1", "")):
            found.append(
                Substance(table, text["1"], text["2"], number, {c: text.get(c, "") for c in COLUMNS[table]})
            )
    return found


def _cell(parts: list[pdf.Piece]) -> str:
    lines: list[list[pdf.Piece]] = []
    for part in sorted(parts, key=lambda p: (-(p.y0 + p.y1), p.x0)):
        middle = (part.y0 + part.y1) / 2
        if lines and lines[-1][0].y0 - 1 < middle < lines[-1][0].y1 + 1:
            lines[-1].append(part)
        else:
            lines.append([part])
    return pdf.flow([pdf.join(sorted(line, key=lambda p: p.x0)) for line in lines])
