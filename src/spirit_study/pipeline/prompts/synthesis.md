TASK: synthesis

You are synthesising the findings written by the analysts. Read the findings and any
resolved consultations. Propose candidate definitions of the lexeme's usage. Strong's
editorial letters may be compared after the fact, but they are not evidence.

Study question: $question

Lexeme specification (JSON):

$spec_json

Findings (JSON):

$findings_json

Consultations (JSON):

$consultations_json

Return one JSON object with this shape:

{
  "definition_id": "stable-id",
  "sense_label": "short label",
  "statement": "the proposed definition",
  "scope": "all|hebrew_ot|aramaic_ot|greek_nt|corpus_specific",
  "supporting_findings": ["finding-id"],
  "supporting_occurrences": ["occurrence-id"],
  "supporting_consultations": ["consultation-id"],
  "alternatives_considered": ["..."],
  "confidence": 0.0,
  "source": "induced|editorial_comparison|consultation"
}

Every supporting finding and occurrence must already exist on the blackboard. Return JSON
only.
