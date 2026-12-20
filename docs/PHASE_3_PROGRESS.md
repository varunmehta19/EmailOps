# Phase 3 implementation progress

## Formal closure checkpoint

On 20 December 2026 the user confirmed manual acceptance and explicitly approved formal closure and synchronization to GitHub `main`. Tasks 111–135, corrective review, recovery R1–R5, dashboard and authentication checkpoints P0–P4, and the accepted follow-ups through C12 are complete. This entry supersedes the older pending-approval and live-review notes below.

The closure run passed 662 tests in 43.97 seconds with no failures, skips or pytest warnings. Both Edge workflows passed with synthetic providers, including dashboard interaction and Microsoft session restart and logout behavior. Compilation and source checks, dependency checks, isolated migration rehearsal and no-drift checks, and the repository security checks passed. Read-only checks confirmed that the actual database remains at `e9d1b67a20c4` with matching counts and row fingerprints and zero orphaned records. No real provider was contacted in closure verification.

Phase 3 closes from baseline `ba91d50e86aa47ab9ebf8858386c206d835e881c` with the commit subject `Add authenticated task dashboard and resilient Outlook processing`. See the [handover](PHASE_3_HANDOVER.md#formal-closure) and [closure verification](PHASE_3_VERIFICATION.md#formal-closure-verification) for details. Phase 4 awaits separate instructions.

Carry forward the extensive offline extraction accuracy review and separately approved local and GitHub cleanup at full-project completion.

The verified master prompt is at the repository root and is mirrored verbatim in [the implementation plan](PHASE_3_IMPLEMENTATION_PLAN.md). Both copies passed `fc /b` against the supplied file in Windows CMD.

## Starting checkpoint

- Local `main`, HEAD and the local tracking ref for `origin/main` matched `ba91d50e86aa47ab9ebf8858386c206d835e881c`. The working tree was clean before Phase 3 files were added.
- The existing virtual environment runs Python 3.15.2. Task 110 records 482 passing tests and database revision `b8f63a2d901e`. Phase 3 baseline verification is pending.
- Task 110 gates real extraction with `ENABLE_REAL_EMAIL_EXTRACTION` and applies account and message checks around outbound attempts. Phase 3 tests use synthetic data, fake providers and an explicit disabled real extraction setting at the process boundary.
- The user's current instructions supersede the Phase 2 approval, commit and push workflow in AGENTS.md. Continue after verified gates and keep all changes local until separately approved.

## Disposable verification on resume

From Windows CMD, run `.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py -m alembic current` before any test or disposable migration. The ignored helper verifies database name, loopback port 43327 and the isolated server data directory. It disables real extraction in the launched process and does not modify `.env`. The local MySQL data directory is `%TEMP%\emailops-phase3-mysql-6ea4b58\data`. If the server is gone and the data directory is intact, check that the dedicated port is unused before restarting the same instance with the command below. Inspect its actual migration state before resuming an interrupted migration.

```cmd
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe" --no-defaults --basedir="C:\Program Files\MySQL\MySQL Server 8.0" --datadir="%TEMP%\emailops-phase3-mysql-6ea4b58\data" --init-file="%TEMP%\emailops-phase3-mysql-6ea4b58\boot.sql" --bind-address=127.0.0.1 --port=43327 --mysqlx=OFF --console
```

Use a fresh `--phase3-temp` value for each full regression run. The Windows sandbox denies some temporary-directory operations used by pytest and Streamlit, so run those gates in the approved execution context with the isolated helper. Browser verification uses `.venv\emailops_phase3_browser_probe.py`, installed Edge, a synthetic loopback API, and blocked remote browser requests.

## Task 111 baseline and migration verification

Task 111, pre-task baseline. Read-only Alembic checks confirmed current and head at `b8f63a2d901e` with no drift. `pip check` passed. The configured MySQL account denied creation of `emailops_phase3_test_6ea4b58` with error 1044. Next, initialize a separate temporary MySQL data directory with the existing MySQL 8.0 binary, use a uniquely generated test credential and a dedicated loopback port, and verify the instance identity before running Alembic. If initialization is interrupted, inspect its data directory and server state before retrying. Keep the existing MySQL service, its data directory and the project's environment file untouched. Run the complete baseline suite before changing models or migrations.

| Task | Status |
| --- | --- |
| 111 | VERIFIED |
| 112 | VERIFIED |
| 113 | VERIFIED |
| 114 | VERIFIED |
| 115 | VERIFIED |
| 116 | VERIFIED |
| 117 | VERIFIED |
| 118 | VERIFIED |
| 119 | VERIFIED |
| 120 | VERIFIED |
| 121 | VERIFIED |
| 122 | VERIFIED |
| 123 | VERIFIED |
| 124 | VERIFIED |
| 125 | VERIFIED |
| 126 | VERIFIED |
| 127 | VERIFIED |
| 128 | VERIFIED |
| 129 | VERIFIED |
| 130 | VERIFIED |
| 131 | VERIFIED |
| 132 | VERIFIED |
| 133 | VERIFIED |
| 134 | VERIFIED |
| 135 | VERIFIED |

The disposable MySQL 8.0.28 server is running on loopback port 43327 with its own temporary data directory under `%TEMP%\emailops-phase3-mysql-6ea4b58\data`. The harness verified `DATABASE()` and `@@datadir` before applying migrations. The disposable database upgraded to `b8f63a2d901e`; current and drift checks passed. The first baseline pytest attempt hit Windows sandbox error 5 during pytest temporary-directory access, including session teardown. Retry against the same verified disposable server with an approved execution context and a fresh pytest temporary directory. Source and migrations remain at the baseline.

The retry passed all **482 tests** in 11.98 seconds with zero failures, skips, deselections or pytest warnings. Command from CMD: `.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-baseline-approval`. The local helper is ignored by Git and checks the disposable database name and data directory before launching each command.

Next, extend the Task, User and Reminder models and add one revision after `b8f63a2d901e`. Preserve existing composite mailbox and source FKs, lifecycle enums, dedupe uniqueness and legacy notification rows. Store optional deadline alternatives and review reasons, effective date in the existing due-date column, original extraction in the existing payload, and independent review, editing and urgency signals. Store account settings and current batch date on users. A nullable reminder batch and a task/batch unique key distinguish legacy rows and enforce current-batch idempotence. The migration uses only additive columns and constraints. Rehearse upgrade, downgrade and re-upgrade with synthetic pre-migration rows only on the verified disposable instance. If DDL stops midway, inspect revision and columns before any retry.

Implemented in `app/models/{task,user,reminder}.py`, migration `d7283e9b1a64` and `tests/test_personal_task_schema.py`. The disposable legacy-row probe passed upgrade, downgrade and re-upgrade, comparing every preexisting column across all five tables and checking new defaults. The original configured database remains at the Phase 2 revision. The downgrade rehearsal preserves legacy data and drops the new columns by design, so it would discard any Phase 3 metadata if applied to a populated schema. Next, run the focused and complete post-task suites, verify the Alembic head/current and drift, check dependencies, and inspect the diff.

Post-task focused run passed five tests in 1.99 seconds. The first focused run had two incorrect test expectations about PyMySQL's exception mapping. The updated tests verify MySQL error 3819 and the individual constraint name. Disposable Alembic current and head are `d7283e9b1a64`, the drift check and dependency check passed, and `git diff --check` passed. The complete post-task suite is next, using a fresh temporary directory.

Task 111 passed the complete suite with **487 passing tests** in 11.20 seconds, zero failures, skips, deselections or pytest warnings. It used the same isolated harness and options as the baseline with `--phase3-temp=pytest-task111-full`. No live provider requests were made and no migration was applied to the configured project database.

## Task 112 current substep

Run the full pre-task suite and focused extraction contract, validation, ownership and workflow tests before changes. Then extend the backward-compatible locally validated result. Preserve historical extraction and evaluation behavior, derive date alternatives only from grounded scope, and track actionable-ownership review separately from deadline and priority uncertainty. No production database migration, historical replay or external requests are needed for this task.

Task 112 pre-task gates passed: **487 tests** in 10.99 seconds and **121 focused tests** in 1.75 seconds, with zero failures, skips, deselections or pytest warnings. Implement local assessment metadata alongside the existing provider payload and adjust the prompt only to retain complete alternative-date wording. The original structured JSON and historical evaluator fields remain compatible.

Implemented local assessment in `app/extraction_schemas.py`, task-scoped deadline and urgency checks in `app/extraction_deadlines.py` and `app/extraction_validation.py`, and the minimal prompt change in `app/extraction_prompt.py`. `tests/test_extraction_validation.py` adds options, extraction-time priority, multi-action isolation and separate ownership-review coverage. Focused schema and validation checks passed **95 tests** in 0.57 seconds. Next, run full post-task verification with a fresh temporary path and inspect the diff.

The first full post-task run found a prompt contract regression in the wording of the deadline instruction (495 passed, one failed). Kept the tested wording and appended the alternative-date instruction. Also protected established date alternatives from the owner ambiguity check's interpretation of “either.” The corrected focused suite passed **142 tests** in 0.82 seconds. Git reported only Windows line-ending notices. Next, rerun the full post-task suite.

Task 112 passed the full retry, **497 tests** in 10.89 seconds with zero failures, skips, deselections or pytest warnings. The isolated harness used `--phase3-temp=pytest-task112-post-retry`. The provider response schema and historic JSON serialization are unchanged. The resolver accepts complete, grounded date options for the same task and conservatively leaves an incomplete set unresolved. There was no migration, benchmark replay or live provider request.

## Task 113 current substep

Run the full pre-task suite and focused extraction-transaction and ownership tests. The key existing call path is `RealEmailExtractionService._process_locked`, which holds a scoped mailbox row and commits processing status and logs together. Extend that transaction with eligible personal task persistence while preserving the existing gate, attempt checks, source identity and deletion behavior. Keep completed email rows out of processing. Verify atomic rollback with forced failure and use only synthetic data and mocked providers.

Task 113 pre-task verification passed **497 tests** in 11.67 seconds and **54 focused tests** in 8.34 seconds, with zero failures, skips, deselections or pytest warnings. Next, make the persistence service and transaction changes together. The only development data writes will be rollback-isolated synthetic records. If a task write fails, the existing transaction must leave no tasks, status change or outcome log for that attempt.

Added `app/task_persistence.py` to the existing locked extraction transaction and added grounded ownership context in the extraction modules. The service stores only eligible actions, preserves original validated fields, and writes source, review metadata and dates together with extraction status and log. It supports direct and named joint assignments and conservative shared addressee continuation. An unresolved action assigned to a directly addressed group can enter review. A known other person's task or an ungrounded action does not. A focused run passed **109 tests** in 2.56 seconds before adding two separate empty and invalid response tests. Next run focused and full post-task verification, dependencies, and the diff check.

Task 113 passed **504 tests** in 11.52 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task113-post` with the isolated harness. Dependency validation, disposable Alembic drift check and `git diff --check` passed. Seven permanent persistence tests cover self and shared tasks, exclusion of others' work, review and deadline separation, valid empty versus invalid output, and transaction rollback. No live requests or migrations occurred.

## Task 114 current substep

Run the complete pre-task suite and focused persistence/schema checks. Then replace the temporary request-order dedupe key with a stable, account-scoped key based on grounded source evidence. Preserve edits and lifecycle on replay and use the existing unique constraint as the concurrent-write backstop. Reuse a cross-email identity only with an exact message identity and matching source context. Uncertain thread matches stay independent. Verify source replay, exact copies, ambiguous threads, collision handling and account isolation.

Task 114 pre-task gates passed **504 tests** in 11.71 seconds and **12 focused tests** in 2.38 seconds. Next update the persistence identity and exercise rollback and concurrency only on the disposable database. Existing task rows keep their original source and field values on dedupe hits.

Implemented stable source-action identities in `app/task_persistence.py`. Exact mailbox-scoped message copies use the same unique key. The savepoint handles only that duplicate-key failure and allows other integrity errors to roll back the outer transaction. Added permanent replay, same-title distinct action, and exact-copy versus related-message tests. Focused verification passed **90 tests** in 2.92 seconds. Next run a two-connection collision probe with dedicated committed synthetic fixtures on the verified disposable schema. Guard the target by name, port and data directory. If interrupted, identify synthetic fixtures by their generated mailbox ID and leave the configured project database untouched. Run full regression after the probe.

The guarded two-connection probe passed. Two independently locked copies submitted concurrently produced one insert in the first account and the same copy produced its own task in the separate account. The probe cleaned up only its synthetic rows. Command: `.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py .venv\emailops_phase3_dedupe_probe.py`. The complete post-task suite is next.

Task 114 passed **507 permanent tests** in 11.84 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task114-post`. Dependency and diff checks passed. Source-action identity is intentionally conservative when regenerated evidence changes wording or its location cannot be disambiguated. Such cases may remain separate rather than silently merging independent work.

## Task 115 current substep

Run the pre-task full suite and focused model and persistence tests. Add account-scoped lifecycle actions and typed edits on locked task rows. Keep confirmation separate from editing, preserve original fields and review state through discard and restore, and reject invalid transitions and ownership/source edits. No database migration is required. Verify synthetic rollback, action repetition, and cross-account requests in the disposable MySQL environment.

Task 115 pre-task gates passed **507 tests** in 11.82 seconds and **15 focused tests** in 2.65 seconds. Next implement locked lifecycle and edit operations plus their tests. No real account, service request, or migration is needed.

`app/task_lifecycle.py` now applies typed edits and lifecycle actions under the account-scoped task lock. Tests cover UTC completion time, idempotent transitions, review preservation and explicit confirmation, manual deadline and priority locks, and invalid or wrong-account changes. Focused verification passed **29 tests** in 2.79 seconds. Dependency and diff checks passed. Next run the complete post-task gate.

Task 115 passed **521 permanent tests** in 11.89 seconds, with zero failures, skips, deselections or pytest warnings, using `--phase3-temp=pytest-task115-post`. No migration or live request was made.

## Task 116 current substep

Run the complete pre-task suite and focused lifecycle, persistence and confirmed-deletion checks. Implement same-sender, same-thread reconciliation for an explicit revision or cancellation that identifies a unique original action. Keep the existing source link, manual locks, review state and closed lifecycle intact. Ignore ambiguous matches or contradictory revisions and leave independent work eligible for persistence. Use the existing locked extraction transaction and verify rollback and source purge on the disposable database.

Task 116 pre-task gates passed **521 permanent tests** in 12.41 seconds and **46 focused tests** in 3.68 seconds. Next add reconciliation to the locked extraction transaction. Store only internal metadata about the latest applied update, including the local email ID and receipt time, separately from the original validated fields. No migration or real data changes are needed.

Implemented `app/task_reconciliation.py`, integrated its outcome in the locked extraction transaction, and added MySQL regression coverage. The matching rule requires an explicit directive, unique original title, same sender, same thread and an older source. Conflicting directives, conditional cancellations and unmatched wording leave existing tasks alone. The initial focused run passed **44 tests** in 3.92 seconds before adding a positive urgency-revision regression. Next run the complete post-task suite and diff/dependency checks.

Task 116 passed **530 permanent tests** in 12.81 seconds with zero failures, skips, deselections or pytest warnings. Dependency and diff checks passed. Synthetic tests verified locked edits, closed tasks, unchanged source links, exclusion of uncertain updates, atomic rollback and the existing confirmed deletion's child purge. There were no schema changes or live requests.

## Task 117 current substep

Run the complete pre-task suite and the focused lifecycle/date/reconciliation checks. Implement injected IST date and current priority/deadline classification with separate effective and alternative dates. Preserve extraction-time priority and closed history. Use the classification in editable lifecycle operations, with shared functions prepared for processing, listing and reminder services. No migration or live runtime is needed.

Task 117 pre-task verification passed **530 tests** in 12.19 seconds and **98 focused tests** in 3.12 seconds. Next add deterministic calendar classification and cover IST midnight, alternative dates, explicit urgency, manual locks, edits and reopening in permanent tests.

Implemented `app/task_timing.py` and connected it to task editing and lifecycle actions. Tests cover every date category, IST midnight, deadline alternatives, unclear dates, explicit cues, locks and closed history. **34 focused tests** passed in 2.92 seconds. Dependency and diff checks passed. Next run the complete post-task suite.

Task 117 passed **541 permanent tests** in 12.28 seconds with zero failures, skips, deselections or pytest warnings. It used `--phase3-temp=pytest-task117-post`. IST timing is now available as a shared pure classification service. Historical extraction priority is preserved and the Task 118 integration will apply it to newly created or reconciled active tasks without backfilling.

## Task 118 current substep

Run the full pre-task suite and relevant existing CLI and transaction tests. Connect the timing service to the same mailbox-scoped processing transaction and verify the existing `main.py` entry point with actual local persistence, injected fake Graph/Gemini, and a deterministic IST date. Verify processed rows stay unreprocessed, zero/invalid outputs remain distinct, and normal CLI flags and safety checks still apply.

Task 118 pre-task verification passed **541 permanent tests** in 12.23 seconds and **40 focused tests** in 8.29 seconds. The next changes connect shared timing and safe counts to the existing entry point and add a synthetic full-pipeline check. No live calls or real database writes are needed.

The locked processing transaction now uses one IST date for persistence and reconciliation. The CLI reports actual added and updated task counts. `tests/test_email_task_pipeline.py` uses the normal CLI, mock Graph and the real Gemini SDK with a local mock transport. It verifies task persistence, dynamic priority versus extracted priority, terminal invalid output, an explicit empty result, repeat sync and no backfill. **20 focused tests** passed in 3.73 seconds. Dependency and diff checks passed. Next run the full post-task suite.

Task 118 passed **542 permanent tests** in 12.41 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task118-post`. The normal CLI retained its existing options and provider gates. No live provider requests or real database changes were made.

## Task 119 current substep

Run full pre-task verification and focused CLI/auth boundary checks. Then verify availability of compatible FastAPI and Uvicorn releases for the existing Windows Python 3.15.2 environment. Before installing, inspect the package resolution and document the exact versions and any changes to existing packages. Keep the existing environment and depend only on local loopback access for the API. Use fake account/provider dependencies for tests.

Task 119 pre-task verification passed **542 permanent tests** in 12.54 seconds and **26 focused tests** in 3.43 seconds. PyPI resolution in the existing virtual environment found wheels for FastAPI 0.168.0 and Uvicorn 0.57.0 plus Starlette 1.10.0, annotated-doc 0.0.7, click 8.5.1 and opentelemetry-api 1.46.1, with no upgrades or removals. Next install those two pinned direct dependencies from PyPI using binary wheels. The target is the existing local `.venv`. If the install is interrupted, check installed versions and `pip check` before retrying the same pins. [FastAPI release](https://pypi.org/project/fastapi/0.168.0/) [Uvicorn release](https://pypi.org/project/uvicorn/0.57.0/)

The resolved wheels installed successfully without upgrades to existing packages. Added `app/api.py`, `app/api_server.py`, local account/sign-in and API credential modules, and API tests. The launcher binds IPv4 loopback and rejects untrusted peers, host headers and browser origins. A current-user DPAPI credential authorizes the server-side client. Account status reads the local encrypted MSAL cache without authenticating over the network. Only an explicit authenticated action starts device sign-in. **Five focused tests** passed in 2.64 seconds, including the disconnected, conflicting, account-scope, cache encryption and mocked sign-in checks. A real Uvicorn socket smoke test using a fake disconnected identity passed startup, authorized requests and shutdown. Dependency and diff checks passed. Next run the complete post-task suite.

Task 119 passed **547 permanent tests** in 14.20 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task119-post`. The locally cached account must match the previously synchronized mailbox address to read task data. Real authentication was not exercised during this task.

## Task 120 current substep

Run complete pre-task and focused API/task regression checks. Expose authenticated, account-scoped lists, search, filters, sorting, individual details and lifecycle/edit actions. Use the shared timing and transition services, validate Outlook source links and return only approved user-facing metadata. Verify cross-account responses, malformed input and all task states on disposable MySQL.

Task 120 pre-task gates passed **547 permanent tests** in 13.13 seconds and **30 focused tests** in 2.55 seconds. The task routes will share the existing account dependency and return validated Graph outlook message links. No provider requests, schema changes or dependency installations are needed. [Microsoft Graph message links](https://learn.microsoft.com/en-us/graph/api/message-get) [FastAPI query models](https://fastapi.tiangolo.com/tutorial/query-param-models/)

Added `app/task_api.py`, `app/task_queries.py` and the shared API dependencies. Views use one IST date and the same classification for filtering and sorting. Task data is scoped by the backend account, public create/delete operations are absent, edits and actions use the lifecycle service, and Outlook links must match supported message paths on approved hosts. **24 focused tests** passed in 2.81 seconds. Next run the full post-task suite with the same guards.

Task 120 passed **557 permanent tests** in 19.02 seconds with zero failures, skips, deselections or pytest warnings. The local API now provides selectors, task details and account-checked editing and state changes. No schema change or live call occurred.

## Task 121 current substep

Run the complete pre-task suite and focused task, CLI and schema coverage. Then add the dashboard summary, persisted account settings and nonblocking manual sync status APIs. The worker must use cached noninteractive authentication scoped to the selected account, share existing processing services and preserve the persisted successful Graph timestamp. Exercise the job and failure states using injected synthetic providers and disposable MySQL exclusively.

Task 121 pre-task gates passed **557 permanent tests** in 17.53 seconds and **16 focused tests** in 3.34 seconds. Next add the dashboard and settings routes and the managed worker. Changes in the configured database occur only through user-initiated app runtime. Automated verification will inject a fake worker and use rollback-isolated settings records.

Added `app/workspace_api.py` and `app/sync_jobs.py`, with the backend's explicit account binding in the shared Graph/sync services. Dashboard counts and attention rows use the same timing rules as task lists. Settings validate and persist for the connected account. The manual worker prefers cached noninteractive authentication, shares the existing pipeline, coalesces repeated submissions and reports the last stored successful Graph timestamp. **16 focused tests** passed in 3.54 seconds, using mock job providers and a disposable schema. Dependency and diff checks passed. Next run the complete post-task suite.

Task 121 passed **562 permanent tests** in 14.69 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task121-post`. Settings persistence and sync status were verified with synthetic accounts. No live sync or extraction was run.

## Task 122 current substep

Run the full pre-task regression and focused local API checks. Verify Streamlit and a local browser test capability on the existing Windows Python environment before adding any dependency. Build the API-driven shell and render the light, dark and system themes with mocked backend state. Keep automatic sync and live providers inactive in development testing.

Task 122 pre-task gates passed **562 permanent tests** in 19.79 seconds and **20 focused tests** in 3.33 seconds. Microsoft Edge is installed. A PyPI dry run found Windows/Python 3.15.2 wheels for Streamlit 1.68.0, Playwright 1.66.0 and all transitive packages, with no upgrades or removals. Next install those two pins in the existing `.venv`. Streamlit is a direct runtime dependency. Playwright is local verification tooling only and will use installed Edge in headless mode. If interrupted, inspect installed versions and rerun dependency checks before continuing. [Streamlit 1.68.0](https://pypi.org/project/streamlit/1.68.0/) [Streamlit popover behavior](https://docs.streamlit.io/develop/api-reference/layout/st.popover)

Streamlit and browser verification dependencies installed successfully. Added the API-driven Streamlit shell, theme CSS and navigation, global Outlook/sync header, same-page appearance control and disconnected/sign-in states. The frontend consumes only the loopback API. Focused AppTest verification passed **three tests** in 2.78 seconds after correcting test file resolution and running in the approved temporary-directory context. The real Edge browser probe rendered and verified System, Light and Dark themes and all sidebar destinations against a synthetic loopback backend. Remote browser requests were blocked during the probe. Next run the full post-task gate.

Task 122 passed **565 permanent tests** in 17.76 seconds with zero failures, skips, deselections or pytest warnings using `--phase3-temp=pytest-task122-post`. Dependency and diff checks passed.

## Task 123 current substep

Run the full pre-task suite and focused dashboard tests. Render six actual counts and the Requires attention subset. Metric navigation must select the matching task view and filters while clearing stale search or conflicting selections. Verify actual local browser interactions against synthetic API state and run the complete post-task suite.

Task 123 pre-task verification passed **565 permanent tests** in 17.81 seconds and **eight focused tests** in 5.14 seconds. Implement the navigation and attention actions against existing API routes. No dependency, database, or architecture change is needed.

The dashboard now renders six API-backed metric buttons and the actual Requires attention subset. Metric navigation resets conflicting state and requests the corresponding backend view and selectors. The attention Done action updates the task through the API and refreshes counts. Focused verification passed **nine tests** in 6.28 seconds. The real Edge probe verified themes, clicked Due Today and High Priority, checked their distinct request selectors, and completed an attention item against the synthetic backend. Next run full regression.

Task 123 passed **566 permanent tests** in 18.51 seconds with zero failures, skips, deselections or pytest warnings. Dependency and diff checks passed.

## Task 124 current substep

Run the full pre-task suite and focused dashboard/task API checks. Add shared task cards and functional controls for all four task states. Fetch details only on demand, use only the backend-validated Outlook links and render sender names, evidence and notes only as approved. Verify displayed date alternatives, edit locks, confirmation and details with synthetic browser interactions.

Task 124 pre-task verification passed **566 permanent tests** in 17.93 seconds and **28 focused tests** in 5.46 seconds. Implement the shared card renderer and dialogs, then verify the rendered interactions in Edge. No dependency or migration changes are needed.

Implemented the shared card renderer and real edit/discard dialogs in `app/dashboard_cards.py`. Existing task actions are reused from the local API. Cards display shared deadline dates, safe source links, owner and review information in details as appropriate, and receipt/completion dates. **14 focused tests** passed in 5.53 seconds. The first browser retries identified overly early assertions during Streamlit rerenders and an exact-text selector that included the mail icon; the corrected probe verified edit, details, discard, restore, completion and reopening. The expanded review-confirmation probe and full regression are next.

Task 124 passed **566 permanent tests** in 17.46 seconds with zero failures, skips, deselections or pytest warnings. The completed headless Edge probe also verified review evidence and ownership confirmation with a synthetic item. A synthetic screenshot was inspected for the task card layout. Dependency and diff checks passed.

## Task 125 current substep

Run the full pre-task suite and focused task/API/UI tests. Add the My Tasks search field, compact Deadline and Priority selections, Clear all, sort mode and informational result count. Preserve independent search and sort when clearing filters and preserve routine view state through rerenders. Verify distinct combinations and ordering in the browser with synthetic fixtures and use the existing MySQL-backed query tests as the service contract evidence.

Task 125 pre-task verification passed **566 permanent tests** in 16.92 seconds and **14 focused tests** in 5.35 seconds. Implement the controls with persistent Streamlit session state and pass the selections to the view API. No schema changes are needed.

Implemented `app/dashboard_filters.py` and connected it to metric navigation and My Tasks. **15 focused tests** passed in 5.78 seconds. The first Edge filter attempts reached sorting and multi-deadline selection but did not dismiss the open list before moving to the Priority control. The revised probe dismisses the focused dropdown with Escape. Follow with the complete regression gate.

Resume on 15 December 2026 IST verified the expected Git baseline and Phase 3 worktree, both locally saved plan copies match byte for byte, dependencies pass, and disposable MySQL remains at `d7283e9b1a64`. The original attachment was unavailable at its external path on resume. The repository copies had already been compared against it when saved. The last browser failure matched the Clear all control and two native multiselect buttons with the same accessible label. The dedicated Clear all control now has a stable key. The pending browser check and full post-task suite are next.

Task 125 passed the resumed Edge verification, covering search, OR/AND selection, distinct sort ordering and Clear all retaining search and sort. **567 permanent tests** passed in 21.11 seconds without failures, skips, deselections or pytest warnings.

## Task 126

Run full and focused pre-task tests, then implement native same-page settings and notifications panels. Verify saved preferences, same-trigger and outside dismissal, mutual exclusion, stable page position, and both themes against the synthetic browser backend. Notification presentation can use the interface for the upcoming notification service.

Task 126 pre-task gates passed 567 permanent tests in 20.79 seconds and 10 focused tests in 6.22 seconds. The next change replaces the header's disabled bell and appearance-only panel with the complete overlays. All verification will use mock providers.

Added `app/dashboard_panels.py` and integrated both native popovers into the global header. Settings use the persisted preferences API. The notification panel uses the forthcoming endpoint contract and reports unavailability until that backend is connected. Focused tests passed 10 in 5.93 seconds. Run the rendered check for both panels and the full regression suite before marking verified.

Task 126 passed **567 permanent tests** in 41.88 seconds with no failures, skips, deselections or pytest warnings. In Edge, the settings and notification panels opened over the same page without shifting its heading. Opening Notifications closed Settings. The probe also verified same-trigger and outside dismissal, expanded alert results, and persistence of the Off synchronization preference. Dependency and diff checks passed.

## Task 127

Run full and focused pre-task tests. Implement the account-scoped reminder engine with the existing daily batch and reminder metadata. The clock is injected, the unique key is task plus batch, and a locked account serializes generation. Keep existing visible reminders when a preference is disabled and remove eligibility when tasks close or dates change. Use only disposable MySQL and leave legacy reminders untouched.

Task 127 pre-task gates passed 567 permanent tests in 41.61 seconds and 30 focused tests in 5.79 seconds. Implement generation and its tests using an injected clock and disposable transactions. No new migration or external service is required.

`app/reminder_service.py` now identifies 9 AM IST batches, reconciles current reminders under the account row lock, preserves visibility and read state for existing eligible items when preferences are switched off, and leaves legacy rows intact. The new tests cover category and clock boundaries, repeat calls, status changes, preferences and clear markers. Run these focused and full gates before wiring the notification API.

Task 127 passed nine focused tests in 5.15 seconds and **576 full tests** in 41.72 seconds without failures, skips, deselections or pytest warnings. Dependency and diff checks passed.

## Task 128

Run full and focused pre-task checks. Add account-scoped notification listing, single/read-all and confirmed clear operations, using the same locked current-batch transaction to avoid stale writes at 9 AM. Render the badge and panel against the real endpoint contract, verify reset and suppression on disposable MySQL, and test the rendered controls with synthetic data.

Task 128 pre-task checks passed 576 permanent tests in 40.85 seconds and 14 focused tests in 6.19 seconds. The daily reset will retire only application-generated rows from earlier batches. Legacy rows with a null batch stay intact. Verify that boundary, stale requests and concurrent registration with disposable synthetic data before marking verified.

Added the notification API, batch-scoped read and clear actions, scoped retention, and UI integration. The focused MySQL suite passed 11 tests in 6.51 seconds. The next concurrency probe creates a separate synthetic account on the verified disposable server, races two already-started transactions, and cleans up its own rows. If interrupted, use the synthetic account prefix `reminder-race-` and inspect the fixture before retrying. The browser probe and complete regression gate are also pending.

Task 128 passed **578 permanent tests** in 43.45 seconds with no failures, skips, deselections or pytest warnings. The two-connection MySQL probe reused a single reminder even with existing transaction snapshots. Edge verified read-all and confirmed clear after waiting for the dialog to close. Dependency and diff checks passed.

## Task 129

Verify the pre-task suite and scheduler dependencies. Integrate APScheduler with the backend lifespan, per-account automatic sync preferences, manual sync independence, 9 AM IST reset, midnight rollover, and a 15-minute extraction retry floor. Tests use fake clocks and never start live Outlook or Gemini work.

Task 129 pre-task checks passed 578 permanent tests in 41.95 seconds and seven focused tests in 2.78 seconds. PyPI resolves APScheduler 3.11.3 and tzlocal 5.4.5 without changing current packages. Install the pinned scheduler in the existing virtual environment, then verify versions and dependencies. A nullable processing-log timestamp will retain provider cooldowns across backend restarts. Apply and rehearse that additive migration only on verified disposable MySQL. On interruption, inspect that schema and Alembic status first. [APScheduler release](https://pypi.org/project/APScheduler/3.11.3/) [APScheduler lifecycle and concurrency](https://apscheduler.readthedocs.io/en/3.x/userguide.html)

APScheduler and tzlocal installed without changing existing packages. Added the scheduler lifecycle, account timing, provider cooldown logging and focused tests. Next apply and rehearse `e9d1b67a20c4` on the verified disposable database, preserving legacy values. Compare Alembic current, heads and drift before running the full suite. No configured database migration is authorized here.

Disposable upgrade, downgrade and re-upgrade passed and preserved the existing synthetic processing log. Alembic current and head match at `e9d1b67a20c4`; no drift. The first focused scheduler run passed 13 tests but surfaced an APScheduler shutdown race on the one-shot startup job. Startup catch-up now runs before the scheduled worker starts. Rerun focused tests and the full gate to verify the fix.

Task 129 passed 13 focused tests in 3.18 seconds and **582 full tests** in 25.40 seconds with no failures, skips, deselections or pytest warnings. The synthetic checks verified scheduler ownership, both cron boundaries, rereading automatic sync settings, longer provider cooldowns and worker shutdown. No live provider was called.

## Task 130

Run the full and focused pre-task suite. Give the CLI and API worker the same connection-owned database lease so separate processes cannot run the mailbox workflow concurrently. Verify early rejection, safe release on failure, reacquisition, and existing checkpoint/provider and transaction recovery. Use disposable MySQL and mock providers only.

Task 130 pre-task gates passed 582 permanent tests in 18.16 seconds and 27 focused tests in 4.71 seconds. The next change uses a shared lease for both mailbox entry points and verifies ownership at network and transaction boundaries. A synthetic subprocess will exercise interruption while holding that lease. No real provider call or schema change is needed.

Added shared CLI and backend leases, ownership rechecks before Graph persistence and outbound extraction attempts, and a scheduler ownership recovery check. Next run focused tests and the crash probe. The probe terminates only the child it starts, which holds a lease on verified disposable MySQL and has no providers. Then run full regression.

The independent-process probe initially checked reacquisition before MySQL observed the terminated socket. The bounded retry observed the lock release and reacquired it. Focused testing passed 27 tests in 9.76 seconds, including the shared entry-point guard, socket loss, existing 503 and deleted-message behavior, and repeat CLI processing. Full regression is next.

Task 130 passed **584 full tests** in 18.64 seconds with no failures, skips, deselections or pytest warnings. Dependency and diff checks passed. The scoped CLI and API guard retained the existing retry, gate and checkpoint paths.

## Task 131

Run the full and focused pre-task suite. Verify the complete UI against the real local FastAPI routers, scheduler/worker services with fake providers, and separate Streamlit process on disposable MySQL. Cover initial account state, real job-driven header refresh, notification actions, task edits, navigation, filters and themes. Confirm the browser makes no external requests.

Task 131 pre-task verification passed 584 permanent tests in 18.62 seconds and 11 focused tests in 6.58 seconds. Add the local-only Streamlit configuration, make the header detect a job that finishes between polls, and exercise the complete ASGI/Streamlit flow using disposable fixtures and mocked Graph and Gemini transports. The browser fixture will delete only its uniquely named synthetic rows.

Added loopback Streamlit defaults, quicker terminal job detection and the reusable browser integration check in `tests/run_browser_integration.py`. The first two rendered attempts reached the actual nonblocking sync and subsequent edits. Browser fixes target the labeled reload button and click an area genuinely outside the theme panel. The current iteration also verifies animation before releasing the fake Graph response. Full regression is pending.

The integrated Edge run passed real local sign-in state transitions, reload animation and disabling, the actual last Graph sync timestamp, task creation and editing, review confirmation, saved themes, and notification read-all and clear. The Light screenshot showed inherited dark widget and text colors. Updated the dashboard CSS for theme contrast, then reran the rendered and permanent gates. Read actions refresh the header fragment to retain the open panel.

Task 131 passed the real FastAPI and Streamlit Edge run again. Inspected the final Light and Dark captures for card, header and settings-panel contrast. **584 permanent tests** passed in 19.53 seconds with no failures, skips, deselections or pytest warnings. No Outlook or Gemini network requests occurred. Dependency and diff checks passed.

## Task 132

Run the full and focused pre-task checks. Consolidate the acceptance matrix and add missing permanent regression assertions for provider deferral persistence and independent reminder preferences. Keep all prior permanent coverage and rerun the complete gate.

Task 132 pre-task gates passed 584 permanent tests in 19.73 seconds and 13 focused tests in 3.32 seconds. Add the acceptance matrix and two focused regressions, then verify the exact final suite count.

Added [the acceptance matrix](PHASE_3_VERIFICATION.md) and permanent regressions for a 30-minute provider Retry-After and independent reminder preferences. Focused gate passed 35 tests in 9.04 seconds. Full regression passed **586 tests** in 19.02 seconds with no failures, skips, deselections or pytest warnings. Dependency and diff checks passed.

## Task 133

Run complete and focused pre-task checks. Audit the actual API and transport boundaries, local configuration and ignored credentials, the changed files and historical benchmark integrity. Read the configured database revision without modifying it. Verify the disposable migration head and drift and compare only synthetic aggregate row snapshots before and after regression.

Task 133 pre-task gates passed 586 permanent tests in 18.83 seconds and 47 focused tests in 4.32 seconds. Read-only Alembic current confirmed the configured database remains at `b8f63a2d901e`. Git confirmed the template, AGENTS.md, historical Phase 2 records and benchmark data have no diff from the Phase 2 baseline. Next inspect tracked and new files for sensitive material, harden production launcher logging, and compare the disposable schema's aggregate snapshots before and after the final security suite.

Task 133 passed 50 focused tests in 4.40 seconds and **587 complete tests** in 19.26 seconds with no failures, skips, deselections or pytest warnings. The launcher locks IPv4 loopback, disables proxy and access logging, and uses the same transport logger restrictions as the CLI. Files proposed for review contain no matches for the credential signatures or configured secret values checked. The disposable schema had no drift and aggregate synthetic row counts and content hashes matched across all five tables. The configured database received no migration or data writes. No live provider request occurred.

## Task 134

Run the full and focused pre-task gates, then update README and produce the Phase 3 handover from actual results. Document Windows CMD startup, explicit extraction mode, migration setup, API and dashboard behavior, the disposable browser check and recovery process. Carry both full-project obligations forward. Verify the documentation and full regression without changing the saved plan or historical Phase 2 records.

Task 134 pre-task gates passed 587 permanent tests in 20.03 seconds and five focused tests in 3.63 seconds. Update the README and handover using the verified workflow, and keep the final approval and configured database migration pending user review.

Resume verified the expected baseline SHA, matching master prompt copies, disposable migration head `e9d1b67a20c4`, and the in-progress README. Finished the README and created the Phase 3 handover. Next run local documentation and startup checks and the full post-task regression.

Task 134 passed **587 permanent tests** in 23.15 seconds with no failures, skips, deselections or pytest warnings. The CLI help, dependency and diff checks passed, and 42 local documentation link targets resolved.

## Task 135

Run the complete and focused pre-task gate. Reconcile all task statuses against the acceptance matrix and run final compilation, dependency, configured and disposable revision, secret, preservation, CLI, browser, and full regression checks. Use the existing disposable server and fake providers. Stop at the user review boundary with the handover, exact results and preserved reminders.

Task 135 pre-task gates passed 587 permanent tests in 19.32 seconds and 13 focused tests in 3.95 seconds. Run the final suite and real-stack browser smoke next, then compare the disposable aggregate snapshot and inspect the Git and configured database state.

Task 135 passed **587 permanent tests**, including **97 MySQL-dependent cases**, in 18.65 seconds on Windows CMD with Python 3.15.2 and disposable MySQL 8.0.28. The run had zero failures, skips, deselections or pytest warnings. The Phase 2 baseline passed 482 tests. All 90 Python files compiled, API and dashboard imports passed, and the default `gemini-3.5-flash-lite` model and `Mail.Read` / `User.Read` scopes passed assertions. `pip check` and `git diff --check` exited successfully. Git emitted line-ending conversion notices on modified files.

```cmd
.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-task135-final
.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py tests\run_browser_integration.py
.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py main.py --extraction-status
.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py -m alembic current
.venv\Scripts\python.exe -B .venv\emailops_phase3_isolated.py -m alembic check
.venv\Scripts\python.exe -B -m alembic heads
.venv\Scripts\python.exe -B -m pip check
git diff --check
fc /b EmailOps_Phase_3_Master_Codex_Prompt.md docs\PHASE_3_IMPLEMENTATION_PLAN.md
```

The final Edge run passed on FastAPI, Streamlit and disposable MySQL with fake Graph and the Gemini SDK's mock transport. It covered sign-in, sync animation and updated timestamp, task creation, editing and review, navigation, filter state, Light and Dark themes, and notification read and clear. Earlier recorded Edge gates covered System appearance, independent search/filter/sort combinations and overlay dismissal behavior. Final CLI status printed `ENABLE_REAL_EMAIL_EXTRACTION=false`. No live provider traffic occurred.

The disposable database and code both reported `e9d1b67a20c4` as head, with no schema drift. Both additive migrations had previously passed upgrade, downgrade and re-upgrade with legacy preservation checks. Aggregate synthetic row counts and content hashes matched across all five tables before and after the final browser and regression runs. The configured database still reports `b8f63a2d901e` from a read-only check. The security scan found no matches for checked sensitive paths, key signatures or configured secret values in the proposed files. Historical Phase 2 records, benchmark files, the configuration template and AGENTS.md have no diff against the baseline. Both copies of the master prompt remain byte-identical.

All 25 tasks are verified locally and await user review. Local `main` and the local `origin/main` tracking ref still match the Phase 2 checkpoint `ba91d50e86aa47ab9ebf8858386c206d835e881c`. Phase 3 files are in the working tree. No commit, push, configured migration or live demonstration occurred. See the [handover](PHASE_3_HANDOVER.md) and [acceptance matrix](PHASE_3_VERIFICATION.md).

Carry both final-project requirements into subsequent handovers. At full project completion, conduct the extensive offline accuracy review. Make only necessary and approved improvements while preserving the working system. Complete the local project and GitHub repository cleanup with separate approval. Both activities remain deferred.

## Corrective verification and comprehensive review

The corrective review started with local `main` and its tracking ref at `ba91d50e86aa47ab9ebf8858386c206d835e881c`, with the prior Phase 3 work in the working tree. The saved plan copies matched byte for byte. The disposable schema was at `e9d1b67a20c4` and the unchanged baseline passed **587 tests in 20.25 seconds** with zero failures, skips, deselections or pytest warnings, using `--phase3-temp=pytest-corrective-baseline`.

Stage 1 is in progress. The existing Edit action uses a dialog. The next step is to embed its form in each eligible card and verify that edits and cancellation preserve current view state. The permanent verification, deduplication and migration-readiness work follows before the comprehensive audit.

### Corrective Stage 1 verified

- Inline card form passed 29 focused dashboard, API and lifecycle tests in 6.53 seconds. Edge verified scoped Edit, Cancel, blank-title validation, Save, preservation of search and the clear-all confirmation.
- Focused deduplication, reconciliation and deletion suite passed 46 tests in 5.87 seconds. Declared exact repeats in verified same-sender replies and forwards preserve the original task, including corrected titles and closed history. Unmarked repeats, changed dates, and changed scope remain separate. The permanent MySQL concurrency checks confirmed exact-copy exclusion, mailbox isolation and idempotent reminder generation. The permanent recovery probe confirmed lease reacquisition after terminating its synthetic worker.
- The permanent disposable-MySQL launcher, security audit, migration rehearsal and browser integration replace the essential virtual-environment probes. Existing temporary scripts were retained. The migration rehearsal dumped and restored five legacy synthetic rows in separate schemas, verified all original column values after both upgrade/downgrade/re-upgrade sequences, checked defaults and found no drift. The [Windows CMD migration runbook](PHASE_3_DATABASE_MIGRATION.md) is ready for review.
- Complete regression passed **592 tests in 20.22 seconds** with no failures, skips, deselections or pytest warnings. The guarded Edge integration passed after it was moved to the permanent launcher. The credential scan passed and disposable row counts and content hashes matched after verification.

### Corrective Stage 2 in progress

Audit the saved specification and each task against code, tests and live local rendering with synthetic providers. The saved master has seven functional sections and 25 numbered tasks. It does not include a separately numbered 15-step list. Map its requirements into 15 audit areas and flag the missing independent list in the review. Next review dashboard overlays, settings, working state and filter/sort behavior, then reminder batch, scheduler and failure paths.

The source audit found out-of-order field reconciliation, a repeatable-read snapshot that could predate a committed task completion, missed cron runs after suspension, stale dashboard timing and account state, and an unnecessary device flow for already connected accounts. The corrections preserve per-field provenance, lock account before task rows for reminder/reconciliation work, allow recent missed cron jobs to catch up, refresh at IST midnight and after local service/account recovery, and reject a second sign-in. The initial corrective core suite passed 34 tests in 7.88 seconds. The enhanced two-connection reminder check passed, including completion committed after the first transaction's snapshot. The expanded browser checks are in progress. Earlier retries corrected locators and a search term that also matched the synthetic sender. The next gate is the expanded browser flow followed by the complete guarded regression and preservation checks.

Rendered captures exposed white inline inputs in Dark and a truncated Potentially Overdue metric. Updated the form surfaces, calendar and buttons, and allowed the metric caption to wrap. The browser now asserts theme colors directly. The earlier rendered gate passed filter combinations, both explicit themes and System appearance, overlay geometry/dismissal, inline editing, and discard/restore. Added a four-alert fixture to verify View all and individual read. The panel action now keeps the bell open while updating the unread list, and the test waits for the actual four-alert badge before opening it. Final browser and regression gates remain pending. A second isolated dump/restore and migration round trip passed with no drift. Source compilation passed for 97 files. The latest suite inventory is 597 tests, including 105 MySQL-dependent cases. The configured database and Git refs passed read-only checks again.

The final rendered Edge run passed using the actual FastAPI, Streamlit and scheduler lifecycle on disposable MySQL with fake providers. It verified sign-in, sync animation and timestamp, list sorting and grouped filters, inline validation/Save/Cancel, notes, ownership confirmation, discard/restore, done/reopen, same-trigger/outside overlay dismissal and unchanged heading position, all three appearance settings, four-alert expansion, single and bulk read, confirmed clear, and visibility of card controls at 1000 pixels. Inspected the final Light and Dark form captures.

### Corrective Stage 2 verified locally

The final permanent regression passed **597 tests in 23.13 seconds**, including **105 MySQL-dependent cases**, with zero failures, skips, deselections or pytest warnings. Verified the final code using `tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-corrective-release` and `tests\verification\disposable_mysql.py run tests\run_browser_integration.py`. The exact-copy race, concurrent notification reset and stale-snapshot checks, and abrupt subprocess recovery all passed. Compilation covered 97 Python files, API and dashboard imports passed, and `pip check` and `git diff --check` succeeded. The guarded CLI reported `ENABLE_REAL_EMAIL_EXTRACTION=false` and the default model and read-only Graph scopes passed assertions. The credential scan found no checked sensitive paths, signatures or configured secret values in the proposed files.

Disposable revision and repository head matched at `e9d1b67a20c4` with no drift. The backup/restore rehearsal and both round trips preserved all legacy columns and checked defaults. The aggregate row counts and content hashes across all five disposable application tables matched before and after the final run. The configured database remains at `b8f63a2d901e`. The master copies remain byte-identical, the Phase 2 records and benchmarks have no diff, and the local Git refs remain at `ba91d50e86aa47ab9ebf8858386c206d835e881c`.

Both corrective stages are verified locally. The [audit matrix](PHASE_3_VERIFICATION.md#corrective-audit-of-the-approved-specification) cross-checks all 25 tasks in 15 functional audit areas derived from the saved plan. The [handover](PHASE_3_HANDOVER.md) records the manual acceptance checklist, reproducible gates, known limitations and pending approvals. The next checkpoint is user review. The project database migration, live provider demonstration, Git commit or push, and formal phase closure require separate authorization. Both full-project obligations remain deferred and carry forward.

## Targeted external review corrections

The unchanged baseline passed 597 tests in 20.38 seconds on disposable MySQL. HEAD remained `ba91d50e86aa47ab9ebf8858386c206d835e881c` and the saved plan copies matched. Before changing production code, six permanent regressions in `tests/test_targeted_review.py` failed independently. They reproduced newest-first cancellation loss, confirmed conditional work, an incorrectly shortened range, unresolved shared-month alternatives, CC-only cancellation, and a failed cached sign-in with no reconnect state. Next apply and verify the scoped fixes.

The initial scoped fixes passed 111 focused tests. Full regression caught that sorting all messages by oldest first altered the existing priority of unrelated mail when the provider stops on transient failures. Changed ordering to prioritize recent activity across conversations and process each eligible conversation in receipt order. The final gate uses `--phase3-temp=pytest-targeted-release`, the real local browser stack with fake providers, crash recovery, database snapshot comparison and repository security checks. No live providers or actual project database operations are part of this gate.

The conversation ordering passed 28 focused tests, preserving 429/503 stop-and-resume behavior. The subsequent 604-test suite passed in 20.16 seconds. Edge reproduced a stale sign-in indicator that disabled Reconnect Outlook after the account had previously connected, even though the backend correctly requested reauthentication. Clear that indicator when the page leaves sign-in. The additional bare date-range case and rendered recovery fix are in the final `pytest-targeted-verified` checkpoint.

Final regression passed **605 tests in 20.58 seconds**, with zero failures, skips, deselections or pytest warnings. The real FastAPI and Streamlit Edge check passed on disposable MySQL with fake providers, including managed loss of Outlook authentication, explicit reconnect and return to Connected. Cross-process lease recovery passed. The targeted work changed extraction ordering, deadline resolution and validation, reconciliation, authentication, sync coordination and scheduling, the API and dashboard, and three test files. This checkpoint awaits user review. It left the master copies and Phase 2 files unchanged and retains both mandatory full-project obligations.

The disposable pre/post snapshot matched across all five tables. Repository credential scanning, compilation of 98 Python files, API and dashboard imports, read-only Graph scopes, model and opt-in checks, Alembic drift detection, dependency validation and Git diff checks all passed. Local and remote-tracking refs remained at the Phase 2 baseline. The project database and live providers were outside this run.

## Manual dashboard acceptance preparation

Started from the 605-test checkpoint. The deadline resolver retained the range end but discarded the start, causing advance reminders to use the end. The validated range start now travels with extraction and reconciliation provenance. Advance reminders use the day before the range starts, while Due Today and Overdue use the final date. Date alternatives keep the existing earliest-candidate reminder policy. Manual deadline edits supersede the extracted range. Existing rows without range provenance are not reprocessed. The full regression and manual synthetic dashboard setup are pending verification. Both mandatory full-project obligations carry forward.

Range verification passed 21 focused tests in 6.81 seconds and all 606 permanent tests in 23.32 seconds. There were zero failures, skips, deselections or pytest warnings. `git diff --check` passed. No schema change was needed.

Manual acceptance is in progress. The guarded launcher command is `.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py --manual`. It uses actual FastAPI and Streamlit, synthetic provider transports, and a disposable synthetic account. This session is serving `http://127.0.0.1:58367` from command session `31421`. Edge rendered six pending, one due today, one overdue, one potentially overdue, four high priority and one needs review. The three attention cards rendered correctly. Section 1, dashboard layout, navigation and summary cards, awaits user feedback. All later sections are pending. No section has been marked accepted. If the process ends, verify the disposable instance and restart the launcher to get a fresh synthetic account and URL.

## Recovery checkpoints R1–R5

### P0 checkpoint and plan blocker

#### Corrected attachment and durable P0 protection

The corrected attachment was reattached and saved byte-identically at `docs/PHASE_3_FINAL_DASHBOARD_AUTH_PLAN.md` using CMD `fc /b`. This resolves the missing-plan blocker recorded below. P0 recovery evidence has been reused, and P1 implementation is in progress. The first changes cover reminder visibility, task-identity-scoped transition cleanup and the approved Settings and notification layouts. Verification uses disposable MySQL and synthetic providers.

P1 focused checks passed 24 tests and the existing rendered workflow before the authentication integration. P2 adds the backend session boundary, Microsoft form-post flow, encrypted session state and staged Outlook reconnect. Current P2 substep is loopback browser callback and two-tab logout verification. An early harness redirect escaped interception and received a 404 on an invented Microsoft-domain path. No real authentication, credentials, or email data were involved. Subsequent auth browser checks use a loopback provider and disable external hostname resolution.

The P3 consolidated gate passed 652 tests in 54.12 seconds with zero failures, skips, deselections or pytest warnings. Both rendered workflows passed. Isolated MySQL fingerprints matched before and after all checks. Dependency, diff, source import, credential/privacy and isolated Alembic drift checks passed. The actual schema stayed at `e9d1b67a20c4`; read-only rechecks confirmed unchanged table counts and zero orphans. The final screenshot review prompted right-aligned notification actions and stronger native toggle visibility. Run only the affected focused and rendered gates after those adjustments. The live Microsoft registration and user acceptance remain pending.

P4 handover is ready for user review. The final affected reruns passed 16 tests, the integrated dashboard browser workflow including both sidebar states in each theme, and the loopback authentication browser workflow including cancel, logout, cookie clear and two-tab revocation. The modal screenshot was recaptured with its locator distinct from the Settings panel. The synthetic archive is `%TEMP%\EmailOps_Final_Dashboard_Visuals.zip`. The verification matrix records which visual states remain for manual review. Still pending are live registration checks and user acceptance of Microsoft sign-in, reconnect, extraction and the dashboard. No commit, push, project migration, external registration edit or Phase 3 closure occurred.

The corrected desktop attachment initially opened and showed D01–D17, L01–L10 and the P0–P4 execution sequence. The desktop path disappeared before the complete file could be read and saved byte for byte. Repeated CMD checks returned File Not Found. The canonical filename still contains the previously supplied historical copy. The next pending action is to read and save the complete corrected attachment as instructed, then start P1. No implementation edits have been made.

- Verified repository `main` at `ba91d50e86aa47ab9ebf8858386c206d835e881c`, Python 3.15.2, and passing dependency and diff checks. Neither EmailOps application port was listening at inspection. The actual loopback MySQL 8.0.28 database was read-only verified at `e9d1b67a20c4`.
- The durable current-user-restricted directory is `%LOCALAPPDATA%\EmailOps-Recovery-20261219T173918Z`. Its `working-tree.zip` contains 126 tracked and nonignored untracked files, Git status, staged patch and a SHA-256 manifest. Verified archive extraction and matched each file hash against the workspace. Archive SHA-256 `54091e2c4e37313a05f496bf4a2b2fa16cd827a355c1d187a6d1b06d415a9330`. Use the existing local `.venv` and protected local configuration with the preserved requirements/templates.
- Actual database backup is `emailops-p0.sql` in that restricted directory. SHA-256 `d5b7cd96a01df54de8d9ed7159fb2ae74cc24ebbfb334673f6e8e2d7a23e0dc6`. Restored the existing dump in a separately initialized loopback MySQL instance under the restricted directory. Compared normalized SHOW CREATE definitions, full column metadata, sorted row SHA-256 fingerprints, revision and orphan checks. The restore only made a redundant `CHARACTER SET utf8mb4` annotation explicit alongside unchanged `utf8mb4_unicode_ci` collation. Verified 1 user, 3 emails, 4 tasks, 1 reminder and 3 processing logs. The isolated restore was shut down and its temporary directory removed. No project database rows or schema were changed.

Approved source recovery requires stopping only the identified backend and dashboard with Ctrl+C in their CMD windows and checking ports 8765 and 8501. First extract into a new scratch directory with the following CMD commands. Verify against the included SHA-256 manifest and compare against the then-current Git status before copying any path.

```cmd
set "EMAILOPS_P0=%LOCALAPPDATA%\EmailOps-Recovery-20261219T173918Z"
certutil -hashfile "%EMAILOPS_P0%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EMAILOPS_P0%\working-tree.zip" "%EMAILOPS_P0%\source-restore-review"
git status --short --untracked-files=all
```

Use a fresh scratch directory. After separate approval, restore only the selected paths from its `workspace` folder with `copy /b /y`, and remove only individually verified files introduced by the update with `del`. Preserve unrelated edits and recover any staged state from the archive's staged patch only after review. Restart using the repository's normal two CMD commands. Source rollback does not restore the SQL dump or reset project data. Actual database restoration requires its own authorization and the migration runbook.

Created `%TEMP%\EmailOps-P0-checkpoint-xx_s6yg8\working-tree.zip` before repository edits. It contains 125 tracked and nonignored untracked files, the Git status and a per-file SHA-256 manifest at HEAD `ba91d50e86aa47ab9ebf8858386c206d835e881c`. Extracted to an isolated directory and verified all file hashes against the live worktree. Archive SHA-256 is `b708cbe07e145d13be666fb686a843d0920006d54c3b6927ce217c2b89afa60d`.

Saved the supplied `EmailOps_Phase_3_Master_Codex_Prompt.md` verbatim at `docs/PHASE_3_FINAL_DASHBOARD_AUTH_PLAN.md` and verified it with `fc /b`. The file is the historical Tasks 111–135 plan. The P0–P4 checkpoints, 17 dashboard corrections and approved Microsoft dashboard authentication design are missing. Implementation is blocked at P0. Resume by getting the intended plan, verifying its contents and updating the canonical saved copy. No application files were changed.

### List ownership and independent third-party assignment

Read-only inspection of the live Project Deliverables and Responsibilities message confirmed that the cleaner retained list markers and that ownership parsing stopped at those markers. The presentation and documentation evidence and timing were correct. The budget assignment was separately grounded to a named third party, but its missing address caused persistence to treat it as unresolved.

Before edits, archived 125 tracked and nonignored untracked files with the starting Git state and SHA-256 manifest. Restored the archive to a separate directory and compared each file against the live worktree and its manifest. The local checkpoint is `%TEMP%\EmailOps-ownership-checkpoint-u59mbki5\working-tree.zip`, SHA-256 `482dcec995955a6f4f0c3bf22362403dea84b4f043efbf62ec86d9aca52643dc`. Ignored configuration, credentials, caches and database files were outside the snapshot.

Bounded list scope and the explicit-assignment persistence signal passed 161 focused and 642 consolidated tests. No live providers or project data were used. Resume at fresh live manual acceptance with a mixed personal list and a separate named third-party assignment.

### Verified To recipient follow-up and revised scope

The live Weekly Sales Report reached persistence with a grounded owner name, an empty verified owner address and a cleared model review flag. Persistence marked it for review after the name matched two addresses. The Graph label and raw model ownership were unavailable. The correction retains address-only Graph metadata and binds a clear named direct request to the verified sole To address using the authenticated mailbox name when needed. The focused suite passed 126 tests. Fresh live acceptance remains user-driven.

Phase 3 scope now includes Microsoft dashboard authentication, protected backend endpoints, secure sessions and logout after successful extraction and full dashboard acceptance, subject to separate design and architecture approval. That implementation remains pending.

Final consolidated regression passed 632 tests in 50.09 seconds on disposable MySQL. The next checkpoint is a fresh Weekly Sales Report test in the normal runtime after the user restarts the backend and dashboard.

### Sync diagnostics follow-up

The latest partial sync saved the Outlook checkpoint and failed in Gemini extraction after three attempts. A separate earlier response failed schema validation. The available records did not link the asyncio WinError 10054 callback to either failure. Added safe HTTP and transport categories, bounded schema paths and types, and dashboard stage and IST retry eligibility. Historical records and provider request behavior were preserved. The focused synthetic run passed 60 tests. The resume boundary remains user-driven manual acceptance.

### Verified recovery checkpoint

- R1 complete in the synthetic workflow. Five same-name direct requests persisted with the expected owner, confirmed state, deadlines and High priority. Project Deliverables persisted the two personal tasks with Normal and Low priority and excluded the other recipient. Invalid provider output still fails closed, with safe JSON/schema classification. The prior live response was unavailable.
- R2 complete for the current automated evidence. Review return and reconfirmation retain the same task. The attention union, alert read and clear behavior, exact-task navigation and stored theme/settings are covered by the permanent and browser gates.
- R3 implementation and representative rendering verified at desktop and 1000 pixels. Light and Dark screenshots exposed a Settings readability issue and overlay refresh problems, which were corrected. The native sidebar toggle retains its Streamlit position. The full visual acceptance checklist remains with the user.
- R4 passed 619 permanent tests in 23.86 seconds and the actual FastAPI/Streamlit/Edge gate with synthetic providers. There were zero failures, skips, deselections or pytest warnings in the final suite. MySQL counts and hashes matched for all five tables. Alembic head is `e9d1b67a20c4`, isolated drift check passed and the actual revision was confirmed read-only. Dependencies, Python compilation/imports, targeted credential scanning and diff checks passed. The disposable MySQL server emitted its existing startup warning for its generated self-signed CA.
- R5 handover prepared. Resume at the normal-environment manual acceptance checklist in [the handover](PHASE_3_HANDOVER.md#recovery-handover), with the runtime started by the user because normal scheduling can contact live providers. No commits, pushes, migrations, live provider requests, `.env` changes, catch-up processing or formal close occurred. `main` and local `origin/main` remain at `ba91d50e86aa47ab9ebf8858386c206d835e881c`; the worktree contains tracked modifications and untracked Phase 3 work.

Keep the extensive offline extraction accuracy review and the separately approved local/GitHub cleanup deferred until full project completion.

The final browser capture gate passed again after allowing the rendering to settle. Earlier capture attempts encountered intermittent popover opening during back-to-back rerenders. The representative Light, Dark and 1000-pixel captures were inspected. `%TEMP%\EmailOps_Recovery_Visual_Review.zip` contains seven synthetic screenshots and one contact sheet, and passed archive integrity verification. The identity-verified disposable MySQL instance was stopped. The recovery-plan copy matched the attachment at save time. The desktop attachment path was unavailable during the final recheck.

### Recovery checkpoint history

Resume point before the last consolidated check: two full permanent-suite runs passed 618 tests (latest 21.48 seconds). The rendered gate passed after removing competing popover callbacks and verifying alert link navigation. Dependency, compilation and import, diff, targeted credential scan and isolated Alembic drift checks passed. The browser screenshots prompted one final readability pass on reminder text and a viewport check for the Settings heading and connected-account details. Run the affected final gates on this revision, refresh the synthetic screenshot package, stop the owned disposable database and hand off for manual acceptance.

Recovery plan copied byte for byte. Actual schema read-only check passed at e9d1b67a20c4. R1 reproduced all five same-name routing cases locally before changes. The recipient address was resolved by the validation context but discarded before persistence, which then found two addresses for the same name. Carrying verified recipient-role identity fixed all five cases and 163 focused tests passed. EOD parsing now retains the grounded calendar date. The prior HTTP 200 output was not retained, so the original invalid-response cause remains unknown. Invalid output diagnostics now distinguish malformed JSON from schema violations and retain rejection.

R2 and R3 changes are on disk. Next perform the consolidated full suite and real local browser workflow against disposable MySQL, diagnose any failures, and verify UI fidelity before marking the checkpoints complete. R4 and R5 remain pending. No actual database change, provider test, commit or push was made.
