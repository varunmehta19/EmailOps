# EmailOps — Phase 3 recovery and final acceptance
## Consolidated implementation assignment | Existing Tasks 111–135

**To Codex:** This is an authorized, single recovery cycle on the existing EmailOps implementation, not a new implementation of Phase 3 and not a request for another plan. Correct the demonstrated extraction, task-management, notification and dashboard defects below. Work sequentially through recovery checkpoints R1–R5 without waiting for routine approvals. Maintain durable progress and stop at user acceptance. **Reliable basic email-to-task extraction is the first and most important gate.** No cosmetic success or test count can substitute for that.

## 1. Starting context and scope

- Local repository: `C:\Users\varun.mehta\Desktop\EmailOps`; GitHub `varunmehta19/EmailOps`, branch `main`. Windows CMD, VS Code, existing `.venv`, Python, MySQL, SQLAlchemy, Alembic, FastAPI, Streamlit, APScheduler. Retain the existing stack.
- Phase 1 and Phase 2 are closed; use the actual accepted Phase 2 extraction implementation at `a3288fec8f63204510d9510b45f644631ceda552` (implementation) and `9dce8ca986ba542468ead2c0a68d93a3b20dff2c` (documentation closure) as historical references. Task 110 integration/Phase 3 starting checkpoint was reported as `ba91d50e86aa47ab9ebf8858386c206d835e881c`. Verify actual references and worktree. Do not switch branches or roll back the working tree to compare them.
- Tasks 111–135 were implemented locally, including previous corrective cycles. The latest reported permanent suite passed 606 tests; this is historical evidence, not current proof of acceptance. Actual database was successfully migrated to `e9d1b67a20c4`, with no drift, after verified backup/restore and data preservation. Do not remigrate, downgrade, reset, purge or restore the actual database. Verify actual state read-only. Preserve the backup. Existing Phase 3 changes, live test records and user preferences must not be lost.
- Live acceptance failed: four simple personal emails entered Needs Review; “today EOD” was shown as unclear; one multiple-task email returned HTTP 200 but invalid extraction output and created no tasks. The dashboard works but visual conformity and notifications are unsatisfactory. The exact technical causes are not yet established.
- Read applicable AGENTS.md, README, current `docs/PHASE_3_IMPLEMENTATION_PLAN.md`, `docs/PHASE_3_PROGRESS.md`, `docs/PHASE_3_HANDOVER.md`, `docs/PHASE_3_VERIFICATION.md`, migration runbook and relevant Phase 2 documents/code. Prior approved behavior remains binding unless explicitly superseded by this recovery specification. Do not treat the old plan's approval/test cadence or old visual/functional rules as overriding this document.
- Preserve existing working functionality: Graph authentication/encrypted cache, initial/incremental sync, pagination, checkpoints, bounded retries and recovery, preprocessing, data persistence, deterministic deadline/priority validation, account-scoped deduplication and reconciliation, original Outlook links, lifecycle, edits, reminders, local API authentication and scheduling. Preserve approved email-deletion safeguards. No new manual task creation, team dashboard, permanent task deletion, calendar integration or cloud deployment.
- Default model remains `gemini-3.5-flash-lite`; Gemini 3.8 Flash and Configuration C are experimental alternatives, not the runtime default. No model switch/fallback, broad prompt retuning, new benchmark campaign or unrelated architecture changes. Evidence-based narrowly scoped prompt/schema/validation corrections required for the demonstrated defects are allowed; document them and retain historical fixtures/labels.
- The user has a dedicated personal Outlook test account and explicitly wants normal use without temporary one-message or subject allowlists, manual-sync blocking, special message-ID requirements or forced auto-sync-off inspection mode. **Do not reintroduce those temporary restrictions.** Preserve the existing real-email extraction opt-in (Task 110 `ENABLE_REAL_EMAIL_EXTRACTION`, if verified), account/context authorization, synthetic SHA-256 checks, request pacing, timeout, bounded retries, sanitized logs, loopback API protection and all other security boundaries. Do not change .env, expose credentials, send notes/raw private material to third parties beyond already-authorized normal extraction, open a public tunnel, or weaken safeguards. The user's normal enabled runtime is distinct from development/test execution. Automated development tests use synthetic messages, fake providers and isolated MySQL, never live providers. The user will perform the final live email test with normal synchronization. Do not require individual message IDs or additional ad hoc isolation for that manual test.
- No commits, pushes, stashing/reset/clean, history changes, destructive DB work, bulk file cleanup or Phase 4. Preserve existing uncommitted/user work. Professional descriptive commit messages only, proposed at handover, not executed.

## 2. Recovery workflow and efficiency

This supersedes the old full-suite-before-and-after-every-task requirement. The purpose is to avoid burning the user's allowance on repeated audits.

1. **R1 — Diagnose and recover extraction reliability.** Inspect the actual relevant changes from accepted Phase 2/Task 110 to current Phase 3; reproduce failures with representative synthetic fixtures through the actual integrated processing path. Fix verified root causes using minimal coherent changes; run focused tests for affected paths.
2. **R2 — Functional recovery.** Correct routing/lifecycle, attention logic, notification state/navigation and settings as specified; run focused permanent tests.
3. **R3 — Visual recovery.** Implement the approved layout and styling specification below, using existing Streamlit/FastAPI boundaries. Test actual rendered controls, overlays, and themes; correct visible discrepancies.
4. **R4 — Consolidated verification.** Run the full permanent suite, including isolated MySQL integrations, and the actual local API + Streamlit browser acceptance workflow with fakes. Run dependency, syntax/import, diff, migration/no-drift and targeted security checks once. Repair genuine failures and rerun affected verification; if the final tested code changes, rerun the relevant final gate. Do not repeat entire historical audits or full suites after each minor tweak. Record real results without hiding skips, warnings or failures.
5. **R5 — Review-ready handover.** Provide one concise report; leave a normal local application available for the user's manual acceptance test when feasible. If launch would contact a provider, have the user start the normal runtime instead; give exact verified CMD startup commands and a simple way to stop it. Never run a live extraction benchmark as an autonomous test. No formal closure or Git actions.

Before modifying code: verify current Git HEAD/branch/diff, DB revision (read-only), test isolation and prerequisite state. Reuse available 606-test evidence and run focused pre-change reproductions; a fresh full baseline run is not mandatory unless necessary to distinguish a regression. Investigate actual affected components, not every line of the repository. Do not repeat historical backup/rehearsal/migration checks when the schema is unchanged.

Persist this entire document as `docs/PHASE_3_RECOVERY_PLAN.md` (one authoritative recovery supplement; preserve previous plan/history). Add R1–R5 status, issue-level evidence, last verified checkpoint and exact next step to the existing `docs/PHASE_3_PROGRESS.md`. Write BEFORE potentially interrupted actions and AFTER each logical checkpoint; include relevant changed files, commands, result counts, assumptions, blockers and pending work. Preserve prior checkpoint history. Keep source changes on disk. Use safe atomic writes where practical. Do not store secrets, raw model responses containing private content, or email bodies.

**Resume:** After session limit, connection loss or interruption, read the saved recovery plan and journal, compare actual Git diff and files, check process/DB state, verify last genuinely completed checkpoint, then resume the exact unfinished substep. Never restart R1 or previous tasks merely because the session restarted. Recheck any uncertain interrupted operation; do not duplicate migrations, sync jobs or external calls. Do not claim automatic restart of a terminated host.

Routine backend implementation choices are delegated; record meaningful decisions. Stop only when blocked by a material unresolved defect, required unapproved architecture/model/security change, unsafe/conflicting worktree state, actual database schema/data operation beyond approval, external live testing, or a genuine dependency/environment issue. If a visual reference cannot be faithfully implemented in the current framework without material architectural deviation, report the precise limitation rather than silently substituting a design. Continue safe independent work where possible, but never label blocked requirements verified. No routine checkpoint-by-checkpoint permission requests.

## 3. Critical extraction recovery (F01, F02 and invalid JSON)

### F01 — Ownership and correct task routing

Reproduce these user-reported examples. Use synthetic mailbox identities with the same display name for distinct sender and recipient addresses; do not hardcode the user's actual name or addresses in production code. A synthetic receipt of 16 December 2026 IST allows deterministic expected results:

| Case | Subject and body (line breaks indicated by /) | Expected |
|---|---|---|
| A | Weekly Performance Report / Hi Varun, / Please prepare and submit the weekly performance report by 17 December 2026. / Thanks. | One self task, My Tasks; 17 Dec, High, Upcoming |
| B | Sales Report / Hi Varun, / Please send the sales report by tomorrow. / Thanks. | One self task, My Tasks; 17 Dec, High, Upcoming |
| C | Meeting Minutes / Hi Varun, hope you are well. / Please send the minutes by today EOD. / Thanks. | One self task, My Tasks; 16 Dec, High, Due Today |
| D | No subject / Hi, how are you? / Varun, please send the Q3 report by tomorrow. / Thanks. | One self task, My Tasks; 17 Dec, High, Upcoming |
| E | Report / Hi Varun, hope you are well. / Varun, please send the report by tomorrow. / Thank you. | One self task, My Tasks; 17 Dec, High, Upcoming |

A–D reproduced the ownership defect during actual user testing. E was manually confirmed and exposed attention-list behavior. The live review reason was “Connected mailbox ownership could not be confirmed.” Sender and connected recipient are distinct accounts but share display name Varun Mehta. This is a suspected cause, **not a proven technical diagnosis**.

Trace the actual Graph identity/recipient metadata, cleaned content (including greeting, instructions, lack of subject), context construction, Gemini output contract/parsing, deterministic ownership/grounding rules and final task persistence/routing. Compare with Phase 2 and the Task 110 integrated path. Establish where the incorrect ownership is introduced, including whether provider output or subsequent local validation is responsible. Phase 2's synthetic successes are not proof of equivalent live identity behavior: use representative integrated reproduction.

Requirements:
- Identify the connected user using verified account identity and email addresses/recipient roles, not display-name uniqueness. Distinct sender and recipient sharing a name must not automatically be treated as one identity or cause uncertainty.
- Clear, unconditional instructions to the connected recipient (“Hi Varun”, “Hello Varun”, “Dear Varun” + direct request; “Varun, please ...”) are personal tasks even if sender has the same name. Use contextual address and recipient-role evidence; no blanket name-match, recipient-only, or greeting-only rule that turns another person's obligation into a personal task. Do not assume every To/CC recipient owns every action.
- Clear actions solely assigned to another person: exclude. A collaborator is not necessarily an owner. Shared actions that clearly include this user: eligible. Plausibly personal but genuinely uncertain assignment or unresolved conditional obligation: Needs Review. Non-actionable mail: no task. Ambiguous deadline alone must not route to Needs Review.
- Independently actionable duties produce separate tasks (e.g. “Hi Varun, please send the Q3 report and coordinate with Rahul for the presentation” = two self tasks). A different recipient's explicit assignment is excluded. Preserve evidence grounding, conditional handling, schema validation, provenance, multiple-task atomic persistence and all dedup/account boundaries. Preserve no-subject handling.
- Test same-name vs distinct-name senders, direct vs CC-only and multiple recipients, greeting followed by explicit third-party responsibility, explicit name assignment without greeting, unrelated names in narrative, collaborator vs owner, non-actionable mail, conditional tasks, multiple duties and no subject. Run the relevant existing Phase 2 fixtures and integrated Phase 3 regression tests. Tests must exercise final routing and persisted task values, not just prompt wording or artificially perfect provider output. Use realistic synthetic provider outcomes and separate cases for model misclassification/local validation. Report what is and is not proven without a live provider.
- Fix the actual root cause; no broad hardcoded regex bypass, blindly accepting all tasks, disabling evidence checks, or merely changing the review message. Existing manually edited/confirmed/closed tasks and stored extraction state must not be silently overwritten. Do not reset/reprocess all historical mail to hide prior failures. If reprocessing old failures is desired later, obtain separate approval.

### F02 — Deadline and EOD interpretation

“By EOD” and “by end of day” mean the end of the email's received day (IST for the user's current environment), not the date on which extraction happens after a delay. “By today EOD” is the same. “By tomorrow EOD” = next day. “Friday EOD” or a specified date + EOD retain that explicit date, using the existing deterministic weekday/date semantics. Do not mistake the time qualifier EOD for ambiguity or omit the date. Do not invent an arbitrary exact hour/minute when the application uses date-only deadlines.

Verify standalone EOD/end of day, today EOD, tomorrow EOD, explicit weekday/date EOD, capitalization, delayed processing and IST date boundaries. When received today and currently today: Due Today, automatic High, Requires Attention, reminder eligibility if confirmed. A delayed older EOD may be overdue. Preserve reliable email-local receipt date for relative extraction anchors; use existing IST current-day dynamic classification, not processing-time drift. Preserve exact dates, alternative dates, date ranges (range end is final deadline; earliest date drives the previously approved advance reminder), genuinely unclear deadlines and no-deadline behavior. Alternatives display on one line e.g. “18 December 2026 or 21 December 2026”; earliest for automatic priority and reminders, Potentially Overdue until all candidates pass. Preserve existing manual priority/deadline edits. High: explicit urgency or overdue/today/tomorrow; Normal: ordinary; Low: explicit non-urgency without overriding urgency/deadline.

### Extraction reliability — Project Deliverables invalid JSON incident

Earlier live result: HTTP 200 but output rejected as invalid task extraction JSON; no tasks were saved for Project Deliverables. Intended body:
“Hi Varun, Please complete the following activities: Prepare the project presentation by 21 December 2026. Update the project documentation whenever convenient. This is not urgent. Rahul will handle the budget spreadsheet. Thanks.”
Expected: exactly two personal tasks (Normal dated 21 Dec and Low without deadline at the synthetic receipt above), no Rahul task. Conditional Approval (“If the finance team approves the proposed budget, please prepare the purchase request by 22 December 2026. The approval is still pending.”) correctly entered Needs Review without active reminders and must continue to do so.

Determine whether the invalid output was malformed JSON, schema mismatch, truncation/finish status, SDK extraction issue, or another actual failure using already available sanitized diagnostics; if the original output was not retained, say so. Do not fabricate a cause or resubmit the live email automatically. Reproduce relevant malformed/partial/schema-invalid and valid multi-task outcomes locally. Validate request/response schema compatibility and minimal parsing handling; if an approved bounded recovery/retry path is applicable, preserve its pacing, limits and safe logging, never turn invalid output into success or an empty valid result. No unbounded retries, permissive JSON repair that invents facts, silent partial persistence, automatic fallback, or broad model tuning. An HTTP 200 alone is not a successful extraction. Preserve proper failed/retryable processing state and actionable safe diagnostics. If a specific provider-side uncertainty remains, disclose it and give one user-driven live test; do not claim universal accuracy.

## 4. Functional corrections (R2)

**F03 — Move to Review:** Add an explicit “Move to Review” action for a confirmed pending task (recommended placement: understated secondary action in expanded task details, preserving main action row). It returns the existing task to Needs Review, removes it from pending/attention counts and reminder eligibility, preserves task ID, title, notes, source, deadlines, edits, priority locks and provenance, and allows “This is my task” to confirm again. Use friendly reason for manually returned task, e.g. “You marked this task for review.” No silent ownership reassignment, duplicate task, permanent deletion or changes to closed tasks. Validate API/account scope, idempotence, restore/reopen semantics and UI updates. Preserve existing confirmation/edit/done/discard/reopen/restore behavior.

**F04 — Requires Attention:** The six clickable metrics remain Pending, Due Today, Overdue, Potentially Overdue, High Priority, Needs Review. Categories intentionally overlap; same pending high task can count in Pending and High Priority (and date subsets) but is one DB record. Requires Attention must now include the union of confirmed pending High priority OR Due Today OR Overdue OR Potentially Overdue (new rule supersedes old date-only rule). Include explicit/manual High without deadline. One card per task; exclude review, completed and discarded. Updates immediately on sync, edit, confirmation, review return, done, discard, restore/reopen and date rollover. Other pending tasks are in My Tasks; no Completed/Discarded metrics, no unnecessary chart/total. Existing metric clicks navigate and apply intended filters.

**F05 — Unread badge:** User verified Mark as read leaves count at 1 while Clear all removes badge. Fix source-of-truth/read persistence and UI refresh: 1→0 hides badge immediately; 3→2 on one read; Mark all as read sets badge to zero and preserves visible read items; no stale count on refresh/nav/overlay reopening. Clear all already works; retain behavior. New eligible notifications update unread count. No duplicates/read resets within batch; API and UI agree.

**F06 — Clickable reminders:** Clicking notification title/body (not its independent read/clear controls) marks it read immediately, closes overlay, navigates to My Tasks and locates/highlights the exact associated task by immutable task ID, not title. Clear or temporarily bypass conflicting search/filters to ensure target visibility, preserve sort where practical, scroll to task, briefly highlight it. Keep separate individual Mark as read, Mark all as read and Clear all actions from triggering navigation. Verify equal task titles, filter-hidden target, already-read item, state changes and stale/missing target; gracefully report unavailable task rather than navigating to a wrong task. No task modification by reading a notification.

**F07 — Clear all:** Immediate clearing with NO confirmation dialog, no sidebar confirmation box, no success message. Current read/unread items removed, badge hidden, show approved notification empty state. Tasks/settings unaffected; prevent re-creation of cleared current-batch reminders, next daily batch can generate eligible fresh reminders. This explicitly supersedes prior confirmed-clear requirement.

**F08 — Settings/theme bug:** User reports clicking gear/near it occasionally changes Light→Dark. Investigate hit targets, overlapping positioned controls, event bubbling, reruns and persistence. Settings icon only opens/closes panel, does not change theme. Theme changes only on an intentional Light/Dark/System selection (or system appearance change when System is active). Persist choice across nav, sync, refresh and restart; apply consistently; no accidental changes during reruns, overlays or clicks.

**F09 — Defaults/settings:** New account/initial setup defaults: auto-sync Every 5 minutes, Deadline reminders On, Overdue reminders On; Appearance System unless pre-existing approved preference dictates otherwise. Supported auto-sync options Off, 5, 10, 15, 30, 60 minutes in one dropdown. Independent switches, automatic saving, no Save button. Do not reset existing user preferences, even if Off was deliberately saved; remove test-only runtime overrides, leave normal user control. Preserve manual sync when Off, 15-min eligible retry policy, shared lease, scheduler catch-up, in-app fixed 9:00 AM IST daily reminder/reset, latest-current-batch only, read/clear dedup and date semantics. No new reminder timing, external notifications or repeated live checks.

## 5. Approved visual contract (R3) — Both themes

The following is the consolidated visual reference derived from the user-approved previews and subsequent instructions. Wireframes specify relative positioning and hierarchy, not exact pixel widths. Implement in the actual working dashboard, not a standalone mock/demo. All changes apply to Light, Dark and System (effective Light/Dark). Do not independently redesign, substitute generic Streamlit controls with visibly different layout, or remove existing features. Stable native APIs where suitable; use minimal well-scoped styling/components for faithful controls/overlays. Keep FastAPI as the sole data/service boundary, sanitize all content, avoid fragile global CSS overrides and inaccessible click targets. No frontend rewrite unless separately approved.

### 5.1 Design tokens

Dark palette is expressly approved; use exactly:
| Token | Dark | Light reference (light contrast already near acceptable; targeted refinement) |
|---|---|---|
| App background | #141517 | #F7F8FA |
| Sidebar background | #191B1E | neutral off-white / #F1F5F9 |
| Card/panel surface | #232529 | #FFFFFF |
| Borders/dividers | #36393E | #E2E5E9 |
| Primary text | #F1F3F5 | #18212F |
| Secondary text | #A1A1AA | #64748B (adjust for contrast as needed) |
| Interactive text/accent | #60A5FA | #2563EB |
| Primary blue action background | #2563EB | #2563EB |
| On-primary text | #FFFFFF | #FFFFFF |

Neutral charcoal/graphite, **no navy-blue large surfaces**, no excessive pure-white or pure-black nested boxes. Light is close to acceptable; preserve successful contrast. Restrained accent, status colours: High/Overdue red, Potentially Overdue orange, Due Today amber, Completed/connected green, Discarded grey; in Dark use legible tints (e.g. #F87171, #FB923C, #FBBF24, #4ADE80); retain readable status labels. Use subtle borders, restrained shadow for floating panels only, coherent spacing/radii. Suggested non-binding dimensions for implementation: 4/8/12/16/24px spacing, 8–12px card/control radii, 14px body, 12–13px supporting text, 16–18px section titles, 24px brand/counts, 34–40px icon targets. Adapt fluidly to screen width; no clipping or awkward wrapping. These dimensions/light shade choices are implementation guidance, not user-approved new requirements. Preserve typography/spacing hierarchy in both themes.

Mandatory application-wide contrast: normal text at least 4.5:1 and large text at least 3:1 where applicable; actionable controls/icons discernible against surfaces (target at least 3:1 for essential visual boundaries). Check actual foreground/background, including sidebar toggle expanded/collapsed, placeholder/input text, dropdown menus, filters, counts, buttons, title, helper text, links, badges, icons, overlays, inline edit, empty/loading/error states and hover/focus/selection/disabled presentation. Do not merely set root text colour while native descendants remain unreadable.

### 5.2 Global header and navigation (04.1, V01–V02)

Approved composition on every page:

```text
[sidebar toggle] EmailOps                                  [bell •] [gear]
┌────────────────────────────────────────────────────────────────────────┐
│ ● Outlook Connected                         Last synced          [↻]  │
│   connected.account@example.com             16 Dec 2026, 2:25 PM      │
└────────────────────────────────────────────────────────────────────────┘
```

- EmailOps brand is outside the connection box, top left; toggle beside brand, theme-adaptive (user cannot currently see it in either theme). Notifications and gear above/outside connection box, same row as brand on right. Outlook green dot + label on left inside box; account email immediately below. Last synced/time on right, blue rounded-square refresh icon directly adjacent in SAME horizontal group, never below time or separated by large gap. Compact grouped alignment; use honest actual 12-hour AM/PM IST, no hardcoded date/email/sample data in real UI.
- Keep icon-only reload (accessible Sync now tooltip/label), real click, rotation during sync, no fake success/logs, update last successful timestamp and data when successful, honest minimal failure feedback, no overlapping sync. Real connected/disconnected/reconnect state.
- Collapsible sidebar only Dashboard, My Tasks, Needs Review, Completed, Discarded. No Alerts/Settings page. Appropriate active state. Unified header layout on every page.
- Bell and gear open professional floating overlays anchored to their respective controls. Clicking same icon again, close X or outside anywhere closes; opening one closes other. No white space/layout shift, no separate pages. Ensure click targets do not overlap and real content remains visible.

### 5.3 Dashboard and Requires Attention (04.4, 04.12, 04.16)

Retain six real clickable, balanced metric cards with title and prominent count. Keep existing dashboard structure and meaningful counts, stable spacing, responsive layout. Do not add cards/statistics. Below:
```text
Requires Attention
[actual eligible task cards, no duplicates]
```
Title Case exactly “Requires Attention”, appropriate weight/spacing. Remove automatic chain-link/heading-anchor icons if verified (including other headings); keep functional icons. Approved empty state centered within a neutral surface: small green check-circle, “You're all caught up!”, secondary “No tasks currently require your attention.” No redundant heading, fake tasks or entire active list.

### 5.4 My Tasks search, filters and sort (04.5–04.7)

```text
[search icon  Search by task title, subject or sender...               ]
Deadline  [✓ Due Today] [Upcoming] [Overdue] [Potentially Overdue] [No Deadline]
Priority  [✓ High] [Normal] [Low]                              Clear all
Showing 1 of 1 tasks                     [↕  Deadline first       ▾]
[task cards...]
```
- Preserve live case-insensitive search by title, source subject and sender name. Clear placeholder and search icon. No “Filters”, “Select multiple” or redundant “Sort by”.
- Replace loud solid blue selected boxes with approved subtle rounded pill chips; in Light selected pale blue #EFF6FF, thin #93B4E8 border, #1D4ED8 label and small check; unselected neutral thin border and readable text. Adapt to dark with subtle tinted selection and high-contrast accent/check, not large saturated blue boxes. Maintain existing multi-select logic OR within group, AND across Deadline and Priority, empty=all. Clear all clears groups but keeps separate search/sort, as before.
- Counter is informational “Showing X of Y tasks” (not a filter). Reduce vast gap to sort group; use unobtrusive bidirectional up/down sort icon immediately beside adequately wide dropdown; do not squeeze label or put controls at extreme opposite ends with excessive whitespace. Options Deadline first, Priority first, Task name (A–Z), preserve prior sorting/tie-breakers and demonstrate a case where sorting changes order rather than filtering. Keep narrow layouts readable and complete.

### 5.5 Task cards, edits and closed states (04.8–04.11, 04.20)

Approved active card:
```text
Send the report                                                    [⚑ High]
[calendar] 17 December 2026  Upcoming
[mail] Report                                       Show task details [⌄]
Varun Mehta · 16 December 2026
[Done] [Edit] [Outlook]                                           [Discard]
```
- Preserve existing working card structure, bold title, priority badge upper right, calendar/date/status on same line, mail+actual subject on same line (show neutral fallback if no subject), details toggle on right of subject row, discreet sender name and receipt date. Calendar and mail icons informational only. Task card unified surface, no explicit contrasting black/white subject blocks. Real Outlook action opens original validated link; preserve existing owner/status expanded fields and relevant notes. No sender address, “Source: AI extraction”, raw JSON, evidence or “View sender mail” on ordinary cards. Compact well-aligned actions; don't spread into arbitrary gaps.
- Inline edit remains within card, task title, optional notes, deadline, priority (Automatic/High/Normal/Low), Save Changes, Cancel. Remove the Alternative dates input box. Preserve alternative-date intelligence and persisted candidates, displaying “date or date” on card; if user leaves deadline unchanged, do not silently collapse alternatives. Explicit replacement/clear updates representation according to approved semantics. Validate edits, preserve locks.
- Pending/Review may have priority flag, Completed/Discarded must NOT. Replace with green check + Completed, muted grey archive/status + Discarded respectively. Preserve title, source, original deadline as neutral “Deadline: ...” without urgency colours/badges (Upcoming/Overdue etc.), completed date for Completed. Retain priority internally; safe reopen/restore semantics and recalculation. No strikethrough required. Completed actions Reopen + Outlook; Discarded Restore + Outlook; no extraneous controls.
- Discard confirmation: only exact question **“Are you sure you want to discard this task?”**, Cancel and Discard buttons (neutral cancel, restrained red destructive action). No redundant heading, restoration explanation or extra text. Clean modal/panel, both themes. Discard is recoverable, not permanent deletion.
- Needs Review expanded details: Owner Unconfirmed (or actual appropriate ownership), Status Needs Review. Friendly box with heading “Why review is needed” and specific readable reason, e.g. “It is unclear whether this task is assigned to you.” or “This task depends on a condition that has not been confirmed.” Do NOT show technical “Connected mailbox ownership could not be confirmed” or the redundant extracted email sentence. Preserve evidence internally and distinguish genuine reasons, including manual move to review. Do not hide incorrect routing by changing text.
- When Needs Review, Completed or Discarded is empty: no redundant page heading and ONLY “No tasks here.” in a clean unobtrusive area; sidebar indicates page. Both themes. Do not remove useful headers from non-empty pages solely for this change.

### 5.6 Notification overlay (04.13–04.14, 04.21)

```text
Notifications                                             [×]
1 unread notification                         Mark all as read
──────────────────────────────────────────────────────────────
[calendar-clock]  Send the report                         •
                  Due tomorrow · 17 December 2026
                  Mark as read
──────────────────────────────────────────────────────────────
                                      View all alerts (if >3)
                                                    Clear all
```
- Soft rounded floating surface, generous yet compact inner padding/margins, header with close icon, readable heading, unread count and understated Mark all as read action, divider, neat individually separated reminder rows. Left reminder icon on subdued background, title and metadata under it; unread dot on right, subtle tint for unread, plain readable read items. Dates/time if relevant in 12-hour IST. Clickable title/body as F06; individual Mark as read understated, not huge box. Keep separate hit targets and no layout shift.
- Latest three initially; View all alerts expands within same overlay to scroll ALL current-batch notifications, not another page/history. Clear all footer action immediate as F07. Hide unread badge at zero. Mark read preserves item. On no notifications: Notifications header/close, divider, centered muted bell icon, “No notifications”, “You're all caught up!” only. No unnecessary confirmation/success box.
- Apply F05 counter correctness and actual reminder behavior, retain 9 AM reset and scheduling. Use real API state, never hardcode sample reminders.

### 5.7 Settings overlay — specifically locked design (04.2, 04.3, 04.15)

Reproduce this composition faithfully in both themes:
```text
Settings                                                   [×]
┌─────────────────────────────────────────────────────────────┐
│ [user icon] Connected Account                               │
│             connected.account@example.com                   │
│             ● Outlook Connected                             │
└─────────────────────────────────────────────────────────────┘
Synchronization
Automatic synchronization
[ Every 5 minutes                                           ▾ ]
Automatically check Outlook for new emails.
──────────────────────────────────────────────────────────────
Reminders
Deadline reminders                                      [ on ]
Remind me about upcoming deadlines.
Overdue reminders                                       [ on ]
Remind me about overdue tasks.
──────────────────────────────────────────────────────────────
Appearance
[ ☀ Light         | ☾ Dark           | ▣ System              ]
```
- Professional Settings heading and small close X. Separate bordered Connected Account box with user icon, caption, actual email, green connection status. Do not put naked email at top or vague fonts.
- Clearly spaced Synchronization, Reminders, Appearance headings, dividers and sections. Same labels and short helper copy as approved reference. One dropdown for Automatic synchronization including Off and supported minute intervals. Labels and descriptions on LEFT, corresponding aligned on/off switches on RIGHT, not toggles before labels.
- Appearance is a true visually segmented horizontal control with sun, moon, monitor icons; not a dropdown. Selected segment visually raised/outlined against understated group surface. Only intentional clicks apply. Save preferences automatically; no extra button/“auto sync is on” row. All settings same floating panel, no external view-all settings page. Responsive bounded overlay, no clipping/overlap.
- Exact furniture and hierarchy are locked (do not substitute generic widgets); theme adaptation preserves layout.

### 5.8 Traceability index (avoid duplicate work)

| User instruction | Covered by |
|---|---|
| 04.1 header; 04.2 unintended theme; 04.3 defaults | 5.2, F08, F09 |
| 04.4 attention; 04.5 search; 04.6 filter chips; 04.7 sorting | F04, 5.3, 5.4 |
| 04.8 editing; 04.9 Completed; 04.10 confirmation; 04.11 Discarded | 5.5 |
| 04.12 attention appearance; 04.13 notification design; 04.14 clear | 5.3, 5.6, F07 |
| 04.15 Settings; 04.16 heading anchors; 04.17 Dark; 04.18 contrast | 5.7, 5.3, 5.1 |
| 04.19 empty states; 04.20 reason wording; 04.21 clickable reminders | 5.5, 5.6, F06 |

This index is a navigation aid to the specifications, not a new set of individual implementation or test gates.

## 6. Acceptance gates and user-facing final demonstration

### R4 actual verification, not test-count theatre
- Map F01–F09 and all visual instructions 04.1–04.21 to evidence (the exact sections above consolidate overlapping items). Include invalid JSON in extraction reliability. Preserve existing permanent tests; adjust a legacy expectation only when explicitly superseded here (attention union, no clear confirmation, new UI/route); explain the legitimate contract change. Never skip/weaken tests to conceal a failure. Add focused regression coverage for every proven defect and new behavior, including integrated extraction cases and final DB/UI routing.
- Use isolated MySQL, fake Graph/Gemini, fake clock, real FastAPI and Streamlit with existing browser testing setup. Check actual persisted identity/owner/status/deadlines/tasks for cases A–E plus independent tasks/other-person/conditional/no-action/unclear-date/malformed-response cases. No unnecessary new synthetic benchmark or real API calls. Retain complex/threaded regression coverage; full-project historical accuracy review remains deferred. Do not claim mocks establish live Gemini semantic accuracy.
- Exercise synchronization (rotation/last-success/no duplicate), scheduler, task counts/routing and action transitions including move to review, reminder eligibility/read all/read one/clear/notification navigation to exact task with active filter, settings defaults/persistence, unintended theme switching, filter/sort/search and Outlook link. Verify actual surface and workflow, not just import/HTTP success. Use stable test fixtures: non-empty review/completed/discarded and empty states; active due tomorrow High must appear in Requires Attention exactly once.
- With existing Edge/Playwright or equivalent local browser verification, inspect/render actual dashboard and all five pages, header/sidebar expanded and collapsed, search/filter/sort selected and unselected, active/expanded/inline-edit/review/completed/discarded task cards, discard dialog, notifications (unread/read/view-all/empty) and settings. BOTH Light and Dark; System follows effective theme. Verify at ordinary desktop width (~1366–1440px) and 1000px (no clipping, overlapping icons or controls, sync icon aligned, no invisible text). Capture settled frames after reruns, not faded loading snapshots or “Dark” files that are actually Light. Ensure visual adherence to Section 5, including correct palettes/positions, readable foreground/background and overlays. A passing browser interaction test is not proof of good visuals; inspect screenshots, identify discrepancies, correct them and verify. Provide a compact sanitized pair of screenshot contact sheets or a small ZIP of representative actual rendered screenshots with a visual checklist (use synthetic fixtures only). Do not expose the personal dashboard publicly. Avoid repetitive screenshots/huge logs.
- Run full permanent regression suite including real disposable MySQL integrations at final gate; report tests/failures/skips/deselections/warnings and timing. Run `pip check`, compilation/import checks, `git diff --check`, Alembic heads/current/check on appropriate isolated DB and read-only actual DB revision confirmation, and targeted diff credential/security scan. Preserve row counts/checksums during automated tests; do not print private content. No schema change expected; if one is genuinely required, develop/rehearse only within approved safe scope and stop before altering actual schema for explicit approval. Preserve original backup. Do not duplicate completed migration rehearsal for unchanged schema.
- Report unresolved failures and limitations truthfully. No “all fixed” unless actual evidence supports each criterion. No conflate synthetic approval with live acceptance. If live Gemini output quality remains uncertain, explicitly say so.

### R5 normal user operation and concise final acceptance checklist
After automated/visual gates, verify no stale EmailOps processes/port conflicts (identify actual owned processes before stopping safely; no broad kill of Python/MySQL). Provide exact working CMD commands using existing local `.venv` and normal config, typically separate windows for `.venv\Scripts\python.exe -B -m app.api_server` and `.venv\Scripts\python.exe -B -m streamlit run dashboard.py`, matching actual source/README. Give actual URL if running, or expected local URL clearly labelled if not. No special single-message constraints, fake mode, or modified .env for user's normal operation. If needed, give a short copy-paste startup block that opens both windows and handles verified existing port ownership safely. Do not require Codex for ordinary repeated application launch, use user-facing errors and simple local troubleshooting.

User performs final live acceptance (dedicated personal Outlook test account). Supply these brief test emails or equivalents with actual test day's date:
1. Simple direct greeting from same-name sender to connected user: “Hi Varun, please send the sales report by tomorrow.” → one My Tasks, High, tomorrow, Requires Attention.
2. “Hi Varun, please send the meeting minutes by EOD.” → one My Tasks, due received day, High when received today, no unclear deadline.
3. Project Deliverables above → two distinct self tasks, one standard dated several days away, one explicitly non-urgent without deadline, other-person duty excluded.
4. Conditional Approval or genuine ambiguous owner → Needs Review, friendly reason, no reminders.
No mandatory resending of previously processed emails, no automatic backfill. User clicks sync and inspects actual results, notifications/counter/click, review confirmation + return, done/reopen/discard/restore/edit, filters, settings and Light/Dark appearance. Use these as a small live acceptance sample, not a claim of universal accuracy. Exact real outcomes can vary with Gemini; if a required behavior fails, record concrete evidence and leave Phase 3 unaccepted rather than repeatedly rerunning blindly. Existing previously failed records remain unless separately approved to retry. User approval is required before closure.

### Handover and mandatory deferred obligations
Update existing progress, handover, verification and README as necessary with actual commands/results, recovery changes and limitations; preserve phase/test history. The user wants one concise consolidated report, not another long serial audit. Include:
- R1–R5 status, root cause(s) established vs suspected, corrected requirements and concrete evidence; expected vs actual synthetic integrated test results, any remaining live/unverified issues.
- Current DB revision/state, tests and visual check results, screenshot location, changed files/architecture choices, actual local startup commands, remaining manual acceptance actions, resume checkpoint if incomplete. State no live external calls in automated verification and no changes to model or security gate unless explicitly approved; distinguish fact from assumption.
- Git status and proposed professional commit message (e.g. “Restore email task classification and refine dashboard workflows”); no commit/push performed. Wait for explicit approval of commits/pushes and formal Phase 3 closure.
- **Mandatory at full project completion:** Extensive offline accuracy review, including complex/threaded/multi-recipient scope, ownership, deadlines, conditions, historical conflicting reference labels, complex deadline regressions and evaluator limitations. Improvements only if demonstrated necessary and explicitly approved, with existing working functionality, simple-email accuracy and security preserved. No broad historical Gemini benchmark retuning/fallback now.
- **Mandatory at full project completion:** Complete local/Git-tracked/GitHub/history audit and cleanup, including AGENTS.md, unnecessary docs and artifacts; cleanup only after separate explicit approval. Do not perform it now. Carry both obligations into subsequent handovers.

**Begin R1 now. Continue R1–R5 in order under the resume and stop policy. Do not mark Phase 3 accepted, commit, or push.**
