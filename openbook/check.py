"""Checks what the model claims. A rule counts only with a quote that is really in it."""

import re

from openbook.search import RULE, Passage

SAME = str.maketrans("„“”‚’‐‑‒–—−º²³", '"""\'\'------°23')
AROUND = " \n.…\"'()[]"  # what a model likes to put around a quote

# A quote is not cut out of a compound like "und/oder" or a number like 1,5 or 3 000.
START = r"(?<![\w^/-])(?!(?<=\d[.,])\d|(?<=\d )\d{3}\b)"
END = r"(?![\w^/-]|(?<=\d)(?:[.,]\d| \d{3}\b))"


def plain(text: str) -> str:
    """Without what a copy may change. Every character keeps its place."""
    return text.translate(SAME).lower()


def find(quote: str, text: str) -> str:
    """The quote as it stands in the text, or nothing if it is not there word for word and in one piece.

    Only spaces, capitals and the kind of dash or quotation mark may differ. "Zulässig" is no quote from
    "unzulässig", "oder" none from "und/oder", "000 kg" none from "3 000 kg".
    """
    words = plain(quote).strip(AROUND)
    if len(words) < 15:  # too short to prove anything
        return ""
    letters = r"\s*".join(map(re.escape, "".join(words.split())))
    found = re.search(START + letters + END, plain(text))
    return text[slice(*found.span())] if found else ""


def quotes(cited: list[tuple[int, str]], offered: list[Passage]) -> list[str]:
    """What is wrong with the cited passages, in words the model can act on."""
    out = []
    for number, quote in cited:
        if not 1 <= number <= len(offered):
            out.append(f"There is no passage {number}.")
        elif not find(quote, offered[number - 1].body):
            out.append(
                f"The quote for passage {number} is not in it word for word and in one piece, or too short."
            )
    return out


def numbers(said: str, shown: str) -> list[str]:
    """Paragraph numbers in the model's own words that it was never shown."""
    return [
        f"{number} is not in the passages."
        for number in dict.fromkeys(RULE.findall(said))
        if not re.search(rf"(?<![\d.]){re.escape(number)}(?!\d)".replace(r"\.", "[.,]"), shown)
    ]
