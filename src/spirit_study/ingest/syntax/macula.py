"""Parse Macula lowfat XML into clause, sentence, and token records."""

from __future__ import annotations

import re
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from spirit_study.store.load import (
    insert_macula_clauses,
    insert_macula_sentences,
    insert_macula_tokens,
)
from spirit_study.text.greek import normalized_greek
from spirit_study.text.hebrew import normalized_consonants

REF_RE = re.compile(r"^(?P<book>\S+)\s+(?P<chapter>\d+):(?P<verse>\d+)!(?P<word>\d+)$")
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


@dataclass(frozen=True)
class MaculaToken:
    """One word from a Macula tree."""

    xml_id: str
    corpus: str
    book: str
    chapter: int
    verse: int
    word: int
    ref: str
    surface: str
    normalized: str
    clause_id: str | None
    sentence_id: str | None


@dataclass(frozen=True)
class MaculaClause:
    """One clause node and its token span."""

    id: str
    corpus: str
    book: str
    chapter: int
    ordinal: int
    token_count: int
    sentence_id: str | None
    start_ref: str
    end_ref: str


@dataclass(frozen=True)
class MaculaSentence:
    """One sentence container and its token span."""

    id: str
    corpus: str
    book: str
    chapter: int
    ordinal: int
    token_count: int


@dataclass(frozen=True)
class ParseResult:
    """Everything extracted from one Macula file."""

    tokens: list[MaculaToken]
    clauses: list[MaculaClause]
    sentences: list[MaculaSentence]
    next_clause_ordinal: int
    next_sentence_ordinal: int


def _normalize(corpus: str, text: str) -> str:
    """Normalize a surface form for alignment."""
    return normalized_greek(text) if corpus == "greek_nt" else normalized_consonants(text)


def _book(root: ET.Element, corpus: str) -> str:
    """Return the STEPBible book code from a Macula root element."""
    identifier = root.get("id", "")
    if corpus == "greek_nt":
        return identifier.title()
    return identifier.split()[0].title() if identifier else ""


class _State:
    """Mutable traversal state for one Macula file."""

    def __init__(
        self,
        corpus: str,
        book: str,
        clause_ordinal: int,
        sentence_ordinal: int,
    ) -> None:
        self.corpus = corpus
        self.book = book
        self.clause_ordinal = clause_ordinal
        self.sentence_ordinal = sentence_ordinal
        self.tokens: list[MaculaToken] = []
        self.clause_members: dict[str, list[MaculaToken]] = {}
        self.clause_sentence: dict[str, str | None] = {}
        self.sentence_members: dict[str, list[MaculaToken]] = {}

    def walk(self, element: ET.Element, clause_id: str | None, sentence_id: str | None) -> None:
        """Walk the tree, tracking the innermost clause and sentence."""
        if element.tag == "sentence":
            self.sentence_ordinal += 1
            sentence_id = f"{self.corpus}:s{self.sentence_ordinal}"
            self.sentence_members[sentence_id] = []
        elif element.tag == "wg" and element.get("class") == "cl":
            self.clause_ordinal += 1
            clause_id = f"{self.corpus}:c{self.clause_ordinal}"
            self.clause_members[clause_id] = []
            self.clause_sentence[clause_id] = sentence_id
        elif element.tag == "w":
            token = self._token(element, clause_id, sentence_id)
            if token is not None:
                self.tokens.append(token)
                if clause_id is not None:
                    self.clause_members[clause_id].append(token)
                if sentence_id is not None:
                    self.sentence_members[sentence_id].append(token)
        for child in element:
            self.walk(child, clause_id, sentence_id)

    def _token(
        self,
        element: ET.Element,
        clause_id: str | None,
        sentence_id: str | None,
    ) -> MaculaToken | None:
        """Build a token from a ``<w>`` element."""
        xml_id = element.get(XML_ID)
        ref = element.get("ref", "")
        match = REF_RE.match(ref)
        if xml_id is None or match is None:
            return None
        surface = (element.text or "").strip() or element.get("unicode", "").strip()
        if not surface:
            return None
        return MaculaToken(
            xml_id=xml_id,
            corpus=self.corpus,
            book=self.book,
            chapter=int(match.group("chapter")),
            verse=int(match.group("verse")),
            word=int(match.group("word")),
            ref=ref,
            surface=surface,
            normalized=_normalize(self.corpus, surface),
            clause_id=clause_id,
            sentence_id=sentence_id,
        )

    def result(self) -> ParseResult:
        """Finalize clauses and sentences from their collected tokens."""
        clauses: list[MaculaClause] = []
        for clause_id, members in self.clause_members.items():
            if not members:
                continue
            ordinal = int(clause_id.rsplit("c", 1)[-1])
            clauses.append(
                MaculaClause(
                    id=clause_id,
                    corpus=self.corpus,
                    book=self.book,
                    chapter=members[0].chapter,
                    ordinal=ordinal,
                    token_count=len(members),
                    sentence_id=self.clause_sentence.get(clause_id),
                    start_ref=members[0].ref,
                    end_ref=members[-1].ref,
                )
            )
        sentences: list[MaculaSentence] = []
        for sentence_id, members in self.sentence_members.items():
            if not members:
                continue
            ordinal = int(sentence_id.rsplit("s", 1)[-1])
            sentences.append(
                MaculaSentence(
                    id=sentence_id,
                    corpus=self.corpus,
                    book=self.book,
                    chapter=members[0].chapter,
                    ordinal=ordinal,
                    token_count=len(members),
                )
            )
        return ParseResult(
            tokens=self.tokens,
            clauses=clauses,
            sentences=sentences,
            next_clause_ordinal=self.clause_ordinal,
            next_sentence_ordinal=self.sentence_ordinal,
        )


def parse_macula_file(
    path: Path,
    corpus: str,
    clause_ordinal: int,
    sentence_ordinal: int,
) -> ParseResult:
    """Parse one Macula lowfat XML file."""
    root = ET.parse(path).getroot()
    state = _State(corpus, _book(root, corpus), clause_ordinal, sentence_ordinal)
    state.walk(root, None, None)
    return state.result()


def ingest_macula(
    connection: sqlite3.Connection,
    greek_dir: Path,
    hebrew_dir: Path,
) -> dict[str, int]:
    """Ingest every downloaded Macula file into the corpus database."""
    totals = {"tokens": 0, "clauses": 0, "sentences": 0}
    for corpus, directory in (("greek_nt", greek_dir), ("hebrew_ot", hebrew_dir)):
        clause_ordinal = 0
        sentence_ordinal = 0
        for path in sorted(directory.glob("*.xml")):
            if corpus == "greek_nt" and not path.name[0].isdigit():
                continue
            result = parse_macula_file(path, corpus, clause_ordinal, sentence_ordinal)
            clause_ordinal = result.next_clause_ordinal
            sentence_ordinal = result.next_sentence_ordinal
            insert_macula_sentences(connection, result.sentences)
            insert_macula_clauses(connection, result.clauses)
            insert_macula_tokens(connection, result.tokens)
            totals["tokens"] += len(result.tokens)
            totals["clauses"] += len(result.clauses)
            totals["sentences"] += len(result.sentences)
            connection.commit()
    return totals
