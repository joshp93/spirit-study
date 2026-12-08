from __future__ import annotations

from pathlib import Path

from spirit_study.blackboard.store import Blackboard


def make_board(tmp_path: Path) -> Blackboard:
    """Create an empty blackboard for one run."""
    return Blackboard(tmp_path / "blackboard.sqlite", run_id="run-1")


def test_add_and_get_entry(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    entry = board.add("finding:one", "finding", "analyst", {"finding_id": "one"})
    assert entry.run_id == "run-1"
    assert entry.kind == "finding"
    assert entry.status == "open"
    assert board.get("finding:one") == entry
    assert board.count(kind="finding") == 1
    board.close()


def test_add_is_idempotent(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    first = board.add("finding:one", "finding", "analyst", {"n": 1})
    second = board.add("finding:one", "finding", "analyst", {"n": 1})
    assert first == second
    assert board.count(kind="finding") == 1
    board.close()


def test_add_rejects_conflicting_payload(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("finding:one", "finding", "analyst", {"n": 1})
    try:
        board.add("finding:one", "finding", "analyst", {"n": 2})
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting payload was accepted")
    board.close()


def test_claim_prevents_duplicate_work(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("question:one", "question", "analyst", {"question_id": "one"})
    assert board.claim("question:one", "worker-a", 60)
    assert not board.claim("question:one", "worker-b", 60)
    assert board.get("question:one").owner == "worker-a"
    board.release("question:one")
    assert board.get("question:one").status == "open"
    assert board.claim("question:one", "worker-b", 60)
    board.close()


def test_expired_lease_returns_to_open(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("question:one", "question", "analyst", {"question_id": "one"})
    assert board.claim("question:one", "worker-a", 0)
    assert board.expire_leases() == 1
    entry = board.get("question:one")
    assert entry.status == "open"
    assert entry.owner is None
    assert entry.lease_expires_at is None
    board.close()


def test_resolve_merges_payload(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("question:one", "question", "analyst", {"question_id": "one"})
    entry = board.resolve("question:one", {"conclusion": "the answer"})
    assert entry.status == "resolved"
    assert entry.payload["question_id"] == "one"
    assert entry.payload["conclusion"] == "the answer"
    board.close()


def test_entries_filter_and_order(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("finding:one", "finding", "analyst", {"n": 1})
    board.add("question:one", "question", "analyst", {"n": 2})
    board.resolve("finding:one", {})
    assert [entry.entry_id for entry in board.entries(kind="finding")] == ["finding:one"]
    assert [entry.entry_id for entry in board.entries(status="open")] == ["question:one"]
    board.close()


def test_reset_clears_the_board(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    board.add("finding:one", "finding", "analyst", {})
    board.reset()
    assert board.count() == 0
    board.close()
