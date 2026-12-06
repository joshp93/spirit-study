"""Corpus count gate.

The expected numbers were verified against the downloaded files. They are not the
planning estimate: TAGNT is an amalgam, so a single "NT total" hides the distinction
between base-text readings and edition-only variants.
"""

from __future__ import annotations

import sqlite3

OT_EXPECTED = 389
NT_AMALGAM_EXPECTED = 385
NT_SBL_EXPECTED = 377
VARIANT_ONLY_EXPECTED = 2

OT_BASES = ("H7307", "H7308")
NT_BASES = ("G4151",)


def verify_counts(connection: sqlite3.Connection) -> tuple[dict[str, int], list[str]]:
    """Return measured counts and a list of gate failures."""
    ot = connection.execute(
        "SELECT COUNT(*) FROM token WHERE corpus = 'hebrew_ot' AND strong_base IN (?, ?)",
        OT_BASES,
    ).fetchone()[0]
    nt = connection.execute(
        "SELECT COUNT(*) FROM token WHERE corpus = 'greek_nt' AND strong_base = ?",
        NT_BASES,
    ).fetchone()[0]
    sbl = connection.execute(
        """
        SELECT COUNT(*)
        FROM edition_membership em JOIN token t ON t.id = em.token_id
        WHERE em.edition = 'SBL' AND t.strong_base = ?
        """,
        NT_BASES,
    ).fetchone()[0]
    variants = connection.execute(
        "SELECT COUNT(*) FROM variant_reading WHERE strong_base = 'G4151'"
    ).fetchone()[0]

    counts = {
        "hebrew_ot": int(ot),
        "greek_nt_amalgam": int(nt),
        "greek_nt_sbl": int(sbl),
        "greek_variant_only": int(variants),
    }
    errors: list[str] = []
    if counts["hebrew_ot"] != OT_EXPECTED:
        errors.append(f"OT expected {OT_EXPECTED}, measured {counts['hebrew_ot']}")
    if counts["greek_nt_amalgam"] != NT_AMALGAM_EXPECTED:
        errors.append(
            f"NT amalgam expected {NT_AMALGAM_EXPECTED}, measured {counts['greek_nt_amalgam']}"
        )
    if counts["greek_nt_sbl"] != NT_SBL_EXPECTED:
        errors.append(f"NT SBLGNT expected {NT_SBL_EXPECTED}, measured {counts['greek_nt_sbl']}")
    if counts["greek_variant_only"] != VARIANT_ONLY_EXPECTED:
        errors.append(
            f"variant-only expected {VARIANT_ONLY_EXPECTED}, "
            f"measured {counts['greek_variant_only']}"
        )
    return counts, errors
