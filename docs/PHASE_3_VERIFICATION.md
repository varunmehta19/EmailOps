# Phase 3 acceptance evidence

## Formal closure verification

The user confirmed manual acceptance and approved closure on 20 December 2026. The accepted work covers the original task and corrective audit below, recovery, dashboard authentication, and the final dashboard and synchronization refinements. No closure blocker remains.

- **Regression and browser.** All 662 permanent tests passed in 43.97 seconds on disposable MySQL, with zero failures, skips or pytest warnings. Both synthetic Edge workflows passed, covering the dashboard in Light and Dark, Outlook recovery, Microsoft authentication, logout and backend-restart session invalidation.
- **Database and source.** The disposable schema was at `e9d1b67a20c4` with no Alembic drift. A separate restore rehearsal preserved all five legacy row sets through both migration round trips. The actual database matched its verified checkpoint schema and row fingerprints at `e9d1b67a20c4` with zero orphans. The source check compiled 104 Python files and verified imports, read-only Graph scopes, the existing default model and extraction opt-in. Dependency consistency passed.
- **Git security.** Reviewed the 88-file change set and checked staged text for sensitive paths, configured secrets, common credential signatures and consumer mailbox addresses. Real `.env` files, credentials, tokens, caches, database backups and temporary artifacts are excluded. All four saved plan files retain their original bytes. The verbatim authentication plan contains two inherited trailing spaces, recorded as the only exception to the staged whitespace check.

The [handover](PHASE_3_HANDOVER.md#formal-closure) records the approved baseline and deferred full-project obligations. The commands under [Verification and recovery](PHASE_3_HANDOVER.md#verification-and-recovery) reproduce the synthetic gates.

## Recovery verification

### Final minor spacing and scrolling corrections

- C09–C11. The settled Edge viewport measured 32 px from the EmailOps wordmark to each tested page heading, 24 px from Dashboard to the summary cards, and approximately 23 px from My Tasks to the search input. The existing heading typography and control styling were retained.
- C12. Before the change, Edge showed that the fixed 60 px Streamlit header painted over all three controls during ordinary scrolling and intercepted pointer input. The native toolbar also explicitly captured input independently of its header. Both layers now let pointer input pass through on authenticated dashboard pages, with an exception for the native sidebar expand button. The rendered test checks hit targets inside the formerly obscured strip in both themes on all five pages. It adds scroll room only in the browser fixture so that empty pages exercise the same toolbar behavior.
- The actual database matched the backup fingerprints for schema, rows and integrity checks. The three protected configuration and authorization files also matched. The rollback folder, checksums and exact CMD commands are in the [handover](PHASE_3_HANDOVER.md#final-minor-spacing-and-scrolling-corrections).

Disposable-MySQL verification passed 27 focused tests, all 662 regression tests and the rendered Edge integration workflow. The successful pytest runs reported no failures, skips or warnings. Fifteen verified images, including the baseline clipping and the five rendered views during scrolling in both themes, are in `%LOCALAPPDATA%\EmailOps-minor-ui-20261220T150256Z\minor-ui-screenshots.zip`.

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider tests\test_dashboard_shell.py tests\test_dashboard_auth.py tests\test_notification_api.py --phase3-temp=pytest-minor-ui-focused-new
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-minor-ui-full-new
```

### Final targeted corrections

- C01 and C05. Compared the restored native sidebar CSS byte-for-byte with the stylesheet from before the header refinement after normalizing line endings. Compared the separator rule with the immediate checkpoint. Both matched.
- C02–C04 and C06. The rendered browser checks cover the 38 px bold wordmark, header-to-title gap, 28 px semibold page titles, and 24 px semibold Requires Attention. The checks exercise both themes and the header at 420 px.
- C07. A baseline Streamlit probe found a 5-minute persisted value paired with an Off widget default. Replaying that default as a widget update issued `PATCH /settings` with `auto_sync_minutes: null`. The regression checks the native default and that hydration issues no write. The API stores only supplied settings. The MySQL profile upsert updates display name, and scheduler startup reads the account's saved interval. An isolated scheduler test verifies that a setting saved through the API starts work at five minutes and an explicit Off suppresses work across scheduler startup. The actual saved Off was preserved. The database account could not inspect MySQL's binary logs and the general log was disabled, so the historical write was not attributable.
- C08. Permanent tests cover empty and populated Needs Review, Completed and Discarded. Rendered Edge checks empty states in both themes and the title when each view contains tasks.

The focused disposable-MySQL run passed 38 tests and the complete suite passed 662 tests, with zero failures, skips or pytest warnings. Both synthetic Edge workflows passed. The sign-in workflow verified the saved 10-minute setting across browser and backend restarts, explicit Off across backend restart and new sign-in, and an explicit return to five minutes across Streamlit restart. The repeated Streamlit restart check closes the test tab's previous connection before reopening the dashboard and checks the same backend cookie and stored setting on both sides of the restart. The actual database and protected configuration and authorization fingerprints matched the checkpoint. Ten synthetic screenshots are in `%LOCALAPPDATA%\EmailOps-targeted-20261220T140218Z\targeted-corrections-screenshots.zip`. Both recovery artifacts and exact CMD restoration instructions are in the [handover](PHASE_3_HANDOVER.md#final-targeted-corrections).

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider tests\test_dashboard_shell.py tests\test_dashboard_auth.py tests\test_workspace_api.py tests\test_work_scheduler.py tests\test_notification_api.py --phase3-temp=pytest-targeted-focused-new
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-targeted-full-new
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_auth.py
```

### Consolidated header and Settings account card

| Requirement | Verification |
| --- | --- |
| F02-R and F02-S | Rendered Edge checks the sidebar action by keyboard and pointer, 34 px branding, and 22 px semibold page headings across Dashboard, My Tasks, Needs Review, Completed and Discarded in Light and Dark. |
| F09-A and F09-B | The integrated browser workflow checks the consolidated header, successful IST timestamp, busy refresh, notifications, and a visible authorization warning followed by reconnect. It checks the controls fit at a 420 px viewport in both themes. |
| F09-C | The Settings account card shows the synthetic authenticated email and Outlook Connected in both themes and at both viewport sizes. The browser workflow continues through reminders, appearance, and notification actions. |
| F03 | Existing account preferences matched the backup snapshot. The stored interval was Off, both reminders were On and appearance was Light. The verified five-minute initialization and the saved preference handling were retained. |

The protected source checkpoint restored all 131 files by SHA-256. The independent SQL dump restored on loopback-only MySQL and matched table definitions, column metadata, per-table row fingerprints and zero orphan counts at Alembic head `e9d1b67a20c4`. Each of the six tables had one row. The protected configuration and authorization hashes matched. The [handover](PHASE_3_HANDOVER.md#consolidated-dashboard-header) contains the paths, checksums and source rollback commands.

Serial disposable-MySQL verification passed 29 focused tests and all 657 permanent tests, with zero failures, skips or pytest warnings in the successful runs. Both Edge workflows passed. The authentication workflow verified browser reopen, Streamlit restart, backend-restart session invalidation and multi-tab sign-out. The first focused run in the restricted shell could not access pytest temporary directories. The approved CMD execution context resolved the permission error. The eight synthetic screenshots are in `%LOCALAPPDATA%\EmailOps-header-20261220T135406Z\header-and-settings-screenshots.zip`.

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider tests\test_dashboard_shell.py tests\test_dashboard_auth.py tests\test_workspace_api.py tests\test_notification_api.py --phase3-temp=pytest-header-focused-new
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-header-regression-new
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_auth.py
```

### Final acceptance F01–F04 and F08

The pre-change collection contained **656 tests**. On the same 1440-pixel Edge viewport the previously rendered title was 35.2 px at (376.0, 73.1) in both themes. The updated title rendered at 41.6 px at (371.2, 67.2), an increase of 18.2% and a move 4.8 px left and 5.9 px up. The former title style was active in the baseline capture. Its size and offset still resulted in a relatively subtle presentation.

- F01 uses the stored synchronization instant with `DD/MM/YY, h:mm AM/PM IST`, and the date rollover regression retains the IST conversion. Notification timestamps are unaffected.
- F03 read-only inspection confirmed auto-sync Off, both reminders On, and Dark appearance. The null interval remains a legitimate saved Off preference. New accounts are still initialized to five minutes with both reminders On. A separate synthetic browser trace showed two unintended Off writes when reminder switches were first rendered. Each switch now receives the saved preference as its initial native value. This changes initialization only and preserves the accepted Settings layout.
- F04 passed rendered long-title and unread dot clearance checks in both themes. Notification layout and actions required no new changes. The accepted F05–F07 components were retained.
- F08 binds the existing server-side session record to a new runtime identifier at backend startup. This supersedes earlier cross-backend and laptop-restart persistence expectations. Expiry, explicit revocation, OAuth and Outlook authorization use their existing controls.

Actual MySQL definitions, row fingerprints, row counts and orphan checks matched the pre-change checkpoint. The actual protected configuration, Outlook cache and service credential files matched their pre-change hashes.

Final serial verification passed 33 focused tests and 657 permanent tests in 28.97 seconds, with zero failures, skips, deselections or pytest warnings. An earlier parallel run hit the scheduler lease held by the browser test. The serial run passed the unchanged lease regression. The synthetic Edge workflows verified refresh, browser close and reopen, Streamlit-only restart, stale cookie rejection after FastAPI restart, fresh login, sign-out, and persistence of the saved 10-minute test interval and both reminder switches. Synthetic scheduler coverage confirms its lifecycle is independent of dashboard sessions. User-controlled live authentication and capture of personal notifications were outside these runs.

The inspected Light and Dark screenshots are in `%TEMP%\EmailOps_Final_Acceptance_Visuals.zip`. The direct before-and-after title comparison is `%TEMP%\EmailOps_Title_Before_After.jpg`. Targeted credential scanning and diff validation passed.

### Seven final dashboard refinements

| Refinement | Cause and change |
| --- | --- |
| F01 | The shared header formatter omitted the calendar date. It now formats the stored sync instant as full date and 12-hour IST. Timestamp tests cover UTC-to-IST rollover. Reminder caption time formatting is unchanged. |
| F02 | The brand's size and inset made it less prominent. A small translation and increased type size retain the existing toolbar structure and native sidebar toggle. |
| F03 | Auto-sync Off is the saved nullable preference for the actual account. Model and UI defaults already give new or missing preferences five minutes and enable both reminder categories. The saved choice was verified read-only and preserved. |
| F04 | The absolutely positioned unread dot shared horizontal space with long titles. The card reserves an end gutter. The rendered test uses multiple long titles and checks clearance in both themes. |
| F05 | The Connected Account card and next control shared the default panel spacing. The account card now has a small bottom margin. |
| F06 | Narrow columns and uniform widget gaps made the reminder descriptions wrap inconsistently. The Settings panel has a responsive minimum width and each row uses consistent label, caption and switch alignment. Approved copy is unchanged. |
| F07 | The Settings popover retained its native open state while the confirmation rendered. The sign-out event remounts that popover closed before opening the dialog. Edge verifies No, Yes and replay denial across tabs in both themes. |

The final run passed 28 focused tests and all 656 permanent tests in 26.41 seconds, with zero failures, skips, deselections or pytest warnings. The synthetic dashboard and protected-route browser checks passed in both themes. The targeted credential scan and Git diff check passed. The project database's row and schema fingerprints, counts and integrity matched the pre-change checkpoint. Actual Microsoft sign-in was confirmed before this refinement cycle. The current sign-out verification used synthetic identities only.

Eight browser captures and their contact sheet are in `%TEMP%\EmailOps_Seven_Refinements_Visuals.zip`.

### Final dashboard and application sign-in

| Requirements | Implementation and evidence |
| --- | --- |
| D01, D05, D06 | Native sidebar toggle styling, larger brand and grouped header controls. Edge opens and closes the sidebar in Light and Dark. The toggle keeps its native placement. |
| D02 | Overlay controls render in a separate fragment from the timed connection/status poll. Edge checks single-click opening, trigger and outside dismissal, mutual exclusion and no heading movement. |
| D03, D07, D09 | Theme-aware search text, caret, focus and placeholder; wider right-hand sort control; existing filter and count regressions plus actual browser search and sorting. |
| D04, D17 | Reminder reconciliation under the account lock in the settings transaction; disabled categories disappear, read state survives reenable, and explicit Off preferences remain intact. |
| D08, D11 | Successful transitions reset only that task's editor and detail state. Failed transitions preserve drafts. The source date is labelled Received on. |
| D10, D14–D16 | Exact reminder copy, neutral wrapping alert rows with separate read actions, right-aligned Clear all, bordered account card and reduced heading repetition. |
| D12, D13 | Theme-aware dialog surface and focus styles with representative Light/Dark rendering. Comprehensive pixel-level contrast and every page at both viewport widths remain manual acceptance items. |
| L01–L04 | Browser login layout; loopback form-post callback with fake Microsoft, verified state and browser binding, explicit JWT signature/claims tests, opaque DPAPI-persisted sessions and immutable cached account association. Real registration and claim shape remain pending. |
| L05–L07 | Synthetic clock verifies idle/absolute expiry, persistence and passive polling. API tests deny legacy-key-only, wrong binding and callback replay. Edge verifies Secure/HttpOnly cookie and two-tab logout, without a provider sign-out. |
| L08–L10 | Scheduler remains independent of browser sessions, existing scheduler regressions are retained, and sign-out has its own Settings footer. Actual Microsoft registration, fresh login, staged Outlook reconnect and complete visual acceptance remain manual. |

The Edge auth harness uses separate loopback hostnames to exercise a cross-site form post without a provider request. An earlier development run reached a public Microsoft URL with an invented test path and received HTTP 404. It did not authenticate or send credentials, source email or application data. Subsequent browser runs disabled external name resolution.

The consolidated run passed 652 permanent tests in 54.12 seconds with zero failures, skips, deselections or pytest warnings. Synthetic row counts and fingerprints matched across the five application tables. Source compilation and imports, the targeted repository credential scan, `pip check`, Alembic drift and Git diff checks passed. The actual revision was independently reconfirmed at `e9d1b67a20c4` with unchanged counts and zero orphan rows. After the final style adjustments, 16 focused tests and the integrated dashboard browser rerun passed.

The final Edge auth rerun verified the dark modal's computed neutral-button colors and passed login, No/Yes confirmation, cookie clearing and two-tab revocation. The latest reviewed synthetic screenshots are packaged in `%TEMP%\EmailOps_Final_Dashboard_Visuals.zip`. At the read-only preference check the actual account had auto-sync Off, both reminder categories On and Light appearance. The persisted choices were retained.

From CMD, the disposable MySQL guard runs the full suite with `run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-final-dashboard-auth`. The browser checks are `run tests\run_browser_integration.py` and `run tests\run_browser_auth.py`. The latter requires the normal local ports 8765 and 8501 to be free.

The list ownership follow-up passed 161 focused tests and all 642 permanent tests in 53.62 seconds with zero failures, skips, deselections or pytest warnings in the complete suite. The synthetic cases pass through the real Graph metadata parser, grounded ownership validation and disposable MySQL persistence. They cover the reported bullet list, numbered items, conditions above and within a list, a negated introduction, explicit reassignment, an unrelated section, a shared sender and recipient name, and conditional third-party ownership. They assert the retained source evidence, dates and priorities.

The verified To recipient follow-up passed 126 focused tests and 632 consolidated tests in 50.09 seconds, with zero failures, skips, deselections or pytest warnings in the full suite. The Weekly Sales Report cases use the actual Graph metadata parser with synthetic responses and verify persisted owner address, review state, deadline and priority in disposable MySQL. The negative cases cover multiple recipients, CC-only delivery, explicit assignment to the other recipient, conditional requests, a mismatched greeting and a missing fresh To address. Fresh live acceptance remains pending.

The diagnostic follow-up browser smoke test passed on its second run with fake Graph and Gemini. The first run reproduced the previously documented intermittent Settings popover opening failure.

The sync diagnostic follow-up extends `test_gemini_extractor.py` with timeout, transport failure, HTTP 429/503 and schema privacy coverage. `test_workspace_api.py` checks failed-stage propagation and the IST day rollover. The focused run passed 60 tests. The consolidated suite passed 624 tests in 23.72 seconds with zero failures, skips or pytest warnings. The existing mock-transport test confirmed the serialized Gemini request and response schema. No live provider calls were made.

| Requirement | Evidence |
| --- | --- |
| F01–F02, extraction | `test_recovery_extraction.py` covers the five same-name cases, six EOD interpretations and the three-assignment Project Deliverables example. Existing extraction and persistence tests cover conditional, unclear-date, multi-owner, invalid-provider-output and no-action handling. |
| F03–F04, task routing | `test_task_lifecycle.py` and `test_workspace_api.py` verify review return, preserved edits, account scope and deduplicated attention membership. The review action leaves the underlying task identity intact. |
| F05–F07, notifications | `test_notification_api.py`, `test_reminder_service.py` and the rendered browser gate cover unread counts, read controls, immutable task navigation, clearing, batch generation and reset. Browser verification clicks through a synthetic notification to its corresponding card. |
| F08–F09, settings | Dashboard and workspace tests, plus rendered Edge, cover persisted settings, reminder switches, theme changes and operating-system appearance. Existing scheduler tests cover retry, catch-up and shared lease protection. |
| 04.1–04.7, header, attention and filters | Rendered Edge verifies the real header and sync feedback, metric navigation, list search, grouped filters and sort. Recovery separates the header controls from the connection card. |
| 04.8–04.12 and 04.20, task workflows | Inline-edit tests and rendered Edge cover the shared form, deadline preservation, review, completion/reopen and discard/restore. The recovery retains alternative deadline candidates on ordinary edits. |
| 04.13–04.19 and 04.21, overlays and appearance | Synthetic screenshots represent Light and Dark, Settings, Notifications, inline editing and a 1000-pixel layout. The native sidebar toggle retains Streamlit placement. The screenshots cover representative views; the acceptance checklist covers the full cross-product of views, widths and themes. |

From Windows CMD, keep the isolated server started with `.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py start` in a dedicated window. Run the following from the repository in another window. Choose a fresh `pytest-*` name if that directory already exists.

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_repository_security.py before
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-recovery-check
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_repository_security.py after
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_repository_security.py audit
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_sources.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m alembic current
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m alembic check
.venv\Scripts\python.exe -B -m alembic heads
.venv\Scripts\python.exe -B -m pip check
git -c core.safecrlf=false diff --check
```

The full recovery gate passed 619 tests in 23.86 seconds with zero failures, skips, deselections or pytest warnings. The disposable database retained matching counts and hashes over five tables. Both databases reported Alembic revision `e9d1b67a20c4`, and the isolated schema had no drift. Compilation, dependency, local defaults, scope and credential scan checks passed. The rendered browser run used fake providers and made no live Outlook or Gemini requests. Its success does not establish real Gemini output quality or user acceptance.

Each row identifies the permanent tests and saved checkpoint evidence for the corresponding requirement. The [progress journal](PHASE_3_PROGRESS.md) records the actual commands, counts, migration results and scope of each run.

| Requirement | Evidence |
| --- | --- |
| Baseline and additive MySQL schema | [Schema constraint and default tests](../tests/test_personal_task_schema.py), [upgrade, downgrade and legacy row checks](PHASE_3_PROGRESS.md#task-111-baseline-and-migration-verification) |
| Structured extraction, evidence and date alternatives | [Validation tests](../tests/test_extraction_validation.py), [provider response and safety tests](../tests/test_gemini_extractor.py), [synthetic fixture gate](../tests/test_synthetic_email_gate.py) |
| Account-scoped persistence, shared ownership, review, rollback and replay | [Personal task persistence tests](../tests/test_personal_task_persistence.py), [independent-connection deduplication](PHASE_3_PROGRESS.md#task-114-current-substep) |
| Lifecycle, manual locks and same-thread changes | [Lifecycle tests](../tests/test_task_lifecycle.py), [reconciliation tests](../tests/test_task_reconciliation.py), [confirmed deletion and archive behavior](../tests/test_outlook_deletion.py) |
| IST deadlines and current priority | [Calendar and priority tests](../tests/test_task_timing.py) |
| Normal CLI, Graph and SDK integration | [CLI-to-task MySQL test](../tests/test_email_task_pipeline.py), [real-route mock transport and deferred-processing tests](../tests/test_real_email_extraction.py), [Graph pagination tests](../tests/test_graph_delta_pagination.py) |
| Loopback authentication and API boundaries | [Local API and DPAPI tests](../tests/test_local_api.py), [cross-account task access and link validation](../tests/test_task_api.py) |
| Dashboard data, settings, and job coordination | [Dashboard counts, preferences and manual sync tests](../tests/test_workspace_api.py) |
| Rendered dashboard, task controls, filters, and overlays | [Dashboard AppTest](../tests/test_dashboard_shell.py), [real FastAPI and Streamlit browser check](../tests/run_browser_integration.py), [rendered filter and overlay evidence](PHASE_3_PROGRESS.md#task-126) |
| Reminder eligibility, 9 AM reset, read, clear and suppression | [Reminder generation tests](../tests/test_reminder_service.py), [notification API tests](../tests/test_notification_api.py), [two-connection reset verification](PHASE_3_PROGRESS.md#task-128) |
| Automatic scheduling, restart, provider cooldown and worker ownership | [Scheduler tests](../tests/test_work_scheduler.py), [lease and recovery tests](../tests/test_workflow_recovery.py), [interrupted-process verification](PHASE_3_PROGRESS.md#task-130) |

The browser check uses the real FastAPI routes and real Streamlit rendering with synthetic accounts on disposable MySQL. A fake Graph client and local Gemini SDK transport supply the data. It blocks public navigation and checks login states, sync animation and timestamp, task actions and filters, Light and Dark themes, and notification updates. The separate recorded browser probe covers System theme, same-icon and outside dismissal, all task views, and independent search, filter and sort controls.

The [final verification checkpoint](PHASE_3_PROGRESS.md#task-135) records the complete regression and browser runs, both database revisions, data preservation checks and the user review boundary.

## Corrective audit of the approved specification

The saved master contains seven functional sections and 25 numbered tasks. The 15 audit areas below cover those sections and the verification and handover requirements. The saved files do not contain a separately numbered 15-step planning list.

| Area | Review and evidence |
| --- | --- |
| 1. Local architecture and schema | Reviewed the CLI, SQLAlchemy models, Alembic history, FastAPI, Streamlit and APScheduler. The [rehearsal](../tests/verification/rehearse_migration.py) verifies both additive revisions and restoration of all five legacy table row sets. |
| 2. Extraction contract and privacy gate | Reviewed the saved context, provider response, evidence validation, explicit real-email gate and read-only Graph path. [Extraction tests](../tests/test_real_email_extraction.py) and [provider tests](../tests/test_gemini_extractor.py) cover mock-only outcomes and guarded retries. |
| 3. Personal ownership and review | Reviewed self, shared, exclusive-other and uncertain work, task/owner reasoning, confirmation and review exclusion in [persistence tests](../tests/test_personal_task_persistence.py) and [API tests](../tests/test_task_api.py). |
| 4. Atomic persistence and immutable identity | Reviewed the task/processing-log transaction and replay handling. [Persistence tests](../tests/test_personal_task_persistence.py) cover rollback, copy identity and distinct task evidence. The [concurrent copy check](../tests/verification/check_dedupe_concurrency.py) verifies independent transactions and mailbox isolation. |
| 5. Revisions, cancellations and repeats | Corrections use original grounded evidence alongside the original title, preserve field-specific ordering, and suppress only explicit full-request repeats with matching ownership and dates. [Reconciliation and purge tests](../tests/test_task_reconciliation.py) cover protected and uncertain cases. |
| 6. Lifecycle and inline editing | Edit renders inside the selected eligible card and sends changed fields only. Discard and notification clear retain confirmation. [Lifecycle tests](../tests/test_task_lifecycle.py) cover locks, timestamps, confirm, reopen and restore. |
| 7. Alternatives, IST timing and priority | Reviewed chronological alternatives, unresolved dates, earliest effective date, explicit urgency, manual locks and fixed closed history. [Timing tests](../tests/test_task_timing.py) cover date boundaries and classifications. The dashboard now refreshes its classification at IST midnight even without sync. |
| 8. Account, API and Outlook links | Reviewed DPAPI, loopback, Origin/host checks, account scopes, validation errors and read-only link filtering. The sign-in endpoint now refuses a second device flow when a mailbox is already selected. [Local API tests](../tests/test_local_api.py) and [task API tests](../tests/test_task_api.py) exercise those boundaries. |
| 9. Dashboard layout and task details | Reviewed navigation, real metrics, attention scope, unified task cards, status/date/source hierarchy and disclosure of evidence only in review. See the [rendered browser check](../tests/run_browser_integration.py). |
| 10. Search, filters and sort | Reviewed title, source subject and sender, OR/AND group logic, independent sort, counts and metric reset behavior. [Task API tests](../tests/test_task_api.py) and the rendered test exercise actual sorting and filtering. |
| 11. Header, floating panels and themes | Reviewed compact sync, icon state, outside dismissal, single open panel, badge, preferences and form surfaces. The rendered check compares heading position and inspects saved themes. |
| 12. Graph sync, timing and status | Reviewed read-only delta paging, account verification, deletion handling, nonblocking work, last checkpoint timing, terminal status and CLI/API coordination. See [pipeline](../tests/test_email_task_pipeline.py), [delta paging](../tests/test_graph_delta_pagination.py) and [deletion](../tests/test_outlook_deletion.py) coverage. |
| 13. Reminders and 9 AM IST reset | Reviewed eligibility, alternative-date wording, preference independence, read/clear, stale batches and suppression. Reminder reconciliation now reads current task state after acquiring the account lock. See the [service tests](../tests/test_reminder_service.py) and [concurrency probe](../tests/verification/check_reminder_concurrency.py). |
| 14. Scheduling, bounded retries and interruption | Reviewed single scheduler ownership, manual sync with automatic sync Off, 15-minute retry floor, provider cooldowns and clean shutdown. Cron catch-up now tolerates a suspended process missing its scheduled time. See [scheduler tests](../tests/test_work_scheduler.py) and [abrupt lease recovery](../tests/verification/check_crash_recovery.py). |
| 15. Verification, operation and recovery | Replaced essential ignored probes with [repository verification tools](../tests/verification), documented the [migration and rollback procedure](PHASE_3_DATABASE_MIGRATION.md), and preserved the saved plan, Phase 2 history and both full-project obligations. |

### Numbered task cross-check

| Task | Audit result and supporting evidence |
| --- | --- |
| 111 | Baseline replay, additive schema, constraints and full legacy backup/restore rehearsal. Areas 1 and 15. |
| 112 | Grounded date alternatives, independent urgency and existing structured-response compatibility. Areas 2 and 7. |
| 113 | Confirmed/uncertain ownership, account-scoped atomic persistence and no historical backfill. Areas 3–4. |
| 114 | Replay, exact copies, explicit repeats, uncertain distinct tasks and cross-account concurrency. Areas 4–5. |
| 115 | State transitions, editable fields and manual priority/deadline overrides. Area 6. |
| 116 | Grounded revisions, cancellation, independently ordered fields, no relink or automatic reopening. Areas 4–5. |
| 117 | IST classifications and time rollover, manual locks and original priority. Area 7. |
| 118 | CLI/sync/preprocess/extract/persist handoff, success and rollback. Areas 2, 4 and 12. |
| 119 | Loopback, DPAPI, single cached mailbox and synthetic device flow. Area 8. |
| 120 | Typed account-scoped list/detail/edit/actions, safe links and no creation/deletion routes. Areas 6, 8 and 10. |
| 121 | Real summary counts, sync job/status and persisted settings. Areas 9, 11 and 12. |
| 122 | Streamlit navigation, disconnected state, global header and theme consistency. Areas 9 and 11. |
| 123 | Six metrics and Requires attention subset, with intended list navigation. Areas 9–10. |
| 124 | Task cards and source/details hierarchy, inline form and confirmation dialogs. Areas 6 and 9. |
| 125 | Independent search, multi-select groups, result count and three sorts. Area 10. |
| 126 | Floating settings and alert panels, outside/same-trigger dismissal and exclusive opening. Area 11. |
| 127 | Date and overdue eligibility, late discovery, exclusions and alternatives. Area 13. |
| 128 | Batch reset, visible/unread state, read/clear and concurrency. Area 13. |
| 129 | Backend APScheduler, stored frequency and retry/catch-up windows. Area 14. |
| 130 | Shared mailbox lease, synthetic process interruption, provider cooldown and rollback. Areas 4 and 14. |
| 131 | Real local API/UI and disposable MySQL, with fake Graph and mock Gemini transport. Areas 9–14. |
| 132 | Existing permanent tests preserved, corrective cases and standalone checks added. Area 15. |
| 133 | Credential/path scan, actual schema read-only checks, synthetic content hashes and provider boundary checks. Areas 2, 8 and 15. |
| 134 | README, handover, verification evidence, migration and recovery instructions updated. Area 15. |
| 135 | Final corrective results are recorded in the [progress journal](PHASE_3_PROGRESS.md#corrective-verification-and-comprehensive-review). Local user review is the next approval boundary. |

### Targeted external review findings

| Finding | Corrected behavior and evidence |
| --- | --- |
| Processing order | A mocked extraction of an original request and its pending cancellation processes both in receipt order and discards the existing task. |
| Conditional actions | A grounded action with a known owner and an unresolved approval condition stays in Needs Review. |
| Deadline semantics | A grounded range uses its end date. Shared-month alternatives retain both dates. Invalid or contradictory wording remains unresolved. |
| Reconciliation scope | A CC-only cancellation and a task owned by somebody else cannot modify an existing personal task. |
| Authentication recovery | A failed silent refresh exposes the reconnect route. The rendered fake-provider workflow verifies sign-in and the return to Connected. |

See [permanent targeted tests](../tests/test_targeted_review.py), [rendered recovery](../tests/run_browser_integration.py), and the [execution journal](PHASE_3_PROGRESS.md#targeted-external-review-corrections).

### Local probe audit

| Earlier workspace probe | Permanent verification |
| --- | --- |
| Isolated launcher | [Disposable MySQL launcher](../tests/verification/disposable_mysql.py) verifies the instance and can initialize a fresh dedicated server. |
| Schema and retry migration probes | [Combined migration rehearsal](../tests/verification/rehearse_migration.py) covers both revisions with a dump and restore and a legacy fixture in each table. |
| Deduplication and reminder races | [Concurrent exact copies](../tests/verification/check_dedupe_concurrency.py) and [concurrent reminder reconciliation](../tests/verification/check_reminder_concurrency.py). |
| Process crash | [Crash recovery](../tests/verification/check_crash_recovery.py) terminates only its synthetic subprocess and confirms lease release. |
| Security and final source inventory | [Credential and data preservation check](../tests/verification/check_repository_security.py) and [compilation and inventory check](../tests/verification/check_sources.py). |
| Synthetic dashboard fixture, browser and API probes | The [browser integration](../tests/run_browser_integration.py) exercises the real dashboard and API. Keep [API security tests](../tests/test_local_api.py) for authorization and launcher behavior. Older mock-server and UI fixture code remains historical. |
