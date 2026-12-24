"""The two official PDFs and the search model. They are downloaded, never copied into this repository."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import httpx

CCNR = "https://www.ccr-zkr.org/sites/default/files/2025-03/"
E5 = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/"
DATA = Path(os.environ.get("DATA_DIR", "data"))
EDITION = "ADN 2025"


@dataclass(frozen=True)
class Source:
    file: str
    url: str
    sha256: str

    @property
    def path(self) -> Path:
        return DATA / self.file


RULES = Source(
    "ADN_2025de.pdf",
    CCNR + "ADN_2025de.pdf",
    "5061089af19f22d0c2670b757931a3de8712e31835b2da75735b88d392938bd0",
)
EXAM = Source(
    "ADN_Fragenkatalog_2025_Allgemein_de.pdf",
    CCNR + "ADN_Fragenkatalog_2025_Allgemein_de.pdf",
    "994e36b559a847fb01395ba4b4b81f68df5d5a4807041c3cabf25c3156c9205e",
)
MODEL = Source(
    "models/e5-small/model.onnx",
    E5 + "onnx/model_qint8_avx512_vnni.onnx",
    "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
)
TOKENIZER = Source(
    "models/e5-small/tokenizer.json",
    E5 + "tokenizer.json",
    "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
)
ALL = (RULES, EXAM, MODEL, TOKENIZER)


def link(page: int) -> str:
    """Opens the official PDF of the rules at this page."""
    return f"{RULES.url}#page={page}"


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def fetch(source: Source) -> Path:
    """Downloads a file once and refuses it if a single byte differs from the version tested here."""
    if source.path.exists() and digest(source.path) == source.sha256:
        return source.path
    source.path.parent.mkdir(parents=True, exist_ok=True)
    part = source.path.with_suffix(".part")
    try:
        _download(source.url, part)
        if digest(part) != source.sha256:
            raise SystemExit(f"{source.url} is not the file this project was tested with.")
        part.replace(source.path)
    except httpx.HTTPError as error:
        hint = f"If you have the file, put it at {source.path} and start again."
        raise SystemExit(f"Could not download {source.url} ({error}).\n{hint}") from error
    finally:
        part.unlink(missing_ok=True)
    return source.path


def _download(url: str, path: Path) -> None:
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as reply, path.open("wb") as file:
        if reply.is_error:
            raise httpx.HTTPError(f"HTTP {reply.status_code}")
        for block in reply.iter_bytes():
            file.write(block)
