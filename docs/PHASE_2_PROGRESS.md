# EmailOps Phase 2 progress

**Phase 2 is complete. Tasks 85–109 are closed.** Development is paused after Task 109. [Final Phase 2 handover](PHASE_2_HANDOVER.md)

## Task 110 post-Phase-2 integration

The normal Outlook CLI now supports permanent real-email extraction under `ENABLE_REAL_EMAIL_EXTRACTION=true`. When disabled, only local synchronization and preprocessing run. The synthetic fixture path remains independent. No real email needs a manually entered identity, hash or secondary authorization.

The extractor reads only eligible stored records for the connected mailbox and checks the real-email setting before every attempt. Sync is committed independently. The normal run follows the complete Graph delta continuation chain and processes all eligible pending and retryable records, including previously persisted email. `--extract-limit` is an optional diagnostic cap with no default. Existing email status and processing logs record task, empty, invalid and failed outcomes. Provider retries stay bounded, and a provider stop preserves the remaining eligible work. Row locking limits concurrent duplicate attempts. An interruption after provider execution but before the outcome commit can still lead to a repeat call. No migration was introduced.

Implementation verification collected and passed **426 permanent tests**, including all six existing MySQL integration tests and 18 added Task 110 cases. There were no failures, skips, deselections or pytest warnings. Providers were mocked. Alembic current and head were both `b8f63a2d901e`, with no schema drift. The local ignored `.env` enables real extraction. [Supported commands and privacy boundary](../README.md#sync-preprocessing-and-extraction)

Live verification on December 12, 2026 used the normal CLI with a one-email limit. Incremental Graph sync inserted three messages and reported one removal notice. The application selected one new eligible email without supplied message details. Gemini 3.5 Flash-Lite returned HTTP 200 on the first attempt, using 361 input tokens and 119 output tokens. The response passed Pydantic validation. Local validation promoted the next-day task to High and set its priority evidence from the source deadline wording. No sender, recipient, email content, provider response or task contents are tracked here.

The bounded repeat synced normally with `--extract-limit 0` because two other emails were still queued. It fetched no changes and made no outbound generation requests. A read-only check using the normal eligibility selection confirmed one message row, one successful outcome, and exclusion of the processed row from future normal runs. The checkpoint remained valid, real extraction remained enabled, and the post-run Alembic check found no drift at `b8f63a2d901e`.

### Uncapped normal execution and live repeat

Removed the CLI's default limit of one email and the queue-marker requirement for automatic selection. The existing Graph delta path already paginated without a total email cap. It now reports the observed page count without changing continuation, lookback or recovery behavior. The normal CLI processes the eligible pending and retryable snapshot once, excluding successful unchanged records and non-retryable failures. Provider pauses leave remaining work eligible.

The complete suite collected and passed **430 tests**, including the six existing MySQL integration tests, with zero failures, skips, deselections or pytest warnings. Regression coverage includes initial and incremental Graph pagination across multiple pages and preservation and recovery of remaining pending work after mocked HTTP 429 and 503 failures.

The uncapped live run received one Graph page and one removal notice, with no insertions or updates. It processed all six previously pending emails without supplying email details. Gemini returned three task results and three successful empty results, all HTTP 200 on the first attempt. Reported use was 2,799 input tokens, 252 output tokens and 3,051 total tokens. Extraction took 35.826 seconds with pacing and no eligible work remained. Independent review found the three task titles supported by the source. The extractor left three intended owners unset and flagged them for review. No extraction intelligence was changed during the run.

The uncapped repeat received one empty delta page and sent zero Gemini requests. Read-only checks found one successful outcome for each of the six messages, no duplicate Graph message identity in the connected mailbox and a valid saved checkpoint. Local real-email extraction remains enabled. Database revision and migration head remain `b8f63a2d901e` with no drift. Detailed live output was retained only in a local temporary transcript, outside Git.

### Ownership and Outlook deletion follow-up

- **Ownership.** The earlier raw Gemini responses already omitted all three owners. The original Python validator normalized provided owners and flagged missing ones. Real-email validation now checks each grounded task for an explicit assignment, then a personal commitment, then a greeting or direct address, then a sole direct To recipient. It uses verified display names when they match unambiguously and exact addresses when a recipient name is unavailable. A renewed quoted commitment can use the original author's address-backed header. Ambiguous assignments, CC-only metadata and unrenewed history never supply a default owner. The model, prompt, schema, deadline and priority rules are preserved. The synthetic workflow and historical evaluation still use their original ownership behavior.
- **Deletion.** The previous sync counted and ignored removal notices. An existing local email could therefore remain eligible after Outlook removed it. The previous live transcript established one ignored notice and no new inserts, but did not establish which message it referred to or show a body fetched from Deleted Items. Sync now checks unique IDs from the Inbox delta and the connected mailbox's stored rows using body-free Graph batches of up to 20. An active primary-mailbox folder move preserves the row. Deleted Items, descendants and Recoverable Items Deletions are excluded. An item-specific `ErrorItemNotFound` in a verified personal mailbox can confirm absence. For organizational or mixed authority configurations that response stays unresolved because a separate Online Archive can change the ID. Ambiguous Graph errors and locations defer extraction. Unresolved Inbox changes keep the previous checkpoint so changes can replay. [Inbox delta removal semantics](https://learn.microsoft.com/en-us/graph/api/message-delta?view=graph-rest-1.0) · [Immutable Outlook IDs](https://learn.microsoft.com/en-us/graph/outlook-immutable-id) · [Personal Microsoft authority](https://learn.microsoft.com/en-us/entra/identity-platform/msal-client-application-configuration)
- **Persistence and timing.** Deletion is rechecked under the email row lock. The email, its processing logs, tasks and reminders are purged in one transaction. Pending, retryable, selected and historical extraction all recheck location immediately before each outbound attempt, after pacing. Messages rediscovered in the Inbox after restoration are eligible again. Legacy checkpoints can still cause Graph to include old body fields in Inbox delta responses. The delta reader discards those fields and loads current bodies only for verified Inbox changes. The existing checkpoint was preserved. Graph visibility and concurrent mailbox action leave a race between verification and a request. Local deletion cannot withdraw a prior Gemini request or erase a user-owned export or backup.
- **PASS, offline and mocked regression.** The suite collected and passed **480 tests** in 11.01 seconds, including all six original MySQL integration tests and new rollback-isolated tests for deletion, dependencies, restoration and cross-mailbox isolation. There were zero failures, skips, deselections or pytest warnings. Replaying all six saved Gemini responses raised correct owners from 0/3 to 3/3 on the three tasks. Two ownership-only review flags cleared. The ambiguous relative deadline stayed flagged. Titles, deadlines and priorities stayed the same, as did all three no-task results.
- **PASS, database and security.** Read-only checks found zero orphan tasks, reminders or processing logs and zero duplicate mailbox message IDs. Alembic current and head both remain `b8f63a2d901e` with no schema drift. Local extraction remains enabled. The local environment and MSAL cache are ignored by Git.
- The offline verification above preceded the coordinated Outlook and Gemini run.

#### Coordinated live round on December 12, 2026

- **PASS, greeting and direct address.** The normal uncapped workflow received five changes on one Graph page, including two removal notices. It inserted and extracted three new emails, all with correctly grounded owners in the final result. Python populated two missing owners and preserved the exact source spelling for the third. Two ownership-only review flags cleared. Three Gemini requests returned HTTP 200 with no retries. Reported usage was 1,056 input tokens, 275 output tokens and 1,331 total. The extraction interval was 16.683 seconds, including pacing. Detailed private diagnostics stayed outside Git.
- **Initial FAIL and corrected PASS, confirmed deletions.** The first run failed to classify seven stored email locations and safely deferred them, retaining its checkpoint. Read-only Graph metadata placed them in the Purges folder under the parent of the authenticated mailbox's well-known Recoverable Items Deletions folder. The classifier now confirms Purges using that parent ID and the folder name. A similarly named active folder stays active. Coverage increased to **482 passing tests** including the six original MySQL integration tests, with zero failures, skips, deselections or pytest warnings. The uncapped rerun removed seven previously processed emails and ten dependent processing logs in 13.132 seconds of sync. It preserved all three active rows and their outcome logs, saved the checkpoint and sent zero Gemini requests. No live task or reminder rows existed. Their transactional cleanup was covered by MySQL tests. [Microsoft Recoverable Items folder behavior](https://learn.microsoft.com/en-us/exchange/security-and-compliance/recoverable-items-folder/recoverable-items-folder)
- **PASS, uncapped repeat and integrity.** A further normal run received one empty Graph page, found zero eligible items and sent zero Gemini requests. The seven deleted records stayed absent. Queries found zero duplicate mailbox IDs and zero orphan tasks, reminders or processing logs. Alembic current and head are both `b8f63a2d901e` with no schema drift.
- **Automated verification only.** Explicit assignment overriding a greeting, sender commitment, sole To fallback and deletion before first storage were covered by automated tests. The live run recorded zero confirmed deleted delta items without an existing MySQL record. The live database had no task or reminder rows. Their dependent cleanup was verified in MySQL tests.

### Task 110 closure and Phase 2 lock

On December 12, 2026, the user approved Task 110 and its existing live results and formally locked Phase 2. The final regression run in Windows CMD collected and passed **482 tests** in 31.76 seconds, including the six original MySQL integration tests, with zero failures, skips, deselections or pytest warnings. Outlook and Gemini transports were mocked during closure verification.

Read-only database checks confirmed that the seven previously deleted email records and their ten logs were still absent. The connected user, the three active email records and their three successful outcomes, and the saved sync checkpoint were preserved. There were zero orphan tasks, reminders or logs and zero duplicate mailbox message IDs. MySQL and Alembic both reported revision `b8f63a2d901e`, with no schema drift.

The closure scan checked 65 repository files, including the reviewed additions, for configured secret values, common credential and token formats, authentication cache files, and private content from the saved live transcripts. It found no matches. The local `.env` and MSAL cache remain excluded from Git.

The closure scope includes the opt-in real-email extraction path, full Outlook pagination, ownership resolution, verified deletion and dependent cleanup, regression coverage, and documentation. Provider outages can defer work. Graph observation and Gemini requests cannot be made atomic, and a local purge cannot withdraw content already sent. Task and reminder persistence from live extraction remains outside this checkpoint. The two mandatory final-project reviews remain deferred. The user must explicitly authorize any subsequent phase.

## Completed work

- Tasks 1–94 are in checkpoint `914a2d2`. The checkpoint covers the Outlook and MySQL foundation, local email cleaning and classification, preprocessing persistence, and the structured extraction schemas. Its permanent suite passed 185 tests.
- Task 95 is in checkpoint `ff63670` with 203 passing tests. It adds `build_extraction_prompt(email, timezone_name=user.timezone)`, which prepares separate system instructions and email JSON. The response schema comes directly from `TaskExtractionResult`.
- Task 96 is in checkpoint `cf96858` with 225 passing tests. It adds a Gemini extractor with structured response validation, retry handling, and configurable pacing.
- Task 97 is in checkpoint `fd74487` with 244 passing tests. It gates every extraction on a repository-approved synthetic email fixture.
- Task 98 is in checkpoint `85ff06a` with 248 passing tests. It records Gemini processing outcomes and provider-reported token counts.
- Task 99 is in checkpoint `36ec78d` with 254 passing tests. It adds permanent end-to-end extraction contract tests using synthetic email and mocked Gemini HTTP.
- Task 100 is in checkpoint `bcde31c` with 255 passing tests. It verified live Gemini extraction with the user-approved `task100-qa-handoff` fixture.
- Task 101 is in checkpoint `3dabe40` with 307 passing tests. It adds the versioned 50-email labelled synthetic evaluation corpus.
- Task 102 is in checkpoint `2654751` with 316 passing tests. It adds an offline evaluator for saved extraction results.
- Task 103 is in checkpoint `11f45f6` with 317 passing tests. It establishes the initial live baseline on all 50 approved synthetic emails.
- Task 104 benchmarked three prompt variants on the original corpus and a new approved holdout. It retained the baseline at that checkpoint because it detected more tasks.
- Task 105 paused stronger-model comparison and verified the approved extraction architecture changes on five synthetic cases.

## Task 95 decisions

- The context includes the full cleaned body and its quoted or forwarded history, plus subject, sender, To and CC, received timestamps, timezone, and classification flags. For a missing cleaned body, the builder reuses the existing cleaner without persisting the result. Unknown recipients are represented by `null` and known empty lists by `[]`.
- Stored naive timestamps are UTC. The builder includes both the original instant in UTC and the local timestamp in the configured IANA timezone. The `tzdata` dependency provides timezone rules on Windows. An absent or invalid timezone yields a null local anchor.
- The prompt asks for each distinct current action once and uses conversation history to resolve references and updates. It excludes completed, cancelled, superseded, and merely historical requests. It requires source quotes, anchors relative deadlines to the message that states them, and uses review flags for material uncertainty such as ambiguous ownership or deadlines.
- Email fields are serialized as untrusted JSON content, separate from trusted instructions. The instructions prohibit tool use, opening links, and following text that attempts to control extraction.

## Task 95 verification and limitations

- The complete permanent suite passed **203 tests**, including 18 new synthetic prompt cases and all six MySQL integration tests. The test run used CMD and Python 3.15.2 in the existing `.venv` with `tzdata` 2026.6.
- `pip check` passed. Live MySQL remains at Alembic head `b8f63a2d901e`, and `alembic check` found no schema drift.
- Conversation context is limited to the history embedded in the supplied email. Prompt preparation preserves its full cleaned body. Model context-window limits, extraction accuracy, and resistance to injected instructions require verification when the model is integrated.
- Verification was local.

## Task 96 decisions and verification

- The extractor uses `GEMINI_MODEL` and `LLM_CALL_PAUSE_SECONDS`, defaulting to the model and seven-second interval in `.env.example`. Pacing measures time between request starts per extractor instance. The SDK request uses a 30-second timeout and one SDK attempt so the extractor controls pacing and retries.
- The extractor makes at most three attempts for selected transient HTTP and transport errors. It combines exponential backoff with the provider's `Retry-After` header, and defers rather than sleeping when the provider requires a wait longer than 60 seconds. Invalid, incomplete, or blocked responses fail without repeating the request. Output validation uses `TaskExtractionResult`.
- The complete permanent regression suite passed **225 tests**, including all 22 new Gemini extractor cases and all six MySQL integration tests. The suite ran in CMD in the existing `.venv`. `pip check` passed, and Alembic confirmed `b8f63a2d901e` with no schema drift.
- Task 96 uses an injected generation callable and adds no live client construction or CLI and Outlook wiring. All Gemini requests in verification stayed in a local mock transport. Live model compatibility and accuracy remain pending synthetic verification.

## Task 97 decisions and verification

- `GeminiExtractor.extract(case_id)` accepts only a fixture ID. The gate resolves the ID under `data/synthetic_emails/`, verifies the approved SHA-256 digest, and passes the verified JSON text with the trusted extraction instructions. Caller-supplied prompts and Outlook objects are rejected before the transport is called.
- The digest covers the UTF-8 email context after normalizing file line endings to LF so the same approval works on Windows checkouts. Each extraction rereads and checks the fixture. Retries use the same verified text already in memory.
- The approval list started empty. Add an ID and digest only after the user approves the fixture's exact effective email context. Tests register fictional fixtures temporarily and verify that unapproved, tampered, missing, or invalid input cannot reach the transport.
- The complete permanent suite passed **244 tests**, including 19 new gate cases and all six MySQL integration tests. Verification used CMD and the existing `.venv`. Windows denied access to pytest's sandboxed scratch directory, so the passing run used an isolated temp directory with the required execution approval.
- All Gemini tests used mocks. Live verification still needs an approved synthetic fixture and a live transport wired through the gate.

## Task 98 decisions and verification

- Enable INFO for `app.gemini_extractor` to collect JSON events. The run ID correlates individual request attempts with the final extraction outcome. Only approved synthetic case IDs appear in outcome records. The logs omit email context, model output, and raw provider errors.
- A response's input, cached input, candidate, thought, tool input, and total counts are logged before output validation. Missing counts are represented as `null`. HTTP and transport failures have separate attempt events without fabricated usage.
- Synthetic runs use application logs because the existing database processing log requires a mailbox email row. Retention and routing follow the caller's Python logging configuration.
- **248 tests passed**, including four new logging cases and all six MySQL integration tests. The complete suite ran in CMD with the existing `.venv` and an approved temporary directory. Gemini verification used mocks, `pip check` passed, and Alembic found no schema drift.

## Task 99 verification and limitations

- Six new cases cover HTML and quoted context, local date anchoring, multiple typed tasks, uncertain ownership, empty task lists, separation of email text from system instructions, and invalid responses that must fail without retry.
- **254 tests passed**, including all six MySQL integration tests. The full suite ran in CMD with the existing `.venv` and an approved temporary directory.
- The tests exercise the real SDK through an in-memory HTTP mock. Expected replies are scripted, so these tests verify the application contract. Model accuracy remains pending live synthetic evaluation.

## Task 100 live verification

- On December 11, 2026, `gemini-3.5-flash-lite` accepted the approved synthetic fixture and returned exactly two schema-valid tasks on the first attempt. Alex was assigned the test summary, due December 14, 2026. Lee was assigned the synthetic screenshots, due December 15, 2026. Both had normal priority. The cancelled print request was excluded.
- Gemini reported **1,343 input tokens**, **256 candidate output tokens**, and **1,599 total tokens**. Separate cached, thought, and tool-input counts were absent.
- **255 permanent tests passed**, including all six MySQL integration tests and the new approved-fixture gate test. The regression suite used mocked provider calls. The live result verifies one approved fixture, with broader accuracy measurement pending the labelled dataset and evaluation.

## Task 101 dataset and verification

- `data/synthetic_emails/labelled_v1.json` contains 50 fictional emails with stable IDs and coverage tags. Each case separates the model input in `email_context` from the reference result in `expected`, which follows `TaskExtractionResult`.
- The corpus has 12 no-task, 33 single-task, and five multi-task cases, for 44 expected tasks. It covers quoted and superseded requests, cancellations, explicit and relative deadlines across timezones, ambiguous ownership, priorities, and prompt injection. All mailbox addresses use `example.invalid`.
- Expected labels were authored for evaluation. Equivalent task wording and evidence excerpts can differ from the reference. The corpus stays outside the live Gemini allowlist, and evaluation must send only approved email context when live transport is used.
- **307 permanent tests passed**, including 52 new checks covering the corpus, schema, source evidence, timezones, and safety gate. Verification used CMD and the existing `.venv` with mocked provider calls.

## Task 102 evaluator

- Run `.venv\Scripts\python.exe -B -m app.extraction_evaluation predictions.json` from the repository root. The input is a JSON object keyed by case ID, with a `TaskExtractionResult` as each value. The default reference is the version 1 corpus. The command writes a JSON report to standard output and uses no provider calls.
- Task detection uses maximum one-to-one matching on normalized task titles or action quotes. The report includes micro precision, recall, and F1, plus owner, due date, priority, and review-flag accuracy on matched tasks. It also reports exact outcomes, empty-case accuracy, and per-case misses, extras, and field differences.
- A missing prediction is tracked separately from an explicit empty task list. Missing tasks count against recall. Undefined metrics use `null`. Matching can recognize a reworded title when its action quote matches, but meaning alone is beyond the lexical matcher. Review unmatched cases for equivalent wording during evaluation.
- **316 permanent tests passed**, including nine new evaluator tests. The suite ran in CMD with the existing `.venv` and mocked provider calls. Task 102 verification used scripted predictions.

## Task 103 initial accuracy baseline

- On December 11, 2026, `gemini-3.5-flash-lite` returned 50 schema-valid results. Each request used the exact context in the approved review bundle with SHA-256 `2aaec4d907880ca04449de3e5319290e013203a313068d277391d97b08122eb4`. Reference labels stayed local. Seven HTTP 503 responses were retried successfully, for 57 request attempts and 50 completed cases.
- The evaluator matched 42 tasks, with two false positives and two false negatives. Precision, recall, and F1 were each **95.45%**. **39/50 cases (78%)** matched exactly, including **12/12** no-task cases.
- On the 42 matched tasks, owner and due date each scored **39/42**, priority **42/42**, and review flag **37/42**. The owner differences were name versus email address. Date errors came from a missing timezone, a midnight boundary, and an undated quote. Review flag misses included ambiguous ownership, unresolved dates, and a pending conditional action.
- Manual review found that “Proceed with staging review” and the reference “Review the staging plan” describe the same action, though the lexical evaluator counted a miss and an extra. In the revised export case, Gemini returned the deadline change as the task rather than the underlying export. The published metrics retain the evaluator's original scoring.
- Gemini reported **65,693 input tokens**, **5,041 candidate output tokens**, and **70,734 total tokens** across the 50 successful responses. The seven HTTP failures supplied no token counts.
- Reproduce the scores with `.venv\Scripts\python.exe -B -m app.extraction_evaluation data/synthetic_emails/task103_predictions.json`. The saved predictions are synthetic. To recreate fixture text for a future authorised live run, serialize only each version 1 case's `email_context` as UTF-8 JSON with two-space indentation, unescaped Unicode, and a final LF, then let the gate verify its registered digest.
- **317 permanent tests passed**, including the new test that checks all 50 registered digests against the canonical email contexts.

## Task 104 baseline audit and tuning

The original Task 103 predictions, corpus, and evaluator were retained. The baseline's 11 imperfect cases break down as follows.

| Cases | Finding |
| --- | --- |
| `subject-only`, `direct-address`, `cc-not-owner` | The assignees matched in context. The model and reference used different representations of the same identity. |
| `renewed-quote` | The same staging review was described in different words, with a different valid action quote. The lexical matcher counted a miss and an extra. |
| `revised-date` | The model extracted a deadline change in place of the underlying export. |
| `missing-timezone`, `midnight-conversion`, `renewed-undated` | The model chose the wrong calendar day or inferred a deadline without an applicable date anchor. Two also missed a review flag. |
| `unknown-recipient`, `someone-please`, `conditional-followup` | The model missed review flags for unclear ownership or a pending condition. |

All 122 populated baseline evidence values were traceable to the email's subject or body, or to allowed sender and recipient metadata for ownership. The tested prompts specify when to return a name or address, how to recover the concrete action from a thread, how to anchor dates, and which uncertainties need review. Four approved fictional examples illustrate these rules. Python still validates the output schema. Automatic rewriting was deferred because finding the right person and date depends on the scope and chronology of the source wording.

The 14-case synthetic holdout was labelled before live measurements. It includes year and leap-day boundaries, undated and dated quotes, assignment ambiguity, priorities, conditions, and instruction-like email content. The original and tuned prompts are compared with the same `gemini-3.5-flash-lite` model, recipient context, response schema, and scoring rules.

### Live benchmark on December 11, 2026

| Original 50 cases | Precision | Recall | F1 | Exact cases | No-task cases | Valid output |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Task 103 baseline | 95.45% | 95.45% | 95.45% | 39/50 | 12/12 | 50/50 |
| First tuned prompt | 90.70% | 88.64% | 89.66% | 42/50 | 12/12 | 50/50 |
| Revised tuned prompt | 90.70% | 88.64% | 89.66% | 42/50 | 12/12 | 50/50 |
| Compact tuned prompt | 88.10% | 84.09% | 86.05% | 42/50 | 12/12 | 49/50 |

| Holdout 14 cases | Precision | Recall | F1 | Exact cases | No-task cases | Valid output |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline prompt | 84.62% | 91.67% | 88.00% | 6/14 | 2/3 | 14/14 |
| First tuned prompt | 83.33% | 83.33% | 83.33% | 11/14 | 3/3 | 14/14 |
| Revised tuned prompt | 83.33% | 83.33% | 83.33% | 9/14 | 3/3 | 14/14 |
| Compact tuned prompt | 83.33% | 83.33% | 83.33% | 11/14 | 3/3 | 14/14 |

- For matched tasks in the original corpus, owner, deadline, priority, and review accuracy changed from **39/42, 39/42, 42/42, 37/42** to **38/39, 37/39, 39/39, 37/39** in the first tuned run. On the holdout those fields changed from **10/11, 7/11, 11/11, 8/11** to **10/10, 9/10, 10/10, 9/10**. These use the evaluator's matched-task denominator.
- Keep the Task 103 prompt as the default. The first tuned prompt is the candidate for Task 105 because it improved holdout exact accuracy, preserved schema validity and priority accuracy, and kept recall higher than the compact prompt on the original corpus. All tuned variants had lower strict task F1. The first variant also missed a genuine sender commitment, continued confusing a deadline change with the underlying action, and misdated an undated quote. Its other strict misses included equivalent wording, and two action quotes changed source capitalization. The compact variant produced one invalid result. The original evaluator and labels remain intact.
- On the original corpus, the baseline reported **65,693 input + 5,041 output = 70,734 tokens**. The first tuned prompt reported **93,343 input + 4,526 output = 97,869 tokens** and took **447.41 seconds** of active batch time. Task 103 did not record elapsed time. On the holdout the baseline used **19,720 tokens in 153.80 seconds** and the first tuned prompt used **27,523 tokens in 120.34 seconds**. The timing difference reflects retry counts as well as response time. All Task 104 trials together reported **419,751 tokens**, with **247 attempts**, **206 responses**, and **1,798.14 seconds** of active batch time.
- `data/synthetic_emails/task104_benchmark.json` preserves the exact prompt texts, predictions, token counts, and timing for all seven measured runs. The separate holdout corpus contains the reference labels, which stayed local during inference. The live comparison used approved context digests and the same model settings throughout. A single run per prompt and a small holdout limit the generalization claim.

## Task 105 architecture pilot

- The system prompt is 959 characters, down from 4,758. The API still receives the existing structured response schema. Gemini identifies actions and supplies source evidence. A local validator checks grounding, uses explicit owner metadata, and resolves simple relative dates only when it can identify the source and a reliable date anchor. It preserves model review flags and keeps unfamiliar or inconsistent cases available for review. HTML cleaning now marks crossed-out text when the source includes the markup.
- The model remained `gemini-3.5-flash-lite`, and the five approved outbound contexts and their gate digests stayed intact. The pilot made five requests with zero retries, reporting **1,918 input**, **508 output**, and **2,426 total tokens**. The run took **34.98 seconds** including pacing. Individual responses took **0.80–9.70 seconds**. Per-case baseline token and timing records are unavailable, so this is a measured pilot cost without a paired cost delta.
- Across the five cases, saved baseline, raw pilot, and locally validated results were **1/5**, **1/5**, and **3/5** exact respectively. Task precision rose from **60% to 75%**, recall held at **75%**, and F1 rose from **66.67% to 75%** on the unchanged evaluator. All five responses were schema-valid. The reference-only email was correctly excluded, the midnight date was corrected, and the missing-timezone date was cleared and flagged. The deadline update still appeared in place of the underlying export action. The dated quote had the correct date but retained an unnecessary model review flag.
- Replaying the implemented validator against saved Task 103 predictions raised exact cases from **39/50 to 42/50** and matched deadline accuracy from **39/42 to 42/42**. The original-prompt holdout replay rose from **6/14 to 8/14** exact with this narrower production logic. Task detection stayed unchanged across the saved runs. Review also increased for two unsupported evidence excerpts in the first tuned run, causing a net loss of one correct review flag for that run. The previous score files and evaluator were preserved.
- The permanent suite passed **345 tests**, including the saved pilot score check, and Alembic found no schema drift. Raw and validated synthetic predictions, measurements, and the three comparison reports are in `data/synthetic_emails/task105_architecture_pilot.json`. Five selected cases establish feasibility. They leave whole-corpus accuracy and provider-token savings against a matched baseline unverified.

## Task 105 offline evaluator follow-up

- The evaluator's `--compare` option reports original strict metrics alongside conservative action normalization and source-supported owner aliases. Grounded evidence distinguishes repeated actions, and unresolved wording and identity differences are flagged for manual assessment. The existing evaluator entry point still defaults to strict scoring.
- [The offline evaluation review](PHASE_2_EVALUATION_REVIEW.md) covers 24 saved runs or stages across 69 distinct cases, with per-category denominators and separate manual findings. All archived Task 104 and Task 105 pilot strict summaries reproduced. On Task 103, exact matches rose from **39/50 to 40/50** under the improved scorer. Manual assessment found **43/44** expected actions. No source case has enough metadata to confirm simple status, and Configuration C has only one potentially simple case.
- **358 permanent tests passed**, including 13 new evaluator regressions and all six MySQL integration tests. All reevaluation was offline. Original datasets, labels, predictions, and historical metrics were preserved.

## Local accuracy verification before the simple-email experiment

- The improved offline evaluator restores grounded evidence matching for supported task descriptions and reports complete action scope separately. The legacy strict and conservative scoring modes remain reproducible. The Task 103 automated task F1 is **95.45% strict**, **90.91% conservative**, and **95.45% improved** on the same saved results. Manual task F1 remains **97.73%**.
- Local validation now checks deadline evidence against the relevant message and timezone, handles supported relative and absolute dates and exclusive calendar cutoffs, and applies task-specific priority. The approved extraction rule gives High precedence over low-urgency wording when the deadline is within two local calendar days.
- **399 permanent tests passed**, including all six MySQL integration tests. The offline replay covered 13 saved runs or configurations across 69 distinct emails. On the five-email Configuration C replay, manual exact emails improved from **2/5 to 4/5**. The remaining output omitted preparation from the revised presentation task. The archived labels are preserved, with 18 conflicts against the current rules documented separately in the Downloads review.
- All ten prepared experiment digests matched the original review, and all ten reference outputs passed an unchanged local round trip. The experiment remains on hold pending explicit approval. No external AI requests or Git publication occurred.

## Ten-email simple-email experiment and model decision

- On December 12, 2026, Gemini 3.8 Flash returned usable structured outputs for all ten synthetic emails under Configuration C. It found all eight actionable tasks and correctly returned empty lists for both non-actionable emails. Manual exact-email accuracy was **9/10 before Python and 10/10 after Python**. Python changed the next-day task from Normal to High and supplied its deadline wording as priority evidence. These results apply to this ten-email dataset.
- Gemini 3.5 Flash-Lite finished two emails, both manually correct. Repeated HTTP 503 errors exhausted the retry policy on the third email. The remaining eight cases will stay unrun. Gemini 3.8 Flash is an evaluated alternative. Gemini 3.5 Flash-Lite remains the default. Configuration C stays frozen and automatic model fallback is deferred.
- The four evaluation cohorts comprise **79 distinct synthetic cases** across development iterations. There were 50 original cases, 14 holdout cases, five comparison cases, and ten simple cases. Their results remain separate by configuration, processing stage, and run.

## Task 106 verification, approved

Priority uses the reliable email-local receipt date. Previously a deadline from today through two days out raised priority to High and an overdue date did not. Now a reliably established overdue, same-day, or next-day date raises priority to High, even with explicit non-urgency. From two days out, Normal is the default. Explicit urgency remains High and explicit non-urgency remains Low when the deadline does not override it. Ambiguous dates, conflicting cues, historical anchors, timezones, and pending conditions keep their existing handling. Extraction uses no wall-clock priority adjustment. Revalidating the ten saved Gemini 3.8 Flash results locally reproduced **10/10 unchanged final outputs**, including the eight tasks and two empty lists.

| Boundary | Verified behavior |
| --- | --- |
| Outlook retrieval, sync, persistence and preprocessing | The entry point runs Outlook Inbox delta sync and then MySQL-backed preprocessing. A mocked Graph transport verified authenticated GET, continuation, the final delta link, and off-host rejection. MySQL tests exercised the sync checkpoint, raw storage, cleaned storage, classification flags, idempotence, invalidation, and failure recovery. |
| Persisted email to prepared context | The MySQL integration test builds context from a persisted and preprocessed email, verifies the clean body, classification and local timestamp, and confirms the synthetic gate rejects the resulting raw context before the Gemini transport is called. |
| Approved synthetic extraction | The synthetic fixture loader, request construction, structured JSON parse, Pydantic validation, and local deadline, priority and evidence validation are connected in the extractor. The mocked SDK tests exercise that route and distinguish a valid empty task list from schema or provider failure. |
| Evaluation | The offline evaluator reads saved results. Missing predictions remain missing. A failed result cannot earn credit for returning an explicit empty list. |

The Outlook entry point ends at preprocessing. Gemini extraction remains a separate synthetic-only workflow. The prepared Outlook context does not flow into Gemini, and extraction does not write application tasks to MySQL. Integration with task management, scheduling, dashboards and calendar operations remains Phase 3 work.

- **Security and privacy.** Confirmed the Gemini key is configured through the environment and the default model is Flash-Lite without displaying credential values. Windows DPAPI encrypted and decrypted a synthetic marker through the same persistence class configured for the Microsoft token cache. The actual cache was left untouched. The gate's tests verify registered SHA-256 digests, reject unapproved and changed contexts and reject raw email and label inputs before transport. Mocked wire assertions verify separate system and user content, the structured schema, disabled automatic function calling, and the absence of tools and reference answers. The pipeline exposes no mechanism that opens email links or executes email instructions. Mock tests verify these controls, with no live model adversarial trial in Task 106.
- **Logging and Git protection.** Gemini logs use case and run IDs, outcomes, status codes, retry information and token counts. Tests verified that raw email and provider details stay out of logs and surfaced Gemini errors. Git ignore rules cover local environment files and Microsoft token caches. The tracked-path and credential-signature checks found no environment secrets, tracked token caches or matches for the checked key signatures.
- **Reliability.** Mocked tests verified seven-second default pacing, 30-second request configuration, bounded transient retries, HTTP 429/503/504, transport timeout, Retry-After handling, permanent provider failures, incomplete or invalid output, schema evidence invariants and empty results. A new 504 test exercises recovery under the existing pacing policy.
- **Database.** The six MySQL integration tests passed. Alembic database revision and repository head both matched `b8f63a2d901e`. Alembic reported no new upgrade operations. Phase 1 sync and preprocessing storage remain compatible with the existing models.

### Verification commands and results

Run in Windows CMD with the existing Python 3.15.2 virtual environment.

```cmd
.venv\Scripts\python.exe -B -m pytest --collect-only -q -p no:cacheprovider
.venv\Scripts\python.exe -B -m pytest -q -rA -p no:cacheprovider --basetemp=C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task106-regression
.venv\Scripts\python.exe -B -m alembic current
.venv\Scripts\python.exe -B -m alembic heads
.venv\Scripts\python.exe -B -m alembic check
.venv\Scripts\python.exe -B -m pip check
.venv\Scripts\python.exe -B C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task106-local-security.py
git diff --check
```

Collection found **408 tests**. All **408 passed**, including all six MySQL tests. There were **zero failures, skips, or deselections**, and pytest emitted no warnings. Alembic current and heads agreed, the drift check passed, pip reported no broken requirements, the synthetic encryption and Graph probes passed, and the diff check passed. Git reported its Windows line-ending conversion notices.

Task 106 is complete and approved, including the priority refinement and the integration, security, and regression verification. Its changes are part of the consolidated Task 108 checkpoint.

## Task 107 documentation, approved

- Added the [repository README](../README.md) as the implementation reference for the integrated Outlook preprocessing workflow, the separate synthetic extraction workflow, and offline evaluation. It records the tested Configuration C and the repository extractor's actual default prompt separately.
- Documented the approved priority policy, preserved the Task 106 verification record, and summarized the historical and latest evaluation results without combining their metrics. The 100% figure applies to ten simple synthetic emails processed by Gemini 3.8 Flash and then locally validated.
- Cross-checked configuration names, entry points, and test and migration commands against source. This documentation task used local checks only and did not run the historical evaluation or make provider calls.
- Task 107 is complete and approved. The README and progress updates are part of the consolidated Task 108 checkpoint.

## Task 108 final Git checkpoint

The consolidated checkpoint includes the approved Task 106 priority and regression changes, the approved Task 107 documentation, and the deferred cleanup decision below. The README distinguishes Configuration C from the repository extractor's default prompt. Flash-Lite remains the default, Gemini 3.8 Flash remains an evaluated alternative, and the published documentation keeps the latest ten-email results separate from the historical cohorts.

- **Regression verification.** Windows CMD and the existing `.venv` collected and passed **408 tests**, including all six MySQL integration tests. There were zero failures, skips, deselections, or pytest warnings. Dependency validation passed.
- **Database verification.** The current MySQL revision and the Alembic head both matched `b8f63a2d901e` with no schema drift. Read-only row counts and content checksums for all five application tables matched before and after testing. The MySQL tests used rollback-isolated synthetic records.
- **Repository verification.** Reviewed the six approved files, checked documentation links and anchors, and verified the Task 106 source and tests and `AGENTS.md` against their prior working copies. Git ignore rules still cover local environment secrets and authentication caches. The tracked-path and credential-signature checks found no matches. All provider checks used mocks. No additional live Gemini or Outlook calls or benchmark runs were performed.

### Task 108 verification commands

```cmd
.venv\Scripts\python.exe -B -m pytest --collect-only -q -p no:cacheprovider > %TEMP%\emailops-task108-collection.log
.venv\Scripts\python.exe -B C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task108-db-snapshot.py before
.venv\Scripts\python.exe -B -m pytest -q -rA -p no:cacheprovider --basetemp=C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task108-regression > C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task108-regression.log
.venv\Scripts\python.exe -B C:\Users\VARUN~1.MEH\AppData\Local\Temp\emailops-task108-db-snapshot.py after
.venv\Scripts\python.exe -B -m alembic current
.venv\Scripts\python.exe -B -m alembic heads
.venv\Scripts\python.exe -B -m alembic check
.venv\Scripts\python.exe -B -m pip check
git diff --check
git diff --cached --check
git ls-remote --exit-code origin refs/heads/main
```

## Task 109 closure

- Task 108 was approved at implementation checkpoint `a3288fec8f63204510d9510b45f644631ceda552`. Task 109 consolidated the architecture, model and prompt decisions, evaluation and verification results, deferred work, and resume instructions in the [final handover](PHASE_2_HANDOVER.md). The closure commit contains documentation only.
- The last approved verification remains **408 passing permanent tests**, including all six MySQL tests. Database revision and migration head both match `b8f63a2d901e` with no schema drift. No regression, benchmark, live Gemini or live Outlook run was repeated for the handover.
- Keep the historical offline review on hold, including the 18 recorded reference-label conflicts, remaining complex-email deadline regressions, and other unresolved local accuracy findings. Preserve historical labels and scores. No additional live testing or benchmark reruns are planned.

## Mandatory approval before Phase 3

Task 110 is complete and Phase 2 is approved and locked. Wait for the user's explicit instructions before any further EmailOps development. Keep `AGENTS.md` and other legitimate development instructions during the remaining phases.

## Mandatory final-project reminders

Carry both requirements into every subsequent phase handover, including when resuming in a new conversation. Before declaring the entire project complete, explicitly remind the user about both reviews. Neither review is authorized by closing Phase 2.

### Mandatory final-project cleanup and verification

Defer full repository and local project folder cleanup until the entire EmailOps project is otherwise complete. Carry this requirement into every subsequent phase handover and revisit it before declaring the project complete. Keep existing legitimate files, folders, instructions, documentation, synthetic datasets, evaluation records, and permanent tests in place until that review.

1. Inventory all local project files and folders, including scripts, logs, caches and generated artifacts. Inventory Git-tracked files and current GitHub repository contents, and review previously committed or deleted files and Git history.
2. Classify files needed for execution, testing, documentation, and development. Identify unnecessary, redundant, and temporary files. Review `AGENTS.md` and other AI-specific development instructions, and identify documentation that can be consolidated.
3. Decide which files belong locally, on GitHub, in both places, or in neither. Obtain explicit user approval before archiving, removing or untracking files or rewriting history. Review whether history cleanup is necessary.
4. Verify that credentials, authentication tokens, real email content, and other sensitive data are absent from material exposed through Git or GitHub. Existing secret protections continue to apply when retaining local files.
5. After any approved cleanup, run the complete regression suite, verify the final local and GitHub repositories are synchronized, and review the project structure for clarity and completeness.

### Mandatory final-project extensive offline accuracy review

- Revisit the offline review at full project completion, or earlier only if the user explicitly requests it. Review complex, long and threaded emails, multiple recipients and CC, multiple actions, complete deliverable scope, ownership and recipient mapping, updated and ambiguous dates, quoted or forwarded deadline anchors, conditional work, cancellations, completion and uncertainty. Include known deadline regressions, historical reference-label conflicts, and evaluation matching discrepancies.
- Start from a verified baseline and Git checkpoint. Preserve the existing system, configuration, security boundaries, historical evaluation results and original labels. Use saved predictions and synthetic data where possible and separate model errors from validation, evaluator and label limitations.
- Implement improvements only if needed and approved. Prefer narrowly supported prompt, Python validation, preprocessing or evaluation changes. Avoid brittle rules and unnecessary complexity. Protect simple-email performance and compare against the baseline with the full permanent regression suite. Additional synthetic cases or stronger models are options when justified by offline evidence.
- Obtain explicit approval before live API experiments, paid services or billing changes, major architecture changes, model replacement, security-boundary changes, or broad production extraction changes. If the existing system is sufficient, document that conclusion and preserve it.

Complete the development phases first. Then revisit offline accuracy, implement necessary approved improvements and verify existing behavior. Perform the approved local and GitHub cleanup, including the review of `AGENTS.md` and unnecessary development files. Finish security, database and regression checks, synchronize local and GitHub repositories, finalize the academic documentation and demonstration, and only then declare the whole project complete. [Full completion sequence](PHASE_2_HANDOVER.md#future-full-project-completion-sequence)
