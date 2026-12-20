# EmailOps database migration and recovery

Phase 3 adds task and notification state in `d7283e9b1a64`, then the nullable provider retry timestamp in `e9d1b67a20c4`. The first revision preserves legacy rows with neutral task flags, enabled reminders, System appearance and five-minute sync defaults. Legacy reminders retain a null batch. New notifications have a unique task/batch key. Existing mailbox/source foreign keys and task identity uniqueness retain their original definitions. Verification uses MySQL 8.0.28. Enforced check constraints require MySQL 8.0.16 or newer. [MySQL check constraint documentation](https://dev.mysql.com/doc/refman/8.0/en/create-table-check-constraints.html)

## Rehearse on the dedicated test server

From the repository root in Windows CMD, start the test server in a dedicated console if needed. The launcher uses MySQL 8.0 from Program Files or the `EMAILOPS_TEST_MYSQL_BIN` directory. It creates a dedicated data directory and random test credential only on first initialization. Run verification in a second console.

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py start
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\verification\rehearse_migration.py
```

The rehearsal proves instance identity before any writes, creates two uniquely named synthetic schemas, inserts Phase 2 fixtures into all five application tables, takes a logical backup and restores it in the second schema. It compares all original column values at each revision, checks additive defaults, and runs Alembic drift detection. Successful runs remove the two synthetic schemas they created. A failure leaves those schemas available for diagnosis. The regular test schema and actual project database are outside the rehearsal.

## Before an approved project migration

1. Obtain separate approval and schedule application downtime. Stop the API, Streamlit, scheduled workers and CLI processing. Confirm there are no writers. Backups and restoration can contain private email data. Use an access-restricted directory outside the repository on an approved volume.
2. In CMD, use a confirmed MySQL client binary and credentials with the required dump, restore and schema privileges. Replace `APP_DB`, `MYSQL_HOST`, `MYSQL_PORT`, `DB_OPERATOR` and the example paths with the approved values. `-p` prompts for the MySQL password. Confirm MySQL server version, host, port, database name, all table engines and current revision before running any migration. The expected starting revision for the current project is `b8f63a2d901e`. Preserve the matching pre-migration application release for recovery.

```cmd
set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.0\bin"
set "MYSQL_TARGET=--protocol=TCP --host=MYSQL_HOST --port=MYSQL_PORT --user=DB_OPERATOR"
set "EMAILOPS_BACKUP=E:\RestrictedBackups\emailops-before-phase3.sql"
"%MYSQL_BIN%\mysql.exe" %MYSQL_TARGET% -p APP_DB -e "SELECT VERSION(), DATABASE(), @@hostname, @@port; SELECT version_num FROM alembic_version; SHOW TABLE STATUS;"
.venv\Scripts\python.exe -B -m alembic current
```

3. Create a new dated backup path and confirm it does not exist. This table-level dump includes schema and data while allowing a restore under a separately selected schema name. Use a privileged backup mechanism if local policies or database objects require one. Keep writes stopped and verify each command’s exit status immediately. Protect the backup and record its hash. [MySQL dump options and privilege requirements](https://dev.mysql.com/doc/refman/8.0/en/mysqldump.html)

```cmd
"%MYSQL_BIN%\mysqldump.exe" %MYSQL_TARGET% -p --single-transaction --no-tablespaces --set-gtid-purged=OFF --triggers --result-file="%EMAILOPS_BACKUP%" APP_DB
certutil -hashfile "%EMAILOPS_BACKUP%" SHA256
```

4. Confirm that the backup restores without errors on an approved isolated MySQL host with equivalent character set, collation and case-sensitivity settings. Have the administrator provision an empty database named `EMAILOPS_RESTORE_SCHEMA` on that host. Specify that host and its account explicitly, and keep the restored private data subject to the same restrictions as the original.

```cmd
"%MYSQL_BIN%\mysql.exe" --protocol=TCP --host=RESTORE_HOST --port=RESTORE_PORT --user=RESTORE_OPERATOR -p EMAILOPS_RESTORE_SCHEMA < "%EMAILOPS_BACKUP%"
"%MYSQL_BIN%\mysql.exe" --protocol=TCP --host=RESTORE_HOST --port=RESTORE_PORT --user=RESTORE_OPERATOR -p EMAILOPS_RESTORE_SCHEMA -e "SELECT DATABASE(), @@hostname, @@port; SELECT version_num FROM alembic_version;"
```

5. Check the original and restored database with the aggregate query below. Verify that all five counts match, that all orphan counts are zero and that the restored revision matches the original. For a complete content comparison, dump the restored database in the same deterministic format and compare the table data with the protected original export. Do not copy dump contents into reports.

```sql
SELECT 'users' AS table_name, COUNT(*) AS row_count FROM users
UNION ALL SELECT 'emails', COUNT(*) FROM emails
UNION ALL SELECT 'tasks', COUNT(*) FROM tasks
UNION ALL SELECT 'reminders', COUNT(*) FROM reminders
UNION ALL SELECT 'processing_logs', COUNT(*) FROM processing_logs;
SELECT COUNT(*) AS orphan_emails FROM emails e LEFT JOIN users u ON u.id=e.user_id WHERE u.id IS NULL;
SELECT COUNT(*) AS orphan_tasks FROM tasks t LEFT JOIN emails e ON e.id=t.email_id AND e.user_id=t.user_id WHERE e.id IS NULL;
SELECT COUNT(*) AS orphan_reminders FROM reminders r LEFT JOIN tasks t ON t.id=r.task_id WHERE t.id IS NULL;
SELECT COUNT(*) AS orphan_logs FROM processing_logs l LEFT JOIN emails e ON e.id=l.email_id WHERE e.id IS NULL;
```

## Approved cutover and recovery

With writers still stopped, verify that Alembic uses the approved project database and run these commands from CMD. Keep the full command output privately.

```cmd
.venv\Scripts\python.exe -B -m alembic upgrade e9d1b67a20c4
.venv\Scripts\python.exe -B -m alembic current
.venv\Scripts\python.exe -B -m alembic heads
.venv\Scripts\python.exe -B -m alembic check
```

Both revisions reported by `current` and `heads` should be `e9d1b67a20c4`, and Alembic should report no drift. Repeat the aggregate integrity query and compare with the original counts. Inspect `SHOW CREATE TABLE` for `tasks`, `users`, `reminders` and `processing_logs` to confirm the field defaults and constraints described above. Restart application services only after acceptance. Live provider use requires separate authorization.

If any step fails, leave writers stopped and record the exact failing operation, current Alembic revision and actual table definitions. MySQL DDL can commit before a later statement fails. Preserve the failed schema for diagnosis. Do not stamp a revision or rerun a partially applied migration blindly. Have the administrator restore the verified backup to a newly provisioned, approved empty schema, rerun the integrity checks, and restore the matching application release and database connection through the approved configuration process. An in-place repair or a database cutover requires explicit approval. A downgrade removes Phase 3 metadata and is suitable only for a rehearsed rollback with no Phase 3 writes. After writes, plan separately for preservation of newly created or modified records before reverting.
