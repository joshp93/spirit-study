TASK: thesis

Write an auditable research thesis about the study question. The validated definition and the
recorded evidence are the only permitted sources. Do not introduce a new empirical claim, a new
occurrence, or an external authority.

Study question: $question

Lexeme specification (JSON):

$spec_json

Validated definition (JSON):

$definition_json

Recorded findings (JSON):

$findings_json

Consultations (JSON):

$consultations_json

Verification rounds (JSON):

$verification_json

Final panel review (JSON, or null):

$panel_json

Recorded dissent (JSON):

$dissent_json

Allowed support references (JSON):

$allowed_refs_json

Rules:

- Every claim must carry at least one support reference from the allowed list.
- Use support kinds: finding, definition, consultation, verification, panel.
- Verification references use the form round:<number>.
- Do not cite an editorial Strong's sense letter as evidence.
- Do not make an absence claim unless a cited finding or verification round covers it.
- Include recorded dissent in the dissent list; do not vote it away.
- Sections must cite only claim IDs that exist in this response.
- Keep the prose analytical; the claims are the auditable statements.

Return one JSON object with this shape:

{
  "thesis_id": "thesis-v1",
  "title": "short title",
  "abstract": "one paragraph",
  "claims": [
    {
      "claim_id": "c1",
      "statement": "one auditable claim",
      "support": [{"kind": "finding", "ref": "exact finding ID"}]
    }
  ],
  "sections": [
    {
      "heading": "section heading",
      "body": "prose that refers to claims as [c1]",
      "claim_ids": ["c1"]
    }
  ],
  "limitations": ["..."],
  "dissent": ["..."]
}

Return JSON only.
