# Landlords and tenants: source verification,2026-12-20

## Current: restored embeddings and prepared tenancy core

37 records,21 searchable:13 main39 provisions (including4bis and5أ–5د),6 current
1964 waqf42 provisions, and1364act3/4. Military order43 and1958act40 replacement
instructions remain archival. Six older1963 waqf41 provisions remain held; no
blanket repeal or supersession has been invented. Scope is a reviewed current core,
not certification of every historical contract/waqf circumstance.

Official consolidated publisher119 and current court judgment11058 corroborate
applying order1271art2's definition operations to main3, leaving main2 unchanged.
Main3 retains the source's literal إرادة wording rather than silently rewriting a
legislative quotation. Its historical body and operation evidence are retained.
The official publisher supplies1955 in5أ(أ)(2), omitted in Maqam43: that one missing
year is restored with explicit publisher provenance and the previous body preserved.
All other rent dates/percentages remain unchanged. The consolidated publisher's
5ب web rendering is empty; the supplied5ب text was verified against43art3 instead.
Direct publisher HTML download returned403; reviewed web text is recorded as
scoped corroboration, not falsely described as a saved full HTML snapshot.

Missing2022act35/2022 was located as Maqam1364. Both PDF pages visually reviewed,
SHA256 pinned in reconcile_tenancy.py;4bis remains distinct from ordinary4 under
maqam:39:art:4:bis. Text preserves rent-deposit notice, court location and fee payer.
It operates from publication2022-07-24. All4 act articles are ingested separately.
The1964 waqf definitions/exception are corroborated by the Palestinian courts PDF
pp8/9; do not generalize its defined tenant categories to every waqf lease.

Before-reconciliation JSONL/README backups and per-record history/provenance are
preserved. Command: `python -m legal_rag.reconcile_tenancy --write`. The earlier
verification command is32-record baseline-only; do not run it on prepared37 rows.
Actual audit:37 distinct IDs,21 searchable,6 held; all hashes/counts/loader/link
mappings valid; only main3 definitions and5أ's missing year changed among supplied
bodies. Preview23 chunks all size-ready with no holds; token validation pending.
Tenancy nested splitting preserves parent introductions and returns full articles
in retrieval. Other domains' existing chunk behavior is unchanged.

Embedding blocker FIXED: restored legal_rag/embed.py byte-for-byte from the parent
of deletion commitfb03f7a (the latest retirement commit deleted it). Existing
Gemini model/profile/dimensions/cache behavior unchanged. Full offline suite now
134 tests:130 pass,4 optional DB skips. A read-only retirement preview selected1
cached input with0 uncached inputs, confirming profile/cache compatibility. No
Gemini calls or DB writes were made. Source/answer import tests pass again.

Next load command:

```powershell
python -m legal_rag.load data/corpus/landlords_and_tenants_law --expect-searchable 21
```

Then database chunk generation, model token validation, embedding and evaluation
remain. Six1963 provisions stay excluded until stronger applicability evidence is
available. Full historical/territorial coverage is not implied.

Primary corroboration: [official consolidated law](https://mjr.ogb.gov.ps/MergedLegislations/ViewText/119/),
[court judgment11058](https://maqam.najah.edu/judgments/11058/),
[2022 amendment1364](https://maqam.najah.edu/legislation/1364/),
[Palestinian courts waqf PDF](https://www.courts.gov.ps/userfiles/file/العقارات%20الوقفية.pdf).

## Historical verification stage

32 supplied records:28 ordinary articles across Maqam39/40/41/42/43 plus4 inserted
provisions5أ/5ب/5ج/5د under39.27 verified_html,5 verified_page_text. All source body,
title, identity, citation and text hashes checked; source coverage is8/3/6/6/5.
No source wording or stored body hashes changed. Four derived insertion headings
are honestly marked inferred metadata, not literal headings from the source order.

Main39art4's supplied30-day version matches the exact15→30-day operation in40art2.
The four insertions match separate labelled spans within43art3, including their
percentages, dates, conditions and governing introductions. Their parent source
item3066 is explicitly checked. Ordinary article5 remains a distinct identity.
This establishes fidelity of supplied text, not current applicability/currency.

All32 remain staging/current-law held; current eligible0. Order43art2 says it
changes definitions in main article2, whereas supplied main39 definitions are in3
and2 addresses application. Do not silently renumber or apply the order to the
wrong article. Waqf1963/1964 texts remain separate pending temporal/applicability
review. Inserted rent-increase provisions require territorial/temporal assessment,
and paragraph/reference metadata is still pending. Do not load as current law yet.

Evidence: saved HTML in data/raw/maqam/legislation/<id>/2026-12-20. Per-record
report: data/verification/landlords_and_tenants_law/source-comparison.json.
Original JSONL/README backups preserved. Audit command:
`python -m legal_rag.verify_tenancy --write`.

Four focused offline tests pass. Actual corpus check confirms32 unique IDs,
unchanged legal bodies/hashes, valid loader mappings and zero current-eligible
records. Full suite attempted:5 import errors because legal_rag/embed.py is
missing in the current working folder. It was already absent when inspected;
verification did not remove/restore it. Search/answer imports require that module.
The suite cannot be reported as passing. No database or embedding API writes.

Next: reconcile applicability/amendment scope and resolve the missing module
before advancing through current-law loading/chunking/token validation/embedding.
