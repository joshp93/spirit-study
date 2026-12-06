"""Parse CNTR electronic transcriptions encoded in the Manuscript Encoding Specification."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from spirit_study.text.greek import normalized_greek

VERSE_HEADER = re.compile(r"^(?P<book>\d{2})(?P<chapter>\d{3})(?P<verse>\d{3})\s*(?P<text>.*)$")
BREAK = re.compile(r"[\\|/]\d*")
ALT_REFERENCE = re.compile(r"⋄\d+")
BRACE_GROUP = re.compile(r"([xabc]?)\{([^}]*)\}")
MARKERS = str.maketrans("", "", "&*~%^$+")

CNTR_BOOKS = {
    "40": "Mat",
    "41": "Mrk",
    "42": "Luk",
    "43": "Jhn",
    "44": "Act",
    "45": "Rom",
    "46": "1Co",
    "47": "2Co",
    "48": "Gal",
    "49": "Eph",
    "50": "Php",
    "51": "Col",
    "52": "1Th",
    "53": "2Th",
    "54": "1Ti",
    "55": "2Ti",
    "56": "Tit",
    "57": "Phm",
    "58": "Heb",
    "59": "Jas",
    "60": "1Pe",
    "61": "2Pe",
    "62": "1Jn",
    "63": "2Jn",
    "64": "3Jn",
    "65": "Jud",
    "66": "Rev",
}

NOMINA_SACRA = {
    "πν": "πνευμα",
    "θσ": "θεοσ",
    "θυ": "θεοσ",
    "θω": "θεοσ",
    "θν": "θεοσ",
    "κσ": "κυριοσ",
    "κυ": "κυριοσ",
    "κω": "κυριοσ",
    "κν": "κυριοσ",
    "ισ": "ιησουσ",
    "ιυ": "ιησουσ",
    "ιω": "ιησουσ",
    "ιν": "ιησουσ",
    "ιησ": "ιησουσ",
    "χσ": "χριστοσ",
    "χυ": "χριστοσ",
    "χω": "χριστοσ",
    "χν": "χριστοσ",
    "υσ": "υιοσ",
    "υυ": "υιοσ",
    "υω": "υιοσ",
    "υν": "υιοσ",
    "δαδ": "δαυιδ",
    "ανων": "ανθρωπων",
    "ιλημ": "ιερουσαλημ",
}


@dataclass(frozen=True)
class MESToken:
    """One word from a CNTR transcription."""

    surface: str
    normalized: str
    supplied: bool = False
    damaged: bool = False


@dataclass(frozen=True)
class MESVerse:
    """One verse line from a CNTR transcription."""

    book: str
    chapter: int
    verse: int
    status: str
    tokens: tuple[MESToken, ...] = field(default_factory=tuple)
    text: str = ""

    @property
    def token_count(self) -> int:
        """Return the number of reconstructed words."""
        return len(self.tokens)


def split_segments(text: str) -> list[str]:
    """Split a verse into space-delimited segments, keeping braced corrections intact."""
    segments: list[str] = []
    buffer: list[str] = []
    depth = 0
    for character in text:
        if character == "{":
            depth += 1
        elif character == "}":
            depth = max(0, depth - 1)
        if character.isspace() and depth == 0:
            if buffer:
                segments.append("".join(buffer))
                buffer.clear()
        else:
            buffer.append(character)
    if buffer:
        segments.append("".join(buffer))
    return segments


def expand_nomina_sacra(word: str) -> str:
    """Expand a nomina sacra abbreviation to a full form for alignment."""
    letters = word.replace("=", "").lower()
    if "=" not in word:
        return word
    for abbreviation, expansion in NOMINA_SACRA.items():
        if letters.startswith(abbreviation):
            return expansion
    return letters


def parse_word(raw: str) -> MESToken | None:
    """Parse one MES word, stripping encoding markers and expanding nomina sacra."""
    kept = BREAK.sub("", raw)
    kept = ALT_REFERENCE.sub("", kept)
    supplied = "~" in kept or "+" in kept
    damaged = "%" in kept or "^" in kept
    cleaned = kept.translate(MARKERS)
    if not cleaned:
        return None
    expanded = expand_nomina_sacra(cleaned)
    normalized = normalized_greek(expanded)
    if not normalized:
        return None
    return MESToken(
        surface=cleaned,
        normalized=normalized,
        supplied=supplied,
        damaged=damaged,
    )


def _parse_correction(group: list[str]) -> list[str]:
    """Return the words of the final edit in a run of correction segments."""
    content = ""
    for segment in group:
        matches = BRACE_GROUP.findall(segment)
        if matches:
            content = matches[-1][1]
    return [word for word in BREAK.sub("", content).split() if word]


def parse_verse_line(line: str) -> MESVerse | None:
    """Parse one CNTR verse line into its status and reconstructed words."""
    match = VERSE_HEADER.match(line.strip())
    if match is None:
        return None
    book = CNTR_BOOKS.get(match.group("book"))
    if book is None:
        return None
    chapter = int(match.group("chapter"))
    verse = int(match.group("verse"))
    text = match.group("text").strip()
    if text == "-":
        return MESVerse(book, chapter, verse, "absent")
    if text == "+":
        return MESVerse(book, chapter, verse, "present")

    segments = split_segments(text)
    words: list[MESToken] = []
    index = 0
    while index < len(segments):
        segment = segments[index]
        if "{" in segment:
            group: list[str] = []
            while index < len(segments) and "{" in segments[index]:
                group.append(segments[index])
                index += 1
            for word in _parse_correction(group):
                token = parse_word(word)
                if token is not None:
                    words.append(token)
            continue
        token = parse_word(BREAK.sub("", segment))
        if token is not None:
            words.append(token)
        index += 1

    lacunose = any(marker in text for marker in "&*%^")
    status = "lacunose" if lacunose or not words else "present"
    rendered = " ".join(word.surface for word in words)
    return MESVerse(book, chapter, verse, status, tuple(words), rendered)


def read_cntr_file(path: Path) -> Iterator[MESVerse]:
    """Yield every verse in one CNTR transcription file."""
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if not line or line.startswith("#"):
                continue
            verse = parse_verse_line(line)
            if verse is not None:
                yield verse
