from __future__ import annotations

import pytest

from spirit_study.context.packing import PassageRef, pack_refs, ref_key


def make_ref(passage_id: str, tokens: int, ref: str = "GEN 1:1!1") -> PassageRef:
    """Build a passage reference for packing tests."""
    return PassageRef(
        passage_id=passage_id,
        token_count=tokens,
        corpus="hebrew_ot",
        book="Gen",
        start_ref=ref,
        end_ref=ref,
    )


def test_ref_key_orders_numerically() -> None:
    assert ref_key("GEN 2:10!1") > ref_key("GEN 2:9!9")
    assert ref_key("GEN 10:1!1") > ref_key("GEN 2:1!1")


def test_pack_respects_budget() -> None:
    refs = [make_ref("a", 60), make_ref("b", 60), make_ref("c", 60)]
    packs = pack_refs(refs, 120)
    assert [len(pack) for pack in packs] == [2, 1]


def test_pack_is_deterministic() -> None:
    refs = [make_ref("b", 10, "GEN 1:2!1"), make_ref("a", 10, "GEN 1:1!1")]
    assert [pack[0].passage_id for pack in pack_refs(refs, 10)] == ["a", "b"]


def test_single_passage_larger_than_budget_still_packs() -> None:
    packs = pack_refs([make_ref("a", 500)], 100)
    assert len(packs) == 1
    assert packs[0][0].passage_id == "a"


def test_invalid_budget_rejected() -> None:
    with pytest.raises(ValueError):
        pack_refs([], 0)
