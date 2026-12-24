"""Checks what the model claims. A rule counts only with a quote that is really in it."""

import re

from openbook.search import Passage

SAME = str.maketrans("„“”‚’–—−º", '"""\'\'---°', "\u00ad")


def plain(text: str) -> str:
    return " ".join(text.translate(SAME).split()).casefold()


def is_quote(quote: str, text: str) -> bool:
    """Word for word, apart from spaces, quotation marks and dashes. "..." may skip a part."""
    rest = plain(text)
    parts = [part.strip() for part in re.split(r"\.\.\.|…|\[\.\.\.\]", plain(quote)) if part.strip()]
    if sum(map(len, parts)) < 15:
        return False
    for part in parts:
        at = rest.find(part)
        if at < 0:
            return False
        rest = rest[at + len(part) :]
    return True


def complaints(rules: list[dict], offered: list[Passage]) -> list[str]:
    """What is wrong with the cited passages, in words the model can act on."""
    out = []
    for rule in rules:
        number = rule["passage"]
        if not 1 <= number <= len(offered):
            out.append(f"There is no passage {number}.")
        elif not is_quote(rule["quote"], offered[number - 1].body):
            out.append(f"The quote for passage {number} is not in it word for word.")
    return out
