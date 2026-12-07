"""Build and search a small, offline index of Juniper's canonical guides."""

import argparse
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import pairwise
from math import log
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter

from ..errors import DomainError
from ..parse_document import MAX_PDF_BYTES, MAX_TEXT_FILE_BYTES, extract

MAX_GUIDE_QUESTION_LENGTH = 500
MAX_GUIDE_HITS = 3
PACK_VERSION = 1
SOURCE_COUNT = 6
MAX_PACK_BYTES = 96 * 1024
MAX_PASSAGE_LENGTH = 1_000
_SHA256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

_STOP_WORDS = {
    "about", "am", "an", "and", "any", "are", "as", "at", "be", "before", "by", "can", "could", "did",
    "do", "does", "for", "from", "get", "give", "have", "how", "i", "if", "in", "is", "it", "just", "make",
    "me", "my", "need", "of", "on", "or", "our", "please", "should", "so", "tell", "the", "their", "them",
    "there", "they", "this", "to", "use", "want", "was", "we", "were", "what", "when", "where", "which", "who",
    "will", "with", "would", "you", "your", "juniper", "demo", "clean", "work",
}
_WORD_ROOTS = {
    "allergen": "allergy",
    "allergies": "allergy",
    "allergens": "allergy",
    "brings": "bring",
    "cancellation": "cancel",
    "cancellations": "cancel",
    "cancelled": "cancel",
    "cancelling": "cancel",
    "carpets": "carpet",
    "cat": "pet",
    "cats": "pet",
    "covers": "cover",
    "dog": "pet",
    "dogs": "pet",
    "fees": "fee",
    "fragrance": "scent",
    "guarantees": "guarantee",
    "mold": "mould",
    "pets": "pet",
    "pests": "pest",
    "pooch": "pet",
    "products": "product",
    "refunds": "refund",
    "reimbursed": "refund",
    "rescheduled": "reschedule",
    "rescheduling": "reschedule",
    "rugs": "rug",
    "shampooing": "shampoo",
    "smell": "scent",
    "supplies": "product",
    "supply": "product",
    "unscented": "scent",
    "vacuuming": "vacuum",
}


@dataclass(frozen=True, slots=True)
class GuidePassage:
    slot: str
    title: str
    source_sha256: str
    page: int
    section: str
    excerpt: str


class _ManifestEntry(BaseModel):
    slot: str
    title: str
    file: str
    pages: Annotated[int, Field(ge=1, le=10)]
    replacement: bool
    sha256: _SHA256


class _AuthoredPage(BaseModel):
    sections: list[tuple[str, str]]


class _AuthoredGuide(BaseModel):
    file: str
    pages: list[_AuthoredPage]


class _GuidePack(BaseModel):
    version: Literal[1]
    manifest_sha256: _SHA256
    passages: Annotated[tuple[GuidePassage, ...], Field(min_length=1, max_length=64)]


def _read_bounded(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError("Guide index input exceeds its size boundary.")
    return data


def _words(text: str) -> tuple[str, ...]:
    tokens = (_WORD_ROOTS.get(word, word) for word in re.findall(r"[a-z]{2,}", text.casefold()))
    return tuple(word for word in tokens if word not in _STOP_WORDS)


def _passages(
    directory: Path,
    entry: _ManifestEntry,
    authored: _AuthoredGuide | None,
) -> list[GuidePassage]:
    source = directory / entry.file
    if source.resolve().parent != directory or source.name != entry.file:
        raise ValueError("Guide source must be inside the canonical directory.")
    is_pdf = source.suffix == ".pdf"
    data = _read_bounded(source, MAX_PDF_BYTES if is_pdf else MAX_TEXT_FILE_BYTES)
    if sha256(data).hexdigest() != entry.sha256:
        raise ValueError("Guide source does not match its manifest hash.")
    pages = extract(data, "pdf" if is_pdf else "text")
    if max(page["page"] for page in pages) != entry.pages:
        raise ValueError("Guide page count does not match its manifest.")

    if is_pdf:
        # Use authored boundaries only when the original PDF supports the heading and body.
        if authored is None or len(authored.pages) != len(pages):
            raise ValueError("Canonical PDF is missing its authored sections.")
        result = []
        for parsed, authored_page in zip(pages, authored.pages, strict=True):
            for heading, body in authored_page.sections:
                if f"{heading} {body}" not in parsed["text"]:
                    raise ValueError("Guide section is absent from the cited PDF page.")
                result.append(GuidePassage(entry.slot, entry.title, entry.sha256, parsed["page"], heading, body))
        return result

    # The leading Markdown block is the source title and publication metadata.
    return [
        GuidePassage(entry.slot, entry.title, entry.sha256, part["page"], part["section"], part["text"])
        for part in pages[1:]
    ]


class GuideIndex:
    """Search only the prepared original passages. No model, network or workspace reads."""

    def __init__(self, manifest_sha256: str, passages: tuple[GuidePassage, ...]):
        if len({passage.slot for passage in passages}) != SOURCE_COUNT or any(
            not 0 < len(passage.excerpt) <= MAX_PASSAGE_LENGTH
            or not 1 <= passage.page <= 10
            or not (passage.title and passage.section and re.fullmatch(r"[a-f0-9]{64}", passage.source_sha256))
            for passage in passages
        ):
            raise ValueError("Invalid canonical guide pack.")
        self.manifest_sha256 = manifest_sha256
        self.passages = passages
        self._words = tuple(_words(passage.excerpt) for passage in passages)
        self._headings = tuple(frozenset(_words(passage.section)) for passage in passages)
        frequency = Counter(word for words in self._words for word in set(words))
        size = len(passages)
        self._weights = {
            word: 1 + log((size + 1) / (count + 1))
            for word, count in frequency.items()
        }
        self._unknown_weight = 1 + log(size + 1)

    @classmethod
    def from_directory(cls, source: Path) -> "GuideIndex":
        directory = source.resolve()
        manifest_bytes = _read_bounded(directory / "manifest.json", MAX_PACK_BYTES)
        manifest = TypeAdapter(list[_ManifestEntry]).validate_json(manifest_bytes)
        originals = [entry for entry in manifest if not entry.replacement]
        if (
            len(originals) != SOURCE_COUNT
            or len({entry.slot for entry in originals}) != SOURCE_COUNT
            or sorted(Path(entry.file).suffix for entry in originals) != [".md"] + [".pdf"] * 5
        ):
            raise ValueError("Expected five original PDF guides and one original Markdown FAQ.")
        authored_guides = TypeAdapter(list[_AuthoredGuide]).validate_json(
            _read_bounded(directory / "sources" / "guides.json", MAX_PACK_BYTES)
        )
        authored = {guide.file: guide for guide in authored_guides}
        passages = tuple(
            passage
            for entry in originals
            for passage in _passages(directory, entry, authored.get(entry.file))
        )
        pack = _GuidePack(version=PACK_VERSION, manifest_sha256=sha256(manifest_bytes).hexdigest(), passages=passages)
        return cls(pack.manifest_sha256, pack.passages)

    @classmethod
    def from_pack(cls, path: Path) -> "GuideIndex":
        pack = _GuidePack.model_validate_json(_read_bounded(path, MAX_PACK_BYTES))
        return cls(pack.manifest_sha256, pack.passages)

    def write_pack(self, path: Path) -> None:
        value = {
            "version": PACK_VERSION,
            "manifest_sha256": self.manifest_sha256,
            "passages": [asdict(passage) for passage in self.passages],
        }
        path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    def search(self, question: str) -> tuple[GuidePassage, ...]:
        if not question.strip() or len(question) > MAX_GUIDE_QUESTION_LENGTH:
            raise DomainError("GUIDE_QUESTION_INVALID", "Ask a short question about Juniper’s services or policies.", 422)
        words = _words(question)
        query = frozenset(words)
        query_pairs = set(pairwise(words))
        query_weight = sum(self._weights.get(word, self._unknown_weight) for word in sorted(query))
        ranked = []
        for index, (body, heading) in enumerate(zip(self._words, self._headings, strict=True)):
            matched = query.intersection(set(body) | heading)
            coverage = sum(self._weights.get(word, self._unknown_weight) for word in sorted(matched))
            if not matched or coverage < 0.41 * query_weight:
                continue
            heading_bonus = 0.35 * sum(
                self._weights.get(word, self._unknown_weight) for word in sorted(matched & heading)
            )
            phrase_bonus = 0.4 * len(query_pairs.intersection(pairwise(body)))
            ranked.append((coverage + heading_bonus + phrase_bonus, index))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return tuple(self.passages[index] for _, index in ranked[:MAX_GUIDE_HITS])


def _main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the offline Juniper guides for the MCP server.")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    GuideIndex.from_directory(args.source).write_pack(args.output)


if __name__ == "__main__":
    _main()
