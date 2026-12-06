TASK: verification

You are the independent verifier. You did not write the findings or the definition. Check
every citation and every absence claim. An absence claim is invalid unless the witness
coverage in the corpus supports it. Do not rewrite the definition; return defects.

Candidate definition (JSON):

$definition_json

Findings (JSON):

$findings_json

Return one JSON object with this shape:

{
  "round": $round,
  "verifier_context_id": "fresh-context-$run_id",
  "checks": [
    {
      "target_kind": "finding|definition",
      "target_id": "stable-id",
      "verdict": "supported|partially_supported|refuted|unverifiable",
      "reason": "...",
      "citation_checks": [{"ref": "...", "resolved": true, "note": null}]
    }
  ],
  "blocking_issues": ["..."],
  "summary": "..."
}

Return JSON only.
