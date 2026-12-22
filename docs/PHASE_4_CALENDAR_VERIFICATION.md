# Outlook Calendar verification

## Implementation

| Requirement | Phase 4 behavior |
| --- | --- |
| Integration and architecture | The existing FastAPI backend schedules a separate calendar job through APScheduler. Task writes, email reconciliation, and dashboard reminder generation do not call the Calendar API. |
| Primary calendar | Calendar requests address the signed-in user's default calendar. The collection query filters by an EmailOps account namespace. Editing and deletion require a matching per-event ownership marker. |
| Eligibility and automation | Confirmed personal pending tasks with one unambiguous deadline are eligible at every priority. Outlook invitation messages, unresolved review items, and date alternatives without a single established date are excluded. The existing task model and deadline logic still govern the dashboard. |
| Event design | Date-only deadlines produce all-day events in India Standard Time. Timed events start at the deadline and have a one-minute duration. The subject is the task title and availability is Free. The body uses available task details, source metadata, and a validated Outlook hyperlink. Appointments have no attendees or online meetings. |
| Native reminders | The offset targets 9 AM IST on the preceding day. Date-only appointments use 900 minutes, and timed appointments add the deadline's hours and minutes. Outlook accepts minute offsets. An event created or rescheduled after the target has its native reminder disabled. Dashboard deadline and overdue reminders continue through the existing service. |
| Task lifecycle | The worker reads the current task before a write and checks again after the Graph call. It reschedules the same event when a deadline changes. Completion, dismissal, review, deadline removal, task removal and source deletion make events eligible for cleanup. An eligible overdue task keeps its original date. |
| External edits | The worker repairs managed fields and recreates a verified missing event while its task remains eligible. It keeps the existing ID when removing verified duplicates where possible. It skips writes when the managed fields already match. |
| Dashboard | Calendar disable confirmation stays inside Settings and shows pending or incomplete removal. Eligible cards show synchronization status and refresh after recovery. Changing views collapses task details. Same-view reruns preserve them. Calendar authorization starts only on request. |
| Recovery | Association rows survive task and email deletion. A persisted Graph transaction ID and remote extended property allow recovery after an interrupted create. MySQL leases serialize calendar workers. The local worker checks for committed changes about every three seconds when idle and reconciles every two minutes as a fallback. Temporary failures back off from two minutes up to 15 minutes and wait longer when Graph supplies a longer Retry-After. Authorization and event-specific failures have a ten-minute retry interval. An ambiguous create with no known ID requires repeated successful empty results and at least ten minutes before its cleanup record is released. |
| Security | Calendar access requests only delegated Calendars.ReadWrite through the existing DPAPI-protected MSAL cache. Existing mail scopes stay separate. The app checks ownership, organizer status, attendees, recurrence, and online meeting state before mutations. Mutations use the latest event ETag as an If-Match precondition. If ownership is missing or the appointment has been converted to a meeting, EmailOps leaves it for manual review and reports failed cleanup. |

The additive migrations create the Calendar tables at **37e5270916ee** and add optional deadline times and Calendar change tracking at **5af2bfd90c71**. They require no new dependency or configuration key.

## Automated results

Regression coverage includes managed-event lifecycle, retry and duplicate prevention, date-only and timed deadlines, task detail navigation, and rendering in both themes. Both migrations were rehearsed on disposable MySQL with legacy row preservation. Alembic reported no model drift. The rendered workflow uses synthetic Graph and Gemini responses.

A read-only Graph check during the preceding verification confirmed that one reported Outlook appointment had the expected title, separate date fields, Free availability, and no attendees or online meeting. Live writes, native reminder delivery, and provider-side stale ETag handling remain manual checks.

## Changed files

- Calendar behavior and local API in app/calendar_events.py, app/calendar_graph.py, app/calendar_sync.py, and app/calendar_api.py.
- Calendar models and migrations in app/models and migrations/versions.
- Calendar scheduling and wake signals in app/work_scheduler.py and app/calendar_wake.py.
- Dashboard behavior in dashboard.py, app/dashboard_panels.py, and app/dashboard_cards.py.
- Regression coverage in tests/test_calendar_sync.py, tests/test_calendar_graph.py, tests/test_calendar_scheduler.py, tests/test_calendar_dashboard.py, and tests/run_browser_integration.py.

## Controlled live acceptance

Run this only after authorizing calendar writes for the chosen Outlook mailbox. Use synthetic messages and tasks in an isolated database. Calendar consent can enable synchronization for all eligible tasks visible to that application instance, so use a test database containing only the tasks intended for this run. Keep real-email Gemini access disabled in every CMD process used for verification.

1. Configure the existing EmailOps database settings for the isolated verification schema in CMD, then set the extraction override and apply the migration. Keep the API and CLI pointed at that same schema. Use the existing Entra app and the owner-approved Outlook mailbox.

   ~~~cmd
   set "ENABLE_REAL_EMAIL_EXTRACTION=false"
   .venv\Scripts\python.exe -B -m alembic upgrade head
   .venv\Scripts\python.exe -B -m alembic current
   .venv\Scripts\python.exe -B main.py --extract-limit 0
   ~~~

2. Send two controlled messages to the test Inbox with uniquely identifiable synthetic subjects. Use the sync-only command again. In the isolated database, identify the inbound rows by their exact synthetic subjects. Seed pending personal tasks against those source IDs locally, with two distinct tasks against one source. Use the connected user's address as the owner and a deadline at least two local calendar days out for the reminder delivery test. This deliberately bypasses Gemini. Review the seeded tasks in My Tasks before granting calendar access.

   For a source with two tasks, replace the example ID and subject with the exact test values in the following SQL. The statement matches both values and skips an already seeded task. Repeat it for the second source with a different ID and subject if needed.

   ~~~sql
   SET @fixture_email_id = 0;
   SET @fixture_subject = 'EmailOps Calendar acceptance synthetic fixture';
   SET @fixture_deadline = DATE(CONVERT_TZ(UTC_TIMESTAMP(), '+00:00', '+05:30')) + INTERVAL 2 DAY;
   INSERT INTO tasks (user_id, email_id, title, owner, due_date, source, dedupe_hash)
   SELECT e.user_id, e.id, fixture.title, u.ms_email, @fixture_deadline, 'manual',
          SHA2(CONCAT('phase4-calendar:', e.user_id, ':', e.id, ':', fixture.title), 256)
   FROM emails e
   JOIN users u ON u.id = e.user_id
   CROSS JOIN (
       SELECT 'Calendar verification task A' AS title
       UNION ALL SELECT 'Calendar verification task B'
   ) fixture
   LEFT JOIN tasks existing
     ON existing.dedupe_hash = SHA2(CONCAT('phase4-calendar:', e.user_id, ':', e.id, ':', fixture.title), 256)
   WHERE e.id = @fixture_email_id AND BINARY e.subject = BINARY @fixture_subject
     AND existing.id IS NULL;
   ~~~

3. Start the API with .venv\Scripts\python.exe -B -m app.api_server. Start the dashboard with .venv\Scripts\python.exe -B -m streamlit run dashboard.py. Set the same extraction override in both CMD windows. In Settings, select **Authorize Calendar** if authorization is required. Complete the Microsoft device-code flow using the same Outlook account. Calendar status updates on the next background pass, normally within two minutes.

4. In the primary Outlook Calendar, verify one Free appointment per eligible task, including both tasks from the single source. Check the title and dates, independently open the original email hyperlink, and check availability, participants, and the reminder setting. For a timed task, verify that its appointment starts at the deadline and lasts one minute. Leave Outlook notifications enabled and observe actual delivery at 9 AM IST on the preceding day.

5. Edit the title, notes, priority and deadline in EmailOps and check that the Outlook appointment updates with the same identity. Set a deadline whose 9 AM previous-day point has passed and verify that no new reminder is armed. Change the Outlook event's title, date, description, availability, and reminder. Wait for reconciliation, then externally delete it and verify one replacement. Verify stale Graph ETags reject changes on a disposable attendee-free fixture before treating provider-side conditional writes as accepted.

6. Complete one task, dismiss another, move a task to review, and clear a deadline. Verify the affected appointments disappear. Exercise the existing reopen, restore and confirm actions and verify eligible appointments return. Delete the synthetic source email with two active tasks, run mailbox sync, and verify both corresponding appointments disappear. Temporarily moving or archiving a controlled source should not be treated as confirmed deletion.

7. Create an unrelated appointment with a similar title and leave it in the calendar throughout. Cancel the disable confirmation once, then confirm it and observe cleanup. Re-enable sync and check for exactly one event per remaining eligible task. Restart the backend during a pending operation and verify convergence. Check the unrelated appointment, dashboard reminders, and task history.

8. Remove only the seeded tasks, synthetic messages and verified test appointments. If consent is revoked during cleanup, renew consent through Settings and let the existing cleanup resume. Keep the event association tables until cleanup succeeds.

## Rollback

Use the private checkpoint for the intended revision. Compare artifact SHA-256 values with verification.json. Unpack working-tree.zip in a fresh review folder and compare the source manifest. Restore emailops.sql to a separate empty MySQL schema and verify the recorded Alembic revision, schema and row fingerprints, and foreign-key integrity. Read configuration.dpapi from the original Windows account and machine. Review recovered files privately before replacement.

After live activation, disable Calendar sync and verify managed event cleanup before any approved database downgrade. The downgrade drops the Calendar tables and therefore their cleanup evidence. Keep the verified pre-change checkpoint and any necessary post-activation state in restricted storage.
