"""Report only path names, aggregate disposable schema evidence and check outcomes."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from dotenv import dotenv_values

from disposable_mysql import BASE, ROOT, require_disposable

sys.path.insert(0, str(ROOT))


def audit():
    records = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
    ).decode().split("\0")
    settings = dotenv_values(".env")
    names = ("DB_PASSWORD", "GEMINI_API_KEY", "GOOGLE_API_KEY", "MICROSOFT_CLIENT_SECRET",
             "MICROSOFT_ACCESS_TOKEN", "MICROSOFT_REFRESH_TOKEN")
    secrets = {name: value.encode() for name in names
               if isinstance(value := settings.get(name) or os.environ.get(name), str) and len(value) >= 6}
    signature = re.compile(rb"AIza[A-Za-z0-9_-]{35}|AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}")
    sensitive_paths = []
    findings = []
    for name in filter(None, records):
        path = Path(name)
        if not path.is_file():
            continue
        basename = path.name.casefold()
        if (basename.startswith(".env") and basename != ".env.example") or (
            "token_cache" in basename or "local_api_token" in basename
            or path.suffix.casefold() in (".key", ".pfx", ".p12", ".pem")
        ):
            sensitive_paths.append(name)
        content = path.read_bytes()
        if signature.search(content) or any(value in content for value in secrets.values()):
            findings.append(name)
    assert not sensitive_paths, sensitive_paths
    assert not findings, findings
    checked = subprocess.run(["git", "check-ignore", "-q", ".env"], check=False)
    assert checked.returncode == 0
    print("No tracked or proposed sensitive paths, checked key signatures, or configured secret values found.")


def snapshot():
    require_disposable()
    from app.database import engine

    with engine.connect() as connection:
        values = {}
        for table in ("users", "emails", "tasks", "reminders", "processing_logs"):
            records = [tuple(row) for row in connection.exec_driver_sql(f"SELECT * FROM {table} ORDER BY id")]
            values[table] = {"rows": len(records), "digest": sha256(
                json.dumps(records, default=str, separators=(",", ":")).encode()
            ).hexdigest()}
        return values


mode = sys.argv[1]
if mode == "audit":
    audit()
else:
    current = snapshot()
    saved = BASE / "corrective-security-snapshot.json"
    if mode == "before":
        saved.write_text(json.dumps(current), encoding="utf-8")
        print("Captured only synthetic row counts and hashes across all five tables.")
    else:
        assert mode == "after" and json.loads(saved.read_text(encoding="utf-8")) == current
        print("Synthetic counts and content hashes match across all five tables.")
