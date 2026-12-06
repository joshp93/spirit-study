"""Parse ETCBC Dead Sea Scrolls Text-Fabric features."""

from __future__ import annotations

import array
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from spirit_study.text.hebrew import normalized_consonants

HOMONYM = re.compile(r"_\d+$")
NON_HEBREW = re.compile(r"[^֐-׿]")
RUACH = "רוח"

DSS_BOOKS = {
    "Gen": "Gen",
    "Ex": "Exo",
    "Lev": "Lev",
    "Num": "Num",
    "Deut": "Deu",
    "Josh": "Jos",
    "Judg": "Jdg",
    "1Sam": "1Sa",
    "2Sam": "2Sa",
    "1Kgs": "1Ki",
    "2Kgs": "2Ki",
    "Isa": "Isa",
    "Jer": "Jer",
    "Ezek": "Ezk",
    "Hos": "Hos",
    "Joel": "Jol",
    "Amos": "Amo",
    "Obad": "Oba",
    "Jonah": "Jon",
    "Mic": "Mic",
    "Nah": "Nam",
    "Hab": "Hab",
    "Zeph": "Zep",
    "Hag": "Hag",
    "Zech": "Zec",
    "Mal": "Mal",
    "Ps": "Psa",
    "Prov": "Pro",
    "Job": "Job",
    "Song": "Sng",
    "Ruth": "Rut",
    "Lam": "Lam",
    "Eccl": "Ecc",
    "Esth": "Est",
    "Dan": "Dan",
    "Ezra": "Ezr",
    "Neh": "Neh",
    "1Chr": "1Ch",
    "2Chr": "2Ch",
}


@dataclass(frozen=True)
class DSSToken:
    """One DSS word with its corpus reference."""

    node: int
    scroll: str
    book: str
    chapter: int
    verse: int
    surface: str
    normalized: str
    biblical: int
    focus_lexeme: int = 0


@dataclass(frozen=True)
class DSSReading:
    """A DSS scroll's word whose lexeme is the focus lexeme."""

    scroll: str
    book: str
    chapter: int
    verse: int
    node: int


@dataclass
class DSSScroll:
    """One DSS scroll, with the verses it covers and its focus readings."""

    scroll: str
    verses: dict[tuple[str, int, int], list[DSSToken]] = field(default_factory=dict)
    readings: list[DSSReading] = field(default_factory=list)


def read_tf_values(path: Path) -> Iterator[tuple[int, str]]:
    """Yield ``(node, value)`` pairs from a Text-Fabric feature file."""
    in_header = True
    current: int | None = None
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if in_header:
                if line.startswith("@"):
                    continue
                if not line.strip():
                    in_header = False
                    continue
                in_header = False
            if "\t" in line:
                head, value = line.split("\t", 1)
                if not head.isdigit():
                    continue
                current = int(head)
            else:
                value = line
                current = 1 if current is None else current + 1
            yield current, value


def read_tf_edges(path: Path) -> Iterator[tuple[int, str]]:
    """Yield ``(node, slot)`` pairs from a Text-Fabric edge feature file."""
    in_header = True
    current: int | None = None
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if in_header:
                if line.startswith("@"):
                    continue
                if not line.strip():
                    in_header = False
                    continue
                in_header = False
            if "\t" in line:
                head, value = line.split("\t", 1)
                if not head.isdigit():
                    continue
                current = int(head)
            else:
                value = line
                current = 1 if current is None else current + 1
            yield current, value


def expand_slots(value: str) -> Iterator[int]:
    """Expand one Text-Fabric slot value, which may be a range."""
    if "-" in value:
        start, end = value.split("-", 1)
        if start.isdigit() and end.isdigit():
            yield from range(int(start), int(end) + 1)
        return
    if value.isdigit():
        yield int(value)


def map_word_scrolls(
    path: Path,
    sign_range: tuple[int, int],
    line_range: tuple[int, int],
    word_range: tuple[int, int],
    scroll_by_line: dict[int, str],
) -> dict[int, str]:
    """Map each word node to its scroll by walking line and word containment."""
    sign_line = array.array("i", [-1]) * (sign_range[1] + 1)
    word_scroll: dict[int, str] = {}
    first_sign: dict[int, int] = {}
    for node, value in read_tf_edges(path):
        if line_range[0] <= node <= line_range[1]:
            for sign in expand_slots(value):
                if sign < len(sign_line):
                    sign_line[sign] = node
        elif word_range[0] <= node <= word_range[1]:
            if node in first_sign:
                continue
            for sign in expand_slots(value):
                first_sign[node] = sign
                break
    for node, sign in first_sign.items():
        line = sign_line[sign] if sign < len(sign_line) else -1
        scroll = scroll_by_line.get(line) if line >= 0 else None
        if scroll:
            word_scroll[node] = scroll
    return word_scroll


def parse_otype(path: Path) -> dict[str, tuple[int, int]]:
    """Return the node range for each Text-Fabric object type."""
    ranges: dict[str, tuple[int, int]] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if not line or line.startswith("@") or "\t" not in line:
                continue
            head, value = line.split("\t", 1)
            if "-" in head:
                start, end = head.split("-", 1)
            else:
                start = end = head
            if start.isdigit() and end.isdigit():
                ranges[value] = (int(start), int(end))
    return ranges


def normalized_surface(value: str) -> str:
    """Return the consonantal skeleton of a DSS word, ignoring reconstruction flags."""
    return normalized_consonants(NON_HEBREW.sub("", value))


def is_focus_lexeme(value: str) -> bool:
    """Return whether a DSS lexeme entry is Hebrew or Aramaic רוח."""
    return normalized_surface(HOMONYM.sub("", value)) == RUACH


def load_dss(directory: Path) -> list[DSSScroll]:
    """Load the biblical DSS scrolls that contain the focus lexeme."""
    ranges = parse_otype(directory / "otype.tf")
    word_range = ranges.get("word")
    sign_range = ranges.get("sign")
    line_range = ranges.get("line")
    if word_range is None or sign_range is None or line_range is None:
        raise ValueError("otype.tf does not define sign, line and word node ranges")
    first, last = word_range

    def within(node: int) -> bool:
        return first <= node <= last

    features: dict[str, dict[int, str]] = {}
    for name in ("book", "chapter", "verse", "biblical", "full", "lex"):
        features[name] = {
            node: value for node, value in read_tf_values(directory / f"{name}.tf") if within(node)
        }
    scroll_by_line = {
        node: value
        for node, value in read_tf_values(directory / "scroll.tf")
        if line_range[0] <= node <= line_range[1]
    }
    word_scroll = map_word_scrolls(
        directory / "oslots.tf",
        sign_range,
        line_range,
        word_range,
        scroll_by_line,
    )

    focus_nodes = {
        node
        for node, lexeme in features["lex"].items()
        if is_focus_lexeme(lexeme)
        and features["biblical"].get(node) in {"1", "2"}
        and features["book"].get(node)
        and word_scroll.get(node)
    }
    focus_verses = {
        (
            word_scroll[node],
            DSS_BOOKS[features["book"][node]],
            int(features["chapter"][node]),
            int(features["verse"][node]),
        )
        for node in focus_nodes
        if features["book"].get(node) in DSS_BOOKS
        and features["chapter"].get(node, "").isdigit()
        and features["verse"].get(node, "").isdigit()
    }

    scrolls: dict[str, DSSScroll] = {}
    for node, surface in features["full"].items():
        if features["biblical"].get(node) not in {"1", "2"}:
            continue
        scroll = word_scroll.get(node)
        book = DSS_BOOKS.get(features["book"].get(node, ""))
        chapter = features["chapter"].get(node, "")
        verse = features["verse"].get(node, "")
        if not scroll or not book or not chapter.isdigit() or not verse.isdigit():
            continue
        entry = scrolls.setdefault(scroll, DSSScroll(scroll))
        key = (book, int(chapter), int(verse))
        entry.verses.setdefault(key, []).append(
            DSSToken(
                node=node,
                scroll=scroll,
                book=book,
                chapter=int(chapter),
                verse=int(verse),
                surface=surface,
                normalized=normalized_surface(surface),
                biblical=int(features["biblical"][node]),
                focus_lexeme=int(is_focus_lexeme(features["lex"].get(node, ""))),
            )
        )

    for node in focus_nodes:
        chapter = features["chapter"].get(node, "")
        verse = features["verse"].get(node, "")
        scroll = word_scroll.get(node)
        book = DSS_BOOKS.get(features["book"].get(node, ""))
        if not scroll or not book or not chapter.isdigit() or not verse.isdigit():
            continue
        if (scroll, book, int(chapter), int(verse)) not in focus_verses:
            continue
        scrolls[scroll].readings.append(
            DSSReading(scroll, book, int(chapter), int(verse), node)
        )

    for scroll in scrolls.values():
        for words in scroll.verses.values():
            words.sort(key=lambda item: item.node)
    return sorted(scrolls.values(), key=lambda item: item.scroll)
