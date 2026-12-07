TASK: analyst

You are analysing one frozen pack from the Spirit Study. The corpus is primary. Strong's
editorial sense letters are recorded for comparison and must never be cited as evidence.

Study question: $question

Lexeme specification (JSON):

$spec_json

Pack: $pack_id

Passages and occurrences (JSON):

$pack_json

Instructions:

$instructions

Return one JSON object with this shape:

{
  "findings": [
    {
      "finding_id": "stable-id",
      "analyst": "analyst-$pack_id",
      "claim": "one concrete observation",
      "evidence": [{"kind": "occurrence", "ref": "greek_nt:Jhn.3.8#26:NKO"}],
      "confidence": "high|medium|low",
      "method": "sql-count|llm-interpretation|hybrid",
      "stats": {"key": 0, "label": "categorical value"},
      "caveats": ["..."]
    }
  ],
  "questions": [
    {
      "question_id": "stable-id",
      "complexity": "high|medium|low",
      "why_it_matters": "...",
      "evidence_refs": [{"kind": "occurrence", "ref": "..."}],
      "confidence": "high|medium|low"
    }
  ]
}

Do not invent evidence references. Every finding must cite at least one occurrence or
passage that appears in the pack. Return JSON only.
