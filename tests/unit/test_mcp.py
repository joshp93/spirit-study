from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.mcp.server import McpService, handle_request

SCHEMA = """
CREATE TABLE token (
    id INTEGER PRIMARY KEY, corpus TEXT, strong_base TEXT, occ_key TEXT,
    book TEXT, chapter INTEGER, verse INTEGER, word INTEGER, ref TEXT,
    ref_org TEXT, surface TEXT, normalized TEXT, strong_disambig TEXT
);
CREATE TABLE passage (
    id TEXT PRIMARY KEY, corpus TEXT, book TEXT, start_ref TEXT, end_ref TEXT,
    clause_ids TEXT, context_source TEXT, token_count INTEGER, text TEXT
);
CREATE TABLE occurrence_passage (occ_key TEXT PRIMARY KEY, passage_id TEXT);
CREATE TABLE witness_coverage (
    witness_id TEXT, book TEXT, chapter INTEGER, verses_present INTEGER,
    verses_lacunose INTEGER, verses_absent INTEGER, verses_total INTEGER
);
CREATE TABLE witness_token (id INTEGER PRIMARY KEY, surface TEXT, normalized TEXT);
CREATE TABLE witness_alignment (
    witness_id TEXT, base_occ_key TEXT, reading TEXT, method TEXT,
    confidence REAL, witness_token_id INTEGER
);
"""


def make_service(tmp_path: Path) -> McpService:
    """Create a minimal corpus and blackboard for tool tests."""
    db_path = tmp_path / "corpus.sqlite"
    connection = sqlite3.connect(db_path)
    connection.executescript(SCHEMA)
    connection.execute(
        """
        INSERT INTO token
            (id, corpus, strong_base, occ_key, book, chapter, verse, word,
             ref, ref_org, surface, normalized, strong_disambig)
        VALUES (1, 'greek_nt', 'G4151', 'greek_nt:Jhn.3.8#01:NKO', 'Jhn',
                3, 8, 1, 'Jhn.3.8', 'Jhn.3.8', 'πνεῦμα', 'πνευμα', 'G')
        """
    )
    connection.execute(
        """
        INSERT INTO passage
            (id, corpus, book, start_ref, end_ref, clause_ids, context_source,
             token_count, text)
        VALUES ('passage-1', 'greek_nt', 'Jhn', 'JHN 3:8!1', 'JHN 3:8!5',
                '[]', 'macula', 5, 'τὸ πνεῦμα')
        """
    )
    connection.execute(
        "INSERT INTO occurrence_passage (occ_key, passage_id) "
        "VALUES ('greek_nt:Jhn.3.8#01:NKO', 'passage-1')"
    )
    connection.execute(
        "INSERT INTO witness_coverage VALUES ('cntr:01', 'Jhn', 3, 8, 2, 0, 10)"
    )
    connection.execute(
        "INSERT INTO witness_token VALUES (1, 'πνευμα', 'πνευμα')"
    )
    connection.execute(
        "INSERT INTO witness_alignment VALUES "
        "('cntr:01', 'greek_nt:Jhn.3.8#01:NKO', 'agrees', 'aligned', 1.0, 1)"
    )
    connection.commit()
    connection.close()
    board = Blackboard(tmp_path / "blackboard.sqlite", run_id="run-1")
    return McpService(db_path, board)


def test_tools_list_contains_corpus_and_blackboard_tools(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    response = handle_request(
        service, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    )
    assert response is not None
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert {"corpus_counts", "get_passage", "blackboard_add"} <= names


def test_corpus_tools(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    counts = service.call("corpus_counts", {})
    assert counts == [
        {"corpus": "greek_nt", "strong_base": "G4151", "occurrences": 1}
    ]
    occurrences = service.call("search_occurrences", {"book": "Jhn"})
    assert occurrences[0]["ref_org"] == "Jhn.3.8"
    passage = service.call("get_passage", {"passage_id": "passage-1"})
    assert passage["occurrence_ids"] == ["greek_nt:Jhn.3.8#01:NKO"]
    readings = service.call(
        "get_readings", {"occurrence_id": "greek_nt:Jhn.3.8#01:NKO"}
    )
    assert readings[0]["reading"] == "agrees"


def test_blackboard_tools(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    added = service.call(
        "blackboard_add",
        {
            "entry_id": "finding:one",
            "kind": "finding",
            "author_agent": "analyst",
            "payload": {"finding_id": "one"},
        },
    )
    assert added["status"] == "open"
    listed = service.call("blackboard_list", {"kind": "finding"})
    assert listed[0]["entry_id"] == "finding:one"
    assert service.call(
        "blackboard_claim",
        {"entry_id": "finding:one", "owner": "worker", "ttl_seconds": 60},
    )
    resolved = service.call(
        "blackboard_resolve",
        {"entry_id": "finding:one", "payload": {"conclusion": "ok"}},
    )
    assert resolved["status"] == "resolved"
    service.blackboard.close()


def test_tools_call_wraps_json_content(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    response = handle_request(
        service,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "corpus_counts", "arguments": {}},
        },
    )
    assert response is not None
    text = response["result"]["content"][0]["text"]
    assert json.loads(text)[0]["strong_base"] == "G4151"
    service.blackboard.close()
