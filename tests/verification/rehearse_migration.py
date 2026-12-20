"""Rehearse backup, restoration and both migrations on isolated synthetic schemas."""

from pathlib import Path
from secrets import token_hex
import subprocess
import sys
from tempfile import TemporaryDirectory

from disposable_mysql import BASE, DATABASE, ROOT, connect, environment, mysql_bin, password, require_disposable


LEGACY = "b8f63a2d901e"
TASK_STATE = "d7283e9b1a64"
HEAD = "e9d1b67a20c4"
TABLES = ("users", "emails", "tasks", "reminders", "processing_logs")
FIXTURES = (
    "INSERT INTO users (id, ms_email, display_name, delta_link) VALUES "
    "(1, 'legacy@example.invalid', 'Synthetic account', 'legacy-synthetic-checkpoint')",
    "INSERT INTO emails (id, user_id, graph_message_id, received_at, body_raw, status) VALUES "
    "(1, 1, 'legacy', '2026-12-01 10:00:00', 'Synthetic test body', 'processed')",
    "INSERT INTO tasks (id,user_id,email_id,title,due_date,source,dedupe_hash,status,completed_at) VALUES "
    "(1,1,1,'Synthetic legacy task','2026-12-11','llm',REPEAT('f',64),'done','2026-12-10 12:00:00')",
    "INSERT INTO reminders (id,task_id,kind,remind_at,sent) VALUES "
    "(1,1,'due_soon','2026-12-10 09:00:00',1)",
    "INSERT INTO processing_logs (id,email_id,model,status,input_tokens) VALUES "
    "(1,1,'synthetic','success',42)",
)


def alembic(schema: str, *args: str) -> None:
    subprocess.run([sys.executable, "-B", "-m", "alembic", *args], cwd=ROOT,
                   env=environment(schema), check=True)


def snapshot(schema: str, revision: str, columns: dict[str, str]) -> dict:
    with connect(schema) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT version_num FROM alembic_version")
        assert cursor.fetchone() == (revision,)
        rows = {}
        for table, selection in columns.items():
            cursor.execute(f"SELECT {selection} FROM `{table}` ORDER BY id")
            rows[table] = cursor.fetchall()
        return rows


def verify_defaults(schema: str, revision: str) -> None:
    checks = {
        "tasks": ("needs_review, due_date_locked, notes", (0, 0, None)),
        "users": ("auto_sync_minutes, deadline_reminders_enabled, overdue_reminders_enabled, appearance, "
                  "notification_batch", (5, 1, 1, "system", None)),
        "reminders": ("notification_batch, read_at, cleared_at", (None, None, None)),
    }
    if revision == HEAD:
        checks["processing_logs"] = ("retry_not_before", (None,))
    with connect(schema) as connection, connection.cursor() as cursor:
        for table, (selection, expected) in checks.items():
            cursor.execute(f"SELECT {selection} FROM `{table}` WHERE id=1")
            assert cursor.fetchone() == expected


def backup_and_restore(source: str, target: str) -> None:
    with TemporaryDirectory(prefix="migration-dump-", dir=BASE) as scratch:
        options = Path(scratch) / "client.cnf"
        options.write_text(f"[client]\nuser=root\npassword={password()}\nhost=127.0.0.1\nport=43327\n",
                           encoding="ascii")
        dump = Path(scratch) / "synthetic.sql"
        defaults = f"--defaults-extra-file={options}"
        subprocess.run([str(mysql_bin("mysqldump")), defaults, "--single-transaction", "--no-tablespaces",
                        "--set-gtid-purged=OFF", f"--result-file={dump}", source], check=True)
        assert dump.stat().st_size > 0
        with dump.open("rb") as export:
            subprocess.run([str(mysql_bin("mysql")), defaults, target], stdin=export, check=True)


def main() -> None:
    require_disposable()
    stamp = token_hex(4)
    source, target = (f"{DATABASE}_{purpose}_{stamp}" for purpose in ("migrate", "restore"))
    with connect(None) as instance, instance.cursor() as cursor:
        for schema in (source, target):
            cursor.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4")
    print(f"Migration rehearsal schemas: {source} and {target}", flush=True)

    alembic(source, "upgrade", LEGACY)
    columns = {}
    with connect(source) as connection, connection.cursor() as cursor:
        for fixture in FIXTURES:
            cursor.execute(fixture)
        for table in TABLES:
            cursor.execute(f"SHOW COLUMNS FROM `{table}`")
            columns[table] = ", ".join(f"`{row[0]}`" for row in cursor.fetchall())
        connection.commit()
    original = snapshot(source, LEGACY, columns)
    backup_and_restore(source, target)
    assert snapshot(target, LEGACY, columns) == original
    for direction, revision in (
        ("upgrade", TASK_STATE), ("downgrade", LEGACY), ("upgrade", TASK_STATE),
        ("upgrade", HEAD), ("downgrade", TASK_STATE), ("upgrade", HEAD),
    ):
        alembic(target, direction, revision)
        assert snapshot(target, revision, columns) == original
        if revision != LEGACY:
            verify_defaults(target, revision)
    alembic(target, "check")
    assert snapshot(source, LEGACY, columns) == original

    with connect(None) as instance, instance.cursor() as cursor:
        for schema in (target, source):
            cursor.execute(f"DROP DATABASE `{schema}`")
    print("Backup, isolated restore, migration round trips and all five legacy row sets verified.")


if __name__ == "__main__":
    main()
