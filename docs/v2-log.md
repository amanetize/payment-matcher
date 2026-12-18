# v2 log

Choices between options, each with the number that decided it. Newest phase last. Plan: `payment-matcher-v2-plan.md` (one level above this repo).

## Phase 1: Same matcher, new backbone (18 Dec 2026)

### What shipped
- `engine2/orchestrator.py`: code state machine that runs v1's stages unchanged (`match_payment`, then `refine` for flagged payments), applies auto matches, and writes every step to a hash-chained event log. Each result carries a `trace`.
- `engine2/harness/`: `log.py` (event log, same chain format as `engine/guardian.py`), `contracts.py` (answer shapes), `budget.py`, `replay.py` (cassettes), `router.py` (the only path to a model), `tools.py` (read-only v1 tools with a tier allowlist; used from Phase 6).
- `api/match.py`: engine2 by default; `ENGINE=v1` or `"engine": "v1"` runs v1 directly. Response adds `engine` and `run_log` (events, head hash, verified).
- UI: a Trace panel in each payment's detail; the summary line shows the engine and the run-log check; the AI note says how many answers were replayed.
- Tests: `tests/test_engine2.py` (14 tests). Full suite: 54 tests pass, no network.

### Gate (offline, `python -m eval.v2.phase1_gate`, `eval/results/v2_phase1_gate.json`)

| Check | Result |
|---|---|
| Ledgers (all tiers, train seeds 1 to 3 and val seeds 4 to 8) | 24 |
| Payments | 4,794 |
| Code parity with v1, modes final and b0 | identical on all 24 |
| Model parity with v1, same answers in | identical on all 24 (529 model answers) |
| Replay with no client | identical results, 0 live calls |
| Kill switch | code-only statuses on all 24 |
| Run log chain | verified on every run; a one-field edit breaks it (test) |
| Answers with a shape problem, recorded not enforced | 66 of 529 (the fake model's deliberate "High") |

**Deviation from the plan's gate.** The plan asked for model-stage numbers within v1's run-to-run range. That needs live calls on the current data: v1's recorded model runs (`eval/results/llm_*.json`, 242 calls) were made on the data as it was on 1 Dec, and `eval/data` and `engine/normalize.py` have since been changed by another session (truncated narrations, real-style card and cash credits). Recorded answers cannot be replayed honestly against prompts they never saw. The gate instead proves the wrapper changes nothing: same answers in, same results out, on every ledger. The live re-baseline is a separate, budgeted run (below).

### Decisions

| Decision | Choice | Why |
|---|---|---|
| Default engine | v2 (`engine2`), v1 one flag away | Gate shows identical results on 4,794 payments; v1 stays as the challenger |
| Stage 4 answer shapes | recorded per call (`schema_ok`), not enforced | v1 parses permissively (lower-cases "High"); enforcing would change results. Enforced from Phase 6, when stage 4 is replaced |
| Replay key | sha256 of model id, contract name and version, system prompt, user prompt, max_tokens | Any change to engine, prompt or data gives a new key, so a stale answer is never replayed |
| Replay mode on the site | `auto`: recorded answer if the key exists, otherwise live under the caps; no key and a miss means code result | Demo needs no key and makes no calls once recorded |
| What counts against a budget | live attempts only, counted before the call (failed ones too); replayed answers are free | v1's capped client counted attempts for the same reason: an outage must not retry on every payment |
| Kill switch | `MODELS_OFF=1` | One flag for code-only mode |
| Tiers wired | T1 `openai/gpt-oss-20b` (stage 4, as evaluated in v1), T2 `openai/gpt-oss-120b` (no job yet) | |
| T2b (second model family) | deferred to Phase 6 | Needs the provider's current model list; unused until the panel |
| Memory storage | proposed: browser for the site (as learned payer names are now), a JSON file for evals, both behind one `MemoryStore` interface | Confirm when Phase 4 starts; nothing reads memory before then |
| Allowed packages | standard library so far; `openpyxl` allowed from Phase 3 | xlsx upload |
| Vercel limits | `maxDuration` 60 s (`vercel.json`), 2 MB request body, 3,000 rows | Bundle size not measured yet: check on the next deploy |

### Open decision for the owner: model key and spend

On 18 Dec the account's Groq key returned **HTTP 429 (rate limit reached for gpt-oss-20b)**. During Phase 1 testing the local API run tried live calls because the key was set in the shell: up to about 50 HTTP requests, all rejected with 429, no answers stored. All later tests ran with the key removed.

Options:
1. Stay on the free tier: record the demo and re-baseline when the limit resets; keep model evals small and replay-first.
2. A paid key with a hard monthly spend cap in the provider console: needed before Phase 6, where panel calibration is thousands of calls (plan section 7).

### Call budget

| Run | Calls | Status |
|---|---|---|
| Phase 1 gate | 0 | done (fake model, offline) |
| Record the demo cassette (`python -m eval.v2.record_demo`) | 61 (tier1 2, tier2 4, tier3 55) on T1 | waiting: rate limited on 18 Dec |
| Re-baseline v1 stage 4 on current val data, tier 3 seeds 4 to 8, one run | 293 on T1 | waiting: needs the owner's go-ahead |
| Phase 2 | 0 | no model work in Phase 2 |

### Not verified
- The UI change was not type-checked or opened in a browser: `node_modules` is not installed here.
- Not deployed. Nothing committed.

## Phase 2: Honest data and measurement (18 Dec 2026)

### What shipped
- **Real corpus registry** (`eval/real/`): `families.json` (layout families and their split), `sources.md` (where each family came from and the basis for using it), `layout_labels.json` (true column roles per family, for the Phase 3 ingest eval), `stats.py` (aggregates only, from train families, each family weighted equally) and its output `stats_train.json`. Raw files stay outside the repo.
- **Generator v2** (`eval/gen2.py`): easy, medium and hard profiles over the v1 ledger logic (tier 1, 2, 3). It re-renders the bank side: real-style layouts (`NEFT/<UTR>/<payer>`, `IMPS <ref> FROM <payer>`, `TRF FROM <payer>`, `CASHDEP/...`, `... POS ACQ SETTL ...`), the real 32-character field, payer length and UTR length sampled from real train statistics, stable accounts and UPI IDs per customer, proprietor and sister concern (one shared account in hard). Every ledger is also written as a full statement (credits, synthetic debits, running balance) in one of 8 file layouts, and its invoices in one of 3 export layouts, with the truth in `layouts/layout.json`. Canonical `invoices.csv` and `bank.csv` are always written, so v1 runs on them.
- **Splits**: `SYNTH_V2` in `eval/splits.py`: train 101 to 120, val 201 to 210, test 301 to 310 per profile (90 ledgers generated; test not generated). Unit is the ledger.
- **v1 generator**: two hooks added (a `finish` renderer and payer and refs kept on each payment). v1 output is byte-identical on all 24 v1 ledgers (checked, and kept as a test).
- **Eval harness** (`eval/v2/`): `bootstrap.py` (ledger counts, pooled metrics, bootstrap over ledgers, paired differences for ablations), `systems.py` (system and ablation registry), `run_v2_eval.py`, `stress.py`, `gen_check.py`, `criteria.json` and `criteria.py`, `publish.py`.
- **App**: the three sample datasets are now generator v2 validation ledger 201 (easy, medium, hard), with answer keys; the eval page has a new v2 section (v1 with intervals, stress table, generator check, targets).
- **Tests**: `tests/test_gen2.py` (12). Full suite: 66 pass.

### Real statistics (Kaggle family, train accounts, 35,662 deposit rows)

| Statistic | Value |
|---|---|
| Bank field width | 32 characters |
| Transfer-line narration length (NEFT, RTGS, IMPS, UPI) | p50 25, p90 28 |
| Payer length on NEFT and RTGS lines, per row | p50 3, p90 13 |
| UTR length | p10 13, p50 16 |
| Deposit families | cash deposits 48%, NEFT 12%, card settlements 8%, RTGS 8%, cheques 6%, transfers 4%, IMPS 2%, UPI under 0.1% |

### Gate

| Check | Result |
|---|---|
| Generator v2 hard profile vs real train statistics (`eval/results/v2_gen_check.json`, tolerances fixed in the script) | narration p50 27 vs 25, p90 32 vs 28, payer p50 3 vs 3, p90 11 vs 13, UTR p50 16 vs 16: all within tolerance |
| Interval width on val, hard tier, 10 ledgers | v1-code auto precision 98.6%, 95% interval 98.1 to 99.0 (width 0.9 points). A system at 99% or above would show a lower bound near 98.5%, so 10 test ledgers can show the 98% lower-bound target. No change to the test count. |
| `criteria.json` | frozen after the owner confirmed the draft values in chat (see "Targets frozen" below), before any test ledger exists |

To reach the generator check, three generator settings were changed, all against real train statistics only: payer length compared per row instead of per distinct payer (distinct counting favoured long payers, since short prefixes collide); no free-text remark on NEFT, RTGS and IMPS lines (real ones have none); UTR length sampled from the real distribution (13 or 16) instead of fixed at 16, which leaves room for longer payers inside the 32-character field. Tolerances were not changed.

### v1 baseline on v2 val ledgers (`eval/results/v2_val.md`)

| Profile, payments | System | Auto precision (95% interval) | Matched automatically | Wrong autos (of all) | Payments fully right | Traps to review |
|---|---|---|---|---|---|---|
| Easy, 1,122 | rules | 100.0% (1,001/1,001) | 89.2% | 0.0% | 95.2% | n/a |
| Easy, 1,122 | code | 100.0% (1,035/1,035) | 92.2% | 0.0% | 99.9% | n/a |
| Medium, 1,647 | rules | 100.0% (976/976) | 59.3% | 0.0% | 65.8% | n/a |
| Medium, 1,647 | code | 100.0% (1,317/1,317) | 80.0% | 0.0% | 97.8% | n/a |
| Hard, 3,162 | rules | 99.1% (98.5 to 99.6) | 35.5% | 0.3% | 42.4% | 0% |
| Hard, 3,162 | code | 98.6% (98.1 to 99.0) | 46.4% | 0.7% | 78.4% | 98.8% |

On the old hard data v1's code stages auto-matched 51 to 54%; real-shaped bank text brings it to 46.4%. v1 misses two of the draft targets already (precision at least 99%, wrong autos at most 0.5%), which is what v2 has to fix.

Stress curves (hard, v1-code, val seeds 201 to 205): coverage falls from 50% at a 48-character field to 24% at 20 characters, with precision flat near 98.7%; payments without invoice numbers barely change coverage (refs rarely survive the cut); look-alike traps at 20% bring coverage to 40%. Each point is 5 ledgers, so differences under about 2 points are noise.

### Decisions

| Decision | Choice | Why |
|---|---|---|
| What the one real family may set | text shape only: field width, lengths, payer length, UTR length, line layouts | It is pre-UPI (UPI under 0.1% of deposits) and one company (cash deposits are 48% of its deposits); channel mix and non-invoice share would make the ledgers look like that one business |
| Channel mix | assumed (UPI 45%, NEFT 30%, IMPS 12%, RTGS 5%, transfers 8%), flagged in every ledger's meta | Until recent, UPI-heavy families are added |
| Debit lines and file layouts | synthetic, flagged as assumed | Needed for running balances and the Phase 3 ingest eval |
| v2 seed ranges | 101 to 120, 201 to 210, 301 to 310 | Keeps v1 seeds 1 to 13 and their results comparable |
| Demo samples | val ledger 201 of each profile, canonical files | The current app reads only the canonical format until Phase 3; test ledgers stay locked |
| Phase 1 demo replay | no recorded answers exist; the new samples make any old ones useless anyway | Record after the samples settle (61 calls were estimated on the old samples) |

### Open
- **Real families**: one so far (`sources.md`). The plan wants at least 10 families and 40 files, half of train recent and UPI-heavy. Until then the channel mix is assumed and the Phase 3 unseen-family test has nothing to run on.
- **Reading labels** (50 hand-labelled lines per family) are a person's job; not done.
- **UI**: the eval page change and the trace panel are not type-checked or opened in a browser (`node_modules` not installed). Not deployed, not committed.

### Targets frozen

`eval/v2/criteria.json` frozen 2026-12-18T07:31:07+00:00, confirmed by project owner, in chat, targets sha256 `b18b029c687c77f9933388bde6f8f2f6a6960aa7492854d4c6f3302f5cfccb03`.

## Phase 3: Any statement format (18 Dec 2026)

### What shipped
- **`engine2/ingest/`**: `xlsx.py` (reads .xlsx with the standard library: an .xlsx is a zip of XML; no new package), `parse.py` (amounts with Indian commas, brackets and Cr/Dr suffixes; dates in day, month or year order, with month names, times and Excel serials), `table.py` (finds the header row under title rows, fingerprints the layout), `mapping.py` (code proposer from header words and what the values look like; model proposer through the router with an enforced answer contract and masked sample rows), `validate.py` (applies a mapping and checks it), `ingest.py` (person mapping, then the standard format, then a saved layout, then code, then model; canonical rows out; layout memory).
- **API**: every engine2 request goes through ingest. Files come as CSV text or base64 .xlsx (`bank_file`, `invoices_file`); v1's plain CSV fields still work and give identical results. A layout code cannot confirm comes back as `needs_mapping` with the header, first rows, the proposal and the reason; a person's mapping (`mappings`) is checked again before use. New layouts come back as `templates_learned`.
- **App**: uploads take CSV or .xlsx in any layout; a mapping screen (`app/MappingScreen.tsx`) lets a person pick each column's role and the date order; confirmed layouts are kept in this browser and sent with each request; the results line says how each file was read and which check confirmed it; the eval page shows the ingest numbers.
- **Tests**: `tests/test_ingest.py` (12). Full suite: 78 pass. Phase 1 parity gate still passes.

### Gate (`python -m eval.v2.ingest_eval`, code mapping only, no model calls)

| Check | Val (30 ledgers) | Train (60 ledgers) |
|---|---|---|
| Statements read with no person | 30/30 | 60/60 |
| ... with a balance column | 29/29 | 57/57 |
| ... without a balance column (opening and closing balance in the title rows) | 1/1 | 3/3 |
| Roles equal the true layout | 30/30 | 60/60 |
| Credits equal the standard file, in order | 30/30 | 60/60 |
| Same statement as .xlsx | 30/30 | 60/60 |
| Matching unchanged on the ingested files | 30/30 | 60/60 |
| Invoice exports read (standard, no customer id, GST columns) | 30/30 | 60/60 |
| Deliberately broken mappings accepted wrongly | **0 of 72** | **0 of 145** |

Broken mappings: credit and debit swapped (and the other money-column swaps) and every role shifted by one column are refused; day and month flipped is "corrected": the code ignores an order under which the dates do not parse and reads exactly the true credits. A short statement whose days are all 12 or under would be ambiguous and go to a person.

Real family `kaggle_indfor_2015_19` (train, so not unseen): 116,201 rows from 10 accounts in one file, read by code in about 1.3 s with roles equal to the hand labels, running balance holding on 100% of rows per account; both broken mappings refused.

**Not met yet: the unseen-family test.** There are no real val or test families. All 8 synthetic layouts were written by me, and the code's header word lists were written alongside them, so 100% here says the reader handles these layouts, not that it handles banks it has never seen. The target `unseen_family_mapping` (at least 90%) can only be measured once new real families are added.

### Bugs found by the gate
1. **Dates with month names called ambiguous.** `05-Jun-2026` parses under every day and month order; the check took that as ambiguity. Now: if every workable order gives the same dates, there is no ambiguity.
2. **A totals row overrode a failed running balance.** Layout L4 has a TOTAL row; with credit and debit swapped, the running balance held on 0% of rows, yet the check matched both sums anywhere in the totals row and called the mapping strong (4 of 22 swaps accepted on val). Now a failed running balance is final.
3. **A totals row can never prove direction.** A test then showed that even a column-by-column totals check agrees with a swapped mapping, because each total is the sum of its own column. A totals row now only catches misreads; without a balance (running, or opening plus credits minus debits equals closing) a person confirms the layout.

### Decisions

| Decision | Choice | Why |
|---|---|---|
| .xlsx | standard-library reader, no `openpyxl` | Keeps the engine dependency-free; the plan's allowance for `openpyxl` is not used |
| What makes a statement mapping usable without a person | a balance check: running balance on at least 98% of rows per account, or opening + credits - debits = closing | The only checks that tell credit from debit (bugs 2 and 3) |
| A failed running balance | final, nothing else can rescue the mapping | Bug 2 |
| Layout memory | per browser, keyed by a fingerprint of the header; a layout a person confirmed is trusted again when its parse checks pass | The person settled credit and debit; nothing in such a file can check it |
| Model mapping | T1 only on the site (T2 in code paths and tests); runs only when the AI step is on; masked sample rows; answer contract enforced; result checked like any other mapping | No live calls possible today (rate limit), so the gate is code-only; the model path is tested with scripted answers |
| Invoices without customer id | id derived from the customer name (`N-` plus letters and digits) | Matching needs a key; names are what the export has |
| GST columns | kept (`taxable`) and checked: taxable + GST = total | Needed later for TDS on the pre-GST amount |

### Call budget
Phase 3: 0 live calls (code mapping only; model mapping tested with scripted answers).

### Not verified
- UI changes (upload, mapping screen, results line, eval page) are not type-checked or opened in a browser (`node_modules` not installed). Not deployed, not committed.

## Phase 4: Messy bank lines (18 Dec 2026)

### What shipped
- **Reader v2** (`engine2/read/narration.py`), on top of v1's parser (unchanged): the UPI ID's local part, also when the bank cut the line before the `@` (`UPI/<ref>/PAT/pateltrade`); the last 4 account digits; `FT <ref> <payer>` lines; cash-pickup and card-acquiring credits marked not-an-invoice (`DSB CASH PICKP …`, `MSTR ACQ DOM`); payers containing digits dropped (codes, whole lines). A model (T1) reads the payer only when code finds none: its answer must appear in the line itself, and it is cached by the line's shape so a repeated layout costs one call.
- **Resolver** (`engine2/resolve/retrieval.py`): who paid, from strongest evidence: identity memory, a UPI ID prefix that fits exactly one customer, a payer prefix (3+ letters, honorific removed) that fits exactly one customer, then v1's score and rule. Ambiguous prefixes are never confident; acronyms and character 3-gram TF-IDF only rank the suggestions.
- **Identity memory** (`engine2/resolve/memory.py`): UPI ID, payer text (5+ letters) and last-4-digits-plus-payer keys, hashed with a per-business salt; a key seen for two customers is no longer trusted; memory never overrides a prefix the line itself points at. Read during matching; written from auto matches only if `learn_from_auto` is on (off, see decisions); writes from person-confirmed reviews come in Phase 8.
- **Matching**: `engine2/stages.py` is v1's `match_payment` (copied; v1 untouched) with the payer step pluggable. `run(resolve="v2")` is the default; `resolve="v1"` is exactly v1 (the Phase 1 parity gate and tests use it, and still pass on all 24 ledgers).
- **App**: each payment shows the payer text, how it was read and what tied it to a customer; the eval page has a v2 column and a "Reading who paid" paragraph.
- **Tests**: `tests/test_read.py` (12). Full suite: 90 pass.

### Development on train, then one val run on frozen code
Code hashes at the val run (sha256, first 16): `engine2/read/narration.py` 3d0fffc297655e49, `engine2/resolve/retrieval.py` 3fc5cddf3f00a947, `engine2/resolve/memory.py` c58ba9977da8c9e2, `engine2/stages.py` 0c1ed7e455f5b4d2, `engine2/orchestrator.py` 3ecce3f134928585. After the val run one change was made to `narration.py`: the model-read cache key (the line's shape instead of digits only), found by a unit test. It touches only the model path; the val run repeated afterwards gave identical numbers.

Changes made on train evidence (none from val): memory keys lengthened and memory barred from overriding the line (in-run memory had cost 0.7 points of fully-right payments on hard train); `learn_from_auto` turned off (no gain on train, a small loss on medium); a rule dropping payers of more than 4 words removed (it cut real names such as `SINGH AUTO PARTS LLP SE`); non-invoice patterns and the digit rule added from real train lines.

### Gate (val)

**Hard tier, payer to customer** (`eval/results/v2_read_val.json`, 2,988 customer payments):

| | v1 | v2 |
|---|---|---|
| Right customer first | 81.9% | 88.6% |
| Right customer in the top 3 | 93.2% | 94.8% |
| Payer settled with confidence | 63.6% | 78.6% |
| Confident but wrong | 0.10% | 0.07% |

**Hard tier, matching** (`eval/results/v2_val.md`, 10 ledgers, 3,162 payments, 95% intervals over ledgers):

| | v1-code | v2-read | Difference |
|---|---|---|---|
| Auto precision | 98.6% (98.1 to 99.0) | 99.0% (98.5 to 99.5) | +0.4 (+0.2 to +0.7) |
| Matched automatically | 46.4% | 51.5% | +5.2 (+4.3 to +6.0) |
| Wrong autos (of all) | 0.7% | 0.5% | |
| Payments fully right | 78.4% | 81.2% | +2.8 (+2.0 to +3.5) |
| Traps to review | 98.8% | 99.4% | |
| Right answer in top 3 (review) | 82.8% | 84.5% | |

Easy and medium: unchanged (identical numbers). In-run memory from auto matches: +0.1 coverage, no other change.

**Real lines, val accounts** (11,981 rows of families that can name a payer):

| | v1 | v2 |
|---|---|---|
| Clean payer | 68.6% | 68.6% |
| Wrong payer (harmful) | 1.55% | 1.12% |
| IMPS clean payer | 25.3% | 25.3% |
| IMPS wrong payer | 1.2% | 0.0% |

**Gate: partly met.** Hard tier: clean reads and resolution up, wrong reads not above v1. Real val: wrong reads down, **clean reads not up**. The val accounts write IMPS lines in a layout the train accounts do not have (the earlier session's finding); fixing it in code would mean tuning on val. The model reader is the intended fix and is built and tested with scripted answers, but cannot be measured live while the provider rate-limits the key.

On train, the real clean-payer rate went from 65.3% to 62.6%. All 457 lines behind the drop are cash-pickup credits (`DSB CASH PICKP …`) that v1 counted as named payers and v2 correctly marks not-an-invoice; v1's wrong payer reads on train fell from 2.92% to 0.05%.

Against the frozen targets (val numbers, not the test): hard precision 99.0% with a lower bound of 98.5% meets both parts of the precision target; wrong autos at 0.5% sit exactly at the 0.5% limit, with no margin; coverage is +5.2 points of the +10 required.

### Decisions

| Decision | Choice | Why |
|---|---|---|
| Memory storage | in memory per run now; browser store with person-confirmed writes in Phase 8 | Proposal from Phase 1, confirmed by the Phase 4 numbers: auto-written memory adds nothing measurable |
| `learn_from_auto` | off | Train: no gain on hard, coverage -0.2 on medium |
| Shortest remembered payer text | 5 letters; UPI IDs 6 | 3-letter codes such as `PAT` fit two customers and cost 0.7 points on hard train |
| Model reader | only when code finds no payer; answer must be copied from the line; cached by line shape | Grounding: the model can point at text, not supply a name |
| v1's matcher in engine2 | copied into `engine2/stages.py` with the payer step pluggable | v1 stays the untouched baseline; parity is tested |

### Call budget
Phase 4: 0 live calls (rate limit continues). The model reader is tested with scripted answers.

### Not verified
- UI changes not type-checked or opened in a browser. Not deployed, not committed.

## Phase 5: Measured confidence (18 Dec 2026)

### What shipped
- **Features** (`engine2/score/features.py`): per proposal (a payment and one suggested invoice set): kind, stage, position, how many suggestions and how many add up exactly, residual, set size, payer confidence and how the payer was resolved, whether the candidate customer is the payer's customer, name score and prefix hit, invoice ages, round amounts, channel, references, what v1's rules concluded, and three interactions for known failure modes (round single-invoice amounts, ambiguous prefixes, unconfident lump sums).
- **Scorer** (`engine2/score/model.py`, `model.json`): logistic regression (56 features) trained in plain Python by `eval/v2/train_ranker.py` on train ledgers 101 to 114 (10,439 proposals), isotonic calibration fitted on train ledgers 115 to 120 (4,535 proposals). Scoring is a dot product and a lookup: no ML package in the app.
- **Routing**: suggestions re-ordered by probability; a payment is applied automatically only if its top suggestion adds up exactly to the payment (code check) and its probability is at least the threshold; everything else goes to review. v1's hand thresholds no longer decide auto when the scorer is on. `run(scorer=...)`; the API loads the model and uses it when it has a threshold (`SCORER=off` turns it off).
- **Threshold** (`eval/v2/choose_threshold.py`): rule written into the script before it ran, file hashes recorded at that point (`choose_threshold.py` 03944cf15f69bb8d, `model.json` 88d33ae5a8d5367b, `features.py` 4afa323d8d2a567c, `model.py` ceed63980309d2a9). Rule: the smallest threshold on a fixed grid with hard val precision at least 99.0%, its ledger-bootstrap lower bound at least 98.0%, hard wrong autos at most 0.5%, and easy and medium precision at least 99.5%. Each grid point is a full pipeline run (earlier auto matches change later payments). **Chosen: 0.96.**
- **App**: each payment shows the estimated chance its first suggestion is right, the bar, and what v1's rules alone would have said; the results line states the bar and that it was set on synthetic data; the eval page has a v2-with-learned-confidence column and the risk-coverage curve.
- **Tests**: `tests/test_score.py` (7). Full suite: 97 pass. Phase 1 parity gate still passes.

### Gate (val)

Calibration out of sample (`eval/results/v2_calibration_val.json`, 7,352 val proposals): average calibration error 0.9% (1.1% on proposals that can be applied). Proposals scored 0.9 to 1.0 average 0.991 and are right 0.992 of the time; the 0.6 to 0.8 bins are over-confident by about 6 to 11 points, on few proposals (183).

Risk-coverage on hard val (`eval/results/v2_threshold_curve.json`): 0.95 gives 99.07% at 57.6% coverage but 0.54% wrong autos (fails); 0.96 gives 99.20% (lower bound 98.76%) at 55.5% and 0.44%; 0.99 gives 99.51% at 45.0%; 0.999 gives 100% at 9.0%.

Matching (`eval/results/v2_val.md`, 95% intervals over ledgers):

| Hard, 3,162 payments | v1-code | v2-read (Phase 4) | v2-scored |
|---|---|---|---|
| Auto precision | 98.57% (98.1 to 99.0) | 98.96% (98.5 to 99.5) | **99.20%** (98.7 to 99.7) |
| Matched automatically | 46.4% | 51.5% | **55.5%** |
| Wrong autos (of all) | 0.66% | 0.54% | **0.44%** |
| Payments fully right | 78.4% | 81.2% | **84.3%** |
| Traps to review | 98.8% | 99.4% | 99.4% |
| Right answer in top 3 (review) | 82.8% | 84.5% | 84.1% |

v2-scored over v2-read on hard: precision +0.2 (0.0 to +0.6), coverage +4.0 (+3.4 to +4.5), fully right +3.2 (+2.3 to +4.0). Medium: coverage 80.0% to 85.2% at 100% precision. Easy: 92.3% to 93.6% at 100%.

**Gate met**: precision at the chosen threshold meets the target on val (99.20%, lower bound 98.76%), and coverage is above v1's (46.4%) and Phase 4's (51.5%) while precision is higher than both.

Honest caveats:
- The threshold was chosen on val and is reported on val, so these val numbers flatter it; the one-time test run is the honest measure.
- It is the boundary point: one grid step lower fails on wrong autos. On test, wrong autos could land at or above the 0.5% limit.
- Against the frozen targets (val): precision, lower bound, wrong autos and traps are met; coverage is v1 plus 9.1 points, short of the +10 required.
- Top-3 recall on medium review items fell from 97.3% to 95.6%: the scorer moves easy review items to auto, leaving harder ones in review, and its re-ordering is not always better than v1's for partial payments.
- Everything is synthetic. A pilot sets its own threshold in shadow mode.

### Decisions

| Decision | Choice | Why |
|---|---|---|
| Model | L2 logistic regression, plain Python, Adam, fixed seed | No ML packages here or on Vercel; enough to beat v1's rules on train |
| Calibration | isotonic, on train ledgers kept out of fitting (115 to 120) | Raw model calibration error 5.8%; calibrated 0.6% in sample, 0.9% on val |
| What can be auto | exact-sum sets only (reference, exact amount, single, lump sum, unresolved payer, model payer); hypotheses (TDS, bank charges, partial, advance) always go to review | Code checks first; a probability never overrides an amount check |
| Threshold rule | smallest grid value meeting the frozen hard targets plus 99.5% on easy and medium | Written before the curve was computed; most coverage among passing values |
| Threshold value | 0.96 | The rule's result |

### Call budget
Phase 5: 0 live calls.

### Not verified
- UI changes (probability line, results line, eval page curve) not type-checked or opened in a browser. Not deployed, not committed.
