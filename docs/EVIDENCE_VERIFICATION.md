# Evidence-law source verification

## Current state after reconciliation,2026-12-16

The initial verification/hold counts below are historical. The corpus now contains
217 records:196 main-law provisions and21 archival amendment articles (17 from
1244 and4 from1551). All196 main provisions are eligible. No source-review holds
remain within the supplied amendment scope. Database load/embedding is still pending.

Implemented legal_rag/evidence_amendment_text.py with complete reviewed PDF
transcriptions and pinned PDF SHA-256 hashes. legal_rag/reconcile_evidence.py
rebuilds from immutable units.before-reconciliation.jsonl and
legislation.before-reconciliation.jsonl. Preserve those files and earlier source
backups. Do not use baseline verify_evidence on the reconciled corpus; it refuses
that input. Reconciliation preview is the default; --write updates local files.

Main4,87,88,140 are replaced from2022;19,73,83,95,131,132,133 receive the specified
additions, with original unnumbered clauses explicitly renumbered where directed.
Main130 uses the2023 replacement, preserving the critical phrase «ما كان يجوز»;
its older wording is retained as historical_text. Changes have amendment/page/hash
provenance and citations to the actual PDF. Existing ordinary24 is unchanged;
24bis and131bis use distinct unit IDs and article_suffix. Ordinary131 receives
its separate amendment without being overwritten by131bis. Ordinary194 retains
the original commencement provision; the amendment acts keep their own clauses.

The global terminology operation checks longer president-name phrases first.
No original article-body occurrences were found. Its scope is recorded explicitly;
the source preamble/signature is not among the ingested article units. Archival
amendment instructions themselves are preserved verbatim, not globally rewritten.
General repeal clauses do not justify deleting other articles.

Evidence: data/transcriptions/evidence_amendments_reviewed.json and
data/verification/evidence_law/reconciliation.json. README_FIRST.txt now describes
the prepared state, with its staging version backed up. Other domains are unchanged.
This covers the two supplied amendments, not an exhaustive search for subsequent
changes or an independent territorial-applicability determination.

Validation:100 offline tests run,96 pass,4 optional database checks skipped.
Chunk preview:196 chunks,196 preparation-ready, no size holds; token validation
still required. Loader/schema/count/hash/reference checks completed separately.

Next command:

```powershell
python -m legal_rag.load data/corpus/evidence_law --expect-searchable 196
```

## Initial verification (historical)

Reviewed2026-12-16. Domain:evidence_law; main Maqam8,194 original articles,
two metadata-only amendments (1244/2022 and1551/2023). No database load or embeddings.

All194 original records pass independent structural HTML comparison by item ID,
article identity, complete title/body, citation URL and original-text hash.
Only whitespace is ignored. Original text, titles and text hashes are unchanged.
This is source fidelity, not verification that the original wording is current.

Implementation: legal_rag/verify_evidence.py. Preview saves the comparison report;
--write records verified_html labels while preserving amendment holds. It requires
the dated local source files and refuses a subsequently consolidated corpus.
Source backups are units.before-source-verification.jsonl and
legislation.before-source-verification.jsonl. Keep the supplied source.md as well.

Evidence: data/raw/maqam/legislation/{8,1244,1551}/2026-12-16/verification-page.html.
Amendment PDFs are saved alongside the pages as amendment.pdf. All four1244 PDF
pages (Gazette extraordinary26, printed31-34) and the one1551 page (Gazette205,
printed9) were visually reviewed for amendment scope. Rendered review images are
under data/verification/evidence_law/pdf-1244 and pdf-1551.
Per-record comparison/hash evidence: data/verification/evidence_law/source-comparison.json.

## Pending before loading

14 records remain excluded:4,19,24,73,83,87,88,95,130,131,132,133,140,194.
Partial current eligibility is180; this is not the final ingestion count.
The matching source page still contains older wording for amended articles.
Existing staging holds on24/194 are retained until insertion/global scope is
reconciled. Ordinary24 must not be overwritten by24 bis.

1244 has17 HTML amendment articles and a four-page PDF. Its article2 changes
state terminology; articles3-15 replace/add clauses and insert24bis/131bis.
Several HTML words/list markers differ from the PDF, so the actual PDF must guide
consolidation instead of blindly copying HTML. 1551 is metadata-only in HTML:
its one-page PDF has4 act articles, with article2 replacing main130.
Both acts still require full reviewed transcription and consolidation into the
main law. Archive their amendment wrappers separately from operative current text.
The original194 units contain no occurrence of the replaced state-name phrase;
global amendment scope still needs documenting, including source material outside
these article records. The commencement article194 is not automatically replaced
by the amendment's own commencement clause.

Other-domain documents5/6 are already supplied under civil procedure and were
not duplicated or changed. No Maqam-ID overlaps with the existing domains were
found. Paragraph structure and reference extraction have not been approved by
this text-fidelity review. No exhaustive search for later amendments or independent
territorial-applicability guarantee is claimed.

Validation:96 tests run,92 passed,4 optional PostgreSQL checks skipped. Loader
schema/counts/unique identities checked separately. Next: reconcile the two acts
and insert the missing provisions, then load/chunk/token-check/embed this domain.
