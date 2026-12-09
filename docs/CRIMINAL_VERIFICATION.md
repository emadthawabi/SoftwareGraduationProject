# Criminal procedure source review

## Current state after temporal reconciliation

The sections below describing missing transcription/15 holds are the initial
review history, superseded by this section. All19 act2165 articles are now
transcribed in legal_rag/criminal_2026_text.py and exported to
data/transcriptions/criminal_2165_reviewed.json, with PDF pages and hash.
Line wraps, list markers and nonsemantic diacritics are regularized.

`python -m legal_rag.reconcile_criminal --write` builds today's corpus from
units.before-temporal.jsonl and legislation.before-temporal.jsonl. Keep these
immutable baselines. Another date can be previewed with `--as-of 2027-01-18`,
but writes require today's Hebron date.
Do not use verify_criminal again on this reconciled corpus; it is a baseline audit.

Current pre-commencement corpus:588 records,503 eligible units and503 preview
chunks. All15 remaining holds are resolved by retaining their reviewed CURRENT
wording with an exclusive valid_until2027-01-18, not by applying future text early.
Ordinary313,369,486 retain their existing wording. All source text from the569-unit
baseline is unchanged in this pre-commencement corpus.

Derived versions under data/derived/criminal_procedure/:

- pre-commencement.jsonl:588 records,503 eligible before the boundary.
- post-commencement.jsonl:589 records,501 eligible at the boundary; inserted
  maqam:20:art:313:bis is separate from ordinary313. Repealed245/247/306 retain
  historical_text and have no operative text. Act records remain archival-only.

Migration008 is already applied to the project DB. It adds valid_from/valid_until,
current_units, and date-filtered chunk_embeddings. Keyword/semantic/exact lookup
and bare-article clarification all use the date filter. Boundaries use Asia/Hebron;
start is inclusive and end exclusive. Unbounded existing domains retain behavior.
Old wording automatically stops being retrieved when it expires, even with cached
vectors. Activating new wording still requires reconcile, reload, regenerate chunks,
token validation and embeddings; it is not an automatic database version switch.

Audit: data/verification/criminal_procedure/temporal-reconciliation.json.
All85 tests passed with database checks enabled. Preview has one nonblocking
paragraph-structure warning on485: its full short article is retained as one chunk.
The source_content_issue warnings record the stated review scope, not size holds.
Token validation has NOT been performed, and criminal data is NOT loaded/embedded.

Next command:

```powershell
python -m legal_rag.load data/corpus/criminal_procedure --expect-searchable 503
```

## Initial source review (historical)

Review date: 2026-12-09. Source fidelity is separate from legal currency.

The corpus has seven legislation metadata records and 569 unique units after
removing 11 repeated identifiers. The main law has 486 unique article records.
Original backups and complete removed variants remain available locally.

`python -m legal_rag.verify_criminal` compares locally saved sources and saves a
report; `--write` applies labels with backups. It makes no network/API/database
calls and does not change article text. Requires the team's ignored data files.

Evidence: `data/raw/maqam/legislation/<id>/2026-12-09/verification-page.html`.
Maqam1373 and2165 PDFs and rendered review pages are also saved locally.
Report: `data/verification/criminal_procedure/source-comparison.json`.

## What was verified

- 566 records: HTML fidelity, including explicit reviewed title/wrapper variations
  and operative reconstructions from2014 act73 and2018 act71. Comparison ignores
  whitespace and, for reconstructed main provisions only, numbered paragraph marker
  formatting. It does not normalize legal words or silently rewrite the corpus.
- Three1373 records: bodies visually checked against Gazette193 pages76-77;
  exact reviewed corpus text hashes pinned in the verification code.
- 2026 act2165 PDF: all eight pages visually inspected for scope and commencement.
  It has19 articles but still no transcribed corpus units. This inspection does
  not make its missing text verified or searchable.

## Remaining restrictions

15 main-law records remain held:72,186,229,231,244,245,247,302,304,306,
319,324,329,333,372. Each is mapped to a specific future operation and PDF pages
in source-comparison.json. Article313 ordinary,369 and486 had misplaced holds:
their source-checked text remains unchanged and those holds are now removed.
Article313 bis is a separate future insertion, not a replacement for ordinary313.
The chapter-insertion note at486 does not amend its commencement provision.
Future repeal targets245/247/306 were incorrectly labeled already repealed:
they now carry amendment_pending and remain excluded.

66 amendment/repeal-act records (1242,73,71,1373) are archival-only. In particular,
repealed2022 act1242 must not supply operative replacement wording to answers.
488 units pass current loader eligibility, but the domain is not complete.

Act2165 article19 provides commencement90 days after publication2026-10-20;
the90-day date is2027-01-18. As of review date its changes must not be treated as
already operative. Maqam's status label alone does not resolve commencement.
Temporal consolidation, transcription and separate313 bis identity remain pending.
No assurance is made that all later amendments or territorial differences have
been covered. Do not remove holds just to make loading/embedding counts larger.

Next: reconcile current versus future text, preserving history and effective dates,
before loading, chunking, token validation and embeddings for this field.
