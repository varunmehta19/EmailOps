# EmailOps Phase 3 handover

## Formal closure

On 20 December 2026 the user confirmed completion of manual acceptance and approved Phase 3 closure, commit and push to `main`. The accepted baseline includes Outlook-to-task extraction and reconciliation, task management, notifications and scheduling, Microsoft dashboard sign-in and restart behavior, and the approved dashboard refinements through C12.

The closure run passed all 662 permanent tests. Read-only verification of the configured MySQL database confirmed revision `e9d1b67a20c4`, preserved schema and row fingerprints, and zero orphaned rows. Automated verification used disposable MySQL and synthetic providers. No additional live provider request was made during closure. See the [closure verification](PHASE_3_VERIFICATION.md#formal-closure-verification) and [progress journal](PHASE_3_PROGRESS.md#formal-closure-checkpoint) for evidence.

The closure commit is `Add authenticated task dashboard and resilient Outlook processing`. The offline extraction accuracy review and separately approved local and GitHub cleanup remain full-project obligations. Phase 4 awaits separate instructions.

## Recovery handover

The historical checkpoints below describe the state at each review. See the [formal closure record](#formal-closure) for the accepted baseline.

### Final minor spacing and scrolling corrections

The gap from the application header to the page heading is approximately 32 px. Dashboard summary cards and the My Tasks search field each have approximately 24 px below their page heading. The fixed Streamlit banner was covering the top of the refresh, notification and Settings controls as the page scrolled. On authenticated dashboard pages the banner is now transparent and passes pointer input through to the controls, while the native sidebar toggle remains clickable. The toolbar scrolls with the page.

The restricted rollback directory is `%LOCALAPPDATA%\EmailOps-minor-ui-20261220T150256Z`. The new `working-tree.zip` SHA-256 is `166bc5f6d9f43c1fb5595f7e10aac593764914bda5c6b49e60de29d8957ea8f9`. Its 131 files, per-file manifest, Git status and staged patch matched the working tree after isolated extraction. The independent `emailops.sql` SHA-256 is `2b5fd202f3ed69deb363db7304d1e5798552a1629090ce7d2634de117f23ce1e`. The SQL dump restored on separate loopback MySQL with matching schema, row fingerprints, Alembic revision and zero orphan counts.

For an approved source rollback, stop the dashboard and backend in their respective CMD windows with Ctrl+C. From CMD, choose a fresh review directory and verify the extracted files.

```cmd
cd /d "C:\Users\varun.mehta\Desktop\EmailOps"
set "EO_MINOR_BACKUP=%LOCALAPPDATA%\EmailOps-minor-ui-20261220T150256Z"
set "EO_MINOR_REVIEW=%EO_MINOR_BACKUP%\source-review"
certutil -hashfile "%EO_MINOR_BACKUP%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EO_MINOR_BACKUP%\working-tree.zip" "%EO_MINOR_REVIEW%"
.venv\Scripts\python.exe -B -c "import hashlib,json,os; from pathlib import Path; p=Path(os.environ['EO_MINOR_REVIEW']); m=json.loads((p/'manifest.json').read_text()); assert all(hashlib.sha256((p/'workspace'/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()); print('All source hashes match')"
git status --short --untracked-files=all
```

After comparing the checksums and reviewing subsequent edits, copy only the approved files. This is the complete list for this correction in interactive CMD.

```cmd
for %F in (app\dashboard.css tests\run_browser_integration.py docs\PHASE_3_HANDOVER.md docs\PHASE_3_VERIFICATION.md) do copy /b /y "%EO_MINOR_REVIEW%\workspace\%F" "%F"
```

Verify the separate SQL dump with `certutil -hashfile "%EO_MINOR_BACKUP%\emailops.sql" SHA256`. Any actual database restoration requires separate approval and follows the [migration runbook](PHASE_3_DATABASE_MIGRATION.md).

### Final targeted corrections

The native Streamlit sidebar collapse and expand controls are back in their previous locations with their previous styling. The consolidated header retains its sync timestamp, refresh, separator, notifications and Settings. The 38 px wordmark sits farther up and left, with more space before the 28 px semibold page titles. Requires Attention is 24 px semibold. Empty Needs Review, Completed and Discarded pages show “No tasks here.” without a page title.

The sync setting now initializes the selectbox directly with the stored interval. Previously the session value could show five minutes while the widget's declared default was Off. A synthetic replay of a widget update carrying that default caused the Settings callback to persist SQL `NULL`, which disables periodic sync. The corrected picker uses the stored interval as its native default and remounts when the persisted interval changes. New accounts still default to five minutes and an explicit Off still persists. The saved database interval was Off at the checkpoint, with both reminders On and Dark appearance. The historical write that set Off could not be attributed from the available logs. This change preserves the existing value, so select **Every 5 minutes** in Settings if that is the desired interval, then recheck after restarting and signing in.

The restricted rollback directory is `%LOCALAPPDATA%\EmailOps-targeted-20261220T140218Z`. The SHA-256 for `working-tree.zip` is `c817ccdc9df429f912dde72b7c456c8a9420f941c0c3a13f8cdd948f8d7f1bc6`. The archive includes 131 tracked and relevant untracked files, Git status, the staged patch and a per-file manifest. An isolated extraction matched the manifest and the original worktree. The independent `emailops.sql` SHA-256 is `5054d5ae04f62c549ee470eaa97312a59ab24abdac3526c8a36aa4f790c5fc50`. A loopback-only MySQL restore matched the schema, row fingerprints, Alembic revision and zero orphan counts.

For an approved source rollback, stop EmailOps in its CMD consoles with Ctrl+C. Open CMD and choose a fresh review directory inside the restricted rollback folder.

```cmd
cd /d "C:\Users\varun.mehta\Desktop\EmailOps"
set "EO_TARGET_BACKUP=%LOCALAPPDATA%\EmailOps-targeted-20261220T140218Z"
set "EO_TARGET_REVIEW=%EO_TARGET_BACKUP%\source-review"
certutil -hashfile "%EO_TARGET_BACKUP%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EO_TARGET_BACKUP%\working-tree.zip" "%EO_TARGET_REVIEW%"
.venv\Scripts\python.exe -B -c "import hashlib,json,os; from pathlib import Path; p=Path(os.environ['EO_TARGET_REVIEW']); m=json.loads((p/'manifest.json').read_text()); assert all(hashlib.sha256((p/'workspace'/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()); print('All source hashes match')"
git status --short --untracked-files=all
```

Review subsequent edits after checking the hashes. In interactive CMD, restore only the approved paths from this list.

```cmd
for %F in (dashboard.py app\dashboard.css app\dashboard_panels.py tests\test_dashboard_shell.py tests\test_work_scheduler.py tests\run_browser_integration.py tests\run_browser_auth.py docs\PHASE_3_HANDOVER.md docs\PHASE_3_VERIFICATION.md) do copy /b /y "%EO_TARGET_REVIEW%\workspace\%F" "%F"
```

Verify the independent backup with `certutil -hashfile "%EO_TARGET_BACKUP%\emailops.sql" SHA256`. Any actual database restoration requires separate approval and follows the [migration runbook](PHASE_3_DATABASE_MIGRATION.md).

### Consolidated dashboard header

The app header carries the native sidebar action beside the 34 px EmailOps brand and puts the last successful IST sync, refresh, bell and Settings in the right-hand group. The five page headings use 22 px semibold type. The Outlook email and connected status appear in Settings. Authorization failures keep the warning and reconnect action visible on the page.

Five minutes and both reminder categories On remain the defaults for new accounts. Read-only inspection of the existing account found auto-sync Off, both reminders On and Light appearance. The saved values matched the checkpoint.

For final manual acceptance, open `http://localhost:8501/`. Check the header and page headings across all five pages in both themes, then repeat the sidebar toggle and Settings at a narrower width. In Settings, confirm the mailbox, Outlook status and reminder switches. If the intended interval is **Every 5 minutes**, select it and recheck Settings after restarting and signing in. With the intended mailbox connected, verify that a successful manual sync updates the IST timestamp.

The restricted pre-change checkpoint is `%LOCALAPPDATA%\EmailOps-header-20261220T135406Z`. `working-tree.zip` includes 131 source files, a per-file SHA-256 manifest, Git status and the staged patch. Its SHA-256 is `e5bc84c2b67c6f2699a1801de647fc73a6d92c1f5ebcc1d556c153bd6543b864`. The separate `emailops.sql` SHA-256 is `48d62a7d0953111b9cbfa0ff28b3263369575445b208c293db6ea53168ec4042`. The isolated MySQL restore matched schema and column metadata, row fingerprints, Alembic head `e9d1b67a20c4` and zero orphan counts. The original database and three protected configuration and authorization files matched their pre-change fingerprints.

For an approved source rollback, stop EmailOps in its own CMD consoles with Ctrl+C. Open CMD, choose a fresh review directory inside the restricted checkpoint folder, and run these commands:

```cmd
cd /d "C:\Users\varun.mehta\Desktop\EmailOps"
set "EO_HEADER_BACKUP=%LOCALAPPDATA%\EmailOps-header-20261220T135406Z"
set "EO_RESTORE_REVIEW=%EO_HEADER_BACKUP%\source-review"
certutil -hashfile "%EO_HEADER_BACKUP%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EO_HEADER_BACKUP%\working-tree.zip" "%EO_RESTORE_REVIEW%"
.venv\Scripts\python.exe -B -c "import hashlib,json,os; from pathlib import Path; p=Path(os.environ['EO_RESTORE_REVIEW']); m=json.loads((p/'manifest.json').read_text()); assert all(hashlib.sha256((p/'workspace'/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()); print('All source hashes match')"
git status --short --untracked-files=all
```

After matching the hashes above and reviewing subsequent edits, these commands restore the files changed for this refinement. Run only the approved copies.

```cmd
copy /b /y "%EO_RESTORE_REVIEW%\workspace\dashboard.py" "dashboard.py"
copy /b /y "%EO_RESTORE_REVIEW%\workspace\app\dashboard.css" "app\dashboard.css"
copy /b /y "%EO_RESTORE_REVIEW%\workspace\app\dashboard_panels.py" "app\dashboard_panels.py"
copy /b /y "%EO_RESTORE_REVIEW%\workspace\tests\run_browser_integration.py" "tests\run_browser_integration.py"
copy /b /y "%EO_RESTORE_REVIEW%\workspace\docs\PHASE_3_HANDOVER.md" "docs\PHASE_3_HANDOVER.md"
copy /b /y "%EO_RESTORE_REVIEW%\workspace\docs\PHASE_3_VERIFICATION.md" "docs\PHASE_3_VERIFICATION.md"
```

Verify the separate SQL backup with `certutil -hashfile "%EO_HEADER_BACKUP%\emailops.sql" SHA256`. Any database restoration requires separate approval and follows the [migration runbook](PHASE_3_DATABASE_MIGRATION.md).

### Final acceptance follow-up

The latest approved F08 supersedes the cross-backend and laptop-restart session language in the historical dashboard authentication plan. EmailOps sessions remain valid within one backend runtime, subject to the existing 24-hour idle and seven-day absolute limits and explicit revocation. A full backend restart requires a deliberate new EmailOps sign-in. Browser and Streamlit restarts by themselves do not end that backend session. The existing Microsoft browser session, DPAPI-protected Outlook authorization, account settings and scheduler remain separate.

The pre-change source checkpoint is `%LOCALAPPDATA%\EmailOps-final-20261220T094725Z\working-tree.zip`. It includes 131 tracked and relevant untracked files, Git state and a per-file SHA-256 manifest. The archive SHA-256 is `4f841314d4c49b848126199e83073ad7dd0461989decb5ddd134d3c20ea14334`. Restored it outside the repository and verified every source hash against the worktree. The independent `emailops.sql` backup in the same restricted directory has SHA-256 `51db912cf3ddf1421c689e48961bcfb1574dab27925642cc2bb8831c1d0c8f8b`. A separate loopback MySQL restore matched normalized DDL, column metadata, per-table row fingerprints, Alembic revision and zero orphan counts.

For an explicitly approved source rollback, stop the two known EmailOps consoles with Ctrl+C. From the repository, run the existing manifest verification and selected-file copy commands below with this checkpoint directory, using a fresh scratch path:

```cmd
set "EO_REFINEMENT_BACKUP=%LOCALAPPDATA%\EmailOps-final-20261220T094725Z"
set "EO_RESTORE_REVIEW=%EO_REFINEMENT_BACKUP%\source-review"
certutil -hashfile "%EO_REFINEMENT_BACKUP%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EO_REFINEMENT_BACKUP%\working-tree.zip" "%EO_RESTORE_REVIEW%"
.venv\Scripts\python.exe -B -c "import hashlib,json,os; from pathlib import Path; p=Path(os.environ['EO_RESTORE_REVIEW']); m=json.loads((p/'manifest.json').read_text()); assert all(hashlib.sha256((p/'workspace'/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()); print('All source file hashes match')"
git status --short --untracked-files=all
```

Review later edits before copying only the approved files. For example, `copy /b /y "%EO_RESTORE_REVIEW%\workspace\app\dashboard_sessions.py" "app\dashboard_sessions.py"`. Source rollback leaves the SQL dump and actual database alone. For a separately approved database restoration, use the isolated restore and integrity procedure in the [migration runbook](PHASE_3_DATABASE_MIGRATION.md).

### Seven final dashboard refinements

The user confirmed live Microsoft sign-in before these refinements. The existing account has auto-sync explicitly saved Off, both reminder categories On and Light appearance. A new account or a missing UI value defaults to five minutes, and the database's saved null continues to mean Off. To enable automatic sync, use **Settings → Automatic synchronization → Every 5 minutes**.

The restricted checkpoint is in `%LOCALAPPDATA%\EmailOps-refinements-20261220T092355Z`. `working-tree.zip` contains 131 tracked and relevant untracked files, the staged patch, Git status and a SHA-256 manifest. Its SHA-256 is `6d031085774b78dfdff9db4dc4005be7a98c7bd567fc25b40389c2128776ab9c`. The independent backup `emailops.sql` has SHA-256 `596b79c81987f06f87160e3508174677ecc0cf8e1a68ae3517e9766619c800d6`. The restore rehearsal matched normalized table definitions, column metadata, data fingerprints, foreign keys and Alembic revision. Configuration and credentials were excluded from the source archive and kept in their existing locations.

For a separately approved source rollback, stop only the backend and dashboard in their own CMD windows with Ctrl+C. From the repository, expand the archive into a new review directory and verify each extracted file before selecting any files to copy back:

```cmd
set "EO_REFINEMENT_BACKUP=%LOCALAPPDATA%\EmailOps-refinements-20261220T092355Z"
set "EO_RESTORE_REVIEW=%EO_REFINEMENT_BACKUP%\source-review"
certutil -hashfile "%EO_REFINEMENT_BACKUP%\working-tree.zip" SHA256
.venv\Scripts\python.exe -B -m zipfile -e "%EO_REFINEMENT_BACKUP%\working-tree.zip" "%EO_RESTORE_REVIEW%"
.venv\Scripts\python.exe -B -c "import hashlib,json,os; from pathlib import Path; p=Path(os.environ['EO_RESTORE_REVIEW']); m=json.loads((p/'manifest.json').read_text()); assert all(hashlib.sha256((p/'workspace'/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()); print('All source file hashes match')"
git status --short --untracked-files=all
```

Choose a fresh review directory if it already exists. Review subsequent edits and copy only approved paths using `copy /b /y "%EO_RESTORE_REVIEW%\workspace\app\dashboard_panels.py" "app\dashboard_panels.py"` as the template. Keep the SQL file separate. A live database restore requires separate authorization and the [database recovery runbook](PHASE_3_DATABASE_MIGRATION.md).

### Microsoft dashboard sign-in

The canonical dashboard URL is `http://localhost:8501/`. FastAPI listens on loopback port 8765. Registry setup and a live Microsoft login remain user-owned. Confirm that the existing public-client Microsoft app registration supports personal Microsoft accounts and has the native/desktop redirect `http://localhost:8765/auth/callback`. If it is missing, obtain approval before adding it in the registration's Authentication settings. Reuse the existing client ID and Outlook permissions. Dashboard sign-in requests identity scopes and does not request offline access or a client secret. If the registration does not accept this callback, leave the dashboard gate closed until setup is approved. [Microsoft authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) · [Microsoft redirect URI rules](https://learn.microsoft.com/en-us/entra/identity-platform/reply-url)

Run both commands from the existing repository in Windows CMD. Open the canonical localhost URL above after both services start. Ctrl+C stops each service.

```cmd
.venv\Scripts\python.exe -B -m app.api_server
.venv\Scripts\python.exe -B -m streamlit run dashboard.py
```

The local API verifies the existing encrypted MSAL account identity against the signed Microsoft identity before creating a separate browser session. An unavailable or ambiguous link fails closed. The service key alone cannot reach protected routes. Sessions use hashed opaque IDs with DPAPI-protected records, a 24-hour idle limit and a seven-day absolute limit. The app uses secure, HttpOnly localhost cookies. Sign out revokes the application session while preserving Outlook authorization and scheduled preferences. The OIDC callback uses a one-time, browser-bound form-post transaction. Actual registration, ID-token identity shape, Microsoft sign-in and reconnect still require manual acceptance.

After verifying the redirect registration, sign in with the authorized personal account and confirm that the existing task list and saved settings appear. Inspect the five pages in Light and Dark, including sidebar toggling, typed search, sorting, dialogs, long notification titles and disabled reminder categories. Check Sign out with No and Yes, then try browser Back, reload and a second open tab. Confirm that a new deliberate Microsoft sign-in is required after logout and that the saved schedule remains as configured. For live extraction acceptance, sync one fresh basic request due tomorrow, one mixed-assignment list and one conditional request. Do not rerun historical records.

The durable pre-change source archive, actual SQL backup, verification and source rollback instructions are in the [P0 progress record](PHASE_3_PROGRESS.md#corrected-attachment-and-durable-p0-protection). The durable source snapshot predates replacement of the historical plan copy. Preserve the corrected plan when selectively restoring application files. Proposed commit message for separate approval is `Secure dashboard access and refine task management experience`.

### List ownership acceptance

The list ownership correction recognizes bullet and numbered markers for parsing while retaining the evidence text. Independently grounded list items inherit a clear introductory request only within its list. Explicit item assignments override the introduction. Conditions and ambiguous names remain eligible for review. Persistence distinguishes an explicit current-message assignment from an unknown owner and can exclude a distinct named third party without a corresponding mailbox address.

Manual acceptance should use a fresh email with two items assigned by a common introduction and a separate assignment to another person outside the recipient list. Verify one Normal dated task, one Low undated task and no task for the other person. Historical rows were left in place. The parser is conservative about structural formats beyond flat plain-text lists, and unknown aliases are not verified against a directory.

### Ownership recovery and revised scope

On 19 December 2026 the live Weekly Sales Report persisted a grounded owner name and a correct deadline and priority. The saved validated extraction had no verified owner address and did not require review. Persistence then mapped the name to both sender and recipient and added an ownership review reason. The original Gemini ownership fields and live Graph label were unavailable.

The Graph metadata parser now retains To addresses when their labels are missing. For a clear named direct request, the validator can use the authenticated mailbox's display name when the stored and freshly verified To address both identify the sole recipient and its Graph label is blank or address-only. The existing verified-address field carries that identity into account-scoped persistence. A recipient match alone does not activate this fallback. The regression goes through the Graph metadata parser, validation and disposable MySQL persistence.

Microsoft dashboard authentication, protected backend endpoints, secure sessions and logout are now within Phase 3. That work begins after successful extraction and full dashboard acceptance, and requires separate design and architecture approval. The current checkpoint is fresh manual acceptance of the extraction correction.

### Live acceptance diagnostic follow-up

Read-only inspection confirmed Outlook checkpoint persistence and a later Gemini retry exhaustion, plus a separate structured-response schema failure. The connection-close WinError could not be correlated with either attempt. Gemini processing logs now retain a safe failure category and any available HTTP status. Schema diagnostics contain only bounded field paths and error types, with unknown property names masked. The dashboard shows the failed stage and, during Gemini cooldown, the earliest retry eligibility in IST. Eligibility is distinct from when the next manual or scheduled sync runs.

Synthetic SDK tests verified the existing request construction and strict response contract. The previous live response and low-level retry cause were unavailable, so the model, request format, validation and retry behavior were preserved. Updated diagnostics apply to future attempts. Resume at manual acceptance with the normal runtime controls below.

The [recovery plan](PHASE_3_RECOVERY_PLAN.md) supersedes the earlier notification Clear all confirmation and date-only Requires Attention rules. The five same-name reports produced one confirmed personal task each on disposable MySQL. The received-day EOD example was High and due 16 December 2026. The other four were High and due 17 December. The Project Deliverables fixture produced a Normal task due 21 December and a Low task without a deadline. The other recipient's responsibility was excluded. Verified recipient identity now survives deterministic validation and persistence. EOD parsing keeps the email's receipt date for relative deadlines. The previous invalid Gemini response is unavailable for diagnosis. Future errors distinguish malformed JSON and schema violations without exposing response content.

For manual acceptance in the normal configured environment, run each command from the repository in a separate Windows CMD window. The backend may start normal provider activity according to saved preferences. The dashboard normally opens at `http://127.0.0.1:8501`. Stop each window with Ctrl+C.

```cmd
cd /d C:\Users\varun.mehta\Desktop\EmailOps
.venv\Scripts\python.exe -B -m app.api_server
```

```cmd
cd /d C:\Users\varun.mehta\Desktop\EmailOps
.venv\Scripts\python.exe -B -m streamlit run dashboard.py
```

- Sync fresh equivalents of the tomorrow report, today EOD minutes, Project Deliverables and Conditional Approval examples. Check the expected dates, priorities, confirmed or review state, exclusion of Rahul's task and absence of reminders on the conditional item.
- Inspect all five pages in Light and Dark. Check filters, inline edit Save and Cancel, Move to Review and reconfirmation, discard and restore, completion and reopen, both overlays and the reminder link to the correct card. Check the unread count when reading the last alert and the immediate empty state after Clear all.
- Confirm that Settings preserves the selected appearance and sync interval across refresh. In System mode, check that a change in system appearance is reflected.

At this recovery checkpoint, live Gemini output and final visual acceptance were pending. The recovery run used synthetic providers and disposable MySQL. The user subsequently completed manual acceptance, as recorded in the closure record.

The full gate at this recovery checkpoint passed 619 tests. The [recovery verification section](PHASE_3_VERIFICATION.md#recovery-verification) records the requirements, evidence and commands.

## Implementation history

Tasks 111–135 started from `ba91d50e86aa47ab9ebf8858386c206d835e881c` on `main`. The [progress journal](PHASE_3_PROGRESS.md) records each task's status, verification commands and results. The [saved master plan](PHASE_3_IMPLEMENTATION_PLAN.md) is byte-identical to the copy in the repository root.

## System and operation

Outlook Inbox synchronization, read-only Graph authorization, encrypted MSAL storage and explicit Gemini opt-in carry forward from Phase 2. The default model remains `gemini-3.5-flash-lite`. Temporal checks, ownership review, personal task persistence, replay handling and same-thread reconciliation use the existing MySQL tables. The API and CLI share the mailbox lease. FastAPI serves the dashboard using a separate current-user DPAPI credential over loopback. APScheduler owns automatic sync, retry checks, IST midnight priority refresh and the 9 AM reminder reset. Streamlit obtains application data through the local API.

My Tasks contains confirmed active actions. Needs Review holds plausible actions with uncertain ownership or validity. Users can edit an open task, confirm ownership, complete, discard, reopen or restore it. Date alternatives use the earliest valid date for automatic priority and reminder eligibility. Explicit priority locks and closed history are preserved. The bell holds the latest IST batch and supports single and bulk read plus confirmed clear. Settings persist per account.

Eligible messages within a conversation are processed in receipt order so an original action can be reconciled before a later change. Across unrelated conversations, the newest eligible activity still takes priority. Automatic reconciliation requires the same sender and audience, plus verified personal ownership. Explicit unresolved conditions route actionable tasks to Needs Review. Supported date ranges use the final date as the cutoff, while genuine alternatives retain every grounded candidate. A confirmed Outlook credential failure stops automatic sync and offers **Reconnect Outlook** without removing cached credentials or resetting mailbox checkpoints.

## Environment and migration

- Verified on Windows CMD with the existing Python 3.15.2 virtual environment and disposable MySQL 8.0.28. Direct Phase 3 runtime pins are FastAPI 0.168.0, Uvicorn 0.57.0, Streamlit 1.68.0 and APScheduler 3.11.3. The optional browser verification uses Playwright 1.66.0 and installed Edge.
- The configured project database is at `e9d1b67a20c4`. Both revisions were rehearsed through upgrade, downgrade and re-upgrade on disposable MySQL. Legacy rows were preserved and disposable Alembic reported no drift.
- The [README](../README.md) lists configuration variables, migration checks, CMD startup and troubleshooting. Launch the API with `.venv\Scripts\python.exe -B -m app.api_server` and Streamlit in a separate window with `.venv\Scripts\python.exe -B -m streamlit run dashboard.py`. The CLI remains available through `.venv\Scripts\python.exe -B main.py`. A normal connected runtime with automatic sync may contact Outlook. The explicit real-email gate controls Gemini transmission.

## Verification and recovery

The targeted follow-up added eight permanent regressions. Its full run passed **605 tests in 20.58 seconds** with zero failures, skips, deselections or pytest warnings. See the [targeted correction checkpoint](PHASE_3_PROGRESS.md#targeted-external-review-corrections).

The Phase 2 baseline passed 482 permanent tests. The corrective review reproduced the previous 587-test baseline, then finished with **597 passing tests**, including **105 MySQL-dependent cases**, in 23.13 seconds. There were zero failures, skips, deselections or pytest warnings. Compilation covered 97 Python files. The disposable MySQL aggregate row counts and content hashes agreed before and after the final browser, regression and concurrency runs. No real Outlook or Gemini request occurred. See the [corrective journal](PHASE_3_PROGRESS.md#corrective-verification-and-comprehensive-review) and [acceptance matrix](PHASE_3_VERIFICATION.md#corrective-audit-of-the-approved-specification).

The real local ASGI and Streamlit browser test uses fake sign-in, mock Graph, the Gemini SDK's mock transport, and disposable MySQL. Inline editing keeps the existing card and accepts only changes to the editable fields. Confirmed repeats in matching requests preserve the original record. The [corrective verification journal](PHASE_3_PROGRESS.md#corrective-verification-and-comprehensive-review) records the corrective gates and rendered results.

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m alembic current
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m alembic check
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-review-fresh
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_dedupe_concurrency.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_reminder_concurrency.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_crash_recovery.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_repository_security.py audit
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_sources.py
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\check_sources.py --collect
.venv\Scripts\python.exe -B -m pip check
```

The repository guard checks the disposable server's database, port and data directory. Use a fresh pytest scratch name and the approved execution context on Windows. Use the [migration runbook](PHASE_3_DATABASE_MIGRATION.md) to start the dedicated server, reproduce the backup and restore rehearsal, or plan a separately authorized project migration. To resume, reconcile the latest journal entry with the actual Git, test and migration state.

## Manual dashboard acceptance checklist

Run this checklist with synthetic providers and disposable data. A live demonstration needs separate authorization.

- **Header and navigation.** Visit all five views. Check the Outlook connection state and identity. Start manual sync and verify the accessible icon rotates, disables further clicks and displays an actual successful checkpoint in 12-hour IST. Check that automatic sync Off leaves manual sync available.
- **Dashboard and My Tasks.** Confirm all six metrics and that Requires attention excludes future and no-deadline items. Open a metric from a filtered state and verify the intended view and filters. Search by title, subject and sender, then select multiple deadline and priority values. Clear selections and verify that search and sort persist. Compare all three sorting orders and the matched/total count using distinguishable fixtures.
- **Cards and editing.** Expand a card and inspect the original subject, sender name, date, Outlook link and status. Edit within the card, try an invalid title and date, then cancel. Reopen Edit and save a title, notes, alternative dates and manual priority. Confirm that choosing Automatic releases the priority lock. Use Done and Reopen, then Discard and Restore. Confirm a Needs Review card explicitly and check that the view and counts change. Discard should ask for confirmation.
- **Panels and themes.** Open the gear and bell individually, toggle using the same trigger and dismiss with an outside click and Escape. The other panel closes as one opens, the page does not shift, and task-list state persists. Verify System, Light and Dark, including the inline form and overlays. Repeat on a narrower viewport and inspect wrapping, contrast, keyboard focus and reachability of controls.
- **Notifications.** Check the unread badge, single and bulk read, View all alerts and confirmed clear. At simulated 9 AM IST, check that only the new batch is shown, with no duplicate entries. Completion and discard remove affected notices. Earlier dates in alternatives drive reminder timing.

## Limitations and final-project carry-forwards

Ambiguous thread revisions can remain independent. Complex extraction regressions, conflicting historical labels and model fallback remain deferred. Calendar operations and a live demonstration are outside this verified synthetic run.

Ordering is applied to the currently eligible batch. It does not replay processed messages or correct earlier results when original mail arrives late, is deferred, or remains ineligible. Unclear recipient scopes and unsupported range phrasing still require manual review. Authentication recovery is detected when synchronization encounters a credential failure, and recovery state is scoped to the running backend.

The saved source contains seven functional sections and 25 numbered tasks. Audit coverage is organized into 15 areas based on that text. A separately numbered planning list was unavailable.

1. **Extensive offline accuracy review at full project completion.** Review complex threads, shared ownership, scope, dates, conditions and historical label or evaluator differences. Preserve the working system, privacy safeguards, simple-email behavior and historical records. Make improvements only when the evidence establishes a need and the user approves them.
2. **Complete local project and GitHub repository cleanup at full project completion.** Audit local files, tracked and untracked paths, GitHub contents and history, development artifacts and AGENTS.md. Preserve useful source, tests, data and documentation. Obtain separate approval before removal or history changes.

Carry both obligations into every subsequent handover.
