# Public retirement law: source verification,2026-12-20

## Current: reviewed core READY TO LOAD

Reconciliation supersedes the147-record staging state below.192 records across8
documents;142 searchable (126 main provisions +16 operative act provisions).
Source acts:206(21),108(18),1398(20),1568(4),381(3). Correct1398 identifies48/2022;
1568 is27/2023. Repealed360 and individual appointment520 remain metadata-only.
No fake Maqam IDs or extra main article numbers were created.

Main116 uses the2022 three-paragraph replacement. Main25 uses the2022 full text
and table plus2023 paragraphs12/13, preserving the pre1970-09-01 birth condition,
more-than28-year service condition,6% contribution difference and Treasury liability.
2007/2018 surviving operations include membership/contributions, retirement ages,
5% early-retirement reduction, inheritance and reporting/actuarial periods. Partial
amendments retain unaffected paragraphs. Main39 source flattened its paragraphs2/3
as lettered items: official consolidated39 corroborates the boundaries; the integrity
condition is retained as2, and accountability3 removed under1398art8. Original
versions and source titles are preserved;116's obsolete exclusion title is removed.

All8 pages of1398, both1568 pages and381's repeal page were visually reviewed;
PDF hashes/page references are pinned in retirement_amendment_text.py. The2022
insurance table preserves all36 age/percentage pairs (25→267%,60→33%); layout is
regularized into labelled rows. The2007 survivor-distribution table retains its
source heading/cell text. Main1 uses derived definition boundaries. Retirement
nested chunks repeat governing introductions; other domains' behavior is unchanged.

2022 applies on publication2022-10-25;2023 on issuance2023-09-06;2020 repeal381
on issuance2020-04-29.2018 source-version activation is publication2018-09-23,
while its clause18 expressly refers to retrospective operation from2006-09-01;
both concepts are retained rather than pretending the amendment was published2006.
2008 special provision ends31/03/2008 per official President source and is excluded
from current rules. It remains external evidence without an invented Maqam ID.
Repealed2020act360 is not applied as current;381's explicit repeal is searchable.
Appointment520 is not generalized into a current board-member rule.

Historical bodies, source URLs/PDF pages/hashes, and immutable before-reconciliation
JSONL baselines are preserved. Pending-identity file updated with resolved1398,
1568,381,360,520 and expired2008 status. Rebuild with
`python -m legal_rag.reconcile_retirement --write`; the earlier verification command
is baseline-only and must not be applied to the prepared192 records.

Validation:126 offline tests,122 passed and4 optional DB skips. Actual source IDs,
hashes, counts, loader/link mappings and key operation boundaries checked. Preview
154 chunks all size-ready;3 nonblocking structure warnings retain whole passages.
Gemini token validation and embeddings are still pending. No retirement database
writes or API embedding calls. Scope: reviewed2007/2018/2022/2023 core and2020
repeal, not exhaustive ancillary legislation or a full historical legal timeline.

Next:

```powershell
python -m legal_rag.load data/corpus/public_retirement_law --expect-searchable 142
```

Primary corroboration:
[2022 act1398](https://maqam.najah.edu/legislation/1398/),
[2023 act1568](https://maqam.najah.edu/legislation/1568/),
[official2008 time limit](https://president.ps/Main/ContentPage/873),
[official consolidated text](https://mjr.ogb.gov.ps/MergedLegislations/ViewText/18/).
The publisher's web-rendered merged text was consulted, but direct HTML download
returned403; do not claim a full local snapshot of that merged page was saved.

## Historical verification stage

147 supplied records:126 main-law102 provisions and21 amendment206 provisions.
139 matched saved dt/dd HTML article identity/title/body/citation/hash checks;
8 matched selected supplied amendments supported by explicit2007/2018 operations
(main1/13/16/17/18/19/22/24). They are marked verified_page_text rather than
pretending to match the old main-page wording. Per-record operation evidence and
source snapshot hashes are saved. This is fidelity verification, not full current
law consolidation or territorial/historical applicability certification.

The only body repair removes Markdown escape backslashes before underscores in
the206art14 table: actual numbers/percentages remain unchanged. Whitespace/table
layout is ignored for comparison. Legal words otherwise stay unchanged. Selected
amendment comparisons ignore quotes/commas/layout/terminal full stops, not numbers,
negations or decimal points. Original JSONL and README backups are preserved.

Important identity correction: Maqam1568 is27/2023, not48/2022 as supplied. The
main102 page links some48/2022 annotations to1568 incorrectly. Legislation metadata,
nested copies and relation titles now reflect the actual1568 identity.48/2022
remains separately pending with no invented Maqam ID. Pending27/2023 now resolves
to1568 but its full text is not ingested. Do not interpret a corrected source-link
identity as verification that every linked amendment note applies to that act.

Saved sources: data/raw/maqam/legislation/{102,206,108,1568}/2026-12-20.
1568's PDF was downloaded as evidence but has not been fully transcribed/reviewed.
Report: data/verification/public_retirement_law/source-comparison.json.
Command: `python -m legal_rag.verify_retirement --write`.

All147 retain staging/current-law or amendment-record exclusion holds; eligible0.
Metadata-only108/1568 remain un-ingested. Main116's supplied old wording must not
be enabled as current. Next: reconcile all2007/2018/2022/2023 operations (not only
the8 supplied changes), resolve2020 repealed act/repeal and2008 temporal scope,
validate commencement and paragraph/table structure, then load/chunk/token-check/
embed/evaluate. No retirement database writes or embedding API calls were made.

Validation:122 offline tests,118 passed and4 optional DB tests skipped. Actual
corpus audit confirms147 unique IDs, valid hashes/loader mappings, only206art14
escape repair, corrected metadata and zero current-eligible records.
