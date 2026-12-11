# EmailOps Phase 2 progress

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
- Task 103 establishes the initial live baseline on all 50 approved synthetic emails.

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

## Pending work

- Task 104 is prompt tuning. Tasks 105–109 remain pending, including model comparison, final integration checks, documentation, publication, and the Phase 2 handover.

## Mandatory approval before Phase 3

After Task 109, stop before starting Phase 3 and obtain the user's explicit approval to remove `AGENTS.md` locally and from GitHub, including from Git history. Obtain that approval before deleting the file or rewriting history.
