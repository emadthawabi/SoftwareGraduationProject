# Insurance source verification — 2026-12-20

## Current: reviewed core ready to load

Reconciliation supersedes the staging counts below.218 records,194 searchable:
191 main-law articles plus act1088 articles4/5/7. All7 act1088 clauses transcribed
from the reviewed two-page PDF; the5 clauses of superseded act232 ingested from
saved HTML as historical evidence. Replacement instructions stay archived;170/171
use the trusted pdf_transcribed_checked label and actual PDF citations/provenance.
Effective2018-12-20 per act7 (issuance), not its2018-12-23 publication. Main191
remains unchanged; no invented main192/193. Ordinary original bodies remain intact.

The12 provisions of older fund decision177 remain source-verified but held because
their overlap with2005/2018 governance does not justify declaring every provision
either current or repealed. Historical acts10/232 are excluded, with explicit repeal
chain10→232→1088 retained; no revival is inferred. Seven related documents remain
metadata-only:743,596,604,414,389,615,1447. Thus readiness covers the supplied main
law and reviewed2018 amendment, not all insurance-related legislation.

Definitions in main1 now have derived definition boundaries, keeping numeric
exceptions under their governing definition. Source wording remains unchanged.
Preview:194 eligible provisions,201 chunks, all size-ready; token checks still
required. Nine nonblocking paragraph-structure warnings retain whole short texts.
118 offline tests:114 passed,4 optional DB skips. Actual loader mappings, IDs,
hashes, references and unchanged original bodies checked. No database writes/API
embedding calls. Immutable pre-reconciliation JSONL backups and reviewed act
transcription saved. Reproduce with `python -m legal_rag.reconcile_insurance --write`.
The initial verification command is for the206-record baseline, not this218-record
prepared corpus.

Next command:

```powershell
python -m legal_rag.load data/corpus/insurance_law --expect-searchable 194
```

Then database chunk generation, Gemini token validation and embeddings are still
needed. The original verification-stage report below describes historical state.

The supplied corpus has 206 unique articles: main law9 (191), repealed act10 (3)
and the1995 fund decision177 (12). All supplied bodies were compared with saved
Maqam HTML, except replacement articles170/171, visually checked against act41/2018
(Maqam1088), Gazette special19,2018-12-23, printed pp42–43. Both PDF pages were
reviewed; the audit pins its SHA256. Whitespace and optional Arabic vowel marks
are ignored in PDF transcription comparison, not letters/numbers/conditions.

204 records are verified_html and2 pdf_checked. This establishes source fidelity,
not current applicability or exhaustive legislative coverage. All206 retain staging
holds and remain excluded from current search/embedding. No database changes.

Extraction repairs: article9:117 had Markdown-escaped bullet markers; remove only
those escapes after confirming an exact source match, update its hash and derived
paragraphs. The15 records in10/177 lacked source headings; restore these as title
metadata without changing bodies. Only177:7/12 omit a terminal website case-law
heading in the comparison. Original source HTML and pre-verification JSONL backups
are preserved. All other supplied legal wording stays unchanged.

Evidence: data/raw/maqam/legislation/<id>/2026-12-20, rendered1088 pages and the
per-record report in data/verification/insurance_law/source-comparison.json.
`python -m legal_rag.verify_insurance --write` reproduces the scoped audit.

Nine documents currently have metadata only:743,596,604,414,389,615,1088,232,1447.
Downloaded pages/PDFs are evidence, not ingested articles. In particular, act1088
articles4/5 contain standalone provisions; do not invent original-law article192/193.
Its remaining clauses also need ingestion and operative/temporal classification.
Keep repealed amendments separate from current consolidated wording. Review177's
older fund governance against the2005/2018 law, the repeal chain, related missing
texts, and paragraph boundaries before enabling current-law loading/chunking.

Execution-law status: user has loaded/embedded the domain and produced
answer-execution-detention-fixed.json (v6). It now includes163(3)'s precautionary
measures qualification but still omits retrieved158 and its installment qualification.
The generation completeness issue remains open; do not describe that test as passed.

Validation:115 offline tests run,111 passed and4 optional database tests skipped.
Actual corpus audit confirms unique IDs, expected coverage, valid hashes, only117
body changed (bullet escaping),15 restored titles, and no unmatched source articles.
