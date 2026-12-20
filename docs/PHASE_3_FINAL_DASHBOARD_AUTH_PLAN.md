# EmailOps — Phase 3 final dashboard corrections and Microsoft authentication
## Consolidated Codex implementation assignment | D01–D17 and L01–L10

**To Codex:** Execute one consolidated, resumable implementation cycle in the existing EmailOps repository. The user has approved the dashboard corrections and login requirements described here. Do not restart or rewrite Phase 3, and do not reopen the working extraction logic. Establish the verified rollback checkpoint FIRST. Complete the dashboard corrections, integrate authentication safely, verify the actual application, and stop for user acceptance. Routine checkpoint approvals are not required. Commits, pushes, actual database migration, external account/configuration changes and formal phase closure require separate approval.

## 1. Authoritative context and boundaries

- Local project: `C:\Users\varun.mehta\Desktop\EmailOps`; GitHub `varunmehta19/EmailOps`, branch `main`. Use **Windows CMD exclusively** for shell commands; PowerShell is blocked. Use the existing `.venv`, Python, MySQL, SQLAlchemy, Alembic, FastAPI, Streamlit and APScheduler. Do not silently change the stack or Python installation.
- Read applicable AGENTS.md and the latest local README, Phase 2 handover, `docs/PHASE_3_IMPLEMENTATION_PLAN.md`, `docs/PHASE_3_RECOVERY_PLAN.md`, `docs/PHASE_3_PROGRESS.md`, `docs/PHASE_3_HANDOVER.md`, `docs/PHASE_3_VERIFICATION.md`, and migration runbook as needed. Actual files and verified runtime state take precedence over old checkpoint reports. The approved decisions here supersede conflicting earlier dashboard/login/default/reminder instructions. Preserve unrelated prior behavior.
- Phase 1/2 closed. Starting Phase 3 reference was `ba91d50e86aa47ab9ebf8858386c206d835e881c`; much Phase 3 work is intentionally local/uncommitted. Do not discard it or revert to a remote baseline. Latest reported verification: **642 permanent tests passed**, including 161 focused tests for the last mixed-ownership correction. Actual database head was `e9d1b67a20c4`; verify read-only. The original migration backup and later verified source checkpoint must remain intact.
- Core live extraction finally passed on 19 December 2026: fresh basic personal email, mixed assignment with two personal tasks and a third party excluded, conditional assignment in Needs Review (3 confirmed personal tasks and 1 review task in total). Earlier live tests also passed same-name sender/recipient, direct request without named greeting, EOD, and consecutive emails. These are genuine but limited live results; not universal accuracy. Treat this implementation as the baseline to protect. Keep recipient address identity through validation and persistence, including missing/address-only Graph labels; retain bounded list assignment inheritance, explicit grounded third-party exclusion, condition handling, EOD/relative-date resolution and all existing tests. Do not change Gemini request/prompt/schema/model, ownership/deadline/priority logic, pacing, retry limits, extraction diagnostics, task reconciliation or safety gates for this UI/auth assignment. If a genuine new core regression is found, record it and stop that affected path for approval rather than retuning. Do not reprocess old failures or manually alter existing tasks.
- Keep `gemini-3.5-flash-lite`, current configured model behavior, existing opt-in real-email extraction gate, SHA-256 synthetic-context protection, privacy-safe logs, account-bound read-only Graph permission and encrypted MSAL cache. No new broad Graph scopes, new provider/model, e-mail sending, public tunnel, external deployment, team accounts, manual task creation, permanent task deletion or Phase 4. No real-email extraction/cloud requests in automated tests. Dedicated test mailbox may operate normally in user-initiated final manual acceptance; do not reintroduce one-message allowlists, forced auto-sync Off or synthetic-only inspection for normal authorized runtime.
- Preserve current UI architecture and approved overall layout; changes are incremental. Existing Outlook connection is NOT by itself an EmailOps application session. Existing local DPAPI/API service credential is NOT evidence that a browser user has logged in.
- No commits, pushes, git reset/clean/stash, destructive bulk cleanup, history rewriting, actual DB writes for testing, .env edits or credential clearing. Never expose secrets, private emails, raw provider output, codes or session credentials. Do not alter production configuration silently. Prefer test-specific config, fake providers and verified disposable MySQL. Any materially different architecture, required new live Microsoft setup or actual schema migration is a genuine approval gate, not permission to weaken security or silently substitute a simulation. Preserve all other current work.

## 2. Mandatory protection and workflow

### P0 — Verified durable rollback checkpoint, before any code change

1. Identify actual repository, branch, Git HEAD and status (tracked, staged, unstaged, nonignored untracked), environment/dependency state, running EmailOps processes and current database revision. Stop only the identified EmailOps backend/dashboard and any associated job safely when necessary for consistent backup; don't terminate unrelated Python/MySQL processes. Check actual DB identity before any access. No broad process kill.
2. Create a **new timestamped checkpoint outside the repository in a durable, user-access-controlled local directory**, e.g. an appropriate restricted folder under `%LOCALAPPDATA%` (not Temp, cloud-synced storage or GitHub). Preserve every tracked and relevant nonignored/untracked source file, staged and unstaged changes, current requirements/config templates, tests, migration files, UI assets and docs. Record HEAD, exact manifest, per-file SHA-256, and any non-generated local dependencies needed to recover. Do not recreate the old Git checkpoint or overwrite an existing backup. Exclude irrelevant generated caches/venv; record how actual environment is preserved/reproduced.
3. Sensitive configuration (.env, credentials, cache, encryption keys etc.) must be preserved unchanged, not printed or put in normal source archive. If backup is necessary, use a separate appropriately protected local backup with restrictive permissions, confidentiality and verified recovery; preserve DPAPI/current-user constraints. Never include secrets/private mail in a transferable archive or screenshot. Verify source checkpoint by restoring into a separate scratch folder and comparing every file hash/manifest. Check the backup path survives restart.
4. Create a consistent secure backup of **actual current MySQL database**, including current schema, settings, tasks, reminders, emails and all relevant tables, using existing approved backup/restore runbook. Validate checksum; restore into isolated MySQL (never over project DB), compare normalized structure, revision, row counts, row fingerprints and integrity/constraints. Do not print private rows. Account for harmless MySQL SHOW CREATE formatting only when semantic equivalence is proven. Record actual DB revision and backup locations. Do not rely solely on December's old backup.
5. Record exact Windows CMD rollback instructions for restoring only app source/config/requirements/state as appropriate, including identified process shutdown, manifest verification, safe removal of only newly introduced source files after confirming they belong to this update, and restart. Test recovery procedure against separate copy. **Do not execute rollback over user's workspace unless explicitly requested/approved**. Source rollback must ordinarily preserve newly processed data; if schema changes would prevent this, demonstrate safe compatible migration/rollback strategy first, and stop for actual migration approval. Database restoration is a separate potentially data-destructive action requiring explicit approval. Never roll back the database merely to undo a UI change.

Do not modify implementation unless the source and DB backup gates pass. Verify no unrelated user changes would be overwritten. Preserve the checkpoint and recovery instructions after final acceptance.

### Execution sequence (new journal checkpoints, not new Phase 3 numbered tasks)

- **P0**: checkpoint and safe baseline inspection; reproduce focused current behavior if useful.
- **P1**: implement D01–D17 dashboard corrections, verify focused behavior/actual rendering. Do not redo existing extraction work.
- **P2**: inspect actual Microsoft integration, select secure compatible architecture, implement L01–L10 login/session/access control. The user delegates internal architecture choices within this spec. If required app registration/redirect configuration is unavailable, produce a secure implementation/test path and concise user-owned setup instructions, stop before changing real registration or actual DB/config. Never claim an untested live sign-in has passed. Complete safe independent work if blocked.
- **P3**: consolidated verification using actual local FastAPI + Streamlit, fake Microsoft/Graph/Gemini providers, test clocks and isolated MySQL; review all requirements, finalize regression/security/visual evidence.
- **P4**: update docs, supply one normal startup procedure, sanitized visual evidence/acceptance checklist and clear final report. User manually verifies live Microsoft sign-in, extraction, dashboard and sign-out; no formal closure until approved.

Use focused tests for changed functionality during implementation and the full permanent regression suite once after the consolidated changes, including isolated MySQL tests. Rerun affected tests/gate when a fix changes the tested code. No repeated full historical audits or every-task full-suite runs. Preserve existing tests; a test expectation may change only for a specifically approved behavior below. Failures must be investigated, not skipped, hidden or masked. No unbounded retry of a flaky browser test.

Persist this entire file as `docs/PHASE_3_FINAL_DASHBOARD_AUTH_PLAN.md`. Append P0–P4 and D/L requirement status to the existing `docs/PHASE_3_PROGRESS.md`, including before risky/long operations and after each verified checkpoint: actual state, files changed, evidence, next exact substep, backup path, limitations. Preserve previous journal history, avoid duplicate roadmaps and private content. On any session interruption, read both files, reconcile actual working tree/process/DB/test state with journal, verify the last confirmed checkpoint, resume the precise unfinished substep. Do not repeat verified work or duplicate backup/migration/provider actions. A host session may require user restart after allowance reset. Stop on meaningful blocker/security/configuration risk, not routine implementation choices.

## 3. D01–D17 — final dashboard corrections

Every layout and behavior applies to **both Light and Dark, including effective System theme**. Existing recovery-plan specs remain binding where not superseded. No new dashboard pages or extra labels not requested.

| ID | Recorded issue | Required acceptance |
|---|---|---|
| D01 | Sidebar expand/collapse icon invisible in both themes | Clearly visible, accessible, functional in expanded AND collapsed states. Locate at approved top-left/brand area if feasible; a visible native placement is acceptable only if framework constraint documented and visually sensible. Test both states in both themes. |
| D02 | Bell/gear sometimes need multiple clicks | Reliable single click opens/closes each overlay, outside click/close icon closes, mutually exclusive; no rerun race, overlapping hit targets, unexpected theme switch, content shift or stale UI. Test during rapid rerenders and background sync updates; do not accept incidental browser-pass-on-retry. |
| D03 | My Tasks dark search text unreadable | Visible entered text, placeholder, cursor, icon, border, focus/hover/selection; verify actual typing in dark input. Same for comparable inputs. |
| D04 | Notifications remain while reminders Off | New rule: remove ineligible existing active notifications of the disabled reminder category immediately; prevent generation while Off. Both Off = empty panel and no badge. Re-enable based on eligible work and existing daily batch/dedup policy; details below. |
| D05 | EmailOps title insufficiently prominent | Increase title size and weight, top-left outside connection box; clean professional typography both themes. |
| D06 | Header optional polish | Neatly group bell and gear at top right; keep brand aligned with left and sidebar toggle. Incremental spacing polish only, no major header redesign. |
| D07 | Sorting dropdown cramped near task counter | Use approved wider styled control with bidirectional sort icon, current value, down-chevron, balanced padding/spacing; see layout. |
| D08 | Expanded details/edit remain open after transition | Collapse affected task details and close/reset unsaved editor after successful move to Review, confirmation, completion, reopen, discard, restore, and corresponding transition out/back. Preserve saved edits; do not silently save unsaved fields or reset unrelated cards. A failed/canceled transition must not pretend it succeeded. |
| D09 | Verify combined search/deadline/priority filters and sorting | Confirm expected OR/AND and ordering/count semantics below; correct only actual defects. |
| D10 | Repetitive first-person reminder descriptions | Exact wording: “Notifications for upcoming deadlines.” and “Notifications for overdue tasks.” |
| D11 | Receipt date beside sender could be mistaken for deadline | Explicitly label it “Received on 19 December 2026” (actual email receipt date, example only) alongside sender display name; no sender email address or duplicate extra date row. Preserve true deadline row. |
| D12 | Discard dialog unreadable in dark | Exact existing question and Cancel/Discard actions, readable text/buttons/focus/borders, proper theme-adaptive modal. No extra message/restore explanation. |
| D13 | Contrast defects throughout Dark mode | Comprehensive rendered visual check and targeted correction of every text/control/icon/overlay/dialog surface, not just CSS root or search/discard. Keep existing satisfactory Light colors and avoid regressions. |
| D14 | Notification panel alignment/overlap, solid blue boxes, Clear all left | Faithfully reproduce approved panel below: same-row unread count/action, wrapping titles, separate Mark as read, right-aligned Clear all, neutral cards, no overlaps. |
| D15 | Connected Account card boundary absent in Dark | Clearly differentiated surface, visible border, corner radius, icon, green actual connection status; maintain Light card layout. |
| D16 | Settings repeated headings | Remove redundant “Synchronization” heading, keep Settings, Reminders, Appearance; one Automatic synchronization label/dropdown and short helper; see exact hierarchy. |
| D17 | Reminder and sync values all Off on open | Verify initial defaults, persistence and initialization/API/UI/scheduler consistency, distinguish defect from deliberately saved preferences. New/missing values only default to Every 5 minutes and both reminders On. Never silently reset explicit saved values. |

### 3.1 Layout and visual references

These are the user's approved structural references, not an invitation to redesign. Pixel measurements for non-fixed controls are guidance; adapt responsively. Preserve all functional controls. Use stable native APIs or narrowly scoped components where needed; do not hide unreadable elements instead of correcting them. Existing recovery palette:

| Token | Light | Dark |
|---|---|---|
| Application background | #F7F8FA | #141517 |
| Sidebar | neutral off-white, e.g. #F1F5F9 | #191B1E |
| Cards/panels | #FFFFFF | #232529 |
| Borders/dividers | #E2E5E9 | #36393E |
| Primary text | #18212F | #F1F3F5 |
| Secondary text | #64748B (adjust if needed) | #A1A1AA |
| Interactive accent/text | #2563EB | #60A5FA |
| Primary action | #2563EB with white text | #2563EB with white text |

Keep dark surfaces charcoal/graphite, not navy. No solid dominant blue areas or hard black/white inner blocks. Retain appropriate green/red/orange/amber statuses. Check normal text contrast at least 4.5:1 and large 3:1; essential icon/control boundaries target 3:1 against adjacent backgrounds. Verify actual computed/rendered foreground/background, including entered text, placeholder, menus, icons, input caret, focus, hover, disabled, selected states and modal portals. Ensure actual dark theme applies to native components. Preserve approved card surfaces, padding hierarchy, rounded corners and readable error/loading/empty states. At a minimum, inspect all five pages, real overlays and dialogs at normal desktop width and ~1000px; responsive controls should wrap appropriately without clipping. In Dark mode, the approved card border should be distinguishable (lighten locally as necessary for visible boundaries without introducing blue). 

**Header (D01, D05, D06).** Top row brand “EmailOps” bold, prominent (suggest 28–32 px where fits), left with visible sidebar toggle; right neatly grouped bell with actual unread badge and gear. No new toolbar actions. Below, existing connection box left green dot Outlook Connected + actual account ID; right Last synced and immediately adjacent icon-only blue refresh (12-hour IST, actual successful timestamp, rotate when syncing, no misleading success; existing partial/error feedback retained). No gap that breaks grouping or puts icon below time. Never show account/task data on unauthenticated page. Preserve sidebar Dashboard, My Tasks, Needs Review, Completed, Discarded and existing navigation.

**My Tasks (D03, D07, D09).** Retain search and existing deadline/priority groups and Clear all, responsive subtle chips, no “Filters” or extra text. Below filters use professional horizontal row:

```text
Showing 3 of 3 tasks                  [ ↕  Deadline first                ▾ ]
```

Count left, sort control right (approximately 40–46% of row, reasonable minimum and maximum responsive width, do not force excessive gap or tiny box; on narrow view, wrap cleanly). Sort icon, label, chevron fully visible. Approximately 40–44px control height, consistent borders/padding. Options Deadline first, Priority first, Task name (A–Z), retain selection. Count is not clickable.

- Search case-insensitive across task title, original subject and sender name. Match search AND selected deadline and priority categories. Multiple selections OR within each group; AND between groups; empty group = unrestricted.
- Deadline first: earliest effective deadline first (oldest overdue first, no deadline last), then existing deterministic tie-breakers. Priority first: High → Normal → Low, then effective date, then stable tie-breakers. Title A–Z case-insensitive then stable tie-breaker. Sorting only orders matched tasks, never changes matched count or filter membership. Clear all clears filter groups but retains search and sort. Dashboard metric navigation still resets conflicting filter/search. Test combination and genuine order difference (e.g. explicit High far deadline vs Normal nearer future deadline; or manual priority lock — do not create impossible automatic Normal due today). Verify no regression to live counts or card behavior.
- D08 uses task-identity scoped state cleanup after a confirmed transition; e.g. card with Show task details expanded and Edit opened moves to Review, then confirmed back, should display collapsed card with no open editor. Same for Done→Reopen, Discard→Restore. Edit fields and locks persist only when saved. Review action remains separate from edit.

**Task cards (D11/D12).** Retain title and priority flag for active tasks, calendar+deadline/status on same row, no-deadline/alternative representation, mail icon+original subject and Show task details right, source sender and receipt row:

```text
Prepare the report                                           [⚑ High]
[calendar] 20 December 2026  Upcoming
[mail] Weekly Sales Report                          Show task details ⌄
Varun Mehta · Received on 19 December 2026
[Done] [Edit] [Outlook]                                   [Discard]
```

Only add receipt label; don't add another field or change accepted details/actions. Completed/Discarded retain neutral deadline and no priority flag; review reason friendly. Original Outlook links and calendar/mail icon semantics unchanged. Discard dialog: only “Are you sure you want to discard this task?” with Cancel and Discard, no extra heading/body. Neutral surface/Cancel and red Discard action, proper contrast. Other dialogs checked too.

### 3.2 Notification panel — D02, D04, D14

Use actual current-batch reminders and API state. Floating overlay, not page or expanding layout, sufficient padding, top-right anchor, aligned heading/close icon. Reproduce:

```text
Notifications                                              ×
1 unread notification                      Mark all as read
────────────────────────────────────────────────────────────
[calendar-clock] Prepare and submit the monthly           •
                 attendance report
                 Due tomorrow · 20 December 2026
                 Mark as read
────────────────────────────────────────────────────────────
                           View all alerts (if applicable)
                                                  Clear all
```

Unread count left and Mark all as read RIGHT on SAME row with adequate spacing (wrap deliberately only when truly necessary at very narrow size; never below at ordinary desktop). Notification row neutral card/surface: white/light or #232529 dark, subtle border, subdued colored reminder icon background and small blue unread dot; no full saturated blue box. Title wraps naturally and independent Mark as read lies below date/time, never overlaps. Read state and muted secondary text readable. Long task titles, multiple items, scrollable View all (latest three initially; same panel, current batch only) and empty state checked. Clear all bottom RIGHT, immediate without confirmation or success banner. Close × top right, outside click and trigger toggle close; mutual exclusion with Settings.

Click title/body opens exact task, marks read and closes panel; read controls are separate, no accidental navigation. Preserve existing unread decrement/hide zero, mark all read preserves items, clear all suppression, correct due/overdue reminder labels, 9 AM IST batch reset, deadline/priority state and dedup.

**D04 revised preference behavior:** Existing plan allowed previously generated notifications to remain after a reminder setting was disabled. User now wants no such alerts visible. On a successfully persisted change, recompute active notification visibility/eligibility and unread count atomically/consistently for corresponding reminder categories. Deadline Off removes active deadline alerts (due tomorrow/today; respect existing date/range rules); Overdue Off removes active overdue/potentially overdue alerts. Both Off = no current active alert, badge disappears and panel shows “No notifications” / “You're all caught up!”. Prevent scheduler or stale read race recreating disabled-category alerts. Retain other enabled-category alerts and their read state. Do not alter tasks, deadlines, priority, Requires Attention or sync preferences. On reenable, resume normal eligible current/future reminders according to current batch and dedup policy, respecting user Clear all suppression; no duplicate alert or historical replay. Inactivation can be implemented safely via existing logical state rather than permanent history deletion. Distinguish disabled-category suppression from explicit Clear all; do not re-show stale alerts merely because browser refreshed. Verify independent Off/On transitions, both Off, concurrent 9 AM reset, settings persistence and unread counts, including active task changes.

### 3.3 Settings panel — D10, D15, D16, D17 and L09

Approved revised hierarchy, theme-adapted exact wording:

```text
Settings                                                      ×
┌──────────────────────────────────────────────────────────────┐
│ [user icon] Connected Account                                │
│             actual Outlook account email                     │
│             ● Outlook Connected                              │
└──────────────────────────────────────────────────────────────┘
────────────────────────────────────────────────────────────────
Automatic synchronization
[ Every 5 minutes                                            ▾ ]
Automatically check Outlook for new emails.
────────────────────────────────────────────────────────────────
Reminders
Deadline reminders                                        [ on ]
Notifications for upcoming deadlines.
Overdue reminders                                         [ on ]
Notifications for overdue tasks.
────────────────────────────────────────────────────────────────
Appearance
[ ☀ Light         | ☾ Dark            | ▣ System              ]
────────────────────────────────────────────────────────────────
[sign out icon] Sign out
```

Remove separate Synchronization heading. Keep other headings and existing dropdown with Off, Every 5/10/15/30/60 minutes. Account card in both themes with clearly visible surface and border, rounded corners, actual address/connection indicator. User icon on muted surface. Labels+helper left, toggles aligned right, correct switch hit targets. Light/Dark/System true segmented control with icons; preserve existing selected appearance; no accidental switches. Use standard footer Sign out (bottommost, below Appearance, divider, icon, tasteful red text/neutral surface, full-width accessible hit target). Never place sign out inside account card or header. Settings floats over dashboard, no layout shift, readable scroll if necessary, click once to open/toggle/close. No Save button. Only authenticated user can read/change settings.

**D17 preference policy:** Persistent per authorized account, not a browser-only state. New account/missing preference values default to 5-minute auto-sync, deadline reminders On, overdue reminders On; System appearance default. Explicit saved Off must remain Off across startup, browser rerun, sign-in/out and backend restart. Do not reset values merely because default differs. Inspect actual storage, default/init code, API DTO defaults and UI state hydration, scheduler settings/effective state. If test fixtures or startup overrides are causing improper defaults, correct actual source defect and remove test-only overrides from normal launch; never replace intentionally saved real values. If already saved Off, report evidence and let user enable via settings (no unauthorized real DB update). Settings updates persist immediately; manual sync available even when auto Off; backend schedule reacts without duplicate jobs; retain 15-min eligible retry and actual diagnostic status. See D04 when reminder preferences change.

## 4. L01–L10 — Microsoft authentication and application sessions

### L01 Login design — locked visual contract

Unauthenticated users see ONLY a minimal centered login page — no sidebar, tasks, email address, connection status, bell, gear, dashboard metrics or account-specific information. Design must match the approved preview:

```text
             [ email envelope + checkmark icon ]
                            EmailOps
                 Automated email-to-task management

                 [ Microsoft logo  Sign in with Microsoft ]
           Sign in with your Microsoft account to access your workspace.
```

The last line is small readable supporting text BELOW the sign-in button, not above. One EmailOps heading, no “Welcome to EmailOps”, no “Secure Microsoft authentication”, no extra footers/registration/forms, illustrations, gradient or duplicate title. Center horizontally and vertically (adapt to available viewport); use approved palettes, white or charcoal card with subtle neutral border and 16px rounding, width ~410–440px max, responsive padding ~36–40px, brand 30–32px bold, tagline ~14px, button full width ~48–52px high with four-color Microsoft mark and clearly legible “Sign in with Microsoft”, neutral outlined surface, helper ~12–13px. Envelope/checkmark icon in subdued blue tile ~64px, consistent EmailOps branding. Exact sizes are approved design guidance, not reason to clip. Clean hover/focus, keyboard accessible and responsive, minimal loading feedback to prevent duplicate initiation; clear safe auth error when needed, no permanent extra status copy. 

Login appearance default **System**, respect actual OS/browser preferred scheme (often Dark for user). No extra theme picker required on login page. Upon authorized login, restore user's saved dashboard appearance. Default preferences for new account System. Dark login/dialog contrast is mandatory (text white/legible near-white on dark surfaces); no black-on-dark, unreadable native controls, blue-dominated theme. Check actual rendered login in both system colors.

### L02 Secure Microsoft sign-in

Use Microsoft identity for application sign-in and reuse compatible existing Microsoft/MSAL infrastructure where possible. No local username/password, registration, forgot password, forced password entry, manual credential entry/collection by EmailOps or Codex. Clicking button opens official Microsoft authentication/consent as appropriate, account selection, MFA if Microsoft requires. On success verified authorized account opens existing Dashboard. When already signed into Microsoft, provider may skip credential entry; **EmailOps sign-out must still require a new deliberate sign-in action**, not silently log back in from Microsoft cache.

Before implementation inspect installed version of MSAL/Streamlit/FastAPI, current app registration/client type and authority/account type (personal Microsoft accounts/Hotmail supported), existing encrypted token cache, local API service credential, current app identity and redirect settings. Use supported maintained Microsoft/MSAL OpenID Connect/authorization-code flow with PKCE where appropriate, secure server-side authorization response handling, registered exact redirect URI, short-lived one-time OAuth state and nonce bound to initiating browser, callback replay protection, validate identity token signature using trusted issuer discovery/keys, appropriate issuer/audience/expiry/nonce and token/account binding as supported by the actual provider. Use the library's validated flow; never trust unsigned decoded JWT, caller-supplied display name/email/Graph ID, arbitrary bearer token or cached Outlook auth alone. No ROPC, passwords, browser-side client secrets or embedded imitation of Microsoft login. Avoid unnecessary consent or scope expansion; only existing read-only Graph permission plus minimum identity scopes required for legitimate login. Token responses remain server-side; do not expose/log access/refresh/id tokens, codes, state, private user info or secrets in URL/UI/source/logs. Avoid a separate Microsoft login for Graph if already valid linked authorization; if reconnect needed, preserve normal verified reconnect workflow without granting a different account access.

### L03 Identity and single-user isolation

Only the existing authorized workspace account (the user's dedicated Outlook personal account) may use it. Identify account by immutable verified provider identifiers, e.g. appropriate issuer+subject or verified tenant/object/home account/Graph identity mapping for existing registered app. Determine trusted binding to the already connected existing stored mailbox without relying on mutable email/display names. Do not hardcode personal address or name in source/tests (synthetic identities for tests). Bootstrap binding from verified existing account and data safely; if no trustworthy verified mapping exists, stop and require one explicit administrator/user-controlled enrollment mapping before access. Never automatically admit first arbitrary Microsoft sign-in. Existing account data/Graph checkpoint/cache remain intact.

Unauthorized account: deny access, do not create/switch workspace, alter cached mailbox authorization, sync jobs or account mapping, expose data or disclose authorized address to anonymous visitor. Friendly message: “This Microsoft account is not authorized to access this EmailOps workspace.” Return to login; permit intentional authorized sign-in again. Verify Microsoft identity and Graph mailbox identity correspond; mismatched reconnect or second account cannot replace active token cache or gain existing data. Stage token cache/authorization updates until binding passes. No team/multi-user expansion, but scope all data/action access to authenticated authorized account by server-owned identity.

### L04 Backend session architecture (delegated implementation decision)

Recommended minimal architecture is a backend-owned authentication/session boundary, keeping FastAPI local and Streamlit UI as existing client. Choose the concrete supported integration after inspection; no broad rewrite, additional public service or reverse proxy unless demonstrably required and approved. Use one canonical loopback host consistently across login callback, dashboard and API, matching the actual Microsoft registration. A safe pattern is backend-managed Microsoft sign-in callback issuing a browser-bound opaque application session, with Streamlit validating it and attaching an appropriate verified per-user session credential through the existing loopback API client. Implement real supported cookie/session exchange with installed Streamlit version (including session changes and WebSocket/rerun behavior); no fake login flags. Retain separate DPAPI service protection as appropriate, but it must not create a bypass around app-session authorization for interactive data/actions. A server-to-server request must prove the current verified browser's application session, not merely the globally available service key. Scheduler/internal jobs remain distinct trusted in-process paths (L08).

Use well-reviewed framework/library primitives, strong cryptographically random opaque session IDs, protected server-side session state and revocation, rotate identifiers upon login, strict expiration and atomic invalidation, protect persistent session store at rest using appropriate access control, prefer hashed bearer IDs where possible. Store only minimum identity/session metadata. Persist safely across backend/laptop restart within lifetime without extra complexity; reuse appropriate current local storage or narrowly scoped session store. Do not invent a database schema change unless necessary. If required, design minimal migration, test in disposable DB, document data-preserving rollback, request separate approval BEFORE real migration. .env/config templates may be updated with nonsecret instructions; do not write user's real config or secrets without separate approval. Use existing local encryption/OS facilities where appropriate.

Session cookie: unique name, HttpOnly, explicit suitable SameSite and host-only/narrow scope; use Secure over HTTPS and verify actual browser's localhost behavior. Loopback development is the only approved HTTP context if necessary and supported; document local-only limitation and how chosen transport/cookie/state protections work. Never disable TLS/cert validation, expose API to LAN, accept arbitrary CORS/origins or make insecure public cookie exceptions. Cookies on the same host may be sent to more than one port, so do not assume port separation is authentication or cookie isolation. Protect callback/login/logout and data mutations from CSRF, validate expected origin/host/redirect, reject open redirects, session fixation, replay, untrusted client headers and unsafe cross-origin requests. Set appropriate cache/no-store for sensitive responses, avoid leaking credentials in access logs, query parameters, localStorage or UI component messages. Enforce authorization before exposing any cached task/notification/private payload, including Streamlit reruns, reconnect and deep links.

IMPORTANT: Streamlit-native st.login/st.user/st.logout alone is not sufficient to guarantee approved app-level expiry, server-side revocation, independent Outlook/scheduler login or EmailOps-only sign-out. Inspect actual pinned version and documentation; standard provider logout may log the user out of Microsoft, and identity cookies/open tabs have their own lifetime. Do not use provider logout if it violates L07. A framework-supported secure flow that meets all requirements is permitted. If only insecure/incompatible implementation is possible without a larger architecture or external registration change, report precise limitation and request approval; never fake session protection to complete UI.

Official references for verification (use version-appropriate docs; actual repo/current registration decide exact mechanism):
- Microsoft authorization code flow: https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow
- Microsoft redirect URI restrictions: https://learn.microsoft.com/en-us/entra/identity-platform/reply-url
- Streamlit authentication/cookie behavior: https://docs.streamlit.io/develop/concepts/connections/authentication
- Streamlit logout: https://docs.streamlit.io/develop/api-reference/user/st.logout
- OWASP session management: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html

### L05 Session duration and persistence — locked

- After successful login: 24 hours of genuine user inactivity OR maximum 7 days from session creation, whichever first. Use server-side clock and store last actual authenticated user activity. Browser refresh/navigation and genuine user action refresh idle timestamp when appropriate; passive dashboard polling, auto-sync, reminder jobs and stale tabs must not indefinitely extend it. Absolute lifetime never extends from activity. Test boundary times with fake clock, no real waiting.
- Remain logged in through refresh, navigation, browser close/reopen and app/laptop restart only while valid authenticated session persists. If expired or revoked, deny protected data/actions, clear private UI state and return to login with concise safe feedback. No automatic renewal from stored Microsoft access token that silently bypasses logout; intentional login button required.
- Token expiration and application session expiry are separate. Handle Graph token refresh with existing auth infrastructure; if renewal impossible, show correct Reconnect Outlook for already authenticated workspace; do not let API unwrap direct account data to unauthenticated clients. If verified app identity/binding no longer valid, deny app session. Do not claim security beyond actual local OS trust boundary: user/admin who controls local Windows files/DB/processes can access them outside browser; goal is meaningful dashboard/API authentication and account isolation, not defense from a compromised host.

### L06 Protect all interactive routes and operations

Guard dashboard rendering BEFORE requesting private data, all pages/routes/deep links including error/fallback, all data-bearing API endpoints (tasks, email metadata/links, counts, review transitions, edit, completion/discard/reopen/restore, settings/preferences, notifications and read/clear, sync status and manual trigger, account status/reconnect). Unknown/missing/forged/expired/revoked/wrong-account session fails closed, no side effects or private response; proper 401/403 as appropriate. Any unauthenticated endpoints must be narrowly scoped public login start/callback, minimal health, session status with no identity/private data, static assets only; enumerate actual routes and intended guards. No bypass by directly calling API with old DPAPI key alone, forged browser cookie, supplied account ID, unguarded alternate route, cached data, developer/test mode or switching tabs. Do not disable XSRF/CORS safeguards. Auth test fixtures use explicitly isolated injection, never an enabled production bypass. Keep backend service credential out of browser; shared caches must never leak across sessions. Existing approved local CLI behavior remains under local OS trust and verified Graph authorization, not an exposed unauthenticated HTTP path.

### L07 Sign out confirmation and result

Settings bottommost Sign out footer as Section 3.3. Clicking opens professional theme-adapted confirmation modal containing ONLY:

```text
Are you sure you want to sign out?

                                           [ No ] [ Yes ]
```

Exact buttons “No” and “Yes”, no “Yes, sign out”, extra title or description. Neutral No, normal primary blue Yes (not destructive red). Readable in Dark, Light, keyboard/focus supported. No leaves session, page, panels and settings intact (dismiss confirmation); Yes invalidates EmailOps session at backend, revokes that login/session across tabs sharing it, clears browser cookie/session/user-derived caches and active editors/panels, returns to login. Verify denied replay of old session/cookie after logout even with browser Back, refresh, direct API and already open tabs; active tab must clear immediately, stale open tabs are denied on next authorization/data action and promptly return to login, not serve cached private data indefinitely. Do not claim to erase screenshots or data previously seen by a browser. No success page or extra banner needed. Logout must be a protected state-changing operation, not an unprotected GET. **EmailOps-only logout**, no Microsoft provider end-session/logout, no deletion of MSAL Graph cache or alteration of account, no revocation of Outlook grant, no reset of tasks/preferences or schedule. A new deliberate sign-in after logout reopens Dashboard; another account remains denied.

### L08 Background operation independent of dashboard sessions

Auto sync, extraction, eligible retries, dynamic priority updates and in-app reminder generation continue while backend is running, according to stored account preferences and valid existing Outlook authorization/real-extraction gate, even when no dashboard session exists or session expires. User explicitly approved this. Log out does not stop scheduler, clear Graph tokens, force sync or change settings. Auto-sync Off stops automatic sync, not manual sync for an authenticated user; preserve existing eligible-retry policy and reconcile settings as originally approved. If backend/laptop stops, no background processing. If authorization expires/revoked, stop actual mailbox access safely and handle reconnect for authorized user; no auto-switch to a different account. Ensure internal jobs use verified mailbox scope, shared lease and existing auth/privilege boundary, not a public bypass. No duplicate scheduler jobs on OAuth flow, session refresh or re-login. Keep existing private logs and sync status diagnostics.

### L09 Sign-in navigation and settings integration

After successful sign-in, open existing Dashboard (not a new onboarding page or previous protected deep link). Preserve all stored tasks, preferences, sync/notification state and existing appearance. No data rewrite/reprocess triggered solely by login. If stored Outlook gate disabled/expired, retain existing honest state; successful login is not itself proof Outlook online. Only intentional authenticated synchronization follows current runtime. Settings adds final Sign out button as described; connected account reflects authorized actual account and Outlook status without conflating app login with mailbox access. If Cancel or Microsoft failure, remain login with concise safe message/retry. Prevent repeat-click duplicate login or session issuance; allow user retry after bounded failure. No duplicate provider consent or repeated user prompts if existing valid session.

### L10 Technical setup and manual acceptance

If current MSAL/registration does not support the approved browser callback/identity flow, identify exact app registration, account type (personal Microsoft), platform/redirect, allowed minimal scopes and local setup required; provide user-friendly step-by-step manual instructions using Windows CMD for local commands, safe placeholders and documentation. Do not silently create or modify Entra app, broaden permissions, create client secret, configure live redirect/credentials, use insecure workaround or request password/token. Any secret/value supplied by user should remain local outside Git and logs. New config must fail closed with actionable minimal configuration message; no fallback to unauthenticated dashboard. If user approval is required, stop only affected gate and complete safe parts. Do not claim live login complete without authorized user test. Keep launch as simple as current two CMD processes with same local addresses if compatible; if a canonical host change is necessary, clearly document actual exact URL/commands and rationale, avoid arbitrary host aliases.

## 5. Verification — one consolidated acceptance cycle

### P1/P2 focused checks

Use existing regression harness, actual applicable source, disposable MySQL, fake clock, and synthetic provider responses. Pin/reuse working dependencies; change only if justified and proven compatible. Keep extraction regression coverage, including the previously successful same-name/missing-label, no-greeting direct request, numbered/bulleted list plus clearly other-person assignment, unresolved conditional, EOD, same subject/replay, deadlines/priority and safe provider diagnostics. Do not edit extraction logic to make tests pass. Reproduce and test D08 each transition, D09 combinations/count/order, D04 preferences and concurrency/re-enable, D17 initial/missing vs deliberately saved Off and persistence, D02 overlays at least repeated deterministic sequences while reruns occur. No test-only hacks in production.

### P3 actual end-to-end security and functional gate

1. Run complete permanent regression suite with guarded disposable MySQL, report real counts, failures/skips/warnings/deselections and timings compared to 642 reported baseline (do not present older count as fresh evidence). Run dependency, compile/import, `git diff --check`, targeted source/security/credential checks; isolated Alembic current/head/check, actual DB read-only identity/revision and integrity checks before/after implementation. If schema unchanged, avoid unnecessary repeat historical migration rehearsal beyond P0. If added migration, test upgrades and data preservation only in disposable DB until approved. No live app data changed by tests.
2. With existing real local FastAPI and Streamlit processes + existing Edge/Playwright harness, exercise fake Microsoft sign-in through actual handler/session integration, protected dashboard and API. Fixtures genuinely model callback/account errors and session validation; do not mock away the security guard that needs proof. Test unauthorized/missing, malformed/forged, wrong account, expired (idle vs absolute), logout/replay, invalid state/nonce/callback replay, CSRF/origin/host/redirect, session fixation, invalid/wrong-audience/expired identity response, scoped cross-account access, legacy service-key-only attempts, failed login/reconnect/account mismatch and duplicate login. Include secure persistent session across restart/browser refresh, activity vs poll expiry, new login requiring deliberate action, multi-tab logout/back/deep link/cache and session revocation. Verify real Graph and Gemini NOT contacted; test fake tokens not accepted outside test environment. Server auth controls prove protection even without UI. Verify scheduler remains enabled/Off as saved after logout, active generation without browser session with fake providers, no duplicate schedule and no token cache deletion or settings reset. Preserve existing CLI, Graph authorization and real-email gate. Document what was not possible to verify on actual registration.
3. Verify the complete actual dashboard lifecycle: correct counts and Requires Attention, My Tasks filtering/sorting/search, confirmation/review return, edit/cancel/save, details, done/discard/reopen/restore and D08 collapse; Outlook link; notification navigation/exact task, unread read-one/read-all/clear and preference-Off behavior; Settings defaults/hydration/persistence, overlays and sync status/rotation. Check normal connected and auth/reconnect/error states. No fake sample data in normal runtime.

### P3 visual acceptance evidence (not merely screenshots of CSS)

Use existing isolated browser tests and inspect settled actual rendered UI with synthetic fixtures. Exercise both themes and System changes; normal 1366–1440px and ~1000px, keyboard/controls, long titles and multiple notifications. Compare to Section 3/4 reference hierarchy, manually inspect screenshots (no faded rerun frames or incorrect theme labels):
- Unauthenticated login Light and Dark (clean layout and contrast).
- Successful authenticated dashboard, brand/header/sidebar expanded/collapsed, both themes; visible sidebar icon. My Tasks with entered search text, deadline/priority selections, sorting dropdown open/closed; visible labels and correct layout.
- Cards, detail expanded, inline edit, transition back collapsed, completed/discarded/review sections and empty states. Discard and sign-out confirmation dialogs in Dark and Light.
- Settings both themes with Connected Account card visibly bounded, reminder controls and descriptions, no redundant heading, Appearance segmented control, bottom Sign out.
- Notifications both themes with long titles, at least two alerts, unread count + Mark all as read same row, individual Mark as read below title/date and independent, Clear all right and empty panel/badge gone after both Off. Verify no overlap/cropping or accidental repeated clicks even during updates.
- Test actual contrast by inspection and computed styles for known high-risk native components/modal portals and essential controls. Do not call visual acceptance complete solely from API/browser assertions. Correct observed discrepancies within approved scope. If framework constraint remains, show precise evidence and request approval for alternative rather than claiming exact reproduction. Keep screenshot output compact, sanitized, synthetic only (small contact sheets/ZIP). No public tunnel or live private screenshot upload.

### P4 concise handover and user acceptance

Update existing README, recovery/final plan, progress, handover and verification matrix with latest truth. Reconcile obsolete statements (e.g. pre-migration DB revision, prior unchanged reminders after Off, Clear all confirmation, old sign-out placement). Preserve historical sections explicitly identified as history. Map every D01–D17 and L01–L10 to actual evidence; report limitations, assumptions, architecture decisions (storage/session/identity mapping), unresolved setup requirements, checkpoint and exact source/DB restoration policy/commands. No unnecessary docs.

Provide one concise consolidated report:
- Verified pre-change checkpoint and DB backup paths, restored-copy hash/schema checks; actual Git status, schema head and whether any real migration/config step remains.
- Dashboard changes, authentication architecture and security verification results, visual evidence location, actual final regression and focused results; explicit outstanding risk/failed/intermittent tests, no overstated “all fixed”. Do not fabricate live acceptance.
- Confirm extraction changes none (or report blocker before changing it), model/Graph/extraction gate/cache preserved, no live requests in automated verification, existing data/preferences preserved, no actual DB changes except authorized backup/read-only checks. Normal user runtime is permitted provider use.
- Provide exact simple **Windows CMD** normal launch (use actual verified repository and canonical host): current baseline commands start API and Streamlit in separate windows. For example, if compatible:
```cmd
cd /d C:\Users\varun.mehta\Desktop\EmailOps && start "EmailOps Backend" cmd /k ".venv\Scripts\python.exe -B -m app.api_server" && start "EmailOps Dashboard" cmd /k ".venv\Scripts\python.exe -B -m streamlit run dashboard.py"
```
Stop old verified processes with Ctrl+C first; note actual expected URL (usually local port 8501, canonical host used for callback must match), any required approved setup, and how to stop. Do not use PowerShell. Avoid requiring Codex for each launch.
- Give user short manual acceptance: open normal login System/Dark, sign in with actual authorized Outlook identity, check Dashboard and existing records/preferences; check saved settings and visual D01–D17/D10/D16, sign-out No then Yes, back/refresh and sign in again, auto-sync according to saved settings after logout. Test one fresh basic personal request due tomorrow, one mixed-assignment bullet email (two personal tasks, third excluded) and one unresolved conditional or standalone EOD if needed for existing extraction preservation. Expected dates anchored to actual receipt date; user chooses test timing. Confirm individual deadlines/priorities and no duplicate creation. No automatic live provider calls or real reprocessing in Codex. A live failure must be logged as a blocker, not grounds to blindly repeat tests/model tuning. Explicit user approval needed if actual auth configuration or migration is required.
- Proposed professional descriptive commit message e.g. `Secure dashboard access and refine task management experience`; no commit/push performed. Wait for user approval of verification, commit, push, formal Phase 3 closure. No Phase 4 before closure.

Mandatory final-project carry-forwards in this and every subsequent handover:
1. **Extensive offline accuracy review at full project completion (mandatory):** complex/threaded/multi-recipient scope, ownership, deadlines, conditions, historical conflicting reference labels, known complex deadline regressions and evaluator limitations. Actual improvements only when demonstrated needed and approved. Preserve current simple-email live accuracy, working system and safety. No broad model tuning/fallback or historical reprocessing now.
2. **Complete local/Git-tracked/GitHub/history audit and cleanup at full project completion (mandatory):** AGENTS.md, unnecessary docs, temporary scripts/development files and repository/history; cleanup only after separate explicit approval. Do not do it now or remove checkpoints.

**Begin P0. Continue P1–P4 automatically under the specified approval/stop/resume policy. The user is approving implementation of the documented design, NOT formal Phase 3 acceptance or GitHub actions.**
