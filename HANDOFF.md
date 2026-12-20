# Agent handoff — current state

## Latest2026-12-20: embed RESTORED; tenancy core READY TO LOAD

Restored embed.py exactly from parent of deletion commitfb03f7a. Same Gemini1536
profile/request version; imports work.134 offline tests:130 pass,4 DB skips.
Read-only retirement embedding preview:1 selected,0 uncached,no API/DB writes.

Tenancy prepared37 records/21 searchable:39main13(includes4bis and5أ–5د),42waqf6,
1364act3/4. Six1963waqf41 held; no fabricated repeal.40/43 amendment instructions
archived. Definitions applied to main3 (publisher119/court11058 corroborate), main2
unchanged; literal إرادة retained. Missing year1955 in5أ corroborated by publisher
and restored with history. New2022act1364 fully reviewed/transcribed2PDFpages and
4articles;4bis distinct ordinary4, effective publication2022-07-24.
1964 scope corroborated courts PDFpp8/9. Original baselines/provenance retained.
Actual mappings/IDs/hashes checked;23 preview chunks all size-ready,no holds;
token checks pending. No tenancy database load or embedding calls.
NEXT:python -m legal_rag.load data/corpus/landlords_and_tenants_law --expect-searchable 21
See docs/TENANCY_VERIFICATION.md. verify_tenancy.py is baseline-only; rebuild current
core via reconcile_tenancy.py immutable baselines. Full historical/waqf/territorial
coverage not guaranteed. Older missing-module/staging notes below are historical.

## Latest2026-12-20: tenancy source verified, not load-ready

New landlords_and_tenants_law:32 records (28 ordinary+4 insertions5أ–5د),27
verified_html,5 verified_page_text.39art4 explicit1958 15→30-day substitution;
insertions exact43art3 spans. All bodies/hashes unchanged, backups preserved.
All staging-held,current0. Next reconcile43art2 definition-number conflict
(source says2, main definitions actually3),1963/1964 waqf relationship and
rent-increase applicability/commencement; then paragraph metadata. See
docs/TENANCY_VERIFICATION.md; verify_tenancy.py reproduces source audit.
4 focused tests pass; actual IDs/hashes/loader mappings checked.

NEW BLOCKER:legal_rag/embed.py is missing from current folder. Full-suite attempt
has5 import errors in modules depending on it; do not claim full suite passing.
git ls-files does not list that module; only migration/tests embed-related are
tracked. It was not removed by tenancy work. Resolve before live search/answer
or embedding. No tenancy DB/embedding changes.

Retirement user completed142-provision load,154 chunks, token checks(all154
eligible,max779tokens),embedding and answer-retirement-return-to-work.json.
Saved answer116/118 passed source-grounding review; broader evaluation remains.
Older READY TO LOAD retirement notes below are historical. Insurance core also
loaded/embedded/tested; execution completeness issue still open.

## Latest2026-12-20: retirement core READY TO LOAD

192 records,142 searchable (126 main +16 operative act sources); correct2022ID1398,
2023ID1568. Reviewed2007/2018 operations +all8 pages2022/both2023/2020 repeal PDF.
116 replaced;25 includes2023 paragraphs12/13 and checked36-row insurance table.
39 flattened paragraph2 retained/3 repealed; unaffected paragraphs preserved.
2008 expired31/03/2008; no fake ID.360 repealed by381;360/520 metadata-only.
2018 source version activates publication2018-09-23 with retroactive2006-09-01
effect stated in operative clause18;2022 publication2022-10-25;2023 issuance2023-09-06.
Original backups/history/provenance retained. Pending IDs/statuses updated.
126 tests:122 pass,4 DB skips.154 preview chunks size-ready,no holds,3 nonblocking
structure warnings. Retirement nested splitting added, no change to other domains.
No retirement database/embedding writes. NEXT:
python -m legal_rag.load data/corpus/public_retirement_law --expect-searchable 142
See docs/RETIREMENT_VERIFICATION.md; reconcile_retirement.py rebuilds from immutable
baselines. verify_retirement.py is147-record baseline-only. Broader ancillary-law,
territorial and full historical coverage not guaranteed. Execution generation
completeness issue remains open; insurance core already loaded/embedded/tested.

## Latest2026-12-20: public_retirement_law verified, NOT load-ready

147 supplied articles (102:126 +206:21);139 verified_html,8 verified_page_text
via scoped explicit2007/2018 operations. Only206art14 underscore escaping repaired;
original legal wording/backups preserved. All147 staging-held,current eligible0.
CRITICAL:1568 actually27/2023, not supplied48/2022; metadata/nested copies/relation
titles corrected. Main page has mislinked2022 annotations. True48/2022 separate
pending identity (no inventedID),27/2023 pending row resolved1568. Metadata-only
108/1568 not ingested. Source pages/PDF saved;1568 PDF not fully reviewed/transcribed.
Next full amendment/temporal reconciliation including obsolete116,2020 repeal and
2008 scope, then paragraphs/load/chunks.122 tests:118 pass,4 DB skips. No retirement
DB/embedding writes. See docs/RETIREMENT_VERIFICATION.md; verify_retirement.py.

Insurance state has advanced beyond older READY TO LOAD notes: user completed
loading194 searchable,201 chunks, token validation(all201 eligible,max534tokens),
embedding and answer-insurance-fund.json test. Its173/174 answer is supported by
retrieved texts; broader coverage remains limited as documented. Execution answer
completeness issue remains open.

## Latest2026-12-20: insurance core READY TO LOAD

Supersedes staging below:218 records,194 searchable (191 main +1088art4/5/7).
Complete7-clause1088 PDF transcription and5 historical232 HTML clauses added.
170/171 trusted pdf_transcribed_checked with PDF citations/provenance, effective
2018-12-20 issuance. Main191 unchanged; no main192/193.12 older177 provisions held
for applicability; no blanket repeal invented.10/232 excluded, repeal chain kept.
Seven related documents still metadata-only:743/596/604/414/389/615/1447.
Main1 definitions have derived boundaries preserving nested exception scope.
All original baseline bodies unchanged.118 offline tests:114 pass,4 DB skips.
Preview201 chunks all size-ready;9 nonblocking structure warnings. Token checks
pending. No insurance DB or embedding writes. NEXT:
python -m legal_rag.load data/corpus/insurance_law --expect-searchable 194
See docs/INSURANCE_VERIFICATION.md; reconcile_insurance.py rebuilds from immutable
pre-reconciliation baselines. verify_insurance.py is baseline-only; do not run it
on the prepared218 records. Existing execution answer completeness issue remains.

## Latest2026-12-20: insurance source verification

insurance_law has206 supplied articles:9(191),10(3),177(12). Applied204
verified_html and2 pdf_checked (main170/171 checked visually against both1088 PDF
pages, Gazette special19 pp42–43). Restored15 missing title headings, removed only
Markdown bullet escapes from9:117 with source match/hash update. Backups retained.
All206 staging-held/current eligible0; no insurance DB load or embeddings. Nine
related documents remain metadata-only. Next: ingest standalone1088 provisions,
review177 applicability/repeals and paragraph boundaries before load. See
docs/INSURANCE_VERIFICATION.md and legal_rag/verify_insurance.py.

Execution user output answer-execution-detention-fixed.json reviewed:163(3)
precautionary clause now included, but retrieved158 and its installment
qualification still omitted. Pipeline loaded/embedded; answer completeness is NOT
fully resolved. Do not claim that test passed or silently change the baseline.

Latest answer change: arabic-evidence-v6 asks enumeration answers to cover relevant
provisions; questions containing الحالات/الموانع/الاستثناءات additionally review the
draft against the same sources in a second generation call (extra cost/latency).
12 offline answer tests pass. Final live two-pass attempt failed with Gemini503;
v6-coverage JSON was not saved. Completeness improvement still needs live verification.
provisions across sources and preserve connected qualifications. Execution test
intermediates v6 and v6-reviewed still omitted provisions; do not treat them as
passing baselines. Original JSON preserved. Prompt-only coverage is not guaranteed.
The user's execution retrieval output confirms the domain is loaded and searchable;
older notes below saying loading/embedding pending are historical.

LATEST execution_law reconciliation2026-12-17 supersedes staging counts below:
235 records,174 searchable (171 main provisions plus operative1813art29/30/32).
Main3 has174 provisions including164bis/165bis;28/31/33 fully repealed,34 only
paragraph1 repealed and156 only paragraph2ج removed. Ordinary164/172 unchanged.
All32 act1813 articles visually reviewed/transcribed across10 pages;352/1345
three articles each transcribed but archived with their temporal conditions.
Repealed1247 retained historically; shared1373 not duplicated. Actual2024 global
state terminology only, not the repealed2022 judge-title substitution.
execution_amendment_text pins PDFs; reconcile_execution rebuilds from immutable
*.before-reconciliation.jsonl. History and actual PDF source citations retained.
Transition29 searchable but no automatic source-link expansion: evaluate temporal
questions before relying on joint retrieval.110 offline tests:106 pass,4 DB skips.
Preview176 chunks all size-ready; token validation pending. No execution DB load
or embeddings yet. Next:python -m legal_rag.load data/corpus/execution_law
--expect-searchable 174. See docs/EXECUTION_VERIFICATION.md for scope and audit.

LATEST execution_law source verification2026-12-16:5 metadata docs,195 supplied
units (main3:172, repealed1247:23). All195 verified_html against structural
identity/title/body/citation/hash checks. Original text/titles/hashes preserved.
Known trailing website heading at3art58 omitted only in source comparison;
1247's generic article-label titles checked against their dt identity labels.
All remain staging-excluded:current eligible0. source_policy now also enforces
staging_only and exclude_from_current_law; verified labels cannot override them.
1813 PDF10 pages/32 articles, selected1/4/10 visually checked; full transcription
and consolidation still pending, including164bis/165bis and partial repeals.
352/1345 temporary scope and shared1373 repeal checked from PDFs; shared1373
not duplicated/moved.106 offline tests:102 pass,4 DB skips. No DB/API embedding
changes. Next: current/temporal reconciliation. See docs/EXECUTION_VERIFICATION.md.

LATEST answer wording2026-12-16: prompt arabic-evidence-v5 asks for complete source
conditions and Arabic proofreading. Two live generations showed that prompt changes
alone do not prevent the observed «لطرود ظروف» typo. answer.py now corrects that
specific generated phrase to «لطروء ظروف» only if the cited source contains
«طرأت ظروف» and does not itself contain the typo. Source text, numbers and citation
IDs stay unchanged; ordinary طرود is untouched. This is not a general spellchecker
or factual verifier.11 focused answer tests pass. Original/raw generated responses
preserved; test-evidence-reasons-v5.json replays the actual saved model response
through the corrected pipeline without a further API request.
User completed evidence_law load/chunk/token checks and196 embeddings; reasons
sample retrieved amended4 at keyword/semantic rank1, supported6 as extra context.

LATEST2026-12-16 evidence_law reconciliation supersedes the14-hold/180-partial
snapshot below.217 records:196 main8 provisions,21 archival PDF amendment articles
(1244:17,1551:4),196 eligible. Complete reviewed PDF transcriptions pinned by hash
in evidence_amendment_text.py; reconcile_evidence rebuilds from immutable
*.before-reconciliation.jsonl. Separate24bis/131bis; ordinary24/194 unchanged,
ordinary131 separately amended. Historical wording/provenance/correct PDF citations
retained. Main130 preserves2023's «ما كان يجوز». Global terminology found zero
occurrences in article bodies; preamble/signature outside collection not ingested.
No holds within supplied-amendment scope, no exhaustive later-law assurance.
196 preview chunks all size-ready; token validation pending.100 offline tests:
96 pass,4 optional DB skips. No evidence-law DB load/embeddings. Next command:
python -m legal_rag.load data/corpus/evidence_law --expect-searchable 196.
See docs/EVIDENCE_VERIFICATION.md for audit paths/scope.

LATEST2026-12-16 evidence_law verification:3 metadata docs (8,1244,1551),194
original main8 records. All194 now verified_html against independent dt/dd
identity/title/body/citation/hash checks; original text/titles/hashes unchanged.
14 amendment holds remain,180 partial eligible, NOT ready for final loading.
Missing24bis/131bis and global terminology/full2022-2023 consolidation pending.
Saved dated HTML+PDFs; visually reviewed4 PDF pages of1244 and1 of1551 for scope.
1244 HTML contains transcription differences from PDF; do not blindly consolidate.
verify_evidence.py and per-record source-comparison.json record evidence/backups.
96 offline tests:92 pass,4 optional DB skips. No DB or embeddings changed.
Next: reconciliation, not loading yet. See docs/EVIDENCE_VERIFICATION.md.

User-reported milestones supersede older pending entries below: penal_code loaded
560/492, generated496 chunks, token-checked and completed496 embeddings; answer
test review still pending. Criminal procedure loaded588/503, generated503 chunks,
embeddings completed, prosecution sample reviewed successfully against1/2/54.
These are session-reported milestones, not a fresh live database audit.

LATEST penal_code reconciliation2026-12-09 supersedes missing-act/18-hold counts:
560 units,495 main33 provisions including19 insertions,65 archival act records,
492 eligible. Only94 held (later juvenile63art5 conflicts with old9-year text);
308/340 repealed with historical_text. Full546/1570 PDFs transcribed and hashed;
all supplied HTML act records preserved. Ordinary20/407 unchanged;20bis,5 letters
after27 and13 after407 have separate IDs/suffixes. 213/223 remain source archives
but inserted407 provisions are created only once. Current West Bank scope retained.
reconcile_penal rebuilds from *.before-reconciliation.jsonl; keep these. Baseline
verify_penal refuses the reconciled corpus. Preview496 chunks all size-ready;
token validation still required. No penal load or embeddings yet. Next:
python -m legal_rag.load data/corpus/penal_code --expect-searchable 492.
See docs/PENAL_VERIFICATION.md for scope/evidence/remaining juvenile hold.

LATEST penal_code source review2026-12-09:19 metadata docs,476 main33 units,
all476 verified_html against saved structural HTML and9 explicit supplied
amendment reconstructions. verify_penal repaired89 judgment-count titles and6
website-alert prefixes with backups/audit; genuine legal wording preserved.
18 current-law holds plus2 repealed historical records remain excluded;456
partially eligible, NOT final/load-ready. Full2020/2023 PDFs visually reviewed
for scope but not transcribed; inserted20bis/27 letters/407 letters missing.
213/223 are identical source copies of one1995 order, no unit rows to deduplicate.
Next: operative consolidation and applicability review before load/chunk/embed.
See docs/PENAL_VERIFICATION.md. No DB or embedding changes in this review.

LATEST 2026-12-09 temporal preparation supersedes the missing-transcription/hold
statements below. criminal_2026_text.py contains all19 reviewed2165 articles;
reconcile_criminal builds pre/post-commencement versions from immutable
units.before-temporal.jsonl and writes today only. Current corpus588 units,
503 eligible,503 preview chunks, no size holds; all15 remaining amendment holds
resolved by retaining current wording with valid_until2027-01-18. Ordinary313
unchanged; separate313:bis exists only in derived post-commencement version.
Future repeal245/247/306 preserves historical_text. Future corpus589 records,
501 eligible on commencement date. All85 tests pass with DB checks enabled.
Migration008 APPLIED to project DB: validity columns/current_units view and
date-filtered chunk_embeddings. Search, exact lookup and article clarification
use current_units; bounds evaluated in Asia/Hebron. Criminal corpus NOT LOADED,
no new vectors generated. Next user command: python -m legal_rag.load
data/corpus/criminal_procedure --expect-searchable 503.
Then chunk/token/embed separately. See docs/CRIMINAL_VERIFICATION.md.
Do NOT rerun baseline verify_criminal on reconciled corpus (it now refuses).

LATEST follow-up 2026-12-09: reviewed2026 operation map now recorded in
verify_criminal.FUTURE_OPERATIONS with one-based PDF pages. Removed misplaced
amendment holds ONLY on ordinary313,369,486 after source matches; text unchanged.
313 bis remains a missing separate future insertion. Now15 main-law holds,
488 eligible,569 source-verified. Re-running verify_criminal preserves these
decisions. 2026 transcription/dated versions still pending; no DB changes.
Validated loader eligibility, unique IDs, counts, retained holds and rejection
of altered legal text. Earlier18-hold/485-eligible figures below are historical.

LATEST 2026-12-09 criminal_procedure source review: 569 unique units after removing
11 repeated IDs (originals and removed variants archived). verify_criminal compares
saved Maqam HTML by item ID, checks reviewed 2014/2018 operative reconstructions,
and pins three visually checked 1373 repeal-act PDF bodies. Applied 566 verified_html
and 3 pdf_transcribed_checked labels without changing legal text. Source fidelity is
NOT current-law completeness. 18 main-law units remain on amendment review hold;
66 amendment/repeal-act units are archival-only. Current eligibility: 485 units.
2026 act2165 has no transcribed units: PDF article19 delays commencement 90 days
after publication 2026-10-20 (90-day date 2027-01-18). It is not yet effective on
review date; premature repealed labels245/247/306 changed to amendment_pending.
Do not load/embed this field as complete. Next: temporal reconciliation and missing
313 bis/2026 transcription. See docs/CRIMINAL_VERIFICATION.md. No DB writes or API
embedding calls. Offline tests: 82 run, 79 passed, 3 optional DB tests skipped.

Updated: 2026-11-26. This is a working summary, not the full chat transcript.
Read AGENTS.md and verify the repository/database before making changes.

## Project and team

Palestinian legal RAG graduation project with Arabic questions and cited answers.
The user handles AI/RAG; their partner handles the website. Mobile/Flutter is
postponed. The user wants small, clearly explained steps. More legal fields will
be supplied later; do not treat corpus preparation or embeddings as globally done.

## Implemented pipeline

AUDIT 2026-11-26: semantic_search.py was restored to an older single-domain filter;
fixed again to support all and return source domains. Added real-vector DB regression.
All 77 tests pass with DB integration enabled. Dependencies/imports and migrations
check out. DB text equals local corpora, all 427 labour + 385 companies ready chunks
have current-profile vector links, zero chunk hash mismatches. No new embeddings or
source/DB mutations in this audit. Historical lower test totals below are superseded.

LATEST routing: answer and hybrid commands now default to domain=all (all loaded
fields); explicit domain flags retain restricted search. Keyword/vector queries
honor all with full eligibility/profile filters. Source metadata includes domain.
Simple bare article-text requests use DB matching: ambiguous numbers ask which law,
unique eligible matches return original text without Gemini. Parser is intentionally
limited; complex natural document references and paragraph requests are not routed
deterministically yet. Full offline suite: 75 passed, one optional DB test skipped.

Source corpus -> PostgreSQL -> derived chunks and normalized keyword text ->
Gemini document vectors -> keyword + semantic retrieval -> equal-weight RRF ->
Gemini Arabic answer with citations or partial/insufficient evidence status.

- Database: PostgreSQL 16 + pgvector in Docker; see docker-compose.yml and db.py.
- Migrations: 001 through 006; never rewrite applied migrations.
- Embedding: gemini-embedding-001, 1536 dimensions, L2 normalized.
- Document/query tasks: RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY respectively.
- Persistent document cache: embedding_cache; current eligible links in
  chunk_embeddings view. Cache survives reloads and reuses identical input hashes
  only under the matching provider/model/task/dimension/normalization/request profile.
- Keyword matching normalizes Arabic but has no stemming or synonym expansion.
- hybrid_search.py uses 20 candidates/method and up to five final distinct units
  by default, RRF k=60. It retains full parent text and each method's excerpt/rank.
- answer.py uses GEMINI_API_KEY; generation default gemini-3.5-flash-lite, override
  ANSWER_MODEL. Inspect .env.example, not secret values. Groq is no longer used.
- Current prompt version arabic-evidence-v4: direct corrections, selective clarification,
  conditional category application, pension/end-of-service distinction. Complete
  calculation inputs should not trigger invented worker-registration requirements.
- JSON schema + local checks reject malformed answers, unknown citation IDs and
  incomplete responses. They do not verify claim entailment or legal currency.
- Generation retries HTTP 500/502/503/504 up to three times after increasing delays
  plus jitter, reusing context. Other errors stop. Repeated 503s occurred in testing.
- No conversation memory, API/chat endpoint, calibrated relevance gate, reranker,
  automatic domain routing or reference-link expansion has been implemented here.

## Corpus and remaining preparation

LATEST 2026-12-02 procedural consolidation supersedes the earlier audit-only state:
359 records, 282 searchable main provisions, 13 repealed, 64 archival amendment acts.
All 40 2024 act articles transcribed/reviewed across 14 rendered PDF pages. Inserted
16 bis/125 bis, ordinary125 unchanged, Part XIV283-291 repealed via692art60. One
unverified archived record6art1 remains excluded. 286 chunk preview, no size holds.
Migration007 adds suffix/status/history/provenance; not applied to project DB yet.
No procedural DB load/embeddings. See docs/PROCEDURE_CONSOLIDATION.md. Review references
and later-amendment completeness separately. Earlier all-on-hold counts below are history.

2026-12-02 new civil_and_commercial_procedure corpus: 5 metadata records, 317 units.
Preparation incomplete. Dated Maqam HTML/PDF evidence saved; review_procedure report
has 284 HTML matches/33 differences but zero current-law approvals. Amendments need
consolidation, including missing 2024 act and inserted articles (16 مكرر), global
terminology changes and repeal handling. All records retained unverified/current_law_review.
source_policy prevents those statuses/flags and empty texts from being searchable
even if verification is accidentally promoted. Do NOT load/embed as current law yet.
Original text preserved and backed up. Latest offline run: 76 passed, two DB skips.

LATEST companies DB check: all 385 eligible company chunks are linked to current
cached embeddings. Token report supplied by user: all 385 pass, max 596 tokens,
110340 total tokens. Earlier pending-load/embedding statements below are historical.
LLC registration test exposed RRF overlap bias: article 65 semantic #1/keyword #40
was omitted. Hybrid now reserves a slot for semantic #1 when limit>1 if RRF would
discard it; ranks/scores unchanged. Do not mistake this for relevance calibration.
Latest suite: 71 passed, one optional DB test skipped.

LATEST: seven company oversized holds resolved in corpus preview. Paragraph v2 now
recognizes source bare/duplicated numeric labels without text edits: 264 numbered
articles + one definitions article, 973 entries, 81 plain articles. Chunker applies
company-specific nested excerpts with full governing introductions repeated and
requires_parent_context=true. Preview 385 chunks, all preparation-ready; token
validation still pending. No DB changes in this review step: user must reload
companies (--expect-searchable 346) and regenerate its chunks to replace prior 376.
Labour nested chunking unchanged. Latest suite 69 passed, one optional DB test skipped.
Historical counts below refer to earlier snapshots.

Latest paragraph preparation: legal_rag.paragraphs --write added 927 top-level
entries across 256 numbered articles plus article 1 definitions. 81 articles remain
plain text, eight have ambiguous/nonconsecutive numbering (169,178,185,202,231,245,
290,326) and are flagged paragraph_structure_review without invented clauses.
Text, hashes and verification preserved; backup units.before-paragraphs.jsonl and
report data/verification/companies/paragraph-report.json. Nested lists stay with
their numeric parent. Chunker supports source .1/.2 markers without changing text.
Companies corpus chunk preview: 376 chunks, 369 preparation-ready, seven oversized
holds (178,200,245,29,290,48,87). Token checks/DB chunk writes/embeddings still pending.
Latest full suite: 65 passed, one optional DB test skipped. No DB writes in this step.

Latest companies update: reviewed repairs now applied; all 346 pass HTML comparison
v2 and are verified_html, 0 held. Corrected headings in 16 records and title/body
boundaries in 66,226,346, with before/after audit extraction-repairs.json and backup.
Article 65 legal text unchanged: explicit reviewed trailing marker exception in
verify_companies, also visible in the individual Maqam item page. No DB load or
company embeddings yet. Next load with --expect-searchable 346, then chunk/token
review and embeddings. Older review counts below describe the earlier snapshot.

Companies domain now supplied: data/corpus/companies, Maqam 1211, one document,
346 articles (1-346). Schema adapted by legal_rag.prepare_companies with original
corpus backups. All source comparisons now complete: 326 verified_html, 20 held.
Evidence is saved under data/raw/maqam/legislation/1211/2026-11-25/; per-article
reports are under data/verification/companies/. verify_companies uses independent
dt/dd blocks, title/body, heading state and article URLs; only whitespace is ignored.
Text was preserved. Held articles: 65,66,226,227,228,321-326,338-346. Fix extraction
only through an explicitly reviewed change; snapshots show footer/boundary/heading
issues. No companies DB load or embeddings yet. Paragraph/reference extraction,
PDF comparison and amendment completeness still pending. Latest suite: 60 passed,
one optional DB test skipped. Do not treat HTML checks as verification of currency.

Last verified labour snapshot: 37 documents, 444 source units, 405 searchable units,
430 derived chunks, 427 embedding-eligible chunks linked to stored vectors.
These are historical verified counts, not a substitute for checking the current DB.
Three attachments remain held from retrieval/embedding:

- maqam:535:att:1:chunk:0
- maqam:857:att:1:chunk:0
- maqam:864:att:1:chunk:0

They need original-source structure review; do not remove holds just to increase
coverage. Existing source text must not be silently edited.

Other fields are planned. Their corpus files, trust checks, chunks, normalized
search copies and vectors STILL need processing when supplied. See
docs/NEW_DOMAINS.md. Current CLI retrieval defaults to labour; pass --domain to
search another field. There is no automatic all-fields search.

General pension legislation is absent from the current labour corpus. Maqam has
قانون التقاعد العام رقم (7) لسنة 2005م at https://maqam.najah.edu/legislation/102/,
but scope/amendments require review before future ingestion. Do not equate a pension
with end-of-service compensation or assume profit sharing means commission employment.

## Last unresolved test

test-v10.json asks when a late-arriving employee may receive a warning. It returns
general article 3 of Maqam document 857 and labels the answer answered. Those
passages do not establish the specific lateness thresholds/conditions, so the answer
is incomplete and should be partial. Inspect the held penalties attachment 857
against its source: it may contain the missing schedule. This is not fixed yet.

## Verification and sample files

Last full offline run: 56 discovered, 55 passed, one optional DB test skipped.
Latest focused answer run: eight passed. Re-run after changes rather than assuming.
Live examples cover maternity, breastfeeding, overtime arithmetic, annual leave,
incorrect premises, mixed scope, missing inputs, dialect and attempted fake citations.
Several improved outputs coexist with older baselines; filenames alone do not prove
which code generated them. Check prompt_version and contents. Do not silently edit
saved answers to make evaluation pass. JSON output reports can be regenerated.

## Useful commands

```powershell
python -m unittest discover -s tests -q
python -m legal_rag.hybrid_search "ما حقوق العاملة عند الولادة؟" --output hybrid-results.json
python -m legal_rag.answer "ما حقوق العاملة عند الولادة؟" --output answer-maternity.json
```

data/ is ignored by Git: another machine needs the corpus separately. A Git clone
does not transfer the Docker database, generated vectors or .env secrets. Read
all code/docs and inspect missing files before promising reproducibility.
