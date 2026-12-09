# Penal-code source review

## Current state after reconciliation

The earlier source-review counts below are historical. `reconcile_penal --write`
has prepared560 records across19 documents:495 main-code provisions (476 ordinary
plus19 inserted), and65 archival amendment articles. There are492 eligible main
provisions;308/340 are repealed and retained with historical_text, and94 remains
held because later Juvenile Protection Law63 article5 conflicts with the older age
rule. The later rule was not silently relabeled as article94 or added to this
domain without its full context. Its source snapshot is saved separately.

All reviewed supplied amendments are represented, including2020 act546 (9 PDF
articles) and2023 act1570 (3 PDF articles). Both transcriptions are pinned to
reviewed PDF hashes in legal_rag/penal_amendment_text.py. Legal list layout and
nonsemantic diacritics are regularized, not summarized. Reconstructed185/187 retain
their unaffected paragraphs;208 preserves definitions, penalties and exceptions.

Inserted identities are distinct:20:bis;27:letter-1 through letter-5;
407:letter-1 through letter-13. Arabic suffixes are stored separately for headings.
Ordinary20 and407 stay unchanged. Military-order substitutions remain explicitly
sourced to their West Bank instruments, not presented as applying throughout Gaza.
For27, the1985 source's500-fils replacement is applied to the1963 half-dinar
wording using an explicit reviewed currency equivalence recorded in provenance.
Historical acts and replaced1962/1963/1966 wording remain in archival act records.
213 and223 are kept as distinct source archives; inserted407 provisions are
created once from223, with213 marked as its duplicate source in metadata.

Immutable rebuild inputs: units.before-reconciliation.jsonl and
legislation.before-reconciliation.jsonl. Do not delete them if reproducibility is
needed. Re-running reconcile_penal rebuilds from those baselines. Do not run the
baseline verify_penal command on the reconciled corpus; it refuses that input.

Evidence: data/verification/penal_code/reconciliation.json and
data/transcriptions/penal_amendments_reviewed.json. No database changes or new
embeddings. Loader mappings, references and unique IDs must pass before loading.
Chunk preview:492 eligible units,496 chunks, all preparation-ready; token counts
have NOT been validated. Existing paragraph-review warnings are nonblocking because
the complete corresponding passages remain within the preparation size threshold.
Reference graphs are not extracted; no exhaustive later-amendment assurance is made.

Next command:

```powershell
python -m legal_rag.load data/corpus/penal_code --expect-searchable 492
```

## Initial source review (historical)

Review date: 2026-12-09. Domain: penal_code, main Maqam33,476 supplied articles.
The field has19 legislation metadata records, with18 amendment documents still
having zero transcribed article records. No database load or embeddings performed.

## Applied source checks

`legal_rag.verify_penal` compares independent dt/dd article boundaries by Maqam
item ID against dated saved HTML. Whitespace is ignored, not Arabic words.
All476 supplied articles passed: ordinary source copies plus nine explicit
provisional reconstructions checked against their actual amendment wording.
Those comparisons establish source fidelity, not full current-law completeness.

89 judgment-count labels were wrongly used as article titles. Removed those
labels; genuine headings already in the passage remain there. Six leading website
amendment alerts were removed only where the complete authoritative legal passage
matched the remaining suffix AND the prefix matched the website alert text.
No broad deletion of amendment phrases or legal references was performed.

Original files: units.before-source-verification.jsonl and
legislation.before-source-verification.jsonl; also keep the supplied source.md
and units.before-consolidation.jsonl. Per-record before/after evidence and snapshot
hashes: data/verification/penal_code/source-comparison.json.
Sources: data/raw/maqam/legislation/<id>/2026-12-09/verification-page.html.

## Remaining work before loading

18 main articles remain held:14,15,24,26,27,94,98,99,114,120,124,125,126,
185,187,208,407,421. Two repealed articles308/340 are retained historically and
excluded. Current partial eligibility is456; this is NOT a load-ready final count.

Both2020 act546 PDF pages were visually reviewed: nine act articles, including
additions to14/15, separate20bis, and changes to185/187. All three2023 act1570
PDF pages were visually reviewed: three act articles, including replacement208.
Their full texts still need transcription and operative consolidation.
Military-order insertions after27 and407 also need separate suffixed identities,
plus an explicit applicability review. Ordinary anchors are not automatically
replaced just because a new suffixed article is inserted.

Maqam213 and223 contain identical article texts for the same1995 order. Retain
source provenance for both; use a canonical document during consolidation rather
than duplicating its inserted provisions. Neither has unit records yet.

General repealing clauses do not automatically repeal every related provision.
The territorial scope of the main law remains west_bank; amendment-site metadata
does not justify applying the entire main law in Gaza. No exhaustive search for
all subsequent amendments is claimed. Source verification is complete for the
supplied476 records; current-law consolidation remains the next step.
