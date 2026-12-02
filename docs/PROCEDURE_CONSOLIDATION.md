# Procedural-law consolidation through the reviewed 2024 amendment

Prepared 2026-12-02 from saved Maqam HTML and Gazette extraordinary issue 30,
2024-12-31, PDF printed pages 5-18. All 14 PDF pages were visually reviewed.
This is source reconciliation through those instruments, not assurance that no
subsequent amendment exists or that one rule applies to every historical case.

## Evidence and reproducibility

- `legal_rag/procedure_2024_text.py`: reviewed operative bodies, operation maps and
  PDF page references for all 40 amendment articles. List markers and line wrapping
  are regularized; amendment wrapper wording is rendered consistently.
- `data/transcriptions/procedure_1812_reviewed.json`: exported 40-article transcription.
- `data/raw/maqam/legislation/1812/2026-12-02/amendment.pdf`: reviewed source copy.
  The Downloads attachment path was not accessible; the copy linked from Maqam's
  amendment page was used. It is not claimed to be byte-compared with that attachment.
- `data/raw/maqam/legislation/{4,5,6,117,1812,692}/2026-12-02/`: supporting HTML.
- `python -m legal_rag.reconcile_procedure` previews deterministic reconstruction
  from `units.before-source-audit.jsonl`; `--write` saves with before-consolidation
  backups. Do not delete that baseline if reproducibility is needed.

Changes retain historical_text, per-unit amendment_provenance (act/article/pages/
PDF hash/source link) and new text hashes. Updated citations use the actual amendment
source, rather than an HTML page that still displays earlier wording.

## Deliberate inclusion/exclusion

The corpus now has 359 units: 295 main-law records plus 64 amendment-act records.
282 main provisions are eligible. Thirteen repealed provisions are retained only
historically: 10,11,120,241 and the whole Part XIV, articles 283-291 (Act 41/2020,
article 60). Amendment acts are preserved with their wrappers but flagged
amendment_act_only and excluded from general current-law retrieval to avoid mixing
superseded replacement text into answers. Maqam 117 is also an amendment record,
not a consolidated version of its separate original law.

The single remaining source hold is Maqam 6 article 1, absent from the saved HTML;
it is not eligible and does not block the 282 eligible main-law records.
Reference graphs have not been extracted. The general repealing clause does not
justify automatically deleting other provisions without a specific operation.

Added 16 مكرر and 125 مكرر with IDs `maqam:4:art:16:bis` and
`maqam:4:art:125:bis`. Ordinary 125 is unchanged. Article 293 keeps its original
commencement wording; the amendment's enabling and commencement clauses remain
separate act records. Article 2's global court-name substitution is applied once.
2014 amendments for 38,84,88,220 are reconstructed from their amendment bodies.

## Database compatibility and next commands

Apply migration 007 before using the updated loader/direct-article queries:

```powershell
python -m legal_rag.migrate
python -m legal_rag.load data/corpus/civil_and_commercial_procedure --expect-searchable 282
python -m legal_rag.chunk --domain civil_and_commercial_procedure --write --samples 0
```

Migration 007 stores article_suffix, article_status, historical_text and JSON
amendment_provenance, and makes the article unique key include the suffix. Existing
ordinary articles get an empty suffix. Ordinary exact lookup excludes bis articles;
natural-language bis requests are not yet deterministically routed. Chunks retain
suffixes in context and unit IDs, and can be searched semantically.

Preview currently produces 286 chunks, all within preparation size limits. Model
token limits must be validated before embedding. No migration/load/chunk writes or
embedding generation are automatically performed by the reconciliation command.

Live token-count attempt stopped after 50/286 with a Gemini server error. No complete
report was produced. After loading/chunking, rerun:

```powershell
python -m legal_rag.validate_tokens --domain civil_and_commercial_procedure --model gemini-embedding-001 --output token-report-procedure.json
```

Do not describe token validation as passed until that finishes successfully.
