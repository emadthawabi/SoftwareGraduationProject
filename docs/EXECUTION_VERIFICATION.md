# Execution-law source verification

## Current state after reconciliation,2026-12-17

The initial195-record staging review below is historical. The prepared corpus
now has235 records across the same five documents. Main3 has174 provisions,
including164bis/165bis:171 are eligible and28/31/33 are fully repealed.
Article34 is only partially repealed:paragraph1 removed, paragraph2 retained.
Article156 loses only paragraph2 itemج; its other conditions are preserved.
Ordinary164 and172 remain unchanged. Amendment29/30 are not invented as new
ordinary article numbers or substituted for the original commencement article.

174 records are searchable in total:171 main provisions plus2024 act1813's
independently operative transitional29, enabling30 and commencement32. These
three clauses remain retrievable so deadlines/implementation can be supported
by their actual sources; other replacement instructions remain archival-only.
Automatic reference-link expansion is not implemented; test questions that need
both a main provision and its transition rule before relying on that retrieval.

All32 articles of1813 were transcribed after visual review of all10 PDF pages.
Three emergency352 and three dated suspension1345 articles were also transcribed.
Their original temporal conditions are preserved and excluded from current
general retrieval; no emergency end date or unconditional current applicability
was invented. Repealed1247's23 articles remain historical and were not used as
current replacement text. Shared1373 stays in its existing domain, without duplicate
source/unit records in this corpus. Main-law terminology changes apply only the
actual2024 state-name operation, not the repealed2022 global judge-title operation.

Implementation: legal_rag/execution_amendment_text.py contains reviewed text,
page mappings and pinned PDF hashes. legal_rag/reconcile_execution.py rechecks
the195-record verified baseline before rebuilding. Preserve immutable
units.before-reconciliation.jsonl and legislation.before-reconciliation.jsonl,
earlier backups and supplied source files. README_FIRST.txt now reflects the
prepared state and its staging version is backed up. Re-running --write rebuilds
from those baselines; do not run baseline verify_execution on the rebuilt corpus.

Audit:data/verification/execution_law/reconciliation.json.
Transcription:data/transcriptions/execution_amendments_reviewed.json.
Each modified passage retains historical_text and amendment/PDF-page/hash/source
provenance. Related transition source1813art29 is recorded on modified units.
The amendment's90-day boundary is2025-03-31, and its explicit transition clause
controls newly introduced procedural periods; this is not a complete historical
case-law applicability engine. Scope is the supplied acts, not an exhaustive
search for later amendments or independent territorial applicability.

Validation:110 offline tests,106 passed,4 optional database tests skipped.
Actual corpus mappings, unique identities, counts, hashes, reference consistency,
partial repeals and exclusions pass. Preview:176 chunks, all preparation-ready,
no size holds. Three paragraph-structure warnings are nonblocking; complete
passages remain within the soft size threshold. Token validation is still needed.
No project database changes or embeddings were made during reconciliation.

Next command:

```powershell
python -m legal_rag.load data/corpus/execution_law --expect-searchable 174
```

## Initial source verification (historical)

Reviewed2026-12-16. Domain:execution_law. Five local legislation metadata records:
main3, repealed2022 amendment1247,2024 amendment1813, emergency act352 and
suspension act1345. Shared repeal act1373 already belongs to another domain;
it was not duplicated or moved. Source corpus:172 main articles plus23 historical
amendment articles,195 total. No database loading or embeddings performed.

All195 records now pass structural dt/dd comparisons by Maqam item ID, complete
title/body, citation URL, article identity and original-text hash. Whitespace only
is ignored. Original legal text, titles and hashes are unchanged, with backups at
units.before-source-verification.jsonl and legislation.before-source-verification.jsonl.
Source verification is not current-law approval.

The amendment records use their dt article labels as titles; these are checked as
identity metadata rather than inserted into the operative body. Main58 has a
reviewed website artifact: the exact terminal line «تطبيقات قضائية» is omitted
from comparison only for this article. Raw HTML and corpus text remain unchanged.
The exception does not apply to arbitrary phrases or other articles.

Implementation: legal_rag/verify_execution.py. Report and per-record evidence:
data/verification/execution_law/source-comparison.json. Saved sources:
data/raw/maqam/legislation/<id>/2026-12-16/verification-page.html. Downloaded PDFs
are named source.pdf; their SHA-256 hashes are in the report. Rendered review
images are under data/verification/execution_law/pdf-<id>/.

## Remaining before current-law loading

All source records remain excluded. This draft explicitly marks staging_only;
the shared source policy now enforces that flag and exclude_from_current_law,
even if a record has a verified_html label. The current-eligible count is zero.
Historical1247 additionally retains repeal/supersession and amendment-act exclusions.

The2024 act1813 PDF has10 pages and32 articles. Pages1,4,10 were visually checked
for scope/commencement; remaining scope was inspected as extracted PDF text, not
claimed to be fully visually transcribed. Its full transcription and operative
reconciliation remain pending, including separate164bis/165bis, partial repeal
within156, repeals, additions and global state terminology. The original172
commencement article must not be overwritten by the amendment's enabling clauses.
Do not carry over repealed2022 terminology changes merely because they appear
in its archived text.

The shared1373 PDF page1 confirms repeal of act12/2022.352's one-page PDF is
emergency-bound and1345's one-page PDF has an explicit suspension limit. Those
pages were visually checked; neither justifies treating a temporary provision
as an unconditional current rule. Their temporal context and the2024 transitional
clauses need reconciliation. No new source units were invented for metadata-only
documents in this verification step.

Validation:106 offline tests,102 passed,4 optional PostgreSQL tests skipped.
Loader mappings, article counts, unique IDs, reference consistency and original
text preservation checked separately. No exhaustive later-amendment or territorial
applicability guarantee is claimed. Next: reconcile the2024 amendment and temporal
rules before loading/chunking/token validation/embedding this field.
